"""Fresh paired trials of locked joint plans, kept outside the leaderboard.

Only complete checkpoints may contribute. The reward used to fit and rank
candidates is never re-used as an outcome. The old 16k runs only cover
oracle and prism. Preserve their scope when the new 8k pass is extended.
"""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
from statistics import median
import time
import zipfile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import metrics
from .discover import digest,inflate
from .duet_progress import candidate,public_arm
from .duet_search import file_at,store,targets,work_at
from .duet_tune import checked
from .engine import Bench,SEED_SPACE,stable_seed
from .export import zip_write
from .network import NICOLE
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .rotations import label
from .run import encode,load_latest,public
from .sense_report import compare
from .sense_tune import validated

VERSION='joint-sense-1'
LEGACY=('oracle','prism')
N=384
PAIRS=(('guided','original'),('polish','original'),('polish','guided'),('guided','tune'),('polish','tune'))


def key(k,g):
    return stable_seed(SEED_SPACE,VERSION,k,g,'verification')


def modes(k,part):
    return ['original','guided']+(['tune'] if k in LEGACY else [])+(['polish'] if part=='polish' else [])


def published_plan(args,pool,g,mode):
    k=pool.team.key
    if mode=='original':
        p,at,source=candidate(pool,g,'original',args.root)
        return p,dict(source=source,completed=at,cost=0,width=0,extra=0)
    folder=getattr(args,mode)
    cfg=load_latest(folder/'settings.json')
    path=file_at(folder,k,g)
    x=inflate(path)
    if mode=='tune':
        require(k in LEGACY and cfg['depth']==16384 and cfg['mode']==mode,'wrong legacy source')
        options=checked(pool,g,x,mode,cfg['depth'],cfg['rounds'])
    else:
        require(cfg['mode']==mode and cfg['party']==args.model,'wrong proposal model')
        if mode=='polish' and cfg.get('route'):
            from .tempo_tune import verified
            options=verified(pool,g,x,cfg)
        else:
            options=validated(pool,g,x,cfg)
    return options[0],dict(source=digest(path),completed=x['at'],cost=x['samples']+x.get('probes',0),
                           width=cfg['depth'],extra=x.get('probes',0))


def verify(args,pool,g,mode,rec,bench=None,n=0):
    k=pool.team.key
    p,provenance=published_plan(args,pool,g,mode)
    validate(p,pool.team,pool.catalog,g)
    text=render(p,pool.team,DURATION,N)
    h=hashlib.sha256(text.encode()).hexdigest()
    seed=key(k,g)
    common=dict(**provenance,key=k,gold=g,version=VERSION,seed=seed,stage=mode,script=h)
    if rec is None:
        require(bench is not None,'missing lock')
        raw=bench.run(text,N,seed,pool.team.goal,True)
        require(raw['trace']['particleCount']==N*19 and raw['eligible']>0,'invalid lock run')
        rec=dict(**common,at=int(time.time()),plan=p,values=raw['values'],metrics=metrics(raw))
    require(all(rec.get(a)==v for a,v in common.items()) and Plan.decode(rec['plan'])==p and
            len(rec['values'])==N and all(0<v<1e10 for v in rec['values']),'changed locked nominee')
    if bench and n:
        actual=bench.run(render(p,pool.team,DURATION,n),n,seed,pool.team.goal,True)
        require(len(actual['values'])==n and all(abs(a-b)<1e-5 for a,b in
                zip(actual['values'],rec['values'])),'lock replay failed')
    return rec


def tag(k,g,part):
    return f'{g:02d}-{part}.gz'


def lane(args,jobs):
    bench=Bench(args.binary)
    catalog=read_catalog()
    try:
        for k,g in jobs:
            if (args.out/'pause').exists():
                break
            pool=Pool(BY_KEY[k],catalog)
            folder=args.out/k
            folder.mkdir(parents=True,exist_ok=True)
            checkpoint=folder/tag(k,g,args.part)
            if checkpoint.exists():
                continue
            roles=modes(k,args.part)
            old={}
            if args.part=='polish':
                old=inflate(folder/tag(k,g,'guided'))['arms']
            docs={}
            for method in roles:
                rec=verify(args,pool,g,method,old.get(method),bench,0)
                docs[method]=rec
            data=dict(team=k,gold=g,part=args.part,version=VERSION,arms=docs,
                      samples=(len(roles)-len(old))*N,at=int(time.time()))
            store(checkpoint,data)
            print(data['at'],k,g,data['samples'],flush=True)
    finally:
        bench.close()


def row_for(args,pool,g,bench,n,entries):
    k=pool.team.key
    choices=['guided','polish'] if args.part=='polish' else ['guided']
    stages=[inflate(args.out/k/tag(k,g,name)) for name in choices]
    require(all((x['team'],x['gold'],x['part'],x['version'])==(k,g,s,VERSION)
                for x,s in zip(stages,choices)),'invalid joint archive')
    docs=stages[-1]['arms']
    require(set(docs)==set(modes(k,args.part)) and
            all(docs[a]==d for a,d in stages[0]['arms'].items())
            and sum(x['samples'] for x in stages)==len(docs)*N,'missing earlier arm')
    tables={}
    for name,sample in docs.items():
        checked_record=verify(args,pool,g,name,sample,bench,n)
        data=public_arm(pool,docs['original'],checked_record)
        data.update({x:sample[x] for x in ('cost','width','extra')})
        p=Plan.decode(sample['plan'])
        data.update(equipment=p.members,rotation=p.rotation,order=label(pool.team,p)['order'],
                    success=sample['metrics']['success'],eligible=sample['metrics']['eligible'],
                    script=sample['script'])
        tables[name]=data
        if entries is not None:
            entries.append(dict(team=k,gold=g,method=name,seed=sample['seed'],n=N,detail=True,
                                goal=pool.team.goal,config=render(p,pool.team,DURATION,N),
                                values=sample['values']))
    pairs={}
    for a,b in PAIRS:
        if a not in docs or b not in docs:
            continue
        data=compare(docs,a,b)
        if docs[a]['script']==docs[b]['script']:
            require(data[0]==data[1]==0,'same script, different paired results')
            data[3]='same'
        pairs[a+'-'+b]=data
    return dict(team=k,gold=g,seed=key(k,g),arms=tables,pairs=pairs,
                samples=len(docs)*N,at=stages[-1]['at'])


