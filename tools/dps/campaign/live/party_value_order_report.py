"""Paired differences after rotating only the driver's weapon order."""
import argparse
from collections import Counter
import csv
from pathlib import Path
from statistics import fmean,median
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_deep import read
from .party_gap_report import delta
from .party_gear import setup
from .party_kits import kits
from .party_value import GOLD
from .party_value_order import design,rotate,coverage,SERIES,STOP
from .party_value_policy import checksum
from .party_value_report import panel,audit_stage
from .party_value_run import key_paths
from .party_value_search import STAGES,wide_pool,RACE
from .rules import Plan
from .run import encode


def audit(job,c,search,root,info,writer=None,inputs=None,scripts=None):
    k=job['key']
    a=wide_pool(k,c)
    b=wide_pool(k,c)
    require(rotate(b,info['index'])==info['pairs'] and a.free[1:]==b.free[1:] and
            a.paid[1:]==b.paid[1:],'confounded menus')
    hist=[coverage(x,job) for x in (a,b)]
    alias=lambda w:c['weapons'][w]['name']
    title='·'.join(c['characters'][x]['name'] for x in k.split('+'))
    rows=[]
    require(checksum(read(key_paths(search,STOP,k)[1]))==info['lock'],'changed original selection')
    if inputs:
        zip_write(inputs,k+'/histogram.json',encode(hist))
    for j in range(STOP+1):
        tested=[]
        for index,(folder,x) in enumerate(((search,a),(root,b))):
            _,state,lock,test=audit_stage(folder,j,job,c,prepared=x)
            if j==0:
                for g,z in zip(GOLD,hist[index]):
                    require(z['digest']==checksum(state['groups'][str(g)]['seen'][:RACE[g][0][0]]),'opening hash mismatch')
            if inputs:
                paths=key_paths(folder,j,k)
                prefix=f'{k}/{j}-{index}'
                zip_write(inputs,prefix+'-lock.json',paths[1].read_bytes())
                zip_write(inputs,prefix+'-verify.gz',paths[2].read_bytes())
                zip_write(inputs,prefix+'-trace.json',encode([s['trace'] for s in state['groups'].values()]))
            tested.append([z[0] for z in test['results']])
        for t,g in enumerate(GOLD):
            left,right=tested[0][t],tested[1][t]
            paid=info['pairs'][1][0]
            record=[]
            for ix,(item,pool) in enumerate(((left,a),(right,b))):
                p=Plan.decode(item['plan'])
                v,cfg=panel(pool,k,item,{})
                script=f'{k}/{STAGES[j]}-{g}-{ix}.txt'
                if scripts:
                    zip_write(scripts,script,cfg)
                record.append(dict(name=alias(p.members[0].weapon),rank=p.members[0].refine,
                   dps=item['dps'],cost=item['cost'][1],default=p.members[0].weapon==paid,
                   first=hist[ix][t]['counts'].get(paid,0),script=script))
            x,y=record
            diff=delta(right,left)
            r=dict(key=k,stage=STAGES[j],gold=g,menu=[list(map(alias,z)) for z in info['pairs']],
                   original=x,rotated=y,diff=diff,tests=left['n'])
            if writer:
                writer.writerow([title,k,STAGES[j],g,*[w for m in r['menu'] for w in m],
                     x['name'],x['rank'],x['cost'],x['dps'],x['first'],
                     y['name'],y['rank'],y['cost'],y['dps'],y['first'],
                     diff['value'],diff['half'],left['seed'],left['n'],x['script'],y['script']])
            rows.append(r)
    return rows


def metrics(rows):
    out=[]
    for j in range(STOP+1):
        sample=[r for r in rows if r['gold']==4 and r['stage']==STAGES[j]]
        values=[r['diff']['value'] for r in sample]
        def info(mode):
            records=[r[mode] for r in sample]
            return dict(default=sum(r['default'] for r in records),
                paid=sum(r['cost']>0 for r in records),tried=sum(r['first'] for r in records),
                choices=dict(Counter(r['name'] for r in records)))
        out.append(dict(stage=STAGES[j],avg=round(fmean(values)),middle=round(median(values)),
                        wins=sum(v>0 for v in values),same=sum(
                        x['rotated']['name']==x['original']['name'] for x in sample),
                        original=info('original'),rotated=info('rotated')))
    return out


def report(src,search,root,out,web):
    data=kits()
    c=setup(data)
    jobs,spec=design(src,search,c,data)
    require(spec==read(root/'design.json'),'altered inputs')
    rows=[]
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    with (out/'order.csv').open('w',newline='',encoding='utf-8-sig') as stream, \
         ZipFile(out/'order-inputs.zip','w') as inputs,ZipFile(out/'order-scripts.zip','w') as scripts:
        w=csv.writer(stream)
        w.writerow(['队友','组队键','代数','金数','原免费首位','新免费首位','原限定首位','新限定首位',
          '原武器','精炼','原武器花费','原DPS','原初代原限定首位次数','换序武器','精炼','新武器花费','换序DPS',
          '新初代原限定首位次数','配对差','半宽','种子','复测场数','原脚本','换序脚本'])
        zip_write(inputs,'design.json',encode(spec))
        for k,detail in spec['teams'].items():
            rows.extend(audit(jobs[k],c,search,root,detail,w,inputs,scripts))
    result=dict(series=SERIES,source=checksum(rows),teams=len(spec['teams']),samples=spec['simulations'],
                stages=metrics(rows),rows=[x for x in rows if x['gold']==4])
    (out/'order-metrics.json').write_bytes(encode(result))
    (web/'kirara-order-data.js').write_bytes(encode([result]))
    print('stats',result['stages'],flush=True)
    print('done',len(rows),spec['simulations'],flush=True)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for f in ('src','search','root','out','web'):
        ap.add_argument(f,type=Path)
    a=ap.parse_args()
    report(a.src,a.search,a.root,a.out,a.web)
