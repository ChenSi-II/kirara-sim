"""Recheck previous 4-gold scripts after sealing the assisted field edition.

Only compare rotations across the same roster, always in the receiving
build's member order. Different rosters only get a whole-script comparison.
This module is not imported by the optimiser.
"""
import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import re
from zipfile import ZipFile,ZIP_DEFLATED

from ..live.bench import Bench, stable_seed
from ..live.controls import contrast
from ..model import require
from .batch import digest
from .pool import VERSION, read, valid_performance
from .publish import DIRECT, PREFIX
from .race import fingerprint
from .release import payload
from .report import write_csv, url
from .sensitivity import scenario


@dataclass(frozen=True)
class Reference:
    title: str
    slug: str
    path: str
    driver: str


REFERENCES=(
    Reference('米提亚旧自动','mitya-auto','mitya-search-2026-12-27/free.gcsim','mitya'),
    Reference('米提亚旧定向','mitya-focus','mitya-search-2026-12-27/tight.gcsim','mitya'),
    Reference('安娜旧自动','anastasya-auto','anastasya-search-2026-12-27/roster-120.gcsim','anastasya'),
    Reference('安娜旧定向','anastasya-focus','anastasya-4g-2026-12-27/diona.gcsim','anastasya'),
)


def split(script):
    gear,sep,body=script.partition('\nactive ')
    names=re.findall(r'^([a-z0-9]+) char ',gear,re.M)
    require(len(names)==len(set(names))==4 and sep and 'while 1 {' in body,'unrecognised script')
    return gear,sep+body,names


def compose(kit,play):
    gear,_,members=split(kit)
    _,actions,names=split(play)
    require(set(members)==set(names) and members[0]==names[0],'cannot exchange actions across lineups')
    return gear+actions


def align(script):
    return re.sub(r'^(odette|sandrone) char lvl=',r'\1 char +params=[community_frames=1] lvl=',script,flags=re.M)


def performances(bench,script,n,seed,*,swap=12,personal_series=False):
    require(type(swap) is int and 0<=swap<=60,'invalid swap timing')
    config=scenario(script,n,120,True).replace('swap_delay=12 ',f'swap_delay={swap} ',1)
    r=bench.run(config,n,seed,'',True,per_member=True)
    require(r['trace']['particleCount']==19*n,'mismatched supply')
    for i,x in enumerate(r['values']):
        require(abs(sum(m['dpsValues'][i] for m in r['members'])-x)<.0001,'bad attribution')
    m=r['members'][0]
    return dict(n=n,seed=seed,team=round(r['mean'],3),personal=round(m['damage']/120/n,3),
                half=round(r['sd']*1.96/math.sqrt(n),3),field=round(m['fieldFrames']/60/n,3),
                valid=valid_performance(r),bursts=[round(q['bursts']/n,3) for q in r['members']],
                values=r['values'],**({'individual':m['dpsValues']} if personal_series else {}))


