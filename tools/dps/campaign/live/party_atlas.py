"""Reconstruct the per-hit profile of each independently verified nomination.

The first atlas combines the 512-seed lock with the 16-seed measurements
made by the search. The final atlas uses the 1,024-seed lock with a new
paired intervention on a prefix. Neither file is read by an optimizer.
"""
import argparse
import hashlib
from pathlib import Path
from statistics import fmean
import time

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import file_at,run_lanes,settings,stamp,store,targets,work_at
from .engine import Bench,SEED_SPACE
from .network import NICOLE
from .perception import check_profile,compact,probes,profile_run,token
from .perception_features import describe,roles,strong_axes,vector
from .perception_pool import VERSION as POOL
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import encode,load_latest
from .search import STAGES

VERSION='party-atlas-1'
COUNTS={2:16,3:128}


def setup(a):
    engine=digest(a.binary)
    sensor=digest(a.sensor)
    meta=load_latest(a.root/'manifest.json')
    require(engine==meta['engine'] and meta['seedSpace']==SEED_SPACE,'different campaign')
    if a.phase==2:
        m=load_latest(a.profiles/'settings.json')
        require(m['version']==POOL and m['sensor']==sensor and m['engine']==engine and
                m['n']==COUNTS[2] and m['seedSpace']==SEED_SPACE,'different search anchors')
    return dict(version=VERSION,engine=engine,sensor=sensor,seedSpace=SEED_SPACE,
                code=digest(Path(__file__)),phase=a.phase,n=STAGES[a.phase].verify,
                pairs=COUNTS[a.phase],reused=(a.phase==2))


def reference(a,pool,g):
    k=pool.team.key
    r=read_checkpoint(a.root,k,g,a.phase)
    d=r['detail']
    p=Plan.decode(r['plan'])
    validate(p,pool.team,pool.catalog,g)
    n=d['n']
    seed=d['scenes'][0]['seed']
    require((d['team'],d['gold'],d['phase'],n)==(k,g,a.phase,STAGES[a.phase].verify) and
            d['script']==render(p,pool.team,DURATION,n) and len(r['values'][0])==n and
            abs(fmean(r['values'][0])-d['mean'])<.001,'changed locked nomination')
    return p,d,seed,r['values'][0]


def previous(a,pool,g,p,rows):
    old=inflate(file_at(a.profiles,pool.team.key,g))
    n=COUNTS[a.phase]
    text=render(p,pool.team,DURATION,n)
    require((old['team'],old['gold'],old['version'],old['n'],old['script'])==
            (pool.team.key,g,POOL,n,token(text)) and Plan.decode(old['plan'])==p and
            old['vectors']==[vector(m) for m in old['actors']] and
            old['samples']==(1+len(rows))*n and len(old['probes'])==len(rows),
            'wrong cached character state')
    for r,(i,group,key,step,s) in zip(old['probes'],rows):
        require((r['slot'],r['group'],r['stat'],r['step'],r['key'])==
                (i,group,key,step,token(s)),'different perturbation')
    mean=sum(m['total']['dps'] for m in old['actors'])
    return old['seed'],mean,old['probes'],None


def perturbations(a,pool,g,p,rows,seed,values,bench,tick):
    n=COUNTS[a.phase]
    text=render(p,pool.team,DURATION,n)
    def run(script):
        trial=bench.run(script,n,seed,pool.team.goal,True)
        require(trial['trace']['particleCount']==n*19,'incorrect interval')
        return compact(trial)
    base=run(text)
    require(len(base['values'])==n and all(abs(x-y)<1e-5 for x,y in zip(base['values'],values)),
            'new seeds in the reference prefix')
    mean=fmean(base['values'])
    observations=[]
    keep=[base]
    for j,(i,group,key,step,s) in enumerate(rows):
        r=run(s)
        keep.append(r)
        c=contrast(base['values'],r['values'])
        effects=[(y-x)/mean for x,y in zip(base['members'],r['members'])]
        counts=[y-x for x,y in zip(base['bursts'],r['bursts'])]
        require(abs(sum(effects)*mean-c['delta'])<.001,'unattributed probe')
        observations.append(dict(slot=i,group=group,stat=key,step=step,key=token(s),
                                 effects=effects,bursts=counts,spread=c['half']/mean))
        if j%8==7:
            tick(j+1)
    return seed,mean,observations,keep


