"""Diversity-preserving search over GCSL phrases and legal equipment.

Every retained challenger has run for 120 s. A low-cost
screen lets us explore combinations, a second race uses fresh common seeds.
Only plans, never these exploratory DPS estimates, enter the final review.
"""
from collections import Counter
from itertools import product
from random import Random

from .composer import Sequence, attach, limits, mixed_digits
from .engine import Evaluator, stable_seed
from .rules import Plan
from .search import adjustments, interleave, route, seed_plans


def change(plan, pos, v):
    a = list(plan.rotation)
    a[pos] = v
    return plan._replace(rotation=tuple(a))


def phenotype(plan, name):
    """A niche for selection, not a substitute for simulation."""
    r = plan.rotation
    if len(r) == 6:
        return ('script',r[1])
    if len(r) > 14:
        from .duet import chain
        c=chain(r)
        return ('yf',len(c),c[0],c[-1],r[11],r[14])
    s = Sequence(*r[6:])
    if name == 'hutao':
        opening = mixed_digits(s.start)
        style = opening[0] if len(set(opening))==1 else (7 if all(x<4 for x in opening) else 8)
        return ('hu', int(plan.members[0].cons>=1), style, s.left)
    if name == 'yanfei':
        return ('yf', s.left, s.right == s.left, s.end > 0)
    return ('combo',s.start,s.left)


def family(p, name):
    """Reserve independent slots for competing input policies."""
    if len(p.rotation) == 6:
        return 'legacy'
    if len(p.rotation) > 14:
        from .duet import tag
        return tag(p.rotation)
    s = Sequence(*p.rotation[6:])
    if name == 'hutao':
        if p.members[0].cons < 1:
            return 'c0'
        parts = mixed_digits(s.start)
        if len(set(parts))==1:
            return ('4AZ','2AD2AZ','3ADAZ','AD3AZ','2AZ','AZ','3AZ')[parts[0]]
        return 'mixed4' if all(x<4 for x in parts) else 'mixed'
    if name == 'yanfei':
        if s.left==s.right and s.left in (0,1,2,3,4):
            return ('AZ','2AZ','3AZ','AZwait','2AZwait')[s.left]+('-EE' if s.end and s.start not in (8, 9) else '')
        return 'mixed'
    if name == 'xiao':
        from .composer import XIAO_LOW, XIAO_REPEATS
        kind=s.left
        landing='low' if kind in XIAO_LOW else 'high'
        if p.members[0].cons == 6:
            return landing+('-window' if kind==4 else '-'+str(XIAO_REPEATS[kind])+'E')
        return landing+('-AZ' if kind in (14,16,21) else '-A' if kind in (1,5,7,10,13,15) else '')
    return 'mixed'


def xiao_c6_routes(pool, gold, original):
    """Test the C6 breakpoint immediately, even if C2-C5 lost to supports.

    Pay for each copy with a real step down on another axis. Keep the
    current budget tier throughout these transfers (including 8/12/16).
    """
    if gold < pool.low + 5 or original.members[0].cons == 6:
        return
    seen = set()
    for index in (0, -1):
        plan = original
        while plan.members[0].cons < 6:
            current = plan.members[0].cons
            if not current:
                plan = plan.change(0, cons=1)
                continue
            donors = [p for p in pool.step(plan, gold, -1) if p.members[0].cons == current]
            plan = donors[index].change(0, cons=current+1)
        if plan not in seen:
            seen.add(plan)
            yield plan


