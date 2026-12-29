"""Matched same-roster and same-cost checks after final team selection.

The old free-C1 plans may have nominated new builds, but none of the results
from this module are visible to the search. Rerun each 2 x 2 crossover on a
fresh shared seed, without changing the order of character declarations.
"""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import fmean,median
from zipfile import ZipFile,ZIP_DEFLATED

from ..live.bench import Bench,InvalidRotation,stable_seed
from ..live.controls import contrast
from ..live.roster import BY_KEY
from ..live.rules import Plan
from ..model import require
from .batch import digest
from .compare import performances
from .edition import NAMES,QIXUAN,VERSION
from .heritage import archive
from .moves import render
from .pool import Library,read
from .publish import PREFIX,public_id
from .race import fingerprint
from .release import payload
from .report import write_csv,url

ORDER=('原配装与原循环','只换循环','只换配装','同队重搜','本轮同金最高队')


def swap(pool,g,old,new):
    """Swap whole rotations and re-evaluate all conditional branches."""
    rows=[old,old._replace(rotation=new.rotation),new._replace(rotation=old.rotation),new]
    for p in rows:
        pool.check(p,g)
    return rows


def paired_factors(before,axis,gear,current):
    """Measure interaction on individual paired draws."""
    out=[]
    for o in (axis,gear,current):
        require(not o or len(before)==len(o),'missing common draws')
        out.append(contrast(before,o) if o else None)
    if axis and gear:
        combined=[a+b-v for v,a,b in zip(before,axis,gear)]
        out.append(contrast(combined,current))
    else:
        out.append(None)
    return out


def contrast_all(samples):
    require(len(samples)==5,'need both factors and a roster comparison')
    before,axis,gear,current,winner=samples
    require(not winner or len(before)==len(winner),'missing common draws')
    result=paired_factors(before,axis,gear,current)
    result.insert(3,contrast(before,winner) if winner else None)
    return result


def run_cases(executor,benches,cases,count,seed,totals):
    """Each worker owns one simulator pipe. Repeated scripts share a draw."""
    def run_group(bench,configs):
        results={}
        for cfg in configs:
            try:
                results[cfg]=performances(bench,cfg,count,seed)
            except InvalidRotation as exc:
                require(cfg not in (cases[0],cases[3],cases[4]),'failed published action '+str(exc))
                results[cfg]=None
        return results

    unique=list(dict.fromkeys(cases))
    futures=[executor.submit(run_group,bench,unique[i::len(benches)]) for i,bench in enumerate(benches)
             if i<len(unique)]
    outcomes={}
    for future in futures:
        outcomes.update(future.result())
    for value in outcomes.values():
        if value is None:
            totals.update(failed=1)
        else:
            totals.update(samples=count,measured=1)
    return [outcomes[cfg] for cfg in cases]


