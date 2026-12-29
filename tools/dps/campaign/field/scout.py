"""Exhaustive *roster* coverage at the indicated prices, followed by independent races.

The pass gives each legal trio one complete 120 s simulation at each price.
It never claims to enumerate all builds. Files are independent, deterministic
chunks so that stopped workers can resume and later rounds can read partial runs.
"""
import argparse
import atexit
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import combinations, islice
from pathlib import Path
import random
import time

from ..live.bench import Bench, InvalidRotation, stable_seed
from ..model import require
from .moves import render
from .edition import rite,LIYUE
from .pool import DRIVERS, VERSION, Library, read, save, valid_performance

BENCH = LIB = ARGS = None


def init(args):
    global BENCH, LIB, ARGS
    ARGS=args
    LIB=Library(args.catalog)
    BENCH=Bench(args.binary)
    atexit.register(BENCH.close)


def groups(lib, driver, price, version, tiers=(1,2,3,4),rite_only=False,scope='all'):
    """Canonical roster stream. The nonrite pass complements rite-only.

    The changed-ally pass also covers Shenhe, Zhongli, etc. in lineups with
    no complementary trait. Non-Liyue drivers cannot qualify by themselves.
    """
    require(scope in ('all','nonrite','changed-ally') and
            (not rite_only or scope=='all'),'invalid survey filter')
    revised=frozenset(LIYUE)
    base=int(driver not in lib.free)
    ceiling=4 if price in ('low','full') else int(price)
    eligible=[name for name in lib.keys if name!=driver and (ceiling>base or name in lib.free)]
    random.Random(stable_seed(version,driver,'ordering')).shuffle(eligible)
    for allies in combinations(eligible,3):
        low=base+sum(k not in lib.free for k in allies)
        if low not in tiers or low>ceiling or rite_only and not rite((driver,*allies)):
            continue
        if scope=='nonrite' and rite((driver,*allies)):
            continue
        if scope=='changed-ally' and revised.isdisjoint(allies):
            continue
        yield tuple(sorted(allies))


def screen(work):
    key,idx,triples=work
    root=ARGS.out/key
    path=root/f'{idx:04d}.json.gz'
    if path.exists():
        return 0,0
    start=time.monotonic()
    rows,errors=[],Counter()
    fallback=Counter()
    seeds={mode:stable_seed(ARGS.version,'rosters',key,mode) for mode in ARGS.levels}
    for allies in triples:
        pool=LIB.party((key,*allies))
        item=[allies]
        for level in ARGS.levels:
            g=pool.high if level=='full' else pool.low if level=='low' else int(level)
            p=pool.preset(g,ARGS.scheme)
            if ARGS.openings:
                from .training import apply_opening
                p=apply_opening(pool,p,g,ARGS.openings[key])
            if not rows:
                pool.check(p,g)
            cfg=render(pool,p,1)
            try:
                r=BENCH.run(cfg,1,seeds[level],'')
            except InvalidRotation as exc:
                if ARGS.repair:
                    from .propose import replace
                    fallback[str(exc)[:170]]+=1
                    # Preserve the investment, seed and roster. Retrying
                    # only invalid inputs cannot select a lucky damage roll.
                    r=None
                    for move in range(min(12,pool.dims[1])):
                        if move==p.rotation[1]:
                            continue
                        try:
                            r=BENCH.run(render(pool,replace(p,1,move),1),1,seeds[level],'')
                            break
                        except InvalidRotation as retry:
                            fallback[str(retry)[:170]]+=1
                    if r is None:
                        backup=pool.preset(g,ARGS.scheme)
                        backup=replace(backup,5,0)
                        # Short, legal bursts and skills avoid an ally's
                        # jump-triggered action when no owner input can.
                        for slot,n in enumerate(pool.team.names[1:],2):
                            index=next((i for i,(tag,_) in enumerate(pool.moves[n])
                                        if tag in ('E','Q','EQ','QE')),0)
                            backup=replace(backup,slot,index)
                        r=BENCH.run(render(pool,backup,1),1,seeds[level],'')
                else:
                    errors[str(exc)[:170]]+=1
                    item.append([0,0,0,0,g])
                    continue
            m=r['members'][0]
            ok=int(valid_performance(r,strict=False))+int(valid_performance(r))
            item.append([round(r['mean'],2),round(m['damage']/120,2),round(m['fieldFrames']/60,2),ok,g])
        rows.append(item)
    count=len(rows)*len(ARGS.levels)-sum(errors.values())
    require(count>0,f'no valid simulations: {errors}')
    save(path,dict(driver=key,chunk=idx,rows=rows,seeds=seeds,errors=errors,levels=ARGS.levels,
                   samples=count,seconds=round(time.monotonic()-start,3),fallback=fallback))
    return count,len(rows)


