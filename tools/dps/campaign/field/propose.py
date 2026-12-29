"""Generate complete, price-preserving plans. No historical lineups or scores."""
from itertools import islice

from ..live.rules import Plan, cost, weapon_cost
from ..model import require
from .moves import ORDERS, variants
from .edition import QIXUAN


def replace(p, index, value):
    return p._replace(rotation=p.rotation[:index]+(value,)+p.rotation[index+1:])


def preferred(pool,i,paid):
    prior=pool.lib.priors[pool.team.names[i]].weapons
    return [w for w in prior if bool(weapon_cost(w,pool.catalog))==paid]


def draws(pool,p,i,rng,*,prior=False):
    b=p.members[i]
    paid=b.weapon in pool.paid[i]
    source=preferred(pool,i,paid) if prior else pool.paid[i] if paid else pool.free[i]
    return rng.choice(source)


def rearrange(pool,plan,g,rng,steps):
    """Move paid copies between axes, retaining the good rolls of both slots."""
    p=plan
    if g==pool.low or g==pool.high:
        return p
    for _ in range(steps):
        lost=list(pool.step(p,g,-1))
        if not lost:
            break
        base=rng.choice(lost)
        gained=[q for q in pool.step(base,g,1) if q!=p]
        if not gained:
            break
        p=rng.choice(gained)
        if rng.random()<.4:
            for i,(b,a) in enumerate(zip(base.members,p.members)):
                if b.weapon!=a.weapon:
                    w=draws(pool,p,i,rng,prior=rng.random()<.75)
                    p=pool.switch_weapon(p,g,i,w,a.refine)
    return p


def resize(pool,p,g,rng=None):
    """Lift/downgrade directly to another budget, including 8/12/16 crossings."""
    now=cost(p,pool.team.names,pool.catalog)
    gap=g-now
    if g>=12>now:
        p=pool.tier(p,12)
    p=pool.tier(p,g)
    if not gap:
        return p
    order=[0,4,1,2,3,5,6,7]
    if gap<0:
        order.reverse()
    if rng:
        rng.shuffle(order)
    for axis in order:
        i=axis%4
        b=p.members[i]
        if axis<4:
            if not pool.chars[i]:
                continue
            # A legal legacy C0 on a discounted character already costs
            # as much as C1. Adding a paid copy must reach C2.
            previous=max(pool.free_c1[i],b.cons)
            value=max(pool.free_c1[i],min(6,previous+gap))
            gap-=value-previous
            p=p.change(i,cons=value)
        else:
            paid=b.weapon in pool.paid[i]
            n=b.refine if paid else 0
            value=max(0,min(5,n+gap))
            if n==value:
                continue
            gap-=value-n
            if value and paid:
                p=p.change(i,refine=value)
            else:
                ws=preferred(pool,i,bool(value))
                w=rng.choice(ws) if rng else ws[0]
                p=pool.switch_weapon(p,g,i,w,value or pool.free_rank(w))
        if not gap:
            break
    require(gap==0,'cannot reach target')
    return p


def transplant(pool,names,plan,g,rng=None):
    """Carry a policy across one or more roster changes by character identity."""
    mapping={j:pool.team.names.index(n) for j,n in enumerate(names) if n in pool.team.names}
    require(mapping[0]==0,'transfer must preserve the driver')
    removed=[j for j in range(1,4) if j not in mapping]
    added=[i for i in range(1,4) if i not in mapping.values()]
    spans=dict(mapping)
    spans.update(zip(removed,added))
    stub=pool.preset(g)
    members=list(stub.members)
    r=list(plan.rotation)
    for old,new in spans.items():
        if old in mapping:
            members[new]=plan.members[old]
        if old:
            r[new+1]=plan.rotation[old+1] if old in mapping else 0
    r[0]=ORDERS.index(tuple(spans[j] for j in ORDERS[r[0]]))
    if QIXUAN:
        r[7]=sum(1<<(i-1) for j,i in spans.items() if j and plan.rotation[7] & (1<<(j-1)))%pool.dims[7]
    for first in (1,5,8,13,16,19):
        if first<=r[5]<=first+2:
            r[5]=first-1+spans[r[5]-first+1]
            break
    return resize(pool,Plan(tuple(members),tuple(r)),g,rng)


def cross(pool,a,b,g,rng):
    """Inherit investments intact or mix entire character builds and repair price."""
    r=tuple(rng.choice((x,y)) for x,y in zip(a.rotation,b.rotation))
    m=list(a.members)
    intact=rng.random()<.45
    for i,y in enumerate(b.members):
        if rng.random()<.5:
            continue
        if intact:
            x=m[i]
            same=(x.weapon in pool.paid[i])==(y.weapon in pool.paid[i])
            m[i]=x._replace(artifact=y.artifact,rolls=y.rolls,mains=y.mains,
                        weapon=y.weapon if same else x.weapon,
                        refine=y.refine if same and x.weapon in pool.free[i] else x.refine)
        else:
            m[i]=y
    return resize(pool,Plan(tuple(m),r),g,rng)


def alternate(pool,p,g,i,rng):
    b=p.members[i]
    w=draws(pool,p,i,rng,prior=rng.random()<.8)
    return pool.switch_weapon(p,g,i,w,b.refine if w in pool.paid[i] else pool.free_rank(w))


