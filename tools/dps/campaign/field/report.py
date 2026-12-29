"""Produce portable summaries of the sealed 120-second verification data."""
import argparse
import csv
import json
from zipfile import ZipFile,ZIP_DEFLATED
from pathlib import Path

from ..model import require
from .batch import digest
from .edition import GROUP,QIXUAN,prices,driver_prices,rite
from .pool import DRIVERS, read
from .publish import DIRECT, PREFIX
from .race import fingerprint
from .release import payload

HOME='https://caomao.wiki/?edition='+GROUP
ROLE='站场角色' if QIXUAN else '主 C'
STAT={'hp%':'生命%','atk%':'攻击%','def%':'防御%','er':'充能','em':'精通','cr':'暴击','cd':'暴伤',
      'heal':'治疗','cryo%':'冰伤','anemo%':'风伤','electro%':'雷伤','geo%':'岩伤',
      'dendro%':'草伤','hydro%':'水伤','pyro%':'火伤','phys%':'物伤'}


def url(key,g):
    return f'{HOME}#view=board&team={key}&g={g}'


def write_csv(path,header,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow([s.replace('主C',ROLE) for s in header])
        for row in rows:
            require(len(row)==len(header),'wrong CSV length')
            writer.writerow(row)


def best(candidates,field='mean'):
    return max(candidates,key=lambda d:(d[field],-d['gold']))


def overview(k):
    p=prices(k)
    return (p.start,4,8,12,16,24,p[-1])


def write_configs(out,index,read_detail):
    """Include every verified build, including the paired alternatives."""
    catalog=index['catalog']
    char=lambda k:DIRECT.get(k,catalog['characters'][k]['name'])
    with ZipFile(out/'scripts.zip','w',compression=ZIP_DEFLATED,compresslevel=6) as z, \
            (out/'configs.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['队伍ID','实投','方案序号','类型','个人优先','满足小合仪组队条件','阵容','队伍DPS',
                         '团队95%半宽','个人DPS','个人95%半宽','站场秒','复测场次','起始种子','同队主案配对DPS',
                         '配对差值','配对差95%半宽','动作','脚本指纹','脚本路径','详情链接','覆盖档位',
                         '大合仪平均触发次数','大合仪覆盖率',
                         *[f'{i}号位{label}' for i in range(1,5) for label in
                           ('角色','等级','命座','武器','精炼','圣遗物','主词条','有效副词条','DPS','站场秒')]])
        count=0
        for team in index['teams']:
            key=team['id']
            names=team['names']
            for point in team['points']:
                g=point[0]
                d=read_detail(f'{key}-{g}')
                for i,c in enumerate([d,*d['alternatives']]):
                    path=f'{names[0]}/{key}/{g:02d}-{i}.gcsim'
                    z.writestr(path,c['script'])
                    scene=c['scenes'][0]
                    lead=scene['members'][0]
                    gear=[]
                    for m,stat in zip(c['members'],scene['members']):
                        gear.extend([char(m['name']),m['level'],m['cons'],
                                     catalog['weapons'][m['weapon']]['name'],m['refine'],catalog['sets'][m['set']],
                                     '/'.join(STAT.get(x,x) for x in m['mains']),
                                     ' '.join(f'{STAT.get(x,x)}×{n}' for x,n in m['rolls'].items()),
                                     stat['dps'],stat['field']])
                    link=url(key,g)+(f'&alt={i}&at={d["at"]}' if i else '')
                    paired=c.get('paired',{})
                    writer.writerow([key,g,i,'追加分配' if c.get('supplement') else '同金对照' if i else '主案','是' if c.get('personalPick') else '',
                                     '是' if rite(names) else '否',' / '.join(map(char,names)),c['mean'],c['half'],
                                     lead['dps'],lead['half'],lead['field'],c['n'],scene['seed'],c.get('ref',c['mean']),
                                     paired.get('delta',0),paired.get('half',0),c['rotation']['field'],
                                     fingerprint(c['script']),path,link,'重点档' if team.get('milestones') else '逐金',
                                     scene.get('activations',''),scene.get('rite',''),*gear])
                    count+=1
    require(count==index['total']+index['meta']['stages'][-1]['alts'],'missing configurations')
    return count