def xiao_trials(base):
    # Cover all critical landing policies before random mutations. Deliberately
    # pair 2E/3E and include an opener with all three stored charges spent.
    if base.members[0].cons >= 6:
        combos = [(8,8,0),(3,3,0),(9,9,0),(11,11,0),(8,3,5),(3,8,7),
                  (9,8,9),(10,8,12),(17,18,13),(18,17,10),(8,9,4),(9,11,4)]
    else:
        combos = [(0,0,0),(1,1,0),(12,12,0),(13,0,5),(14,1,0),(0,12,9),
                  (6,1,4),(1,12,9),(21,14,0),(0,0,4),(14,0,5),(0,13,10)]
    for j, start in enumerate((2,0,10,1,4,5,6,7,8,9,3)):
        for i,(a,b,end) in enumerate(combos):
            p=attach(base,Sequence(start,a,i%3,b,(i//3)%3,end))
            yield p if j<2 else change(p,0,(i+j)%6)


def c1_routes(pool, gold, original):
    """Allow every one-copy transfer into C1 to try a matching script."""
    if pool.free_c1[0]:
        yield original if original.members[0].cons else original.change(0, cons=1)
        return
    if original.members[0].cons or gold <= pool.low:
        yield original
        return
    for b in pool.step(original, gold, -1):
        if b.members[0].cons == 0:
            yield b.change(0,cons=1)


def c1_route(pool, gold, original):
    return next(c1_routes(pool, gold, original), original)


def opening_trials(pool, gold, base, rng):
    """Coverage of important discontinuities before any random mutation."""
    name = pool.team.names[0]
    if name == 'hutao':
        paths = list(c1_routes(pool, gold, base))
        hu = paths[0]
        tail = 4 if pool.team.goal == 'plunge-vape' else 0
        for other in paths[1:]:
            for start in (342, 0, 57, 225):
                yield attach(other, Sequence(start, 2, 0, tail, 6, 0))
        # 342 is three 3AZ strings, the shortest full-shadow opener in v3.
        # Retain 4AZ and the split openers for timing and reaction comparisons.
        for how, end in ((2,0),(1,1),(0,0),(3,1)):
            for start in (342,0,57,225,228,285,114,171):
                yield attach(hu,Sequence(start,how,0,tail,6,end))
        for i in range(6):
            for start in (342,0,57):
                yield change(attach(hu,Sequence(start,2,0,4 if pool.team.goal == 'plunge-vape' else 1,5,0)),0,i)
        if base != hu:
            yield attach(base,Sequence(228,1,0,1,5,0))
    if name == 'yanfei':
        # Keep the opening, normal-count, second E and unbuffed fallback
        # separate. A missed Q must not end the rotation or lock a cooldown.
        for idx in (19,34,17,35,36,26,28,23):
            yield base._replace(rotation=(base.rotation[0],idx,*base.rotation[2:6]))
        for end in range(8, 16):
            for kind, n in ((0, 6), (1, 5)):
                yield attach(base, Sequence(1, kind, n//2-1, kind, n-n//2-1, end))
        for intro, end in ((1,2),(1,0),(7,2),(7,0),(0,1),(3,2),(1,6)):
            for kind,n in ((0,6),(1,5),(2,3),(3,6),(4,4),(6,5),(5,5)):
                yield attach(base,Sequence(intro,kind,n//2-1,kind,n-n//2-1,end))
    if name == 'ganyu':
        for intro,left in product((0,1,2,3,5,6,8),(0,1,4,5,6)):
            yield attach(base,Sequence(intro,left,1,1 if left != 1 else 0,1,0))
    if name == 'kamisatoayaka':
        for intro, kind in product((0,2,3,1,4,6,7,5),(1,2,0,6)):
            yield attach(base,Sequence(intro,kind,1,kind,1,1))
    if name == 'xiao':
        # Do not let the inherited investment crowd out a C6 triple E.
        streams = [xiao_trials(base)]
        streams.extend(xiao_trials(p) for p in xiao_c6_routes(pool, gold, base))
        yield from interleave(streams)
    # Cover each value of the primary phrase, including pre-cast, short and
    # long field windows, with all six support orders represented.
    bounds = limits(pool.team)
    for i in range(max(12,bounds[1]*2)):
        s = Sequence(*(rng.randrange(n) for n in bounds))
        s = s._replace(left=i%bounds[1],right=i%bounds[3],split=0)
        yield change(attach(base,s),0,i%6)


def random_child(pool, parent, rng):
    bounds = limits(pool.team)
    s = Sequence(*(rng.randrange(v) for v in bounds))
    name = pool.team.names[0]
    if name == 'hutao':
        if parent.members[0].cons and rng.random() < .65:
            s = s._replace(start=rng.choice((342,0,57,114,171,225,228)))
        if pool.team.goal == 'plunge-vape':
            s = s._replace(right=rng.choice((4,5,6)),times=rng.randrange(2))
    if name == 'xiao' and rng.random() < .78:
        options = (8,9,10,3,11,17,18,19,0) if parent.members[0].cons == 6 else (0,1,6,12,13,14,21)
        s = s._replace(left=rng.choice(options),right=rng.choice(options),start=rng.choice((0,2,2,4,5,7,10)))
    if name == 'yanfei' and rng.random() < .55:
        j = rng.choice((0,0,1,2,3,4,5,6))
        s = s._replace(left=j,right=j,start=rng.randrange(8))
    return attach(parent._replace(rotation=pool.random_rotation(rng)),s)


def mutate(pool, parent, rng, fixed=()):
    if len(parent.rotation) == 6:
        parent = random_child(pool,parent,rng)
    dims = (*pool.dims,*limits(pool.team))
    if len(parent.rotation) > 14:
        from .duet import bounds
        dims = (*dims,*bounds(parent.rotation))
    indices = [i for i,b in enumerate(dims) if b>1 and i not in (1,5) and i not in fixed]
    while True:
        length = rng.choice((1,1,1,2,2,3,4,6))
        child = parent
        for pos in rng.sample(indices, min(len(indices),length)):
            value = parent.rotation[pos]
            if pos == 6 and pool.team.names[0]=='hutao' and rng.random() < .8:
                j = rng.randrange(3)
                v = mixed_digits(value)[j]
                value += (((v+rng.randrange(1,7))%7)-v) * 7**j
            else:
                value = (value+rng.randrange(1,dims[pos]))%dims[pos]
            child = change(child,pos,value)
        yield child


def cross(left, right, rng):
    # A phrase, a support setup, a complete action sequence and an individual
    # artifact loadout are distinct things that can be inherited.
    yield left._replace(rotation=right.rotation)
    if min(len(left.rotation),len(right.rotation))>=14:
        a,b = left.rotation,right.rotation
        i = rng.choice((1,3,6,7,9,11,12))
        j = rng.randrange(i+1,15)
        yield left._replace(rotation=(*a[:i],*b[i:j],*a[j:]))
        if len(a)==len(b):
            yield left._replace(rotation=tuple(rng.choice((x,y)) for x,y in zip(a,b)))
        else:
            yield left._replace(rotation=(*a[:6],*b[6:]))
    i = rng.randrange(4)
    b = right.members[i]
    yield left.change(i,artifact=b.artifact,mains=b.mains,rolls=b.rolls)


def leaders(ranked, key, n):
    picked = set()
    for p,res in ranked:
        value = key(p,res)
        if value in picked:
            continue
        yield p
        picked.add(value)
        if len(picked)>=n:
            break


def elite(scores, name, count):
    ordered = sorted(scores.items(),key=lambda row:-row[1].mean)
    result = [ordered[0][0]]
    streams = [leaders(ordered,lambda p,r:phenotype(p,name),count),
               leaders(ordered,lambda p,r:route(p),count),
               leaders(ordered,lambda p,r:family(p,name),count),
               leaders(ordered,lambda p,r:p.rotation[0],6),
               (p for p,_ in ordered)]
    # Keep one additional reaction-reliable branch near the front.
    stable = [(p,r) for p,r in ordered if r.reaction is not None and r.mean >= .93*ordered[0][1].mean]
    streams.append(leaders(sorted(stable,key=lambda x:-x[1].reaction),lambda p,r:p.rotation,4))
    for p in interleave(streams):
        if p not in result:
            result.append(p)
            if len(result)>=count:
                break
    return result



def breed(pool,gold,rng,population,scores,iteration):
    parent = population[0]
    ranked = [(p,scores[p]) for p in population]
    def fresh():
        while True:
            p = pool.seed(gold,rng) if rng.random()<.20 else rng.choice(population)
            yield random_child(pool,p,rng)
    def mate():
        while True:
            a = parent if rng.random()<.6 else rng.choice(population)
            yield from cross(a,rng.choice(population),rng)
    def tune():
        for p in population[:4]:
            r = scores[p]
            for move in interleave((pool.balance(p,gold,r.observations),
                                    pool.redirect_excess(p,gold,r.observations),
                                    pool.recharge(p,gold,r.samples),
                                    pool.transfer(p,gold,rng),pool.level_moves(p,gold))):
                yield move
    def focus():
        if pool.team.names[0] not in ('hutao','yanfei','xiao'):
            return
        ordered = sorted(scores.items(),key=lambda x:-x[1].mean)
        islands = leaders(ordered,lambda p,r:family(p,pool.team.names[0]),14)
        keep = (6,) if pool.team.names[0]=='hutao' else (7,9,11)
        yield from interleave(mutate(pool,p,rng,keep) for p in islands if len(p.rotation)>6)
    parents = population[:3]+rng.sample(population,min(len(population),5))
    lines = [mutate(pool,parent,rng),tune(),mate(),fresh(),
             interleave(mutate(pool,p,rng) for p in parents),
             adjustments(pool,gold,ranked,rng,iteration,2),
             focus(),mutate(pool,rng.choice(population),rng)]
    yield from interleave(lines)


def search(pool, gold, bench, depth, prior, carry, notify, namespace='choreo-v1'):
    from .composer import guard_release
    if depth < 128:
        raise ValueError('at least 128 proposals are required for a meaningful screen')
    name = pool.team.names[0]
    rng = Random(stable_seed(namespace,pool.team.key,gold))
    ev = Evaluator(pool,gold,bench,namespace,notify)
    scores = {}
    base = pool.seed(gold)
    seeds = list(dict.fromkeys(seed_plans(prior))) or [base]
    seeds.extend(Plan.decode(p) for p in (prior or {}).get('routes',[]))
    seeds = list(dict.fromkeys(seeds))
    dropped = 0
    visited = set()
    def check(plans, cap):
        nonlocal dropped
        before = len(ev.all_trials)
        cap = min(cap, depth-before)
        if cap <= 0:
            return
        for attempt, p in enumerate(plans):
            if len(ev.all_trials)-before >= cap or attempt >= cap*20:
                break
            p = guard_release(pool.team, p)
            if p in visited:
                continue
            visited.add(p)
            seen = len(ev.all_trials)
            res = ev.evaluate(p,2,'weave')
            if not res or seen == len(ev.all_trials):
                continue
            if pool.team.goal and any(s['eligible']==0 for s in res.samples):
                dropped += 1
                continue
            scores[p]=res

    def neighbors():
        for delta,rows in carry:
            for raw in rows[:5]:
                old = Plan.decode(raw)
                yield from pool.step(old,gold,delta)
    check([*seeds,base],28)
    check(opening_trials(pool,gold,seeds[0],rng),76)
    check(neighbors(),28)
    check(interleave((pool.actions(seeds[0],rng), pool.level_moves(seeds[0],gold),
                      pool.transfer(seeds[0],gold,rng), pool.gear_moves(seeds[0],gold,0))),36)
    check((random_child(pool,rng.choice(seeds),rng) for _ in range(depth)),max(0,depth//5-len(ev.all_trials)))
    if not scores:
        raise RuntimeError(f'no valid starting script for {pool.team.key}/{gold}')
    from .feedback import reaction_moves
    from .support_moves import variations
    rounds = []
    for iteration in range(7):
        population = elite(scores,name,18)
        if iteration in (0,3,5):
            lead = population[0]
            block = interleave((reaction_moves(pool, lead, scores[lead]), variations(pool, lead)))
            check(block, min(32, max(0, depth-len(ev.all_trials))))
        target = max(0,depth-len(ev.all_trials))
        check(breed(pool,gold,rng,population,scores,iteration),(target+6-iteration)//(7-iteration))
        rounds.append([len(ev.all_trials),round(max(r.mean for r in scores.values()),2)])
    # Screen winners see a second sample, isolated from screening and review.
    # Preserve multiple investment routes as well as multiple rotations.
    count = min(128,max(36,depth//15))
    shortlisted = elite(scores,name,count//2)
    ordered = sorted(scores.items(),key=lambda x:-x[1].mean)
    if name in ('hutao','yanfei','xiao'):
        groups = Counter()
        for p,_ in ordered:
            k = family(p,name)
            if groups[k] < 3:
                shortlisted.append(p)
                groups[k] += 1
    shortlisted += [p for p,_ in ordered[:count//2]]
    shortlist = list(dict.fromkeys(shortlisted))
    race = {}
    for p in shortlist:
        val = ev.evaluate(p,9,'race')
        if val and (not pool.team.goal or all(s['eligible'] for s in val.samples)):
            race[p] = val
    if not race:
        raise RuntimeError(f'no representative finalist for {pool.team.key}/{gold}')
    final = sorted(race.items(),key=lambda x:-x[1].mean)
    keep = [p for p,_ in final[:10]]+elite(race,name,12)
    if name in ('hutao','yanfei','xiao'):
        keep += list(leaders(final,lambda p,r:family(p,name),14))
    keep = list(dict.fromkeys(keep))
    active = [p for p in scores if len(p.rotation)>6]
    metadata = dict(rounds=rounds, measured=len(ev.measured), composed=len(active),
                    scripts=len({p.rotation for p in scores}), routes=len({route(p) for p in scores}),
                    raced=len(race), excluded=dropped, samples=ev.samples, invalid=ev.errors,
                    retained=len(keep), families=dict(Counter(family(p,name) for p in scores)))
    if ev.errors:
        metadata['failed'] = [s[:140] for s,_ in ev.failures[:4]]
    return dict(team=pool.team.key,gold=gold,meta=metadata,options=keep,
                trials=ev.all_trials,errors=ev.failures)
