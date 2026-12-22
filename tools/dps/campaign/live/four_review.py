"""Lock a nominee per 4-gold allocation, then run fresh paired trials.

Only the search logs feed the race. Never read any independent validation
score when picking between the legacy, guided, deep or allocation passes.
"""
from pathlib import Path
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_search import file_at,measure as screen,stamp,store,work_at
from .duet_tune import unique
from .engine import Bench
from .four_cover import checked,allocations,launch,COST
from .four_gold import (G,N,seed_for,parser,sources,data,measure,write,delta,key_for)
from .options import spending
from .roster import BY_KEY
from .rules import Plan

VERSION='four-lock-1'
RACE=(96,384,1024)


def roster(pool,doc,locked,coverage):
    sets={spending(pool,group[0]):group[:] for group in coverage}
    for row in doc['stages'][-1]:
        m,r,*_=row
        p=Plan.decode([doc['members'][m],doc['rotations'][r]])
        sets[spending(pool,p)].append(p)
    for p in locked.values():
        sets[spending(pool,p)].append(p)
    rows={}
    for b in allocations(pool):
        # Deduplicate GCSL after rendering so equivalent plans never get
        # additional chances just because they have multiple encodings.
        bodies={}
        for p in sets[b]:
            bodies.setdefault(key_for(p,pool.team),p)
        rows[b]=list(bodies.values())
    return rows


def qualified(out):
    return sorted((i for i,r in enumerate(out) if r[-1]),key=lambda i:-out[i][0])


def earlier(k,pool,rows,bench):
    seed=seed_for(k,'split-shortlist')
    result=[]
    samples=0
    for budget,plans in rows.items():
        trials=[screen(bench,pool,G,p,seed,RACE[0]) for p in plans]
        order=qualified(trials)
        require(order,'no eligible finalist')
        result.append(dict(budget=list(budget),plans=plans,screen=trials,slots=order[:3]))
        samples+=len(trials)*RACE[0]
    return result,samples


def protect(pool,group,locked):
    codes=[key_for(Plan.decode(x),pool.team) for x in group['plans']]
    protected=[key_for(p,pool.team) for p in locked.values()]
    return unique(group['slots']+[codes.index(v) for v in protected if v in codes])


def rate_groups(k,pool,groups,locked,bench):
    seed=seed_for(k,'split-race')
    samples=0
    for group in groups:
        ids=protect(pool,group,locked)
        trials=[screen(bench,pool,G,Plan.decode(group['plans'][i]),seed,RACE[1]) for i in ids]
        order=qualified(trials)
        require(order,'no finalists')
        group.update(ids=ids,second=trials,finalist=ids[order[0]])
        samples+=len(trials)*RACE[1]
    return samples


def final_plans(pool,groups,locked):
    for group in groups:
        yield Plan.decode(group['plans'][group['finalist']])
    yield from locked.values()


def decide(k,pool,groups,locked,bench):
    plans={}
    for plan in final_plans(pool,groups,locked):
        h=key_for(plan,pool.team)
        if h not in plans:
            plans[h]=plan
    seed=seed_for(k,'split-lock')
    scores={h:screen(bench,pool,G,p,seed,RACE[2]) for h,p in plans.items()}
    return scores, len(scores)*RACE[2]


def final_order(pool,groups,locked,scores):
    members={key_for(p,pool.team):p for p in final_plans(pool,groups,locked)}
    require(list(scores)==list(members),'unaccounted finalist')
    by_cost={}
    for h in sorted((x for x in scores if scores[x][-1]),key=lambda v:-scores[v][0]):
        p=members[h]
        by_cost.setdefault(spending(pool,p),p)
    require(set(by_cost)==set(allocations(pool)),'allocation absent')
    return list(by_cost.values())


