"""Measure the actual return on deeper search using locked, independent seeds.

Replay progressively larger prefixes of one recorded joint search. Equal
selection budgets, identical holdout seeds and the same third-pass anchor in
each prefix isolate the effect of searching more candidates. These scores
are diagnostics only. No proposal is returned to the campaign.
"""
import argparse
from math import sqrt
from pathlib import Path
from statistics import fmean, median, stdev
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast, metrics
from .discover import inflate,digest
from .duet_duel import load_inputs
from .duet_search import arguments,file_at,measure,run_lanes,settings,stamp,store,targets,work_at
from .duet_tune import checked,stage_pool
from .engine import SEED_SPACE,Bench,stable_seed
from .ranker import holdout
from .rules import Plan,render,validate
from .roster import BY_KEY
from .run import atomic,encode,load_latest

VERSION='charge-curve-1'
PROMOTE=40
RACE=12
KEEP=6
SELECT=48
VERIFY=256


def thresholds(depth):
    return [max(256,depth//10),depth//4,depth//2,depth*3//4,depth]


def seeds_for(pool,g):
    return {s:stable_seed(SEED_SPACE,VERSION,pool.team.key,g,s)
            for s in ('screen','runoff','verify')}


def opening(args,pool,g):
    key=pool.team.key
    require(holdout(pool,g),'only held budgets')
    seed=seeds_for(pool,g)
    raw=inflate(file_at(args.tune,key,g))
    cfg=load_latest(args.tune/'settings.json')
    checked(pool,g,raw,'tune',cfg['depth'],cfg['rounds'])
    members=[Plan.decode([m,[0]*6]).members for m in raw['members']]
    rotations=list(map(tuple,raw['rotations']))
    pilots=[(Plan(members[i],rotations[j]),v) for i,j,*v in raw['stages'][0]]
    baseline=load_inputs(args.root,pool,g)[0]
    groups=[]
    for stop in thresholds(len(pilots)):
        values={p:v for p,v in pilots[:stop] if v[-1]}
        chosen=stage_pool(pool,values,PROMOTE+1)
        work=[baseline,*[q for q in chosen if q!=baseline][:PROMOTE-1]]
        require(len(set(work))==PROMOTE,'incomplete promotion')
        groups.append((stop,work))
    return baseline,groups,seed


def finalists(screen):
    eligible=[i for i,v in enumerate(screen) if v[-1]]
    chosen=sorted(eligible,key=lambda i:-screen[i][0])[:KEEP]
    require(len(chosen)==KEEP,'no finalists')
    return chosen


def champion(selected,indices):
    return indices[max((i for i,v in enumerate(selected) if v[-1]),key=lambda i:selected[i][0])]


def measure_curve(args,pool,g,bench):
    key=pool.team.key
    anchor,groups,seeds=opening(args,pool,g)
    cache={}
    samples=0
    status=work_at(args.out,key,g)
    def step(i):
        stamp(status,key,g,'curve',i,2*len(groups)+1,i,len(groups)*2+1,samples)

    def test(q,stage):
        nonlocal samples
        n=RACE if stage=='screen' else SELECT
        if (q,stage) not in cache:
            cache[q,stage]=measure(bench,pool,g,q,seeds[stage],n)
            samples+=n
        return cache[q,stage]

    step(0)
    locks=[anchor]
    data=[]
    for j,(count,plans) in enumerate(groups):
        scores=[test(q,'screen') for q in plans]
        best=finalists(scores)
        selected=[test(plans[i],'runoff') for i in best]
        i=champion(selected,best)
        data.append(dict(count=count,screen=scores,finalists=best,runoff=selected,winner=i))
        locks.append(plans[i])
        step(j+1)
    # Preserve the validation result even if another depth happened to win.
    results=[]
    for j,p in enumerate(locks):
        validate(p,pool.team,pool.catalog,g)
        raw=bench.run(render(p,pool.team,120,VERIFY),VERIFY,seeds['verify'],pool.team.goal,True)
        require(raw['trace']['particleCount']==19*VERIFY and raw['eligible'],'independent curve lock')
        results.append(dict(plan=p,values=raw['values'],metrics=metrics(raw)))
        samples+=VERIFY
        step(len(groups)+j+1)
    return dict(team=key,gold=g,version=VERSION,seeds=seeds,stages=data,locked=results,
                samples=samples,at=int(time.time()),source=digest(file_at(args.tune,key,g)))


def lane(args,jobs):
    cat=read_catalog()
    bench=Bench(args.binary)
    try:
        for k,g in jobs:
            if (args.out/'pause').exists():
                return
            start=time.monotonic()
            row=measure_curve(args,Pool(BY_KEY[k],cat),g,bench)
            store(file_at(args.out,k,g),row)
            stamp(work_at(args.out,k,g),k,g,'done',11,11,11,11,row['samples'])
            print(row['at'],k,g,row['samples'],round(time.monotonic()-start,1),flush=True)
    finally:
        bench.close()

def verify(args,row,pool,g,bench):
    key=pool.team.key
    anchor,groups,seeds=opening(args,pool,g)
    require((key,g,seeds,VERSION)==(row['team'],row['gold'],row['seeds'],row['version'])
            and len(row['stages'])==len(groups)==5 and len(row['locked'])==6,'curve fields')
    require(row['source']==digest(file_at(args.tune,key,g)),'different joint search')
    cache=set()
    plans=[anchor]
    for (stop,candidates),d in zip(groups,row['stages']):
        require(d['count']==stop and len(d['screen'])==PROMOTE and len(d['runoff'])==KEEP,
                'different search depth')
        best=finalists(d['screen'])
        winner=champion(d['runoff'],best)
        require(best==d['finalists'] and d['winner']==winner,'winner changed after lock')
        p=candidates[winner]
        require(measure(bench,pool,g,p,seeds['screen'],RACE)==d['screen'][winner]
                and measure(bench,pool,g,p,seeds['runoff'],SELECT)==d['runoff'][best.index(winner)],
                'cannot replay selection')
        plans.append(p)
        cache.update((q,RACE) for q in candidates)
        cache.update((candidates[j],SELECT) for j in best)
    require(row['samples']==sum(n for _,n in cache)+len(plans)*VERIFY,'curve sample count')
    values=[]
    for locked,p in zip(row['locked'],plans):
        nums=locked['values']
        require(p==Plan.decode(locked['plan']) and len(nums)==VERIFY and all(0<x<1e11 for x in nums),
                'invalid lock')
        validate(p,pool.team,pool.catalog,g)
        test=bench.run(render(p,pool.team,120,args.replay),args.replay,seeds['verify'],pool.team.goal,True)
        require(all(abs(a-b)<1e-5 for a,b in zip(nums,test['values'])),'cannot replay validation')
        values.append(nums)
    def compare(a,b):
        return dict(contrast(a,b),ratio=round(fmean(b)/fmean(a)-1,8))
    return dict(team=key,gold=g,samples=row['samples'],scores=[round(fmean(v),3) for v in values],
                pairs=[compare(values[0],v) for v in values[1:]],
                deeper=[compare(v,values[-1]) for v in values[1:-1]])


def summary(pairs):
    ratios=[p['ratio'] for p in pairs]
    up=sum(p['delta']>p['half'] for p in pairs)
    down=sum(p['delta']<-p['half'] for p in pairs)
    return dict(n=len(pairs),up=up,down=down,uncertain=len(pairs)-up-down,
                median=round(median(ratios),7),mean=round(fmean(ratios),7),
                half=round(1.96*stdev(ratios)/sqrt(len(ratios)),7))


def report(args,jobs):
    points=[]
    catalog=read_catalog()
    bench=Bench(args.binary)
    try:
        for k,g in jobs:
            row=inflate(file_at(args.out,k,g))
            points.append(verify(args,row,Pool(BY_KEY[k],catalog),g,bench))
            print(int(time.time()),k,g,len(points),'checked',flush=True)
    finally:
        bench.close()
    data=dict(engine=digest(args.binary),seedSpace=SEED_SPACE,version=VERSION,verify=VERIFY,
              promote=PROMOTE,race=RACE,select=SELECT,keep=KEEP,points=points,
              counts=thresholds(load_latest(args.tune/'settings.json')['depth']),
              samples=sum(x['samples'] for x in points),replay=args.replay)
    for metric in ('pairs','deeper'):
        data[metric]=[summary(v) for v in zip(*(x[metric] for x in points))]
    raw=encode([data])
    require(not args.report.exists() or args.report.read_bytes()==raw,'different output')
    atomic(args.report,raw)
    print('curve',data['counts'],len(points),data['samples'],digest(args.report),flush=True)
    print(data['pairs'][-1],data['deeper'],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--tune',type=Path,required=True)
    p.add_argument('--report',type=Path)
    p.add_argument('--replay',type=int,default=3)
    args=p.parse_args()
    catalog=read_catalog()
    jobs=[(k,g) for k,g in targets(args) if holdout(Pool(BY_KEY[k],catalog),g)]
    require(jobs and 1<=args.replay<=VERIFY,'invalid diagnostic set')
    cfg=load_latest(args.tune/'settings.json')
    engine=digest(args.binary)
    manifest=load_latest(args.root/'manifest.json')
    require(manifest['engine']==cfg['engine']==engine and cfg['mode']=='tune' and
            manifest['seedSpace']==cfg['seedSpace']==SEED_SPACE and cfg['depth']>=2048,'wrong source')
    settings(args,dict(version=VERSION,engine=engine,seedSpace=SEED_SPACE,source=cfg,code=digest(Path(__file__))))
    if args.report:
        require(len(jobs)==48,'all held budgets required')
        report(args,jobs)
    else:
        run_lanes(args,jobs,lane)


if __name__=='__main__':
    main()
