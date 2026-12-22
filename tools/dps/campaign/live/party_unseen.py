"""Evaluate scouting policies on lineups outside both existing training sets.

The first 128 are a uniform random audit of all remaining lineups. The
second cohort is the union of four shortlists over all 2,969 untrained
lineups, so we can compute the best found by each fixed number of referrals.
The common downstream solver only receives party identifiers.
"""
import argparse
import json
import math
from pathlib import Path
from random import Random
from statistics import fmean,pstdev
from hashlib import sha256
import time

from ..model import require
from .engine import stable_seed
from .party_benchmark import cases
from .party_deep import read,route
from .party_gear import setup
from .party_kits import eligible,kits
from .party_ladder import SIZES,STAGES,VERSION,execute,rank,counts
from .party_net import encode as features,forward,target,fit
from .party_pilot import init,LOCAL,write
from .run import public,encode

SERIES='unseen-nicole-r1'
FILE='kirara-scout-unseen-1.js'
AUDIT=128
CUT=16
KEYS=('prior','net','pilot','adapted')
TOTAL=2969
LAST=4


def prepare(origin,roster):
    """Reduce archived scout inputs to three one-run DPS values and frozen weights."""
    train=read(origin/'frozen.json')
    scoutset=set(train['train'])
    raw=read(origin/'pilot.json')
    for p in sorted((origin/'audit').glob('*.json')):
        raw.extend(read(p))
    fixed=set(roster)
    require(len(fixed)==SIZES[0] and len(scoutset)==2176,'wrong registry')
    block=scoutset|set(cases())|fixed
    allowed={r['key']:r['means'] for r in raw if 'nicole' in r['key'].split('+') and
             (r['key'] not in block or r['key'] in fixed)}
    universe=sorted(set(allowed)-fixed)
    sample=Random(stable_seed(SERIES,'sample')).sample(universe,AUDIT)
    require(len(universe)==TOTAL and not block.intersection(universe),'holdout leakage')
    return dict(series=SERIES,frozen=train,three=allowed,roster=sorted(fixed),test=sample)


def validate(doc,data):
    u=sorted(set(doc['three'])-set(doc['roster']))
    require(doc['series']==SERIES and len(doc['roster'])==SIZES[0] and len(u)==TOTAL and
            doc['test']==Random(stable_seed(SERIES,'sample')).sample(u,AUDIT),'invalid sample')
    frozen=doc['frozen']
    require(not set(u).intersection(set(frozen['train'])|set(cases())),'training leakage')
    require(frozen['atoms']=={k:i for i,k in enumerate(eligible(data,'yanfei'))},'feature set changed')
    require(all(k.split('+')==sorted(k.split('+')) and 'nicole' in k.split('+') and
                len(set(k.split('+')))==3 and len(v)==3 and min(v)>0 for k,v in doc['three'].items()),
            'malformed party')
    return u


def inputs(doc,data):
    """The adapter shares the existing tag encoder and three cheap probes.

    Learn a residual over 65% of the best probe + 35% of the median on 96 teams.
    Normalize only on those lineups. Never condition on the audit outcomes.
    """
    def scale(x):
        return max(-3.,min(3.,x))
    frozen=doc['frozen']
    n=30+len(frozen['atoms'])
    items={}
    for k,values in doc['three'].items():
        t=route(data,k)
        f=features(t,frozen['atoms'])
        z=fmean(forward(f,*m)[0] for m in frozen['models'])
        net=round(frozen['mu']+frozen['sd']*z,3)
        pilot=target({'means':values})
        scaled=[scale((v-frozen['mu'])/frozen['sd']) for v in (*values,pilot,net)]
        inp=f+[(n+i,v) for i,v in enumerate(scaled) if v]
        items[k]=dict(prior=t['prior'],net=net,pilot=pilot,features=inp)
    return items,n+5


def training(roster,doc):
    # Only use the selection scores of the first stage, available before the
    # extra 512 trials. No result.json or held-out verification is an input.
    folder=roster/str(STAGES[0])
    require(sorted(read(folder/'ids.json'))==doc['roster'],'wrong training lineups')
    scores={}
    for k in doc['roster']:
        locks=read(folder/(k+'-lock.json'))
        require(len(locks)==1 and locks[0]['visited']==1536 and
                locks[0]['picks'][0]==locks[0]['ranking'][0][0],'incomplete training stage')
        scores[k]=locks[0]['ranking'][0][1]
    return scores


