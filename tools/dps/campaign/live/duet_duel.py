"""Blind, equal-engine-budget comparison of ordered action proposals.

Only the held budgets are used. The neural and uniform arms share a pool.
A third arm spends the same 96 short trials on eight successive populations.
All three select three finalists, then one, before seeing validation samples.
The reference is the exact third-pass build and actions, evaluated afresh.
"""
import argparse
from collections import Counter
import hashlib
import itertools
import math
from pathlib import Path
from random import Random
from statistics import fmean, median, stdev
import time

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast, metrics
from .discover import digest, inflate
from .duet_net import Network
from .duet_search import (N, arguments, change, draw, extend, file_at, measure, representatives,
                          run_lanes, script_id, settings, stamp, store, targets, variations, work_at)
from .engine import Bench, SEED_SPACE, stable_seed
from .ranker import holdout
from .roster import BY_KEY
from .rules import DURATION, Plan, render, validate
from .run import encode, load_latest
from .search import search_version

VERSION='charge-test-1'
ARMS=('network','random','evolution')
CANDIDATES=4096
WIDTH=96
GENS=8
KEEP=3
SELECT=32
VERIFY=256


def load_inputs(root,pool,g):
    frozen=read_checkpoint(root,pool.team.key,g,2)
    require(frozen['detail']['phase']==2,'third pass required')
    return list(dict.fromkeys(Plan.decode(p) for p in (frozen['plan'],
                *[q['plan'] for q in frozen.get('alternatives',[])],*frozen['shortlist'])))


def rng_at(pool,g,j,tag):
    return stable_seed(SEED_SPACE,VERSION,pool.team.key,g,j,tag)


