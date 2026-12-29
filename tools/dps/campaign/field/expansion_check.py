"""Paired holdouts for the two four-gold search extensions. No holdout feeds a race."""
import argparse
from collections import Counter
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile, ZIP_DEFLATED

from ..live.bench import Bench, InvalidRotation, stable_seed
from ..live.controls import contrast
from ..live.rules import Plan
from ..model import require
from .batch import digest
from .compare import performances
from .edition import DRIVERS, NAMES, VERSION
from .matched import paired_factors, swap
from .moves import render
from .personal import check_inputs
from .pool import Library, read
from .publish import public_id
from .qualify import load_points, rankval
from .race import fingerprint
from .report import ROLE, write_csv
from .swap_check import decision


def candidates(roots):
    chosen={}
    for (key,g),path in load_points(roots).items():
        if g!=4:
            continue
        d=read(path)
        require(key==d['key'] and g==d['gold'],'inconsistent 4-gold file')
        card=next((v for v in d['finalists'] if v['stable']),None)
        if card is not None:
            chosen[key]=(d['names'],card)
    return chosen


def nominate(before,after,drivers,*,origins=None,eligible=None,limit=4):
    """Select all comparisons before assigning new seeds."""
    def ranking(pool,k):
        return sorted((key for key,(names,_) in pool.items() if names[0]==k),
                      key=lambda key:(-rankval(pool[key][1]),key))
    if origins is None:
        require(after.keys()<=before.keys(),'new roster in the fixed-team comparison')
    else:
        require(after.keys()<=origins.keys() and not before.keys()&origins.keys(),'invalid substitution input')
    pairs=[]
    for driver in drivers:
        prev=ranking(before,driver)
        if eligible is not None:
            prev=[key for key in prev if key in eligible]
        new=ranking(after,driver)
        require(prev and new,'missing stable candidates for '+driver)
        if origins is None:
            require(len(new)==2,'expected two fixed teams')
            for pos,key in enumerate(sorted(new,key=prev.index),1):
                require(before[key][0]==after[key][0],'changed team')
                pairs.append((driver,pos,key,key,'固定队伍'))
        else:
            require(len(new)>=limit,'insufficient two-member candidates')
            for pos,key in enumerate(new[:limit],1):
                desc=origins[key]
                parent=desc['origin']
                require(parent in before and before[parent][0][0]==driver,'unknown origin')
                old=set(before[parent][0])
                names=set(after[key][0])
                require(names==set(desc['names']) and names-old==set(desc['added']) and
                        len(names-old)==len(old-names)==2 and old&names=={driver,desc['kept']},
                        'wrong pair or retained teammate')
                pairs.append((driver,pos,key,prev[0],'原先领先'))
                pairs.append((driver,pos,key,parent,'直接来源'))
    return pairs


