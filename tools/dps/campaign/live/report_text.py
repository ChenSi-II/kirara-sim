"""Chinese report accompanying the reproducible 120 second dataset."""
from collections import Counter
from statistics import median

from .pairwise import contrast
from .roster import BY_KEY
from .search import STAGES


def fmt(x):
    return f'{x:,.0f}'


def pct(n, d=1):
    return f'{100*n/d:.1f}%' if n is not None and d else '—'


def point_link(d, label=None, tab='gear'):
    key = d['team']
    title = label or f"{BY_KEY[key].title} {d['gold']} 金"
    return f"[{title}](https://caomao.wiki/#view=board&team={key}&g={d['gold']}&tab={tab})"


def signed(x):
    return f'{x:+,.0f}'


def paired(row):
    return f"{signed(row['delta'])} ± {fmt(row['half'])}"


def table(out, headers, rows):
    if not rows:
        return
    out.append('| '+' | '.join(headers)+' |')
    out.append('| '+' | '.join('---' if i == 0 else '---:' for i in range(len(headers)))+' |')
    for row in rows:
        if len(row) != len(headers):
            raise ValueError(f'wrong column count: {row}')
        out.append('| '+' | '.join(str(x).replace('|','\\|') for x in row)+' |')
    out.append('')


def rankings(out, points):
    from .export import rows_for_budget
    out.extend(['## 预算内能达到多少', '',
                '按队伍在该预算内的最高实测均值排序。括号内是实际投入，每个队伍只占一行名次。'
                '名次很接近时请结合区间半宽看，榜首也只代表本次找到的方案。', ''])
    rows = []
    max_gold = max(r[-1]['gold'] for r in points.values())
    for g in sorted({0,1,2,3,4,5,6,8,10,12,16,20,24,32,40,max_gold}):
        winners = rows_for_budget(points, g, True)
        if g > max_gold or not winners:
            continue
        top = [f"{point_link(d, BY_KEY[d['team']].title)} {fmt(d['mean'])}（{d['gold']}）" for d in winners[:3]]
        rows.append([g, *top, *['—']*(3-len(top)), f"±{fmt(winners[0]['half'])}"])
    table(out, ['预算', '第一', '第二', '第三', '第一名 95% 半宽'], rows)


def matched_inputs(out, series, driver, comparisons):
    """Summarize matched experiments across budgets without pooling their DPS."""
    points = [d for rows in series.values() for d in rows if BY_KEY[d['team']].names[0] == driver
              and d.get('actions', {}).get('pairs')
              and (driver != 'hutao' or d['trace']['hutao']['enabled'])]
    if not points:
        return
    rows = []
    for name, a, b in comparisons:
        changes = []
        for d in points:
            lab = d['actions']
            positions = {x['name']: k for k, x in enumerate(lab['cases'], 1)}
            i, j = positions[a], positions[b]
            delta, half = contrast(lab['pairs'], i, j)
            changes.append((delta, half, delta/lab['cases'][i-1]['mean']))
        plus = sum(d > h for d,h,_ in changes)
        minus = sum(d < -h for d,h,_ in changes)
        middle = median(r for _,_,r in changes)
        rows.append([name, f'{middle*100:+.2f}%', plus, minus, len(points)-plus-minus])
    out.extend([f"在 {len(points)} 个金档内分别固定配装与辅助动作，直接对比同一组种子。"
                "表中先写基准，箭头指向对照。百分比取各档相对变化的中位数，每档等权。"
                "上升或下降按各档约 95% 配对区间判断。相邻档常有相同队伍和相似配置，档位数只用于描述本批结果。", ''])
    table(out,['手法变化','幅度中位数','上升档','下降档','波动内'],rows)


