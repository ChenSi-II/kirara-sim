"""Counterfactual loadouts at a fixed rotation and exact budget.

Only training budgets are measured here. The generator has no access to
validation scores, the later joint search, or full-profile illustrations.
"""
import argparse
from collections import Counter
from itertools import islice
from pathlib import Path
from random import Random
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_duel import load_inputs
from .duet_search import file_at,run_lanes,settings,stamp,store,targets,work_at
from .duet_tune import catalyst_opening,build_child
from .engine import Bench, SEED_SPACE,stable_seed
from .network import NICOLE
from .perception import token
from .perception_features import vector
from .perception_pool import VERSION as SENSE
from .ranker import holdout
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import load_latest
from .search import interleave,search_version

VERSION='party-gear-1'
N=4
WIDTH=768


def rng_id(team,g,purpose):
    return stable_seed(SEED_SPACE,VERSION,team,g,purpose)


def anchor(root,pool,g):
    key=pool.team.key
    r=inflate(file_at(root,key,g))
    require((r['version'],r['team'],r['gold'],r['n'],r['holdout'],r['seed'])==
            (SENSE,key,g,16,holdout(pool,g),stable_seed(SEED_SPACE,SENSE,key,g,'observation')),
            'mixed actor measurements')
    p=Plan.decode(r['plan'])
    validate(p,pool.team,pool.catalog,g)
    require(r['script']==token(render(p,pool.team,DURATION,r['n'])) and
            r['vectors']==[vector(x) for x in r['actors']] and
            [a['name'] for a in r['actors']]==list(pool.team.names),'input observation mismatch')
    for i in range(4):
        rows=[t for t in r['probes'] if t['slot']==i and t['group']=='increment']
        require(len(rows)==len({x['stat'] for x in rows})==8,'missing response channel')
    return p,r


def local(pool,g,p,rng):
    def stream(slot):
        yield from pool.weapons(p,g,slot)
        yield from pool.gear_moves(p,g,slot)
        for size in (1,2,5):
            yield from pool.shifts(p,g,slot,size)
    slots=list(range(4))
    rng.shuffle(slots)
    yield from interleave([*(stream(i) for i in slots),pool.level_moves(p,g),
                           islice(pool.transfer(p,g,rng),48)])


def changes(pool,g,p,peers,rng):
    """Broaden the pool without remeasuring equivalent scripts."""
    for j in range(400000):
        if j%15==0:
            q=pool.seed(g,rng)
        elif j%5==0:
            q=rng.choice(peers)
        else:
            q=p
        if j%3==0:
            slot=rng.randrange(4)
            b=q.members[slot]
            role=pool.roles[slot]
            aset=rng.choice(role.sets)
            mains,rolls=pool.gear(slot,g,b.weapon,aset,rng.choice(role.mains),rng.randint(-7,7))
            q=q.change(slot,artifact=aset,mains=mains,rolls=rolls)
        if j%3!=0 or j%2==1:
            q=build_child(pool,g,q,rng.choice(peers),rng)
        yield Plan(q.members,p.rotation)


def bank(root,pool,g,p,size,purpose):
    """Exactly the same pool is offered to every predictor in a comparison."""
    require(size>=WIDTH,'candidate bank too small')
    rng=Random(rng_id(pool.team.key,g,purpose))
    initial=[Plan(v.members,p.rotation) for v in load_inputs(root,pool,g)]
    require(initial[0]==p,'different starting build')
    grid,width=catalyst_opening(pool,g,p,initial,rng,min(size//3,720))
    arms=Counter(v.members[0].weapon for v in grid)
    require(len(arms)==10*(int(g>pool.low)+int(g<=pool.high-5)) and set(arms.values())=={width},
            'unbalanced opening')
    result=dict.fromkeys([p,*grid,*initial])
    nearby=list(local(pool,g,p,rng))
    rng.shuffle(nearby)
    result.update(dict.fromkeys(nearby[:size//4]))
    peers=[*initial,*grid,*nearby]
    for other in changes(pool,g,p,peers,rng):
        if len(result)>=size:
            break
        result[other]=None
    require(len(result)==size and len({q.members for q in result})==size,'not enough loadouts')
    for q in result:
        require(q.rotation==p.rotation,'a gear contrast changed its policy')
        validate(q,pool.team,pool.catalog,g)
    return list(result)


def measure(bench,team,p,n,seed):
    raw=bench.run(render(p,team,DURATION,n),n,seed,team.goal,True)
    tr=raw['trace']['yanfei']
    require(raw['trace']['particleCount']==19*n and raw['eligible']>0,'incorrect energy or no charged hits')
    return [round(raw['mean'],4),round(raw['success']/raw['eligible'],6),tr['doubleHit']/n,
            *[m['bursts']/n for m in raw['members']],
            *[round(m['damage']/n/DURATION,4) for m in raw['members']]]


def one(args,pool,g,bench):
    started=time.monotonic()
    k=pool.team.key
    require(not holdout(pool,g),'training cannot use a held-out point')
    p,profile=anchor(args.profiles,pool,g)
    status=work_at(args.out,k,g)
    def progress(n,mode):
        stamp(status,k,g,mode,n,WIDTH,0,0,n*N)
    progress(0,'gear')
    candidates=bank(args.root,pool,g,p,WIDTH,'train-bank')
    seed=rng_id(k,g,'train-values')
    trials=[]
    for i,q in enumerate(candidates,1):
        trials.append([q.members,*measure(bench,pool.team,q,N,seed)])
        if i%48==0:
            progress(i,'gear')
    data=dict(version=VERSION,team=k,gold=g,seed=seed,n=N,plan=p,profile=profile['script'],
              width=WIDTH,trials=trials,at=int(time.time()),samples=N*WIDTH,
              seconds=round(time.monotonic()-started,3))
    store(file_at(args.out,k,g),data)
    progress(WIDTH,'done')
    print(data['at'],k,g,data['samples'],data['seconds'],flush=True)


def lane(args,jobs):
    catalog=read_catalog()
    bench=Bench(args.binary)
    try:
        for k,g in jobs:
            if (args.out/'pause').is_file():
                break
            one(args,Pool(BY_KEY[k],catalog),g,bench)
    finally:
        bench.close()


def common(p):
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--profiles',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--teams',required=True)
    p.add_argument('--gold',type=int)
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)


def inputs(args):
    cfg=load_latest(args.profiles/'settings.json')
    meta=load_latest(args.root/'manifest.json')
    require(cfg['version']==SENSE and cfg['n']==16 and
            cfg['engine']==meta['engine']==digest(args.binary) and
            cfg['seedSpace']==meta['seedSpace']==SEED_SPACE,'wrong training source')
    return dict(version=VERSION,engine=meta['engine'],seedSpace=SEED_SPACE,profiles=cfg,n=N,
                width=WIDTH,code=digest(Path(__file__)),search=search_version())


def main(args):
    catalog=read_catalog()
    jobs=[(k,g) for k,g in targets(args) if not holdout(Pool(BY_KEY[k],catalog),g)]
    require(jobs,'no eligible training points')
    settings(args,inputs(args))
    run_lanes(args,jobs,lane)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    common(p)
    main(p.parse_args())
