"""Multi-population search, one budget per population.

Proposals may borrow a rotation or retarget a build from the previous
generation of an adjacent tier. Scores and parents never change tiers.
Every candidate is validated and measured again at its own exact price.
"""
from collections import Counter
from hashlib import sha256
from random import Random

from ..model import require
from .engine import Score
from .party_gear import budgets,build,pool_for
from .party_joint import fresh,shuffle_supports
from .party_scale import stratify,proposals
from .party_strings import compile_plan,summarize
from .party_value import GOLD,apply_cost,draw_weapons,spend,digest,unpack
from .party_value_buy import invoice,purchases
from .party_value_policy import SERIES,seed,checksum
from .rules import Plan,weapon_cost

STAGES=(4,16,64)
RACE={3:((256,2),(32,8),(6,24)),4:((512,2),(40,8),(8,24)),5:((256,2),(32,8),(6,24))}
LOCK=(((12,32),(4,128)),((16,48),(6,224)),((20,96),(8,512)))
VERIFY=((1,256),(1,512),(3,2048))
KEEP=24


def wide_pool(key,c):
    """Every compatible weapon in the frozen catalog, including off-role ones."""
    pool=pool_for(key,c)
    for i,k in enumerate(pool.team.names):
        for weapon,meta in sorted(c['weapons'].items()):
            if meta['type']!=c['characters'][k]['type'] or meta['rarity'] not in (4,5):
                continue
            options=pool.paid[i] if weapon_cost(weapon,c) else pool.free[i]
            if weapon not in options:
                options.append(weapon)
    return pool


def size(race):
    return sum(n*m for n,m in race)


def per_team(stage):
    start=STAGES[stage-1] if stage else 0
    return ((STAGES[stage]-start)*sum(size(race) for race in RACE.values())+
            len(GOLD)*(size(LOCK[stage])+size((VERIFY[stage],))))


def change_price(pool,p,b,rng,other=None):
    ws=list(draw_weapons(pool,rng))
    if other:
        for i,m in enumerate(other.members):
            w=m.weapon
            ws[i]=(w,ws[i][1]) if w in pool.free[i] else (ws[i][0],w)
    return apply_cost(pool,p,b,ws)


