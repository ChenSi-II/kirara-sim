"""Compare four preregistered outer filters on two separately defined sets."""
import argparse
import csv
import json
import math
from hashlib import sha256
from pathlib import Path
from statistics import fmean,median
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_gear import setup
from .party_kits import kits
from .party_ladder import STAGES,counts,rank
from .party_ladder_report import review
from .party_deep import read
from .party_gap_report import delta
from .party_scale_report import display
from .party_strings import compile_plan
from .party_unseen import (AUDIT,CUT,KEYS,SERIES,TOTAL,final_keys,forward,phases,inputs,training,validate,
                           encode)
from .rules import Plan


def check_predictions(frozen,doc,source,data):
    u=validate(doc,data)
    rows,size=inputs(doc,data)
    require(frozen['digest']==sha256(encode(doc)).hexdigest() and
            training(source,doc)==frozen['train'],'inconsistent training')
    require(len(frozen['models'])==5 and all(len(h)==len(g)==12 and all(len(a)==size for a in h)
            for h,g in frozen['models']),'wrong adapter')
    for k in u:
        pred=fmean(forward(rows[k]['features'],*m)[0] for m in frozen['models'])
        rows[k]['adapted']=round(rows[k]['pilot']*math.exp(frozen['mu']+frozen['sd']*pred),4)
    for part,keys in (('full',u),('audit',doc['test'])):
        for m in KEYS:
            wanted=sorted(keys,key=lambda k:(-rows[k][m],k))[:CUT]
            require(wanted==frozen[part][m],'unlocked shortlist')
    return rows


def aggregate(rows,referrals):
    index={r['key']:r['plans'][0]['dps'] for r in rows}
    ranked=sorted(index,key=lambda k:(-index[k],k))
    scores=[index[k] for k in referrals]
    require(len(scores)==CUT and len(set(referrals))==CUT,'bad set')
    high=min(referrals,key=ranked.index)
    return dict(n=CUT,best=index[high],winner=high,mean=round(fmean(scores)),middle=round(median(scores)),
                top=len(set(referrals)&set(ranked[:CUT])),loss=index[ranked[0]]-index[high])


def audit(source,train,root,out):
    doc=read(source)
    frozen=read(root/'frozen.json')
    data=kits()
    c=setup(data)
    predicted=check_predictions(frozen,doc,train,data)
    first,referrals=phases(doc,frozen)
    groups=[first,referrals,final_keys(frozen,rank(referrals,root/'16'))]
    phases_data=[]
    errors=[]
    with (out/'unseen.csv').open('w',encoding='utf-8-sig',newline='') as stream, \
            ZipFile(out/'unseen-inputs.zip','w') as inputs,ZipFile(out/'unseen-scripts.zip','w') as scripts:
        w=csv.writer(stream)
        w.writerow(['队友','手法套数','入组','随机样本内提名','全池提名','标签','原网络估计','试跑分','校准估计',
                    '方案','4金分配','复测DPS','标准误','烟绯占比%','烟绯Q','重击','Q内重击','重击蒸发%','重击融化%',
                    '种子','场数','脚本','单场脚本SHA256'])
        def save(path):
            zip_write(inputs,path.relative_to(root).as_posix(),path.read_bytes())
        save(root/'frozen.json')
        zip_write(inputs,'registry.json',source.read_bytes())
        for j,ids in enumerate(groups):
            gen=STAGES[j]
            folder=root/str(gen)
            require(read(folder/'ids.json')==ids,'different party selection')
            save(folder/'ids.json')
            rows=[]
            for k in ids:
                job,pool=review(k,root,c,j)
                for tail in (['.json','-lock.json'] if j else ['.json','-lock.json','-initial.json']):
                    save(folder/(k+tail))
                if job['errors']:
                    errors.append((k,j,job['errors']))
                t=predicted[k]
                title='·'.join(data[n]['name'] for n in pool.team.names[1:])
                row=dict(key=k,random=k in doc['test'],plans=[])
                for part in ('audit','full'):
                    row[part]=[m for m in KEYS if k in frozen[part][m]]
                for i,r in enumerate(job['rows']):
                    file=f'{gen}/{k}-{i}.txt'
                    zip_write(scripts,file,compile_plan(pool,Plan.decode(r['plan']),r['n']))
                    w.writerow([title,gen*512,'随机样本' if row['random'] else '额外提名',
                                '/'.join(row['audit']),'/'.join(row['full']),*(t[m] for m in KEYS),
                                '备选' if i else '首选','/'.join(map(str,r['cost'])),r['dps'],r['se'],
                                r['share'][0],r['burst'][0],r['hits'],r['inBurst'],r['vapor'],r['melt'],
                                r['seed'],r['n'],file,r['digest']])
                    row['plans'].append(dict(display(k,pool,r,c),diff=delta(r,job['rows'][0])))
                rows.append(row)
            rows.sort(key=lambda r:(-r['plans'][0]['dps'],r['key']))
            phases_data.append(rows)
            print(gen,len(rows),rows[0]['key'],rows[0]['plans'][0]['dps'],flush=True)
    survey=[t for t in phases_data[0] if t['random']]
    require(len(survey)==AUDIT,'wrong random sample')
    result=dict(series=SERIES,random=AUDIT,cut=CUT,universe=TOTAL,union=len(referrals),
                ledger=[counts(j)*len(group) for j,group in enumerate(groups)],errors=len(errors))
    for tag,group in (('audit',survey),('full',phases_data[1])):
        result[tag]={m:aggregate(group,frozen[tag][m]) for m in KEYS}
        print(tag,result[tag])
    print('trials',sum(result['ledger']),errors[:3])
    # Keep the complete first-stage scoreboard so a search still finds a party
    # after completion, even if it did not qualify for either next round.
    result.update(first=phases_data[0],selections=phases_data[1],final=phases_data[2])
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key in ('source','train','root','out','web'):
        ap.add_argument(key,type=Path)
    a=ap.parse_args()
    a.out.mkdir(exist_ok=True,parents=True)
    result=audit(a.source,a.train,a.root,a.out)
    wire=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    a.web.write_text('window.kiraraUnseen='+wire+';\n',encoding='utf8',newline='\n')
