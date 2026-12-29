"""Link the post-selection checks and verify cross-file coverage of the completed reports."""
import argparse
from collections import defaultdict,Counter
from pathlib import Path
import re
from zipfile import ZipFile

from ..model import require
from .edition import DRIVERS,NAMES,QIXUAN,GROUP,prices
from .pool import read
from .practice import SWAP
from .race import fingerprint
from .replay import rows
from .report import ROLE,url,write_csv


def comparison(root,name,csv,multiple):
    count=0
    with ZipFile(root/(name+'-scripts.zip')) as z:
        terms=set(z.namelist())
        require(len(terms)==len(z.infolist()),'duplicate archive member')
        for d in rows(root,csv):
            path=d['脚本路径']
            require(path in terms and path.endswith('.gcsim') and '..' not in path and
                    fingerprint(z.read(path).decode())==d['脚本指纹'],'mismatched script '+path)
            terms.remove(path)
            count+=1
        require(not terms and count>0 and (not multiple or count==multiple),'incomplete comparison archive')
    return count


def changes(root):
    """Report sensible comparisons on fresh seeds, never use them to change a rank."""
    team={r[ROLE]:r for r in rows(root,'frontier.csv') if int(r['预算'])==4}
    trial=defaultdict(dict)
    seen=set()
    for r in rows(root,'sensitivity.csv'):
        who,g=r[ROLE],int(r['实投'])
        t,n=int(r['时长秒']),int(r['外部无元素微粒'])
        require(t in (120,180) and n in (0,len(range(361,60*t,360))) and
                (who,g,t,n) not in seen,'unexpected sensitivity scene')
        seen.add((who,g,t,n))
        if g==4:
            require(r['原榜链接']==team[who]['实投队伍链接'],'sensitivity uses a different roster')
            trial[who][t,bool(n)]=r
    checks={(NAMES[k],g,t,n) for k in DRIVERS for g in {prices(k).start,1,4,12,prices(k)[-1]}
            for t in (120,180) for n in (0,len(range(361,60*t,360)))}
    require(checks==seen,'missing sensitivity tests')
    timing=defaultdict(dict)
    for r in rows(root,'timing.csv'):
        timing[r[ROLE]].setdefault(int(r['切人帧']),r)
    reserve=defaultdict(dict)
    for r in rows(root,'recharge.csv'):
        who=r[ROLE]
        require(team[who]['实投队伍链接']==r['主案链接'],'wrong recharge parent')
        reserve[who][int(r['秒']),r['敌方掉球']=='有']=r
    personal={r[ROLE]:r for r in rows(root,'personal.csv') if int(r['实投'])==4}
    lines=['## 4 金队对循环条件的要求','',
           '固定各自的 4 金最高主案，另外用新种子做配对对照。第二列为看板的团队 DPS，单位为万。'
           '无球只关闭敌人的无元素微粒。第三到五列与 120 秒有球的同种子结果比较。'
           '最后一列单独把换人延迟从 12 帧调到 18 帧。其余输入保持不变。','',
           '| '+ROLE+' | 主案 | 120 秒无球 | 180 秒有球 | 180 秒无球 | 换人 18 帧 |',
           '| --- | ---: | ---: | ---: | ---: | ---: |']
    out=[]
    for k in DRIVERS:
        who=NAMES[k]
        lead=team[who]
        require(all(s in timing[who] for s in SWAP) and set(reserve[who])=={(120,True),(120,False),(180,False)},
                'missing timing or recharge checks')
        alt=timing[who][18]
        change=[float(trial[who][key]['相对120秒有球变化%']) for key in [(120,False),(180,True),(180,False)]]
        delay=100*float(alt['团队差值'])/float(timing[who][12]['团队DPS']) if alt['团队差值'] else None
        values=[f'[{float(lead["队伍DPS"])/10000:.2f}]({lead["实投队伍链接"]})',
                *[f'{x:+.1f}%' for x in change],
                (f'{delay:+.1f}%'+('' if alt[ROLE+'条件']=='通过' else ' *')) if delay is not None else '无法执行']
        lines.append('| '+who+' | '+' | '.join(values)+' |')
        er=reserve[who][120,False]
        own=personal[who]
        out.append([who,lead['实投最高队'],lead['队伍DPS'],lead['队伍95%半宽'],lead['该队'+ROLE+'个人DPS'],
                    own['个人优先阵容'],own['个人DPS'],own['对应队伍DPS'],*change,
                    round(delay,4) if delay is not None else '',alt[ROLE+'条件'],er['副词条调整'],
                    er['差值'],er['配对95%半宽'],lead['实投队伍链接'],own['详情链接']])
    write_csv(root/'overview.csv',['主C','4金最高队','团队DPS','团队95%半宽','该队个人DPS',
              '4金个人优先队','个人优先DPS','对应队伍DPS','120秒无球变化%','180秒有球变化%',
              '180秒无球变化%','换人18帧变化%','换人18帧站场条件','无球副词条调整','无球调整差值',
              '无球调整配对95%半宽','最高队链接','个人优先链接'],out)
    lines+=['','星号表示换人延迟改变后未达站场条件。小幅差异可能来自抽样波动。'
            '[对照总表](overview.csv)同时列出个人优先方案与无球时的充能调整。'
            '各项标准误与出手次数见[时长与掉球](sensitivity.md)、[实际起手与换人](rotations.md)和'
            '[无球充能](recharge.md)。','']
    return lines