def offspring(pool,parent,donors,rng):
    bases=[extend(parent,q,rng) for q in donors]
    for i in itertools.count():
        if i%4==0:
            yield draw(pool,parent,donors,rng,i//4)
        else:
            a=bases[0] if i%2 else rng.choice(bases)
            yield change(pool,a,rng.choice(bases),rng)


def collect(pool,parent,stream,limit,history,exact=True):
    unique={}
    for j,q in enumerate(stream):
        if len(unique)==limit:
            break
        require(j<limit*90+512,'population exhausted')
        if q.rotation in unique:
            continue
        require(parent.members==q.members,'loadout mismatch')
        code=script_id(render(q,pool.team,120,1)) if exact else q.rotation
        if code in history:
            continue
        history.add(code)
        unique[q.rotation]=q
    require(len(unique)==limit,'pool size')
    return list(unique.values())


def guided(network,members,pool,width):
    """Predict, then keep the top score plus action and support diversity."""
    import numpy as np
    rows=[p.rotation for p in pool]
    pred,spread=network(members,rows)
    order=np.argsort(-pred[:,0],kind='stable').tolist()
    picks=dict.fromkeys(order[:max(1,width//3)])
    axes=[lambda r:(r[0],r[4]),lambda r:(len(r),r[14]),lambda r:(r[6],r[11]),
          lambda r:(r[7],r[15],r[16])]
    for axis in axes:
        seen=set()
        for idx in order:
            sig=axis(rows[idx])
            if sig not in seen:
                picks[idx]=None
                seen.add(sig)
            if len(seen)>=max(1,width//9):
                break
    for score in (pred[:,0]+.7*spread,pred[:,0]+.3*pred[:,1]):
        for idx in np.argsort(-score,kind='stable')[:width//6].tolist():
            picks[idx]=None
    picks.update(dict.fromkeys(order[:width]))
    return [pool[i] for i in list(picks)[:width]]


def contest(pool,g,j,parent,donors,model,bench):
    require(holdout(pool,g) and g in model.meta['heldGold'],'training gold')
    def seed(tag):
        return rng_at(pool,g,j,tag)
    base=parent.rotation
    skip={script_id(render(parent,pool.team,DURATION,1))}
    candidates=collect(pool,parent,offspring(pool,parent,donors,Random(seed('draw'))),CANDIDATES,set(skip))
    net=guided(model,parent.members,candidates,WIDTH)
    uniform=Random(seed('uniform')).sample(candidates,WIDTH)
    cache={}
    def assess(rows,n,phase):
        values=[]
        for p in rows:
            key=(script_id(render(p,pool.team,DURATION,1)),phase)
            if key not in cache:
                cache[key]=measure(bench,pool,g,p,seed(phase),n)
            values.append(cache[key])
        return values
    rng=Random(seed('evolution'))
    population={}
    evo=[]
    seen=set(skip)
    for t in range(GENS):
        if not t:
            stream=offspring(pool,parent,donors,rng)
        else:
            lead=[Plan(parent.members,r) for r in representatives(population,8)]
            stream=variations(pool,parent,donors,lead,rng)
        rows=collect(pool,parent,stream,WIDTH//GENS,seen)
        evo.extend(rows)
        vals=assess(rows,N,'pilot')
        population.update((q.rotation,v) for q,v in zip(rows,vals) if v[-1])
    arms=[]
    for drawset in (net,uniform,evo):
        screen=assess(drawset,N,'pilot')
        indices=[i for i,r in enumerate(screen) if r[-1]]
        top=sorted(indices,key=lambda i:-screen[i][0])[:KEEP]
        require(len(top)==KEEP,'not enough eligible scripts')
        finish=assess([drawset[i] for i in top],SELECT,'select')
        best=top[max((i for i,r in enumerate(finish) if r[-1]),key=lambda i:finish[i][0])]
        arms.append(dict(rows=[p.rotation for p in drawset],pilot=screen,top=top,runoff=finish,winner=best))
    recorded=[]
    for r in [base,*[a['rows'][a['winner']] for a in arms]]:
        plan=Plan(parent.members,r)
        validate(plan,pool.team,pool.catalog,g)
        script=render(plan,pool.team,DURATION,VERIFY)
        raw=bench.run(script,VERIFY,seed('locked'),pool.team.goal,True)
        require(raw['eligible'] and raw['trace']['particleCount']==19*VERIFY,'invalid independent test')
        recorded.append(dict(rotation=r,values=raw['values'],metrics=metrics(raw),
                             script=hashlib.sha256(script.encode()).hexdigest()))
    samples=sum(N if k[1]=='pilot' else SELECT for k in cache)+VERIFY*len(recorded)
    return dict(parent=parent,arms=arms,locked=recorded,seed=seed('locked'),samples=samples)


def check(pool,g,j,parent,group,bench=None,prefix=0):
    """Check finalist and lock order, raw seeds, legal builds and sampled replays."""
    require(Plan.decode(group['parent'])==parent and group['seed']==rng_at(pool,g,j,'locked')
            and len(group['arms'])==3 and len(group['locked'])==4,'test identity')
    candidates=[parent]
    cache=set()
    for arm in group['arms']:
        base=arm['rows']
        require(WIDTH==len(base)==len(arm['pilot']) and len(arm['runoff'])==KEEP,'test size')
        seen=set()
        for r in base:
            p=Plan(parent.members,tuple(r))
            validate(p,pool.team,pool.catalog,g)
            signed=script_id(render(p,pool.team,DURATION,1))
            seen.add(signed)
            cache.add((signed,N))
        require(len(seen)==WIDTH,'unequal number of scripts')
        order=sorted([i for i,r in enumerate(arm['pilot']) if r[-1]],key=lambda k:-arm['pilot'][k][0])[:KEEP]
        require(arm['top']==order,'screen order')
        for i in order:
            p=Plan(parent.members,tuple(base[i]))
            cache.add((script_id(render(p,pool.team,DURATION,1)),SELECT))
        winner=order[max((i for i,r in enumerate(arm['runoff']) if r[-1]),key=lambda k:arm['runoff'][k][0])]
        require(arm['winner']==winner,'selection changed after lock')
        candidates.append(Plan(parent.members,tuple(base[winner])))
        if bench and prefix:
            require(measure(bench,pool,g,candidates[-1],rng_at(pool,g,j,'pilot'))==arm['pilot'][winner],
                    'cannot replay pilot')
            actual=measure(bench,pool,g,candidates[-1],rng_at(pool,g,j,'select'),SELECT)
            require(actual==arm['runoff'][order.index(winner)],'cannot replay selection')
    total=sum(row[1] for row in cache)+4*VERIFY
    require(group['samples']==total,'paired sample totals')
    output=[]
    for p,row in zip(candidates,group['locked']):
        validate(p,pool.team,pool.catalog,g)
        script=render(p,pool.team,DURATION,VERIFY)
        values=row['values']
        require(p.rotation==tuple(row['rotation']) and hashlib.sha256(script.encode()).hexdigest()==row['script']
                and len(values)==VERIFY and all(0<v<1e12 and math.isfinite(v) for v in values),'validation')
        m=row['metrics']
        require(0<=m['success']<=m['eligible']<=m['hits']
                and 0<=m['vaped']<=m['follow']<=m['doubleHit']<=m['q'],'reaction trace')
        if bench and prefix:
            raw=bench.run(render(p,pool.team,DURATION,prefix),prefix,group['seed'],pool.team.goal,True)
            require(all(abs(a-b)<.0001 for a,b in zip(raw['values'],values[:prefix])),'test replay')
        output.append(values)
    return output


def lane(args,jobs):
    catalog=read_catalog()
    bench=Bench(args.binary)
    nets={}
    try:
        for k,g in jobs:
            if (args.out/'pause').exists():
                break
            pool=Pool(BY_KEY[k],catalog)
            if k not in nets:
                nets[k]=Network(pool,args.models)
            model=nets[k]
            source=load_inputs(args.root,pool,g)
            state=work_at(args.out,k,g)
            count=min(3,len(source))
            start=time.monotonic()
            groups=[]
            samples=0
            for j,parent in enumerate(source[:count]):
                stamp(state,k,g,'duel',j,count,0,0,samples)
                trial=contest(pool,g,j,parent,source,model,bench)
                check(pool,g,j,parent,trial)
                samples+=trial['samples']
                groups.append(trial)
            seconds=round(time.monotonic()-start,2)
            data=dict(team=k,gold=g,version=VERSION,model=model.meta['sha256'],samples=samples,
                      seconds=seconds,groups=groups,at=int(time.time()))
            store(file_at(args.out,k,g),data)
            stamp(state,k,g,'done',count,count,0,0,samples)
            print(data['at'],k,g,count,samples,seconds,flush=True)
    finally:
        bench.close()


def compare(values):
    result={}
    labels=('old',*ARMS)
    for a,b in [(1,0),(3,0),(2,0),(1,2),(1,3),(3,2)]:
        old,new=values[b],values[a]
        pair=contrast(old,new)
        pair['ratio']=round(fmean(new)/fmean(old)-1,8)
        result[labels[a]+'_'+labels[b]]=pair
    return result


def describe(rows):
    pairs={}
    for col in rows[0]:
        items=[r[col] for r in rows]
        up=sum(r['delta']>r['half'] for r in items)
        down=sum(r['delta']<-r['half'] for r in items)
        pairs[col]=dict(n=len(rows),up=up,down=down,uncertain=len(rows)-up-down,
                        median=round(median(r['ratio'] for r in items),7),
                        mean=round(fmean(r['ratio'] for r in items),7))
    return pairs


def report(args,jobs):
    result={}
    pooled=[]
    counts=Counter()
    bench=Bench(args.binary)
    catalog=read_catalog()
    try:
        for k in sorted(set(k for k,g in jobs)):
            pool=Pool(BY_KEY[k],catalog)
            meta=Network(pool,args.models).meta
            checked,series=[],[]
            total=0
            for key,g in jobs:
                if k!=key:
                    continue
                source=load_inputs(args.root,pool,g)
                record=inflate(file_at(args.out,k,g))
                require((record['team'],record['gold'],record['model'],record['version'])==
                        (k,g,meta['sha256'],VERSION) and g in meta['heldGold'],'unseen budget')
                require(len(record['groups'])==min(3,len(source)),'missing builds')
                for j,row in enumerate(record['groups']):
                    raw=check(pool,g,j,source[j],row,bench,args.replay)
                    pairs=compare(raw)
                    checked.append(pairs)
                    pooled.append(pairs)
                    series.append(dict(gold=g,j=j,scores=[round(fmean(y),3) for y in raw],
                                       stats=[v['metrics'] for v in row['locked']],pairs=pairs))
                    total+=row['samples']
            counts.update(groups=len(checked),samples=total,budgets=len(meta['heldGold']))
            result[k]=dict(held=meta['heldGold'],samples=total,trained=meta['trained'],model=meta['sha256'],
                           pairs=describe(checked),groups=series)
            print('checked',k,total,describe(checked)['network_evolution'],flush=True)
    finally:
        bench.close()
    info=dict(version=VERSION,seedSpace=SEED_SPACE,engine=digest(args.binary),
              teams=result,pairs=describe(pooled),counts=counts,n=VERIFY,width=WIDTH,gens=GENS,
              candidates=CANDIDATES,pilot=N,select=SELECT,keep=KEEP,replay=args.replay)
    atomic_report=encode([info])
    from .run import atomic
    if args.report.exists():
        require(args.report.read_bytes()==atomic_report,'report changed')
    else:
        atomic(args.report,atomic_report)
    print('total',counts,info['pairs'],digest(args.report),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--report',type=Path)
    parser.add_argument('--replay',type=int,default=3)
    args=parser.parse_args()
    catalog=read_catalog()
    jobs=[(k,g) for k,g in targets(args) if holdout(Pool(BY_KEY[k],catalog),g)]
    require(jobs and 0<=args.replay<=VERIFY,'holdouts and valid prefix required')
    expected=load_latest(args.root/'manifest.json')
    require(expected['seedSpace']==SEED_SPACE and expected['engine']==digest(args.binary),'scenario')
    settings(args,dict(seedSpace=SEED_SPACE,version=VERSION,engine=digest(args.binary),search=search_version(),
                       models=load_latest(args.models/'settings.json'),code=digest(Path(__file__))))
    if args.report:
        require(args.replay and args.gold is None and len(jobs)>=6,'full-team replay required')
        report(args,jobs)
    else:
        run_lanes(args,jobs,lane)


if __name__=='__main__':
    main()
