"""Budget-aware party selection. No archives, named lineups or saved weights.

The training and random audit parties are disjoint, including all budgets.
Freeze referrals across the remaining pool before measuring any of them.
"""
from collections import Counter
from hashlib import sha256
import math
from random import Random
from statistics import fmean,pstdev

from ..model import require
from .engine import stable_seed
from .party_deep import read,route
from .party_gear import budgets
from .party_net import encode as tags,fit,forward
from .party_value import setup_job,GOLD,take,ledger,VERSION as SOURCE,DRIVER,PARTNER
from .rules import limited
from .run import encode

SERIES='open-three-five-1'
TRAIN=112
HOLD=80
QUOTA=12
ENSEMBLE=5
METHODS=('raw','learn','raw4','learn4','raw5','learn5','explore')
OUTCOMES=('four','step4','step5')
# Four-gold leaders, three and five, competitive increments, new allies, random.
SEATS=((40,10,10,8,8,12,24),(14,3,3,4,4,2,2),(6,1,1,2,2,0,0))
BANDS=('四金前列','三金前列','五金前列','第四金增幅','第五金增幅','新队友','随机保留')


def seed(*x):
    return stable_seed(SERIES,*x)


def checksum(obj):
    return sha256(encode(obj)).hexdigest()


def pilot(job):
    """Blend two pre-screened policies. Never interpret this as achievable DPS."""
    return [.7*x['options'][0]['mean']+.3*x['options'][1]['mean'] for x in job['levels']]


def partition(keys):
    return Random(seed('held-out')).sample(sorted(keys),HOLD)


