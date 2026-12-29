"""Structured probes for the main races.

Operate on a winner's current configuration. In longer races try each available
weapon of the incumbent's price class in each slot, in addition to changing
spending itself. The simulator evaluates every proposed change.
"""
from collections import deque
from itertools import combinations_with_replacement,product,islice
from math import ceil

from ..live.builds import STAT
from ..live.rules import freeze,valid_rolls,caps
from .moves import combos
from .propose import replace,neighboring_attacks


def shuffled(values,rng):
    values=list(values)
    rng.shuffle(values)
    return values


def weave(streams):
    active=list(map(iter,streams))
    while active:
        next_round=[]
        for stream in active:
            value=next(stream,None)
            if value is not None:
                yield value
                next_round.append(stream)
        active=next_round


def arms(pool,p,g,rng):
    """Within each slot, cover the entire same-price weapon class once."""
    sources=[]
    for slot in range(4):
        candidates=list(pool.weapons(p,g,slot))
        sources.append(candidates[:3]+shuffled(candidates[3:],rng))
    yield from weave(sources)


def equipment(pool,p,g,rng):
    """Change one item of a proven entrant at a time, keeping its spending.

    Compare all weapon and set choices before recombining successful changes.
    Also let a single main stat leave the role's usual template when the five
    existing pieces' substats still admit a valid decomposition.
    """
    for q in arms(pool,p,g,rng):
        yield 'weapon',q
    for i,b in enumerate(p.members):
        for aset in sorted(pool.catalog['sets']):
            if aset!=b.artifact:
                yield 'set',p.change(i,artifact=aset)
        element=pool.lib.chars[pool.team.names[i]]['element']
        base=('atk%','hp%','def%','em')
        options=((*base,'er'),(*base,element+'%','phys%'),(*base,'cr','cd','heal'))
        for j,possible in enumerate(options):
            for stat in possible:
                if b.mains[j]==stat:
                    continue
                mains=(*b.mains[:j],stat,*b.mains[j+1:])
                if valid_rolls(mains,b.rolls,g):
                    yield 'main',p.change(i,mains=mains)
        for q in concentrate(pool,p,g,i,rng):
            yield 'rolls',q


def reprice(pool,p,g,shape):
    """Redistribute eight investment coordinates without losing the other edits."""
    for i,b in enumerate(p.members):
        rank=shape[4+i]
        if pool.chars[i]:
            p=p.change(i,cons=pool.free_c1[i]+shape[i])
        paid=b.weapon in pool.paid[i]
        if rank and paid:
            p=p.change(i,refine=rank)
        elif bool(rank)!=paid:
            w=pool.paid[i][0] if rank else pool.free[i][0]
            p=pool.switch_weapon(p,g,i,w,rank or pool.free_rank(w))
    return p


def capital(pool,p,g,rng):
    """Visit investment breakpoints in addition to moving a single copy."""
    budget=g-pool.low
    if not budget or g==pool.high:
        return
    caps=[6-i if flag else 0 for i,flag in zip(pool.free_c1,pool.chars)]+[5]*4
    now=[max(0,b.cons-i) if flag else 0 for b,i,flag in zip(p.members,pool.free_c1,pool.chars)]+[
         b.refine if b.weapon in pool.paid[i] else 0 for i,b in enumerate(p.members)]
    choices=set()
    if min(budget,pool.high-g)<=3:
        top=budget>pool.high-g
        size=min(budget,pool.high-g)
        active=[i for i,c in enumerate(caps) if c]
        for alloc in combinations_with_replacement(active,size):
            levels=[alloc.count(i) for i in range(8)]
            if all(n<=c for n,c in zip(levels,caps)):
                if top:
                    levels=[c-n for c,n in zip(caps,levels)]
                choices.add(tuple(levels))
    else:
        for a,b in product(range(8),repeat=2):
            if a==b:
                continue
            for n in range(1,1+min(now[a],caps[b]-now[b])):
                levels=now.copy()
                levels[a]-=n
                levels[b]+=n
                choices.add(tuple(levels))
    choices.discard(tuple(now))
    for counts in shuffled(sorted(choices),rng):
        yield reprice(pool,p,g,counts)


