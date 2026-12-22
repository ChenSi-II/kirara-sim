"""Reconstruct the payment graph and export only independently tested policies."""
import argparse
import csv
from pathlib import Path
from statistics import fmean,median
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_value import take
from .party_value_path import SERIES,TEST,METHODS,candidates,draw,summary
from .party_value_path_run import inputs
from .party_value_policy import checksum
from .party_value_receipts_report import payment
from .party_value_report import quality,panel
from .party_value_search import wide_pool
from .run import encode


def card(root,pool,source,edge,*,writer=None,scripts=None,archive=None):
    key=source['key']
    folder=root/key
    lock=take(folder/'choices.gz')
    test=take(folder/'paired.gz')
    variants,paths,names=candidates(pool,source,edge,lock)
    require(test['source']==checksum(lock) and test['series']==SERIES and
            test['verified']==TEST*len(variants) and test['paths']==paths and
            set(variants)==set(test['rows']),'wrong path measurements')
    seed=draw(key,'verify')
    if archive:
        zip_write(archive,key+'/source.json',encode(source))
        zip_write(archive,key+'/middle.json',encode(edge))
        for name in ('choices.gz','paired.gz','summary.json'):
            zip_write(archive,key+'/'+name,(folder/name).read_bytes())
    info=summary(lock,test)
    require(info==read(folder/'summary.json'),'changed path summary')
    ids={}
    plans=[]
    lines={}
    for h,(p,g,b) in variants.items():
        row=test['rows'][h]
        quality(row,key,pool,g,p,TEST,seed,b)
        view,cfg=panel(pool,key,row,lines,b)
        ids[h]=len(plans)
        plans.append(view)
        if scripts:
            zip_write(scripts,f'{key}/{ids[h]}.txt',cfg)
    chosen={}
    team='·'.join(pool.catalog['characters'][k]['name'] for k in pool.team.names[1:])
    for method,refs in paths.items():
        record=info['methods'][method]
        selected=method!='open'
        orders=names.get(method,[])
        labels=[payment(pool,p,axis) for p,axis in orders] if selected else ['独立重配']*2
        record.update(names=labels)
        indices=[ids[h] for h in refs]
        chosen[method]=dict(positions=indices,axes=[a for _,a in orders])
        if writer:
            for i,price in enumerate((3,4,5)):
                change=record['steps'][i-1] if i else None
                diff=record['vs'][i-1] if i else None
                writer.writerow([team,key,method,price,labels[i-1] if i else '原档',
                                 record['dps'][i],change['value'] if i else '',change['half'] if i else '',
                                 diff['value'] if i else '',diff['half'] if i else '',info['routes'],
                                 info['bills'],info['tuned'],seed,TEST,key+'/'+str(indices[i])+'.txt'])
    return info,dict(key=key,choices=chosen,plans=plans,lines=list(lines))


def compare(rows):
    out={}
    for method in ('balanced','end','open'):
        summary=[]
        for j in (0,1):
            values=[t['methods'][method]['vs'][j]['value'] for t in rows]
            summary.append(dict(avg=round(fmean(values)),median=round(median(values)),
                                positive=sum(x>0 for x in values),negative=sum(x<0 for x in values)))
        out[method]=summary
    return out


def report(src,pay,root,out,web):
    c=setup(kits())
    spec,sources,edges=inputs(src,pay,c)
    require(spec==read(root/'design.json'),'altered design')
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    cards=[]
    rows=[]
    with ZipFile(out/'paths-inputs.zip','w') as archive,ZipFile(out/'paths-scripts.zip','w') as scripts, \
         (out/'paths.csv').open('w',newline='',encoding='utf-8-sig') as fp:
        zip_write(archive,'design.json',encode(spec))
        writer=csv.writer(fp)
        writer.writerow(['队友','组队键','策略','金数','本次购买','DPS','较上一档','半宽','较四金优先','半宽',
                         '可行顺序','五金付费组合','基础调整数','种子','复测场数','脚本'])
        for i,(key,source) in enumerate(sources.items()):
            public,details=card(root,wide_pool(key,c),source,edges[key],writer=writer,
                                scripts=scripts,archive=archive)
            public['bucket']=i
            cards.append(details)
            rows.append(public)
            print('paths',key,[public['methods'][k]['dps'] for k in METHODS],flush=True)
    digest=checksum(rows)
    for i,details in enumerate(cards):
        (web/f'kirara-paths-{i}-data.js').write_bytes(
            encode([dict(series=SERIES,source=digest,**details)]))
    stats=dict(series=SERIES,source=digest,total=len(rows),test=TEST,evaluation=compare(rows),
               **{k:sum(row[k] for row in rows) for k in ('routes','bills','tuned','selection','verified')})
    (out/'paths-metrics.json').write_bytes(encode(stats))
    (web/'kirara-paths-data.js').write_bytes(encode([dict(**stats,rows=rows)]))
    print('comparison',stats['evaluation'],flush=True)
    print('done',len(rows),stats['routes'],stats['bills'],stats['selection']+stats['verified'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','pay','root','out','web'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    report(a.src,a.pay,a.root,a.out,a.web)
