"""Roll-only ally sweep. Attack -> ER and Crit DMG -> Crit Rate are independent.

All references and cells get new common seeds. Count normal inputs between
each executed E and Q inside one visit to the field. Never assume an energy
shortage from the number of completed bursts alone.
"""
import argparse
from collections import Counter
from pathlib import Path
from statistics import fmean
import time
import zipfile

from ..model import ROLL,require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import store
from .engine import Bench,SEED_SPACE,stable_seed
from .export import zip_write
from .party_effects import KEY,GOLD
from .played_clock import simulate
from .roster import BY_KEY
from .rules import DURATION,Plan,freeze,render,validate
from .run import atomic,encode,load_latest,public

VERSION='ally-burst-1'
ER=tuple(range(2,9))
N=1024


def build(ref,er,cr):
    b=ref.members[1]
    rolls=dict(b.rolls)
    require(rolls=={'atk%':8,'cr':11,'cd':17,'er':2} and er in ER and cr in range(2),
            'expected fixed support baseline')
    rolls['atk%']-=er-2
    rolls['er']=er
    rolls['cd']-=cr
    rolls['cr']+=cr
    return ref.change(1,rolls=freeze(rolls))


def summarize_inputs(row):
    acc=Counter()
    skill=None
    between=0
    for x in row[1]['inputs'] or []:
        name=x['action']
        frame=x['frame']
        if name=='skill':
            acc['e']+=1
            skill=frame
            between=0
        elif name=='attack':
            if skill is not None:
                between+=1
        elif name=='burst':
            acc['q']+=1
            if skill is not None:
                acc.update(paired=1,delay=frame-skill,bridge=between)
                acc['noNormal' if not between else 'one' if between==1 else 'many']+=1
            skill=None
        elif name=='swap':
            skill=None
    return acc


def trial(a,bench,pool,p,n,seed):
    counts=Counter()
    def observe(b):
        for row in b['schedule']:
            counts.update(summarize_inputs(row))
    result=simulate(a,bench,pool,GOLD,p,seed,n,observe)
    require(counts['paired']==counts['one']+counts['many']+counts['noNormal'],'energy count')
    result['support']={k:counts[k] for k in ('e','q','paired','delay','bridge','noNormal','one','many')}
    return result


def index(rot,cr,er):
    return (rot*2+cr)*len(ER)+er-ER[0]


def table(records):
    points=[]
    for i,row in enumerate(records):
        r,c,e=i//(2*len(ER)),i//len(ER)%2,ER[i%len(ER)]
        require(i==index(r,c,e),'misaligned study')
        m=row['metrics']
        ally=row['actors'][1]
        v=row['visits'][5]
        require(v['appear']==N and ally['q']==row['support']['q'] and ally['e']==row['support']['e'],
                'some sixth visits missing or inconsistent counts')
        def against(j):
            return contrast(records[j]['values'],row['values'])
        peers=[against(index(r,c,u)) for u in ER]
        points.append(dict(rotation=r,crit=c,er=e,mean=round(fmean(row['values']),3),
                           yanfei=m['personal'],pingmo=round(ally['dps'],3),casts=m['charges'],hits=m['hits'],
                           vapes=m['success'],arrival=v['start'],lastHits=v['hits'],q=m['q'],double=m['doubleHit'],
                           support=row['support'],against=peers,critSwap=against(index(r,1-c,e)),
                           reference=against(index(r,0,ER[0]))))
    return points


def main(args):
    pool=Pool(BY_KEY[KEY],read_catalog())
    clock,=load_latest(args.clock/'clock.js')
    require(clock['engine']==digest(args.binary) and clock['sensor']==digest(args.sensor) and
            clock['seedSpace']==SEED_SPACE and clock['team']==KEY and clock['gold']==GOLD and
            pool.team.names[1]=='pingmo','wrong reference')
    parents=[Plan.decode([clock['arms'][k]['members'],clock['arms'][k]['rotation']]) for k in ('aa','ab')]
    require(parents[0].members==parents[1].members and parents[0].rotation!=parents[1].rotation,
            'baseline should vary only in rotation')
    seed=stable_seed(SEED_SPACE,VERSION,KEY,GOLD)
    settings=dict(version=VERSION,engine=clock['engine'],sensor=clock['sensor'],seedSpace=SEED_SPACE,
                  clock=digest(args.clock/'clock.js'),team=KEY,gold=GOLD,seed=seed,n=N,step=ROLL['er'],levels=list(ER))
    args.out.mkdir(mode=0o700,parents=True,exist_ok=True)
    cfg=args.out/'settings.json'
    if cfg.is_file():
        require(load_latest(cfg)==settings,'study version changed')
    else:
        atomic(cfg,encode(settings))
    plans=[build(ref,e,c) for ref in parents for c in (0,1) for e in ER]
    require(len(set(plans))==2*2*len(ER),'duplicated cell')
    for p in plans:
        validate(p,pool.team,pool.catalog,GOLD)
    records=[]
    bench=Bench(args.binary)
    try:
        for i,p in enumerate(plans):
            if (args.out/'pause').is_file():
                return
            file=args.out/f'{i:02}.gz'
            if not file.is_file():
                store(file,trial(args,bench,pool,p,N,seed))
            record=inflate(file)
            x=record['support']
            require(record['seed']==seed and record['plan'] and Plan.decode(record['plan'])==p and
                    record['config']==render(p,pool.team,DURATION,N) and len(record['values'])==N and
                    x['paired']==x['noNormal']+x['one']+x['many'] and x['paired']<=x['q'],'changed record')
            require(bench.run(render(p,pool.team,DURATION,8),8,seed,pool.team.goal,True)['values']==record['values'][:8],
                    'replay mismatch')
            print(int(time.time()),i,round(fmean(record['values'])),x['q'],x['bridge'],x['delay'],
                  round(record['visits'][5]['start']/60/N,3) if len(record['visits'])>=6 else None,flush=True)
            records.append(record)
    finally:
        bench.close()
    data=dict(**settings,points=table(records),samples=N*len(plans),at=max(x['at'] for x in records))
    file=args.out/'ally.js'
    if file.exists():
        require(encode([data])==file.read_bytes(),'stale table')
    else:
        public(file,data)
    if args.bundle:
        with zipfile.ZipFile(args.bundle,'x') as z:
            zip_write(z,'ally.json',encode(data))
            zip_write(z,'replay.jsonl',b'\n'.join(encode(dict(index=i,config=r['config'],goal=pool.team.goal,
                      detail=True,n=N,seed=seed,values=r['values'])) for i,r in enumerate(records))+b'\n')
        print('bundle',digest(args.bundle),flush=True)
    print('verified',data['samples'],digest(file),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ('binary','sensor','clock','out'):
        parser.add_argument('--'+k,type=Path,required=True)
    parser.add_argument('--bundle',type=Path)
    main(parser.parse_args())
