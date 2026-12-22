"""Post-audit warm start. Each recipient excludes ALL of its own prior plans.

A driver phrase is compiled using the original checked grammar. In parties
without Nicole, replace the projection wait and skill check with legal
aura-only waits before compiling. We only use the recipient's support lines
and declared characters, never adjust game state or inject buffs.
"""
from hashlib import sha256
from pathlib import Path
import random
from statistics import stdev
import sys

from ..model import require
from .composer import Writer, Sequence, attach, yanfei
from .duet import driver
from .engine import stable_seed, InvalidRotation
from .party_deep import read, record
from .party_gear import script, setup, pool_for, budgets, build
from .party_kits import kits
from .party_pilot import run_stage, write
from .roster import BY_KEY
from .rules import Plan, allocation, validate, render
from .rotations import ORDERS

N = 256
POOL = 384
PROTOCOL = 'scout-transfer-1'


def source(rows,c):
    result = []
    for key,raw,h in rows:
        t,p = BY_KEY[key],Plan.decode(raw)
        validate(p,t,c,4)
        require(sha256(render(p,t,120,1).encode()).hexdigest()==h,'stale seed')
        result.append((t,p,h))
    return result


def motion(t,p,recipient):
    r = list(p.rotation)
    if len(r)>14 and 'nicole' not in recipient.names:
        r[15] = 2 if r[15]==5 else r[15]
        r[17:] = [24 if x==29 else x for x in r[17:]]
    w = Writer(t, p._replace(rotation=tuple(r)), 4, Sequence(*r[6:14]))
    (driver if len(r)>14 else yanfei)(w)
    pre, lines, title = w.finish()
    require(not pre,'unexpected opener')
    body = '\n'.join('  '+line for line in lines)
    require('nicole' in recipient.names or 'nicole' not in body,'missing actor')
    return body,title


def config(pool,p,m,n,gold=4):
    # End of the support section is determined by the exact field emitted
    # from the current composer. It must be a contiguous suffix.
    orig = script(pool,p,gold,n)
    if not m:
        return orig
    w = Writer(pool.team,p,4,Sequence(*p.rotation[6:14]))
    yanfei(w)
    pre, lines, _ = w.finish()
    end = '\n  wait(1);\n}\n'
    suffix = '\n'.join('  '+line for line in lines)+end
    require(not pre and orig.endswith(suffix),'unexpected driver boundary')
    return orig[:-len(suffix)]+m[0]+end


def splices(key,pool,donors,incumbent):
    names = pool.team.names
    rng = random.Random(stable_seed(PROTOCOL,key))
    c = pool.catalog
    opts = budgets(tuple(pool.chars),4)
    usable = [(t,p,h) for t,p,h in donors if set(t.names)!=set(names)]
    require(usable,'empty donor set')
    # Start with the most overlapping patterns, mixing order within ties.
    rng.shuffle(usable)
    usable.sort(key=lambda u:-len(set(names)&set(u[0].names)))
    remap = {k:i for i,k in enumerate(names)}
    for cycle in range(20):
        for t,p,h in usable:
            slots = {i:remap[x] for i,x in enumerate(t.names) if x in remap}
            matrix = allocation(p,t.names,c)
            best = min(opts,key=lambda a:sum(abs(a[2*j+l]-matrix[2*i+l])*(3 if not i else 1)
                                             for i,j in slots.items() for l in (0,1)))
            opt = best if cycle==0 else rng.choice([best,rng.choice(opts),
                                                    allocation(incumbent,names,c)])
            base = build(pool,opt,rng if cycle>1 else None)
            members = list(base.members)
            r = list(base.rotation)
            order = list(ORDERS[p.rotation[0]])
            vacant = [i for i in [1,2,3] if i not in slots.values()]
            for i,j in slots.items():
                if matrix[2*i:2*i+2]==opt[2*j:2*j+2]:
                    members[j] = p.members[i]
                if i:
                    r[j+1] = p.rotation[i+1]
            for i in order:
                if i not in slots:
                    slots[i] = vacant.pop()
            r[0] = ORDERS.index(tuple(slots[i] for i in order))
            if cycle:
                for j in range(4):
                    inc = allocation(incumbent,names,c)
                    if inc[2*j:2*j+2]==opt[2*j:2*j+2] and rng.random()<.6:
                        members[j] = incumbent.members[j]
                r[0]=rng.randrange(6)
                i=rng.randrange(2,5)
                r[i]=rng.randrange(pool.dims[i])
            split = p.rotation[12] if not cycle else rng.randrange(10)
            weave = sum((1<<(j-1)) for i,j in slots.items() if i and p.rotation[13]&(1<<(i-1)))
            if pool.dims[5]==1:
                weave=0
            skeleton = attach(Plan(tuple(members),tuple(r)),Sequence(1,0,2,0,2,1,split,weave))
            yield skeleton,motion(t,p,pool.team),[t.key,h]


def run_one(task):
    from .party_pilot import LOCAL
    key, incumbent, donors = task
    c = LOCAL.catalog
    pool = pool_for(key,c)
    base = Plan.decode(incumbent['plan'])
    seen = set()
    drafts = []
    def play(p,m,n,stage,detail=False):
        seed = stable_seed(PROTOCOL,key,stage)
        return LOCAL.bench.run(config(pool,p,m,n),n,seed,'vaporize',detail)
    invalid = 0
    for p,m,src in splices(key,pool,donors,base):
        code = config(pool,p,m,1)
        if code in seen:
            continue
        seen.add(code)
        try:
            result = play(p,m,1,'screen')
        except InvalidRotation:
            invalid+=1
            continue
        drafts.append((result['mean'],p,m,src))
        if len(drafts)==POOL:
            break
    require(len(drafts)==POOL,'not enough distinct plans')
    front = sorted(drafts,key=lambda t:-t[0])[:12]
    selected = max(front,key=lambda t:play(t[1],t[2],12,'select')['mean'])
    _,p,m,src = selected
    final = play(p,m,N,'verify',True)
    control = play(base,None,N,'verify',True)
    delta = [a-b for a,b in zip(final['values'],control['values'])]
    seed = stable_seed(PROTOCOL,key,'verify')
    a,b = record(pool,p,final,seed),record(pool,base,control,seed)
    a['field']['field'] = m[1]
    # The driver's field is supplied separately, not by the support skeleton.
    a['supportPlan'] = a.pop('plan')
    return dict(key=key,source=src[0],fingerprint=src[1],before=b,after=a,screen=POOL,invalid=invalid,
                script=config(pool,p,m,N),diff=round(final['mean']-control['mean']),
                margin=round(1.96*stdev(delta)/(N**.5)))


def main(root, file):
    c = setup(kits())
    donors = source(read(file),c)
    best = {r['key']:r['rows'][0] for stage in ('wide','deep') for r in read(root/(stage+'.json'))}
    tasks = [(k,v,donors) for k,v in best.items()]
    rows = run_stage(root,'reuse',tasks,run_one,c,Path('../dpsbench120'))
    rows.sort(key=lambda r:-r['after']['dps'])
    write(root/'reuse.json',rows)
    print('gains',sum(r['diff']>r['margin'] for r in rows),flush=True)
    print('best',[(r['key'],r['after']['dps'],r['diff']) for r in rows[:6]],flush=True)


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
