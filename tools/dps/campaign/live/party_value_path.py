"""Reachable 3 -> 4 -> 5 paths. Item identities are monotone.

Two different purchase orders can lead to exactly the same five-gold bill.
Enumerate both transitions but optimize the end policy only once. None of
the proposals for five gold see the earlier purchase validation samples.
"""
from collections import Counter
from random import Random

from ..model import require
from .engine import Score
from .party_gap_report import delta
from .party_joint import shuffle_supports,fresh
from .party_strings import summarize
from .party_value_buy import purchases,pin,invoice,inspect,identity,config
from .party_value_edge import stream,FIRST,ROUND,CHOICE,TEST
from .party_value_policy import seed,checksum
from .party_value_receipts_report import decisions as audit_first
from .party_value_search import size
from .rules import Plan

SERIES='nonrefundable-path-1'
METHODS=('front','balanced','end')
OPEN=4
REPEATS=6
KEEP=96
EXTRA=16
ROUNDS=4


def draw(*args):
    return seed(SERIES,*args)


def stages(pool,source,edge):
    """Each middle leader belongs to exactly one additional invoice."""
    audit_first(pool,source,edge,4)
    start=Plan.decode(edge['base'])
    mid=[]
    for row in edge['rows']:
        fixed=Plan.decode(row['receipt'])
        selected=Plan.decode(row['proposal']) if row['switch'] else fixed
        mid.append(dict(initial=fixed,chosen=selected,base=None if row['switch'] else start,
                        score=max(row['fixedScore'],row['flexScore']),axis=row['axis']))
    refs=[Plan.decode(p) for p in source['levels'][2]['locked']]
    return start,mid,refs


def enumerate_ends(pool,mid):
    """Preserve every ordered path, but deduplicate on exact paid identity."""
    nodes={}
    for i,m in enumerate(mid):
        p=m['initial']
        for q in purchases(pool,p):
            bill=invoice(pool,q)
            axis=inspect(pool,p,q)
            item=nodes.setdefault(bill,dict(receipt=q,parents={}))
            require(item['receipt']==q and i not in item['parents'],'path lost at merge')
            item['parents'][i]=axis
    items=list(nodes.values())
    for t in items:
        require(1<=len(t['parents'])<=2,'unexpected path multiplicity')
        t['preferred']=min(t['parents'],key=lambda i:(-mid[i]['score'],i))
    return items


def opening(pool,mid,refs,node,k,index):
    """Give all end bills the same number of starting proposals.

    Prefer the selected four-gold policies from both possible orders, then
    independent five-gold leaders and the unchanged baseline allocation.
    """
    receipt=node['receipt']
    rng=Random(draw(k,index,'open'))
    parents=[mid[i]['chosen'] for i in sorted(node['parents'],key=lambda i:(-mid[i]['score'],i))]
    seeds=[parents[0],refs[0],*parents[1:],*refs[1:],receipt]
    found={}
    for i in range(2000):
        if i<len(seeds):
            source=seeds[i]
        else:
            source=shuffle_supports(pool,rng.choice(seeds),rng)
            if i%3==0:
                source=fresh(pool,source,rng)
        q=pin(pool,source,receipt)
        found.setdefault(identity(pool,q,5),q)
        if len(found)==OPEN:
            return found
    raise ValueError('no distinct starts for bill')


def policy_order(mid,nodes,ids,scores,first):
    """Use the strongest compatible middle for goals involving both tiers."""
    preferred=lambda t:mid[nodes[t]['preferred']]['score']
    return dict(
        front=sorted((t for t in ids if first in nodes[t]['parents']),key=lambda t:(-scores[t],t)),
        balanced=sorted(ids,key=lambda t:(-scores[t]-preferred(t),-scores[t],t)),
        end=sorted(ids,key=lambda t:(-scores[t],-preferred(t),t)))


def qualify(mid,nodes,ids,scores,first,extra=False):
    """Preserve every second purchase for the greedy choice and at least one
    end for every first purchase. Later rounds alternate the three objectives.
    """
    order=policy_order(mid,nodes,ids,scores,first)
    kept={}
    if not extra:
        kept.update(dict.fromkeys(order['front']))
        for i in range(len(mid)):
            best=next(t for t in order['end'] if i in nodes[t]['parents'])
            kept[best]=None
    goal=min(len(ids),EXTRA if extra else max(KEEP,len(kept)))
    for rank in range(len(ids)):
        for name in METHODS:
            if len(kept)==goal:
                break
            if rank<len(order[name]):
                kept[order[name][rank]]=None
        if len(kept)==goal:
            break
    require(len(kept)==goal,'incomplete survivor list')
    return list(kept)


