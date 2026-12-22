"""Train from existing search logs, with unobserved future actions as targets.

For each of the last three observation windows of the first joint pass,
sample a deterministic 1,024 proposals without looking at their results.
No proposals from any held-out price, leaderboard validation or joint
comparison enter the training files.
"""
import argparse
import hashlib
import io
from pathlib import Path
from random import Random
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_net import Network
from .duet_search import file_at,targets,work_at,N
from .engine import SEED_SPACE,stable_seed
from .network import NICOLE
from .ranker import holdout
from .roster import BY_KEY
from .rules import Plan,validate
from .run import atomic,encode,load_latest
from .sense_features import Party
from .sense_net import Ranker
from .sense_tune import validated
from .tempo_features import read_clock,matrix

VERSION='tempo-features-1'
WINDOW=1024
STEPS=3


def path(root,key,g):
    return root/key/f'{g:02d}.npz'


def folder_info(args):
    cfg=load_latest(args.guided/'settings.json')
    models=load_latest(args.models/'summary.json')
    require(cfg['mode']=='guided' and cfg['seedSpace']==SEED_SPACE and
            cfg['engine']==models['engine'] and cfg['party']==models['weights'] and
            not models['inner'] and models['mode']=='ready' and cfg['depth']==8192
            and cfg['rounds']==32 and cfg['models']==load_latest(args.policies/'settings.json'),
            'different first search')
    files=('tempo_features','tempo_data','played_clock','duet_net','sense_net','sense_features')
    return dict(version=VERSION,engine=cfg['engine'],sensor=digest(args.sensor),seedSpace=SEED_SPACE,
                model=models['weights'],policies={k:digest(args.policies/(k+'.npz')) for k in sorted(NICOLE)},
                code={k:digest(Path(__file__).with_name(k+'.py')) for k in files},
                source=digest(args.guided/'settings.json'),window=WINDOW,steps=STEPS,n=N)


def sample_indices(trial,obs):
    epoch=obs['epoch']
    require(epoch in (9,17,25),'not a refreshed window')
    start=trial['curve'][epoch-2][0]
    end=trial['curve'][epoch+6][0]
    require(end>start+WINDOW,'not enough prospective examples')
    rng=Random(stable_seed(SEED_SPACE,VERSION,trial['team'],trial['gold'],epoch,'sample'))
    return sorted(rng.sample(range(start,end),WINDOW))


def unpack(trial,indices):
    members=trial['members']
    seq=trial['rotations']
    for idx in indices:
        i,j,*values=trial['stages'][0][idx]
        yield Plan.decode([members[i],seq[j]]),values


def derive(pool,g,advisor,policy,trial,sensor):
    import numpy as np
    require(not holdout(pool,g),'no evaluation data in training')
    xs,ys,zs,indices=[],[],[],[]
    for record in trial['refresh']:
        p=Plan.decode(record['plan'])
        ctx=Party(pool.team,p,record,advisor.panels)
        clock=read_clock(sensor,pool,p,record)
        ix=sample_indices(trial,record)
        plans,truth=zip(*unpack(trial,ix))
        require(p not in plans and len(set(plans))==WINDOW,'duplicated training plan')
        for q in plans:
            validate(q,pool.team,pool.catalog,g)
        x,z=matrix(ctx,clock,plans,advisor,policy,True)
        raw=np.asarray(truth,dtype=np.float32)
        base=sum(a['total']['dps'] for a in record['actors'])
        y=np.empty_like(raw)
        y[:,0]=np.clip(np.log(raw[:,0]/base)*10,-8,5)
        y[:,1:]=raw[:,1:]/np.asarray([1,6*N,12*N,8*N,60*N],dtype=np.float32)
        require(np.isfinite(y).all() and (raw[:,0]>0).all(),'invalid training outcomes')
        xs.append(x)
        ys.append(y)
        zs.append(z)
        indices.extend(ix)
    require(len(indices)==len(set(indices))==STEPS*WINDOW,'missing windows')
    return dict(x=np.concatenate(xs),y=np.concatenate(ys),prior=np.concatenate(zs),
                ids=np.asarray(indices,dtype=np.int32))


def records(args,partial=False):
    catalog=read_catalog()
    pools={k:Pool(BY_KEY[k],catalog) for k in NICOLE}
    jobs=[]
    for k in sorted(pools):
        pool=pools[k]
        for g in range(pool.low,pool.high+1):
            if holdout(pool,g):
                require(not path(args.out,k,g).is_file(),'unexpected held-out record')
                continue
            jobs.append((k,g))
    require(len(jobs)==177,'not the complete training split')
    return jobs


def export(args):
    import numpy as np
    info=folder_info(args)
    args.out.mkdir(mode=0o700,parents=True,exist_ok=True)
    settings=args.out/'settings.json'
    if settings.is_file():
        require(load_latest(settings)==info,'changed feature version')
    else:
        atomic(settings,encode(info))
    selected=set(targets(args))
    expected=records(args)
    catalog=read_catalog()
    advisor=Ranker(args)
    policies={}
    cfg=load_latest(args.guided/'settings.json')
    created=0
    start=time.monotonic()
    for k,g in expected:
        if (args.out/'pause').exists():
            return
        if (k,g) not in selected:
            continue
        dest=path(args.out,k,g)
        src=file_at(args.guided,k,g)
        if dest.exists():
            with np.load(dest,allow_pickle=False) as z:
                require(z['origin'].item()==digest(src) and len(z['x'])==STEPS*WINDOW,
                        'changed source')
            continue
        if args.ready and (not src.exists() or (load_latest(work_at(args.guided,k,g)) or {}).get('mode')!='done'):
            continue
        pool=Pool(BY_KEY[k],catalog)
        require(not holdout(pool,g),'unexpected evaluation label')
        if k not in policies:
            policies[k]=Network(pool,args.policies)
        policy=policies[k]
        x=inflate(src)
        require(x['model']==policy.meta['sha256'],'wrong team model')
        validated(pool,g,x,cfg)
        data=derive(pool,g,advisor,policy,x,args.sensor)
        stream=io.BytesIO()
        np.savez_compressed(stream,**data,origin=digest(src),key=k,budget=g)
        dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        atomic(dest,stream.getvalue())
        created+=1
        print(int(time.time()),k,g,data['x'].shape,round(time.monotonic()-start,1),dest.stat().st_size,flush=True)
    done=sum(path(args.out,k,g).is_file() for k,g in expected)
    print('finished',created,done,'of',len(expected),flush=True)


def arguments(p):
    for k in ('guided','models','policies','sensor','data','profiles','panels','out'):
        p.add_argument('--'+k,type=Path,required=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--ready',action='store_true')
    p.add_argument('--teams',required=True)
    p.add_argument('--gold',type=int)
    export(p.parse_args())