def view(m,role,i,changes):
    family=m['groups']
    main=max(family,key=lambda k:family[k]['dps'],default=None)
    t=m['total']
    probes=[]
    hints=[]
    for v in changes:
        if v['slot']!=i:
            continue
        gain=sum(v['effects'])
        own=v['effects'][i]
        hints.append(dict(group=v['group'],stat=v['stat'],delta=gain,half=v['spread']))
        probes.append([v['group'],v['stat'],v['step'],round(gain,9),round(v['spread'],9),
                       round(own,9),round(gain-own,9),v['bursts'][i]])
    require(sum(item[0]=='increment' for item in probes)==8,'not all actor axes')
    return dict(name=m['name'],role=role,element=m['element'],axes=strong_axes(hints),
                dps=t['dps'],share=m['share'],field=m['seconds'],back=t['off'],
                q=m['q'],e=m['e'],main=main,groups={k:[x['dps'],x['hits'],x['cr'],x['over'],
                                    x['vapes'],x['critShare']] for k,x in family.items()},
                crit=t['cr'],overflow=t['over'],cd=t['cd'],atk=t['atk'],hp=t['hp'],
                em=t['em'],bonus=t['elementBonus'],app=m['applications'].get(m['element'],0),
                probes=probes)


def observe(a,pool,g,bench):
    k=pool.team.key
    p,d,seed,values=reference(a,pool,g)
    n=COUNTS[a.phase]
    text=render(p,pool.team,DURATION,n)
    rows=list(probes(pool.team,p,text,pool.catalog,g,n,False))
    require(len(rows)==len({token(r[-1]) for r in rows}),'duplicate probe')
    f=work_at(a.out,k,g)
    def tick(j):
        stamp(f,k,g,'atlas',j,len(rows),0,1,j*n if a.phase==3 else 0)
    tick(0)
    raw=bench.run(d['script'],d['n'],seed,pool.team.goal,True)
    observed=profile_run(a.sensor,d['script'],d['n'],seed,pool.team.goal)
    check_profile(observed,raw,pool.team)
    require(all(abs(x-y)<1e-5 for x,y in zip(values,raw['values'])) and
            d['mean']==round(raw['mean'],3),'profile is not the exact locked script')
    actors=describe(observed)
    if a.phase==2:
        source,mean,changes,detail=previous(a,pool,g,p,rows)
    else:
        source,mean,changes,detail=perturbations(a,pool,g,p,rows,seed,values,bench,tick)
    names=roles(actors)
    public=[view(m,names[i],i,changes) for i,m in enumerate(actors)]
    point=dict(team=k,gold=g,at=d['at'],locked=d['mean'],seed=seed,script=token(d['script']),
               phase=a.phase,n=d['n'],base=round(mean,3),probeSeed=source,
               samples=n*len(rows),actors=public,equipment=p.members)
    return dict(point=point,plan=p,profile=actors,probes=changes,raw=detail,
                hash=hashlib.sha256(encode(values)).hexdigest(),at=int(time.time()))


def lane(a,jobs):
    catalog=read_catalog()
    bench=Bench(a.binary)
    try:
        for k,g in jobs:
            if (a.out/'pause').is_file():
                break
            pool=Pool(BY_KEY[k],catalog)
            doc=observe(a,pool,g,bench)
            store(file_at(a.out,k,g),doc)
            p=doc['point']
            stamp(work_at(a.out,k,g),k,g,'done',len(doc['probes']),len(doc['probes']),1,1,
                  p['samples'] if a.phase==3 else 0)
            print(doc['at'],k,g,p['samples'],p['actors'][0]['role'],p['actors'][0]['axes'],flush=True)
    finally:
        bench.close()


def options(p):
    for k in ('binary','sensor','profiles','root','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--teams',required=True)
    p.add_argument('--gold',type=int)
    p.add_argument('--phase',type=int,choices=(2,3),required=True)
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    options(parser)
    args=parser.parse_args()
    jobs=targets(args)
    settings(args,setup(args))
    run_lanes(args,jobs,lane)
