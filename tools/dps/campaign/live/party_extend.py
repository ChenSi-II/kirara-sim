"""Reproduce the old 1,536-candidate optimizer, then change its budget only.

Keep the exact mutation function, 24-offer batch, price diversity, screen
seeds, two-sample screening and 18 x 32 selection. No legacy record enters
the search. Earlier checkpoints do not affect later proposal generation.
"""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
import sys
from threading import Lock
import time

from ..model import require
from .engine import Score, InvalidRotation, stable_seed
from .party_benchmark import cases, replicate
from .party_deep import read, choose, mutate, record
from .party_gear import budgets, build, script, probes, pool_for, setup
from .party_kits import kits
from .party_pilot import init, LOCAL, write
from .party_scale import PAIRS, BY_KEY, VERSION as PAIRED
from .run import public
from .rules import allocation, Plan

VERSION='original-long-1'
STOPS=(1536,8192,32768,49152)
FINAL=2048
WEIGHTS=(2,18,32)
NAME='kirara-scale-original-1.js'


def matched_seed(key):
    other=next((k for k in PAIRS if '+'.join(sorted(BY_KEY[k].names[1:]))==key),key)
    return stable_seed(PAIRED,other,'verify',0,0)


def compact(ranked,cost,limit=18):
    """Sufficient statistics for choose with any quota <= limit.

    Keep the top n (breaking ties by original insertion order), plus
    the first representative of every spending vector. Subsequent batches
    cannot promote any discarded entry into those sets.
    """
    keep=[]
    costs=set()
    for j,t in enumerate(ranked):
        b=cost(t[0])
        if j<limit or b not in costs:
            keep.append(t)
            costs.add(b)
    return keep