def tasks(args):
    lib=Library(args.catalog)
    streams={k:groups(lib,k,args.levels[0],args.version,args.tiers,args.rite_only,args.scope)
             for k in args.drivers}
    i=0
    while streams:
        for k in list(streams):
            batch=list(islice(streams[k],args.chunk))
            if not batch:
                del streams[k]
            elif not (args.out/k/f'{i:04d}.json.gz').exists():
                yield k,i,batch
        if (args.out/'pause').exists():
            return
        i+=1


def main():
    from concurrent.futures import FIRST_COMPLETED, wait
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('binary','catalog','out'):
        p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--version',default=VERSION)
    p.add_argument('--levels',type=lambda s:s.split(','),default=['4','full'])
    p.add_argument('--scheme',choices=('carry','weapon','even','allies'),default='carry')
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--chunk',type=int,default=2048)
    p.add_argument('--drivers',type=lambda s:s.split(','),default=list(DRIVERS))
    p.add_argument('--tiers',type=lambda s:list(map(int,s.split(','))),default=[1,2,3,4])
    p.add_argument('--openings',type=Path)
    p.add_argument('--rite-only',action='store_true')
    p.add_argument('--repair',action='store_true',help='retry unplayable inputs at the same seed')
    p.add_argument('--scope',choices=['all','nonrite','changed-ally'],default='all')
    args=p.parse_args()
    require(1<=args.workers<=64 and 1<=args.chunk<=32768,'bad queue size')
    require(set(args.drivers)<=set(DRIVERS),'bad focus')
    require(args.tiers and set(args.tiers)<={0,1,2,3,4},'bad tiers')
    require(args.levels and all(m in ('0','1','2','3','4','8','12','16','24','full','low') for m in args.levels)
            and all(m=='full' or int(m)>=4 for m in args.levels[1:]),'bad prices')
    args.out.mkdir(exist_ok=True,parents=True)
    sha=lambda f:sha256(f.read_bytes()).hexdigest()
    spec=dict(engine=sha(args.binary),catalog=sha(args.catalog),version=args.version,
              levels=args.levels,scheme=args.scheme,chunk=args.chunk,drivers=args.drivers)
    if args.tiers!=[1,2,3,4]:
        spec['tiers']=args.tiers
    if args.rite_only:
        spec['riteOnly']=True
    if args.repair:
        spec['repair']=True
    if args.scope!='all':
        spec['scope']=args.scope
    if args.openings:
        spec['openings']=sha(args.openings)
        args.openings=read(args.openings)['drivers']
    manifest=args.out/'manifest.json'
    if manifest.exists():
        require(read(manifest)==spec,'input mismatch: use a fresh run directory')
    save(manifest,spec)
    start=time.monotonic()
    added=rows=chunks=0
    it=iter(tasks(args))
    pending=set()
    print('start',spec,flush=True)
    with ProcessPoolExecutor(args.workers,initializer=init,initargs=(args,)) as ex:
        while True:
            while len(pending)<args.workers*2 and not (args.out/'pause').exists():
                task=next(it,None)
                if task is None:
                    break
                pending.add(ex.submit(screen,task))
            if not pending:
                break
            done,pending=wait(pending,return_when=FIRST_COMPLETED)
            for f in done:
                n,m=f.result()
                added+=n
                rows+=m
                chunks+=1
            sec=time.monotonic()-start
            if chunks<10 or chunks%5==0:
                print(chunks,rows,added,round(sec,1),round(added/sec,1),'samples/s',flush=True)
    print('paused' if (args.out/'pause').exists() else 'finished',chunks,rows,added,flush=True)


if __name__=='__main__':
    main()
