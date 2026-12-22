"""Choose the next purchase from a locked lower-tier policy.

Every compatible limited weapon in the experiment catalog, every possible
refinement and every paid constellation receives a fixed-script evaluation
and a retuning budget. Extra search covers every possible purchase axis.
"""
from collections import Counter
from hashlib import sha256
from random import Random

from ..model import require
from .engine import Score
from .party_gear import budgets
from .party_joint import shuffle_supports,fresh
from .party_refine import local_offers
from .party_strings import summarize
from .party_value import GOLD
from .party_value_buy import inspect,pin,invoice,identity,config,purchases
from .party_value_policy import seed,checksum
from .party_value_search import size
from .rules import Plan

SERIES='fixed-increment-1'
TRIAL=128
FIRST=((64,2),(8,12),(4,32))
ROUND=((96,2),(12,16),(4,64))
SEATS=12
ROUNDS=4
CHOICE=384
TEST=2048


def stream(pool,receipt,g,refs,parents,rng,j):
    """Keep the exact receipt during all gear and timing proposals."""
    if j==0:
        yield receipt,'unlocked'
        for p in refs:
            yield pin(pool,p,receipt),'convert'
            yield receipt._replace(rotation=p.rotation),'motion'
        # Include the new item's own stat templates. Merely equipping a
        # crit weapon on old artifacts may have wasted crit rate.
        for i,m in enumerate(receipt.members):
            yield receipt.change(i,**dict(zip(('mains','rolls'),
                pool.gear(i,g,m.weapon,m.artifact)))),'normalize'
        for i in (0,1,2,3):
            m=receipt.members[i]
            for code in pool.roles[i].mains:
                mains,rolls=pool.gear(i,g,m.weapon,m.artifact,code)
                yield receipt.change(i,mains=mains,rolls=rolls),'main'
    opts=budgets(tuple(pool.chars),g)
    local=local_offers(pool,parents,opts,rng)
    for i in range(12000):
        p=rng.choice(parents)[0]
        if i%12==1:
            q=pin(pool,rng.choice(refs),receipt)
            yield p._replace(rotation=q.rotation),'cross'
        elif i%12 in (5,7):
            q=shuffle_supports(pool,p,rng)
            yield (q if i%12==5 else fresh(pool,q,rng)),'support'
        elif i%12==11:
            slot=rng.randrange(4)
            m=p.members[slot]
            if m.weapon in pool.free[slot]:
                w=rng.choice(pool.free[slot])
                yield pool.switch_weapon(p,g,slot,w,pool.free_rank(w)),'free'
        else:
            yield next(local)


def shortlist(rows):
    """One entry per legal purchasing axis, then alternate the top lists."""
    count=min(SEATS,len(rows))
    def order(fn):
        return sorted(range(len(rows)),key=lambda i:(-fn(rows[i]),i))
    direct=order(lambda x:x['before'])
    changed=order(lambda x:x['after'])
    selected={}
    for i in order(lambda x:max(x['before'],x['after'])):
        selected.setdefault(rows[i]['axis'],i)
    out=dict.fromkeys(selected.values())
    for x,y in zip(direct,changed):
        out.setdefault(x,None)
        out.setdefault(y,None)
    ids=list(out)[:count]
    require(len(ids)==count and {rows[i]['axis'] for i in ids}==set(selected),'missing buy axis')
    return ids


def winners(rows):
    """Tie break on the scripted purchase, then canonical enumeration order."""
    direct=max(range(len(rows)),key=lambda i:rows[i]['fixedScore'])
    flexible=max(range(len(rows)),key=lambda i:max(rows[i]['fixedScore'],rows[i]['flexScore']))
    return direct,flexible


def planned(n):
    return dict(pre=n*2*TRIAL,init=n*size(FIRST),adjust=min(n,SEATS)*ROUNDS*size(ROUND),
                choose=n*2*CHOICE)