def start(pool,opts,warm,rng):
    """Same survey only. Include all prices, weapon classes and ally orders."""
    g=sum(opts[0])
    for p in warm[g]:
        yield p,'survey'
    for b in opts:
        yield build(pool,b),'coverage'
    for slot in range(4):
        for w in pool.free[slot]+pool.paid[slot]:
            eligible=[b for b in opts if bool(b[2*slot+1])==(w in pool.paid[slot])]
            if eligible:
                b=rng.choice(eligible)
                p=build(pool,b,rng)
                q=pool.switch_weapon(p,g,slot,w,b[2*slot+1] or pool.free_rank(w))
                yield q._replace(rotation=rng.choice(warm[g]).rotation),'weapon'
    for price,items in warm.items():
        if abs(price-g)==1:
            for p in items:
                yield change_price(pool,p,rng.choice(opts),rng),'adjacent'
    for i in range(20000):
        b=opts[i%len(opts)]
        p=build(pool,b,rng)
        p=shuffle_supports(pool,p,rng,mode=(i//6)%6,order=i%6)
        if i%7==0:
            p=p._replace(rotation=(p.rotation[0],rng.randrange(pool.dims[1]),*p.rotation[2:]))
        else:
            p=fresh(pool,p,rng)
        yield p,'generated'


def grow(pool,opts,parents,rng,j):
    g=sum(opts[0])
    same=parents[g]
    others=[pop[0][0] for t,pop in parents.items() if abs(t-g)==1]
    focus=same[0][0]
    # Do not let an initially weak payment permanently lose its chance to
    # try a strong rotation. Sweep all legal vectors in every generation.
    for i,b in enumerate(opts):
        source=focus if j%3==2 else rng.choice(others) if j%3==0 and others else rng.choice(same[:5])[0]
        yield change_price(pool,source,b,rng),'repriced' if j%3 else 'adjacent'
    for q in others:
        for p,_ in same[:5]:
            yield p._replace(rotation=q.rotation),'borrow'
            yield change_price(pool,q,spend(pool,p),rng,p),'borrow'
    if g-1 in parents:
        for q in purchases(pool,parents[g-1][0][0]):
            yield q,'increment'
    yield from proposals(pool,same,opts,rng,j)


def protect(pool,ordered,n,carry=()):
    """Preserve a leader, other price vectors and several driver weapons."""
    out=dict.fromkeys(carry)
    for p,_ in ordered[:n//2]:
        out[p]=None
    for func,limit in ((lambda p:spend(pool,p),max(2,n//4)),
                       (lambda p:p.members[0].weapon,max(2,n//6))):
        seen=set()
        for p,_ in ordered:
            key=func(p)
            if key not in seen:
                out[p]=None
                seen.add(key)
                if len(seen)>=limit:
                    break
    for p,_ in stratify(ordered,lambda x:spend(pool,x),n,n//4):
        out[p]=None
    require(len(out)>=n,'too few policies')
    return list(out)[:n]


def choose(pool,ranked,n):
    """Keep alternatives with other payments, or other motions at the floor."""
    seen=set()
    out=[]
    for func in (lambda p:spend(pool,p),lambda p:invoice(pool,p),lambda p:p):
        variants=set()
        for p,s in ranked:
            v=func(p)
            if v in variants:
                continue
            variants.add(v)
            if p not in seen:
                out.append((p,s))
                seen.add(p)
                if len(out)==n:
                    return out
    raise ValueError('not enough finalists')


def init_state(job):
    return dict(series=SERIES,key=job['key'],source=checksum(job),gen=0,
                groups={str(g):dict(seen=[],parents=[],trace=[]) for g in GOLD})


def restore(pool,job,state):
    require(state['series']==SERIES and state['key']==job['key'] and
            state['source']==checksum(job),'wrong continuation')
    saved={}
    for g in GOLD:
        x=state['groups'][str(g)]
        seen=set(x['seen'])
        require(len(seen)==len(x['seen'])==state['gen']*RACE[g][0][0] and
                len(x['trace'])==state['gen'],'partial visit ledger')
        pop=[(Plan.decode(p),Score(raw,s)) for p,raw,s in x['parents']]
        require((len(pop)==KEEP if state['gen'] else not pop) and
                all(digest(pool,p,g) in seen for p,_ in pop),'unmeasured parent')
        saved[g]=(seen,pop)
    return saved


def race(pool,bench,key,g,gen,stage,depth,items,n):
    s=seed(key,stage,gen,depth)
    def run(p):
        raw=bench.run(compile_plan(pool,p,n,g),n,s,'vaporize')
        return Score(raw,s)
    return sorted(((p,run(p)) for p in items),key=lambda t:-t[1].mean)


def generation(pool,bench,job,g,j,seen,parents,warm,*,schedule=None):
    key=job['key']
    pace=RACE[g] if schedule is None else schedule
    rng=Random(seed(key,'draw',j,g))
    opts=list(budgets(tuple(pool.chars),g))
    rng.shuffle(opts)
    stream=start(pool,opts,warm,rng) if j==1 else grow(pool,opts,parents,rng,j)
    items={}
    hashes=[]
    for p,label in stream:
        h=digest(pool,p,g)
        if h not in seen:
            seen.add(h)
            hashes.append(h)
            items[p]=label
        if len(items)==pace[0][0]:
            break
    require(len(items)==len(hashes)==pace[0][0],'insufficient novel proposals')
    payments={spend(pool,p) for p in items}
    if j==1:
        require(payments==set(opts),'initial coverage')
        for i in range(4):
            needed=set(pool.free[i])
            if g>pool.low:
                needed.update(pool.paid[i])
            require(needed=={p.members[i].weapon for p in items},'weapon coverage')
    elif len(opts)>1 and len(payments)<2:
        raise ValueError('payment collapsed')
    def trial(plans,i):
        n,repeats=pace[i]
        require(len(plans)==n,'invalid screening width')
        return race(pool,bench,key,g,j,'evolve',i,plans,repeats)
    screen=trial(items,0)
    pop=parents[g]
    prior=[p for p,_ in pop[:3]]
    middle=trial(protect(pool,screen,pace[1][0],prior),1)
    final=trial(protect(pool,middle,pace[2][0],prior[:1]),2)
    # Previously retained parents have all been rescored on the new seed.
    mix=dict(final)
    for p,_ in choose(pool,middle,min(4,len(opts))):
        mix.setdefault(p,dict(middle)[p])
    for p,s in stratify(middle,lambda x:spend(pool,x),KEEP,6):
        mix.setdefault(p,s)
    kept=list(mix.items())[:KEEP]
    winner=kept[0][0]
    require(len(kept)==KEEP,'population shrink')
    trace=dict(gen=j,priceCount=len(payments),sources=dict(Counter(items.values())),
               champion=items.get(winner,'keep'),score=round(kept[0][1].mean,3),
               digest=sha256(b''.join(bytes.fromhex(h) for h in hashes)).hexdigest())
    return kept,hashes,trace


def evolve(pool,bench,job,state,until,notify):
    current=restore(pool,job,state)
    # Reconstruct the survey with the exact narrower role menus it used.
    warm=unpack(job,pool_for(job['key'],pool.catalog)) if state['gen']==0 else None
    for j in range(state['gen']+1,until+1):
        previous={g:current[g][1] for g in GOLD}
        for g in GOLD:
            seen=current[g][0]
            pop,hist,trace=generation(pool,bench,job,g,j,seen,previous,warm)
            current[g]=(seen,pop)
            row=state['groups'][str(g)]
            row['seen'].extend(hist)
            row['trace'].append(trace)
            row['parents']=[[p,s.samples[0],s.seeds[0]] for p,s in pop]
        state['gen']=j
        notify(state)
    return state


def select(pool,bench,job,state,stage):
    """Pure selection stream. Never read or carry over verification observations."""
    current=restore(pool,job,state)
    key=job['key']
    gen=STAGES[stage]
    require(state['gen']==gen,'wrong checkpoint')
    results=[]
    for g in GOLD:
        pop=current[g][1]
        (n,m),(k,t)=LOCK[stage]
        group=protect(pool,pop,n,[p for p,_ in pop[:3]])
        prelim=race(pool,bench,key,g,gen,'select',0,group,m)
        finalists=protect(pool,prelim,k)
        ranks=race(pool,bench,key,g,gen,'select',1,finalists,t)
        choices=choose(pool,ranks,VERIFY[stage][0])
        results.append(dict(g=g,pre=[(p,s.mean) for p,s in prelim],
                            bursts=[s.samples[0]['members'][0]['bursts'] for _,s in prelim],ranks=[(p,s.mean) for p,s in ranks],
                            locked=[p for p,_ in choices]))
    return dict(key=key,series=SERIES,stage=stage,digest=checksum(state),levels=results)


def validate(pool,bench,lock):
    stage=lock['stage']
    s=seed(lock['key'],'unseen',stage)
    n=VERIFY[stage][1]
    rows=[]
    for level in lock['levels']:
        g=level['g']
        group=[]
        for serialized in level['locked']:
            p=Plan.decode(serialized)
            raw=bench.run(compile_plan(pool,p,n,g),n,s,'vaporize',True)
            item=summarize(pool,p,raw,s)
            item.update(values=raw['values'],digest=digest(pool,p,g))
            group.append(item)
        rows.append(group)
    return dict(key=lock['key'],stage=stage,series=SERIES,ref=checksum(lock),results=rows)


def scores(lock):
    return [row['ranks'][0][1] for row in lock['levels']]
