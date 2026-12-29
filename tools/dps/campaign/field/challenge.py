"""Join the automatic and directed races before the full-price sweeps.

Use earlier scores only to nominate. Previous winners, especially those from
costly directed searches, always get a fresh paired comparison.
"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import pack,parse_levels,extract
from .directed import nominate,directed_seeds,TEAMS,ANA,M
from .moves import render
from .neighborhood import capital
from .pool import DRIVERS,Library,read,save
from .propose import resize
from .qualify import load_points,select,rankval,seeds_for
from .race import fingerprint
from .share import Exchange
from .technique import SECOND

LEVELS=('low','4','8','12','16','24','full')


def qualified(lib,points,quota,manual,limit,focus):
    # Elect leading team and leading personal DPS per tier, plus the best
    # of the paired competition at every key price. Keep two human controls
    # independent of early ranking so that a true like-for-like test exists.
    picks=select(lib,points,focus,quota,per_driver=limit)
    for k in (ANA,M):
        order=TEAMS[k][0]
        key=lib.party((k,*sorted(order))).team.key
        if (key,4) in points and key not in picks:
            picks[key]=manual[key]
    return picks


def top_entries(points,per=4,personal=1,levels=(4,),full=False):
    by_driver=defaultdict(list)
    for (key,g),p in points.items():
        if g not in levels and not full:
            continue
        d=read(p)
        f=d['finalists'][0]
        if not f['strict']:
            continue
        by_driver[d['names'][0],g].append((key,f))
    out=set()
    for (_,g),entries in by_driver.items():
        for own,q in ((False,per),(True,personal)):
            order=sorted(entries,key=lambda r:(r[1]['stable'],rankval(r[1],own),r[0]),reverse=True)
            out.update((key,g) for key,_ in order[:q])
    return out


def compose(lib,roots,quota=4,limit=0,levels=LEVELS,focus=LEVELS,top=0,personal=1,share=12):
    # Keep all sources for a team, including the first unassisted race.
    history=defaultdict(list)
    latest=load_points(roots)
    names=nominate(lib,DRIVERS)
    for root in roots:
        for token,f in load_points([root]).items():
            history[token].append(f)
    if top:
        chosen=top_entries(latest,top,personal,tuple(map(int,levels)))
        teams={}
        for key,g in sorted(chosen):
            pool=lib.party(tuple(read(latest[key,g])['names']))
            teams[key]=dict(names=pool.team.names,low=pool.low,high=pool.high)
    else:
        chosen=None
        teams=qualified(lib,latest,quota,names,limit,focus)
    exchange=Exchange(lib,latest) if share else None
    files=defaultdict(dict)
    for (key,g),p in latest.items():
        files[key][g]=p
    jobs=[]
    for key,t in sorted(teams.items()):
        pool=lib.party(tuple(t['names']))
        for g in parse_levels(t,levels):
            if chosen is not None and (key,g) not in chosen:
                continue
            proposals={}
            def offer(p):
                pool.check(p,g)
                proposals.setdefault(fingerprint(render(pool,p,1)),p)
            old=[read(f)['finalists'] for f in reversed(history[key,g])]
            for row in old:
                offer(Plan.decode(row[0]['plan']))
            controls=[]
            if key in names:
                controls=list(directed_seeds(pool,g,tuple(names[key]['order'])))
                offer(controls[0])
            protect=min(5,len(proposals))
            for row in old:
                for f in row[1:4]:
                    offer(Plan.decode(f['plan']))
            for p in seeds_for(pool,g,files[key],limit=18):
                offer(p)
            if exchange:
                for p in exchange.enrich(pool,g,list(proposals.values()),share):
                    offer(p)
            if key in names:
                for p in controls:
                    offer(p)
            else:
                # A non-directed squad can reuse the carry and any of the
                # supports present in a hand-designed setup, in its own order.
                order=tuple(sorted(pool.team.names[1:],key=lambda n:-(pool.lib.chars[n]['window'] or 13)))
                for p in directed_seeds(pool,g,order):
                    offer(p)
            # Bring back the strong 4-gold policies at every higher price,
            # keeping the support choices, gear and the actual input schedule.
            if g!=4:
                for f in reversed(history[key,4]):
                    plan=Plan.decode(read(f)['finalists'][0]['plan'])
                    for rng in (None,random.Random(stable_seed(key,g,'carry-forward'))):
                        offer(resize(pool,plan,g,rng))
            if g<=4 or g>=pool.high-2:
                for p in capital(pool,next(iter(proposals.values())),g,random.Random(stable_seed(key,g,'cost'))):
                    offer(p)
            jobs.append(pack(dict(names=pool.team.names,key=key,gold=g,protect=max(1,protect),seeds=list(proposals.values()))))
    return dict(teams=teams,jobs=jobs)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('roots',type=Path,nargs='+')
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--quota',type=int,default=4)
    ap.add_argument('--limit',type=int,default=0)
    ap.add_argument('--focus',type=lambda s:s.split(','),default=list(LEVELS))
    ap.add_argument('--levels',type=lambda s:s.split(','),default=list(LEVELS))
    ap.add_argument('--top',type=int,default=0)
    ap.add_argument('--personal',type=int,default=1)
    ap.add_argument('--share',type=int,default=12)
    args=ap.parse_args()
    require(SECOND,'use FIELD_DIRECTED=2')
    obj=compose(Library(args.catalog),args.roots,args.quota,args.limit,args.levels,args.focus,
                args.top,args.personal,args.share)
    ts,jobs=obj['teams'],obj['jobs']
    counts=[len(extract(j)) for j in jobs]
    print('teams',len(ts),'points',len(jobs),'total',sum(t['high']-t['low']+1 for t in ts.values()),
          'seeds',sum(counts),'largest',max(counts),
          Counter(t['names'][0] for t in ts.values()),flush=True)
    save(args.out,obj)


if __name__=='__main__':
    main()
