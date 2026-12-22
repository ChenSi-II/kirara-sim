"""Which four purchases to try, learned from actual one-line changes.

All targets come from probes on lower-tier locks. No old independent
measurements or higher-tier choices are exposed to the model.
"""
from collections import defaultdict
from math import log
from random import Random
from statistics import fmean,pstdev

from ..model import require
from .party_deep import route
from .party_net import fit,forward
from .party_value import GOLD,spend
from .party_value_buy import purchases,inspect,config,identity
from .party_value_policy import checksum,seed as original
from .party_value_recommend import action,components
from .party_value_search import wide_pool
from .rules import Plan

SERIES='observed-purchases-1'
PROBE=24
WIDTH=4
FIRST=4
SCREEN=128
VERIFY=1024
MODELS=3
PICKS=('random','average','neural')
ALL=(*PICKS,'race','all')
TESTS={'relay':64,'final':12}


def seed(*x):
    return original(SERIES,*x)


def split(initial,held,relay,final):
    require(len(initial)==len(set(initial)) and len(set(held))==80 and
            set(held)|set(final)<=set(initial) and len(set(relay))==TESTS['relay'] and
            len(set(final))==TESTS['final'] and not set(relay)&set(initial),'bad evaluation groups')
    learning=sorted(set(initial)-set(held)-set(final))
    return dict(training=learning,groups=dict(relay=sorted(relay),final=sorted(final)))


def anchors(k,lock,stage):
    require(lock['key']==k and lock['stage']==stage and [row['g'] for row in lock['levels']]==list(GOLD)
            and all(row['locked'][0]==row['ranks'][0][0] for row in lock['levels'][:-1]),
            'wrong anchor')
    return [r['locked'][0] for r in lock['levels'][:-1]]


def menu(pool,p,g):
    items=list(purchases(pool,p))
    require(sum(spend(pool,p))==g and WIDTH<len(items)<SCREEN and
            len({identity(pool,q,g+1,p) for q in items})==len(items),'invalid one-gold menu')
    return items


def telemetry(raw):
    n=raw['n']
    trace=raw['trace']['yanfei']
    counts=list(trace['groups'].values())
    hits=sum(x['hits'] for x in counts)
    require(n==PROBE and raw['trace']['particleCount']==19*n and hits>0,'bad baseline')
    def member(v):
        scale=max(1,v['critable'])
        return dict(damage=v['damage']/(120*n*raw['mean']),crit=v['rate']/scale,
                    critDamage=v['critDamage']/scale,excess=v['overflow']/scale,
                    bursts=v['bursts']/n,early=v['early']/n,skills=v.get('skills',0)/n)
    return dict(mean=raw['mean'],members=list(map(member,raw['members'])),rite=raw['riteFrames']/(7200*n),
                charges=hits/n,vape=sum(x['vaped'] for x in counts)/hits,
                melt=sum(x['melted'] for x in counts)/hits,inside=sum(x['during'] for x in counts)/hits,
                double=trace['doubleHit']/n)


def collect(c,k,base,train,bench):
    pool=wide_pool(k,c)
    rows=[]
    for g,b in zip(GOLD[:-1],base):
        p=Plan.decode(b)
        options=menu(pool,p,g)
        s=seed(k,g,'observe')
        raw=bench.run(config(pool,p,PROBE,g),PROBE,s,'vaporize')
        features=telemetry(raw)
        scores=[]
        if train:
            for q in options:
                cfg=config(pool,q,PROBE,g+1,p)
                scores.append(bench.run(cfg,PROBE,s,'vaporize')['mean'])
        rows.append(dict(g=g,seed=s,probe=features,mean=scores,menu=checksum(options)))
    return dict(series=SERIES,key=k,base=checksum(base),edges=rows)


def offers(data,c,k,base,probe,train):
    pool=wide_pool(k,c)
    require(probe['series']==SERIES and probe['key']==k and probe['base']==checksum(base)
            and len(probe['edges'])==len(base)==2,'different control')
    for g,b,obs in zip(GOLD[:-1],base,probe['edges']):
        p=Plan.decode(b)
        items=menu(pool,p,g)
        r=obs['probe']
        require((obs['g'],obs['seed'],obs['menu'])==(g,seed(k,g,'observe'),checksum(items)) and
                r['mean']>0 and abs(sum(v['damage'] for v in r['members'])-1)<.003 and
                len(obs['mean'])==(len(items) if train else 0),'incorrect probe or exposed test scores')
        yield pool,p,items,r,obs['mean']


