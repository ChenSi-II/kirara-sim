"""Check the shortlists, common budgets and paired tests of direct decisions."""
import argparse
import csv
from math import sqrt
from pathlib import Path
from statistics import fmean,stdev,median
from zipfile import ZipFile

from ..model import require
from . import party_value_direct as direct
from .export import zip_write
from .party_deep import read
from .party_gap_report import delta
from .party_gear import setup
from .party_kits import kits
from .party_value import take
from .party_value_buy import config,inspect
from .party_value_direct_run import design,fit,freeze
from .party_value_policy import checksum
from .party_value_receipts_report import payment
from .party_value_report import quality
from .party_value_search import wide_pool
from .rules import Plan
from .run import encode


def examine(pool,p,slate,z,test,group,writer=None,ledger=None,scripts=None):
    g=slate['g']
    k=slate['key']
    s=direct.seed(k,g,'validation')
    require(z==direct.choose(slate,z['full'],z['fast'],z['exam']) and checksum(z)==test['ref']
            and test['seed']==s and sorted(map(int,test['rows']))==direct.trials(z),'incorrect winners')
    items=direct.menu(pool,p,g)
    require(checksum(items)==slate['menu'] and len(items)==len(z['full']),'incomplete offers')
    names='·'.join(pool.catalog['characters'][n]['name'] for n in pool.team.names[1:])
    def name(i):
        return payment(pool,items[i],inspect(pool,p,items[i]))
    def path(i):
        return f'{k}/{g}-{i if i>=0 else "base"}.txt'
    for key,row in test['rows'].items():
        i=int(key)
        q,price,base=(p,g,None) if i<0 else (items[i],g+1,p)
        quality(row,k,pool,price,q,direct.VERIFY,s,base)
        if scripts:
            zip_write(scripts,path(i),config(pool,q,direct.VERIFY,price,base))
    base=test['rows']['-1']
    best=z['winners']['all']
    ref=test['rows'][str(best)]
    methods={}
    for m,i in z['winners'].items():
        t=test['rows'][str(i)]
        change=delta(t,base)
        gap=delta(ref,t)
        trials=direct.SCREEN*(len(items) if m=='all' else direct.WIDTH)
        methods[m]=dict(hit=i==best,loss=fmean(ref['values'])-fmean(t['values']),
                        gain=fmean(t['values'])-fmean(base['values']),trials=trials)
        if writer:
            writer.writerow([names,k,group,g+1,m,len(items),trials,i,name(i),int(i==best),base['dps'],
                t['dps'],change['value'],change['half'],gap['value'],gap['half'],direct.VERIFY,s,
                path(-1),path(i)])
    if ledger:
        for j,meta in enumerate(slate['scores']):
            chosen=z['short']
            ledger.writerow([names,k,group,g+1,j,name(j),meta['average'],meta['neural'],
                *[int(j in slate['picks'][m]) for m in direct.PICKS],z['fast'][j],
                z['exam'][chosen.index(j)] if j in chosen else '',z['full'][j],
                ' '.join(m for m,i in z['winners'].items() if i==j)])
    return dict(key=k,g=g+1,offers=len(items),methods=methods)


def summarize(rows):
    keys=sorted(set(t['key'] for t in rows))
    levels=set(t['g'] for t in rows)
    n=len(keys)
    z=len(rows)
    require(n in (12,64) and levels<={4,5} and
            len({(r['key'],r['g']) for r in rows})==z==n*len(levels),'mismatched sample')
    result={}
    for method in direct.ALL:
        data=[v['methods'][method] for v in rows]
        x=[r['gain'] for r in data]
        diff=[fmean(v['methods']['neural']['gain']-v['methods'][method]['gain'] for v in rows
                    if v['key']==k) for k in keys]
        result[method]=dict(avg=round(fmean(x)),middle=round(median(x)),hits=sum(d['hit'] for d in data),
            trials=sum(d['trials'] for d in data),miss=round(fmean(d['loss'] for d in data)),
            diff=round(fmean(diff)),half=round((2.2 if n==12 else 2)*stdev(diff)/sqrt(n)))
    return dict(count=z,offers=sum(t['offers'] for t in rows),teams=n,results=result)


