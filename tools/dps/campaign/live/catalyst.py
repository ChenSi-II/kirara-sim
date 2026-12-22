"""Paired, equal-budget weapon tests for the Yanfei / Nicole teams.

Two experiments share the same rotation, teammates, spending and seeds.
Hold the artifacts fixed, then independently fit Yanfei's artifacts on an
identical legal grid. Lock every weapon before measuring the test set.
No comparisons or test values from this module are used to decide the winner.
"""
import argparse
import hashlib
from itertools import islice
from math import sqrt
from pathlib import Path
from statistics import mean, stdev
import time

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .discover import digest, inflate
from .duet_search import (arguments, file_at, run_lanes, script_id, settings,
                          stamp, store, targets, work_at)
from .engine import Bench, SEED_SPACE, Score, stable_seed
from .network import NICOLE
from .refit import move
from .roster import BY_KEY
from .rules import DURATION, Plan, render, validate, weapon_cost
from .run import encode, load_latest
from .search import interleave, search_version

VERSION = 'catalyst-1'
SCREEN = 2
RACE = 24
KEEP = 5
BIASES = (-6,-3,0,3,6,9,-9,1,-1,4,-4)
WEAPONS = 10


def arms(pool, p):
    b = p.members[0]
    paid = weapon_cost(b.weapon, pool.catalog)
    choices = (pool.paid if paid else pool.free)[0]
    require(pool.team.key in NICOLE and b.weapon in choices and len(set(choices))==WEAPONS,
            'unsupported weapon pool')
    for key in sorted(choices):
        yield p.change(0,weapon=key,refine=b.refine if paid else pool.free_rank(key))


def grid(pool, g, p, width):
    """A common, weapon-blind set of feasible artifacts, including the incumbent.

    Keep the original ER options and search both sides of the crit cap. Never
    count identical artifacts twice. Every weapon gets exactly the same rows.
    """
    b = p.members[0]
    def variants():
        for n in (1,3,5,7,2,4,6,8):
            for src,dst in (('cr','cd'),('cd','cr'),('atk%','em'),('em','atk%'),
                            ('er','em'),('em','er'),('er','atk%'),('atk%','er')):
                q = move(b,g,src,dst,n)
                if q:
                    yield b.artifact, b.mains, q.rolls

    def fresh():
        for bias in BIASES:
            for code in pool.roles[0].mains:
                for artifact in pool.roles[0].sets:
                    # Weapon identity (including the incumbent) never sets the
                    # center of this grid. Both circlets, ATK and EM sands.
                    yield (artifact,*pool.gear(0,g,'skywardatlas',artifact,code,bias))

    def all_rows():
        yield b.artifact,b.mains,b.rolls
        yield from interleave((variants(),fresh(),islice(fresh(),32,None)))

    seen = set()
    for row in all_rows():
        if row not in seen:
            seen.add(row)
            yield p.change(0,artifact=row[0],mains=row[1],rolls=row[2])
            if len(seen)==width:
                return
    raise ValueError('not enough distinct feasible artifact variants')


def spread(pool,g,p,width):
    """Round robin every variant across every equal-cost weapon."""
    for q in grid(pool,g,p,width):
        yield from arms(pool,q)


def sample(bench,pool,g,p,n,seed,detail=False):
    validate(p,pool.team,pool.catalog,g)
    raw = bench.run(render(p,pool.team,DURATION,n),n,seed,pool.team.goal,detail)
    return Score(raw,seed)


def paired(a,b):
    diff = [v-u for v,u in zip(a,b)]
    require(len(diff)==len(a)==len(b)>1,'mismatched paired samples')
    delta = mean(diff)
    half = 1.96*stdev(diff)/sqrt(len(diff))
    return [round(delta,3),round(half,3),round(delta/mean(b),8)]


def metrics(value):
    r = value.samples[0]
    m = value.diagnostics()[0]['members'][0]
    return dict(mean=round(value.mean,3),half=round(value.se*1.96,3),driver=m['dps'],
                cr=m['cr'],overflow=m['overflow'],rate=value.reaction,
                skill=m['skill'],burst=m['burst'],sources=m['sources'],values=r['values'])


