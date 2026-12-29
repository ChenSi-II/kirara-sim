"""Convert one or more complete roster surveys into independent build searches.

The first pass through each roster uses a generic setup. The second seeds both
that setup and a move selected across many rosters. No score or build from a
previous published campaign can enter this queue.
"""
from collections import Counter
import argparse
from pathlib import Path

from ..model import require
from .batch import digest, parse_levels
from .pool import Library, read, save, VERSION
from .propose import replace
from .training import apply_opening


def initial(pool,g,profile):
    base=pool.preset(g)
    even=pool.preset(g,'even')
    seeded=[apply_opening(pool,base,g,profile),base,apply_opening(pool,even,g,profile),even]
    if g!=pool.low:
        seeded.append(apply_opening(pool,pool.preset(g,'weapon'),g,profile))
    if pool.team.names[0]=='anastasya' and base.members[0].cons==6:
        seeded.extend(replace(seeded[0],7,j) for j in (1,2,5))
    for p in dict.fromkeys(seeded):
        pool.check(p,g)
        yield p


def stage(lib,docs,profile,levels,done):
    teams={}
    for doc in docs:
        for key,t in doc['teams'].items():
            team=teams.setdefault(key,dict(names=t['names'],low=t['low'],high=t['high'],evidence=[]))
            require(t['names']==team['names'],'duplicate team key')
            team['evidence'].extend(t['evidence'])
    jobs=[]
    for key,t in sorted(teams.items()):
        pool=lib.party(tuple(t['names']))
        require(key==pool.team.key and t['low']==pool.low and t['high']==pool.high,'changed catalog')
        for g in parse_levels(t,levels):
            if (key,g) not in done:
                plans=list(initial(pool,g,profile[pool.team.names[0]]))
                jobs.append(dict(names=t['names'],key=key,gold=g,seeds=plans,protect=1))
    return dict(teams=teams,jobs=jobs)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sources',type=Path,nargs='+')
    p.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--openings',type=Path,required=True)
    p.add_argument('--exclude',type=Path,nargs='*',default=[])
    p.add_argument('--levels',type=lambda s:s.split(','),default=['low','4','12','full'])
    args=p.parse_args()
    done={(j['key'],j['gold']) for f in args.exclude for j in read(f)['jobs']}
    lib=Library(args.catalog)
    profile=read(args.openings)
    require(profile['catalog']==digest(args.catalog) and profile['version']==VERSION,'incompatible opening data')
    obj=stage(lib,[read(f) for f in args.sources],profile['drivers'],args.levels,done)
    print('teams',len(obj['teams']),'new jobs',len(obj['jobs']),
          Counter(j['names'][0] for j in obj['jobs']),'excluded',len(done))
    obj['inputs']={f.name:digest(f) for f in [*args.sources,*args.exclude,args.openings]}
    save(args.out,obj)


if __name__=='__main__':
    main()
