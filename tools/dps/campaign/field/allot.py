"""Fill missing four-gold expenditure profiles before opening holdout seeds.

Existing champions, alternatives, controls and personal plans are immutable.
Every legal pattern of character and weapon costs gets its own shortlist.
Unqualified results are discarded during the regular independent validation.
"""
from collections import Counter,defaultdict
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from . import batch
from .grid import splits
from .moves import render
from .neighborhood import reprice
from .pool import Library,VERSION,read,save,valid_performance
from .race import Race,BUDGETS,investment,fingerprint,stable_driver


def legal(pool):
    """Key by the public, interleaved eight-price vector, including entry fees."""
    return {tuple(v for i in range(4) for v in (int(pool.chars[i])+a[i],a[4+i])):a
            for a in splits(pool,4)}


def distance(pool,p,cost):
    return sum(abs(x-y) for x,y in zip(cost,investment(pool,p)))


def variants(pool,bases,neighbors,shape,cost,limit):
    """Borrow actual equipment from this team's other locked prices."""
    pool_key=pool.team.key
    rng=random.Random(stable_seed('split',VERSION,pool_key,cost))
    seen=set()
    def choices():
        front=reprice(pool,bases[0],4,shape)
        yield front
        ordered=sorted(bases,key=lambda p:distance(pool,p,cost))
        yield reprice(pool,ordered[0],4,shape)
        # Reuse an observed weapon and its own rolls whenever a member
        # switches between free and paid. Map price tiers back to four.
        members=list(front.members)
        for i,b in enumerate(bases[0].members):
            if (b.weapon in pool.paid[i])==bool(shape[4+i]):
                continue
            for donor in [*ordered,*neighbors]:
                item=donor.members[i]
                if (item.weapon in pool.paid[i])==bool(shape[4+i]):
                    members[i]=item
                    break
        fitted=reprice(pool,pool.tier(Plan(tuple(members),front.rotation),4),4,shape)
        yield fitted
        for p in neighbors[:3]:
            other=reprice(pool,pool.tier(p,4),4,shape)
            yield other
            yield fitted._replace(rotation=other.rotation)
        for p in ordered:
            other=reprice(pool,p,4,shape)
            yield other
            yield fitted._replace(rotation=other.rotation)
        for _ in range(4):
            q=fitted
            for i,b in enumerate(q.members):
                if rng.random()<.5:
                    ws=pool.paid[i] if shape[4+i] else pool.free[i]
                    w=rng.choice(ws[:5])
                    q=pool.switch_weapon(q,4,i,w,shape[4+i] or pool.free_rank(w))
            yield q
    for p in choices():
        pool.check(p,4)
        require(investment(pool,p)==cost,'changed allocation')
        code=fingerprint(render(pool,p,1))
        if code not in seen:
            seen.add(code)
            yield p
            if len(seen)==limit:
                break


def shortlist(race,pool,bases,neighbors,limit):
    eligible=legal(pool)
    covered={investment(pool,p) for p in bases}
    require(covered<=eligible.keys(),'bad existing spend')
    missing={cost:s for cost,s in eligible.items() if cost not in covered}
    first=[bases[0]]
    for cost,shape in missing.items():
        first.extend(variants(pool,bases,neighbors,shape,cost,limit))
    results=race.heat(first,1,0,len(first))
    require(bases[0] in results,'primary failed on search seeds')
    def reserve(data,cap):
        counts=Counter()
        for p in race.rank(data,final=True):
            c=investment(pool,p)
            if c in missing and counts[c]<cap:
                counts[c]+=1
                yield p
    if missing:
        finalists=list(reserve(results,2))
        refined=race.heat(finalists,5,1,len(finalists))
    else:
        refined={}
    choices={}
    for data in (refined,results):
        for p in reserve(data,1):
            choices.setdefault(investment(pool,p),(p,data[p]))
    require(choices.keys()==missing.keys(),'no runnable option for a legal allocation')
    def record(p,row):
        return dict(plan=p,id=fingerprint(render(pool,p,1)),n=row['n'],cost=investment(pool,p),
                    mean=round(row['mean'],3),strict=valid_performance(row),stable=stable_driver(row))
    return dict(names=pool.team.names,key=pool.team.key,gold=4,round=race.round,
                heats=race.trace,samples=race.samples,unique=len(results),errors=race.errors,
                finalists=[record(bases[0],results[bases[0]]),
                           *(record(p,r) for p,r in choices.values())],
                eligible=len(eligible),existing=len(covered))


