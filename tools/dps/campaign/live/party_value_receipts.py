"""Independent paired purchase tests, using only the 64th generation lock.

Completing a team always locks both adjacent edges before the first test.
The common four-gold reference and identical scripts are simulated once.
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
from .party_value import save,take,GOLD
from .party_value_buy import purchases
from .party_value_edge import SERIES,run_edge,test_edge,TEST,candidates,planned
from .party_value_policy import SEATS,checksum
from .party_value_run import key_paths,bind,worker_engine
from .party_value_search import wide_pool
from .rules import Plan
from .run import public

FEED='kirara-autogold-edges-1.js'


def design(root,c):
    keys=read(root/'gate2.json')
    require(len(keys)==sum(SEATS[2]),'wrong final count')
    sources={}
    payments={}
    for k in keys:
        path=key_paths(root,2,k)[1]
        lock=read(path)
        require(lock['key']==k and lock['stage']==2 and
                [x['g'] for x in lock['levels']]==list(GOLD),'invalid source')
        pool=wide_pool(k,c)
        sources[k]=lock
        payments[k]=[len(list(purchases(pool,Plan.decode(x['locked'][0]))))
                     for x in lock['levels'][:-1]]
    total=sum(sum(planned(n).values()) for ns in payments.values() for n in ns)
    spec=dict(series=SERIES,inputs={k:checksum(s) for k,s in sources.items()},
              counts=payments,selection=total,test=TEST)
    return spec,sources


def brief(results):
    cards=[]
    for lock,test in results:
        refs=test['refs']
        def mean(h):
            return test['rows'][h]['dps']
        i=lock['fixed']
        j=lock['flex']
        arms=refs['arms']
        cards.append(dict(g=lock['g'],base=mean(refs['base']),open=mean(refs['independent']),
                          fixed=mean(arms[i][0]),flex=mean(arms[j][1]),before=mean(arms[j][0]),
                          offers=len(arms),position=lock['rows'][j]['axis']))
    require(cards[0]['open']==cards[1]['base'],'mismatched middle point')
    return cards


def run(folder,source,c,bench,notify):
    key=source['key']
    folder.mkdir(exist_ok=True)
    pool=wide_pool(key,c)
    sealed=[]
    for g in GOLD[1:]:
        def tick(phase,i,total,count):
            notify(key,g,phase,i,total,count)
        path=folder/('edge'+str(g)+'.gz')
        if not path.exists():
            lock=run_edge(pool,bench,key,source,g,tick)
            save(path,lock)
        lock=take(path)
        require(lock['series']==SERIES and lock['source']==checksum(source) and
                lock['g']==g and lock['key']==key,'mismatched decision')
        sealed.append(lock)
        print('sealed',key,g,len(lock['rows']),sum(lock['counts'].values()),flush=True)
    # Lock both tiers before loading any held-out values, even when resuming.
    cache={}
    ids=set().union(*(candidates(pool,x)[0].keys() for x in sealed))
    dest=folder/'samples'
    dest.mkdir(exist_ok=True)
    for h in ids:
        path=dest/(h+'.gz')
        if path.is_file():
            cache[h]=take(path)
    def checkpoint(h,r):
        save(dest/(h+'.gz'),r)
    result=[]
    for lock in sealed:
        g=lock['g']
        def status(phase,i,total,count):
            notify(key,g,phase,len(cache),len(ids),len(cache)*TEST)
        test=test_edge(pool,bench,lock,status,cache,checkpoint)
        result.append((lock,test))
    require(set(cache)==ids,'incomplete tests')
    item=dict(key=key,series=SERIES,selection=sum(sum(v['counts'].values()) for v in sealed),
              verified=TEST*len(ids),edges=brief(result),receipts=[checksum(x) for x in sealed],
              sampleDigest=checksum({k:checksum(cache[k]) for k in sorted(ids)}))
    bind(folder/'summary.json',item)
    print('confirmed',key,item['selection'],item['verified'],item['edges'],flush=True)
    return item


def main(src,folder,workers,web):
    c=setup(kits())
    manifest,sources=design(src,c)
    folder.mkdir(exist_ok=True)
    bind(folder/'design.json',manifest)
    print('receipts',sum(sum(n) for n in manifest['counts'].values()),manifest['selection'],flush=True)
    mutex=Lock()
    dest=web/FEED if web else None
    if dest and dest.exists():
        require(read(dest)[0]['series']==SERIES,'unrelated existing results')
    active={}
    done=[]
    errors=[]
    last=0.
    def show(force=False):
        nonlocal last
        if not dest or (not force and time.monotonic()-last<12):
            return
        public(dest,dict(series=SERIES,at=int(time.time()),total=len(sources),failed=len(errors),
               active=list(active.values()),rows=done))
        dest.chmod(0o644)
        last=time.monotonic()
    def notify(k,g,phase,i,n,count):
        with mutex:
            active[k]=dict(key=k,g=g,phase=phase,i=i,n=n)
            show()
    def process(k):
        return run(folder/k,sources[k],c,worker_engine(wide_pool(k,c)),notify)
    with ThreadPoolExecutor(workers) as ex:
        todo={ex.submit(process,k):k for k in sources}
        for task in as_completed(todo):
            k=todo[task]
            with mutex:
                active.pop(k,None)
                try:
                    row=task.result()
                    done.append({f:row[f] for f in ('key','selection','verified','edges')})
                except Exception as e:
                    errors.append(k)
                    traceback.print_exc()
                    print('failure',k,repr(e),flush=True)
                show(True)
    require(not errors and sum(x['selection'] for x in done)==manifest['selection'],'missing edges')
    print('done',len(done),sum(x['selection']+x['verified'] for x in done),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('source',type=Path)
    ap.add_argument('root',type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    main(a.source,a.root,a.workers,a.public)
