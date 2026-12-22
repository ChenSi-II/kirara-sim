"""Search for parties missed by the first inexpensive audition.

A donor is one of the 112 training parties, never a validation score or
an older hand-built party. One control proposes local motions for the
same prices as the donor arm. Every imported motion is compiled against
the target party with that party's actual equipment and talent rules.
"""
from collections import Counter
from itertools import permutations
from random import Random

from ..model import require
from .party_deep import route
from .party_gear import budgets,pool_for
from .party_joint import fresh,shuffle_supports
from .party_net import encode as tags
from .party_value import GOLD,DRIVER,apply_cost,draw_weapons,spend,unpack,digest
from .party_value_policy import (TRAIN,QUOTA,checksum,pilot,prediction,features,
                                 seed as original_seed)
from .party_value_search import wide_pool,size
from .party_strings import compile_plan
from .rotations import ORDERS
from .rules import Plan,allocation

SERIES='open-neighbors-1'
RACE=((12,2),(3,8),(1,24))
ARMS=('native','transfer')
METHODS=('pilot','learned',*ARMS)
GOALS=('four','step4','step5')
SPOTS=(8,4,4)
SIZES=(64,12,4)
DONORS=4
CHECKS=sum(size(RACE) for _ in GOLD)*len(ARMS)


def seed(*parts):
    return original_seed(SERIES,*parts)


def style(data,k):
    """Functional party features without names or any outcome labels."""
    r=route(data,k)
    x=[0.]*30
    for i,v in tags(r,dict.fromkeys(k.split('+'),0)):
        if i<len(x):
            x[i]=float(v)
    return x


def training(sources,jobs,data):
    require(len(sources)==TRAIN,'wrong donor group')
    out={}
    for k,lock in sources.items():
        require(lock['key']==k and lock['stage']==0 and [r['g'] for r in lock['levels']]==list(GOLD),
                'wrong transfer source')
        leaders=[Plan.decode(x['locked'][0]) for x in lock['levels']]
        require(all(a['ranks'][0][0]==a['locked'][0] for a in lock['levels']),
                'unlocked donor')
        y=[x['ranks'][0][1] for x in lock['levels']]
        out[k]=dict(style=style(data,k),members=set(k.split('+')),plans=leaders,
                    score=y,growth=[a/b for a,b in zip(y,pilot(jobs[k]))])
    return out


def donors(key,data,train):
    """Try proximity, one shared optional ally, strength and improvement."""
    x=style(data,key)
    names=set(key.split('+'))
    require(key not in train,'cannot transfer into a donor')
    distance={k:sum((a-b)**2 for a,b in zip(x,d['style'])) for k,d in train.items()}
    overlap={k:len(names & d['members']) for k,d in train.items()}
    result=[]
    for j in range(len(GOLD)):
        remaining=set(train)
        def pick(rank):
            selected=min(remaining,key=lambda t:(rank(t),t))
            remaining.remove(selected)
            return selected
        ids=[pick(lambda k:distance[k]),
             pick(lambda k:(-overlap[k],-train[k]['score'][j])),
             pick(lambda k:-train[k]['score'][j]),
             pick(lambda k:-train[k]['growth'][j])]
        require(len(set(ids))==DONORS,'duplicate donors')
        result.append(ids)
    return result


def mapping(source,target,data):
    """Match slots by identity first, then by element and function."""
    a=(DRIVER,*source.split('+'))
    b=(DRIVER,*target.split('+'))
    def mismatch(i,j):
        if a[i]==b[j]:
            return 0.
        x,y=data[a[i]],data[b[j]]
        return (int(x['element']!=y['element'])+int(not (set(x['roles'])&set(y['roles'])))+
              abs(x['app']-y['app'])/3+abs(x['off']-y['off'])/3+abs(x['supply']-y['supply'])/3+
              abs((x['window'] or 0)-(y['window'] or 0))/20)
    choices=[(0,*q) for q in permutations((1,2,3)) if
             all(a[i] not in b or b[j]==a[i] for i,j in enumerate(q,1))]
    require(choices,'missing slot alignment')
    return min(choices,key=lambda q:(sum(mismatch(i,j) for i,j in enumerate(q)),q))


