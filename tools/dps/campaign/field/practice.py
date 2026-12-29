"""Give players real openings and test the sensitivity to slower swaps.

Use the published scripts unmodified outside the one explicit delay change.
The stress cases do not participate in selection, or change any other input.
"""
from itertools import groupby
from pathlib import Path
import argparse
import re

from ..live.bench import Bench, InvalidRotation, stable_seed
from ..live.controls import contrast
from ..model import require
from .batch import digest
from .compare import performances
from .pool import VERSION, read
from .publish import DIRECT, PREFIX
from .release import payload
from .report import STAT, ROLE, url, write_csv
from .edition import QIXUAN
from .sensitivity import selected

SWAP=(12,13,15,18,24)
ACTION={'attack':'A','charge':'Z','skill':'E','hold':'长 E','burst':'Q','dash':'闪避',
        'jump':'跳跃','aim':'瞄准','high_plunge':'高空下落','low_plunge':'低空下落'}


def cases(s,pause):
    """Treat swap latency and the authored delay as independent changes."""
    require(isinstance(pause,int) and 0<=pause<=120,'invalid delay')
    require(re.findall(r'\bdelay\((\d+)\);',s)==([str(pause)] if pause else []),'unexpected delay')
    for swap in SWAP:
        yield swap,pause,s
    if pause:
        for delta in (-3,-1,1,3):
            new=pause+delta
            if 0<=new<=120:
                line=f'delay({new});' if new else ''
                yield 12,new,s.replace(f'delay({pause});',line,1)


def visits(events,names):
    """Use observed inputs, including conditional attacks and missing Q casts."""
    for seat,group in groupby(events,key=lambda e:e[1]):
        block=list(group)
        words=[]
        for code,run in groupby(block,key=lambda e:e[2]):
            word=ACTION.get(code,code)
            n=sum(1 for _ in run)
            words.append(word if n==1 else f'{n}A' if word=='A' else f'{word}×{n}')
        yield block[0][0],names[seat],' → '.join(words)


def details(k,d,names,catalog):
    main=d['scenes'][0]['members'][0]
    doc=[f'## {DIRECT[k]}','',
         f'[打开 4 金队伍看板]({url(d["team"],4)}) · [完整脚本](scripts/{k}-4.gcsim)','',
         f'团队 {d["mean"]/1e4:.2f} 万，个人 {main["dps"]/1e4:.2f} 万，占比 {main["dps"]/d["mean"]:.1%}。'
         f'主 C 平均站场 {main["field"]:.1f} 秒。','',
         '| 成员 | 武器 | 套装 | 沙 / 杯 / 冠 | 120 秒 E / Q 次数 |',
         '| --- | --- | --- | --- | ---: |']
    for name,b,stats in zip(names,d['members'],d['scenes'][0]['members']):
        wep=catalog['weapons'][b['weapon']]['name']
        art=catalog['sets'][b['set']]
        mains=' / '.join(STAT.get(x,x) for x in b['mains'])
        doc.append(f'| {name} C{b["cons"]} | {wep} R{b["refine"]} | {art} | {mains} '
                   f'| {stats["skill"]:.2f} / {stats["burst"]:.2f} |')
    doc.extend(['',d['rotation']['field'],'',
                '| 起手帧 | 秒 | 出场 | 这一段实际打出的动作 |','| ---: | ---: | --- | --- |'])
    for frame,name,words in visits(d['trace']['events'],names):
        doc.append(f'| {frame} | {frame/60:.2f} | {name} | {words} |')
    return doc


