"""Continuous per-gold sweeps with exact marginal investment and cross-team transfer.

Parallelise across teams, never across points in one sweep. Refit in opposite
directions in successive rounds. Only search checkpoints may act as parents.
"""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from . import batch
from .pool import Library, read, save
from .propose import transplant, resize
from .qualify import load_points, seeds_for
from .race import Race, BUDGETS


def peer_availability(points):
    grouped=defaultdict(list)
    for (key,g),path in sorted(points.items()):
        grouped[g].append((key,path))
    return grouped


@lru_cache(maxsize=1024)
def peer(path):
    row=read(path)
    return row['names'],row['finalists'][0]


def gather_peers(pool,g,grouped,limit=4):
    # Only use cross-team parents at the same price. The identities and
    # equipment of characters that leave the party never migrate with them.
    k=pool.team.names[0]
    viable=[]
    own=set(pool.team.names)
    for key,path in grouped.get(g,[]):
        if key==pool.team.key or not key.startswith(k+'-'):
            continue
        names,f=peer(path)
        overlap=len(own.intersection(names))-1
        if not overlap:
            continue
        value=f['mean']*(1 if f['stable'] else .8)
        viable.append((value*(1+.10*overlap),key,names,f))
    for _,key,names,f in sorted(viable,reverse=True)[:limit]:
        yield transplant(pool,names,Plan.decode(f['plan']),g)


def previous_rounds(roots):
    """Keep distinct source paths even if several rounds tested the same gold."""
    points={}
    previous=defaultdict(list)
    for root in roots:
        for token,path in load_points([root]).items():
            if token in points:
                previous[token].append(points[token])
            points[token]=path
    return points,previous


def prepare(lib,teams,points,reverse=False,peers=3,*,retain=False,packed=False,previous=None):
    grouped=peer_availability(points)
    own=defaultdict(dict)
    for (key,g),path in points.items():
        own[key][g]=path
    items=[]
    for key,t in teams.items():
        pool=lib.party(tuple(t['names']))
        prices=list(range(pool.low,pool.high+1))
        if reverse:
            prices.reverse()
        steps=[]
        for g in prices:
            bases=seeds_for(pool,g,own[key],limit=24,neighbors=3)
            others=list(gather_peers(pool,g,grouped,limit=peers)) if peers else []
            step=dict(gold=g,seeds=list(dict.fromkeys(bases+others)),
                      primary=int(g in own[key]),peers=len(others))
            if retain and step['primary']:
                from .moves import render
                from .race import fingerprint
                # Grid, checkpoint and upward sweep can all have winners at
                # the same price. Compare them on the new final seeds, not
                # by discarding all but the last directory in --parents.
                prior=(previous or {}).get((key,g),())
                protected={}
                for path in [own[key][g],*reversed(prior)]:
                    names,f=peer(path)
                    p=Plan.decode(f['plan'])
                    pool.check(p,g)
                    require(tuple(names)==pool.team.names and fingerprint(render(pool,p,1))==f['id'],
                            'changed incumbent in ladder')
                    protected.setdefault(f['id'],p)
                step['seeds']=list(dict.fromkeys([*protected.values(),*step['seeds']]))
                step['protect']=len(protected)
                step['retain']=True
            steps.append(batch.pack(step) if packed else step)
        items.append(dict(key=key,names=pool.team.names,steps=steps))
    return sorted(items,key=lambda j:(-len(j['steps']),j['key']))


def propagate(pool,prev,g,rng,managed=True):
    require(abs(g-prev['gold'])==1,'non-adjacent price')
    for i,f in enumerate(prev['finalists'][:3]):
        p=Plan.decode(f['plan'])
        if not i:
            # One of the few places where testing *every* legal new weapon
            # is appropriate. Shuffle paid alternatives within each slot.
            narrow=list(pool.step(p,g,g-prev['gold']))
            yield from narrow
            if managed:
                options=[q for q in pool.step(p,g,g-prev['gold'],True) if q not in narrow]
                rng.shuffle(options)
                yield from options[:10]
        else:
            yield resize(pool,p,g,rng)


def sweep(item):
    args=batch.ARGS
    pool=batch.LIB.party(tuple(item['names']))
    require(pool.team.key==item['key'],'bad team')
    prev=None
    samples=errors=trials=0
    for step in item['steps']:
        g=step['gold']
        target=batch.location(args.out,item['key'],g)
        if target.exists():
            prev=read(target)
            continue
        if (args.out/'pause').exists():
            break
        rng=random.Random(stable_seed(args.id,item['key'],g,'adjacent'))
        parents=[Plan.decode(p) for p in batch.extract(step)]
        around=list(propagate(pool,prev,g,rng)) if prev else []
        keep=step.get('protect',1)
        seeds=list(dict.fromkeys([*parents[:keep],*around,*parents[keep:]]))
        budget=BUDGETS[step.get('budget',args.budget)]
        race=Race(pool,batch.BENCH,g,args.id,budget,namespace=args.version)
        retain=step.get('retain',False)
        row=race.run(seeds,keep=args.keep,protect=keep if retain else (4 if step['primary'] else 2),
                     retain=retain)
        row.update(related=step['peers'],adjacent=len(around))
        save(target,row)
        samples+=row['samples']
        errors+=sum(row['errors'].values())
        trials+=row['unique']
        prev=row
    return trials,samples,errors


def main():
    ap=batch.cli(__doc__)
    ap.add_argument('--prepare',type=Path)
    ap.add_argument('--parents',type=Path,nargs='*',default=[])
    ap.add_argument('--peers',type=int,default=3)
    ap.add_argument('--reverse',action='store_true')
    ap.add_argument('--retain',action='store_true',help='retest all distinct prior winners in each final heat')
    args=ap.parse_args()
    if args.prepare:
        doc=read(args.prepare)
        if args.retain:
            from .personal import check_inputs
            require(check_inputs(args.parents,args.catalog)[0]['engine']==batch.digest(args.binary),
                    'ladder engine mismatch')
        points,previous=previous_rounds(args.parents)
        items=prepare(Library(args.catalog),doc['teams'],points,args.reverse,args.peers,
                      retain=args.retain,packed=True,previous=previous)
        save(args.source,dict(teams=doc['teams'],sweeps=items))
    else:
        items=read(args.source)['sweeps']
    require(len({j['key'] for j in items})==len(items) and items,'unique teams')
    points=sum(len(i['steps']) for i in items)
    batch.run(args,items,task=sweep,extra=dict(points=points))


if __name__=='__main__':
    main()
