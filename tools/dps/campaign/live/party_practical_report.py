"""Audit the mixed-source practical leaderboard and build compact, on-demand cards.

All recommendations are fixed before verification. Reconstruct the protected
halving decisions and check every simulated payment, script and recorded pair.
"""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_challenge import COHORTS, SERIES as SOURCE, validate
from .party_deep import read, route
from .party_gap_report import check, delta
from .party_gear import setup, budgets
from .party_kits import kits
from .party_practical import (SERIES, RACE, POLISH, ROUNDS, PRE, CHOOSE, VERIFY, SWAPS,
                              FINALISTS, seed, cost, weapons, remove_one, swatches)
from .party_refine import fingerprint
from .party_scale import PAIRS, EXTRA
from .party_scale_report import display
from .party_strings import compile_plan
from .rules import Plan
from .run import encode

EXPECTED={'bench':len(PAIRS+EXTRA),'ladder':8,'outside':4}
KEYS={'first':'首次从零','restart':'从零重启选定','inherited':'继承重启选定',
      'legacy':'旧专场','original':'原程序首轮','hybrid':'交叉126',
      'input':'输入优选','winner':'实用首选','mid':'单次8192','midRestart':'三次8192择优'}


def replay(pool, row, stages, protected, payment=None):
    """Recompile each first-stage offer and replay promotions, including ties."""
    plans={}
    tags=Counter()
    for encoded,tag in row['offers']:
        p=Plan.decode(encoded)
        h=fingerprint(pool,p)
        require(h not in plans and (payment is None or cost(pool,p)==payment),'duplicate script or wrong price')
        plans[h]=p
        tags[tag]+=1
    drivers={h:p.members[0].weapon for h,p in plans.items()}
    require(len(plans)==stages[0][0] and row['tags']==dict(tags) and drivers==row['drivers']
            and list(row['drivers'])==list(plans) and row['weapons']==sorted(set(drivers.values())),
            'changed candidates')
    if payment is not None:
        require(tuple(row['cost'])==payment and set(drivers.values())==set(weapons(pool,payment,0)),
                'incomplete weapon tier')
    require(row['keep']==protected and len(row['race'])==len(stages),'protection or race changed')
    ranked=list(plans)
    for (size,_),phase in zip(stages,row['race']):
        chosen=list(dict.fromkeys([*protected,*ranked]))[:size]
        scores=dict(phase)
        require(len(scores)==len(phase)==size and set(scores)==set(chosen) and
                all(isfinite(s) and s>0 for s in scores.values()),'missing trial')
        ranked=sorted(chosen,key=lambda h:-scores[h])
        require([h for h,v in phase]==ranked,'invalid order')
    return [(plans[h],scores[h]) for h in ranked]


