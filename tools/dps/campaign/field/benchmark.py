"""Paired pre-publication test of the short-search operator.

Use a closed search queue as the control. Same inputs, proposal seed,
common random numbers and candidate caps. No holdout data is used.
"""
import argparse
from collections import Counter,defaultdict
from dataclasses import replace
from pathlib import Path
from statistics import fmean,median,stdev

from ..live.bench import Bench,InvalidRotation,stable_seed
from ..live.controls import contrast
from ..live.rules import Plan
from ..model import require
from .batch import digest,extract,location
from .edition import VERSION,NAMES
from .moves import render
from .pool import Library,read,save,valid_performance
from .race import BUDGETS,Race,fingerprint
from .report import write_csv


def compare(lib,bench,job,old,budget,n):
    key,g=job['key'],job['gold']
    pool=lib.party(tuple(job['names']))
    require(pool.team.key==key==old['key'] and old['gold']==g,'different team')
    race=Race(pool,bench,g,old['round'],replace(budget,blend=True))
    updated=race.run((Plan.decode(v) for v in extract(job)),protect=job.get('protect',3),
                     retain=job.get('retain',False))
    require(old['unique']==updated['unique'] and
            [(tag,size,seed) for tag,size,seed,*_ in old['heats']]==
            [(tag,size,seed) for tag,size,seed,*_ in updated['heats']],'unequal search conditions')
    seed=stable_seed(VERSION,'operators',key,g,old['round'])
    trials={}
    tested=[]
    for item in (old,updated):
        row=item['finalists'][0]
        config=render(pool,Plan.decode(row['plan']),n)
        require(fingerprint(config)==row['id'],'definition changed during comparison')
        if config not in trials:
            trials[config]=bench.run(config,n,seed,'',True,per_member=True)
        tested.append(trials[config])
    a,b=tested
    d=contrast(a['values'],b['values'])
    return dict(key=key,gold=g,driver=pool.team.names[0],roster=pool.team.names,seed=seed,
                before=round(a['mean'],3),after=round(b['mean'],3),delta=d['delta'],half=d['half'],
                old=valid_performance(a),new=valid_performance(b),same=len(trials)==1,
                ratio=b['mean']/a['mean']-1,probes=old['unique'],previous=old['samples'],
                current=updated['samples'],paired=n*len(trials))


def run(source,control,catalog,binary,n,out,limit):
    meta=read(control/'manifest.json')
    require(meta['engine']==digest(binary) and meta['catalog']==digest(catalog)
            and meta['version']==VERSION and meta['source']==digest(source),'incompatible engine or source')
    budget=BUDGETS[meta['budget']]
    require(not budget.blend and not budget.coverage and budget.probes<400,'expected short baseline')
    root=out/'paired'
    root.mkdir(parents=True,exist_ok=True)
    spec=dict(input=meta,n=n,limit=limit)
    if (out/'conditions.json').exists():
        require(read(out/'conditions.json')==spec,'changed conditions')
    save(out/'conditions.json',spec)
    lib=Library(catalog)
    bench=Bench(binary)
    summary=Counter()
    rows=[]
    try:
        jobs=sorted(read(source)['jobs'],key=lambda j:stable_seed('ab',j['key'],j['gold']))
        for job in jobs[:limit or None]:
            key,g=job['key'],job['gold']
            path=location(root,key,g)
            if not path.exists():
                old=read(location(control,key,g))
                save(path,compare(lib,bench,job,old,budget,n))
            r=read(path)
            rows.append(r)
            summary.update(n=1,before=r['previous'],after=r['current'],additional=r['paired'],
                           valid_before=r['old'],valid_after=r['new'],same=r['same'])
            if len(rows)%10==0:
                print(dict(summary),'mean change',round(fmean(x['ratio'] for x in rows)*100,3),flush=True)
    finally:
        bench.close()
    valid=[x for x in rows if x['old'] and x['new']]
    require(len(valid)>1,'no matched eligible policies')
    ratios=[x['ratio']*100 for x in valid]
    gains=sum(x['delta']>x['half'] for x in valid)
    losses=sum(x['delta']<-x['half'] for x in valid)
    summary.update(comparable=len(valid),gains=gains,losses=losses)
    stats=dict(mean=fmean(ratios),median=median(ratios),half=1.96*stdev(ratios)/len(valid)**.5,**summary)
    save(out/'operators.json',stats)
    write_csv(out/'operators.csv',['站场','阵容','金数','基准DPS','新搜索DPS','差值','95%半宽','变化百分比','基准达标',
                             '新搜索达标','相同脚本','两组各自候选数','基准场数','新搜索场数','对照每案场数','种子'],
             [[NAMES[r['driver']],'/'.join(r['roster']),r['gold'],r['before'],r['after'],r['delta'],r['half'],
               round(r['ratio']*100,5),r['old'],r['new'],r['same'],r['probes'],r['previous'],r['current'],n,r['seed']]
              for r in rows])
    print('finished',stats)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('source','control','catalog','binary','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--n',type=int,default=160)
    ap.add_argument('--limit',type=int,default=0)
    run(**vars(ap.parse_args()))
