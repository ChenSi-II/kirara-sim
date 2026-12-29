"""Re-screen substitutions around four-gold leaders using their fitted inputs.

The initial roster survey uses a single equal-spend preset. Here the three
unchanged characters can keep the builds and actions of a strong real team.
Only a separate, longer race may nominate these lineups for the main search.
"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import digest,extract,pack
from .edition import DRIVERS,QIXUAN,VERSION
from .moves import render
from .neighbors import expand
from .personal import check_inputs
from .pool import Library,read,save
from .propose import replace,resize
from .qualify import load_points,rankval
from .race import fingerprint
from .restart import describe,job as prepare_job


def borrow(pool,p,slot,profiles,rng):
    """Offer the newcomer's action, then their whole kit with the spend repaired."""
    who=pool.team.names[slot]
    for _,_,m,move in profiles.get(who,())[:2]:
        alt=replace(p,slot+1,move)
        yield alt
        members=(*p.members[:slot],m,*p.members[slot+1:])
        yield resize(pool,Plan(members,alt.rotation),4,rng)


def variants(pool,p,slot,profiles):
    rng=random.Random(stable_seed('partners',VERSION,pool.team.key,slot))
    yield p
    if QIXUAN:
        from .qixuan import setup
        trial=setup(pool,4,0)
        yield replace(p,slot+1,trial.rotation[slot+1])
    yield from borrow(pool,p,slot,profiles,rng)
    for move in range(min(4,pool.dims[slot+1])):
        yield replace(p,slot+1,move)
    yield replace(p,5,0)


def prepare(lib,points,count=2):
    names={}
    profiles=defaultdict(list)
    for (key,g),path in sorted(points.items()):
        if g!=4:
            continue
        row=read(path)
        names[key]=row['names']
        f=row['finalists'][0]
        if f['stable']:
            p=Plan.decode(f['plan'])
            for slot,k in enumerate(names[key][1:],1):
                profiles[k].append((rankval(f),key,p.members[slot],p.rotation[slot+1]))
    for rows in profiles.values():
        rows.sort(reverse=True)
    teams={}
    jobs=[]
    origins=Counter()
    for item in expand(lib,points,['4'],count,True):
        pool=lib.party(tuple(item['names']))
        key=pool.team.key
        require((key,4) not in points and key not in teams,'repeat partner roster')
        sources=list(dict.fromkeys(k for k,g in item['sources']))
        seeds={}
        def add(p):
            pool.check(p,4)
            seeds.setdefault(fingerprint(render(pool,p,1)),p)
        for p in item['seeds'][:3]:
            add(p)
        changes=[]
        for old in sources:
            added,=set(pool.team.names)-set(names[old])
            removed,=set(names[old])-set(pool.team.names)
            changes.append((old,removed,added))
            origins[old]+=1
            slot=pool.team.names.index(added)
            for p in variants(pool,item['seeds'][0],slot,profiles):
                if len(seeds)>=6:
                    break
                add(p)
        teams[key]=describe(pool,'substitution',changes=changes)
        jobs.append(pack(dict(names=pool.team.names,key=key,gold=4,seeds=list(seeds.values()),protect=0)))
    print('starting teams',len(origins),'single replacements',sum(origins.values()),
          'distinct new rosters',len(teams),'by driver',dict(Counter(t['names'][0] for t in teams.values())),flush=True)
    return dict(teams=teams,jobs=jobs,origins=origins,preview='7.3.52')


def promote(data,points,limit):
    """Preserve leaders for each outgoing position, then compare overall."""
    teams=data['teams']
    require(set(points)=={(k,4) for k in teams},'missing substitution')
    by_driver=defaultdict(list)
    for key,t in teams.items():
        f=read(points[key,4])['finalists'][0]
        if f['stable']:
            by_driver[t['names'][0]].append((rankval(f),rankval(f,True),key))
    keep={}
    for k in DRIVERS:
        order=sorted(by_driver[k],reverse=True)
        require(len(order)>=limit,'insufficient stable substitutions')
        picked={}
        def take(key):
            if len(picked)<limit:
                picked[key]=teams[key]
        for _,_,key in order[:max(1,limit//3)]:
            take(key)
        for _,_,key in sorted(order,key=lambda r:(r[1],r[0],r[2]),reverse=True)[:max(1,limit//6)]:
            take(key)
        seen=set()
        for _,_,key in order:
            for origin,lost,added in teams[key]['changes']:
                if (origin,lost) not in seen:
                    take(key)
                    seen.add((origin,lost))
        for _,_,key in order:
            take(key)
            if len(picked)>=limit:
                break
        keep.update(picked)
    return keep


def repeat(lib,source,results,limit,manifest):
    data=read(source)
    require(manifest['source']==digest(source) and manifest['budget']=='partner','wrong substitution round')
    points=load_points([results])
    chosen=promote(data,points,limit)
    jobs=[]
    for job in data['jobs']:
        key=job['key']
        if key not in chosen:
            continue
        pool=lib.party(tuple(job['names']))
        top=read(points[key,4])['finalists'][0]
        seed=Plan.decode(top['plan'])
        require(fingerprint(render(pool,seed,1))==top['id'],'changed first-round winner')
        plans=[seed,*map(Plan.decode,extract(job))]
        for i in range(6):
            plans.append(replace(seed,0,i))
        if QIXUAN:
            from .qixuan import setup
            for i in range(5):
                p=setup(pool,4,i)
                plans.extend((p,p._replace(rotation=seed.rotation),seed._replace(rotation=p.rotation)))
        else:
            from .wider import opening
            for i in range(4):
                p=opening(pool,4,i)
                plans.extend((p,p._replace(rotation=seed.rotation),seed._replace(rotation=p.rotation)))
        jobs.append(prepare_job(pool,4,plans,1,retain=True))
    require(len(jobs)==len(chosen),'incomplete substitution final')
    return dict(teams=chosen,jobs=jobs,preview='7.3.52')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--roots',nargs='+',type=Path,required=True)
    ap.add_argument('--source',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--limit',type=int,default=24)
    ap.add_argument('--count',type=int,default=2)
    a=ap.parse_args()
    meta=check_inputs(a.roots,a.catalog)
    lib=Library(a.catalog)
    if a.source:
        require(len(a.roots)==1,'need one substitution race')
        data=repeat(lib,a.source,a.roots[0],a.limit,meta[0])
    else:
        data=prepare(lib,load_points(a.roots),a.count)
    data['inputs']=[digest(root/'manifest.json') for root in a.roots]
    print('teams',len(data['jobs']),'max seeds',max(len(extract(j)) for j in data['jobs']),flush=True)
    save(a.out,data)


if __name__=='__main__':
    main()