def comparisons(out, tables, metrics):
    from .export import GOALS
    series = tables.points_by_team
    out.extend(['## 同一站场角色换队友', '',
                '以下三列都是恰好花完该档金数的实测均值。最后一列取 12 金，'
                '融化按霜华矢及其绽发，蒸发按火重击或火下落，冻结按站场冰伤命中前目标已被冻结的比例。', ''])
    rows = []
    for key in ('frost','icebow','mist','omen','lotus','kindling','kiln','torch',
                'verdict','ink','harbor','shield','budget','appeal','butterfly','funeral','plum','torrent',
                'oracle','prism','lily','spell','scroll','bloom','fable'):
        if key not in series:
            continue
        t = BY_KEY[key]
        items = {d['gold']:d for d in series[key]}
        d = items[12]
        team = '、'.join(tables.c['characters'][k]['name'] for k in t.names[1:])
        rows.append([point_link(d,t.title,'combat'),team,*[fmt(items[g]['mean']) for g in (8,12,16)],
                     GOALS[t.goal]+' '+pct(d['rate'])])
    table(out,['队伍','三位队友','8 金','12 金','16 金','12 金关键命中'],rows)

    if metrics['yanfei']['points']:
        y = metrics['yanfei']
        out.extend(['### 烟绯的 AZ、2AZ 和第二次 E', '',
                    'A 是一次普攻输入，Z 是一次主动重击。2AZ 表示连续两次普攻后重击。'
                    '六命启玄从零印首次获得丹火印时多一枚，Q 期间还会周期补印，'
                    '普攻弹道也会影响重击出手时实际消耗的印数。搜索同时比较 AZ、2AZ、3AZ、等命中和按水底补普攻。', '',
                    f"本轮 {y['points']} 个烟绯档位中，共记录 {fmt(y['bursts'])} 次 Q。"
                    f"其中 {fmt(y['doubles'])} 次在同一个 Q 窗口命中两次 E（{pct(y['doubles'], y['bursts'])}）。"
                    f"第二次 E 后符合统计窗口的重击有 {fmt(y['follow'])} 次，"
                    f"其中 {fmt(y['vapes'])} 次蒸发（{pct(y['vapes'], y['follow'])}）。"
                    '这些比例按实际事件数合并。', ''])
        matched_inputs(out, series, 'yanfei', [
            ('2AZ ×5 → AZ ×6', '2AZ ×5', 'AZ ×6'),
            ('补第二次 EAZ 前的 2AZ ×5 → AZ ×6', '2AZ ×5 + EAZ', 'AZ ×6 + EAZ'),
            ('AZ ×6 → 再接 EAZ', 'AZ ×6', 'AZ ×6 + EAZ'),
            ('2AZ ×5 → 再接 EAZ', '2AZ ×5', '2AZ ×5 + EAZ'),
            ('AZ ×6 后的 EAZ → E2AZ', 'AZ ×6 + EAZ', 'AZ ×6 + E2AZ'),
            ('AZ ×6 后的 EAZ → 缺水补 A', 'AZ ×6 + EAZ', 'AZ ×6 + EAZ 缺水补 A')])
        rows = []
        for k in ('ink','verdict','harbor','appeal','oracle','prism','lily','spell','scroll','bloom','fable'):
            if k not in series:
                continue
            d = next(x for x in series[k] if x['gold'] == 8)
            lab = d.get('actions')
            if not lab:
                continue
            for x in lab['cases'][:4]:
                s = x['stats']
                rows.append([point_link(d, BY_KEY[k].title,'combat'),x['name'],fmt(x['mean']),paired(x),
                             pct(s['full'],s['charges']),pct(s['doubleHit'],s['q']),
                             f"{s['vaped']}/{s['follow']}" if s['follow'] else '—'])
        if rows:
            out.extend(['各队固定 8 金配装与辅助动作，用 128 个相同种子比较。'
                        '四组均尝试 QZ、EAZ 起手，无 Q 时使用 2AZ ×3。'
                        '差值相对入选手法在这 128 场的均值，最后一列为蒸发次数除以第二次 E 后重击次数。', ''])
            table(out,['8 金队伍','Q 期手法','DPS','差值 ± 半宽','满印重击率','双 E 命中率','后续蒸发'],rows)
    if metrics['hutao']['points']:
        h = metrics['hutao']
        out.extend(['### 胡桃一命的前三发与后续重击', '',
                    '先为前三发重击分别选择普攻与冲刺的分组，再独立搜索后段普重、跳跃、冲刺、下落与收尾 Q。'
                    '每组 2A 闪 2AZ 都会在重击前输入四次普攻。只在最前面加 2A 闪、再连续三次 2AZ 时，首发消耗满层，后两发各消耗两层。'
                    '体力与冲刺冷却不足时，脚本会改用可执行的取消方式。', '',
                    f"在 {h['points']} 个启用一命叠影的档位里，前三次重击共有 {fmt(h['total'])} 次实际输入，"
                    f"其中 {pct(h['full'],h['total'])} 消耗了满层蝶影。", ''])
        matched_inputs(out, series, 'hutao', [
            ('2AZ ×3 → 4AZ ×3', '2AZ ×3', '4AZ ×3'),
            ('4AZ ×3 → (2A闪2AZ) ×3', '4AZ ×3', '(2A闪2AZ) ×3'),
            ('4AZ ×3 → 2A闪 + 2AZ ×3', '4AZ ×3', '2A闪 + 2AZ ×3'),
            ('4AZ ×3 → (3A闪AZ) ×3', '4AZ ×3', '(3A闪AZ) ×3')])
        rows = []
        for key in ('butterfly','funeral','torrent','plum'):
            qualifying = [d for d in series.get(key,[]) if d['trace']['hutao']['enabled'] and d.get('actions')]
            if not qualifying:
                continue
            d = min(qualifying,key=lambda x:(x['members'][0]['cons'],x['gold']))
            for x in d['actions']['cases'][:5]:
                s = x['stats']
                full = ' / '.join(pct(a,b) for a,b in zip(s['shadows'],s['first']))
                rows.append([point_link(d,tab='combat'),d['members'][0]['cons'], x['name'],
                             fmt(x['mean']), paired(x),full, f"{s['follow']/d['actions']['n']:.1f}"])
        if rows:
            out.extend(['每队取本轮启用叠影的最低命座档，同命座取金数较低者。三段满影率按实际输入统计，'
                        '最后一列为前三发之后每场命中的火重击次数。云中队后段还会安排下落。', ''])
            table(out,['队伍','胡桃命座','起手','DPS','差值 ± 半宽','第一 / 二 / 三发满影率','后续重击'], rows)


