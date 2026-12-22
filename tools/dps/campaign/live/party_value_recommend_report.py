"""Recompute and audit frozen slates. No network training or simulation."""
import argparse
from collections import defaultdict
import csv
from math import sqrt
from pathlib import Path
from statistics import fmean,median,stdev
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_deep import read
from .party_gap_report import delta
from .party_gear import setup
from .party_kits import kits
from .party_value import GOLD,take
from .party_value_buy import config
from .party_value_policy import HOLD,checksum
from .party_value_receipts_report import payment
from .party_value_recommend import ALL,METHODS,SERIES,WIDTH,stable
from .party_value_recommend_run import SCREEN,TEST,fit_or_load,lock_choices,menu,trial_ids
from .party_value_report import quality
from .party_value_search import wide_pool
from .run import encode


def exact(a,b):
    return fmean(x-y for x,y in zip(a['values'],b['values']))


def audit(folder,pool,source,slates,rows=None,details=None,inputs=None,scripts=None):
    k=source['key']
    team='·'.join(pool.catalog['characters'][t]['name'] for t in pool.team.names[1:])
    require([x['g'] for x in slates]==list(GOLD[:-1]),'incomplete slate')
    summary=[]
    points=[]
    if inputs:
        zip_write(inputs,k+'/source.json',encode(source))
        for name in ('summary.json','paired-3.gz','paired-4.gz','selected-3.json','selected-4.json'):
            zip_write(inputs,k+'/'+name,(folder/name).read_bytes())
    for slate in slates:
        g=slate['g']
        p,offers=menu(pool,source,slate)
        lock=read(folder/f'selected-{g}.json')
        require(lock==lock_choices(slate,lock['measured']),'not a preselected winner')
        test=take(folder/f'paired-{g}.gz')
        scores=test['rows']
        seed=stable(k,g,'new')
        require(seed!=lock['seed'] and test['series']==SERIES and test['lock']==checksum(lock)
                and sorted(map(int,scores))==trial_ids(lock),'wrong trials or seed')
        def script(idx):
            return f'{k}/{g}-{idx if idx>=0 else "base"}.txt'
        def title(idx):
            return payment(pool,offers[idx],slate['predicted'][idx]['axis'])
        for key,row in scores.items():
            idx=int(key)
            plan,tier,base=(p,g,None) if idx<0 else (offers[idx],g+1,p)
            quality(row,k,pool,tier,plan,TEST,seed,base)
            if scripts:
                zip_write(scripts,script(idx),config(pool,plan,TEST,tier,base))
        n=len(offers)
        summary.append(dict(offers=n,ranking=SCREEN*n,verification=TEST*len(scores)))
        original=scores['-1']
        actual=lock['winners']['all']
        top=scores[str(actual)]
        arms={}
        for method in ALL:
            choices=slate['picks'][method] if method!='all' else list(range(n))
            win=lock['winners'][method]
            result=scores[str(win)]
            change=delta(result,original)
            missed=delta(top,result)
            gain=exact(result,original)
            # Selectors can occasionally beat the all-items nominee on the
            # new stream, so keep the signed loss even when negative.
            require((actual in choices)==(actual==win),'inconsistent ties')
            arms[method]=dict(hit=actual==win,gain=gain,loss=exact(top,result),
                              width=len(choices),item=title(win),choice=win)
            if rows:
                rows.writerow([team,k,g+1,method,n,len(choices),win,title(win),
                     int(actual==win),original['dps'],result['dps'],change['value'],change['half'],
                     missed['value'],missed['half'],seed,TEST,script(-1),script(win)])
        if details:
            for i,entry in enumerate(slate['predicted']):
                details.writerow([team,k,g+1,i,title(i),entry['axis'],entry['pilot'],
                   entry['average'],entry['neural'],*[
                     (slate['picks'][m].index(i)+1 if i in slate['picks'][m] else '') for m in METHODS],
                   lock['measured'][i],lock['seed'],SCREEN,
                   ' '.join(m for m in ALL if i==lock['winners'][m])])
        points.append(dict(key=k,g=g+1,base=original['dps'],offers=n,methods=arms))
    require(read(folder/'summary.json')==dict(key=k,series=SERIES,edges=summary),'inconsistent counts')
    return points,sum(e['verification'] for e in summary)


