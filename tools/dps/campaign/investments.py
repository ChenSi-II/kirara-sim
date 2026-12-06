"""Bounded proposals for spending the next gold, using measured lower-cost builds."""
import heapq
import itertools
import math
import random
from collections import Counter

from model import require, witness


POSITIONS = (0, 1, 4, 5, 8, 9, 12, 13)


def investment(space, candidate):
    # Free weapon variants share one investment slot.
    return tuple(candidate[p] if p % 4 == 0 or space.prices[p][candidate[p]] else -1
                 for p in POSITIONS)


def leaders(space, scores, width):
    best = {}
    for c in sorted(scores, key=lambda c: (-sum(scores[c]), c)):
        best.setdefault(investment(space, c), c)
        if len(best) == width:
            break
    return list(best.values())


def load_seeds(space, data, width, include_target=False):
    """Project a named report onto shared characters, then rerank on the target team."""
    rows = data
    if isinstance(data, dict):
        rows = data["investmentSeeds"] if "investmentSeeds" in data else data["selection"]
    require(isinstance(rows, list), "Expected seed plans or a policy report with selection")
    by_gold = {}
    names = [ch["name"] for ch in space.team]
    for row in rows:
        members = row["members"]
        foreign = False
        if isinstance(members, list):
            require(len(members)==4 and len({m["name"] for m in members})==4, "Expected four named seed members")
            members = {m["name"]: m for m in members}
            foreign = set(members) != set(names)
        if foreign:
            members = {name:m for name,m in members.items() if name in names}
            if not members:
                continue
        require(isinstance(members,dict) and members.keys() <= set(names), "Unknown seed team member")
        ceiling = max(space.caps) if include_target else max(space.caps)-1
        if not foreign and row.get("gold",0)>ceiling:
            continue
        if not space.allows_owned([dict(m,name=name) for name,m in members.items()]):
            continue
        c = list(space.base)
        for i, name in enumerate(names):
            p = 4*i
            m = members.get(name, {})
            if "cons" in m:
                if not foreign or m["cons"] in space.axes[p]:
                    c[p] = space.axes[p].index(m["cons"])
            if "weapon" in m:
                weapon = (m["weapon"], m["refine"])
                if weapon not in space.axes[p+1]:
                    space.include_weapon_catalog(only=weapon)
                if not foreign or weapon in space.axes[p+1]:
                    c[p+1] = space.axes[p+1].index(weapon)
            if "set" in m:
                if not foreign or m["set"] in space.axes[p+2]:
                    c[p+2] = space.axes[p+2].index(m["set"])
            if "mains" in m or "rolls" in m:
                sheet = {k:m[k] for k in ("mains", "rolls")}
                if sheet not in space.axes[p+3]:
                    space.proofs[i].append(witness(sheet["mains"], sheet["rolls"]))
                    space.axes[p+3].append(sheet)
                    space.prices[p+3].append(0)
                c[p+3] = space.axes[p+3].index(sheet)
        choices = {} if foreign else row.get("policy", row.get("rotation", {}))
        if isinstance(choices, str):
            parts = choices.split("/")
            require(len(parts) == len(space.slots), "Seed rotation differs from policy slots")
            choices = dict(zip(space.slots, parts))
        require(isinstance(choices, dict) and choices.keys() <= set(space.slots), "Unknown seed rotation slot")
        c[-1] = space.register(tuple(opts.index(choices.get(slot,opts[0]))
                                     for slot,opts in zip(space.slots,space.options)))
        c = tuple(c)
        cost = space.cost(c)
        # A complete same-team seed must agree with its declared budget. A
        # partial cross-team seed may have a different source-team budget.
        if not foreign:
            require(row.get("gold",cost) == cost, "Seed gold differs from actual purchases")
        means = row["means"] if "means" in row else [row["dps"]]*2
        require(isinstance(means, (list,tuple)) and len(means)==2 and
                all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in means), "Invalid seed DPS")
        if cost <= ceiling:
            group = by_gold.setdefault(cost, {})
            if c not in group or sum(means) > sum(group[c]):
                group[c] = means
    return [c for cost,group in sorted(by_gold.items()) for c in leaders(space,group,width)]