def gate(values,stage):
    """Reserve most seats for DPS, never rank a percentage on a low baseline."""
    quotas=SEATS[stage]
    need=sum(quotas)
    require(len(values)>=need and all(len(v)==3 and min(v)>0 for v in values.values()),'gate inputs')
    picked={}
    def add(keys,i):
        left=quotas[i]
        for key in keys:
            if not left:
                break
            if key in picked:
                continue
            picked[key]=BANDS[i]
            left-=1
    def high(index):
        return sorted(values,key=lambda k:(-values[k][index],k))
    order=high(1)
    add(order,0)
    add(high(0),1)
    add(high(2),2)
    # Limit incremental seats to the upper half on target-tier DPS. Absolute
    # differences use independently optimized tiers, not a rollback.
    for j in (1,2):
        shortlist=high(j)[:max(need,len(order)//2)]
        add(sorted(shortlist,key=lambda k:(values[k][j-1]-values[k][j],-values[k][j],k)),2+j)
    def diverse():
        seen=set().union(*(k.split('+') for k in picked))
        for k in order:
            if set(k.split('+'))-seen:
                yield k
                seen.update(k.split('+'))
    add(diverse(),5)
    rng=Random(seed('random gate',stage))
    add(rng.sample(sorted(order),len(order)),6)
    for k in order:
        if len(picked)==need:
            break
        picked.setdefault(k,'递补')
    require(len(picked)==need,'incomplete gate')
    return picked


def census(src,data,c):
    """Bind the complete source and one training manifest before deeper runs."""
    meta=setup_job(data,c)
    require(read(src/'spec.json')==meta,'wrong survey')
    jobs={}
    h=sha256(encode(meta))
    spent=Counter()
    for k in meta['teams']:
        path=src/'survey'/(k+'.gz')
        job=take(path)
        h.update(bytes.fromhex(checksum(job)))
        flags=tuple(limited(x,c) for x in (DRIVER,*k.split('+')))
        counts=[len(budgets(flags,g)) for g in GOLD]
        require((job['key'],job['series'],job['counts'])==(k,SOURCE,counts) and
                job['samples']==ledger(counts) and [x['g'] for x in job['levels']]==list(GOLD)
                and all(len(r['options'])==2 and r['options'][0]['mean']>=r['options'][1]['mean']>0
                        and len(r['v'])==max(6,2*n) for n,r in zip(counts,job['levels'])),
                'incomplete survey item '+k)
        spent.update(job['samples'])
        jobs[k]=job
    require(spent==meta['trials'],'incomplete coverage')
    test=partition(jobs)
    train=gate({k:pilot(job) for k,job in jobs.items() if k not in test},0)
    require(len(train)==TRAIN and not set(test).intersection(train),'mixed roles')
    return jobs,dict(series=SERIES,survey=h.hexdigest(),train=train,audit=test,
                     quota=QUOTA,stages=[sum(x) for x in SEATS])


def outcomes(x):
    return [x[1],x[1]-x[0],x[2]-x[1]]


def features(data,jobs):
    """Actual driver share, reactions, uptime, overcap and price dispersion.

    Price features are invariant to the order in which the two optional
    teammates appear. No identity-specific exceptions or manual synergies.
    """
    allies=sorted({t for k in jobs for t in k.split('+')})
    atoms={k:i for i,k in enumerate(allies)}
    start=30+len(atoms)
    rows={}
    for k,job in jobs.items():
        r=route(data,k)
        f=tags(r,atoms)
        cheap=pilot(job)
        assert max(i for i,_ in f)<start
        x=[(math.log(t)-11.3) for t in cheap]
        x.extend((cheap[i]-cheap[i-1])/24000 for i in (1,2))
        x.extend([v/80000-1 for v in (fmean(job['opening']),max(job['opening']),pstdev(job['opening']))])
        names=[DRIVER,*k.split('+')]
        for t,level in zip(cheap,job['levels']):
            a,b=level['options']
            x.extend([a['mean']/t-1,a['sd']/t,(max(level['v'])-fmean(level['v']))/t,
                      pstdev(level['v'])/t,a['burst']/5,a['hits']/52,a['inside']/40,
                      a['vapor']/100,a['melt']/100,a['rite']/100,a['share']/100,a['over']/20,
                      a['cost'][1]/3,len(level['v'])/140,int(a['cost']==b['cost'])])
            j=names.index(PARTNER)
            x.extend([a['cost'][j*2]/4,a['cost'][j*2+1]/3,
                      max(a['cost'][2::2])/4,sum(a['cost'][3::2])/3])
        f.extend((i,min(2.,max(-2.,float(v)))) for i,v in enumerate(x,start) if v)
        rows[k]=(f,cheap,r['prior'])
    return rows,start+len(x)


def labels(row,locked):
    ref=outcomes(row[1])
    y=outcomes(locked)
    return [math.log(y[0]/ref[0]),y[1]-ref[1],y[2]-ref[2]]


def train_models(rows,size,train):
    """Train three residual ensembles on the first gate's selection scores."""
    result=[]
    scores={k:labels(rows[k],train[k]) for k in sorted(train)}
    for j in range(3):
        y={k:v[j] for k,v in scores.items()}
        avg=fmean(y.values())
        scale=pstdev(y.values()) or 1
        batch=[(rows[k][0],(v-avg)/scale) for k,v in y.items()]
        nets=[fit(batch,size,seed('model',j,i)) for i in range(ENSEMBLE)]
        result.append(dict(mean=avg,scale=scale,nets=nets))
    return result


def prediction(row,models):
    x,cheap,prior=row
    raw=outcomes(cheap)
    learn=[]
    for i,m in enumerate(models):
        votes=[forward(x,*net)[0] for net in m['nets']]
        mean=m['mean']+m['scale']*min(2.5,max(-2.5,fmean(votes)))
        if i==0:
            spread=pstdev(votes)*m['scale']
            learn.append(raw[0]*math.exp(mean))
        else:
            learn.append(raw[i]+mean)
    return dict(raw=raw[0],learn=learn[0],raw4=raw[1],learn4=learn[1],
                raw5=raw[2],learn5=learn[2],explore=learn[0]*math.exp(min(.5,2*spread)),prior=prior)


def refer(rows,models,keys,*,audit=False):
    scored={k:prediction(rows[k],models) for k in keys}
    choices={}
    for m in (*METHODS,'prior') if audit else METHODS:
        ranked=sorted(keys,key=lambda k:(-scored[k][m],k))
        if not audit and m.endswith(('4','5')):
            # Keep the same competitive set for both versions of the slope.
            g=int(m[-1])-3
            allowed=set(sorted(keys,key=lambda k:(-rows[k][1][g],k))[:len(keys)//2])
            ranked=[k for k in ranked if k in allowed]
        choices[m]=ranked[:QUOTA]
        require(len(choices[m])==QUOTA,'missing referrals')
    return choices


def decisions(rows,models,design):
    remaining=sorted(set(rows)-set(design['train']))
    # Audit teams are also eligible for the broad referral comparison.
    # Only the random audit has all ground truth and can support recall.
    full=refer(rows,models,remaining)
    audit=refer(rows,models,design['audit'],audit=True)
    nominated=set().union(*full.values())
    extra=sorted(nominated-set(design['audit']))
    ids=[*design['audit'],*extra]
    require(len(ids)==len(set(ids)) and not set(ids).intersection(design['train']),'leakage')
    return dict(full=full,audit=audit,extra=ids)
