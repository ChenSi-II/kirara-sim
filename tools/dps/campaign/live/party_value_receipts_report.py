"""Cost, identity, trial and selection audit for the incremental purchase arms."""
import argparse
import csv
from pathlib import Path
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_deep import read
from .party_gap_report import delta
from .party_gear import setup
from .party_kits import kits
from .party_value import GOLD,take
from .party_value_buy import inspect,invoice,purchases,identity
from .party_value_edge import (SERIES,ROUNDS,FIRST,ROUND,TEST,planned,winners,shortlist,candidates)
from .party_value_policy import seed,checksum
from .party_value_receipts import design,brief
from .party_value_report import panel,quality
from .party_value_search import wide_pool
from .rules import Plan
from .run import encode


def decisions(pool,source,z,g):
    key=source['key']
    require((z['series'],z['source'],z['key'],z['g'])==(SERIES,checksum(source),key,g),
            'wrong nomination')
    lo,hi=source['levels'][g-4:g-2]
    base=Plan.decode(lo['locked'][0])
    require(z['base']==lo['locked'][0] and z['independent']==hi['locked'][0],'changed lower price')
    options=list(purchases(pool,base))
    rows=z['rows']
    require(len(options)==len(rows) and z['counts']==planned(len(rows)) and
            z['extra']==shortlist(rows) and (z['fixed'],z['flex'])==winners(rows),'incomplete ledger')
    for i,(p,row) in enumerate(zip(options,rows)):
        q=Plan.decode(row['proposal'])
        require(inspect(pool,base,p)==row['axis'] and p==Plan.decode(row['receipt']) and
                invoice(pool,p)==invoice(pool,q) and row['switch']==(row['flexScore']>row['fixedScore']),
                'paid identity or preference changed')
        trace=row['trace']
        require(len(trace)==(ROUNDS+1 if i in z['extra'] else 1),'incorrect refinement')
        for j,t in enumerate(trace):
            rule=ROUND if j else FIRST
            require(t['gen']==j and t['tried']==sum(t['channels'].values())==rule[0][0]
                    and len(t['rank'])==len(rule) and len(t['digest'])==64,
                    'missing payment tests')
        require(trace[-1]['rank'][-1][0]==identity(pool,q,g),'proposal was not selected')
    return candidates(pool,z)


def audit_team(folder,pool,source):
    k=source['key']
    cache={}
    scripts={}
    edges=[]
    summary=read(folder/'summary.json')
    for g in GOLD[1:]:
        z=take(folder/('edge'+str(g)+'.gz'))
        variants,ref=decisions(pool,source,z,g)
        for h,(p,tier,old) in variants.items():
            if h in cache:
                continue
            row=take(folder/'samples'/(h+'.gz'))
            quality(row,k,pool,tier,p,TEST,seed(SERIES,k,'held'),old)
            scripts[h]=old
            cache[h]=row
        edges.append((z,dict(refs=ref,rows=cache)))
    require(summary==dict(key=k,series=SERIES,
            selection=sum(sum(v['counts'].values()) for v,_ in edges),
            verified=TEST*len(cache),edges=brief(edges),
            receipts=[checksum(z) for z,_ in edges],
            sampleDigest=checksum({h:checksum(cache[h]) for h in sorted(cache)})),
            'inconsistent reference or sample total')
    require(edges[0][1]['refs']['independent']==edges[1][1]['refs']['base'],
            'disconnected four-gold reference')
    return edges,cache,scripts,summary


def payment(pool,p,axis):
    names=pool.team.names
    c=pool.catalog
    i=axis//2
    m=p.members[i]
    who=c['characters'][names[i]]['name']
    w=c['weapons'][m.weapon]['name']
    if axis%2:
        return who+' · '+w+'精'+str(m.refine)
    return who+' '+str(m.cons)+'命'