def select(mid,nodes,ids,scores,first):
    ranks=policy_order(mid,nodes,ids,scores,first)
    result={}
    for m in METHODS:
        end=ranks[m][0]
        start=first if m=='front' else nodes[end]['preferred']
        require(start in nodes[end]['parents'],'impossible purchase order')
        result[m]=[start,end]
    return result


def tune(pool,receipt,refs,parents,key,i,j,measure):
    """Tune an invoice, shielding the incumbent on every elimination."""
    label='adjust' if j else 'init'
    race=ROUND if j else FIRST
    rng=Random(draw(key,label,i,j))
    best=parents[0][0]
    offers={identity(pool,best,5):best}
    for q,_ in stream(pool,receipt,5,refs,parents,rng,j):
        candidate=pin(pool,q,receipt)
        offers.setdefault(identity(pool,candidate,5),candidate)
        if len(offers)==race[0][0]:
            break
    chosen=list(offers.values())
    trace=[]
    for depth,(n,reps) in enumerate(race):
        if depth:
            chosen=list(dict.fromkeys([best,*[p for p,s in ordered]]))[:n]
        require(len(chosen)==n,'incorrect retune width')
        ordered=sorted(((p,measure(p,reps,label,j,depth)) for p in chosen),key=lambda v:-v[1].mean)
        trace.append([identity(pool,ordered[0][0],5),ordered[0][1].mean])
    return ordered,dict(gen=j,candidates=checksum(list(offers)),best=trace)


def ledger(n,passed,champions):
    return dict(open=n*OPEN*REPEATS,init=passed*size(FIRST),adjust=champions*ROUNDS*size(ROUND),
                lock=passed*CHOICE)


def optimize(pool,bench,source,edge,progress):
    key=source['key']
    start,mid,refs=stages(pool,source,edge)
    nodes=enumerate_ends(pool,mid)
    first=edge['flex']
    counts=Counter()
    def measure(p,n,phase,j=0,depth=0):
        s=draw(key,phase,j,depth)
        raw=bench.run(config(pool,p,n,5),n,s,'vaporize')
        counts[phase]+=n
        return Score(raw,s)
    elites={}
    pilots={}
    screen=[]
    for i,node in enumerate(nodes):
        candidates=opening(pool,mid,refs,node,key,i)
        rated=[(p,measure(p,REPEATS,'open')) for p in candidates.values()]
        pilot=[s.mean for _,s in rated]
        best=max(rated,key=lambda a:a[1].mean)
        elites[i]=[best]
        pilots[i]=best[1].mean
        screen.append(dict(digest=checksum(list(candidates)),scores=pilot))
        progress('screen',i+1,len(nodes))
    allowed=qualify(mid,nodes,range(len(nodes)),pilots,first)
    trials={}
    ranking={}
    for pos,i in enumerate(allowed,1):
        node=nodes[i]
        parents,trace=tune(pool,node['receipt'],refs,elites[i],key,i,0,measure)
        elites[i]=parents
        trials[i]=dict(id=i,path=[[j,a] for j,a in node['parents'].items()],trace=[trace])
        ranking[i]=parents[0][1].mean
        progress('refine',pos,len(allowed))
    deep=qualify(mid,nodes,allowed,ranking,first,True)
    for pos,i in enumerate(deep):
        for j in range(1,ROUNDS+1):
            parents,trace=tune(pool,nodes[i]['receipt'],refs,elites[i],key,i,j,measure)
            trials[i]['trace'].append(trace)
            elites[i]=parents
            progress('deep',pos*ROUNDS+j,len(deep)*ROUNDS)
    scores={}
    for j,i in enumerate(allowed,1):
        p=elites[i][0][0]
        s=measure(p,CHOICE,'lock')
        scores[i]=s.mean
        trials[i].update(plan=p,score=s.mean)
        progress('lock',j,len(allowed))
    choices=select(mid,nodes,allowed,scores,first)
    require(dict(counts)==ledger(len(nodes),len(allowed),len(deep)),'wrong tuning budget')
    return dict(key=key,series=SERIES,source=checksum(source),edge=checksum(edge),
                routes=sum(len(t['parents']) for t in nodes),scan=screen,deep=deep,
                trials=list(trials.values()),choices=choices,counts=dict(counts))


