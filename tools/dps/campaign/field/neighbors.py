"""Enumerate every single teammate substitution around leaders, then race the changes.

Keep separate anchors for low investment, 4 gold, intermediate prices and
full equipment. No chosen name, element, score or skill string is an input.
"""
import argparse
from collections import Counter
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from .pool import DRIVERS, Library, read, save
from .propose import transplant
from .qualify import load_points, rankings


def entrants(roster,groups,driver,mode,count):
    groups_for_mode={k:v for (d,low,m),rows in groups.items() if d==driver and m==mode for k,v in rows.items()}
    ordered=sorted(groups_for_mode,key=lambda k:(groups_for_mode[k][2],groups_for_mode[k][0],k),reverse=True)
    personal=sorted(groups_for_mode,key=lambda k:(groups_for_mode[k][2],groups_for_mode[k][1],k),reverse=True)
    result=ordered[:count]
    if personal:
        result.append(personal[0])
    if mode in ('low','full'):
        for tier in range(1,5):
            keys=[k for k in ordered if roster[k]['low']==tier]
            if keys:
                result.append(keys[0])
    return list(dict.fromkeys(result))


def expand(lib,points,modes,count,exclude_tested):
    roster,groups=rankings(lib,points)
    jobs={}
    origins=Counter()
    for k in DRIVERS:
        for mode in modes:
            for rank,key in enumerate(entrants(roster,groups,k,mode,count)):
                row=roster[key]
                names=row['names']
                price=row[mode if mode=='low' else 'high'] if mode in ('full','low') else int(mode)
                main=read(points[key,price])
                chosen=Plan.decode(main['finalists'][0]['plan'])
                for i in range(1,4):
                    for newcomer in lib.keys:
                        if newcomer in names:
                            continue
                        allies=list(names[1:])
                        allies[i-1]=newcomer
                        pool=lib.party((k,*sorted(allies)))
                        g=pool.high if mode=='full' else pool.low if mode=='low' else price
                        if not pool.low<=g<=pool.high or exclude_tested and (pool.team.key,g) in points:
                            continue
                        ident=pool.team.key,g
                        item=jobs.setdefault(ident,dict(names=pool.team.names,key=pool.team.key,gold=g,
                                                        seeds=[],sources=[],protect=1))
                        if len(item['seeds'])>=5:
                            continue
                        rng=random.Random(stable_seed('swap',key,price,i,newcomer))
                        p=transplant(pool,names,chosen,g)
                        pool.check(p,g)
                        item['seeds'].append(p)
                        item['sources'].append([key,price])
                        origins[k]+=1
                        if rank<2:
                            q=transplant(pool,names,chosen,g,rng)
                            if q!=p:
                                pool.check(q,g)
                                item['seeds'].append(q)
    print('substitutions',origins,'unique',len(jobs),flush=True)
    return list(jobs.values())


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('roots',type=Path,nargs='+')
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--modes',type=lambda s:s.split(','),default=['1','4','12','full'])
    ap.add_argument('--per-mode',type=int,default=2)
    ap.add_argument('--repeat',action='store_true')
    args=ap.parse_args()
    jobs=expand(Library(args.catalog),load_points(args.roots),args.modes,args.per_mode,not args.repeat)
    save(args.out,dict(jobs=jobs))
