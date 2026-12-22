"""Replay an energy sweep and inspect field visits. No offer or selection output."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
import os
from pathlib import Path
from statistics import fmean
import subprocess

from ..model import require, ROLL
from .audit import read_checkpoint
from .controls import contrast
from .discover import digest, inflate
from .duet_search import store
from .engine import Bench, SEED_SPACE
from .perception import offset, token
from .run import encode, load_latest

VERSION='profile-timing-1'


def observe(sensor,script,n,seed):
    q=dict(config=script,n=n,seed=seed,goal='vaporize',timing=True,detail=True)
    env=dict(os.environ,GOMAXPROCS='1',GOMEMLIMIT='192MiB')
    row=json.loads(subprocess.check_output([str(sensor.resolve())],env=env,input=encode(q)+b'\n'))
    require('windows' in row and len(row['windows'])==n,'missing timing')
    times=row['windows']
    all_visits=[v for x in times for v in x]
    require(sum(len(v['bursts'] or ()) for v in all_visits)==row['members'][0]['bursts'] and
            sum(len(v['skills'] or ()) for v in all_visits)==row['members'][0]['skills'] and
            sum(v['hits'] for v in all_visits)==row['hits'] and
            sum(v['vapes'] for v in all_visits)==row['success'] and
            math.isclose(sum(v['damage'] for v in all_visits),row['members'][0]['damage'],rel_tol=1e-10),
            'timing mismatch')
    return row


def summarize(data):
    def average(xs):
        return round(fmean(xs),4)
    visits=[[v for v in sample if v['start']>=0] for sample in data['windows']]
    qs=[[f for v in row for f in (v['bursts'] or ())] for row in visits]
    qtimes=[]
    for i in range(max(map(len,qs))):
        ts=[row[i] for row in qs if len(row)>i]
        qtimes.append([len(ts),average(t/60 for t in ts)])
    def order(v):
        actions=[(t,'E') for t in v['skills'] or ()]+[(t,'Q') for t in v['bursts'] or ()]
        return ''.join(a for t,a in sorted(actions)) or '-'
    segments=[]
    for i in range(max(map(len,visits))):
        rows=[row[i] for row in visits if len(row)>i]
        orders=Counter(order(v) for v in rows)
        segments.append(dict(n=len(rows),start=average(v['start']/60 for v in rows),
                             energy=average(v['energy'] for v in rows),
                             dps=round(sum(v['damage'] for v in rows)/(120*len(visits)),2),
                             orders=dict(sorted(orders.items()))))
    totals={k:average(sum(v[k] for v in row) for row in visits)
            for k in ('charges','hits','normals','during','song','overlap','vapes')}
    tr=data['trace']['yanfei']
    return dict(qtimes=qtimes,segments=segments,**totals,
                q=round(tr['bursts']/data['n'],5),double=round(tr['doubleHit']/data['n'],5),
                sources={k:round(v/(120*data['n']),3) for k,v in data['members'][0]['sources'].items()})


def scripts(reference):
    # The recorded axis can optionally cast skill before burst when 25
    # or fewer energy units are missing. Factor out just that branch.
    needle='.yanfei.energy + 25 >= .yanfei.energymax'
    require(reference.count(needle)==1,'not the recorded fallback branch')
    for rolls in (-2,-1,0,1,2,3,4,5,6):
        src=offset(reference,'yanfei','er',rolls*ROLL['er']) if rolls else reference
        yield 'original',rolls,src
        if rolls in (-2,0,1):
            # The threshold cannot be met while below full energy.
            yield 'noFallback',rolls,src.replace(needle,'.yanfei.energy > .yanfei.energymax')


def main(args):
    meta=load_latest(args.root/'manifest.json')
    require(meta['engine']==digest(args.binary) and meta['seedSpace']==SEED_SPACE,'wrong engine')
    rec=read_checkpoint(args.root,'oracle',12,2)
    d=rec['detail']
    cfg=d['script']
    n=d['n']
    seed=d['scenes'][0]['seed']
    require(n==512 and d['members'][0]['rolls']['er']==2,'wrong illustration')
    args.out.mkdir(exist_ok=True,parents=True,mode=0o700)
    def one(row):
        label,rolls,script=row
        file=args.out/f'{label}-{rolls+2}.gz'
        identity=dict(engine=meta['engine'],sensor=digest(args.sensor),version=VERSION,
                      n=n,seed=seed,script=token(script),label=label,rolls=rolls+2)
        if file.is_file():
            data=inflate(file)
            require(data['config']==identity,'timing conditions changed')
        else:
            raw=observe(args.sensor,script,n,seed)
            bench=Bench(args.binary)
            try:
                check=bench.run(script,n,seed,'vaporize',True)
            finally:
                bench.close()
            require({k:v for k,v in raw.items() if k!='windows'}==check,'timing changed result')
            data=dict(config=identity,raw=raw)
            store(file,data)
        body=summarize(data['raw'])
        pair=contrast(rec['values'][0],data['raw']['values'])
        if not rolls and label=='original':
            require(pair['delta']==pair['half']==0,'baseline replay failed')
        print(label,rolls+2,pair,body['qtimes'],body['double'],body['overlap'],
              [x['orders'] for x in body['segments']],flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as w:
        list(w.map(one,scripts(cfg)))
    print('timing verified',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--binary',required=True,type=Path)
    p.add_argument('--sensor',required=True,type=Path)
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    main(p.parse_args())
