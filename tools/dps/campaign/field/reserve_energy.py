"""Optional four-gold stress test with extra recharge, outside the leaderboard.

Keep the team, investment, items, mains and action policy fixed. Test legal
substat swaps for a rotation that gets no particles from the enemy. Pick one
policy on a training seed and compare on disjoint seeds including a longer
fight. No samples from this module go into publication or ranking.
"""
from pathlib import Path
from itertools import product
from statistics import fmean
import argparse

from ..live.bench import Bench, InvalidRotation, stable_seed
from ..live.controls import contrast
from ..live.rules import Plan,freeze,valid_rolls
from ..model import require
from .batch import digest
from .moves import render
from .pool import Library, VERSION,read,valid_performance
from .publish import DIRECT, public_id
from .report import ROLE,STAT,write_csv,url
from .sensitivity import scenario,selected


def swaps(b):
    """Prefer taking rolls from damage stats over reducing Favonius uptime."""
    before=dict(b.rolls)
    seen=set()
    for delta in (1,2,3,4,6,8,10,12):
        for cost in ('cd','atk%','em','hp%','def%','atk','hp','cr'):
            if before.get(cost,0)<delta:
                continue
            after=dict(before)
            after[cost]-=delta
            after['er']=after.get('er',0)+delta
            code=freeze(after)
            if code not in seen and valid_rolls(b.mains,code,4):
                seen.add(code)
                yield code


def propose(pool,base):
    yield base
    for i,b in enumerate(base.members):
        for code in swaps(b):
            q=base.change(i,rolls=code)
            pool.check(q,4)
            yield q


def compete(bench,pool,base):
    totals=0
    def assess(plans,n,round_id):
        nonlocal totals
        seed=stable_seed(VERSION,'recharge-selection',pool.team.key,round_id)
        rows={}
        for p in dict.fromkeys(plans):
            pool.check(p,4)
            s=scenario(render(pool,p,n),n,120,False)
            try:
                r=bench.run(s,n,seed,'')
            except InvalidRotation:
                continue
            totals+=n
            if valid_performance(r):
                rows[p]=r['mean']-.4*r['sd']/n**.5
        return sorted(rows,key=rows.get,reverse=True)
    first=assess(propose(pool,base),10,'one')
    by_slot=[[m] for m in base.members]
    for q in first:
        for i,m in enumerate(q.members):
            if len(by_slot[i])<3 and m not in by_slot[i]:
                by_slot[i].append(m)
    mixed=[base._replace(members=b) for b in product(*by_slot)]
    second=assess([base,*first[:10],*mixed],26,'mixed')
    last=assess([base,*second[:6]],128,'last')
    return (last[0] if last else base),totals


def changes(pool,a,b):
    changes=[]
    for k,old,new in zip(pool.team.names,a.members,b.members):
        diffs=[]
        r=dict(old.rolls)
        s=dict(new.rolls)
        for name in sorted(set(r)|set(s)):
            amount=s.get(name,0)-r.get(name,0)
            if amount:
                diffs.append(f'{STAT.get(name,name)}{amount:+d}')
        if diffs:
            changes.append(DIRECT.get(k,pool.lib.chars[k]['name'])+' '+ '、'.join(diffs))
    return '，'.join(changes) or '原配装'


def measure(bench,pool,p,sec,drops,n,seed):
    script=scenario(render(pool,p,n),n,sec,drops)
    r=bench.run(script,n,seed,'',True,per_member=True)
    require(r['trace']['particleCount']==(len(range(361,sec*60,360)) if drops else 0)*n,
            'unexpected particle supply')
    for i,value in enumerate(r['values']):
        require(sum(m['fieldValues'][i] for m in r['members'])==sec*60 and
                abs(sum(m['dpsValues'][i] for m in r['members'])-value)<.0001,'missing observations')
    active=valid_performance(r,seconds=sec)
    return r['values'],[round(m['bursts']/n,3) for m in r['members']],active


