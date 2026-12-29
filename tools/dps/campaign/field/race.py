"""Candidate races with common random numbers, local search and new-seed reviews.

The search process never reads any final validation score. Each heat compares
scripts under matched seeds. A new heat always reruns its own entrants.
"""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import math
import random
from statistics import stdev
import time

from ..live.bench import InvalidRotation, stable_seed
from ..live.rules import allocation
from ..model import require
from .moves import render
from .neighborhood import Coverage, equipment
from .pool import VERSION, inspect, valid_performance
from .edition import QIXUAN,attacks
from .propose import cross, edits, nudge, opening, random_start, replace


@dataclass(frozen=True)
class Budget:
    probes: int
    attempts: int
    batch: int
    heats: tuple
    coverage: bool = False
    equipment: bool = False
    guard: bool = False
    drills: bool = False
    blend: bool = False
    combine: bool = False


BUDGETS={
    'junction': Budget(1320,1,82,((30,6),(12,20),(6,72)),guard=True,drills=True,blend=True,combine=True),
    'junction2':Budget(1480,2,84,((38,8),(15,32),(8,112)),guard=True,drills=True,blend=True,combine=True),
    'partner': Budget(6,1,6,((2,2),(1,4))),
    'pair':    Budget(14,1,14,((4,2),(2,6))),
    'duo':     Budget(68,1,30,((6,4),(3,12)),blend=True),
    'champion':Budget(720,1,80,((24,6),(11,18),(6,68)),guard=True,drills=True,blend=True),
    'ab':      Budget(266,1,62,((16,6),(8,18),(5,42)),guard=True,drills=True,blend=True),
    'link':    Budget(100,1,36,((9,4),(5,10),(3,20)),blend=True),
    'join':    Budget(138,1,42,((10,4),(5,10),(4,32)),guard=True,drills=True,blend=True),
    'probe':   Budget(42,1,24,((5,3),(2,8)),blend=True),
    'close':   Budget(156,1,44,((12,6),(6,12),(4,48)),guard=True,drills=True,blend=True),
    'ownfast': Budget(276,1,50,((14,5),(7,12),(5,40)),guard=True,drills=True,blend=True),
    'grid':    Budget(1200,1,92,((32,6),(15,18),(7,64)),guard=True,drills=True),
    'top':     Budget(980,1,80,((27,6),(12,18),(6,68)),guard=True,drills=True),
    'roster':  Budget(122,1,44,((11,5),(5,12),(4,32)),guard=True,drills=True),
    'lift':    Budget(160,1,56,((12,5),(6,12),(4,32)),guard=True,drills=True),
    'settle':  Budget(158,1,49,((14,5),(7,15),(5,52)),guard=True,drills=True),
    'opening': Budget(128,1,40,((10,4),(5,10),(3,24))),
    'bridge':  Budget(174,1,50,((13,6),(6,14),(4,32)),guard=True),
    'reopen':  Budget(266,1,62,((16,6),(8,18),(5,42)),guard=True,drills=True),
    'defend':  Budget(136,1,48,((13,5),(7,16),(5,48)),guard=True),
    'review':  Budget(200,2,64,((15,8),(8,25),(5,80)),guard=True,drills=True),
    'support': Budget(398,1,72,((19,6),(8,18),(5,52)),guard=True,drills=True),
    'wide':    Budget(16,1,16,((4,3),(2,8))),
    'mix':     Budget(148,1,42,((12,5),(5,14),(3,30))),
    'extra':   Budget(376,1,64,((21,6),(9,18),(5,42)),guard=True),
    'steady':  Budget(164,1,60,((16,6),(7,18),(4,40)),guard=True),
    'choose':  Budget(226,2,72,((21,8),(9,24),(5,60)),guard=True),
    'invest':  Budget(486,1,76,((25,6),(11,22),(6,52)),guard=True),
    'policies':Budget(330,1,68,((20,6),(8,16),(4,40)),guard=True,drills=True),
    'winner':  Budget(546,2,90,((25,9),(10,28),(6,72)),guard=True,drills=True),
    'test':    Budget(28,1,18,((5,3),(2,8))),
    'filter':  Budget(52,1,26,((5,4),(2,10))),
    'swap':    Budget(14,1,8,((3,3),(2,7))),
    'playoff': Budget(214,1,47,((12,6),(4,18))),
    'cup':     Budget(640,1,80,((24,6),(9,20),(4,48))),
    'seed':    Budget(470,1,64,((18,6),(7,16))),
    'ladder':  Budget(280,1,58,((15,6),(6,16))),
    'refit':   Budget(450,1,72,((21,6),(8,24))),
    'deep':    Budget(960,2,96,((30,8),(11,32),(4,72))),
    'polish':  Budget(960,2,96,((30,8),(11,32),(4,72)),coverage=True),
    'sweep':   Budget(640,1,80,((24,6),(9,20),(4,48)),coverage=True),
    'equipment': Budget(720,2,90,((32,7),(12,24),(5,52)),equipment=True),
    'peak':    Budget(2400,2,128,((48,10),(16,36),(6,96))),
    'decide':  Budget(210,2,70,((24,10),(10,36),(5,96)),guard=True),
    'reserve': Budget(1250,3,100,((32,12),(12,64),(6,256)),guard=True),
    'anchor':  Budget(1560,2,96,((36,8),(14,32),(5,80))),
    'drill':   Budget(2640,2,120,((52,10),(18,36),(7,128)),guard=True,drills=True),
    'tune':    Budget(1260,2,90,((36,8),(14,28),(5,80)),drills=True),
    'own':     Budget(610,1,78,((25,6),(9,20),(5,52)),guard=True,drills=True),
    'personal':Budget(780,2,90,((30,8),(10,32),(5,100)),guard=True,drills=True),
}


