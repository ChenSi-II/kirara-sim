"""Deterministic input sweep at one equipped, already nominated search point.

Only the repetitive on-field templates are enumerated in full. Support
permutations, revisits, waits and character-specific timing sweeps are tested
against the incumbent, not as a Cartesian product with all those templates.
"""
from collections import Counter
from itertools import product

from ..model import require
from .moves import combos, render
from .propose import replace
from .race import BUDGETS, fingerprint


def lines(pool,p):
    k=pool.team.names[0]
    options=combos(k,p.members[0].cons>=(6 if k=='vesna' else 1))
    dims=pool.dims
    require(len(options)==dims[1],'unreachable on-field lines')
    for attack in range(dims[1]):
        yield 'driver',replace(p,1,attack)
    for order,layout in product(range(dims[0]),range(dims[5])):
        yield 'visits',replace(replace(p,0,order),5,layout)
    for i in range(2,5):
        for move in range(dims[i]):
            yield 'support',replace(p,i,move)
    for pause in range(dims[6]):
        yield 'wait',replace(p,6,pause)
    for timing in range(dims[7]):
        yield 'offset',replace(p,7,timing)

    current=options[p.rotation[1]].parameters
    if k=='mitya':
        # Compare times on both sides of beacon-use boundaries. Sample all
        # delay frames for these durations, including an unrestricted hold.
        _,count,mode=current
        ids={v.parameters:i for i,v in enumerate(options)}
        times=((0,0),(90,0),(120,11),(120,13),(120,23),(120,0),(135,0),(150,0))
        if p.members[0].cons==6:
            times=((0,0),(120,11),(150,0),(180,0),(210,0),(255,0),(300,0),(345,0))
        for duration,timing in times:
            if (duration,count,mode) not in ids:
                continue
            q=replace(replace(p,1,ids[duration,count,mode]),7,timing)
            for pause in range(dims[6]):
                yield 'beacons',replace(q,6,pause)
    elif k=='sandrone':
        # Vary just the first stop time around each held-duration template.
        # Rank the ray-count alternatives without imposing a fixed end frame.
        first,_,anchor,mode=current
        if mode not in ('held','rays'):
            first=2
            anchor='tail'
        for i,v in enumerate(options):
            a,d,b,m=v.parameters
            if m=='held' and a==first and b==anchor:
                for t in range(dims[7]):
                    yield 'rays',replace(replace(p,1,i),7,t)
    elif k=='anastasya' and p.members[0].cons==6:
        # Keep the action before the first seal separate. Test every
        # permitted position on the equal-gap line around the winning chain.
        n,left,right,tail,_=current
        for i,v in enumerate(options):
            a,b,c,d,mode=v.parameters
            if mode=='chain' and abs(n-a)<=2 and abs(b-left)+abs(c-right)<=4 and abs(d-tail)<=3:
                for t in range(dims[7]):
                    yield 'unseal',replace(replace(p,1,i),7,t)


def offer_lines(pool,g,seeds):
    require(seeds,'rehearsal needs a search plan')
    exemplar=seeds[0]
    seen={fingerprint(render(pool,p,1)) for p in seeds}
    stats=Counter()
    result=list(seeds)
    for kind,p in lines(pool,exemplar):
        pool.check(p,g)
        tag=fingerprint(render(pool,p,1))
        if tag in seen:
            continue
        seen.add(tag)
        stats[kind]+=1
        result.append(p)
    # Race.run tries every warm entry only in a guarded or drill budget.
    require(len(result)<=BUDGETS['drill'].probes,'incomplete input sweep')
    return result,dict(stats)