def summarize(rows):
    result={}
    for a,b in PAIRS:
        name=a+'-'+b
        selected=[r for r in rows if name in r['pairs']]
        if not selected:
            continue
        flags=Counter(r['pairs'][name][3] for r in selected)
        result[name]=dict(count=len(selected),median=median(r['pairs'][name][2] for r in selected),
                          **{x:flags[x] for x in ('up','down','same','uncertain')})
    return result


def report(args,jobs):
    catalog=read_catalog()
    points=[]
    weapons={}
    sets={}
    bench=Bench(args.binary) if args.replay else None
    examples=[] if args.bundle else None
    try:
        for k,g in sorted(jobs):
            pool=Pool(BY_KEY[k],catalog)
            selected=args
            if args.ready and args.part=='polish' and not (args.out/k/tag(k,g,'polish')).exists():
                selected=argparse.Namespace(**{**vars(args),'part':'guided'})
            row=row_for(selected,pool,g,bench,args.replay,examples)
            for x in row['arms'].values():
                for _,w,_,_ in x['members']:
                    weapons[w]=catalog['weapons'][w]['name']
                for m in x['equipment']:
                    sets[m.artifact]=catalog['sets'][m.artifact]
            points.append(row)
            if len(points)%24==0:
                print(int(time.time()),len(points),'checked',flush=True)
    finally:
        if bench:
            bench.close()
    summary=summarize(points)
    data=dict(version=VERSION,seedSpace=SEED_SPACE,engine=digest(args.binary),model=args.model,
              part=args.part,n=N,points=points,gear=weapons,sets=sets,summary=summary,at=max(r['at'] for r in points),
              samples=sum(r['samples'] for r in points),costPerPoint=args.overhead,replay=args.replay)
    if args.report.exists():
        require(args.report.read_bytes()==encode([data]),'prior report changed')
    else:
        public(args.report,data)
    if args.bundle:
        with zipfile.ZipFile(args.bundle,'x') as z:
            zip_write(z,'joint.json',encode(data))
            zip_write(z,'replay.jsonl',b'\n'.join(map(encode,examples))+b'\n')
        print('bundle',digest(args.bundle),flush=True)
    print('verified',len(points),data['samples'],digest(args.report),summary,flush=True)


def finished(args,k,g):
    if args.part=='polish' and args.report and not (args.out/k/tag(k,g,'polish')).is_file():
        return finished(argparse.Namespace(**{**vars(args),'part':'guided'}),k,g)
    folder=getattr(args,args.part)
    saved=args.out/k/tag(k,g,args.part)
    status=work_at(folder,k,g)
    state=load_latest(status) if status.is_file() else None
    ready=bool(state and state['mode']=='done' and file_at(folder,k,g).is_file())
    require(ready or not saved.is_file(),'joint archive lost its source')
    if ready:
        require(state['done']==state['total'] and state['epoch']==state['rounds'] and
                state['team']==k and state['gold']==g,'incomplete proposal')
        if args.part=='polish':
            require((args.out/k/tag(k,g,'guided')).is_file(),'no initial comparison')
    return ready and (not args.report or saved.is_file())


def launch(args):
    meta=load_latest(args.root/'manifest.json')
    expected=digest(args.binary)
    trained=load_latest(args.models/'summary.json')
    require(meta['engine']==trained['engine']==expected and meta['seedSpace']==SEED_SPACE and
            trained['mode']=='ready' and not trained['inner'] and 0<=args.replay<=N,'invalid run')
    args.model=trained['weights']
    observations=0
    count=0
    catalog=read_catalog()
    for k in NICOLE:
        pool=Pool(BY_KEY[k],catalog)
        for g in range(pool.low,pool.high+1):
            x=load_latest(work_at(args.profiles,k,g))
            require(x['mode']=='done','missing role observation')
            observations+=x['samples']+16
            count+=1
    args.overhead=round((observations+trained['samples'])/count,3)
    for folder in (args.tune,args.guided,*([args.polish] if args.part=='polish' else [])):
        cfg=load_latest(folder/'settings.json')
        require(cfg['engine']==expected and cfg['seedSpace']==SEED_SPACE,'inconsistent engine')
    jobs=targets(args)
    if args.ready:
        jobs=[(k,g) for k,g in jobs if finished(args,k,g)]
        print('ready',len(jobs),flush=True)
    if args.report:
        require(jobs,'no comparisons ready')
        report(args,jobs)
        return
    args.out.mkdir(parents=True,exist_ok=True)
    if args.workers==1:
        lane(args,jobs)
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=args.workers) as w:
            calls=[w.submit(lane,args,jobs[i::args.workers]) for i in range(args.workers)]
            for task in calls:
                task.result()
    print('remaining',sum(not (args.out/k/tag(k,g,args.part)).is_file() for k,g in jobs),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','tune','guided','models','profiles','binary','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--polish',type=Path)
    p.add_argument('--teams',required=True)
    p.add_argument('--gold',type=int)
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    p.add_argument('--part',choices=('guided','polish'),required=True)
    p.add_argument('--report',type=Path)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--ready',action='store_true')
    p.add_argument('--replay',type=int,default=4)
    launch(p.parse_args())
