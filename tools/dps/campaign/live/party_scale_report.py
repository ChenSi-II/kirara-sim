"""Audit matched 4-gold experiments and export independent measurement sets."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import median
from zipfile import ZipFile

from ..model import require
from .engine import stable_seed
from .export import zip_write
from .party_deep import read
from .party_gap_report import check, delta, pack
from .party_gear import budgets, setup
from .party_kits import kits
from .party_refine import fingerprint
from .party_scale import (VERSION, STAGES, FINAL, PAIRS, EXTRA, WIDTH, QUOTAS, SAMPLES,
                          opening, team_pool)
from .party_strings import compile_plan
from .rules import Plan, allocation

ARMS=('cold','early')
MARKS=tuple(str(j) for j in STAGES)


def display(key,pool,row,c,*,gold=4):
    """Front-end cards use alphabetical team ids. The tested script never moves."""
    names=pool.team.names
    canonical=('yanfei',*sorted(names[1:]))
    slots=[names.index(n) for n in canonical]
    p=Plan.decode(row['plan'])
    panel=pack(p,row,c)
    for k in ('gear','share','burst','excess'):
        panel[k]=[panel[k][i] for i in slots]
    panel['slot']=[n for i in slots for n in row['cost'][2*i:2*i+2]]
    panel['order']=[slots.index(i) for i in panel['order']]
    panel['inside']=row['inBurst']
    require([canonical[i] for i in panel['order']]==[names[i] for i in row['field']['order']],'display order')
    require(sum(panel['slot'])==gold and all(panel['gear'][i][0]==p.members[slots[i]].cons
                                         for i in range(4)),'wrong display')
    return panel


def validate_result(key,root,pool,source,version=VERSION,*,project=None):
    early=bool(source)
    item=read(root/(key+'.json'))
    require((item['key'],item['version'],item['history'])==(key,version,early),'arm mismatch')
    initial=read(root/(key+'-initial.json'))
    require(len(initial)==len(set(initial))==WIDTH,'bad initial set')
    if early:
        require(initial[-1]==source['digest'],'wrong initial incumbent')
    rng=Random(stable_seed(version,key,'draw',1))
    founding=opening(pool,budgets(tuple(pool.chars),4),rng,source,project)
    require([h for h,_ in founding]==initial,'initial population changed')
    digest=sha256(b''.join(bytes.fromhex(x) for x in initial)).hexdigest()
    require(len(item['path'])==STAGES[-1] and item['path'][0]['digest']==digest,'initial audit')
    for j,entry in enumerate(item['path'],1):
        require(entry['gen']==j and entry['tried']==j*WIDTH and sum(entry['channels'].values())==WIDTH,
                'incomplete generations')
    results=item['results']
    locks=read(root/(key+'-lock.json'))
    require(locks==item['locks'] and tuple(r['gen'] for r in locks)==STAGES,'lock file changed')
    cost=lambda raw:allocation(Plan.decode(raw),pool.team.names,pool.catalog)
    for mark,lock in zip(MARKS,locks):
        ranking=lock['ranking']
        require(len(ranking)==6 and ranking==sorted(ranking,key=lambda r:-r[1]) and
                lock['visited']==int(mark)*WIDTH and lock['picks'][0]==ranking[0][0],'merit order')
        alt=next(p for p,_ in ranking if cost(p)!=cost(ranking[0][0]))
        require(alt==lock['picks'][1] and results[mark]['plan']==lock['picks'][0],'wrong nomination')
    require(results['second']['plan']==locks[-1]['picks'][1],'alternate')
    if early:
        require(results['reference']['plan']==source['plan'],'early control')
    expected=dict(evolve=STAGES[-1]*sum(x*y for x,y in zip(SAMPLES,QUOTAS)),
                  choose=len(STAGES)*(16*64+6*224),verify=FINAL*(4+int(early)))
    require(item['samples']==expected and len(results)==4+int(early),'sample ledger')
    for r in results.values():
        check(r)
        require(tuple(r['cost'])==cost(r['plan']) and sum(r['cost'])==4 and r['n']==FINAL and
                r['seed']==stable_seed(version,key,'verify',0,0) and
                fingerprint(pool,Plan.decode(r['plan']))==r['digest'],'verification parameters')
        require(abs(sum(r['share'])-100)<.21,'incomplete attribution')
    return initial,item


def web_panel(item,pool,c):
    z=item['results']
    rows={mark:display(item['key'],pool,a,c) for mark,a in z.items()}
    return dict(plans=rows,changes={m:delta(z[m],z['3']) for m in ('16','64')},
                finalVsMid=delta(z['64'],z['16']),other=delta(z['second'],z['64']),
                seconds=item['seconds'])


def handle(root,out,c,version=VERSION):
    source=read(root/'early6a.json')
    require(set(source)==set(PAIRS),'incomplete early cohort')
    ledger=Counter()
    panels={}
    errors=Counter()
    with (out/'depth.csv').open('w',encoding='utf-8-sig',newline='') as stream, \
         ZipFile(out/'depth-scripts.zip','w') as scripts, ZipFile(out/'depth-inputs.zip','w') as inputs:
        w=csv.writer(stream)
        w.writerow(['编号','烟绯队友','起点','阶段','DPS','标准误','相对第一档差','配对差95%半宽','种子','场数',
                    '分配','烟绯Q','重击','Q内重击','蒸发率%','融化率%','烟绯伤害%','脚本','单场脚本SHA256'])
        save=lambda path:zip_write(inputs,path.relative_to(root).as_posix(),path.read_bytes())
        save(root/'early6a.json')
        for mode in ARMS:
            folder=root/('scale6'+mode)
            spec=read(folder/'spec.json')
            require(spec==dict(version=version,keys=list(PAIRS if mode=='early' else PAIRS+EXTRA),
                               stages=list(STAGES),width=WIDTH,history=mode=='early'),'wrong trial')
            save(folder/'spec.json')
        for key in PAIRS+EXTRA:
            pool=team_pool(key,c)
            title='·'.join(c['characters'][k]['name'] for k in pool.team.names[1:])
            panel=dict(key='+'.join(sorted(pool.team.names[1:])))
            panels[key]=panel
            tmp={}
            for mode in ARMS if key in PAIRS else ('cold',):
                folder=root/('scale6'+mode)
                s=source[key] if mode=='early' else None
                initial,item=validate_result(key,folder,pool,s,version)
                for suffix in ('.json','-lock.json','-initial.json'):
                    save(folder/(key+suffix))
                ledger.update(item['samples'])
                errors.update(item['errors'])
                panel[mode]=web_panel(item,pool,c)
                tmp[mode]=(initial,item['results'])
                for m,r in item['results'].items():
                    config=compile_plan(pool,Plan.decode(r['plan']),FINAL)
                    name=f'{key}/{mode}-{m}.txt'
                    zip_write(scripts,name,config)
                    d=delta(r,item['results']['3'])
                    w.writerow([key,title,mode,m,r['dps'],r['se'],d['value'],d['half'],r['seed'],r['n'],
                                '/'.join(map(str,r['cost'])),r['burst'][0],r['hits'],r['inBurst'],r['vapor'],
                                r['melt'],r['share'][0],name,r['digest']])
            if 'early' in tmp:
                a,x=tmp['cold']
                b,y=tmp['early']
                require(a[:-1]==b[:-1] and a[-1]!=b[-1],'not a single replacement')
                panel['paired']={m:delta(y[m],x[m]) for m in MARKS}
            print(key,{m:[t[1][j]['dps'] for j in MARKS] for m,t in tmp.items()},flush=True)
    contrasts=[[panels[k]['paired'][j]['value'] for k in PAIRS] for j in MARKS]
    relative=[[100*panels[k]['paired'][j]['value']/panels[k]['cold']['plans'][j]['dps']
               for k in PAIRS] for j in MARKS]
    return dict(version=version,panels=panels,ledger=dict(ledger),errors=dict(errors),
                middle=[median(v) for v in contrasts],pct=[round(median(x),2) for x in relative],
                higher=[sum(t>0 for t in v) for v in contrasts])


def main(root,out,web):
    out.mkdir(parents=True,exist_ok=True)
    doc=handle(root,out,setup(kits()))
    wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    web.write_text('window.kiraraScale='+wire+';\n',encoding='utf8',newline='\n')
    print('total',doc['ledger'],doc['errors'],doc['middle'],doc['pct'],doc['higher'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('web',type=Path)
    a=parser.parse_args()
    main(a.root,a.out,a.web)