def evaluate(job):
    path=batch.location(batch.ARGS.out,job['key'],4)
    if path.exists():
        return 0,0,0
    pool=batch.LIB.party(tuple(job['names']))
    require(job['key']==pool.team.key and job['gold']==4,'bad parent')
    bases=[Plan.decode(v) for v in job['plans']]
    neighbors=[Plan.decode(v) for v in job['neighbors']]
    race=Race(pool,batch.BENCH,4,batch.ARGS.id,BUDGETS['probe'])
    doc=shortlist(race,pool,bases,neighbors,batch.ARGS.tries)
    save(path,doc)
    return doc['unique'],doc['samples'],sum(doc['errors'].values())


def extend(pool,j,doc,n):
    """Append one candidate per missing allocation without changing old slots."""
    require(j['gold']==doc['gold']==4 and j['key']==doc['key']==pool.team.key and
            'supplement' not in j and 2<=n<=j['alt_n'],'wrong lock point or sample size')
    valid=legal(pool)
    existing={investment(pool,Plan.decode(p)) for p in j['plans']}
    require(len(existing)==doc['existing'] and len(valid)==doc['eligible'],'wrong coverage')
    anchor,*others=doc['finalists']
    require(anchor['id']==fingerprint(render(pool,Plan.decode(j['plans'][0]),1)),'changed parent')
    chosen={}
    for r in others:
        p=Plan.decode(r['plan'])
        pool.check(p,4)
        cost=investment(pool,p)
        require(cost==tuple(r['cost']) and cost not in chosen and cost not in existing and
                fingerprint(render(pool,p,1))==r['id'],'unexpected price or altered script')
        chosen[cost]=r['id']
        j['plans'].append(p)
    require(set(chosen)|existing==valid.keys(),'missing allocation')
    j['supplement']=dict(ids=list(chosen.values()),n=n,possible=len(valid))
    return Counter(teams=1,possible=len(valid),existing=len(existing),added=len(chosen),
                   trials=n*len(chosen))


def main():
    ap=batch.cli(__doc__)
    ap.add_argument('--n',type=int,default=48)
    ap.add_argument('--tries',type=int,default=8)
    ap.add_argument('--lock',type=Path,required=True)
    a=ap.parse_args()
    require(a.source.resolve()!=a.lock.resolve() and 2<=a.tries<=32 and a.version==VERSION,
            'separate input and output lock files required')
    source=read(a.source)
    require(not source['bad'] and source['version']==VERSION and source['catalog']==batch.digest(a.catalog)
            and 'supplement' not in source,'invalid starting lock')
    by_team=defaultdict(dict)
    for j in source['jobs']:
        by_team[j['key']][j['gold']]=j
    tasks=[]
    for group in by_team.values():
        nearest_prices=[g for g in (5,3,8,2,12,1,0,24) if g in group]
        tasks.append(dict(group[4],neighbors=[group[g]['plans'][0] for g in nearest_prices]))
    require(len(tasks)==len(source['teams']) and all(2<=a.n<=j['alt_n'] for j in tasks),
            'missing four-gold team or wrong sample size')
    require(not a.lock.exists() or read(a.lock).get('supplement',{}).get('parent')==batch.digest(a.source),
            'choose a new output lock')
    batch.run(a,tasks,task=evaluate,extra=dict(type='allocation',n=a.n,tries=a.tries))
    if (a.out/'pause').exists():
        return
    tally=Counter()
    lib=Library(a.catalog)
    for key,group in by_team.items():
        j=group[4]
        doc=read(batch.location(a.out,key,4))
        require(doc['round']==a.id,'unrelated search round')
        tally.update(extend(lib.party(tuple(j['names'])),j,doc,a.n))
    source['supplement']=dict(tally,n=a.n,parent=batch.digest(a.source),
                              manifest=batch.digest(a.out/'manifest.json'))
    save(a.lock,source)
    print('finished allocation',dict(tally),batch.digest(a.lock))


if __name__=='__main__':
    main()