def align(pool,source,p,base,slots,mode):
    """Never transplant a missing support's command index to its replacement."""
    src=(DRIVER,*source.split('+'))
    target=pool.team.names
    r=list(p.rotation)
    members=list(base.members)
    r[0]=ORDERS.index(tuple(slots[i] for i in ORDERS[p.rotation[0]])) if mode!=2 else base.rotation[0]
    for i,j in enumerate(slots):
        same=src[i]==target[j]
        if j:
            r[j+1]=p.rotation[i+1] if same and mode!=2 else base.rotation[j+1]
        if same and (mode!=2 or not j):
            members[j]=p.members[i]
    if len(r)>=14:
        # Weave bits refer to character slots while split indices refer to
        # visit order. The third variant keeps the target's own support block.
        r[13]=sum(1<<(slots[i]-1) for i in (1,2,3) if r[13] & (1<<(i-1)))
        if mode==2:
            r[12:14]=base.rotation[12:14] if len(base.rotation)>=14 else (0,0)
    if pool.dims[-1]==1:
        r[5]=0
        if len(r)>=14:
            r[13]=0
    return Plan(tuple(members),tuple(r))


def near(pool,source,p,slots,base,g):
    """Find a legal vector closest to the cost of the transported team."""
    original=allocation(p,(DRIVER,*source.split('+')),pool.catalog)
    request=[0]*8
    for i,j in enumerate(slots):
        request[2*j:2*j+2]=original[2*i:2*i+2]
    reference=spend(pool,base)
    def dist(a,b):
        return sum(abs(x-y) for x,y in zip(a,b))
    return min(budgets(tuple(pool.chars),g),key=lambda b:(dist(b,request),dist(b,reference),b))


def construct(pool,k,data,train,leaders,ids,g):
    """Twelve distinct scripts per arm with identical eight-dimensional costs.

    Arm 0 makes a new support order and multi-phrase rotation locally.
    Arm 1 borrows strong actions from a training party and may copy
    equipment only on shared members. Both arms retain all target rules.
    """
    groups={a:[] for a in ARMS}
    seen={a:set() for a in ARMS}
    log=[]
    for mode in range(3):
        for ix,source in enumerate(ids):
            rng=Random(seed(k,g,mode,ix,'generate'))
            donor=train[source]['plans'][g-3]
            slots=mapping(source,k,data)
            base=leaders[(ix+mode)%2]
            target=near(pool,source,donor,slots,base,g) if mode==0 else spend(pool,base)
            ws=draw_weapons(pool,rng)
            candidate=apply_cost(pool,align(pool,source,donor,base,slots,mode),target,ws)
            control=apply_cost(pool,base,target,ws)
            motions={}
            for label,p in (('transfer',candidate),('native',control)):
                own=Random(seed(k,g,mode,ix,label))
                for turn in range(1000):
                    q=p
                    if turn or label=='native':
                        q=shuffle_supports(pool,q,own)
                    if label=='native':
                        q=fresh(pool,q,own)
                    h=digest(pool,q,g)
                    if h not in seen[label]:
                        break
                else:
                    raise ValueError('insufficient unique transfers')
                require(spend(pool,q)==target,'mismatched pair')
                seen[label].add(h)
                groups[label].append(q)
                motions[label]=[h,turn]
            log.append(dict(source=source,mapping=slots,mode=mode,cost=target,draw=motions))
    require(all(len(v)==RACE[0][0] for v in groups.values()),'unbalanced comparison')
    return groups,log


def order(values):
    """Preserve the tie order from the preceding round."""
    ids=list(range(RACE[0][0]))
    for i,vals in enumerate(values):
        require(len(ids)==len(vals)==RACE[i][0] and min(vals)>0,'incomplete scoring')
        ids=[idx for idx,v in sorted(zip(ids,vals),key=lambda p:-p[1])]
        ids=ids[:RACE[i+1][0] if i+1<len(RACE) else 1]
    return ids


def duel(pool,key,g,groups,bench):
    out={}
    for label,plans in groups.items():
        history=[]
        for j,(_,n) in enumerate(RACE):
            s=seed(key,'duel',j)
            history.append([bench.run(compile_plan(pool,plans[i],n,g),n,s,'vaporize')['mean']
                            for i in order(history)])
        idx=order(history)[0]
        out[label]=dict(scores=history,choice=idx,digest=digest(pool,plans[idx],g))
    return out


def run(job,ids,data,c,train,bench):
    k=job['key']
    pool=wide_pool(k,c)
    warm=unpack(job,pool_for(k,c))
    items=[]
    for g,subset in zip(GOLD,ids):
        groups,log=construct(pool,k,data,train,warm[g],subset,g)
        items.append(dict(g=g,draw=checksum(log),results=duel(pool,k,g,groups,bench)))
    return dict(series=SERIES,key=k,donors=ids,tiers=items,samples=CHECKS)