def random_start(pool,g,rng):
    p=pool.preset(g,rng.choice(('carry','even','weapon','allies','random','random')),rng)
    r=list(p.rotation)
    r[:2]=[rng.randrange(d) for d in pool.dims[:2]]
    for i in range(4):
        if i and rng.random()<.48:
            r[i+1]=rng.randrange(pool.dims[i+1])
        if rng.random()<.32:
            p=alternate(pool,p,g,i,rng)
        if rng.random()<.22:
            b=p.members[i]
            aset=rng.choice(pool.roles[i].sets)
            code=rng.choice(pool.roles[i].mains)
            mains,rolls=pool.gear(i,g,b.weapon,aset,code)
            p=p.change(i,artifact=aset,mains=mains,rolls=rolls)
    if rng.random()<.48:
        r[5]=rng.randrange(pool.dims[5])
    if rng.random()<.14:
        r[6]=rng.randrange(1,91)
    if rng.random()<.3:
        r[7]=rng.randrange(pool.dims[7])
    return p._replace(rotation=tuple(r))


def opening(pool,g,rng):
    """Changes to a single factor precede whole-build random restarts."""
    p=pool.preset(g)
    yield p
    for scheme in ('even','weapon','allies'):
        yield pool.preset(g,scheme)
    for i in range(6):
        yield replace(p,0,i)
    for i in range(4):
        yield from islice(pool.weapons(p,g,i),2 if not i else 1)
    for i in range(3):
        yield replace(p,5,1+i)
    for i in range(1,4):
        options=list(range(1,pool.dims[1+i]))
        rng.shuffle(options)
        for j in options[:2]:
            yield replace(p,1+i,j)
    for y in (1,-1):
        if pool.low<=g-y<=pool.high:
            base=pool.preset(g-y)
            yield from pool.step(base,g,y)
    for _ in range(10):
        yield replace(p,1,rng.randrange(pool.dims[1]))


def neighboring_attacks(pool,p,rng):
    rows=variants(pool.team.names[0])[p.rotation[1]]
    indices=[j for row in rows for j in row if j!=p.rotation[1]]
    rng.shuffle(indices)
    for j in indices:
        yield replace(p,1,j)


def edits(pool,p,g,raw,rng,*,extensive=False):
    stats=raw['members']
    yield from pool.balance(p,g,stats)
    yield from pool.redirect_excess(p,g,stats)
    yield from pool.level_moves(p,g)
    arms=[]
    def shuffled(seq):
        values=list(seq)
        rng.shuffle(values)
        return iter(values)
    for i in (0,2,3,4,5):
        arms.append(shuffled(replace(p,i,j) for j in range(pool.dims[i]) if j!=p.rotation[i]))
    arms.extend((neighboring_attacks(pool,p,rng),pool.recharge(p,g,[raw])))
    for i in range(4):
        arms.append(shuffled(pool.gear_moves(p,g,i)))
        arms.append(shuffled(pool.shifts(p,g,i,rng.choice((1,2,3,4)))))
        weapons=list(pool.weapons(p,g,i))
        arms.append(iter(weapons if extensive else weapons[:2]+rng.sample(weapons,min(2,len(weapons)))))
    if pool.low<g<pool.high:
        sub=list(pool.step(p,g,-1))
        rng.shuffle(sub)
        for other in sub:
            arms.append(shuffled(pool.step(other,g,1)))
    for i,sizes in ((6,(1,3,6,12,18,24,30,42,60)),(7,(1,2,3,4,5,10,15))):
        if pool.dims[i]>1:
            values={p.rotation[i]+sign*n for sign in (-1,1) for n in sizes}|{0}
            arms.append(shuffled(replace(p,i,j) for j in sorted(values) if 0<=j<pool.dims[i]))
    # Round-robin so an expensive catalyst cannot exhaust the quota for sets,
    # ER, another support's burst or the driver's timing.
    while arms:
        active=[]
        for it in arms:
            q=next(it,None)
            if q is not None:
                yield q
                active.append(it)
        arms=active


def nudge(pool,p,g,rng):
    i=0 if rng.random()<.37 else rng.randrange(4)
    t=rng.randrange(100)
    if t<18:
        options=variants(pool.team.names[0])[p.rotation[1]]
        row=rng.choice(options)
        idx=rng.choice(row) if len(row)>1 and rng.random()<.67 else rng.randrange(pool.dims[1])
        return replace(p,1,idx)
    if t<40:
        j=rng.choice((0,0,2,3,4,5,5))
        value=rng.randrange(pool.dims[j])
        return replace(p,j,value)
    if t<48:
        j=7 if pool.dims[7]>1 and rng.random()<.55 else 6
        old=p.rotation[j]
        val=old+rng.choice((-1,1))*rng.choice((1,2,3,5,8,12,20,30))
        return replace(p,j,val if 0<=val<pool.dims[j] else rng.randrange(pool.dims[j]))
    if t<62:
        return alternate(pool,p,g,i,rng)
    if t<73 and pool.low<g<pool.high:
        return rearrange(pool,p,g,rng,rng.choice((1,1,1,2,3,5)))
    if t<85:
        choices=list(pool.gear_moves(p,g,i))
    else:
        choices=list(pool.shifts(p,g,i,rng.choice((1,1,2,2,3,4,5,6,8))))
    return rng.choice(choices) if choices else p
