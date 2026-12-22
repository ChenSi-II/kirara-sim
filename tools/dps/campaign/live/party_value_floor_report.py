"""Rebuild opening pairs and costs, and validate all locked low-cost results."""
import argparse
from collections import Counter
import csv
from pathlib import Path
from zipfile import ZipFile

from ..model import require
from . import party_value_floor as fl
from . import party_value_floor_run as flow
from .export import zip_write
from .party_deep import read
from .party_gap_report import delta
from .party_gear import setup,budgets
from .party_kits import kits
from .party_value import GOLD,digest,take
from .party_value_policy import checksum
from .party_value_receipts_report import payment
from .party_value_report import panel,quality
from .party_value_search import wide_pool,choose,KEEP,STAGES
from .rules import Plan
from .run import encode


def audit_step(root,c,stage,k):
    folder=root/('upper' if stage==3 else 'stage'+str(stage))
    r=take(folder/(k+'.gz'))
    first,last=(0,2) if stage==3 else (stage,stage)
    tiers=GOLD if stage==3 else fl.tiers(k,c)
    require(r['key']==k and r['series']==fl.SERIES and r['stage']==stage and
            list(map(int,r['levels']))==list(tiers) and r['spent']==fl.cost(first,last)*len(tiers),
            'unmatched checkpoint')
    pool=wide_pool(k,c)
    for g in tiers:
        doc=take(folder/(k+'-'+str(g)+'.gz'))
        gen=STAGES[last]
        seen=set(doc['hashes'])
        require(doc['g']==g and doc['gen']==gen and len(doc['trace'])==gen and
                len(seen)==len(doc['hashes'])==gen*fl.SCHEDULE[0][0] and
                r['traces'][str(g)]==checksum(doc) and r['levels'][str(g)]==doc['choice'],
                'missing script or changed tournament')
        if first:
            src=take(root/('stage'+str(first-1))/(k+'-'+str(g)+'.gz'))
            require(doc['hashes'][:len(src['hashes'])]==src['hashes'] and
                    doc['trace'][:len(src['trace'])]==src['trace'],'mismatched prior generation')
        require(doc['trace'][0]['priceCount']==len(budgets(tuple(pool.chars),g)) and all(
            t['gen']==i+1 and sum(t['sources'].values())==fl.SCHEDULE[0][0]
            for i,t in enumerate(doc['trace'])),'unreported price or generation')
        saved={Plan.decode(p) for p,x,s in doc['parents']}
        item=doc['choice']
        a=[(Plan.decode(p),v) for p,v in item['screen']]
        b=[(Plan.decode(p),v) for p,v in item['rank']]
        elected=choose(pool,b,3 if last==2 else 1)
        require(len(saved)==KEEP and all(digest(pool,p,g) in seen for p in saved)
            and len(a)==fl.LOCK[last][0][0] and len(b)==fl.LOCK[last][1][0] and
            len(dict(a))==len(a) and len(dict(b))==len(b) and set(dict(b))<=set(dict(a))<=saved
            and all(scores==sorted(scores,key=lambda pair:-pair[1]) and scores[-1][1]>0 for scores in (a,b))
            and item['score']==b[0][1] and [Plan.decode(p) for p in item['locked']]==[p for p,_ in elected],
            'invalid selection')
    return r


def replay(root,spec,jobs,data,c,library):
    prior={}
    method=Counter()
    for k in spec['prices']:
        r=take(root/'screen'/(k+'.gz'))
        fl.screen(data,c,k,library,prior=r)
        prior[k]=flow.score(r)
        for g,l in r['levels'].items():
            method[(int(g),l['rank'][0]%2)]+=1
    stages=[]
    for j in range(3):
        gate=flow.new_gate(spec,prior,j)
        require(gate==read(root/f'gate{j}.json'),'different advancing roster')
        sets={k:audit_step(root,c,j,k) for k in gate['members']}
        prior={k:flow.score(r) for k,r in sets.items()}
        stages.append(sets)
    targets=[k for k in sets if k not in spec['controls']]
    high={k:audit_step(root,c,3,k) for k in targets}
    return stages,high,gate['members'],[[method[g,i] for i in range(2)] for g in fl.LOW]


