"""Frozen seeds for the practical four-gold leaderboard.

This is deliberately separate from the policy experiments. All candidates
have a named source and no verification DPS in this interface. Assignments,
support order and conditional weaving are transformed together when needed.
"""
import argparse
import json
from pathlib import Path

from ..model import require
from .party_deep import read
from .party_gap import cross,KEY as LILY
from .party_gear import setup,pool_for,budgets
from .party_kits import kits
from .party_online import MODES
from .party_pilot import write
from .party_refine import fingerprint
from .party_repeat_report import folder
from .party_scale import PAIRS,EXTRA,team_pool
from .party_strings import compile_plan
from .rotations import ORDERS
from .rules import Plan,allocation

SERIES='yanfei-frozen-4g-builds-1'
COHORTS=('bench','ladder','outside')


def reorder(pool,p,origin):
    if pool.team.names==origin.team.names:
        return p
    a,b=pool.team.names,origin.team.names
    require(a[0]==b[0] and set(a)==set(b),'cannot remap different teams')
    idx=[b.index(k) for k in a]
    v=list(p.rotation)
    v[0]=ORDERS.index(tuple(idx.index(i) for i in ORDERS[v[0]]))
    v[2:5]=[p.rotation[i+1] for i in idx[1:]]
    if len(v)>6:
        # Split is keyed to the visit position. Only the weave predicate is
        # attached to a character slot rather than their visitation order.
        v[13]=sum(1<<(i-1) for i in range(1,4) if v[13] & (1<<(idx[i]-1)))
    q=Plan(tuple(p.members[i] for i in idx),tuple(v))
    require(compile_plan(origin,p,1).split('active ',1)[1]==compile_plan(pool,q,1).split('active ',1)[1],
            'rotation or active character changed')
    return q


def validate(k,entries,c,which):
    pool=team_pool(k,c)
    labels=set()
    plans=[]
    old=set()
    for row in entries:
        require(set(row)=={'id','plan','digest'} and row['id'] not in labels,'non-blind entry')
        labels.add(row['id'])
        p=Plan.decode(row['plan'])
        a=allocation(p,pool.team.names,c)
        require(sum(a)==4 and fingerprint(pool,p)==row['digest'],'stale policy')
        if row['id'].startswith('legacy-'):
            old.add(a)
        plans.append(p)
    if which=='bench':
        require(k in PAIRS+EXTRA and {'start-1','direct','online','original','refine','cap-1'}<=labels,
                'incomplete challenge')
        if k in PAIRS:
            require(old==set(budgets(tuple(pool.chars),4)) and
                    {'legacy-1',*(f'{m}-{i}{suffix}' for m in ('start','warm') for i in (1,2,3)
                                  for suffix in ('','-alt','-mid'))}<=labels,'missing archived allocation')
    else:
        require(('nicole' in pool.team.names and k not in PAIRS+EXTRA) and
                {'start-1','start-alt','start-early','start-mid'}<=labels,'missing new nominations')
    return pool,plans


def challenge(k,roots,c):
    pool=team_pool(k,c)
    canonical='+'.join(sorted(pool.team.names[1:]))
    new=pool_for(canonical,c)
    rows=[]

    def add(tag,encoded,origin=pool):
        p=reorder(pool,Plan.decode(encoded),origin)
        rows.append(dict(id=tag,plan=p,digest=fingerprint(pool,p)))
        return p

    train,lab,network,long,cap=roots
    for rep in range(1,4 if k in PAIRS else 2):
        for m in (('cold','early') if k in PAIRS else ('cold',)):
            locks=read(folder(train,m,rep)/(k+'-lock.json'))
            require(len(locks)==3 and locks[-1]['visited']==32768,'unlocked team')
            label=('start' if m=='cold' else 'warm')+'-'+str(rep)
            add(label,locks[-1]['picks'][0])
            add(label+'-alt',locks[-1]['picks'][1])
            add(label+'-mid',locks[1]['picks'][0])
    network_lock=read(network/(k+'-lock.json'))
    require(network_lock['picks']['base']==read(folder(train,'cold',1)/(k+'-lock.json'))[-1]['picks'][0],
            'network reference')
    for mode in MODES:
        add(mode,network_lock['picks'][mode])
    main=read(lab/'gapRefined1'/(canonical+'.json'))
    add('refine',main['selection'][0][0],new)
    if len(main['selection'])>1:
        add('refine-alt',main['selection'][1][0],new)
    extension=read(long/(canonical+'-locks.json'))
    require([r['count'] for r in extension]==[1536,8192,32768,49152],'missing budget')
    for i,tag in enumerate(('original','old-8k','old-32k','old-49k')):
        add(tag,extension[i]['chosen'][0],new)
        if not i:
            add(tag+'-alt',extension[i]['chosen'][1],new)
    locks=read(cap/'1'/(k+'-lock.json'))
    require(len(locks)==3 and locks[-1]['visited']==32768,'incomplete ablation')
    add('cap-1',locks[-1]['picks'][0])
    add('cap-1-alt',locks[-1]['picks'][1])
    if k in PAIRS:
        old=[(q,h) for key,q,h in read(lab/'scoutRun01'/'donors.json') if key==k]
        for ix,(q,h) in enumerate(old,1):
            x=add('legacy-'+str(ix),q)
            require(h==fingerprint(pool,x),'unrecognized archive')
        if k=='lily':
            require(canonical==LILY,'wrong historical pair')
            a=Plan.decode(extension[0]['chosen'][0])
            b=reorder(new,Plan.decode(old[0][0]),pool)
            add('cross-126',cross(a,b,126),new)
    validate(k,rows,c,'bench')
    return rows


def new_seeds(k,path,c):
    pool=team_pool(k,c)
    locks=read(path/'64'/(k+'-lock.json'))
    require(len(locks)==3 and locks[-1]['visited']==32768,'bad seed')
    entries=[]
    for label,j,num in [('start-1',2,0),('start-alt',2,1),('start-early',0,0),('start-mid',1,0),
                        ('start-mid-alt',1,1)]:
        p=Plan.decode(locks[j]['picks'][num])
        entries.append(dict(id=label,plan=p,digest=fingerprint(pool,p)))
    validate(k,entries,c,'ladder')
    return entries


def generate(group,roots,out):
    c=setup(kits())
    if group=='bench':
        teams={k:challenge(k,roots,c) for k in (*PAIRS,*EXTRA)}
    else:
        roster=read(roots[0]/'64'/'ids.json')
        require(len(roster)==(8 if group=='ladder' else 4),'missing finalists')
        teams={k:new_seeds(k,roots[0],c) for k in roster}
    doc=dict(version=SERIES,cohort=group,teams=teams)
    require(not out.exists() or read(out)==json.loads(json.dumps(doc)),
            'different shortlist already frozen')
    write(out,doc)
    for k,entries in teams.items():
        print(k,len(entries),len(set(p['digest'] for p in entries)))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('group',choices=COHORTS)
    ap.add_argument('out',type=Path)
    ap.add_argument('roots',type=Path,nargs='+')
    args=ap.parse_args()
    generate(args.group,args.roots,args.out)
