"""Price-preserving neighbors, investment paths and realistic substat templates."""
from functools import lru_cache
from itertools import combinations, combinations_with_replacement

from .rules import (FIRST_FREE, Build, Plan, caps, freeze, gold_range, levels, limited, valid_rolls,
                    weapon_cost)
from .roster import get_role
from .rotations import START, dimensions

STAT = dict(a='atk%', p='hp%', d='def%', e='er', m='em', r='cr', h='heal')
# The final letter d in the circlet slot means crit damage, never DEF.
CR_WEAPONS = set('skywardharp deathmatch balladofthefjords primordialjadewingedspear '
                 'staffofthescarletsands carpio lostprayertothesacredwinds cashflowsupervision '
                 'polarstar hunterspath scionoftheblazingsun wolffang primordialjadecutter '
                 'serpentspine athousandblazingsuns beaconofthereedsea '
                 'clashofkings sacrificialjade'.split())
CR_ASC = set('xiao yelan chiori'.split())
CD_WEAPONS = set('aquasimulacra thefirstgreatmagic thewidsith tomeoftheeternalflow '
                 'surfsup staffofhoma jiegui mistsplitterreforged urakumisugiri '
                 'lightoffoliarincision kagurasverity splendoroftranquilwaters '
                 'reliquaryoftruth starsealededict vividnotions tulaytullahsremembrance dawningfrost'.split())
ER_WEAPONS = set('thecatch skywardspine skywardblade sacrificialbow '
                 'sacrificialsword fleuvecendreferryman festeringdesire engulfinglightning '
                 'elegyfortheend balladoftheboundlessblue'.split())


def main_stats(code, element):
    return tuple(element+'%' if k == 'x' else 'cd' if k == 'd' and i == 2 else STAT[k]
                 for i, k in enumerate(code))


def choose_mains(role, weapon, name, aset):
    main = role.mains[0]
    if main[-1] not in 'dr':
        return main
    cr_bonus = (weapon in CR_WEAPONS) + (aset in ('blizzardstrayer', 'marechausseehunter'))
    cr_bonus += (name in CR_ASC or name in ('ganyu', 'yanfei', 'keqing', 'qingping'))
    use_damage = cr_bonus >= 1 and (weapon not in CD_WEAPONS or cr_bonus >= 2)
    other = main[:2] + ('d' if use_damage else 'r')
    return other if other in role.mains else main


def template(team, slot, catalog, gold, weapon, aset, code=None, bias=0, *, role=None):
    name = team.names[slot]
    role = role or get_role(team, slot)
    code = code or choose_mains(role, weapon, name, aset)
    mains = main_stats(code, catalog['characters'][name]['element'])
    if role.stats.endswith('!'):
        return mains, freeze({STAT[x]: 10 for x in role.stats[:-1]})
    n = len(role.stats) + 2
    crit = caps(gold)[3]
    # Seed the split, then move discrete rolls using measured pre-clamp values.
    rate = 14 if 'cd' in mains else 9 if 'cr' in mains else 13
    if weapon in CR_WEAPONS:
        rate -= 4
    if name in CR_ASC or name in ('yanfei', 'keqing'):
        rate -= 2
    if name == 'ganyu':
        rate -= 2
    if name == 'qingping' or 'qingping' in team.names and name in ('pingmo', 'ganyu'):
        rate -= 2
    if aset == 'blizzardstrayer':
        rate -= 6
    if aset == 'marechausseehunter':
        rate -= 5
    if name in ('xiao', 'ganyu', 'yanfei', 'pingmo', 'hutao'):
        rate += 1
    if gold >= 12:
        rate += 2
    if weapon in CD_WEAPONS:
        rate += 2
    rate = min(crit - 4, max(2, rate + bias))
    free = [STAT[x] for x in role.stats]
    distribution = {3: [8], 4: [6, 4], 5: [6, 4, 2]}[n]
    if 'er' in free and ('er' in mains or weapon.startswith('favonius') or weapon in ER_WEAPONS):
        distribution = sorted(distribution, reverse=True)
        free = [x for x in free if x != 'er'] + ['er']
        if n == 4:
            distribution = [8, 2]
    rolls = dict(zip(free, distribution))
    rolls.update(cr=rate, cd=crit-rate)
    for adjust in range(0, crit):
        for r in (rate+adjust, rate-adjust):
            if not 0 < r < crit:
                continue
            rolls.update(cr=r, cd=crit-r)
            key = freeze(rolls)
            if valid_rolls(mains, key, gold):
                return mains, key
    raise ValueError(f'No legal distribution {name}, {mains}, {rolls}')


