"""Matched cold / single early incumbent experiments for four-gold Yanfei.

Two isolated processes use identical proposal code. Injection is limited to
one slot of the first batch in the inherited arm. Held-out comparisons are
run only after locking all three checkpoints. No archived score is an input.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from random import Random
import time
from threading import Lock

from ..model import require
from .builds import Pool
from .duet_search import extend, change
from .engine import InvalidRotation, Score, stable_seed
from .party_deep import read, choose
from .party_gear import build, budgets, probes, setup, pool_for
from .party_joint import fresh, child, shuffle_supports, gear, exchange
from .party_kits import kits
from .party_pilot import LOCAL, init, write
from .party_refine import local_offers, fingerprint
from .party_strings import compile_plan, portable, summarize
from .roster import BY_KEY
from .rules import allocation, Plan
from .run import public

VERSION = 'scale-four-yanfei-v1'
PAIRS = ('lily','oracle','scroll','spell','bloom','prism','fable')
EXTRA = ('fischl+nicole+pingmo','alyosha+pingmo+xingqiu','pingmo+qingping+xingqiu')
STAGES = (3,16,64)
WIDTH = 512
FINAL = 2048
SAMPLES = (2,8,24)
QUOTAS = (WIDTH,40,8)


def team_pool(k,c):
    return Pool(BY_KEY[k],c) if k in PAIRS else pool_for(k,c)


def openers(pool, opts, rng):
    yield from probes(pool)
    for b in opts:
        yield build(pool,b)
    for w in pool.free[0]+pool.paid[0]:
        eligible=[b for b in opts if (b[1]>0)==(w in pool.paid[0])]
        if eligible:
            b=rng.choice(eligible)
            yield pool.switch_weapon(build(pool,b),4,0,w,b[1] or pool.free_rank(w))
    # Cross price vectors with all six ally orders and different Q policies.
    for i in range(WIDTH*30):
        p=build(pool,opts[i%len(opts)],rng if i%4 else None)
        p=shuffle_supports(pool,p,rng,mode=(i//6)%6,order=i%6)
        if i%8!=0:
            yield fresh(pool,p,rng)
        else:
            yield p._replace(rotation=(p.rotation[0],rng.randrange(pool.dims[1]),*p.rotation[2:]))


def opening(pool, opts, rng, inherited, project=None):
    bag={}
    for p in openers(pool,opts,rng):
        if project:
            p=project(p)
        bag.setdefault(fingerprint(pool,p),p)
        if len(bag)==WIDTH:
            break
    require(len(bag)==WIDTH,'not enough initial plans')
    start=list(bag.items())
    if inherited:
        p=Plan.decode(inherited['plan'])
        h=fingerprint(pool,p)
        require(h==inherited['digest'],'incorrect input fingerprint')
        if h not in bag:
            start[-1]=(h,p)
    require(set(opts)=={allocation(p,pool.team.names,pool.catalog) for _,p in start},'incomplete opening')
    return start


def stratify(ranked,cost,size,best):
    """Protect high DPS and keep multiple allocation and energy regimes."""
    out=dict.fromkeys(ranked[:best])
    for f,limit in ((lambda p,s:cost(p),max(2,size//4)),
                    (lambda p,s:(round(s.samples[0]['members'][0]['bursts']/s.samples[0]['n']*2),
                                len(p.rotation)>14),max(2,size//8)),
                    (lambda p,s:p.rotation[0],6),
                    (lambda p,s:tuple(b.weapon.startswith('favonius') for b in p.members[1:]),5)):
        seen=set()
        for p,s in ranked:
            k=f(p,s)
            if k in seen:
                continue
            out[(p,s)]=None
            seen.add(k)
            if len(seen)==limit:
                break
    out.update(dict.fromkeys(ranked[:size]))
    return list(out)[:size]


def proposals(pool,pop,opts,rng,gen):
    # Change neighborhoods every eight rounds. The non-local portion never
    # disappears, including when the leading configuration looks stable.
    focus=pop[0] if gen%4!=0 else rng.choice(pop[:min(5,len(pop))])
    local=local_offers(pool,[focus]+pop,opts,rng)
    for i in range(WIDTH*64):
        block=i%24
        if block<6 or (gen>12 and block<10):
            yield next(local)
        elif block==10:
            p=build(pool,rng.choice(opts),rng)
            if rng.random()<.6:
                p=p._replace(rotation=rng.choice(pop)[0].rotation)
            q=shuffle_supports(pool,p,rng)
            yield (fresh(pool,q,rng) if rng.random()<.5 else q),'restart'
        elif block in (11,12,13):
            p,s=rng.choice(pop)
            q=shuffle_supports(pool,p,rng)
            if rng.random()<.5:
                q=gear(pool,q,s,opts,rng)
            if rng.random()<.5:
                q=change(pool,extend(q,q,rng),extend(p,rng.choice(pop)[0],rng),rng)
            yield portable(pool.team,q),'battery'
        elif block==14:
            p,s=focus
            a=exchange(pool,p,rng.choice(pop)[0],rng)
            yield gear(pool,a,s,opts,rng),'blend'
        elif block==15:
            # A new spending vector gets a chance with an already successful
            # sequence, even if it failed to rank with the generic opener.
            p=rng.choice(pop)[0]
            q=build(pool,opts[((i//24)+gen)%len(opts)],rng)
            yield q._replace(rotation=p.rotation),'payment'
        else:
            yield child(pool,pop,opts,rng)


def progress(out,folder,keys,mode):
    """Publish each measured step without leaking training scores or logs."""
    lock=Lock()
    dest=folder/f'kirara-scale-v1-{mode}.js' if folder else None
    if dest and dest.exists():
        require(read(dest)[0]['series']==VERSION,'different published experiment')

    def update():
        if not dest:
            return
        with lock:
            teams=[]
            for k in keys:
                f=out/(k+'.json')
                latest=out/(k+'-progress.json')
                if f.is_file():
                    item=read(f)
                    teams.append(dict(key=k,gen=STAGES[-1],done=True,samples=sum(item['samples'].values()),
                                      dps=[item['results'][str(j)]['dps'] for j in STAGES]))
                elif latest.is_file():
                    msg=read(latest)
                    teams.append(dict(key=k,gen=msg['gen'],done=False,samples=msg['samples']))
                else:
                    teams.append(dict(key=k,gen=0,done=False,samples=0))
            public(dest,dict(series=VERSION,arm=mode,at=int(time.time()),teams=teams))
            dest.chmod(0o644)
    return update


def run(key,out,inherited,update,version=VERSION,*,project=None,stop=None,resume=None):
    require(not (project and inherited),'restricted runs must not inherit history')
    if stop is not None:
        require(stop in STAGES and not inherited and project is None,'invalid staged search')
        require((stop==STAGES[0])==(resume is None),'missing prior stage')
    else:
        require(resume is None,'unexpected prior stage')
    pool=team_pool(key,LOCAL.catalog)
    cost=lambda p:allocation(p,pool.team.names,pool.catalog)
    opts=budgets(tuple(pool.chars),4)
    seed=lambda *x:stable_seed(version,key,*x)
    start=time.monotonic()
    trials=Counter()
    failures=Counter()
    attempted={}
    pop=[]
    path=[]
    locks=[]
    digest=sha256()
    start_at=1
    if resume is not None:
        prior=STAGES[STAGES.index(stop)-1]
        require(resume['version']==version and resume['key']==key and resume['gen']==prior,
                'unrelated search checkpoint')
        attempted=dict.fromkeys(resume['visited'])
        digest.update(b''.join(bytes.fromhex(h) for h in attempted))
        path=resume['path']
        require(len(path)==prior and digest.hexdigest()==path[-1]['digest'] and
                len(attempted)==prior*WIDTH,'incomplete script ledger')
        for encoded,sample,seed_value in resume['population']:
            p=Plan.decode(encoded)
            require(fingerprint(pool,p) in attempted,'not an evaluated parent')
            pop.append((p,Score(sample,seed_value)))
        locks=resume['locks']
        trials.update(resume['samples'])
        failures.update(resume['errors'])
        start_at=prior+1

    def measure(p,n,stage,j,depth,detail=False):
        cfg=compile_plan(pool,p,n)
        s=seed(stage,j,depth)
        try:
            raw=LOCAL.bench.run(cfg,n,s,'vaporize',detail)
            trials[stage]+=n
            return Score(raw,s)
        except InvalidRotation as e:
            failures[str(e)[:120]]+=1
            if stage!='evolve' or depth or sum(failures.values())>50:
                raise

    def rate(rows,n,stage,j,d):
        return sorted(((p,measure(p,n,stage,j,d)) for p in rows),key=lambda x:-x[1].mean)

    def snapshot(j):
        # Independent selection stream. The result cannot feed subsequent
        # generations. Keep the best alternative with a different gold split.
        finalists=rate([p for p,_ in pop[:16]],64,'choose',j,0)
        top=choose(finalists,cost,6,3)
        podium=rate([p for p,_ in top],224,'choose',j,1)
        chosen=choose(podium,cost,2,2)
        require(len(set(cost(p) for p,_ in chosen))==2,'no alternative allocation')
        locks.append(dict(gen=j,ranking=[(p,round(s.mean,3)) for p,s in podium],
                          picks=[p for p,_ in chosen],visited=len(attempted)))
        write(out/(key+'-lock.json'),locks)

    for j in range(start_at,(stop or STAGES[-1])+1):
        rng=Random(seed('draw',j))
        screen={}
        first=[]
        src={}
        if j==1:
            stream=((p,'initial') for h,p in opening(pool,opts,rng,inherited,project))
        else:
            stream=proposals(pool,pop,opts,rng,j)
        for p,source in stream:
            if project and j>1:
                p=project(p)
            h=fingerprint(pool,p)
            if h in attempted:
                continue
            s=measure(p,SAMPLES[0],'evolve',j,0)
            if s is None:
                continue
            attempted[h]=None
            digest.update(bytes.fromhex(h))
            if j==1:
                first.append(h)
            screen[p]=s
            src[p]=source
            if len(screen)==WIDTH:
                break
        require(len(screen)==WIDTH,'stalled expansion')
        if j==1:
            write(out/(key+'-initial.json'),first)
        ordered=sorted(screen.items(),key=lambda x:-x[1].mean)
        keep=[p for p,_ in pop[:3]]
        more=stratify(ordered,cost,QUOTAS[1],20)
        claimed=list(dict.fromkeys(keep+[p for p,_ in more]))[:QUOTAS[1]]
        rates=rate(claimed,SAMPLES[1],'evolve',j,1)
        shortlist=list(dict.fromkeys(keep[:1]+[p for p,_ in rates]))[:QUOTAS[2]]
        close=rate(shortlist,SAMPLES[2],'evolve',j,2)
        # Reserve a vector independent of the current best so checkpoints
        # contain an actual alternative. Old winners must still be re-tested.
        leader=close[0][0]
        alt=next((t for t in rates if cost(t[0])!=cost(leader)),None)
        require(alt is not None,'one price vector')
        seen=dict(close)
        seen.setdefault(*alt)
        for p,s in stratify(rates,cost,24,6):
            seen.setdefault(p,s)
        pop=list(seen.items())[:20]
        stats=dict(gen=j,top=round(close[0][1].mean),source=src.get(leader,'keep'),
                   channels=dict(Counter(src.values())),tried=len(attempted),digest=digest.hexdigest())
        if project:
            stats['fields']=dict(Counter(str(len(p.rotation)) for p in screen))
        path.append(stats)
        if j in STAGES:
            snapshot(j)
        if j==1 or j in STAGES or j%4==0:
            msg=dict(key=key,gen=j,rounds=stop or STAGES[-1],samples=sum(trials.values()),at=int(time.time()))
            write(out/(key+'-progress.json'),msg)
            update()
            print('step',key,j,len(attempted),sum(trials.values()),round(time.monotonic()-start),flush=True)
    if stop is not None:
        require(trials['evolve']==stop*sum(x*y for x,y in zip(SAMPLES,QUOTAS)) and
                trials['choose']==(1+STAGES.index(stop))*(16*64+6*224),'unmatched stage cost')
        # Independent scoring belongs to the caller. The continuation holds
        # training-only state and never includes the verification samples.
        return dict(version=version,key=key,gen=stop,path=path,locks=locks,visited=list(attempted),
                    samples=dict(trials),errors=dict(failures),seconds=round(time.monotonic()-start,3),
                    population=[[p,s.samples[0],s.seeds[0]] for p,s in pop])
    require(trials['evolve']==STAGES[-1]*sum(x*y for x,y in zip(SAMPLES,QUOTAS)),'wrong evolution cost')
    require(trials['choose']==len(STAGES)*(16*64+6*224),'wrong selection cost')
    # Neither 2,048-seed verification nor the warm-only reference is exposed
    # to the population or to any selection step.
    arms={str(r['gen']):r['picks'][0] for r in locks}
    arms['second']=locks[-1]['picks'][1]
    if inherited:
        arms['reference']=Plan.decode(inherited['plan'])
    results={}
    for name,p in arms.items():
        score=measure(p,FINAL,'verify',0,0,True)
        raw=score.samples[0]
        row=summarize(pool,p,raw,seed('verify',0,0))
        row.update(values=raw['values'],digest=fingerprint(pool,p))
        results[name]=row
        print('verified',key,name,row['dps'],flush=True)
    write(out/(key+'.json'),dict(key=key,version=version,history=bool(inherited),samples=dict(trials),
                                errors=dict(failures),path=path,locks=locks,results=results,
                                seconds=round(time.monotonic()-start,2)))
    update()
    return results[str(STAGES[-1])]['dps']


def main(out,source=None,folder=None):
    c=setup(kits())
    stock=read(source) if source else {}
    if source:
        require(set(stock)==set(PAIRS) and all(set(x)=={'plan','digest'} for x in stock.values()),'one plan per team')
    keys=PAIRS if source else (*PAIRS,*EXTRA)
    out.mkdir(exist_ok=True)
    info=dict(version=VERSION,keys=list(keys),stages=list(STAGES),width=WIDTH,history=bool(source))
    spec=out/'spec.json'
    if spec.exists():
        require(read(spec)==info,'different experiment')
    else:
        write(spec,info)
    update=progress(out,folder,keys,'early' if source else 'cold')
    update()
    def work(k):
        file=out/(k+'.json')
        if not file.exists():
            return run(k,out,stock.get(k),update)
        result=read(file)
        require(result['key']==k and result['version']==VERSION and result['history']==bool(source),'wrong arm')
        return result['results']['64']['dps']
    with ThreadPoolExecutor(3,initializer=init,initargs=(c,Path('../dpsbench120'))) as ex:
        result=list(ex.map(work,keys))
    print('done',dict(zip(keys,result)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--early',type=Path)
    parser.add_argument('--public',type=Path)
    args=parser.parse_args()
    main(args.out,args.early,args.public)
