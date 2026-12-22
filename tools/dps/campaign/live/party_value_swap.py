"""Compare keeping a team and spending one more gold on any reachable team.

Every eligible roster gets the same short audition. The same paid inventory
is used for the no-buy counterfactual and for every +1 candidate. No test
score is consulted when shortlisting rosters, equipment or final policies.
"""
from collections import Counter
from random import Random

from ..model import require
from .engine import Score
from .party_gear import pool_for,budgets
from .party_joint import fresh,shuffle_supports
from .party_strings import compile_plan,summarize
from .party_value import GOLD,by_score,audition,digest
from .party_value_buy import pin
from .party_value_edge import FIRST,ROUND,stream
from .party_value_policy import pilot,seed,checksum
from .party_value_roster import assign,prices,layouts,purchase,wallet,placement
from .party_value_search import wide_pool,size
from .party_value_transfer import mapping,align
from .rules import Plan

SERIES='team-without-refunds-1'
RACE=((4,4),(2,12))
DEEP=(FIRST,ROUND,ROUND,ROUND,ROUND)
LIMITS=(4,4,4,2,2)
CHOICE=512
VERIFY=2048


def fixed(*args):
    return seed(SERIES,*args)


def accounts(c,refs):
    """Merge equal holdings, even when free allies or weapon wearers differ."""
    stamps={}
    for key in sorted(refs):
        pool=wide_pool(key,c)
        for g in GOLD[:-1]:
            plan=refs[key][g][0]
            owned=wallet(key,placement(pool,plan))
            require(owned.cost==g,'wrong source tier')
            stamps.setdefault(owned,[]).append(key)
    return {str(i):dict(owned=owned,keys=keys,lead=keys[0])
            for i,(owned,keys) in enumerate(sorted(stamps.items(),key=lambda a:(a[0].cost,a[0])))}


