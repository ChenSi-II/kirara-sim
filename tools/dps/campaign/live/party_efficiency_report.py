"""Inspect screening drift without another simulation or re-selection.

All analyses refer to the first ten runs only. At a checkpoint use the same
selected script for every comparison. A large difference between a two-trial
screen and a new 2,048-trial sample does not in itself diagnose the failure.
"""
import argparse
import csv
from pathlib import Path
from statistics import fmean, median

from ..model import require
from .engine import stable_seed
from .party_benchmark import replicate
from .party_deep import read
from .party_extend import STOPS, matched_seed
from .party_gap_report import check
from .party_gear import setup, pool_for
from .party_refine import fingerprint
from .rules import Plan
from .party_kits import kits
from .party_scale import PAIRS, EXTRA, STAGES, WIDTH, VERSION, team_pool
from .party_scale_report import MARKS
from .run import encode


def contrast(scores, key, m, n, samples, final):
    """Trace the identity of each locked output through its selection samples."""
    check(final)
    require(final['n']==2048 and final['seed']==matched_seed(key),'unpaired verification')
    plan=final['plan']
    require(len(scores)==n and scores[0][0]==plan,'wrong nomination')
    estimate=scores[0][1]
    verified=fmean(final['values'])
    gap=estimate-verified
    return dict(estimate=round(estimate,3),dps=round(verified),gap=round(gap),
                pct=round(100*gap/verified,3),n=samples,mark=m)


def single(key,k,source,first,pool):
    old=read(source/(key+'.json'))
    new=read(first/(k+'.json'))
    require(old['key']==key and new['key']==k and not new['history'] and
            old['locks']==read(source/(key+'-locks.json')) and
            new['locks']==read(first/(k+'-lock.json')),'wrong arm')
    result=[]
    for size,lock,r in zip(STOPS,old['locks'],old['results']):
        require(lock['count']==size and lock['chosen'][0]==r['plan'],'lock mismatch')
        t=contrast(lock['rank'],key,size,18,32,r)
        # 'pool' retains the diverse group before 32-trial re-ranking. Its
        # first entry is always the overall 2-trial leader. The remaining
        # entries are *not* ordered by score until sorted below.
        a=lock['pool']
        rank=sorted(a,key=lambda x:-x[1])
        require(a[0]==rank[0] and len(rank)==18 and lock['rank'][0][0]==r['plan'],'pool')
        pos=next(i for i,q in enumerate(rank) if q[0]==r['plan'])
        small=rank[pos][1]
        finalists=[Plan.decode(p) for p,v in a]
        top_set={Plan.decode(p) for p,v in a if v==a[0][1]}
        require(len(set(fingerprint(pool,p) for p in finalists))==18,'duplicate scripts')
        later=[v for p,v in lock['rank'] if Plan.decode(p) in top_set]
        require(len(later)==len(top_set),'missing tied candidates')
        ref=fmean(r['values'])
        top=next(v for p,v in lock['rank'] if p==a[0][0])
        t.update(topN=len(top_set),topBuilds=len({p.members for p in top_set}),
                 earlyUnique=len(set(v for p,v in a)),topMin=round(min(later)),topMax=round(max(later)),
                 early=round(small,3),earlyPct=round(100*(small/ref-1),3),
                 leader=round(a[0][1],3),leader32=round(top,3),retained=pos+1,
                 tied=sum(v==small for p,v in rank),rank=1+sum(v>small for p,v in rank),
                 seed=stable_seed(replicate(0),key,'deep','select'))
        result.append(t)
    updated=[]
    for gen,mark,lock in zip(STAGES,MARKS,new['locks']):
        require(lock['visited']==gen*WIDTH,'wrong count')
        r=new['results'][mark]
        t=contrast(lock['ranking'],key,gen*WIDTH,6,224,r)
        t['seed']=stable_seed(VERSION,k,'choose',gen,1)
        updated.append(t)
    require(len(result)==4 and len(updated)==3,'missing checkpoint')
    return dict(original=result,joint=updated)


def summarize(data):
    out=[]
    for i,size in enumerate(STOPS):
        a=[v['original'][i] for v in data.values()]
        rec=dict(mark=size,earlyPct=median(t['earlyPct'] for t in a),
                 pct=median(t['pct'] for t in a),same=sum(t['retained']==1 for t in a),
                 top=sum(t['rank']==1 for t in a),ties=sum(t['topN']>1 for t in a),
                 unique=median(t['earlyUnique'] for t in a),
                 above=sum(t['earlyPct']>0 for t in a))
        if i<3:
            b=[v['joint'][i] for v in data.values()]
            require(all(t['mark']==size for t in a+b),'inconsistent checkpoints')
            rec['jointPct']=median(t['pct'] for t in b)
        out.append(rec)
    return out


def main(source,first,out,web):
    c=setup(kits())
    rows={}
    with (out/'screen-drift.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['编号','队友','候选数','程序','锁定首选的两场成绩','两场相对复测%','两场在18份中名次','同分人数','初筛稳定排序位置',
                    '两场榜首成绩','两场榜首另测32场','榜首同分数','榜首不同配装数','18份不同两场分','同分组32场最低','同分组32场最高','选定场数','选定种子','选定分','复测场数','复测种子','复测分',
                    '选定减复测','选定相对复测%'])
        for k in (*PAIRS,*EXTRA):
            names=team_pool(k,c).team.names
            key='+'.join(sorted(names[1:]))
            cn='·'.join(c['characters'][n]['name'] for n in names[1:])
            rows[k]=single(key,k,source,first,pool_for(key,c))
            for arm,records in rows[k].items():
                for t in records:
                    w.writerow([k,cn,t['mark'],arm,*(t.get(a,'') for a in
                              ('early','earlyPct','rank','tied','retained','leader','leader32','topN','topBuilds',
                               'earlyUnique','topMin','topMax')),t['n'],t['seed'],
                              t['estimate'],2048,matched_seed(key),t['dps'],t['gap'],t['pct']])
    summary=summarize(rows)
    web.write_bytes(b'window.kiraraScreen='+encode(dict(rows=rows,summary=summary))+b';\n')
    print(summary)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('source','first','out','web'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    main(a.source,a.first,a.out,a.web)
