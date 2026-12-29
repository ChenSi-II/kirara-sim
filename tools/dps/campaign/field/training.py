"""Learn a second generic opening for every driver, without choosing the teammates.

Use a fixed prefix of the roster screen. Estimate each action on several teams
and compare survivors on fresh teams, normalising by each team's own default
score. Only the driver's move index is transferred, never a lineup.
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import argparse
import math
import random
import time

from ..live.bench import Bench, InvalidRotation, stable_seed
from ..model import require
from .batch import digest
from .moves import render
from .pool import DRIVERS, VERSION, Library, read, save, valid_performance
from .propose import replace
from .shortlist import Bucket


def apply_opening(pool,p,g,profile):
    if str(g) in profile:
        return replace(p,1,profile[str(g)]['move'])
    item=profile['low' if g==pool.low else 'medium']
    return replace(p,1,item['move'])


def tasks(lib,k,root,n):
    buckets={i:Bucket(100) for i in range(1,5)}
    meta=read(root/'manifest.json')
    require(meta['levels'][0]=='4','need a 4-gold screening prefix')
    for i in range(n):
        f=root/k/f'{i:04d}.json.gz'
        for allies,row,*_ in read(f)['rows']:
            low=1+sum(name not in lib.free for name in allies)
            buckets[low].add(tuple(allies),tuple(row))
    for i in (2,3,1,4):
        require(sum(buckets[i].counts.values())>24,'not enough training teams')
    elected={i:list(b.elect(32)) for i,b in buckets.items()}
    return [(k,*elected[i][j]) for j in range(24) for i in (2,3,1,4)]


def learn(lib,bench,k,teams,tier):
    trials=samples=0
    errors=Counter()
    pool=lib.party(teams[0])
    remaining=list(range(pool.dims[1]))
    records=[]
    start=0
    for h,(m,keep,n) in enumerate(((3,48,1),(6,12,1),(10,4,2),(16,1,3))):
        scores={v:[] for v in remaining}
        for j in range(start,start+m):
            pool=lib.party(teams[j])
            g=pool.low if tier=='low' else 12 if tier=='medium' else int(tier)
            base=pool.preset(g,'even')
            seed=stable_seed(VERSION,'fit',k,tier,h,j)
            try:
                default=bench.run(render(pool,base,n),n,seed,'')
            except InvalidRotation as exc:
                # The reference can itself be unsafe after a boosted jump.
                # Use a fixed, legal fallback as the denominator, retaining
                # the miss as a penalty for the failed move.
                errors[str(exc)[:100]]+=1
                default=None
                for sub in range(1,min(16,pool.dims[1])):
                    try:
                        default=bench.run(render(pool,replace(base,1,sub),n),n,seed,'')
                        break
                    except InvalidRotation as retry:
                        errors[str(retry)[:100]]+=1
                require(default is not None,'missing training reference')
                if 0 in scores:
                    scores[0].append(.35)
            samples+=n
            trials+=1
            for index in remaining:
                p=replace(base,1,index)
                if index:
                    try:
                        row=bench.run(render(pool,p,n),n,seed,'')
                    except InvalidRotation as exc:
                        errors[str(exc)[:100]]+=1
                        scores[index].append(.35)
                        continue
                    samples+=n
                    trials+=1
                else:
                    if len(scores[0])>j-start:
                        continue
                    row=default
                v=.65*row['mean']/default['mean']+.35*row['members'][0]['damage']/max(default['members'][0]['damage'],1)
                if not valid_performance(row,strict=False):
                    v*=.45
                elif not valid_performance(row):
                    v*=.8
                scores[index].append(max(.2,min(v,2.5)))
        start+=m
        vote={i:sum(math.log(x) for x in arr)/m for i,arr in scores.items()}
        order=sorted(remaining,key=lambda i:(-vote[i],i))
        remaining=order[:keep]
        records.append(dict(teams=m,n=n,entrants=len(order),kept=len(remaining),
                            top=[[i,round(math.exp(vote[i]),5)] for i in order[:6]]))
    return dict(move=remaining[0],rounds=records,trials=trials,samples=samples,errors=dict(errors))


def training_rosters(doc,k):
    """A fixed split by minimum cost for the four-gold survey.

    Choose actions on the directed shortlist without consulting scores.
    No team can appear twice in the fitting and elimination rounds.
    """
    groups={}
    rng=random.Random(stable_seed(VERSION,'training-rosters',k))
    for row in doc['teams'].values():
        if row['names'][0]==k:
            groups.setdefault(row['low'],[]).append(tuple(row['names']))
    for rows in groups.values():
        rng.shuffle(rows)
    chosen=[]
    while any(groups.values()) and len(chosen)<48:
        for tier in sorted(groups):
            if groups[tier]:
                chosen.append(groups[tier].pop())
    require(len(set(chosen))==len(chosen)>=35,'insufficient driver training teams')
    return chosen


def fit(args,k):
    lib=Library(args.catalog)
    teams=(training_rosters(read(args.source),k) if args.four else tasks(lib,k,args.source,args.chunks))
    result={}
    bench=Bench(args.binary)
    try:
        for mode in (('4',) if args.four else ('low','medium')):
            best=learn(lib,bench,k,teams,mode)
            result[mode]=best
            print(k,mode,best['move'],best['samples'],best['rounds'][-1]['top'][0],
                  sum(best['errors'].values()),flush=True)
    finally:
        bench.close()
    return k,result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('binary','catalog','source','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--workers',type=int,default=1)
    ap.add_argument('--chunks',type=int,default=32)
    ap.add_argument('--four',action='store_true',help='learn at 4 gold from a fixed roster list')
    args=ap.parse_args()
    before=time.monotonic()
    with ProcessPoolExecutor(args.workers) as ex:
        drivers=dict(ex.map(partial(fit,args),DRIVERS))
    save(args.out,dict(drivers=drivers,engine=digest(args.binary),catalog=digest(args.catalog),
                       source=digest(args.source if args.four else args.source/'manifest.json'),
                       chunks=args.chunks,version=VERSION))
    print('finished',round(time.monotonic()-before,1),flush=True)
