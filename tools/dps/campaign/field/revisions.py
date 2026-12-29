"""Replay verified builds on the older Qixuan implementation, holding the script fixed.

Only the matched overlay documented in reports/v3-v1-2026-12-28/build.py is
used. Never infer a missing charged attack or alter an unsupported rotation.
"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from statistics import fmean,median

from ..live.bench import Bench,InvalidRotation
from ..live.controls import contrast
from ..model import require
from .batch import digest,location
from .edition import DRIVERS,NAMES,prices,rite
from .pool import read,save,valid_performance
from .publish import PREFIX,public_id
from .race import fingerprint
from .release import payload
from .report import ROLE,url,write_csv
from .sensitivity import scenario

OVERLAY='7d5e4fc4f890337ccbea088cc8af3b747ce448e9f8ffd29ceb9e0c5009a67025'


def selected(index):
    """Include every four-gold team and each driver's tested extremes and twelve."""
    keep={}
    for t in index['teams']:
        k=t['names'][0]
        for p in t['points']:
            g=p[0]
            if g==4:
                yield t,g,False
            elif g in (prices(k).start,12,prices(k)[-1]):
                if (k,g) not in keep or p[1]>keep[k,g][0]:
                    keep[k,g]=p[1],t
    for key,(value,t) in keep.items():
        yield t,key[1],True


def measure(bench,team,point,n,*,subjects=()):
    d=point['detail']
    seed=point['seed']
    source=point['raw'][0]
    require(team['names']==[m['name'] for m in d['members']] and public_id(d['team'])==team['id']
            and n<=d['n'] and d['scenes'][0]['seed']==seed,'different parent')
    require(len(source['values'])==d['n'] and abs(fmean(source['values'])-d['mean'])<=.000501,
            'mismatched verification series')
    new=source['values'][:n]
    personal=source['personal'][0][:n]
    info=dict(team=team['id'],gold=d['gold'],n=n,seed=seed,id=fingerprint(d['script']),
              mean=round(fmean(new),3),personal=round(fmean(personal),3),
              field=round(fmean(source['field'][0][:n])/60,2))
    try:
        old=bench.run(scenario(d['script'],n,120,True),n,seed,'',True,per_member=True)
    except InvalidRotation as exc:
        return dict(info,error=str(exc)[:180])
    require(old['trace']['particleCount']==19*n and old['n']==n,'external particle discrepancy')
    for i,x in enumerate(old['values']):
        require(sum(m['fieldValues'][i] for m in old['members'])==7200 and
                abs(sum(m['dpsValues'][i] for m in old['members'])-x)<.0001,'legacy attribution mismatch')
    if subjects:
        slots=[team['names'].index(k) for k in subjects]
        before=[sum(old['members'][s]['dpsValues'][i] for s in slots) for i in range(n)]
        after=[sum(source['personal'][s][i] for s in slots) for i in range(n)]
        info['subject']=contrast(before,after)
    leader=old['members'][0]
    before=old['values']
    diff=contrast(before,new)
    change=100*(fmean(new)/fmean(before)-1)
    previous=leader['dpsValues']
    relative=round(100*(fmean(personal)/fmean(previous)-1),5) if fmean(previous)>0 else None
    return dict(info,old=round(fmean(before),3),earlier=round(fmean(previous),3),
                oldfield=round(fmean(leader['fieldValues'])/60,2),
                qualified=valid_performance(old),identical=all(abs(x-y)<1e-6 for x,y in zip(new,before)),
                ownIdentical=all(abs(x-y)<1e-6 for x,y in zip(personal,previous)),
                change=round(change,5),ownChange=relative,delta=diff,own=contrast(previous,personal))


def decision(r,personal=False):
    if r.get('unavailable'):
        return '旧版未能执行'
    if 'error' in r:
        return '旧版未能执行'
    if r['ownIdentical' if personal else 'identical']:
        return '逐场相同'
    d=r['own' if personal else 'delta']
    return '提高' if d['delta']>d['half'] else '降低' if d['delta']<-d['half'] else '区间含零'


def public(row):
    """No internal exceptions, filenames, cache layout or hidden alternatives."""
    fields=('team','gold','n','seed','id','old','earlier','oldfield','qualified','identical',
            'change','mean','personal','field','delta','own','ownIdentical','ownChange')
    return dict({k:row[k] for k in fields if k in row},unavailable='error' in row)


