"""Attribute action timing differences using a fresh crossed 2×2 study.

The action collector records timestamps of executed inputs. An interval
ends when the next input is executed. It also covers explicit delays and
does not imply the last animation could be cancelled any earlier.
"""
import argparse
from collections import Counter,defaultdict
import hashlib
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
from .controls import contrast,metrics
from .discover import digest,inflate
from .duet_search import file_at,store
from .engine import Bench,SEED_SPACE,stable_seed
from .export import zip_write
from .network import NICOLE
from .perception import check_profile
from .roster import BY_KEY
from .rotations import label
from .rules import DURATION,Plan,render,validate
from .run import encode,load_latest,public
from .sense_joint import published_plan

VERSION='played-clock-1'
F=DURATION*60
N=1024
BLOCK=64
PAIRS=(('ab','aa'),('bb','ba'),('ba','aa'),('bb','ab'),('bb','aa'))


def trace(sensor,script,n,seed,goal):
    q=dict(config=script,n=n,seed=seed,goal=goal,profile=True,timing=True,schedule=True,detail=True)
    env=dict(os.environ,GOMAXPROCS='1',GOMEMLIMIT='240MiB')
    x=json.loads(subprocess.check_output([str(Path(sensor).resolve())],env=env,input=encode(q)+b'\n'))
    require('error' not in x and len(x['schedule'])==len(x['windows'])==n,
            x.get('error','use the schedule-enabled binary'))
    return x


def intervals(rows):
    # The action stats do not log animation locks as failed attempts.
    # Account for frame 0 and for any trailing partial action at the cutoff.
    actions=sorted((x['frame'],i,x['action']) for i,s in enumerate(rows) for x in s['inputs'] or [])
    require(actions and actions[0][0]>=0 and actions[-1][0]<=F,'invalid timestamps')
    if actions[0][0]:
        actions.insert(0,(0,-1,'start'))
    return [(start,i,a,stop-start) for (start,i,a),stop in
            zip(actions,[x[0] for x in actions[1:]]+[F])]


def clocks(data):
    totals=defaultdict(Counter)
    waits=Counter()
    samples=[]
    for row,visits in zip(data['schedule'],data['windows']):
        times=intervals(row)
        require(sum(t[3] for t in times)==F and all(t[3]>=0 for t in times),'bad intervals')
        pieces=[Counter() for _ in visits]
        step=0
        for fr,slot,name,elapsed in times:
            while step+1<len(visits) and visits[step+1]['start']<=fr:
                step+=1
            group='swap' if name=='swap' else name if slot<=0 else 'allies'
            flag=totals[group]
            flag['frames']+=elapsed
            flag['count']+=1
            if slot==0 and name!='swap':
                pieces[step][name]+=1
                pieces[step]['frames']+=elapsed
        for i,s in enumerate(row):
            for e in s['blocked'] or []:
                require(0<=e['start']<=e['end']<=F,'wait outside simulation')
                waits[str(i)+'-'+e['reason']]+=e['end']-e['start']
        for j,(v,piece) in enumerate(zip(visits,pieces)):
            require(piece['charge']==v['charges'] and piece['attack']==v['normals'] and
                    piece['skill']==len(v['skills'] or []) and piece['burst']==len(v['bursts'] or []),
                    'misaligned switch')
            if v['start']<0:
                continue
            d=dict(start=v['start'],frames=piece['frames'],normals=v['normals'],charges=v['charges'],
                   hits=v['hits'],vape=v['vapes'],during=v['during'],skills=len(v['skills'] or []),
                   bursts=len(v['bursts'] or []),charged=v['charged'],damage=v['damage'],
                   energy=v['energy'],dash=piece['dash'],jump=piece['jump'])
            samples.append((j,d))
    actual=Counter()
    for code,value in waits.items():
        actual[code.split('-',1)[1]]+=value
    require(actual==Counter(data['wait']),'different action waits')
    return totals,waits,samples


def simulate(args,bench,pool,g,p,seed,n,observe=None):
    team=pool.team
    validate(p,team,pool.catalog,g)
    text=render(p,team,DURATION,n)
    raw=bench.run(text,n,seed,team.goal,True)
    values=raw['values']
    tally=metrics(raw)
    units=defaultdict(Counter)
    by_visit=defaultdict(Counter)
    waits=Counter()
    kinds=Counter()
    sample=None
    # Bound peak memory even for long axes and detailed per-input output.
    for offset in range(0,n,BLOCK):
        m=min(n-offset,BLOCK)
        t=render(p,team,DURATION,m)
        r=trace(args.sensor,t,m,seed+offset,team.goal)
        require(r['values']==values[offset:offset+m] and r['trace']['particleCount']==19*m,
                'schedule observer changed DPS or drop timing')
        if not offset:
            ref=bench.run(t,m,seed,team.goal,True)
            check_profile({k:v for k,v in r.items() if k not in ('windows','schedule')},ref,team)
            sample=intervals(r['schedule'][0])
        if observe is not None:
            observe(r)
        rows,stats,visits=clocks(r)
        for name,parts in rows.items():
            units[name].update(parts)
        waits.update(stats)
        for j,v in visits:
            by_visit[j].update(v)
            by_visit[j]['appear']+=1
        for group in r['profile']['members'][0]['groups']:
            kinds[group['kind']]+=group['damage']
    require(sum(r['frames'] for r in units.values())==F*n and
            sum(v['hits'] for v in by_visit.values())==raw['hits'] and
            sum(v['vape'] for v in by_visit.values())==raw['success'] and
            math.isclose(sum(kinds.values()),raw['members'][0]['damage'],rel_tol=1e-9),
            'schedule does not reconcile')
    allies=[dict(q=m['bursts'],e=m['skills'],dps=m['damage']/(DURATION*n),
                 overflow=m['overflow']/max(1,m['critable'])) for m in raw['members']]
    return dict(plan=p,seed=seed,config=text,values=values,metrics=tally,breakdown=kinds,actors=allies,
                inputs=units,waits=waits,visits=[v for j,v in sorted(by_visit.items())],
                first=sample,at=int(time.time()))


