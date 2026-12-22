"""A searchable inventory of all tested parties, without screening scores."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from ..model import require
from .party_deep import read,route
from .party_gear import setup,stellar_jump,pool_for
from .party_kits import kits
from .party_value import GOLD,DRIVER,PARTNER,ledger,setup_job
from .party_value_policy import BANDS,TRAIN,HOLD,checksum,census
from .run import encode

SERIES='open-inventory-1'


def inventory(data,c,jobs,design):
    records=[]
    known=set()
    train=design['train']
    test=set(design['audit'])
    for k in sorted(jobs):
        tag=route(data,k)
        job=jobs[k]
        label=train.get(k,'随机留出' if k in test else '')
        companions=[n for n in k.split('+') if n!=PARTNER]
        require(len(companions)==2 and len(set(companions))==2 and DRIVER not in companions,
                'unexpected team')
        known.update(companions)
        require(job['samples']==ledger(job['counts']),'wrong survey count')
        records.append(dict(key=k,band=label,rite=bool(tag['rite']),paths=tag['paths'],
                            sustain=tag['sustain'],allocations=job['counts'],runs=sum(job['samples'].values())))
    groups=Counter(t['band'] for t in records)
    require(len(records)==len(known)*(len(known)-1)//2 and len(train)==TRAIN and len(test)==HOLD
            and not test&set(train) and groups['随机留出']==HOLD and
            sum(groups[t] for t in BANDS)==TRAIN,'bad inventory')
    return dict(series=SERIES,source=design['survey'],fingerprint=checksum(records),
                available=sorted(known),groups=dict(groups),rows=records)


def write(src,out,web):
    d=kits()
    c=setup(d)
    jobs,design=census(src,d,c)
    meta=setup_job(d,c)
    instruments=read(src/'engines.json')
    require(instruments['survey']==design['survey'] and
            set(instruments['stellar'])=={k for k in jobs if stellar_jump(pool_for(k,c))},
            'different survey or instrument')
    doc=inventory(d,c,jobs,design)
    out.mkdir(parents=True,exist_ok=True)
    web.mkdir(parents=True,exist_ok=True)
    with (out/'inventory.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['队友','组队键','初始分组','能组出合仪','元素路线标签','生存标签',
                    '三金分配','四金分配','五金分配','初筛场数','星扩散落地修复','初筛记录摘要'])
        pairs=[]
        for r in doc['rows']:
            k=r['key']
            w.writerow(['·'.join(d[t]['name'] for t in k.split('+')),k,r['band'],r['rite'],
                        ' '.join(r['paths']),r['sustain'],*r['allocations'],r['runs'],
                        k in instruments['stellar'],checksum(jobs[k])])
            pairs.append([k,r['band'],r['rite'],r['paths'],r['sustain'],r['allocations'],r['runs']])
    require([sum(r['allocations'][j] for r in doc['rows']) for j in range(3)]==
            [meta['counts'][str(g)] for g in GOLD] and sum(r['runs'] for r in doc['rows'])==
            sum(meta['trials'].values()),'incorrect sum')
    book=dict(survey=meta,design=design,engines=instruments,groups=doc['groups'],
              fingerprint=doc['fingerprint'])
    (out/'inventory.json').write_bytes(encode(book))
    del doc['rows']
    (web/'kirara-inventory-data.js').write_bytes(encode([dict(**doc,rows=pairs)]))
    print('inventory',len(pairs),doc['source'],doc['groups'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for path in ('src','out','web'):
        ap.add_argument(path,type=Path)
    a=ap.parse_args()
    write(a.src,a.out,a.web)