def audit(job,ids,data,c,train,record):
    k=job['key']
    pool=wide_pool(k,c)
    require(record['key']==k and record['series']==SERIES and record['samples']==CHECKS and
            record['donors']==ids and [r['g'] for r in record['tiers']]==list(GOLD),'invalid duel')
    warm=unpack(job,pool_for(k,c))
    for tier,subset in zip(record['tiers'],ids):
        g=tier['g']
        groups,log=construct(pool,k,data,train,warm[g],subset,g)
        require(checksum(log)==tier['draw'] and set(tier['results'])==set(ARMS),'changed inputs')
        for label,plans in groups.items():
            r=tier['results'][label]
            require(len(r['scores'])==len(RACE) and order(r['scores'])==[r['choice']] and
                    digest(pool,plans[r['choice']],g)==r['digest'],'different duel winner')


def forecast(data,jobs,models,records):
    """Compare nominations. Independent verification is not an input."""
    rows,_=features(data,jobs)
    result={}
    for k,r in records.items():
        pred=prediction(rows[k],models)
        choices=dict(pilot=pilot(jobs[k]),
                     learned=[pred['learn']-pred['learn4'],pred['learn'],pred['learn']+pred['learn5']])
        for which in ARMS:
            choices[which]=[edge['results'][which]['scores'][-1][0] for edge in r['tiers']]
        result[k]=choices
    return result


def recommend(keys,pred,limits,audit=False):
    """The same shortlist sizes and eligibility for each method."""
    result={}
    for method in METHODS:
        def values(k):
            return pred[k][method]
        labels={}
        for j,(metric,n) in enumerate(zip(GOALS,limits)):
            allowed=list(keys)
            if j and not audit:
                # Target-tier competitiveness is defined once by the
                # original census, not an extra advantage of the new method.
                allowed=sorted(keys,key=lambda k:(-pred[k]['pilot'][j],k))[:len(keys)//2]
            def objective(k):
                y=values(k)
                return y[j]-y[j-1] if j else y[1]
            labels[metric]=sorted(allowed,key=lambda k:(-objective(k),k))[:n]
            require(len(labels[metric])==n,'missing referrals')
        result[method]=labels
    return result


def decide(pred,design,excluded):
    audit=design['audit']
    require(set(audit)<=set(excluded) and not set(design['train'])&set(pred)
            and set(audit)<=set(pred),'invalid splits')
    sample=recommend(audit,pred,[QUOTA]*3,True)
    remaining=sorted(set(pred)-set(excluded))
    full=recommend(remaining,pred,SPOTS)
    ids={}
    for m,group in full.items():
        for label,keys in group.items():
            for k in keys:
                ids.setdefault(k,[]).append(m+'/'+label)
    require(len(ids)<=SIZES[0],'excess nominations')
    # Duplicate seats go first to high four-cost estimates with new allies,
    # then to the best aggregate ranks, independent of character identity.
    ranks=Counter()
    for method in METHODS:
        for pos,t in enumerate(sorted(remaining,key=lambda k:(-pred[k][method][1],k))):
            ranks[t]+=pos
    ordered=sorted(remaining,key=lambda k:(ranks[k],k))
    represented=set().union(*(k.split('+') for k in ids))
    count=0
    for k in ordered:
        if len(ids)==SIZES[0] or count==8:
            break
        if set(k.split('+'))-represented:
            ids[k]=['diverse']
            count+=1
            represented.update(k.split('+'))
    for k in ordered:
        if len(ids)==SIZES[0]:
            break
        ids.setdefault(k,['blend'])
    require(len(ids)==SIZES[0] and not set(excluded)&set(ids),'repeat transfer team')
    return dict(series=SERIES,audit=sample,full=full,first=ids,available=len(remaining),
                prediction=checksum({k:pred[k] for k in sorted(pred)}))


def advance(scores,j):
    """Prioritize four-cost leaders, with separate seats for both slopes."""
    require(len(scores)==SIZES[j-1] and j in (1,2),'partial transfer cohort')
    quotas=(6,1,1,2,2) if j==1 else (2,0,0,1,1)
    labels=('四金前列','三金前列','五金前列','第四金增幅','第五金增幅')
    winners={}
    for pos,(label,n) in enumerate(zip(labels,quotas)):
        index=(1,0,2,1,2)[pos]
        ordered=sorted(scores,key=lambda k:(-scores[k][index],k))
        if pos>=3:
            ordered=sorted(ordered[:max(SIZES[j],len(ordered)//2)],
                           key=lambda k:scores[k][index-1]-scores[k][index])
        for k in ordered:
            if not n:
                break
            if k not in winners:
                winners[k]=label
                n-=1
    require(len(winners)==SIZES[j],'incomplete transfer gate')
    return winners
