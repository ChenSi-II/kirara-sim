"""Small cached party observations on search-only seeds, one per starting build.

Reading a public checkpoint supplies the script, never its scores. Each
anchor has the same 8 numeric probes per actor. Downward perturbations test
whether removing a stat affects other actors. These files never contain
teacher labels, locked verification samples or a gold-based class.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import time

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import file_at,settings,stamp,store,work_at
from .engine import Bench,SEED_SPACE,stable_seed
from .network import NICOLE
from .perception import probes,profile_run,check_profile,compact,token
from .perception_features import describe,vector,roles
from .ranker import holdout
from .roster import BY_KEY
from .rules import Plan,validate,render,DURATION
from .run import load_latest

VERSION='profile-anchors-1'


def source(args,pool,g):
    key=pool.team.key
    p=Plan.decode(read_checkpoint(args.root,key,g,2)['plan'])
    validate(p,pool.team,pool.catalog,g)
    script=render(p,pool.team,DURATION,args.n)
    seed=stable_seed(SEED_SPACE,VERSION,key,g,'observation')
    return p,script,seed


def batch(args,team,jobs):
    bench=Bench(args.binary)
    pool=Pool(BY_KEY[team],read_catalog())
    try:
        for g in jobs:
            if (args.out/'pause').is_file():
                break
            p,text,seed=source(args,pool,g)
            cases=list(probes(pool.team,p,text,pool.catalog,g,args.n,False))
            f=work_at(args.out,team,g)
            def record(j,mode='profile'):
                stamp(f,team,g,mode,j,len(cases)+1,0,0,j*args.n)
            record(0)
            ref=bench.run(text,args.n,seed,pool.team.goal,True)
            observed=profile_run(args.sensor,text,args.n,seed,pool.team.goal)
            check_profile(observed,ref,pool.team)
            base=compact(ref)
            members=describe(observed)
            measures=[]
            record(1)
            for ix,(slot,group,stat,step,script) in enumerate(cases):
                r=compact(bench.run(script,args.n,seed,pool.team.goal,True))
                effects=[(v-u)/ref['mean'] for u,v in zip(base['members'],r['members'])]
                counts=[v-u for u,v in zip(base['bursts'],r['bursts'])]
                pair=contrast(base['values'],r['values'])
                measures.append(dict(slot=slot,group=group,stat=stat,step=step,
                                     key=token(script),effects=effects,bursts=counts,
                                     spread=pair['half']/ref['mean']))
                if ix%8==7:
                    record(ix+2)
            row=dict(team=team,gold=g,version=VERSION,n=args.n,holdout=holdout(pool,g),
                     at=int(time.time()),seed=seed,script=token(text),plan=p,probes=measures,
                     actors=members,vectors=[vector(m) for m in members],samples=args.n*(1+len(cases)))
            store(file_at(args.out,team,g),row)
            record(len(cases)+1,'done')
            print(row['at'],team,g,len(cases),roles(members),round(members[0]['share'],3),flush=True)
    finally:
        bench.close()


def main(args):
    pool=Pool(BY_KEY[args.team],read_catalog())
    golds=list(range(pool.low,pool.high+1))
    meta=load_latest(args.root/'manifest.json')
    require(meta['engine']==digest(args.binary) and meta['seedSpace']==SEED_SPACE and
            4<=args.n<=128,'wrong configuration')
    args.teams=args.team
    profile=dict(version=VERSION,engine=meta['engine'],sensor=digest(args.sensor),
                 code={n:digest(Path(__file__).with_name(n+'.py')) for n in
                       ('perception','perception_features','perception_pool')},n=args.n,seedSpace=SEED_SPACE)
    settings(args,profile)
    pending=[]
    for g in golds:
        f=file_at(args.out,args.team,g)
        if f.is_file():
            r=inflate(f)
            p,text,seed=source(args,pool,g)
            require((r['script'],r['seed'],r['team'],r['gold'],r['holdout'])==
                    (token(text),seed,args.team,g,holdout(pool,g)),'anchor changed')
        else:
            pending.append(g)
    if pending:
        with ProcessPoolExecutor(max_workers=args.workers) as w:
            jobs=[w.submit(batch,args,args.team,pending[i::args.workers]) for i in range(args.workers)]
            for job in jobs:
                job.result()
    print('remaining',sum(not file_at(args.out,args.team,g).exists() for g in golds),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--sensor',type=Path,required=True)
    p.add_argument('--team',choices=sorted(NICOLE),default='oracle')
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    p.add_argument('--n',type=int,default=16)
    main(p.parse_args())