def table_rows(person,points,g):
    current=[d for d in points if d['gold']==g]
    eligible=[d for d in points if d['gold']<=g]
    d=best(current)
    m=d['scenes'][0]['members'][0]
    own=best(current,'personal')
    cap=best(eligible)
    cap_own=best(eligible,'personal')
    return [person,g,len(current),d['title'],d['mean'],d['half'],d['personal'],m['half'],
            round(100*d['personal']/d['mean'],3),m['field'],d['n'],url(d['team'],g),
            own['title'],own['personal'],own['mean'],url(own['team'],g),
            cap['gold'],cap['title'],cap['mean'],cap['personal'],url(cap['team'],cap['gold']),
            cap_own['gold'],cap_own['title'],cap_own['personal'],url(cap_own['team'],cap_own['gold'])]


def export(directory,manifest,out):
    sealed=read(manifest)
    def get(name):
        path=directory/(PREFIX+name+'.js')
        require(digest(path)==sealed['files'][path.name],'changed export '+path.name)
        return payload(path)
    index=get('index')
    meta=index['meta']
    live=get('live')
    require(not meta['demo'] and live['status']=='complete' and meta['lock']==sealed['lock'],'unsealed release')
    out.mkdir(exist_ok=True,parents=True)
    scripts=out/'scripts'
    scripts.mkdir(exist_ok=True)
    catalog=index['catalog']
    configs=write_configs(out,index,get)
    char=lambda k:DIRECT.get(k,catalog['characters'][k]['name'])
    records={k:[] for k in DRIVERS}
    rosters=[]
    all_rows=[]
    builds=[]
    full_rows=[]
    for team in index['teams']:
        k=team['names'][0]
        title=' / '.join(map(char,team['names']))
        extent='重点档' if team.get('milestones') else '逐金'
        rosters.append([char(k),team['id'],title,extent,'是' if rite(team['names']) else '否',
                        team['min'],team['max'],len(team['points']),' / '.join(str(p[0]) for p in team['points']),
                        url(team['id'],4)])
        for point in team['points']:
            g=point[0]
            key=team['id']
            d=get(f'{key}-{g}')
            d['title']=title
            d['top']=team['max']
            scene=d['scenes'][0]
            m=scene['members'][0]
            d['personal']=m['dps']
            require(d['mean']==point[1] and d['personal']==point[13] and d['n']==point[6],'invalid detail')
            all_rows.append([char(k),key,title,team['min'],team['max'],g,d['mean'],d['half'],
                             m['dps'],m['half'],round(100*m['dps']/d['mean'],3),m['field'],
                             d['first'],d['longest'],m['normal'],m['charge'],m.get('aim',0),
                             m.get('plungeInput',0),m['skill'],m['burst'],
                             d['n'],scene['seed'],point[12],d['rotation']['field'],url(key,g),extent,
                             scene.get('activations',''),scene.get('rite','')])
            for i,(a,b) in enumerate(zip(d['members'],scene['members'])):
                gear=[char(a['name']),a['level'],a['cons'],catalog['weapons'][a['weapon']]['name'],
                      a['refine'],catalog['sets'][a['set']],*[STAT.get(x,x) for x in a['mains']],
                      ' '.join(f'{STAT.get(x,x)}×{n}' for x,n in a['rolls'].items())]
                builds.append([key,g,char(k),i+1,*gear,b['dps'],b['half'],b['field'],b['skill'],b['burst'],
                               round(b['dps']*100/d['mean'],3),url(key,g)])
            if g==team['max']:
                full_rows.append([char(k),title,g,d['mean'],d['half'],m['dps'],m['half'],m['field'],
                                  d['n'],url(key,g)])
            # Keep only columns needed by the summary or the single locked
            # personal contender. Each full replay can take hundreds of KB.
            def slim(v):
                result={a:v[a] for a in ('personalPick','n','mean','half','script','paired','personalDelta')
                        if a in v}
                s=v['scenes'][0]
                result['scenes']=[dict(seed=s['seed'],members=[{a:s['members'][0][a] for a in ('dps','half','field')}])]
                result['rotation']=dict(field=v['rotation']['field'])
                return result
            records[k].append(dict(slim(d),title=title,top=team['max'],personal=m['dps'],gold=g,team=key,
                                   members=[dict(cons=x['cons']) for x in d['members']],
                                   alternatives=[slim(v) if v.get('personalPick') else None for v in d['alternatives']]))
    require(len(all_rows)==index['total'] and len(builds)==4*len(all_rows),'missing rows')
    rows=[table_rows(char(k),records[k],g) for k in DRIVERS for g in prices(k)]
    write_csv(out/'frontier.csv',[
        '主C','预算','实投队数','实投最高队','队伍DPS','队伍95%半宽','该队主C个人DPS','个人95%半宽',
        '个人占比%','主C站场秒','复测场次','实投队伍链接','实投个人最高队','实投个人最高DPS','对应队伍DPS',
        '实投个人链接','预算内实投','预算内最高队','预算内队伍DPS','预算内最高队的主C个人DPS','预算内队伍链接',
        '预算内个人最高实投','预算内个人最高队','预算内个人最高DPS','预算内个人链接'],rows)
    write_csv(out/'teams.csv',[
        '主C','队伍ID','阵容','起步金数','满配金数','实投','队伍DPS','队伍95%半宽','个人DPS','个人95%半宽',
        '个人占比%','站场秒','伤害最高场次','站场最久场次','普攻次数','重击次数','瞄准次数','下落输入','战技次数','爆发次数',
        '复测场次','起始种子','脚本ID','主C动作','链接','覆盖档位','大合仪平均触发次数','大合仪覆盖率'],all_rows)
    write_csv(out/'rosters.csv',['主C','队伍ID','阵容','覆盖档位','满足小合仪组队条件','起步金数','满配金数',
                                 '实测档数','实测金数','4 金链接'],rosters)
    write_csv(out/'builds.csv',[
        '队伍ID','实投','主C','位置','角色','等级','命座','武器','精炼','套装','沙','杯','冠','有效副词条',
        '个人DPS','95%半宽','站场秒','战技次数','爆发次数','个人占比%','链接'],builds)
    write_csv(out/'full.csv',[
        '主C','阵容','满配实投','队伍DPS','队伍95%半宽','个人DPS','个人95%半宽','站场秒','复测场次','链接'],
        full_rows)
    lines=['# '+('启玄与联动队伍' if QIXUAN else '七位主 C')+'的逐金 DPS','',
           f'[逐金总览]({HOME}#view=changes) · [个人榜]({HOME}#view=changes&by=personal) · '
           f'[全部队伍]({HOME}#view=rank) · [复测记录]({HOME}#view=runs)','',
           f'本轮共 {len(index["teams"])} 队、{index["total"]:,} 个队伍实投档、{configs:,} 套复测方案。'
           f'[阵容清单](rosters.csv)中，{len(index["teams"])-meta.get("milestones",0)} 队逐金重搜，'
           f'{meta.get("milestones",0)} 队复测起步、4、8、12、24 金及各队满配中的可用档位。'
           '不补算或插值未测金数。'
           '自动初筛后补入手选阵容、配装与技能轴。每列选择该主 C 在该实投下队伍 DPS 最高的已复测主案。表中单位为万 DPS，括号内是同队主 C 的个人 DPS。'
           '选中数字可查看详情。各列允许换队。','',
           '| 主 C | 最低实投 | 4 金 | 8 金 | 12 金 | 16 金 | 24 金 | 最高实投 |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    def cell(d):
        return f'[{d["mean"]/1e4:.2f}（{d["personal"]/1e4:.2f}）]({url(d["team"],d["gold"])})'
    def cost(k,g):
        return best(d for d in records[k] if d['gold']==g)
    for k in DRIVERS:
        data=[cost(k,g) for g in overview(k)]
        lines.append('| '+char(k)+' | '+' | '.join(cell(d)+(f' · {d["gold"]} 金' if j in (0,6) else '')
                                                  for j,d in enumerate(data))+' |')
        for d in data:
            if d['gold'] in (prices(k).start,4,12,prices(k)[-1]):
                (scripts/f'{k}-{d["gold"]}.gcsim').write_text(d['script'],encoding='utf8')
    lines+=['','## 4 金的具体阵容','',
            '队伍和个人列给出每秒伤害均值 ± 95% 抽样区间半宽。命座按队伍顺序，脚本含每个成员的武器、圣遗物、属性与条件动作。','',
            '| 阵容 | 命座 | 队伍 | 主 C | 占比 | 站场 | 脚本 |',
            '| --- | --- | ---: | ---: | ---: | ---: | --- |']
    for k in DRIVERS:
        d=cost(k,4)
        stats=d['scenes'][0]['members'][0]
        cons=' / '.join('C'+str(m['cons']) for m in d['members'])
        lines.append(f'| [{d["title"]}]({url(d["team"],4)}) | {cons} | {d["mean"]:,.0f} ± {d["half"]:,.0f} '
                     f'| {stats["dps"]:,.0f} ± {stats["half"]:,.0f} | {stats["dps"]/d["mean"]:.1%} '
                     f'| {stats["field"]:.1f} 秒 | [下载](scripts/{k}-4.gcsim) |')
    lines+=['','## 满配与预算内最高','',
            '队伍满配指四人满命、四把限定五星武器精五、全员 100 级。限定角色人数和一命减免决定各队满配金数。'
            '48 金实投只比较能够花到 48 金的队伍。预算内最高允许少花，比较所有已复测主案。','',
            '| 主 C | 4 金胜出阵容的满配 | 满配金数 | 各队满配中的最高队伍 | 满配金数 | 48 金内最高队伍 | 实投 |',
            '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for k in DRIVERS:
        t=cost(k,4)
        same=next(d for d in records[k] if d['team']==t['team'] and d['gold']==d['top'])
        full=best(d for d in records[k] if d['gold']==d['top'])
        cap=best(records[k])
        lines.append(f'| {char(k)} | {cell(same)} | {same["gold"]} | {cell(full)} | {full["gold"]} | {cell(cap)} | {cap["gold"]} |')
    stages=meta['stages']
    lines+=['','## 样本与复现','',
            f'总计 {live["samples"]:,} 场。主案独立复测 {stages[-1]["n"]:,} 场，'
            f'每档 {min(meta["samples"]):,} 至 {max(meta["samples"]):,} 场。独立复测前已锁定主案和同金对照。'
            '同金对照可能在复测中领先，保留对照结果，不调换主案。','',
            '| 阶段 | 成功模拟场次 | 拒绝的输入或未通过的方案 |','| --- | ---: | ---: |']
    for step in stages:
        lines.append(f'| {step["label"]} | {step["samples"]:,} | {step.get("errors",0):,} |')
    lines+=['',
        f'- [{len(driver_prices())} 个主 C × 实投档](frontier.csv)同时列出实投与预算内的队伍、个人第一。个人第一在面向队伍 DPS 调优的主案间比较。',
        '- [各队全部金档](teams.csv)含复测种子、动作、站场和角色伤害第一的场次。[各成员配装](builds.csv)与[固定队满配](full.csv)可按队伍 ID 或阵容查看。',
        '- [各档配置](configs.csv)含同金对照、全员配装、个人输出和配对差值，可用行内路径在[全部复测脚本](scripts.zip)中查找对应文件。',
        '- [关键档脚本](scripts/)覆盖每位主 C 在最低实投、4 金、12 金、最高实投的队伍最高主案。精确复算需对应版本及 CSV 中的起始种子，逐场使用连续种子。',
        '- [计算流程与口径](../../tools/dps/campaign/field/README.md) · [视频时刻、机制与估算项](../../PLACEHOLDER_FRAMES.md)。',
        '',
        '每场 120 秒，单体 100 级、初始全抗 10%，实收 19 颗无元素微粒。主 C 平均站场至少 32.4 秒且最长。每人平均至少施放 2 次战技或爆发。'
        +('站场角色平均至少 4 次普攻、重击、瞄准或下落输入。允许队友的个人伤害更高。' if QIXUAN
          else '主 C 平均至少 4 次普攻或重击，个人伤害最高。')
        +f'本版共尝试 {meta["coverage"]["teams"]:,} 种含站场标识的阵容。只对入围队展开逐金搜索。区间只反映抽样波动，无法证明全局最优。',
        '',
        ('[7.3.52 技能改动](../../character_imports/7.3.52/README.md)中，重云重击帧、萍末与青枰的产球和部分动作帧、甘雨巨大冰棱间隔仍含估算。'
         '小合仪按角色特性判断。大合仪覆盖率按模拟中实际生效的帧数计算。' if QIXUAN else
         '桑多涅与奥黛塔使用视频录帧。桑多涅部分后续射线、过载附着窗口和集束、奥黛塔表外的终奏间隔、薇丝纳未武装动作等含估算。赛诺避开未校准的步行取消，莱欧斯利部分增益快照时点待实测。新版本可能改变结果。'),
        '',f'- 模拟器 SHA-256 `{meta["engine"]}`',f'- 配置锁 SHA-256 `{meta["lock"]}`',
        f'- 角色与装备目录 SHA-256 `{meta["catalog"]}`',f'- 公开文件清单 SHA-256 `{digest(manifest)}`','']
    if 'starts' in meta:
        require(digest(out/'starts.json.gz')==meta['starts'],'wrong warm-start file')
        lines+=['## 用这些方案继续搜索','',
                '[续搜文件](starts.json.gz)含已通过复测的全部配装和操作参数，不含成绩。'
                '指定站场角色、队伍 ID 或新阵容后，可在相同金数再搜，也可以给重点档队补搜其他金数。'
                '用法见[搜索器说明](../../tools/dps/campaign/field/README.md#从公开配置续搜)。','',
                f'- 续搜文件 SHA-256 `{meta["starts"]}`','']
    if index.get('specialists'):
        from .personal_report import export_personal
        export_personal(index,records,out)
        lines[3:3]=['[个人优先搜索](personal.md)单独优化主 C 本人输出，提供逐金脚本、同队配对差值与 4 金取舍。','']
    if 'controls' in meta:
        from .practical import export_controls
        export_controls(index,get,out)
        lines[3:3]=['[4 金配装限制](four.md)比较全四星武器、起步命座、队友不追加投入等条件下的方案。','']
        if 'allocations' in meta:
            a=meta['allocations']
            lines[3:3]=[f'[4 金逐队分配](allocations.csv)列出 {a["possible"]:,} 种花费组合，'
                        f'{a["published"]:,} 种有通过复测的配置。','']
    if 'increment' in meta:
        from .increment_report import export_steps
        export_steps(index,get,out)
        lines[3:3]=['[第 5 金投给谁](five.md)固定 4 金主案的阵容、圣遗物与操作，逐人对比命座和武器。','']
    if index['teams'][0].get('screen'):
        from .recall import export as export_recall
        from .partners_report import export as export_partners
        export_recall(index,get,out)
        export_partners(index,get,out)
        lines[3:3]=['[换一位队友](partners.md)列出同实投、同站场、只换一个位置的方案，以及启玄角色在队中的作用。','']
        lines[3:3]=['[初筛漏掉了哪些队](screen.md)列出每位 4 金最高主案在首次全池筛选中的位置。','']
    (out/'README.md').write_text('\n'.join(lines).replace('主 C',ROLE),encoding='utf8')
    (out/'run.json').write_text(json.dumps(dict(meta=meta,live={k:v for k,v in live.items() if k!='recent'}),
                                          ensure_ascii=False,indent=2),encoding='utf8')
    print(len(records),'drivers',len(rows),'prices',len(all_rows),'team points',len(builds),'member rows')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('directory','manifest','out'):
        ap.add_argument('--'+k,required=True,type=Path)
    a=ap.parse_args()
    export(a.directory,a.manifest,a.out)
