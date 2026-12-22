"""Generate discrete, legal neighbors in response to a measured combat trace."""
from functools import lru_cache

from .rules import caps, freeze, valid_rolls

CRIT = ('cr', 'cd')
SCALING = ('atk%', 'hp%', 'def%', 'em')
# A missed trigger matters most for abilities providing sustained application,
# healing or buffs to the whole party. Every alternative is still simulated.
BURST_DEPENDENT = frozenset((
    'yelan', 'xingqiu', 'xiangling', 'bennett', 'faruzan', 'furina', 'shenhe',
    'xianyun', 'xiao', 'nicole', 'pingmo', 'escoffier', 'valeriy', 'mitya', 'anastasya',
))


@lru_cache(maxsize=8192)
def redistribute(mains, original, boosted, target, amount, order=()):
    """Move rolls to one target, including moves that require two donors."""
    counts = dict(original)
    gold = 12 if boosted else 0
    if amount < 1 or target not in counts or len(counts) < 3:
        return None
    priority = list(dict.fromkeys([*order, *sorted(counts, key=counts.get, reverse=True)]))
    donors = [k for k in priority if k in counts and k != target]
    if not donors:
        return None
    # Greedy repairs and modest, exact two-donor splits cover high ER
    # thresholds without enumerating every individual piece distribution.
    candidates = []
    for i, a in enumerate(donors):
        other = donors[:i] + donors[i+1:]
        for x in (amount, (amount+1)//2, max(1, amount-2)):
            remaining = amount
            variant = counts.copy()
            for s in (a, *other):
                use = min(x if s == a else remaining, variant[s]-1, remaining)
                remaining -= use
                variant[s] -= use
            if remaining:
                continue
            variant[target] += amount
            v = freeze(variant)
            if v not in candidates:
                candidates.append(v)
                if valid_rolls(mains, v, gold):
                    return v
    return None


def add_rolls(plan, g, i, stat, amount, order=()):
    b = plan.members[i]
    moved = redistribute(b.mains, b.rolls, g >= 12, stat, amount, order)
    return plan.change(i, rolls=moved) if moved else None


def recharge_ladder(pool, g, plan, result):
    scene = result.samples[0]
    risk = []
    for i, (name, m) in enumerate(zip(pool.team.names, scene['members'])):
        casts, early = m['bursts']/scene['n'], m['early']/scene['n']
        late = casts-early
        if not casts:
            continue
        if name in BURST_DEPENDENT or early-late > .2 or (i == 0 and casts < 4):
            priority = (early-late) + .5*(name in BURST_DEPENDENT) + .2*(casts < 5)
            risk.append((priority, i))
    order = [i for _, i in sorted(risk, reverse=True)]
    for n in (5, 9, 2):
        joint = plan
        for i in order:
            b = plan.members[i]
            current = dict(b.rolls).get('er')
            if current is None:
                continue
            if current+n > 18:
                continue
            moved = add_rolls(plan, g, i, 'er', n, ('cd', 'atk%', 'hp%', 'em'))
            if moved:
                yield moved
                joint = joint._replace(members=joint.members[:i]+(moved.members[i],)+joint.members[i+1:])
        if sum(a != b for a, b in zip(plan.members, joint.members)) > 1:
            yield joint
    for i in order:
        b = plan.members[i]
        if b.mains[0] != 'er':
            mains = ('er', *b.mains[1:])
            if valid_rolls(mains, b.rolls, g):
                yield plan.change(i, mains=mains)
        if dict(b.rolls).get('er', 0) >= 5:
            for stat in SCALING:
                moved = add_rolls(plan, g, i, stat, 3, ('er',))
                if moved:
                    yield moved
                    break


def crit_sweep(pool, g, plan, result):
    """Inspect unrounded attack snapshots. Do not treat C6 Hu Tao like Cryo."""
    order = sorted(range(4), key=lambda s: -result.damage[s])
    for i in order:
        name = pool.team.names[i]
        b = plan.members[i]
        m = result.observations[i]
        if not m['critable']:
            continue
        overflow = m['overflow']/m['critable']
        if overflow < .012:
            continue
        rolls = dict(b.rolls)
        if not set(CRIT) <= set(rolls):
            continue
        if name == 'hutao' and b.cons == 6:
            # Her Minor Rite changes the return on crit above 100% for the
            # active C6 window. Explore both sides of the current allocation.
            for stat, donor in (('cd','cr'),('cr','cd'),('hp%','cr'),('em','cr')):
                for n in (2, 5):
                    moved = add_rolls(plan, g, i, stat, n, (donor,))
                    if moved:
                        yield moved
            continue
        for n in dict.fromkeys((max(1, round(overflow/.03305)), 1, 2, 4)):
            if rolls['cr'] <= n:
                continue
            for stat in ('cd', *SCALING, 'er'):
                if stat in rolls:
                    variant = dict(rolls, cr=rolls['cr']-n)
                    variant[stat] += n
                    frozen = freeze(variant)
                    if valid_rolls(b.mains, frozen, g):
                        yield plan.change(i, rolls=frozen)
        # An attack / HP circlet frees the fifth slot for a CD substat.
        # Keep it only if the resulting main and substats are jointly legal.
        if b.mains[2] == 'cd' and overflow > .03:
            for scale in SCALING:
                if scale not in rolls:
                    continue
                mains = (*b.mains[:2], scale)
                for target in (1, 2, 3):
                    cd = caps(g)[3]-target
                    changed = dict(rolls, cd=cd, cr=target)
                    changed[scale] += rolls['cr'] + rolls['cd'] - target - cd
                    frozen = freeze(changed)
                    if valid_rolls(mains, frozen, g):
                        yield plan.change(i, mains=mains, rolls=frozen)


def recover_weapon(pool, g, candidate, previous):
    """Replace energy lost when a free weapon must finally be bought out."""
    for i, (old, new) in enumerate(zip(previous.members, candidate.members)):
        if old.weapon == new.weapon or not old.weapon.startswith(('favonius','sacrificial')):
            continue
        if old.weapon.startswith('sacrificial'):
            for variant in range(pool.dims[i+1] if i else 0):
                r = list(candidate.rotation)
                r[i+1] = variant
                yield candidate._replace(rotation=tuple(r))
        targets = [i] + [j for j, name in enumerate(pool.team.names)
                         if j != i and name in BURST_DEPENDENT and old.weapon.startswith('favonius')]
        for n in (5, 10):
            joint = candidate
            for j in targets:
                alt = add_rolls(candidate, g, j, 'er', n, ('cd', 'atk%', 'hp%', 'em'))
                if alt:
                    yield alt
                    joint = joint.change(j, rolls=alt.members[j].rolls)
            if len(targets) > 1 and joint != candidate:
                yield joint
        if new.mains[0] != 'er':
            mains = ('er', *new.mains[1:])
            if valid_rolls(mains, new.rolls, g):
                yield candidate.change(i, mains=mains)


def reaction_moves(pool, plan, result):
    """Probe timed input changes on a real contender, keeping every artifact.

    Only the order of evaluation responds to the short screen. The held-out
    120 s validation does not participate in generating or ranking options.
    """
    from .composer import Sequence, attach
    name = pool.team.names[0]
    r = plan.rotation
    split, weave = r[12:14] if len(r) >= 14 else (0, 7 if r[5] else 0)

    def set_inputs(*params):
        return attach(plan, Sequence(*params, split, weave))

    if name == 'yanfei':
        scene = result.samples[0]
        sparse = scene['members'][0]['bursts'] < scene['n']*4
        hit = result.reaction or 0
        # Explore seal-aware and aura-aware endings separately. Against
        # inconsistent Hydro, prefer to test an additional normal first.
        order = (18,21,19,17,20,16) if hit < .85 else (17,20,16,19,21,18)
        for end in order:
            yield set_inputs(10, 0, 2, 0, 2, end)
            yield set_inputs(14 if sparse else 11, 7, 3, 12, 1, end)
        for phrase in (12, 13, 14, 15):
            yield set_inputs(14, phrase, 2, 0, 2, 18)
            yield set_inputs(11, 0, 2, phrase, 2, 20)
        if len(r) == 14:
            for end in order:
                yield set_inputs(*r[6:11], end)
    elif name == 'xiao':
        scene = result.samples[0]
        # If the opening rarely reaches Q, try receiving the E particles,
        # prefunneling one E before support swaps and a shorter field window.
        weak = scene['members'][0]['bursts'] < 5 * scene['n']
        starts = (10,7,4,5,2,0) if weak else (2,0,4,10,1,7)
        if plan.members[0].cons == 6:
            choices = [(8,8,0),(9,9,0),(8,9,7),(9,3,5),(8,11,4),(17,8,12),(8,0,9)]
        else:
            choices = [(0,0,0),(12,12,0),(1,12,9),(13,1,0),(14,14,5),(21,12,9),(6,0,4)]
        for i,start in enumerate(starts):
            for j,(a,b,end) in enumerate(choices):
                yield set_inputs(start,a,(i+j)%3,b,(i*2+j)%4,end)
    elif name == 'hutao':
        # Protect both stacked C1 openings while testing the same tails.
        starts = (0,57,225,228) if plan.members[0].cons else (228,285)
        if len(r) == 14:
            starts = tuple(dict.fromkeys([r[6],*starts]))
        for start in starts:
            for tail,end in ((7,0),(8,6),(0,5),(1,6)):
                yield set_inputs(start,2,0,tail,6,end)
    elif name == 'ganyu':
        c6 = plan.members[0].cons == 6
        for start in ((9, 10, 3, 0, 5) if c6 else (5, 10, 3, 0)):
            # Always include ordinary charged shots. A conditional branch
            # never makes the whole segment contingent on an aura.
            for phrase in ((7,8,9,4) if c6 else (8,9,4)):
                yield set_inputs(start,0,1,phrase,2,6 if c6 else 0)
                yield set_inputs(start,phrase,1,0,1,7 if c6 else 2)
