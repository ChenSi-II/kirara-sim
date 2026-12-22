"""Prespecified fixed-rotation ablation on unused budgets.

Three arms share a bank. A fourth evolves new candidates at the same
screening cost. Its continuation receives a credit for all training and
parent probes amortized over the intended 225-point deployment. A final
independent seed tests all locked choices. No test result is eligible for
promotion into the campaign or a subsequent training run.
"""
import argparse
import math
from pathlib import Path
from random import Random
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import metrics
from .discover import digest
from .duet_search import file_at,run_lanes,settings,stamp,store,targets,work_at
from .duet_tune import build_child
from .engine import Bench,SEED_SPACE,stable_seed
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate,allocation
from .run import encode
from .sense_corpus import bank,anchor
from .sense_net import Ranker,arguments

VERSION='party-cost-1'
BASE='parent'
ARMS=('random','sheet','sense','evolution','extended')
MODELS=('sheet','sense')
RAW=('sheetFirst','senseFirst')
BANK=4096
WIDTH=128
SHORT=4
NEXT=12
MID=16
LAST=3
LONG=64
VERIFY=512
COST=WIDTH*SHORT+NEXT*MID+LAST*LONG
STAGES=(SHORT,MID,LONG,VERIFY)


def seeds(team,g):
    return {k:stable_seed(SEED_SPACE,VERSION,team,g,k)
            for k in ('random','breed','short','mid','long','verify')}


def eligible(pool,g,inner):
    return (g-pool.low)%5==(4 if inner else 0)


def overhead(model,obs):
    # Approximate *additional* server work for a single 225-point rollout.
    # A fresh parent profile uses the same seed for a mandatory parity check.
    # Only the unique simulations count in the public sample ledger.
    catalog=read_catalog()
    npoints=sum(p.high-p.low+1 for k in model.info['teams'] for p in [Pool(BY_KEY[k],catalog)])
    training=model.info['samples']/npoints
    profile=obs['samples']+obs['n']
    return dict(profile=profile,training=round(training,3),
                extra=math.ceil((profile+training)/SHORT))


