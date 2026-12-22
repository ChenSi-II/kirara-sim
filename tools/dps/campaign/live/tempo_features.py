"""Combine a measured parent with independent action and loadout predictors.

The current candidate is represented only by the intended script and its
four builds. Damage, elapsed frames, reactions, cooldowns and stat effects
may be observed on the reference plan only. In particular, the timestamp
of the last charge is not an outcome from a challenger.
"""
from collections import Counter
from functools import lru_cache
import math

from ..model import require
from .duet import PHRASES,chain
from .duet_search import make
from .perception_features import describe,div
from .played_clock import F,clocks,intervals,trace
from .rules import DURATION,Plan,render
from .sense_features import STEPS,clamp,expected_weight,totals
from .sense_sheet import panel


def read_clock(sensor,pool,p,row):
    n=row['n']
    data=trace(sensor,render(p,pool.team,DURATION,n),n,row['seed'],pool.team.goal)
    require(describe(data)==row['actors'] and Plan.decode(row['plan'])==p,
            'inconsistent observation, cannot use timing')
    inputs,wait,visits=clocks(data)
    require(sum(t['frames'] for t in inputs.values())==F*n and
            sum(t['hits'] for _,t in visits)==data['hits'] and
            data['trace']['particleCount']==n*19,'incomplete timeline')
    result=Counter()
    for line,windows in zip(data['schedule'],data['windows']):
        spans=intervals(line)
        releases=[f for f,i,t,_ in spans if i==0 and t=='charge']
        fields=[w for w in windows if w['start']>=0]
        if not fields or not releases:
            continue
        end=fields[-1]
        result.update(last=F-end['start'],before=F-releases[-1],tail=end['charges'],
                      executed=end['hits'],visits=len(fields),
                      late=int(end['charges']>end['hits']))
        for w in fields:
            q=bool(w['bursts'])
            result.update({'qVisits' if q else 'eVisits':1,
                           'qNormal' if q else 'eNormal':w['normals'],
                           'qHits' if q else 'eHits':w['hits'],
                           'qCasts' if q else 'eCasts':w['charges']})
    y=data['trace']['yanfei']
    result.update(hits=data['hits'],vapes=data['success'],eligible=data['eligible'],
                  double=y['doubleHit'],casts=inputs.get('charge',{}).get('count',0),
                  burst=data['members'][0]['bursts'],missed=data['hits']-data['success'])
    return dict(n=n,details=dict(result),inputs=inputs,wait=wait)


def clip_clock(record):
    x=Counter(record['details'])
    n=record['n']
    r=[x['hits']/n/60,x['casts']/n/60,x['vapes']/n/60,div(x['vapes'],x['eligible']),
        div(x['double'],x['burst']),x['last']/n/1000,x['before']/n/100,
        x['tail']/n/10,x['executed']/n/10,x['visits']/n/6,x['late']/n,
        x['qVisits']/n/5,x['eVisits']/n/4]
    for start in ('q','e'):
        r+=[div(x[start+k],x[start+'Visits'])/10 for k in ('Normal','Casts','Hits')]
    r.extend(record['inputs'].get(k,{}).get('frames',0)/n/F for k in
             ('attack','charge','skill','burst','dash','jump','swap','allies'))
    r.extend(sum(v for k,v in record['wait'].items() if k.startswith(str(i)+'-'))/n/600 for i in range(4))
    return [clamp(v,-2,2) for v in r]


# Counts describe the grammar, not the number of hits guaranteed by a move.
@lru_cache(64)
def phrase(i):
    require(0<=i<len(PHRASES),'unknown charge phrase')
    normals=0 if i in (15,20) else 3 if i==2 else 2 if i in (1,4,8,11,16,21,25,30) else 1
    dash=i in (7,14,16,17,18,20,21,22,23,30)
    jump=i in (8,9,19,31)
    sealed=i in (6,10,12,14,15,20,22,23,25,31)
    water=i in (5,10,11,13,15,18,19,20,21,24,26,27,28,29)
    delay=11 if i in (4,30) else 2 if i in (3,10,12,14,17,22,23,25,31) else 0
    conditional={18:4,19:4,21:4,24:8,27:5,28:12,29:14}.get(i,0)
    return (normals,int(dash),int(jump),int(water),int(sealed),delay/12,conditional/14)