def report(src,search,relay,root,out,web):
    data=kits()
    c=setup(data)
    spec,bases,keys=design(src,search,relay,data,c)
    require(spec==read(root/'design.json') and bases==read(root/'anchors.json'),'changed base')
    probes={k:take(root/'probes'/(k+'.gz')) for k in bases}
    model=fit(root,spec,data,c,bases,probes)
    plan=freeze(data,c,spec,bases,probes,model)
    locks={k:take(root/'locks'/(k+'.gz')) for k in keys}
    require(plan==read(root/'slates.json') and read(root/'chosen.json')=={k:checksum(v)
            for k,v in locks.items()},'different shortlist or purchase selection')
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    metrics={}
    count=0
    with ZipFile(out/'direct-inputs.zip','w') as archive,ZipFile(out/'direct-scripts.zip','w') as scripts, \
         (out/'direct.csv').open('w',encoding='utf-8-sig',newline='') as a, \
         (out/'direct-menu.csv').open('w',encoding='utf-8-sig',newline='') as b:
        rows=csv.writer(a)
        details=csv.writer(b)
        rows.writerow(['队友','组队键','组别','目标金数','方法','备选数','选试场次','中了第几项','购买项',
            '选项与全试相同','原档DPS','直接购买DPS','增量','配对半宽','全试减本方法','半宽','复测场数','复测种子',
            '原档脚本','购买脚本'])
        details.writerow(['队友','组队键','组别','目标金数','购买序号','购买项','均值分','网络分','随机入围',
            '均值入围','网络入围','4场初试','晋级复选','全试选定分','选中方法'])
        for name in ('design.json','anchors.json','slates.json','model.gz','chosen.json','ledger.json'):
            zip_write(archive,name,(root/name).read_bytes())
        for k in bases:
            zip_write(archive,'probes/'+k+'.gz',(root/'probes'/(k+'.gz')).read_bytes())
        for group,roster in spec['groups'].items():
            records=[]
            for k in roster:
                pool=wide_pool(k,c)
                for part in ('locks','tests'):
                    zip_write(archive,part+'/'+k+'.gz',(root/part/(k+'.gz')).read_bytes())
                test=take(root/'tests'/(k+'.gz'))
                z=locks[k]
                require(test['key']==z['key']==k and z['series']==test['series']==direct.SERIES and
                        test['ref']==checksum(z) and len(z['levels'])==len(test['levels'])==2,
                        'unpaired results')
                for base,slate,choice,observed in zip(bases[k],plan['slates'][k],z['levels'],test['levels']):
                    count+=direct.VERIFY*len(observed['rows'])
                    records.append(examine(pool,Plan.decode(base),slate,choice,observed,group,rows,details,scripts))
            metrics[group]=dict(pooled=summarize(records),levels=[
                summarize([r for r in records if r['g']==g]) for g in (4,5)])
    ledger=dict(**spec['costs'],verified=count,total=count+sum(spec['costs'].values()))
    require(ledger==read(root/'ledger.json') and ledger['screen']==sum(
        v['pooled']['results']['all']['trials'] for v in metrics.values()),'different cost')
    result=dict(series=direct.SERIES,source=checksum([plan,metrics,ledger]),train=len(spec['training']),
                teachers=model['header']['count'],width=direct.WIDTH,probe=direct.PROBE,screen=direct.SCREEN,
                test=direct.VERIFY,ledger=ledger,evaluation=metrics)
    (out/'direct-metrics.json').write_bytes(encode(result))
    (web/'kirara-direct-data.js').write_bytes(encode([result]))
    print('methods',[(g,r['pooled']) for g,r in metrics.items()],flush=True)
    print('done',len(keys),ledger['total'],flush=True)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','relay','root','out','web'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    report(a.src,a.search,a.relay,a.root,a.out,a.web)
