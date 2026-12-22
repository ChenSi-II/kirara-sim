"""Reconstruct all stat additions, fixed-count transfers and their independent results."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
import zipfile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_search import file_at,targets,work_at
from .engine import Bench
from .export import zip_write
from .network import NICOLE
from .perception import compact,token
from .roster import BY_KEY
from .rules import DURATION,render
from .run import atomic,encode,load_latest
from .stat_impact import arguments,config,evidence,N,setup

DEST='kirara-120-c1-axes.js'


def summarize(points):
    result={}
    for key in ('add','swap'):
        rs=[p['observed'][p['combined'][key]] for p in points if p['combined'][key] is not None]
        if not rs:
            result[key]=None
            continue
        tags=Counter('up' if x['delta']>x['half'] else 'down' if x['delta']<-x['half'] else 'uncertain'
                     for x in rs)
        result[key]=dict(count=len(rs),median=median(x['ratio'] for x in rs),
                         **{k:tags[k] for k in ('up','down','uncertain')})
    return result


def audit_one(a,pool,g,bench,lines):
    k=pool.team.key
    plans,scripts,base=setup(a,pool,g)
    result=inflate(file_at(a.out,k,g))
    progress=load_latest(work_at(a.out,k,g))
    require(all(base[key]==result[key] for key in base) and
            progress['mode']=='done' and progress['samples']==base['samples'] and
            len(result['results'])==len(plans) and evidence(result['results'])==result['observed'],
            'changed experiment or evidence')
    for i,(p,script,r) in enumerate(zip(plans,scripts,result['results'])):
        if bench is not None:
            text=render(p,pool.team,DURATION,a.replay)
            raw=bench.run(text,a.replay,base['seed'],pool.team.goal,True)
            require(raw['trace']['particleCount']==a.replay*19 and
                    raw['values']==r['values'][:a.replay],'wrong stat replay')
            if a.replay==N:
                require(compact(raw)==r,'not the same per-member totals')
        lines.append(encode(dict(team=k,gold=g,index=i,config=script,goal=pool.team.goal,detail=True,
                                 n=N,seed=base['seed'],values=r['values'])))
    # Hash the exact 512-run config that the original profile displays.
    base['locked']=token(render(plans[0],pool.team,DURATION,512))
    base.update(observed=result['observed'],at=result['at'])
    return base


def collect(a):
    header=config(a)
    require(load_latest(a.out/'settings.json')==header and 4<=a.replay<=N,'bad source')
    require(set(a.teams.split(','))==NICOLE and a.gold is None,'all rosters required')
    catalog=read_catalog()
    pools={k:Pool(BY_KEY[k],catalog) for k in NICOLE}
    lines=[]
    points=[]
    bench=Bench(a.binary) if not a.public else None
    try:
        for k,g in sorted(targets(a)):
            p=audit_one(a,pools[k],g,bench,lines)
            points.append(p)
            if len(points)%25==0:
                print(len(points),'checked',flush=True)
    finally:
        if bench:
            bench.close()
    require(len(points)==225 and len(lines)*N==sum(p['samples'] for p in points),'not complete')
    data=dict(**header,points=points,samples=len(lines)*N,summary=summarize(points),
              at=max(p['at'] for p in points),replayed=a.replay)
    public=encode([data])
    body=encode(data)
    table=b'\n'.join(lines)+b'\n'
    if not a.public:
        require(not a.archive.exists(),'prior release')
        with zipfile.ZipFile(a.archive,'x') as z:
            zip_write(z,'axes.json',body)
            zip_write(z,'replay.jsonl',table)
            for p in points:
                k,g=p['team'],p['gold']
                zip_write(z,f'trials/{k}/{g:02d}.gz',file_at(a.out,k,g).read_bytes())
    else:
        require(a.sha256==sha256(public).hexdigest() and digest(a.archive)==a.check,'source changed')
        with zipfile.ZipFile(a.archive) as z:
            require(z.testzip() is None and z.read('axes.json')==body and z.read('replay.jsonl')==table and
                    all(z.read(f'trials/{k}/{g:02d}.gz')==file_at(a.out,k,g).read_bytes()
                        for k,g in targets(a)),'evidence mismatch')
        dest=a.public/DEST
        require(not dest.exists() or digest(dest)==a.sha256,'unexpected existing study')
        atomic(dest,public)
        dest.chmod(0o644)
        require(digest(dest)==a.sha256,'asset hash mismatch')
    print('summary',data['summary'])
    print('verified',len(points),len(lines),data['samples'],sha256(public).hexdigest(),digest(a.archive))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--replay',type=int,default=4)
    p.add_argument('--archive',required=True,type=Path)
    p.add_argument('--public',type=Path)
    p.add_argument('--sha256')
    p.add_argument('--check')
    collect(p.parse_args())