def card(c,k,paid,plans,lock,t,bucket,writer,scripts):
    pool=wide_pool(k,c)
    fl.buy(pool,k,plans,prior=lock)
    work,levels,edges=fl.chosen(pool,plans,lock)
    require(t['source']==checksum(lock) and t['series']==fl.SERIES and t['levels']==levels
          and t['edges']==edges and t['key']==k and set(work)==set(t['rows'])
          and t['samples']==len(work)*fl.TEST,'test prescription changed')
    lines={}
    ids={}
    cards=[]
    seed=fl.draw(k,'test')
    for h,(p,g,base) in work.items():
        row=t['rows'][h]
        quality(row,k,pool,g,p,fl.TEST,seed,base)
        v,cfg=panel(pool,k,row,lines,base)
        ids[h]=len(cards)
        cards.append(v)
        zip_write(scripts,f'{k}/{ids[h]}.txt',cfg)
    measured=t['rows']
    fees={}
    direct={}
    for z in lock['edges']:
        name=payment(pool,Plan.decode(z['receipt']),z['axis'])
        fees[z['g']]=(name,len(z['values']))
    scores=[]
    cards_by_price={}
    team='·'.join(c['characters'][m]['name'] for m in k.split('+'))
    for g in sorted(plans):
        key=str(g)
        origin=levels.get(str(g-1))
        base=measured[origin[0]] if origin else None
        cards_by_price[key]=[ids[h] for h in levels[key]]
        row=measured[levels[key][0]]
        changes=delta(row,base) if base else None
        scores.append(dict(g=g,dps=row['dps'],step=changes))
        def record(h,method,item,inc):
            r=measured[h]
            writer.writerow([team,k,paid,g,method,item,r['dps'],inc['value'] if inc else '',
              inc['half'] if inc else '',r['n'],seed,r['burst'][0],r['hits'],r['inBurst'],r['vapor'],
              r['melt'],r['share'][0],r['excess'][0],'/'.join(map(str,r['cost'])),f'{k}/{ids[h]}.txt'])
        for j,h in enumerate(levels[key]):
            record(h,'首选' if not j else '备选'+str(j),'',changes if not j else delta(measured[h],row))
        if key in edges:
            h=edges[key]
            label,n=fees[g]
            diff=delta(measured[h],base)
            record(h,'直接加金',label,diff)
            direct[key]=dict(index=ids[h],dps=measured[h]['dps'],change=diff,
                     vs=delta(row,measured[h]),buy=label,offers=n)
    return dict(key=k,bucket=bucket,origin=paid,levels=scores,edges=direct),dict(
            key=k,levels=cards_by_price,plans=cards,lines=list(lines))


def report(src,search,root,out,web):
    data=kits()
    c=setup(data)
    spec,jobs,refs,library=flow.design(src,search,data,c)
    require(checksum(spec)==checksum(read(root/'design.json')) and
            checksum(refs)==checksum(read(root/'anchors.json')),'changed source')
    stages,high,group,arms=replay(root,spec,jobs,data,c,library)
    plans={k:flow.price_ladder(c,k,stages[-1],refs,high) for k in group}
    lock={k:take(root/'buy'/(k+'.gz')) for k in group}
    tests={k:take(root/'tests'/(k+'.gz')) for k in group}
    require(checksum(plans)==checksum(read(root/'prices.json')) and
            {k:checksum(r) for k,r in lock.items()}==read(root/'choices.json'),'assignment changed')
    counts=flow.ledger(spec,stages,high,lock,tests)
    require(counts==read(root/'ledger.json'),'incomplete budget')
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    rows=[]
    parts=[]
    with ZipFile(out/'floor-inputs.zip','w') as entry,ZipFile(out/'floor-scripts.zip','w') as scripts, \
         (out/'floor.csv').open('w',encoding='utf-8-sig',newline='') as f:
        for srcfile in sorted(root.rglob('*')):
            if srcfile.is_file() and srcfile.suffix in ('.json','.gz'):
                zip_write(entry,srcfile.relative_to(root).as_posix(),srcfile.read_bytes())
        writer=csv.writer(f)
        writer.writerow(['队友','组队键','入围金档（0为补档）','金数','方案','购买','DPS','增量（备选比同档首选）',
                         '半宽','复测场数','种子','烟绯Q','重击','Q内重击','重击蒸发%','重击融化%','烟绯占比%',
                         '烟绯溢暴百分点','分配','脚本'])
        for i,(k,g) in enumerate(group.items()):
            public,part=card(c,k,g,plans[k],lock[k],tests[k],i,writer,scripts)
            rows.append(public)
            parts.append(part)
    summary=dict(series=fl.SERIES,test=fl.TEST,source=checksum([rows,parts]),counts=counts,screen=spec['counts'],
                 wins=arms,stages=[len(s) for s in stages],rows=rows)
    for i,part in enumerate(parts):
        (web/f'kirara-floor-{i}-data.js').write_bytes(encode([dict(series=fl.SERIES,
                 source=summary['source'],**part)]))
    (web/'kirara-floor-data.js').write_bytes(encode([summary]))
    (out/'floor-metrics.json').write_bytes(encode(summary))
    print('done',len(rows),len(high),counts['total'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','root','out','web'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    report(a.src,a.search,a.root,a.out,a.web)