def merge(space, first, second):
    """Purchase union on the first build's gear and policy."""
    joined = list(first)
    for p in POSITIONS:
        a, b = first[p], second[p]
        if a == b:
            continue
        axis, prices = space.axes[p], space.prices[p]
        if p % 4 == 0:
            joined[p] = max((a,b), key=axis.__getitem__)
        elif not prices[a] and not prices[b]:
            continue
        elif prices[a] and prices[b] and axis[a][0] != axis[b][0]:
            return None
        else:
            joined[p] = max((a,b), key=prices.__getitem__)
    return tuple(joined)


def merged_candidates(space, parents, scores, target, limit):
    best = {}
    ranks = {}
    counts = Counter()
    for c in sorted(parents, key=lambda c:(-sum(scores[c]),c)):
        gold = space.cost(c)
        ranks[c] = counts[gold]
        counts[gold] += 1
    for first, second in itertools.combinations(parents, 2):
        joined = merge(space, first, second)
        if joined is None or space.cost(joined) != target:
            continue
        alternate = merge(space, second, first)
        # Compare the parents within their own tiers; their damage gains can interact.
        priority = (-max(ranks[first],ranks[second]), -min(ranks[first],ranks[second]),
                    max(sum(scores[first]),sum(scores[second])))
        for candidate in (joined,alternate):
            if candidate not in scores:
                if candidate not in best or priority > best[candidate]:
                    best[candidate] = priority
        if len(best) > 2*limit:
            best = dict(heapq.nlargest(limit, best.items(), key=lambda item:(item[1],item[0])))
    yield from sorted(best, key=lambda c:(best[c],c), reverse=True)[:limit]


def paid_options(space):
    choices = {}
    for p in POSITIONS:
        prices = space.prices[p]
        cheapest = min(range(len(prices)), key=prices.__getitem__)
        choices[p] = [i for i,price in enumerate(prices) if p%4 == 0 or price or i == cheapest]
    return choices


def refinement_anchors(space, scores, candidates):
    """Bracket intermediate refinements with real samples of the same weapon and full build."""
    direct = set(candidates) - scores.keys()
    estimates, protected = {}, set()
    for p in POSITIONS[1::2]:
        axis = space.axes[p]
        groups = {}
        for c in direct:
            name, refine = axis[c[p]]
            groups.setdefault((c[:p],name,c[p+1:]), {})[refine] = c
        if not groups:
            break
        costs_by_weapon = {}
        for (name,rank), price in zip(axis,space.prices[p]):
            costs_by_weapon.setdefault(name, []).append((rank,price))
        for c in scores:
            name, refine = axis[c[p]]
            levels = groups.get((c[:p],name,c[p+1:]))
            if levels is not None:
                levels[refine] = c
        for (_,name,_),levels in groups.items():
            if len(levels) < 3:
                continue
            lo,hi = min(levels),max(levels)
            highest = levels[hi]
            known = sorted(r for r,c in levels.items() if c in scores)
            # In ascending gold tiers R1 and R2 may already have been simulated.
            # Use their slope for an intermediate R3/R4, but still test the last affordable rank.
            if highest in direct and highest not in protected and len(known)>=2:
                room = max(space.caps) - space.cost(highest) + space.prices[p][highest[p]]
                if any(rank>hi and price<=room for rank,price in costs_by_weapon[name]):
                    a,b = known[-2:]
                    estimates[highest] = (levels[a],levels[b],(hi-a)/(b-a))
                    direct.remove(highest)
                    del levels[hi]
                    hi = max(levels)
            # Never chain predictions across weapons. Both endpoints must be simulated.
            protected.update((levels[lo],levels[hi]))
            for r,c in levels.items():
                if lo < r < hi and c in direct and c not in protected:
                    estimates[c] = (levels[lo], levels[hi], (r-lo)/(hi-lo))
                    direct.remove(c)
    return direct, estimates