def features(pool,p,q,axis,tag,t):
    owner=t['members'][axis//2]
    driver=t['members'][0]
    x=components(pool,p,q,axis,tag)
    z={'owner':owner['damage'],'crit':owner['crit'],'cd':owner['critDamage']/2,
       'over':owner['excess']*3,'q':owner['bursts']/6,'e':owner['skills']/12,
       'early':owner['early']/6,'driver-crit':driver['crit'],'driver-cd':driver['critDamage']/2,
       'driver-share':driver['damage'],'driver-over':driver['excess']*3,'driver-q':driver['bursts']/6,
       'charges':t['charges']/54,'rite':t['rite'],'vape':t['vape'],'melt':t['melt'],
       'inside':t['inside'],'double':t['double']/4,'base':t['mean']/150000}
    item='w' if axis%2 else 'c'
    for name,val in z.items():
        if val:
            x.append(('measured:'+name,min(2.,float(val))))
            x.append(('measured:'+item+':'+name,min(2.,float(val))))
    return x


def examples(data,c,anchors_,probes):
    """Subtract a smoothed action average. Leave both edges of this team out."""
    require(set(probes)==set(anchors_) and len(probes)>1,'incomplete teachers')
    schema={}
    entries=[]
    totals=defaultdict(list)
    teams=defaultdict(list)
    def push(k,token,y):
        totals[token].append(y)
        teams[(k,token)].append(y)
    for k in sorted(probes):
        info=route(data,k)
        for pool,p,items,t,scores in offers(data,c,k,anchors_[k],probes[k],True):
            for q,mean in zip(items,scores):
                axis=inspect(pool,p,q)
                token=action(pool,q,axis)
                x=[(schema.setdefault(label,len(schema)),v) for label,v in features(pool,p,q,axis,info,t)]
                y=min(.5,max(-.5,log(mean/t['mean'])))
                push(k,None,y)
                push(k,token,y)
                entries.append((k,token,x,y))
    stats={a:(sum(v),len(v)) for a,v in totals.items()}
    excluded={a:(sum(v),len(v)) for a,v in teams.items()}
    def average(token,k=None):
        s,n=stats[token]
        d,num=excluded.get((k,token),(0,0))
        if token is None:
            return (s-d)/(n-num)
        return (s-d+8*average(None,k))/(n-num+8)
    values=[y-average(token,k) for k,token,x,y in entries]
    sd=pstdev(values) or 1
    rows=[(r[2],v/sd) for r,v in zip(entries,values)]
    prior=[[list(key),average(key)] for key in sorted(a for a in stats if a is not None)]
    return dict(series=SERIES,schema=schema,prior=prior,center=average(None),scale=sd,
                training=len(anchors_),count=len(rows),digest=checksum(rows)),rows


def train(header,rows):
    nets=[]
    for i in range(MODELS):
        nets.append(fit(rows,len(header['schema']),seed('weights',i)))
        print('fit',i+1,len(header['schema']),len(rows),flush=True)
    return dict(header=header,nets=nets)


def forecast(data,c,k,base,probe,model):
    head=model['header']
    prior={tuple(token):v for token,v in head['prior']}
    schema=head['schema']
    tag=route(data,k)
    result=[]
    for pool,p,items,t,_ in offers(data,c,k,base,probe,False):
        g=sum(spend(pool,p))
        order=list(range(len(items)))
        Random(seed(k,g,'tie')).shuffle(order)
        scores=[]
        for q in items:
            axis=inspect(pool,p,q)
            avg=prior.get(action(pool,q,axis),head['center'])
            x=[(schema[label],v) for label,v in features(pool,p,q,axis,tag,t) if label in schema]
            z=fmean(forward(x,*h)[0] for h in model['nets'])
            scores.append(dict(axis=axis,average=avg,neural=avg+min(3,max(-3,z))*head['scale']))
        picks={'random':order[:WIDTH]}
        for m in PICKS[1:]:
            picks[m]=sorted(order,key=lambda j:-scores[j][m])[:WIDTH]
        result.append(dict(key=k,g=g,base=identity(pool,p,g),menu=checksum(items),picks=picks,
                           scores=scores))
    return result


def qualify(scores):
    return sorted(range(len(scores)),key=lambda j:(-scores[j],j))[:WIDTH]


def choose(slate,full,fast,exam):
    n=len(full)
    require(WIDTH<n<SCREEN and len(slate['scores'])==len(fast)==n and
            len(exam)==WIDTH and min(full+fast+exam)>0 and tuple(slate['picks'])==PICKS,
            'incorrect decision width')
    short=qualify(fast)
    winners={}
    for method,ids in slate['picks'].items():
        require(len(set(ids))==len(ids)==WIDTH and min(ids)>=0 and max(ids)<n,'bad picks')
        winners[method]=min(ids,key=lambda i:(-full[i],i))
    winners['race']=short[min(range(WIDTH),key=lambda j:(-exam[j],short[j]))]
    winners['all']=qualify(full)[0]
    require(FIRST*n+WIDTH*(SCREEN-n)==SCREEN*WIDTH and tuple(winners)==ALL,'unequal expense')
    return dict(slate=checksum(slate),full=full,fast=fast,exam=exam,short=short,winners=winners)


def select(pool,p,slate,bench):
    k,g=slate['key'],slate['g']
    items=menu(pool,p,g)
    require(checksum(items)==slate['menu'] and identity(pool,p,g)==slate['base'],'wrong offers')
    def run(q,n,phase):
        return bench.run(config(pool,q,n,g+1,p),n,seed(k,g,phase),'vaporize')['mean']
    fast=[run(q,FIRST,'probe-all') for q in items]
    exam=[run(items[j],SCREEN-len(items),'narrow') for j in qualify(fast)]
    full=[run(q,SCREEN,'full') for q in items]
    return choose(slate,full,fast,exam)


def trials(selection):
    return [-1,*sorted(set(selection['winners'].values()))]


def test(pool,p,slate,selection,bench):
    from .party_strings import summarize
    k,g=slate['key'],slate['g']
    items=menu(pool,p,g)
    require(choose(slate,selection['full'],selection['fast'],selection['exam'])==selection
            and checksum(items)==slate['menu'],'unverified choice')
    s=seed(k,g,'validation')
    result={}
    for j in trials(selection):
        q,price,base=(p,g,None) if j<0 else (items[j],g+1,p)
        raw=bench.run(config(pool,q,VERIFY,price,base),VERIFY,s,'vaporize',True)
        row=summarize(pool,q,raw,s)
        if base:
            row['field']=summarize(pool,p,raw,s)['field']
        row.update(values=raw['values'],digest=identity(pool,q,price,base))
        result[str(j)]=row
    return dict(ref=checksum(selection),seed=s,rows=result)
