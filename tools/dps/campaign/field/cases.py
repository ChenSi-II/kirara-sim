"""Cost-preserving control builds for the four-gold comparison.

The rank of the original team plan is never affected by the holdout
performance of a control. Some rosters cannot fulfil every restriction.
"""
from collections import Counter
from itertools import islice

from ..live.rules import Plan,allocation
from ..model import require
from .moves import render


def samples(job,code,primary):
    """Keep the original sample plan for every pre-existing lock entry."""
    if primary or job.get('special',{}).get('id')==code:
        return job['n']
    if code in job.get('supplement',{}).get('ids',()):
        return job['supplement']['n']
    return job['alt_n']


def profiles(spend,rarity):
    """Same test on a search candidate and its public, audited cost vector."""
    require(len(spend)==8 and len(rarity)==4,'incomplete cost profile')
    extra=[max(0,v-1) for v in spend[::2]]
    weapons=spend[1::2]
    if not any(weapons):
        if all(v==4 for v in rarity):
            yield 'four'
        yield 'standard'
    if not any(extra):
        yield 'minimum'
    if not extra[0] and not weapons[0]:
        yield 'entry'
    if not extra[0] and weapons[0]==1:
        yield 'one'
    if not any(extra[1:]) and not any(weapons[1:]):
        yield 'carry'


def classes(pool,p):
    """Labels overlap deliberately. One build may cover several questions."""
    yield from profiles(allocation(p,pool.team.names,pool.catalog),
                        [pool.catalog['weapons'][b.weapon]['rarity'] for b in p.members])


def restricted(pool,plans,g):
    """Fit all four-star weapons together, then change each even if free.

    Spending a gold on a weapon is mandatory at some prices. Do not
    silently lower the spend just to make a filter appear to have entries.
    """
    stars=[[w for w in options if pool.catalog['weapons'][w]['rarity']==4]
           for options in pool.free]
    if not all(stars):
        return
    for p in plans:
        if any(b.weapon in pool.paid[i] for i,b in enumerate(p.members)):
            continue
        q=p
        for i,b in enumerate(p.members):
            if b.weapon not in stars[i]:
                q=pool.switch_weapon(q,g,i,stars[i][0],5)
        yield q
        for i,ws in enumerate(stars):
            for w in islice(ws,4):
                yield pool.switch_weapon(q,g,i,w,5)


def reserve(pool,ordered,limit):
    keep={}
    for p in ordered:
        for label in classes(pool,p):
            retained=keep.setdefault(label,[])
            if len(retained)<limit:
                retained.append(p)
    present={p for opts in keep.values() for p in opts}
    return [p for p in ordered if p in present]


def attach(lib,jobs,roots):
    """Include otherwise lost alternatives before validation seeds exist."""
    from .qualify import load_points
    from .race import fingerprint
    points=load_points(roots)
    coverage=Counter()
    for job in jobs:
        if job['gold']!=4:
            continue
        pool=lib.party(tuple(job['names']))
        from .pool import read
        doc=read(points[job['key'],4])
        require(doc.get('grid') and doc['gold']==4 and doc['key']==job['key']
                and 'controls' in doc,'missing control race')
        plans=job['plans']
        chosen=set()
        seen=set()
        for raw in plans:
            p=raw if isinstance(raw,Plan) else Plan.decode(raw)
            chosen.update(classes(pool,p))
            seen.add(fingerprint(render(pool,p,1)))
        for f in doc['controls']:
            if not f['stable']:
                continue
            p=Plan.decode(f['plan'])
            pool.check(p,4)
            code=fingerprint(render(pool,p,1))
            require(code==f['id'],'changed comparison plan')
            kinds=set(classes(pool,p))
            if code not in seen and not kinds<=chosen:
                plans.append(p)
                seen.add(code)
                chosen.update(kinds)
                coverage['added']+=1
        coverage['teams']+=1
        coverage.update(sorted(chosen))
    return coverage
