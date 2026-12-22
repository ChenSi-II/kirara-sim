"""Checkpoints, training and independent race of four rotation strategies."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from threading import Lock
import time
import traceback

from ..model import require
from .party_deep import read
from .party_gear import setup,pool_for
from .party_kits import kits
from .party_value import save,take
from .party_value_motion import (COST,DEPTH,ENSEMBLE,LEARN,ARM,SERIES,TRAIN_TRIALS,
                                partition,propose,train,training_rows,library_context)
from .party_value_motion_race import (observe,rank,verify,nominations,descriptions,advance)
from .party_value_policy import checksum
from .party_value_report import verify_design
from .party_value_run import bind,key_paths,directory,locks,worker_engine,simulate
from .party_value_search import per_team
from .party_value_transfer import training,SIZES
from .run import public

FEED='kirara-autogold-motion-1.js'
RESEARCH=sum(n*per_team(i) for i,n in enumerate(DEPTH))


def design(src,search,relay,data,c):
    jobs,original,_,first=verify_design(src,search,data,c)
    other=read(relay/'gate0.json')
    blinding=read(relay/'design.json')
    require(blinding['excluded']==list(first) and len(other)==SIZES[0] and
            blinding['survey']==original['survey'] and
            set(other)==set(read(relay/'nominees.json')['first']),'unknown referral group')
    spec=partition(jobs,first,other,original)
    donors={k:read(key_paths(search,0,k)[1]) for k in spec['library']}
    refs=training(donors,jobs,data)
    spec['donors']=checksum(donors)
    context=library_context(data,jobs,refs,c)
    targets=spec['groups']['random']+spec['groups']['new']
    spec['nominal']=TRAIN_TRIALS+len(targets)*len(ARM)*COST+RESEARCH
    return jobs,spec,targets,context


def weights(root,observed,spec,data,c,jobs,context,allow_fit=False):
    require(set(observed)==set(spec['learning']) and
            not set(observed)&set(spec['library']+sum(spec['groups'].values(),[])),
            'unexpected motion training inputs')
    header,rows=training_rows(data,c,jobs,context,observed)
    path=root/'model.gz'
    require(len(rows)==TRAIN_TRIALS//spec['trial'] and len(observed)==LEARN,'incomplete lessons')
    if allow_fit and not path.exists():
        save(path,train(header,rows))
    model=take(path)
    require(model['header']==header and len(model['nets'])==ENSEMBLE and
            all(len(w)==len(y)==12 and all(len(v)==len(header['schema']) for v in w)
                for w,y in model['nets']),'different motion model')
    return model


def slate(spec,model,frozen):
    require(set(frozen)==set(spec['groups']['random']+spec['groups']['new']),
            'incomplete motion slates')
    return dict(series=SERIES,source=checksum(spec),model=checksum(model),
                sealed={k:checksum(frozen[k]) for k in sorted(frozen)})


class Progress:
    def __init__(self,folder):
        self.series=SERIES
        self.path=folder/FEED if folder else None
        if self.path and self.path.exists():
            require(read(self.path)[0]['series']==SERIES,'unrelated feed')
        self.lock=Lock()
        self.active={}
        self.failed=0
        self.last=0
        self.rows=[]

    def publish(self,force=False):
        if not self.path or (not force and time.monotonic()-self.last<12):
            return
        public(self.path,dict(series=self.series,at=int(time.time()),phase=self.phase,
            done=self.done,total=self.total,active=list(self.active.values()),failed=self.failed,
            rows=self.rows))
        self.path.chmod(0o644)
        self.last=time.monotonic()

    def stage(self,phase,n):
        require(not self.active and not self.failed,'faulted phase')
        self.phase=phase
        self.total=n
        self.done=0
        self.publish(True)

    def tick(self,k,g,action):
        with self.lock:
            self.active[k]=dict(key=k,gen=g,action=action)
            self.publish()

    def settle(self,k,row):
        with self.lock:
            self.active.pop(k,None)
            if row is None:
                self.failed+=1
            else:
                self.done+=1
                if self.phase in ('first','next'):
                    self.rows.append(row)
            self.publish()


def batch(pool,keys,fn,h,phase):
    h.stage(phase,len(keys))
    def run(k):
        h.tick(k,0,phase)
        return fn(k)
    todo={pool.submit(run,k):k for k in keys}
    result={}
    for task in as_completed(todo):
        k=todo[task]
        try:
            row=task.result()
            result[k]=row
        except Exception as e:
            print('failure',phase,k,repr(e),flush=True)
            traceback.print_exc()
            row=None
        h.settle(k,row)
        if h.done%24==0:
            print('count',phase,h.done,h.total,flush=True)
    h.publish(True)
    require(not h.failed and set(result)==set(keys),'incomplete '+phase)
    print('stage',phase,len(result),flush=True)
    return {k:result[k] for k in keys}


def cached(folder,k,make,series=SERIES):
    path=folder/(k+'.gz')
    if not path.is_file():
        save(path,make())
    result=take(path)
    require(result['key']==k and result['series']==series,'wrong trial record')
    return result


def main(src,search,relay,root,workers,web):
    data=kits()
    c=setup(data)
    jobs,spec,targets,context=design(src,search,relay,data,c)
    root.mkdir(exist_ok=True)
    for part in ('observe','slates','locks','tests'):
        (root/part).mkdir(exist_ok=True)
    bind(root/'design.json',spec)
    print('bound',len(targets),len(context),len(spec['learning']),spec['nominal'],flush=True)
    h=Progress(web)
    def bench(k):
        return worker_engine(pool_for(k,c))
    with ThreadPoolExecutor(workers) as ex:
        def collect(k):
            return cached(root/'observe',k,lambda:observe(data,c,jobs[k],context,bench(k)))
        observed=batch(ex,spec['learning'],collect,h,'learn')
        h.stage('fit',ENSEMBLE)
        model=weights(root,observed,spec,data,c,jobs,context,True)
        del observed
        def arm(k):
            return cached(root/'slates',k,lambda:propose(data,c,jobs[k],context,model))
        frozen=batch(ex,targets,arm,h,'propose')
        snapshot=bind(root/'slates.json',slate(spec,model,frozen))
        print('frozen',len(targets),checksum(snapshot),flush=True)
        def contest(k):
            pool=pool_for(k,c)
            r=cached(root/'locks',k,lambda:rank(pool,frozen[k],bench(k)))
            return rank(pool,frozen[k],prior=r)
        locked=batch(ex,targets,contest,h,'race')
        choice=bind(root/'nominees.json',nominations(spec,jobs,locked))
        print('nominated',len(choice['first']),checksum(choice),flush=True)
        def test(k):
            pool=pool_for(k,c)
            result=cached(root/'tests',k,lambda:verify(pool,frozen[k],locked[k],bench(k)))
            require(result['lock']==checksum(locked[k]),'incompatible verification')
            return result['spent']
        tests=batch(ex,targets,test,h,'verify')
        selected=sum(z['spent'] for z in locked.values())
        extra=selected+sum(tests.values())
        del frozen,locked
        current=descriptions(choice['first'])
        for i,n in enumerate(DEPTH):
            if i:
                current=advance(locks(root,i-1,current))
            require(len(current)==n,'wrong expansion')
            bind(root/f'gate{i}.json',current)
            directory(root,i).mkdir(exist_ok=True)
            def evaluate(k):
                r=simulate(root,i,jobs[k],c,bench(k),h.tick)
                r.update(why=current[k],paths=[descriptions({k:[t]})[k] for t in choice['first'][k]])
                return r
            batch(ex,current,evaluate,h,('first','next')[i])
    total=TRAIN_TRIALS+extra+RESEARCH
    require(len(h.rows)==sum(DEPTH) and total<=spec['nominal'],'invalid work counter')
    bind(root/'ledger.json',dict(training=TRAIN_TRIALS,rank=selected,test=sum(tests.values()),
                                 expanded=RESEARCH,total=total))
    h.phase='done'
    h.publish(True)
    print('done',len(targets),len(h.rows),total,spec['nominal'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for flag in ['src','search','relay','root']:
        ap.add_argument(flag,type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    main(a.src,a.search,a.relay,a.root,a.workers,a.public)
