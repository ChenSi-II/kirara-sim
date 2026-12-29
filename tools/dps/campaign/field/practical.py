"""Readable, same-cost options from the locked four-gold comparisons."""
from collections import Counter,defaultdict
from itertools import combinations_with_replacement

from ..model import require
from .cases import profiles
from .edition import DRIVERS,NAMES,rite
from .report import ROLE,HOME,url,write_csv

LABEL={'all':'主案','four':'全四星武器','standard':'无额外武器投入',
       'minimum':'全队起步命座','entry':'站场者仅起步投入',
       'one':'站场者起步命座＋1 金武器','carry':'队友仅起步投入'}


def distributions(d,title,name,weapons):
    """Reconstruct every four-gold expenditure vector independently of the search."""
    spent=d['cost']
    fees=[int(i%2==0 and v>0) for i,v in enumerate(spent)]
    axes=[i for i,v in enumerate(fees) if v or i%2]
    grouped=defaultdict(list)
    for i,c in enumerate([d,*d['alternatives']]):
        grouped[tuple(c['cost'])].append((i,c))
    require(len(grouped)==d['allocations']['published'],'missing published price splits')
    count=0
    for extra in combinations_with_replacement(axes,4-sum(fees)):
        count+=1
        prices=tuple(v+extra.count(i) for i,v in enumerate(fees))
        paid='、'.join(name(d['members'][j//2]['name'])+('武' if j%2 else '命')+'+'+str(extra.count(j))
                     for j in sorted(set(extra)))
        head=[name(d['members'][0]['name']),d['team'],title,sum(fees),paid or '全员起步',*prices]
        available=grouped.pop(prices,[])
        if not available:
            yield [*head,0,'未通过复测',*['']*13]
            continue
        i,c=available[0]
        link=url(d['team'],4)+(f'&alt={i}&at={d["at"]}' if i else '')
        lead=c['scenes'][0]['members'][0]
        delta=c.get('paired',dict(delta=0,half=0))
        yield [*head,len(available),'追加分配' if c.get('supplement') else '备选' if i else '主案',
               i,c['n'],c['mean'],c['half'],lead['dps'],lead['half'],c.get('ref',c['mean']),delta['delta'],
               delta['half'],' / '.join('C'+str(v['cons']) for v in c['members']),
               ' / '.join(weapons[v['weapon']]['name']+' 精'+str(v['refine']) for v in c['members']),
               c['rotation']['field'],link]
    require(not grouped and count==d['allocations']['possible'],'inconsistent spend vectors')


def options(d,catalog):
    """First pre-ordered eligible option in this team, never the best roll."""
    used=set()
    for i,c in enumerate([d,*d['alternatives']]):
        spend=c['cost']
        require(sum(spend)==4,'only four-gold options')
        rarities=[catalog['weapons'][m['weapon']]['rarity'] for m in c['members']]
        labels=list(profiles(spend,rarities))
        if not i:
            labels.insert(0,'all')
        for label in labels:
            if label not in used:
                yield label,i,c
                used.add(label)


def export_controls(index,load,out):
    groups=defaultdict(list)
    catalog=index['catalog']
    weapons=catalog['weapons']
    name=lambda k:NAMES.get(k,catalog['characters'][k]['name'])
    rows=[]
    distribution=[]
    tally=Counter()
    for team in index['teams']:
        key=team['id']
        d=load(key+'-4')
        k=team['names'][0]
        require(d['team']==key and d['gold']==4,'wrong four-gold control')
        title=' / '.join(map(name,team['names']))
        if 'allocations' in index['meta']:
            distribution.extend(distributions(d,title,name,weapons))
        for label,i,c in options(d,catalog):
            tally[label]+=1
            aim=c['scenes'][0]['members'][0]
            m=c['members'][0]
            ref=c.get('ref',d['mean'])
            delta=c.get('paired',dict(delta=0,half=0))
            link=url(key,4)+(f'&alt={i}&at={d["at"]}' if i else '')
            row=[name(k),LABEL[label],title,key,i,c['mean'],c['half'],aim['dps'],aim['half'],c['n'],
                 ref,delta['delta'],delta['half'],c['scenes'][0]['seed'],team['min'],m['cons'],
                 weapons[m['weapon']]['name'],m['refine'],'是' if rite(team['names']) else '否',
                 *c['cost'],' / '.join('C'+str(v['cons']) for v in c['members']),
                 ' / '.join(weapons[v['weapon']]['name']+' 精'+str(v['refine']) for v in c['members']),
                 c['rotation']['field'],link]
            rows.append(row)
            groups[k,label].append((c['mean'],link,c['half'],title,aim['dps'],i,c['n']))
    require(tally['all']==len(index['teams']),'missing four-gold team')
    write_csv(out/'four.csv',['主C','限制','阵容','队伍ID','方案序号','队伍DPS','队伍95%半宽','个人DPS',
            '个人95%半宽','复测场数','同种子主案DPS','较主案配对差','差值95%半宽','起始种子','本队起步金数',
            '站场命座','站场武器','精炼','满足小合仪组队条件',
            *[f'{i}号位{label}投入' for i in range(1,5) for label in ('角色','武器')],
            '命座','武器','站场动作','链接'],rows)
    lines=['# 4 金能怎么配','',f'[看板筛选]({HOME}#view=rank&g=4) · [各队的限制条件与配对差值](four.csv)','',
           f'固定实投 4 金，在 {tally["all"]} 队已复测的配置中筛选。每个条件下，每队按预先锁定的顺序保留第一套符合条件的合格方案。'
           '再在不同队伍之间比较复测均值。条件可以重叠。备选场数通常少于主案，表里的小差距可能来自波动。','',
           '起步命座包括免费命座。起步投入还要求不用限定武器。全四星武器要求四人的武器都是四星。'
           '无额外武器投入也允许常驻五星精一。限定角色都需要计入入队花费。'
           '四位免费角色的队伍要恰好花掉 4 金，就必须带限定武器。','',
           '表中为符合条件的最高队伍 DPS，单位为万。点击数字查看完整方案。空白表示本次没有测到符合条件的方案。','',
           '| '+ROLE+' | '+' | '.join(LABEL.values())+' |','| --- |'+' ---: |'*len(LABEL)]
    for k in DRIVERS:
        cells=[]
        for label in LABEL:
            group=groups[k,label]
            if group:
                value,link,*_=max(group)
                cells.append(f'[{value/1e4:.2f}]({link})')
            else:
                cells.append('—')
        lines.append('| '+name(k)+' | '+' | '.join(cells)+' |')
    lines+=['','## 各队都用四星武器时','',
            '同一站场角色可以换队，个人伤害归属按模拟器记录。右栏的队数只计有合格实测配置的队伍。','',
            '| 阵容 | 队伍 DPS ± 95% 半宽 | 个人 DPS | 场数 | 队数 |','| --- | ---: | ---: | ---: | ---: |']
    for k in DRIVERS:
        group=groups[k,'four']
        if group:
            value,link,half,title,own,i,n=max(group)
            lines.append(f'| [{title}]({link}) | {value:,.0f} ± {half:,.0f} | {own:,.0f} | {n} | {len(group)} |')
    lines+=['','## 怎样比较限制的代价','',
            '在 CSV 里按队伍 ID 筛选。“较主案配对差”只减去同队主案在同一批种子上的均值。'
            '更换限制可能同时改变命座、装备和操作，差值表示整套调整的影响。'
            '主案本身符合条件时差值为零。同一条件下其他已测方案仍可在看板的“同金配装”或 [全部配置](configs.csv) 里查到。','']
    if 'allocations' in index['meta']:
        info=index['meta']['allocations']
        require(len(distribution)==info['possible'] and
                sum(r[13]>0 for r in distribution)==info['published'],'bad allocation coverage')
        write_csv(out/'allocations.csv',['主C','队伍ID','阵容','本队起步金数','起步以外投入',
              *[f'{i}号位{label}投入' for i in range(1,5) for label in ('角色','武器')],
              '该分配合格方案数','类型','方案序号','复测场数','队伍DPS','队伍95%半宽','个人DPS','个人95%半宽',
              '同种子主案DPS','较主案配对差','差值95%半宽','命座','武器','站场动作','链接'],distribution)
        lines[3:3]=[f'[逐队逐项分配](allocations.csv)列出 {info["possible"]:,} 种合法的角色与武器花费组合，'
                 f'{info["published"]:,} 种有合格记录，{info["complete"]} 队覆盖所有分配。'
                 '先扣除限定角色起步花费，再把剩余金数分给四人的命座与武器。命和武后的数字表示各追加几金。'
                 '单队起步花费为 0、1、2、3、4 金时，正好花完 4 金的分配各有 35、35、21、7、1 种。','',
                 f'每种分配显示锁定顺序最前的合格方案。原候选未覆盖的分配另做短程搜索，每案复测 {info["n"]} 场，'
                 '表中标为“追加分配”。未通过的保留空行。不同配置的搜索深度不同，不能把差额全部归于某个命座或武器。','']
    (out/'four.md').write_text('\n'.join(lines),encoding='utf8')
    print('four-gold options',dict(tally),flush=True)