def select(a,k,bench,pool,locked,doc,replay=False):
    path=file_at(a.out,k,G)
    path.parent.mkdir(parents=True,exist_ok=True)
    source=file_at(a.cover,k,G)
    ref=inflate(source)
    bank=checked(a,pool,ref)
    rows=roster(pool,doc,locked,bank)
    known=dict(version=VERSION,team=k,gold=G,engine=a.engine,proposals=digest(file_at(a.polish,k,G)),
               coverage=digest(source),code=digest(Path(__file__)),counts=list(RACE),
               seeds=[seed_for(k,s) for s in ('split-shortlist','split-race','split-lock')])
    w=work_at(a.out,k,G)
    eta=3+len(rows)
    if not path.exists():
        require(not replay,'missing nomination')
        stamp(w,k,G,'review',0,eta,0,eta,0)
        groups,samples=earlier(k,pool,rows,bench)
        stamp(w,k,G,'review',1,eta,1,eta,samples)
        samples+=rate_groups(k,pool,groups,locked,bench)
        stamp(w,k,G,'review',2,eta,2,eta,samples)
        scores,n=decide(k,pool,groups,locked,bench)
        order=final_order(pool,groups,locked,scores)
        store(path,dict(**known,groups=groups,final=scores,locked=order,samples=samples+n,at=int(time.time())))
    selected=inflate(path)
    require(all(selected.get(key)==v for key,v in known.items()),'invalid selection inputs')
    def rank(plans,trials,step):
        require(len(trials)==len(plans) and all(t[0]>0 and len(t)==6 for t in trials),'missing screen')
        indices=qualified(trials)
        require(indices,'no eligible plan')
        if replay:
            # Representative replay at every race, including all final locks.
            for i in (indices if step==2 and a.full else indices[:1]):
                require(screen(bench,pool,G,plans[i],known['seeds'][step],RACE[step])==trials[i],
                        'selection replay mismatch')
        return indices
    n=0
    require(len(selected['groups'])==len(rows),'incomplete selection')
    for (budget,plans),group in zip(rows.items(),selected['groups']):
        require(group['budget']==list(budget) and list(map(Plan.decode,group['plans']))==plans,
                'candidate list changed')
        require(rank(plans,group['screen'],0)[:3]==group['slots'],'changed survivors')
        ids=protect(pool,group,locked)
        valid=rank([plans[i] for i in ids],group['second'],1)
        require(ids==group['ids'] and ids[valid[0]]==group['finalist'],'changed selection')
        n+=len(plans)*RACE[0]+len(ids)*RACE[1]
    distinct={key_for(p,pool.team):p for p in final_plans(pool,selected['groups'],locked)}
    scores=selected['final']
    rank(list(distinct.values()),list(scores.values()),2)
    n+=len(scores)*RACE[2]
    order=final_order(pool,selected['groups'],locked,scores)
    require(list(map(Plan.decode,selected['locked']))==order and selected['samples']==n,'changed lock')
    return order,n,selected['at'],eta


def team_result(a,pool,bench,replay):
    k=pool.team.key
    locked,doc=sources(a,pool)
    ordered,n,at,eta=select(a,k,bench,pool,locked,doc,replay)
    where=a.out/k/'verification.gz'
    w=work_at(a.out,k,G)
    cases={'split'+str(j+1):p for j,p in enumerate(ordered)}
    proposals=dict(**locked,best=ordered[0],**cases)
    if not replay and not where.exists():
        stamp(w,k,G,'review',3,eta,3,eta,n)
    progress=[0]
    def notice():
        progress[0]+=1
        count=min(eta-1,3+progress[0])
        stamp(w,k,G,'review',count,eta,count,eta,n+progress[0]*N)
    meta,items,logs=measure(a,pool,bench,proposals,N,'review-check',where,replay,
                            None if replay else notice)
    names=meta['source']
    comparisons={name:delta(items[h]['values'],items[names['best']]['values'])
                 for name,h in names.items() if name!='best'}
    point=dict(team=k,gold=G,seed=meta['seed'],arms={m:items[h]['arm'] for m,h in names.items()},
               changes=comparisons,work=data(pool,doc),at=inflate(where)['at'],samples=len(items)*N,
               lockedAt=at,select=n,covered=len(ordered)*COST,splits=list(cases),pick='split1')
    if not replay:
        stamp(w,k,G,'done',eta,eta,eta,eta,n+len(items)*N)
    print(k,len(ordered),n,point['samples'],[(m,round(p['mean']))for m,p in point['arms'].items()
          if not m.startswith('split') or m in ('split2','split3')],comparisons['deep'],flush=True)
    return point,logs


def lane(a,keys):
    catalog=read_catalog()
    bench=Bench(a.binary)
    points,examples=[],[]
    try:
        for k in keys:
            p,logs=team_result(a,Pool(BY_KEY[k],catalog),bench,a.replay if a.report else 0)
            points.append(p)
            examples.extend(logs)
    finally:
        bench.close()
    if a.report:
        write(a,points,examples,catalog,'review',dict(race=list(RACE),coverage=sum(p['covered'] for p in points)))
    print('complete',len(points),flush=True)


if __name__=='__main__':
    p=parser()
    p.add_argument('--cover',required=True,type=Path)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--full',action='store_true')
    a=p.parse_args()
    require(not a.report or a.workers==1,'single reporter')
    launch(a,lane)