def compete(args,pool,g,p,bench,pulse):
    key = pool.team.key
    seeds = [stable_seed(SEED_SPACE,VERSION,key,g,args.phase,k) for k in ('pilot','race','lock')]
    gear = list(grid(pool,g,p,args.width))
    data = []
    for j,base in enumerate(arms(pool,p)):
        m = base.members[0]
        def combine(q):
            b = q.members[0]
            return base.change(0,artifact=b.artifact,mains=b.mains,rolls=b.rolls)
        entrants = list(map(combine,gear))
        require(len(set(entrants))==args.width and entrants[0]==base,'weapon grid')
        def trial(i,n,seed):
            out = sample(bench,pool,g,entrants[i],n,seed)
            return [i,round(out.mean,3),out.reaction]
        pilot = [trial(i,SCREEN,seeds[0]) for i in range(len(entrants))]
        advance = sorted((s for s in pilot if s[2] is not None),key=lambda r:-r[1])[:KEEP]
        require(len(advance)==KEEP,'missing competitive rotations')
        race = [trial(i,RACE,seeds[1]) for i,_,_ in advance]
        win = max(race,key=lambda t:t[1])[0]
        data.append(dict(weapon=m.weapon,rank=m.refine,pilot=pilot,race=race,
                         chosen=entrants[win],fixed=base,index=win))
        pulse(j+1,0)
    # Lock all arms. Validation never feeds the artifact search.
    for j,entry in enumerate(data):
        for arm in ('fixed','chosen'):
            result = sample(bench,pool,g,entry[arm],args.verify,seeds[2],True)
            entry[arm+'Test'] = metrics(result)
        pulse(WEAPONS,j+1)
    paid = weapon_cost(p.members[0].weapon,pool.catalog)
    ref = 'surfsup' if paid else p.members[0].weapon
    original = next(d for d in data if d['weapon']==ref)
    for d in data:
        for arm in ('fixedTest','chosenTest'):
            d[arm]['pair'] = paired(d[arm]['values'],original[arm]['values'])
    return dict(team=key,gold=g,phase=args.phase,version=VERSION,reference=ref,paid=paid,
                seeds=seeds,source=p,rows=data,width=args.width,verify=args.verify,
                samples=WEAPONS*(args.width*SCREEN+KEEP*RACE+2*args.verify))


def lane(args,jobs):
    cat = read_catalog()
    bench = Bench(args.binary)
    try:
        for key,g in jobs:
            if (args.out/'pause').is_file():
                return
            pool = Pool(BY_KEY[key],cat)
            frozen = read_checkpoint(args.root,key,g,args.phase)
            p = Plan.decode(frozen['plan'])
            require(frozen['detail']['phase']==args.phase and frozen['detail']['team']==key
                    and frozen['detail']['gold']==g,'wrong source')
            state = work_at(args.out,key,g)
            began = time.monotonic()
            def pulse(a,b):
                stamp(state,key,g,'weapons',a+b,2*WEAPONS,b,WEAPONS,
                      a*(args.width*SCREEN+KEEP*RACE)+2*args.verify*b)
            pulse(0,0)
            row = compete(args,pool,g,p,bench,pulse)
            row.update(at=int(time.time()),seconds=round(time.monotonic()-began,2))
            store(file_at(args.out,key,g),row)
            stamp(state,key,g,'done',2*WEAPONS,2*WEAPONS,WEAPONS,WEAPONS,row['samples'])
            print(row['at'],key,g,row['samples'],row['reference'],row['seconds'],flush=True)
            if args.gold:
                for r in sorted(row['rows'],key=lambda r:-r['chosenTest']['mean']):
                    print(r['weapon'],r['rank'],r['index'],*[(
                        round(r[x]['mean']),round(r[x]['driver']),
                        r[x]['overflow'],*[round(v,1) for v in r[x]['pair'][:2]])
                        for x in ('fixedTest','chosenTest')],flush=True)
    finally:
        bench.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    parser.add_argument('--phase',type=int,choices=(1,2,3),default=3)
    parser.add_argument('--width',type=int,default=80,choices=range(32,129))
    parser.add_argument('--verify',type=int,default=256,choices=range(32,2049))
    args = parser.parse_args()
    jobs = targets(args)
    engine = digest(args.binary)
    config = load_latest(args.root/'manifest.json')
    require(engine==config['engine'] and SEED_SPACE==config['seedSpace'],'incompatible engine')
    settings(args,dict(version=VERSION,seedSpace=SEED_SPACE,engine=engine,width=args.width,
                       verify=args.verify,phase=args.phase,search=search_version(),
                       code=digest(Path(__file__))))
    run_lanes(args,jobs,lane)


if __name__=='__main__':
    main()
