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
                ends_on_driver = steps and (steps[-1] == "@" + driver or steps[-1].startswith(driver + " "))
                return (not ends_on_driver, (len(steps) > len(space.team)) != early)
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


def coordinated(space, parent, scores):
    """Cross whole support sequences with field combos on the current build."""
    if not space.spec.get("supportSetups"):
        return
    policy = space.policies[parent[-1]]
    picks = {name: axis[i] for name, axis, i in zip(space.slots, space.options, policy)}
    seen = {space.policies[c[-1]] for c in scores if c[:-1] == parent[:-1]}
    for driver, setups in space.spec["supportSetups"].items():
        choices = space.spec["drivers"][driver]
        current = picks[driver]
        if current not in choices:
            continue
        # Start with a different setup for each combo, then vary just the
        # opening (e.g. an early E). Spend the remaining slots on the leader.
        starts = list(zip(choices, itertools.cycle(setups)))
        orders = dict.fromkeys(s["order"] for s in setups)
        openings = ((combo, dict(setup, order=o)) for combo, setup in starts
                    for o in orders if o != setup["order"])
        ordered = sorted(setups, key=lambda s: s["order"] != picks["order"])
        combos = dict.fromkeys([current, *choices])
        for combo, setup in itertools.chain(starts, openings, itertools.product(combos, ordered)):
            variant = {**picks, **setup, driver: combo}
            child = tuple(axis.index(variant[name]) for name, axis in zip(space.slots, space.options))
            if child not in seen:
                seen.add(child)
                yield child


def ranked_rotations(space, parent, scores):
    """Rank distinct loops within the same investment. Never transfer the score."""
    key = investments.investment(space, parent)
    seen = {parent[-1]}
    for c in sorted(scores, key=lambda v: (-sum(scores[v]), v)):
        if c[-1] not in seen and investments.investment(space, c) == key:
            seen.add(c[-1])
            yield c[-1]


def pyronado_setups(space, parent):
    """Move Hydro closer to Pyronado and delay Guoba until after the snapshot."""
    if not space.spec.get("supportSetups"):
        return
    slots = space.spec["slots"]
    if not all("QA-EA" in slots.get(n, {}) for n in ("bennett", "xiangling")):
        return
    policy = space.policies[parent[-1]]
    picks = {n: axis[i] for n, axis, i in zip(space.slots, space.options, policy)}
    for driver in space.spec["supportSetups"]:
        combos = space.spec["drivers"][driver]
        if picks[driver] not in combos or driver in ("bennett", "xiangling"):
            continue
        hydro = next((n for n in ("xingqiu", "yelan") if n != driver and n in slots), None)
        if not hydro:
            continue
        late = f"bennett-{hydro}-xiangling-{driver}"
        early = f"{driver}-E-{hydro}-bennett-xiangling-{driver}"
        # Keep every input guarded by its existing skill and on-field checks.
        for order, setup, visit in ((late, "QA-EA", "QA-EA"), (early, "QA-EA", "EA-QA"),
                                    (early, "EQ-wave", "EA-QA"), (f"{driver}-E-{late}", "EQ-wave", "QA-EA")):
            if order not in slots["order"]:
                continue
            # With a pre-cast, start from the alternative field combos.
            choices = reversed(combos) if "-E-" in order else (picks[driver],)
            for combo in choices:
                plan = {"order": order, driver: combo, hydro: setup, "bennett": visit, "xiangling": "QA-EA"}
                yield plan


def proposals(space, parent, scores, rng):
    """Mix authored starts, local edits, crossover and two-slot jumps."""
    policy = space.policies[parent[-1]]
    singles, pairs = mutations(space, policy, rng)
    starts = (space.policies[r] for r in space.anchors)
    tried = {c[-1] for c in scores if c[:-1] == parent[:-1]}
    untried = (r for r in ranked_rotations(space, parent, scores) if r not in tried)
    for r in itertools.islice(untried, 2):
        yield space.policies[r]
    # Once the first openings have run, compare a full vaporize setup even
    # on fixed gear. Short searches may never reach the first weapon swap.
    if space.spec.get("supportSetups") and len(scores) > 1:
        for plan in itertools.islice(pyronado_setups(space, parent), 2):
            yield tuple(axis.index(plan[n]) for n, axis in zip(space.slots, space.options))
    # Keep a short prefix of known openings even on a tiny budget.
    yield from itertools.islice(starts, 4)
    linked = coordinated(space, parent, scores)
    yield from interleave((linked, recombine(space, parent, scores), singles, linked, pairs, starts))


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


def retime_trials(space, group, limit, rng):
    """Retry short support visits and field strings on the best measured loadout."""
    if limit <= 0 or not space.spec.get("timingDrivers"):
        return []
    parent = min(group, key=lambda c: (-sum(group[c]), c))
    policy = space.policies[parent[-1]]
    picks = {n: axis[i] for n, axis, i in zip(space.slots, space.options, policy)}
    drivers = space.spec["drivers"]
    driver = next((n for n in space.spec["timingDrivers"] if picks[n] in drivers[n]), None)
    if driver is None:
        return []
    supports = [n for n in space.spec["shortVisits"] if n != driver]
    orders = ["-".join((*order, driver)) for order in itertools.permutations(supports)]
    if driver == "mitya":
        # Keep split visits in contention during retiming. Otherwise the
        # second sweep drops every early core and mid-loop support visit.
        orders.extend(key for key in space.spec["slots"]["order"]
                      if key.startswith(("core0-", "core1-", "core2-", "split-core", "refresh-core")))
    options = [dict.fromkeys([picks[n], *space.spec["shortVisits"][n]]) for n in supports]
    visits = [dict(zip(supports, row), order=order)
              for row in itertools.product(*options) for order in orders]
    strings = list(drivers[driver])
    rng.shuffle(visits)
    rng.shuffle(strings)

    def trial(changes):
        plan = {**picks, **changes}
        indices = tuple(axis.index(plan[n]) for n, axis in zip(space.slots, space.options))
        return parent[:-1] + (space.register(indices),)

    # Isolate each change, but also try both together even if neither wins
    # alone. A longer support visit can make a shorter field string viable.
    streams = [(trial(v) for v in visits),
               (trial({driver: s}) for s in strings),
               (trial({**v, driver: s}) for v, s in zip(itertools.cycle(visits), strings))]
    if driver == "mitya" and "beacon-return" in picks:
        # Compare releases and the time before the final channel jointly.
        # Keep teammates, visit order, gear and spend fixed in this stream.
        pauses = space.spec["slots"]["beacon-return"]
        split = [key for key in orders if key.startswith(("split-core", "refresh-core"))]
        if picks["order"] in split:
            split = [picks["order"]]
        variants = list(itertools.product(split, pauses, strings))
        rng.shuffle(variants)
        streams.append((trial({"order": order, "beacon-return": pause, driver: s})
                        for order, pause, s in variants))
    return distinct_trials(space, streams, limit, (c for c in group if c[:-1] == parent[:-1]))
