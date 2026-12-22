"""All subsets of actual changes between two locked finalists, at fixed gold.

The two endpoints are read verbatim from the paired 2,048-run validation.
Only the intermediate configurations require additional simulator calls.
"""
import argparse
from itertools import permutations
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_search import store
from .engine import Bench,SEED_SPACE
from .export import zip_write
from .four_gold import G,key_for,pack,delta
from .four_local import KEYS
from .ladder_effects import statistic
from .options import spending
from .roster import BY_KEY
from .rules import DURATION,Plan,validate,render
from .run import public,encode,load_latest

VERSION='four-explain-1'
N=2048


def dimensions(before,after):
    return [i for i in range(4) if before.members[i]!=after.members[i]]+(
        [4] if before.rotation!=after.rotation else [])


def build(before,after,axes,mask):
    require(0<=mask<2**len(axes) and axes==dimensions(before,after),'wrong change mask')
    active={i for j,i in enumerate(axes) if mask & (1<<j)}
    return Plan(tuple(after.members[i] if i in active else b for i,b in enumerate(before.members)),
                after.rotation if 4 in active else before.rotation)


def fair(paths):
    # Mean marginal contribution over all permutations, computed per seed.
    count=(len(paths)-1).bit_length()
    n=len(paths[0])
    require(1<=count<=5 and len(paths)==1<<count and all(len(row)==n for row in paths),
            'incomplete factorial')
    orders=list(permutations(range(count)))
    vectors=[[0.]*n for _ in range(count)]
    for order in orders:
        mask=0
        for i in order:
            target=mask | (1<<i)
            for j,(x,y) in enumerate(zip(paths[mask],paths[target])):
                vectors[i][j]+=(y-x)/len(orders)
            mask=target
    require(all(abs(sum(r[j] for r in vectors)-(paths[-1][j]-paths[0][j]))<1e-5
                for j in range(n)),'non-additive contributions')
    return vectors


def run_team(a,doc,bench,pool):
    k=pool.team.key
    part=next(row for row in doc['points'] if row['team']==k)
    review=part['review']
    old,new=[review['arms'][key] for key in ('incumbent','best')]
    before,after=[Plan.decode([v['members'],v['rotation']]) for v in (old,new)]
    axes=dimensions(before,after)
    require(len(axes)==4 and axes[-1]==4 and old['payment']==new['payment'] and
            old['n']==new['n']==N and review['gold']==G,'not exactly four changes')
    slot=a.trials/k/'confirm.gz'
    r=inflate(slot)
    seed=review['seed']
    require(r['engine']==doc['engine']==a.engine and r['n']==N and r['seed']==seed and
            r['source']['incumbent']==old['script'] and r['source']['best']==new['script'],
            'different endpoints')
    dest=a.out/k
    dest.mkdir(exist_ok=True,parents=True)
    values=[]
    arms=[]
    logs=[]
    for mask in range(1<<len(axes)):
        p=build(before,after,axes,mask)
        validate(p,pool.team,pool.catalog,G)
        h=key_for(p,pool.team)
        require(list(spending(pool,p))==old['payment'],'different price')
        path=dest/(h+'.gz')
        script=render(p,pool.team,DURATION,N)
        if mask in (0,(1<<len(axes))-1):
            item=r['results'][h]
        else:
            if not path.exists():
                require(not a.report,'missing factor')
                raw=bench.run(script,N,seed,pool.team.goal,True)
                store(path,dict(engine=a.engine,seed=seed,values=raw['values'],arm=pack(p,pool,raw,N)))
            item=inflate(path)
            require((item['seed'],item['engine'])==(seed,a.engine),'different seed')
            if a.report:
                replay=bench.run(render(p,pool.team,DURATION,a.replay),a.replay,seed,pool.team.goal,True)
                require(all(abs(x-y)<1e-5 for x,y in zip(replay['values'],item['values'])),
                        'mismatched intervention replay')
            logs.append(dict(team=k,id=h,config=script,detail=True,goal=pool.team.goal,n=N,seed=seed,
                             gold=G,mask=mask,values=item['values']))
        arm=item['arm']
        require(arm['script']==h and arm['n']==len(item['values'])==N and
                abs(fmean(item['values'])-arm['mean'])<.001,'mismatched arm')
        values.append(item['values'])
        arms.append({key:arm[key] for key in ('mean','half','script','units','q','double','vapes',
                                             'eligible','overflow','charge','eye','hits')})
        arms[-1]['delta']=delta(values[0],values[-1])
    require(len({arm['script'] for arm in arms})==16 and arms[-1]['delta']==review['changes']['incumbent'],
            'different total')
    avg=fmean(values[0])
    response=[statistic(v,avg) for v in fair(values)]
    drops=[delta(values[-1],values[15^(1<<i)]) for i in range(4)]
    row=dict(team=k,axes=axes,gold=G,seed=seed,arms=arms,n=N,average=response,remove=drops,
             samples=N*len(logs),orders=24)
    print(k,row['samples'],axes,response,drops,flush=True)
    return row,logs


def main(a):
    require(digest(a.source)==a.expected and bool(a.report)==bool(a.bundle) and
            ((a.team in KEYS and not a.report) or (a.report and not a.team)),'scope')
    doc=load_latest(a.source)[0]
    require(doc['engine']==a.engine and doc['version']=='four-speed-1' and
            doc['seedSpace']==SEED_SPACE and doc['gold']==G,'incompatible source')
    catalog=read_catalog()
    bench=Bench(a.binary)
    points=[]
    examples=[]
    try:
        for key in KEYS if a.report else [a.team]:
            row,logs=run_team(a,doc,bench,Pool(BY_KEY[key],catalog))
            points.append(row)
            examples.extend(logs)
    finally:
        bench.close()
    if a.report:
        require(not a.report.exists() and not a.bundle.exists(),'published')
        data=dict(engine=a.engine,seedSpace=SEED_SPACE,version=VERSION,points=points,n=N,gold=G,
                  source=a.expected,samples=len(examples)*N,replay=a.replay)
        with ZipFile(a.bundle,'x') as z:
            zip_write(z,'four-explain.json',encode(data))
            zip_write(z,'replay.jsonl',b'\n'.join(map(encode,examples))+b'\n')
        public(a.report,data)
        print('verified',data['samples'],digest(a.report),digest(a.bundle),flush=True)
    print('complete',len(points),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ('binary','source','trials','out'):
        cli.add_argument('--'+name,type=Path,required=True)
    cli.add_argument('--team',choices=KEYS)
    cli.add_argument('--expected',required=True)
    cli.add_argument('--report',type=Path)
    cli.add_argument('--bundle',type=Path)
    cli.add_argument('--replay',type=int,choices=(4,8,16,32),default=8)
    args=cli.parse_args()
    args.engine=digest(args.binary)
    main(args)