def flat(r):
    if len(r)>14:
        return chain(r)
    if len(r)==14:
        return (r[7],)*(r[8]+1)+(r[9],)*(r[10]+1)
    return ()


@lru_cache(12000)
def labels(r):
    seq=flat(r)
    long=len(r)>14
    q=r[6] if len(r)>6 else 0
    end=r[11] if len(r)>6 else 0
    place=r[14] if long else 0
    code=(end-1)%7 if end and long else 7
    body=[phrase(i) for i in seq]
    cuts=[sum(t[j] for t in body) for j in range(7)]
    off=phrase(r[9]) if long else (0,)*7
    base=[int(long),int(len(r)==14),len(seq)/10,*(x/10 for x in cuts),
          *[int(q>>j&1) for j in range(4)],int(end!=0),int(place==0 and end!=0),
          place/10,(len(seq)-place)/10 if place else 0,
          int(bool(seq) and code!=7 and place>len(seq)),
          *[int(code==j) for j in range(7)],*((int(r[15]==j) for j in range(6)) if long else (0,)*6),
          *off,(r[10]+1)/5 if long else 0]
    # Relative location of the cancel, rather than treating all orders as a bag.
    for i in range(10):
        base.extend((body[i][0]/3,body[i][1]-body[i][2],body[i][3]-body[i][4]) if i<len(body) else (0,0,0))
    return tuple(base)


def gear_changes(actor,b):
    start=actor.base
    axes=actor.axes
    end=panel(actor.stats,actor.name,b)
    delta=[a-z for a,z in zip(totals(end,axes),totals(start,axes))]
    for j,k,base in [(0,'atk%','base_atk'),(4,'hp%','base_hp'),(5,'def%','base_def')]:
        delta[j]+=(end[base]/start[base]-1)*(1.+end.get(k,0.))
    units=[x/s for x,s in zip(delta,STEPS)]
    own=sum(z*s for z,(s,_) in zip(units,actor.slopes))
    peers=sum(z*s for z,(_,s) in zip(units,actor.slopes))
    cap,overflow,crit,charged,weighted,_=expected_weight(actor.row,delta[2],delta[3])
    now=actor.row
    ref=actor.ref
    return [int(b!=ref),int(ref.weapon!=b.weapon),int(ref.artifact!=b.artifact),
            (b.cons-ref.cons)/3,(b.refine-ref.refine)/3,(b.level-ref.level)/10,
            *[clamp(v/10) for v in units],clamp(own*8),clamp(peers*8),cap,overflow,
            clamp(crit*3),clamp(charged*3),clamp(weighted*5),
            now['share'],now['seconds']/120,now['q']/6,now['e']/12,
            now['total']['off'],now['total']['amp'],now['total']['over'],
            div(now['groups'].get('charged',{}).get('dps',0),now['total']['dps']),
            div(now['groups'].get('normal',{}).get('dps',0),now['total']['dps']),
            clamp(sum(abs(s) for _,s in actor.slopes)*20),
            clamp(units[6]*actor.slopes[6][0]*12),clamp(units[6]*actor.slopes[6][1]*12)]



