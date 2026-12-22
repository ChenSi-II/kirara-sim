"""Promote candidates by held-out simulation, not tag score or prior leaderboard."""
from collections import Counter
from pathlib import Path
import json
import math
import random
from statistics import stdev
import sys

from ..model import require
from .composer import Sequence, attach, limits
from .engine import InvalidRotation, Score, stable_seed
from .party_gear import pool_for, script, setup, probes, build, budgets
from .party_kits import kits, assess, eligible
from .party_net import target, recall
from .party_pilot import write, run_stage, LOCAL, VERSION
from .roster import TEAMS
from .rotations import label
from .rules import allocation, Plan

# Versioned, equal within each round. Real trials decide promotion. Distinct
# budget finalists retain their order from selection, even on validation loss.
STAGES = {'short': (48, 1, 5, 6, 12), 'wide': (384, 1, 12, 16, 48),
          'deep': (1536, 2, 18, 32, 256)}


def read(path):
    return json.loads(path.read_bytes())


def legacy():
    return {'+'.join(sorted(t.names[1:])):t.title for t in TEAMS
            if t.names[0]=='yanfei' and 'nicole' in t.names}


def audit(root, data):
    raw = read(root/'pilot.json')
    for f in sorted((root/'audit').glob('*.json')):
        raw.extend(read(f))
    ranking = read(root/'ranking.json')
    train = set(read(root/'frozen.json')['train'])
    require(len(raw)==len({r['key'] for r in raw})==math.comb(len(eligible(data,'yanfei')),3)
            and not any('error' in r for r in raw), 'incomplete census')
    truth = sorted(raw,key=lambda r:(-target(r),r['key']))
    order = [r['key'] for r in truth]
    require(all(set(v)==set(order) and len(v)==len(order) for v in ranking.values()), 'pool mismatch')
    ranking['pilot'] = order
    positions = {k:{} for k in order}
    for mode,seq in ranking.items():
        for i,k in enumerate(seq,1):
            positions[k][mode] = i
    unseen = {m:[k for k in seq if k not in train] for m,seq in ranking.items()}
    perf = {'size':len(unseen['pilot']),'train':len(train),'cut':512,'top':100,
            'legacy':{k:positions[k] for k in legacy()},'holdout':read(root/'holdout.json')}
    for mode in ('net','prior'):
        perf[mode] = recall(unseen['pilot'],unseen[mode],100,512)
    print('audit',perf,flush=True)
    write(root/'metric.json',perf)
    return ranking, positions


def route(data,key):
    return assess(data, ('yanfei',*key.split('+')))


def shortlist(data,ranking):
    pick = {}
    ordered = ranking['pilot']
    def take(group,n,items):
        for key in items:
            if key not in pick:
                pick[key]=group
                n -= 1
                if n == 0:
                    break
    take('试跑',140,ordered)
    take('网络',88,ranking['net'])
    take('标签',44,ranking['prior'])
    for path in ('纯火','超载','蒸发','融化','水冰混合','火扩散','燃烧'):
        def candidates():
            for k in ordered:
                r = route(data,k)
                if path in r['paths'] and (path not in ('蒸发','融化') or '水冰混合' not in r['paths']):
                    if path=='超载' and set(r['aura'])-{'pyro','electro'}:
                        continue
                    yield k
        take(path,10,candidates())
    take('无合仪',12,(k for k in ordered if not route(data,k)['rite']))
    take('生存位',10,(k for k in ordered if '治疗' in route(data,k)['sustain']))
    take('随机',384-len(pick),random.Random(95).sample(ordered,1000))
    for k in legacy():
        pick.setdefault(k,'旧队对照')
    return pick


