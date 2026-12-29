"""Search again around multiple sweeps, neighbouring budgets and related teams.

All seeds come from search heats. A round is reproducible from its manifest.
No verification file, dashboard point or named team is an optimisation input.
"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import islice
from pathlib import Path
import math
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import digest,extract,pack
from .edition import prices,schedule
from .ladder import gather_peers, peer_availability, propagate
from .pool import Library, VERSION, read, save
from .propose import resize
from .qualify import load_points, rankval
from .race import fingerprint
from .moves import render


@lru_cache(1024)
def leaders(path):
    row=read(path)
    require('heats' in row and 'finalists' in row and row['finalists'],
            'refinement only accepts completed search heats')
    return row['finalists']


def metric(f):
    return f['stable'],f['strict'],rankval(f)


def anchor(t,g):
    return g in (t['low'],4,8,12,16,24,t['high'])


def record_points(teams,roots):
    """Keep every available finalist, using the latest search as the live score."""
    histories=defaultdict(list)
    for root in roots:
        for key,path in load_points([root]).items():
            if key[0] in teams:
                histories[key].append(path)
    return histories


def markers(teams,histories,threshold=.018,width=.025):
    reasons=defaultdict(list)
    current={}
    grouped=defaultdict(dict)
    for key,t in teams.items():
        driver=t['names'][0]
        last=None
        for g in schedule(t):
            k=key,g
            files=histories.get(k)
            require(files,'price missing from prior sweeps: '+str(k))
            fs=[leaders(f)[0] for f in files]
            lead=fs[-1]
            current[k]=lead
            if not lead['stable']:
                reasons[k].append('unstable')
            if anchor(t,g):
                reasons[k].append('anchor')
            if last and (key,g-1) in current and last['stable'] and last['mean']>(1+threshold)*lead['mean']:
                reasons[k].append('dip')
            if any(f['stable'] and f['mean']>(1+threshold)*lead['mean'] for f in fs[:-1]):
                reasons[k].append('lost')
            if lead['sd']/math.sqrt(lead['n'])>lead['mean']*.02:
                reasons[k].append('noisy')
            grouped[driver,g][k]=lead
            last=lead
    for members in grouped.values():
        for attr,reason in (('mean','leader'),('personal','personal')):
            eligible=[f[attr] for f in members.values() if f['stable']]
            if not eligible:
                continue
            top=max(eligible)
            for k,f in members.items():
                if f['stable'] and f[attr]>=(1-width)*top:
                    reasons[k].append(reason)
    return current,reasons


def assemble(pool,g,histories,grouped,peer_count=3,*,retain=False):
    """Compare the opposing sweeps on common seeds before making another edit."""
    key=pool.team.key
    result={}
    def offer(p):
        pool.check(p,g)
        # A change to an inactive branch must not consume a protected slot.
        result.setdefault(fingerprint(render(pool,p,1)),p)
    files=histories[key,g]
    finalists=[leaders(v) for v in reversed(files)]
    for entrants in finalists:
        p=Plan.decode(entrants[0]['plan'])
        if retain:
            require(entrants[0]['id']==fingerprint(render(pool,p,1)),'previous script was changed')
        offer(p)
    if retain:
        from .technique import EXTENDED
        if EXTENDED:
            from .finish import changes
            for p in tuple(result.values()):
                for q in changes(pool,p):
                    offer(q)
    protect=len(result) if retain else min(5,len(result))
    for i in (1,2):
        for entrants in finalists[:4]:
            if len(entrants)>i:
                offer(Plan.decode(entrants[i]['plan']))
    for other in (g-1,g+1):
        if (key,other) not in histories:
            continue
        choices=histories[key,other]
        best=max(choices,key=lambda f:metric(leaders(f)[0]))
        prev=dict(gold=other,finalists=leaders(best))
        rng=random.Random(stable_seed(VERSION,'propagate',key,g,other))
        for p in islice(propagate(pool,prev,g,rng),20):
            offer(p)
    for other in (g-2,g+2,g-3,g+3):
        if (key,other) in histories:
            best=leaders(histories[key,other][-1])[0]
            source=Plan.decode(best['plan'])
            rng=random.Random(stable_seed(VERSION,'bridge',key,g,other))
            offer(resize(pool,source,g))
            offer(resize(pool,source,g,rng))
    if peer_count:
        for p in gather_peers(pool,g,grouped,limit=peer_count):
            offer(p)
    return list(result.values()),protect


PROFILES={
    'all':set(),
    'anchors':{'anchor'},
    'leaders':{'leader','personal'},
    'risk':{'unstable','dip','lost','noisy'},
    'unstable':{'unstable'},
    'focus':{'leader','personal','unstable','dip','lost','noisy','anchor'},
    'practice':{'leader','personal','unstable'},
    'contenders':{'leader','personal','unstable','dip','lost','noisy'},
}


def extended_review(teams,current,per_driver):
    """Spend more trials on the closest actual four-gold challengers.

    Also re-open the leading team at entry price, twelve gold and the
    highest attainable spend. Select from search results only.
    """
    ranked=defaultdict(list)
    if not per_driver:
        return set()
    require(0<per_driver<=10,'invalid depth of four-gold review')
    for (key,g),f in current.items():
        k=teams[key]['names'][0]
        if f['stable'] and g in (prices(k).start,4,12,prices(k)[-1]):
            ranked[k,g].append((rankval(f),key))
    return {(key,g) for (_,g),rows in ranked.items()
            for _,key in sorted(rows,reverse=True)[:per_driver if g==4 else 1]}


def prepare(lib,teams,histories,profile='all',*,levels=(),peers=3,threshold=.018,width=.025,
            rehearse=False,retain=False,packed=False,extra=0):
    current,reasons=markers(teams,histories,threshold,width)
    extended=extended_review(teams,current,extra)
    grouped=peer_availability({k:files[-1] for k,files in histories.items()})
    jobs=[]
    for (key,g),f in sorted(current.items()):
        t=teams[key]
        tags=reasons.get((key,g),[])
        if ((key,g) not in extended and PROFILES[profile] and not PROFILES[profile].intersection(tags)
                and not (profile=='practice' and g==4)):
            continue
        if levels and g not in levels:
            continue
        pool=lib.party(tuple(t['names']))
        seeds,protect=assemble(pool,g,histories,grouped,peers,retain=retain)
        jobs.append(dict(names=pool.team.names,key=key,gold=g,protect=protect,seeds=seeds,
                         tags=tags,previous=f['mean']))
        if retain:
            jobs[-1].update(retain=True)
        if (key,g) in extended:
            require(not rehearse,'choose only one review method')
            jobs[-1].update(budget='champion',tags=[*tags,'extended'])
        if rehearse:
            from .rehearse import offer_lines
            proposed,counts=offer_lines(pool,g,seeds)
            jobs[-1].update(seeds=proposed,rehearsal=counts,budget='drill')
        if packed or rehearse:
            pack(jobs[-1])
    return jobs


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sources',type=Path,nargs='+')
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--teams',type=Path,required=True)
    ap.add_argument('--profile',choices=PROFILES,default='all')
    ap.add_argument('--levels',type=lambda s:list(map(int,s.split(','))),default=[])
    ap.add_argument('--peers',type=int,default=3)
    ap.add_argument('--threshold',type=float,default=.018)
    ap.add_argument('--width',type=float,default=.025)
    ap.add_argument('--rehearse',action='store_true',help='test all driver strings with the incumbent build')
    ap.add_argument('--retain',action='store_true',help='retest every prior leader up through the last heat')
    ap.add_argument('--extra',type=int,default=0,help='deepen the top N at four gold and the entry/12/high leaders')
    ap.add_argument('--out',type=Path)
    args=ap.parse_args()
    teams=read(args.teams)['teams']
    manifests={f.name:read(f/'manifest.json') for f in args.sources}
    require(len(manifests)==len(args.sources) and len({m['engine'] for m in manifests.values()})==1,
            'duplicate roots or mixed engines')
    require(all(m['version']==VERSION and m['catalog']==digest(args.catalog) for m in manifests.values()),
            'incompatible search inputs')
    histories=record_points(teams,args.sources)
    lib=Library(args.catalog)
    if not args.out:
        current,reasons=markers(teams,histories,args.threshold,args.width)
        print(len(current),'points',Counter(v for tags in reasons.values() for v in tags))
        for profile,tags in PROFILES.items():
            if tags:
                print(profile,sum(bool(tags.intersection(r)) or (profile=='practice' and g==4) for (_,g),r in reasons.items()))
        return
    jobs=prepare(lib,teams,histories,args.profile,levels=args.levels,peers=args.peers,
                 threshold=args.threshold,width=args.width,rehearse=args.rehearse,retain=args.retain,
                 packed=True,extra=args.extra)
    if args.retain:
        print('retained entrants',Counter(j['protect'] for j in jobs),flush=True)
    if args.rehearse:
        counts=Counter()
        for job in jobs:
            counts.update(job['rehearsal'])
        print('rehearsal',counts,flush=True)
    print('jobs',len(jobs),'tags',Counter(m for j in jobs for m in j['tags']),
          'seed plans',sum(len(extract(j)) for j in jobs),flush=True)
    save(args.out,dict(teams=teams,jobs=[pack(job) for job in jobs],profile=args.profile,
                       inputs=[digest(f/'manifest.json') for f in args.sources]))


if __name__=='__main__':
    main()
