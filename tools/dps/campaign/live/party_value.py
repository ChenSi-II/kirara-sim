"""Open-team census for joint budget discovery, independent of earlier winners.

Only the driver, the requested partner and static game metadata are inputs.
Every unordered pair of available allies is eligible. All legal 3, 4, 5-cost
vectors get two action policies selected by a very small four-cost audition.
Scores here are training observations. They are never published as test DPS.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from random import Random
import time

from ..model import require
from .engine import stable_seed
from .party_cap import restrict
from .party_deep import read
from .party_gear import setup,pool_for,build,budgets
from .party_joint import fresh,shuffle_supports
from .party_kits import eligible,kits
from .party_pilot import write,LOCAL,init
from .party_strings import compile_plan,summarize
from .rules import allocation,limited
from .run import encode,public

VERSION='yanfei-open-price-1'
DRIVER='yanfei'
PARTNER='nicole'
GOLD=(3,4,5)
ANCHORS=12
FAMILIES=2
SIZES=(6,2)
TRIALS=(2,2,6,24)
LIVE='kirara-autogold-scan-1.js'


def seed(*args):
    return stable_seed(VERSION,*args)


def lineups(data):
    others=[k for k in eligible(data,DRIVER) if k!=PARTNER]
    out=sorted('+'.join(sorted([PARTNER,*a])) for a in combinations(others,2))
    require(len(set(out))==len(out) and PARTNER in eligible(data,DRIVER),'bad candidate set')
    Random(seed('order')).shuffle(out)
    return out


def ledger(counts):
    return dict(audition=ANCHORS*TRIALS[0],
                vectors=sum(max(SIZES[0],FAMILIES*n) for n in counts)*TRIALS[1],
                short=len(counts)*SIZES[0]*TRIALS[2],choose=len(counts)*SIZES[1]*TRIALS[3])


def setup_job(data,c):
    order=lineups(data)
    floor=Counter(sum(int(limited(k,c)) for k in [DRIVER,*t.split('+')]) for t in order)
    require(min(GOLD)>=max(floor) and max(GOLD)<=5,'cost range not supported')
    totals=Counter()
    trials=Counter()
    for minimum,size in floor.items():
        flags=tuple(i<minimum for i in range(4))
        counts=[len(budgets(flags,g)) for g in GOLD]
        totals.update({str(g):n*size for g,n in zip(GOLD,counts)})
        trials.update({k:n*size for k,n in ledger(counts).items()})
    return dict(series=VERSION,teams=order,gold=list(GOLD),counts=dict(totals),trials=dict(trials),
                sizes=list(SIZES),n=list(TRIALS),pairs=FAMILIES,anchors=ANCHORS)


def spend(pool,p):
    return allocation(p,pool.team.names,pool.catalog)


def digest(pool,p,g):
    return sha256(compile_plan(pool,p,1,g).encode()).hexdigest()


def apply_cost(pool,p,b,options,adjust=True):
    """Map to any tested vector, keeping affordable equipment and motions."""
    g=sum(b)
    require(pool.low<=g<=max(GOLD) and len(b)==8,'unsupported target')
    for i,m in enumerate(p.members):
        copies,w=b[2*i:2*i+2]
        cons=copies-1+pool.free_c1[i] if copies else 6
        allowed=pool.paid[i] if w else pool.free[i]
        name=m.weapon if m.weapon in allowed else options[i][int(bool(w))]
        require(name in allowed,'wrong weapon tier')
        p=pool.switch_weapon(p,g,i,name,w or pool.free_rank(name),adjust=adjust)
        p=p.change(i,cons=cons)
    require(spend(pool,p)==b,'unreachable payment')
    return p


def draw_weapons(pool,rng):
    return tuple((rng.choice(pool.free[i]),rng.choice(pool.paid[i])) for i in range(4))


def audition(key,pool):
    """Cover every ally order twice, alternating generated short and long inputs."""
    rng=Random(seed(key,'openers'))
    opts=list(budgets(tuple(pool.chars),4))
    rng.shuffle(opts)
    modes=list(range(6))
    rng.shuffle(modes)
    result=[]
    for j in range(ANCHORS):
        b=opts[j%len(opts)]
        p=build(pool,b,rng)
        # Never privilege the first listed catalyst or any particular spend.
        w=rng.choice(pool.paid[0] if b[1] else pool.free[0])
        p=pool.switch_weapon(p,4,0,w,b[1] or pool.free_rank(w))
        p=shuffle_supports(pool,p,rng,mode=modes[(j+j//6)%6],order=j%6)
        p=fresh(pool,p,rng)
        if (j+j//6)%2==0:
            p=restrict(p)
        result.append(p)
    require(len({x.rotation for x in result})==ANCHORS,'duplicate opening')
    return result


def by_score(values):
    return sorted(range(len(values)),key=lambda i:-values[i])


def across_prices(key,pool,g,leaders):
    """The same two motions and fallback equipment choices cross all tiers.

    In a team with exactly one legal starting vector, fill the remaining
    initial slots with other distinct motions from the audition.
    """
    opts=budgets(tuple(pool.chars),g)
    size=max(SIZES[0],FAMILIES*len(opts))
    items=[]
    for j in range(max(FAMILIES,SIZES[0]//len(opts))):
        p=leaders[j]
        w=draw_weapons(pool,Random(seed(key,'weapons',j)))
        items.extend(apply_cost(pool,p,b,w) for b in opts)
    require(len(items)==size and len(set(items))==size and
            set(spend(pool,p) for p in items)==set(opts),'missed allocation')
    return items


def shortlist(pool,items,scores):
    """Reserve up to three distinct payments, then take the highest remaining."""
    order=by_score(scores)
    result={}
    for ix in order:
        result.setdefault(spend(pool,items[ix]),ix)
        if len(result)==SIZES[0]//2:
            break
    return list(dict.fromkeys([*result.values(),*order]))[:SIZES[0]]


def sweep(key,pool,bench):
    counts=Counter()
    def play(p,g,phase,detail=False):
        name=('audition','vectors','short','choose')[phase]
        n=TRIALS[phase]
        s=seed(key,name)
        raw=bench.run(compile_plan(pool,p,n,g),n,s,'vaporize',detail)
        counts[name]+=n
        return raw
    openers=audition(key,pool)
    scores=[play(p,4,0)['mean'] for p in openers]
    lead=[openers[i] for i in by_score(scores)]
    results=[]
    for g in GOLD:
        items=across_prices(key,pool,g,lead)
        vals=[play(p,g,1)['mean'] for p in items]
        chosen=shortlist(pool,items,vals)
        stage=[play(items[i],g,2)['mean'] for i in chosen]
        finalists=[chosen[i] for i in by_score(stage)[:SIZES[1]]]
        options=[]
        for ix in finalists:
            p=items[ix]
            r=play(p,g,3,True)
            a=summarize(pool,p,r,seed(key,'choose'))
            options.append(dict(i=ix,mean=r['mean'],sd=r['sd'],digest=digest(pool,p,g),
                                burst=a['burst'][0],share=a['share'][0],hits=a['hits'],
                                inside=a['inBurst'],rite=a['rite'],over=a['excess'][0],
                                vapor=a['vapor'],melt=a['melt'],cost=spend(pool,p)))
        options.sort(key=lambda z:-z['mean'])
        results.append(dict(g=g,v=vals,chosen=chosen,stage=stage,options=options))
    sizes=[len(budgets(tuple(pool.chars),g)) for g in GOLD]
    require(counts==ledger(sizes),'trial count')
    return dict(series=VERSION,key=key,opening=scores,levels=results,counts=sizes,samples=dict(counts))


def unpack(job,pool,full=True):
    """Rebuild winners without reading held-out results or calling the simulator."""
    key=job['key']
    require(job['series']==VERSION and list(GOLD)==[z['g'] for z in job['levels']] and
            job['counts']==[len(budgets(tuple(pool.chars),g)) for g in GOLD] and
            job['samples']==ledger(job['counts']),'incorrect survey')
    openers=audition(key,pool)
    require(len(job['opening'])==ANCHORS and min(job['opening'])>0,'missing auditions')
    leaders=[openers[i] for i in by_score(job['opening'])]
    out={}
    for st in job['levels']:
        g=st['g']
        items=across_prices(key,pool,g,leaders)
        require(len(items)==len(st['v']) and min(st['v'])>0 and
                st['chosen']==shortlist(pool,items,st['v']) and len(st['stage'])==SIZES[0],
                'changed shortlist')
        ids=[st['chosen'][i] for i in by_score(st['stage'])[:SIZES[1]]]
        require({x['i'] for x in st['options']}==set(ids) and len(st['options'])==SIZES[1]
                and st['options']==sorted(st['options'],key=lambda t:(-t['mean'],ids.index(t['i']))),
                'changed selection')
        accepted=[]
        for row in st['options']:
            p=items[row['i']]
            require(row['mean']>0 and row['sd']>=0 and tuple(row['cost'])==spend(pool,p) and
                    (not full or row['digest']==digest(pool,p,g)),'invalid retained policy')
            accepted.append(p)
        out[g]=accepted
    return out


def save(path,doc):
    tmp=path.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(encode(doc),compresslevel=3,mtime=0))
    tmp.replace(path)


def take(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def main(root,workers,public_dir,limit):
    data=kits()
    c=setup(data)
    meta=setup_job(data,c)
    root.mkdir(exist_ok=True)
    group=root/'survey'
    group.mkdir(exist_ok=True)
    config=root/'spec.json'
    if config.exists():
        require(read(config)==meta,'different search')
    else:
        write(config,meta)
    tasks=meta['teams']
    dest=public_dir/LIVE if public_dir else None
    if dest and dest.exists():
        require(read(dest)[0]['series']==VERSION,'unrelated feed')
    if limit:
        require(dest is None and limit<=len(tasks),'no partial public run')
        tasks=tasks[:limit]
    def work(key):
        path=group/(key+'.gz')
        pool=pool_for(key,c)
        if path.exists():
            row=take(path)
            require(row['series']==VERSION and row['key']==key,'mismatched resume')
        else:
            try:
                row=sweep(key,pool,LOCAL.bench)
            except Exception:
                print('invalid survey',key,flush=True)
                raise
            save(path,row)
        return key,row['counts'],sum(row['samples'].values())
    total=0
    vectors=[0]*len(GOLD)
    start=time.monotonic()
    print('begin',len(tasks),meta['counts'],meta['trials'],flush=True)
    with ThreadPoolExecutor(workers,initializer=init,initargs=(c,Path('../dpsbench120'))) as ex:
        def safe(key):
            try:
                return work(key)
            except Exception as exc:
                print('pending',key,str(exc)[:200],flush=True)
                return key,None,0
        done=0
        for k,counts,samples in ex.map(safe,tasks):
            if counts is None:
                continue
            done+=1
            j=done
            total+=samples
            vectors=[a+b for a,b in zip(vectors,counts)]
            if j==1 or j%20==0 or j==len(tasks):
                print('survey',j,k,vectors,total,round(time.monotonic()-start),flush=True)
            if dest:
                public(dest,dict(series=VERSION,at=int(time.time()),latest=k,done=j,total=len(tasks),
                                 counts=vectors,targets=list(meta['counts'].values()),samples=total,
                                 planned=sum(meta['trials'].values())))
                dest.chmod(0o644)
    require(done==len(tasks) and (limit or (total==sum(meta['trials'].values()) and
            vectors==list(meta['counts'].values()))),
            'incomplete census')
    print('done',len(tasks),total,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('root',type=Path)
    ap.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    ap.add_argument('--limit',type=int,default=0)
    ap.add_argument('--public',type=Path)
    args=ap.parse_args()
    main(args.root,args.workers,args.public,args.limit)
