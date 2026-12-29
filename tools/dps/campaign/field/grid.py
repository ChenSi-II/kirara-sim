"""One-factor-at-a-time checks on nominated builds, plus joint refinements.

At four gold and below, enumerate all legal splits among constellation and
refinement spend for a party. Weapon and artifact type, input choices and
first-channel timings get their own sweeps. This is not a Cartesian product.
"""
import argparse
from collections import Counter
from itertools import combinations_with_replacement,islice
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import Plan,allocation
from ..model import require
from .batch import digest,pack
from .edition import QIXUAN,VERSION
from .ladder import peer_availability
from .moves import render
from .neighborhood import equipment,reprice
from .personal import check_inputs
from .pool import Library,save,read
from .race import fingerprint
from .refine import assemble,leaders,record_points
from .rehearse import lines


def splits(pool,g):
    """Eight axes: four non-free constellation increments then four ranks."""
    spare=g-pool.low
    require(0<=spare<=4,'allocation enumeration only for low spending')
    limits=[6-f if x else 0 for x,f in zip(pool.chars,pool.free_c1)]+[5]*4
    axes=[i for i,c in enumerate(limits) if c]
    for choice in combinations_with_replacement(axes,spare):
        want=tuple(choice.count(i) for i in range(8))
        if all(a<=b for a,b in zip(want,limits)):
            yield want


def offers(pool,p,g,rng):
    for kind,q in lines(pool,p):
        yield kind,q
    for kind,q in equipment(pool,p,g,rng):
        yield kind,q
    if g<=4:
        plans=[reprice(pool,p,g,share) for share in splits(pool,g)]
        for q in plans:
            yield 'split',q
        from .cases import restricted
        for q in restricted(pool,plans,g):
            yield 'fourstar',q
        for i,b in enumerate(p.members):
            paid=b.weapon in pool.paid[i]
            other=[q for q in plans if (q.members[i].weapon in pool.paid[i])!=paid]
            if other:
                # Fund the weapon with the smallest edit to the current
                # allocation. Recheck all its same-class competitors.
                def distance(q):
                    cost=allocation(q,pool.team.names,pool.catalog)
                    base=allocation(p,pool.team.names,pool.catalog)
                    return sum(abs(a-b) for a,b in zip(cost,base)),cost
                sample=min(other,key=distance)
                for q in pool.weapons(sample,g,i):
                    yield 'swap-price',q
    if QIXUAN:
        from .qixuan_technique import specials,visits
        for q in specials(pool,p,g,rng):
            yield 'breakpoint',q
        for q in islice(visits(pool,p,g,rng),120):
            yield 'synced',q


def sweep(pool,g,parents):
    require(parents,'missing current champion')
    selected={}
    counters=Counter()
    def add(kind,p):
        pool.check(p,g)
        identity=fingerprint(render(pool,p,1))
        if identity not in selected:
            selected[identity]=p
            counters[kind]+=1
    for q in parents:
        add('parent',q)
    rng=random.Random(stable_seed('grid',VERSION,pool.team.key,g))
    for label,q in offers(pool,parents[0],g,rng):
        add(label,q)
    total=len(selected)
    require(0<total<=6000,'grid too large')
    if g<=4:
        expected=len(list(splits(pool,g)))
        distinct=len({allocation(p,pool.team.names,pool.catalog) for p in selected.values()})
        require(expected==distinct,'missed a spending allocation')
        counters['allocations']=distinct
    return list(selected.values()),dict(counters,total=total)


def prepare(lib,teams,roots,levels):
    histories=record_points(teams,roots)
    grouped=peer_availability({key:files[-1] for key,files in histories.items()})
    for key,t in sorted(teams.items()):
        pool=lib.party(tuple(t['names']))
        for g in levels:
            if not pool.low<=g<=pool.high:
                continue
            require((key,g) in histories,'missing current comparison point')
            parents,protect=assemble(pool,g,histories,grouped,4,retain=True)
            seeds,stats=sweep(pool,g,parents)
            yield pack(dict(key=key,names=pool.team.names,gold=g,seeds=seeds,protect=protect,
                            retain=True,grid=stats,budget='grid'))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sources',nargs='+',type=Path)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--teams',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--levels',type=lambda s:list(map(int,s.split(','))),default=[4])
    a=ap.parse_args()
    check_inputs(a.sources,a.catalog)
    teams=read(a.teams)['teams']
    jobs=[]
    stats=Counter()
    for j in prepare(Library(a.catalog),teams,a.sources,a.levels):
        jobs.append(j)
        stats.update(j['grid'])
        if len(jobs)%25==0:
            print(len(jobs),dict(stats),flush=True)
    print('grid',len(jobs),'largest',max(j['grid']['total'] for j in jobs),dict(stats),flush=True)
    save(a.out,dict(teams=teams,jobs=jobs,inputs=[digest(v/'manifest.json') for v in a.sources]))


if __name__=='__main__':
    main()
