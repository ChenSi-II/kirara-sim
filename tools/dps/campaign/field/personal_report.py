"""Report independently locked personal objectives without replacing team entries."""
from .pool import DRIVERS
from .publish import DIRECT
from .report import best,url,write_csv,overview,ROLE,HOME
from .edition import prices,driver_prices
from ..model import require


def export_personal(index,records,out):
    folder=out/'personal'
    folder.mkdir(exist_ok=True)
    lines=['# 优先提高主 C 个人 DPS','',
           f'[逐金表]({HOME}#view=changes&by=focus) · '
           f'[{len(driver_prices())} 个逐金方案](personal.csv) · [脚本](personal/)','',
           '在已入围的阵容中重新按主 C 本人的 DPS 搜索。队伍和个人两种目标都提前锁定脚本、'
           '各自接受独立于搜索的复测。每人每金只发布一个个人优先方案。'
           '同队时采用相同种子，完全相同的脚本复用结果。不同队的场次没有配对。'
           '下表的数字为个人 DPS，单位为万，括号内为采用该方案时的队伍 DPS。','',
           '| 主 C | 最低实投 | 4 金 | 8 金 | 12 金 | 16 金 | 24 金 | 最高实投 |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    rows=[]
    four=[]
    for k in DRIVERS:
        key=DIRECT[k]
        cells=[]
        require(len(index['specialists'][k])==len(prices(k)),'missing specialist prices')
        for g,item in zip(prices(k),index['specialists'][k]):
            i=item['alt']
            options=[d for d in records[k] if d['gold']==g]
            same=next(d for d in options if d['team']==item['team'])
            lead=best(options)
            own=best(options,'personal')
            rec=same['alternatives'][i-1] if i else same
            m=rec['scenes'][0]['members'][0]
            require(rec['personalPick'] and rec['n']==same['n'] and item['point'][13]==m['dps'],
                    'mismatched personal objective')
            link=url(item['team'],g)+(f'&alt={i}&at={same["at"]}' if i else '')
            path=folder/f'{k}-{g}.gcsim'
            path.write_text(rec['script'],encoding='utf8')
            rows.append([key,g,same['title'],m['dps'],m['half'],rec['mean'],rec['half'],m['field'],
                         rec['n'],rec['scenes'][0]['seed'],i,same['personal'],same['mean'],
                         rec.get('personalDelta',{}).get('delta',0),rec.get('personalDelta',{}).get('half',0),
                         rec.get('paired',{}).get('delta',0),rec.get('paired',{}).get('half',0),
                         lead['title'],lead['personal'],lead['mean'],own['personal'],
                         rec['rotation']['field'],link,'personal/'+path.name])
            if g in overview(k):
                tag=f' · {g} 金' if g in (prices(k).start,prices(k)[-1]) else ''
                cells.append(f'[{m["dps"]/1e4:.2f}（{rec["mean"]/1e4:.2f}）]({link}){tag}')
            if g==4:
                four.append(f'| [{same["title"]}]({link}) | {m["dps"]:,.0f} | {rec["mean"]:,.0f} '
                            f'| {m["dps"]-lead["personal"]:+,.0f} | {rec["mean"]-lead["mean"]:+,.0f} '
                            f'| [下载](personal/{path.name}) |')
        lines.append('| '+key+' | '+' | '.join(cells)+' |')
    lines+=['','## 4 金的取舍','',
            '变化量按个人优先方案减去本角色同金的团队榜最高主案计算。两边可能换队。','',
            '| 个人优先阵容 | 个人 DPS | 队伍 DPS | 个人变化 | 队伍变化 | 脚本 |',
            '| --- | ---: | ---: | ---: | ---: | --- |',*four,'',
            '表内的主 C 始终是阵容中第一人。CSV 另列同一队伍主案及配对差值，'
            '可将换队影响与同队调整分开。复测时个人优先方案也可能落后，未用复测成绩回选。'
            '两个目标都受配队名额、候选装备和动作模板限制。','']
    write_csv(out/'personal.csv',['主C','实投','个人优先阵容','个人DPS','个人95%半宽','对应队伍DPS',
              '队伍95%半宽','个人站场秒','复测场次','起始种子','方案序号','同队主案个人DPS','同队主案团队DPS',
              '同队个人差值','同队个人差95%半宽','同队团队差值','同队团队差95%半宽','本档团队第一阵容',
              '团队第一的个人DPS','团队第一的团队DPS','主案中最高个人DPS','主C动作','详情链接','脚本'],rows)
    (out/'personal.md').write_text('\n'.join(lines).replace('主 C',ROLE),encoding='utf8')
    print('personal recommendations',len(rows),flush=True)
