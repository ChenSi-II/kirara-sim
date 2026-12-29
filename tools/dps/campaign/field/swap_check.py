"""Hold out the extra four-gold teammates against both their origin and early leader.

Every runner-up is retained. Choose the lead substitution on the search bank
before creating any holdout seeds. Do not return this round to the search.
"""
from collections import Counter
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import argparse

from ..live.bench import Bench,stable_seed
from ..live.controls import contrast
from ..live.rules import Plan
from ..model import require
from .batch import digest
from .compare import performances
from .edition import NAMES,DRIVERS,VERSION
from .moves import render
from .personal import check_inputs
from .pool import Library,read
from .publish import public_id
from .race import fingerprint
from .report import ROLE,write_csv


def leaders(root):
    points={}
    for path in sorted(root.glob('*/04.json.gz')):
        d=read(path)
        require(d['gold']==4 and d['key']==path.parent.name and d['key'] not in points,'wrong roster')
        f=d['finalists'][0]
        points[d['key']]=dict(names=d['names'],winner=f,score=f['mean'],stable=f['stable'])
    return points


def choose(original,added,source,driver):
    data={**original,**added}
    def ranked(seq):
        return sorted(seq,key=lambda k:(-data[k]['score'],k))
    def select(group):
        return ranked(key for key,d in group.items() if d['names'][0]==driver and d['stable'])
    top=select(original)[0]
    rows=[]
    for key in select(added):
        diffs={parent:(lost,gain) for parent,lost,gain in source[key]['changes'] if original[parent]['stable']}
        require(diffs,'no stable parent')
        parent=ranked(diffs)[0]
        lost,gain=diffs[parent]
        a,b=(set(data[k]['names']) for k in (parent,key))
        require(a-b=={lost} and b-a=={gain} and data[parent]['names'][0]==driver,
                'source is not a one-member change')
        rows.append((key,top,parent,lost,gain))
    return rows


def decision(effect):
    v,h=effect['delta'],effect['half']
    return '提高' if v>h else '降低' if v<-h else '区间含零'