def compare(directory,manifest,binary,reports,out,n):
    require(2<=n<=10000,'invalid sample count')
    sealed=read(manifest)
    require(sealed['engine']==digest(binary),'different engine')
    def get(stem):
        f=directory/(PREFIX+stem+'.js')
        require(digest(f)==sealed['files'][f.name],'unsealed result')
        return payload(f)
    idx=get('index')
    require(idx['meta']['demo'] is False and idx['meta']['lock']==sealed['lock'],'need a final release')
    def cost4(t):
        return next(p[1] for p in t['points'] if p[0]==4)
    out.mkdir(exist_ok=True,parents=True)
    bench=Bench(binary)
    tests=[]
    replays={}
    lines=['# 米提亚与安娜的旧脚本对照','',
           '自动初筛没有使用旧成绩。后续定向优化纳入了两支旧定向队、配装和手法，因此这些方案是基准，不能当作盲测。'
           f'这里在本轮引擎上统一复跑 4 金、120 秒、19 颗外部微粒，每种方案 {n:,} 场，组内配对使用相同种子。'
           '旧脚本只为奥黛塔启用本轮录帧，保留原有队伍、配装、条件动作与成员顺序。'
           '旧自动搜索和米提亚定向使用每人最多 32 条有效副词条。安娜旧定向与本轮按属性种数至多 36 条。'
           '结果差额包含候选范围和配装差异，不适合直接解释为搜索算法的提升。','',
           '| 对照来源 | 旧方案重跑 | 本轮最高队 | 配对差 ± 95% 半宽 | 本轮同阵容 | 同阵容只换循环 |',
           '| --- | ---: | ---: | ---: | ---: | ---: |']
    catalog=idx['catalog']
    try:
        for ref in REFERENCES:
            path=reports/ref.path
            prev=path.read_text(encoding='utf-8-sig')
            script=align(prev)
            names=split(script)[2]
            require(names[0]==ref.driver and script!=prev,'unexpected reference')
            teams=[t for t in idx['teams'] if t['names'][0]==ref.driver]
            winner=max(teams,key=cost4)
            same=next((t for t in teams if set(t['names'])==set(names)),None)
            best=get(winner['id']+'-4')['script']
            seed=stable_seed(VERSION,'historical',ref.driver,4)
            cases={'旧方案':script,'本轮最高':best}
            if same:
                auto=get(same['id']+'-4')['script']
                cases.update({'本轮同队':auto,'原配装与本轮循环':compose(script,auto),
                              '本轮配装与原循环':compose(auto,script)})
            records={}
            for tag,s in cases.items():
                if s not in records:
                    records[s]=performances(bench,s,n,seed)
            base=records[script]
            leading=records[best]
            gap=contrast(base['values'],leading['values'])
            def absolute(x):
                return f'{x["team"]:,.0f}（{x["personal"]:,.0f}）'
            def link(t,score):
                return f'[{absolute(score)}]({url(t["id"],4)})'
            def reference(tag):
                r=records[cases[tag]]
                return absolute(r)+('' if r['valid'] else ' *')
            partner=link(same,records[auto]) if same else '未入围'
            changed=reference('原配装与本轮循环') if same else '—'
            lines.append(f'| [{ref.title}](../{ref.path}) | {absolute(base)} | {link(winner,leading)} '
                         f'| {gap["delta"]:+,.0f} ± {gap["half"]:,.0f} | {partner} | {changed} |')
            for case,(tag,s) in enumerate(cases.items()):
                path_in_zip=f'{ref.slug}/{case}.gcsim'
                exact=scenario(s,n,120,True)
                replays[path_in_zip]=exact
                names=split(s)[2]
                roster=' / '.join(DIRECT.get(k,catalog['characters'][k]['name']) for k in names)
                rec=records[s]
                d=contrast(base['values'],rec['values'])
                tests.append([ref.title,tag,roster,rec['team'],rec['half'],rec['personal'],rec['field'],
                              d['delta'],d['half'],n,seed,'是' if rec['valid'] else '否',*rec['bursts'],
                              digest(path),winner['id'],same['id'] if same else '',fingerprint(exact),path_in_zip])
            print(ref.title,base['team'],leading['team'],gap,flush=True)
    finally:
        bench.close()
    with ZipFile(out/'comparison-scripts.zip','w',compression=ZIP_DEFLATED) as z:
        for path,script in replays.items():
            z.writestr(path,script)
    write_csv(out/'comparison.csv',['旧脚本','测试','阵容','队伍DPS','队伍95%半宽','个人DPS','站场秒',
        '相对旧方案差值','差值95%半宽','样本数','起始种子','通过主C条件','Q1','Q2','Q3','Q4','原脚本SHA256',
        '本轮最高队ID','本轮同阵容ID','脚本指纹','脚本路径'],tests)
    lines+=['','表中为队伍 DPS，括号内为主 C 个人 DPS。差值以本轮最高队减去重跑旧方案计算。'
            '若旧队入围，再用原配装和本轮该队的循环交叉验证，同阵容只换循环一列显示该项结果。'
            '星号表示未满足主 C 条件，仍如实保留对照。只有完整新榜主案参与看板排行。','',
            '[全部复跑与交叉对照](comparison.csv)含另一组交叉验证、站场、各人 Q 次数与配对区间。'
            '[下载复跑脚本](comparison-scripts.zip)。','']
    (out/'comparison.md').write_text('\n'.join(lines),encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('directory','manifest','binary','reports','out'):
        ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--n',type=int,default=1024)
    compare(**vars(ap.parse_args()))
