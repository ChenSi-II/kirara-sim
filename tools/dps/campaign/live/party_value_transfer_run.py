"""Run the cross-party nomination challenge, separately from the first pass.

The full second wave costs exactly 64 fourth-generation searches, 12
extensions and four deep runs. In that part all nominees get the original
cold algorithm. No recipient starts from a borrowed or archived policy.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from threading import Lock
import time
import traceback

from ..model import require
from . import party_value_transfer as transfer
from .party_deep import read
from .party_gear import setup,pool_for
from .party_kits import kits
from .party_value import take,save
from .party_value_policy import TRAIN,HOLD,checksum
from .party_value_report import verify_design
from .party_value_run import key_paths,worker_engine,bind,directory,simulate,locks
from .party_value_search import STAGES,RACE,size,per_team
from .party_value_transfer import SERIES,CHECKS,SIZES
from .run import public

FILE='kirara-autogold-transfer-1.js'
REASONS={'pilot':'原始初筛','learned':'小网络','native':'队内重试','transfer':'跨队借用',
         'diverse':'新队友','blend':'综合排名'}
GOALS={'four':'四金','step4':'第四金增幅','step5':'第五金增幅'}


def motivation(labels):
    result=[]
    for label in labels:
        method,_,target=label.partition('/')
        result.append(REASONS[method]+(' · '+GOALS[target] if target else ''))
    return result


def inputs(src,search,data,c):
    # verify_design reads the training locks and frozen nominations. It
    # never reads a *-verify.gz file, including for the held-out parties.
    jobs,design,ref,original=verify_design(src,search,data,c)
    sources={k:read(key_paths(search,0,k)[1]) for k in design['train']}
    donors=transfer.training(sources,jobs,data)
    models=take(search/'models.gz')
    tasks={k:transfer.donors(k,data,donors) for k in jobs if k not in donors}
    require(len(tasks)+TRAIN==len(jobs) and set(design['audit'])<=set(tasks)
            and len(set(design['audit']))==HOLD,'wrong roster')
    manifest=dict(series=SERIES,survey=design['survey'],donors=checksum(sources),
                  excluded=list(original),models=checksum(models),tasks=tasks,
                  sizes=list(SIZES),trials=CHECKS,stages=list(STAGES))
    return manifest,jobs,design,donors,models['models']


def run_screen(root,k,c,data,jobs,donors,tasks):
    path=root/'screen'/(k+'.gz')
    if not path.is_file():
        bench=worker_engine(pool_for(k,c))
        result=transfer.run(jobs[k],tasks[k],data,c,donors,bench)
        save(path,result)
    doc=take(path)
    require(doc['key']==k and doc['series']==SERIES and doc['samples']==CHECKS and
            doc['donors']==tasks[k],'wrong resumption')
    return doc


def seal(folder,manifest,design,jobs,data,models,records,write=True):
    require(set(records)==set(manifest['tasks']),'incomplete forecast')
    forecasts=transfer.forecast(data,jobs,models,records)
    selection=transfer.decide(forecasts,design,manifest['excluded'])
    selection['screens']=checksum({k:checksum(records[k]) for k in sorted(records)})
    dest=folder/'nominees.json'
    if write:
        bind(dest,selection)
    require(checksum(read(dest))==checksum(selection),'different volunteer list')
    return selection


class Pulse:
    def __init__(self,web,count):
        self.path=web/FILE if web else None
        if self.path and self.path.exists():
            require(read(self.path)[0]['series']==SERIES,'unrelated transfer feed')
        self.lock=Lock()
        self.total=count
        self.planned=count*CHECKS+sum(n*per_team(i) for i,n in enumerate(SIZES))
        self.scanned=0
        self.stage=-1
        self.finished=False
        self.failed=0
        self.active={}
        self.rows=[]
        self.last=0.
    def publish(self,force=False):
        if not self.path or (not force and time.monotonic()-self.last<15):
            return
        completed=self.scanned*CHECKS+sum(per_team(r['stage']) for r in self.rows)
        if self.stage>=0:
            start=STAGES[self.stage-1] if self.stage else 0
            completed+=sum(max(0,x['gen']-start) for x in self.active.values())*sum(size(r) for r in RACE.values())
        public(self.path,dict(series=SERIES,at=int(time.time()),total=self.total,
            done=self.scanned,stage=self.stage,sizes=SIZES,rows=self.rows,
            active=list(self.active.values()),completed=completed,
            planned=self.planned,finished=self.finished,failed=self.failed))
        self.path.chmod(0o644)
        self.last=time.monotonic()
    def tick(self,key,gen,action):
        with self.lock:
            self.active[key]=dict(key=key,gen=gen,action=action)
            self.publish()
    def accept(self,key,row):
        with self.lock:
            self.active.pop(key,None)
            if row is None:
                self.failed+=1
            elif self.stage==-1:
                self.scanned+=1
                if self.scanned%60==0:
                    print('screen',self.scanned,self.total,flush=True)
            else:
                self.rows.append(row)
            self.publish()


def batch(ex,keys,fn,pulse):
    pulse.publish(True)
    tasks={ex.submit(fn,k):k for k in keys}
    items={}
    for task in as_completed(tasks):
        k=tasks[task]
        try:
            row=task.result()
            items[k]=row
        except Exception as e:
            traceback.print_exc()
            print('failure',k,repr(e),flush=True)
            row=None
        pulse.accept(k,row)
    pulse.publish(True)
    require(not pulse.failed and set(items)==set(keys),'incomplete transfer stage')
    print('stage',pulse.stage,len(items),flush=True)
    return items


def main(src,search,root,workers,web,through):
    data=kits()
    c=setup(data)
    manifest,jobs,design,donors,models=inputs(src,search,data,c)
    root.mkdir(exist_ok=True)
    (root/'screen').mkdir(exist_ok=True)
    bind(root/'design.json',manifest)
    tasks=manifest['tasks']
    pulse=Pulse(web,len(tasks))
    print('frozen',len(tasks),len(donors),pulse.planned,flush=True)
    def run(k):
        pulse.tick(k,0,'duel')
        return run_screen(root,k,c,data,jobs,donors,tasks)
    with ThreadPoolExecutor(workers) as ex:
        records=batch(ex,tasks,run,pulse)
        selected=seal(root,manifest,design,jobs,data,models,records)
        del records
        current={k:' / '.join(motivation(v)) for k,v in selected['first'].items()}
        print('nominated',len(current),selected['available'],selected['screens'],flush=True)
        for i in range(len(SIZES)):
            if i:
                current=transfer.advance(locks(root,i-1,current),i)
            bind(root/f'gate{i}.json',current)
            if through==i-1:
                return
            pulse.stage=i
            directory(root,i).mkdir(exist_ok=True)
            def search_key(k):
                bench=worker_engine(pool_for(k,c))
                row=simulate(root,i,jobs[k],c,bench,pulse.tick)
                row.update(why=current[k],paths=motivation(selected['first'][k]))
                return row
            batch(ex,current,search_key,pulse)
    pulse.finished=True
    pulse.publish(True)
    require(len(pulse.rows)==sum(SIZES),'missing trials')
    print('done',len(tasks),len(pulse.rows),pulse.planned,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','root'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--public',type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--through',type=int,choices=(-1,0,1,2),default=2)
    a=ap.parse_args()
    main(a.src,a.search,a.root,a.workers,a.public,a.through)
