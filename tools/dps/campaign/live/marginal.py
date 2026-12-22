"""Same-team, adjacent-gold tests on a frozen ladder, including 8/12/16.

For each adjacent pair, rerun the lower gold build on a prefix of the higher
gold validation seeds. At a threshold also measure the higher gold allocation
under the preceding artifact or level quota. Attribute the rest to the changed
investment, equipment, and inputs together. Nothing here can change the chart.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
from itertools import combinations_with_replacement
import json
from math import isfinite
from pathlib import Path
from statistics import fmean
import zipfile

from ..model import require
from .audit import audit_record, read_checkpoint
from .builds import boundary_rolls
from .catalog import read_catalog
from .controls import contrast
from .engine import Bench, InvalidRotation, SEED_SPACE, stable_seed
from .export import csv_bytes, digest, zip_write
from .recompare import tag
from .roster import TEAMS
from .study_scope import tick, selected, index_path
from .rules import DURATION, Plan, freeze, gold_range, levels, render, valid_rolls, validate
from .run import atomic, encode, load_latest
from .search import PHASES, STAGES
from .verify_bundle import signature


THRESHOLDS = (8, 12, 16)
INDEX = 'kirara-120-c1-budget.js'


def old_rolls(b):
    """Remove the fewest rolls, preserving all positive stat types and mains."""
    preferred = boundary_rolls(b.mains, b.rolls, False)
    require(preferred, 'no legal preceding cap for the same mains')
    old = dict(b.rolls)
    count = sum(old.values())-sum(dict(preferred).values())
    require(0 <= count <= 4, 'unexpected roll difference')
    yield preferred
    if count == 0:
        return
    for keys in combinations_with_replacement(sorted(old), count):
        rolls = old.copy()
        for k in keys:
            rolls[k] -= 1
        if min(rolls.values()) < 1:
            continue
        candidate = freeze(rolls)
        if candidate != preferred and valid_rolls(b.mains, candidate, 11):
            yield candidate


def old_levels(current, g):
    require(g in (8,16), 'wrong level threshold')
    low = Plan(tuple(b._replace(level=90) for b in current.members), current.rotation)
    yield low
    if g == 16:
        for i,b in enumerate(current.members):
            if b.level == 100:
                yield low.change(i,level=100)


def valid_control(plan, current, team, g, catalog):
    """Require current cost, but levels and substats legal at g minus one."""
    require(g in THRESHOLDS and plan.rotation == current.rotation, 'changed threshold inputs')
    validate(plan,team,catalog,g)
    require(sum(b.level == 100 for b in plan.members) <= levels(g-1), 'old level quota')
    if g == 12:
        for prev, new in zip(plan.members, current.members):
            require(prev._replace(rolls=new.rolls) == new and prev.rolls in old_rolls(new),
                    'control must only remove the minimum rolls')
    else:
        require(plan in old_levels(current,g), 'control must only lower levels')


def rollout(bench, t, p, n, seed):
    result = bench.run(render(p,t,DURATION,n),n,seed,t.goal,True)
    require(result['trace']['particleCount']==19*n and len(result['values'])==n,
            'wrong particle count or number of samples')
    return result['values']


def comparison_control(bench, team, g, current, catalog, phase):
    """Choose a strong feasible comparison without reading the held-out scores.

    The 12-gold control performs two coordinate sweeps (opposite directions)
    then a second-seed race. 16 gold covers all admissible choices exhaustively.
    """
    stats = Counter()
    scores = {}
    def train(p, stage, n):
        key = stage, p
        if key in scores:
            return scores[key]
        seed = stable_seed(SEED_SPACE, team.key, g, phase, 'previous-cap', stage, DURATION)
        validate(p,team,catalog,g)
        try:
            values = rollout(bench,team,p,n,seed)
            scores[key] = fmean(values)
            stats.update(samples=n, candidates=1)
        except InvalidRotation:
            scores[key] = 0
            stats.update(invalid=1)
        return scores[key]

    if g==12:
        choices = [tuple(old_rolls(b)) for b in current.members]
        start = Plan(tuple(b._replace(rolls=options[0])
                           for b,options in zip(current.members, choices)), current.rotation)
        for slots in (range(4), reversed(range(4))):
            lead = start
            for i in slots:
                options = [lead.change(i,rolls=r) for r in choices[i]]
                lead = max(options,key=lambda x:train(x,'scan',8))
        candidates = [p for (s,p),score in scores.items() if s=='scan' and score>0]
        candidates.sort(key=lambda x:-train(x,'scan',8))
        candidates=candidates[:8]
    else:
        candidates=list(old_levels(current,g))
    require(candidates, 'no valid threshold candidates')
    chosen = candidates[0] if len(candidates)==1 else max(candidates,key=lambda x:train(x,'race',64))
    if len(candidates)>1:
        require(train(chosen,'race',64)>0,'all threshold candidates failed')
    valid_control(chosen,current,team,g,catalog)
    return chosen, dict(stats)


def difference(control, current):
    out = contrast(control, current)
    out['from'] = round(fmean(control),3)
    return out


def changes_at_cap(current, capped):
    out = []
    for b, c in zip(current.members,capped.members):
        before = dict(c.rolls)
        stats = {s:n-before[s] for s,n in b.rolls if n != before[s]}
        out.append(dict(level=c.level, to=b.level, add=stats))
    return out


def derive(old, new, team, catalog, raw):
    """Recompute all public numbers exclusively from stored sample pairs."""
    a, b = old['detail'], new['detail']
    g = b['gold']
    require(a['team']==b['team']==team.key and a['gold']+1==g and a['phase']==b['phase'],
            'not adjacent or different phase')
    n = raw['n']
    previous = raw['previous']
    now = new['values'][0][:n]
    require(2<=n<=b['n'] and len(previous)==len(now)==n and
            all(x>0 and isfinite(x) for x in previous), 'invalid gold samples')
    out = dict(team=team.key, gold=g, old=tag(a), new=tag(b), seed=b['scenes'][0]['seed'], n=n,
               total=difference(previous, now), samples=n)
    if g in THRESHOLDS:
        prior = raw['limited']
        require(len(prior)==n and all(x>0 and isfinite(x) for x in prior), 'invalid control samples')
        current, capped = Plan.decode(new['plan']),Plan.decode(raw['capped'])
        valid_control(capped,current,team,g,catalog)
        out.update(other=difference(previous,prior), unlocked=difference(prior,now),
                   adjustments=changes_at_cap(current,capped), search=raw['search'])
        out['samples'] += n+raw['search'].get('samples',0)
        require(abs(out['other']['delta']+out['unlocked']['delta']-out['total']['delta'])<=.00101,
                'budget decomposition')
    return out


def measure(old,new,team,catalog,bench,n):
    d = new['detail']
    g, seed = d['gold'],d['scenes'][0]['seed']
    current = Plan.decode(new['plan'])
    raw = dict(n=n)
    if g in THRESHOLDS:
        capped, search = comparison_control(bench,team,g,current,catalog,d['phase'])
        raw.update(capped=capped,search=search,limited=rollout(bench,team,capped,n,seed))
    raw['previous'] = rollout(bench,team,Plan.decode(old['plan']),n,seed)
    return dict(public=derive(old,new,team,catalog,raw),raw=raw)


def inspect(pair, old, new, team, catalog):
    public = derive(old,new,team,catalog,pair['raw'])
    require(public == pair['public'], 'published marginal numbers do not match original data')
    return public


def path(args,team,g):
    return args.out/team.key/f'{g:02d}.json.gz'


def pairs(args,t,c):
    lo,hi=gold_range(t.names,c)
    old = None
    for g in range(lo,hi+1):
        f = args.root/t.key/f'{g:02d}-{args.phase}.json.gz'
        if args.available_only and not f.is_file():
            old=None
            continue
        new = read_checkpoint(args.root,t.key,g,args.phase)
        audit_record(new,t,g,args.phase,c)
        if old and (not args.thresholds_only or g in THRESHOLDS):
            yield g,old,new
        old=new


def lane(args,t):
    catalog=read_catalog()
    (args.out/t.key).mkdir(exist_ok=True)
    bench=Bench(args.binary)
    totals=Counter()
    try:
        for g, old, new in pairs(args,t,catalog):
            if (args.out/'pause').exists():
                break
            f = path(args,t,g)
            if f.is_file():
                data = json.loads(gzip.decompress(f.read_bytes()))
                require(data['raw']['n']==args.samples,'different sample prefix')
                v=inspect(data,old,new,t,catalog)
            else:
                tick(args.out,t,g,'marginal')
                data = measure(old,new,t,catalog,bench,args.samples)
                v=data['public']
                atomic(f, gzip.compress(encode(data),compresslevel=4,mtime=0))
                tick(args.out,t,g,'marginal',v['samples'])
            totals.update(points=1, samples=v['samples'], thresholds=int(g in THRESHOLDS))
    finally:
        bench.close()
    return totals


def asset(t):
    return f'kirara-120-c1-budget-{t.key}.js'


def report_row(t,x):
    def pair(k):
        return [x[k]['delta'],x[k]['half']] if k in x else ['','']
    return [t.key,t.title,x['gold'],x['n'],x['seed'],x['total']['from'],x['total']['mean'],
            *pair('total'),x.get('other',{}).get('mean',''),*pair('other'),*pair('unlocked'),
            json.dumps(x.get('adjustments',[]),ensure_ascii=False),x['samples']]


def pack(args):
    c=read_catalog()
    counts=Counter()
    table=[['队伍编号','队名','金数','配对场数','起始种子','上档原案','本档原案','同种子差','差值95%半宽',
            '本档沿用旧上限','其他变动','其他变动95%半宽','新上限收益','新上限95%半宽',
            '固定配装升级细节','本实验模拟场数']]
    tmp=args.bundle.with_name('.'+args.bundle.name+'.tmp')
    meta=dict(args.settings, files={})
    b=Bench(args.binary) if args.replay else None
    try:
        with zipfile.ZipFile(tmp,'w') as z:
            for t in args.selected:
                rows={}
                for g, old, new in pairs(args,t,c):
                    data = json.loads(gzip.decompress(path(args,t,g).read_bytes()))
                    x=inspect(data,old,new,t,c)
                    require(x['n']==args.samples,'wrong sample prefix')
                    rows[g]=x
                    counts.update(points=1,samples=x['samples'],thresholds=int(g in THRESHOLDS),
                                  invalid=x.get('search',{}).get('invalid',0))
                    table.append(report_row(t,x))
                    if b:
                        n=min(args.replay,x['n'])
                        targets=[(old['plan'],data['raw']['previous']), (new['plan'],new['values'][0])]
                        if g in THRESHOLDS:
                            targets.append((data['raw']['capped'],data['raw']['limited']))
                        for plan,values in targets:
                            test=rollout(b,t,Plan.decode(plan),n,x['seed'])
                            require(all(abs(v-w)<.00001 for v,w in zip(test,values)), 'replay mismatch')
                            counts.update(replayed=n)
                payload=encode([dict(team=t.key,**args.settings,rows=rows)])
                meta['files'][t.key]=digest(payload)
                zip_write(z,asset(t),payload)
            meta['counts']=dict(counts)
            zip_write(z,INDEX,encode([meta]))
            zip_write(z,'budget.csv',csv_bytes(table))
    finally:
        if b:b.close()
    tmp.replace(args.bundle)
    atomic(args.out/'budget.csv',csv_bytes(table))
    print(args.bundle.name,dict(counts),signature(args.bundle),flush=True)


def install(public,root,bundle,checksum,cohort=TEAMS):
    require(signature(bundle)==checksum,'budget package digest')
    live,=json.loads((public/'kirara-120-c1-index.js').read_bytes())
    catalog=read_catalog()
    pending=[]
    with zipfile.ZipFile(bundle) as z:
        index=z.read(INDEX)
        meta,=json.loads(index)
        ph=meta['phase']
        require(live['meta']['seedSpace']==meta['seedSpace']==SEED_SPACE and
                live['meta']['engine']==meta['origin'] and live['begin']==meta['begin']
                and ph==PHASES['review'] and not meta['thresholdsOnly'],'mixed study conditions')
        require(set(meta['files'])=={t.key for t in cohort} and
                len(meta['files'])==len(cohort)>0,'unexpected study team list')
        counts=Counter()
        for t in cohort:
            payload=z.read(asset(t))
            doc,=json.loads(payload)
            require(digest(payload)==meta['files'][t.key] and doc['team']==t.key,'budget asset')
            lo,hi=gold_range(t.names,catalog)
            require(list(doc['rows'])==[str(g) for g in range(lo+1,hi+1)],'missing budget data')
            old=read_checkpoint(root,t.key,lo,ph)
            for g in range(lo+1,hi+1):
                x=doc['rows'][str(g)]
                new=read_checkpoint(root,t.key,g,ph)
                n, d=x['n'],new['detail']
                require(x['old']==tag(old['detail']) and x['new']==tag(d) and
                        (x['seed'],n,x['team'],x['gold'])==(d['scenes'][0]['seed'],meta['n'],t.key,g),
                        'wrong campaign point')
                require(round(fmean(new['values'][0][:n]),3)==x['total']['mean'],'new samples changed')
                require((g in THRESHOLDS)==('unlocked' in x),'bad threshold')
                counts.update(points=1,samples=x['samples'],thresholds=int(g in THRESHOLDS))
                old=new
            target=public/asset(t)
            if target.exists():
                require(target.read_bytes()==payload,'different published budget study')
            else:
                pending.append((target,payload))
        require(all(meta['counts'][key]==n for key,n in counts.items()),'budget totals')
        dest=index_path(public,INDEX,cohort,TEAMS)
        require(not dest.is_file() or dest.read_bytes()==index,'changed budget manifest')
    for target,payload in pending:
        atomic(target,payload)
    atomic(dest,index)
    print('published',len(pending),dict(counts),digest(index),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--phase',choices=PHASES,default='review')
    p.add_argument('--out',type=Path)
    p.add_argument('--binary',type=Path)
    p.add_argument('--samples',type=int,default=256)
    p.add_argument('--teams')
    p.add_argument('--workers',type=int,default=2,choices=range(1,9))
    p.add_argument('--available-only',action='store_true')
    p.add_argument('--thresholds-only',action='store_true')
    p.add_argument('--pack-only',action='store_true')
    p.add_argument('--bundle',type=Path)
    p.add_argument('--replay',type=int,default=0)
    p.add_argument('--public',type=Path)
    p.add_argument('--sha256')
    args=p.parse_args()
    args.selected=selected(args.teams,TEAMS)
    if args.public:
        if not (args.sha256 and args.bundle):
            p.error('use --sha256 and --bundle to publish')
        install(args.public,args.root,args.bundle,args.sha256,args.selected)
        return
    if not args.binary or not args.out or args.replay<0:
        p.error('need --out and --binary, with a nonnegative replay length')
    if (args.available_only and args.bundle) or (args.pack_only and not args.bundle):
        p.error('only complete series may be packaged')
    args.phase=PHASES[args.phase]
    require(2<=args.samples<=STAGES[args.phase].verify,'sample prefix length')
    meta=load_latest(args.root/'manifest.json')
    require(meta['seedSpace']==SEED_SPACE and meta['duration']==120,'wrong campaign')
    args.settings=dict(phase=args.phase,n=args.samples,seedSpace=SEED_SPACE,origin=meta['engine'],
                       engine=signature(args.binary),begin=load_latest(args.root/'progress.json')['begin'],
                       thresholdsOnly=args.thresholds_only)
    args.out.mkdir(exist_ok=True,parents=True)
    settings=args.out/'settings.json'
    if settings.is_file():
        require(load_latest(settings)==args.settings,'settings changed')
    if not args.pack_only:
        atomic(settings,encode(args.settings))
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            pending={pool.submit(lane,args,t):t.key for t in args.selected}
            counts=Counter()
            for job in as_completed(pending):
                counts.update(job.result())
                print(pending[job],counts['points'],counts['samples'],flush=True)
    if args.bundle and not (args.out/'pause').exists():
        pack(args)


if __name__=='__main__':
    main()