def changes(out, tables, info):
    stats = info['firstComparison']
    if info['phase']:
        out.extend(['## 哪些方案提升了', '',
                    f"相对首轮，{stats['teams']} 支队伍的 {stats['total']} 档换了方案且均值提升超过抽样区间。"
                    f"全部同档均值变化的中位数为 {stats['median']:+.2%}。逐轮比较只计算同一队、同一实际金档。"
                    '相邻两轮优先采用同种子差值，跨轮用两个独立均值的误差合并。'
                    '同脚本复测单列，区间只含抽样误差，未做多重比较校正。', ''])
        counts = []
        for row in info['comparisons'][1:]:
            counts.append([STAGES[row['stage']].label,
                           *[row['kinds'].get(k,0) for k in ('提升','波动内','同案复测','下降')]])
        table(out,['与上一轮比较','提升','波动内','同案复测','下降'],counts)
        top = []
        seen = set()
        gains = sorted((p for p in tables.by_first if p[2]['kind']=='提升'),
                       key=lambda p:-p[2]['ratio'])
        for first, d, delta in gains:
            if len(top) == 8:
                break
            if d['team'] in seen:
                continue
            seen.add(d['team'])
            top.append([point_link(d),fmt(first['mean']),fmt(d['mean']),signed(delta['delta']),
                        pct(delta['ratio'])])
        table(out,['各队最大相对提升示例','首轮','最新','均值差','增幅'],top)
        cross = [(x, d) for _,d,delta in tables.pairs if delta['kind']=='提升'
                 and (x:=d.get('switches')) and abs(x['inputs']['delta'])>1 and abs(x['gear']['delta'])>1]
        cross.sort(key=lambda p: -abs(p[0]['interaction']['delta']))
        examples = []
        seen.clear()
        for x,d in cross:
            if d['team'] in seen:
                continue
            seen.add(d['team'])
            examples.append([point_link(d,tab='combat'),STAGES[d['phase']].label,
                             paired(x['gear']),paired(x['inputs']),paired(x['both']),paired(x['interaction'])])
            if len(examples)>=5:
                break
        if examples:
            out.extend(['### 配装和手法拆开测', '',
                        '取同时调整两者、交互项较大的例子。固定同组 192 个种子，'
                        '分别只换配装、只换动作和一起换。交互项为合换差值减去两项单换差值。'
                        '配装含命座、武器、等级和圣遗物，动作会根据实际命座检查能执行的分支。', ''])
            table(out,['队伍','所在轮次','只换配装','只换动作','合换','交互项'],examples)
    out.extend(['## 加一金后的下降与预算内选择', '',
                f"有 {info['losingGold']} 档低于同队前一金，"
                f"其中 {info['losingOutsideInterval']} 档的降幅超过相邻均值差的约 95% 半宽，"
                f"{info['losingOverTwo']} 档低了 2% 以上。"
                '恰好花完可能需要把祭礼、西风换成限定武器，也可能遇到尚未搜到更好手法的情况。'
                '日常选择可用看板的“预算内最高”，它会保留较低投入的原方案。', ''])
    falls = sorted(tables.cap_falls,key=lambda v:v[2]/v[0]['mean'])
    cases = []
    for prev,d,diff,half in falls[:5]:
        cap = max((z for z in tables.points_by_team[d['team']] if z['gold']<=d['gold']),
                  key=lambda z:z['mean'])
        cases.append([point_link(d),fmt(prev['mean']),fmt(d['mean']),f'{signed(diff)} ± {fmt(half)}',
                      f"{fmt(cap['mean'])}（{cap['gold']} 金）"])
    table(out,['队伍','前一金','本档','本档减前一金','预算内最高'],cases)