def check_parent(pair,d,series=None):
    require(pair['team']==d['team'] and pair['gold']==d['gold']==4 and
            pair['seed']==d['scenes'][0]['seed'] and 2<=pair['n']<=d['n'] and
            pair['id']==fingerprint(d['script']),'wrong revision parent')
    if series:
        require(round(fmean(series['values'][:pair['n']]),3)==pair['mean'] and
                round(fmean(series['personal'][0][:pair['n']]),3)==pair['personal'],
                'different verification prefix')
    if pair['unavailable']:
        require('old' not in pair and 'delta' not in pair,'unexpected score for unsupported script')
        return
    for previous,current,change in (('old','mean','delta'),('earlier','personal','own')):
        effect=pair[change]
        require(abs(pair[current]-pair[previous]-effect['delta'])<.002 and effect['half']>=0
                and effect['mean']==pair[current],'invalid change')
    require(pair['old']>0 and abs((pair['mean']/pair['old']-1)*100-pair['change'])<.005,
            'wrong percentage')
    if 'ownChange' in pair and pair['earlier']>0:
        require(abs(pair['ownChange']*pair['earlier']/100-pair['own']['delta'])<
                .002+abs(pair['ownChange'])*.000005+pair['earlier']*.000000051,
                'wrong individual percentage')


def prepare(a,verified):
    require(verified['source']==digest(a.prepare),'unrelated lock')
    locked=read(a.prepare)
    require(not locked['bad'],'missing lock points')
    bench=Bench(a.binary)
    rows={}
    try:
        for key,t in locked['teams'].items():
            team=dict(id=public_id(key),names=t['names'])
            path=location(a.cache,key,4)
            if not path.is_file():
                point=read(location(a.source,key,4))
                save(path,measure(bench,team,point,a.n))
            d=read(path)
            require(d['team']==team['id'] and d['n']==a.n and d['gold']==4,'wrong comparison')
            rows[key]=public(d)
            if len(rows)%25==0:
                print(len(rows),'of',len(locked['teams']),flush=True)
    finally:
        bench.close()
    save(a.cache/'four.json.gz',dict(lock=verified['source'],engine=verified['engine'],
         overlay=a.sha256,n=a.n,rows=rows))
    print('finished',len(rows),'pairs',dict(Counter(decision(d) for d in rows.values())))


