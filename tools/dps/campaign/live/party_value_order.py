"""Sensitivity to the order of Yanfei's catalysts in the *inner* search.

A deterministic cyclic permutation changes the default free and limited
catalyst. No team or item name enters the offset. All other menus, census
anchors, draw seeds, competition widths, locks and paired tests are the
original ones. The first study's measurement files are not inputs.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from random import Random
import traceback

from ..model import require
from .party_deep import read
from .party_gear import setup,pool_for,budgets
from .party_kits import kits
from .party_pilot import write
from .party_value import GOLD,unpack,save,take,digest
from .party_value_policy import SEATS,seed,checksum,gate
from .party_value_report import verify_design
from .party_value_run import bind,key_paths,worker_engine,locks
from .party_value_search import (wide_pool,STAGES,RACE,per_team,init_state,select,
                                 evolve,validate,start)

SERIES='driver-menu-order-1'
STOP=1


def rotate(pool,index):
    """Disjoint, nonzero offsets in each 12-party block when possible."""
    result=[]
    for menu in (pool.free[0],pool.paid[0]):
        require(len(menu)>=2,'need alternate catalyst')
        i=1+index%(len(menu)-1)
        before=menu[0]
        menu[:]=menu[i:]+menu[:i]
        require(menu[0]!=before,'unchanged menu')
        result.append([before,menu[0]])
    return result


def design(src,search,c,data):
    jobs,design,ref,current=verify_design(src,search,data,c)
    for j in (1,2):
        current=gate(locks(search,j-1,current),j)
        require(current==read(search/f'gate{j}.json'),'wrong source gate')
    order=sorted(current)
    Random(seed(SERIES,'balanced')).shuffle(order)
    groups={}
    for i,k in enumerate(order):
        pool=wide_pool(k,c)
        menu=rotate(pool,i)
        lock=read(key_paths(search,STOP,k)[1])
        require(lock['key']==k and lock['stage']==STOP,'wrong original choice')
        groups[k]=dict(index=i,pairs=menu,lock=checksum(lock),reason=current[k])
    require(len(groups)==sum(SEATS[2]),'wrong size')
    return jobs,dict(series=SERIES,survey=design['survey'],teams=groups,stage=STOP,
                 simulations=sum(per_team(i) for i in range(STOP+1))*len(groups))


def coverage(pool,job):
    warm=unpack(job,pool_for(job['key'],pool.catalog))
    out=[]
    for g in GOLD:
        rng=Random(seed(job['key'],'draw',1,g))
        opts=list(budgets(tuple(pool.chars),g))
        rng.shuffle(opts)
        initial={}
        for p,kind in start(pool,opts,warm,rng):
            initial.setdefault(digest(pool,p,g),(p,kind))
            if len(initial)==RACE[g][0][0]:
                break
        counts=Counter(p.members[0].weapon for p,kind in initial.values())
        defaults=Counter(p.members[0].weapon for p,kind in initial.values() if kind=='coverage')
        require(set(counts)==set(pool.free[0]+(pool.paid[0] if g>pool.low else [])) and
                sum(counts.values())==RACE[g][0][0],'incomplete arm')
        out.append(dict(counts=dict(counts),defaults=dict(defaults),digest=checksum(list(initial))))
    return out


def one(job,c,root,info,bench):
    key=job['key']
    pool=wide_pool(key,c)
    require(rotate(pool,info['index'])==info['pairs'],'different treatment')
    parent=None
    for j in range(STOP+1):
        ps,pl,pv,_=key_paths(root,j,key)
        if ps.exists():
            state=take(ps)
        else:
            if parent is None:
                state=init_state(job)
            else:
                state=parent
                state['prior']=checksum(parent)
            state=evolve(pool,bench,job,state,STAGES[j],lambda _:None)
            save(ps,state)
        if not pl.exists():
            write(pl,select(pool,bench,job,state,j))
        lock=read(pl)
        require(lock['digest']==checksum(state) and state['gen']==STAGES[j],'changed selection')
        if not pv.exists():
            save(pv,validate(pool,bench,lock))
        require(take(pv)['ref']==checksum(lock),'mismatched test stream')
        parent=state
        print('completed',key,STAGES[j],per_team(j),flush=True)


def main(src,search,root,workers):
    data=kits()
    c=setup(data)
    jobs,info=design(src,search,c,data)
    root.mkdir(exist_ok=True)
    for t in STAGES[:STOP+1]:
        (root/str(t)).mkdir(exist_ok=True)
    bind(root/'design.json',info)
    print('frozen',len(info['teams']),info['simulations'],flush=True)
    def run(k,details):
        return one(jobs[k],c,root,details,worker_engine(pool_for(k,c)))
    err=[]
    with ThreadPoolExecutor(workers) as ex:
        tasks={ex.submit(run,k,z):k for k,z in info['teams'].items()}
        for task in as_completed(tasks):
            k=tasks[task]
            try:
                task.result()
            except Exception:
                traceback.print_exc()
                print('failure',k,flush=True)
                err.append(k)
    require(not err,'incomplete trials')
    print('done',len(tasks),info['simulations'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for f in ('src','search','out'):
        ap.add_argument(f,type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    args=ap.parse_args()
    main(args.src,args.search,args.out,args.workers)
