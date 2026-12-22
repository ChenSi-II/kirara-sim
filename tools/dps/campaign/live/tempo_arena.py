"""Blind comparison of joint proposal policies on the 48 held-out prices.

The measured parent is the closed first-pass proposal. The first four
methods differ only in how they rank the same pool. The last two are
evolutionary controls that may generate new plans. The expanded control
is allowed to spend the equivalent of the fresh parent observation.
No outcome of this experiment can be an input to the optimizer.
"""
import argparse
import hashlib
import math
from pathlib import Path
from random import Random
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import metrics
from .discover import digest,inflate
from .duet_net import Network
from .duet_search import file_at,run_lanes,script_id,settings,stamp,store,targets,work_at
from .duet_tune import perturb
from .engine import Bench,SEED_SPACE,stable_seed
from .ranker import holdout
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import encode,load_latest
from .sense_duel import finalists
from .sense_frontier import refresh
from .sense_net import Ranker
from .sense_tune import validated
from .tempo_data import arguments
from .tempo_features import read_clock
from .tempo_net import Tempo
from .tempo_pool import proposals,ranked,unique_scripts

VERSION='joint-compare-1'
MODELS=('timed','untimed','prior')
ARMS=(*MODELS,'random','evolution','extra')
FIRST=tuple(name+'First' for name in MODELS)
METHODS=('parent',*ARMS,*FIRST)
BANK=2048
WIDTH=64
NEXT=10
LAST=3
STAGES=(4,16,64,512)
COST=WIDTH*STAGES[0]+NEXT*STAGES[1]+LAST*STAGES[2]


def seeds(k,g):
    return {key:stable_seed(SEED_SPACE,VERSION,k,g,key) for key in ('bank','breed','random','short','mid','long','verify')}


def source(args,pool,g):
    cfg=load_latest(args.guided/'settings.json')
    r=inflate(file_at(args.guided,pool.team.key,g))
    require(r['party']==load_latest(args.models/'summary.json')['weights'] and cfg['mode']=='guided',
            'different first-pass search')
    return validated(pool,g,r,cfg)


def bank(pool,g,ctx,clock,options,seed):
    base=options[0]
    require(ctx.plan==base,'wrong starting point')
    rows=proposals(pool,g,ctx,clock,options,seed,BANK+640)
    return unique_scripts(pool,[base,*rows],BANK)


