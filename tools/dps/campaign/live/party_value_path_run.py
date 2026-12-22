"""Server runner for the two-purchase counterfactual."""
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
from .party_value import save,take
from .party_value_path import (SERIES,TEST,stages,enumerate_ends,optimize,verify,summary,
                               METHODS,KEEP,EXTRA,ROUNDS)
from .party_value_policy import checksum
from .party_value_receipts import design
from .party_value_run import bind,worker_engine
from .party_value_search import wide_pool
from .run import public

FILE='kirara-autogold-paths-1.js'


def inputs(src,pay,c):
    spec,sources=design(src,c)
    require(spec==read(pay/'design.json'),'different purchase anchors')
    edges={}
    bills={}
    for k,source in sources.items():
        # Read the locked selection, never samples or even the summaries.
        edge=take(pay/k/'edge4.gz')
        pool=wide_pool(k,c)
        _,mid,_=stages(pool,source,edge)
        options=enumerate_ends(pool,mid)
        bills[k]=[len(mid),len(options),sum(len(z['parents']) for z in options)]
        edges[k]=edge
    stamp=dict(series=SERIES,base=checksum(spec),edges={k:checksum(v) for k,v in edges.items()},
               bills=bills,keep=KEEP,extra=EXTRA,rounds=ROUNDS,test=TEST,methods=list(METHODS))
    return stamp,sources,edges


def one(root,c,source,edge,bench,progress):
    key=source['key']
    folder=root/key
    folder.mkdir(exist_ok=True)
    pool=wide_pool(key,c)
    path=folder/'choices.gz'
    if not path.exists():
        record=optimize(pool,bench,source,edge,progress)
        save(path,record)
    lock=take(path)
    require(lock['series']==SERIES and lock['source']==checksum(source) and
            lock['edge']==checksum(edge),'altered frontier')
    target=folder/'paired.gz'
    if not target.exists():
        save(target,verify(pool,bench,source,edge,lock,progress))
    result=take(target)
    require(result['series']==SERIES and result['source']==checksum(lock),'altered measurement')
    row=summary(lock,result)
    bind(folder/'summary.json',row)
    print('verified',key,row['routes'],row['bills'],row['selection'],row['verified'],
          [s['dps'] for s in row['methods'].values()],flush=True)
    return row


def main(src,pay,root,workers,web):
    c=setup(kits())
    spec,sources,edges=inputs(src,pay,c)
    root.mkdir(exist_ok=True)
    bind(root/'design.json',spec)
    print('frozen',len(sources),sum(x[2] for x in spec['bills'].values()),
          sum(x[1] for x in spec['bills'].values()),flush=True)
    target=web/FILE if web else None
    if target and target.exists():
        require(read(target)[0]['series']==SERIES,'different path feed')
    mutex=Lock()
    rows=[]
    active={}
    failed=[]
    last=0.
    def publish(force=False):
        nonlocal last
        if not target or (not force and time.monotonic()-last<12):
            return
        public(target,dict(series=SERIES,total=len(sources),at=int(time.time()),
               active=list(active.values()),rows=rows,failed=len(failed)))
        target.chmod(0o644)
        last=time.monotonic()
    def run(k):
        def progress(phase,i,n):
            with mutex:
                active[k]=dict(key=k,phase=phase,i=i,n=n)
                publish()
        return one(root,c,sources[k],edges[k],worker_engine(wide_pool(k,c)),progress)
    publish(True)
    with ThreadPoolExecutor(workers) as ex:
        tasks={ex.submit(run,k):k for k in sources}
        for task in as_completed(tasks):
            k=tasks[task]
            with mutex:
                active.pop(k,None)
                try:
                    rows.append(task.result())
                except Exception as e:
                    traceback.print_exc()
                    print('failure',k,repr(e),flush=True)
                    failed.append(k)
                publish(True)
    require(not failed and len(rows)==len(sources),'missing measurements')
    print('done',len(rows),sum(r['selection']+r['verified'] for r in rows),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','pay','root'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    main(a.src,a.pay,a.root,a.workers,a.public)
