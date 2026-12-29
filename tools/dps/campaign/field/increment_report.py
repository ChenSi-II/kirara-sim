"""Paired comparisons for spending one extra gold without rebuilding."""
from collections import defaultdict
from zipfile import ZipFile,ZIP_DEFLATED

from ..model import require
from .edition import DRIVERS,NAMES
from .race import fingerprint
from .report import ROLE,url,write_csv


def change(catalog,base,item):
    slot=item['axis']//2
    m=base['members'][slot]
    who=NAMES.get(m['name'],catalog['characters'][m['name']]['name'])
    if item['axis']%2==0:
        return f"{who} C{m['cons']} → C{item['cons']}"
    now=catalog['weapons'][item['weapon']]['name']
    if m['weapon']==item['weapon']:
        return f"{who} {now}精{m['refine']} → 精{item['refine']}"
    old=catalog['weapons'][m['weapon']]['name']
    return f"{who} {old}精{m['refine']} → {now}精{item['refine']}"


def export_steps(index,load,out):
    info=index['meta']['increment']
    catalog=index['catalog']
    leading={}
    rows=[]
    with ZipFile(out/'five.zip','w',compression=ZIP_DEFLATED,compresslevel=6) as z:
        for t in index['teams']:
            key=t['id']
            k=t['names'][0]
            title=' / '.join(NAMES.get(name,catalog['characters'][name]['name']) for name in t['names'])
            d=load(key+'-4')
            parent=d['increment']
            values=defaultdict(list)
            for item in parent['checks']:
                path=f"{k}/{key}/{item['axis']}.gcsim"
                z.writestr(path,item['script'])
                stats=item['team']
                own=item['own']
                label=change(catalog,d,item)
                if item['valid']:
                    values[item['axis']%2].append((stats['delta'],stats['half'],label))
                rows.append([NAMES[k],key,title,item['axis']//2+1,'武器' if item['axis']%2 else '命座',
                             label,parent['team'],stats['mean'],stats['delta'],stats['half'],
                             round(100*stats['delta']/parent['team'],3),parent['own'],own['mean'],
                             own['delta'],own['half'],parent['n'],parent['seed'],'是' if item['valid'] else '否',
                             fingerprint(d['script']),fingerprint(item['script']),path,url(key,4)])
            if k not in leading or leading[k][0]<d['mean']:
                leading[k]=(d['mean'],title,key,parent,values)
    require(len(rows)==info['pairs'] and sum(r[17]=='是' for r in rows)==info['valid'],'purchase count mismatch')
    write_csv(out/'five.csv',['主C','队伍ID','阵容','位置','类别','改动','同种子4金队伍DPS','5金队伍DPS',
              '队伍配对差','队伍差95%半宽','队伍变化%','同种子4金个人DPS','5金个人DPS','个人配对差',
              '个人差95%半宽','场数','起始种子','两组都满足上榜条件','4金脚本指纹','5金脚本指纹',
              '5金脚本路径','4金主案'],rows)
    lines=['# 从 4 金加到 5 金','',
           '[各队逐项差值](five.csv) · [5 金脚本](five.zip) · [4 金主案与同金配置](configs.csv)','',
           f'固定 {info["rosters"]} 队各自的 4 金主案，每次只加一处投入。阵容、圣遗物、其他三人的装备和条件动作原文保持不变。'
           '命座可能改变技能状态，武器也会影响能量，实际出手顺序和次数仍可变化。'
           '已有的限定武器只升一精，免费武器才会换成限定精一。'
           '首命减免角色升至二命只多花 1 金。','',
           f'共检查 {info["options"]:,} 种加法。首次购买限定武器时，先各跑 2 场，两把入围武器再各跑 12 场，'
           f'每人留下 1 把。另用相同的 {info["n"]} 个新种子配对复测，'
           f'{info["pairs"]:,} 个直接升级方案中，有 {info["valid"]:,} 个与基准同时符合站场等条件。'
           f'这组实验另计 {info["samples"]:,} 场，不影响逐金排行。','',
           '下表固定每位站场者 4 金榜首的阵容与主案。每类列出合格对照中队伍增量最大的一项。'
           '数字为每秒伤害的配对差值 ± 95% 抽样半宽。对照多时，最大值可能偏高。'
           '区间跨过零时无法确认增益，负值可保留原方案。该实验的 4 金均值可能与主榜略有差异。','',
           '| '+ROLE+' | 4 金原队 | 4 金复测 | 加命座 | 换武器或精炼 |','| --- | --- | ---: | --- | --- |']
    for k in DRIVERS:
        _,title,key,parent,values=leading[k]
        def cell(group):
            if not group:
                return '—'
            gain,half,label=max(group)
            return f'{label}（{gain:+,.0f} ± {half:,.0f}）'
        lines.append(f'| {NAMES[k]} | [{title}]({url(key,4)}) | {parent["team"]:,.0f} | '
                     f'{cell(values[0])} | {cell(values[1])} |')
    lines+=['','只有正式逐金队才另有自由重新分配 5 金的主案。额外投入实验不能直接代替该档的优化结果。'
            '复算差值时请用 five.csv 的起始种子和场数同时重跑两边，4 金脚本可按队伍 ID 在 [主案脚本包](scripts.zip) 中查找。','']
    (out/'five.md').write_text('\n'.join(lines),encoding='utf8')
    print('one more gold',info,flush=True)
