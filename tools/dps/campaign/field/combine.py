"""Combine separately tested gear and input choices at key prices.

Every suggestion is simulated. The beam orders combinations of *disjoint*
edits using first-pass results only. A sum of estimated gains is never a DPS
observation or an entry in the ranking.
"""
import argparse
from collections import Counter,defaultdict
from itertools import islice,permutations
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import levels,freeze,valid_rolls
from ..model import require
from .batch import digest,pack
from .blend import apply,delta
from .edition import DRIVERS,VERSION,prices,schedule
from .grid import offers
from .ladder import peer_availability
from .moves import render
from .neighborhood import capital,weave
from .personal import check_inputs
from .pool import Library,read,save
from .qualify import rankval
from .race import fingerprint
from .refine import assemble,leaders,record_points


def combine(base,ordered,values,g,*,width=44,depth=5):
    """Retain several top alternatives per slot, including non-improvers.

    Because every edit originates at the same legal, equal-spend baseline,
    only the level cap can couple otherwise disjoint equipment slot edits.
    A held level swap or price transfer is kept as one indivisible change.
    """
    groups=defaultdict(list)
    seen=set(ordered)
    for p in ordered:
        d=delta(base,p)
        if not d or len(d)>6:
            continue
        key=tuple(d)
        if len(groups[key])<4:
            groups[key].append((values[p]-values[base],d))
    candidates=[(gain,mod) for entries in groups.values() for gain,mod in entries]
    candidates.sort(key=lambda row:-row[0])
    # Rotate the leading choice across slots before considering near-ties
    # from the same slot. This keeps a noisy driver sweep from dominating.
    first=set()
    options=[]
    for row in candidates:
        key=tuple(row[1])
        if key not in first:
            options.append(row)
            first.add(key)
    options=options[:32]+[x for x in candidates if x not in options][:40]
    beam=[(0,{},0)]
    for layer in range(depth):
        stage={}
        for v,kept,begin in beam:
            for j in range(begin,len(options)):
                value,change=options[j]
                if not kept.keys().isdisjoint(change):
                    continue
                edited={**kept,**change}
                candidate=apply(base,edited)
                if sum(m.level==100 for m in candidate.members)>levels(g):
                    continue
                if candidate not in stage or stage[candidate][0]<v+value:
                    stage[candidate]=(v+value,edited,j+1)
        if not stage:
            break
        ranked=sorted(stage,key=lambda p:-stage[p][0])
        first=set()
        different=[]
        for p in ranked:
            signature=tuple(sorted(stage[p][1]))
            if signature not in first:
                first.add(signature)
                different.append(p)
        beam=[]
        picks=dict.fromkeys([*different[:width//2],*ranked])
        for p in islice(picks,width*2):
            if layer and p not in seen:
                seen.add(p)
                yield p
            if len(beam)<width:
                beam.append(stage[p])


def rolls(pool,p,g):
    """One or two existing rolls can cross crit or recharge thresholds."""
    def shift(slot):
        b=p.members[slot]
        r=dict(b.rolls)
        for units in (1,2,4):
            for src,dst in permutations(dict.fromkeys([*r,'er','cr','cd']),2):
                if r.get(src,0)<units:
                    continue
                opts=freeze({**r,src:r[src]-units,dst:r.get(dst,0)+units})
                if valid_rolls(b.mains,opts,g):
                    yield p.change(slot,rolls=opts)
    yield from weave([shift(i) for i in range(4)])


def nominations(teams,histories,slots,price_list,margin=.012,driver_limit=DRIVERS):
    """Anchor actual-driver extremes and the strongest lineup at each price."""
    by_price=defaultdict(list)
    for key,t in teams.items():
        k=t['names'][0]
        if k not in driver_limit:
            continue
        for g in schedule(t):
            fs=histories.get((key,g))
            if not fs:
                continue
            v=leaders(fs[-1])[0]
            if v['stable']:
                by_price[k,g].append((rankval(v),key))
    picks={}
    for k in driver_limit:
        lo=prices(k).start
        hi=prices(k).stop-1
        for g in sorted({lo,hi,*price_list}):
            group=sorted(by_price[k,g],reverse=True)
            if not group:
                continue
            n=slots if g==4 else min(2,slots) if g in (lo,hi,12) else 1
            if n<len(group) and group[n][0]>=group[0][0]*(1-margin):
                n+=1
            for i,(_,key) in enumerate(group[:n],1):
                picks[key,g]=i
    return picks


def expanded(pool,g,parents,protect):
    seeds={}
    stats=Counter()
    def add(tag,p):
        pool.check(p,g)
        script=fingerprint(render(pool,p,1))
        if script not in seeds:
            seeds[script]=p
            stats[tag]+=1
    for p in parents:
        add('parent',p)
    require(protect<=len(seeds),'lost incumbent')
    first=parents[0]
    rng=random.Random(stable_seed(VERSION,'combine',pool.team.key,g))
    for tag,q in offers(pool,first,g,rng):
        add(tag,q)
    for q in rolls(pool,first,g):
        add('rolls',q)
    for q in islice(capital(pool,first,g,rng),150):
        add('funding',q)
    for q in pool.level_moves(first,g):
        add('level',q)
    return list(seeds.values()),dict(stats)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sources',nargs='+',type=Path)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--teams',type=Path,required=True)
    ap.add_argument('--levels',type=lambda s:list(map(int,s.split(','))),default=[1,2,3,4,5,6,8,12,16,24])
    ap.add_argument('--drivers',type=lambda s:s.split(','),default=DRIVERS)
    ap.add_argument('--four',type=int,default=4)
    ap.add_argument('--margin',type=float,default=.012)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--only',type=lambda s:list(map(int,s.split(','))))
    args=ap.parse_args()
    require(set(args.drivers)<=set(DRIVERS) and 0<=args.margin<=.05 and 1<=args.four<=12,'wrong settings')
    check_inputs(args.sources,args.catalog)
    teams=read(args.teams)['teams']
    lib=Library(args.catalog)
    history=record_points(teams,args.sources)
    points=nominations(teams,history,args.four,args.levels,args.margin,args.drivers)
    if args.only:
        points={(k,g):v for (k,g),v in points.items() if g in args.only}
    require(points,'no stable challengers')
    print('candidates',len(points),'by cost',dict(Counter(g for k,g in points)),flush=True)
    if not args.out:
        return
    grouped=peer_availability({k:files[-1] for k,files in history.items()})
    work=[]
    sums=Counter()
    attempts=largest=0
    for (key,g),rank in points.items():
        pool=lib.party(tuple(teams[key]['names']))
        parents,protect=assemble(pool,g,history,grouped,4,retain=True)
        seeds,counts=expanded(pool,g,parents,protect)
        trial='junction2' if g==4 else 'junction'
        sums.update(counts)
        largest=max(largest,len(seeds))
        attempts+=len(seeds)*(1+int(g==4))
        work.append(pack(dict(key=key,names=pool.team.names,gold=g,seeds=seeds,
                    protect=protect,retain=True,budget=trial,connected=dict(total=len(seeds),kinds=counts,rank=rank))))
        if len(work)%30==0:
            print(len(work),'of',len(points),attempts,'initial draws',flush=True)
    print('jobs',len(work),'largest',largest,'spend before crossover',attempts,'by kind',dict(sums),flush=True)
    save(args.out,dict(teams=teams,jobs=work,inputs=[digest(r/'manifest.json') for r in args.sources]))


if __name__=='__main__':
    main()
