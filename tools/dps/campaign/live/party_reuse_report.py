"""Validate transferred inputs and release a separate paired comparison."""
import argparse
import csv
import json
from pathlib import Path
import statistics
from zipfile import ZipFile, ZIP_DEFLATED

from ..model import require
from .engine import stable_seed
from .party_deep import read, legacy, route
from .party_gear import pool_for, setup, script
from .party_kits import kits
from .party_reuse import N, PROTOCOL, source, motion, config
from .rules import Plan, allocation


def export(root, donors, out, web):
    d=kits()
    c=setup(d)
    old=legacy()
    plans={r['key']:r['rows'][0] for s in ('wide','deep') for r in read(root/(s+'.json'))}
    pool={h:(t,p) for t,p,h in source(read(donors),c)}
    rows=read(root/'reuse.json')
    require(len(rows)==len(plans)==len({r['key'] for r in rows}), 'missing trial')
    packed=[]
    def view(row,p):
        return dict(dps=row['dps'],se=row['se'],
                    gear=[[b.cons,c['weapons'][b.weapon]['name'],b.refine,c['sets'][b.artifact]]
                          for b in p.members],
                    slot=row['cost'],order=row['field']['order'],action=row['field']['field'],
                    **{k:row[k] for k in ('hits','vapor','melt','rite','share','burst','doubleE','excess','n')})
    with (out/'transfer.csv').open('w',encoding='utf-8-sig',newline='') as f, ZipFile(
            out/'transfer.zip','w',compression=ZIP_DEFLATED) as z:
        w=csv.writer(f)
        w.writerow(['队伍','来源','原方案','迁移后','增量','95%半宽','原Q','迁移后Q','迁移后双E',
                    '大合仪%','重击蒸发%','重击融化%','种子','原脚本','迁移后脚本','来源摘要'])
        for i,r in enumerate(rows):
            k=r['key']
            party=pool_for(k,c)
            names=party.team.names
            t,p=pool[r['fingerprint']]
            require(t.key==r['source'] and set(names)!=set(t.names),'self transfer')
            a,b=r['after'],r['before']
            q=Plan.decode(a['supportPlan'])
            base=Plan.decode(b['plan'])
            m=motion(t,p,party.team)
            require(b['plan']==plans[k]['plan'] and config(party,q,m,N)==r['script'],'changed config')
            require(m[1]==a['field']['field'] and abs(a['dps']-b['dps']-r['diff'])<=1,'summary')
            for plan,item in [(q,a),(base,b)]:
                require(item['n']==N and item['seed']==stable_seed(PROTOCOL,k,'verify'),'unpaired')
                require(tuple(item['cost'])==allocation(plan,names,c),'bad vector')
            f1,f2=f'{i+1:02d}-before.txt',f'{i+1:02d}-after.txt'
            z.writestr(f1,script(party,base,4,N))
            z.writestr(f2,r['script'])
            w.writerow(['·'.join(d[x]['name'] for x in names),t.title,b['dps'],a['dps'],r['diff'],r['margin'],
                        b['burst'][0],a['burst'][0],a['doubleE'],a['rite'],a['vapor'],a['melt'],a['seed'],
                        f1,f2,r['fingerprint']])
            info=route(d,k)
            packed.append(dict(key=k,legacy=old.get(k),src=t.title,paths=info['paths'],
                               sustain=info['sustain'],minor=info['rite'],res=info['res'],stage='reuse',
                               diff=r['diff'],margin=r['margin'],plans=[view(a,q),view(b,base)]))
    doc=dict(rows=packed,positive=sum(r['diff']>r['margin'] for r in packed),
             negative=sum(-r['diff']>r['margin'] for r in packed),
             median=round(statistics.median(r['diff'] for r in packed)))
    web.write_text('window.kiraraTransfer='+json.dumps(doc,ensure_ascii=False,separators=(',',':'))+';\n',
                   encoding='utf8',newline='\n')
    print(doc['positive'],doc['negative'],doc['median'],sum(x['invalid'] for x in rows))
    print('new',[(x['key'],x['plans'][0]['dps'],x['diff'],x['margin']) for x in packed[:5]])


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('root','donors','out','web'):
        ap.add_argument('--'+k,type=Path,required=True)
    export(**vars(ap.parse_args()))
