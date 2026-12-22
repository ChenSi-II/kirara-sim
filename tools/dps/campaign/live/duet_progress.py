"""Compare *locked* joint proposals with the third pass, off the leaderboard.

Read completed search points once per batch. The solver, model training and
leaderboard have no code path to read these observations. No validation
result, including that of a worse challenger, may be discarded.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import fmean, median
import time

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast, metrics
from .discover import digest, inflate
from .duet_search import file_at, store
from .duet_tune import checked
from .engine import SEED_SPACE,Bench,stable_seed
from .network import NICOLE
from .roster import BY_KEY
from .rotations import label
from .rules import DURATION,Plan,render,validate
from .run import atomic,encode,load_latest

VERSION='charge-matched-1'
N=192


def seed_at(key,g):
    return stable_seed(SEED_SPACE,VERSION,key,g,'after-lock')


def score(bench,pool,g,plan,seed,n):
    require(1<=n<=N,'replay size')
    validate(plan,pool.team,pool.catalog,g)
    text=render(plan,pool.team,DURATION,n)
    raw=bench.run(text,n,seed,pool.team.goal,True)
    require(raw['eligible'] and raw['trace']['particleCount']==n*19,'invalid paired sample')
    return raw


def candidate(pool,g,stage,folder):
    key=pool.team.key
    if stage=='original':
        f=folder/key/f'{g:02d}-2.json.gz'
        rec=read_checkpoint(folder,key,g,2)
        d=rec['detail']
        require((d['team'],d['gold'],d['phase'],d['n'])==(key,g,2,512),'wrong incumbent')
        plan=Plan.decode(rec['plan'])
        stamp=d['at']
    else:
        f=file_at(folder,key,g)
        rec=inflate(f)
        cfg=load_latest(folder/'settings.json')
        require(rec['model'] and cfg['mode']==stage,'unfinished search')
        plan=checked(pool,g,rec,stage,cfg['depth'],cfg['rounds'])[0]
        stamp=rec['at']
    return plan,stamp,digest(f)


def lock(pool,g,stage,folder,bench,old,prefix):
    key=pool.team.key
    p,at,source=candidate(pool,g,stage,folder)
    seed=seed_at(key,g)
    script=render(p,pool.team,DURATION,N)
    identity=dict(version=VERSION,stage=stage,key=key,gold=g,seed=seed,source=source,
                  script=sha256(script.encode()).hexdigest(),completed=at)
    if old:
        require(all(old[k]==v for k,v in identity.items()) and Plan.decode(old['plan'])==p,'proposal changed')
        data=old
    else:
        raw=score(bench,pool,g,p,seed,N)
        data=dict(**identity,plan=p,metrics=metrics(raw),values=raw['values'],at=int(time.time()))
    nums=data['values']
    require(len(nums)==N and all(0<v<1e10 for v in nums),'invalid lock')
    if not old or prefix:
        n=prefix or 3
        replay=score(bench,pool,g,p,seed,n)
        require(len(replay['values'])==n and all(abs(a-b)<.00001 for a,b in zip(replay['values'],nums)),
                'failed lock replay')
        if n==N:
            require(data['metrics']==metrics(replay),'trace changed')
    return data


def public_arm(pool,ref,doc):
    p=Plan.decode(doc['plan'])
    x=doc['metrics']
    delta=contrast(ref['values'],doc['values'])
    base=fmean(ref['values'])
    gear=[[m.cons,m.weapon,m.refine,m.level] for m in p.members]
    return dict(**delta,ratio=round(fmean(doc['values'])/base-1,8),same=doc['script']==ref['script'],
                at=doc['at'],completed=doc['completed'],members=gear,field=label(pool.team,p)['field'],
                q=x['q'],e=x['e'],double=x['doubleHit'],follow=x['follow'],vape=x['vaped'],
                driver=x['personal'],full=x['full'],charges=x['charges'])


def compact(pool,g,records):
    anchor=records[0]
    test=records[1:]
    row=dict(team=pool.team.key,gold=g,seed=anchor['seed'],old=public_arm(pool,anchor,anchor),
             tests=[public_arm(pool,anchor,r) for r in test])
    if len(test)==2:
        row['step']=contrast(test[0]['values'],test[1]['values'])
        row['step']['ratio']=round(fmean(test[1]['values'])/fmean(test[0]['values'])-1,8)
    return row


def totals(points,index):
    tests=[x['tests'][index] for x in points if len(x['tests'])>index]
    changed=[r for r in tests if not r['same']]
    up=sum(t['delta']>t['half'] for t in changed)
    down=sum(t['delta']<-t['half'] for t in changed)
    return dict(count=len(tests),up=up,down=down,same=len(tests)-len(changed),
                uncertain=len(changed)-up-down,
                median=round(median(r['ratio'] for r in tests),7) if tests else None)


def extend(existing,new):
    """Preserve all earlier samples across append-only updates."""
    require(all(existing[x]==new[x] for x in ('version','engine','seedSpace','n')), 'profile changed')
    rows={(x['team'],x['gold']):x for x in new['points']}
    for d in existing['points']:
        row=rows[d['team'],d['gold']]
        require(row['seed']==d['seed'] and row['old']==d['old'] and
                row['tests'][:len(d['tests'])]==d['tests'] and
                (not d.get('step') or row['step']==d['step']), 'earlier match changed')


def run(args):
    folders=[args.root,args.tune,args.final]
    count=3 if args.final else 2
    profile=dict(version=VERSION,engine=digest(args.binary),seedSpace=SEED_SPACE,n=N)
    for i,folder in enumerate(folders[:count]):
        meta=load_latest(folder/('settings.json' if i else 'manifest.json'))
        require(meta and meta['seedSpace']==SEED_SPACE and meta['engine']==profile['engine'],'wrong simulation')
    args.out.mkdir(mode=0o700,parents=True,exist_ok=True)
    cfg=args.out/'settings.json'
    if cfg.is_file():
        require(load_latest(cfg)==profile,'changed observation')
    else:
        atomic(cfg,encode(profile))
    roster=read_catalog()
    bench=Bench(args.binary)
    items=[]
    new=Counter()
    stages=('original','tune','final')
    try:
        for key in sorted(NICOLE):
            pool=Pool(BY_KEY[key],roster)
            for g in range(pool.low,pool.high+1):
                source=[file_at(f,key,g).is_file() for f in folders[1:count]]
                require(not any(source) or source[0],'unpaired final')
                if not args.available:
                    require(all(source),'missing closed price')
                f=file_at(args.out,key,g)
                if not source[0]:
                    require(not f.exists(),'missing locked source')
                    continue
                old=inflate(f) if f.is_file() else []
                require(len(old) in (0,2,3) and len(old)<=sum(source)+1,'previous lock changed')
                rows=[]
                for i in range(1+sum(source)):
                    # A stored record is immutable. Only decode and rescore the whole
                    # upstream trial table on the first visit and for explicit audits.
                    if i<len(old) and not args.replay:
                        row=old[i]
                        require((row['version'],row['key'],row['gold'],row['seed'],row['stage'])==
                            (VERSION,key,g,seed_at(key,g),stages[i]),'bad cached match')
                    else:
                        row=lock(pool,g,stages[i],folders[i],bench,
                                 old[i] if i<len(old) else None,args.replay)
                    rows.append(row)
                    if i>=len(old):
                        new[stages[i]]+=N
                if len(old)<len(rows):
                    f.parent.mkdir(exist_ok=True)
                    store(f,rows)
                    print(int(time.time()),key,g,stages[len(rows)-1],sum(new.values()),flush=True)
                items.append(compact(pool,g,rows))
    finally:
        bench.close()
    require(items,'no finished candidates')
    counts=[totals(items,i) for i in range(2)]
    if not args.available:
        require(counts[count-2]['count']==225,'missing budgets')
    samples=sum(N*(len(v['tests'])+1) for v in items)
    weapons=sorted({b[1] for r in items for v in [r['old'],*r['tests']] for b in v['members']})
    gear={w:roster['weapons'][w]['name'] for w in weapons}
    data=dict(**profile,points=items,summary=counts,samples=samples,gear=gear,
              at=max(row['tests'][-1]['at'] for row in items))
    payload=encode([data])
    report=args.out/'progress.js'
    for file in [report]+([args.public/'kirara-120-c1-advance.js'] if args.public else []):
        if file.is_file():
            before,=load_latest(file)
            extend(before,data)
        atomic(file,payload)
        if args.public and file.parent==args.public:
            file.chmod(0o644)
        require(digest(file)==sha256(payload).hexdigest(),'failed save')
    print('checked',counts,samples,dict(new),digest(report),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('root','tune','binary','out'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--final',type=Path)
    p.add_argument('--public',type=Path)
    p.add_argument('--available',action='store_true')
    p.add_argument('--replay',type=int,default=0)
    args=p.parse_args()
    require(0<=args.replay<=N,'bad replay size')
    run(args)


if __name__=='__main__':
    main()
