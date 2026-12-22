"""Recompute audit checks without retraining or reordering locked finalists."""
import argparse
from collections import Counter
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_deep import read
from .party_gap_report import check, delta
from .party_gear import setup
from .party_kits import kits
from .party_online import (VERSION, ROUNDS, BUDGET, COST, WIDTH, SHARED, SEED, MODES, FINAL, seed,
                           start_point, prepare, OnlineInput)
from .party_refine import fingerprint
from .party_scale import PAIRS, EXTRA, team_pool
from .party_scale_report import display
from .party_strings import compile_plan
from .rules import Plan,allocation


def verify_steps(pool,trace,root,lock):
    tracks=trace['tracks']
    require(len(tracks['direct'])==ROUNDS and len(tracks['online'])==ROUNDS-1,'incomplete trace')
    for m in MODES:
        prev=root
        obs=trace['obs']
        rounds=tracks['direct'] if m=='direct' else [tracks['direct'][0],*tracks['online']]
        for i,t in enumerate(rounds):
            batch=[Plan.decode(p) for p in t['plans']]
            info=t['choice']
            n=BUDGET[0][0]
            require(batch[0]==prev and root in batch and len(batch)==len(set(batch))==n and
                    len({fingerprint(pool,p) for p in batch})==n,'wrong pool')
            ids=info['indices']
            require(len(ids)==len(set(ids))==n and min(ids)==0 and max(ids)<WIDTH and
                    ids[:SHARED]==list(range(SHARED)) and len(info['labels'])==n,'shorter scan')
            if m=='direct' or i==0:
                require(ids==list(range(n)) and info['features']==info['trained']==0,'direct filter')
            else:
                enc=OnlineInput(pool,trace['panels'],batch[0],obs)
                require(len(enc.row(batch[0]))==info['features'] and info['trained']==i*n,'wrong features')
            require(len(t['race'])==len(BUDGET),'incomplete race')
            protected=list(dict.fromkeys([0,batch.index(root)]))
            expected=list(range(n))
            for k,(ranking,(size,_)) in enumerate(zip(t['race'],BUDGET)):
                order=[v[0] for v in ranking]
                require(len(order)==size and set(order)==set(expected) and
                        all(j>0 for _,j in ranking) and ranking==sorted(ranking,key=lambda x:-x[1]),
                        'unexpected ranking')
                if k+1<len(BUDGET):
                    expected=list(dict.fromkeys([*protected,*order]))[:BUDGET[k+1][0]]
            prev=batch[order[0]]
            obs=t['observation']
        require(prev==Plan.decode(lock['picks'][m]) and
                lock['ids'][m]==[fingerprint(pool,batch[j]) for j in order],'changed nomination')
    require(tracks['online'][0]['choice']['digest']==tracks['direct'][1]['choice']['digest'],
            'different second proposal universe')


def validate_job(k,folder,source,c):
    item=read(folder/(k+'.json'))
    pool=prepare(team_pool(k,c))
    root=start_point(source,k)
    lock=read(folder/(k+'-lock.json'))
    require(item['key']==k and item['source']==SEED and item['version']==VERSION and
            item['lock']==lock and lock['version']==VERSION and
            Plan.decode(lock['picks']['base'])==root,'wrong cohort')
    require(lock['winner']==max(lock['scores'],key=lock['scores'].get),'changed final choice')
    require(item['ledger']==dict(observe=32,shared=COST,direct=COST*(ROUNDS-1),online=COST*(ROUNDS-1),
                                 choose=3*512,verify=3*FINAL),'mismatched compute')
    data=(folder/(k+'-trace.gz')).read_bytes()
    require(sha256(data).hexdigest()==item['trace'],'bad observation archive')
    trace=json.loads(gzip.decompress(data))
    verify_steps(pool,trace,root,lock)
    for m in ('base',*MODES):
        r=item['results'][m]
        check(r)
        p=Plan.decode(r['plan'])
        require(r['n']==FINAL and r['seed']==seed(k,'verify') and r['plan']==lock['picks'][m] and
                tuple(r['cost'])==allocation(p,pool.team.names,c) and sum(r['cost'])==4 and
                r['digest']==fingerprint(pool,p),'wrong final')
    return pool,item


def main(folder,source,out,web):
    out.mkdir(exist_ok=True,parents=True)
    ledger=Counter()
    estimates={}
    c=setup(kits())
    votes=Counter()
    probes=0
    with ZipFile(out/'online-inputs.zip','w') as inputs,ZipFile(out/'online-scripts.zip','w') as scripts, \
            (out/'online.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['队名','策略','首选','DPS','标准误','相对起点','配对差95%半宽','相对直接搜索','配对差95%半宽',
                    '种子','场数','Q','重击','Q内重击','蒸发率%','脚本'])
        for k in (*PAIRS,*EXTRA):
            pool,item=validate_job(k,folder,source,c)
            raw=item['results']
            ledger.update(item['ledger'])
            probes+=item['lookups']
            pick=item['lock']['winner']
            votes[pick]+=1
            for suffix in ('.json','-lock.json','-trace.gz'):
                path=folder/(k+suffix)
                zip_write(inputs,path.name,path.read_bytes())
            row=dict(chosen=pick,plans={},vsDirect=delta(raw['online'],raw['direct']),
                     key='+'.join(sorted(pool.team.names[1:])))
            estimates[k]=row
            for mode in ('base',*MODES):
                r=raw[mode]
                filename=f'{k}/{mode}.txt'
                zip_write(scripts,filename,compile_plan(pool,Plan.decode(r['plan']),FINAL))
                cost=delta(r,raw['base'])
                diff=delta(r,raw['direct'])
                row['plans'][mode]=dict(display(k,pool,r,c),diff=cost)
                w.writerow([pool.team.title,mode,'是' if mode==pick else '',r['dps'],r['se'],cost['value'],
                            cost['half'],diff['value'],diff['half'],r['seed'],r['n'],r['burst'][0],
                            r['hits'],r['inBurst'],r['vapor'],filename])
            print(k,pick,[v['dps'] for v in raw.values()],row['vsDirect'],flush=True)
    changes=[v['vsDirect']['value']/v['plans']['direct']['dps'] for v in estimates.values()]
    best=[v['plans'][v['chosen']]['diff']['value']/v['plans']['base']['dps'] for v in estimates.values()]
    doc=dict(series=VERSION,rows=estimates,votes=dict(votes),samples=dict(ledger),profiles=probes,
             median=round(100*median(changes),3),wins=sum(x>0 for x in changes),
             gain=round(100*median(best),3),up=sum(x>0 for x in best))
    wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    web.write_text('window.kiraraOnline='+wire+';\n',encoding='utf8',newline='\n')
    print('summary',dict(ledger),dict(votes),doc['median'],doc['wins'],doc['gain'],doc['up'],probes)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('folder','source','out','web'):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    main(a.folder,a.source,a.out,a.web)
