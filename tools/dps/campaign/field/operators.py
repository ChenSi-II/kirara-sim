"""Paired, same-budget search diagnostics, outside the publication ranking."""
import argparse
from collections import Counter
import csv
from pathlib import Path
from statistics import median,fmean
from shutil import copyfile

from ..model import require
from .edition import DRIVERS,NAMES,QIXUAN
from .pool import read


def report(source,out):
    info=read(source/'operators.json')
    spec=read(source/'conditions.json')
    require(spec['input']['preview']=='7.3.52' and spec['n']>1,'unknown operator benchmark')
    data=[read(f) for f in sorted((source/'paired').glob('*/*.json.gz'))]
    require(len(data)==info['n'] and {r['driver'] for r in data}==set(DRIVERS)
            and all(r['roster'][0]==r['driver'] and r['gold']==4 for r in data),'incomplete benchmark')
    comparable=[v for v in data if v['old'] and v['new']]
    require(len(comparable)==info['comparable'] and len({v['probes'] for v in data})==1,
            'inconsistent comparison')
    with (source/'operators.csv').open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
        require(len(rows)==len(data) and {int(x['种子']) for x in rows}=={v['seed'] for v in data},
                'missing comparison seed')
    out.mkdir(parents=True,exist_ok=True)
    for name in ('operators.csv','operators.json'):
        copyfile(source/name,out/name)
    def score(line):
        values=[x['ratio']*100 for x in line]
        if not values:
            return ['0',*['—']*6]
        gain=sum(r['delta']>r['half'] for r in line)
        loss=sum(r['delta']<-r['half'] for r in line)
        return [str(len(line)),f'{fmean(values):+.3f}%',f'{median(values):+.3f}%',str(gain),str(loss),
                str(len(line)-gain-loss),str(sum(x['same'] for x in line))]
    name='站场队' if QIXUAN else '主 C 队'
    trials=data[0]['probes']
    prices=Counter(r['driver'] for r in data)
    lines=['# 同一队伍与候选预算，搜索方式改变了多少 DPS','',
           f'用 {len(data)} 支 4 金{name}比较改动前后的短程搜索。每个队伍两边各有 {trials} 个有效初筛候选。'
           '同一队沿用相同的初始配置和随机数种子，各轮复选的场数一致。旧方法先集中调整连招，新方法在同一轮穿插调整出场次序、命座与武器投入、装备、充能和操作。'
           '对于同一起点中已试过的两项改动，若互不占用相同部位或操作参数，也会尝试把它们合起来再模拟。','',
           f'两边分别确定首选后，另用共同的新种子各跑 {spec["n"]} 场。平均数和中位数按队计算相对变化，每队权重相同。'
           '提高、降低按该队配对差值的 95% 抽样区间判断，未做多重比较校正。相同脚本计入区间含零。','',
           '| 站场角色 | 可比队数 | 平均变化 | 变化中位数 | 提高 | 降低 | 区间含零 | 相同脚本 |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for k in [None,*DRIVERS]:
        values=[v for v in comparable if k is None or v['driver']==k]
        lines.append('| '+(NAMES[k] if k else '全部')+' | '+' | '.join(score(values))+' |')
    lines+=['',f'原方法和新方法分别有 {info["valid_before"]}、{info["valid_after"]} 支队伍满足复测条件。'
            f'两者都达标的队伍才进入上表。按队伍之间的样本标准差估计，平均变化的 95% 半宽约为 {info["half"]:.3f} 个百分点。'
            '这些队伍共用部分角色和初始方案，结果只反映当前候选集的一次运行。','',
            f'原方法共跑 {info["before"]:,} 场，新方法共跑 {info["after"]:,} 场。保留方案和去重可能影响复选人数。'
            f'配对核验另跑 {info["additional"]:,} 场。相同脚本共用结果。'
            +('原方法复用 96 队首轮结果，仅该首轮计入搜索统计。' if QIXUAN else
              '原方法的首轮结果用于逐位换队友，只计入这轮的搜索场数。')
            +'这组种子没有用于选择发布方案。','',
            '[逐队得分、差值、区间与种子](operators.csv) · [统计摘要](operators.json)','']
    (out/'operators.md').write_text('\n'.join(lines),encoding='utf8')
    print('compared',dict(prices),score(comparable),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',required=True,type=Path)
    ap.add_argument('--out',required=True,type=Path)
    report(**vars(ap.parse_args()))