def check(pool,source,edge,lock):
    """Recreate all offered pairings, the shortlists and the three decisions."""
    start,mid,refs=stages(pool,source,edge)
    nodes=enumerate_ends(pool,mid)
    key=source['key']
    first=edge['flex']
    require(lock['series']==SERIES and lock['source']==checksum(source) and
            lock['edge']==checksum(edge) and lock['key']==key and
            lock['routes']==sum(len(t['parents']) for t in nodes) and
            len(lock['scan'])==len(nodes),'wrong inputs')
    pilots={}
    for i,node in enumerate(nodes):
        x=lock['scan'][i]
        start_set=opening(pool,mid,refs,node,key,i)
        require(x['digest']==checksum(list(start_set)) and len(x['scores'])==OPEN and
                min(x['scores'])>0,'opening changed')
        pilots[i]=max(x['scores'])
    allowed=qualify(mid,nodes,range(len(nodes)),pilots,first)
    require(allowed==[z['id'] for z in lock['trials']],'incorrect pruning')
    ranking={}
    scores={}
    plans={}
    for entry in lock['trials']:
        i=entry['id']
        node=nodes[i]
        require(entry['path']==[[j,a] for j,a in node['parents'].items()] and
                len(entry['trace'])==(ROUNDS+1 if i in lock['deep'] else 1),'incorrect invoice')
        for j,x in enumerate(entry['trace']):
            require(x['gen']==j and len(x['candidates'])==64 and
                    len(x['best'])==len(ROUND if j else FIRST) and
                    min(v[1] for v in x['best'])>0,'wrong number of phases')
        ranking[i]=entry['trace'][0]['best'][-1][1]
        scores[i]=entry['score']
        p=Plan.decode(entry['plan'])
        require(invoice(pool,p)==invoice(pool,node['receipt']) and
                identity(pool,p,5)==entry['trace'][-1]['best'][-1][0],'paid items changed')
        plans[i]=p
    deep=qualify(mid,nodes,allowed,ranking,first,True)
    require(min(scores.values())>0 and deep==lock['deep'] and
            lock['counts']==ledger(len(nodes),len(allowed),len(deep)) and
            lock['choices']==select(mid,nodes,allowed,scores,first),'changed decisions')
    return start,mid,refs,nodes,plans


def candidates(pool,source,edge,lock):
    start,mid,refs,nodes,plans=check(pool,source,edge,lock)
    variants={}
    def add(p,g,b=None):
        h=identity(pool,p,g,b)
        variants.setdefault(h,(p,g,b))
        return h
    base=add(start,3)
    paths=dict(open=[base,add(Plan.decode(edge['independent']),4),add(refs[0],5)])
    names={}
    for method,(i,j) in lock['choices'].items():
        t=mid[i]
        paths[method]=[base,add(t['chosen'],4,t['base']),add(plans[j],5)]
        names[method]=[[t['initial'],t['axis']],[nodes[j]['receipt'],nodes[j]['parents'][i]]]
    return variants,paths,names


def verify(pool,bench,source,edge,lock,progress):
    variants,paths,_=candidates(pool,source,edge,lock)
    s=draw(source['key'],'verify')
    rows={}
    for i,(h,(p,g,b)) in enumerate(variants.items(),1):
        raw=bench.run(config(pool,p,TEST,g,b),TEST,s,'vaporize',True)
        r=summarize(pool,p,raw,s)
        if b:
            r['field']=summarize(pool,b,raw,s)['field']
        r.update(digest=h,values=raw['values'])
        rows[h]=r
        progress('verify',i,len(variants))
    return dict(series=SERIES,source=checksum(lock),paths=paths,rows=rows,verified=TEST*len(rows))


def summary(lock,test):
    paths=test['paths']
    rows=test['rows']
    saved={}
    for method,path in paths.items():
        a=[rows[h] for h in path]
        vs=[delta(x,rows[ref]) for x,ref in zip(a[1:],paths['front'][1:])]
        saved[method]=dict(dps=[x['dps'] for x in a],vs=vs,
                           steps=[delta(a[i],a[i-1]) for i in (1,2)])
    return dict(key=lock['key'],routes=lock['routes'],bills=len(lock['scan']),
                tuned=len(lock['trials']),verified=test['verified'],
                selection=sum(lock['counts'].values()),methods=saved)