def compress(r,pool,n):
    p=Plan.decode(r['plan'])
    desc=label(pool.team,p)
    return dict(mean=round(fmean(r['values']),3),members=p.members,field=desc['field'],order=desc['order'],
                rotation=p.rotation,metrics=r['metrics'],inputs=r['inputs'],waits=r['waits'],
                visits=r['visits'],first=r['first'],at=r['at'],breakdown={
                    k:round(v/(DURATION*n),3) for k,v in r['breakdown'].items()})


def main(args):
    k,g=args.team,args.gold
    require(k in NICOLE and args.first!=args.second and args.n>=BLOCK,'bad contrast')
    pool=Pool(BY_KEY[k],read_catalog())
    cfg=load_latest(args.models/'summary.json')
    require(cfg['engine']==digest(args.binary) and not cfg['inner'],'wrong model')
    args.model=cfg['weights']
    seed=stable_seed(SEED_SPACE,VERSION,k,g,args.first,args.second)
    n=args.n
    a,b=[published_plan(args,pool,g,t)[0] for t in (args.first,args.second)]
    arms=dict(aa=a,ab=a._replace(rotation=b.rotation),ba=b._replace(rotation=a.rotation),bb=b)
    settings=dict(version=VERSION,engine=cfg['engine'],sensor=digest(args.sensor),model=args.model,
                  seedSpace=SEED_SPACE,team=k,gold=g,seed=seed,n=n,first=args.first,second=args.second)
    args.out.mkdir(mode=0o700,parents=True,exist_ok=True)
    bench=Bench(args.binary)
    records={}
    try:
        for method,p in arms.items():
            target=args.out/(method+'.gz')
            if not target.is_file():
                earlier=next((x for x in records.values() if Plan.decode(x['plan'])==p),None)
                x=earlier or simulate(args,bench,pool,g,p,seed,n)
                store(target,dict(settings=settings,record=x))
            snapshot=inflate(target)
            r=snapshot['record']
            require(snapshot['settings']==settings and r['seed']==seed and len(r['values'])==n and
                    Plan.decode(r['plan'])==p and r['config']==render(p,pool.team,DURATION,n),'changed record')
            ref=bench.run(render(p,pool.team,DURATION,8),8,seed,pool.team.goal,True)
            require(ref['values']==r['values'][:8],'replay mismatch')
            records[method]=r
            print(method,round(fmean(r['values'])),r['metrics'],r['inputs'],r['waits'],flush=True)
    finally:
        bench.close()
    pairs={one+'-'+two:contrast(records[two]['values'],records[one]['values']) for one,two in PAIRS}
    compact={name:compress(v,pool,n) for name,v in records.items()}
    weapons={m.weapon:pool.catalog['weapons'][m.weapon]['name'] for p in arms.values() for m in p.members}
    sets={m.artifact:pool.catalog['sets'][m.artifact] for p in arms.values() for m in p.members}
    doc=dict(**settings,arms=compact,pairs=pairs,gear=weapons,sets=sets,
             samples=len(set(arms.values()))*n,at=max(r['at'] for r in records.values()))
    target=args.out/'clock.js'
    if target.exists():
        require(encode([doc])==target.read_bytes(),'changed study')
    else:
        public(target,doc)
    if args.bundle:
        with zipfile.ZipFile(args.bundle,'x') as z:
            zip_write(z,'clock.json',encode(doc))
            zip_write(z,'replay.jsonl',b'\n'.join(encode(dict(method=method,config=r['config'],seed=seed,
                values=r['values'],detail=True,n=n,goal=pool.team.goal)) for method,r in records.items())+b'\n')
        print('bundle',digest(args.bundle),flush=True)
    print('verified',doc['samples'],digest(target),pairs,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('binary','sensor','models','root','tune','guided','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--polish',type=Path)
    p.add_argument('--team',default='oracle')
    p.add_argument('--gold',type=int,default=12)
    p.add_argument('--n',type=int,default=N)
    p.add_argument('--first',default='guided',choices=('guided','original','tune','polish'))
    p.add_argument('--second',default='tune',choices=('guided','original','tune','polish'))
    main(p.parse_args())
