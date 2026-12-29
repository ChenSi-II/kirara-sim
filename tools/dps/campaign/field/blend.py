"""Complementary edits in short searches.

A move only nominates a candidate. A result must come from an actual
re-simulation. Keep each individual member's gear, rolls and spend together.
"""
from itertools import combinations,islice

from ..live.rules import Plan
from .drill import patterns,coordination,fitting
from .edition import QIXUAN
from .neighborhood import capital,sections,shuffled,weave
from .propose import replace


def delta(base,p):
    """Four complete equipment slots, then eight rotation coordinates."""
    return {i:v for i,(a,v) in enumerate(zip((*base.members,*base.rotation),
                                             (*p.members,*p.rotation))) if a!=v}


def apply(base,edits):
    fields=[*base.members,*base.rotation]
    for k,x in edits.items():
        fields[k]=x
    return Plan(tuple(fields[:4]),tuple(fields[4:]))


def complementary(ordered,pivots,rng):
    """Merge disjoint, measured improvements around a common baseline.

    Each legal change is cost-neutral, so disjoint sets of changed members
    remain cost-neutral together. Treat the entire set of a member's stats
    as one indivisible slot. Crossed rotations still need simulator checks.
    """
    ranked=ordered[:30]
    emitted=set(ordered)
    for base in dict.fromkeys(pivots):
        moves=[]
        for p in ranked:
            if base==p:
                break
            d=delta(base,p)
            if d and len(d)<=5:
                moves.append(d)
        pairs=[]
        for a,b in combinations(moves[:14],2):
            if a.keys().isdisjoint(b):
                pairs.append((a,b))
        for a,b in [*pairs[:3],*shuffled(pairs[3:],rng)[:4]]:
            proposal=apply(base,{**a,**b})
            # A historical plan can leave its single level-100 slot open.
            # Two independent upgrades could otherwise fill that slot twice.
            if sum(m.level==100 for m in proposal.members)>max(1,sum(m.level==100 for m in base.members)):
                continue
            if proposal not in emitted:
                emitted.add(proposal)
                yield proposal


def changes(pool,p,g,rng):
    if g in (pool.low,pool.high):
        return
    if QIXUAN:
        from .qixuan_technique import specials
        yield from weave([specials(pool,p,g,rng),capital(pool,p,g,rng)])
    else:
        yield from capital(pool,p,g,rng)


def alternate_gear(pool,p,g,rng):
    slots=[0,*shuffled([1,2,3],rng)]
    for i in slots:
        desired=pool.roles[i]
        b=p.members[i]
        # Compare the equipment on the same action program. Short runs
        # used to exhaust their budget before reaching the gear generation.
        for aset in desired.sets[:2]:
            if aset!=b.artifact:
                yield p.change(i,artifact=aset)
        yield from islice(pool.weapons(p,g,i),2)
    yield from weave([pool.gear_moves(p,g,i) for i in slots])


def adjustments(pool,p,g,rng,raw):
    yield from pool.balance(p,g,raw['members'])
    yield from pool.redirect_excess(p,g,raw['members'])
    yield from pool.level_moves(p,g)
    yield from pool.recharge(p,g,[raw])


def modulate(pool,p,g,rng):
    if pool.dims[6]>1:
        for n in shuffled([1,-1,2,-2,6,-6,12,-12,24,-24,36,-36],rng):
            delay=p.rotation[6]+n
            if 0<=delay<pool.dims[6]:
                yield replace(p,6,delay)
    yield from sections(pool,p,g,rng,'tempo')


def vary(pool,front,g,step,rng,raw):
    """Even a single generation visits each lever, then rotate emphasis."""
    seq=[adjustments(pool,front,g,rng,raw),changes(pool,front,g,rng),
         patterns(pool,front,g,step,rng),coordination(pool,front,g,step,rng),
         alternate_gear(pool,front,g,rng),sections(pool,front,g,rng,'inputs'),
         fitting(pool,front,g,rng,raw),modulate(pool,front,g,rng)]
    if step%3==1:
        seq.extend([sections(pool,front,g,rng,'money'),sections(pool,front,g,rng,'gear')])
    elif step%3==2:
        seq.extend([sections(pool,front,g,rng,'crew'),sections(pool,front,g,rng,'driver')])
    else:
        seq.extend([sections(pool,front,g,rng,'rolls'),sections(pool,front,g,rng,'tempo')])
    yield from weave(seq)
