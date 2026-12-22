"""Audit the frozen team referrals and every independently measured script."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import fmean,median
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_deep import read,route
from .party_gap_report import check,delta
from .party_gear import setup,pool_for,budgets
from .party_kits import kits
from .party_scale_report import display
from .party_value import GOLD,unpack,take,digest,spend
from .party_value_buy import config,identity
from .party_value_policy import (SERIES,SEATS,QUOTA,ENSEMBLE,checksum,census,features,
                                 decisions,gate,seed)
from .party_value_run import key_paths,locks,tier_equipment
from .party_value_search import (STAGES,RACE,LOCK,VERIFY,per_team,start,protect,
                                 restore,choose,wide_pool)
from .rules import Plan
from .run import encode


def verify_design(src,root,data,c):
    jobs,design=census(src,data,c)
    spec=read(root/'design.json')
    require(checksum(spec)==checksum(dict(**design,gold=GOLD,rounds=STAGES,screen=RACE,
            locks=LOCK,tests=VERIFY,seats=SEATS)),'changed experiment design')
    record=take(root/'models.gz')
    target=locks(root,0,design['train'])
    rows,width=features(data,jobs)
    require(record['stamp']==checksum([design,target,width]) and len(record['models'])==3,
            'changed training data')
    for v in record['models']:
        require(len(v['nets'])==ENSEMBLE and all(len(h)==len(y)==12 and all(len(a)==width
                for a in h) for h,y in v['nets']),'incorrect model shape')
    ref=decisions(rows,record['models'],design)
    require(dict(series=SERIES,model=checksum(record),**ref)==read(root/'referrals.json'),
            'incorrect referrals')
    initial=[*design['train'],*ref['extra']]
    require(read(root/'gate0.json')==initial,'changed initial group')
    first=dict(design['train'])
    for key in ref['extra']:
        first[key]='随机留出' if key in design['audit'] else '额外提名'
    return jobs,design,ref,first


def replay_opening(pool,job,state):
    warm=unpack(job,pool_for(job['key'],pool.catalog))
    for g in GOLD:
        rng=Random(seed(job['key'],'draw',1,g))
        opts=list(budgets(tuple(pool.chars),g))
        rng.shuffle(opts)
        initial={}
        for p,_ in start(pool,opts,warm,rng):
            initial.setdefault(digest(pool,p,g),p)
            if len(initial)==RACE[g][0][0]:
                break
        initial_hashes=list(initial)
        require(initial_hashes==state['groups'][str(g)]['seen'][:len(initial_hashes)]
                and {spend(pool,p) for p in initial.values()}==set(opts),'failed to reproduce opening')
        for i in range(4):
            ws=set(pool.free[i]+(pool.paid[i] if g>pool.low else []))
            require(ws=={p.members[i].weapon for p in initial.values()},'missing compatible weapon')


def quality(row,key,pool,g,plan,n,s,original=None):
    check(row)
    require((row['n'],row['seed'],row['digest'])==(n,s,identity(pool,plan,g,original)) and
            Plan.decode(row['plan'])==plan and tuple(row['cost'])==spend(pool,plan)
            and sum(row['cost'])==g and abs(sum(row['share'])-100)<=.22,
            'wrong plan, unit order or held trials '+key)
    require(0<=row['rite']<=100.01 and 0<=row['inBurst']<=row['hits']+.01 and
            0<=row['vapor']+row['melt']<=100.02,'out of range diagnostics')


class BurstCount:
    """The only part of preliminary telemetry used for stratification."""
    def __init__(self,hits,n):
        self.samples=[dict(n=n,members=[dict(bursts=hits)])]


def audit_stage(root,i,job,c,*,prepared=None):
    key=job['key']
    pool=wide_pool(key,c) if prepared is None else prepared
    require(pool.team.names[1:]==tuple(key.split('+')),'wrong audit pool')
    ps,pl,pv,_=key_paths(root,i,key)
    x=take(ps)
    lock=read(pl)
    test=take(pv)
    for doc in (x,lock,test):
        require(doc['series']==SERIES and doc['key']==key,'incorrect team')
    require(x['gen']==STAGES[i] and lock['digest']==checksum(x) and
            lock['stage']==test['stage']==i and test['ref']==checksum(lock) and
            len(lock['levels'])==len(test['results'])==3,'damaged locks')
    if not i:
        replay_opening(pool,job,x)
    else:
        prevp,prevl,_,_=key_paths(root,i-1,key)
        require(x['prior']==read(prevl)['digest'],'not a continuation')
        before=take(prevp)
        for g in GOLD:
            for k in ('trace','seen'):
                saved=before['groups'][str(g)][k]
                require(saved==x['groups'][str(g)][k][:len(saved)],'changed trajectory')
    restored=restore(pool,job,x)
    (n,_),(t,_)=LOCK[i]
    amount,repeats=VERIFY[i]
    for j,g in enumerate(GOLD):
        group=x['groups'][str(g)]
        seen,pop=restored[g]
        width=RACE[g][0][0]
        for index,stat in enumerate(group['trace']):
            hashes=group['seen'][index*width:(index+1)*width]
            h=sha256(b''.join(bytes.fromhex(a) for a in hashes)).hexdigest()
            require(stat['digest']==h and stat['gen']==index+1 and
                    sum(stat['sources'].values())==width,'invalid generation')
        book=lock['levels'][j]
        require(book['g']==g,'wrong tier')
        a=[(Plan.decode(z),y) for z,y in book['pre']]
        b=[(Plan.decode(z),y) for z,y in book['ranks']]
        for ranked in (a,b):
            require(ranked==sorted(ranked,key=lambda y:-y[1]) and min(t[1] for t in ranked)>0,
                    'misranked nomination')
        context=[(p,BurstCount(h,LOCK[i][0][1])) for (p,_),h in zip(a,book['bursts'])]
        require(len(a)==n==len(context) and len(b)==t and
                set(p for p,_ in a)==set(protect(pool,pop,n,[p for p,_ in pop[:3]])) and
                set(p for p,_ in b)==set(protect(pool,context,t)),'wrong qualifying plans')
        expected=[p for p,_ in choose(pool,b,amount)]
        require([Plan.decode(p) for p in book['locked']]==expected and
                len(test['results'][j])==amount,'incorrect final choice')
        for p,row in zip(expected,test['results'][j]):
            require(row['digest'] in seen,'untried choice')
            quality(row,key,pool,g,p,repeats,seed(key,'unseen',i))
    return pool,x,lock,test


def panel(pool,key,row,index,original=None):
    g=sum(row['cost'])
    p=Plan.decode(row['plan'])
    cfg=config(pool,p,row['n'],g,original)
    v=display(key,pool,row,pool.catalog,gold=g)
    v['art']=[[m.mains,dict(m.rolls)] for m in p.members]
    v['code']=[index.setdefault(s,len(index)) for s in cfg.split('\n')]
    lines=list(index)
    require('\n'.join(lines[i] for i in v['code'])==cfg,'failed to preserve script')
    return v,cfg


def compare_methods(ref,design,items):
    measured={x['key']:x for x in items if x['stage']==0}
    result={}
    for part in ('audit','full'):
        summary={}
        for method,picks in ref[part].items():
            if method.endswith('4'):
                score=lambda t:t['steps'][0]['value']
            elif method.endswith('5'):
                score=lambda t:t['steps'][1]['value']
            else:
                score=lambda t:t['dps'][1]
            value={k:score(measured[k]) for k in picks}
            require(len(value)==QUOTA,'unmatched referral budget')
            top=max(value,key=value.get)
            s=dict(best=value[top],team=top,avg=round(fmean(value.values())),middle=round(median(value.values())))
            if part=='audit':
                actual=sorted(design['audit'],key=lambda k:(-score(measured[k]),k))[:QUOTA]
                s.update(hits=len(set(picks)&set(actual)),cut=score(measured[actual[-1]]))
            summary[method]=s
        result[part]=summary
    return result


def export_tables(root,out,groups,data,c,jobs,design,ref,*,stem='search',csv_name='teams.csv',
                  manifest=('design.json','referrals.json','models.gz')):
    """Reconstruct each gate from locked plans for either cold cohort."""
    totals=[]
    items=[]
    files={}
    choices=Counter()
    with ZipFile(out/(stem+'-inputs.zip'),'w') as inputs,ZipFile(out/(stem+'-scripts.zip'),'w') as scripts, \
            (out/csv_name).open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['队友','组队键','代数','本轮入围','随机留出','全池提名','金数','方案','角色与武器费用',
                    'DPS','标准误','烟绯占比%','烟绯Q','重击','Q内重击','Q内双E','重击蒸发%','重击融化%',
                    '合仪覆盖%','暴击溢出','命座与武器','种子','复测场数','脚本','脚本摘要'])
        for name in (*manifest,*[f'gate{i}.json' for i in range(len(groups))]):
            zip_write(inputs,name,(root/name).read_bytes())
        for i,group in enumerate(groups):
            totals.append(per_team(i)*len(group))
            for j,(k,reason) in enumerate(group.items()):
                pool,state,lock,test=audit_stage(root,i,jobs[k],c)
                px=route(data,k)
                archive=str(STAGES[i])+'/'+k
                zip_write(inputs,archive+'-lock.json',encode(lock))
                zip_write(inputs,archive+'-verify.gz',key_paths(root,i,k)[2].read_bytes())
                traces=[x['trace'] for x in state['groups'].values()]
                zip_write(inputs,archive+'-trace.json',encode(traces))
                bucket=str(i)+'-'+str(j//24)
                options=[]
                heads=[]
                index={}
                cn='·'.join(data[t]['name'] for t in k.split('+'))
                nominated=[m for m,v in ref['full'].items() if k in v]
                for g,rows in zip(GOLD,test['results']):
                    heads.append(rows[0])
                    panels=[]
                    for a,row in enumerate(rows):
                        v,cfg=panel(pool,k,row,index)
                        v['diff']=delta(row,rows[0])
                        panels.append(v)
                        file=archive+f'/{g}-{a}.txt'
                        zip_write(scripts,file,cfg)
                        gear=' / '.join(f"{data[t]['name']}{b[0]}命 {b[1]}精{b[2]}" for t,b in
                                        zip(pool.team.names,v['gear']))
                        w.writerow([cn,k,STAGES[i],reason,int(k in design['audit']),' '.join(nominated),g,
                                    '首选' if not a else '备选'+str(a),'/'.join(map(str,v['slot'])),
                                    v['dps'],v['se'],v['share'][0],v['burst'][0],v['hits'],v['inside'],v['doubleE'],
                                    v['vapor'],v['melt'],v['rite'],v['excess'][0],gear,row['seed'],row['n'],
                                    file,row['digest']])
                    options.append(panels)
                card=dict(levels=options,lines=list(index))
                files.setdefault(bucket,{})[k]=card
                if i==2:
                    choices.update(x['champion'] for group in traces for x in group)
                tiers=tier_equipment(heads,c)
                require(all(t['slot']==list(a[0]['slot']) and
                            t['gear']==[v[:3] for v in a[0]['gear']] and t['burst']==list(a[0]['burst']) and
                            t['share']==list(a[0]['share']) for t,a in zip(tiers,options)),'tier order changed')
                items.append(dict(key=k,stage=i,bucket=bucket,why=reason,sustain=px['sustain'],byTier=tiers,
                    paths=px['paths'],rite=px['rite'],audit=k in design['audit'],ref=nominated,
                    dps=[x['dps'] for x in heads],steps=[delta(heads[a],heads[a-1]) for a in (1,2)],
                    gear=[v[:3] for v in options[1][0]['gear']],slot=options[1][0]['slot']))
                if j%30==0:
                    print('checked',i,j+1,len(group),flush=True)
            print('stage',i,len(group),totals[-1],flush=True)
    return totals,items,files,dict(choices)


def dump_report(src,root,out,web,through=2):
    data=kits()
    c=setup(data)
    jobs,design,ref,initial=verify_design(src,root,data,c)
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    groups=[initial]
    for i in range(1,through+1):
        picked=gate(locks(root,i-1,groups[-1]),i)
        require(picked==read(root/f'gate{i}.json'),'unjustified promotion')
        groups.append(picked)
    totals,items,files,choices=export_tables(root,out,groups,data,c,jobs,design,ref)
    digest=checksum(items)
    for tag,rows in files.items():
        (web/f'kirara-value-{tag}-data.js').write_bytes(encode([dict(series=SERIES,source=digest,rows=rows)]))
    stats=compare_methods(ref,design,items)
    doc=dict(series=SERIES,source=digest,sizes=list(map(len,groups)),samples=totals,
             held=len(design['audit']),quota=QUOTA,evaluation=stats,rows=items,channels=dict(choices))
    (web/'kirara-value-data.js').write_bytes(encode([doc]))
    print('methods',stats['audit'],flush=True)
    print('done',len(items),sum(totals),len(files),flush=True)
    return doc


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key in ('survey','root','out','web'):
        ap.add_argument(key,type=Path)
    ap.add_argument('--through',type=int,choices=(0,1,2),default=2)
    a=ap.parse_args()
    dump_report(a.survey,a.root,a.out,a.web,a.through)
