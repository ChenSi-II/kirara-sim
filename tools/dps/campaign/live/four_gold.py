"""Search exactly four gold. Compare the fixed deep pass on independent seeds.

Read-only with respect to every prior search. Review is independent of these
verification scores and can only load the original search checkpoints.
"""
import argparse
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
from statistics import fmean, stdev
import time
from zipfile import ZipFile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast, metrics
from .discover import digest, inflate
from .duet_progress import candidate
from .duet_search import file_at, store
from .engine import Bench, SEED_SPACE, stable_seed
from .export import zip_write
from .network import NICOLE
from .options import spending
from .roster import BY_KEY
from .rotations import label
from .rules import DURATION, Plan, render, validate
from .run import encode, load_latest, public
from .sense_joint import published_plan
from .tempo_tune import verified

G = 4
KEYS = ('oracle','lily','prism','spell','scroll','bloom','fable')
VERSION = 'four-focus-1'
N = 2048


def seed_for(k, step):
    return stable_seed(SEED_SPACE,VERSION,k,G,step)


def identities(pool,plan):
    payment = spending(pool, plan)
    require(sum(payment)==G and not any(v.level != 90 for v in plan.members), 'wrong price or level')
    return list(payment)


def key_for(p,t):
    return sha256(render(p,t,DURATION,1).encode()).hexdigest()


def pack(p, pool, raw, n):
    validate(p,pool.team,pool.catalog,G)
    team = pool.team
    m = metrics(raw)
    require(raw['trace']['particleCount']==19*n and raw['n']==n and len(raw['values'])==n and
            all(0<v<1e10 for v in raw['values']), 'invalid four-gold runs')
    units = [round(v['damage']/(DURATION*n),3) for v in raw['members']]
    driver = raw['members'][0]
    src = driver['sources']
    direct = round(src.get('Charge Attack',0)/(DURATION*n),3)
    eye = round(src.get('Blazing Eye (A4)',0)/(DURATION*n),3)
    require(abs(sum(units)-fmean(raw['values']))<.01 and direct>0, 'missing or incorrect damage split')
    timing = label(team,p)
    return dict(script=key_for(p,team), payment=identities(pool,p), members=p.members, order=timing['order'],
                rotation=p.rotation, field=timing['field'], n=n, mean=round(fmean(raw['values']),3),
                half=round(1.96*stdev(raw['values'])/sqrt(n),3), units=units, charge=direct, eye=eye,
                overflow=round(driver['overflow']/max(1,driver['critable']),7), hits=m['hits'],
                eligible=m['eligible'], vapes=m['success'], q=m['q'], e=m['e'], double=m['doubleHit'],
                follow=m['follow'], followVape=m['vaped'], full=m['full'], charges=m['charges'])


def lookup(p,team,seed,n,bench):
    raw=bench.run(render(p,team,DURATION,n),n,seed,team.goal,True)
    return raw


def sources(a,pool,check=None):
    k=pool.team.key
    cfg=load_latest(a.polish/'settings.json')
    require(cfg['engine']==a.engine and cfg['seedSpace']==SEED_SPACE and cfg['depth']==32768 and
            cfg['rounds']==64 and cfg['race']==384 and cfg['select']==64 and
            cfg['jointWidth']==16384 and cfg['gearWidth']==8192 and not cfg['pilot'],'different deep run')
    doc=inflate(file_at(a.polish,k,G))
    picks=verified(pool,G,doc,cfg,check)
    original,_,_=candidate(pool,G,'original',a.root)
    locked={'original':original,'guided':published_plan(a,pool,G,'guided')[0]}
    if k in ('oracle','prism'):
        locked['tune']=published_plan(a,pool,G,'tune')[0]
    locked['deep']=picks[0]
    require(sorted(set(map(lambda v:key_for(v,pool.team),doc_plan(doc))))==
            sorted(set(key_for(p,pool.team) for name,p in locked.items() if name in ('guided','tune'))),
            'prior nominee missing')
    return locked,doc


def doc_plan(doc):
    return [Plan.decode(v) for v in doc['protected']]


def data(pool,doc):
    counts=[]
    for rows in doc['stages']:
        costs=set()
        weapons=set()
        for i,j,*_ in rows:
            b=Plan.decode([doc['members'][i],doc['rotations'][j]])
            costs.add(spending(pool,b))
            weapons.add(b.members[0].weapon)
        counts.append([len(rows),len(costs),len(weapons)])
    return dict(stages=counts, rounds=len(doc['curve']), seconds=doc['seconds'],
                samples=doc['samples']+doc['probes'], probes=doc['probes'],
                actions=doc['predicted'], proposed=doc['proposed'], scored=doc['scored'],
                offers=doc['acquired'], grid=doc['grid'], weapons=doc['arms'])


def delta(old,new):
    r=contrast(old,new)
    return [r['delta'],r['half'],round((fmean(new)-fmean(old))/fmean(old),9)]


