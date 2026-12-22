"""Search extension from paired restarts, without importing any old answers.

Keep protected candidates through successive halving, including the best
previous script. A complete 120 s simulation is the only fitness function.
Independent sample streams for screening, selection, and final comparison.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from random import Random
import sys
import time

from ..model import require
from .composer import limits
from .duet_search import extend,change
from .engine import InvalidRotation,Score,stable_seed
from .four_local import motions, followups
from .party_benchmark import cases
from .party_deep import read
from .party_gear import pool_for,setup,budgets
from .party_joint import child,exchange,gear,shuffle_supports,fresh
from .party_kits import kits
from .party_pilot import LOCAL,init,write
from .party_strings import compile_plan,portable,summarize
from .rules import Plan

VERSION='yanfei-joint-polish-v1'
WIDTH=192
REPEATS=3
RACE=((WIDTH,3),(16,15),(5,64))
FINAL=2048
STEPS=12


def fingerprint(pool,p):
    return sha256(compile_plan(pool,p,1).encode()).hexdigest()


def nominations(root,key,c):
    # Read the selected ids, not their verification results. Evaluate these
    # frozen policies again for pooling. Nothing in gapdata1 is an input.
    pools=[]
    for mode in ('baseline','joint'):
        for i in range(REPEATS):
            item=read(root/(mode+str(i))/(key+'.json'))
            require(item['key']==key and item['checked']==1536 and len(item['rows'])==3,'bad cohort')
            for pos,r in enumerate(item['rows']):
                pools.append((f'{mode}{i}-{pos}',Plan.decode(r['plan'])))
    return pools


def mutate_axis(pool,p,rng):
    r=list(p.rotation)
    bounds=(*pool.dims,*limits(pool.team))
    axes=[0,2,3,4,6,8,9,10,11,12,13]
    if len(r)>14:
        axes.extend([14,15,16])
        bounds=(*bounds,11,6,6)
    pos=rng.choice(axes)
    r[pos]=rng.randrange(bounds[pos])
    return portable(pool.team,p._replace(rotation=tuple(r)))


def local_offers(pool,pop,opts,rng):
    p,s=pop[0]
    base=extend(p,p,rng)
    banks=[]
    for gen in (motions(base),followups(base)):
        a=list(gen)
        rng.shuffle(a)
        banks.append(a)
    items=list(pool.actions(base,rng))
    rng.shuffle(items)
    banks.append(items)
    # Try independent sections even with a single dominant timing policy.
    for j in range(12000):
        k=j%19
        if k in (0,1,2,3):
            q=rng.choice(banks[(k%3)])
            yield portable(pool.team,q),'local'
        elif k in (4,5):
            q=rng.choice(banks[rng.randrange(3)])
            z=gear(pool,q,s,opts,rng)
            yield portable(pool.team,z),'paired'
        elif k in (6,7,8):
            q=gear(pool,p,s,opts,rng)
            yield q,'stats'
        elif k==9:
            a=extend(rng.choice(pop)[0],p,rng)
            yield portable(pool.team,change(pool,a,extend(p,rng.choice(pop)[0],rng),rng)),'edit'
        elif k==10:
            yield mutate_axis(pool,base,rng),'coordinate'
        elif k==11:
            a=shuffle_supports(pool,base,rng)
            yield (fresh(pool,a,rng) if rng.random()<.5 else a),'couple'
        elif k==12:
            yield exchange(pool,p,rng.choice(pop)[0],rng),'cross'
        elif k==13:
            a=gear(pool,p,s,opts,rng)
            yield gear(pool,a,s,opts,rng),'two-stats'
        elif k==14:
            # Cross support and input edits, preserving the same expenditure.
            a=mutate_axis(pool,base,rng)
            yield portable(pool.team,change(pool,a,base,rng)),'variant'
        else:
            yield child(pool,pop,opts,rng)


def execute(root,out,key,steps=STEPS):
    c=LOCAL.catalog
    pool=pool_for(key,c)
    opts=budgets(tuple(pool.chars),4)
    ledger=Counter()
    failed=Counter()
    start=time.time()
    def seed(*x):
        return stable_seed(VERSION,key,*x)
    def measure(p,n,stage,j,depth,detail=False):
        cfg=compile_plan(pool,p,n)
        try:
            raw=LOCAL.bench.run(cfg,n,seed(stage,j,depth),'vaporize',detail)
            ledger[stage]+=n
            return raw
        except InvalidRotation as e:
            failed[str(e)[:120]]+=1
            if stage!='search' or depth or sum(failed.values())>30:
                raise
            return None
    candidates=nominations(root,key,c)
    initial={}
    tags={}
    for tag,p in candidates:
        initial.setdefault(p,None)
        tags.setdefault(p,[]).append(tag)
    for p in initial:
        initial[p]=Score(measure(p,96,'pool',0,0),seed('pool',0,0))
    ordered=sorted(initial.items(),key=lambda item:-item[1].mean)
    best={mode:next(p for p,_ in ordered if any(v.startswith(mode) for v in tags[p]))
          for mode in ('baseline','joint')}
    top=ordered[0][0]
    pop=ordered[:6]
    log=[]
    trace=[]
    blocked=set()
    for j in range(steps):
        rng=Random(seed('offers',j))
        admitted={}
        window=set()
        def take(x,source):
            x=portable(pool.team,x)
            if x in admitted:
                return False
            h=fingerprint(pool,x)
            if h in window or (h in blocked and source!='keep'):
                return False
            sample=measure(x,RACE[0][1],'search',j,0)
            if sample is None:
                return False
            window.add(h)
            admitted[x]=(sample['mean'],source,h)
            return True
        for p,_ in pop[:4]:
            take(p,'keep')
        if j:
            take(top,'keep')
        for x,tag in local_offers(pool,pop,opts,rng):
            take(x,tag)
            if len(admitted)==WIDTH:
                break
        require(len(admitted)==WIDTH,'generation incomplete')
        blocked.update(window)
        seq=list(admitted)
        ranked=sorted(seq,key=lambda p:-admitted[p][0])
        protect=list(dict.fromkeys([pop[0][0],*([top] if top in admitted else [])]))
        scored={}
        logs=[]
        for depth,(quota,n) in enumerate(RACE[1:],1):
            ids=list(dict.fromkeys([*protect,*ranked]))[:quota]
            require(len(ids)==quota,'missing promoted plans')
            scored={p:Score(measure(p,n,'search',j,depth),seed('search',j,depth)) for p in ids}
            ranked=sorted(ids,key=lambda p:-scored[p].mean)
            logs.append([[seq.index(p),round(scored[p].mean,3)] for p in ranked])
        pop=[(p,scored[p]) for p in ranked]
        winner=pop[0][0]
        log.append(dict(step=j+1,leader=winner,score=pop[0][1].mean,
                        source=admitted[winner][1],gained=pop[0][1].mean-scored[protect[0]].mean,
                        counts=dict(Counter(v[1] for v in admitted.values())),unique=len(blocked)))
        trace.append(dict(screen=[[v[2],round(v[0],3)] for v in admitted.values()],further=logs))
        if j==0 or (j+1)%4==0:
            print(key,j+1,round(log[-1]['score']),len(blocked),round(time.time()-start),flush=True)
            write(out/(key+'-progress.json'),dict(step=j+1,steps=steps,team=key,simulations=sum(ledger.values()),
                                                   at=int(time.time())))
    # Lock a shortlist without sorting by any verification outcomes.
    final=list(dict.fromkeys([*best.values(),*[x['leader'] for x in log],*[p for p,_ in pop[:3]]]))
    rates={p:measure(p,192,'select',0,0)['mean'] for p in final}
    order=sorted(final,key=lambda p:-rates[p])
    best['polish']=order[0]
    if len(order)>1:
        best['alternate']=order[1]
    results={}
    cache={}
    for name,p in best.items():
        if p not in cache:
            raw=measure(p,FINAL,'verify',0,0,True)
            row=summarize(pool,p,raw,seed('verify',0,0))
            row.update(values=raw['values'],script=compile_plan(pool,p,FINAL))
            cache[p]=row
        results[name]=cache[p]
    require(ledger['search']==steps*sum(n*size for size,n in RACE),'incomplete search')
    result=dict(key=key,version=VERSION,rounds=steps,ledger=dict(ledger),failed=dict(failed),
                opening=[(p,tags[p],s.mean) for p,s in ordered],
                unique=len(blocked),log=log,selection=[(p,rates[p]) for p in order],results=results,
                seconds=round(time.time()-start,3))
    write(out/(key+'-trace.json'),trace)
    write(out/(key+'.json'),result)
    print('verified',key,[(k,m['dps']) for k,m in results.items()],flush=True)
    return result


def main(root,out,steps):
    c=setup(kits())
    out.mkdir(exist_ok=True)
    keys=cases()
    require(all((root/(mode+str(i))/(k+'.json')).exists() for k in keys
                for mode in ('baseline','joint') for i in range(REPEATS)),'finish the paired trial first')
    def work(k):
        dst=out/(k+'.json')
        if not dst.exists():
            execute(root,out,k,steps)
        row=read(dst)
        require(row['version']==VERSION and row['rounds']==steps and row['key']==k,'unrelated file')
        return row['results']['polish']['dps']
    with ThreadPoolExecutor(3,initializer=init,initargs=(c,Path('../dpsbench120'))) as ex:
        result=list(ex.map(work,keys))
    print('done',dict(zip(keys,result)),flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]) if len(sys.argv)>3 else STEPS)
