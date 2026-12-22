"""Screen low-budget lineups, promote by simulation and audit real purchases."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..model import require
from . import party_value_floor as floor
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_value import GOLD,take,save
from .party_value_motion_run import Progress,batch,cached
from .party_value_policy import checksum,gate
from .party_value_report import verify_design
from .party_value_run import bind,key_paths,worker_engine,locks
from .party_value_search import wide_pool,STAGES,size
from .party_value_transfer import training
from .rules import Plan

FEED='kirara-autogold-floor-1.js'


def design(src,search,data,c):
    jobs,start,_,first=verify_design(src,search,data,c)
    donors={k:read(key_paths(search,0,k)[1]) for k in start['train']}
    library=training(donors,jobs,data)
    group=first
    for i in (1,2):
        group=gate(locks(search,i-1,group),i)
        require(read(search/f'gate{i}.json')==group,'failed to reproduce original gate')
    valid={k:floor.tiers(k,c) for k in sorted(jobs) if floor.tiers(k,c)}
    controls=sorted(set(group)&set(valid))
    refs={}
    for k in controls:
        lock=read(key_paths(search,2,k)[1])
        require(lock['stage']==2 and lock['key']==k and [t['g'] for t in lock['levels']]==list(GOLD)
                and all(len(t['locked'])==3 and t['locked'][0]==t['ranks'][0][0] for t in lock['levels']),
                'wrong original lock')
        refs[k]={t['g']:[Plan.decode(p) for p in t['locked']] for t in lock['levels']}
    counts=[sum(g in v for v in valid.values()) for g in floor.LOW]
    require(counts==[1176,2842] and len(group)==12,'changed roster')
    spec=dict(series=floor.SERIES,source=start['survey'],donors=checksum(donors),controls=controls,
              prices=valid,counts=counts,original=checksum(refs),quota=floor.SEATS,
              check=floor.SCREEN,race=floor.SCHEDULE,steps=STAGES,choice=floor.LOCK,
              test=floor.TEST,paid=floor.SCREEN_BUY)
    return spec,jobs,refs,library


def score(r):
    return {g:a['score'] for g,a in r['levels'].items()}


def new_gate(spec,prior,stage):
    chosen=floor.promote(prior,spec['controls'],stage)
    return dict(series=floor.SERIES,gate=stage,source=checksum(prior),members=chosen)


def expand(root,c,job,k,refs,stage,h):
    target=stage==3
    folder=root/('upper' if target else 'stage'+str(stage))
    low=take(root/'stage2'/(k+'.gz')) if target else None
    pool=wide_pool(k,c)
    screen=take(root/'screen'/(k+'.gz'))
    result=dict(key=k,series=floor.SERIES,stage=stage,levels={},spent=0,traces={})
    begin,end=(0,2) if target else (stage,stage)
    for g in GOLD if target else floor.tiers(k,c):
        path=folder/(k+'-'+str(g)+'.gz')
        def make():
            parent=take(root/('stage'+str(begin-1))/(k+'-'+str(g)+'.gz')) if begin else None
            start=None if parent else floor.warm_start(pool,k,g,job,screen,refs,low)
            def tick(gen):
                h.tick(k,g,f'{gen} / {STAGES[end]}')
            return floor.evolve(pool,worker_engine(pool),k,g,begin,end,start,parent,tick)
        if not path.exists():
            save(path,make())
        item=take(path)
        require(item['gen']==STAGES[end] and item['g']==g and
                len(item['hashes'])==STAGES[end]*floor.SCHEDULE[0][0],'mismatched saved population')
        result['levels'][str(g)]=item['choice']
        result['spent']+=floor.cost(begin,end)
        result['traces'][str(g)]=checksum(item)
    return result


def price_ladder(c,k,first,refs,high):
    return floor.policy(wide_pool(k,c),k,first[k],refs,high.get(k))


def ledger(spec,stages,upper,choices,tests):
    parts=dict(screen=sum(spec['counts'])*size(floor.SCREEN),
        low=sum(r['spent'] for group in stages for r in group.values()),
        high=sum(r['spent'] for r in upper.values()),
        purchase=sum(r['samples'] for r in choices.values()),
        test=sum(t['samples'] for t in tests.values()))
    return dict(**parts,total=sum(parts.values()))


class FloorProgress(Progress):
    def __init__(self,folder):
        super().__init__(None)
        self.path=folder/FEED if folder else None
        self.series=floor.SERIES
        if self.path and self.path.exists():
            require(read(self.path)[0]['series']==self.series,'unrelated floor feed')


def run(src,search,root,workers,web):
    data=kits()
    c=setup(data)
    spec,jobs,refs,library=design(src,search,data,c)
    root.mkdir(exist_ok=True)
    for name in ('screen','stage0','stage1','stage2','upper','buy','tests'):
        (root/name).mkdir(exist_ok=True)
    bind(root/'design.json',spec)
    bind(root/'anchors.json',refs)
    print('bound',spec['counts'],len(refs),sum(spec['counts'])*size(floor.SCREEN),flush=True)
    h=FloorProgress(web)
    with ThreadPoolExecutor(workers) as ex:
        def cached_group(folder,phase,keys,fn):
            return batch(ex,keys,lambda k:cached(root/folder,k,lambda:fn(k),floor.SERIES),h,phase)
        def survey(k):
            return score(cached(root/'screen',k,lambda:floor.screen(data,c,k,library,worker_engine),
                                floor.SERIES))
        prior=batch(ex,list(spec['prices']),survey,h,'screen')
        stages=[]
        for i,phase in enumerate(('short','extend','deep')):
            roster=bind(root/f'gate{i}.json',new_gate(spec,prior,i))
            keys=list(roster['members'])
            print('gate',i,len(keys),checksum(roster),flush=True)
            records=cached_group('stage'+str(i),phase,keys,
                        lambda k:expand(root,c,jobs[k],k,refs,i,h))
            prior={k:score(r) for k,r in records.items()}
            stages.append(records)
        more=[k for k in keys if k not in refs]
        high=cached_group('upper','upper',more,lambda k:expand(root,c,jobs[k],k,refs,3,h))
        plans={k:price_ladder(c,k,stages[-1],refs,high) for k in keys}
        bind(root/'prices.json',plans)
        def buy(k):
            pool=wide_pool(k,c)
            return floor.buy(pool,k,plans[k],worker_engine(pool))
        choices=cached_group('buy','buy',keys,buy)
        bind(root/'choices.json',{k:checksum(r) for k,r in choices.items()})
        print('frozen',len(plans),sum(r['samples'] for r in choices.values()),flush=True)
        def test(k):
            pool=wide_pool(k,c)
            return floor.measure(pool,k,plans[k],choices[k],worker_engine(pool))
        tests=cached_group('tests','verify',keys,test)
    budget=bind(root/'ledger.json',ledger(spec,stages,high,choices,tests))
    h.phase='done'
    h.publish(True)
    print('done',len(plans),len(more),budget['total'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','root'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=2)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    run(a.src,a.search,a.root,a.workers,a.public)
