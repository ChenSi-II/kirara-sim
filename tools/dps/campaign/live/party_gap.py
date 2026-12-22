"""Counterfactual crossover of locked 4-gold plans, no search or training."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from math import comb, sqrt
from pathlib import Path
import statistics as stats
import sys
import time

from ..model import require
from .engine import stable_seed
from .party_deep import read
from .party_gear import setup, pool_for
from .party_kits import kits
from .party_pilot import LOCAL, init
from .rotations import ORDERS, label
from .roster import BY_KEY
from .rules import Plan, render, allocation, validate

KEY = 'nicole+pingmo+xingqiu'
NAMES = ('烟绯圣遗物','辅助圣遗物','萍末换西风','行秋换西风','辅助顺序','辅助动作','烟绯动作')
SEED = stable_seed('lily-factorial-v1','common')
N = 512
ALL = (1<<len(NAMES))-1


def base(root, c):
    pool = pool_for(KEY,c)
    new = Plan.decode(next(x for x in read(root/'deep.json') if x['key']==KEY)['rows'][0]['plan'])
    old = Plan.decode(next(p for k,p,_ in read(root/'donors.json') if k=='lily'))
    validate(new,pool.team,c,4)
    validate(old,BY_KEY['lily'],c,4)
    return pool,new,old


def remap(newteam,p,fromteam):
    names=newteam.names
    idx=[fromteam.names.index(name) for name in names]
    slots=tuple(idx.index(i) for i in ORDERS[p.rotation[0]])
    r=list(p.rotation)
    r[0]=ORDERS.index(slots)
    r[2:5]=[p.rotation[i+1] for i in idx[1:]]
    if len(r)>6:
        require(not r[13],'needs weave remap')
        # The original split token does not create another support visit.
        require(not label(fromteam,p)['split'],'has split visit')
        r[12]=0
    z=Plan(tuple(p.members[i] for i in idx),tuple(r))
    require(render(p,fromteam,120,1).split('active ')[1]==render(z,newteam,120,1).split('active ')[1],
            'remap changed action sequence')
    return z


def cross(a,b,mask):
    # All three sets and the driver weapon happen to agree. Only the
    # auxiliary weapons, gear rolls and action blocks differ.
    members=[]
    for i,(x,y) in enumerate(zip(a.members,b.members)):
        require((x.cons,x.level,x.artifact)==(y.cons,y.level,y.artifact),'unexpected gear')
        m=y if mask & (1 if i==0 else 2) else x
        if i<2:
            require((x.weapon,x.refine)==(y.weapon,y.refine),'unexpected weapon')
        w=y if mask & (1<<i) else x
        members.append(m._replace(weapon=w.weapon,refine=w.refine))
    r=list((b if mask&64 else a).rotation)
    r[0]=(b if mask&16 else a).rotation[0]
    r[2:5]=(b if mask&32 else a).rotation[2:5]
    return Plan(tuple(members),tuple(r))


def configs(root,c):
    pool,a,old=base(root,c)
    b=remap(pool.team,old,BY_KEY['lily'])
    require(cross(a,b,0)==a and cross(a,b,ALL)==b,'changed endpoints')
    for mask in range(ALL+1):
        p=cross(a,b,mask)
        validate(p,pool.team,c,4)
        require(allocation(p,pool.team.names,c)==allocation(a,pool.team.names,c),'changed cost')
        yield mask,render(p,pool.team,120,N),N,SEED
    yield 128,render(old,BY_KEY['lily'],120,N),N,SEED
    for idx,t,p in [(129,pool.team,a),(130,BY_KEY['lily'],old)]:
        yield idx, render(p,t,120,2048),2048,stable_seed('lily-factorial-v1','paired')


def bench_one(task):
    mask,config,n,seed=task
    raw=LOCAL.bench.run(config,n,seed,'vaporize',True)
    tr=raw['trace']
    y=tr['yanfei']
    require(tr['particleCount']==19*n and len(raw['values'])==n,'incomplete trial')
    z=y['groups'].values()
    count=sum(x['hits'] for x in z)
    names=[line.split()[0] for line in config.splitlines() if ' char lvl=' in line]
    return dict(mask=mask,n=n,seed=seed,mean=raw['mean'],se=raw['sd']/sqrt(n),
                skills={k:round(x['skills']/n,3) for k,x in zip(names,raw['members'])},
                bursts={k:round(x['bursts']/n,3) for k,x in zip(names,raw['members'])},
                units={k:round(x['damage']/(120*n),2) for k,x in zip(names,raw['members'])},
                chargeDps=round(sum(x['damage'] for x in z)/(120*n),2),
                hits=count/n,inQ=sum(x['during'] for x in z)/n,
                doubleE=y['doubleHit']/n,vape=100*sum(x['vaped'] for x in z)/count,rite=raw['riteFrames']/(72*n),
                values=raw['values'],config=config)


def attribution(rows):
    by={r['mask']:r for r in rows}
    v=[by[i]['values'] for i in range(ALL+1)]
    dim=len(NAMES)
    parts=[]
    for i,name in enumerate(NAMES):
        bit=1<<i
        diffs=[0.]*N
        for j in range(ALL+1):
            if j&bit:
                continue
            weight=1/(dim*comb(dim-1,j.bit_count()))
            for k,(x,y) in enumerate(zip(v[j],v[j|bit])):
                diffs[k]+=(y-x)*weight
        parts.append(dict(name=name,share=stats.fmean(diffs),half=1.96*stats.stdev(diffs)/sqrt(N),
                          single=by[bit]['mean']-by[0]['mean'],last=by[ALL]['mean']-by[ALL-bit]['mean']))
    require(abs(sum(x['share'] for x in parts)-(by[ALL]['mean']-by[0]['mean']))<1e-5,'attribution mismatch')
    return parts


def run(root,folder):
    c=setup(kits())
    folder.mkdir(exist_ok=True)
    tasks=list(configs(root,c))
    priority=[0,127,128,15,112,64,4,8,12,16,32,129,130]
    order=sorted(tasks,key=lambda t:priority.index(t[0]) if t[0] in priority else 128+t[0])
    start=time.time()
    rows=[]
    with ThreadPoolExecutor(3,initializer=init,initargs=(c,Path('../dpsbench120'))) as ex:
        for i,row in enumerate(ex.map(bench_one,order),1):
            rows.append(row)
            if i<=len(priority) or i%16==0:
                print(i,row['mask'],round(row['mean']),row['bursts']['yanfei'],round(row['hits'],2),
                      round(row['vape'],1),round(time.time()-start,1),flush=True)
    rows.sort(key=lambda r:r['mask'])
    payload=dict(rows=rows,parts=attribution(rows))
    (folder/'factors.json.gz').write_bytes(gzip.compress(json.dumps(payload,ensure_ascii=False).encode(),mtime=0))
    for x in payload['parts']:
        print(x['name'],round(x['share']),round(x['half']),flush=True)
    print('done',round(time.time()-start,1),flush=True)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