def paired(points,method,control):
    by_team=defaultdict(list)
    for e in points:
        a=e['methods']
        by_team[e['key']].append(a[method]['gain']-a[control]['gain'])
    samples=[fmean(v) for v in by_team.values()]
    # Average two increments within each party before computing the overall
    # uncertainty. Only 80 independent units, not 160 independent comparisons.
    return dict(diff=round(fmean(samples)),half=round(1.99*stdev(samples)/sqrt(len(samples))),
                wins=sum(x>0 for x in samples),losses=sum(x<0 for x in samples))


def stats(points):
    n=len(points)
    require(n in (HOLD,2*HOLD) and len(set((e['key'],e['g']) for e in points))==n
            and len(set(e['key'] for e in points))==HOLD,'incorrect comparison population')
    choices=sum(e['offers'] for e in points)
    out={}
    for method in ALL:
        arms=[e['methods'][method] for e in points]
        gains=[r['gain'] for r in arms]
        loss=[r['loss'] for r in arms]
        total=sum(r['width'] for r in arms)
        require(total==(choices if method=='all' else WIDTH*n),'different recommendation budget')
        out[method]=dict(hits=sum(r['hit'] for r in arms),avg=round(fmean(gains)),
                         middle=round(median(gains)),miss=round(fmean(loss)),
                         negative=sum(v<0 for v in gains),trials=total*SCREEN)
    comparisons={m:paired(points,'neural',m) for m in ALL if m!='neural'}
    return dict(count=n,offers=choices,results=out,vs=comparisons,
                shortlist=n*WIDTH,standalone=n*TEST*2)


def report(src,search,root,out,web):
    data=kits()
    c=setup(data)
    info,header,sources,plan=fit_or_load(src,search,root,data,c,False)
    out.mkdir(parents=True,exist_ok=True)
    web.mkdir(parents=True,exist_ok=True)
    points=[]
    checked=0
    with (out/'recommendations.csv').open('w',encoding='utf-8-sig',newline='') as a, \
         (out/'slates.csv').open('w',encoding='utf-8-sig',newline='') as b, \
         ZipFile(out/'slates-inputs.zip','w') as inputs,ZipFile(out/'slates-scripts.zip','w') as scripts:
        rows=csv.writer(a)
        details=csv.writer(b)
        rows.writerow(['队友','组队键','目标金数','方法','购买总数','试买项数','选中序号','选中项目',
          '与全试首选一致','原档DPS','直接购买DPS','配对增量','半宽','全试减本方法','半宽',
          '复测种子','复测场数','原档脚本','购买脚本'])
        details.writerow(['队友','组队键','目标金数','序号','购买项','费用位置','费用排序分',
          '平滑均值','网络分','随机提名','费用提名','均值提名','网络提名',
          '选定分','种子','场数','入选方法'])
        for name in ('design.json','models.gz','slates.json'):
            zip_write(inputs,name,(root/name).read_bytes())
        for k,source in sources.items():
            batch,n=audit(root/k,wide_pool(k,c),source,plan['slates'][k],rows,details,inputs,scripts)
            points.extend(batch)
            checked+=n
    combined=stats(points)
    result=dict(series=SERIES,source=checksum(points),slates=checksum(plan),train=len(info['train']),
                observed=header['observations'],total=HOLD,width=WIDTH,screen=SCREEN,test=TEST,
                ranked=combined['offers']*SCREEN,verified=checked,pooled=combined,
                levels=[stats([e for e in points if e['g']==g]) for g in GOLD[1:]])
    (web/'kirara-slates-data.js').write_bytes(encode([result]))
    (out/'recommendations.json').write_bytes(encode(result))
    print('comparison',combined,flush=True)
    print('done',len(sources),len(points),result['ranked'],result['verified'],flush=True)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','root','out','web'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    report(a.src,a.search,a.root,a.out,a.web)