def run_edge(pool,bench,key,source,g,tick):
    """source is an already sealed stage 64 lock, with no test data."""
    require(g in GOLD[1:] and source['key']==key and source['stage']==2,'bad edge')
    tiers={r['g']:r for r in source['levels']}
    base=Plan.decode(tiers[g-1]['locked'][0])
    upper=Plan.decode(tiers[g]['locked'][0])
    refs=[Plan.decode(p) for tier in (g,g-1) for p in tiers[tier]['locked']]
    offers=list(purchases(pool,base))
    n=len(offers)
    require(n==len(set(invoice(pool,p) for p in offers)) and n>0,'duplicate receipt')
    counts=Counter()
    def measure(p,reps,phase,j=0,d=0,original=None):
        s=seed(SERIES,key,g,phase,j,d)
        raw=bench.run(config(pool,p,reps,g,original),reps,s,'vaporize')
        counts[phase]+=reps
        return Score(raw,s)

    def iteration(receipt,previous,seen,idx,j):
        rng=Random(seed(SERIES,key,g,idx,j,'moves'))
        race=ROUND if j else FIRST
        batch={}
        src=Counter()
        for offer,label in stream(pool,receipt,g,refs,previous,rng,j):
            q=pin(pool,offer,receipt)
            h=identity(pool,q,g)
            if h in seen:
                continue
            seen.add(h)
            batch[h]=q
            src[label]+=1
            if len(batch)==race[0][0]:
                break
        require(len(batch)==race[0][0],'payment retune stalled')
        todo=list(batch.values())
        report=dict(gen=j,tried=len(batch),channels=dict(src),rank=[],
                    digest=sha256(b''.join(bytes.fromhex(h) for h in batch)).hexdigest())
        for d,(keep,reps) in enumerate(race):
            if d:
                carry=[previous[0][0]] if j else []
                todo=list(dict.fromkeys([*carry,*[p for p,_ in ordered]]))[:keep]
            require(len(todo)==keep,'round size')
            rated=[(p,measure(p,reps,'adjust' if j else 'init',j,d)) for p in todo]
            ordered=sorted(rated,key=lambda pair:-pair[1].mean)
            report['rank'].append([identity(pool,ordered[0][0],g),ordered[0][1].mean])
        return ordered,report

    pop=[]
    visited=[]
    rows=[]
    for i,q in enumerate(offers):
        axis=inspect(pool,base,q)
        direct=measure(q,TRIAL,'pre',original=base)
        visited.append(set())
        parents,trace=iteration(q,[(q,direct)],visited[-1],i,0)
        pop.append(parents)
        trial=measure(parents[0][0],TRIAL,'pre')
        rows.append(dict(axis=axis,receipt=q,before=direct.mean,after=trial.mean,trace=[trace]))
        tick('screen',i+1,n,sum(counts.values()))
    promoted=shortlist(rows)
    for pos,i in enumerate(promoted):
        for j in range(1,ROUNDS+1):
            pop[i],trace=iteration(offers[i],pop[i],visited[i],i,j)
            rows[i]['trace'].append(trace)
            tick('tune',pos*ROUNDS+j,len(promoted)*ROUNDS,sum(counts.values()))
    for i,(q,entry) in enumerate(zip(offers,rows)):
        r=pop[i][0][0]
        require(invoice(pool,q)==invoice(pool,r),'items changed')
        direct=measure(q,CHOICE,'choose',original=base)
        tuned=measure(r,CHOICE,'choose')
        entry.update(proposal=r,fixedScore=direct.mean,flexScore=tuned.mean,
                     switch=tuned.mean>direct.mean)
        tick('nominate',i+1,n,sum(counts.values()))
    a,b=winners(rows)
    require(counts==planned(n),'unbalanced purchase budget')
    return dict(series=SERIES,key=key,source=checksum(source),g=g,base=base,independent=upper,
                rows=rows,extra=promoted,fixed=a,flex=b,counts=dict(counts))


def candidates(pool,lock):
    """A single identical compiled script gets one paired test, even if nominated twice."""
    g=lock['g']
    base=Plan.decode(lock['base'])
    variants={}
    def add(p,g,original=None):
        h=identity(pool,p,g,original)
        variants.setdefault(h,(p,g,original))
        return h
    lo=add(base,g-1)
    hi=add(Plan.decode(lock['independent']),g)
    poses=[]
    for row in lock['rows']:
        h=add(Plan.decode(row['receipt']),g,base)
        h2=add(Plan.decode(row['proposal']),g) if row['switch'] else h
        poses.append((h,h2))
    return variants,dict(base=lo,independent=hi,arms=poses)


def test_edge(pool,bench,lock,tick,cache=None,checkpoint=None):
    key=lock['key']
    g=lock['g']
    # Both edges share the same independent stream. This also reproduces
    # exactly the four-gold row where the two edges meet.
    s=seed(SERIES,key,'held')
    variants,refs=candidates(pool,lock)
    if cache is None:
        cache={}
    records={}
    for i,(h,(p,price,original)) in enumerate(variants.items(),1):
        if h not in cache:
            cfg=config(pool,p,TEST,price,original)
            raw=bench.run(cfg,TEST,s,'vaporize',True)
            r=summarize(pool,p,raw,s)
            if original:
                # Timings shown to the reader follow the actual frozen input.
                r['field']=summarize(pool,original,raw,s)['field']
            r.update(values=raw['values'],digest=h)
            if checkpoint:
                checkpoint(h,r)
            cache[h]=r
        r=cache[h]
        require((r['seed'],r['n'],r['digest'])==(s,TEST,h),'invalid test cache')
        records[h]=r
        tick('test',i,len(variants),i*TEST)
    return dict(series=SERIES,ref=checksum(lock),key=key,g=g,refs=refs,rows=records,
                samples=TEST*len(records))
