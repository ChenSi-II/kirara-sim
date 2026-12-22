"""Retain tested alternative ways to spend the same budget on the same party."""
from .controls import contrast
from .rules import allocation
from .support_moves import explanations

VERIFY = {'survey':48, 'refine':96, 'deep':128, 'review':256}


def spending(pool,plan):
    return allocation(plan,pool.team.names,pool.catalog)


def equipment(plan):
    return tuple((b.cons,b.weapon,b.refine) for b in plan.members)


def diverse(pool,ordered,limit,occupied=()):
    """Different budgets first. At a price endpoint vary weapons instead."""
    paid={spending(pool,p) for p in occupied}
    used={equipment(p) for p in occupied}
    remaining=limit
    if not remaining:
        return
    for insist in (True,False):
        for p in ordered:
            signature=equipment(p)
            costs=spending(pool,p)
            if signature in used or (insist and costs in paid):
                continue
            yield p
            used.add(signature)
            paid.add(costs)
            remaining-=1
            if not remaining:
                return


def matched(ev,stage,winner,locked,finalists):
    """Choose the alternative set before seeing any of its validation scores."""
    n=VERIFY[stage.key]
    primary=locked.samples[0]['values'][:n]
    base=spending(ev.pool,winner)
    ordered=[p for p,_,_ in finalists]
    options=list(diverse(ev.pool,ordered,3 if stage.key=='review' else 2,[winner]))
    rows=[]
    raw=[]
    for p in options:
        score=ev.evaluate(p,n,'alternative',detail=True)
        if not score or ev.pool.team.goal and not score.samples[0]['eligible']:
            continue
        values=score.samples[0]['values']
        d=ev.output(p,score,-1,[],[])['detail']
        point={k:d[k] for k in ('n','mean','rate','half','members','rotation','script','scenes','trace')}
        point.update(cost=spending(ev.pool,p), different=spending(ev.pool,p)!=base,
                     ref=round(sum(primary)/n,3), paired=contrast(primary,values),
                     support=explanations(ev.pool.team,p))
        rows.append(point)
        raw.append(dict(plan=p,values=values))
    return rows,raw