def mutate(pool,p,s,gold,opts,rng):
    i = rng.choice([0,0,1,2,3])
    step = rng.randrange(12)
    if step==0:
        return build(pool,rng.choice(opts),rng)._replace(rotation=p.rotation)
    if step==1:
        t = build(pool,rng.choice(opts),rng)
        return t._replace(rotation=(rng.randrange(6),rng.randrange(pool.dims[1]),*t.rotation[2:]))
    if step==2:
        seq = Sequence(*(rng.randrange(m) for m in limits(pool.team)))
        return attach(p,seq)
    if step in (3,4,5):
        r = list(p.rotation)
        idx = rng.choice([0,2,3,4]+([1,5] if len(r)==6 else list(range(6,14))))
        r[idx] = rng.randrange((*pool.dims,*limits(pool.team))[idx])
        return p._replace(rotation=tuple(r))
    if step==6:
        cand = list(pool.weapons(p,gold,i))
    elif step==7:
        cand = list(pool.gear_moves(p,gold,i))
    elif step==8:
        cand = list(pool.shifts(p,gold,i,rng.choice([1,2,3,4])))
    elif step==9:
        cand = list(pool.balance(p,gold,s.observations))+list(pool.redirect_excess(p,gold,s.observations))
    elif step==10:
        cand = list(pool.recharge(p,gold,s.samples))
    else:
        cand = list(pool.transfer(p,gold,rng))
    return rng.choice(cand) if cand else p


def choose(ranked, cost, count, separated):
    picked = []
    splits = set()
    for item in ranked:
        b = cost(item[0])
        if b not in splits:
            splits.add(b)
            picked.append(item)
            if len(picked)==separated:
                break
    for item in ranked:
        if len(picked)>=count:
            break
        if item not in picked:
            picked.append(item)
    return picked


def record(pool,p,raw,seed):
    n = raw['n']
    team = pool.team
    y = raw['trace']['yanfei']
    g = y['groups'].values()
    total = sum(x['hits'] for x in g)
    require(raw['trace']['particleCount']==19*n and total>0,'drops or charges')
    def ratio(key):
        return round(100*sum(x[key] for x in g)/total,2)
    members = raw['members']
    return dict(plan=p,dps=round(raw['mean']),se=round(raw['sd']/math.sqrt(n),2),
                share=[round(m['damage']/(120*n*raw['mean'])*100,1) for m in members],
                burst=[round(m['bursts']/n,2) for m in members],
                excess=[round(100*m['overflow']/max(1,m['critable']),2) for m in members],
                cost=allocation(p,team.names,pool.catalog),field=label(team,p),seed=seed,n=n,
                vapor=ratio('vaped'),melt=ratio('melted'),hits=round(total/n,2),
                doubleE=round(y['doubleHit']/n,2),rite=round(raw['riteFrames']/(72*n),2),
                reactions={k:round(v/n,1) for k,v in {**raw['reactions'],**raw['trace']['extra']}.items()})


