"""Advance teams by observed results only, keeping the low-cost brackets alive."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import math
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import parse_levels
from .pool import Library, DRIVERS, read, save
from .propose import resize
from .share import Exchange


def summary(root,partial=False,verbose=False):
    counts=Counter()
    reasons=Counter()
    drivers=defaultdict(Counter)
    groups=defaultdict(list)
    meta=read(root/'manifest.json')
    for f in sorted(root.glob('*/*.json.gz')):
        res=read(f)
        k=res['names'][0]
        best=res['finalists'][0]
        counts.update(jobs=1,unique=res['unique'],samples=res['samples'],stable=int(best['stable']),
                      valid=int(best['strict']))
        reasons.update(res['errors'])
        drivers[k].update(jobs=1,stable=int(best['stable']))
        if best['strict']:
            groups[(k,res['gold'])].append((best['mean'],best['personal'],res['names'][1:]))
    expected=(meta.get('extra') or {}).get('points',meta['jobs'])
    require(partial or counts['jobs']==expected,f'incomplete {root}, {counts["jobs"]}/{expected}')
    print(root.name,dict(counts),'invalid inputs',sum(reasons.values()),reasons.most_common(3))
    if verbose:
        for k in DRIVERS:
            print(k,dict(drivers[k]))
            for (driver,g),rows in sorted(groups.items()):
                if driver==k:
                    m,p,allies=max(rows)
                    print(g,round(m),round(p),','.join(allies))
    return counts


def load_points(roots):
    """Later completed searches replace earlier screens for a point by design."""
    result={}
    for root in roots:
        meta=read(root/'manifest.json')
        files=sorted(root.glob('*/*.json.gz'))
        expected=(meta.get('extra') or {}).get('points',meta['jobs'])
        require(len(files)==expected,f'{root}: expected {expected}, found {len(files)}')
        for f in files:
            key=f.parent.name
            gold=int(f.name.split('.')[0])
            result[key,gold]=f
    return result


def rankval(f,personal=False):
    score=f['personal'] if personal else f['mean']
    err=.55*f['sd']/math.sqrt(f['n'])
    return (score-err)*(1 if f['stable'] else .94 if f['strict'] else .62 if f['valid'] else .48)


def rankings(lib,points):
    groups=defaultdict(dict)
    roster={}
    for (key,g),path in sorted(points.items()):
        row=read(path)
        names=tuple(row['names'])
        pool=lib.party(names)
        require(key==pool.team.key and g==row['gold'],'mismatched result')
        roster[key]=dict(names=names,low=pool.low,high=pool.high)
        if not row['finalists']:
            continue
        best=row['finalists'][0]
        personal=max(row['finalists'],key=lambda u:rankval(u,True))
        info=(rankval(best),rankval(personal,True),best['stable'],best['strict'])
        tags=[str(g)]
        if g==pool.low:
            tags.append('low')
        if g==pool.high:
            tags.append('full')
        for mode in tags:
            groups[(names[0],pool.low,mode)][key]=info
    return roster,groups


def elect(group,teams,n):
    # Half the quota for strongest team DPS, a quarter for driver damage,
    # the rest for novel pairings that break up clusters of nearly tied squads.
    if not n:
        return []
    by_damage=sorted(group,key=lambda key:(group[key][0],key),reverse=True)
    by_driver=sorted(group,key=lambda key:(group[key][1],key),reverse=True)
    result=[]
    for pool,size in ((by_damage,(n+1)//2),(by_driver,(n+2)//4)):
        for key in pool:
            if size==0 or len(result)>=n:
                break
            if key not in result:
                result.append(key)
                size-=1
    used=Counter(a for key in result for a in teams[key]['names'][1:])
    while len(result)<min(n,len(group)):
        def weight(k):
            penalty=sum(used[a] for a in teams[k]['names'][1:])/len(result)
            return (group[k][0]*(1-.065*penalty), k)
        best=max((k for k in by_damage if k not in result),key=weight)
        result.append(best)
        used.update(teams[best]['names'][1:])
    return result


def select(lib,points,modes,quota,per_driver=0):
    roster,groups=rankings(lib,points)
    chosen=defaultdict(list)
    for driver in DRIVERS:
        mandatory=[]
        bonus=defaultdict(float)
        for (name,low,mode),data in sorted(groups.items()):
            if name!=driver or mode not in modes:
                continue
            keys=elect(data,roster,quota)
            if not keys:
                continue
            best=data[keys[0]][0]
            for i,k in enumerate(keys):
                chosen[k].append([low,mode,i])
                bonus[k]+=(data[k][0]/max(best,1))**3/(i+1)
            if per_driver:
                ready=[k for k in data if data[k][2]]
                if ready:
                    leader=max(ready,key=lambda k:(data[k][0],k))
                    if leader not in keys:
                        chosen[leader].append([low,mode,0])
                    if mode=='low' or mode=='full' and low==4:
                        mandatory.append(leader)
        if per_driver:
            # Make a full 48-gold chart possible even if a cost-discounted
            # team wins the four-limited bracket.
            at48=[k for k in roster if roster[k]['names'][0]==driver and roster[k]['high']==48 and (k,48) in points]
            if at48:
                live=groups[driver,4,'full']
                k=max(at48,key=lambda k:(live[k][2],live[k][0],k))
                mandatory.append(k)
                if k not in chosen:
                    chosen[k].append([4,'full',-1])
            def winner(mode):
                data={key:v for (d,_,m),group in groups.items() if d==driver and m==mode
                      for key,v in group.items() if v[2]}
                if data:
                    k=max(data,key=lambda key:(data[key][0],key))
                    mandatory.append(k)
                    if k not in chosen:
                        chosen[k].append([roster[k]['low'],mode,0])
            for mode in modes:
                if mode!='low':
                    winner(mode)
            keys=[k for k in chosen if roster[k]['names'][0]==driver]
            top=list(dict.fromkeys(mandatory))
            top+=sorted((k for k in keys if k not in top),key=lambda k:(bonus[k],k),
                        reverse=True)[:max(0,per_driver-len(top))]
            for k in keys:
                if k not in top:
                    del chosen[k]
    return {key:dict(**roster[key],evidence=evidence) for key,evidence in sorted(chosen.items())}


def seeds_for(pool,g,files,*,limit=18,neighbors=4):
    items=sorted(files.items(),key=lambda kv:(abs(kv[0]-g),kv[0]))
    seeds={}
    for price,path in items[:neighbors]:
        row=read(path)
        for i,item in enumerate(row['finalists'][:6 if price==g else 3]):
            original=Plan.decode(item['plan'])
            rng=random.Random(stable_seed('resize',pool.team.key,g,price,i))
            if abs(price-g)==1 and not i:
                for p in pool.step(original,g,g-price):
                    seeds[p]=None
            # Tier conversion can reassign rolls at the 12-gold boundary.
            # A same-price challenger must keep the exact original build.
            p=original if price==g else resize(pool,original,g,rng if i else None)
            seeds[p]=None
    return list(seeds)[:limit]


def make_jobs(lib,teams,points,modes,share=0):
    exchange=Exchange(lib,points) if share else None
    files=defaultdict(dict)
    for (key,g),v in points.items():
        files[key][g]=v
    jobs=[]
    for key,team in teams.items():
        pool=lib.party(tuple(team['names']))
        for g in parse_levels(team,modes):
            seeds=seeds_for(pool,g,files[key])
            if exchange:
                seeds+=exchange.enrich(pool,g,seeds,share)
            jobs.append(dict(key=key,names=pool.team.names,gold=g,seeds=seeds))
    return jobs


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('roots',type=Path,nargs='+')
    p.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    p.add_argument('--out',type=Path)
    p.add_argument('--partial',action='store_true')
    p.add_argument('--verbose',action='store_true')
    p.add_argument('--modes',type=lambda x:x.split(','),default=['low','4','12','full'])
    p.add_argument('--levels',type=lambda x:x.split(','),default=['low','4','12','full'])
    p.add_argument('--quota',type=int,default=12)
    p.add_argument('--per-driver',type=int,default=0)
    p.add_argument('--share',type=int,choices=range(25),default=0,
                   help='test additional policies from other teams with this driver')
    args=p.parse_args()
    if not args.out:
        for root in args.roots:
            summary(root,args.partial,args.verbose)
        return
    lib=Library(args.catalog)
    points=load_points(args.roots)
    teams=select(lib,points,args.modes,args.quota,args.per_driver)
    jobs=make_jobs(lib,teams,points,args.levels,args.share)
    print('teams',len(teams),'points',len(jobs),
          Counter(t['names'][0] for t in teams.values()),flush=True)
    save(args.out,dict(teams=teams,jobs=jobs))


if __name__=='__main__':
    main()
