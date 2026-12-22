"""Server runner for the autonomous three-to-five-gold experiment.

Frozen decisions contain policy scores, never independent measurements.
A resumed job reconstructs the same manifest and proposal streams.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from threading import Lock
import time
import traceback

from ..model import require
from .engine import Bench
from .party_deep import read
from .party_gap_report import delta
from .rules import Plan
from .party_gear import pool_for,setup,stellar_jump
from .party_kits import kits
from .party_pilot import write,LOCAL
from .party_value import take,save,GOLD
from .party_value_policy import SERIES,SEATS,census,gate,features,train_models,checksum,decisions
from .party_value_search import (STAGES,LOCK,RACE,VERIFY,evolve,init_state,
                                 select,validate,scores,per_team,size,wide_pool)
from .run import public

FEED='kirara-autogold-search-1.js'


def bind(path,obj):
    """Write once, fail on any change. Keep JSON key order for the digest."""
    if path.exists():
        require(checksum(read(path))==checksum(obj),'changed frozen '+path.name)
    else:
        write(path,obj)
    return obj


def directory(root,i):
    return root/str(STAGES[i])


def locks(root,i,keys):
    result={}
    for k in keys:
        lock=read(directory(root,i)/(k+'-lock.json'))
        require(lock['key']==k and lock['series']==SERIES and lock['stage']==i,'lock mismatch')
        result[k]=scores(lock)
    return result


def referrals(root,design,jobs,data):
    """Train only once, on the frozen training subset's first selection set."""
    target=locks(root,0,design['train'])
    rows,width=features(data,jobs)
    path=root/'models.gz'
    stamp=checksum([design,target,width])
    if path.exists():
        record=take(path)
        require(record['stamp']==stamp,'training inputs changed')
    else:
        models=train_models(rows,width,target)
        record=dict(stamp=stamp,models=models)
        save(path,record)
    choice=decisions(rows,record['models'],design)
    return bind(root/'referrals.json',dict(series=SERIES,model=checksum(record),**choice))


def key_paths(root,i,k):
    folder=directory(root,i)
    return tuple(folder/(k+s) for s in ('-state.gz','-lock.json','-verify.gz','-checkpoint.gz'))


def tier_equipment(rows,c):
    """Only a compact summary travels with the live heartbeat."""
    tiers=[]
    for g,r in zip(GOLD,rows):
        p=Plan.decode(r['plan'])
        require(sum(r['cost'])==g and len(p.members)==4,'wrong price in snapshot')
        tiers.append(dict(gear=[[m.cons,c['weapons'][m.weapon]['name'],m.refine]
                                for m in p.members],slot=list(r['cost']),
                          share=list(r['share']),burst=list(r['burst'])))
    require(len(tiers)==len(GOLD),'missing tier')
    return tiers


def summary(result,c):
    heads=[r[0] for r in result['results']]
    return dict(key=result['key'],stage=result['stage'],byTier=tier_equipment(heads,c),
                steps=[delta(heads[i],heads[i-1]) for i in (1,2)],dps=[r['dps'] for r in heads])


def simulate(root,i,job,c,bench,progress):
    k=job['key']
    ps,pl,pv,pc=key_paths(root,i,k)
    if pv.exists():
        result=take(pv)
        require((result['key'],result['stage'],result['series'])==(k,i,SERIES) and
                ps.exists() and result['ref']==checksum(read(pl)),'corrupt validation')
        return summary(result,c)
    start=time.monotonic()
    pool=wide_pool(k,c)
    last=STAGES[i-1] if i else 0
    prev=''
    if i:
        prev=read(key_paths(root,i-1,k)[1])['digest']
    if ps.exists():
        state=take(ps)
    elif pc.exists():
        state=take(pc)
    elif i:
        state=take(key_paths(root,i-1,k)[0])
        require(checksum(state)==prev,'parent changed')
        state['prior']=prev
    else:
        state=init_state(job)
    require(state.get('prior','')==prev and last<=state['gen']<=STAGES[i],'stale continuation')
    def update(x):
        if x['gen']%8==0 and x['gen']<STAGES[i]:
            save(pc,x)
        progress(k,x['gen'],'evolve')
    update(state)
    state=evolve(pool,bench,job,state,STAGES[i],update)
    if not ps.exists():
        save(ps,state)
    progress(k,STAGES[i],'lock')
    if pl.exists():
        lock=read(pl)
        require(lock['digest']==checksum(state),'different finalists')
    else:
        lock=select(pool,bench,job,state,i)
        write(pl,lock)
    # Write the lock and the state to different files before asking for
    # independent trial data, even in a one-team smoke run.
    progress(k,STAGES[i],'test')
    result=validate(pool,bench,read(pl))
    save(pv,result)
    row=summary(result,c)
    print('checked',i,k,row['dps'],round(time.monotonic()-start,2),flush=True)
    return row


