"""Convert legal input proposals to the free-first-constellation budget.

Only plans are copied. Never carry scores, validation seeds or diagnostics
between rule sets. Rebuild the level and roll limits for the revised budget.
"""
import argparse
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from .builds import Pool
from .catalog import read_catalog
from .composer import guard_release
from .roster import TEAMS
from .rules import FIRST_FREE, Plan, allocation, cost, validate
from .run import atomic, encode


def promote(pool, raw):
    plan=Plan.decode(raw)
    for i,name in enumerate(pool.team.names):
        if name in FIRST_FREE and not plan.members[i].cons:
            plan = plan.change(i,cons=1)
    gold=cost(plan,pool.team.names,pool.catalog)
    plan=pool.tier(guard_release(pool.team,plan),gold)
    validate(plan,pool.team,pool.catalog,gold)
    return gold,plan


def load(f):
    return json.loads(gzip.decompress(f.read_bytes()))


def migrate(pool, roots, offers):
    team = pool.team
    mapped = defaultdict(dict)
    def add(raw, priority):
        g,p = promote(pool,raw)
        if p not in mapped[g]:
            mapped[g][p] = priority
    for idx,root in enumerate(roots):
        for src in sorted((root/team.key).glob('*.json.gz')):
            record = load(src)
            d = record['detail']
            if (d['team']!=team.key or d['duration']!=120 or
                    tuple(m['name'] for m in d['members'])!=team.names):
                raise ValueError(f'incompatible proposal {src}')
            add(record['plan'], (0,idx,0))
            for i,raw in enumerate(record['shortlist'][:5]):
                add(raw,(2,idx,i))
    for root in offers:
        for f in sorted((root/team.key).glob('*.json.gz')):
            row = load(f)
            if row['team']!=team.key:
                raise ValueError('wrong proposal team')
            for i,raw in enumerate(row['options'][:10]):
                add(raw,(1 if i<3 else 3,0,i))
    # Fill gaps from the nearest lower and higher inputs after changing
    # precisely one unit of spend. Always retain a legal cold seed.
    for g in range(pool.low,pool.high+1):
        if not mapped[g]:
            for delta in (1,-1):
                for p in list(mapped.get(g-delta,{}))[:2]:
                    for step in pool.step(p,g,delta,wide=True):
                        add(step,(4,0,0))
        seed=guard_release(team,pool.seed(g))
        validate(seed,team,pool.catalog,g)
        mapped[g].setdefault(seed,(5,0,0))
    for g in range(pool.low,pool.high+1):
        rows=sorted(mapped[g],key=mapped[g].get)
        seen=set()
        diverse=[]
        for p in rows:
            sig=allocation(p,team.names,pool.catalog)
            if sig not in seen:
                diverse.append(p)
                seen.add(sig)
        order=list(dict.fromkeys([*rows[:3],*diverse[:5],*rows]))
        yield [team.key,g,dict(plan=order[0],shortlist=order[1:16])]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,action='append',required=True)
    p.add_argument('--offers',type=Path,action='append',default=[])
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    catalog=read_catalog()
    rows=[]
    counts=Counter()
    for team in TEAMS:
        for item in migrate(Pool(team,catalog),a.root,a.offers):
            rows.append(item)
            counts[team.key]+=1+len(item[2]['shortlist'])
    data=gzip.compress(encode(rows),mtime=0)
    if a.out.exists() and a.out.read_bytes()!=data:
        raise ValueError('refusing to replace a different seed file')
    atomic(a.out,data)
    print(len(counts),'teams',len(rows),'budgets',sum(counts.values()),'plans',
          len(data),hashlib.sha256(data).hexdigest())


if __name__=='__main__':
    main()
