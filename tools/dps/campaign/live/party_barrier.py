"""Independent replication of the entire seven-switch experiment.

The four top cells from the exploratory 512-run matrix, and both choices of
driver rolls on the original configuration, get a separate precision test.
Do not use either set of validation samples to choose the next strategy.
"""
import gzip
from hashlib import sha256
import heapq
import json
from math import comb
from pathlib import Path
import sys
import time

from ..model import require
from .engine import stable_seed
from .party_gap import ALL, NAMES, N, bench_one
from .party_gap_report import check, delta
from .party_pilot import init, LOCAL, write

INPUT='04d1f7e95c3af68cd533fa5a4689ef800b270ad5496eb80722a68a64b616e8bc'
VERSION='lily-neighborhood-replay-1'
FIXED=(0,1,124,125,126,127)
MATRIX=2048
PRECISION=8192


def barrier(values,goal=ALL):
    """Highest minimum score achievable along any one-switch path to goal."""
    require(len(values)==ALL+1,'incomplete graph')
    best={0:values[0]}
    paths={0:[0]}
    queue=[(-values[0],0)]
    while queue:
        score,key=heapq.heappop(queue)
        if -score<best[key]:
            continue
        if key==goal:
            return dict(floor=round(-score),loss=round(values[0]+score),path=paths[key])
        for i in range(len(NAMES)):
            neighbor=key^(1<<i)
            lower=min(-score,values[neighbor])
            if neighbor not in best or lower>best[neighbor]:
                best[neighbor]=lower
                paths[neighbor]=paths[key]+[neighbor]
                heapq.heappush(queue,(-lower,neighbor))
    raise ValueError('disconnected graph')


def summarize(rows):
    require([r['mask'] for r in rows]==list(range(ALL+1)),'missing cell')
    values=[r['mean'] for r in rows]
    bins=[]
    for d in range(len(NAMES)+1):
        ids=[i for i in range(ALL+1) if i.bit_count()==d]
        best=max(ids,key=values.__getitem__)
        require(len(ids)==comb(len(NAMES),d),'bad bin')
        bins.append(dict(size=len(ids),above=sum(values[i]>values[0] for i in ids),best=best,
                         score=round(values[best]),change=delta(rows[best],rows[0])))
    return dict(bins=bins,barrier=barrier(values),
                high=[i for i,x in enumerate(values) if x>250000],
                differences=[delta(r,rows[0]) for r in rows])


def load_matrix(file):
    content=file.read_bytes()
    require(sha256(content).hexdigest()==INPUT,'unlocked source')
    return json.loads(gzip.decompress(content))['rows'][:ALL+1]


def replay(src,out):
    base=load_matrix(src)
    out.mkdir(exist_ok=True)
    init(None,Path('../dpsbench120'))
    start=time.monotonic()
    def run(i,n):
        a=base[i]
        cfg=a['config'].replace(f'iteration={N} ',f'iteration={n} ')
        require(a['mask']==i and cfg!=a['config'],'incorrect schedule')
        seed=stable_seed(VERSION,n)
        name=out/f'{n}-{i}.gz'
        if not name.exists():
            r=bench_one((i,cfg,n,seed))
            tmp=name.with_suffix('.tmp')
            tmp.write_bytes(gzip.compress(json.dumps(r,separators=(',',':')).encode(),mtime=0))
            tmp.replace(name)
        r=json.loads(gzip.decompress(name.read_bytes()))
        require(r['mask']==i and r['n']==n and r['seed']==seed and r['config']==cfg,'unrelated cache')
        check(r)
        return r

    try:
        full=[]
        order=sorted(range(ALL+1),key=lambda m:(m.bit_count(),m))
        for j,i in enumerate(order,1):
            full.append(run(i,MATRIX))
            if j in (1,8,29,64,128) or j%16==0:
                print('matrix',j,round(time.monotonic()-start),flush=True)
        full.sort(key=lambda r:r['mask'])
        info=summarize(full)
        print('neighborhood',info['bins'],info['barrier'],info['high'],flush=True)
        tight=[]
        for i in FIXED:
            tight.append(run(i,PRECISION))
            print('precision',i,round(tight[-1]['mean'],3),round(time.monotonic()-start),flush=True)
        def summary(x):
            return {k:v for k,v in x.items() if k not in ('config','values')}
        result=dict(version=VERSION,source=INPUT,cell=[summary(x) for x in full],matrix=info,
                    extra=[summary(x) for x in tight],vsOld=[delta(r,tight[-1]) for r in tight],
                    vsFirst=[delta(r,tight[0]) for r in tight],
                    seconds=round(time.monotonic()-start,2))
        write(out/'result.json',result)
        print('verified',result['vsOld'],result['vsFirst'][1],flush=True)
    finally:
        LOCAL.bench.close()


if __name__=='__main__':
    replay(Path(sys.argv[1]),Path(sys.argv[2]))