class Heartbeat:
    def __init__(self,folder):
        self.path=folder/FEED if folder else None
        if self.path and self.path.exists():
            require(read(self.path)[0]['series']==SERIES,'unrelated previous feed')
        self.mutex=Lock()
        self.rows=[]
        self.stage=0
        self.active={}
        self.total=None
        self.phase='training'
        self.hold=set()
        self.nominations={}
        self.motivation={}
        self.completed=0
        self.failed=0
        self.last=0.

    def publish(self):
        if not self.path:
            return
        j=self.stage
        start=STAGES[j-1] if j else 0
        each=sum(size(v) for v in RACE.values())
        work=sum(max(0,v['gen']-start)*each for v in self.active.values())
        public(self.path,dict(series=SERIES,at=int(time.time()),phase=self.phase,stage=j,
               completed=self.completed,partial=work,planned=self.total,
               sizes=[self.first,*[sum(v) for v in SEATS[1:]]],
               failed=self.failed,active=list(self.active.values()),rows=self.rows))
        self.path.chmod(0o644)
        self.last=time.monotonic()

    def set_size(self,n=None):
        self.first=n
        self.total=None if n is None else sum(p*per_team(i) for i,p in
                    enumerate((n,*[sum(v) for v in SEATS[1:]])))

    def tick(self,k,g,step):
        with self.mutex:
            self.active[k]=dict(key=k,gen=g,action=step)
            if time.monotonic()-self.last>=10:
                self.publish()

    def finish(self,k,row):
        with self.mutex:
            self.active.pop(k,None)
            if row is None:
                self.failed+=1
            else:
                self.rows.append(row)
                self.completed+=per_team(self.stage)
            if time.monotonic()-self.last>2:
                self.publish()


def worker_engine(pool):
    # Use the original instrument for every party without Stellar jumps.
    name='bench7stellar' if stellar_jump(pool) else 'dpsbench120'
    if not hasattr(LOCAL,name):
        setattr(LOCAL,name,Bench('../'+name))
    return getattr(LOCAL,name)


def batch(root,i,keys,c,jobs,h,ex,phase):
    directory(root,i).mkdir(exist_ok=True)
    h.stage=i
    h.phase=phase
    h.publish()
    print('batch',phase,len(keys),per_team(i)*len(keys),flush=True)
    def run(k):
        bench=worker_engine(pool_for(k,c))
        row=simulate(root,i,jobs[k],c,bench,h.tick)
        row.update(audit=k in h.hold,why=h.motivation[k],ref=h.nominations.get(k,[]))
        return row
    work={ex.submit(run,k):k for k in keys}
    errors=[]
    for task in as_completed(work):
        k=work[task]
        try:
            row=task.result()
        except Exception as e:
            print('failure',k,repr(e),flush=True)
            traceback.print_exc()
            errors.append(k)
            row=None
        h.finish(k,row)
    h.publish()
    require(not errors,'incomplete stage '+str(errors))
    print('stage',phase,len(h.rows),h.completed,flush=True)


def main(src,root,folder,workers,through):
    data=kits()
    c=setup(data)
    root.mkdir(exist_ok=True)
    jobs,design=census(src,data,c)
    bind(root/'design.json',dict(**design,gold=GOLD,rounds=STAGES,screen=RACE,
                                 locks=LOCK,tests=VERIFY,seats=SEATS))
    print('bound',design['survey'],len(jobs),len(design['train']),len(design['audit']),flush=True)
    h=Heartbeat(folder)
    h.hold=set(design['audit'])
    h.motivation=dict(design['train'])
    h.set_size()
    with ThreadPoolExecutor(workers) as ex:
        batch(root,0,design['train'],c,jobs,h,ex,'training')
        h.phase='network'
        h.publish()
        referred=referrals(root,design,jobs,data)
        first=list(design['train'])+referred['extra']
        for k in referred['extra']:
            h.motivation[k]='随机留出' if k in h.hold else '额外提名'
            h.nominations[k]=[m for m,keys in referred['full'].items() if k in keys]
        bind(root/'gate0.json',first)
        h.set_size(len(first))
        print('referred',len(first),h.total,flush=True)
        if through=='train':
            return
        batch(root,0,referred['extra'],c,jobs,h,ex,'audit')
        current=first
        for i in (1,2):
            current=gate(locks(root,i-1,current),i)
            h.motivation=current
            bind(root/('gate'+str(i)+'.json'),current)
            print('gate',i,len(current),flush=True)
            if str(i-1)==through:
                return
            batch(root,i,current,c,jobs,h,ex,('expand','deep')[i-1])
    h.phase='done'
    require(h.completed==h.total and not h.active and not h.failed,'missing work')
    h.publish()
    print('done',len(h.rows),h.completed,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('source',type=Path)
    ap.add_argument('root',type=Path)
    ap.add_argument('--public',type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--through',choices=('train','0','1','2'),default='2')
    args=ap.parse_args()
    main(args.source,args.root,args.public,args.workers,args.through)