def paired_margin(lead,other):
    """Positive means the lead survives three standard errors on shared trials."""
    require(len(lead)==len(other) and len(lead)>1,'incomplete lead samples')
    n=len(lead)
    diff=[x-y for x,y in zip(lead,other)]
    return sum(diff)/n-3*stdev(diff)/math.sqrt(n)


def stable_driver(row):
    if not valid_performance(row):
        return False
    lead,*crew=row['members']
    n=row['n']
    # Leave room for stochastic fluctuations in a locked simulation.
    accepted=((QIXUAN or lead['damage'] >= 1.04*max(m['damage'] for m in crew))
            and lead['fieldFrames']>=.284*n*7200
            and lead['fieldFrames']>=1.04*max(m['fieldFrames'] for m in crew)
            and attacks(lead)>=4.25*n)
    if not accepted or 'dpsValues' not in lead:
        return accepted
    # Final search heats have per-member series. Leave a margin on activity
    # and paired differences before the independent check. Never apply this
    # more conservative selection rule to the publication samples themselves.
    if min(m['skills']+m['bursts'] for m in row['members']) < 2.15*n:
        return False
    columns=('fieldValues',) if QIXUAN else ('dpsValues','fieldValues')
    return all(paired_margin(lead[field],m[field])>0 for m in crew for field in columns)


def merit(row,personal=False):
    # Near misses can remain in the parent set while they improve. Only a
    # valid, sufficiently separated driver may be published after the race.
    first,*others=row['members']
    n=row['n']
    share=1 if QIXUAN else first['damage']/max(1,max(m['damage'] for m in others))
    field=first['fieldFrames']/max(.27*7200*n,max(m['fieldFrames'] for m in others))
    activity=attacks(first)/(4*n)
    support=min(m['skills']+m['bursts'] for m in row['members'])/(2*n)
    adjustment=math.prod(min(1,.65+.35*x) for x in (share,field,activity,support))
    if not valid_performance(row):
        adjustment*=.84
    elif not stable_driver(row):
        adjustment*=.96
    if personal:
        # The last two personal heats have per-character observations.
        # Short probes have only an aggregate and a team-level noise estimate.
        score=first['damage']/(n*120)
        sd=(stdev(first['dpsValues']) if n>=2 and 'dpsValues' in first
            else row['sd']*score/max(row['mean'],1))
        return (score-.3*sd/math.sqrt(n))*adjustment
    return (row['mean']-.3*row['sd']/math.sqrt(n))*adjustment


def investment(pool,p):
    return allocation(p,pool.team.names,pool.catalog)