def matched(job,g,pool,options):
    """The survey kept all trial scores, not just the unconstrained winners."""
    bs=budgets(tuple(pool.chars),g)
    allowed=set(options)
    row=job['levels'][g-3]
    ids=[(v,bs[i%len(bs)],i//len(bs)) for i,v in enumerate(row['v']) if bs[i%len(bs)] in allowed]
    ids.sort(key=lambda x:-x[0])
    require(len(ids)>=2 and row['g']==g,'missing reachable prices')
    # Try a different payment when possible and otherwise the next opener.
    winner=ids[0]
    runner=next((x for x in ids[1:] if x[1]!=winner[1]),ids[1])
    return .7*winner[0]+.3*runner[0],(winner,runner)


def novel(pool,p,g,rng,seen):
    for i in range(200):
        q=p if not i else fresh(pool,shuffle_supports(pool,p,rng),rng)
        h=digest(pool,q,g)
        if h not in seen:
            seen.add(h)
            return q,h
    raise ValueError('no distinct feasible scripts')


def propose(data,c,job,owned,g,lead,source):
    k=job['key']
    options=prices(owned,k,g,c)
    pool=wide_pool(k,c)
    raw=pilot(job)[g-3]
    fit,rank=matched(job,g,pool,options)
    leaders=audition(k,pool_for(k,c))
    order=by_score(job['opening'])
    slots=mapping(lead,k,data)
    rng=Random(fixed(owned,g,k,'audition'))
    out=[]
    seen=set()
    for j,(_,b,idx) in enumerate(rank):
        own=leaders[order[idx]]
        choices=list(layouts(owned,k,b,pool))
        rng.shuffle(choices)
        # Preserve affordable original weapons, breaking ties at random.
        item=max(choices,key=lambda t:sum(bool(w) and w==m.weapon
                 for w,m in zip(t.weapons,own.members)))
        other=align(pool,lead,source,own,slots,j*2)
        for original in (own,other):
            p,h=novel(pool,assign(pool,original,item),g,rng,seen)
            require(placement(pool,p)==item,'price drift in audition')
            out.append((p,h))
    return pool,[raw,fit],out


def shortlist(data,c,job,owned,g,lead,source,engine):
    pool,estimated,out=propose(data,c,job,owned,g,lead,source)
    bench=engine(pool)
    ids=list(range(RACE[0][0]))
    rows=[]
    for j,(keep,repeats) in enumerate(RACE):
        s=fixed(owned,g,'audition',j)
        ids=ids[:keep]
        values=[bench.run(compile_plan(pool,out[i][0],repeats,g),repeats,s,'vaporize')['mean']
                for i in ids]
        rows.append(values)
        ids=[ids[i] for i in by_score(values)]
    return dict(scores=[*estimated,max(rows[-1])],values=rows,hashes=[h for p,h in out],
                warm=[out[i][0] for i in ids])


def nominate(keys,screen,owned,g):
    require(set(keys)<=set(screen) and all(min(r['scores'])>0 and len(r['scores'])==3
              for r in screen.values()),'no retained control')
    others=sorted(set(screen)-set(keys))
    ranks=[sorted(others,key=lambda k:(-screen[k]['scores'][j],k)) for j in range(3)]
    recommendations={m:r[:n] for m,r,n in zip(('unrestricted','affordable','measured'),ranks,(1,1,2))}
    keep=list(dict.fromkeys(sum(recommendations.values(),[])+ranks[-1]))[:4]
    left=sorted(set(others)-set(keep))
    if left:
        keep.append(Random(fixed(owned,g,'reserve')).choice(left))
    return dict(selected=[*keys,*keep],picks=recommendations,eligible=len(screen))


def controls(pool,k,owned,g,screen,refs):
    starts=[Plan.decode(q) for q in screen['warm']]
    require(len(starts)==2 and all(sum(placement(pool,p).price)==g and
           bool(purchase(owned,wallet(k,placement(pool,p))))==(g>owned.cost) for p in starts),
           'infeasible audition')
    return list(dict.fromkeys(starts+refs.get(k,{}).get(g,[])))


def test_layouts(pool,k,owned,g,starts,measure):
    """At least two policies per reachable exact receipt, with matched seeds."""
    menu={}
    for b in prices(owned,k,g,pool.catalog):
        for item in layouts(owned,k,b,pool):
            seen=set()
            candidates=[]
            rng=Random(fixed(owned,g,k,item,'new'))
            for origin in starts:
                q=assign(pool,origin,item)
                h=digest(pool,q,g)
                if h in seen:
                    continue
                seen.add(h)
                candidates.append(q)
            while len(candidates)<2:
                q,_=novel(pool,candidates[0],g,rng,seen)
                candidates.append(q)
            rank=[(p,measure(p,4,'place')) for p in candidates]
            menu[item]=sorted(rank,key=lambda r:-r[1].mean)
    return menu


def distinct(k,ranked,n):
    # Give different purchases a chance before duplicating the wearer assignment.
    by_receipt={}
    for item in ranked:
        by_receipt.setdefault(wallet(k,item),item)
    return list(dict.fromkeys([*by_receipt.values(),*ranked]))[:n]


def tune(pool,k,owned,g,item,starts,parents,seen,j,measure):
    rng=Random(fixed(owned,g,k,item,'tune',j))
    receipt=parents[0][0]
    race=DEEP[j]
    plans=[]
    for p,_ in stream(pool,receipt,g,starts,parents,rng,j):
        q=pin(pool,p,receipt)
        h=digest(pool,q,g)
        if h in seen:
            continue
        seen.add(h)
        plans.append(q)
        if len(plans)==race[0][0]:
            break
    for ix,(width,n) in enumerate(race):
        if ix:
            plans=list(dict.fromkeys([receipt,*[p for p,_ in ranked]]))[:width]
        require(len(plans)==width and all(placement(pool,p)==item for p in plans),
                'changed paid gear or stalled search')
        ranked=sorted(((p,measure(p,n,'tune',j,ix)) for p in plans),key=lambda x:-x[1].mean)
    return ranked


def optimize(pool,k,owned,g,screen,refs,bench):
    counts=Counter()
    def measure(p,n,phase,*args):
        counts[phase]+=n
        s=fixed(owned,g,phase,*args)
        raw=bench.run(compile_plan(pool,p,n,g),n,s,'vaporize')
        return Score(raw,s)
    starts=controls(pool,k,owned,g,screen,refs)
    menu=test_layouts(pool,k,owned,g,starts,measure)
    rank=sorted(menu,key=lambda t:-menu[t][0][1].mean)
    # Do not lose the actual 64-generation starting plan or its feasible alternatives.
    original=[p for p in refs.get(k,{}).get(g,[]) if placement(pool,p) in menu]
    shortlist=distinct(k,rank,LIMITS[0])
    seen={x:{digest(pool,p,g) for p,_ in menu[x]} for x in shortlist}
    rows=[dict(item=item,results=[r.mean for _,r in menu[item]]) for item in rank]
    choices=list(dict.fromkeys(original+[menu[x][0][0] for x in shortlist]))
    trace=[]
    for j,limit in enumerate(LIMITS):
        shortlist=shortlist[:limit]
        for item in shortlist:
            menu[item]=tune(pool,k,owned,g,item,starts,menu[item],seen[item],j,measure)
        shortlist.sort(key=lambda t:-menu[t][0][1].mean)
        trace.append([[t,menu[t][0][1].mean] for t in shortlist])
        if j+1==len(DEEP) or LIMITS[j+1]<limit:
            choices.extend(menu[x][0][0] for x in shortlist)
    final=[(p,measure(p,CHOICE,'choose').mean) for p in dict.fromkeys(choices)]
    final.sort(key=lambda r:-r[1])
    require(counts==costs(rows,len(final)),'partial tuning')
    return dict(team=k,g=g,menu=rows,trace=trace,final=final,counts=dict(counts),
                ref=checksum(screen),plan=final[0][0],score=final[0][1])


def costs(rows,count):
    return dict(place=4*sum(len(r['results']) for r in rows),choose=CHOICE*count,
                tune=sum(min(len(rows),n)*size(race) for n,race in zip(LIMITS,DEEP)))


def select(group,levels,refs,c):
    """Lock the same-team, alternative and no-purchase choices at once."""
    owned=group['owned']
    keys=group['keys']
    best={}
    tasks={}
    def add(k,g,p):
        pool=wide_pool(k,c)
        h=digest(pool,p,g)
        item=placement(pool,p)
        basket=wallet(k,item)
        require(basket.cost==g and bool(purchase(owned,basket))==(g>owned.cost),'illegal finalist')
        tasks.setdefault(h,dict(team=k,g=g,plan=p,item=item))
        return h
    choices={k:dict(base=add(k,owned.cost,refs[k][owned.cost][0])) for k in keys}
    for step,rows in enumerate(levels):
        g=owned.cost+step
        require(set(keys)<=set(rows),'control absent')
        ids={}
        for k,r in rows.items():
            require((r['team'],r['g'])==(k,g) and (r['score'],r['plan'])==
                    (r['final'][0][1],r['final'][0][0]) and
                    r['score']==max(x[1] for x in r['final']),'not the selection leader')
            ids[k]=add(k,g,Plan.decode(r['plan']))
        top=min(rows,key=lambda k:(-rows[k]['score'],k))
        best[str(g)]=top
        for k in keys:
            choices[k]['same' if not step else 'paid']=ids[k]
            choices[k]['free' if not step else 'open']=ids[top]
    return dict(owned=owned,choices=choices,best=best,tasks=tasks,source=checksum(levels))


def verify(c,owned,h,t,engine):
    k,g=t['team'],t['g']
    p=Plan.decode(t['plan'])
    pool=wide_pool(k,c)
    require(digest(pool,p,g)==h,'changed policy')
    s=fixed(owned,'test')
    raw=engine(pool).run(compile_plan(pool,p,VERIFY,g),VERIFY,s,'vaporize',True)
    row=summarize(pool,p,raw,s)
    row.update(values=raw['values'],digest=h)
    return row