def report(directory,manifest,binary,out,n):
    sealed=read(manifest)
    require(sealed['engine']==digest(binary) and 2<=n<=10000,'wrong engine or count')
    index=directory/(PREFIX+'index.js')
    require(digest(index)==sealed['files'][index.name],'unsealed index')
    catalog=payload(index)['catalog']
    out.mkdir(exist_ok=True,parents=True)
    lines=['# 4 金队的实际起手和切人延迟','',
           '每人取逐金榜实投 4 金团队 DPS 最高的主案。动作表按独立复测第一场的前 35 秒整理，'
           '按输入时刻计帧，每秒 60 帧。最后一段可能截断。A、Z、E、Q 分别表示普攻、重击、战技、爆发。'
           '动作次数按输入计，持续射线、多段命中与额外伤害不会重复计数。'
           '后续循环会按能量、技能冷却和角色状态变化。','',
           f'另外固定队伍、装备和动作脚本，每组以相同的 {n:,} 个新种子重跑。'
           '每次只改切人延迟，或只改脚本预留的延迟帧数。没有预留延迟的脚本只测试切人。'
           '差值是变体减去本组 12 帧原脚本，给出配对 95% 区间半宽。'
           '临界帧可能改变动作、充能和最后一次命中。这里未模拟整套操作的随机失误。'
           '复跑均值与看板数值会有抽样差异，结果仅作参考。','',
           '[各档首场逐动作帧数](inputs.csv) · [4 金延迟明细](timing.csv) · [全部配装](builds.csv)','']
    inputs=[]
    rows=[]
    bench=Bench(binary)
    try:
        for k,g,_,d in selected(directory,sealed,(0,1,4,12,48)):
            names=[DIRECT.get(a['name'],catalog['characters'][a['name']]['name']) for a in d['members']]
            trace=d['trace']
            whole=trace.get('replay',{}).get('actions',[])
            for frame,slot,code,*extra in [*trace['events'],*whole]:
                source='首场' if frame<2100 else '校验回放'
                inputs.append([DIRECT[k],g,d['team'],frame,round(frame/60,4),names[slot],code,
                               ACTION.get(code,code),source,url(d['team'],g)])
            if g!=4:
                continue
            lines.extend(details(k,d,names,catalog))
            lines+=['','| 切人帧 | 脚本延迟帧 | 团队 DPS | 变化 ± 95% 半宽 | 个人 DPS | 主 C 条件 |',
                    '| ---: | ---: | ---: | ---: | ---: | --- |']
            seed=stable_seed(VERSION,'timing',k,g)
            ref=None
            for swap,delay,s in cases(d['script'],d['rotation']['pause']):
                try:
                    score=performances(bench,s,n,seed,swap=swap)
                except InvalidRotation as ex:
                    if ref is None:
                        raise
                    lines.append(f'| {swap} | {delay} | 无法执行 | — | — | — |')
                    rows.append([DIRECT[k],swap,delay,'','','','','','无法执行',n,seed,str(ex)[:180]])
                    continue
                if ref is None:
                    ref=score
                gap=contrast(ref['values'],score['values'])
                valid='通过' if score['valid'] else '未通过'
                diff='基准' if score is ref else f'{gap["delta"]:+,.0f} ± {gap["half"]:,.0f}'
                lines.append(f'| {swap} | {delay} | {score["team"]:,.0f} | {diff} | {score["personal"]:,.0f} | {valid} |')
                rows.append([DIRECT[k],swap,delay,score['team'],score['personal'],score['field'],
                             gap['delta'],gap['half'],valid,n,seed,''])
            lines.append('')
            print(k,round(ref['team']),'timing rows',len(rows),flush=True)
    finally:
        bench.close()
    write_csv(out/'inputs.csv',['主C','实投','队伍ID','起手帧','秒','出场者','指令','动作','来源','链接'],inputs)
    write_csv(out/'timing.csv',['主C','切人帧','脚本延迟帧','团队DPS','个人DPS','站场秒','团队差值',
              '差值95%半宽','主C条件','样本数','起始种子','异常'],rows)
    lines.extend([('首场逐动作文件收录能达到的 0、1、4、12 金和该站场角色的最高实投。' if QIXUAN else
                   '首场逐动作文件收录 1、4、12、48 金。')+'前 35 秒后的记录仅在回放一致时追加，'
                  '这一段的 E 未区分长按或点按。延迟明细中的个人 DPS 是主 C 在该项复跑的输出。',''])
    (out/'rotations.md').write_text('\n'.join(lines).replace('主 C',ROLE),encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('directory','manifest','binary','out'):
        ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--n',type=int,default=1024)
    report(**vars(ap.parse_args()))
