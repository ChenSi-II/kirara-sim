"""Compose actions, energy support and gear jointly, without saved incumbents.

The only external inputs for a benchmark deep round are its team's current
short and wide search. No historical team solution, table or estimator.
"""
from functools import lru_cache
from itertools import islice

from .duet_search import make, extend, change
from .party_deep import mutate
from .party_gear import build
from .party_strings import portable
from .rotations import support
from .rules import Plan, allocation


@lru_cache(2048)
def menus(n,b,limit):
    # Classify actual generated blocks rather than assuming the position
    # of a particular ally or action. Not all kits have all three modes.
    shortest=[]
    receive=[]
    energy=[]
    for v in range(limit):
        lines=support(n,b,v,4,'')
        text=' '.join(lines)
        if 'burst;' not in text and 'skill' in text:
            shortest.append((len(text),v))
        if 'energymax' in text:
            receive.append(v)
        if 'burst;' in text and 'skill' in text:
            energy.append(v)
    return (min(shortest)[1] if shortest else None,tuple(receive),tuple(energy))


def shuffle_supports(pool,p,rng,mode=None,order=None):
    gold=sum(allocation(p,pool.team.names,pool.catalog))
    # Change support order, their cost-free battery choices and Q policy
    # in a single proposal. Real readiness and collection govern activation.
    r=list(p.rotation)
    mode=rng.randrange(6) if mode is None else mode
    r[0]=rng.randrange(6) if order is None else order
    for i,b in enumerate(p.members[1:],1):
        n=pool.team.names[i]
        x=pool.catalog['characters'][n]
        limit=pool.dims[i+1]
        quick,receive,both=menus(n,b,limit)
        want_q=(x['hits'][0]=='爆' or x['app']>=2 or quick is None)
        favor_q=mode in (0,1,2) and want_q
        if mode<3 and quick is not None and not want_q:
            r[i+1]=quick
        elif favor_q and receive and (mode!=2 or rng.random()<.5):
            r[i+1]=rng.choice(receive)
        elif mode in (2,3) and both:
            r[i+1]=rng.choice(both)
        elif mode==4 or (mode!=5 and rng.random()<.55):
            r[i+1]=rng.randrange(limit)
        if b.weapon not in pool.free[i]:
            continue
        fav=next((w for w in pool.free[i] if w.startswith('favonius')),None)
        if fav and ((mode in (0,2) and want_q) or mode==1 or rng.random()<.3):
            p=pool.switch_weapon(p,gold,i,fav,5)
        elif mode!=5 and rng.random()<.32:
            w=rng.choice(pool.free[i])
            p=pool.switch_weapon(p,gold,i,w,pool.free_rank(w))
    if len(r)>6:
        r[12]=0 if mode<=1 or rng.random()<.45 else rng.randrange(10)
        r[13]=rng.randrange(8) if pool.dims[-1]>1 and rng.random()<.4 else 0
    return p._replace(rotation=tuple(r))


def fresh(pool,p,rng):
    # A mix of repeated and heterogeneous phrases, with/without a second
    # skill. Include airborne cancels, energy bridges, seal and aura checks.
    proto=extend(p,p,rng)
    r=list(proto.rotation)
    length=rng.choice((3,4,5,6,6,7,7,8,8,9,9,10,10))
    first=rng.choice((0,1,2,6,7,7,9,10,12,14,14,15))
    third=(7,7,7,14,17,18,20,22,23,31)
    motif=rng.choice((*third,first,first,first))
    body=[first]+[motif if rng.random()<.65 else rng.randrange(32) for _ in range(length-1)]
    if length>=5 and rng.random()<.55:
        body[-1]=rng.choice((0,3,12,15,24,27,28,29,31))
    end=rng.choice((0,1,2,3,6,7,7,8,11,14,14,15,16,18,21,21))
    where=rng.choice((0,0,length,rng.randint(3,length)))
    gate=rng.choice((0,1,2,3,3,4))
    return portable(pool.team,make(p,r,rng.randrange(16),gate,body,end,where,rng.randrange(6),
                                   rng.choice((0,1,2,3,5,6,7,9,12,14,15)),rng.randint(1,5),rng.randrange(6)))


def exchange(pool,p,q,rng):
    # Whole gear and rotation blocks cross even when parents invested
    # differently. Partial swaps require the exact same price at the slot.
    if rng.random()<.35:
        return Plan(p.members,q.rotation)
    a,b=(allocation(v,pool.team.names,pool.catalog) for v in (p,q))
    members=list(p.members)
    for i,x in enumerate(q.members):
        if rng.random()<.5:
            if a[i*2:i*2+2]==b[i*2:i*2+2]:
                members[i]=x
            else:
                members[i]=members[i]._replace(mains=x.mains,rolls=x.rolls,artifact=x.artifact)
    rotation=p.rotation
    if rng.random()<.65:
        rotation=(*q.rotation[:1],p.rotation[1],*q.rotation[2:5],*p.rotation[5:])
    return Plan(tuple(members),rotation)


def gear(pool,p,s,opts,rng):
    gold=sum(opts[0])
    i=rng.choice((0,0,0,1,2,3))
    mode=rng.randrange(10)
    if mode<2:
        cand=list(pool.balance(p,gold,s.observations))+list(pool.redirect_excess(p,gold,s.observations))
    elif mode<4:
        cand=list(pool.gear_moves(p,gold,i))
    elif mode<6:
        cand=list(pool.shifts(p,gold,i,rng.choice((1,2,3,4,6))))
    elif mode==6:
        cand=list(pool.recharge(p,gold,s.samples))
    elif mode==7:
        cand=list(islice(pool.transfer(p,gold,rng),16))
    elif mode==8:
        b=p.members[i]
        m,r=pool.gear(i,gold,b.weapon,b.artifact,rng.choice(pool.roles[i].mains),rng.randint(-5,5))
        return p.change(i,mains=m,rolls=r)
    else:
        cand=list(pool.weapons(p,gold,i))
    return rng.choice(cand) if cand else p


def child(pool,elites,opts,rng):
    p,s=elites[0] if rng.random()<.37 else rng.choice(elites)
    q=rng.choice(elites)[0]
    k=rng.randrange(100)
    if k<15:
        return gear(pool,p,s,opts,rng),'gear'
    if k<27:
        return exchange(pool,p,q,rng),'exchange'
    if k<51:
        a=change(pool,extend(p,p,rng),extend(q,q,rng),rng)
        if rng.random()<.22:
            a=gear(pool,a,s,opts,rng)
        return portable(pool.team,a),'edit'
    if k<63:
        return shuffle_supports(pool,p,rng),'support'
    if k<72:
        return fresh(pool,p,rng),'string'
    if k<77:
        return portable(pool.team,mutate(pool,p,s,sum(opts[0]),opts,rng)),'original'
    if k<83:
        p=build(pool,rng.choice(opts),rng)._replace(rotation=p.rotation)
    a=shuffle_supports(pool,p,rng)
    if k<94:
        return fresh(pool,a,rng),'couple'
    return portable(pool.team,change(pool,extend(a,a,rng),extend(q,q,rng),rng)),'joint'
