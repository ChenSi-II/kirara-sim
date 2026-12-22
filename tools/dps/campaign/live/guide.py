"""Paired, equal-effort experiment for a learned action ranker.

Generate one shared pool per loadout. Test the network's top inputs and a
uniform sample of equal size on common seeds, then compare each arm's locked
winner on new seeds. Neither the network nor these scores can set the DPS
on the dashboard. The main campaign takes only the resulting plans.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
from itertools import islice
import json
import math
from pathlib import Path
from random import Random
import statistics
import time

from ..model import require
from .audit import near, read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .composer import guard_release
from .discover import digest, inflate
from .engine import Bench, InvalidRotation, SEED_SPACE, stable_seed
from .evolve import cross, mutate, random_child
from .handoff import collect, combine
from .options import diverse
from .ranker import fingerprint, holdout, load_model, VERSION as TRAINING
from .roster import BY_KEY
from .rules import DURATION, Plan, render, validate
from .run import atomic, encode, load_latest
from .search import search_version

VERSION='guided-2'
SCREEN=3
RUNOFF=24


def parents(pool, record, baseline, count):
    initial=[Plan.decode(p) for p in record['options']]
    if baseline:
        paths=[baseline['plan'],*[x['plan'] for x in baseline.get('alternatives',[])],*baseline['shortlist']]
        initial=[Plan.decode(p) for p in paths]+initial
    source=list(dict.fromkeys(initial))
    base=source[0]
    return [base,*diverse(pool,source,count-1,[base])],source


def population(pool,g,parent,donors,number,rng):
    # Work in the existing legal action space. Every path preserves the
    # exact four builds, the order of the party slots, and total cost.
    base=parent if len(parent.rotation)==14 else random_child(pool,parent,rng)
    local=mutate(pool,base,rng)
    known={p.rotation for p in donors}
    items={}
    for i in range(number*12):
        if len(items)==number:
            break
        kind=i%6
        if kind in (0,1,2):
            plan=next(local)
        elif kind==3:
            plan=random_child(pool,parent,rng)
        else:
            other=rng.choice(donors)
            if len(other.rotation)==6:
                other=random_child(pool,other,rng)
            plan=list(islice(cross(base,other,rng),3))[kind-3]
            if kind==5:
                plan=next(mutate(pool,plan,rng))
        if len(plan.rotation)!=14:
            continue
        plan=guard_release(pool.team,plan)
        if plan.rotation in known:
            continue
        require(plan.members==parent.members,'action candidate changed equipment')
        items[plan.rotation]=plan
    require(len(items)==number,'action pool exhausted')
    return list(items.values())


def pick_arms(pool,g,parent,donors,model,size,width,rng):
    candidates=population(pool,g,parent,donors,size,rng)
    predictions=model(parent.members,[p.rotation for p in candidates])
    require(len(predictions)==size and all(math.isfinite(s) for s in predictions),'nonfinite prediction')
    # The uniform arm may draw a learned pick. Such trials count only once.
    uniform=rng.sample(candidates,width)
    learned=[candidates[i] for i in sorted(range(size),key=predictions.__getitem__,reverse=True)[:width]]
    return [learned,uniform]


def trial(bench,pool,g,p,n,seed):
    validate(p,pool.team,pool.catalog,g)
    try:
        result=bench.run(render(p,pool.team,DURATION,n),n,seed,pool.team.goal,False)
    except InvalidRotation as failure:
        return dict(error=str(failure)[:200])
    return dict(mean=round(result['mean'],3),ok=bool(not pool.team.goal or result['eligible']))


def seeds(pool,g):
    return [stable_seed(SEED_SPACE,pool.team.key,g,VERSION,k,DURATION) for k in ('guided-screen','guided-race')]


def study(pool,g,record,baseline,bench,model,meta,args):
    rng=Random(stable_seed(SEED_SPACE,pool.team.key,g,VERSION))
    inputs,source=parents(pool,record,baseline,args.parents)
    a,b=seeds(pool,g)
    output=[]
    for parent in inputs:
        arms=pick_arms(pool,g,parent,source,model,args.size,args.width,rng)
        unique=list(dict.fromkeys(arms[0]+arms[1]))
        screen=[trial(bench,pool,g,p,SCREEN,a) for p in unique]
        slots=[[unique.index(p) for p in arm] for arm in arms]
        best=[]
        for arm in slots:
            valid=[i for i in arm if screen[i].get('ok')]
            best.append(max(valid,key=lambda i:screen[i]['mean']) if valid else None)
        follow={str(i):trial(bench,pool,g,unique[i],RUNOFF,b) for i in dict.fromkeys(best) if i is not None}
        output.append(dict(parent=parent,arms=slots,screen=screen,rotation=[p.rotation for p in unique],
                           best=best,race=follow,reference=trial(bench,pool,g,parent,RUNOFF,b)))
    return dict(version=VERSION,team=pool.team.key,gold=g,model=meta['sha256'],
                hold=holdout(pool,g),seeds=[a,b],size=args.size,width=args.width,groups=output)


def check(pool,g,record,baseline,data,meta,args,bench=None):
    """Recheck lock order, legality, common seeds and a per-point replay."""
    a,b=seeds(pool,g)
    require(data['team']==pool.team.key and data['gold']==g and data['seeds']==[a,b]
            and data['model']==meta['sha256'] and data['hold']==holdout(pool,g)
            and data['version']==VERSION and data['size']==args.size and data['width']==args.width,
            'wrong model or trial identity')
    inputs,_=parents(pool,record,baseline,args.parents)
    require(len(inputs)==len(data['groups']),'missing parent')
    selected,comparisons=[],[]
    total=Counter()
    for j,(base,item) in enumerate(zip(inputs,data['groups'])):
        require(base==Plan.decode(item['parent']),'changed starting point')
        plans=[Plan(base.members,tuple(r)) for r in item['rotation']]
        n=len(plans)
        require(n==len(set(plans))==len(item['screen']) and len(item['arms'])==len(item['best'])==2 and
                set(sum(item['arms'],[]))==set(range(n)),'trial list')
        total.update(groups=1,predicted=args.size,measured=n,raced=len(item['race']),references=1)
        for p in plans:
            validate(p,pool.team,pool.catalog,g)
        for stage,rows in [(SCREEN,item['screen']),(RUNOFF,[*item['race'].values(),item['reference']])]:
            for r in rows:
                if 'error' in r:
                    total.update(invalid=1)
                    continue
                require(0<r['mean']<1e12 and type(r['ok']) is bool,'invalid guided trial')
                total.update(samples=stage,excluded=int(not r['ok']))
        for arm,pick in zip(item['arms'],item['best']):
            require(len(set(arm))==len(arm)==args.width,'unequal arm sizes')
            valid=[i for i in arm if item['screen'][i].get('ok')]
            require(pick==(max(valid,key=lambda i:item['screen'][i]['mean']) if valid else None),
                    'runoff changed after lock')
        require(set(item['race'])=={str(i) for i in item['best'] if i is not None},'race count')
        values=[]
        for i in item['best']:
            raw=item['race'].get(str(i),{})
            if raw.get('ok'):
                selected.append((raw['mean'],plans[i]))
                values.append(raw['mean'])
        if len(values)==2 and item['reference'].get('ok'):
            values.append(item['reference']['mean'])
            comparisons.append(values)
            total.update(comparisons=1,wins=int(values[0]>values[1]),ties=int(values[0]==values[1]))
        if j==0 and bench and values:
            i=next(i for i in item['best'] if item['race'].get(str(i),{}).get('ok'))
            for stage,seed,p,r in [(SCREEN,a,plans[i],item['screen'][i]),
                                   (RUNOFF,b,plans[i],item['race'][str(i)]),
                                   (RUNOFF,b,base,item['reference'])]:
                again=trial(bench,pool,g,p,stage,seed)
                require(again.get('ok')==r['ok'],'replay eligibility')
                near(again['mean'],r['mean'],'replay guided trial')
                total.update(replayed=stage)
    ranked=list(dict.fromkeys(p for _,p in sorted(selected,key=lambda x:-x[0])))
    return ranked,total,comparisons


def records(args,pool,g):
    src=inflate(args.root/pool.team.key/f'{g:02d}.json.gz')
    require((src['team'],src['gold'])==(pool.team.key,g),'wrong discovery')
    base=read_checkpoint(args.baseline,pool.team.key,g,args.phase) if args.baseline else None
    return src,base


def lane(args,key):
    pool=Pool(BY_KEY[key],read_catalog())
    model,meta=load_model(pool,args.models)
    golds=sorted(meta['trainGold']+meta['heldGold'])
    require(meta['input']==fingerprint(args.root,key,golds),'changed neural model input')
    if not args.available_only:
        require(golds==list(range(pool.low,pool.high+1)),'ranking source incomplete')
    dest=args.out/key
    dest.mkdir(exist_ok=True)
    bench=Bench(args.binary)
    try:
        for g in golds:
            if (args.out/'pause').exists():
                break
            if args.available_only and not holdout(pool,g):
                continue
            start=time.monotonic()
            path=dest/f'{g:02d}.json.gz'
            src,base=records(args,pool,g)
            if path.exists():
                check(pool,g,src,base,inflate(path),meta,args)
                continue
            result=study(pool,g,src,base,bench,model,meta,args)
            plans,c,matches=check(pool,g,src,base,result,meta,args)
            atomic(path,gzip.compress(encode(result),compresslevel=3,mtime=0))
            print(int(time.time()),key,g,c['samples'],c['measured'],c['wins'],len(matches),
                  len(plans),round(time.monotonic()-start,2),flush=True)
    finally:
        bench.close()


def stats(rows):
    if not rows:
        return dict(pairs=0)
    ratios=[a/b-1 for a,b,_ in rows]
    anchor=[a/c-1 for a,_,c in rows]
    return dict(pairs=len(rows),wins=sum(a>b for a,b,_ in rows),ties=sum(a==b for a,b,_ in rows),
                overParent=sum(a>c for a,_,c in rows),overParentByOne=sum(a>c*1.01 for a,_,c in rows),
                medianVsParent=round(statistics.median(anchor),6),
                median=round(statistics.median(ratios),6),mean=round(statistics.fmean(ratios),6))


def pack(args,keys,engine):
    catalog=read_catalog()
    offers=collect(args.offers,keys,engine,catalog) if args.merged else {}
    grand=Counter()
    all_pairs,held=[],[]
    per_team={}
    bench=Bench(args.binary)
    try:
        for key in keys:
            pool=Pool(BY_KEY[key],catalog)
            meta=json.loads((args.models/(key+'.json')).read_bytes())
            current,validation=[],[]
            golds=sorted(meta['trainGold']+meta['heldGold'])
            require(meta['input']==fingerprint(args.root,key,golds),'model source')
            if not args.available_only:
                require(golds==list(range(pool.low,pool.high+1)),'missing golds')
            for g in golds:
                if args.available_only and not holdout(pool,g):
                    continue
                doc=inflate(args.out/key/f'{g:02d}.json.gz')
                src,baseline=records(args,pool,g)
                plans,c,comparisons=check(pool,g,src,baseline,doc,meta,args,bench)
                current.extend(comparisons)
                if holdout(pool,g):
                    validation.extend(comparisons)
                if offers:
                    entry=offers[key,g]
                    require('guided' not in entry['meta'],'already ranked')
                    existing={Plan.decode(p) for p in entry['options']}
                    extra=[p for p in plans if p not in existing]
                    c.update(added=len(extra),overParent=sum(a>r for a,_,r in comparisons))
                    # Do not substitute network scores or runoff scores for
                    # normal screening on the destination campaign.
                    entry['options']+=json.loads(encode(extra))
                    m=entry['meta']
                    m.update(samples=m['samples']+c['samples'],version=m['version']+'+'+VERSION,
                             guided=dict(c,model=meta['sha256'],holdout=holdout(pool,g)))
                grand.update(c)
                grand.update(points=1)
            held.extend(validation)
            all_pairs.extend(current)
            per_team[key]=dict(overall=stats(current),holdout=stats(validation),
                               training=meta['trained'],unseen=meta['held'],
                               pairAccuracy=meta['metrics']['accuracy'],model=meta['sha256'])
    finally:
        bench.close()
    if offers:
        combine(offers,engine,args.merged)
    result=dict(version=VERSION,counts=dict(grand),overall=stats(all_pairs),holdout=stats(held),
                teams=per_team,first=SCREEN,second=RUNOFF,size=args.size,width=args.width)
    if args.report:
        atomic(args.report,encode(result))
    print(dict(grand),stats(all_pairs),stats(held),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--models',required=True,type=Path)
    p.add_argument('--binary',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--teams')
    p.add_argument('--baseline',type=Path)
    p.add_argument('--phase',type=int,choices=range(3),default=1)
    p.add_argument('--size',type=int,default=768)
    p.add_argument('--width',type=int,default=8)
    p.add_argument('--parents',type=int,default=4)
    p.add_argument('--workers',type=int,choices=range(1,9),default=2)
    p.add_argument('--offers',action='append',type=Path)
    p.add_argument('--merged',type=Path)
    p.add_argument('--report',type=Path)
    p.add_argument('--pack-only',action='store_true')
    p.add_argument('--available-only',action='store_true',help='test held-out golds of a pilot only')
    args=p.parse_args()
    keys=args.teams.split(',') if args.teams else list(BY_KEY)
    if set(keys)-set(BY_KEY) or len(keys)!=len(set(keys)):
        p.error('unrecognized team list')
    if not (2<=args.width<=args.size and 1<=args.parents<=8):
        p.error('invalid proposal count')
    if bool(args.offers)!=bool(args.merged) or (args.merged and args.available_only):
        p.error('only merge full trials into an existing campaign')
    engine=digest(args.binary)
    cfg=load_latest(args.root/'settings.json')
    require(cfg and cfg['seedSpace']==SEED_SPACE and cfg['engine']==engine,'wrong engine or seed policy')
    if args.baseline:
        require(load_latest(args.baseline/'manifest.json')['seedSpace']==SEED_SPACE,'baseline')
    settings=dict(engine=engine,seedSpace=SEED_SPACE,version=VERSION,training=TRAINING,
                  size=args.size,width=args.width,parents=args.parents,search=search_version(),
                  phase=args.phase if args.baseline else -1,inputs=cfg['version'],
                  policy=digest(Path(__file__)),trainer=digest(Path(__file__).with_name('ranker.py')))
    args.out.mkdir(exist_ok=True,parents=True)
    file=args.out/'settings.json'
    if file.exists():
        require(load_latest(file)==settings,'changed guide settings')
    else:
        atomic(file,encode(settings))
    if not args.pack_only:
        with ProcessPoolExecutor(max_workers=args.workers) as workers:
            jobs=[workers.submit(lane,args,k) for k in keys]
            for f in as_completed(jobs):
                f.result()
    if not (args.out/'pause').exists() and (args.merged or args.report):
        pack(args,keys,engine)


if __name__=='__main__':
    main()