def grow(pool,g,origin,donors,pilot,seed,count):
    """Eight generations of eight. Never use predictions or timing data here."""
    rng=Random(seed)
    seen={}
    ids=set()
    while len(seen)<count:
        top=sorted(seen,key=seen.get,reverse=True)
        parents=top[:max(4,min(20,len(top)//3))] or [origin]
        batch=min(count-len(seen),8)
        attempts=0
        start=len(seen)
        stream=perturb(pool,g,parents,donors,rng)
        while len(seen)-start<batch:
            attempts+=1
            require(attempts<3000,'insufficient distinct moves')
            p=origin if not seen else next(stream)
            if p in seen:
                continue
            validate(p,pool.team,pool.catalog,g)
            fp=script_id(render(p,pool.team,DURATION,1))
            if fp in ids:
                continue
            seen[p]=pilot(p)
            ids.add(fp)
    return list(seen)


def cfg(args):
    info=load_latest(args.tempo/'summary.json')
    require(info['seedSpace']==SEED_SPACE and info['engine']==digest(args.binary) and
            info['mode']=='ready' and info['pilot']==args.pilot and
            info['origin']['source']==digest(args.guided/'settings.json') and
            info['origin']['sensor']==digest(args.sensor),'different training or test split')
    return dict(version=VERSION,seedSpace=SEED_SPACE,engine=info['engine'],sensor=info['origin']['sensor'],
                pilot=args.pilot,model=info['weights'],policy=info['origin']['model'],
                bank=BANK,stages=list(STAGES),width=WIDTH,next=NEXT,last=LAST,cost=COST,
                source={k:digest(Path(__file__).with_name(k+'.py')) for k in
                        ('tempo_arena','tempo_pool','tempo_features','tempo_net','sense_tune','duet_tune')})


def fingerprint(p,pool):
    return script_id(render(p,pool.team,DURATION,1))


def selectors(offers,score,pool,seed):
    choices={}
    tables={}
    for mode in MODELS:
        best=ranked(pool,offers[1:],score[mode],WIDTH-1)
        choices[mode+'First']=best[0]
        tables[mode]=[offers[0],*best]
    tables['random']=[offers[0],*Random(seed).sample(offers[1:],WIDTH-1)]
    return choices,tables


def model_for(a,advisor):
    if not a.pilot:
        return Tempo(a.tempo,advisor,a.sensor)
    # Development is a distinct setting and a separate output directory.
    # Only non-holdout points may be used in this wiring check.
    import numpy as np
    m=load_latest(a.tempo/'summary.json')
    require(m['pilot'] and m['weights']==digest(a.tempo/'weights.npz') and m['check'] and
            m['trainer']==digest(Path(__file__).with_name('tempo_net.py')) and
            m['origin']['model']==advisor.info['weights'],'incorrect pilot')
    probe=object.__new__(Tempo)
    probe.info=m
    with np.load(a.tempo/'weights.npz',allow_pickle=False) as z:
        probe.center=(z['mean'],z['std'])
        probe.weights={}
        for name in MODELS[:2]:
            prefix=name+'-0-'
            probe.weights[name]=[{k[len(prefix):]:z[k] for k in z.files if k.startswith(prefix)}]
    return probe


def run(a,pool,g,bench,advisor,policy,model):
    k=pool.team.key
    require(holdout(pool,g)!=a.pilot,'invalid split')
    if not a.pilot:
        require([k,g] not in model.info['fit'] and [k,g] not in advisor.info['training'] and
                g in policy.meta['heldGold'],'holdout leakage')
    seed=seeds(k,g)
    parents=source(a,pool,g)
    ref=parents[0]
    ctx,obs=refresh(advisor,bench,a.sensor,pool,g,ref,VERSION,1)
    timing=read_clock(a.sensor,pool,ref,obs)
    extra=math.ceil(obs['samples']/STAGES[0])
    offers=bank(pool,g,ctx,timing,parents,seed['bank'])
    scores=model.score(ctx,timing,offers[1:],advisor,policy)
    choices,shorts=selectors(offers,scores,pool,seed['random'])
    choices['parent']=ref
    # Reuse an identical rendered script across arms, even when the genotype
    # differs in an inactive branch. Every arm still spends its full budget.
    tables=[{} for _ in STAGES]
    ids={}
    plans=[]
    keys={}
    def index(p):
        if p not in ids:
            code=fingerprint(p,pool)
            if code not in keys:
                keys[code]=len(plans)
                plans.append(p)
            ids[p]=keys[code]
        return ids[p]
    require(index(ref)==0,'reference order')
    def value(p,j):
        t=tables[j]
        idx=index(p)
        if idx not in t:
            validate(p,pool.team,pool.catalog,g)
            n=STAGES[j]
            label=('short','mid','long','verify')[j]
            r=bench.run(render(p,pool.team,DURATION,n),n,seed[label],pool.team.goal,j==3)
            if j==3:
                require(r['trace']['particleCount']==19*n and len(r['values'])==n and r['eligible']>0,
                        'incomplete verification')
                t[idx]=dict(values=r['values'],metrics=metrics(r))
            else:
                t[idx]=r['mean']
        return t[idx]
    full=grow(pool,g,ref,parents,lambda p:value(p,0),seed['breed'],WIDTH+extra)
    shorts.update(evolution=full[:WIDTH],extra=full)
    screens={}
    for name in ARMS:
        rows=shorts[name]
        require(rows[0]==ref and len(set(map(index,rows)))==len(rows)==WIDTH+(extra if name=='extra' else 0),
                'different screening policy')
        for p in rows:
            value(p,0)
        group=[index(p) for p in rows]
        next_stage=finalists(tables[0],group,NEXT,0)
        for i in next_stage:
            value(plans[i],1)
        last=finalists(tables[1],next_stage,LAST,0)
        for i in last:
            value(plans[i],2)
        winner=max(last,key=tables[2].get)
        screens[name]=[group,next_stage,last]
        choices[name]=plans[winner]
    require(set(choices)==set(METHODS),'missing selector')
    picks={name:index(choices[name]) for name in METHODS}
    locked=encode(picks)
    for i in picks.values():
        value(plans[i],3)
    require(locked==encode(picks),'changed choice')
    samples=sum(len(rows)*n for rows,n in zip(tables,STAGES))+obs['samples']
    maximum=obs['samples']+COST*len(ARMS)+extra*STAGES[0]+len(METHODS)*STAGES[-1]
    require(samples<=maximum,'unplanned simulations')
    return dict(team=k,gold=g,version=VERSION,weights=model.info['weights'],pilot=a.pilot,
                source=digest(file_at(a.guided,k,g)),seed=seed,observation=obs,timing=timing,
                bank=hashlib.sha256(encode(offers)).hexdigest(),picks=picks,screens=screens,plans=plans,
                short=tables[0],mid=tables[1],long=tables[2],tests=tables[3],samples=samples,
                nominal=maximum,extra=extra,at=int(time.time()))


def lane(args,jobs):
    bench=Bench(args.binary)
    catalog=read_catalog()
    advisor=Ranker(args)
    model=model_for(args,advisor)
    networks={}
    try:
        for k,g in jobs:
            if (args.out/'pause').exists():
                break
            pool=Pool(BY_KEY[k],catalog)
            if k not in networks:
                networks[k]=Network(pool,args.policies)
            status=work_at(args.out,k,g)
            stamp(status,k,g,'joint-test',0,1,0,1,0)
            result=run(args,pool,g,bench,advisor,networks[k],model)
            store(file_at(args.out,k,g),result)
            stamp(status,k,g,'done',1,1,1,1,result['samples'])
            print(result['at'],k,g,result['samples'],len(result['tests']),flush=True)
    finally:
        bench.close()


def options(p):
    arguments(p)
    p.add_argument('--pilot',action='store_true')
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--tempo',type=Path,required=True)
    p.add_argument('--teams',required=True)
    p.add_argument('--gold',type=int)
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)


def chosen(a):
    catalog=read_catalog()
    jobs=[(k,g) for k,g in targets(a) if holdout(Pool(BY_KEY[k],catalog),g)!=a.pilot]
    require(jobs and (not a.pilot or a.gold is not None and len(jobs)==1),'expected the selected split')
    return jobs


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    options(parser)
    args=parser.parse_args()
    jobs=chosen(args)
    settings(args,cfg(args))
    run_lanes(args,jobs,lane)
