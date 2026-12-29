"""A separate, damage-attribution objective. Never choose on validation seeds.

Nominate from the team search results, then run the on-field objective using
the same investment rules and the same signature checks. Only a single
personal challenger is locked per driver and price, before either is verified.
"""
from collections import Counter,defaultdict
from pathlib import Path
import argparse
import math
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import digest,pack,extract
from .edition import driver_prices
from .moves import render
from .neighborhood import capital,concentrate
from .pool import Library,DRIVERS,VERSION,read,save
from .propose import resize,transplant
from .race import fingerprint
from .refine import leaders,record_points


def own(f):
    return f['personal']-.55*f.get('personalSD',f['sd'])/math.sqrt(f['n'])


def candidates(teams,histories):
    """Compare stable full scripts, not independent sums of member maxima."""
    by_driver=defaultdict(list)
    for (key,g),paths in sorted(histories.items()):
        driver=teams[key]['names'][0]
        possible=[f for path in paths for f in leaders(path) if f['stable']]
        if not possible:
            continue
        best=max(possible,key=own)
        by_driver[driver,g].append((own(best),key,best))
    return {t:sorted(records,key=lambda r:(r[0],r[1]),reverse=True) for t,records in by_driver.items()}


def nominate(groups,second=False):
    selected=set()
    for (driver,g),entries in groups.items():
        for index,(score,key,_) in enumerate(entries):
            if second:
                if index<1 or (index<2 and (score>=entries[0][0]*.98 or g==4)):
                    selected.add((key,g))
            elif index<2 or g==4 or index<3 and score>=entries[0][0]*.96:
                selected.add((key,g))
    return selected


def seeds(pool,g,paths,other,groups,teams,main,second):
    key=pool.team.key
    k=pool.team.names[0]
    plans={}
    def offer(p):
        pool.check(p,g)
        plans.setdefault(fingerprint(render(pool,p,1)),p)
    def enter(f):
        p=Plan.decode(f['plan'])
        require(fingerprint(render(pool,p,1))==f['id'],'input changed before personal search')
        offer(p)
    rows=[leaders(path) for path in reversed(paths)]
    stable=[f for r in rows for f in r if f['stable']]
    enter(max(stable,key=own))
    enter(leaders(main[key,g][-1])[0])
    for row in rows[:3]:
        enter(max((f for f in row if f['stable']),key=own,default=row[0]))
    protect=len(plans)
    for row in rows:
        for f in sorted(row,key=own,reverse=True)[:2]:
            enter(f)
    rng=random.Random(stable_seed(VERSION,'own-gear',key,g,second))
    for ng in (g-1,g+1,g-2,g+2):
        if (key,ng) not in other:
            continue
        fs=[f for path in other[key,ng] for f in leaders(path) if f['stable']]
        if fs:
            p=Plan.decode(max(fs,key=own)['plan'])
            offer(resize(pool,p,g))
            offer(resize(pool,p,g,rng))
    q=next(iter(plans.values()))
    for _,other_key,f in groups[k,g][:4]:
        if other_key==key:
            continue
        candidate=transplant(pool,tuple(teams[other_key]['names']),Plan.decode(f['plan']),g)
        offer(candidate)
        offer(q._replace(rotation=candidate.rotation))
        offer(candidate._replace(rotation=q.rotation))
    # Deliberately challenge each support's artifacts while the main DPS
    # keeps its own established equipment and movement.
    for j in (1,2,3):
        for artifact in ('noblesseoblige','tenacityofthemillelith','heartofthefurnace','epochaladvent',
                         'viridescentvenerer','instructor','scrolloftheheroofcindercity'):
            if artifact in pool.catalog['sets']:
                offer(q.change(j,artifact=artifact))
    for p in concentrate(pool,q,g,0,rng):
        offer(p)
    for p in pool.weapons(q,g,0):
        offer(p)
    for p in capital(pool,q,g,rng):
        offer(p)
    return list(plans.values()),protect


def check_inputs(paths,catalog):
    items=[read(root/'manifest.json') for root in paths]
    require(items and len({v['id'] for v in items})==len(paths),'repeated source')
    require(len({v['engine'] for v in items})==1 and all(
        v['version']==VERSION and v['catalog']==digest(catalog) for v in items),'incompatible search inputs')
    return items


def prepare(lib,teams,roots,prior=()):
    main=record_points(teams,roots)
    prev=record_points(teams,prior) if prior else main
    groups=candidates(teams,prev)
    selected=nominate(groups,bool(prior))
    jobs=[]
    for key,g in sorted(selected):
        pool=lib.party(tuple(teams[key]['names']))
        prepared,protect=seeds(pool,g,prev[key,g],prev,groups,teams,main,bool(prior))
        jobs.append(pack(dict(names=pool.team.names,key=key,gold=g,seeds=prepared,
                              objective='personal',protect=protect,retain=True)))
    return jobs


def attach(lib,teams,jobs,source,*,complete=True):
    """Freeze the personal alternative alongside the original team-first plan."""
    history=record_points(teams,[source])
    for paths in history.values():
        require(read(paths[-1]).get('objective')=='personal','not the personal search')
    choices=candidates(teams,history)
    lookup={(j['key'],j['gold']):j for j in jobs}
    expected={(teams[k]['names'][0],g) for k,g in lookup}
    if complete:
        require(expected==driver_prices(),'incomplete base set')
    require(set(choices)==expected,'missing a personal recommendation')
    counts=Counter()
    for (k,g),options in sorted(choices.items()):
        _,key,f=options[0]
        item=lookup[key,g]
        pool=lib.party(tuple(item['names']))
        plan=Plan.decode(f['plan'])
        pool.check(plan,g)
        script_id=fingerprint(render(pool,plan,1))
        require(script_id==f['id'],'changed personal entry')
        # A shared script uses the same samples. Keep ordinary alternatives
        # and differentiate identical visible scripts by fingerprint.
        ids=[fingerprint(render(pool,Plan.decode(x),1)) for x in item['plans']]
        if script_id not in ids:
            item['plans'].append(plan)
            counts['added']+=1
        else:
            counts['shared']+=1
        item['special']=dict(id=script_id,round=source.name,n=f['n'],score=f['personal'],
                             primary=script_id==ids[0])
    return counts


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sources',nargs='+',type=Path)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--teams',type=Path,required=True)
    ap.add_argument('--prior',type=Path,nargs='*',default=[])
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    teams=read(args.teams)['teams']
    sources=[*args.sources,*args.prior]
    check_inputs(sources,args.catalog)
    jobs=prepare(Library(args.catalog),teams,args.sources,args.prior)
    counts=Counter((j['names'][0],j['gold']) for j in jobs)
    require(set(counts)==driver_prices(),'missing driver price')
    print('jobs',len(jobs),'rosters per price',Counter(counts.values()),'prior',len(args.prior),
          'largest seed',max(len(extract(j)) for j in jobs),flush=True)
    save(args.out,dict(teams=teams,jobs=jobs,inputs=[digest(v/'manifest.json') for v in sources]))


if __name__=='__main__':
    main()
