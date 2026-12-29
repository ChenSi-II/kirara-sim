"""One-ally comparisons on verified main scripts only."""
from collections import defaultdict
from math import hypot

from ..model import require
from .edition import DRIVERS,NAMES,LIYUE
from .report import ROLE,url,write_csv


def alternatives(teams,target):
    """Hold the designated on-field member and two teammates fixed."""
    current=set(target['names'][1:])
    for other in teams:
        if other['names'][0]!=target['names'][0]:
            continue
        allies=set(other['names'][1:])
        if len(current & allies)==2:
            yield other,next(iter(current-allies)),next(iter(allies-current))


def export(index,load,out):
    catalog=index['catalog']
    name=lambda k:NAMES.get(k,catalog['characters'][k]['name'])
    label=lambda t:' / '.join(map(name,t['names']))
    yes=lambda value:'是' if value else '否'
    lines=['# 同金换一位队友','',
           '[各队可替换阵容](partners.csv) · [启玄队友出场与配装](allies.csv) · [4 金原案与受限方案](four.md)','',
           '保留站场角色和另外两人，比较恰好花完同一金数的两个已复测主案。'
           '各队均可重排命座、武器、圣遗物和动作。差值表示整队重新搭配的结果，不能直接归为某个角色的增益。'
           '两队用独立样本，差值的近似 95% 半宽按两组半宽的平方和开根号计算，未校正选优或多次比较。','',
           '## 4 金最高主案少一位队友时','',
           '优先选可只换一人的最高分替代队。没有合适的同档对照时留空。所有数值均为团队 DPS。','',
           '| '+ROLE+' | 最高主案 | DPS | 换下 → 换上 | 换后 DPS | 差值 ± 95% 半宽 |',
           '| --- | --- | ---: | --- | ---: | ---: |']
    teams=index['teams']
    grouped=defaultdict(list)
    for t in teams:
        grouped[t['names'][0]].append(t)
    pairs=[]
    mates=[]
    four=defaultdict(list)
    for k in DRIVERS:
        for g in (4,8,12,24):
            eligible=[t for t in grouped[k] if t['min']<=g<=t['max']]
            if not eligible:
                continue
            doc={t['id']:load(f'{t["id"]}-{g}') for t in eligible}
            score=lambda t:doc[t['id']]['mean']
            visits=sorted(eligible,key=score,reverse=True)
            if g==4:
                top=visits[0]
                first=next(alternatives(visits,top),None)
                cell=lambda t:f'[{score(t):,.0f}]({url(t["id"],g)})'
                if first:
                    second,lost,added=first
                    hw=hypot(doc[top['id']]['half'],doc[second['id']]['half'])
                    text=f'{name(lost)} → {name(added)} | {cell(second)} | {score(second)-score(top):+,.0f} ± {hw:,.0f}'
                else:
                    text='— | — | —'
                lines.append(f'| {name(k)} | {label(top)} | {cell(top)} | {text} |')
            for pos,base in enumerate(visits):
                a=doc[base['id']]
                lead=a['scenes'][0]['members'][0]
                for alt,lost,added in alternatives(visits,base):
                    b=doc[alt['id']]
                    # Record each possible direction to make it easy to look up
                    # replacements for a specific unavailable character.
                    pairs.append([name(k),g,base['id'],label(base),name(lost),name(added),alt['id'],label(alt),
                                  a['mean'],b['mean'],round(b['mean']-a['mean'],3),round(hypot(a['half'],b['half']),3),
                                  round((b['mean']/a['mean']-1)*100,3),lead['dps'],b['scenes'][0]['members'][0]['dps'],
                                  yes(base['rite']),yes(alt['rite']),url(base['id'],g),url(alt['id'],g)])
                scene=a['scenes'][0]
                for i,ally in enumerate(base['names'][1:],1):
                    if ally not in LIYUE:
                        continue
                    m=a['members'][i]
                    stat=scene['members'][i]
                    require(m['name']==ally,'support order changed')
                    order=(name(ally),g,name(k),base['id'],label(base),pos+1,a['mean'],a['half'],lead['dps'],
                           stat['dps'],stat['field'],stat['skill'],stat['burst'],m['cons'],
                           catalog['weapons'][m['weapon']]['name'],m['refine'],catalog['sets'][m['set']],
                           sum(a['cost'][2*i:2*i+2]),yes(base['rite']),scene.get('activations',''),
                           scene.get('rite',''),url(base['id'],g))
                    mates.append(order)
                    if g==4:
                        four[ally].append(order)
    write_csv(out/'partners.csv',['主C','实投','原队ID','原阵容','换下','换上','新队ID','新阵容','原队DPS',
              '新队DPS','队伍差值','差值95%半宽','变化%','原站场者DPS','新站场者DPS','原队小合仪',
              '新队小合仪','原队链接','新队链接'],pairs)
    write_csv(out/'allies.csv',['启玄队友','实投','主C','队伍ID','阵容','同站场同金名次','队伍DPS',
              '队伍95%半宽','站场者DPS','该队友DPS','该队友站场秒','战技次数','爆发次数','命座','武器',
              '精炼','圣遗物','该队友投入','小合仪','大合仪平均触发次数','大合仪覆盖率','链接'],mates)
    lines+=['','## 启玄角色在 4 金队中担任队友','',
            '一名启玄角色在同一队只计一次，自己站场的阵容不计入这张表。'
            '榜首数只比较各站场者已复测主案，不能当作出场率或推荐率。'
            '个人伤害低的队友也可能提供高价值增益。','',
            '| 队友 | 入围队 | 其中可触发小合仪 | 站场者榜首数 | 含该队友的最高主案 | 队伍 DPS | 该队友 DPS |',
            '| --- | ---: | ---: | ---: | --- | ---: | ---: |']
    for k in LIYUE:
        rows=four[k]
        if not rows:
            lines.append(f'| {name(k)} | 0 | 0 | 0 | — | — | — |')
            continue
        r=max(rows,key=lambda x:x[6])
        lines.append(f'| {name(k)} | {len(rows)} | {sum(x[18]=="是" for x in rows)} | '
                     f'{sum(x[5]==1 for x in rows)} | [{r[4]}]({r[-1]}) | {r[6]:,.0f} | {r[9]:,.0f} |')
    lines+=['','CSV 同时提供 4、8、12、24 金的记录。换人表为便于按缺少的角色筛选，同一对阵容的两个方向各列一行。'
            '在看板选择任一队伍后，也可以打开“换队友看差距”查看同队不同金数的可用方案。','']
    (out/'partners.md').write_text('\n'.join(lines),encoding='utf8')
    print('one-ally comparisons',len(pairs)//2,'support rows',len(mates),flush=True)
