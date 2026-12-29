"""Re-run the frozen automatic and assisted 4-gold selections on the same seeds.

The unassisted sample is a separate checkpoint preceding the manual pool.
Scores are training-independent replications of those two selected scripts.
The amount of search is different: this is a comparison of the two reports,
not an estimate of a pure algorithm effect.
"""
from pathlib import Path
import argparse

from ..live.bench import Bench,stable_seed
from ..live.controls import contrast
from ..live.rules import Plan
from ..model import require
from .batch import digest
from .compare import performances,split,compose
from .moves import render
from .pool import DRIVERS,Library,VERSION,read
from .publish import DIRECT
from .qualify import load_points,rankval
from .race import fingerprint
from .report import url,write_csv
from .sensitivity import selected


def auto_scripts(lib,root):
    rows={k:[] for k in DRIVERS}
    for (key,g),path in load_points([root]).items():
        d=read(path)
        require(g==d['gold']==4 and key==d['key'],'wrong control')
        f=d['finalists'][0]
        if not f['stable']:
            continue
        team=tuple(d['names'])
        rows[team[0]].append((rankval(f),key,team,f))
    result={}
    for k,entries in rows.items():
        _,key,names,f=max(entries)
        pool=lib.party(names)
        p=Plan.decode(f['plan'])
        pool.check(p,4)
        s=render(pool,p,f['n'])
        require(fingerprint(s)==f['id'] and key==pool.team.key,'modified automatic entry')
        result[k]=(names,s,f['id'])
    return result


def report(directory,manifest,binary,out,catalog,automatic,n):
    sealed=read(manifest)
    m=read(automatic/'manifest.json')
    require(digest(catalog)==m['catalog']==sealed['catalog'] and m['engine']==sealed['engine']==digest(binary),
            'mixed comparison versions')
    require(m['id']=='auto4' and m['version']==VERSION and m['budget']=='cup','not the automatic comparison')
    require(2<=n<=10000,'invalid sample size')
    lib=Library(catalog)
    choices=auto_scripts(lib,automatic)
    out.mkdir(exist_ok=True,parents=True)
    folder=out/'automatic'
    folder.mkdir(exist_ok=True)
    b=Bench(binary)
    rows=[]
    lines=['# 4 金自动组与定向优化对照','',
           f'自动组在逐位换人后对 {m["jobs"]} 队复选，每位主 C 按搜索末轮均值扣除 0.55 倍标准误选出一队。'
           '定向组取正式榜单的该主 C 队伍最高主案。两组都先锁定脚本，再以相同的新种子复跑。'
           f'每个脚本 {n:,} 场。表内为团队 DPS，括号内为同队主 C 个人 DPS，单位均为万。','',
           '| 主 C | 纯自动 | 定向优化 | 团队差值 ± 95% 半宽 | 相对变化 | 同阵容 |',
           '| --- | ---: | ---: | ---: | ---: | --- |']
    try:
        for k,_,_,d in selected(directory,sealed,(4,)):
            names,s,tag=choices[k]
            seed=stable_seed(VERSION,'assisted-check',k,4)
            lead=d['script']
            same=set(names)==set(split(lead)[2])
            tests={'纯自动':s,'定向优化':lead}
            if same:
                tests.update({'自动配装和定向循环':compose(s,lead),'定向配装和自动循环':compose(lead,s)})
            actual={}
            for label,script in tests.items():
                score=performances(b,script,n,seed)
                actual[label]=score
                delta=contrast(actual['纯自动']['values'],score['values'])
                team=' / '.join(DIRECT.get(a,lib.chars[a]['name']) for a in split(script)[2])
                rows.append([DIRECT[k],label,team,score['team'],score['half'],score['personal'],score['field'],
                       delta['delta'],delta['half'],score['valid'],n,seed,fingerprint(script),*score['bursts']])
            x=actual['纯自动']
            y=actual['定向优化']
            diff=contrast(x['values'],y['values'])
            def fmt(c):
                return f'{c["team"]/1e4:.2f}（{c["personal"]/1e4:.2f}）'+('' if c['valid'] else ' *')
            require(tag==fingerprint(s),'input changed')
            file=folder/f'{k}-4.gcsim'
            file.write_text(s.replace(s.splitlines()[0],f'options iteration={n} duration=120 swap_delay=12 hitlag=true;',1),encoding='utf8')
            equal='是' if same else '否'
            lines.append(f'| {DIRECT[k]} | [{fmt(x)}](automatic/{file.name}) | [{fmt(y)}]({url(d["team"],4)}) '
                         f'| {diff["delta"]/1e4:+.2f} ± {diff["half"]/1e4:.2f} | {y["team"]/x["team"]-1:+.1%} | {equal} |')
            print(k,round(x['team']),round(y['team']),round(y['personal']),round(diff['delta']),round(diff['half']),flush=True)
    finally:
        b.close()
    lines+=['','[配对重跑与交叉结果](automatic.csv)列出阵容、爆发次数、抽样区间、种子及对应脚本标识。'
            '同阵容时再交叉交换配装和操作。星号表示对照未满足主 C 资格。','',
            '自动组与定向组的搜索量不同。定向组额外获得手选队、配装、动作、逐金迁移和后续复选，差值反映这些改变的合计。'
            '这组复跑用于解释榜单，不参与选队或排名。','']
    write_csv(out/'automatic.csv',['主C','方案','阵容','队伍DPS','95%半宽','个人DPS','站场秒','相对自动变化',
              '配对差值95%半宽','满足主C','样本数','起始种子','脚本ID','Q1','Q2','Q3','Q4'],rows)
    (out/'automatic.md').write_text('\n'.join(lines),encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('directory','manifest','binary','out','catalog','automatic'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--n',type=int,default=2048)
    report(**vars(ap.parse_args()))
