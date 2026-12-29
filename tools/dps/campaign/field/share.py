"""Use other rosters' search heats to propose plays before eliminating teams.

A shared build is a hypothesis. Only the new team's own simulation can make it
advance. Drop the gear, motion and investment of every absent character.
"""
from collections import defaultdict
from dataclasses import dataclass
import math

from ..live.rules import Plan
from ..model import require
from .pool import read
from .propose import transplant


@dataclass(frozen=True)
class Source:
    names: tuple
    key: str
    plan: Plan
    team: float
    personal: float
    price: int


class Exchange:
    """Index the best transferable policies by driver, bracket and actual cost."""
    def __init__(self,lib,points):
        self.groups=defaultdict(list)
        for (key,g),path in sorted(points.items()):
            row=read(path)
            require('finalists' in row and row.get('heats') and row.get('gold')==g and row.get('key')==key,
                    'exchange requires search results')
            if not row['finalists'] or not row['finalists'][0]['stable']:
                continue
            names=tuple(row['names'])
            pool=lib.party(names)
            require(key==pool.team.key,'invalid exchange roster')
            f=row['finalists'][0]
            p=Plan.decode(f['plan'])
            penalty=.55*f['sd']/math.sqrt(f['n'])
            entry=Source(names,key,p,f['mean']-penalty,f['personal']-penalty,g)
            self.groups[names[0],g].append(entry)
            if g==pool.low:
                self.groups[names[0],'low'].append(entry)
            if g==pool.high:
                self.groups[names[0],'full'].append(entry)

    def donors(self,pool,g,limit):
        """Alternate a close team, a high-scoring team and a personal leader."""
        names=pool.team.names
        which=[g]
        if g==pool.low:
            which.append('low')
        if g==pool.high:
            which.append('full')
        rows={}
        own=set(names[1:])
        for tag in which:
            for entry in self.groups[names[0],tag]:
                if entry.key==pool.team.key:
                    continue
                overlap=sum(a in own for a in entry.names[1:])
                fee=1/(1+.03*abs(entry.price-g))
                rank=entry.team*fee
                rows[entry.key]=(entry,(rank*(1+.27*overlap),rank,entry.personal*fee*(1+.08*overlap)))
        seen={}
        # Repeated winners may have nearly identical setups. Try other action
        # IDs first, then let the same one return with a different build.
        for unique in (True,False):
            for col in (0,1,2):
                if len(seen)>=limit:
                    return
                best=None
                for key,(entry,values) in rows.items():
                    if key in seen or unique and entry.plan.rotation[1] in seen.values():
                        continue
                    if best is None or values[col]>best[0]:
                        best=values[col],entry
                if best is not None:
                    entry=best[1]
                    seen[entry.key]=entry.plan.rotation[1]
                    yield entry

    def enrich(self,pool,g,seeds,limit):
        require(0<limit<=24,'invalid transfer budget')
        initial=dict.fromkeys(seeds)
        if not initial:
            return []
        focus=next(iter(initial))
        paths=[]
        for entry in self.donors(pool,g,6):
            q=transplant(pool,entry.names,entry.plan,g)
            r=focus.rotation
            # Keep the local support sequence and investment while borrowing
            # the donor's driver's motion, or try the whole compatible setup.
            motion=(r[0],q.rotation[1],*r[2:7],q.rotation[7])
            paths.append([q,focus._replace(rotation=motion),q._replace(rotation=r),
                          focus._replace(rotation=q.rotation)])
        result={}
        for block in zip(*paths):
            for p in block:
                if p in initial or p in result:
                    continue
                pool.check(p,g)
                result[p]=None
                if len(result)>=limit:
                    return list(result)
        return list(result)