def run(a):
    duo=a.jobs is not None
    tag='duo' if duo else 'joint'
    roots=[*a.origins,*a.baseline]
    meta=check_inputs([*roots,a.test],a.catalog)
    require(meta[0]['engine']==digest(a.binary) and 8<=a.n<=10000,'incompatible bench or sample size')
    require(meta[-1]['budget']==('duo' if duo else 'junction'),'wrong treatment')
    before=candidates(roots)
    after=candidates([a.test])
    if duo:
        require(meta[-1]['source']==digest(a.jobs),'wrong double-substitution manifest')
        origins=read(a.jobs)['teams']
    else:
        origins=None
        require(len(after)==meta[-1]['jobs'],'ineligible fixed team')
    eligible={key for key,g in load_points(a.baseline) if g==4}
    selected=nominate(before,after,DRIVERS,origins=origins,eligible=eligible)
    a.out.mkdir(parents=True,exist_ok=True)
    lib=Library(a.catalog)
    def title(names):
        return ' / '.join(NAMES.get(k,lib.chars[k]['name']) for k in names)
    cases=[]
    effects=[]
    factors=[]
    contrasts=[]
    table=[]
    verdicts=Counter()
    gains=[]
    measured={}
    with ZipFile(a.out/(tag+'-scripts.zip'),'w',compression=ZIP_DEFLATED,compresslevel=6) as archive:
        bench=Bench(a.binary)
        try:
            def evaluate(key,entries,kind,seed,override=None):
                names,v=entries[key]
                pool=lib.party(tuple(names))
                p=Plan.decode(v['plan']) if override is None else override
                pool.check(p,4)
                script=render(pool,p,a.n)
                hid=fingerprint(script)
                require((override is not None or hid==v['id']) and key==pool.team.key,'different plan on rerender')
                name=key+'-'+hid+'.gcsim'
                if name in measured:
                    require(measured[name]['seed']==seed,'wrong seed for duplicate')
                    return measured[name]
                try:
                    r=performances(bench,script,a.n,seed,personal_series=True)
                except InvalidRotation as exc:
                    if override is None:
                        raise
                    r=dict(valid=False,seed=seed,error=str(exc)[:180])
                archive.writestr(name,script)
                measured[name]=r
                cases.append([NAMES[names[0]],public_id(key),title(names),kind,v['mean'] if override is None else '',
                              r.get('team',''),r.get('half',''),r.get('personal',''),r.get('field',''),
                              '是' if r['valid'] else '否',a.n,seed,hid,name,r.get('error','')])
                return r
            for k,pos,key,base,label in selected:
                seed=stable_seed(VERSION,'holdout-'+tag,k,4,a.n)
                old=evaluate(base,before,'原案',seed)
                now=evaluate(key,after,'新案',seed)
                change=contrast(old['values'],now['values'])
                person=contrast(old['individual'],now['individual'])
                valid=old['valid'] and now['valid']
                verdict=decision(change) if valid else '资格不足'
                ratio=now['team']/old['team']-1
                squad=title(after[key][0])
                ref=title(before[base][0])
                if not duo:
                    pool=lib.party(tuple(after[key][0]))
                    plans=swap(pool,4,Plan.decode(before[base][1]['plan']),Plan.decode(after[key][1]['plan']))
                    axis,gear=[evaluate(key,before,t,seed,p) for p,t in zip(plans[1:3],('只改循环','只改配装'))]
                    tests=[old,axis,gear,now]
                    all_valid=all(r['valid'] for r in tests)
                    diff=[paired_factors(*(r.get(attr) for r in tests)) for attr in ('values','individual')]
                    flat=[v for measurements in diff for m in measurements for v in
                          ((m['delta'],m['half']) if m else ('',''))]
                    keys=[fingerprint(render(pool,p,a.n)) for p in plans]
                    factors.append([NAMES[k],public_id(key),squad,'是' if all_valid else '否',
                                    *[r.get('team','') for r in tests],*flat,*keys,a.n,seed])
                    def fmt(m):
                        return f"{m['delta']:+,.0f} ± {m['half']:,.0f}" if m else '—'
                    contrasts.append('| '+' | '.join([squad,*map(fmt,diff[0]),'是' if all_valid else '否'])+' |')
                effects.append([NAMES[k],pos,squad,label,ref,now['team'],old['team'],verdict,
                                change['delta'],change['half'],round(100*ratio,4),person['delta'],person['half'],
                                now['personal'],old['personal'],public_id(key),public_id(base),a.n,seed,
                                after[key][1]['id'],before[base][1]['id']])
                if label!='直接来源':
                    verdicts[verdict]+=1
                    if valid:
                        gains.append(ratio)
                if not duo or pos==1:
                    def diff(m):
                        return f"{m['delta']:+,.0f} ± {m['half']:,.0f}"
                    row=[NAMES[k],squad,*([label,ref] if duo else []),f"{old['team']:,.0f}",
                         f"{now['team']:,.0f}",diff(change),diff(person),verdict]
                    table.append('| '+' | '.join(row)+' |')
                    print(table[-1],flush=True)
        finally:
            bench.close()
    write_csv(a.out/(tag+'-cases.csv'),['主C','队伍ID','阵容','先测方案','初筛DPS','复测DPS','95%半宽',
              '个人DPS','站场秒','达标','复测场数','起始种子','脚本指纹','脚本路径','异常'],cases)
    write_csv(a.out/(tag+'.csv'),['主C','候选序号','新阵容','基准','原阵容','新团队DPS','原团队DPS','团队判定',
              '团队差值','团队差95%半宽','团队变化百分比','个人差值','个人差95%半宽','新个人DPS','原个人DPS',
              '新队伍ID','原队伍ID','复测场数','起始种子','新脚本指纹','原脚本指纹'],effects)
    title_line='同时替换两个队友' if duo else '同队联合调整配装和操作'
    note=('每位站场者从双换复选队中按搜索评分选前四支，分别对照原先领先队、构造候选时保留一位队友的直接来源队。'
          '原先领先队从早期固定队和单换复选队中选出。表内只列搜索第一候选，统计以全部四支各自对原先领先的差值计算。'
          '更换队友的同时也能重分命座和武器投入、调整配装和操作。' if duo else
          '每人选取两支早期领先队，固定四名成员与总投入，追加比较动作、装备、副词条和花费分配，'
          '再把能同时应用的改动组合起来实测。与追加搜索前的各队原案配对，搜索量不同。')
    require(gains,'no valid comparisons')
    head=['# 4 金'+title_line,'',
          f'[全部配对]({tag}.csv) · [实测与种子]({tag}-cases.csv) · [脚本]({tag}-scripts.zip)','',
          note+'每位站场者使用同一批独立种子，复测结果不回流。相同脚本只测一次。'
          f'共 {len(cases)} 套脚本，每套 {a.n} 场，合计 {len(cases)*a.n:,} 场。','',
          f'两边都达标的 {len(gains)} 对中，团队 DPS 的相对变化按队等权平均为 {fmean(gains):+.2%}。'
          f'提高 {verdicts["提高"]} 对，降低 {verdicts["降低"]} 对，区间含零 {verdicts["区间含零"]} 对，'
          f'另有 {verdicts["资格不足"]} 对复测资格不足。','',
          f'| {ROLE} | 新阵容 | '+('基准 | 原阵容 | ' if duo else '')+'原团队 | 新团队 | 团队差 | 个人差 | 团队判定 |',
          '| --- | --- | '+('--- | --- | ' if duo else '')+'---: | ---: | ---: | ---: | --- |',*table,'',
          '差值为新减原，± 表示配对差的约 95% 半宽，未校正多重比较。测试只比较这一步新增的候选。'
          '后续搜索可以继续换装和修改循环，最终成绩见[主报告](README.md)。','']
    if not duo:
        variants=['原案','只改循环','只改配装','新案']
        write_csv(a.out/'joint-factors.csv',['主C','队伍ID','阵容','四案均达标',
                  *[v+'团队DPS' for v in variants],
                  *[c+v+h for c in ('团队','个人') for v in [*variants[1:],'交互项'] for h in ('差值','95%半宽')],
                  *[v+'脚本指纹' for v in variants],'复测场数','起始种子'],factors)
        head.extend(['## 只改配装或只改循环能提高多少','',
                     '[团队与个人的分项对照](joint-factors.csv)用同一批种子补测两种交叉搭配。'
                     '循环包括出场顺序、时长和动作，按实际命座重新生成。配装包括命座、等级、武器、圣遗物和副词条。'
                     '各项均与原案比较，交互项为同时调整的收益减去两个单项的收益。'
                     '同一脚本在明细中只出现一次，可按指纹查找。仅在四案均达标时解读分项。','',
                     '| 阵容 | 只改循环 | 只改配装 | 一起改 | 交互项 | 四案均达标 |',
                     '| --- | ---: | ---: | ---: | ---: | --- |',*contrasts,''])
    (a.out/(tag+'.md')).write_text('\n'.join(head),encoding='utf8')
    print('finished',tag,len(cases),len(effects),len(cases)*a.n,dict(verdicts),fmean(gains))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,nargs='+',required=True)
    for option in ('test','catalog','binary','out'):
        p.add_argument('--'+option,type=Path,required=True)
    p.add_argument('--jobs',type=Path)
    p.add_argument('--origins',type=Path,nargs='*',default=[])
    p.add_argument('--n',type=int,default=128)
    run(p.parse_args())
