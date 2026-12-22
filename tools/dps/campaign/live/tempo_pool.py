"""Whole-team proposals around a measured reference, at exactly one price."""
from itertools import islice
from random import Random

from ..model import require
from .duet_search import change,extend,script_id
from .duet_tune import leaders,perturb,typical,unique
from .rules import DURATION,Plan,allocation,freeze,render,valid_rolls,validate
from .search import interleave
from .sense_frontier import candidates,shift
from .tempo_features import time_moves


def recharge_axis(p,g,slot):
    """Try gaining and refunding ER even when all planned Qs succeeded."""
    b=p.members[slot]
    source=dict(b.rolls)
    for distance in (1,2,3,4,5,6):
        for other in ('atk%','hp%','em','cd','cr','def%'):
            if other not in source:
                continue
            for a,z in (('er',other),(other,'er')):
                new=source.copy()
                if new.get(a,0)<distance:
                    continue
                new[a]-=distance
                new[z]=new.get(z,0)+distance
                rolls=freeze(new)
                if valid_rolls(b.mains,rolls,g):
                    yield p.change(slot,rolls=rolls)


def cycle(p,g,obs):
    # Optimize the time spent preparing skills, not just burst count.
    # Preserve one allocation for each ally, even the smallest damage owner.
    order=sorted(range(4),key=lambda i:-(abs(obs.actors[i].slopes[6][1])+.001*obs.actors[i].row['q']))
    options=list(interleave(recharge_axis(p,g,i) for i in order))
    yield from options
    # Small crit exchanges can move the ER threshold by changing the timing
    # of a crit-based energy proc. Observe the combined change explicitly.
    for q in options:
        for i,(old,b) in enumerate(zip(p.members,q.members)):
            if b==old:
                continue
            for a,z in (('cd','cr'),('cr','cd')):
                if z in dict(b.rolls):
                    m=shift(b,g,a,z,1)
                    if m:
                        yield q.change(i,rolls=m.rolls)


def gear_and_moves(pool,g,ctx,clock,donors,rng,size):
    p=ctx.plan
    parents=unique([p,*donors[:28]])
    gear=candidates(pool,g,ctx,parents,rng,max(1024,size//3))
    times=unique(islice(time_moves(p,clock,rng),192))
    axes=unique(islice(cycle(p,g,ctx),256))
    actions=unique([p,*times,*parents])
    def paired():
        for i in range(size*5):
            q=rng.choice(axes if axes and i%5==0 else gear)
            other=rng.choice(actions)
            if i%3:
                other=change(pool,extend(q,other,rng),extend(q,rng.choice(actions),rng),rng)
            yield Plan(q.members,other.rotation)
    def tweaks():
        for rec in parents:
            probes=typical(pool,g,rec,rng)
            yield from islice(probes,36)
    yield from interleave((times,axes,gear[1:],paired(),tweaks(),perturb(pool,g,parents[:12],parents,rng)))


def proposals(pool,g,ctx,clock,parents,seed,size,avoid=()):
    """Build a bank of distinct encoded plans. Apply unique_scripts before evaluation."""
    rng=Random(seed)
    q=ctx.plan
    known=set(avoid)
    wanted=[]
    stream=gear_and_moves(pool,g,ctx,clock,parents,rng,size)
    for p in islice(stream,size*60):
        if p in known:
            continue
        known.add(p)
        validate(p,pool.team,pool.catalog,g)
        if p!=q:
            wanted.append(p)
        if len(wanted)>=size:
            break
    require(len(wanted)==size,'insufficient moves')
    return wanted


def unique_scripts(pool,rows,limit,avoid=()):
    picked=[]
    scripts=set(avoid)
    for p in rows:
        fp=script_id(render(p,pool.team,DURATION,1))
        if fp in scripts:
            continue
        scripts.add(fp)
        picked.append(p)
        if len(picked)==limit:
            break
    require(len(picked)==limit,'too many synonymous scripts')
    return picked


def ranked(pool,rows,scores,n):
    """Deduplication and the same diversification for all trained methods."""
    import numpy as np
    require(len(rows)==scores.shape[1] and 1<=n<=len(rows),'ranking inputs')
    mean=scores.mean(0)
    choices=[rows[j] for j in np.argsort(-mean,kind='stable')]
    seen=dict.fromkeys(choices[:max(1,n*3//4)])
    streams=(leaders(choices,lambda p:(p.members[0].weapon,allocation(p,pool.team.names,pool.catalog)),n),
             leaders(choices,lambda p:(p.rotation[0],p.rotation[4],p.rotation[6:] and p.rotation[6],len(p.rotation)),n),
             leaders(choices,lambda p:tuple(dict(b.rolls).get('er',0) for b in p.members),n),
             choices)
    if len(seen)<n:
        for q in interleave(streams):
            seen[q]=None
            if len(seen)>=n:
                break
    require(len(seen)==n,'ranked shortlist')
    return list(seen)
