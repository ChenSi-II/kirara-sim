"""Diverse joint proposals, interaction grids and reliable early leaders."""
from itertools import islice

from ..model import require
from .duet_tune import leaders
from .rules import Plan,allocation,cost,levels,validate
from .search import interleave


def blends(pool,g,a,b):
    """Test all compatible exchanges of four builds and one rotation.

    Also try just the artifact combination on the recipient at the original
    spending. This works across unequal constellation or weapon allocations.
    """
    seen={a,b}
    # Single changes and a crossed rotation first. At short budgets the
    # guaranteed trials should include both axes, not just one participant.
    groups=sorted(range(16),key=lambda i:(i.bit_count(),i))
    for mask in groups:
        typed=tuple(y if mask>>i&1 else x for i,(x,y) in enumerate(zip(a.members,b.members)))
        gear=tuple(x._replace(mains=y.mains,rolls=y.rolls,artifact=y.artifact)
                   for x,y in zip(a.members,typed))
        for parts in dict.fromkeys((typed,gear)):
            if sum(m.level==100 for m in parts)>levels(g) or cost(Plan(parts,a.rotation),pool.team.names,pool.catalog)!=g:
                continue
            for rot in (b.rotation,a.rotation):
                p=Plan(parts,rot)
                if p not in seen:
                    validate(p,pool.team,pool.catalog,g)
                    seen.add(p)
                    yield p


def cutovers(pool,g,top,others):
    """Give whole-budget splits their own rotation, then try a donor action."""
    rivals=[q for q in others if q!=top]
    if not rivals:
        return
    spread=list(leaders(rivals,lambda q:allocation(q,pool.team.names,pool.catalog),4))
    selected=list(dict.fromkeys([rivals[0],*spread,*rivals[1:4]]))
    yield from interleave(blends(pool,g,top,b) for b in selected)


def consensus(pool,rows,scores,limit):
    """No final outcomes: use two timing settings with equal initializations.

    Most places go to predicted DPS. Other places preserve distinct actions,
    uncertainty, and predicted gains in hit, burst or reaction count near the
    top of the ranking. A trial can appear in only one of these streams.
    """
    import numpy as np
    require(4<=limit<=len(rows),'requested shortlist length')
    estimate=(scores['timed'].mean(0)+scores['untimed'].mean(0))*.5
    spread=np.concatenate([scores['timed'],scores['untimed']],axis=0).std(axis=0)
    aux=(scores['timedAux']+scores['untimedAux'])*.5
    require(estimate.shape==(len(rows),) and aux.shape==(len(rows),5) and
            np.isfinite(estimate).all() and np.isfinite(aux).all(),'wrong joint heads')
    def order(y):
        return [rows[i] for i in np.argsort(-y,kind='stable')]
    ranked=order(estimate)
    optimistic=order(estimate+.8*spread)
    timed=order(scores['timed'].mean(0))
    untimed=order(scores['untimed'].mean(0))
    prior=order(scores['prior'].mean(0))
    # Log target uses 10 * log(relative DPS). Discard obviously bad trials
    # only for auxiliary proposals. Random exploration is separate.
    close=estimate>=estimate.max()-1.25
    details=[order(np.where(close,estimate+.7*aux[:,i],-np.inf)) for i in range(5)]
    keys=[lambda p:allocation(p,pool.team.names,pool.catalog),lambda p:p.members[0].weapon,
          lambda p:tuple(dict(x.rolls).get('er',0) for x in p.members),
          lambda p:(len(p.rotation),p.rotation[:6]),
          lambda p:(p.rotation[6:7],p.rotation[11:12],p.rotation[14:17])]
    chosen=dict.fromkeys(ranked[:max(1,limit//3)])
    rest=[timed,untimed,optimistic,prior,ranked,interleave(details),
          interleave(leaders(ranked,k,max(2,limit//6)) for k in keys)]
    for q in interleave(rest):
        chosen[q]=None
        if len(chosen)>=limit:
            break
    require(len(chosen)==limit,'duplicate joint shortlist')
    return list(chosen)


def stable_leaders(pilot,detail,limit):
    """Pool two initial outcomes and six independent repetitions on the same plan."""
    keys=[p for p,v in detail.items() if v[-1]>0 and p in pilot and pilot[p][-1]>0]
    return sorted(keys,key=lambda p:-(pilot[p][0]+3*detail[p][0]))[:limit]


def reserve(parents,legacy):
    """Protect both locked first choices through the 12- and 48-seed stages."""
    if legacy:
        return list(dict.fromkeys([parents[0],legacy[0],*parents[1:8],*legacy[1:],*parents[8:]]))
    return list(parents)


def ranked_batch(queue,n):
    return list(islice(queue,n))
