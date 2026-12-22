"""Run the inventory-constrained roster search from sealed selection files."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..model import require
from . import party_value_swap as swap
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_value import GOLD,take
from .party_value_motion_run import Progress,batch,cached
from .party_value_policy import checksum,gate,SERIES as OPEN
from .party_value_report import verify_design
from .party_value_roster import prices
from .party_value_run import bind,key_paths,locks,worker_engine
from .party_value_search import size,wide_pool
from .rules import Plan

FEED='kirara-autogold-swap-1.js'


def design(src,search,data,c):
    jobs,origin,_,first=verify_design(src,search,data,c)
    for i in (1,2):
        first=gate(locks(search,i-1,first),i)
        require(first==read(search/f'gate{i}.json'),'different finalist group')
    refs={}
    scores={}
    for k in first:
        doc=read(key_paths(search,2,k)[1])
        require(doc['key']==k and doc['series']==OPEN and doc['stage']==2 and
                [x['g'] for x in doc['levels']]==list(GOLD) and all(
                    x['locked'][0]==x['ranks'][0][0] and len(x['locked'])==3 and
                    all(p in [v[0] for v in x['ranks']] for p in x['locked']) for x in doc['levels']),
                'wrong source plan')
        refs[k]={t['g']:[Plan.decode(p) for p in t['locked']] for t in doc['levels']}
        scores[k]={t['g']:t['ranks'][0][1] for t in doc['levels']}
    groups=swap.accounts(c,refs)
    eligible={}
    for i,group in groups.items():
        own=group['owned']
        group['lead']=min(group['keys'],key=lambda k:(-scores[k][own.cost],k))
        for g in (own.cost,own.cost+1):
            pool=[k for k in sorted(jobs) if prices(own,k,g,c)]
            require(set(group['keys'])<=set(pool),'missing source team')
            eligible[i+'-'+str(g)]=pool
    require(len(first)==12 and sum(len(v['keys']) for v in groups.values())==24,'wrong sources')
    spec=dict(series=swap.SERIES,survey=origin['survey'],inputs=checksum(refs),groups=groups,
              eligible=eligible,race=swap.RACE,deep=swap.DEEP,limits=swap.LIMITS,
              selection=swap.CHOICE,test=swap.VERIFY)
    return spec,jobs,refs


def decode(groups,ident):
    i,fee,team,*_=ident.split('-')
    return groups[i],int(fee),team


def screen_ids(spec):
    return [prefix+'-'+k for prefix,keys in spec['eligible'].items() for k in keys]


def decisions(spec,screen):
    groups=spec['groups']
    result={}
    for prefix,keys in spec['eligible'].items():
        i,g=prefix.split('-')
        group=groups[i]
        keep={k:screen[prefix+'-'+k] for k in keys}
        result[prefix]=swap.nominate(group['keys'],keep,group['owned'],int(g))
    return dict(series=swap.SERIES,ref=checksum(screen),batches=result)


def shortlist_ids(nomination):
    return [prefix+'-'+k for prefix,j in nomination['batches'].items() for k in j['selected']]


def selection(spec,refs,decisions_,locked,c):
    result={}
    for i,group in spec['groups'].items():
        g=group['owned'].cost
        parts=[]
        for prefix in (i+'-'+str(g),i+'-'+str(g+1)):
            parts.append({k:locked[prefix+'-'+k] for k in decisions_['batches'][prefix]['selected']})
        result[i]=swap.select(group,parts,refs,c)
    return result


def trials(sealed):
    return {f"{i}-{t['g']}-{t['team']}-{h}":t
            for i,r in sealed.items() for h,t in r['tasks'].items()}


def ledger(screen,locked,checks):
    data=dict(audition=len(screen)*size(swap.RACE),
              selection=sum(sum(x['counts'].values()) for x in locked.values()),
              verification=len(checks)*swap.VERIFY)
    return dict(**data,total=sum(data.values()))


class SwapProgress(Progress):
    def __init__(self,folder):
        super().__init__(None)
        self.path=folder/FEED if folder else None
        self.series=swap.SERIES
        if self.path and self.path.exists():
            require(read(self.path)[0]['series']==self.series,'unrelated swap feed')

    def tick(self,k,g,action):
        with self.lock:
            i,fee,team,*_=k.split('-')
            self.active[k]=dict(key=team,g=int(fee),account=int(i),action=action)
            self.publish()


def run(src,search,root,workers,web):
    data=kits()
    c=setup(data)
    spec,jobs,refs=design(src,search,data,c)
    groups=spec['groups']
    root.mkdir(exist_ok=True)
    for name in ('screen','deep','tests'):
        (root/name).mkdir(exist_ok=True)
    bind(root/'design.json',spec)
    bind(root/'sources.json',refs)
    ids=screen_ids(spec)
    print('bound',len(groups),len(ids),len(ids)*size(swap.RACE),flush=True)
    h=SwapProgress(web)
    with ThreadPoolExecutor(workers) as ex:
        def observe(ident):
            group,g,k=decode(groups,ident)
            own=group['owned']
            lead=group['lead']
            def make():
                r=swap.shortlist(data,c,jobs[k],own,g,lead,refs[lead][own.cost][0],worker_engine)
                return dict(key=ident,series=swap.SERIES,**r)
            row=cached(root/'screen',ident,make,swap.SERIES)
            return dict(scores=row['scores'],stamp=checksum(row))
        screen=batch(ex,ids,observe,h,'screen')
        nomination=bind(root/'gate.json',decisions(spec,screen))
        selected=shortlist_ids(nomination)
        print('nominated',len(selected),checksum(nomination),flush=True)

        def deepen(ident):
            group,g,k=decode(groups,ident)
            pool=wide_pool(k,c)
            leader=take(root/'screen'/(ident+'.gz'))
            def make():
                r=swap.optimize(pool,k,group['owned'],g,leader,refs,worker_engine(pool))
                return dict(key=ident,series=swap.SERIES,**r)
            r=cached(root/'deep',ident,make,swap.SERIES)
            require(r['ref']==screen[ident]['stamp'],'changed warm start')
            return r
        locked=batch(ex,selected,deepen,h,'tune')
        sealed=bind(root/'choices.json',selection(spec,refs,nomination,locked,c))
        work=trials(sealed)
        print('frozen',len(work),checksum(sealed),flush=True)

        def test(ident):
            group,g,k=decode(groups,ident)
            stamp=ident.split('-')[-1]
            def make():
                r=swap.verify(c,group['owned'],stamp,work[ident],worker_engine)
                return dict(key=ident,series=swap.SERIES,result=r)
            measured=cached(root/'tests',ident,make,swap.SERIES)['result']
            require(measured['digest']==stamp and len(measured['values'])==swap.VERIFY,
                    'incomplete swap verification')
            return measured['dps']
        checks=batch(ex,list(work),test,h,'verify')
    cost=bind(root/'ledger.json',ledger(screen,locked,checks))
    h.phase='done'
    h.publish(True)
    print('done',len(groups),len(selected),len(checks),cost['total'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','root'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--workers',type=int,default=1,choices=(1,2,3))
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    run(a.src,a.search,a.root,a.workers,a.public)
