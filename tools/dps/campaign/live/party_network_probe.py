"""Independent evaluation of the first round in which the learned filter acts.

Both systems see the same parent and 1,024 proposals at this step. Isolate
the 96 slots assigned by the network. Lock the subset winner using only
the original four screening trials, then run fresh 128-trial common seeds
on all slots plus the parent. Do not feed results back into either search.
"""
from pathlib import Path
import argparse
import gzip
import json
from hashlib import sha256
from statistics import fmean,median

from ..model import require
from .engine import Bench,stable_seed
from .party_gear import setup
from .party_kits import kits
from .party_online import (PAIRS,EXTRA,MODES,SHARED,WIDTH,BUDGET,prepare,
                           team_pool,fingerprint,compile_plan)
from .party_deep import read
from .party_pilot import write
from .rules import Plan
from .run import encode

SERIES='yanfei-round-two-1'
N=128
CONFIRM=2048


def subset(root,k,c):
    path=root/(k+'-trace.gz')
    trace=json.loads(gzip.decompress(path.read_bytes()))['tracks']
    pool=prepare(team_pool(k,c))
    x,y=trace['direct'][1],trace['online'][0]
    common=x['choice']['digest']
    require(common==y['choice']['digest'] and x['plans'][:SHARED]==y['plans'][:SHARED],
            'inconsistent shared population')
    rows={}
    registry={}
    for mode,t in zip(MODES,(x,y)):
        ids=t['choice']['indices']
        race=dict(t['race'][0])
        require(len(ids)==len(race)==BUDGET[0][0] and ids[:SHARED]==list(range(SHARED)),
                'inconsistent screening')
        for j,(idx,p) in enumerate(zip(ids,t['plans'])):
            h=fingerprint(pool,Plan.decode(p))
            value=dict(plan=p,score=race[j],digest=h)
            require(idx<WIDTH and registry.setdefault(idx,value)==value,'same candidate, changed observation')
        selected=ids[SHARED:]
        pick=max(selected,key=lambda v:registry[v]['score'])
        rows[mode]=dict(ids=selected,winner=pick,protected=max([0,*selected],key=lambda v:registry[v]['score']))
    ids=sorted({0,*rows['direct']['ids'],*rows['online']['ids']})
    return pool,dict(key=k,series=SERIES,digest=common,choices=rows,
                     candidates={str(i):registry[i] for i in ids})


def seed(k,n):
    return stable_seed(SERIES,k,n)


def samples(phase):
    if phase==N:
        return 'screen'
    require(phase==CONFIRM,'bad sample size')
    return 'compare'


def evaluate(bench,task,pool,folder):
    k=task['key']
    lock=folder/(k+'-lock.json')
    if lock.is_file():
        require(read(lock)==task,'changed proposal ids')
    else:
        write(lock,task)
    tracked=task['candidates']
    winners=sorted({0,*[z['winner'] for z in task['choices'].values()]})
    record=dict(key=k,series=SERIES,lock=sha256(encode(task)).hexdigest())
    for n in (N,CONFIRM):
        chosen=sorted(map(int,tracked)) if n==N else winners
        s=seed(k,n)
        values={}
        for idx in chosen:
            p=Plan.decode(tracked[str(idx)]['plan'])
            raw=bench.run(compile_plan(pool,p,n),n,s,'vaporize',True)
            require(raw['trace']['particleCount']==19*n,'invalid particle stream')
            values[str(idx)]=raw['values']
        record[samples(n)]=dict(n=n,seed=s,values=values)
    p=folder/(k+'.gz')
    temp=p.with_suffix('.tmp')
    temp.write_bytes(gzip.compress(encode(record),compresslevel=3,mtime=0))
    temp.replace(p)
    print('checked',k,len(tracked),{idx:round(fmean(v)) for idx,v in values.items()},flush=True)


def main(source,folder):
    folder.mkdir(exist_ok=True)
    c=setup(kits())
    bench=Bench(Path('../dpsbench120'))
    try:
        for k in (*PAIRS,*EXTRA):
            pool,task=subset(source,k,c)
            path=folder/(k+'.gz')
            if path.exists():
                require(read(folder/(k+'-lock.json'))==task,'inconsistent restart')
                continue
            evaluate(bench,task,pool,folder)
        print('done',len(PAIRS)+len(EXTRA),flush=True)
    finally:
        bench.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('folder',type=Path)
    a=parser.parse_args()
    main(a.source,a.folder)