def audit_lock(pool,entries,lock,trace):
    """Recover the exact archive, per-vector picks and one-copy rollback."""
    archive={}
    tags=defaultdict(list)
    def keep(p,tag):
        h=fingerprint(pool,p)
        archive.setdefault(h,p)
        tags[h].append(tag)
        return h
    inputs={r['id']:keep(Plan.decode(r['plan']),r['id']) for r in entries}
    scores=lock['inputs']
    initial=sorted(archive,key=lambda h:-scores[h])
    require(initial==list(scores) and all(v>0 and isfinite(v) for v in scores.values()),
            'input ranking changed')
    cold=[inputs[f'start-{i}'] for i in (1,2,3) if f'start-{i}' in inputs]
    warm=[inputs[f'warm-{i}'] for i in (1,2,3) if f'warm-{i}' in inputs]
    picks=dict(first=cold[0],restart=max(cold,key=scores.get),input=initial[0])
    for a,b in [('legacy','legacy-1'),('original','original'),('hybrid','cross-126')]:
        if b in inputs:
            picks[a]=inputs[b]
    if warm:
        picks['inherited']=max(warm,key=scores.get)
        mid=[inputs[f'start-{i}-mid'] for i in (1,2,3)]
        picks.update(mid=mid[0],midRestart=max(mid,key=scores.get))
    payments=budgets(tuple(pool.chars),4)
    require(len(trace['payment'])==len(payments) and len(trace['polish'])==ROUNDS,'round count')
    short=[]
    tiers=Counter()
    for j,(row,payment) in enumerate(zip(trace['payment'],payments),1):
        protected=[h for h in initial if cost(pool,archive[h])==payment][:1]
        race=replay(pool,row,RACE,protected,payment)
        tiers['paid' if payment[1] else 'free']+=1
        for i,(p,s) in enumerate(race[:2],1):
            short.append((keep(p,f'payment-{j}-{i}'),s))
    best=max(short,key=lambda t:t[1])[0]
    for j,row in enumerate(trace['polish'],1):
        race=replay(pool,row,POLISH,list(dict.fromkeys([best,initial[0]])))
        for i,(p,s) in enumerate(race[:2],1):
            h=keep(p,f'polish-{j}-{i}')
            if i==1:
                best=h
    catalog=lock['catalog']
    require(list(archive)==list(catalog) and all(Plan.decode(v['plan'])==archive[h] and
            tags[h]==v['tags'] and isfinite(v['score']) and v['score']>0 for h,v in catalog.items()),
            'archive changed')
    order=sorted(catalog,key=lambda h:-catalog[h]['score'])
    rerank=lock['rerank']
    require(order[:FINALISTS]==list(rerank) and all(isfinite(v) and v>0 for v in rerank.values()),
            'different finalists')
    winner=max(rerank,key=rerank.get)
    picks['winner']=winner
    require(lock['picked']==picks,'changed reference or winner')
    prices={}
    for h in [winner,*order]:
        prices.setdefault(cost(pool,archive[h]),h)
    require(set(prices)==set(payments) and list(prices.values())==lock['prices'],'bad split')
    rev=lock['withdraw']
    require([(Plan.decode(p),ix) for p,ix,v in rev]==list(remove_one(pool,archive[winner]))
            and all(isfinite(v) and v>0 for p,ix,v in rev),'illegal one-copy test')
    for p,ix,_ in rev:
        q=Plan.decode(p)
        compile_plan(pool,q,1,gold=3)
        require([a-b for a,b in zip(cost(pool,archive[winner]),cost(pool,q))]==
                [int(i==ix) for i in range(8)],'changed more than one copy')
    rollback,ix,v=max(rev,key=lambda x:x[2])
    require((rollback,ix)==(lock['before'],lock['axis']),'changed rollback')
    expected=dict(input=PRE*len(initial),payment=len(payments)*sum(n*t for n,t in RACE),
                  polish=ROUNDS*sum(n*t for n,t in POLISH),choice=CHOOSE*len(catalog),
                  rerank=1024*FINALISTS,withdraw=128*len(rev))
    require(lock['ledger']==expected,'search ledger mismatch')
    return archive,tiers


def audit_check(pool,key,row,p,phase,gold=4):
    n=SWAPS if phase=='swap' else VERIFY
    check(row)
    require(all(v>0 and isfinite(v) for v in row['values']) and row['seed']==seed(key,phase)
            and row['n']==n and Plan.decode(row['plan'])==p and abs(sum(row['share'])-100)<.21
            and tuple(row['cost'])==cost(pool,p) and sum(row['cost'])==gold
            and row['digest']==sha256(compile_plan(pool,p,1,gold).encode()).hexdigest(),
            'invalid comparison')
    require(0<=row['vapor']+row['melt']<=100.02 and row['hits']+.01>=row['inBurst']>=0,
            'invalid charged attack stats')


def audit_team(root,k,pool,entries,sig):
    lock=read(root/(k+'-lock.json'))
    trace=(root/(k+'-trace.gz')).read_bytes()
    doc=json.loads(gzip.decompress((root/(k+'.gz')).read_bytes()))
    require(lock['key']==doc['key']==k and lock['version']==doc['version']==SERIES and
            lock['source']==sig and lock['trace']==sha256(trace).hexdigest() and
            doc['lock']==sha256(encode(lock)).hexdigest(),'study or lock changed')
    archive,tiers=audit_lock(pool,entries,lock,json.loads(gzip.decompress(trace)))
    needed=list(dict.fromkeys([*lock['prices'],*lock['picked'].values(),'before']))
    results=doc['results']
    require(needed==list(results),'verification roster')
    for h,row in results.items():
        before=h=='before'
        p=Plan.decode(lock['before']) if before else archive[h]
        audit_check(pool,k,row,p,'held',3 if before else 4)
    fixed=list(swatches(pool,lock['prices'],lock['catalog']))
    require(len(fixed)==len(doc['fixed']) and {t for t,h,p in fixed}==set(tiers),'incomplete swaps')
    for (t,h,p),row in zip(fixed,doc['fixed']):
        require(t==row['tier'] and h==row['ref'],'swapped wrong build')
        audit_check(pool,k,row,p,'swap')
    expected=dict(**lock['ledger'],verify=VERIFY*len(results),swaps=SWAPS*len(fixed))
    require(doc['ledger']==expected,'verification ledger mismatch')
    return lock,doc,dict(tiers)

