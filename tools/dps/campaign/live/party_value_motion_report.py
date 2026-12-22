"""Regenerate the action contest and publish the separately searched teams."""
import argparse
from collections import defaultdict
import csv
from math import sqrt
from pathlib import Path
from statistics import fmean,stdev,median
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_deep import read
from .party_gap_report import delta
from .party_gear import pool_for,setup
from .party_kits import kits
from .party_strings import compile_plan
from .party_value import GOLD,take
from .party_value_motion import (ARM,DEPTH,LEARN,METRICS,NAMES,SERIES,TRAIN_TRIALS,
                                VERIFY,propose,seed)
from .party_value_motion_race import (rank,compare,decode,nominations,descriptions,advance)
from .party_value_motion_run import design,slate,weights,RESEARCH
from .party_value_policy import QUOTA,checksum,outcomes
from .party_value_report import audit_stage,export_tables,quality
from .party_value_run import key_paths,locks
from .run import encode


def paired(x,y):
    z=[a-b for a,b in zip(x,y)]
    return dict(diff=round(fmean(z)),half=round(2.*stdev(z)/sqrt(len(z))),
                wins=sum(t>0 for t in z),losses=sum(t<0 for t in z))


def summary(cohort,tests):
    out={}
    for g in GOLD:
        levels={m:[compare(tests[k]['results'],m)[g-3] for k in cohort] for m in ARM}
        avg={m:round(fmean(v)) for m,v in levels.items()}
        middle={m:round(median(v)) for m,v in levels.items()}
        vs={m:paired(levels['neural'],levels[m]) for m in ARM[:-1]}
        out[str(g)]=dict(avg=avg,middle=middle,vs=vs)
    return out


def evaluate(spec,choice,tests,audited,rows):
    result={}
    for part,group in spec['groups'].items():
        truth=audited if part=='random' else {
            row['key']:[row['dps'][1],*[x['value'] for x in row['steps']]]
            for row in rows if row['stage']==0}
        require(set(truth)==(set(group) if part=='random' else set(choice['first'])),
                'missing performance group')
        referral={}
        for j,label in enumerate(METRICS):
            ranking=sorted(truth,key=lambda k:(-truth[k][j],k))
            values={}
            for m in ARM:
                keys=choice[part][m][label]
                require(len(set(keys))==len(keys)==(QUOTA if part=='random' else 2) and
                        set(keys)<=set(truth),'incomplete goal')
                scores=[truth[k][j] for k in keys]
                row=dict(middle=round(median(scores)),avg=round(fmean(scores)),best=max(scores),
                         key=keys[scores.index(max(scores))])
                if part=='random':
                    row['hits']=len(set(keys)&set(ranking[:QUOTA]))
                values[m]=row
            referral[label]=values
        result[part]=dict(n=len(group),performance=summary(group,tests),referral=referral)
    return result


def check_test(pool,doc,lock,test):
    k=doc['key']
    require(test['series']==SERIES and test['key']==k and test['lock']==checksum(lock)
            and len(test['results'])==3,'mixed verification')
    count=0
    for g,arms in zip(GOLD,decode(pool,doc)):
        winners=lock['rows'][g-3]['winners']
        observed=test['results'][g-3]
        require(tuple(observed)==ARM,'incomplete arms')
        hashes={}
        for m,i in winners.items():
            p,h=arms[m][i]
            row=observed[m]
            quality(row,k,pool,g,p,VERIFY,seed(k,'unseen'))
            if h in hashes:
                require(row['values']==hashes[h],'duplicate measured differently')
            hashes[h]=row['values']
        count+=len(hashes)*VERIFY
    require(count==test['spent'],'bad motion ledger')