def run(a):
    lib=Library(a.catalog)
    meta=check_inputs([a.baseline,a.added],a.catalog)
    require(meta[0]['engine']==digest(a.binary) and meta[1]['source']==digest(a.jobs) and
            meta[1]['budget']=='join' and 8<=a.n<=10000,'wrong source or sample size')
    before,new=leaders(a.baseline),leaders(a.added)
    origins=read(a.jobs)['teams']
    require(new.keys()==origins.keys() and not new.keys()&before.keys(),'wrong sets of candidates')
    points={**before,**new}
    selected={k:choose(before,new,origins,k) for k in DRIVERS}
    require(sum(map(len,selected.values()))==len(new),'rejected scripts in the promotion round')
    def name(k):
        return NAMES.get(k,lib.chars[k]['name'])
    def title(key):
        return ' / '.join(map(name,points[key]['names']))
    a.out.mkdir(exist_ok=True,parents=True)
    bench=Bench(a.binary)
    cases=[]
    effect=[]
    headline=[]
    measured={}
    try:
        with ZipFile(a.out/'substitutions-scripts.zip','w',compression=ZIP_DEFLATED,compresslevel=6) as archive:
            def evaluate(key,seed):
                if key in measured:
                    return measured[key]
                row=points[key]
                pool=lib.party(tuple(row['names']))
                p=Plan.decode(row['winner']['plan'])
                pool.check(p,4)
                s=render(pool,p,a.n)
                script_id=fingerprint(s)
                require(script_id==row['winner']['id'] and key==pool.team.key,'changed finalist')
                result=performances(bench,s,a.n,seed,personal_series=True)
                path=key+'.gcsim'
                archive.writestr(path,s)
                cases.append([name(row['names'][0]),public_id(key),title(key),
                              '换人' if key in new else '基准',row['score'],result['team'],result['half'],
                              result['personal'],result['field'],'是' if result['valid'] else '否',a.n,
                              seed,script_id,path])
                measured[key]=result
                return result
            for driver,rows in selected.items():
                seed=stable_seed(VERSION,'substitution-control',driver,4,a.n)
                stats=Counter()
                for pos,(key,top,parent,lost,gain) in enumerate(rows,1):
                    nxt=evaluate(key,seed)
                    prev=evaluate(top,seed)
                    origin=evaluate(parent,seed)
                    valid=all(r['valid'] for r in (nxt,prev,origin))
                    changes=[contrast(ref[metric],nxt[metric])
                             for ref in (prev,origin) for metric in ('values','individual')]
                    change=changes[0]
                    verdict=decision(change) if valid else '资格不足'
                    stats[verdict]+=1
                    effect.append([name(driver),pos,title(key),title(top),title(parent),name(lost),name(gain),
                                   nxt['team'],prev['team'],origin['team'],verdict,
                                   *[v[k] for v in changes for k in ('delta','half')],
                                   a.n,seed,public_id(key),public_id(top),public_id(parent)])
                    if pos==1:
                        def diff(v):
                            return f"{v['delta']:+,.0f} ± {v['half']:,.0f}"
                        line=[name(driver),title(key),f"{prev['team']:,.0f}",f"{nxt['team']:,.0f}",
                              diff(change),diff(changes[1]),verdict,name(lost)+' → '+name(gain),
                              diff(changes[2])]
                require(rows,'no promoted choices')
                headline.append('| '+' | '.join([*line,str(stats['提高'])+' / '+str(len(rows))])+' |')
                print(driver,headline[-1],flush=True)
    finally:
        bench.close()
    write_csv(a.out/'substitutions-cases.csv',['主C','队伍ID','阵容','来源','初筛DPS','复测DPS','95%半宽',
              '个人DPS','站场秒','达标','复测场数','起始种子','脚本指纹','脚本路径'],cases)
    write_csv(a.out/'substitutions.csv',['主C','复选序号','换后队伍','原先领先队','直接来源','换下','换上',
              '换后DPS','原先领先DPS','直接来源DPS','相对原先领先队',
              *[ref+metric+kind for ref in ('对原先领先','对直接来源') for metric in ('团队','个人')
                for kind in ('差值','95%半宽')],'复测场数','起始种子','换后ID','原先领先ID','直接来源ID'],effect)
    note=['# 多试一位队友能找到哪些新队','',
          '[全部配对](substitutions.csv) · [实测阵容与种子](substitutions-cases.csv) · [对应脚本](substitutions-scripts.zip)','',
          f'以追加组队前的 {len(before)} 支 4 金队作基准，单独考察只替换一名成员得到的 {len(new)} 支复选队。'
          f'先按搜索阶段的团队 DPS 选出每位站场者原先的领先队和换人后的第一候选，再用 {a.n} 个相同种子复测所有相关队。'
          f'共 {len(cases)} 套不同脚本，合计 {a.n*len(cases):,} 场。结果只用于这项比较，后续搜索不会读取。','',
          '“原先领先”指同一站场者当时最高的基准队。“直接来源”指新队替换前的阵容，多支来源时采用原搜索成绩最高者。'
          '前两列差值以原先领先队为基准，最后一项差值以直接来源为基准。'
          '队员替换后可以重新分配花费、换装和改操作，无法把差值单独归因于该队员。','',
          f'| {ROLE} | 换人候选 | 原先领先 | 换后 | 团队差 | 个人差 | 团队判定 | 直接来源的变动 | 对来源的团队差 | 超过原先领先队的候选 |',
          '| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |',*headline,'',
          '差值为换后减换前，± 表示配对差的约 95% 半宽。最后一列只计站场达标且团队差的区间下界大于 0 的队数，未校正多重比较。'
          '参照队和换人队的初筛搜索量不同。后续逐金搜索会再调配装与动作，最终成绩见[主报告](README.md)。','']
    (a.out/'substitutions.md').write_text('\n'.join(note),encoding='utf8')
    print('finished',len(new),len(cases),a.n*len(cases))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for tag in ('baseline','added','jobs','out','catalog','binary'):
        p.add_argument('--'+tag,type=Path,required=True)
    p.add_argument('--n',type=int,default=128)
    run(p.parse_args())