def worker(task):
    key,stage,old = task
    count,n,keep,confirm,verify = STAGES[stage]
    c = LOCAL.catalog
    pool = pool_for(key,c)
    names = pool.team.names
    bench = LOCAL.bench
    opts = budgets(tuple(pool.chars),4)
    cost = lambda p: allocation(p,names,c)
    seed = lambda action: stable_seed(VERSION,key,stage,action)
    rng = random.Random(seed('mutate'))
    seen = set()
    log = []
    errors = Counter()
    ledger = Counter()

    def trial(p,size,phase,detail=False,g=4):
        config = script(pool,p,g,size)
        if phase=='screen':
            if config in seen:
                return None
            seen.add(config)
        try:
            raw = bench.run(config,size,seed(phase),'vaporize',detail)
            ledger[phase] += size
            return raw
        except InvalidRotation as exc:
            errors[str(exc)[:120]] += 1
            if phase!='screen' or sum(errors.values())>30:
                raise
            return None

    def add(p):
        s = trial(p,n,'screen')
        if s:
            log.append((p,Score(s,seed('screen'))))
    for r in old:
        add(Plan.decode(r['plan']))
    for p in probes(pool):
        add(p)
    # Test every exact spending vector, under the best inherited rotation.
    rot = max(log,key=lambda z:z[1].mean)[0].rotation
    for b in opts:
        add(build(pool,b)._replace(rotation=rot))
    if stage!='short':
        for w in pool.paid[0]+pool.free[0]:
            base = next((p for p,_ in sorted(log,key=lambda z:-z[1].mean)
                         if bool(cost(p)[1])==(w in pool.paid[0])),None)
            if base:
                rank = base.members[0].refine if w in pool.paid[0] else pool.free_rank(w)
                add(pool.switch_weapon(base,4,0,w,rank))

    tries=0
    while len(log)<count:
        ranked = sorted(log,key=lambda z:-z[1].mean)
        parents = choose(ranked,cost,12,5)
        goal = min(count,len(log)+24)
        while len(log)<goal:
            tries += 1
            require(tries<count*30,'exhausted variations')
            p,s = parents[0] if rng.random()<.25 else rng.choice(parents)
            add(mutate(pool,p,s,4,opts,rng))
    require({cost(p) for p,_ in log}==set(opts),'missing allocation')
    ranked = sorted(log,key=lambda z:-z[1].mean)
    pool2 = choose(ranked,cost,keep,min(keep//2,len(opts)))
    checked = sorted([(p,trial(p,confirm,'select')['mean']) for p,_ in pool2],key=lambda z:-z[1])
    final = choose(checked,cost,3,3)
    if stage=='short':
        final=final[:1]
    data = []
    base = None
    for p,_ in final:
        raw = trial(p,verify,'verify',True)
        data.append(record(pool,p,raw,seed('verify')))
        if base is None:
            base = raw
    result = dict(key=key,rows=data,allocations=len(opts),checked=len(log))
    if stage=='deep':
        # Remove exactly one paid copy, without changing timing, stats, or
        # any other slot. Try every free replacement for an R1 purchase.
        p = final[0][0]
        choices = []
        for i,b in enumerate(p.members):
            if pool.chars[i] and b.cons>pool.free_c1[i]:
                choices.append(p.change(i,cons=b.cons-1))
            if cost(p)[2*i+1]:
                if b.refine>1:
                    choices.append(p.change(i,refine=b.refine-1))
                else:
                    for w in pool.free[i]:
                        choices.append(p.change(i,weapon=w,refine=pool.free_rank(w)))
        parent = max(choices,key=lambda q:trial(q,24,'remove',False,3)['mean'])
        raw3 = trial(parent,verify,'verify',True,3)
        delta = [x-y for x,y in zip(base['values'],raw3['values'])]
        axis, = [j for j,(x,y) in enumerate(zip(cost(p),cost(parent))) if x-y==1]
        result.update(before=record(pool,parent,raw3,seed('verify')),axis=axis,
                      delta=round(base['mean']-raw3['mean']),
                      margin=round(1.96*stdev(delta)/math.sqrt(verify)))
    result.update(samples=dict(ledger),errors=dict(errors))
    return result


def promote(results,data,count,old=False):
    ordered = sorted(results,key=lambda r:-r['rows'][0]['dps'])
    picked = {}
    def push(item, reason):
        picked.setdefault(item['key'], reason)
    for r in ordered[:count//2]:
        push(r,'同轮前列')
    if old:
        for k in legacy():
            picked.setdefault(k,'旧队对照')
    info = {r['key']:route(data,r['key']) for r in ordered}
    for path in ('蒸发','融化','水冰混合','纯火','火扩散','超载','燃烧','无合仪','治疗'):
        for item in ordered:
            r = info[item['key']]
            if path=='超载' and set(r['aura'])-{'pyro','electro'}:
                continue
            if path in ['蒸发','融化'] and '水冰混合' in r['paths']:
                continue
            if (path in r['paths'] or path=='无合仪' and not r['rite']
                    or path=='治疗' and '治疗' in r['sustain']):
                push(item,path)
                break
    for r in ordered:
        if len(picked)>=count:
            break
        push(r,'递补')
    return picked


def run(root, binary):
    data = kits()
    c = setup(data)
    rank,pos = audit(root,data)
    first = shortlist(data,rank)
    groups = [first]
    previous = {}
    for stage in STAGES:
        chosen = groups[-1]
        write(root/(stage+'-selection.json'),chosen)
        print('stage',stage,len(chosen),Counter(chosen.values()),flush=True)
        tasks = [(k,stage,previous.get(k,[])) for k in chosen]
        rows = run_stage(root,stage,tasks,worker,c,binary)
        previous = {r['key']:r['rows'] for r in rows}
        rows.sort(key=lambda r:-r['rows'][0]['dps'])
        for r in rows:
            key = r['key']
            r.update(position=pos[key],intake=first[key],reason=chosen[key])
        write(root/(stage+'.json'),rows)
        print('best',[(r['key'],r['rows'][0]['dps']) for r in rows[:5]],flush=True)
        if stage=='short':
            groups.append(promote(rows,data,56,True))
        elif stage=='wide':
            groups.append(promote(rows,data,20))
    print('done',flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]),Path('../dpsbench120'))
