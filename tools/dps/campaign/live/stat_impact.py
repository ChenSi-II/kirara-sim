"""Does access to a measured stat really help at this exact gold?

The third-round starting plan and 16-pair search probes lock every alternative.
No verification values are read during design or by either optimizer. An open
slot (if feasible) and a constant-count exchange answer different questions.
"""
import argparse
from pathlib import Path
from statistics import fmean
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import file_at,run_lanes,settings,stamp,store,targets,work_at
from .engine import Bench,SEED_SPACE,stable_seed
from .perception import compact,token
from .perception_pool import VERSION as PROFILE,source
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import load_latest
from .search import search_version
from .stat_routes import additions,opportunities

VERSION='role-axis-test-1'
N=256


def config(a):
    meta=load_latest(a.root/'manifest.json')
    prof=load_latest(a.profiles/'settings.json')
    require(meta['engine']==prof['engine']==digest(a.binary) and prof['n']==16 and
            meta['seedSpace']==prof['seedSpace']==SEED_SPACE and prof['version']==PROFILE,
            'inconsistent first-stage profile')
    return dict(version=VERSION,engine=meta['engine'],seedSpace=SEED_SPACE,phase=2,
                training=prof['n'],n=N,search=search_version(),profile=digest(a.profiles/'settings.json'),
                code={k:digest(Path(__file__).with_name(k+'.py')) for k in ('stat_routes','stat_impact')})


def changed(b,c):
    before,after=dict(b.rolls),dict(c.rolls)
    return {k:after.get(k,0)-before.get(k,0) for k in sorted(before.keys()|after.keys())
            if before.get(k)!=after.get(k)}


def designs(pool,g,p,record):
    """Use the best new stat, add at most two or exchange at most two.

    Prefer a matching two-roll swap. The donor has the smallest measured
    marginal across the party, with ER excluded from the fixed-count control.
    """
    hints=opportunities(pool,p,g,record)
    ref={0:p}
    ids={p:0}
    def index(plan):
        if plan not in ids:
            validate(plan,pool.team,pool.catalog,g)
            pos=len(ids)
            ids[plan]=pos
            ref[pos]=plan
        return ids[plan]
    rows=[]
    for v in hints:
        i,s=v['slot'],v['stat']
        b=p.members[i]
        casts=list(additions(b,g,s))
        # Only pure feasible additions can be compared with a matched swap.
        pure=[c for c in casts if list(changed(b,c))==[s]]
        if not pure:
            continue
        candidate=pure[0]
        n=changed(b,candidate)[s]
        add=index(p.change(i,rolls=candidate.rolls))
        costs={q['stat']:sum(q['effects']) for q in record['probes']
               if q['group']=='increment' and q['slot']==i}
        choices=[]
        for c in casts:
            d=changed(b,c)
            if d.get(s)!=n or len(d)!=2 or 'er' in d or sum(d.values())!=0:
                continue
            donor=next(k for k in d if k!=s)
            if donor in costs:
                choices.append((costs[donor],donor,c))
        if choices:
            _,donor,c=min(choices)
            swap=index(p.change(i,rolls=c.rolls))
        else:
            donor=swap=None
        rows.append(dict(slot=i,stat=s,amount=n,donor=donor,add=add,swap=swap,
                         estimated=v['gain'],spread=v['half']))
    combined={}
    for key in ('add','swap'):
        q=p
        if not rows or any(item[key] is None for item in rows):
            combined[key]=None
            continue
        for item in rows:
            i=item['slot']
            q=q.change(i,rolls=ref[item[key]].members[i].rolls)
        combined[key]=index(q)
    require(all(q.rotation==p.rotation for q in ids),'changed action stream')
    return list(ids),rows,combined


def setup(a,pool,g):
    k=pool.team.key
    p,text,seed=source(argparse.Namespace(root=a.root,n=16),pool,g)
    profile=file_at(a.profiles,k,g)
    record=inflate(profile)
    require((record['team'],record['gold'],record['version'],record['n'],record['seed'],record['script'])==
            (k,g,PROFILE,16,seed,token(text)) and Plan.decode(record['plan'])==p,'wrong anchor')
    plans,rows,combined=designs(pool,g,p,record)
    scripts=[render(q,pool.team,DURATION,N) for q in plans]
    require(len(set(scripts))==len(plans),'duplicate script')
    test_seed=stable_seed(SEED_SPACE,VERSION,k,g,'verify')
    require(seed!=test_seed,'reused selection seeds')
    return plans,scripts,dict(version=VERSION,profile=digest(profile),team=k,gold=g,n=N,
             seed=test_seed,anchor=seed,edits=rows,combined=combined,
             scripts=[token(s) for s in scripts],samples=N*len(plans))


def evidence(results):
    base=results[0]
    mean=fmean(base['values'])
    output=[]
    for r in results:
        xs=r['values']
        require(len(xs)==N and len(r['members'])==len(r['bursts'])==4 and
                all(0<v<1e10 for v in xs) and abs(sum(r['members'])-fmean(xs))<1e-5 and
                0<r['eligible']<=r['hits'] and 0<=r['success']<=r['eligible'],'incomplete test')
        response=contrast(base['values'],xs)
        changes=[round(y-x,4) for x,y in zip(base['members'],r['members'])]
        require(abs(sum(changes)-response['delta'])<.001,'unattributed gain')
        output.append(dict(**response,ratio=round((fmean(xs)-mean)/mean,9),changes=changes,
                           q=r['bursts'],hits=r['hits'],eligible=r['eligible'],success=r['success']))
    return output


def lane(a,jobs):
    bench=Bench(a.binary)
    catalog=read_catalog()
    try:
        for k,g in jobs:
            if (a.out/'pause').is_file():
                break
            pool=Pool(BY_KEY[k],catalog)
            plans,scripts,row=setup(a,pool,g)
            results=[]
            status=work_at(a.out,k,g)
            for i,script in enumerate(scripts):
                stamp(status,k,g,'axes',i,len(scripts),0,1,N*i)
                raw=bench.run(script,N,row['seed'],pool.team.goal,True)
                require(raw['trace']['particleCount']==19*N,'wrong energy schedule')
                results.append(compact(raw))
            row.update(results=results,observed=evidence(results),at=int(time.time()))
            store(file_at(a.out,k,g),row)
            stamp(status,k,g,'done',len(plans),len(plans),1,1,row['samples'])
            print(row['at'],k,g,len(plans),row['samples'],
                  [(pool.team.names[v['slot']],v['stat'],v['donor'],v['amount']) for v in row['edits']],flush=True)
    finally:
        bench.close()


def arguments(p):
    for key in ('root','binary','profiles','out'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--teams',required=True)
    p.add_argument('--gold',type=int)
    p.add_argument('--workers',type=int,choices=(1,2,3),default=1)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    args=parser.parse_args()
    jobs=targets(args)
    settings(args,config(args))
    run_lanes(args,jobs,lane)
