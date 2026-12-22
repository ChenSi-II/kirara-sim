"""Deep variable-length charge search on fixed equipment for Yanfei and Nicole.

The corpus consists exclusively of two-sample training runs. No validation
values, trial ranks from other budgets, or paired controls enter the network.
Each gold has its own population with no scheduling dependencies.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import hashlib
import itertools
from pathlib import Path
from random import Random
import time

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .discover import digest, inflate
from .duet import PHRASES, bounds, chain, pack
from .engine import Bench, SEED_SPACE, stable_seed
from .guide import parents
from .network import NICOLE
from .ranker import holdout
from .roster import BY_KEY
from .rules import DURATION, Plan, render, validate
from .run import atomic, encode, load_latest
from .search import search_version

VERSION = 'charge-search-1'
BASE = (0, 0, 1, 2, 3, 5, 6, 7, 7, 9, 10, 12, 13, 14, 14, 15)
MULTI = (*BASE, *range(16, len(PHRASES)))
N = 2


def make(p, support, opening, gate, positions, end, after, stop, fallback, count, off):
    """Keep the full input reproducible and remove dormant second-E fields."""
    positions = list(positions[:10])
    if len(positions)<2:
        positions.append(0)
    positions[0] %= 16
    if end and len(positions)<3 and after==0:
        after=len(positions)
    if not end:
        after=0
    after=min(after,len(positions))
    return pack(p._replace(rotation=support),opening,gate,positions,end,after,stop,fallback,
                count,off,*support[12:14])


def extend(p, q, rng):
    r=q.rotation
    if len(r)>14:
        return Plan(p.members,r)
    if len(r)==6:
        t=(*r, 1, 0, 2, 0, 2, 2, 0, 7 if r[5] else 0)
        return make(p,t,rng.choice((1,3,5,7)),0,[rng.choice(BASE)]*rng.randint(4,7),
                    rng.choice((1,2,9,16)),0,0,1,3,0)
    o,a,n,b,m,end=r[6:12]
    code=(0,1,2,2,1,2,2,2,3,3,6,4,5,9,10,6,8,9,12,10,9,13)[end]
    positions=[a]*(n+1)+[b]*(m+1)+([1] if end==7 else [0] if end in (3,6,20) else [])
    where=n+1 if end in (4,5) else n+m+2
    opening=o if o<8 else 1 if o%2==0 else 7
    off=b if b in (1,2,4,5,6) else 1 if end%2 else 5
    return make(p,r,opening,3 if o>=14 else 0,positions,code,where,0,off,min(4,2+m),
                0 if opening&1 else 1)


def draw(pool, parent, donors, rng, i):
    """Cover every support order and Nicole block even in the first pass."""
    q=extend(parent,rng.choice(donors),rng)
    r=list(q.rotation)
    if i<48 or i%4!=1:
        r[0]=(i//8)%6
        r[4]=i%8
    if i%4==0:
        r[2:4]=[rng.randrange(n) for n in pool.dims[2:4]]
        r[12]=rng.randrange(10)
        r[13]=rng.randrange(8) if pool.dims[5]>1 else 0
    if i%9==2:
        seq=chain(r)
    else:
        count=rng.choice((2,3,4,4,5,5,5,6,6,6,7,7,8,9,10))
        kind=rng.choice(BASE)
        seq=[kind]+[kind if rng.random() < .48 else rng.choice(MULTI) for _ in range(count-1)]
    e=rng.choice((0,0,2,4,8,9,11,12,16,17,18,20,rng.randrange(22)))
    return make(parent,r,rng.randrange(16),rng.choice((0,0,0,1,2,3,4)),seq,e,
                rng.choice((0,0,0,3,4,5,6,7,len(seq))),rng.randrange(6),
                rng.choice(BASE),rng.randint(1,5),rng.randrange(6))


def change(pool, p, q, rng):
    """Point edits, motif reversal, insertion/deletion, crossover and timing."""
    r=list(p.rotation)
    z=q.rotation
    c=list(chain(r))
    axes=(*pool.dims,16,16,5,16,5,22,10,8 if pool.dims[-1]>1 else 1,*bounds(r)[:3])
    for _ in range(rng.choice((1,1,1,2,2,3,4,6))):
        op=rng.randrange(20)
        pos=rng.randrange(len(c))
        if op<6:
            c[pos]=rng.choice(BASE if not pos else MULTI)
        elif op==6:
            if len(c)<10 and (len(c)==2 or rng.random()<.55):
                c.insert(pos+1,rng.choice(MULTI))
            elif len(c)>2:
                c.pop(pos)
        elif op==7:
            j=rng.randint(pos+1,len(c))
            c[pos:j]=reversed(c[pos:j])
        elif op==8:
            j=rng.randint(pos+1,len(c))
            c[pos:j]=[rng.choice(MULTI)]*(j-pos)
        elif op==9:
            c[pos:]=chain(z)[rng.randrange(len(chain(z))):]
        elif op==10:
            for j in (0,2,3,4,12,13):
                if rng.random() < .7:
                    r[j]=z[j]
        elif op==11:
            for j in (6,8,9,10,11,14,15,16):
                if rng.random()<.5:
                    r[j]=z[j]
        elif op==12:
            r[11]=rng.randrange(22)
            r[14]=rng.choice((0,0,3,4,5,6,7,len(c)))
        else:
            j=rng.choice((0,2,3,4,6,8,9,10,11,12,13,14,15,16))
            if axes[j]>1:
                r[j]=(r[j]+rng.randrange(1,axes[j]))%axes[j]
    return make(p,r,r[6],r[8],c,r[11],r[14],r[15],r[9],r[10]+1,r[16])


def signature(r):
    return (len(r),r[7],int(bool(r[11])),r[14]==0)


def representatives(items, n):
    """Protect different flow lengths, energy strategies and reaction coverage."""
    ranked=sorted(items,key=lambda k:-items[k][0])
    out=dict.fromkeys(ranked[:max(1,n//4)])
    for key in (lambda r:r[0],lambda r:r[4],signature,lambda r:(r[8],r[9],r[16])):
        seen=set()
        for r in ranked:
            t=key(r)
            if t in seen:
                continue
            seen.add(t)
            out[r]=None
            if len(seen)>=max(2,n//8):
                break
    eligible=[r for r in ranked if items[r][0]>.92*items[ranked[0]][0]]
    for ix in (1,2,3):
        out[max(eligible,key=lambda r:items[r][ix])]=None
    out.update(dict.fromkeys(ranked[:n]))
    return list(out)[:n]


def starting(pool,p,donors,rng):
    for d in donors:
        yield extend(p,d,rng)
    # A tractable full grid of real, common strings. Hybrid paths are
    # generated in addition, not instead of these equal-length controls.
    r=extend(p,p,rng).rotation
    for mode,count,end in itertools.product((0,1,7,14),(4,5,6,7),(0,2,16)):
        yield make(p,r,1,0,[mode]*count,end,0,0,1,3,0)
    for i in itertools.count():
        yield draw(pool,p,donors,rng,i)


def variations(pool,p,donors,leaders,rng):
    for i in itertools.count():
        if i%9==0:
            yield draw(pool,p,donors,rng,rng.randrange(1<<18))
        else:
            a=leaders[0] if i%5==0 else rng.choice(leaders)
            b=rng.choice(leaders)
            yield change(pool,a,b,rng)


def script_id(script):
    # Equivalent executable scripts count only once per population.
    return hashlib.sha256(script.split('\n',1)[1].encode()).digest()[:16]


def measure(bench,pool,g,p,seed,n=N):
    validate(p,pool.team,pool.catalog,g)
    raw=bench.run(render(p,pool.team,DURATION,n),n,seed,pool.team.goal,False)
    c=raw['members']
    return [round(raw['mean'],3),round(raw['success']/max(1,raw['eligible']),5),
            c[0]['bursts'],c[0]['skills'],c[3]['bursts'],raw['eligible']]


def grow(bench,pool,g,p,donors,rng,seed,depth,rounds,progress):
    explored,attempts={},set()
    population,history={},[]
    for epoch in range(rounds+1):
        count=depth//5 if epoch==0 else depth//5+(depth-depth//5)*epoch//rounds
        if not epoch:
            stream=starting(pool,p,donors,rng)
        else:
            lead=[Plan(p.members,r) for r in representatives(population,32)]
            stream=variations(pool,p,donors,lead,rng)
        for i,q in enumerate(stream):
            if len(explored)>=count:
                break
            require(i<max(5000,(count-len(explored))*80), 'stalled charge search')
            if q.rotation in attempts:
                continue
            attempts.add(q.rotation)
            script=render(q,pool.team,DURATION,N)
            sign=script_id(script)
            if sign in explored:
                continue
            require(q.members==p.members,'training pair changed equipment')
            res=measure(bench,pool,g,q,seed)
            explored[sign]=[q.rotation,*res]
            if res[-1]:
                population[q.rotation]=res
            if len(explored)%64==0:
                progress(len(explored),epoch)
        require(population and len(explored)==count,'empty charge search')
        history.append([count,max(v[0] for v in population.values())])
    return dict(parent=p,trials=list(explored.values()),rounds=history,
                picks=representatives(population,32))


def initial(args,pool,g):
    team=pool.team.key
    src=inflate(args.discover/team/f'{g:02d}.json.gz')
    require((src['team'],src['gold'])==(team,g),'wrong source point')
    baseline=read_checkpoint(args.root,team,g,1)
    require(baseline['detail']['phase']==1,'expected frozen phase 1')
    return parents(pool,src,baseline,args.parents)


def targets(args):
    keys=args.teams.split(',')
    require(keys and len(set(keys))==len(keys) and set(keys)<=NICOLE,'requires Yanfei and Nicole')
    levels={}
    catalog=read_catalog()
    for k in keys:
        pool=Pool(BY_KEY[k],catalog)
        for g in range(pool.low,pool.high+1):
            if args.gold is not None and g!=args.gold:
                continue
            levels.setdefault((g-pool.low)%5,[]).append((k,g))
    jobs=[item for k in (1,2,3,4,0) for item in levels.get(k,[])]
    require(jobs,'empty selection')
    return jobs


def file_at(root,k,g):
    return root/k/f'{g:02d}.json.gz'


def work_at(root,k,g):
    return root/k/f'{g:02d}.work'


def stamp(file,k,g,mode,done,total,epoch,limit,samples):
    atomic(file,encode(dict(team=k,gold=g,mode=mode,at=int(time.time()),done=done,
                            total=total,epoch=epoch,rounds=limit,samples=samples)))


def store(file,batch):
    atomic(file,gzip.compress(encode(batch),compresslevel=3,mtime=0))


def lane(args,jobs):
    bench=Bench(args.binary)
    catalog=read_catalog()
    try:
        for k,g in jobs:
            if (args.out/'pause').is_file():
                break
            pool=Pool(BY_KEY[k],catalog)
            path=file_at(args.out,k,g)
            if path.is_file():
                continue
            state=work_at(args.out,k,g)
            start=time.monotonic()
            seed=stable_seed(SEED_SPACE,VERSION,k,g,'training')
            rng=Random(stable_seed(SEED_SPACE,VERSION,k,g,'draw'))
            selected,donors=initial(args,pool,g)
            groups=[]
            planned=len(selected)*args.depth
            def pulse(n,j):
                count=len(groups)*args.depth+n
                stamp(state,k,g,'corpus',count,planned,j,args.rounds,count*N)
            for parent in selected:
                pulse(0,0)
                run=grow(bench,pool,g,parent,donors,rng,seed,args.depth,args.rounds,pulse)
                groups.append(run)
            seconds=round(time.monotonic()-start,2)
            data=dict(team=k,gold=g,version=VERSION,seed=seed,hold=holdout(pool,g),groups=groups,
                      samples=N*planned,measured=planned,seconds=seconds,at=int(time.time()))
            store(path,data)
            stamp(state,k,g,'done',planned,planned,args.rounds,args.rounds,planned*N)
            print(data['at'],k,g,planned,planned*N,len(groups),round(planned*N/seconds,1),seconds,flush=True)
    finally:
        bench.close()


def settings(args,info):
    file=args.out/'settings.json'
    args.out.mkdir(parents=True,exist_ok=True)
    if file.exists():
        require(load_latest(file)==info,'use a new directory after a policy change')
    else:
        atomic(file,encode(info))
    for key in args.teams.split(','):
        (args.out/key).mkdir(exist_ok=True)


def run_lanes(args,jobs,worker):
    pending=[(k,g) for k,g in jobs if not file_at(args.out,k,g).exists()]
    print('started',int(time.time()),len(pending),'of',len(jobs),args.workers,flush=True)
    if args.workers==1:
        worker(args,pending)
    elif pending:
        with ProcessPoolExecutor(max_workers=args.workers) as w:
            futures=[w.submit(worker,args,pending[j::args.workers]) for j in range(args.workers)]
            for f in as_completed(futures):
                f.result()
    print('remaining',sum(not file_at(args.out,k,g).exists() for k,g in jobs),flush=True)


def arguments(p):
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--discover',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--teams',required=True)
    p.add_argument('--workers',type=int,choices=range(1,5),default=1)
    p.add_argument('--gold',type=int)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--parents',type=int,default=3,choices=range(1,5))
    p.add_argument('--depth',type=int,default=2048)
    p.add_argument('--rounds',type=int,default=16)
    args=p.parse_args()
    require(2<=args.rounds<=64 and args.depth>=max(512,32*args.rounds),'search depth')
    jobs=targets(args)
    engine=digest(args.binary)
    for meta in (args.discover/'settings.json',args.root/'manifest.json'):
        data=load_latest(meta)
        require(data['engine']==engine and data['seedSpace']==SEED_SPACE,'scenario')
    settings(args,dict(engine=engine,seedSpace=SEED_SPACE,version=VERSION,n=N,depth=args.depth,
                       parents=args.parents,rounds=args.rounds,search=search_version(),code=digest(Path(__file__))))
    run_lanes(args,jobs,lane)


if __name__=='__main__':
    main()
