"""Portable remote integration test across every ally, driver and distinct input block."""
from collections import Counter
from pathlib import Path
import argparse
import random
from concurrent.futures import ProcessPoolExecutor

from .pool import DRIVERS, Library, save, inspect
from ..live.bench import Bench, InvalidRotation
from .moves import combos, render


def run(args):
    a,k=args
    lib=Library(a.catalog)
    bench=Bench(a.binary)
    rng=random.Random(20261227)
    keys=[m for m in lib.keys if m!=k]
    rng.shuffle(keys)
    results=[]
    try:
        for j in range(max(len(keys),len(combos(k))) if a.wide else len(keys)):
            team=(k,*sorted([keys[j%len(keys)],keys[(j+1)%len(keys)],keys[(j+3)%len(keys)]]))
            pool=lib.party(team)
            for g in (4,pool.high):
                p=pool.preset(g)
                if j>=len(keys) or j%2:
                    r=tuple(rng.randrange(d) for d in pool.dims)
                    p=p._replace(rotation=(r[0],j%pool.dims[1],*r[2:]))
                pool.check(p,g)
                s=render(pool,p,1)
                try:
                    row=bench.run(s,1,4567,'',True)
                    stats=inspect(row)
                    result=dict(team=team,g=g,r=p.rotation,**stats,
                                sources=row['members'][0].get('sources'),base=not j%2 and j<len(keys))
                except InvalidRotation as exc:
                    result=dict(team=team,g=g,r=p.rotation,error=str(exc),script=s)
                results.append(result)
    finally:
        bench.close()
    save(a.out/(k+'.json.gz'),results)
    base=[r for r in results if r.get('base')]
    weights=Counter(r['error'][:100] for r in results if 'error' in r)
    print(k,len(results),len(base),sum(r['valid'] for r in base),sum(r['strict'] for r in base),
          round(sum(r['field'] for r in base)/max(1,len(base)),1),sum(weights.values()),weights.most_common(4),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--catalog',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--wide',action='store_true')
    p.add_argument('--workers',type=int,default=1)
    args=p.parse_args()
    with ProcessPoolExecutor(args.workers) as ex:
        list(ex.map(run,[(args,k) for k in DRIVERS]))