def extend_card(pool,k,row,index):
    """Map all party-dependent arrays to the order used by the mobile view."""
    p=Plan.decode(row['plan'])
    price=sum(row['cost'])
    card=display(k,pool,row,pool.catalog,gold=price)
    slots=[pool.team.names.index(m) for m in ('yanfei',*sorted(pool.team.names[1:]))]
    artifacts=[[p.members[i].mains,dict(p.members[i].rolls)] for i in slots]
    cfg=compile_plan(pool,p,row['n'],price)
    codes=[index.setdefault(line,len(index)) for line in cfg.split('\n')]
    card.update(art=artifacts,code=codes,seed=row['seed'])
    return card,cfg


def cards(k,pool,data,lock,doc,tiers,w,scripts):
    c=pool.catalog
    names=pool.team.names
    key='+'.join(sorted(names[1:]))
    cn='·'.join(data[name]['name'] for name in names[1:])
    party=route(data,key)
    results=doc['results']
    picks=lock['picked']
    primary=results[picks['winner']]
    index={}
    plans=[]
    positions={}
    def export(row,cfg,label,file,change):
        p=Plan.decode(row['plan'])
        gear=[f"{data[name]['name']}{b.cons}命 {c['weapons'][b.weapon]['name']}精{b.refine} "
              f"{c['sets'][b.artifact]} {'/'.join(b.mains)} " +
              ' '.join(f'{a}×{n}' for a,n in b.rolls) for b,name in zip(p.members,names)]
        w.writerow([k,cn,label,sum(row['cost']),'/'.join(map(str,row['cost'])),row['dps'],row['se'],
                    change['value'],change['half'],row['n'],row['seed'],row['burst'][0],row['hits'],
                    row['inBurst'],row['doubleE'],row['vapor'],row['melt'],row['rite'],row['share'][0],
                    row['excess'][0],*gear,row['field']['field'],file,row['digest']])
        zip_write(scripts,file,cfg)

    for h,row in results.items():
        positions[h]=len(plans)
        label=[KEYS[a] for a,b in picks.items() if h==b]
        if h=='before':
            label.append('撤一金')
        if h in lock['prices']:
            label.append('分配'+str(lock['prices'].index(h)+1))
        card,cfg=extend_card(pool,k,row,index)
        change=delta(row,primary)
        file=f'{k}/{len(plans)+1}.txt'
        export(row,cfg,' / '.join(label),file,change)
        card.update(diff=change)
        if h!='before':
            card['origin']=lock['catalog'][h]['tags']
        plans.append(card)
    mapped={a:positions[h] for a,h in picks.items()}
    mapped['before']=positions['before']
    axes=[('yanfei',*sorted(names[1:])).index(n) for n in names]
    ix=lock['axis']
    axis=axes[ix//2]*2+ix%2
    require(plans[0]['slot'][axis]-plans[mapped['before']]['slot'][axis]==1,'wrong rollback target')
    swaps={}
    for tier in tiers:
        group=[r for r in doc['fixed'] if r['tier']==tier]
        h=group[0]['ref']
        ref=next(r for r in group if r['digest']==h)
        alternatives=[]
        for r in group:
            gear=Plan.decode(r['plan']).members[0]
            diff=delta(r,ref)
            name=c['weapons'][gear.weapon]['name']
            file=f'{k}/swap-{tier}-{gear.weapon}.txt'
            cfg=compile_plan(pool,Plan.decode(r['plan']),SWAPS)
            export(r,cfg,'同分配换法器 · '+name,file,diff)
            alternatives.append(dict(name=name,refine=gear.refine,dps=r['dps'],diff=diff,
                                     excess=r['excess'][0],base=r['digest']==h))
        require(sum(t['base'] for t in alternatives)==1,'missing original weapon')
        swaps[tier]=dict(index=positions[h],n=SWAPS,rows=sorted(alternatives,key=lambda t:-t['dps']))
    # Line interning keeps full, copyable scripts off the landing page.
    lines=list(index)
    for h,card in zip(results,plans):
        cfg='\n'.join(lines[i] for i in card['code'])
        require(cfg==compile_plan(pool,Plan.decode(results[h]['plan']),VERIFY,3 if h=='before' else 4),
                'script failed to round-trip')
    detail=dict(plans=plans,lines=lines,picked=mapped,swaps=swaps,axis=axis,tiers=tiers,
                ledger=doc['ledger'],seconds=doc['seconds'])
    summary=dict(key=key,id=k,prices=len(lock['prices']),paths=party['paths'],
                 sustain=party['sustain'],rite=party['rite'],dps=primary['dps'],
                 samples=sum(doc['ledger'].values()),gear=[v[:3] for v in plans[0]['gear']],
                 refs={m:results[h]['dps'] for m,h in picks.items()},
                 lift={m:delta(primary,results[h]) for m,h in {**picks,'before':'before'}.items()})
    if 'mid' in picks:
        values={m:results[h] for m,h in picks.items()}
        summary['budget']={m:delta(values[m],values['first']) for m in
                           ('mid','midRestart','restart','inherited','legacy')}
    return summary,detail


def audit(root,out,web):
    data=kits()
    c=setup(data)
    source=read(root/'source.json')
    sig=sha256((root/'source.json').read_bytes()).hexdigest()
    batch=source['cohort']
    teams=source['teams']
    require(source['version']==SOURCE and batch in COHORTS and len(teams)==EXPECTED[batch] and
            (batch!='bench' or tuple(teams)==PAIRS+EXTRA),'wrong job')
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    prefix='practical-'+batch
    ledger=Counter()
    summaries=[]
    rows={}
    with (out/(prefix+'.csv')).open('w',encoding='utf-8-sig',newline='') as f, \
            ZipFile(out/(prefix+'-inputs.zip'),'w') as inputs,ZipFile(out/(prefix+'-scripts.zip'),'w') as scripts:
        def save(name):
            zip_write(inputs,name,(root/name).read_bytes())
        save('source.json')
        w=csv.writer(f)
        w.writerow(['编号','队友','方案','金数','分配','DPS','标准误','相对首选或同档原武器','配对差95%半宽',
                    '场数','种子','烟绯Q','重击','Q内重击','双E命中','重击蒸发%','重击融化%','合仪覆盖%',
                    '烟绯占比%','烟绯暴击溢出%','烟绯','队友1','队友2','队友3','烟绯手法','脚本','单场SHA256'])
        for k,entries in teams.items():
            pool,_=validate(k,entries,c,batch)
            lock,doc,tiers=audit_team(root,k,pool,entries,sig)
            for tail in ('-lock.json','-trace.gz','.gz'):
                save(k+tail)
            summary,detail=cards(k,pool,data,lock,doc,tiers,w,scripts)
            ledger.update(doc['ledger'])
            summaries.append(summary)
            rows[summary['key']]=detail
            print(k,summary['prices'],summary['refs'],summary['lift']['before'],flush=True)
    require(len(summaries)==len(rows),'duplicate parties')
    doc=dict(series=SERIES,batch=batch,source=sig,ledger=dict(ledger),teams=summaries)
    compact=encode(doc).decode()
    (web/('kirara-'+prefix+'.js')).write_text(
        'window.kiraraPracticalData=window.kiraraPracticalData||{};\n'
        +f'window.kiraraPracticalData.{batch}='+compact+';\n',encoding='utf8',newline='\n')
    (web/('kirara-'+prefix+'-data.js')).write_bytes(encode([dict(series=SERIES,batch=batch,source=sig,rows=rows)]))
    print('summary',batch,len(rows),sum(x['prices'] for x in summaries),dict(ledger),sum(ledger.values()))
    return doc


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('root','out','web'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    audit(a.root,a.out,a.web)