def diagnostics(out,tables,info):
    rows = [d for series in tables.points_by_team.values() for d in series]
    crit = []
    spared = Counter()
    cycles = []
    for d in rows:
        for unit, seen in zip(d['members'],d['scenes'][0]['members']):
            share = seen['dps']/d['mean']
            cr = seen['overflow'] or 0
            title = tables.c['characters'][unit['name']]['name']
            if cr>.04:
                if unit['name']=='hutao' and unit['cons']==6:
                    spared['ht'] += 1
                else:
                    spared['other'] += 1
                    if share>=.25:
                        crit.append((cr, d, title, share))
            gap = 2*seen['early']-seen['burst']
            if gap>1.5:
                cycles.append((gap, d, title, seen['early'], seen['burst']-seen['early']))
    out.extend(['## 循环、暴击与产球', '',
                f"按每位队员的实际伤害加权，{spared['other']} 份配置的暴击率超出 100% 的部分平均超过 4 个百分点，"
                f"其中 {len(crit)} 份贡献了至少四分之一队伍伤害。"
                +(f"另有 {spared['ht']} 份是六命胡桃，启玄小合仪期间可触发额外的溢出转暴伤，单独列计。" if spared['ht'] else '') +
                '加权口径包括战斗增益，不能直接当成静态面板扣除词条。', '',
                f"有 {len(cycles)} 份配置在后 60 秒的平均 Q 次数比前 60 秒少 1.5 次以上。"
                '开局满能、技能冷却、换人顺序或脚本主动跳过 Q 都会影响这个数，不能单凭它断言充能不足。', ''])
    cases, known = [], set()
    for gap, d, title, early, late in sorted(cycles, key=lambda z:-z[0]):
        if title in known:
            continue
        known.add(title)
        cases.append([point_link(d,tab='combat'),title,f'{early:.2f}',f'{late:.2f}',f'{gap:.2f}'])
        if len(cases) == 5:
            break
    table(out,['循环复核示例','角色','前 60 秒 Q','后 60 秒 Q','少开次数'],cases)
    p = info['particles']
    if p['points']:
        out.extend([f"有 {p['points']} 档涉及预览产球。对每档的同一套配置，把涉及假设的普通战技从 4 球改成 5 球后重跑 192 场。"
                    f"{p['up']} 档的差值区间高于零，{p['down']} 档低于零。"
                    '同队有多名预览角色时同时改变，结果是合并效应。', ''])
        choices = sorted((d for d in rows if 'particles' in d),
                         key=lambda d:-abs(d['particles']['delta']/d['particles']['base'][0]))
        examples, known = [], set()
        for d in choices:
            if d['team'] in known:
                continue
            known.add(d['team'])
            a = d['particles']
            examples.append([point_link(d,tab='combat'),fmt(a['base'][0]),fmt(a['changed'][0]),
                             paired(a),pct(a['delta'],a['base'][0])])
            if len(examples) == 6:
                break
        table(out,['产球敏感示例','4 球','5 球','差值 ± 半宽','变化'],examples)


