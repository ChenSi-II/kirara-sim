"""Verify effects of a crit-rate exchange on the other three members.

Only the old 12-gold party is read. The first-stage axis test motivates the
choice of example, not any fit, scoring stage or candidate selection. The
simulation and passive observations must match for every individual seed.
"""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
from statistics import fmean
import subprocess
import time
import zipfile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import store
from .engine import Bench,SEED_SPACE,stable_seed
from .export import zip_write
from .perception import token
from .perception_pool import source
from .roster import BY_KEY
from .rules import DURATION,Plan,freeze,render,validate
from .run import atomic,encode,load_latest,public

TEAM='oracle'
GOLD=12
VERSION='supply-case-1'
N=1024
BLOCK=64
SLOT=2


def controls(pool,ref):
    b=ref.members[SLOT]
    require(pool.team.names[SLOT]=='yelan' and b.weapon=='favoniuswarbow' and b.refine==5 and
            dict(b.rolls)=={'cr':23,'cd':4,'er':2,'hp%':9},'expected the fixed third-round loadout')
    def change(**adjust):
        rolls=Counter(dict(b.rolls))
        rolls.update(adjust)
        return ref.change(SLOT,rolls=freeze(rolls))
    # Hold EM and total rolls constant when comparing the donors. For the
    # 38-roll CR curve the displaced rolls go to EM, not an extra allowance.
    options={'base':ref,'add':change(em=2),'swap':change(cr=-2,em=2),
             'cd':change(cd=-2,em=2),'hp':change(**{'hp%':-2,'em':2}),
             'one':change(cr=-1,em=1),'three':change(cr=-3,em=3),'four':change(cr=-4,em=4),
             'recharge':change(cr=-2,er=2),
             'rescue':change(**{'hp%':-2,'cr':-2,'em':2,'er':2})}
    require(len(options)==len(set(options.values())),'duplicate control')
    for name,p in options.items():
        validate(p,pool.team,pool.catalog,GOLD)
        require(sum(dict(p.members[SLOT].rolls).values())==(40 if name=='add' else 38) and
                p.change(SLOT,rolls=b.rolls)==ref,'unintended change')
    return options


def match(sensor,cfg,n,seed,goal):
    request=dict(config=cfg,n=n,seed=seed,goal=goal,detail=True,profile=True,timing=True,supply=True)
    env=dict(os.environ,GOMAXPROCS='1',GOMEMLIMIT='240MiB')
    doc=json.loads(subprocess.check_output([str(sensor.resolve())],env=env,input=encode(request)+b'\n'))
    require('error' not in doc and len(doc['supply'])==len(doc['windows'])==n,
            doc.get('error','missing energy observer'))
    return doc


def unpack(supply,windows,value):
    packets=supply['packets'] or []
    members=supply['members']
    lead,ally=members[0],members[SLOT]
    require(all(p['count']==3 and p['source']=='favonius-yelan' and 0<=p['frame']<=7200 for p in packets)
            and all(0<=m['favUsed']<=m['favRaw']+1e-6 for m in members) and
            abs(sum(m['damage'] for m in members)/DURATION-value)<1e-5,'supply accounting error')
    return dict(packets=[v['frame'] for v in packets],
                raw=round(ally['favRaw'],6),used=round(ally['favUsed'],6),
                gifts=[round(v['favUsed'],6) for v in members],
                skill=[round(v,6) for v in (ally['skills'] or [])],bursts=ally['bursts'] or [],
                hydro=ally['hydro'],water=sum(v['hydro'] for v in members),
                driver=round(lead['damage']/DURATION,6),ally=round(ally['damage']/DURATION,6),
                hits=sum(v['hits'] for v in windows),vapes=sum(v['vapes'] for v in windows))


def trial(a,bench,pool,p,seed):
    cfg=render(p,pool.team,DURATION,N)
    original=bench.run(cfg,N,seed,pool.team.goal,True)
    values=original['values']
    rows=[]
    rate=weight=0.
    for lo in range(0,N,BLOCK):
        m=min(BLOCK,N-lo)
        observed=match(a.sensor,render(p,pool.team,DURATION,m),m,seed+lo,pool.team.goal)
        require(observed['values']==values[lo:lo+m] and observed['trace']['particleCount']==m*19,
                'new observation affected a trial')
        for h in observed['profile']['members'][SLOT]['groups']:
            if h['kind']=='skill':
                rate+=h['rawRate']
                weight+=h['critWeight']
        batch=[unpack(*row) for row in zip(observed['supply'],observed['windows'],observed['values'])]
        require(sum(v['hydro'] for v in batch)==observed['profile']['members'][SLOT]['applied'].get('hydro',0),
                'application count disagreement')
        rows.extend(batch)
    m=original['members'][SLOT]
    require(sum(len(v['bursts']) for v in rows)==m['bursts'] and sum(len(v['skill']) for v in rows)==m['skills']
            and len(rows)==N and sum(v['hits'] for v in rows)==original['hits']
            and sum(v['vapes'] for v in rows)==original['success'] and weight>0,'missing observations')
    return dict(at=int(time.time()),plan=p,config=cfg,seed=seed,values=values,rate=rate/weight,rows=rows)

