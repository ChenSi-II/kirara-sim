"""Verify alternate auditions and measure nominations on the same cold search."""
import argparse
from collections import defaultdict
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
from .party_value import take
from .party_value_policy import HOLD,QUOTA,checksum
from .party_value_report import audit_stage,export_tables
from .party_value_run import locks,key_paths
from .party_value_transfer import (SERIES,ARMS,METHODS,GOALS,CHECKS,SIZES,SPOTS,advance,audit)
from .party_value_transfer_run import inputs,seal,motivation
from .run import encode


def verify_screen(source,search,root,out,data,c):
    manifest,jobs,design,bank,models=inputs(source,search,data,c)
    require(checksum(manifest)==checksum(read(root/'design.json')),'different donors')
    screens={}
    with ZipFile(out/'transfer-screens.zip','w') as archive, \
            (out/'transfer-checks.csv').open('w',newline='',encoding='utf-8-sig') as fp:
        zip_write(archive,'design.json',encode(manifest))
        zip_write(archive,'original-models.gz',(search/'models.gz').read_bytes())
        for k in bank:
            zip_write(archive,'donors/'+k+'.json',key_paths(search,0,k)[1].read_bytes())
        checks=csv.writer(fp)
        checks.writerow(['组队键','金数','训练队1','训练队2','训练队3','训练队4',
                         '队内筛选分','跨队筛选分','队内脚本摘要','跨队脚本摘要','候选清单摘要'])
        for n,(k,ids) in enumerate(manifest['tasks'].items(),1):
            path=root/'screen'/(k+'.gz')
            value=take(path)
            audit(jobs[k],ids,data,c,bank,value)
            zip_write(archive,'screen/'+k+'.gz',path.read_bytes())
            for subset,entry in zip(ids,value['tiers']):
                r=entry['results']
                checks.writerow([k,entry['g'],*subset,*[r[a]['scores'][-1][0] for a in ARMS],
                                 *[r[a]['digest'] for a in ARMS],entry['draw']])
            screens[k]=value
            if n%200==0:
                print('replayed',n,flush=True)
        selection=seal(root,manifest,design,jobs,data,models,screens,False)
        zip_write(archive,'nominees.json',encode(selection))
    return jobs,design,selection,len(screens)


def evaluate(selection,design,cohort,audited):
    points={}
    for row in cohort:
        if row['stage']==0:
            points[row['key']]=[row['dps'][1],*[s['value'] for s in row['steps']]]
    require(len(points)==SIZES[0] and not set(points)&set(audited) and
            set(audited)==set(design['audit']) and len(audited)==HOLD,'overlap in comparison')
    points.update(audited)
    result={}
    for part in ('audit','full'):
        by_metric={}
        for j,label in enumerate(GOALS):
            refs=sorted(audited,key=lambda k:(-audited[k][j],k))[:QUOTA]
            methods={}
            for method in METHODS:
                keys=selection[part][method][label]
                n=QUOTA if part=='audit' else SPOTS[j]
                require(len(keys)==len(set(keys))==n and all(
                    (k in audited)==(part=='audit') for k in keys),'different evaluation sizes')
                scores=[points[k][j] for k in keys]
                row=dict(n=n,avg=round(fmean(scores)),middle=round(median(scores)),
                         best=max(scores),key=keys[scores.index(max(scores))])
                if part=='audit':
                    row['hits']=len(set(keys)&set(refs))
                methods[method]=row
            by_metric[label]=methods
        result[part]=by_metric
    return result


def report(src,search,root,out,web):
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    data=kits()
    c=setup(data)
    jobs,design,decision,count=verify_screen(src,search,root,out,data,c)
    current={k:' / '.join(motivation(v)) for k,v in decision['first'].items()}
    groups=[]
    for i in range(len(SIZES)):
        if i:
            current=advance(locks(root,i-1,current),i)
        require(checksum(current)==checksum(read(root/f'gate{i}.json')),'changed promotion')
        groups.append(current)
    referrals=defaultdict(list)
    for k,labels in decision['first'].items():
        for reason in motivation(labels):
            referrals[reason].append(k)
    totals,rows,files,channels=export_tables(root,out,groups,data,c,jobs,design,
            {'full':referrals},stem='transfer',csv_name='transfer-teams.csv',
            manifest=('design.json','nominees.json'))
    audit_results={}
    for k in design['audit']:
        _,_,_,test=audit_stage(search,0,jobs[k],c)
        heads=[a[0] for a in test['results']]
        audit_results[k]=[heads[1]['dps'],delta(heads[1],heads[0])['value'],
                          delta(heads[2],heads[1])['value']]
    result=evaluate(decision,design,rows,audit_results)
    digest=checksum(rows)
    for tag,part in files.items():
        (web/f'kirara-transfer-{tag}-data.js').write_bytes(
            encode([dict(series=SERIES,source=digest,rows=part)]))
    summary=dict(series=SERIES,source=digest,available=decision['available'],total=count,
                 sizes=SIZES,screened=CHECKS*count,samples=totals,quota=QUOTA,held=HOLD,
                 evaluation=result,channels=channels)
    doc=dict(**summary,rows=rows)
    (web/'kirara-transfer-data.js').write_bytes(encode([doc]))
    (out/'transfer-metrics.json').write_bytes(encode(summary))
    print('methods',result['audit'],flush=True)
    print('done',count,len(rows),sum(totals)+count*CHECKS,len(files),flush=True)
    return doc


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key in ('src','search','root','out','web'):
        ap.add_argument(key,type=Path)
    a=ap.parse_args()
    report(a.src,a.search,a.root,a.out,a.web)
