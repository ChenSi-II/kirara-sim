"""Two extra, pre-specified paired restarts of the seven Yanfei + Nicole teams."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
import time

from ..model import require
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_pilot import init, write
from .party_scale import PAIRS, STAGES, VERSION, WIDTH, run
from .run import public

REPEATS=(2,3)
SERIES='replicated-four-yanfei-v1'


def version(rep):
    require(rep in (1,*REPEATS),'unknown repetition')
    return VERSION if rep==1 else VERSION+'-restart-'+str(rep)


def progress(root,folder,mode):
    lock=Lock()
    dest=folder/f'kirara-scale-repeats-{mode}.js' if folder else None
    if dest and dest.exists():
        require(read(dest)[0]['series']==SERIES,'different public file')

    def update():
        if dest is None:
            return
        with lock:
            rows=[]
            for rep in REPEATS:
                for key in PAIRS:
                    sub=root/str(rep)
                    doc=sub/(key+'.json')
                    step=sub/(key+'-progress.json')
                    if doc.is_file():
                        job=read(doc)
                        require(job['key']==key and job['version']==version(rep) and
                                job['history']==(mode=='early'),'wrong team')
                        rows.append(dict(key=key,run=rep,gen=64,done=True,samples=sum(job['samples'].values()),
                                         dps=[job['results'][str(m)]['dps'] for m in STAGES]))
                    elif step.is_file():
                        job=read(step)
                        rows.append(dict(key=key,run=rep,gen=job['gen'],done=False,samples=job['samples']))
                    else:
                        rows.append(dict(key=key,run=rep,gen=0,done=False,samples=0))
            public(dest,dict(series=SERIES,arm=mode,at=int(time.time()),teams=rows))
            dest.chmod(0o644)
    return update


def main(out,source,folder,workers):
    c=setup(kits())
    stock=read(source) if source else {}
    if source:
        require(set(stock)==set(PAIRS) and all(set(r)=={'plan','digest'} for r in stock.values()),
                'only the earliest script is allowed')
    mode='early' if source else 'cold'
    tasks=[]
    for rep in REPEATS:
        sub=out/str(rep)
        sub.mkdir(parents=True,exist_ok=True)
        info=dict(version=version(rep),keys=list(PAIRS),stages=list(STAGES),width=WIDTH,history=bool(source))
        if (sub/'spec.json').exists():
            require(info==read(sub/'spec.json'),'unrelated repetition')
        else:
            write(sub/'spec.json',info)
        tasks.extend((rep,k) for k in PAIRS)
    update=progress(out,folder,mode)
    update()

    def work(task):
        rep,k=task
        path=out/str(rep)
        file=path/(k+'.json')
        if not file.exists():
            print('starting',mode,rep,k,flush=True)
            run(k,path,stock.get(k),update,version(rep))
        item=read(file)
        require((item['version'],item['key'],item['history'])==(version(rep),k,bool(source)),'bad restart')
        result=[item['results'][str(m)]['dps'] for m in STAGES]
        print('finished',mode,rep,k,result,flush=True)
        return result

    with ThreadPoolExecutor(workers,initializer=init,initargs=(c,Path('../dpsbench120'))) as ex:
        completed=list(ex.map(work,tasks))
    require(len(completed)==len(PAIRS)*len(REPEATS),'incomplete replication')
    print('done',mode,len(completed),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--early',type=Path)
    parser.add_argument('--public',type=Path)
    parser.add_argument('--workers',type=int,choices=(1,2,3),default=2)
    args=parser.parse_args()
    main(args.out,args.early,args.public,args.workers)
