"""Directed refinements for individual action windows, investment and gear.

Candidate counts are bounded in Race. All changes are rendered and played
through the same simulator. No stage has access to verification outcomes.
"""
from itertools import product,islice
from functools import lru_cache

from ..live.rules import freeze,caps,valid_rolls
from .directed import (M,ANA,O,S,W,C,V,A,D,F,Z,Y,T,ERA,ASH,DARK,NO,VV,CORE,
                       attack_ids,play,outfit)
from .moves import ORDERS,combos
from .neighborhood import arms,capital,sections,shuffled,weave
from .propose import replace,neighboring_attacks
from .edition import LIYUE,EXPERIMENTS


@lru_cache(None)
def menu(k):
    return tuple(v.parameters for v in combos(k))


def patterns(pool,p,g,step,rng):
    """Prioritise uninterrupted field strings and immediate rotation edits."""
    k=pool.team.names[0]
    values=menu(k)
    n=p.rotation[1]
    now=values[n]
    moves=[]
    if k in EXPERIMENTS:
        from .qixuan_technique import phrases
        yield from phrases(pool,p,rng)
        return
    elif k==ANA:
        # Seal reduction is strongly tied to the exact normal index. Count
        # attacks before, between and after releases as independent choices.
        a,b,c,d,mode=now
        candidates=[(i,j,l,m,t) for i,j,l,m,t in values
                    if abs(i-a)<=2 and abs(j-b)+abs(l-c)<=3 and abs(m-d)<=3]
        def distance(t):
            i,j,l,m,_=t
            return abs(i+j+l+m-(a+b+c+d))+.3*(abs(i-a)+abs(j-b)+abs(l-c))+.9*rng.random()
        close=sorted(candidates,key=distance)
        for i,parameters in enumerate(close[:80]):
            value=values.index(parameters)
            q=replace(p,1,value)
            yield q
            if p.members[0].cons==6 and i%2==0:
                yield replace(q,7,rng.randrange(1,7))
        moves=attack_ids(k)
    elif k==M:
        # Compare simultaneous small changes on either side of the Q
        # and the second support's entry. One frame can change the last shot.
        a,b,c=now
        from .finish import FIRST_HOLDS
        from .technique import MIXED_START
        if MIXED_START and b==2 and (c=='early' or c.startswith('open')):
            ids={v:i for i,v in enumerate(values)}
            for first in shuffled(FIRST_HOLDS,rng):
                q=replace(p,1,ids[a,2,'open'+str(first)])
                yield q
                offset=rng.choice((-3,-2,-1,1,2,3))
                yield replace(q,6,max(0,min(120,p.rotation[6]+offset)))
        start=a+((p.rotation[7]+1)//2)*(-1 if p.rotation[7]%2 else 1) if a else 0
        old=p.rotation[6]
        center=start if start else (255 if p.members[0].cons>=6 else 114)
        spans=shuffled(product(range(-5,6),range(-6,7)),rng)
        for j,(x,y) in enumerate(spans):
            target=center+x
            if j%4==2:
                target=rng.choice((90,105,114,120,135,150,180,210,255,300,345))
            near=min((d for d in values if d[0] and d[1:]==(b,c)),key=lambda d:abs(target-d[0]))
            delta=max(-15,min(15,target-near[0]))
            tweak=abs(delta)*2-(delta<0)
            i=values.index(near)
            q=replace(replace(p,1,i),7,tweak)
            wait=old+y if j%3 else rng.choice((0,6,12,18,24,30,36,40,42,43,44,48,60,72))
            yield replace(q,6,min(120,max(0,wait)))
            if j%5==0 and Z in pool.team.names:
                yield replace(q,5,12+pool.team.names.index(Z))
        moves=attack_ids(k)
    elif k==S:
        # E can empty a charged bar or waste time on a partial bar. Vary
        # the last discharge separately around each of these windows.
        moves=[i for i,v in enumerate(values) if v[-1]!='held' or v[1]<=420]
    elif k==O:
        moves=[i for i,v in enumerate(values) if v[-1] or v[1]<12]
    elif k==V:
        moves=[i for i,v in enumerate(values) if v[0] in (0,3,6,'AZ','混合','六六','六三','重六','重三')]
    elif k==W:
        moves=[i for i,v in enumerate(values) if v[-1] in ('逐次','三五','五重','四闪','五普','auto')
               or v[0]==5 and v[-1]=='Z']
    elif k==C:
        moves=[i for i,v in enumerate(values) if v[-1] in ('判眼','双段','eye') or
               v[-1].startswith('lead') and v[2] in ('EQ','E')]
    for j,i in enumerate(shuffled(moves,rng)):
        q=replace(p,1,i)
        yield q
        if j%4==0:
            yield replace(q,5,0)
        if j%3==2:
            yield replace(q,6,0)


def coordination(pool,p,g,step,rng):
    names=pool.team.names
    k=names[0]
    if k in EXPERIMENTS:
        from .qixuan_technique import visits
        yield from visits(pool,p,g,rng)
        return
    defaults=attack_ids(k)
    idx=p.rotation[1]
    orders=[tuple(names[i] for i in line) for line in ORDERS]
    opts=[]
    for n,crew in enumerate(orders):
        for kind in range(5):
            q=play(pool,p,crew,idx,kind,p.rotation[6],p.rotation[7])
            opts.append(q)
            opts.append(replace(q,5,p.rotation[5]))
            opts.append(replace(q,1,rng.choice(defaults)))
            if k in (S,O,M):
                for ally in (Z,Y,A,D,ANA,T):
                    if ally in crew:
                        opts.append(replace(q,5,rng.choice((1,5,8,13,16))+names.index(ally)-1))
                        break
    yield from shuffled(opts,rng)


def fitting(pool,p,g,rng,raw):
    """Close crit gaps and make room for a chosen ER target.

    Reassign complete roll tuples, testing the subset caps and piece
    decomposition at every step. Try a fresh 3/4/5-stat tuple too.
    """
    limit=caps(g)
    def points(i):
        b=p.members[i]
        who=pool.team.names[i]
        actual=raw['members'][i]
        if not actual['critable']:
            return
        r=dict(b.rolls)
        base=r.get('cr',0)
        center=round((.985-actual['rate']/actual['critable'])/.03305)+base
        focus=('hp%' if who in ('hutao','yelan','zhongli','furina','layla','citlali')
               else 'em' if who in (M,Y) else 'atk%')
        other='atk%' if focus=='em' or who=='zhongli' else 'em'
        def propose(x):
            bkey=freeze({key:val for key,val in x.items() if val>0})
            if valid_rolls(b.mains,bkey,g):
                return p.change(i,rolls=bkey)
        # Reduced energy thresholds as well as extra charge.
        sizes=(0,2,4,6,8,10,12,14)
        variants=list(product(shuffled((0,-1,1,-2,2,-4,-6),rng),sizes))
        for j,(offset,er) in enumerate(shuffled(variants,rng)):
            for crit in (limit[3],limit[3]-2,limit[3]-6,limit[3]-10):
                rate=max(1,min(crit-1,center+offset))
                rest=limit[0]-crit
                alloc={'cr':rate,'cd':crit-rate,focus:rest}
                if er:
                    alloc['er']=min(er,rest)
                    alloc[focus]=min(rest,rest+2-alloc['er'])
                if j%2 and alloc[focus]>1:
                    alloc[other]=2
                q=propose(alloc)
                if q:
                    yield q
                    break
    yield from weave([points(0),points(0),*(points(i) for i in (1,2,3))])


def paired_sets(pool,p,g,rng):
    for i,b in enumerate(p.members):
        m=pool.team.names[i]
        options=[ERA,DARK,ASH,NO,'tenacityofthemillelith']
        if m in (W,S,ANA,V,C,M,O) or m in LIYUE:
            options+=pool.roles[i].sets
        if m in (F,Y,'prune','sucrose'):
            options+=[VV]
        for aset in dict.fromkeys(options):
            if aset==b.artifact:
                continue
            q=p.change(i,artifact=aset)
            yield q
            for j,ally in enumerate(p.members):
                if i==j:
                    continue
                if ally.artifact==aset:
                    yield q.change(j,artifact=b.artifact)
                if m in (ANA,O,W,S,M,C,V):
                    yield q.change(j,artifact=ASH if aset!=ASH else ERA)
            if (m in CORE and not i) or m in (O,ANA,D) or m in LIYUE:
                for code in pool.roles[i].mains[:3]:
                    mains,rolls=pool.gear(i,g,b.weapon,aset,code)
                    yield q.change(i,mains=mains,rolls=rolls)
    yield from arms(pool,p,g,rng)


def paid_changes(pool,p,g,rng):
    for i,item in enumerate(capital(pool,p,g,rng)):
        yield item
        if i%2==0:
            j=next((j for j,(x,y) in enumerate(zip(item.members,p.members)) if x.weapon!=y.weapon),None)
            if j is not None:
                yield from islice(pool.weapons(item,g,j),4)
    if pool.team.names[0] in EXPERIMENTS:
        from .qixuan_technique import specials
        yield from specials(pool,p,g,rng)
    else:
        for path in range(7):
            q=outfit(pool,g,path)
            yield q._replace(rotation=p.rotation)
    yield from arms(pool,p,g,rng)


def drills(pool,p,g,step,rng,raw):
    # Sparse structured operations alternate with full re-simulations of all
    # retained elites. Leave roughly a third of each batch for recombination.
    order=('patterns','coordination','fitting','paired','patterns','inputs','capital',
           'patterns','tempo','fitting','crew','patterns','paired','driver','capital',
           'coordination','fitting','tempo','patterns','gear','rolls')
    phase=order[(step-1)%len(order)]
    if phase=='patterns':
        yield from weave([patterns(pool,p,g,step,rng),patterns(pool,p,g,step,rng),
                          neighboring_attacks(pool,p,rng)])
    elif phase=='coordination':
        yield from coordination(pool,p,g,step,rng)
    elif phase=='fitting':
        yield from fitting(pool,p,g,rng,raw)
    elif phase=='paired':
        yield from paired_sets(pool,p,g,rng)
    elif phase=='capital':
        yield from paid_changes(pool,p,g,rng)
    else:
        yield from sections(pool,p,g,rng,phase)