def policy(doc,data,scores):
    u=validate(doc,data)
    rows,size=inputs(doc,data)
    require(sorted(scores)==doc['roster'],'invalid targets')
    residuals={k:math.log(scores[k]/rows[k]['pilot']) for k in scores}
    center=fmean(residuals.values())
    sd=pstdev(residuals.values())
    require(sd>0,'flat data')
    train=[(rows[k]['features'],(residuals[k]-center)/sd) for k in doc['roster']]
    models=[fit(train,size,stable_seed(SERIES,'fit',i)) for i in range(5)]
    for k in u:
        avg=fmean(forward(rows[k]['features'],*m)[0] for m in models)
        rows[k]['adapted']=round(rows[k]['pilot']*math.exp(center+sd*avg),4)
    def ordered(values,method):
        return sorted(values,key=lambda k:(-rows[k][method],k))[:CUT]
    # Freeze all predicted shortlists before the first independent trial.
    full={m:ordered(u,m) for m in KEYS}
    audit={m:ordered(doc['test'],m) for m in KEYS}
    return dict(series=SERIES,full=full,audit=audit,train=scores,models=models,mu=center,sd=sd,
                digest=sha256(encode(doc)).hexdigest())


def phases(doc,frozen):
    require(frozen['series']==SERIES and frozen['digest']==sha256(encode(doc)).hexdigest(),
            'stale ranking')
    referred=sorted(set().union(*frozen['full'].values()))
    first=list(dict.fromkeys([*doc['test'],*referred]))
    require(all(len(ids)==CUT and len(set(ids))==CUT and set(ids)<=set(first)
                for group in ('audit','full') for ids in frozen[group].values()),'bad referrals')
    return first,referred


def final_keys(frozen,mid):
    """Promote the highest selection score from each filter, then fill by rank."""
    picked=[]
    for m in KEYS:
        picked.append(next(k for k in mid if k in frozen['full'][m]))
    return list(dict.fromkeys([*picked,*mid]))[:LAST]


def main(source,roster,root,folder):
    doc=read(source)
    data=kits()
    c=setup(data)
    validate(doc,data)
    root.mkdir(exist_ok=True)
    file=root/'frozen.json'
    scores=training(roster,doc)
    if file.exists():
        frozen=read(file)
        require(frozen['train']==scores,'training inputs changed')
    else:
        frozen=policy(doc,data,scores)
        write(file,frozen)
    first,referred=phases(doc,frozen)
    groups=[first,referred]
    sizes=[len(first),len(referred),LAST]
    target=folder/FILE if folder else None
    if target and target.exists():
        require(read(target)[0]['series']==SERIES,'unrelated publication')
    print('frozen',sizes,sum(counts(j)*n for j,n in enumerate(sizes)),flush=True)
    init(c,Path('../dpsbench120'))
    finished=0
    snapshots=[]
    def update(k,g):
        if not target:
            return
        public(target,dict(series=SERIES,at=int(time.time()),sizes=sizes,stage=j,done=finished,
                           gen=g,team=k,steps=snapshots))
        target.chmod(0o644)
    try:
        for j,gen in enumerate(STAGES):
            if j==2:
                groups.append(final_keys(frozen,rank(referred,root/str(STAGES[1]))))
            keys=groups[j]
            directory=root/str(gen)
            directory.mkdir(exist_ok=True)
            if (directory/'ids.json').exists():
                require(read(directory/'ids.json')==keys,'changed decision')
            else:
                write(directory/'ids.json',keys)
            snapshots.append([])
            for k in keys:
                dest=directory/(k+'.json')
                if not dest.exists():
                    update(k,STAGES[j-1] if j else 0)
                    job=execute(k,root,j,update)
                else:
                    job=read(dest)
                require((job['version'],job['gen'],job['key'])==(VERSION,gen,k),'job mismatch')
                snapshots[j].append(dict(key=k,dps=job['rows'][0]['dps']))
                finished+=1
                update('',gen)
            print('stage',gen,finished,flush=True)
        require(finished==sum(sizes),'missing result')
        print('done',finished,flush=True)
    finally:
        LOCAL.bench.close()


if __name__=='__main__':
    a=argparse.ArgumentParser()
    for key in ('source','roster','root'):
        a.add_argument(key,type=Path)
    a.add_argument('--public',type=Path)
    args=a.parse_args()
    main(args.source,args.roster,args.root,args.public)
