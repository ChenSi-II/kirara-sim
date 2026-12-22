"""Isolate Yanfei's second E sequence in an already locked rotation.

Only the second skill branch is replaceable here. Equipment, the ally
blocks, the list of phrases, opening, absence of energy and exit policy
are all held fixed. A changed action can alter the rest of the simulation.
This offline experiment never contributes scores to the search.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import time

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast, metrics
from .discover import digest
from .duet import MIN_LENGTH, SECOND, chain
from .duet_progress import candidate
from .duet_search import file_at, run_lanes, settings, stamp, store, targets, work_at
from .engine import Bench, Score, SEED_SPACE, stable_seed
from .network import NICOLE
from .roster import BY_KEY
from .rotations import label
from .rules import DURATION, Plan, render, validate
from .run import encode, load_latest

VERSION='charge-follow-1'
LABELS=('不插第二次 E',*SECOND)


def branches(p):
    """Enumerate legal no-E and seven E continuations. Never translate a preset."""
    r=p.rotation
    if len(r)<MIN_LENGTH:
        return None,[]
    width=len(SECOND)
    active=1+(r[11]-1)%width if r[11] else 0
    mode=(r[11]-1)//width if active else 0
    out=[]
    for i in range(len(LABELS)):
        # The original policy checks the time needed for each continuation
        # before spending E. Preserve this behavior, including failed checks.
        rotation=list(r)
        rotation[11]=mode*width+i if i else 0
        if i and not active and not r[14] and len(chain(r))<3:
            rotation[14]=len(chain(r))
        out.append(p._replace(rotation=tuple(rotation)))
    require(out[active]==p and len(set(out))==len(LABELS),'missing actual branch')
    return active,out


def source(args,pool,g):
    key=pool.team.key
    if args.source=='review':
        ref=read_checkpoint(args.root,key,g,3)
        d=ref['detail']
        require((d['team'],d['phase'],d['gold'],d['n'])==(key,3,g,1024),'unfinished reference')
        p=Plan.decode(ref['plan'])
        return p,d['at'],sha256(encode([ref['plan'],d['at'],d['mean']])).hexdigest()
    return candidate(pool,g,'tune',args.tune)


def sample(pool,g,p,bench,n,seed):
    validate(p,pool.team,pool.catalog,g)
    script=render(p,pool.team,DURATION,n)
    raw=bench.run(script,n,seed,pool.team.goal,True)
    require(raw['trace']['particleCount']==19*n,'wrong particle count')
    y=raw['trace']['yanfei']
    stat=metrics(raw)
    m=Score(raw,seed).diagnostics()[0]['members'][0]
    stat.update(doubleCast=y['doubleCast'],cr=m['cr'],overflow=m['overflow'],
                normal=round(sum(v for key,v in m['sources'].items() if key.startswith('Normal')),2),
                charged=round(sum(m['sources'].get(k,0) for k in ('Charge Attack','Blazing Eye (A4)')),2))
    require(0<=stat['vaped']<=stat['follow']<=stat['doubleHit']<=stat['q'] and
            stat['doubleCast']<=stat['q'] and stat['full']<=stat['charges'],'wrong trace counts')
    return dict(script=sha256(script.encode()).hexdigest(),metrics=stat,values=raw['values'])


def seed_for(key,g,stage):
    return stable_seed(SEED_SPACE,VERSION,key,g,stage,'test')


def compare(args,pool,g,bench,update):
    k=pool.team.key
    base,at,identity=source(args,pool,g)
    validate(base,pool.team,pool.catalog,g)
    start,plans=branches(base)
    seed=seed_for(k,g,args.source)
    results=[]
    for i,p in enumerate(plans):
        results.append(sample(pool,g,p,bench,args.n,seed))
        update(i+1)
    if plans:
        fixed=results[start]['values']
        for d in results:
            d['pair']=contrast(fixed,d['values'])
    return dict(version=VERSION,team=k,gold=g,stage=args.source,completed=at,identity=identity,
                original=base,start=start,seed=seed,rows=results,n=args.n,samples=len(plans)*args.n,
                at=int(time.time()),field=label(pool.team,base)['field'])


def lane(args,jobs):
    bench=Bench(args.binary)
    cat=read_catalog()
    try:
        for k,g in jobs:
            if (args.out/'pause').is_file():
                return
            state=work_at(args.out,k,g)
            def update(i):
                stamp(state,k,g,'follow',i,len(LABELS),i,len(LABELS),i*args.n)
            update(0)
            row=compare(args,Pool(BY_KEY[k],cat),g,bench,update)
            store(file_at(args.out,k,g),row)
            stamp(state,k,g,'done',len(LABELS),len(LABELS),len(LABELS),len(LABELS),row['samples'])
            print(row['at'],k,g,row['samples'],row['start'],flush=True)
            if args.gold is not None:
                print(row['field'])
                for j,r in enumerate(row['rows']):
                    v=r['metrics']
                    a=r['pair']
                    print(j,LABELS[j],round(a['mean']),round(a['delta']),round(a['half']),
                          v['q'],v['doubleHit'],v['follow'],v['vaped'],v['charges'],v['rate'],
                          flush=True)
    finally:
        bench.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','out','binary'):
        p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--tune',type=Path)
    p.add_argument('--source',choices=('tune','review'),required=True)
    p.add_argument('--teams',default=','.join(sorted(NICOLE)))
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    p.add_argument('--gold',type=int)
    p.add_argument('--n',type=int,default=192,choices=(128,192,256,512,1024))
    args=p.parse_args()
    jobs=targets(args)
    engine=digest(args.binary)
    cfg=load_latest(args.root/'manifest.json')
    require(cfg['engine']==engine and cfg['seedSpace']==SEED_SPACE,'different benchmark')
    if args.source=='tune':
        cfg=load_latest(args.tune/'settings.json')
        require(cfg['mode']=='tune' and cfg['engine']==engine and
                cfg['seedSpace']==SEED_SPACE,'different search')
    settings(args,dict(version=VERSION,engine=engine,seedSpace=SEED_SPACE,source=args.source,
                       n=args.n,code=digest(Path(__file__))))
    run_lanes(args,jobs,lane)


if __name__=='__main__':
    main()