@lru_cache(maxsize=4096)
def boundary_rolls(mains, original, boosted):
    """Cross the 12-gold boundary without undoing an ER or crit adjustment.

    Limits rise together by four. Try the original main stats and remove
    or add only the necessary rolls, preserving every positive stat. At
    equal cost the caller keeps a legal allocation unchanged.
    """
    counts = dict(original)
    if len(counts) < 3:
        return original
    direction = 1 if boosted else -1
    gold = 12 if boosted else 11
    if not boosted and valid_rolls(mains, original, gold):
        return original
    # Prefer CD for new rolls. During downgrade prioritize the largest
    # stat among the two crit stats, then scaling, and keep ER if possible.
    keys = sorted(counts, key=lambda k: (k == 'er', k not in ('cd','cr'),
                                          k != 'cd' if boosted else -counts[k]))
    for n in (range(4, 0, -1) if boosted else range(1, 5)):
        for ordered in combinations_with_replacement(keys, n):
            changed = counts.copy()
            for stat in ordered:
                changed[stat] += direction
            if min(changed.values()) < 1:
                continue
            frozen = freeze(changed)
            if valid_rolls(mains, frozen, gold):
                return frozen
    return original if boosted else None


class Pool:
    def __init__(self, team, catalog, *, roles=None, dims=None):
        self.team = team
        self.catalog = catalog
        self.roles = roles if roles is not None else [get_role(team, i) for i in range(4)]
        self.paid = [[key for key in r.weapons if weapon_cost(key, catalog)] for r in self.roles]
        self.free = [[key for key in r.weapons if not weapon_cost(key, catalog)] for r in self.roles]
        self.chars = [limited(n, catalog) for n in team.names]
        self.free_c1 = [int(n in FIRST_FREE) for n in team.names]
        self.low, self.high = gold_range(team.names, catalog)
        self.dims = dims if dims is not None else dimensions(team)
        self.templates = {}

    def gear(self, i, gold, weapon, aset, code=None, bias=0):
        key = (i, gold >= 12, weapon, aset, code, bias)
        if key not in self.templates:
            self.templates[key] = template(self.team, i, self.catalog, gold, weapon, aset, code, bias,
                                           role=self.roles[i])
        return self.templates[key]

    def select(self, slot, gold, w, refine, cons, level, artifact=None):
        artifact = artifact or self.roles[slot].sets[0]
        mains, rolls = self.gear(slot, gold, w, artifact)
        return Build(cons, w, refine, artifact, mains, rolls, level)

    def free_rank(self, weapon):
        return 5 if self.catalog['weapons'][weapon]['rarity'] == 4 else 1

    def seed(self, gold, rng=None):
        if not self.low <= gold <= self.high:
            raise ValueError('outside budget')
        # Eight axes: four possible constellations then four limited weapons.
        counts = [self.free_c1[i] if flag else 6 for i, flag in enumerate(self.chars)] + [0]*4
        open_axes = [i for i, cap in enumerate([6]*4 + [5]*4) for _ in range(cap - counts[i])]
        if rng:
            rng.shuffle(open_axes)
        else:
            # Round-robin constellations, signatures, then further refinements.
            open_axes = [i for j in range(6) for i in range(4) if j < 6-counts[i]]
            open_axes += [i + 4 for _ in range(5) for i in range(4)]
        for axis in open_axes[:gold-self.low]:
            counts[axis] += 1
        promoted = levels(gold)
        first = rng.randrange(4) if rng and promoted == 1 else 0
        builds = []
        for i in range(4):
            price = counts[i+4]
            group = self.paid[i] if price else self.free[i]
            # A random restart must not always issue the same catalyst.
            weapon = rng.choice(group) if rng and i == 0 and self.team.names[0] == 'yanfei' and (
                'nicole' in self.team.names) else group[0]
            level = 100 if promoted == 4 or promoted and i == first else 90
            builds.append(self.select(i, gold, weapon, price or self.free_rank(weapon), counts[i], level))
        return Plan(tuple(builds), START)

    def tier(self, plan, gold):
        out = plan
        if levels(gold) == 4 or not levels(gold):
            lv = 100 if levels(gold) else 90
            out = Plan(tuple(b._replace(level=lv) for b in out.members), plan.rotation)
        elif sum(b.level == 100 for b in out.members) != 1:
            out = Plan(tuple(b._replace(level=100 if i == 0 else 90)
                             for i, b in enumerate(out.members)), plan.rotation)
        for slot, b in enumerate(out.members):
            legal = valid_rolls(b.mains, b.rolls, gold)
            # Only a real cap change can demand reallocation. In particular,
            # redirecting four crit rolls towards ER must survive a C upgrade.
            if legal and (gold != 12 or not valid_rolls(b.mains, b.rolls, 11)):
                continue
            key = boundary_rolls(b.mains, b.rolls, gold >= 12)
            if key is not None and valid_rolls(b.mains, key, gold):
                out = out.change(slot, rolls=key)
            else:
                mains, key = self.gear(slot, gold, b.weapon, b.artifact)
                out = out.change(slot, mains=mains, rolls=key)
        return out

    def switch_weapon(self, plan, gold, i, weapon, rank, adjust=True):
        b = plan.members[i]
        options = dict(weapon=weapon, refine=rank)
        if adjust and (weapon in CR_WEAPONS) != (b.weapon in CR_WEAPONS):
            options['mains'], options['rolls'] = self.gear(i, gold, weapon, b.artifact)
        return plan.change(i, **options)

    def step(self, plan, gold, delta, wide=False):
        """Change actual cost by exactly one, never spend a free constellation."""
        base = self.tier(plan, gold)
        for i, b in enumerate(base.members):
            if self.chars[i]:
                minimum = self.free_c1[i]
                target = max(minimum,b.cons) + delta
                if minimum <= target <= 6:
                    yield base.change(i, cons=target)
        for i, b in enumerate(base.members):
            if b.weapon in self.paid[i]:
                if 1 <= b.refine + delta <= 5:
                    yield base.change(i, refine=b.refine+delta)
                elif delta < 0:
                    w = self.free[i][0]
                    trial = self.switch_weapon(base, gold, i, w, self.free_rank(w))
                    yield trial
                    if wide and (trial.members[i].mains, trial.members[i].rolls) != (b.mains, b.rolls):
                        yield self.switch_weapon(base, gold, i, w, self.free_rank(w), adjust=False)
            elif delta > 0:
                for w in self.paid[i] if wide else self.paid[i][:1]:
                    trial = self.switch_weapon(base, gold, i, w, 1)
                    yield trial
                    if wide and (trial.members[i].mains, trial.members[i].rolls) != (b.mains, b.rolls):
                        yield self.switch_weapon(base, gold, i, w, 1, adjust=False)

    def transfer(self, plan, gold, rng):
        # At the 8/12/16 boundaries a price transfer is still in the same tier.
        alts = list(self.step(plan, gold, -1))
        rng.shuffle(alts)
        for base in alts:
            choices = list(self.step(base, gold, 1, True))
            rng.shuffle(choices)
            for other in choices:
                if other != plan:
                    yield other

    def level_moves(self, plan, gold):
        if levels(gold) == 1:
            for slot, b in enumerate(plan.members):
                if b.level != 100:
                    yield Plan(tuple(m._replace(level=100 if i == slot else 90)
                                     for i, m in enumerate(plan.members)), plan.rotation)

    def weapons(self, plan, gold, slot):
        b = plan.members[slot]
        paid = b.weapon in self.paid[slot]
        for w in self.paid[slot] if paid else self.free[slot]:
            if w != b.weapon:
                yield self.switch_weapon(plan, gold, slot, w, b.refine if paid else self.free_rank(w))

    def gear_moves(self, plan, gold, slot):
        b = plan.members[slot]
        for s in self.roles[slot].sets:
            if s != b.artifact:
                if {s, b.artifact} & {'blizzardstrayer', 'marechausseehunter'}:
                    mains, rolls = self.gear(slot, gold, b.weapon, s)
                    yield plan.change(slot, artifact=s, mains=mains, rolls=rolls)
                else:
                    yield plan.change(slot, artifact=s)
        for code in self.roles[slot].mains:
            mains, rolls = self.gear(slot, gold, b.weapon, b.artifact, code)
            if mains != b.mains:
                yield plan.change(slot, mains=mains, rolls=rolls)

    def shifts(self, plan, gold, slot, size):
        b = plan.members[slot]
        for a, z in combinations(dict(b.rolls), 2):
            for left, right in ((a, z), (z, a)):
                cur = dict(b.rolls)
                if cur[left] <= size:
                    continue
                cur[left] -= size
                cur[right] += size
                rolls = freeze(cur)
                if valid_rolls(b.mains, rolls, gold):
                    yield plan.change(slot, rolls=rolls)

    def balance(self, plan, gold, observations):
        # Compare the marginal value of CR and CD at the hit snapshots. Re-test
        # every proposed change in the simulator: this is not a DPS estimate.
        multi = plan
        for i, (b, stats) in enumerate(zip(plan.members, observations)):
            rolls = dict(b.rolls)
            if 'cr' not in rolls or 'cd' not in rolls or not stats['critable']:
                continue
            rate, damage = (stats[k]/stats['critable'] for k in ('rate', 'critDamage'))
            overflow = stats['overflow']/stats['critable']
            target_delta = round((min(.99, .5*rate + .25*damage)-rate)/.03305)
            if overflow > .012:
                target_delta = min(target_delta, -max(1, round(overflow/.03305)))
            delta = max(1-rolls['cr'], min(target_delta, rolls['cd']-1))
            while delta:
                proposed = dict(rolls, cr=rolls['cr']+delta, cd=rolls['cd']-delta)
                key = freeze(proposed)
                if valid_rolls(b.mains, key, gold):
                    yield plan.change(i, rolls=key)
                    multi = multi.change(i, rolls=key)
                    break
                delta += 1 if delta < 0 else -1
        if multi != plan:
            yield multi

    def redirect_excess(self, plan, gold, observations):
        # A CD circlet permits at most 24 CD rolls across the other four
        # pieces. Blizzard, C6 Qingping, and Cryo resonance can then make a
        # pure CR -> CD transfer impossible even when several hits overcap.
        priority = sorted(range(4), key=lambda s: -observations[s]['overflow'])
        for i in priority:
            b, obs = plan.members[i], observations[i]
            if not obs['critable'] or obs['overflow']/obs['critable'] <= .012:
                continue
            rolls = dict(b.rolls)
            n = min(rolls.get('cr', 0)-1, max(1, round(obs['overflow']/obs['critable']/.03305)))
            if n < 1:
                continue
            for target in ('atk%', 'hp%', 'def%', 'em'):
                if target not in rolls:
                    continue
                for k in range(n, 0, -1):
                    shifted = rolls.copy()
                    shifted['cr'] -= k
                    shifted[target] += k
                    key = freeze(shifted)
                    if valid_rolls(b.mains, key, gold):
                        yield plan.change(i, rolls=key)
                        break
            # Recheck a different main stat and rebalance later in the beam.
            if b.mains[-1] == 'cr':
                mains = (*b.mains[:2], 'cd')
                delta = min(rolls.get('cd', 0)-1, max(0, 9-n))
                if delta >= 0:
                    key = freeze(dict(rolls, cr=rolls['cr']+delta, cd=rolls['cd']-delta))
                    if valid_rolls(mains, key, gold):
                        yield plan.change(i, rolls=key, mains=mains)

    def recharge(self, plan, gold, samples):
        # Detect a missing recharge cycle in the second minute and re-test
        # with gear changes. One charge at t=0 comes from a full-energy start.
        scene = samples[0]
        loss = []
        for i, m in enumerate(scene['members']):
            early = m['early']/scene['n']
            late = (m['bursts']-m['early'])/scene['n']
            if early-late > .25 or early+late < 3:
                loss.append((early-late+.4*(early+late < 3),i))
        for _, i in sorted(loss, reverse=True):
            b = plan.members[i]
            rolls = dict(b.rolls)
            if 'er' in rolls:
                for source in sorted(rolls, key=rolls.get, reverse=True):
                    if source == 'er' or rolls[source] < 3:
                        continue
                    size = min(4, rolls[source]-1)
                    shifted = rolls.copy()
                    shifted[source] -= size
                    shifted['er'] += size
                    key = freeze(shifted)
                    if valid_rolls(b.mains, key, gold):
                        yield plan.change(i, rolls=key)
                        break
            if b.mains[0] != 'er':
                mains = ('er', *b.mains[1:])
                if valid_rolls(mains, b.rolls, gold):
                    yield plan.change(i, mains=mains)
            if b.weapon in self.free[i] and not b.weapon.startswith('favonius'):
                for w in self.free[i]:
                    if w.startswith('favonius'):
                        yield self.switch_weapon(plan, gold, i, w, 5)

    def presets(self, plan):
        """Switch a composed driver back to a preset without a dormant tail."""
        r = plan.rotation
        weave = r[5] if len(r) == 6 else int(bool(r[13]))
        for driver in range(self.dims[1]):
            trial = plan._replace(rotation=(r[0], driver, *r[2:5], weave))
            if trial != plan:
                yield trial

    def actions(self, plan, rng):
        """Interleave one-coordinate neighbors across every active input."""
        from .composer import limits, mixed_digits

        r = plan.rotation
        composed = len(r) > 6
        bounds = self.dims + (limits(self.team) if composed else ())
        if len(r) > 14:
            from .duet import bounds as duet_bounds
            bounds += duet_bounds(r)
        axes = []
        for pos, limit in enumerate(bounds):
            if composed and pos in (1, 5):
                continue
            if pos == 6 and self.team.names[0] == 'hutao':
                # Charge 1, 2, 3 can be edited separately. Preserve the two
                # untouched inputs instead of materializing 343 siblings.
                moves = [r[pos] + (d-old)*7**i for i, old in enumerate(mixed_digits(r[pos]))
                         for d in range(7) if d != old]
            else:
                moves = [v for v in range(limit) if v != r[pos]]
            options = [plan._replace(rotation=r[:pos]+(v,)+r[pos+1:]) for v in moves]
            rng.shuffle(options)
            axes.append(options)
        while any(axes):
            for group in axes:
                if group:
                    yield group.pop()

    def random_rotation(self, rng):
        return tuple(rng.randrange(n) for n in self.dims)