def summarize(rows):
    require(rows,'empty subset')
    avg=lambda f:round(fmean(f(v) for v in rows),6)
    return dict(n=len(rows),packets=avg(lambda v:len(v['packets'])),raw=avg(lambda v:v['raw']),
                used=avg(lambda v:v['used']),q=avg(lambda v:len(v['bursts'])),
                e=avg(lambda v:len(v['skill'])),hydro=avg(lambda v:v['hydro']),
                water=avg(lambda v:v['water']),driver=avg(lambda v:v['driver']),ally=avg(lambda v:v['ally']),
                hits=avg(lambda v:v['hits']),vapes=avg(lambda v:v['vapes']),
                full=sum(len(v['bursts'])>=6 for v in rows),
                gifts=[avg(lambda v:v['gifts'][j]) for j in range(4)])


def table(records):
    points={}
    parent=records['base']
    for name,r in records.items():
        p=Plan.decode(r['plan'])
        summary=summarize(r['rows'])
        alternatives={k:contrast(v['values'],r['values']) for k,v in records.items()}
        points[name]=dict(**summary,rolls=dict(p.members[SLOT].rolls),rate=r['rate'],
                          mean=round(fmean(r['values']),3),against=alternatives)
    # Descriptive breakdown conditioned on outcomes, never a causal estimate.
    subsets={}
    swap=records['swap']
    for key,fn in [('lost',lambda v:len(v['bursts'])),('packets',lambda v:len(v['packets']))]:
        groups={}
        for i,(b,x) in enumerate(zip(parent['rows'],swap['rows'])):
            sign='less' if fn(b)>fn(x) else 'more' if fn(b)<fn(x) else 'same'
            groups.setdefault(sign,[]).append(i)
        subsets[key]={}
        for tag,idx in groups.items():
            before=summarize([parent['rows'][j] for j in idx])
            after=summarize([swap['rows'][j] for j in idx])
            contribution=sum(swap['values'][j]-parent['values'][j] for j in idx)/N
            subsets[key][tag]=dict(before=before,after=after,contribution=round(contribution,5))
        require(abs(sum(t['contribution'] for t in subsets[key].values())-
                    points['swap']['against']['base']['delta'])<.001,'attribution mismatch')
    return points,subsets


def main(a):
    ref=load_latest(a.root/'manifest.json')
    pool=Pool(BY_KEY[TEAM],read_catalog())
    base,script,old=source(argparse.Namespace(root=a.root,n=512),pool,GOLD)
    seed=stable_seed(SEED_SPACE,VERSION,TEAM,GOLD,'verify')
    require(ref['engine']==digest(a.binary) and ref['seedSpace']==SEED_SPACE and old!=seed,'wrong engine')
    header=dict(team=TEAM,gold=GOLD,phase=2,version=VERSION,engine=ref['engine'],seedSpace=SEED_SPACE,
                sensor=digest(a.sensor),seed=seed,n=N,locked=token(script),code=digest(Path(__file__)))
    a.out.mkdir(mode=0o700,exist_ok=True)
    setup=a.out/'settings.json'
    if not setup.exists():
        atomic(setup,encode(header))
    require(load_latest(setup)==header,'experiment settings changed')
    records={}
    bench=Bench(a.binary)
    try:
        for name,p in controls(pool,base).items():
            if (a.out/'pause').exists():
                return
            path=a.out/(name+'.gz')
            if not path.exists():
                store(path,trial(a,bench,pool,p,seed))
            r=inflate(path)
            require(Plan.decode(r['plan'])==p and r['config']==render(p,pool.team,DURATION,N) and
                    r['seed']==seed and len(r['values'])==len(r['rows'])==N,'changed supply result')
            raw=bench.run(render(p,pool.team,DURATION,8),8,seed,pool.team.goal,True)
            require(raw['values']==r['values'][:8],'replay mismatch')
            records[name]=r
            d=summarize(r['rows'])
            print(r['at'],name,round(fmean(r['values'])),round(r['rate'],6),
                  [d[x] for x in ('packets','used','q','hydro','vapes','driver')],flush=True)
    finally:
        bench.close()
    points,subsets=table(records)
    report=dict(**header,points=points,subsets=subsets,samples=len(points)*N,at=max(v['at'] for v in records.values()))
    target=a.out/'supply.js'
    if target.exists():
        require(target.read_bytes()==encode([report]),'changed study')
    else:
        public(target,report)
    with zipfile.ZipFile(a.bundle,'x') as z:
        zip_write(z,'supply.json',encode(report))
        for k in records:
            zip_write(z,'trials/'+k+'.gz',(a.out/(k+'.gz')).read_bytes())
        zip_write(z,'replay.jsonl',b'\n'.join(encode(dict(key=k,n=N,seed=seed,values=v['values'],
                 config=v['config'],goal=pool.team.goal,detail=True)) for k,v in records.items())+b'\n')
    print('verified',report['samples'],digest(target),digest(a.bundle),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('binary','sensor','root','out','bundle'):
        parser.add_argument('--'+key,type=Path,required=True)
    main(parser.parse_args())
