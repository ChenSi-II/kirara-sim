"""Whole-build moves and refreshable measurements for a live frontier.

A change of catalyst can require a different circlet, roll split, set and
energy plan. Generate coherent tuples before spending the pilot. Raw score
of the winner or of the next point is never passed to a predictor.
"""
from itertools import islice

from ..model import ROLL,require
from .duet_tune import build_child,leaders
from .engine import SEED_SPACE,stable_seed
from .perception import profile_run,check_profile,compact,probes,token
from .perception_features import describe,vector
from .controls import contrast
from .rules import DURATION,Plan,allocation,freeze,render,valid_rolls,validate
from .sense_corpus import local
from .sense_features import Party
from .sense_sheet import panel

VERSION='combat-guided-1'
OBSERVE=8


def key_seed(mode,k,g,round_id):
    return stable_seed(SEED_SPACE,VERSION,mode,k,g,round_id,'measurements')


def refresh(model,bench,sensor,pool,g,p,mode,j,n=OBSERVE):
    """Read the current rotation after movement across the initial frontier."""
    validate(p,pool.team,pool.catalog,g)
    script=render(p,pool.team,DURATION,n)
    seed=key_seed(mode,pool.team.key,g,j)
    ref=bench.run(script,n,seed,pool.team.goal,True)
    seen=profile_run(sensor,script,n,seed,pool.team.goal)
    check_profile(seen,ref,pool.team)
    base=compact(ref)
    ms=describe(seen)
    responses=[]
    for i,group,stat,step,s in probes(pool.team,p,script,pool.catalog,g,n,False):
        alt=compact(bench.run(s,n,seed,pool.team.goal,True))
        values=contrast(base['values'],alt['values'])
        responses.append(dict(slot=i,group=group,stat=stat,step=step,key=token(s),
                effects=[(y-x)/ref['mean'] for x,y in zip(base['members'],alt['members'])],
                bursts=[y-x for x,y in zip(base['bursts'],alt['bursts'])],
                spread=values['half']/ref['mean']))
    record=dict(n=n,seed=seed,epoch=j,plan=p,script=token(script),probes=responses,
                samples=(1+len(responses))*n,actors=ms,vectors=[vector(m) for m in ms])
    return Party(pool.team,p,record,model.panels),record


def shift(b,g,source,target,size):
    r=dict(b.rolls)
    if r.get(source,0)<=size or size<=0:
        return None
    r[source]-=size
    r[target]=r.get(target,0)+size
    key=freeze(r)
    if valid_rolls(b.mains,key,g):
        return b._replace(rolls=key)


def crit_options(actor,b,g):
    """Use the observed dominant damage family, not a character CR rule."""
    r=dict(b.rolls)
    if not r.get('cd') or not r.get('cr'):
        return
    same=panel(actor.stats,actor.name,b)
    old=actor.base
    kinds=actor.row['groups']
    if not kinds:
        return
    chosen=max(kinds.values(),key=lambda x:x['dps']*x['critShare'])
    dr=same.get('cr',0)-old.get('cr',0)
    dd=same.get('cd',0)-old.get('cd',0)
    tested=set()
    for origin in (chosen,actor.row['total']):
        if not origin['critShare']:
            continue
        effective=origin['cr']+dr
        aim=min(1.,.50*effective+.25*(origin['cd']+dd))
        for value in (aim,.99):
            change=round((value-effective)/ROLL['cr'])
            direction=('cd','cr') if change>0 else ('cr','cd')
            for n in range(min(abs(change),r[direction[0]]-1),0,-1):
                candidate=shift(b,g,*direction,n)
                if candidate is not None:
                    if candidate not in tested and candidate!=b:
                        tested.add(candidate)
                        yield candidate
                    break


def adjacent(actor,b,g):
    yield b
    if 'cr' in dict(b.rolls):
        yield from crit_options(actor,b,g)
    stats=dict(b.rolls)
    for first in ('atk%','hp%','em'):
        if first in stats:
            for second in ('er','em','atk%'):
                if first==second or second not in stats:
                    continue
                for n in (1,2):
                    result=shift(b,g,first,second,n)
                    if result:
                        yield result