def report(index,results,out,n,focus,overlay):
    data=[]
    by_driver=defaultdict(list)
    table={t['id']:t for t in index['teams']}
    overall=Counter()
    all4=[]
    def name(k):
        return NAMES.get(k,index['catalog']['characters'][k]['name'])
    for d in results:
        t=table[d['team']]
        g=d['gold']
        k=t['names'][0]
        title=' / '.join(map(name,t['names']))
        status=decision(d)
        overall[status]+=1
        valid='error' not in d
        counts=d.get('delta',{})
        own=d.get('own',{})
        data.append([name(k),d['team'],title,g,'是' if rite(t['names']) else '否',status,
                     d.get('old',''),d['mean'],d.get('change',''),counts.get('delta',''),counts.get('half',''),
                     d.get('earlier',''),d['personal'],d.get('ownChange'),own.get('delta',''),own.get('half',''),
                     decision(d,personal=True),
                     d.get('oldfield',''),d['field'],('是' if d.get('qualified') else '否') if valid else '',
                     d['n'],d['seed'],d['id'],d.get('error',''),url(d['team'],g)])
        if g==4:
            by_driver[k].append(d)
            if valid:
                all4.append(d)
    write_csv(out/'revisions.csv',['主C','队伍ID','阵容','实投','新版满足小合仪组队条件','配对判定',
            'V1团队DPS','V3团队DPS','队伍变化%','队伍差值','队伍差95%半宽',
            'V1个人DPS','V3个人DPS','个人变化%','个人差值','个人差95%半宽','个人判定','V1站场秒','V3站场秒','V1达到站场条件',
            '计划场数','起始种子','脚本指纹','旧版异常','新版主案'],data)
    require(all4,'no supported four-gold cases')
    note=['# 现在的强队放回旧版会怎样','',
          '[每队精确配对结果](revisions.csv) · [反过来固定旧队的比较](../v3-v1-2026-12-28/README.md) · '
          '[技能倍率变化](../v3-v1-2026-12-28/changes.md)','',
          f'在每支队实投 4 金的新版主案上，取独立复测的前 {n} 个种子。'
          f'每位站场者的最低实投、12 金和最高实投另取该档新版最高队前 {focus} 个种子。'
          '保留等级、命座、武器、圣遗物、角色顺序、条件动作和敌方掉球，用旧版启玄实现复跑。'
          '差值为 V3 减 V1，按逐场差值计算 95% 半宽。两边实际出手次数可以不同。','',
          '本表回答的是新版搜到的配队和手法有多依赖这次调整。'
          '队伍是在新版挑选的，变化会受到选优方向影响。每队涉及多名角色和武器，不能把整队差值归到一人。'
          '未在旧版重新找最优解。旧版不能执行的方案单独注明，绝不以零分替代。','',
          f'4 金共 {len(table)} 队，{len(all4)} 队两版都能执行。'
          f'这些队伍的变化中位数为 {median(d["change"] for d in all4):+.2f}%。'
          '旧版即使站场条件改变也保留配对，合格情况见明细。','',
          '| '+ROLE+' | 可比 / 总队数 | 变化中位数 | 提高 | 降低 | 逐场相同 | 区间含零 | 新版最高队的 V1 → V3 |',
          '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for k in DRIVERS:
        rows=by_driver[k]
        valid=[d for d in rows if 'error' not in d]
        hist=Counter(decision(d) for d in valid)
        mid=f'{median(d["change"] for d in valid):+.2f}%' if valid else '—'
        top=max(rows,key=lambda d:next(p[1] for p in table[d['team']]['points'] if p[0]==4))
        text='旧版未能执行' if 'error' in top else (
            f'[{top["old"]:,.0f} → {top["mean"]:,.0f}]({url(top["team"],4)})')
        note.append(f'| {name(k)} | {len(valid)} / {len(rows)} | {mid} | {hist["提高"]} | '
                    f'{hist["降低"]} | {hist["逐场相同"]} | {hist["区间含零"]} | {text} |')
    note+=['','提高、降低以配对区间是否跨零判定，未校正多次比较。逐场差额都小于 0.000001 DPS 记为逐场相同。'
           '新版全量均值可能与这组指定场次的子样本略有不同。','',
           'V1 与 V3 共用本轮模拟器核心。'
           '按[同版对照构建脚本](../v3-v1-2026-12-28/build.py)指定的文件清单，将启玄相关改动切回 '
           '`df42eb44d`，其他修正保留。脚本来自 [scripts.zip](scripts.zip)，以 CSV 的起始种子和计划场数重跑。',
           '',f'- V1 模拟器 SHA-256 `{overlay}`',f'- V3 模拟器 SHA-256 `{index["meta"]["engine"]}`','']
    (out/'revisions.md').write_text('\n'.join(note),encoding='utf8')
    print('checked revisions',len(data),dict(overall),'four',len(all4),'median',median(d['change'] for d in all4))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('source','binary','cache'):
        ap.add_argument('--'+key,type=Path,required=True)
    for key in ('directory','manifest','out','prepare'):
        ap.add_argument('--'+key,type=Path)
    ap.add_argument('--n',type=int,default=96)
    ap.add_argument('--focus',type=int,default=128)
    ap.add_argument('--sha256',default=OVERLAY,help='SHA-256 of the matched overlay, if built on another platform')
    a=ap.parse_args()
    require(digest(a.binary)==a.sha256 and a.n>=2 and a.focus>=2,'wrong matched overlay or sample size')
    verified=read(a.source/'manifest.json')
    require(verified['engine']!=a.sha256,'wrong control')
    spec=dict(verification=verified,overlay=a.sha256,n=a.n,focus=a.focus)
    cache=a.cache/'spec.json'
    require(not cache.exists() or read(cache)==spec,'use a different cache')
    save(cache,spec)
    if a.prepare:
        prepare(a,verified)
        return
    require(a.manifest and a.out and a.directory,'required report paths')
    manifest=read(a.manifest)
    require(verified['source']==manifest['lock'] and verified['engine']==manifest['engine'],
            'wrong verification data')
    def load(suffix):
        path=a.directory/(PREFIX+suffix+'.js')
        require(digest(path)==manifest['files'][path.name],'changed point')
        return payload(path)
    idx=load('index')
    require(not idx['meta']['demo'] and tuple(idx['meta']['drivers'])==DRIVERS,'wrong cohort')
    bench=Bench(a.binary)
    jobs=[]
    try:
        for t,g,focus in selected(idx):
            key=t['names'][0]+'-'+t['id'][1:]
            path=location(a.cache,key,g)
            count=a.focus if focus else a.n
            if not path.is_file():
                point=read(location(a.source,key,g))
                save(path,measure(bench,t,point,count))
            d=read(path)
            if g==4 and 'revisions' in idx['meta']:
                require(t['revision']==public(d),'comparison differs from board')
            v=load(t['id']+'-'+str(g))
            require(d['team']==t['id'] and d['gold']==g and d['seed']==v['scenes'][0]['seed'] and
                    d['n']==count and d['id']==fingerprint(v['script']),'changed public script')
            jobs.append(d)
            if len(jobs)%25==0:
                print(len(jobs),'checked',flush=True)
    finally:
        bench.close()
    require(len(jobs)==len(idx['teams'])+3*len(DRIVERS),'missing version pair')
    report(idx,jobs,a.out,a.n,a.focus,a.sha256)


if __name__=='__main__':
    main()
