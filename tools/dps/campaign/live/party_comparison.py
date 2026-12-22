"""Paired last-round experiment. Same pilot, budget and seeds as party_deep."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
import sys

from ..model import require
from .engine import Score, InvalidRotation, stable_seed
from .party_benchmark import cases,replicate
from .party_deep import choose,read,STAGES
from .party_gear import setup,pool_for,build,budgets,probes
from .party_joint import child,shuffle_supports,fresh
from .party_kits import kits
from .party_pilot import run_stage,LOCAL
from .party_strings import compile_plan,summarize
from .rules import Plan,allocation


def parents(log,cost):
    ranked=sorted(log,key=lambda z:-z[1].mean)
    keep=choose(ranked,cost,9,4)
    # Preserve separate neighborhoods where a different ER threshold or
    # duration is reached, without requiring a particular burst count.
    families=set()
    for p,s in ranked:
        raw=s.samples[0]
        q=raw['members'][0]['bursts']/raw['n']
        fam=(round(q*2),len(p.rotation)>14,
             sum(b.weapon.startswith('favonius') for b in p.members[1:]))
        if fam not in families:
            families.add(fam)
            if (p,s) not in keep:
                keep.append((p,s))
        if len(keep)>=15:
            break
    return keep


def worker(args):
    key,i,opening=args
    c=LOCAL.catalog
    pool=pool_for(key,c)
    bench=LOCAL.bench
    cost=lambda p:allocation(p,pool.team.names,c)
    count,n,keep,confirm,verify=STAGES['deep']
    seed=lambda phase:stable_seed(replicate(i),key,'deep',phase)
    rng=Random(seed('mutate'))
    opts=budgets(tuple(pool.chars),4)
    seen=set()
    log=[]
    meta={}
    ledger=Counter()
    errors=Counter()
    trail=[]
    def run(p,size,phase,detail=False):
        text=compile_plan(pool,p,size)
        if phase=='screen':
            digest=sha256(text.encode()).hexdigest()
            if digest in seen:
                return None
            seen.add(digest)
        try:
            raw=bench.run(text,size,seed(phase),'vaporize',detail)
            ledger[phase]+=size
            return raw
        except InvalidRotation as error:
            errors[str(error)[:120]]+=1
            if phase!='screen' or sum(errors.values())>30:
                raise
    def add(p,channel):
        s=run(p,n,'screen')
        if s is not None:
            log.append((p,Score(s,seed('screen'))))
            meta[p]=(len(log),channel)
    for row in opening:
        add(Plan.decode(row['plan']),'start')
    for p in probes(pool):
        add(p,'probe')
    rot=max(log,key=lambda z:z[1].mean)[0].rotation
    for b in opts:
        add(build(pool,b)._replace(rotation=rot),'allocation')
    for w in pool.paid[0]+pool.free[0]:
        p=next((p for p,_ in sorted(log,key=lambda z:-z[1].mean) if bool(cost(p)[1])==(w in pool.paid[0])),None)
        if p:
            ref=p.members[0].refine if w in pool.paid[0] else pool.free_rank(w)
            add(pool.switch_weapon(p,4,0,w,ref),'weapon')
    first=len(log)
    tries=0
    while len(log)<count:
        picked=parents(log,cost)
        goal=min(count,len(log)+24)
        while len(log)<goal:
            tries+=1
            require(tries<count*30,'stuck')
            if len(log)-first<144:
                # Cover each of the six possible support orders, with and
                # without replacing the driver sequence in the same step.
                idx=len(log)-first
                p=picked[(idx//12)%min(len(picked),6)][0]
                q=shuffle_supports(pool,p,rng,mode=(idx//6)%6,order=idx%6)
                add(fresh(pool,q,rng) if idx%3!=1 or tries%2 else q,'opening')
            else:
                add(*child(pool,picked,opts,rng))
        p,s=max(log,key=lambda z:z[1].mean)
        trail.append([len(log),round(s.mean),*meta[p]])
    require({cost(p) for p,_ in log}==set(opts) and len(log)==count,'missing vector')
    selected=choose(sorted(log,key=lambda z:-z[1].mean),cost,keep,min(keep//2,len(opts)))
    scored=sorted([(p,run(p,confirm,'select')['mean']) for p,_ in selected],key=lambda z:-z[1])
    final=choose(scored,cost,3,3)
    require(len(final)==3,'missing alternative')
    data=[]
    for p,v in final:
        raw=run(p,verify,'verify',True)
        row=summarize(pool,p,raw,seed('verify'))
        row.update(chosen=v,generated=meta[p],values=raw['values'])
        data.append(row)
    require(ledger==dict(screen=n*count,select=keep*confirm,verify=verify*3),'wrong budget')
    return dict(key=key,rep=i,rows=data,checked=len(log),samples=dict(ledger),errors=dict(errors),
                counts=dict(Counter(x[1] for x in meta.values())),trail=trail,
                strings=sum(len(p.rotation)>14 for p,_ in log),selection=[(p,round(v,3)) for p,v in scored])


def main(root,repeats):
    c=setup(kits())
    for i in range(repeats):
        folder=root/('start'+str(i))
        tasks=[]
        for key in cases():
            file=folder/(key+'.json')
            require(file.exists(),'run benchmark first')
            tasks.append((key,i,read(file)['wide']['rows']))
        rows=run_stage(root,'joint'+str(i),tasks,worker,c,Path('../dpsbench120'))
        print('joint',i,[x['rows'][0]['dps'] for x in rows],flush=True)
    print('done',flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]),int(sys.argv[2]))
