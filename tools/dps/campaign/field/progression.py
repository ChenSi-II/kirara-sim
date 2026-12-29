"""Paired, post-lock comparison of the same finalists at different search depths."""
import argparse
from pathlib import Path

from ..live.bench import Bench,stable_seed
from ..live.controls import contrast
from ..live.rules import Plan
from ..model import require
from .batch import digest,location
from .compare import performances
from .moves import render
from .pool import Library,VERSION,read
from .publish import public_id
from .race import fingerprint
from .report import url,write_csv
from .sensitivity import selected
from .validate import rotation


def checkpoint(pool,g,root):
    row=read(location(root,pool.team.key,g))
    require(tuple(row['names'])==pool.team.names and row['gold']==g and 'heats' in row,
            'not a checkpoint for this roster')
    winner=row['finalists'][0]
    plan=Plan.decode(winner['plan'])
    pool.check(plan,g)
    require(fingerprint(render(pool,plan,1))==winner['id'],'checkpoint script changed')
    return plan


def trials(pool,g,source,latest):
    """Use recipient constellations for all conditional action blocks."""
    steps={'入围':source[0],'升序':source[1],'降序':source[2],'装备':source[3],'定案':latest,
           '入围配装和定案循环':source[0]._replace(rotation=latest.rotation),
           '定案配装和入围循环':latest._replace(rotation=source[0].rotation)}
    for p in steps.values():
        pool.check(p,g)
    return steps


def report(directory,manifest,binary,out,catalog,lock,stages,n):
    sealed=read(manifest)
    require(sealed['engine']==digest(binary) and sealed['catalog']==digest(catalog)
            and sealed['lock']==digest(lock),'incompatible release inputs')
    require(len(stages)==len(set(stages))==4 and 2<=n<=10000,'bad stage count or sample count')
    for path in stages:
        info=read(path/'manifest.json')
        require(info['engine']==sealed['engine'] and info['catalog']==sealed['catalog']
                and info['version']==VERSION,'wrong search input')
    lib=Library(catalog)
    locked={(public_id(j['key']),j['gold']):j for j in read(lock)['jobs']}
    out.mkdir(exist_ok=True,parents=True)
    bench=Bench(binary)
    lines=['# 定向优化后各阶段的同队对照','',
           '从锁定后通过独立复测的主案中，选取每位主 C 在 1、4、12、48 金的队伍第一。'
           '回看相同队伍、相同金档在入围后统一复选、升序、降序、装备搜索和最后定案时的方案。'
           f'每个不同脚本在另一组 {n:,} 个种子上重跑。每行共用种子，所有结果都保留，不据此改榜。'
           '单位为万 DPS。星号表示这一对照未通过主 C 条件。','',
           '| 主 C | 实投 | 入围 | 升序 | 降序 | 装备 | 定案 | 定案比入围 | 固定定案配装的循环收益 |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    rows=[]
    count=0
    try:
        for k,g,title,d in selected(directory,sealed,(1,4,12,48)):
            pool=lib.party(tuple(m['name'] for m in d['members']))
            job=locked[d['team'],g]
            final=Plan.decode(job['plans'][0])
            require(job['key']==pool.team.key and render(pool,final,d['n'])==d['script'],'lock mismatch')
            source=[checkpoint(pool,g,root) for root in stages]
            seed=stable_seed(VERSION,'depth-effect',pool.team.key,g)
            cases=trials(pool,g,source,final)
            scores={}
            results={}
            for case,p in cases.items():
                s=render(pool,p,n)
                if s not in scores:
                    scores[s]=performances(bench,s,n,seed)
                    count+=n
                results[case]=scores[s]
                r=results[case]
                delta=contrast(results['入围']['values'],r['values'])
                note,support=rotation(pool,p)
                cycle=' / '.join([note['field'],*(x['label'] for x in support)])
                rows.append([title,g,case,r['team'],r['half'],r['personal'],r['field'],
                             delta['delta'],delta['half'],'是' if r['valid'] else '否',n,seed,
                             fingerprint(s),cycle,','.join(map(str,p.rotation)),url(d['team'],g)])
            def cell(row):
                return f'{row["team"]/1e4:.2f}'+('' if row['valid'] else ' *')
            def change(before):
                ref=results[before]
                delta=contrast(ref['values'],results['定案']['values'])
                mark='' if ref['valid'] and results['定案']['valid'] else ' *'
                return f'{delta["delta"]/1e4:+.2f} ± {delta["half"]/1e4:.2f}{mark}'
            fields=[cell(results[tag]) for tag in ('入围','升序','降序','装备','定案')]
            lines.append('| '+' | '.join([f'[{title.split(" / ")[0]}]({url(d["team"],g)})',str(g),
                         *fields,change('入围'),change('定案配装和入围循环')])+' |')
            print(k,g,len(scores),count,flush=True)
    finally:
        bench.close()
    lines+=['','差值为配对均值 ± 95% 区间半宽。最后一列固定定案配装，计算定案循环减去入围循环。'
            '循环包括全队顺序、等待和条件动作，按使用该配装时的命座解释。两组配装和循环可能有交互，差值不能直接相加。'
            '每轮有筛选噪声，后期方案可能回退。结论仅针对最后入选的这些队伍。','',
            f'[明细与反向交叉对照](progression.csv)包含各阶段个人 DPS、站场、脚本标识与种子。'
            f'相同脚本复用同组结果，共额外运行 {count:,} 场，未计入看板统计。','']
    write_csv(out/'progression.csv',['阵容','实投','阶段','队伍DPS','95%半宽','个人DPS','站场秒',
        '比入围差值','差值95%半宽','符合主C','样本数','种子','脚本ID','动作概述','循环参数','定案链接'],rows)
    (out/'progression.md').write_text('\n'.join(lines),encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('directory','manifest','binary','out','catalog','lock'):
        ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--stages',type=Path,nargs=4,required=True)
    ap.add_argument('--n',type=int,default=512)
    report(**vars(ap.parse_args()))
