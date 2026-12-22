"""Price-aware search down to the lowest legal tier for Yanfei and Nicole.

One- and two-gold screenings are exhaustive over ally pairs. Each includes
the same number of locally generated and transplanted motions. No favorable
element, ally, weapon, reaction, payment or archived input is prescribed.
"""
from random import Random

from ..model import require
from .engine import Score
from .party_gear import build,budgets,pool_for
from .party_joint import fresh,shuffle_supports
from .party_strings import compile_plan,summarize
from .party_value import GOLD,by_score,digest,spend,unpack
from .party_value_buy import config,identity,inspect,purchases
from .party_value_policy import seed,checksum
from .party_value_search import (wide_pool,STAGES,LOCK,KEEP,RACE,generation,protect,
                                  choose,race,size,change_price)
from .party_value_transfer import align,mapping,donors
from .rules import Plan,limited

SERIES='open-price-floor-1'
LOW=(1,2)
ALL=(*LOW,*GOLD)
SEATS=(16,6,2)
SCREEN=((12,2),(4,6),(2,12))
SCHEDULE=RACE[3]
TEST=2048
SCREEN_BUY=128


def token(k):
    return SERIES+'|'+k


def draw(k,*parts):
    return seed(token(k),*parts)


def tiers(k,c):
    minimum=sum(limited(x,c) for x in ('yanfei',*k.split('+')))
    return tuple(g for g in LOW if g>=minimum)


def reference_keys(k,data,library):
    others={s:q for s,q in library.items() if s!=k}
    use=donors(k,data,others)[0]
    rest=sorted(set(others)-set(use))
    return use+Random(draw(k,'random')).sample(rest,2)


def opening(data,k,pool,g,library,keys):
    """Match prices, artifacts and weapons for twelve candidates in six pairs."""
    rng=Random(draw(k,g,'intro'))
    options=list(budgets(tuple(pool.chars),g))
    rng.shuffle(options)
    require(len(set(keys))==6 and k not in keys and len(options)<=6,'bad starting grid')
    trials=[]
    seen=set()
    for j,label in enumerate(keys):
        b=options[j%len(options)]
        base=shuffle_supports(pool,build(pool,b,rng),rng,mode=rng.randrange(6),order=j)
        teacher=library[label]['plans'][0]
        slots=mapping(label,k,data)
        actions=align(pool,label,teacher,base,slots,j%3).rotation
        guest=base._replace(rotation=actions)
        for i in range(200):
            own=fresh(pool,base,rng)
            if i:
                guest=shuffle_supports(pool,guest,rng)._replace(members=base.members)
            a=digest(pool,own,g)
            h=digest(pool,guest,g)
            if a!=h and a not in seen and h not in seen:
                break
        else:
            raise ValueError('opening collapsed')
        require(own.members==guest.members and own.rotation[0]==j and spend(pool,own)==b,
                'mismatched pair')
        trials.extend([(own,a),(guest,h)])
        seen.update([a,h])
    return trials


def screen(data,c,k,library,engine=None,prior=None):
    require((engine is None)!=(prior is None),'bad replay')
    pool=wide_pool(k,c)
    keys=reference_keys(k,data,library)
    result=dict(series=SERIES,key=k,donors=keys,levels={})
    for g in tiers(k,c):
        trial=opening(data,k,pool,g,library,keys)
        ids=list(range(len(trial)))
        rounds=[]
        for step,(n,m) in enumerate(SCREEN):
            ids=ids[:n]
            s=draw(k,'screen',step)
            if prior is None:
                scores=[engine(pool).run(compile_plan(pool,trial[i][0],m,g),m,s,'vaporize')['mean']
                        for i in ids]
            else:
                scores=prior['levels'][str(g)]['rounds'][step]
            require(len(scores)==n and min(scores)>0,'invalid audition')
            ids=[ids[i] for i in by_score(scores)]
            rounds.append(scores)
        result['levels'][str(g)]=dict(digests=[h for p,h in trial],rounds=rounds,
                    rank=ids,score=max(scores),warm=[trial[i][0] for i in ids])
    if prior is not None:
        require(checksum(result)==checksum(prior),'changed opening or finalist')
    return result


def promote(values,controls,j):
    """Additional seats are awarded by score, first at 1 gold then at 2."""
    picked=dict.fromkeys(controls,0)
    for g in LOW:
        eligible=[k for k,z in values.items() if str(g) in z and k not in picked]
        lead=sorted(eligible,key=lambda k:(-values[k][str(g)],k))[:SEATS[j]]
        require(len(lead)==SEATS[j] and min(values[k][str(g)] for k in lead)>0,'short price gate')
        picked.update(dict.fromkeys(lead,g))
    require(set(picked)<=set(values),'missing finalist')
    return picked


def warm_start(pool,k,g,job,screened,control,prior):
    """Cross fees by repricing paid items. Transfer no observations."""
    rng=Random(draw(k,g,'warm'))
    options=budgets(tuple(pool.chars),g)
    plans=unpack(job,pool_for(k,pool.catalog),full=False)
    inherited=[]
    if g in LOW:
        original=[Plan.decode(p) for p in screened['levels'][str(g)]['warm']]
        inherited+=plans[3]
        if k in control:
            inherited+=control[k][3]
    else:
        original=plans[g]
        inherited+=[Plan.decode(p) for p in prior['levels']['2']['locked']]
    def reprice(p):
        cost=spend(pool,p)
        price=min(options,key=lambda b:(sum(abs(a-v) for a,v in zip(cost,b)),rng.random()))
        return change_price(pool,p,price,rng)
    return {g:list(dict.fromkeys([*original,*map(reprice,inherited)]))}


