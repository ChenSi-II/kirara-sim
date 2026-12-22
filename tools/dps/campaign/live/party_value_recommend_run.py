"""Freeze purchase slates for all held-out parties before scoring any.

Only the cheap adjacent-price census of non-test parties is used to fit the
model. The immutable fourth-generation locks provide the baseline actions.
No final search results, prior experiments or independently tested scores
are loaded. There is one common ranking stream and a fresh paired stream.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from threading import Lock
import time
import traceback

from ..model import require
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_strings import summarize
from .party_value import GOLD,save,take
from .party_value_buy import config,identity,inspect,invoice,purchases
from .party_value_policy import HOLD,census,checksum,SERIES as ORIGIN
from .party_value_recommend import (ALL,METHODS,NMODELS,SERIES,WIDTH,examples,freeze,
                                     learn,stable)
from .party_value_run import bind,key_paths,worker_engine
from .party_value_search import wide_pool
from .rules import Plan
from .run import public

SCREEN=128
TEST=1024
FEED='kirara-autogold-slates-1.js'


def partition(src,search,data,c):
    jobs,design=census(src,data,c)
    baseline=read(search/'design.json')
    require(all(baseline[k]==v for k,v in design.items()),'different holdout')
    train=sorted(set(jobs)-set(design['audit']))
    require(len(jobs)==len(train)+HOLD,'wrong audit group')
    return jobs,design,train


def fit_or_load(src,search,root,data,c,allow_fit):
    jobs,design,train=partition(src,search,data,c)
    # Omit the held-out jobs even from the dictionary supplied to the trainer.
    header,rows=examples(data,c,{k:jobs[k] for k in train},train)
    info=dict(series=SERIES,survey=design['survey'],train=train,audit=design['audit'],
              sample=checksum(header),screen=SCREEN,test=TEST,width=WIDTH)
    if allow_fit:
        bind(root/'design.json',info)
    require(info==read(root/'design.json'),'altered training inputs')
    path=root/'models.gz'
    if not path.exists() and allow_fit:
        save(path,dict(header=header,models=learn(header,rows)))
    del rows
    record=take(path)
    nets=record['models']
    require(checksum(header)==checksum(record['header']) and len(nets)==NMODELS and
            all(len(h)==len(v)==12 and all(len(w)==len(header['schema']) for w in h)
                for h,v in nets),'unmatched purchase model')
    sources={k:read(key_paths(search,0,k)[1]) for k in design['audit']}
    require(all(a['series']==ORIGIN and len(a['levels'])==3 and
                all(len(t['locked'])==1 and t['locked'][0]==t['ranks'][0][0]
                    for t in a['levels']) for a in sources.values()),'changed low-budget policy')
    plan=freeze(data,c,jobs,design,sources,header,nets)
    if allow_fit:
        bind(root/'slates.json',plan)
    sealed=read(root/'slates.json')
    require(checksum(plan)==checksum(sealed),'different purchase slates')
    return info,header,sources,sealed


def menu(pool,source,slate):
    g=slate['g']
    require(g in GOLD[:-1] and source['stage']==0 and source['key']==slate['key'] and
            source['levels'][g-3]['g']==g,'inconsistent source')
    p=Plan.decode(source['levels'][g-3]['locked'][0])
    offers=list(purchases(pool,p))
    n=len(offers)
    require(slate['digest']==identity(pool,p,g) and checksum(offers)==slate['menu'] and
            n==len(slate['predicted'])==len(set(invoice(pool,q) for q in offers)) and
            all(row['axis']==inspect(pool,p,q) for q,row in zip(offers,slate['predicted'])),
            'unrecognized purchase menu')
    require(set(slate['picks'])==set(METHODS) and all(len(set(ids))==len(ids)==WIDTH
            and 0<=min(ids)<=max(ids)<n for ids in slate['picks'].values()),'unfair shortlists')
    return p,offers


def lock_choices(slate,measured):
    n=len(slate['predicted'])
    require(len(measured)==n and min(measured)>0,'missing measurements')
    offers={**slate['picks'],'all':list(range(n))}
    # No cross-method visibility during choice. Canonical position breaks ties.
    winners={m:max(offers[m],key=lambda i:(measured[i],-i)) for m in ALL}
    return dict(series=SERIES,key=slate['key'],g=slate['g'],slate=checksum(slate),
                seed=stable(slate['key'],slate['g'],'rank'),trials=SCREEN,
                measured=measured,winners=winners)


def trial_ids(lock):
    # -1 is the lower-price baseline, exactly once per comparison.
    return [-1,*sorted(set(lock['winners'].values()))]


def screen(pool,bench,p,offers,slate,tick):
    g=slate['g']
    s=stable(slate['key'],g,'rank')
    scores=[]
    for i,q in enumerate(offers,1):
        cfg=config(pool,q,SCREEN,g+1,p)
        raw=bench.run(cfg,SCREEN,s,'vaporize')
        scores.append(raw['mean'])
        tick('rank',i,len(offers))
    return lock_choices(slate,scores)


def verify(pool,bench,p,offers,lock,tick):
    g=lock['g']
    s=stable(lock['key'],g,'new')
    require(s!=lock['seed'],'reused seed')
    records={}
    indices=trial_ids(lock)
    for i,idx in enumerate(indices,1):
        plan,tier,base=(p,g,None) if idx<0 else (offers[idx],g+1,p)
        cfg=config(pool,plan,TEST,tier,base)
        raw=bench.run(cfg,TEST,s,'vaporize',True)
        row=summarize(pool,plan,raw,s)
        if base:
            row['field']=summarize(pool,p,raw,s)['field']
        row.update(values=raw['values'],digest=identity(pool,plan,tier,base))
        records[str(idx)]=row
        tick('test',i,len(indices))
    return dict(series=SERIES,lock=checksum(lock),rows=records)


def one(folder,source,slates,c,bench,notify):
    key=source['key']
    folder.mkdir(exist_ok=True)
    pool=wide_pool(key,c)
    require([s['g'] for s in slates]==list(GOLD[:-1]),'missing tier')
    edges=[]
    # Both paid decisions are made before either test is loaded.
    for slate in slates:
        g=slate['g']
        p,offers=menu(pool,source,slate)
        def tick(phase,i,n):
            notify(key,g,phase,i,n)
        path=folder/f'selected-{g}.json'
        if not path.exists():
            bind(path,screen(pool,bench,p,offers,slate,tick))
        lock=read(path)
        require(lock_choices(slate,lock['measured'])==lock,'different choices')
        edges.append((g,p,offers,lock))
    rows=[]
    for g,p,offers,lock in edges:
        path=folder/f'paired-{g}.gz'
        if not path.exists():
            save(path,verify(pool,bench,p,offers,lock,lambda a,i,n:notify(key,g,a,i,n)))
        test=take(path)
        require(test['series']==SERIES and test['lock']==checksum(lock) and
                set(test['rows'])==set(map(str,trial_ids(lock))),'unrelated measurements')
        rows.append(dict(offers=len(offers),ranking=len(offers)*SCREEN,verification=len(test['rows'])*TEST))
    result=dict(key=key,series=SERIES,edges=rows)
    bind(folder/'summary.json',result)
    print('verified',key,rows,flush=True)
    return result


def main(src,search,root,workers,web):
    root.mkdir(exist_ok=True)
    data=kits()
    c=setup(data)
    info,header,sources,plan=fit_or_load(src,search,root,data,c,True)
    total=sum(len(s['predicted']) for arms in plan['slates'].values() for s in arms)
    print('frozen',len(info['train']),header['observations'],len(sources),total,checksum(plan),flush=True)
    dest=web/FEED if web else None
    if dest and dest.exists():
        require(read(dest)[0]['series']==SERIES,'unrelated feed')
    mutex=Lock()
    active={}
    rows=[]
    errors=[]
    last=0.
    def show(force=False):
        nonlocal last
        if not dest or (not force and time.monotonic()-last<15):
            return
        public(dest,dict(series=SERIES,at=int(time.time()),total=HOLD,width=WIDTH,offers=total,
               observed=header['observations'],failed=len(errors),active=list(active.values()),
               done=len(rows),tried=sum(x['offers'] for r in rows for x in r['edges'])))
        dest.chmod(0o644)
        last=time.monotonic()
    def tick(k,g,step,i,n):
        with mutex:
            active[k]=dict(key=k,g=g+1,phase=step,i=i,n=n)
            show()
    def run(k):
        return one(root/k,sources[k],plan['slates'][k],c,worker_engine(wide_pool(k,c)),tick)
    show(True)
    with ThreadPoolExecutor(workers) as ex:
        tasks={ex.submit(run,k):k for k in sources}
        for task in as_completed(tasks):
            k=tasks[task]
            with mutex:
                active.pop(k,None)
                try:
                    rows.append(task.result())
                except Exception as e:
                    errors.append(k)
                    traceback.print_exc()
                    print('failure',k,repr(e),flush=True)
                show(True)
    require(not errors and len(rows)==HOLD,'incomplete recommendation audit')
    print('done',len(rows),total,sum(x['ranking']+x['verification'] for r in rows for x in r['edges']),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','root'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    main(a.src,a.search,a.root,a.workers,a.public)