def report(directory,manifest,binary,out,catalog,lock,n):
    sealed=read(manifest)
    require(sealed['engine']==digest(binary) and sealed['catalog']==digest(catalog)
            and sealed['lock']==digest(lock) and 2<=n<=10000,'bad run inputs')
    lib=Library(catalog)
    locked={public_id(j['key']):j for j in read(lock)['jobs'] if j['gold']==4}
    folder=out/'recharge'
    folder.mkdir(parents=True,exist_ok=True)
    bench=Bench(binary)
    table=[]
    lines=['# 4 金无敌方掉球时的充能取舍','',
           '四人、命座、武器、套装、主属性与操作完全沿用看板 4 金团队第一。只尝试把部分副词条换成充能。'
           '按 120 秒、无敌方掉球的全队输出独立选出一套，再锁定原配装和调整版。'
           f'每个场景另用相同的 {n:,} 个新种子复跑。差值为调整版减原配装，单位为 DPS，误差为配对 95% 区间半宽。'
           '星号表示至少一套配置未满足该场景的上榜条件。这里的比较不改变标准榜。','',
           '| 主 C | 调整的副词条数 | 标准 120 秒差值 | 无球 120 秒差值 | 无球 180 秒差值 | 无球脚本 |',
           '| --- | --- | ---: | ---: | ---: | --- |']
    total=0
    try:
        for k,g,title,d in selected(directory,sealed,(4,)):
            job=locked[d['team']]
            pool=lib.party(tuple(job['names']))
            base=Plan.decode(job['plans'][0])
            require(d['script']==render(pool,base,d['n']),'different main script')
            q,count=compete(bench,pool,base)
            total+=count
            delta=changes(pool,base,q)
            (folder/f'{k}.gcsim').write_text(scenario(render(pool,q,n),n,120,False),encoding='utf8')
            cells=[]
            for sec,drops in ((120,True),(120,False),(180,False)):
                seed=stable_seed(VERSION,'recharge-verification',k,sec,drops)
                prior=measure(bench,pool,base,sec,drops,n,seed)
                new=prior if base==q else measure(bench,pool,q,sec,drops,n,seed)
                comp=contrast(prior[0],new[0])
                cells.append(f'{comp["delta"]:+,.0f} ± {comp["half"]:,.0f}'+('' if new[2] and prior[2] else ' *'))
                table.append([DIRECT[k],title,delta,sec,'有' if drops else '无',n,seed,
                    round(fmean(prior[0]),3),comp['mean'],comp['delta'],comp['half'],
                    '是' if prior[2] else '否','是' if new[2] else '否',*prior[1],*new[1],url(d['team'],4)])
            lines.append(f'| [{DIRECT[k]}]({url(d["team"],4)}) | {delta} | '+ ' | '.join(cells)+
                         f' | [下载](recharge/{k}.gcsim) |')
            print(k,count,delta,*cells,flush=True)
    finally:
        bench.close()
    lines+=['',f'充能筛选累计 {total:,} 场。筛选时保留原配装，只做有限的单人调整和多人组合，'
            '允许复跑时差值为负。调整后的脚本默认使用 120 秒无敌方掉球，其余场景可按表内参数切换。'
            '无球只去掉敌方定时掉落，角色和武器的产球仍正常结算。','',
            '[两套配装的逐人 Q 次数、团队均值、复测种子与主 C 判定](recharge.csv)','']
    write_csv(out/'recharge.csv',['主C','阵容','副词条调整','秒','敌方掉球','每案复测场次','起始种子',
              '原队伍DPS','调整队伍DPS','差值','配对95%半宽','原案主C合格','调整主C合格',
              '原Q1','原Q2','原Q3','原Q4','调整Q1','调整Q2','调整Q3','调整Q4','主案链接'],table)
    (out/'recharge.md').write_text('\n'.join(lines).replace('主 C',ROLE),encoding='utf8')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ('directory','manifest','binary','out','catalog','lock'):
        ap.add_argument('--'+k,type=Path,required=True)
    ap.add_argument('--n',type=int,default=512)
    report(**vars(ap.parse_args()))
