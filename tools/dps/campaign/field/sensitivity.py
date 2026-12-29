"""Post-release paired tests. These are never an input to the search or the rankings."""
import argparse
from pathlib import Path
import math
import re
from statistics import fmean, stdev

from ..live.bench import Bench, stable_seed
from ..live.controls import contrast
from ..live.rules import ENERGY
from ..model import require
from .batch import digest
from .edition import prices,QIXUAN
from .pool import DRIVERS, VERSION, read
from .publish import DIRECT, PREFIX
from .release import payload
from .report import url, write_csv

SCENES=((120,True),(120,False),(180,True),(180,False))


def scenario(script,n,seconds,drops):
    """Change only duration, repetition count and the external neutral particles."""
    head,sep,body=script.partition('\n')
    require(sep and re.fullmatch(r'options iteration=\d+ duration=120 swap_delay=12 hitlag=true;',head),
            'unknown source scenario')
    line=ENERGY+'\n'
    require(body.count(line)==1 and body.startswith('target lvl=100 resist=0.1;\n'+line),
            'unexpected particle supply')
    if not drops:
        body=body.replace(line,'')
    return f'options iteration={n} duration={seconds} swap_delay=12 hitlag=true;\n'+body


def measure(bench,script,n,seed):
    require(2<=n<=10000,'invalid sample count')
    outcomes={}
    for seconds,drops in SCENES:
        config=scenario(script,n,seconds,drops)
        r=bench.run(config,n,seed,'',True,per_member=True)
        expected=list(range(361,seconds*60,360)) if drops else []
        require((r['trace']['drops'] or [])==expected and r['trace']['particleCount']==len(expected)*n,
                'external particle discrepancy')
        m=r['members']
        require(len(m)==4 and len(r['values'])==n,'missing sensitivity samples')
        for i,x in enumerate(r['values']):
            require(abs(sum(v['dpsValues'][i] for v in m)-x)<.0001,'team damage discrepancy')
            require(sum(v['fieldValues'][i] for v in m)==seconds*60,'field frame discrepancy')
        personal=m[0]['dpsValues']
        outcomes[seconds,drops]=dict(mean=r['mean'],half=1.96*r['sd']/math.sqrt(n),
            personal=fmean(personal),phalf=1.96*stdev(personal)/math.sqrt(n),
            field=m[0]['fieldFrames']/n/60,bursts=[round(v['bursts']/n,3) for v in m],
            skills=[round(v['skills']/n,3) for v in m],particles=len(expected),values=r['values'])
    ref=outcomes[SCENES[0]]
    for outcome in outcomes.values():
        delta=contrast(ref['values'],outcome['values'])
        outcome.update(change=100*(outcome['mean']/ref['mean']-1),delta=delta['delta'],dhalf=delta['half'])
    for outcome in outcomes.values():
        del outcome['values']
    return outcomes


def selected(directory,sealed,levels):
    """Only read the published configuration. Never reseat a leader on new scores."""
    def get(suffix):
        f=directory/(PREFIX+suffix+'.js')
        require(digest(f)==sealed['files'][f.name],'unsealed data '+f.name)
        return payload(f)
    index=get('index')
    require(index['meta']['engine']==sealed['engine'] and not index['meta']['demo'] and
            index['meta']['lock']==sealed['lock'],'unverified index')
    for k in DRIVERS:
        for g in dict.fromkeys(prices(k)[-1] if n==48 else n for n in levels):
            if g not in prices(k):
                continue
            pairs=[(point[1],t) for t in index['teams'] if t['names'][0]==k
                   for point in t['points'] if point[0]==g]
            mean,team=max(pairs,key=lambda pair:pair[0])
            d=get(f'{team["id"]}-{g}')
            require(d['mean']==mean and d['gold']==g and d['team']==team['id'] and
                    [m['name'] for m in d['members']]==team['names'],'wrong locked winner')
            names=' / '.join(DIRECT.get(a,index['catalog']['characters'][a]['name']) for a in team['names'])
            yield k,g,names,d


def report(directory,manifest,binary,out,n,levels):
    sealed=read(manifest)
    require(sealed['engine']==digest(binary),'different engine')
    out.mkdir(exist_ok=True,parents=True)
    bench=Bench(binary)
    rows=[]
    overview=[]
    try:
        for k,g,names,d in selected(directory,sealed,levels):
            name=DIRECT[k]
            link=url(d['team'],g)
            seed=stable_seed(VERSION,'sensitivity',d['team'],g)
            results=measure(bench,d['script'],n,seed)
            for (sec,drops),r in results.items():
                rows.append([name,g,names,d['team'],sec,r['particles'],n,seed,
                             *[round(r[v],3) for v in ('mean','half','personal','phalf','field','change',
                                                       'delta','dhalf')],*r['skills'],*r['bursts'],link])
            if g==4:
                def cell(r,change=True):
                    return f'{r["mean"]/10000:.2f}' + (f'（{r["change"]:+.1f}%）' if change else '')
                overview.append(f'| [{name}]({link}) | '+ ' | '.join(
                    cell(r,key!=SCENES[0]) for key,r in results.items())+' |')
            print(k,g,d['team'],*[round(r['mean']) for r in results.values()],flush=True)
    finally:
        bench.close()
    write_csv(out/'sensitivity.csv',['主C','实投','阵容','队伍ID','时长秒','外部无元素微粒','样本数','起始种子',
        '队伍DPS','队伍95%半宽','主C个人DPS','主C个人95%半宽','站场秒','相对120秒有球变化%',
        '与120秒有球配对差','差值95%半宽','战技1','战技2','战技3','战技4','爆发1','爆发2','爆发3','爆发4',
        '原榜链接'],rows)
    lines=['# 掉球与时长对同一套循环的影响','',
           f'取已发布的 {"、".join(map(str,levels))} 金各主 C 团队最高主案，固定阵容、练度和脚本，各场景使用同一组新的 {n:,} 个种子。'
           f'合计 {n*len(rows):,} 场，独立于正榜。无外部掉球仅移除每 6 秒 1 颗的无元素微粒，保留角色和装备的产球、回能。'
           '各场景都从满能量开局，开局收益与最后一轮截断都会随时长变化。','',
           '[逐档对照](sensitivity.csv)包含队伍与主 C 个人 DPS、各人施放技能次数、站场和配对差的 95% 抽样区间半宽。'
           '表内比较统一以本组 120 秒有球场为基准。不同场景未另行优化，也不用于改动正榜。','']
    if overview:
        lines+=['## 4 金团队输出','',
            '单位为万 DPS。括号内是相对本次 120 秒有球基准的变化。','',
            '| 主 C | 120 秒 19 球 | 120 秒无外部球 | 180 秒 29 球 | 180 秒无外部球 |',
            '| --- | ---: | ---: | ---: | ---: |',*overview,'']
    (out/'sensitivity.md').write_text('\n'.join(lines).replace('主 C','站场角色' if QIXUAN else '主 C'),encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('directory','manifest','binary','out'):
        ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--n',type=int,default=512)
    ap.add_argument('--levels',type=lambda x:list(map(int,x.split(','))),default=[1,4,12,48])
    args=ap.parse_args()
    require(len(set(args.levels))==len(args.levels) and all(int(not QIXUAN)<=g<=48 for g in args.levels),'bad prices')
    report(**vars(args))