def verify_inputs(src,search,root,out,data,c,jobs,spec,targets,context):
    observed={k:take(root/'observe'/(k+'.gz')) for k in spec['learning']}
    model=weights(root,observed,spec,data,c,jobs,context)
    del observed
    print('verified model',model['header']['rows'],flush=True)
    frozen={}
    locked={}
    for n,k in enumerate(targets,1):
        doc=take(root/'slates'/(k+'.gz'))
        require(checksum(propose(data,c,jobs[k],context,model))==checksum(doc),
                'cannot reproduce slates')
        lock=take(root/'locks'/(k+'.gz'))
        locked[k]=rank(pool_for(k,c),doc,prior=lock)
        frozen[k]=doc
        if n%12==0:
            print('replayed',n,len(targets),flush=True)
    require(slate(spec,model,frozen)==read(root/'slates.json'),'incorrect slate')
    choice=nominations(spec,jobs,locked)
    require(choice==read(root/'nominees.json'),'different nominations')
    tests={}
    with ZipFile(out/'motion-lessons.zip','w') as archive,ZipFile(out/'motion-contest-scripts.zip','w') as code,(
            out/'motion-contest.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['队友','组队键','分组','来源策略','金数','中选槽位','参考组队键','费用',
                    '选定分','DPS','标准误','对本队生成增量','配对半宽','相邻档增量','相邻档半宽',
                    '重击','Q内重击','双E','蒸发率','合仪覆盖','溢暴','种子','复测次数','脚本','摘要'])
        for name in ('design.json','model.gz','slates.json','nominees.json','ledger.json'):
            zip_write(archive,name,(root/name).read_bytes())
        for k in spec['library']:
            zip_write(archive,'donors/'+k+'.json',key_paths(search,0,k)[1].read_bytes())
        for k in spec['library']+spec['learning']+targets:
            zip_write(archive,'survey/'+k+'.gz',(src/'survey'/(k+'.gz')).read_bytes())
            if k in spec['learning']:
                zip_write(archive,'observe/'+k+'.gz',(root/'observe'/(k+'.gz')).read_bytes())
        for k in targets:
            doc=frozen[k]
            lock=locked[k]
            pool=pool_for(k,c)
            test=take(root/'tests'/(k+'.gz'))
            check_test(pool,doc,lock,test)
            tests[k]=test
            for path in ('slates','locks','tests'):
                zip_write(archive,path+'/'+k+'.gz',(root/path/(k+'.gz')).read_bytes())
            for g,arms in zip(GOLD,decode(pool,doc)):
                part='随机' if k in spec['groups']['random'] else '新增'
                t=lock['rows'][g-3]
                original=test['results'][g-3]['native']
                for m,i in t['winners'].items():
                    p,h=arms[m][i]
                    row=test['results'][g-3][m]
                    source=doc['tiers'][g-3]['arms'][m][i][1]
                    diff=delta(row,original)
                    step=delta(row,test['results'][g-4][m]) if g>3 else {}
                    cfg=compile_plan(pool,p,VERIFY,g)
                    file=f'{k}/{m}-{g}.txt'
                    zip_write(code,file,cfg)
                    title='·'.join(data[n]['name'] for n in pool.team.names[1:])
                    w.writerow([title,k,part,NAMES[m],g,i,source,'/'.join(map(str,row['cost'])),
                        t['scores'][m],row['dps'],row['se'],diff['value'],diff['half'],
                        step.get('value'),step.get('half'),row['hits'],row['inBurst'],row['doubleE'],
                        row['vapor'],row['rite'],row['excess'][0],row['seed'],row['n'],file,h])
    count=sum(x['spent'] for x in locked.values())
    held=sum(x['spent'] for x in tests.values())
    total=TRAIN_TRIALS+count+held+RESEARCH
    ledger=dict(training=TRAIN_TRIALS,rank=count,test=held,expanded=RESEARCH,total=total)
    require(ledger==read(root/'ledger.json') and total<=spec['nominal'],'different trial ledger')
    return choice,tests,ledger


def report(src,search,relay,root,out,web):
    out.mkdir(exist_ok=True,parents=True)
    web.mkdir(exist_ok=True,parents=True)
    data=kits()
    c=setup(data)
    jobs,spec,targets,context=design(src,search,relay,data,c)
    require(spec==read(root/'design.json'),'different design')
    choice,tests,ledger=verify_inputs(src,search,root,out,data,c,jobs,spec,targets,context)
    current=descriptions(choice['first'])
    groups=[current,advance(locks(root,0,current))]
    for i,group in enumerate(groups):
        require(group==read(root/f'gate{i}.json'),'changed promotion')
    refs=defaultdict(list)
    for k,labels in choice['first'].items():
        for label in labels:
            refs[descriptions({k:[label]})[k]].append(k)
    totals,rows,files,_=export_tables(root,out,groups,data,c,jobs,dict(audit=spec['groups']['random']),
            {'full':refs},stem='motion',csv_name='motion-teams.csv',manifest=('design.json','nominees.json'))
    audited={}
    for k in spec['groups']['random']:
        _,_,_,test=audit_stage(search,0,jobs[k],c)
        t=[r[0] for r in test['results']]
        audited[k]=[t[1]['dps'],delta(t[1],t[0])['value'],delta(t[2],t[1])['value']]
    metrics=evaluate(spec,choice,tests,audited,rows)
    digest=checksum([rows,metrics,ledger])
    for tag,part in files.items():
        (web/f'kirara-motion-{tag}-data.js').write_bytes(
            encode([dict(series=SERIES,source=digest,rows=part)]))
    doc=dict(series=SERIES,source=digest,sizes=list(DEPTH),samples=totals,
             quota=QUOTA,training=LEARN,verification=VERIFY,ledger=ledger,nominal=spec['nominal'],
             evaluation=metrics)
    (out/'motion-metrics.json').write_bytes(encode(doc))
    (web/'kirara-motion-data.js').write_bytes(encode([dict(**doc,rows=rows)]))
    for key in metrics:
        print('four',key,metrics[key]['performance']['4'],flush=True)
    print('done',len(tests),len(rows),ledger['total'],len(files),flush=True)
    return doc


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','relay','root','out','web'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    report(a.src,a.search,a.relay,a.root,a.out,a.web)
