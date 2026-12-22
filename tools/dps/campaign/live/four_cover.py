"""Exhaust gold allocations at exactly four, then optimize within each one.

The search unit is eight cost slots (character, weapon) in team order.
Every allocation gets the same number of unique rendered scripts, the same
screening seeds, and a private shortlist. All external scores are ignored.
"""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from random import Random
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_follow import branches
from .duet_search import change,draw,extend,file_at,measure,stamp,store,work_at
from .duet_tune import leaders,unique
from .engine import Bench
from .four_gold import G, seed_for, parser, prepare, sources, key_for
from .options import spending
from .roster import BY_KEY
from .rules import Plan,validate
from .stat_routes import additions

VERSION = 'four-cover-1'
QUOTAS = (512,24,6)
RUNS = (4,16,64)
ROUNDS = 8
COST = sum(n*q for n,q in zip(RUNS,QUOTAS))


def allocations(pool):
    """Enumerate weak compositions of free copies without duplicates."""
    kinds = []
    for i in range(4):
        require(not pool.free_c1[i] and pool.free[i] and pool.paid[i],'unsupported party')
        kinds += [[1] if pool.chars[i] else [0], [0]]
    fixed = [v[0] for v in kinds]
    axes = [i for i in range(8) if i%2 or fixed[i]]
    from itertools import combinations_with_replacement
    for flags in combinations_with_replacement(axes, G-sum(fixed)):
        budget = fixed[:]
        for i in flags:
            budget[i]+=1
        yield tuple(budget)


def aligned(pool,p,cost,defaults):
    """Transfer the investment, preserving rotation and legal artifacts."""
    for i,b in enumerate(p.members):
        level,refine=cost[i*2:i*2+2]
        cons=level-1 if level else 6
        if cons!=b.cons:
            p=p.change(i,cons=cons)
        options=pool.paid[i] if refine else pool.free[i]
        w=b.weapon if b.weapon in options else defaults[i]
        if w!=b.weapon or b.refine!=refine:
            p=pool.switch_weapon(p,G,i,w,refine or pool.free_rank(w))
    require(spending(pool,p)==cost,'investment escaped')
    return p


def attack(pool,p,q,rng):
    if rng.random()<.25:
        return draw(pool,p,[q,p],rng,rng.randrange(100))
    return change(pool,extend(p,p,rng),extend(q,q,rng),rng)


def modify(pool,p,q,rng):
    """Random bounded proposal. Nothing here can transfer a single gold."""
    i=rng.randrange(4)
    op=rng.randrange(12)
    if op<=2:
        return attack(pool,p,q,rng)
    if op==3:
        return Plan(p.members,q.rotation)
    if op==4:
        return Plan(p.members[:i]+(q.members[i],)+p.members[i+1:],p.rotation)
    if op==5:
        opts=list(pool.weapons(p,G,i))
    elif op==6:
        opts=list(pool.gear_moves(p,G,i))
    elif op==7:
        opts=branches(p)[1]
    elif op==8:
        b=p.members[i]
        role=pool.roles[i]
        s=rng.choice(role.sets)
        mains,rolls=pool.gear(i,G,b.weapon,s,rng.choice(role.mains),rng.randrange(-6,7))
        return p.change(i,mains=mains,rolls=rolls,artifact=s)
    elif op==9:
        opts=list(pool.actions(p,rng))
    else:
        opts=list(pool.shifts(p,G,i,rng.choice((1,1,2,3,4,6))))
    return rng.choice(opts) if opts else p


def start_bank(pool,doc):
    """Use prior proposals in original order without consulting their scores."""
    index={}
    for i,j,*_ in doc['stages'][3]+doc['stages'][2]+doc['stages'][0]:
        p=Plan.decode([doc['members'][i],doc['rotations'][j]])
        group=index.setdefault(spending(pool,p),[])
        if len(group)<24 and p not in group:
            group.append(p)
    return index


def seeds_for(pool,budget,opening,bank):
    options=[pool.paid[i] if budget[2*i+1] else pool.free[i] for i in range(4)]
    team=pool.team
    beginnings=bank.get(budget,[])
    defaults=[]
    for i in range(4):
        choices=options[i]
        defaults.append(next((p.members[i].weapon for p in [*opening,*beginnings]
                              if p.members[i].weapon in choices),choices[0]))
    q=list(unique([aligned(pool,p,budget,defaults) for p in opening[:16]]+beginnings))
    yield q[0]
    # Ensure that *every* character's eligible weapons get tried independently.
    for i in range(4):
        yield from pool.weapons(q[0],G,i)
    yield from q[1:]
    for p in q[:6]:
        for i,b in enumerate(p.members):
            if (len(b.rolls) in (3,4) and 'em' not in dict(b.rolls)
                and team.names[i] in ('pingmo','yelan','xingqiu','qingping')):
                updated=next(additions(b,G,'em'),None)
                if updated:
                    yield Plan(p.members[:i]+(updated,)+p.members[i+1:],p.rotation)
        yield from branches(p)[1]
    # Combine the limited choices instead of biasing their default order.
    restricted=[options[i] if budget[2*i+1] else [defaults[i]] for i in range(4)]
    for items in product(*restricted):
        p=q[0]
        for i,v in enumerate(items):
            p=pool.switch_weapon(p,G,i,v,budget[2*i+1] or pool.free_rank(v))
        yield p