def cards(folder,pool,source,w,scripts,inputs):
    k=source['key']
    edges,cache,bases,summary=audit_team(folder,pool,source)
    index={}
    plans=[]
    meta=[]
    ids={h:i for i,h in enumerate(cache)}
    party='·'.join(pool.catalog['characters'][name]['name'] for name in pool.team.names[1:])
    if inputs:
        for tail in ('summary.json','edge4.gz','edge5.gz'):
            zip_write(inputs,f'{k}/{tail}',(folder/tail).read_bytes())
    for h,row in cache.items():
        info,cfg=panel(pool,k,row,index,bases[h])
        plans.append(info)
        if scripts:
            zip_write(scripts,k+'/'+str(ids[h])+'.txt',cfg)
        if inputs:
            zip_write(inputs,f'{k}/samples/{h}.gz',(folder/'samples'/(h+'.gz')).read_bytes())
    details=[]
    for z,test in edges:
        r=test['refs']
        base=cache[r['base']]
        upper=cache[r['independent']]
        independent=delta(upper,base)
        arms=[]
        for i,(a,b) in enumerate(r['arms']):
            d=cache[a]
            t=cache[b]
            row=z['rows'][i]
            axis=row['axis']
            title=payment(pool,Plan.decode(row['receipt']),axis)
            opening=delta(d,base)
            closing=delta(t,base)
            change=delta(t,d)
            contrast=delta(upper,t)
            item=dict(axis=axis,title=title,fixed=ids[a],flex=ids[b],direct=opening,adjusted=closing,
                      tune=change,vsOpen=contrast,refined=i in z['extra'])
            arms.append(item)
            if w:
                w.writerow([party,k,z['g'],title,axis,i==z['fixed'],i==z['flex'],i in z['extra'],
                            base['dps'],upper['dps'],independent['value'],independent['half'],
                            d['dps'],opening['value'],opening['half'],t['dps'],closing['value'],
                            closing['half'],change['value'],change['half'],contrast['value'],contrast['half'],
                            d['seed'],d['n'],*[k+'/'+str(ids[h])+'.txt' for h in (r['base'],r['independent'],a,b)]])
        best=arms[z['flex']]
        static=arms[z['fixed']]
        details.append(dict(g=z['g'],base=ids[r['base']],open=ids[r['independent']],pick=z['flex'],
                            frozen=z['fixed'],independent=independent,options=arms))
        meta.append(dict(**summary['edges'][z['g']-4],name=best['title'],pre=static['title'],
                         plus=best['adjusted'],instant=static['direct'],gain=independent,
                         tuning=best['tune'],other=best['vsOpen']))
    return dict(key=k,selection=summary['selection'],verified=summary['verified'],edges=meta),dict(
                key=k,edges=details,plans=plans,lines=list(index))


def export(src,root,out,web):
    c=setup(kits())
    spec,sources=design(src,c)
    require(spec==read(root/'design.json'),'changed dataset')
    rows=[]
    pieces=[]
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    with ZipFile(out/'purchases-inputs.zip','w') as inputs,ZipFile(out/'purchases-scripts.zip','w') as scripts, \
            (out/'purchases.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        zip_write(inputs,'design.json',encode(spec))
        w=csv.writer(stream)
        w.writerow(['三位队友','组队键','加至几金','购买项','费用位置','原手法首选','允许调整首选','追加搜索',
                    '原档DPS','独立新档DPS','独立差额','半宽','原手法新档DPS','原手法增量','半宽',
                    '允许调整新档DPS','允许调整增量','半宽','仅重新调整的差额','半宽','独立减允许调整','半宽',
                    '种子','复测场数','原档脚本','独立新档脚本','直接加金脚本','允许调整脚本'])
        for i,(k,source) in enumerate(sources.items()):
            zip_write(inputs,k+'/source.json',encode(source))
            item,card=cards(root/k,wide_pool(k,c),source,w,scripts,inputs)
            item['bucket']=i
            pieces.append(card)
            rows.append(item)
            print('checked',i,k,[t['name'] for t in item['edges']],
                  [t['plus']['value'] for t in item['edges']],flush=True)
    source=checksum(rows)
    for i,piece in enumerate(pieces):
        (web/f'kirara-buy-{i}-data.js').write_bytes(encode([dict(series=SERIES,source=source,**piece)]))
    doc=dict(series=SERIES,source=source,rows=rows,total=len(rows),tests=TEST,
             selection=sum(x['selection'] for x in rows),verified=sum(x['verified'] for x in rows))
    require(doc['selection']==spec['selection'],'incorrect count')
    (web/'kirara-buy-data.js').write_bytes(encode([doc]))
    print('done',len(rows),doc['selection'],doc['verified'],sum(sum(v) for v in spec['counts'].values()),flush=True)
    return doc


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key in ('src','root','out','web'):
        ap.add_argument(key,type=Path)
    args=ap.parse_args()
    export(args.src,args.root,args.out,args.web)