def matrix(ctx,clock,plans,advisor,policy,include_components=False):
    """Columns for the two component predictors, grammar, party and timing."""
    import numpy as np
    require(plans,'empty proposal list')
    p=ctx.plan
    trials=[p,*plans]
    n=len(trials)
    scores=advisor.predict(ctx,trials)
    first=np.column_stack([scores[k].mean(0)-scores[k].mean(0)[0] for k in ('sheet','sense')])
    uncert=np.column_stack([scores[k].std(0) for k in ('sheet','sense')])
    rotations=[x.rotation for x in trials]
    full=list(dict.fromkeys(r for r in rotations if len(r)>14))
    # The action network supports variable-length scripts only. Leave a mask
    # for older rotations and do not invent a matching score for those.
    action=np.zeros((n,7),dtype=np.float32)
    if full:
        outcomes,stdev=policy(p.members,full)
        pred=np.column_stack((outcomes,stdev,np.ones(len(full))))
        table={r:z for r,z in zip(full,pred)}
        for i,r in enumerate(rotations):
            if r in table:
                action[i]=table[r]
    values=np.asarray([labels(r) for r in rotations],dtype=np.float32)
    change=values[:,:40]-values[:1,:40]
    order=np.asarray([[int(i<len(r) and i<len(p.rotation) and r[i]!=p.rotation[i])
                      for i in (0,2,3,4,6,8,9,10,11,12,13,14,15,16)] for r in rotations],dtype=np.float32)
    onehot=np.zeros((n,6+8+5),dtype=np.float32)
    for j,r in enumerate(rotations):
        onehot[j,r[0]]=1.
        onehot[j,6+r[4]]=1.
        if len(r)>14:
            onehot[j,14+r[8]]=1.
    # Avoid recomputing the same actor when the proposal moves only an action.
    pieces=[]
    for i,actor in enumerate(ctx.actors):
        distinct=list(dict.fromkeys(q.members[i] for q in trials))
        lut={b:gear_changes(actor,b) for b in distinct}
        pieces.append(np.asarray([lut[q.members[i]] for q in trials],dtype=np.float32))
    tc=np.asarray(clip_clock(clock),dtype=np.float32)
    fixed=np.broadcast_to(tc,(n,len(tc)))
    support=np.asarray([[q.members[i].cons/6 for i in range(4)] for q in trials],dtype=np.float32)
    context=np.column_stack((first,uncert,action,action-action[0],support,
                             values,change,order,onehot,*pieces,fixed)).astype(np.float32)
    require(np.isfinite(context).all(),'nonfinite features')
    baseline=(.5*(first[:,0]+first[:,1])+(action[:,0]-action[0,0])*1.25*(action[:,6]*action[0,6]))
    return (context[1:],baseline[1:]) if include_components else context[1:]


def move(plan,seq):
    r=plan.rotation
    return make(plan,r,r[6],r[8],seq,r[11],r[14],r[15],r[9],r[10]+1,r[16])


def time_moves(plan,clock,rng):
    """Prioritize edits suggested by recorded time use. Always resimulate them."""
    r=plan.rotation
    if len(r)<=14:
        return
    samples=clock['n']
    observed=Counter(clock['details'])
    xs=list(chain(r))
    order=list(range(len(xs)))
    rng.shuffle(order)
    # Shorten slow inputs when a cast has no hit or the last visit is
    # shorter than previous visits. Use the time to try another charge.
    fast=(7,0,15,14,9)
    wet=(5,10,13,20,18,19,24,27)
    misses=observed['casts']>observed['hits'] or observed['late']>0
    tail=observed['tail']/samples
    more=tail<max(div(observed['qCasts'],observed['qVisits']),
                  div(observed['eCasts'],observed['eVisits']))-.5
    poor=observed['vapes']<observed['eligible']*.91
    if misses or more:
        order.sort(key=lambda i:-phrase(xs[i])[0]+.5*phrase(xs[i])[1])
    preference=(wet+fast if poor and not misses else fast+wet)
    for i in order:
        choices=[v for v in preference if v!=xs[i] and (i or v<16)]
        for phrase_id in choices[:3]:
            new=xs.copy()
            new[i]=phrase_id
            yield move(plan,new)
        if len(xs)>2 and (misses or more):
            yield move(plan,xs[:i]+xs[i+1:])
        if len(xs)<10:
            yield move(plan,xs[:i+1]+[rng.choice(preference[:4])]+xs[i+1:])
    if more or misses:
        # Opening normals, fallback and the second E can affect the length
        # of each visit. Cross timing edits rather than toggling just one.
        for fast_first in (1,0,3,2):
            for fallback in (0,3,7,14,15):
                for steps in (4,3,5):
                    seq=[x if i%3!=0 else 7 for i,x in enumerate(xs)]
                    yield make(plan,r,fast_first,r[8],seq,r[11],r[14],r[15],fallback,steps,r[16])
    for where in (0,3,4,5,6,7,len(xs)):
        for style in (4,2,5,1,7,11,18):
            yield make(plan,r,r[6],r[8],xs,style,where,r[15],r[9],r[10]+1,r[16])