def exact_samples(space, choices, target, limit, rng):
    """Sample legal completions by remaining cost without building their Cartesian product."""
    ways = [Counter() for _ in range(len(POSITIONS)+1)]
    ways[-1][0] = 1
    for j in reversed(range(len(POSITIONS))):
        p = POSITIONS[j]
        for i in choices[p]:
            price = space.prices[p][i]
            for rest,n in ways[j+1].items():
                if price + rest <= target:
                    ways[j][price+rest] += n
    if not ways[0][target]:
        return
    for _ in range(limit):
        remaining = target
        c = list(space.base)
        for j,p in enumerate(POSITIONS):
            ticket = rng.randrange(ways[j][remaining])
            for i in choices[p]:
                rest = remaining-space.prices[p][i]
                ticket -= ways[j+1][rest]
                if ticket < 0:
                    c[p], remaining = i, rest
                    break
        yield tuple(c)


def upgrades(space, by_price, parents, target):
    for parent in parents:
        extra = target - space.cost(parent)
        for p, options in by_price.items():
            price = space.prices[p][parent[p]] + extra
            for i in options.get(price, ()):
                yield parent[:p] + (i,) + parent[p+1:]


def continue_investment(space, parent, target):
    """Keep the winning build intact and spend the remaining gold on compatible upgrades."""
    if parent is None:
        return
    weapons = POSITIONS[1::2]
    paid_first = sorted(weapons,key=lambda p:not space.prices[p][parent[p]])
    choices = {}
    for p in paid_first:
        current = parent[p]
        name = space.axes[p][current][0]
        if not space.prices[p][current]:
            # Prefer weapons in the team profile over alphabetical catalog order.
            preferred = [entry.split("@")[0] for entry in space.team[p//4]["weapons"]]
            allowed = {w for (w,_),price in zip(space.axes[p],space.prices[p]) if price}
            name = next((w for w in preferred if w in allowed),None)
        choices[p] = [i for i,(w,_) in enumerate(space.axes[p]) if w==name]
    for p in POSITIONS[::2]:
        choices[p] = range(len(space.axes[p]))
    # Also try buying the other members' weapons first. Never exchange an existing paid weapon.
    for offset in range(len(paid_first)):
        c = list(parent)
        left = target-space.cost(parent)
        for p in paid_first[offset:]+paid_first[:offset]+list(POSITIONS[::2]):
            prices = space.prices[p]
            old = prices[parent[p]]
            affordable = (i for i in choices[p] if old < prices[i] <= old+left)
            c[p] = max(affordable,key=prices.__getitem__,default=parent[p])
            left -= prices[c[p]]-old
            if left==0:
                yield tuple(c)
                break


def tier_proposals(space, scores, parents, target, limit, seed, incumbent=None):
    """Interleave merges, threshold jumps, reallocations and independent exact-cost samples."""
    rng = random.Random(seed + target)
    choices = paid_options(space)
    by_price = {}
    for p, indices in choices.items():
        by_price[p] = {}
        for i in indices:
            by_price[p].setdefault(space.prices[p][i], []).append(i)
    def refunds():
        for c in parents:
            for p, options in by_price.items():
                paid = space.prices[p][c[p]]
                for refund in (1,2):
                    for i in options.get(paid-refund, ()):
                        yield c[:p] + (i,) + c[p+1:]

    jumps = upgrades(space, by_price, parents, target)
    def paired_rotations():
        # Start from the cheaper tiers here: large jumps may unlock a different action.
        for c in upgrades(space, by_price, reversed(parents), target):
            for rotation in space.anchors:
                if rotation != c[-1]:
                    yield c[:-1] + (rotation,)

    if incumbent is None and parents:
        incumbent = max(parents,key=lambda c:sum(scores[c]))
    streams = [continue_investment(space,incumbent,target),
               merged_candidates(space, parents, scores, target, limit), jumps, paired_rotations(),
               upgrades(space, by_price, refunds(), target), exact_samples(space, choices, target, limit, rng)]
    chosen = {}
    while streams and len(chosen) < limit:
        active = []
        for stream in streams:
            for candidate in stream:
                if candidate not in chosen and candidate not in scores:
                    chosen[candidate] = None
                    active.append(stream)
                    break
            if len(chosen) == limit:
                break
        streams = active
    return list(chosen)
