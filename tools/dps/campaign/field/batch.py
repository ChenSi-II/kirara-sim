"""Finite, resumable parallel queues. Every point is an atomic private file."""
import argparse
import atexit
import base64
from dataclasses import replace
from concurrent.futures import ProcessPoolExecutor, FIRST_COMPLETED, wait
from hashlib import sha256
import json
from pathlib import Path
import time
import zlib

from ..live.bench import Bench, stable_seed
from ..live.rules import Plan
from ..model import require
from .pool import Library, DRIVERS, VERSION, read, save
from .race import BUDGETS, Race

LIB=BENCH=ARGS=None


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def init(args):
    global LIB, BENCH, ARGS
    ARGS=args
    LIB=Library(args.catalog)
    BENCH=Bench(args.binary)
    atexit.register(BENCH.close)


def location(root,key,g):
    return root/key/f'{g:02d}.json.gz'


def pack(job):
    """Keep only the current point's seed objects in the worker's heap."""
    if 'seeds' in job:
        raw=json.dumps(job.pop('seeds'),allow_nan=False,separators=(',',':')).encode()
        job['packedSeeds']=base64.b64encode(zlib.compress(raw,1)).decode('ascii')
    return job


def extract(job):
    if 'packedSeeds' in job:
        require('seeds' not in job,'ambiguous seed payload')
        return json.loads(zlib.decompress(base64.b64decode(job['packedSeeds'],validate=True)))
    return job.get('seeds',[])


def process(job):
    pool=LIB.party(tuple(job['names']))
    require(pool.team.key==job['key'],'roster and ID do not match')
    g=job['gold']
    path=location(ARGS.out,job['key'],g)
    if path.exists():
        return 0,0,0
    budget=BUDGETS[job.get('budget',ARGS.budget)]
    if 'grid' in job:
        require(budget==BUDGETS['grid'] and 0<job['grid']['total']<=6000,'wrong grid')
        budget=replace(budget,probes=max(budget.probes,job['grid']['total']+160))
    if 'connected' in job:
        require(budget.combine and 'grid' not in job and 0<job['connected']['total']<=8000 and
                sum(job['connected']['kinds'].values())==job['connected']['total'],'wrong connected search')
        budget=replace(budget,probes=max(budget.probes,job['connected']['total']+600))
    race=Race(pool,BENCH,g,ARGS.id,budget,namespace=ARGS.version,objective=job.get('objective','team'))
    result=race.run((Plan.decode(x) for x in extract(job)),keep=ARGS.keep,
                    protect=job.get('protect',3),retain=job.get('retain',False),
                    controls='grid' in job and g==4)
    if 'rehearsal' in job:
        require(budget.drills and result['seeds']<=budget.probes,'incomplete rehearsal')
        result['rehearsal']=job['rehearsal']
    if 'connected' in job:
        require(result['seeds']==job['connected']['total'] and result['combined']['tried']<=300,
                'wrong proposal count')
        result['connected']=job['connected']
    if 'grid' in job:
        require(result['seeds']==job['grid']['total']<=budget.probes and budget.drills,
                'missing grid choices')
        result['grid']=job['grid']
    save(path,result)
    return result['unique'],result['samples'],sum(result['errors'].values())


def run(args,jobs,task=process,extra=None):
    require(1<=args.workers<=64,'bad worker count')
    args.out.mkdir(exist_ok=True,parents=True)
    target=args.out/'manifest.json'
    meta=dict(id=args.id,version=args.version,preview='7.3.52',budget=args.budget,keep=args.keep,engine=digest(args.binary),
              catalog=digest(args.catalog),source=digest(args.source),jobs=len(jobs),extra=extra)
    if target.exists():
        require(meta==read(target),'queue mismatch, use a fresh output folder')
    save(target,meta)
    begin=time.monotonic()
    print('begin',meta,flush=True)
    queue=iter(jobs)
    pending=set()
    count=candidates=samples=errors=0
    pause=args.out/'pause'
    last=begin
    with ProcessPoolExecutor(args.workers,initializer=init,initargs=(args,)) as ex:
        while True:
            while len(pending)<args.workers*2 and not pause.exists():
                item=next(queue,None)
                if item is None:
                    break
                pending.add(ex.submit(task,item))
            if not pending:
                break
            done,pending=wait(pending,return_when=FIRST_COMPLETED)
            for f in done:
                c,n,e=f.result()
                count+=1
                candidates+=c
                samples+=n
                errors+=e
            now=time.monotonic()
            if now-last>20 or count<3 or count==len(jobs) or count%100==0:
                elapsed=now-begin
                print(count,'/',len(jobs),'plans',candidates,'samples',samples,
                      'rejected',errors,'time',round(elapsed,1),'rate',round(samples/max(elapsed,.01),1),flush=True)
                last=now
    print('paused' if pause.exists() else 'finished',count,candidates,samples,errors,flush=True)


def parse_levels(team,modes):
    low,high=team['low'],team['high']
    if modes==['all']:
        return list(range(low,high+1))
    return list(dict.fromkeys(low if m=='low' else high if m=='full' else int(m)
                for m in modes if m in ('low','full') or low<=int(m)<=high))


def items(doc,modes):
    if 'jobs' in doc:
        return doc['jobs']
    out=[]
    for key,team in doc['teams'].items():
        for g in parse_levels(team,modes):
            out.append(dict(names=team['names'],key=key,gold=g))
    return out


def cli(desc=__doc__):
    p=argparse.ArgumentParser(description=desc)
    for key in ('binary','catalog','source','out'):
        p.add_argument('--'+key,required=True,type=Path)
    p.add_argument('--id',required=True)
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--keep',type=int,default=6)
    p.add_argument('--budget',choices=BUDGETS,default='filter')
    p.add_argument('--version',default=VERSION)
    p.add_argument('--sample',type=int,default=0,help='trial run: take this many rosters per driver')
    p.add_argument('--levels',type=lambda a:a.split(','),default=['low','4','12','full'])
    return p


def main():
    args=cli().parse_args()
    data=read(args.source)
    jobs=items(data,args.levels)
    if args.sample:
        eligible=set()
        for k in DRIVERS:
            keys=[key for key,v in data['teams'].items() if v['names'][0]==k]
            keys.sort(key=lambda key:(min((e[-1] for e in data['teams'][key].get('evidence',[])),default=0),key))
            eligible.update(keys[:args.sample])
        jobs=[j for j in jobs if j['key'] in eligible]
    sequence=sorted(jobs,key=lambda j:stable_seed(args.id,j['key'],j['gold']))
    require(sequence and len({(j['key'],j['gold']) for j in sequence})==len(sequence),'bad or empty batch')
    run(args,sequence,extra=dict(levels=args.levels,sample=args.sample))


if __name__=='__main__':
    main()
