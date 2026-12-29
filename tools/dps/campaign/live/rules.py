"""A budget counts actual copies. No score or estimate can relax the rules."""
from functools import lru_cache
from typing import NamedTuple

from ..model import (InfeasibleArtifact, ROLL, STANDARD_CHARACTERS, STANDARD_WEAPONS,
                     allocate_pieces, artifact_stats, integer, require)


class Build(NamedTuple):
    cons: int
    weapon: str
    refine: int
    artifact: str
    mains: tuple
    rolls: tuple
    level: int = 90


class Plan(NamedTuple):
    members: tuple
    rotation: tuple

    def change(self, slot, **kwargs):
        return Plan(self.members[:slot] + (self.members[slot]._replace(**kwargs),)
                    + self.members[slot + 1:], self.rotation)

    @staticmethod
    def decode(data):
        return Plan(tuple(Build(c, w, r, s, tuple(m), tuple(map(tuple, rolls)), lvl)
                          for c, w, r, s, m, rolls, lvl in data[0]), tuple(data[1]))


def levels(gold):
    return 4 if gold >= 16 else int(gold >= 8)


def caps(gold):
    bonus = 4 if gold >= 12 else 0
    return 32 + bonus, 34 + bonus, 36 + bonus, 24 + bonus


def limited(char, catalog):
    return catalog['characters'][char]['rarity'] == 5 and char not in STANDARD_CHARACTERS


def weapon_cost(key, catalog):
    return int(catalog['weapons'][key]['rarity'] == 5 and key not in STANDARD_WEAPONS)


FIRST_FREE = frozenset(('xianyun', 'shenhe', 'kamisatoayaka', 'ganyu', 'xiao', 'hutao'))


def character_cost(name, cons, catalog):
    if not limited(name, catalog):
        return 0
    return 1 + cons - int(name in FIRST_FREE and cons >= 1)


def allocation(plan, names, catalog):
    # Eight separate costs distinguish a C2 from its weapon even on one unit.
    return tuple(n for name, b in zip(names, plan.members)
                 for n in (character_cost(name, b.cons, catalog),
                           b.refine * weapon_cost(b.weapon, catalog)))


def gold_range(names, catalog):
    n = sum(limited(name, catalog) for name in names)
    return n, sum(character_cost(k,6,catalog) for k in names) + 5*len(names)


def freeze(rolls):
    return tuple(sorted((s, n) for s, n in rolls.items() if n))


def roll_check(mains, rolls, gold):
    # Count positive, actually invested substats, not the names in a template.
    require(1 <= len(rolls) <= 5 and all(k in ROLL and integer(v, 1, 30)
            for k, v in rolls.items()), f'invalid roll counts {rolls}')
    counts = sorted(rolls.values(), reverse=True)
    if len(counts) == 1:
        limit = 8 if next(iter(rolls)) in mains else 14
        require(counts[0] <= limit, f'single-stat cap {rolls} / {mains}')
    elif len(counts) == 2:
        require(counts[0] <= 10 and sum(counts) <= 20, f'two-stat cap {rolls}')
    else:
        three, four, five, crit = caps(gold)
        require(sum(counts[:3]) <= three and sum(counts[:4]) <= four
                and sum(counts) <= five, f'subset caps {rolls}')
        require(rolls.get('cr', 0) + rolls.get('cd', 0) <= crit, f'crit cap {rolls}')


@lru_cache(12000)
def proof(mains, rolls, boosted):
    counts = dict(rolls)
    require(len(rolls) == len(counts), 'duplicate substat')
    roll_check(mains, counts, 12 if boosted else 0)
    return allocate_pieces(mains, counts)


def valid_rolls(mains, rolls, gold):
    try:
        proof(mains, rolls, gold >= 12)
    except (ValueError, InfeasibleArtifact):
        return False
    return True


def cost(plan, names, catalog):
    return sum(allocation(plan, names, catalog))


@lru_cache(16384)
def validate_inputs(team, rotation):
    from .rotations import dimensions
    require(len(rotation) == 6 or len(rotation) >= 14, 'expected a preset or a full composed input')
    require(all(type(v) is int and 0 <= v < limit for v, limit in zip(rotation, dimensions(team))),
            'invalid support or driver input')
    if len(rotation) >= 14:
        from .composer import decode
        decode(team, Plan((), rotation))


def validate(plan, team, catalog, gold):
    validate_inputs(team, plan.rotation)
    validate_build(plan, team, catalog, gold)


def validate_build(plan, team, catalog, gold):
    """Validate actual investment independently of the rotation vocabulary."""
    names = team.names
    require(len(plan.members) == len(set(names)) == len(names) == 4, 'four distinct teammates required')
    require(cost(plan, names, catalog) == gold, 'plan must spend its exact gold')
    require(sum(b.level == 100 for b in plan.members) <= levels(gold), 'level quota')
    for name, b in zip(names, plan.members):
        require(b.level in (90, 100) and integer(b.cons, 0, 6), 'invalid level or constellation')
        if not limited(name, catalog):
            require(b.cons == 6, f'{name} should be free C6')
        w = catalog['weapons'][b.weapon]
        require(w['type'] == catalog['characters'][name]['type'], 'wrong weapon class')
        require(integer(b.refine, 1, 5) and w['rarity'] in (4, 5), 'weapon tier')
        if not weapon_cost(b.weapon, catalog):
            require(b.refine == (5 if w['rarity'] == 4 else 1), 'free weapon refinement')
        require(b.artifact in catalog['sets'], 'unknown artifact')
        proof(b.mains, b.rolls, gold >= 12)


DURATION = 120
# gcsim uses Intn(end-start). This half-open interval is always 360 frames.
ENERGY = 'energy every interval=360,361 amount=1;'


def render(plan, team, duration, iterations, particles=4):
    from .rotations import script
    active, body = script(team, plan, particles)
    return render_rotation(plan, team, duration, iterations, active, body)


def render_rotation(plan, team, duration, iterations, active, body, *, recorded=()):
    require(duration == DURATION, 'the live campaign uses a single 120-second scenario')
    lines = [f'options iteration={iterations} duration={duration} swap_delay=12 hitlag=true;',
             'target lvl=100 resist=0.1;', ENERGY]
    for name, b in zip(team.names, plan.members):
        stats = artifact_stats(dict(mains=b.mains, rolls=dict(b.rolls)))
        params = ' +params=[community_frames=1]' if name in recorded else ''
        lines.extend([f'{name} char{params} lvl={b.level}/{b.level} cons={b.cons} talent=10,10,10;',
                      f'{name} add weapon="{b.weapon}" refine={b.refine} lvl=90/90;',
                      f'{name} add set="{b.artifact}" count=4;',
                      f'{name} add stats {stats};'])
    lines.append(f'active {active};')
    if team.names[0] == 'danica' and plan.members[0].cons >= 2:
        lines.append('let firstdrive = 1;')
    lines.append('while 1 {')
    lines.extend('  ' + line for line in body)
    return '\n'.join([*lines, '  wait(1);', '}', ''])
