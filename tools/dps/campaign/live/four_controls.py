"""Fixed 4-gold diagnostic controls. Never a source of new nominations."""
import argparse
from hashlib import sha256
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet import chain
from .duet_follow import branches,LABELS
from .duet_search import file_at,store
from .engine import Bench,SEED_SPACE
from .export import zip_write
from .four_gold import G,KEYS,seed_for,pack,delta,key_for
from .ladder_effects import decompose
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import encode,public

VERSION='four-cross-1'
REPEAT=1024


def reset_chain(plan,code):
    """Keep the number of requests, E position, fallback, allies and exit."""
    require(code in (0,1) and len(plan.rotation)>=18,'need a composed attack')
    r=list(plan.rotation)
    count=len(chain(r))
    r[7]=code
    r[17:]=[code]*(count-1)
    return plan._replace(rotation=tuple(r))


def pick(pool,a):
    k=pool.team.key
    check=file_at(a.review,k,G)
    proposal=inflate(check)
    require(proposal['gold']==G and proposal['team']==k and proposal['version']=='four-lock-1' and
            proposal['engine']==a.engine, 'wrong lock')
    guided=inflate(file_at(a.guided,k,G))
    require((guided['team'],guided['gold'],guided['mode'])==(k,G,'guided'),'wrong first pass')
    return [Plan.decode(guided['options'][0]),Plan.decode(proposal['locked'][0])]


def definitions(pool,old,base):
    k=pool.team.key
    choices={'base':(base,4),'guided':(old,4),
             'newMoves':(Plan(old.members,base.rotation),4),
             'newGear':(Plan(base.members,old.rotation),4)}
    if any(x in pool.team.names for x in ('pingmo','qingping')):
        choices['five']=(base,5)
    step,options=branches(base)
    if options:
        for i,p in enumerate(options):
            choices['e'+str(i)]=(p,4)
        for code,name in enumerate(('az','two')):
            choices[name]=(reset_chain(base,code),4)
        if k=='lily':
            flags=list(base.rotation)
            flags[15]=0
            choices['noStop']=(base._replace(rotation=tuple(flags)),4)
            # Compare exactly one weapon at a time, at unchanged artifacts.
            # Both reference weapons are free standard R1 at four gold.
            for name,mask in (('spear',1),('sword',2),('both',3)):
                p=base
                for i in (1,2):
                    if mask & i:
                        b=old.members[i]
                        p=p.change(i,weapon=b.weapon,refine=b.refine)
                choices[name]=(p,4)
    return choices,step


def row(a,pool,bench,archive):
    k=pool.team.key
    old,base=pick(pool,a)
    tests,active=definitions(pool,old,base)
    seed=seed_for(k,'fixed-cross')
    folder=a.out/k
    folder.mkdir(parents=True,exist_ok=True)
    matrix={}
    trials={}
    summaries={}
    all_runs=[]
    for slug,(plan,num) in tests.items():
        validate(plan,pool.team,pool.catalog,G)
        def config(n):
            return render(plan,pool.team,DURATION,n,num)
        script=config(REPEAT)
        fingerprint=sha256(script.encode()).hexdigest()
        matrix[slug]=fingerprint
        if fingerprint in trials:
            continue
        path=folder/(fingerprint+'.gz')
        identity=dict(version=VERSION,team=k,gold=4,engine=a.engine,n=REPEAT,seed=seed,
                      script=fingerprint,particles=num)
        if not path.exists():
            require(not archive,'not measured')
            outcome=bench.run(script,REPEAT,seed,pool.team.goal,True)
            summary=pack(plan,pool,outcome,REPEAT)
            for x in ('members','rotation','payment','order','field','script'):
                del summary[x]
            store(path,dict(**identity,result=summary,values=outcome['values']))
        test=inflate(path)
        require(all(test[m]==v for m,v in identity.items()) and len(test['values'])==REPEAT and
                abs(fmean(test['values'])-test['result']['mean'])<.001,'wrong intervention')
        if archive:
            repeat=bench.run(config(a.replay),a.replay,seed,pool.team.goal,True)
            require(all(abs(x-y)<1e-5 for x,y in zip(repeat['values'],test['values'])),'inconsistent replay')
            all_runs.append(dict(**identity,config=script,values=test['values'],
                                 detail=True,goal=pool.team.goal,plan=plan))
        trials[fingerprint]=test['values']
        summaries[fingerprint]=test['result']
    values={name:trials[v] for name,v in matrix.items()}
    by_name={name:dict(**summaries[s],id=s,delta=delta(values['base'],values[name])) for name,s in matrix.items()}
    factors=decompose(*(values[x] for x in ('guided','newMoves','newGear','base')))
    return dict(team=k,gold=G,seed=seed,baseline=key_for(base,pool.team),old=key_for(old,pool.team),
                active=active,n=REPEAT,labels=list(LABELS),arms=by_name,factors=factors,
                samples=len(trials)*REPEAT),all_runs


def run(a,keys):
    bench=Bench(a.binary)
    catalog=read_catalog()
    points=[]
    summary=[]
    try:
        for k in keys:
            p,logs=row(a,Pool(BY_KEY[k],catalog),bench,a.report)
            points.append(p)
            summary.extend(logs)
            print(k,p['samples'],p['active'],[(k,round(r['delta'][0]),round(r['delta'][1]))
                  for k,r in p['arms'].items()],[(key,round(v[0]),round(v[1]))
                  for key,v in p['factors'].items() if key in ('gear','moves','interaction')],flush=True)
    finally:
        bench.close()
    if a.report:
        require(set(keys)==set(KEYS) and a.bundle and not a.report.exists() and not a.bundle.exists() and
                len(summary)*REPEAT==sum(x['samples'] for x in points),'incomplete report')
        doc=dict(version=VERSION,engine=a.engine,seedSpace=SEED_SPACE,gold=G,n=REPEAT,points=points,
                 replay=a.replay,samples=len(summary)*REPEAT)
        with ZipFile(a.bundle,'x') as z:
            zip_write(z,'four-cross.json',encode(doc))
            zip_write(z,'replay.jsonl',b'\n'.join(map(encode,summary))+b'\n')
        public(a.report,doc)
        print('verified',doc['samples'],digest(a.report),digest(a.bundle),flush=True)
    print('complete',len(keys),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('binary','guided','review','out'):
        p.add_argument('--'+arg,required=True,type=Path)
    p.add_argument('--report',type=Path)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--teams',default=','.join(KEYS))
    p.add_argument('--replay',type=int,default=8)
    a=p.parse_args()
    a.engine=digest(a.binary)
    keys=a.teams.split(',')
    require(keys and set(keys)<=set(KEYS) and len(set(keys))==len(keys) and 4<=a.replay<=REPEAT,
            'restricted study')
    run(a,keys)
