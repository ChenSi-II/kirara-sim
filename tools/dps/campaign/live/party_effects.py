"""Separate the effect of each actor's roll swap and the rotation.

For the 12-gold example all four changes are roll-only. Complete all 32
coalitions before attributing any part of the team gain. The outcome for
each factor is an average across all 120 orders of changing five factors.
These are independent diagnostic trials and are unavailable to the solver.
"""
import argparse
from math import comb,isclose
from pathlib import Path
from statistics import fmean
import time
import zipfile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import store
from .engine import Bench,SEED_SPACE,stable_seed
from .export import zip_write
from .played_clock import simulate
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import atomic,encode,load_latest,public

VERSION='driver-allies-1'
KEY,GOLD='oracle',12
SIZE=5
FULL=(1<<SIZE)-1
N=1024


def weights(i,size=SIZE):
    for v in range(1<<size):
        if not (v>>i)&1:
            yield v,v|(1<<i),1/(size*comb(size-1,v.bit_count()))


def substitute(a,b,mask):
    require(0<=mask<=FULL and all(x!=y and x._replace(rolls=y.rolls)==y
            for x,y in zip(a.members,b.members)) and a.rotation!=b.rotation,
            'not a four-actor roll-only comparison')
    return Plan(tuple(y if (mask>>i)&1 else x for i,(x,y) in enumerate(zip(a.members,b.members))),
                b.rotation if mask>>4 else a.rotation)


def attribute(values):
    n=len(values[0])
    require(n>=2 and len(values)==1<<SIZE and all(len(v)==n for v in values),'missing cells')
    out=[]
    for i in range(SIZE):
        pairs=list(weights(i))
        out.append([sum((values[b][j]-values[a][j])*w for a,b,w in pairs) for j in range(n)])
    require(all(isclose(sum(r[j] for r in out),values[FULL][j]-values[0][j],abs_tol=1e-6)
                for j in range(n)),'effect sum mismatch')
    return out


def compact(record,mask):
    m=record['metrics']
    v=record['visits']
    end=v[5] if len(v)>=6 else None
    return dict(mask=mask,mean=round(fmean(record['values']),3),q=m['q'],e=m['e'],
                double=m['doubleHit'],casts=m['charges'],hits=m['hits'],vape=m['success'],
                eligible=m['eligible'],charged=record['breakdown']['charged']/(N*DURATION),
                visit=end['appear'] if end else 0,arrival=end['start'] if end else 0,
                revisit=len(v),actors=record['actors'])


def report(settings,records):
    values=[r['values'] for r in records]
    summary=[compact(r,i) for i,r in enumerate(records)]
    shares=attribute(values)
    rows=[]
    for i,v in enumerate(shares):
        pairs=list(weights(i))
        avg=lambda f:sum((f(summary[b])-f(summary[a]))*w for a,b,w in pairs)
        own=[round(avg(lambda r:r['actors'][slot]['dps']),4) for slot in range(4)]
        require(abs(sum(own)-fmean(v))<.001,'actor DPS attribution mismatch')
        solo=[contrast(values[0],values[1<<i]),contrast(values[FULL-(1<<i)],values[FULL])]
        rows.append(dict(contrast([0.]*N,v),dps=own,solo=solo,
                         hits=avg(lambda r:r['hits']/N),charges=avg(lambda r:r['casts']/N),
                         vape=avg(lambda r:r['vape']/N),charged=avg(lambda r:r['charged']),
                         q=[avg(lambda r:r['actors'][slot]['q']/N) for slot in range(4)],
                         e=[avg(lambda r:r['actors'][slot]['e']/N) for slot in range(4)]))
    total=contrast(values[0],values[-1])
    require(abs(sum(x['delta'] for x in rows)-total['delta'])<.004,'reported effects')
    return dict(**settings,at=max(x['at'] for x in records),effects=rows,points=summary,
                total=total,samples=N*len(values))


def main(args):
    pool=Pool(BY_KEY[KEY],read_catalog())
    doc,=load_latest(args.clock/'clock.js')
    require(doc['engine']==digest(args.binary) and doc['sensor']==digest(args.sensor) and
            doc['seedSpace']==SEED_SPACE and doc['team']==KEY and doc['gold']==GOLD and
            (doc['first'],doc['second'])==('guided','tune'),'wrong upstream comparison')
    a,b=[Plan.decode([doc['arms'][k]['members'],doc['arms'][k]['rotation']]) for k in ('aa','bb')]
    seed=stable_seed(SEED_SPACE,VERSION,KEY,GOLD)
    cfg=dict(team=KEY,gold=GOLD,version=VERSION,engine=doc['engine'],sensor=doc['sensor'],
             model=doc['model'],seedSpace=SEED_SPACE,seed=seed,n=N,clock=digest(args.clock/'clock.js'))
    require(seed!=doc['seed'],'must be independent')
    args.out.mkdir(exist_ok=True,mode=0o700,parents=True)
    path=args.out/'settings.json'
    if path.is_file():
        require(load_latest(path)==cfg,'changed experiment')
    else:
        atomic(path,encode(cfg))
    samples=[]
    bench=Bench(args.binary)
    try:
        for i in range(1<<SIZE):
            if (args.out/'pause').exists():
                return
            plan=substitute(a,b,i)
            validate(plan,pool.team,pool.catalog,GOLD)
            f=args.out/f'{i:02}.gz'
            if not f.exists():
                store(f,simulate(args,bench,pool,GOLD,plan,seed,N))
            x=inflate(f)
            require(Plan.decode(x['plan'])==plan and x['seed']==seed and x['config']==render(plan,pool.team,DURATION,N)
                    and len(x['values'])==N and x['metrics']['charges']==x['inputs']['charge']['count']
                    and sum(y['frames'] for y in x['inputs'].values())==N*60*DURATION,'changed trial')
            n=8
            require(bench.run(render(plan,pool.team,DURATION,n),n,seed,pool.team.goal,True)['values']==x['values'][:n],
                    'replay mismatch')
            samples.append(x)
            print(int(time.time()),i,round(fmean(x['values'])),x['metrics']['hits'],flush=True)
    finally:
        bench.close()
    data=report(cfg,samples)
    target=args.out/'effects.js'
    if target.exists():
        require(encode([data])==target.read_bytes(),'previous result changed')
    else:
        public(target,data)
    if args.bundle:
        with zipfile.ZipFile(args.bundle,'x') as z:
            zip_write(z,'effects.json',encode(data))
            zip_write(z,'replay.jsonl',b'\n'.join(encode(dict(mask=i,config=r['config'],goal=pool.team.goal,
                      detail=True,n=N,seed=seed,values=r['values'])) for i,r in enumerate(samples))+b'\n')
        print('bundle',digest(args.bundle),flush=True)
    print('verified',data['samples'],digest(target),data['total'],flush=True)
    for name,x in zip((*pool.team.names,'rotation'),data['effects']):
        print(name,x['delta'],x['half'],x['dps'],round(x['hits'],3),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('binary','sensor','clock','out'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--bundle',type=Path)
    main(parser.parse_args())