def check_links(root):
    """Check links inside the package. Repository links are checked after download."""
    for file in root.glob('*.md'):
        for link in re.findall(r'\]\(([^)]+)\)',file.read_text(encoding='utf8')):
            target=link.split('#')[0]
            if target and not target.startswith(('https://','../')):
                require(not target.startswith('/') and '..' not in target and (root/target).exists(),
                        'broken link '+str(file)+' '+target)


def complete(root,native):
    meta=read(root/'run.json')['meta']
    require(meta['edition']==GROUP and tuple(meta['drivers'])==DRIVERS and not meta['demo'],'wrong cohort')
    counts=Counter()
    for name in ['operators','grid','four','five','personal','partners','screen','sensitivity','rotations',
                 'recharge','matched' if QIXUAN else 'comparison']:
        require((root/(name+'.md')).stat().st_size>64,'missing report '+name)
    controls=read(root/'operators.json')
    require(controls['n']==sum(1 for r in rows(root,'operators.csv'))==
            sum(1 for r in rows(root,'grid.csv')),'mismatched paired cohorts')
    counts['grid']=comparison(root,'grid','grid-cases.csv',controls['n']*4)
    counts['substitutions']=comparison(root,'substitutions','substitutions-cases.csv',None)
    for tag,n in [('joint',2),('duo',8)]:
        counts[tag]=comparison(root,tag,tag+'-cases.csv',None)
        tested={(r['队伍ID'],r['脚本指纹'],r['起始种子'],r['复测场数']) for r in rows(root,tag+'-cases.csv')}
        seen=Counter()
        for r in rows(root,tag+'.csv'):
            seen[r[ROLE]]+=1
            for kind in ('原','新'):
                require((r[kind+'队伍ID'],r[kind+'脚本指纹'],r['起始种子'],r['复测场数']) in tested,
                        'missing paired result '+tag)
        require(seen==Counter({NAMES[k]:n for k in DRIVERS}),'incomplete holdout '+tag)
        if tag=='joint':
            eligible={r['新队伍ID'] for r in rows(root,'joint.csv')}
            for r in rows(root,'joint-factors.csv'):
                eligible.remove(r['队伍ID'])
                for v in ('原案','只改循环','只改配装','新案'):
                    require((r['队伍ID'],r[v+'脚本指纹'],r['起始种子'],r['复测场数']) in tested,
                            'missing cross-check for '+v)
            require(not eligible,'missing factor analysis')
    groups=Counter(row[ROLE] for row in rows(root,'substitutions.csv'))
    require(len(groups)==len(DRIVERS) and min(groups.values())>0 and
            sum(groups.values())<counts['substitutions'],'missing substitution control')
    versions={(r['队伍ID'],int(r['实投'])):r for r in rows(root,'revisions.csv')}
    ablations=set()
    for row in rows(root,'modules.csv'):
        version=versions[row['队伍ID'],4]
        key=(row['队伍ID'],row['仅回退项'])
        require(key not in ablations and all(row[c]==version[c] for c in ('起始种子','计划场数','脚本指纹')),
                'inconsistent module comparison')
        ablations.add(key)
    counts['modules']=len(ablations)
    require(counts['modules']==sum(meta['ablation']['counts'].values()),'missing module rows')
    require(len(versions)==meta['allocations']['teams']+3*len(DRIVERS),'incomplete version experiment')
    for r in rows(root,'configs.csv'):
        key=r['队伍ID'],int(r['实投'])
        if key in versions and r['方案序号']=='0':
            entry=versions.pop(key)
            require(entry['脚本指纹']==r['脚本指纹'] and entry['起始种子']==r['起始种子'] and
                    int(entry['计划场数'])<=int(r['复测场次']),'version comparison differs from primary')
            counts['matchedVersions']+=bool(entry['V1团队DPS'])
    require(not versions,'unknown version comparison')
    if QIXUAN:
        counts['matched']=comparison(root,'matched','matched-cases.csv',sum(5 for r in rows(root,'matched.csv')))
    else:
        counts['comparison']=comparison(root,'comparison','comparison.csv',None)
    gold=meta['allocations']
    good=Counter()
    missing=0
    for r in rows(root,'allocations.csv'):
        spend=tuple(int(r[str(i)+'号位'+kind+'投入']) for i in range(1,5) for kind in ('角色','武器'))
        key=r['队伍ID']
        require(sum(spend)==4 and good[key,spend]==0,'duplicate expenditure or different price')
        good[key,spend]+=1
        if not int(r['该分配合格方案数']):
            require(not r['队伍DPS'] and not r['链接'],'invalid fallback to another split')
            missing+=1
        else:
            require(r['链接'].startswith(url(key,4)) and float(r['队伍DPS'])>0,'wrong allocation link')
    require(len(good)==gold['possible'] and len(good)-missing==gold['published'],'wrong expenditure totals')
    results=native.read_text(encoding='utf8')
    counts['native']=results.count('--- PASS: TestPublishedFieldScripts/')
    require(counts['native']==4*len(DRIVERS) and results.strip().endswith('PASS') and
            'FAIL' not in results,'missing native verification')
    overview=changes(root)
    file=root/'README.md'
    marker='## 循环与搜索复核'
    body=file.read_text(encoding='utf8').partition(marker)[0].rstrip()
    reference=('[原看板同队重搜](matched.md)比较原配装与原循环、只改一项、同队重搜及换队。'
               if QIXUAN else '[米提亚和安娜的旧脚本](comparison.md)同时复跑原自动、原定向与本轮方案。')
    lines=[body,'',marker,'',
           '- [新版强队放回旧版](revisions.md)固定当前队伍和脚本，单独比较启玄调整前后。',
           '- [一次回退一项](modules.md)分开比较角色技能、武器和启玄组队规则对 4 金主案的影响。',
           '- '+reference,
           '- [保持候选数不变](operators.md)比较短搜方法。[加大搜索量](grid.md)单独比较追加配装和操作搜索的收益。',
           '- [只换一位队友再优化](substitutions.md)给出扩队前后首选的同种子对照，另列每支新队相对直接来源的变化。',
           '- [同时换两位队友](duo.md)比较双换候选、直接来源队和此前领先队。[固定四人继续优化](joint.md)比较配装与操作联合调整的收益。',
           '- [首场动作帧表](inputs.csv)与[切人延迟明细](timing.csv)可按站场者查看。',
           f'- 通过模拟器原生接口重新核对每人最低、4、12 和最高实投的 {counts["native"]} 套主案。'
           '团队与个人 DPS 均与报告在显示精度内一致。'
           '各项补充实验单独统计，不计入主榜模拟总场次。','',*overview]
    file.write_text('\n'.join(lines),encoding='utf8')
    check_links(root)
    print('checked reports',GROUP,dict(counts),'spend rows',len(good),'missing',missing)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('--native',type=Path,required=True)
    a=parser.parse_args()
    complete(a.report,a.native)
