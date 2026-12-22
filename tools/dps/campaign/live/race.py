"""Progressive screening on common seeds, before any held-out simulation.

Use the same short pilot for all candidates. Admit several independent
families to a new screen and select finalists on another fresh batch.
The search never receives final validation scores.
"""
from itertools import islice

from .evolve import family, leaders
from .options import diverse
from .refit import candidates, variants
from .search import rank

PILOT = 2


def progressive(stage):
    return stage.key in ('deep', 'review') and stage.screen >= 8


def admissions(pool, scores, stage, prior, direct, recommendations):
    """Keep the incumbent and allow noisy diverse challengers a fresh start."""
    if not scores:
        return []
    ranked = rank(scores)
    top = ranked[0][0]
    count = 24 if stage.key == 'deep' else 32
    chosen = dict.fromkeys(p for p, _ in ranked[:count])
    if prior in scores:
        chosen[prior] = None
    direct = set(direct)
    recommended = set(recommendations)
    for offers, n in ((direct,4), (recommended,6)):
        chosen.update(dict.fromkeys(islice((p for p, _ in ranked if p in offers), n)))
    benefit = sorted(ranked, key=lambda x:-(x[1].mean-.65*x[1].se))
    chosen.update(dict.fromkeys(p for p, _ in benefit[:9]))
    name = pool.team.names[0]
    chosen.update(dict.fromkeys(leaders(ranked, lambda p,r: family(p,name), 16)))
    chosen.update(dict.fromkeys(leaders(ranked, lambda p,r: p.rotation[0], 6)))
    chosen.update(dict.fromkeys(leaders(ranked, lambda p,r: p.members[0].cons, 7)))
    chosen.update(dict.fromkeys(diverse(pool, (p for p,_ in ranked), 9, [top])))
    if pool.team.goal:
        near = [(p,r) for p,r in ranked if r.reaction is not None and r.mean >= .93*scores[top].mean]
        near.sort(key=lambda x:(-x[1].reaction, -x[1].mean))
        chosen.update(dict.fromkeys(p for p,_ in near[:4]))
    return list(chosen)


def refit_party(pool, gold, scores, screen):
    """Test each member, then combine the best roll shifts on that same build."""
    source, initial = rank(scores)[0]
    roster = {}
    for i, m in enumerate(source.members):
        changes = [source.change(i, rolls=b.rolls) for b in
                   islice(variants(m, gold, initial.observations[i]), 18)]
        screen(changes, len(changes))
        roster.update((plan, scores[plan].mean) for plan in changes if plan in scores)
    merged = list(islice(candidates(source, roster), 22))
    screen(merged, len(merged))
    return len(roster), sum(p in scores for p in merged)
