"""Matched four-gold joint search with the Yanfei decoder capped at two motifs.

Reuse the first cold run and its two reruns as the unrestricted arm. This
process has no access to their scores, seeds other than the experiment id,
old proposals, or equipment. A deterministic adapter before deduplication
restricts the representations that can survive. The parent distribution and
number of proposals before deduplication may therefore differ between arms.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from threading import Lock
import time

from ..model import require
from .duet import chain
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_pilot import init, write
from .party_repeat import REPEATS,version
from .party_scale import PAIRS,EXTRA,STAGES,WIDTH,run
from .run import public

SERIES='yanfei-two-motifs-1'
FILE='kirara-scale-cap-1.js'
# For each extended phrase 16..31, retain a similar basic attack count,
# cancel, seal or aura condition from the original input library.
BASIC=(*range(16),1,7,5,9,15,11,14,14,3,4,5,3,3,3,4,9)
# EZ, EAZ, E2AZ, AEZ, delayed normal on dry target, wait for aura, EAZ-dash.
AT_END=((1,2,8,11,12,10,2),(16,17,19,11,18,21,17))


@lru_cache(maxsize=16384)
def compact(r):
    """Keep the full support block and minimize mismatched charge positions.

    Both groups have length 1..5. At equal edit counts prefer the proposed
    second E boundary, then balanced groups. Tie breaks never use DPS.
    """
    if len(r) in (6,14):
        return r
    require(18<=len(r)<=26,'unexpected chain length')
    c=tuple(BASIC[i] for i in chain(r))
    n=len(c)
    mid=r[14] if r[11] and 0<r[14]<n else n/2
    def split(i):
        a,b=c[:i],c[i:]
        left=max(a,key=a.count)
        right=max(b,key=b.count)
        return (n-a.count(left)-b.count(right),abs(i-mid),abs(i*2-n),i,left,right)
    _,_,_,i,a,b=min(split(i) for i in range(max(1,n-5),min(5,n-1)+1))
    start=r[6]&7
    if r[8] in (2,3):
        start=15 if start&2 else 14
    end=0
    if r[11]:
        kind=(r[11]-1)%7
        if 0<r[14]<n and abs(r[14]-i)<=1:
            end=4 if kind in (0,3) else 5
        else:
            end=AT_END[int(r[11]>7)][kind]
    return (*r[:6],start,a,i-1,b,n-i-1,end,*r[12:14])


def restrict(p):
    return p if len(p.rotation)<=14 else p._replace(rotation=compact(p.rotation))


def tasks():
    return tuple((i,k) for i in (1,*REPEATS) for k in (PAIRS+EXTRA if i==1 else PAIRS))


def spec():
    return dict(policy=SERIES,width=WIDTH,marks=list(STAGES),
                jobs=[[i,k,version(i)] for i,k in tasks()])


def restricted(item,i,k):
    require(item['version']==version(i) and not item['history'] and item['key']==k,'wrong search')
    require(len(item['path'])==STAGES[-1] and all(
        set(row['fields'])<={'6','14'} and sum(row['fields'].values())==WIDTH for row in item['path']),
        'uncapped proposals')
    require(all(len(row['plan'][1]) in (6,14) for row in item['results'].values()) and
            all(len(p[1]) in (6,14) for lock in item['locks'] for p,_ in lock['ranking']),
            'uncapped lock')


def progress(root,folder):
    guard=Lock()
    dest=folder/FILE if folder else None
    if dest and dest.exists():
        require(read(dest)[0]['series']==SERIES,'wrong public file')

    def update():
        if not dest:
            return
        with guard:
            rows=[]
            for i,k in tasks():
                path=root/str(i)
                file=path/(k+'.json')
                status=path/(k+'-progress.json')
                if file.is_file():
                    r=read(file)
                    restricted(r,i,k)
                    rows.append(dict(key=k,run=i,gen=STAGES[-1],done=True,samples=sum(r['samples'].values()),
                                     dps=[r['results'][str(j)]['dps'] for j in STAGES]))
                elif status.is_file():
                    r=read(status)
                    rows.append(dict(key=k,run=i,gen=r['gen'],done=False,samples=r['samples']))
                else:
                    rows.append(dict(key=k,run=i,gen=0,done=False,samples=0))
            public(dest,dict(series=SERIES,at=int(time.time()),teams=rows))
            dest.chmod(0o644)
    return update


def main(out,folder,workers):
    c=setup(kits())
    out.mkdir(exist_ok=True)
    path=out/'spec.json'
    if path.exists():
        require(read(path)==spec(),'inconsistent restriction')
    else:
        write(path,spec())
    for rep in (1,*REPEATS):
        (out/str(rep)).mkdir(exist_ok=True)
    update=progress(out,folder)
    update()

    def simulate(task):
        i,k=task
        sub=out/str(i)
        dest=sub/(k+'.json')
        if not dest.is_file():
            print('starting',i,k,flush=True)
            run(k,sub,None,update,version(i),project=restrict)
        item=read(dest)
        restricted(item,i,k)
        print('confirmed',i,k,[item['results'][str(j)]['dps'] for j in STAGES],flush=True)
        return k

    with ThreadPoolExecutor(workers,initializer=init,initargs=(c,Path('../dpsbench120'))) as ex:
        done=list(ex.map(simulate,tasks()))
    require(len(done)==len(tasks()),'incomplete')
    print('done',len(done),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--public',type=Path)
    parser.add_argument('--workers',type=int,choices=(1,2,3),default=2)
    args=parser.parse_args()
    main(args.out,args.public,args.workers)
