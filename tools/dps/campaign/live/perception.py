"""Observe a locked party, separate ownership from scaling and test one stat at a time.

The active leaderboard uses its original binary and unmodified legal plans.
Synthetic probes are contrasts, never items that can be sent to search. The
profile has its own opt-in listener and must reproduce the entire baseline.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import fmean
import subprocess
import time

from ..model import ROLL, require
from .audit import read_checkpoint
from .catalog import read_catalog
from .controls import contrast
from .discover import digest
from .duet_search import store
from .engine import Bench, SEED_SPACE, stable_seed
from .network import NICOLE
from .roster import BY_KEY
from .rules import DURATION, Plan, render, freeze, valid_rolls, validate
from .run import atomic, encode, load_latest

VERSION='party-sense-1'
STATS=('atk%', 'em', 'cr', 'cd', 'hp%', 'def%', 'er')
# A hypothetical goblet-sized DMG increment, normalized to the same
# fraction of a goblet as an ATK% roll. DMG% is NOT a legal substat.
ELEMENT_STEP=ROLL['atk%']


def profile_run(sensor,script,n,seed,goal):
    q=dict(config=script,n=n,seed=seed,goal=goal,profile=True,detail=True)
    env=dict(os.environ,GOMAXPROCS='1',GOMEMLIMIT='192MiB')
    data=json.loads(subprocess.check_output([str(Path(sensor).resolve())],
                                             env=env,input=encode(q)+b'\n'))
    require('error' not in data,data.get('error','failed profile'))
    require('profile' in data and data['n']==n,'use the profile-enabled diagnostic binary')
    return data


def check_profile(data,raw,team):
    profile=data['profile']['members']
    n=raw['n']
    require(len(profile)==4 and sum(m['frames'] for m in profile)==n*DURATION*60,
            'on-field time mismatch')
    require(raw['trace']['particleCount']==19*n and len(raw['values'])==n,'incomplete baseline')
    require(abs(sum(m['damage'] for m in raw['members'])/(n*DURATION)-raw['mean'])<1e-5,
            'unattributed damage')
    for i,(name,m,ref) in enumerate(zip(team.names,profile,raw['members'])):
        require(name==m['name'] and m['frames']>=0,'actor mismatch')
        groups=m['groups'] or []
        amounts=Counter()
        for h in groups:
            require(h['slot']==i and h['hits']>0 and 0<=h['crits']<=h['hits'] and
                    0<=h['vapes']<=h['hits'] and 0<=h['capped']<=h['hits'] and
                    h['damage']>0 and 0<=h['off']<=h['damage'] and
                    0<=h['amplified']<=h['damage'],'inconsistent hit profile')
            amounts[h['source']]+=h['damage']
        require(amounts.keys()==ref['sources'].keys() and
                all(math.isclose(v,ref['sources'][k],rel_tol=2e-11) for k,v in amounts.items()),
                'source totals')
        for key,field in [('damage','damage'),('critWeight','critable'),('excess','overflow'),
                          ('rawRate','rate'),('cd','critDamage')]:
            require(math.isclose(sum(h[key] for h in groups),ref[field],rel_tol=2e-11,abs_tol=1e-6),
                    f'profile does not match {field}')
    require({k:v for k,v in data.items() if k!='profile'}==raw,'observer changed a run')


def stat_line(script,name):
    key=name+' add stats '
    where=[line for line in script.splitlines() if line.startswith(key)]
    require(len(where)==1 and where[0].endswith(';'),'missing canonical stats')
    pairs=[s.split('=') for s in where[0][len(key):-1].split()]
    require(len(dict(pairs))==len(pairs),'duplicate stats')
    return key,where[0],dict(pairs)


def offset(script,name,stat,delta):
    # Change exactly one numeric token, preserve all equipment and the axis.
    key,line,pairs=stat_line(script,name)
    amount=float(pairs.get(stat,0))+delta
    require(math.isfinite(amount) and amount>=-1e-8,'negative diagnostic stat')
    pairs[stat]=f'{max(0.,amount):.6f}'
    fresh=key+' '.join(k+'='+v for k,v in pairs.items())+';'
    require(line!=fresh,'unchanged probe')
    return script.replace(line,fresh,1)


def probes(team,p,script,catalog,g,n,swaps=True):
    """Same design for all actors. No role or per-name stat ranking is supplied."""
    for i,(name,b) in enumerate(zip(team.names,p.members)):
        element=catalog['characters'][name]['element']+'%'
        for stat in (*STATS,element):
            step=ROLL.get(stat,ELEMENT_STEP)
            yield i,'increment',stat,step,offset(script,name,stat,step)
        # A large removal can reveal a teammate buff already at its cap.
        _,_,attrs=stat_line(script,name)
        for stat in ('atk%','hp%','er'):
            amount=float(attrs.get(stat,0))
            if amount>0:
                yield i,'remove',stat,-amount,offset(script,name,stat,-amount)
        if not swaps:
            continue
        for source,target in [('cr','cd'),('cd','cr'),('cr','atk%'),('cr','em'),
                              ('atk%','em'),('em','atk%'),('er','cd'),('er','atk%')]:
            values=Counter(dict(b.rolls))
            if values[source]<1:
                continue
            values[source]-=1
            values[target]+=1
            rolls=freeze(values)
            if valid_rolls(b.mains,rolls,g):
                other=p.change(i,rolls=rolls)
                validate(other,team,catalog,g)
                yield i,'transfer',source+'>'+target,1,render(other,team,DURATION,n)


def token(script):
    return hashlib.sha256(script.encode()).hexdigest()


def compact(data):
    n=data['n']
    return dict(values=data['values'],members=[m['damage']/(DURATION*n) for m in data['members']],
                bursts=[m['bursts']/n for m in data['members']],
                skills=[m['skills']/n for m in data['members']],
                hits=data['hits'],eligible=data['eligible'],success=data['success'])


def run_part(args,team,seed,experiments):
    bench=Bench(args.binary)
    try:
        for path,(i,family,stat,step,script) in experiments:
            if path.exists():
                continue
            data=bench.run(script,args.n,seed,team.goal,True)
            require(data['trace']['particleCount']==19*args.n,'unexpected scenario')
            store(path,dict(slot=i,group=family,stat=stat,step=step,script=token(script),
                            seed=seed,**compact(data)))
            print(int(time.time()),team.key,args.gold,i,family,stat,round(data['mean'],2),flush=True)
    finally:
        bench.close()


def anchor(args):
    team=BY_KEY[args.team]
    rec=read_checkpoint(args.root,team.key,args.gold,args.phase)
    d=rec['detail']
    plan=Plan.decode(rec['plan'])
    cat=read_catalog()
    validate(plan,team,cat,args.gold)
    require((d['team'],d['gold'],d['phase'])==(team.key,args.gold,args.phase) and
            d['script']==render(plan,team,DURATION,d['n']),'anchor changed')
    script=render(plan,team,DURATION,args.n)
    # Illustrations may replay the original seeds. Never use this file as a
    # training set or promote the diagnostics into a particular gold point.
    seed=d['scenes'][0]['seed'] if args.replay else stable_seed(
        SEED_SPACE,VERSION,team.key,args.gold,args.phase,'diagnostics')
    config=dict(version=VERSION,engine=digest(args.binary),sensor=digest(args.sensor),
                code=digest(Path(__file__)),team=team.key,gold=args.gold,phase=args.phase,
                n=args.n,seed=seed,archived=args.replay,script=token(script),
                transfers=not args.no_transfers,source=token(d['script']))
    manifest=load_latest(args.root/'manifest.json')
    require(config['engine']==manifest['engine'] and manifest['seedSpace']==SEED_SPACE,
            'wrong benchmark')
    trials=list(probes(team,plan,script,cat,args.gold,args.n,not args.no_transfers))
    require(len({token(t[-1]) for t in trials})==len(trials),'duplicate intervention')
    jobs=[(args.out/f'test-{j:03d}.gz',row) for j,row in enumerate(trials)]
    return team,rec,config,script,jobs


def run(args):
    team,rec,cfg,script,jobs=anchor(args)
    args.out.mkdir(parents=True,exist_ok=True,mode=0o700)
    settings=args.out/'settings.json'
    if settings.exists():
        require(load_latest(settings)==cfg,'different experiment, choose a new output')
    else:
        atomic(settings,encode(cfg))
    seed=cfg['seed']
    bench=Bench(args.binary)
    try:
        raw=bench.run(script,args.n,seed,team.goal,True)
    finally:
        bench.close()
    if args.replay:
        require(args.n<=len(rec['values'][0]) and
                all(abs(a-b)<1e-6 for a,b in zip(raw['values'],rec['values'][0])),
                'archive does not replay')
    diagnostic=profile_run(args.sensor,script,args.n,seed,team.goal)
    check_profile(diagnostic,raw,team)
    base=args.out/'baseline.gz'
    if base.exists():
        require(json.loads(gzip.decompress(base.read_bytes()))==diagnostic,'baseline changed')
    else:
        store(base,diagnostic)
    pending=[j for j in jobs if not j[0].exists()]
    print('matched',args.n,raw['mean'],'pending',len(pending),'of',len(jobs),flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as workers:
        futures=[workers.submit(run_part,args,team,seed,pending[i::args.workers])
                 for i in range(args.workers)]
        for f in futures:
            f.result()
    print('complete',len(jobs),'paired simulations',len(jobs)*args.n,flush=True)


def arguments(p):
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--sensor',type=Path,required=True)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--team',choices=sorted(NICOLE),default='oracle')
    p.add_argument('--gold',type=int,default=12)
    p.add_argument('--phase',choices=(0,1,2,3),type=int,default=2)
    p.add_argument('--n',type=int,default=512)
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)
    p.add_argument('--replay',action='store_true')
    p.add_argument('--no-transfers',action='store_true')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    a=p.parse_args()
    require(2<=a.n<=4096,'diagnostic batch size')
    run(a)