def wardrobe(pool,g,i,ctx,rng):
    """Cross a weapon switch with sets, main stats and redistributed rolls."""
    p=ctx.plan
    actor=ctx.actors[i]
    b=p.members[i]
    role=pool.roles[i]
    group=pool.paid[i] if b.weapon in pool.paid[i] else pool.free[i]
    from .search import interleave
    packs=[]
    for w in group:
        trials=[(w,s,c) for s in role.sets for c in role.mains]
        rng.shuffle(trials)
        packs.append(trials)
    rng.shuffle(packs)
    choices=interleave(packs)
    for w,s,code in choices:
        rank=b.refine if w in pool.paid[i] else pool.free_rank(w)
        mains,rolls=pool.gear(i,g,w,s,code,0)
        q=b._replace(weapon=w,refine=rank,artifact=s,mains=mains,rolls=rolls)
        for alt in dict.fromkeys((rolls,b.rolls)):
            if not valid_rolls(mains,alt,g):
                continue
            changed=q._replace(rolls=alt)
            for x in adjacent(actor,changed,g):
                yield p.change(i,**x._asdict())


def axes(ctx):
    """Damage participation and changes to allies both merit search."""
    return sorted(range(4),key=lambda i:-(ctx.actors[i].row['share']+
                   sum(abs(b) for _,b in ctx.actors[i].slopes)*4))


def candidates(pool,g,ctx,donors,rng,size):
    p=ctx.plan
    order=axes(ctx)
    options=dict.fromkeys([p,*[Plan(q.members,p.rotation) for q in donors[:24]]])
    # Leave space for all four members, plus joint payouts and crossovers.
    for i in order:
        cap=max(48,int(size*(.30 if i==order[0] else .09)))
        options.update(dict.fromkeys(islice(wardrobe(pool,g,i,ctx,rng),cap)))
    options.update(dict.fromkeys(islice(local(pool,g,p,rng),min(200,size//9))))
    recent=list(options)
    for turn in range(size*12):
        if len(options)>=size:
            break
        parent=p if turn%3==0 else rng.choice(recent)
        other=rng.choice(donors if turn%5==0 else recent)
        if turn%15==1:
            parent=pool.seed(g,rng)
        q=build_child(pool,g,parent,other,rng)
        # Transfer a whole artifact build as well as the existing crossover.
        if turn%5==3:
            i=rng.choice(order)
            gear=other.members[i]
            q=q.change(i,mains=gear.mains,rolls=gear.rolls,artifact=gear.artifact)
        options[Plan(q.members,p.rotation)]=None
    result=list(options)[:size]
    require(len(result)==size and len(set(result))==size,'insufficient build candidates')
    for q in result:
        validate(q,pool.team,pool.catalog,g)
    return result


def order_candidates(pool,ctx,rows,pred,n):
    """Blind and combat-aware scores receive independent representation."""
    import numpy as np
    from .search import interleave
    estimates=pred['sense']
    base=pred['sheet'].mean(0)
    score=estimates.mean(0)
    group=axes(ctx)[0]
    spread=estimates.std(0)
    def sorted_by(y):
        return [rows[j] for j in np.argsort(-y,kind='stable') if j!=0]
    ranked=sorted_by(score)
    broad=sorted_by(score+.80*spread)
    sheet=sorted_by(base)
    keys=[lambda p:allocation(p,pool.team.names,pool.catalog),
          lambda p:(p.members[group].weapon,p.members[group].artifact),
          lambda p:tuple(b.weapon for b in p.members),
          lambda p:tuple(b.artifact for b in p.members)]
    chosen=dict.fromkeys(ranked[:max(1,n//4)])
    streams=[iter(broad),iter(sheet),iter(ranked),*[leaders(ranked,key,max(4,n//5)) for key in keys]]
    for q in interleave(streams):
        chosen[q]=None
        if len(chosen)>=n:
            break
    require(len(chosen)==n,'insufficient ranked builds')
    return list(chosen)
