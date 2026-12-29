"""Offline, auditable tables and replay files for one complete campaign phase.

Every historical measurement must have the same target, budget and simulation
rules. No maxima are taken over repeated measurements of the same input.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import statistics
import zipfile
from collections import Counter
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..model import require
from .audit import audit_record, read_checkpoint
from .catalog import read_catalog
from .engine import SEED_SPACE
from .pairwise import check_pairs, comparisons
from .roster import BY_KEY, TEAMS
from .rotations import ASSUMED_PARTICLES, label
from .rules import DURATION, FIRST_FREE, Plan, gold_range, character_cost, weapon_cost
from .run import atomic, encode, script_id
from .search import PHASES, STAGES

SHANGHAI = timezone(timedelta(hours=8))
GOALS = {'freeze': '冰伤命中前已冻结', 'melt': '霜华矢融化', 'vaporize': '火重击蒸发',
         'aggravate': '雷伤超激化', 'plunge-vape': '火下落蒸发', '': ''}
STATS = {'cr': '暴击率', 'cd': '暴击伤害', 'er': '充能效率', 'em': '元素精通',
         'atk%': '攻击力%', 'hp%': '生命值%', 'def%': '防御力%', 'heal': '治疗加成',
         'cryo%': '冰伤', 'anemo%': '风伤', 'pyro%': '火伤', 'geo%': '岩伤',
         'hydro%': '水伤', 'electro%': '雷伤', 'dendro%': '草伤'}


def date(ts):
    return datetime.fromtimestamp(ts, SHANGHAI).strftime('%Y-%m-%d %H:%M:%S')


def pct(x):
    return '' if x is None else f'{100*x:.2f}%'


def sig(value, half):
    if value is None or half is None:
        return ''
    return '提升' if value > half else '下降' if value < -half else '波动内'


def difference(old, current):
    """Use the same-seed retest where available and identify unchanged inputs."""
    if old is None:
        return dict(kind='新档', delta=None, ratio=None, method='', change=None, half=None)
    paired = current.get('prior', {})
    delta = current['mean'] - old['mean']
    if script_id(old) == script_id(current):
        kind, method, change, half = '同案复测', '', None, None
    else:
        if paired.get('phase') == old['phase'] and 'delta' in paired:
            method, change, half = '同种子', paired['delta'], paired['halfDelta']
        else:
            method, change, half = '独立均值', delta, math.hypot(current['half'], old['half'])
        kind = sig(change, half)
        if change * delta <= 0:
            kind = '波动内'
    return dict(kind=kind, delta=round(delta, 3), ratio=delta/old['mean'],
                method=method, change=change, half=half)


def verify_chain(before, rec, team):
    """Ensure the reported comparison really used the preceding script."""
    d, p = rec['detail'], Plan.decode(rec['plan'])
    require(d['rotation'] == label(team, p), 'displayed inputs')
    if before is None:
        require(d['phase'] == 0 and not d.get('prior'), 'initial phase')
    else:
        prior, old = d['prior'], before['detail']
        require(d['phase'] == old['phase']+1 and d['at'] >= old['at'], 'phase sequence')
        require(all(prior[k] == old[k] for k in ('phase', 'mean', 'at', 'half')), 'prior estimate')
        same = script_id(old) == script_id(d)
        require(prior['same'] == same, 'prior identifier')
        comparisons = [row for row in rec['trials'] if row[0] == 'compare']
        if same:
            require(not comparisons and 'compareValues' not in rec, 'duplicate comparison')
        else:
            require(len(comparisons) == 1 and comparisons[0][-1] == before['plan'], 'wrong incumbent')
            require(prior['n'] == comparisons[0][1] == min(192, d['n']), 'paired size')
            if d['phase'] >= 2:
                require('switches' in d, 'missing crossover')
    if d['phase'] == PHASES['review']:
        require(bool(d.get('particles')) == bool(ASSUMED_PARTICLES.intersection(team.names)),
                'particle comparison coverage')
        require(d.get('actions', {}).get('n') == 128, 'input comparison coverage')
    winner, = [row for row in d['selection'] if row['winner']]
    match = [r for r in rec['trials'] if r[0] == 'select' and r[-1] == rec['plan']]
    require(len(match) == 1 and abs(winner['mean'] - match[0][2][0]) < .00551, 'selection score')
    require(winner['rate'] == match[0][4], 'selection reaction')


def load_roots(roots, phase):
    manifests = [json.loads((root/'manifest.json').read_bytes()) for root in roots]
    first = manifests[0]
    require(all(m == first for m in manifests), 'campaign, engine or settings changed')
    require(first['duration'] == DURATION and first['dropFrames'] == 360 and first['dropCount'] == 1
            and first['particles'] == 4 and first['levels'] == [8, 12, 16]
            and first['seedSpace'] == SEED_SPACE and first.get('freeC1') == sorted(FIRST_FREE)
            and first['phases'] == [s._asdict() for s in STAGES], 'unsupported campaign')
    by_phase = []
    for step in range(phase+1):
        matches = [p for p in roots if next(p.glob(f'*/*-{step}.json.gz'), None)]
        require(len(matches) == 1, f'expected a single source for phase {step}')
        by_phase.append(matches[0])
    return first, by_phase


def read_series(roots, team, gold, catalog, check_trials=False):
    series = []
    prev = None
    costs = Counter()
    discoveries = set()
    for i, root in enumerate(roots):
        rec = read_checkpoint(root, team.key, gold, i)
        d = audit_record(rec, team, gold, i, catalog, every_trial=check_trials)
        verify_chain(prev, rec, team)
        pre = d.get('prescreen', {})
        local = d.get('discovery')
        if local and local['version'] not in discoveries:
            discoveries.add(local['version'])
            costs.update(discovery=local['samples'], explored=local['measured'],
                         discoveryInvalid=local['invalid'], excluded=local['excluded'])
            if local.get('guided'):
                guide=local['guided']
                require(guide['groups']>0 and 0<guide['measured']<=guide['predicted'] and
                        0<=guide['added']<=guide['raced']<=guide['measured'] and
                        0<guide['samples']<=local['samples'], 'guided counts')
                costs.update(guidedPoints=1,guidedSamples=guide['samples'],guidedPredicted=guide['predicted'],
                             guidedMeasured=guide['measured'],guidedAdded=guide['added'],
                             guidedInvalid=guide.get('invalid',0),explored=guide['measured'],
                             excluded=guide.get('excluded',0))
            if local.get('refit'):
                fit = local['refit']
                require(0 < fit['samples'] <= local['samples'] and
                        0 <= fit['added'] <= fit['retained'] <= fit['raced'] <= fit['measured'],
                        'substat search counts')
                costs.update(refitPoints=1, refitSamples=fit['samples'], refitMeasured=fit['measured'],
                             refitAdded=fit['added'], explored=fit['measured'], excluded=fit['excluded'])
        if d.get('ordered'):
            v=d['ordered']
            n=d['search']
            require(i==PHASES['review'] and v['measured']>0 and v['warm']>0 and
                    v['sampled']>=2*(v['warm']+v['measured']) and v['nominees']==n['orderedOffers'] and
                    0<n['orderedFinalists']<=n['orderedScreened']<=v['nominees'],'ordered handoff')
            costs.update(discovery=v['sampled'],explored=v['warm']+v['measured'],orderedPoints=1,
                         orderedSamples=v['sampled'],orderedWarm=v['warm'],orderedMeasured=v['measured'],
                         orderedPredicted=v['predicted'],orderedFinalists=n['orderedFinalists'])
            if v.get('route'):
                costs.update(jointPredicted=v['jointPredicted'],jointScreened=v['jointScreened'],
                             jointReused=v['reused'],clockScreened=v['clockScreened'],
                             jointProfiles=v.get('probes',0),jointRefresh=v.get('refresh',0),
                             jointAxis=v.get('axisTested',0),jointTraining=v.get('trainingSamples',0),
                             jointFormer=int(v.get('legacy',False)),jointGear=v.get('gearPredicted',0))
        costs.update(server=d['samples']-pre.get('samples', 0), prescreen=pre.get('samples', 0),
                     trials=len(rec['trials']), invalid=d['invalid'], verified=d['n'],
                     candidates=d['candidates'])
        prev = rec
        series.append(d)
    return series, costs, prev


def rows_for_budget(points, gold, cap=False):
    """Stable ranking. In cap mode ties keep the cheapest measured budget."""
    choices = []
    for rows in points.values():
        options = [x for x in rows if x['gold'] == gold or cap and x['gold'] < gold]
        if options:
            choices.append(max(options, key=lambda d: (d['mean'], -d['gold'])))
    return sorted(choices, key=lambda d: (-d['mean'], d['gold'], d['team']))


def link(d, tab='gear'):
    return f"https://caomao.wiki/#view=board&team={d['team']}&g={d['gold']}&tab={tab}"


def row_header(t, gold):
    return [t.key, t.title, gold]


def fmt_name(catalog, k):
    return catalog['characters'][k]['name']


def digest(buf):
    return hashlib.sha256(buf).hexdigest()


def csv_bytes(rows):
    output = io.StringIO(newline='')
    csv.writer(output, lineterminator='\r\n').writerows(rows)
    return output.getvalue().encode('utf-8-sig')


def zip_write(bundle, name, data):
    # Stable entry timestamps make repeated exports of identical data byte-identical.
    info = zipfile.ZipInfo(name)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    bundle.writestr(info, data, compresslevel=5)


def replay_entry(d):
    return dict(config=d['script'], seed=d['scenes'][0]['seed'], n=d['n'],
                goal=BY_KEY[d['team']].goal, focus=0, detail=True)


def option_detail(d, x):
    return dict(x,team=d['team'],gold=d['gold'],phase=d['phase'],duration=d['duration'],at=d['at'])


def option_link(d, i):
    phase=f"&phase={d['phase']}" if d['phase'] < 3 else ''
    return link(d)+phase+f"&alt={i}&at={d['at']}"


class Tables:
    def __init__(self, catalog):
        self.c = catalog
        common = ['队伍编号', '队名', '实际金数']
        self.points = [common+[
            '流派', '角色', '120秒DPS', '95%半宽', '独立复测场数', '起始种子', '相对上一金DPS',
            '上一金差值95%半宽', '相对上一金比例', '预算内最佳实投', '预算内最高DPS', '首轮DPS',
            '相对首轮比例', '相对首轮判定', '相对上一轮判定', '上一轮配对差值', '配对95%半宽',
            '主指标', '达成率', '达成命中', '有效机会', '同类全部命中', '达成条件的伤害占比',
            '大合仪覆盖率', '主角色DPS', '主角色占比', '主角色每场E', '主角色每场Q',
            'Q内双E命中率', '双E后重击蒸发率', '前三重击满影率', '5球对4球差值', '产球差值95%半宽',
            '站场动作', '轮转角色', '本轮不同配置', '本轮模拟场数', '更新时间（北京时间）', '脚本SHA256', '详情']]
        self.members = [common+[
            '位置', '角色', '命座', '角色金数', '等级', '武器', '精炼', '武器金数', '四件套',
            '时之沙', '空之杯', '理之冠', '副词条', '副词条数', '双暴条数', '个人DPS', '伤害占比',
            '场均E', '前60秒Q', '后60秒Q', '总Q', '场均下落命中', '暴击率封顶前', '暴击伤害',
            '暴击率超出100%的部分', '伤害最高的技能', '对应DPS']]
        self.alternatives = [common+[
            '备选序号','是否改变金数分配','主案DPS','备选DPS','均值变化比例','备选95%半宽',
            '配对场数','主案同种子DPS','配对差值','配对差值95%半宽','配对变化比例','起始种子',
            *[f'{i}号位{tag}' for i in range(1,5) for tag in
              ('角色','命座','角色金数','武器','精炼','武器金数','等级')],
            '站场动作','脚本SHA256','详情']]
        self.history = [common+[
            '阶段', '北京时间', '实测DPS', '95%半宽', '独立复测场数', '较上轮差值', '较上轮幅度',
            '结论', '比较方式', '检验差值', '检验95%半宽', '仅换配装', '仅换配装95%半宽',
            '仅换动作', '仅换动作95%半宽', '交互项', '交互项95%半宽', '配置ID', '方案数', '阶段总场次']]
        self.actions = [common+[
            '阶段', '手法', '输入说明', '场数', '入选手法同种子DPS', '对照DPS', '对照减入选', '差值95%半宽',
            '站场者DPS', '关键反应率', '成功', '可附着或可判定', '总命中', '总E', '总Q',
            '双E命中', '第二次E后重击', '其中蒸发', '满印重击', '主动重击', '第1发满影率',
            '第2发满影率', '第3发满影率', '后续火重击命中数', '首个种子']]
        self.reactions = [common+['全队反应', '每场触发次数']]
        self.input_pairs = [common+[
            '阶段', '基准', '对照', '场数', '基准DPS', '对照DPS', '对照减基准', '变化幅度',
            '配对差值95%半宽', '对照相对基准', '起始种子']]
        self.teams = [['队伍编号', '队名', '成员', '流派', '最低金', '最高金', '档数', '起步DPS',
                       '8金DPS', '12金DPS', '16金DPS', '满金DPS', '最高DPS对应金数', '最高DPS',
                       '较首轮提升档数', '组队依据']]
        self.points_by_team = {}
        self.budgets = [['预算', '口径', '名次', '队伍编号', '队名', '实际花费', '120秒DPS', '95%半宽']]
        self.history_counts = Counter()
        self.cap_falls = []
        self.pairs = []
        self.by_first = []
        self.first = {}
        self.discoveries = set()

    def add_history(self, t, rows):
        prev = None
        for d in rows:
            compare = difference(prev, d)
            cross = d.get('switches', {})
            self.history.append(row_header(t, d['gold'])+[
                STAGES[d['phase']].label, date(d['at']), d['mean'], d['half'], d['n'],
                compare['delta'], pct(compare['ratio']), compare['kind'], compare['method'],
                compare['change'], compare['half'],
                *[cross.get(k, {}).get(v) for k in ('gear','inputs','interaction') for v in ('delta','half')],
                script_id(d), d['candidates'], d['samples']])
            self.history_counts[d['phase'], compare['kind']] += 1
            if prev is not None:
                self.pairs.append((prev, d, compare))
            if 'discovery' in d:
                self.discoveries.add(d['discovery']['version'])
            if 'ordered' in d:
                self.discoveries.add(d['ordered'].get('method','charge-tune-2'))
                if d['ordered'].get('route'):
                    self.discoveries.add(d['ordered']['route'])
            prev = d

    def add_alternatives(self,t,d):
        for i,x in enumerate(d.get('alternatives',[]),1):
            cells = []
            for pos,m in enumerate(x['members']):
                cells += [fmt_name(self.c,m['name']), m['cons'], x['cost'][2*pos],
                          self.c['weapons'][m['weapon']]['name'], m['refine'],
                          x['cost'][2*pos+1], m['level']]
            pair=x['paired']
            self.alternatives.append(row_header(t,d['gold'])+[
                i,'是' if x['different'] else '否',d['mean'],x['mean'],pct(x['mean']/d['mean']-1),
                x['half'],x['n'],x['ref'],pair['delta'],pair['half'],pct(pair['delta']/x['ref']),
                x['scenes'][0]['seed'],*cells,x['rotation']['field'],digest(x['script'].encode()),
                option_link(d,i)])

    def add_members(self, t, d):
        for i, (m, obs) in enumerate(zip(d['members'], d['scenes'][0]['members'])):
            name, weapon = m['name'], m['weapon']
            rolls = m['rolls']
            main_source = max(obs['sources'].items(), key=lambda kv: kv[1], default=('', 0))
            self.members.append(row_header(t, d['gold'])+[
                i+1, fmt_name(self.c, name), m['cons'], character_cost(name, m['cons'], self.c),
                m['level'], self.c['weapons'][weapon]['name'], m['refine'], m['refine']*weapon_cost(weapon, self.c),
                self.c['sets'][m['set']], *[STATS[s] for s in m['mains']],
                ' / '.join(f'{STATS[k]} {v}' for k, v in sorted(rolls.items())), sum(rolls.values()),
                rolls.get('cr', 0)+rolls.get('cd', 0), obs['dps'], pct(obs['dps']/d['mean']),
                obs['skill'], obs['early'], round(obs['burst']-obs['early'], 2), obs['burst'],
                obs['plunge'], pct(obs['cr']), pct(obs['cd']), pct(obs['overflow']), *main_source])

    def add_controls(self, t, d):
        if 'actions' not in d:
            return
        controls = d['actions']
        if 'pairs' in controls:
            check_pairs(controls)
            for a, b, x, y, delta, half in comparisons(controls):
                self.input_pairs.append(row_header(t,d['gold'])+[
                    STAGES[d['phase']].label, a, b, controls['n'], x, y, delta,
                    pct(delta/x), half, sig(delta, half), d['scenes'][0]['seed']])
        for case in controls['cases']:
            v = case['stats']
            shadows = [pct(x/n) if v.get('enabled') and n else ''
                       for x, n in zip(v.get('shadows', [0]*3), v.get('first', [0]*3))]
            self.actions.append(row_header(t,d['gold'])+[
                STAGES[d['phase']].label, case['name'], case['field'], controls['n'],
                controls['reference'], case['mean'], case['delta'], case['half'],
                v['personal'], pct(v['rate']), v['success'], v['eligible'], v['hits'], v['e'], v['q'],
                v.get('doubleHit'), v.get('follow') if 'doubleHit' in v else None, v.get('vaped'),
                v.get('full'), v.get('charges'), *shadows, v.get('follow') if 'shadows' in v else None,
                d['scenes'][0]['seed']])

    def add(self, team, series):
        d = series[-1]
        g = d['gold']
        entries = self.points_by_team.setdefault(team.key, [])
        prev = entries[-1] if entries else None
        entries.append(d)
        cap = max(entries, key=lambda row: row['mean'])
        s = d['scenes'][0]
        first = series[0]
        origin = difference(first if len(series)>1 else None, d)
        self.by_first.append((first, d, origin))
        self.first[team.key, g] = first
        recent = difference(series[-2] if len(series)>1 else None, d)
        diff = round(d['mean']-prev['mean'],3) if prev else None
        half = round(math.hypot(prev['half'], d['half']),3) if prev else None
        if prev and diff < 0:
            self.cap_falls.append((prev, d, diff, half))
        driver, control = s['members'][0], d.get('particles', {})
        y, hu = d['trace'].get('yanfei',{}), d['trace'].get('hutao',{})
        full = sum(row[-1] for row in hu.get('shadows', []))
        all_h = sum(map(sum, hu.get('shadows', [])))
        self.points.append(row_header(team,g)+[
            team.family, ' / '.join(fmt_name(self.c,k) for k in team.names), d['mean'], d['half'], d['n'],
            s['seed'], diff, half, pct(diff/prev['mean']) if prev else '', cap['gold'], cap['mean'], first['mean'],
            pct(origin['ratio']), origin['kind'], recent['kind'], d.get('prior',{}).get('delta'),
            d.get('prior',{}).get('halfDelta'), GOALS[team.goal], pct(s['rate']),
            s['success'], s['eligible'], s['hits'], pct(s['fraction']), pct(s['rite']),
            driver['dps'], pct(driver['dps']/d['mean']), driver['skill'], driver['burst'],
            pct(y['doubleHit']/y['bursts']) if y.get('bursts') else '',
            pct(y['followVape']/y['followUp']) if y.get('followUp') else '',
            pct(full/all_h) if hu.get('enabled') and all_h else '', control.get('delta'), control.get('half'),
            d['rotation']['field'], ' → '.join(fmt_name(self.c,team.names[i]) for i in d['rotation']['order']),
            d['candidates'],d['samples'],date(d['at']),digest(d['script'].encode()),link(d)])
        for tag, count in sorted(s['reactions'].items()):
            self.reactions.append(row_header(team,g)+[tag,count])
        self.add_members(team, d)
        self.add_alternatives(team,d)
        self.add_history(team, series)
        self.add_controls(team, first)
        if len(series)>1:
            self.add_controls(team, d)

    def finish(self):
        for key, rows in self.points_by_team.items():
            t = BY_KEY[key]
            by_gold = {d['gold']: d for d in rows}
            lo, hi = gold_range(t.names,self.c)
            require(list(by_gold) == list(range(lo,hi+1)), f'incomplete series {key}')
            peak = max(rows,key=lambda x:x['mean'])
            gains = sum(c['kind']=='提升' for _, d, c in self.by_first if d['team']==key)
            self.teams.append([key,t.title,' / '.join(fmt_name(self.c,k) for k in t.names),t.family,
                               lo,hi,len(rows),*[by_gold[g]['mean'] for g in (lo,8,12,16,hi)],
                               peak['gold'],peak['mean'],gains,t.rationale])
        low = min(rows[0]['gold'] for rows in self.points_by_team.values())
        high = max(rows[-1]['gold'] for rows in self.points_by_team.values())
        for g in range(low, high+1):
            for cap in (False, True):
                ranked = rows_for_budget(self.points_by_team, g, cap)
                for i, d in enumerate(ranked, 1):
                    self.budgets.append([g, '预算内最高' if cap else '恰好花完', i, d['team'],
                                         BY_KEY[d['team']].title,d['gold'],d['mean'],d['half']])

    def files(self):
        for k in ('points','teams','budgets','members','alternatives','history','actions','input_pairs','reactions'):
            rows = getattr(self,k)
            require(all(len(r)==len(rows[0]) for r in rows), f'wrong column count in {k}')
            yield k+'.csv', csv_bytes(rows)


def add_lab(archive, d):
    """Append the fixed-build comparisons without changing the archived score."""
    row, = json.loads(archive.read(f"kirara-120-c1-p0-{d['team']}-{d['gold']}.js"))
    actions = row.pop('actions', None)
    require(row == d and actions and actions['replays'] == d['n'], 'wrong survey control')
    require(actions['reference'] == d['mean'] and actions['n'] == d['n'], 'wrong reference')
    d['actions'] = actions
    return Counter(labReplays=actions['replays'], labSamples=actions['simulations'],
                   labCases=len(actions['cases']))


def summarize(tables, totals, manifest, phase):
    rows = [d for points in tables.points_by_team.values() for d in points]
    gains = [d for _, d, delta in tables.by_first if delta['kind']=='提升']
    dps_up = [delta['ratio'] for _,_,delta in tables.by_first if delta['ratio'] is not None]
    rises = sorted([(delta['ratio'], d['team'], d['gold'], delta['delta'])
                    for _,d,delta in tables.by_first if delta['kind']=='提升'], reverse=True)
    charged = [d['trace']['yanfei'] for d in rows if 'yanfei' in d['trace']]
    hu = [d['trace']['hutao'] for d in rows if d['trace'].get('hutao', {}).get('enabled')]
    differences = [d['particles'] for d in rows if 'particles' in d]
    return dict(
        phase=phase, meta=manifest, teams=len(tables.points_by_team), points=len(rows),
        firstMeasured=min(row['at'] for row in tables.first.values()), latest=max(row['at'] for row in rows),
        discoveryBatches=sorted(tables.discoveries),
        counts=dict(totals), verified=sum(d['n'] for d in rows),
        options=dict(count=len(tables.alternatives)-1,
                     points=sum(bool(d.get('alternatives')) for d in rows),
                     allocations=sum(any(x['different'] for x in d.get('alternatives',[])) for d in rows),
                     withinFive=sum(any(x['mean'] >= .95*d['mean'] for x in d.get('alternatives',[])) for d in rows),
                     samples=sum(x['n'] for d in rows for x in d.get('alternatives',[]))),
        distinctThisPhase=sum(d['candidates'] for d in rows),
        firstComparison=dict(total=len(gains), teams=len({d['team'] for d in gains}),
                             median=statistics.median(dps_up) if dps_up else None,
                             best=rises[:10],
                             kinds=dict(Counter(delta['kind'] for _, _, delta in tables.by_first))),
        comparisons=[dict(stage=i, kinds={tag:n for (j,tag),n in tables.history_counts.items() if i==j})
                     for i in range(phase+1)],
        cross=sum('switches' in d for _, d, _ in tables.pairs),
        cases=sum(len(d.get('actions',{}).get('cases',[])) for d in rows),
        inputPairs=len(tables.input_pairs)-1,
        losingGold=len(tables.cap_falls),
        losingOutsideInterval=sum(-diff>half for _,_,diff,half in tables.cap_falls),
        losingOverTwo=sum(-diff>prev['mean']*.02 for prev,_,diff,_ in tables.cap_falls),
        particles=dict(points=len(differences),
                       up=sum(z['delta']>z['half'] for z in differences),
                       down=sum(z['delta']<-z['half'] for z in differences)),
        yanfei=dict(points=len(charged), doubles=sum(a['doubleHit'] for a in charged),
                    bursts=sum(a['bursts'] for a in charged), vapes=sum(a['followVape'] for a in charged),
                    follow=sum(a['followUp'] for a in charged)),
        hutao=dict(points=len(hu), full=sum(r[-1] for a in hu for r in a['shadows']),
                   total=sum(sum(r) for a in hu for r in a['shadows'])),
    )


def export(roots, phase, out, bundle=None, survey=None, selected=TEAMS, check_trials=False):
    manifest, sources = load_roots(roots, phase)
    catalog = read_catalog()
    out.mkdir(exist_ok=True,parents=True)
    tables = Tables(catalog)
    totals = Counter()
    # Never expose a partially written result package as a completed one.
    tmp = bundle.with_name('.'+bundle.name+'.tmp') if bundle else None
    with (zipfile.ZipFile(survey) if survey else nullcontext()) as archive, \
         (zipfile.ZipFile(tmp, 'w') if tmp else nullcontext()) as z:
        hashes = {}
        def save(name, buf):
            hashes[name] = digest(buf)
            if z:
                zip_write(z,name,buf)

        jobs = io.BytesIO()
        extra = io.BytesIO()
        if archive is not None:
            head, = json.loads(archive.read('kirara-120-c1-p0.js'))
            require(head['origin']==manifest['engine'] and head['seedSpace']==SEED_SPACE,
                    'survey archive engine mismatch')
        for t in selected:
            low, high = gold_range(t.names,catalog)
            for g in range(low,high+1):
                try:
                    series, costs, latest = read_series(sources,t,g,catalog,check_trials)
                    if archive:
                        costs.update(add_lab(archive, series[0]))
                    totals.update(costs)
                    tables.add(t,series)
                    if z:
                        d = series[-1]
                        key = f'{t.key}/{g:02d}'
                        save('scripts/'+key+'.gcsim', d['script'].encode())
                        save('details/'+key+'.json', encode(d))
                        save('samples/'+key+'.json', encode(latest['values'][0]))
                        plans=dict(plan=latest['plan'],alternatives=latest.get('alternatives',[]))
                        save('options/'+key+'.json', encode(plans))
                        for i,x in enumerate(d.get('alternatives',[]),1):
                            save(f'options/{key}-{i}.gcsim',x['script'].encode())
                            extra.write(encode(replay_entry(option_detail(d,x)))+b'\n')
                        jobs.write(encode(replay_entry(d))+b'\n')
                except Exception as err:
                    raise ValueError(f'export failed for {t.key} at {g}: {err}') from err
        tables.finish()
        totals.update(samples=totals['prescreen']+totals['server']+totals['discovery'])
        info = summarize(tables,totals,manifest,phase)
        files = dict(tables.files())
        files['metrics.json'] = (json.dumps(info,ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode()
        from .report_text import report
        files['README.md'] = report(tables,info).encode()
        if z:
            files['replay.jsonl'] = jobs.getvalue()
            files['replay-alternatives.jsonl'] = extra.getvalue()
            files['catalog.json'] = encode(catalog)
        for name, data in files.items():
            atomic(out/name, data)
            save(name, data)
        checks = ''.join(f'{h}  {k}\n' for k, h in sorted(hashes.items())).encode()
        if z:
            zip_write(z, 'SHA256SUMS', checks)
        atomic(out/'SHA256SUMS', ''.join(f'{hashes[k]}  {k}\n' for k in sorted(files)).encode())
    if bundle:
        tmp.replace(bundle)
        checksum = hashlib.sha256()
        with bundle.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024), b''):
                checksum.update(block)
        atomic(bundle.with_suffix('.sha256'), f'{checksum.hexdigest()}  {bundle.name}\n'.encode())
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, action='append', required=True,
                        help='all phases in a single directory or one directory per phase')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--through', choices=PHASES, default='review')
    parser.add_argument('--survey', type=Path, help='verified survey control ZIP')
    parser.add_argument('--bundle', type=Path, help='ZIP with per-budget scripts, details and JSONL')
    parser.add_argument('--check-trials',action='store_true')
    parser.add_argument('--teams')
    args = parser.parse_args()
    selected = [BY_KEY[k] for k in args.teams.split(',')] if args.teams else TEAMS
    info = export(args.root, PHASES[args.through], args.out, args.bundle, args.survey,
                  selected, args.check_trials)
    print(json.dumps(dict(teams=info['teams'], points=info['points'], counts=info['counts']),
                     sort_keys=True))


if __name__ == '__main__':
    main()