def optimize(pool,budget,opening,bank,bench,seed):
    rng=Random(seed_for(pool.team.key,['allocation',list(budget)]))
    seen,plans,stages=set(),[],[[],[],[]]
    def test(p):
        h=key_for(p,pool.team)
        if h in seen:
            return False
        require(spending(pool,p)==budget,'price changed during mutation')
        v=measure(bench,pool,G,p,seed[0],RUNS[0])
        stages[0].append([len(plans),*v])
        seen.add(h)
        plans.append(p)
        return True
    for p in seeds_for(pool,budget,opening,bank):
        test(p)
        if len(plans)>=128:
            break
    def ranked(j):
        return [row[0] for row in sorted(stages[j],key=lambda r:-r[1]) if row[-1]>0]
    n=len(plans)
    require(0<n<=128 and ranked(0),'no eligible starts')
    for step in range(1,ROUNDS+1):
        keep=ranked(0)[:16]
        target=n+(QUOTAS[0]-n)*step//ROUNDS
        attempts=0
        while len(plans)<target:
            attempts+=1
            require(attempts<=30000,'proposal pool exhausted')
            p=plans[keep[0] if attempts%3==1 else rng.choice(keep)]
            q=plans[rng.choice(keep)] if attempts%5 else rng.choice(plans[:n])
            for _ in range(rng.choice((1,1,2,2,3))):
                p=modify(pool,p,q,rng)
            test(p)
    for j in (1,2):
        previous=ranked(j-1)
        if j==1:
            top=previous[:16]
            extra=list(leaders(previous,lambda i:plans[i].members[0].weapon,10))
            previous=list(dict.fromkeys([*top,*extra,*previous]))
        require(len(previous)>=QUOTAS[j],'empty shortlist')
        for i in previous[:QUOTAS[j]]:
            v=measure(bench,pool,G,plans[i],seed[j],RUNS[j])
            stages[j].append([i,*v])
    return dict(budget=budget,starts=n,plans=plans,stages=stages,rank=ranked(2))


def inspected(pool,budget,cell):
    plans=[Plan.decode(row) for row in cell['plans']]
    require(tuple(cell['budget'])==tuple(budget) and 0<cell['starts']<=128 and
            len(plans)==QUOTAS[0] and len(cell['stages'])==3,'bad search sample count')
    digests=set()
    for p in plans:
        validate(p,pool.team,pool.catalog,G)
        require(spending(pool,p)==tuple(budget),'different split')
        digests.add(key_for(p,pool.team))
    require(len(digests)==len(plans),'repeated script')
    for i in range(4):
        targets=pool.paid[i] if budget[2*i+1] else pool.free[i]
        require(set(targets)=={p.members[i].weapon for p in plans},'missing weapon')
    legal=set(range(len(plans)))
    for n,stage in zip(QUOTAS,cell['stages']):
        ids={x[0] for x in stage}
        require(len(stage)==len(ids)==n and ids<=legal and all(len(x)==7 and 0<x[1]<1e10 and
                0<=x[2]<=1 and x[-1]>=0 for x in stage),'incomplete or repeated race')
        legal={x[0] for x in stage if x[-1]}
    final=[x[0] for x in sorted(cell['stages'][-1],key=lambda r:-r[1]) if x[-1]]
    require(cell['rank']==final and final, 'wrong final standings')
    return [plans[i] for i in final]


def metadata(a,k):
    return dict(version=VERSION,engine=a.engine,source=digest(file_at(a.polish,k,G)),
                code=digest(Path(__file__)),team=k,gold=G,quotas=list(QUOTAS),runs=list(RUNS),
                seeds=[seed_for(k,['cover',i]) for i in range(3)])


def checked(a,pool,doc):
    require(all(doc.get(k)==v for k,v in metadata(a,pool.team.key).items()),'changed search')
    budgets=list(allocations(pool))
    require(doc['samples']==len(budgets)*COST and len(doc['groups'])==len(budgets),'missing allocation')
    return [inspected(pool,b,g) for b,g in zip(budgets,doc['groups'])]


def one(a,k,bench):
    dst=file_at(a.out,k,G)
    dst.parent.mkdir(parents=True,exist_ok=True)
    private=dst.parent/'allocations'
    private.mkdir(exist_ok=True)
    pool=Pool(BY_KEY[k],read_catalog())
    meta=metadata(a,k)
    if dst.exists():
        checked(a,pool,inflate(dst))
        return
    source,doc=sources(a,pool)
    opening=list(unique([source['deep'],source['guided'],source['original'],
                        *source.values(),*[Plan.decode(p) for p in doc['options'][:20]]]))
    bank=start_bank(pool,doc)
    budgets=list(allocations(pool))
    work=work_at(a.out,k,G)
    count=len(budgets)
    groups=[]
    for i,b in enumerate(budgets):
        stamp(work,k,G,'cover',i,count,i,count,i*COST)
        path=private/(''.join(map(str,b))+'.gz')
        if not path.exists():
            group=optimize(pool,b,opening,bank,bench,meta['seeds'])
            store(path,dict(settings=meta,cell=group))
        result=inflate(path)
        require(result['settings']==meta,'changed search settings')
        cell=result['cell']
        inspected(pool,b,cell)
        groups.append(cell)
        print(int(time.time()),k,i+1,count,cell['budget'],flush=True)
    store(dst,dict(**meta,at=int(time.time()),groups=groups,samples=COST*count))
    stamp(work,k,G,'done',count,count,count,count,count*COST)
    print('complete',k,count,COST*count,flush=True)


def lane(a,keys):
    bench=Bench(a.binary)
    try:
        for k in keys:
            one(a,k,bench)
    finally:
        bench.close()


def launch(a,worker):
    keys=prepare(a)
    require(1<=a.workers<=3,'workers')
    if a.workers==1:
        worker(a,keys)
    else:
        with ProcessPoolExecutor(a.workers) as executor:
            tasks=[executor.submit(worker,a,keys[i::a.workers]) for i in range(a.workers)]
            for task in tasks:
                task.result()


if __name__=='__main__':
    cli=parser()
    cli.add_argument('--workers',type=int,default=1)
    launch(cli.parse_args(),lane)
