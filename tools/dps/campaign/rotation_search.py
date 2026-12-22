"""Bounded proposals over whole policy slots. The simulator scores every proposal."""
import itertools

import investments
from run import digest


def interleave(streams):
    streams = [iter(stream) for stream in streams]
    while streams:
        active = []
        for stream in streams:
            item = next(stream, None)
            if item is not None:
                yield item
                active.append(stream)
        streams = active


def prioritize(space, policy, pos, values):
    """Prefer keeping the current driver's combo and setup when changing supports."""
    drivers = space.spec.get("drivers", {})
    if not drivers:
        return
    picks = {slot: axis[i] for slot, axis, i in zip(space.slots, space.options, policy)}
    slot = space.slots[pos]
    axis = space.options[pos]
    if slot == "order":
        driver = next((n for n in drivers if picks.get(n) in drivers[n]), None)
        if driver:
            # Try variants of a pre-cast opening before dropping the pre-cast.
            orders = space.spec["slots"][slot]
            early = len(orders[picks[slot]]) > len(space.team)
            def priority(i):
                steps = orders[axis[i]]
                return (not steps or steps[-1] != "@" + driver, (len(steps) > len(space.team)) != early)
            values.sort(key=priority)
    elif picks[slot] in drivers.get(slot, ()):
        values.sort(key=lambda i: axis[i] not in drivers[slot])
    else:
        values.sort(key=lambda i: axis[i] in ("field", "extended") or axis[i] in drivers.get(slot, ()))


def mutations(space, policy, rng):
    """Visit slots evenly, then progressively explore pairs without a Cartesian table."""
    changes = {}
    for i, axis in enumerate(space.options):
        values = [v for v in range(len(axis)) if v != policy[i]]
        if values:
            rng.shuffle(values)
            prioritize(space, policy, i, values)
            changes[i] = values

    def single(i):
        for v in changes[i]:
            yield policy[:i] + (v,) + policy[i+1:]

    def pair(i, j):
        # Cycle the shorter axis across the longer one before repeating a value.
        if len(changes[i]) < len(changes[j]):
            i, j = j, i
        a, b = changes[i], changes[j]
        for offset in range(len(b)):
            for k, v in enumerate(a):
                child = list(policy)
                child[i], child[j] = v, b[(k+offset) % len(b)]
                yield tuple(child)

    pairs = list(itertools.combinations(changes, 2))
    rng.shuffle(pairs)
    singles = interleave(single(i) for i in changes)
    doubles = interleave(pair(i, j) for i, j in pairs)
    return singles, doubles


def recombine(space, parent, scores):
    """Cross the incumbent with measured alternatives on identical gear."""
    same = [c for c in scores if c[:-1] == parent[:-1] and c != parent]
    if not same:
        return
    ranked = sorted(same, key=lambda c: (-sum(scores[c]), c))
    donors = ranked[:3] + [min(same, key=lambda c: (-scores[c][i], c)) for i in (0, 1)]
    best = space.policies[parent[-1]]
    for donor in dict.fromkeys(donors):
        other = space.policies[donor[-1]]
        for i, v in enumerate(other):
            if v != best[i]:
                yield best[:i] + (v,) + best[i+1:]
                yield other[:i] + (best[i],) + other[i+1:]


def proposals(space, parent, scores, rng):
    """Mix authored starts, local edits, crossover and two-slot jumps."""
    policy = space.policies[parent[-1]]
    singles, pairs = mutations(space, policy, rng)
    starts = (space.policies[r] for r in space.anchors)
    # Keep a short prefix of known openings even on a tiny budget.
    yield from itertools.islice(starts, 4)
    yield from interleave((recombine(space, parent, scores), singles, pairs, starts))


def jumps(space, parent, scores, rng, limit):
    """Supplement an exhaustive single-slot sweep with distinct multi-slot proposals."""
    base = space.policies[parent[-1]]
    _, pairs = mutations(space, base, rng)
    def variants():
        for policy in interleave((recombine(space, parent, scores), pairs)):
            if sum(a != b for a, b in zip(base, policy)) >= 2:
                yield parent[:-1] + (space.register(policy),)

    known = (c for c in scores if c[:-1] == parent[:-1])
    return distinct_trials(space, [variants()], limit, itertools.chain(known, space.policy_neighbors(parent)))


def distinct_trials(space, streams, limit, known):
    """A policy can differ only in unused slots or in folded constellation guards."""
    def fingerprint(c):
        return digest(space.render(c, 1, 90, 1).encode())

    seen = {fingerprint(c) for c in known}
    def unique(stream):
        for c in stream:
            key = fingerprint(c)
            if key not in seen:
                seen.add(key)
                yield c

    return list(itertools.islice(interleave(unique(stream) for stream in streams), limit))


def rotation_trials(space, group, width, limit, rng, excluded=()):
    """Round-robin across investments, deduplicating after expansion and C-level folding."""
    if limit <= 0:
        return []
    parents = investments.leaders(space, group, width)

    def variants(parent):
        for policy in proposals(space, parent, group, rng):
            yield parent[:-1] + (space.register(policy),)

    return distinct_trials(space, (variants(c) for c in parents), limit, itertools.chain(group, excluded))