def execute(key,prefix,out,update):
    c=LOCAL.catalog
    pool=pool_for(key,c)
    opts=budgets(tuple(pool.chars),4)
    def cost(p):
        return allocation(p,pool.team.names,c)
    seed=lambda name:stable_seed(replicate(0),key,'deep',name)
    rng=Random(seed('mutate'))
    start=time.monotonic()
    samples=Counter()
    errors=Counter()
    seen=set()
    running=sha256()
    keep=[]
    locks=[]
    n=0
    tries=0
    def simulate(p,count,stage,detail=False,override=None):
        nonlocal n
        require(len(p.rotation) in (6,14),'non-original input')
        config=script(pool,p,4,count)
        if stage=='screen':
            h=sha256(config.encode()).digest()
            if h in seen:
                return None
            seen.add(h)
        s=seed(stage) if override is None else override
        try:
            raw=LOCAL.bench.run(config,count,s,'vaporize',detail)
        except InvalidRotation as e:
            errors[str(e)[:120]]+=1
            if stage!='screen' or sum(errors.values())>30:
                raise
            return None
        samples[stage]+=count
        if stage=='screen':
            n+=1
            running.update(h)
        return raw

    def add(p):
        v=simulate(p,WEIGHTS[0],'screen')
        if v is not None:
            keep.append((p,Score(v,seed('screen'))))
    def order():
        keep.sort(key=lambda t:-t[1].mean)
        keep[:]=compact(keep,cost)
    def pulse():
        write(out/(key+'-progress.json'),dict(key=key,checked=n,samples=sum(samples.values())))
        update()
        print('run',key,n,sum(samples.values()),round(time.monotonic()-start),flush=True)
    def snapshot():
        order()
        require({cost(p) for p,s in keep}==set(opts),'missing vector')
        top=choose(keep,cost,WEIGHTS[1],min(WEIGHTS[1]//2,len(opts)))
        panel=sorted([(p,simulate(p,WEIGHTS[2],'select')['mean']) for p,_ in top],key=lambda t:-t[1])
        final=choose(panel,cost,3,3)
        require(len(final)==3,'unfilled selection')
        locks.append(dict(count=n,screenDigest=running.hexdigest(),pool=[(p,s.mean) for p,s in top],
                          rank=panel,chosen=[p for p,_ in final]))
        write(out/(key+'-locks.json'),locks)
        pulse()

    for row in prefix:
        add(Plan.decode(row))
    for p in probes(pool):
        add(p)
    rot=max(keep,key=lambda z:z[1].mean)[0].rotation
    for b in opts:
        add(build(pool,b)._replace(rotation=rot))
    for w in pool.paid[0]+pool.free[0]:
        p=next((p for p,_ in sorted(keep,key=lambda t:-t[1].mean)
                if bool(cost(p)[1])==(w in pool.paid[0])),None)
        if p:
            rank=p.members[0].refine if w in pool.paid[0] else pool.free_rank(w)
            add(pool.switch_weapon(p,4,0,w,rank))
    # Do not truncate a batch when an intermediate checkpoint falls inside
    # it. The next proposal still sees the same 12 parents until the batch
    # boundary; a snapshot sorts only, and does not update the RNG.
    while n<STOPS[-1]:
        order()
        parents=choose(keep,cost,12,5)
        goal=min(n+24,STOPS[-1])
        while n<goal:
            tries+=1
            require(tries<STOPS[-1]*30,'exhausted mutations')
            p,s=parents[0] if rng.random()<.25 else rng.choice(parents)
            previous=n
            add(mutate(pool,p,s,4,opts,rng))
            if n>previous:
                if n in STOPS:
                    snapshot()
                elif n%4096==0:
                    pulse()
    require(len(locks)==len(STOPS) and samples['screen']==2*STOPS[-1] and
            samples['select']==len(STOPS)*18*32,'wrong schedule')
    legacy=[]
    for p in locks[0]['chosen']:
        raw=simulate(p,256,'verify',True)
        legacy.append(record(pool,p,raw,seed('verify')))
    independent=matched_seed(key)
    require(independent not in {seed(x) for x in ('screen','select','verify')},'overlap')
    results=[]
    for step in locks:
        p=step['chosen'][0]
        raw=simulate(p,FINAL,'independent',True,independent)
        row=record(pool,p,raw,independent)
        row.update(values=raw['values'],inside=sum(g['during'] for g in raw['trace']['yanfei']['groups'].values())/FINAL)
        results.append(row)
    doc=dict(key=key,version=VERSION,results=results,samples=dict(samples),errors=dict(errors),
             locks=locks,initial=legacy,attempts=tries,seconds=round(time.monotonic()-start,2))
    write(out/(key+'.json'),doc)
    update()
    print('verified',key,legacy[0]['dps'],[r['dps'] for r in results],flush=True)


def main(source,out,folder=None):
    c=setup(kits())
    doc=read(source)
    require(set(doc)==set(cases()) and all(len(rows)==3 for rows in doc.values()),'need wide results')
    out.mkdir(exist_ok=True)
    spec=out/'settings.json'
    plan=dict(version=VERSION,budgets=list(STOPS),source=sha256(source.read_bytes()).hexdigest())
    if spec.exists():
        require(read(spec)==plan,'wrong run')
    else:
        write(spec,plan)
    lock=Lock()
    target=folder/NAME if folder else None
    if target and target.exists():
        require(read(target)[0]['series']==VERSION,'foreign target')
    def publish():
        if target is None:
            return
        with lock:
            rows=[]
            for key in cases():
                path=out/(key+'.json')
                p=out/(key+'-progress.json')
                if path.exists():
                    item=read(path)
                    rows.append(dict(key=key,checked=STOPS[-1],done=True,samples=sum(item['samples'].values()),
                                     dps=[r['dps'] for r in item['results']]))
                elif p.exists():
                    rows.append(dict(**read(p),done=False))
                else:
                    rows.append(dict(key=key,checked=0,done=False,samples=0))
            public(target,dict(series=VERSION,teams=rows,at=int(time.time())))
            target.chmod(0o644)
    publish()
    def work(k):
        path=out/(k+'.json')
        if not path.exists():
            execute(k,doc[k],out,publish)
        item=read(path)
        require(item['version']==VERSION and item['key']==k,'wrong output')
        return item['results'][-1]['dps']
    with ThreadPoolExecutor(2,initializer=init,initargs=(c,Path('../dpsbench120'))) as ex:
        results=list(ex.map(work,cases()))
    print('done',results,flush=True)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
