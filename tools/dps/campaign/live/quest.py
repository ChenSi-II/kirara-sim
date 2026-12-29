"""Matched 120 s diagnostics for the repository's qixuan=0 switch.

The experiment keeps the selected gear and input script. It quantifies the
difference for that particular configuration, including changes to party-wide
rites and the consequent differences in energy, cooldowns and reactions.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import json
import math
from pathlib import Path
from statistics import fmean
import zipfile

from ..model import require
from .audit import audit_record, read_checkpoint
from .catalog import read_catalog
from .controls import contrast
from .engine import Bench, SEED_SPACE, ratio
from .export import csv_bytes, digest, zip_write
from .recompare import tag
from .roster import TEAMS
from .study_scope import tick, selected, index_path
from .rules import DURATION, gold_range
from .run import atomic, encode, load_latest
from .search import PHASES, STAGES
from .verify_bundle import signature


SUPPORTED = frozenset('xiao yanfei hutao keqing ganyu xianyun yelan qingping pingmo zhongli shenhe chongyun'.split())
AFFECTED = tuple(t for t in TEAMS if SUPPORTED.intersection(t.names))
INDEX = 'kirara-120-c1-quest.js'


def groups(team):
    everyone = [k for k in team.names if k in SUPPORTED]
    if everyone:
        if team.names[0] in SUPPORTED and len(everyone)>1:
            yield 'driver', [team.names[0]]
        yield 'all', everyone


def disabled(text, names):
    wanted = set(names)
    require(wanted and wanted <= SUPPORTED and len(wanted)==len(names), 'invalid qixuan toggles')
    updated = []
    for line in text.splitlines(keepends=True):
        name = line.split(' ',1)[0]
        if name in wanted and line.startswith(name+' char lvl='):
            require(line.endswith(';\n') and 'params' not in line, 'ambiguous character line')
            line = line[:-2]+' +params=[qixuan=0];\n'
            wanted.remove(name)
        updated.append(line)
    require(not wanted, 'missing character')
    return ''.join(updated)


def run_one(bench, team, d, n, off):
    script = d['script']
    first, body = script.split('\n',1)
    needle = f"iteration={d['n']} "
    require(first.count(needle)==1, 'sample count')
    script = first.replace(needle,f'iteration={n} ')+'\n'+body
    if off:
        script = disabled(script,off)
    seed=d['scenes'][0]['seed']
    result=bench.run(script,n,seed,team.goal,True)
    require(result['trace']['particleCount']==19*n, 'unexpected energy')
    require(off!=list(team.names) or not result['riteFrames'], 'rite under total disable')
    return dict(values=result['values'], skills=[m['skills'] for m in result['members']],
                bursts=[m['bursts'] for m in result['members']],
                damage=[m['damage'] for m in result['members']],
                eligible=result['eligible'],success=result['success'],frames=result['riteFrames'])


def diagnostic(data, n):
    values=data['values']
    require(len(values)==n and all(math.isfinite(v) and v>0 for v in values), 'invalid samples')
    require(len(data['bursts'])==len(data['skills'])==len(data['damage'])==4 and
            all(n>=0 for n in data['bursts']+data['skills']+data['damage']), 'party summary')
    require(abs(sum(data['damage'])/(DURATION*n)-fmean(values))<.001, 'party damage mismatch')
    require(0<=data['success']<=data['eligible'] and 0<=data['frames']<=DURATION*60*n, 'observations')
    return dict(mean=round(fmean(values),3), dps=[round(v/n/DURATION,2) for v in data['damage']],
                e=[round(v/n,2) for v in data['skills']],q=[round(v/n,2) for v in data['bursts']],
                rate=ratio(data['success'],data['eligible']),rite=ratio(data['frames'],DURATION*60*n))


def summarize(team, rec, n, raw):
    d=rec['detail']
    require(d['team']==team.key and 2<=n<=d['n'], 'wrong source')
    current=rec['values'][0][:n]
    require(set(raw)=={'on',*(key for key,_ in groups(team))}, 'wrong toggle set')
    require(len(raw['on']['values'])==n and
            all(abs(x-y)<.00001 for x,y in zip(raw['on']['values'],current)), 'locked reference changed')
    require(raw['all']['frames']==0,'no major rite expected after all switches are off')
    out=dict(team=team.key, gold=d['gold'], point=tag(d), seed=d['scenes'][0]['seed'], n=n,
             on=diagnostic(raw['on'],n),samples=n*(len(raw)-1))
    for mode,names in groups(team):
        sample=raw[mode]
        paired=contrast(sample['values'],current)
        out[mode]=dict(**diagnostic(sample,n),off=names,delta=paired['delta'],half=paired['half'])
    return out


def saved(args,team,g):
    return args.out/team.key/f'{g:02d}.json.gz'


def points(args,team,catalog):
    low,high = gold_range(team.names,catalog)
    for g in range(low,high+1):
        if args.available_only and not (args.root/team.key/f'{g:02d}-{args.phase}.json.gz').is_file():
            continue
        rec = read_checkpoint(args.root,team.key,g,args.phase)
        audit_record(rec,team,g,args.phase,catalog)
        yield g,rec


def inspect(args,t,g,rec):
    row=json.loads(gzip.decompress(saved(args,t,g).read_bytes()))
    require(row['public']==summarize(t,rec,args.samples,row['raw']),'different public summary')
    return row


def lane(args,t):
    (args.out/t.key).mkdir(exist_ok=True)
    c=read_catalog()
    counts=Counter()
    b=Bench(args.binary)
    try:
        for g, rec in points(args,t,c):
            if (args.out/'pause').exists():
                break
            f=saved(args,t,g)
            if f.is_file():
                row=inspect(args,t,g,rec)
            else:
                d=rec['detail']
                tick(args.out,t,g,'quest')
                raw={'on':run_one(b,t,d,args.samples,[])}
                raw.update({k:run_one(b,t,d,args.samples,names) for k,names in groups(t)})
                row=dict(public=summarize(t,rec,args.samples,raw),raw=raw)
                atomic(f,gzip.compress(encode(row),compresslevel=4,mtime=0))
                tick(args.out,t,g,'quest',row['public']['samples'])
            counts.update(points=1,samples=row['public']['samples'],references=args.samples)
    finally:
        b.close()
    return counts


def asset(t):
    return f'kirara-120-c1-quest-{t.key}.js'


def pack(args):
    c=read_catalog()
    table=[['队伍','队名','金数','范围','关闭角色','起始种子','场数','保持启玄','关闭启玄','启用差值','配对95%半宽',
            '相对关闭的增幅','开大合仪覆盖','关大合仪覆盖','开启站场Q次数','关闭站场Q次数','开启反应','关闭反应']]
    counts=Counter()
    meta=dict(args.settings,files={})
    b=Bench(args.binary) if args.replay else None
    tmp=args.bundle.with_name('.'+args.bundle.name+'.tmp')
    try:
        with zipfile.ZipFile(tmp,'w') as z:
            for t in args.selected:
                rows={}
                for g,rec in points(args,t,c):
                    row=inspect(args,t,g,rec)
                    x=rows[g]=row['public']
                    counts.update(points=1,samples=x['samples'],references=x['n'])
                    for mode,names in groups(t):
                        v=x[mode]
                        label='站场' if mode=='driver' else '全部'
                        names_cn='、'.join(c['characters'][k]['name'] for k in names)
                        table.append([t.key,t.title,g,label,names_cn,x['seed'],x['n'],x['on']['mean'],
                                      v['mean'],v['delta'],v['half'],round(v['delta']/v['mean'],7),
                                      x['on']['rite'],v['rite'],x['on']['q'][0],v['q'][0],x['on']['rate'],v['rate']])
                        if b:
                            n=min(args.replay,x['n'])
                            q=run_one(b,t,rec['detail'],n,names)
                            require(all(abs(v-w)<.00001 for v,w in zip(q['values'],row['raw'][mode]['values'])),
                                    'qixuan control replay')
                            counts.update(replayed=n)
                payload=encode([dict(team=t.key,**args.settings,rows=rows)])
                meta['files'][t.key]=digest(payload)
                zip_write(z,asset(t),payload)
            meta['counts']=dict(counts)
            zip_write(z,INDEX,encode([meta]))
            zip_write(z,'quest.csv',csv_bytes(table))
    finally:
        if b:b.close()
    tmp.replace(args.bundle)
    atomic(args.out/'quest.csv',csv_bytes(table))
    print(args.bundle.name,dict(counts),signature(args.bundle),flush=True)

def install(public,root,bundle,checksum,cohort=AFFECTED):
    require(signature(bundle)==checksum,'quest checksum')
    live,=json.loads((public/'kirara-120-c1-index.js').read_bytes())
    counts=Counter()
    pending=[]
    catalog=read_catalog()
    with zipfile.ZipFile(bundle) as z:
        data=z.read(INDEX)
        manifest,=json.loads(data)
        ph=manifest['phase']
        require(live['meta']['seedSpace']==manifest['seedSpace']==SEED_SPACE and
                live['meta']['engine']==manifest['origin'] and live['begin']==manifest['begin']
                and ph==PHASES['review'],'quest campaign')
        require(set(manifest['files'])=={t.key for t in cohort} and
                len(manifest['files'])==len(cohort)>0,'unexpected study team list')
        for t in cohort:
            payload=z.read(asset(t))
            doc,=json.loads(payload)
            require(doc['team']==t.key and digest(payload)==manifest['files'][t.key], 'quest asset')
            lo,hi=gold_range(t.names,catalog)
            require(list(doc['rows'])==[str(g) for g in range(lo,hi+1)], 'non-contiguous ladder')
            for g in range(lo,hi+1):
                item=doc['rows'][str(g)]
                rec=read_checkpoint(root,t.key,g,ph)
                d=rec['detail']
                n=manifest['n']
                require(item['point']==tag(d) and item['seed']==d['scenes'][0]['seed'] and
                        (item['team'],item['gold'],item['n'])==(t.key,g,n) and
                        item['on']['mean']==round(fmean(rec['values'][0][:n]),3), 'wrong reference')
                for mode,names in groups(t):
                    v=item[mode]
                    require(v['off']==names and v['half']>=0 and v['mean']>0 and
                            abs(v['mean']+v['delta']-item['on']['mean'])<.00101,'invalid control mean')
                counts.update(points=1,samples=item['samples'],references=n)
            target=public/asset(t)
            if target.exists():
                require(target.read_bytes()==payload, 'different quest package')
            else:
                pending.append((target,payload))
        require(all(manifest['counts'][k]==v for k,v in counts.items()),'quest totals')
    dest=index_path(public,INDEX,cohort,AFFECTED)
    require(not dest.is_file() or dest.read_bytes()==data, 'different quest manifest')
    for path, payload in pending:
        atomic(path,payload)
    atomic(dest,data)
    print('published',len(pending),dict(counts),digest(data),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--phase',choices=PHASES,default='review')
    p.add_argument('--out',type=Path)
    p.add_argument('--binary',type=Path)
    p.add_argument('--samples',type=int,default=128)
    p.add_argument('--teams')
    p.add_argument('--workers',type=int,default=2,choices=range(1,9))
    p.add_argument('--available-only',action='store_true')
    p.add_argument('--pack-only',action='store_true')
    p.add_argument('--bundle',type=Path)
    p.add_argument('--replay',type=int,default=0)
    p.add_argument('--public',type=Path)
    p.add_argument('--sha256')
    args=p.parse_args()
    args.selected=selected(args.teams,AFFECTED)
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
                       engine=signature(args.binary),begin=load_latest(args.root/'progress.json')['begin'])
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
