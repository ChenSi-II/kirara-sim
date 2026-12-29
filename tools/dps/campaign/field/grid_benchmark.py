"""Independent, roster-matched measurement of the four-gold equipment sweep.

Both searches have already completed. Do not feed paired outcomes back to
selection, totals or ranks. The four combinations share the same seed prefix.
"""
import argparse
from pathlib import Path
from statistics import median,fmean
from zipfile import ZipFile,ZIP_DEFLATED

from ..live.bench import Bench,InvalidRotation,stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import digest,location
from .compare import performances
from .edition import DRIVERS,NAMES,VERSION
from .matched import swap,paired_factors
from .moves import render
from .personal import check_inputs
from .pool import Library,read,save
from .publish import public_id
from .race import fingerprint,investment
from .report import ROLE,write_csv


TAGS=('短搜','只改循环','只改配装','追加搜索')
LABELS=(*TAGS[1:],'交互项')


def pair(pool,old,grid,bench,n):
    require(old['names']==grid['names']==list(pool.team.names) and
            old['key']==grid['key']==pool.team.key and old['gold']==grid['gold']==4 and
            old['unique']==266 and grid['grid']['allocations']>0,'wrong comparison')
    a,b=(d['finalists'][0] for d in (old,grid))
    require(a['id'] in {v['id'] for v in grid['retained']},'control was not re-tested')
    before,after=Plan.decode(a['plan']),Plan.decode(b['plan'])
    scripts=[render(pool,p,n) for p in swap(pool,4,before,after)]
    require(fingerprint(scripts[0])==a['id'] and fingerprint(scripts[-1])==b['id'],
            'incumbent script changed')
    seed=stable_seed(VERSION,'grid-comparison',pool.team.key,n)
    cache={}
    data=[]
    for script in scripts:
        if script not in cache:
            try:
                cache[script]=performances(bench,script,n,seed)
            except InvalidRotation as exc:
                cache[script]=dict(valid=False,error=str(exc)[:180])
        data.append(cache[script])
    require(all(v.get('values') for v in (data[0],data[3])),'unplayable endpoint')
    effects=paired_factors(*(d.get('values') for d in data))
    return dict(names=pool.team.names,key=pool.team.key,seed=seed,n=n,scripts=scripts,
                results=[{k:v for k,v in d.items() if k!='values'} for d in data],
                effects=effects,count=len(cache),
                allocations=grid['grid']['allocations'],unique=grid['unique'],
                same=[before.members==after.members,before.rotation==after.rotation,
                      investment(pool,before)==investment(pool,after)])


