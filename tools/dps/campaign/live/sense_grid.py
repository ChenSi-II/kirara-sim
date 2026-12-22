"""A fully crossed, fixed-budget teaching example outside the search loop.

A lock from a development split supplies a proposed build, never its score.
Bits select weapon, set, CR/CD distribution, ATK/EM distribution and ER.
Every cell is an independently validated four-person script, with the
same 2048 scenarios. No winning cell is forwarded to the live search.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean
import time

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast,half,metrics
from .discover import digest,inflate
from .duet_search import file_at,store
from .engine import Bench,SEED_SPACE,stable_seed
from .perception import token
from .roster import BY_KEY
from .rules import DURATION,Plan,freeze,render,validate
from .run import load_latest,public

VERSION='party-cross-1'
N=2048
BUDGET=12
REF=15
SEED=stable_seed(SEED_SPACE,VERSION,'oracle',BUDGET)


def variants(pool,original,example):
    a,b=original.members[0],example.members[0]
    require(original.members[1:]==example.members[1:] and original.rotation==example.rotation and
            a.weapon=='thewidsith' and b.weapon=='clashofkings' and a.refine==b.refine==5,
            'different example')
    result=[]
    for j in range(32):
        w,aset,crit,balance=[b if j&(1<<i) else a for i in range(4)]
        rolls=dict(a.rolls)
        for attr in ('cr','cd'):
            rolls[attr]=dict(crit.rolls)[attr]
        for attr in ('atk%','em'):
            rolls[attr]=dict(balance.rolls)[attr]
        if j&16:
            rolls['atk%']-=1
            rolls['er']+=1
        p=original.change(0,weapon=w.weapon,artifact=aset.artifact,mains=crit.mains,rolls=freeze(rolls))
        validate(p,pool.team,pool.catalog,BUDGET)
        result.append(p)
    require(len(set(result))==32 and result[0]==original and result[REF]==example,'grid mismatch')
    return result


def trial_list(args):
    pool=Pool(BY_KEY['oracle'],read_catalog())
    parent=read_checkpoint(args.root,'oracle',BUDGET,2)
    trial=inflate(file_at(args.dev,'oracle',BUDGET))
    proposal=Plan.decode(trial['plan'])
    s=trial['choices']['sense']
    example=Plan.decode([trial['records'][s]['plan'],proposal.rotation])
    cfg=load_latest(args.dev/'settings.json')
    require(cfg['inner'] and cfg['engine']==digest(args.binary) and cfg['seedSpace']==SEED_SPACE and
            proposal==Plan.decode(parent['plan']) and abs(trial['seeds']['verify']-SEED)>N,
            'development build changed')
    return pool,variants(pool,proposal,example),cfg


def measure(args,pool,jobs):
    bench=Bench(args.binary)
    try:
        for j,p in jobs:
            path=args.out/f'{j:02d}.gz'
            if path.is_file():
                continue
            script=render(p,pool.team,DURATION,N)
            r=bench.run(script,N,SEED,pool.team.goal,True)
            m=r['members'][0]
            require(r['trace']['particleCount']==N*19 and m['critable']>0,'wrong scenario')
            store(path,dict(version=VERSION,index=j,n=N,seed=SEED,plan=p,script=token(script),
                            values=r['values'],measures=metrics(r),at=int(time.time()),
                            overflow=m['overflow']/m['critable'],rate=m['rate']/m['critable']))
            print(int(time.time()),j,round(r['mean']),round(m['overflow']/m['critable'],5),flush=True)
    finally:
        bench.close()


def run(args):
    pool,plans,cfg=trial_list(args)
    args.out.mkdir(parents=True,exist_ok=True)
    jobs=list(enumerate(plans))
    with ThreadPoolExecutor(max_workers=args.workers) as w:
        for f in [w.submit(measure,args,pool,jobs[n::args.workers]) for n in range(args.workers)]:
            f.result()
    data=[]
    for j,p in jobs:
        result=inflate(args.out/f'{j:02d}.gz')
        require((result['version'],result['index'],result['seed'],result['n'],len(result['values']),
                 result['script'],Plan.decode(result['plan']))==
                (VERSION,j,SEED,N,N,token(render(p,pool.team,DURATION,N)),p),'invalid grid')
        data.append(result)
    rows=[]
    for j,x in enumerate(data):
        m=x['measures']
        stats=contrast(data[0]['values'],x['values'])
        edges=[contrast(data[j^(1<<i)]['values'],x['values']) for i in range(5)]
        row=dict(index=j,member=plans[j].members[0],**stats,edges=[[u['delta'],u['half']] for u in edges],
                 double=m['doubleHit'],e=m['e'],q=m['q'],vape=m['success'],total=m['eligible'],
                 driver=m['personal'],over=round(x['overflow'],7),rate=round(x['rate'],7))
        rows.append(row)
    order=sorted(range(32),key=lambda j:-rows[j]['mean'])
    report=dict(version=VERSION,team='oracle',gold=BUDGET,phase=2,seedSpace=SEED_SPACE,seed=SEED,n=N,
                engine=cfg['engine'],rows=rows,source=token(render(plans[0],pool.team,DURATION,512)),
                at=max(x['at'] for x in data),samples=N*len(rows),example=REF)
    public(args.out/'report.js',report)
    print('done',digest(args.out/'report.js'),'highest in this sample',order[:4],flush=True)
    for j in dict.fromkeys([0,1,2,4,8,REF,16,31,*order[:2]]):
        r=rows[j]
        print(j,r['mean'],r['delta'],r['half'],r['double'],r['over'],r['edges'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('root','dev','out','binary'):
        p.add_argument('--'+field,type=Path,required=True)
    p.add_argument('--workers',type=int,default=3,choices=(1,2,3))
    run(p.parse_args())