def ordered(pool,proposals,raw,limit=WIDTH):
    import numpy as np
    require(len(proposals)==raw.shape[1] and len(set(proposals))==len(proposals),'bad proposals')
    mu=raw.mean(0)
    order=np.argsort(-mu,kind='stable')
    top=[proposals[int(i)] for i in order if i!=0]
    chosen=dict.fromkeys([proposals[0],*top[:limit*3//4]])
    # Preserve the strongest candidate among distinct investment paths.
    types=set()
    for p in top:
        group=(p.members[0].weapon,allocation(p,pool.team.names,pool.catalog))
        if group not in types:
            types.add(group)
            chosen[p]=None
            if len(chosen)>=limit:
                break
    for p in top:
        if len(chosen)>=limit:
            break
        chosen[p]=None
    require(len(chosen)==limit,'missing shortlist')
    return list(chosen),top[0]


def breed(pool,g,initial,fresh,seed,limit):
    """Eight generations at 128. Continue for the full-cost comparison.

    The population always comes from actual short trials. Random restarts
    draw from the same unlabelled bank as the other methods.
    """
    rng=Random(seed)
    rest=list(initial[1:])
    rng.shuffle(rest)
    p=initial[0]
    seen={p:fresh(p)}
    while len(seen)<limit:
        leaders=sorted(seen,key=seen.get,reverse=True)
        elite=leaders[:max(4,min(24,len(leaders)//3))]
        available=min(16-len(seen)%16,limit-len(seen))
        for trial in range(10000):
            if not available:
                break
            if len(leaders)<16 or (trial%5==1 and rest):
                if not rest:
                    raise ValueError('empty restart bank')
                q=rest.pop()
            else:
                a=leaders[0] if trial%4==0 else rng.choice(elite)
                other=rng.choice(elite) if trial%3 else rng.choice(initial)
                q=build_child(pool,g,a,other,rng)._replace(rotation=p.rotation)
            if q in seen:
                continue
            seen[q]=fresh(q)
            available-=1
        require(not available,'evolution stalled')
    return list(seen)


def finalists(values,rows,n,ref):
    """Keep the starting proposal through the two short, noisy filters."""
    return [ref,*sorted((p for p in rows if p!=ref),key=lambda p:-values[p])[:n-1]]


class Case:
    def __init__(self,args,pool,g,model,bench):
        self.args,self.pool,self.g,self.model,self.bench=args,pool,g,model,bench
        self.k=k=pool.team.key
        require(eligible(pool,g,args.inner) and [k,g] not in model.info['training'],'held out budgets only')
        self.seed=seeds(k,g)
        self.ctx=model.context(pool,g)
        self.p,obs=anchor(args.profiles,pool,g)
        self.credit=overhead(model,obs)
        self.path=work_at(args.out,k,g)
        self.seen=[{} for _ in STAGES]
        self.codes={}
        self.calls=0
        self.charged=0
        self.total=len(ARMS)*COST+self.credit['extra']*SHORT+(1+len(ARMS)+len(RAW))*VERIFY
        self.choices={BASE:self.p}
        self.screens={}
        self.finals={}
        self.last=-999

    def pulse(self,force=False):
        if force or self.charged-self.last>=64:
            stamp(self.path,self.k,self.g,'ablate',self.charged,self.total,0,0,self.calls)
            self.last=self.charged

    def value(self,p,stage):
        n=STAGES[stage]
        name=('short','mid','long','verify')[stage]
        self.charged+=n
        cache=self.seen[stage]
        if p not in cache:
            require(p.rotation==self.p.rotation,'rotation changed in build comparison')
            validate(p,self.pool.team,self.pool.catalog,self.g)
            text=render(p,self.pool.team,DURATION,n)
            body=text.split('\n',1)[1]
            require(self.codes.setdefault(body,p)==p,'different build rendered the same script')
            s=self.bench.run(text,n,self.seed[name],self.pool.team.goal,stage==3)
            if stage==3:
                require(s['trace']['particleCount']==19*VERIFY and s['eligible']>0 and
                        len(s['values'])==VERIFY,'incomplete verification')
            cache[p]=s if stage==3 else s['mean']
            self.calls+=n
        self.pulse()
        return cache[p]

    def screen(self,name,rows):
        require(len(rows)==len(set(rows))==WIDTH+int(name=='extended')*self.credit['extra'] and
                rows[0]==self.p,'unequal screening budget')
        a=finalists(self.seen[0],rows,NEXT,self.p)
        for p in a:
            self.value(p,1)
        b=finalists(self.seen[1],a,LAST,self.p)
        for p in b:
            self.value(p,2)
        self.screens[name]=(rows,a,b)
        self.choices[name]=max(b,key=self.seen[2].get)

    def run(self):
        tick=time.monotonic()
        self.pulse(True)
        proposals=bank(self.args.root,self.pool,self.g,self.p,BANK,VERSION+'-test')
        rng=Random(self.seed['random'])
        predictions=self.model.predict(self.ctx,proposals)
        for name in ARMS[:3]:
            if name=='random':
                rows=[self.p,*rng.sample(proposals[1:],WIDTH-1)]
            else:
                rows,first=ordered(self.pool,proposals,predictions[name])
                self.choices[name+'First']=first
            for p in rows:
                self.value(p,0)
            self.screen(name,rows)
        evolved=breed(self.pool,self.g,proposals,lambda p:self.value(p,0),self.seed['breed'],
                      WIDTH+self.credit['extra'])
        self.screen('evolution',evolved[:WIDTH])
        self.screen('extended',evolved)
        # The prefix was evaluated once. Give both arms their nominal cost.
        self.charged+=WIDTH*SHORT
        require(set(self.choices)=={BASE,*ARMS,*RAW},'missing candidate')
        locked=encode(self.choices)
        observations={a:self.value(b,3) for a,b in self.choices.items()}
        require(locked==encode(self.choices) and self.total==self.charged,'validation crossed selection')
        index={p:i for i,p in enumerate(self.seen[0])}
        records=[dict(plan=p.members,short=s,mid=self.seen[1].get(p),long=self.seen[2].get(p))
                 for p,s in self.seen[0].items()]
        tests={str(index[p]):dict(values=r['values'],counts=metrics(r))
               for p,r in self.seen[3].items()}
        screens={k:[[index[p] for p in stage] for stage in arm] for k,arm in self.screens.items()}
        choices={a:index[b] for a,b in self.choices.items()}
        samples=sum(n*len(r) for n,r in zip(STAGES,self.seen))
        require(self.calls==samples and self.charged>=samples,'incorrect cost')
        result=dict(version=VERSION,team=self.k,gold=self.g,seeds=self.seed,plan=self.p,choices=choices,
                    records=records,tests=tests,screens=screens,credit=self.credit,nominal=self.charged,
                    samples=samples,weights=self.model.info['weights'],at=int(time.time()),
                    seconds=round(time.monotonic()-tick,3))
        store(file_at(self.args.out,self.k,self.g),result)
        stamp(self.path,self.k,self.g,'done',self.total,self.total,0,0,samples)
        print(result['at'],self.k,self.g,samples,result['seconds'],choices,flush=True)


def lane(args,jobs):
    model=Ranker(args,inner=args.inner)
    catalog=read_catalog()
    bench=Bench(args.binary)
    try:
        for k,g in jobs:
            if (args.out/'pause').exists():
                break
            Case(args,Pool(BY_KEY[k],catalog),g,model,bench).run()
    finally:
        bench.close()


def input_meta(args):
    model=Ranker(args,inner=args.inner)
    require(digest(args.binary)==model.info['engine'],'wrong validation engine')
    return dict(version=VERSION,seedSpace=SEED_SPACE,model=model.info['weights'],engine=model.info['engine'],
                code=digest(Path(__file__)),cost=COST,stages=list(STAGES),bank=BANK,width=WIDTH,
                next=NEXT,last=LAST,inner=args.inner)


def command(parser):
    arguments(parser)
    parser.add_argument('--inner',action='store_true')
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--gold',type=int)
    parser.add_argument('--workers',type=int,default=1,choices=(1,2,3))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    command(parser)
    args=parser.parse_args()
    cat=read_catalog()
    jobs=[(k,g) for k,g in targets(args) if eligible(Pool(BY_KEY[k],cat),g,args.inner)]
    require(jobs,'no validation targets')
    settings(args,input_meta(args))
    run_lanes(args,jobs,lane)