def measure(a,pool,bench,plans,n,step,path,replay=0,notice=None):
    k=pool.team.key
    seed=seed_for(k,step)
    record=dict(version=VERSION,seedSpace=SEED_SPACE,engine=a.engine,seed=seed,team=k,gold=G,n=n,
                source={label:key_for(p,pool.team) for label,p in plans.items()})
    if path.is_file():
        saved=inflate(path)
        require(all(saved[t]==value for t,value in record.items()),'changed fixed plans')
        items=saved['results']
    else:
        require(not replay,'missing validation')
        items={}
        for title,p in plans.items():
            h=record['source'][title]
            if h in items:
                continue
            raw=lookup(p,pool.team,seed,n,bench)
            items[h]=dict(arm=pack(p,pool,raw,n),values=raw['values'])
            if notice:
                notice()
        store(path,dict(**record,at=int(time.time()),results=items))
    require(set(items)==set(record['source'].values()),'extra test')
    logs=[]
    for h,detail in items.items():
        p=Plan.decode([detail['arm']['members'],detail['arm']['rotation']])
        validate(p,pool.team,pool.catalog,G)
        require(key_for(p,pool.team)==h==detail['arm']['script'] and len(detail['values'])==n and
                abs(fmean(detail['values'])-detail['arm']['mean'])<.001,'different script or sample')
        if replay:
            q=lookup(p,pool.team,seed,replay,bench)
            require(all(abs(x-y)<1e-5 for x,y in zip(q['values'],detail['values'])) and
                    (replay!=n or json.loads(encode(pack(p,pool,q,n)))==json.loads(encode(detail['arm']))),
                    'replay differs from archive')
        logs.append(dict(team=k,gold=G,seed=seed,n=n,goal=pool.team.goal,detail=True,
                         config=render(p,pool.team,DURATION,n),id=h,values=detail['values']))
    return record,items,logs


def four(a,pool,bench,replay):
    locked,doc=sources(a,pool)
    path=file_at(a.out,pool.team.key,G)
    path.parent.mkdir(parents=True,exist_ok=True)
    meta,items,logs=measure(a,pool,bench,locked,N,'deep-check',path,replay)
    names=meta['source']
    comparison={name:delta(items[h]['values'],items[names['deep']]['values'])
                for name,h in names.items() if name!='deep'}
    result=dict(team=pool.team.key,gold=G,seed=meta['seed'],arms={m:items[h]['arm'] for m,h in names.items()},
                changes=comparison,work=data(pool,doc),at=inflate(path)['at'],samples=len(items)*N)
    return result,logs


def write(a,points,logs,catalog,kind,meta=None):
    gear,sets={},{}
    for p in points:
        for item in p['arms'].values():
            for _,w,_,s,*_ in item['members']:
                gear[w]=catalog['weapons'][w]['name']
                sets[s]=catalog['sets'][s]
    doc=dict(version=VERSION,kind=kind,gold=G,seedSpace=SEED_SPACE,engine=a.engine,
             n=N,at=max(p['at'] for p in points),replay=a.replay,points=points,
             samples=sum(t['n'] for t in logs),gear=gear,sets=sets,**(meta or {}))
    require(not a.bundle.exists() and not a.report.exists(), 'already reported')
    with ZipFile(a.bundle,'x') as z:
        zip_write(z,'four.json',encode(doc))
        zip_write(z,'replay.jsonl',b'\n'.join(map(encode,logs))+b'\n')
        zip_write(z,'settings.json',(a.polish/'settings.json').read_bytes())
        for p in points:
            k=p['team']
            zip_write(z,f'proposals/{k}.gz',file_at(a.polish,k,G).read_bytes())
            if kind=='review':
                zip_write(z,f'coverage/{k}.gz',file_at(a.cover,k,G).read_bytes())
                zip_write(z,f'selection/{k}.gz',file_at(a.out,k,G).read_bytes())
    public(a.report,doc)
    print('verified',doc['samples'],digest(a.report),digest(a.bundle),flush=True)


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    for x in ('root','tune','guided','polish','models','binary','out'):
        p.add_argument('--'+x,type=Path,required=True)
    p.add_argument('--teams',default=','.join(KEYS))
    p.add_argument('--report',type=Path)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--replay',type=int,default=4)
    return p


def prepare(a):
    keys=a.teams.split(',')
    require(len(set(keys))==len(keys) and set(keys)<=set(KEYS)==NICOLE and
            bool(a.report)==bool(a.bundle) and (not a.report or set(keys)==set(KEYS)) and
            4<=a.replay<=N, 'scope')
    a.engine=digest(a.binary)
    a.model=load_latest(a.models/'summary.json')['weights']
    return keys


def main(a):
    keys=prepare(a)
    catalog=read_catalog()
    bench=Bench(a.binary)
    points,examples=[],[]
    try:
        for k in keys:
            p,logs=four(a,Pool(BY_KEY[k],catalog),bench,a.replay if a.report else 0)
            print(k,p['work']['stages'],{m:v['mean'] for m,v in p['arms'].items()},
                  p['changes'],flush=True)
            points.append(p)
            examples.extend(logs)
    finally:
        bench.close()
    if a.report:
        write(a,points,examples,catalog,'deep')
    print('complete',len(points),flush=True)


if __name__=='__main__':
    main(parser().parse_args())