def report(tables, info):
    from .export import date
    totals = info['counts']
    stage = STAGES[info['phase']]
    total_samples = fmt(totals['samples'])
    out = [
        '# Kirara Sim 逐金 DPS 实测'+(' · 烟绯与尼可' if all('nicole' in BY_KEY[k].names
                       and BY_KEY[k].names[0]=='yanfei' for k in tables.points_by_team) else ''), '',
        f"{info['meta']['version']} 预览 · 单目标 120 秒 · {stage.label} · 截至北京时间 {date(info['latest'])}", '',
        '[实时看板](https://caomao.wiki/) · [更新速览](https://caomao.wiki/#view=changes) · '
        '[逐金排行](https://caomao.wiki/#view=rank) · [计算记录](https://caomao.wiki/#view=runs)', '',
        f"**{info['teams']} 队，{fmt(info['points'])} 个逐金档。** 从各队的最低可行投入逐金计算到全部限定角色满命、四把限定武器精五。"
        f"每个入选方案锁定后另跑 {fmt(stage.verify)} 场，最近一轮独立验证共 {fmt(info['verified'])} 场。"
        '金数相邻的档位可以完全重配。结果取验证均值，未对曲线平滑或强制递增。', '',
        f"累计入榜流程共 {total_samples} 场，其中服务器 {fmt(totals['server'])} 场、"
        f"额外手法与配装搜索 {fmt(totals.get('discovery',0))} 场、分布式粗筛与复选 {fmt(totals['prescreen'])} 场。"
        f"服务器及预筛记录无效计算 {fmt(totals['invalid'])} 次，手法搜索无效计算 {fmt(totals.get('discoveryInvalid',0))} 次。"
        '同一批额外搜索被多轮采用时只计一次，另外的诊断试验不计入此数。', '',
    ]
    if totals.get('orderedPoints'):
        if totals.get('jointPredicted'):
            method = [
                f"配装网络的训练采样用了 {fmt(totals['jointTraining'])} 场。联合网络复用了首轮 "
                f"{fmt(totals['jointReused'])} 套方案的已有样本，复用记录没有再计一次。"
                f"两轮合计刷新了 {fmt(totals['jointRefresh'])} 次队伍属性，消耗 {fmt(totals['jointProfiles'])} 场初测。", '',
                f"在动作网络之外，配装网络还评估了 {fmt(totals['jointGear'])} 套候选。"
                f"第二轮用联合网络评估 {fmt(totals['jointPredicted'])} 套动作与配装组合，"
                f"其中 {fmt(totals['jointScreened'])} 套进入实测。另有 {fmt(totals['clockScreened'])} 套直接试改充能和动作节奏，"
                f"{fmt(totals['jointAxis'])} 套直接试配此前未分配的属性。各途径的预测可有交集，不能相加当成实测数量。", '',
                f"第二轮保留首轮首选。在已有旧版深搜的 {fmt(totals['jointFormer'])} 档也保留旧版首选重新筛选。"
                "终审只接收候选方案，锁定后再用独立种子复测。留出实验不参与方案选择。", '',
                "[队员分工与属性](https://caomao.wiki/?members=oracle&budget=12&round=3) · "
                "[联合搜索配对验证](https://caomao.wiki/?frontier=polish-original) · "
                "[留出对照](https://caomao.wiki/?jointModel=timed-extra)", '',
            ]
        else:
            method = ["动作模型在同配装内排序。终审只读取候选，重新用独立种子验证。", '']
        out.extend(['## 烟绯与尼可的逐段搜索', '',
                    f"共 {fmt(totals['orderedPoints'])} 档。先按固定配装采样 {fmt(totals['orderedWarm'])} 条轮转。"
                    f"随后两轮联合搜索实测 {fmt(totals['orderedMeasured'])} 套动作和配装。相关采样与两轮搜索共计 "
                    f"{fmt(totals['orderedSamples'])} 场，已包含在上方额外搜索内。"
                    f"动作网络另评估 {fmt(totals['orderedPredicted'])} 条手法，用于挑选候选。"
                    f"共 {fmt(totals['orderedFinalists'])} 份提名进入主榜终选。", '',
                    "原武器池含四把零金法器和三把限定法器。逐段搜索将两组分别扩至十把。"
                    "每个可行类别先固定投入，轮流测试相同的烟绯圣遗物候选，"
                    "再联合调整四人的命座、武器、词条和手法。", '',
                    *method,
                    "[训练进度](https://caomao.wiki/?training=nicole&panel=depth) · "
                    "[同金对比](https://caomao.wiki/?training=nicole&panel=price) · "
                    "[法器实测](https://caomao.wiki/?catalyst=lily&budget=25)", ''])
    if totals.get('guidedPoints'):
        out.extend([f"排序网络另外为 {fmt(totals['guidedPoints'])} 档安排了对照。"
                    f"在 {fmt(totals['guidedPredicted'])} 套动作提案中，等量选取模型推荐和随机动作，"
                    f"实测 {fmt(totals['guidedMeasured'])} 套，补入 {fmt(totals['guidedAdded'])} 套候选。"
                    "锁定配装后只比较操作。模型分数不参与最终成绩。", ''])
    if totals.get('refitSamples'):
        out.extend([f"其中 {fmt(totals['refitPoints'])} 档另做了固定手法、武器、套装及主词条的副词条调整。"
                    f"共尝试 {fmt(totals['refitMeasured'])} 种分配，完成 {fmt(totals['refitSamples'])} 场，"
                    f"加入 {fmt(totals['refitAdded'])} 份候选参与正常选拔。这些场次已经计入额外搜索。", ''])
    if totals.get('labReplays'):
        out.extend([f"另外逐场重现了首轮 {fmt(totals['labReplays'])} 个原始样本，并完成固定配装下的 "
                    f"{fmt(totals['labCases'])} 组动作对照，共 {fmt(totals['labSamples'])} 场。", ''])
    rankings(out, tables.points_by_team)
    comparisons(out, tables, info)
    changes(out,tables,info)
    diagnostics(out,tables,info)
    out.extend(['## 各队逐金范围', '', '以下为恰好花完的均值。点队名可在看板查看全部金档、每人五件配装以及实际动作。', ''])
    rows = []
    for key, items in tables.points_by_team.items():
        by_g = {x['gold']:x for x in items}
        lo,hi = items[0]['gold'],items[-1]['gold']
        rows.append([point_link(by_g[12],BY_KEY[key].title),f'{lo}–{hi}',
                     *[fmt(by_g[g]['mean']) for g in (lo,8,12,16,hi)]])
    table(out,['队伍','金数范围','起点','8 金','12 金','16 金','满金'],rows)
    out.extend(['## 口径与复现', '',
                '- 目标等级 100、全抗 10%，单体固定场地，启用卡肉和正常元素能量。固定 120 秒，每 360 帧触发一颗基础 2 能量的无元素微粒。第一次在第 361 帧拾取，最后一次在第 6841 帧，实际每场 19 次。后台与充能效率按引擎结算。',
                '- 限定五星角色入队 1 金，每命另计 1 金。闲云、申鹤、神里绫华、甘雨、魈和胡桃的一命免费。限定五星武器按精炼阶数计金。四星与常驻五星角色免费满命，四星武器精五、常驻五星武器精一免费。武器 90 级，角色基础天赋均为 10 级。',
                '- 8 金起允许一位 100 级，16 金起允许全队 100 级。1 种有效副词条与沙杯冠主词条相同时上限 8，否则 14。2 种合计不超过 20，每项不超过 10。3、4、5 种上限分别为 32、34、36，任意三种、任意四种也遵守对应子集上限，双暴合计不超过 24。12 金起后三档和双暴上限均增加 4。每件检查四种副词条、主副互斥及实际强化次数。',
                '- 萍末、青枰、安娜丝塔夏、米提亚、达妮卡和瓦列里尚无实测的普通战技以首次命中 4 球、延迟 100 帧拾取为基准。特殊战技不重复给球。预览帧数、产球和角色机制可能随版本变动。',
                '- 各配置从给定的队伍和装备池中搜索，反应与技能次数来自事件记录。约 95% 半宽按 1.96 倍均值标准误计算，配对试验使用逐样本差值。它只反映抽样误差，无法覆盖预览机制、敌人走位、手动执行误差，以及未搜到的更好配置。',
                '', '### 数据文件', '',
                '- [逐金成绩](points.csv) 与 [预算排名](budgets.csv) 保留准确花费与预算内最高两种口径。',
                '- [队伍和阵容依据](teams.csv)、[角色配装与实战统计](members.csv)、[全队反应次数](reactions.csv)。',
                f"- [同金备选](alternatives.csv) 覆盖 {info['options']['points']:,} 档，共 {info['options']['count']:,} 套，"
                f"其中 {info['options']['allocations']:,} 档有不同分配，{info['options']['withinFive']:,} 档至少有一套达到主案均值的 95%。"
                "备选均在独立验证前锁定，配对差值只比较双方相同种子的样本。完整包的 options 目录包含备选脚本、计划与逐场 DPS，replay-alternatives.jsonl 可逐行复跑。",
                '- [每轮数据和对照差值](history.csv)、[固定配装手法实验](actions.csv)、[样本总计](metrics.json)。',
                '- [手法两两对比](input_pairs.csv) 固定队伍、配装和辅助动作。每行用同一组种子逐场相减，差值与百分比均以该行的基准手法为参照。',
                '- 完整离线包中的 scripts 为逐档 GCSL，details 为对应详情，samples 是按种子排列的逐场 DPS。replay.jsonl 每行包含脚本、场数、条件和起始种子。用本仓库的 dpsbench 逐行复跑，各场种子依次加一。常规 CLI 重新抽取随机种子时，均值会有波动。',
                '', f"正式引擎 SHA-256 `{info['meta']['engine']}`。", ''])
    return '\n'.join(out)
