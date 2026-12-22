"""Run on the first-wave finalists and separate second-wave recipients."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..model import require
from . import party_value_direct as direct
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_value import take,save
from .party_value_motion_run import Progress,batch,cached
from .party_value_policy import checksum
from .party_value_report import verify_design
from .party_value_run import key_paths,worker_engine,bind
from .party_value_search import wide_pool
from .rules import Plan

FEED='kirara-autogold-direct-1.js'


def design(src,search,relay,data,c):
    _,first,_,initial=verify_design(src,search,data,c)
    final=read(search/'gate2.json')
    wave=read(relay/'gate0.json')
    require(set(wave)==set(read(relay/'nominees.json')['first']) and
            set(final)<=set(read(search/'gate1.json')) and
            read(relay/'design.json')['survey']==first['survey'],'mismatched cohorts')
    split=direct.split(initial,first['audit'],wave,final)
    train=split['training']
    targets=sum(split['groups'].values(),[])
    bases={}
    count={}
    for k in train+targets:
        folder=relay if k in wave else search
        stage=2 if k in final else 0
        lock=read(key_paths(folder,stage,k)[1])
        bases[k]=direct.anchors(k,lock,stage)
        pool=wide_pool(k,c)
        count[k]=[len(direct.menu(pool,Plan.decode(p),g)) for g,p in enumerate(bases[k],3)]
    expense=dict(training=sum(2+sum(count[k]) for k in train)*direct.PROBE,
        telemetry=len(targets)*2*direct.PROBE,screen=sum(sum(count[k]) for k in targets)*direct.SCREEN,
        race=len(targets)*2*direct.WIDTH*direct.SCREEN)
    spec=dict(series=direct.SERIES,survey=first['survey'],**split,source=checksum(bases),
              counts=count,costs=expense,probe=direct.PROBE,width=direct.WIDTH,first=direct.FIRST,
              screen=direct.SCREEN,test=direct.VERIFY,methods=list(direct.ALL))
    return spec,bases,targets


def fit(root,spec,data,c,bases,probes,allow=False):
    keys=spec['training']
    require(set(keys).isdisjoint(sum(spec['groups'].values(),[])),'leaked purchase target')
    header,rows=direct.examples(data,c,{k:bases[k] for k in keys},{k:probes[k] for k in keys})
    path=root/'model.gz'
    if allow and not path.exists():
        save(path,direct.train(header,rows))
    model=take(path)
    require(model['header']==header and len(model['nets'])==direct.MODELS and
            all(len(w)==len(y)==12 and all(len(v)==len(header['schema']) for v in w)
                for w,y in model['nets']),'unrecognized direct model')
    return model


def freeze(data,c,spec,bases,probes,model):
    targets=sum(spec['groups'].values(),[])
    slates={k:direct.forecast(data,c,k,bases[k],probes[k],model) for k in targets}
    return dict(series=direct.SERIES,model=checksum(model),inputs=checksum(spec),
                probes=checksum({k:checksum(probes[k]) for k in sorted(probes)}),slates=slates)


class DirectProgress(Progress):
    def __init__(self,folder):
        super().__init__(None)
        self.path=folder/FEED if folder else None
        self.series=direct.SERIES
        if self.path and self.path.exists():
            require(read(self.path)[0]['series']==direct.SERIES,'unrelated direct feed')


def run(src,search,relay,root,workers,web):
    data=kits()
    c=setup(data)
    spec,bases,targets=design(src,search,relay,data,c)
    root.mkdir(exist_ok=True)
    for name in ('probes','locks','tests'):
        (root/name).mkdir(exist_ok=True)
    bind(root/'design.json',spec)
    bind(root/'anchors.json',bases)
    print('bound',len(spec['training']),len(targets),spec['costs'],flush=True)
    h=DirectProgress(web)
    with ThreadPoolExecutor(workers) as ex:
        def observe(k):
            return cached(root/'probes',k,lambda:direct.collect(c,k,bases[k],k in spec['training'],
                        worker_engine(wide_pool(k,c))),series=direct.SERIES)
        probes=batch(ex,list(bases),observe,h,'measure')
        h.stage('fit',direct.MODELS)
        model=fit(root,spec,data,c,bases,probes,True)
        sealed=bind(root/'slates.json',freeze(data,c,spec,bases,probes,model))
        print('frozen',len(targets),model['header']['count'],checksum(sealed),flush=True)
        def choose(k):
            pool=wide_pool(k,c)
            choices=sealed['slates'][k]
            def make():
                bench=worker_engine(pool)
                return dict(key=k,series=direct.SERIES,
                    levels=[direct.select(pool,Plan.decode(p),a,bench) for p,a in zip(bases[k],choices)])
            r=cached(root/'locks',k,make,series=direct.SERIES)
            require(len(r['levels'])==2 and all(
                direct.choose(a,z['full'],z['fast'],z['exam'])==z for a,z in zip(choices,r['levels'])),
                'changed direct selection')
            return r
        locked=batch(ex,targets,choose,h,'choose')
        bind(root/'chosen.json',{k:checksum(locked[k]) for k in targets})
        def confirm(k):
            pool=wide_pool(k,c)
            def make():
                bench=worker_engine(pool)
                return dict(key=k,series=direct.SERIES,ref=checksum(locked[k]),
                        levels=[direct.test(pool,Plan.decode(p),a,z,bench)
                          for p,a,z in zip(bases[k],sealed['slates'][k],locked[k]['levels'])])
            r=cached(root/'tests',k,make,series=direct.SERIES)
            require(r['ref']==checksum(locked[k]) and len(r['levels'])==2,'mismatched tests')
            return direct.VERIFY*sum(len(t['rows']) for t in r['levels'])
        verified=batch(ex,targets,confirm,h,'verify')
    count=sum(verified.values())
    total=count+sum(spec['costs'].values())
    bind(root/'ledger.json',dict(**spec['costs'],verified=count,total=total))
    h.phase='done'
    h.publish(True)
    print('done',len(targets),count,total,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','relay','root'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    run(a.src,a.search,a.relay,a.root,a.workers,a.public)