def table(out,lib,records,n):
    def title(d):
        return ' / '.join(NAMES.get(k,lib.chars[k]['name']) for k in d['names'])
    rows=[]
    cases=[]
    with ZipFile(out/'grid-scripts.zip','w',compression=ZIP_DEFLATED) as z:
        for d in records:
            key=public_id(d['key'])
            first,*_,last=d['results']
            props=[NAMES[d['names'][0]],key,title(d)]
            totals=[]
            for i,(tag,r,s) in enumerate(zip(TAGS,d['results'],d['scripts'])):
                loc=f'{key}/{i}.gcsim'
                z.writestr(loc,s)
                totals.append(r.get('team',''))
                cases.append([*props,tag,r.get('team',''),r.get('half',''),r.get('personal',''),
                              r.get('field',''),r['valid'],r.get('error',''),n,d['seed'],fingerprint(s),loc])
            diff=[y for item in d['effects'] for y in ((item['delta'],item['half']) if item else ('',''))]
            rows.append([*props,*totals,round(100*(last['team']/first['team']-1),5),*diff,
                         first['valid'] and last['valid'],*[not v for v in d['same']],
                         d['allocations'],d['unique'],n,d['seed']])
    base=['主C','队伍ID','阵容']
    write_csv(out/'grid.csv',[*base,*[v+'DPS' for v in TAGS],'变化%',
              *[a+b for a in LABELS for b in ('差值','95%半宽')],
              '两端达标','配装变化','动作参数变化','花费变化','分配数','追加搜索候选数','每案复测场数','起始种子'],rows)
    write_csv(out/'grid-cases.csv',[*base,'对照组','队伍DPS','队伍95%半宽','个人DPS','站场秒',
              '达标','异常','每案复测场数','起始种子','脚本指纹','脚本路径'],cases)
    valid=[d for d in records if all(d['results'][i]['valid'] for i in (0,-1))]
    require(valid,'no eligible endpoints')
    def summarize(data):
        if not data:
            return ['0',*['—']*8]
        ratios=[100*(r['results'][3]['team']/r['results'][0]['team']-1) for r in data]
        up=sum(r['effects'][2]['delta']>r['effects'][2]['half'] for r in data)
        down=sum(r['effects'][2]['delta']<-r['effects'][2]['half'] for r in data)
        paired=[r for r in data if all(x['valid'] for x in r['results'])]
        def gain(i):
            return f"{median(r['effects'][i]['delta'] for r in paired):+,.0f}" if paired else '—'
        return [str(len(data)),f'{fmean(ratios):+.2f}%',f'{median(ratios):+.2f}%',str(up),str(down),
                str(len(data)-up-down),str(len(paired)),gain(0),gain(1)]
    lines=['# 4 金加大搜索量能提高多少','',
           '[逐队差值](grid.csv) · [逐案输出](grid-cases.csv) · [四套脚本](grid-scripts.zip) · '
           '[相同预算换搜索方法](operators.md)','',
           f'固定 {len(records)} 队的阵容与 4 金总价。第一次短搜每队比较 266 个候选，'
           f'再追加每队 {min(d["unique"] for d in records):,} 至 {max(d["unique"] for d in records):,} 个候选，'
           '包括所有花费分配、各位置装备、不同出手与联合调整。短搜冠军也保留到追加搜索末轮。两次搜索预算不同。','',
           f'每队两端各取搜索首选，在另外 {n} 个相同种子上重新模拟。'
           '表中只统计两端都满足站场条件的队伍，每队权重相同。提高或降低表示配对差的近似 95% 区间未跨零，未校正多次比较。'
           '这些结果不参与逐金榜选优。','',
           f'| {ROLE} | 可比队 | 平均变化 | 变化中位数 | 提高 | 降低 | 区间含零 | 四案都达标 | 只换循环 | 只换配装 |',
           '| --- |'+' ---: |'*9]
    for k in ['全部',*DRIVERS]:
        cells=summarize([r for r in valid if k=='全部' or r['names'][0]==k])
        lines.append('| '+' | '.join([NAMES.get(k,k),*cells])+' |')
    lines+=['','只换循环与只换配装两列按四案都达标的队伍取配对 DPS 差的中位数，基准为短搜首选。'
            '配装包含命座、等级、武器、圣遗物和副词条。循环包含出场顺序、时长和动作参数，脚本按实际命座重新生成。'
            '两项会相互影响。逐队表中的交互项为同时调整的收益减去两项各自的收益。','',
            f'可比队中，{sum(not d["same"][0] for d in valid)} 队改了配装，'
            f'{sum(not d["same"][1] for d in valid)} 队改了循环参数，'
            f'{sum(not d["same"][2] for d in valid)} 队重分了角色或武器金数。'
            '各类队伍可重叠。相同脚本共享一次模拟。未通过条件的对照保留在明细中。','']
    (out/'grid.md').write_text('\n'.join(lines),encoding='utf8')
    print('compared',len(records),'endpoints',summarize(valid),'simulated scripts',sum(d['count'] for d in records))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('control','grid','out','cache','catalog','binary'):
        parser.add_argument('--'+name,required=True,type=Path)
    parser.add_argument('--n',type=int,default=128)
    a=parser.parse_args()
    require(4<=a.n<=10000,'bad sample size')
    manifests=check_inputs([a.control,a.grid],a.catalog)
    require(manifests[0]['engine']==digest(a.binary) and manifests[0]['budget']=='reopen' and
            manifests[1]['budget']=='grid','wrong search controls')
    signature=dict(n=a.n,inputs=manifests)
    path=a.cache/'spec.json'
    require(not path.exists() or read(path)==signature,'changed comparison')
    save(path,signature)
    a.out.mkdir(parents=True,exist_ok=True)
    lib=Library(a.catalog)
    bench=Bench(a.binary)
    records=[]
    try:
        for path in sorted(a.control.glob('*/04.json.gz')):
            other=location(a.grid,path.parent.name,4)
            target=a.cache/path.parent.name/'comparison.json.gz'
            if not target.is_file():
                control=read(path)
                pool=lib.party(tuple(control['names']))
                save(target,pair(pool,control,read(other),bench,a.n))
            records.append(read(target))
            if len(records)%10==0:
                print(len(records),'of',manifests[0]['jobs'],flush=True)
    finally:
        bench.close()
    require(len(records)==manifests[0]['jobs'],'incomplete control set')
    table(a.out,lib,records,a.n)


if __name__=='__main__':
    main()