def concentrate(pool,p,g,i,rng):
    """Explore dropping a stat, recalculating the subset and crit caps.

    A fixed roll template with positive counts cannot reach e.g. a three-stat
    crit/EM build from four stats. Preserve at least two crit stats where used.
    """
    b=p.members[i]
    current=dict(b.rolls)
    if 'cr' not in current or 'cd' not in current:
        return
    useful=list(dict.fromkeys([*(STAT[x] for x in pool.roles[i].stats if x in STAT),'em','er']))
    known=['cr','cd',*useful]
    limits=caps(g)
    for scaling in shuffled(useful,rng):
        for crit in (min(limits[3],current['cr']+current['cd']),limits[3]//2,limits[3]-5):
            cr=max(1,min(crit-1,round(crit*current['cr']/(current['cr']+current['cd']))))
            for shift in (0,-2,2,-4,4):
                if not 0<cr+shift<crit:
                    continue
                counts=freeze({'cr':cr+shift,'cd':crit-cr-shift,scaling:limits[0]-crit})
                if valid_rolls(b.mains,counts,g):
                    yield p.change(i,rolls=counts)
                    break
    # Restore previously dropped roles such as ER when they become valuable.
    for add in [key for key in known if key not in current and len(current)<5]:
        for source in sorted(current,key=current.get,reverse=True):
            n=min(4,current[source]-1)
            if n<=0:
                continue
            x=current.copy()
            x[add]=n
            x[source]-=n
            counts=freeze(x)
            if valid_rolls(b.mains,counts,g):
                yield p.change(i,rolls=counts)
                break


def stats(pool,p,g,rng):
    order=[0,*shuffled(range(1,4),rng)]
    streams=[concentrate(pool,p,g,i,rng) for i in order]
    for move in (1,2,4,rng.choice((6,7,8,9))):
        streams.extend(shuffled(pool.shifts(p,g,i,move),rng) for i in order)
    yield from weave(streams)


def timing(pool,p,rng):
    # Coupled timing changes matter when the channel end and a support's
    # cooldown are both close. A zero delay remains a candidate.
    j=p.rotation[1]
    moves=combos(pool.team.names[0])
    options=[p]
    if pool.team.names[0]=='mitya':
        first,tail,mode=moves[j].parameters
        for idx,q in enumerate(moves):
            if q.parameters[1:]==(tail,mode) and abs(q.parameters[0]-first)<=60 and idx!=j:
                options.append(replace(p,1,idx))
    else:
        options.extend(islice(neighboring_attacks(pool,p,rng),6))
    a=p.rotation[6]
    delays={0,1,*range(0,pool.dims[6],6),*(a+i for i in range(-9,10))}
    delays=shuffled(sorted(d for d in delays if 0<=d<pool.dims[6]),rng)
    tune=list(range(pool.dims[7]))
    streams=[(replace(p,6,d) for d in delays),(replace(p,7,t) for t in shuffled(tune,rng))]
    def coordinated():
        for _ in range(80):
            x=rng.choice(options)
            x=replace(x,6,rng.choice(delays))
            yield replace(x,7,rng.choice(tune))
    streams.extend([coordinated(),coordinated()])
    yield from weave(streams)


def support(pool,p,rng,join):
    simple=[]
    for i in (0,2,3,4,5):
        simple.append([replace(p,i,j) for j in shuffled(range(pool.dims[i]),rng) if j!=p.rotation[i]])
    if not join:
        yield from weave(simple)
    order_layout=[(i,j) for i in range(pool.dims[0]) for j in range(pool.dims[5])]
    def paired():
        for a,b in shuffled(order_layout,rng):
            yield replace(replace(p,0,a),5,b)
    def jobs(i):
        for a,b in shuffled(product(range(pool.dims[i]),range(pool.dims[0])),rng):
            yield replace(replace(p,i,a),0,b)
    def returns(i):
        # Move the same support as a unit with its revisit policy.
        styles=[0,*[first+i-2 for first in (1,5,8,13,16,19)]]
        for a,b in shuffled(product(range(pool.dims[i]),styles),rng):
            yield replace(replace(p,i,a),5,b)
    yield from weave([paired(),paired(),*(jobs(i) for i in (2,3,4)),*(returns(i) for i in (2,3,4))])


def sections(pool,p,g,rng,tag):
    if tag=='inputs':
        yield from support(pool,p,rng,False)
    elif tag=='crew':
        yield from support(pool,p,rng,True)
    elif tag=='driver':
        yield from neighboring_attacks(pool,p,rng)
        for j in shuffled(range(pool.dims[1]),rng):
            yield replace(p,1,j)
    elif tag=='tempo':
        yield from timing(pool,p,rng)
    elif tag=='money':
        yield from capital(pool,p,g,rng)
        for q in islice(pool.transfer(p,g,rng),40):
            yield q
    elif tag=='gear':
        yield from weave(shuffled(pool.gear_moves(p,g,i),rng) for i in range(4))
    elif tag=='rolls':
        yield from stats(pool,p,g,rng)


class Coverage:
    """Spend a fixed part of the evolution budget on systematic coverage."""
    def __init__(self,pool,g,rng,cfg):
        self.pool=pool
        self.g=g
        self.rng=rng
        self.cfg=cfg
        self.queue=None
        self.tag=0
        self.tested=0
        self.planned=0
        self.steps=['inputs','driver','money','gear','crew','rolls','tempo','crew','money','driver','rolls']
        if g in (pool.low,pool.high):
            self.steps=[i for i in self.steps if i!='money']

    def start(self,p):
        # Freeze an entire weapon comparison on the proven entrant. Later
        # mutations can still redistribute its investment and change class.
        self.queue=deque(arms(self.pool,p,self.g,self.rng))
        self.planned=len(self.queue)

    def probes(self,p,total,batch,seen):
        k=min(batch,self.cfg.probes-total)
        before=len(seen)
        if self.cfg.probes>=400:
            if self.queue is None:
                self.start(p)
            target=ceil(len(self.queue)*k/(self.cfg.probes-total))
            for _ in range(target):
                self.tested+=1
                yield self.queue.popleft()
        top=round(k*(.55 if self.cfg.probes>=400 else .42))
        tag=self.steps[self.tag%len(self.steps)]
        self.tag+=1
        if tag=='money' and self.g in (self.pool.low,self.pool.high):
            tag='rolls'
        for q in sections(self.pool,p,self.g,self.rng,tag):
            if len(seen)-before>=top:
                break
            yield q