def pack(pop):
    return [(p,s.samples[0],s.seeds[0]) for p,s in pop]


def finish(pool,bench,k,g,j,pop):
    (n,m),(t,picks)=LOCK[j]
    source=token(k)
    a=protect(pool,pop,n,[p for p,_ in pop[:3]])
    first=race(pool,bench,source,g,STAGES[j],'lock',0,a,m)
    final=race(pool,bench,source,g,STAGES[j],'lock',1,protect(pool,first,t),picks)
    elected=choose(pool,final,3 if j==2 else 1)
    return dict(g=g,screen=[(p,s.mean) for p,s in first],rank=[(p,s.mean) for p,s in final],
                locked=[p for p,_ in elected],score=final[0][1].mean)


def evolve(pool,bench,k,g,first,stage,warm,old=None,tick=None):
    """Start from a previous generation without using its final selection scores."""
    begin=STAGES[first-1] if first else 0
    require((old is not None)==bool(begin) and (warm is None)==bool(begin),'incomplete continuation')
    if old:
        seen=set(old['hashes'])
        pop=[(Plan.decode(p),Score(x,s)) for p,x,s in old['parents']]
        require(len(pop)==KEEP and old['gen']==begin and len(seen)==begin*SCHEDULE[0][0]
                and all(digest(pool,p,g) in seen for p,_ in pop),'bad checkpoint')
        traces=list(old['trace'])
        history=list(old['hashes'])
    else:
        seen=set()
        pop=[]
        traces=[]
        history=[]
    for gen in range(begin+1,STAGES[stage]+1):
        pop,novel,trace=generation(pool,bench,dict(key=token(k)),g,gen,seen,{g:pop},warm,
                                  schedule=SCHEDULE)
        history.extend(novel)
        traces.append(trace)
        if tick:
            tick(gen)
    return dict(g=g,gen=STAGES[stage],hashes=history,parents=pack(pop),trace=traces,
                choice=finish(pool,bench,k,g,stage,pop))


def cost(first,j):
    return (STAGES[j]-(STAGES[first-1] if first else 0))*size(SCHEDULE)+size(LOCK[j])


def policy(pool,k,low,refs,high):
    plans={int(g):[Plan.decode(p) for p in v['locked']] for g,v in low['levels'].items()}
    if k in refs:
        plans.update({g:[refs[k][g][0]] for g in GOLD})
    else:
        plans.update({g:[Plan.decode(high['levels'][str(g)]['locked'][0])] for g in GOLD})
    require(sorted(plans)==[*tiers(k,pool.catalog),*GOLD] and
            all(len(items)==(3 if g<3 else 1) and all(sum(spend(pool,p))==g for p in items)
                for g,items in plans.items()),'invalid price ladder')
    return plans


def buy(pool,k,plans,bench=None,prior=None):
    require((bench is None)!=(prior is None),'bad purchase replay')
    rows=[]
    for g in sorted(set(plans)&set(LOW)):
        base=plans[g][0]
        menu=list(purchases(pool,base))
        s=draw(k,g,'buy')
        n=SCREEN_BUY
        a=[identity(pool,p,g+1,base) for p in menu]
        require(len(a)==len(set(a)) and a,'duplicate purchase')
        if bench is None:
            values=prior['edges'][len(rows)]['values']
        else:
            values=[bench.run(config(pool,p,n,g+1,base),n,s,'vaporize')['mean'] for p in menu]
        require(len(values)==len(menu) and min(values)>0,'partial menu')
        z=by_score(values)[0]
        rows.append(dict(g=g+1,receipt=menu[z],axis=inspect(pool,base,menu[z]),index=z,values=values,
                    hashes=a,seed=s))
    out=dict(series=SERIES,key=k,source=checksum(plans),edges=rows,
             samples=SCREEN_BUY*sum(len(r['values']) for r in rows))
    if prior is not None:
        require(checksum(out)==checksum(prior),'changed direct purchase')
    return out


def chosen(pool,plans,pay):
    tasks={}
    def add(p,g,base=None):
        h=identity(pool,p,g,base)
        tasks.setdefault(h,(p,g,base))
        return h
    choices={str(g):[add(p,g) for p in ps] for g,ps in plans.items()}
    edges={str(r['g']):add(Plan.decode(r['receipt']),r['g'],plans[r['g']-1][0]) for r in pay['edges']}
    return tasks,choices,edges


def measure(pool,k,plans,pay,bench):
    tasks,levels,edges=chosen(pool,plans,pay)
    s=draw(k,'test')
    rows={}
    for h,(p,g,base) in tasks.items():
        raw=bench.run(config(pool,p,TEST,g,base),TEST,s,'vaporize',True)
        r=summarize(pool,p,raw,s)
        if base:
            r['field']=summarize(pool,base,raw,s)['field']
        r.update(values=raw['values'],digest=h)
        rows[h]=r
    return dict(series=SERIES,key=k,source=checksum(pay),levels=levels,edges=edges,
                rows=rows,samples=len(rows)*TEST)