def run(directory,manifest,lock,catalog,histories,binary,out,n,small,workers=1):
    require(QIXUAN and 4<=small<=n<=10000,'select the expanded cohort and sample count')
    require(1<=workers<=len(ORDER),'one to five simulators per comparison')
    seal=read(manifest)
    require(seal['engine']==digest(binary) and seal['lock']==digest(lock)
            and seal['catalog']==digest(catalog),'wrong released files')
    def load(stem):
        f=directory/(PREFIX+stem+'.js')
        require(digest(f)==seal['files'][f.name],'changed point '+f.name)
        return payload(f)
    idx=load('index')
    require(idx['meta']['demo'] is False and idx['meta']['lock']==seal['lock'],'unverified index')
    lib=Library(catalog)
    locked={(j['key'],j['gold']):j for j in read(lock)['jobs']}
    originals={}
    titles={}
    for source in histories:
        doc=read(source)
        converted=archive(lib,doc)
        require(not set(originals)&converted.keys(),'overlapping histories')
        originals.update(converted)
        for tag,points in doc['plans'].items():
            if not points:
                continue
            t=BY_KEY[tag]
            party=lib.party((t.names[0],*sorted(t.names[1:])))
            require(party.team.key not in titles,'ambiguous old team')
            titles[party.team.key]=t
    leaders={}
    for team in idx['teams']:
        for g,val,*_ in team['points']:
            key=team['names'][0],g
            if key not in leaders or leaders[key][0]<val:
                leaders[key]=(val,team)
    out.mkdir(parents=True,exist_ok=True)
    totals=Counter()
    summary=[]
    scripts=[]
    stats=defaultdict(list)
    benches=[Bench(binary) for _ in range(workers)]
    executor=ThreadPoolExecutor(max_workers=workers)
    try:
        with ZipFile(out/'matched-scripts.zip','w',compression=ZIP_DEFLATED,compresslevel=6) as z:
            for key,t in sorted(titles.items()):
                driver=t.names[0]
                if driver=='danica':
                    # Those old trials override Mitya's and Valeriy's particle
                    # counts. Only use them as search hints in the main run.
                    continue
                pool=lib.party((driver,*sorted(t.names[1:])))
                name=NAMES[driver]
                for g in (4,12,pool.high):
                    old=originals[key,g]
                    new=Plan.decode(locked[key,g]['plans'][0])
                    count=n if g==4 else small
                    token=public_id(key)
                    cases=[render(pool,p,count) for p in swap(pool,g,old,new)]
                    same=load(f'{token}-{g}')
                    require(same['script']==render(pool,new,same['n']),'wrong same-team lock')
                    _,best=leaders[driver,g]
                    winner=load(f'{best["id"]}-{g}')
                    cases.append(render(lib.party(tuple(best['names'])),Plan.decode(
                        locked[driver+'-'+best['id'][1:],g]['plans'][0]),count))
                    require(fingerprint(winner['script'])==fingerprint(cases[-1]),'different winning script')
                    seed=stable_seed(VERSION,'matched-v3',key,g)
                    trials=run_cases(executor,benches,cases,count,seed,totals)
                    delta=contrast_all([v['values'] if v else None for v in trials])
                    base,_,_,current,winning=trials
                    for j,(cfg,val) in enumerate(zip(cases,trials)):
                        path=f'{t.key}/{g:02d}-{j}.gcsim'
                        z.writestr(path,cfg)
                        scripts.append([t.title,name,g,ORDER[j],token if j<4 else best['id'],
                                        *([val['team'],val['personal'],val['field'],val['half'],
                                           '是' if val['valid'] else '否'] if val else ['','','','','未执行']),
                                        count if val else 0,seed,fingerprint(cfg),path])
                    relative=100*fmean([v-u for u,v in zip(base['values'],current['values'])])/fmean(base['values'])
                    total=delta[2]
                    decision='提高' if total['delta']>total['half'] else ('降低' if total['delta']<-total['half'] else '区间含零')
                    summary.append([t.title,name,g,base['team'],current['team'],winning['team'],
                                    round(relative,4),decision,*[v[k] if v else '' for v in delta for k in ('delta','half')],
                                    count,seed,url(token,g),url(best['id'],g)])
                    level='4 金' if g==4 else '12 金' if g==12 else '各队满配'
                    stats[level].append((relative,decision,base['valid'],delta))
                    if g==4:
                        stats['4 金 · '+name].append((relative,decision,base['valid'],delta))
                    totals.update(points=1)
                print(t.key,dict(totals),flush=True)
    finally:
        executor.shutdown()
        for bench in benches:
            bench.close()
    write_csv(out/'matched.csv',['原看板队名','站场','实投','原配装原循环DPS','同队重搜DPS','同金榜首DPS',
            '同队变化%','配对判定',*[a+b for a in ('只换循环','只换配装','同队重搜','同金榜首','交互项') for b in ('差值','95%半宽')],
            '每方案场数','起始种子','同队新主案','本轮同金榜首'],summary)
    write_csv(out/'matched-cases.csv',['原看板队名','站场','实投','方案','当前队伍ID','队伍DPS','站场个人DPS','站场秒',
            '队伍95%半宽','符合站场条件','场数','起始种子','脚本指纹','脚本路径'],scripts)
    body=['# 换配装、改循环和重新选队的收益','',
          f'把旧看板的 {len(stats["4 金"])} 队放回 7.3.52，在相同实投下复算。同队变化以原配装、原循环为基准。'
          '这里比较的是重新搜索的收益，技能改版的影响另见[版本对照](../v3-v1-2026-12-28/README.md)。','',
          '| 档位或站场角色 | 队数 | 同队变化中位数 | 提高 | 降低 | 区间含零 | 只换循环的差值中位数 | 只换配装的差值中位数 |',
          '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for level in ['4 金','12 金','各队满配',*sorted(v for v in stats if v.startswith('4 金 · '))]:
        rows=stats[level]
        decisions=Counter(v[1] for v in rows)
        def change(i):
            entries=[v[3][i]['delta'] for v in rows if v[3][i]]
            return f'{median(entries):+,.0f}' if entries else '—'
        body.append(f'| {level} | {len(rows)} | {median(r[0] for r in rows):+.2f}% | {decisions["提高"]} | '
                    f'{decisions["降低"]} | {decisions["区间含零"]} | {change(0)} | {change(1)} |')
    body+=['','[按原阵容查看差值](matched.csv) · [各案伤害与站场](matched-cases.csv) · [所有复跑脚本](matched-scripts.zip)','',
           f'4 金每案 {n} 场，其余每案 {small} 场。使用独立于排行榜的配对种子，共跑 {totals["samples"]:,} 场。'
           '同组相同脚本只算一次。旧配装和新配装含四人的命座、等级、武器、圣遗物。交换循环时保留当前配装，按实际命座重建条件动作。'
           '原队和新队的声明顺序统一为站场者在前、其余角色按内部名称排序。旧轴在新引擎上复现，不能用来还原旧版 DPS。','',
           '同队差值扣除单换循环和单换配装的差值为交互项，逐场计算。表里两项分别取中位数，不能相加推算总提升。'
           '提高和降低按同队变化的配对 95% 区间判断，未做多重比较校正。各队满配使用各自金数。'
           '榜首取公开看板在同站场角色、同实投下的最高主案，另行复跑后不重排。','',
           f'在 {len(summary)} 个原队档位中，{sum(not r[2] for k in ("4 金","12 金","各队满配") for r in stats[k])} 个旧案不满足本轮站场条件，仍保留作对照。'
           f'交叉试验中有 {totals["failed"]} 个脚本未能执行，在表中留空。达妮卡旧队改写过米提亚和瓦列里产球，本表排除这两队。','']
    (out/'matched.md').write_text('\n'.join(body),encoding='utf8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('directory','manifest','lock','catalog','binary','out'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--histories',nargs='+',type=Path,required=True)
    p.add_argument('--n',type=int,default=512)
    p.add_argument('--small',type=int,default=192)
    p.add_argument('--workers',type=int,default=1)
    run(**vars(p.parse_args()))