def diverse(pool,ordered,limit):
    """Reserve room for different investment paths and different rotations."""
    result={}
    if limit<=0:
        return []
    for p in ordered[:max(1,limit//2)]:
        result[p]=None
    for f in (lambda p:investment(pool,p),lambda p:p.rotation[:6],
              lambda p:tuple(m.weapon for m in p.members),lambda p:p):
        seen={f(p) for p in result}
        added=0
        for p in ordered:
            if len(result)>=limit:
                return list(result)
            key=f(p)
            if key not in seen:
                result[p]=None
                seen.add(key)
                added+=1
                if len(result)<limit and len(seen)<len(ordered) and added>=max(1,limit//6):
                    break
    for p in ordered:
        if len(result)>=limit:
            break
        result[p]=None
    return list(result)


def fingerprint(script):
    # Different iteration counts must not inflate unique policy counts.
    return sha256(script.partition('\n')[2].encode()).hexdigest()[:20]


class Race:
    def __init__(self,pool,bench,g,round_id,budget,*,namespace=VERSION,objective='team'):
        self.pool=pool
        self.bench=bench
        self.g=g
        self.round=round_id
        self.namespace=namespace
        require(objective in ('team','personal'),'bad scoring objective')
        self.objective=objective
        self.budget=budget
        self.rng=random.Random(stable_seed(namespace,'proposal',round_id,pool.team.key,g))
        self.errors=Counter()
        self.samples=0
        self.seen=set()
        self.candidates=set()
        self.scripts={}
        self.trace=[]
        self.coverage=Coverage(self.pool,g,self.rng,budget)
        self.start=time.monotonic()

    def heat(self,proposals,n,tag,limit):
        results={}
        common=stable_seed(self.namespace,'search',self.round,self.pool.team.names[0],self.g,tag)
        here=set()
        for p in proposals:
            if p is None or p in results or (tag==0 and p in self.seen):
                continue
            self.pool.check(p,self.g)
            script=render(self.pool,p,n)
            key=fingerprint(script)
            if key in here or (tag==0 and key in self.candidates):
                continue
            if tag==0:
                self.seen.add(p)
                self.candidates.add(key)
                self.scripts[p]=key
            here.add(key)
            try:
                if self.budget.guard and n>=32:
                    row=self.bench.run(script,n,common,'',per_member=True)
                else:
                    row=self.bench.run(script,n,common,'')
            except InvalidRotation as exc:
                self.errors[str(exc)[:180]]+=1
                continue
            self.samples+=n
            results[p]=row
            if len(results)>=limit:
                break
        if results:
            self.trace.append([tag,n,common,len(results),max(round(x['mean'],2) for x in results.values())])
        return results

    def rank(self,results,final=False):
        def value(p):
            r=results[p]
            x=merit(r,self.objective=='personal')
            if final:
                return stable_driver(r),valid_performance(r),x
            return x
        return sorted(results,key=value,reverse=True)

    def generation(self,parents,all_results,tot,batch,extensive):
        pool,g,rng=self.pool,self.g,self.rng
        front=parents[0]
        before=len(self.candidates)
        local=min(batch//2,max(6,batch//4))
        if self.budget.blend:
            from .blend import complementary,vary
            order=self.rank(all_results)
            seeds=[*self.bases,*order[3:8],*order[10:18:3]]
            reserved=min(batch-1,round(batch*.72))
            if tot>self.budget.batch:
                for q in complementary(order,seeds,rng):
                    yield q
                    if len(self.candidates)-before>=max(3,batch//6):
                        break
            self.bases=[front,*self.bases[:3]]
            for q in vary(pool,front,g,tot//self.budget.batch,rng,all_results[front]):
                yield q
                if len(self.candidates)-before>=reserved:
                    break
            local=len(self.candidates)-before
        elif self.budget.drills:
            # Apply linked changes around a fixed champion before doing
            # single-variable edits and ordinary population mutations.
            from .drill import drills
            step=tot//self.budget.batch
            reserved=min(round(.62*batch),batch-1)
            for q in drills(pool,front,g,step,rng,all_results[front]):
                yield q
                if len(self.candidates)-before>=reserved:
                    break
            local=len(self.candidates)-before+max(1,batch//8)
        if self.budget.coverage:
            yield from self.coverage.probes(front,tot,batch,self.candidates)
            # Leave room for learned recharge/crit changes and mixed edits.
            local=min(round(.78*batch),len(self.candidates)-before+max(6,batch//6))
        elif not self.budget.drills and not self.budget.blend and tot>120 and (tot//batch)%3==0:
            local=batch//2
        bases=[front]
        if len(parents)>1 and tot%3!=0:
            bases.append(rng.choice(parents[1:]))
        iterators=[edits(pool,base,g,all_results[base],rng,extensive=extensive) for base in bases]
        while iterators and len(self.candidates)-before<local:
            active=[]
            for idx,it in enumerate(iterators):
                for _ in range(2 if idx==0 else 1):
                    p=next(it,None)
                    if p is not None:
                        yield p
                    if len(self.candidates)-before>=local or p is None:
                        break
                if p is not None:
                    active.append(it)
                if len(self.candidates)-before>=local:
                    break
            iterators=active
        for _ in range(8*batch+32):
            x=rng.random()
            a=parents[int(len(parents)*rng.random()**2.6)]
            if x<.13:
                yield random_start(pool,g,rng)
            elif x<.32:
                b=rng.choice(parents)
                q=cross(pool,a,b,g,rng)
                yield nudge(pool,q,g,rng) if rng.random()<.33 else q
            else:
                p=nudge(pool,a,g,rng)
                if rng.random()<.32:
                    p=nudge(pool,p,g,rng)
                yield p

    def run(self,seeds=(),keep=6,*,protect=0,retain=False,controls=False):
        cfg=self.budget
        rng=self.rng
        initial=dict.fromkeys(seeds)
        warm=len(initial)
        if self.objective=='personal':
            require(warm<=cfg.probes,'incomplete personal nomination')
        initial_batch=min(cfg.probes,max(cfg.batch,min(warm,2*cfg.batch)))
        if cfg.drills or cfg.guard:
            initial_batch=min(cfg.probes,max(cfg.batch,warm))
        if retain:
            require(0<protect<=warm and initial_batch>=protect,'insufficient room for previous entrants')
        anchor=None
        if (self.pool.team.names[0]=='hutao' and not cfg.equipment and
                {'xianyun','anastasya','odette','vesna','sandrone'}.intersection(self.pool.team.names)):
            from .qixuan_moves import grounded_hutao
            start=next(iter(initial)) if initial else self.pool.preset(self.g)
            anchor=replace(start,1,grounded_hutao()[0])
        gear=Counter()
        if cfg.equipment:
            require(initial,'equipment search needs an incumbent')
            for tag,plan in equipment(self.pool,next(iter(initial)),self.g,rng):
                gear[tag]+=1
                initial[plan]=None
            require(len(initial)<=cfg.probes,'incomplete equipment sweep')
            initial_batch=len(initial)
        def first():
            yield from initial
            if anchor is not None:
                yield anchor
            # On a cold start vary setup order, action length and investment
            # within the first batch rather than evaluating one variable only.
            baseline=iter(opening(self.pool,self.g,rng))
            for j in range(6*initial_batch):
                if j%5==1:
                    yield random_start(self.pool,self.g,rng)
                elif j%5 in (2,4):
                    q=self.pool.preset(self.g)
                    q=replace(q,1,rng.randrange(self.pool.dims[1]))
                    if j%5==4:
                        q=nudge(self.pool,q,self.g,rng)
                    yield q
                else:
                    p=next(baseline,None)
                    yield p or random_start(self.pool,self.g,rng)
        results=self.heat(first(),cfg.attempts,0,initial_batch)
        require(results,f'no usable scripts in {self.pool.team.names}: {self.errors}')
        combined=set()
        if cfg.combine:
            from .combine import combine
            require(warm<=initial_batch and warm>0,'missing measured singles')
            base=next(iter(initial))
            if base in results:
                ordered=self.rank(results)
                values={p:merit(results[p]) for p in ordered}
                capacity=min(300,cfg.probes-len(results))
                require(capacity>0,'missing combination budget')
                mix=self.heat(combine(base,ordered,values,self.g),cfg.attempts,0,capacity)
                combined=set(mix)
                results.update(mix)
        self.bases=list(initial)[:2]
        # A neighboring price or a previous incumbent must survive one unlucky
        # roll. Protection only admits it to new-seed heats, never the result.
        guarded=[p for p in initial if p in results][:protect]
        recalled=[]
        if retain:
            # Only earlier winners can take protected positions. Invalid
            # inputs must not give an unrelated seed a free final round.
            recalled=list(initial)[:protect]
            guarded=[p for p in recalled if p in results]
        if cfg.coverage and guarded:
            self.coverage.start(guarded[0])
        elite=[]
        generations=1
        while len(results)<cfg.probes:
            parent_count=min(24,max(4,len(results)//7))
            parents=diverse(self.pool,self.rank(results),parent_count)
            if cfg.probes>=400 and generations%4==3:
                review=list(dict.fromkeys([*elite,*guarded,*parents[:10]]))
                fresh=self.heat(review,4,'elite-'+str(generations),len(review))
                elite=self.rank(fresh,final=True)[:4]
            if elite:
                parents=list(dict.fromkeys([*elite,*parents]))
            k=min(cfg.probes-len(results),cfg.batch)
            proposals=self.generation(parents,results,len(results),cfg.batch,extensive=cfg.probes>=400)
            adds=self.heat(proposals,cfg.attempts,0,k)
            if not adds:
                break
            results.update(adds)
            generations+=1
        screened=len(results)
        for stage,(cap,n) in enumerate(cfg.heats,1):
            ordered=self.rank(results,final=True)
            entrants=diverse(self.pool,ordered,cap)
            if controls:
                from .cases import reserve as control_builds
                # Retest each constrained profile on the same seeds. Never
                # let the first successful fast probe lock an alternative.
                entrants=list(dict.fromkeys([*entrants,*control_builds(self.pool,ordered,max(1,4-stage))]))
            if stage==1:
                entrants=list(dict.fromkeys([*entrants,*guarded,*elite]))
            elif stage==2 and cfg.probes>=200:
                entrants=list(dict.fromkeys([*entrants,*[p for p in guarded[:1] if p in results]]))
            if retain or cfg.drills or cfg.guard:
                reserve=guarded if retain else guarded[:3]
                entrants=list(dict.fromkeys([*entrants,*[p for p in reserve if p in results]]))
            if anchor in results and anchor not in entrants:
                entrants.append(anchor)
            retest=self.heat(entrants,n,stage,len(entrants))
            if not retest:
                # All selected scripts failed on this seed bank, e.g. a
                # normal jump was upgraded mid-animation. Test the remaining
                # screened plans on exactly the same bank. Never use a
                # first-round number as a replacement for the failed heat.
                rest=(p for p in ordered if p not in entrants)
                retest=self.heat(rest,n,stage,cap)
            require(retest,f'empty heat {self.pool.team.names}: {self.errors}')
            results=retest
        ordered=self.rank(results,final=True)
        selected=diverse(self.pool,ordered,keep)
        def record(p):
            r=results[p]
            extra={}
            if self.objective=='personal' and r['n']>=2 and 'dpsValues' in r['members'][0]:
                extra['personalSD']=round(stdev(r['members'][0]['dpsValues']),3)
            return dict(plan=p,id=self.scripts[p],n=r['n'],sd=round(r['sd'],3),
                        stable=stable_driver(r),**extra,**inspect(r))
        entrants=[record(p) for p in selected]
        extra={}
        if cfg.combine:
            extra['combined']=dict(tried=len(combined),elected=sum(p in combined for p in selected),
                                   winner=selected[0] in combined)
        if controls:
            extra['controls']=[record(p) for p in control_builds(self.pool,ordered,1)]
        if retain:
            extra['retained']=[dict(id=self.scripts[p],n=results[p]['n'],
                                    mean=round(results[p]['mean'],2),stable=stable_driver(results[p]))
                               if p in results else dict(id=fingerprint(render(self.pool,p,1)),n=0)
                               for p in recalled]
        return dict(names=self.pool.team.names,key=self.pool.team.key,gold=self.g,
                    round=self.round,objective=self.objective,seeds=warm,unique=screened,
                    samples=self.samples,errors=dict(self.errors),generations=generations,
                    arms=[self.coverage.tested,self.coverage.planned],
                    gear=dict(gear),
                    heats=self.trace,finalists=entrants,seconds=round(time.monotonic()-self.start,3),**extra)
