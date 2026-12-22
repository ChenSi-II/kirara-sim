"""Search exact spending plans and retest the selected 120 s rotation on fresh seeds."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from random import Random
from math import isfinite, sqrt
from statistics import mean, stdev
from typing import NamedTuple

from .engine import Evaluator, stable_seed
from .rules import DURATION, Plan, render, validate
from .rotations import ASSUMED_PARTICLES


class Stage(NamedTuple):
    key: str
    label: str
    screen: int
    invest: int
    tune: int
    rounds: int
    keep: int
    select: int
    verify: int
    reverse: bool = False


STAGES = [
    Stage('survey', '120 秒建档', 2, 18, 20, 2, 4, 12, 128),
    Stage('refine', '分段组合', 4, 30, 60, 3, 6, 48, 256, True),
    Stage('deep', '多轮进化', 8, 54, 110, 4, 8, 96, 512),
    Stage('review', '交叉复核', 10, 55, 116, 5, 8, 160, 1024, True),
]
PHASES = {s.key: i for i, s in enumerate(STAGES)}


def interleave(groups):
    pending = list(map(iter, groups))
    while pending:
        left = []
        for it in pending:
            item = next(it, None)
            if item is not None:
                yield item
                left.append(it)
        pending = left


def shuffled(seq, rng):
    rows = list(seq)
    rng.shuffle(rows)
    return rows


def seed_plans(old):
    if old:
        yield Plan.decode(old['plan'])
        for p in old.get('shortlist', []):
            yield Plan.decode(p)


def investments(pool, g, old, neighbors, rng):
    # Preserve same-tier champions and propagate routes in both directions.
    past = list(dict.fromkeys(seed_plans(old)))
    if past:
        yield past[0]
        # A changed constellation or losing Favonius may break the old
        # rotation. Carry short support sequences and recharge alternatives
        # across price boundaries before ordinary beam pruning.
        yield from mechanics(pool, g, past[0], actions_only=True)
    groups = []
    for delta, record in neighbors:
        if not record:
            continue
        winners = list(dict.fromkeys(seed_plans(record)))
        for i, parent in enumerate(winners[:3]):
            options = list(pool.step(parent, g, delta))
            if i == 0:
                yield from options
                if len(options) <= 3:
                    for upgraded in options:
                        yield from mechanics(pool, g, upgraded, parent=parent)
                if delta > 0:
                    groups.append(shuffled(pool.step(parent, g, delta, True), rng))
            else:
                groups.append(shuffled(options, rng))
    if not past:
        yield pool.seed(g)
    else:
        yield from past[1:4]
        groups.insert(0, pool.transfer(past[0], g, rng))
    if not groups:
        base = pool.seed(g)
        groups = [pool.actions(base, rng), pool.weapons(base, g, 0), pool.gear_moves(base, g, 0)]
    for i, p in enumerate(interleave(groups)):
        yield p
        if i % 5 == 0:
            seed = pool.seed(g, rng)
            yield seed._replace(rotation=p.rotation)
    for _ in range(14):
        seed = pool.seed(g, rng)
        yield seed._replace(rotation=pool.random_rotation(rng))


def mechanics(pool, g, plan, parent=None, actions_only=False):
    names = pool.team.names
    def preset(option):
        r = plan.rotation
        wave = r[5] if len(r) == 6 else int(bool(r[13]))
        return plan._replace(rotation=(r[0], option, *r[2:5], wave))

    if 'yelan' in names[1:]:
        i = names.index('yelan')
        if plan.members[i].cons >= 6:
            for option in (4, 3):
                r = list(plan.rotation)
                r[i+1] = option
                yield plan._replace(rotation=tuple(r))
    if names[0] == 'xiao' and plan.members[0].cons >= 6:
        for option in (5, 6, 8):
            yield preset(option)
    if names[0] == 'yanfei':
        # Include AZ with one and two E per Q even in the early, narrow beam.
        # Review separately sweeps every field pattern on the current build.
        for option in (19, 36, 34, 17, 8, 26, 28, 23, 9, 10, 11):
            yield preset(option)
    if names[0] == 'ganyu':
        for option in range(8, pool.dims[1]):
            yield preset(option)
    if actions_only:
        return
    for i, b in enumerate(plan.members):
        if parent is not None and not (parent.members[i].weapon.startswith('favonius')
                                       and not b.weapon.startswith('favonius')):
            continue
        for w in (pool.paid[i] if b.weapon in pool.paid[i] else [b.weapon]):
            tmp = pool.switch_weapon(plan, g, i, w, b.refine)
            for code in pool.roles[i].mains:
                if code[0] != 'e':
                    continue
                mains, rolls = pool.gear(i, g, w, b.artifact, code)
                yield tmp.change(i, mains=mains, rolls=rolls)
                break


def combine(plan, donors, rng):
    for other in donors:
        # Complete action blocks are transferable even if the gear is not.
        yield plan._replace(rotation=other.rotation)
        # The tail of an independent charge string is one valid grammar.
        # Cross only their fixed prefix. Never splice a tail into a preset.
        prefix = min(14,len(plan.rotation),len(other.rotation))
        choices = tuple(rng.choice((x,y)) for x,y in
                        zip(plan.rotation[:prefix], other.rotation[:prefix]))
        if len(plan.rotation)>14 and len(other.rotation)>14:
            choices = (*choices, *other.rotation[14:])
        yield plan._replace(rotation=choices)
        for slot, (m, b) in enumerate(zip(plan.members, other.members)):
            if (m.mains, m.rolls, m.artifact) != (b.mains, b.rolls, b.artifact):
                yield plan.change(slot, mains=b.mains, rolls=b.rolls, artifact=b.artifact)


def adjustments(pool, g, ranked, rng, round_id, width):
    best, stats = ranked[0]
    slots = sorted(range(4), key=lambda s: -stats.damage[s])
    # Sample the other supports too: their personal share can be small while
    # team buffs, energy supply or aura management dominate total damage.
    if round_id:
        tail = slots[1:]
        rng.shuffle(tail)
        slots = tail + slots[:1]
    groups = []
    for rank, (plan, res) in enumerate(ranked[:width]):
        if rank == 0:
            yield from pool.level_moves(plan, g)
            yield from reversed(list(pool.balance(plan, g, res.observations)))
        else:
            groups.append(pool.balance(plan, g, res.observations))
        acts = list(pool.actions(plan, rng))
        groups += [acts, interleave(shuffled(pool.weapons(plan, g, s), rng) for s in slots),
                   interleave(shuffled(pool.gear_moves(plan, g, s), rng) for s in slots)]
        if rank == 0:
            groups += [pool.redirect_excess(plan, g, res.observations),
                       pool.recharge(plan, g, res.samples),
                       acts[6:], pool.transfer(plan, g, rng)]
            for size in ([2, 1] if round_id % 2 == 0 else [4, 2]):
                groups.append(interleave(shuffled(pool.shifts(plan, g, s, size), rng) for s in slots))
            groups.append(combine(plan, [p for p,_ in ranked[1:8]], rng))
            groups.append([plan._replace(rotation=pool.random_rotation(rng)) for _ in range(8)])
    yield from interleave(groups)


def rank(scores):
    return sorted(scores.items(), key=lambda pair: -pair[1].mean)


def route(plan):
    return tuple((b.cons, b.weapon, b.refine, b.level) for b in plan.members)


def distinct(rows, count):
    seen = set()
    for p, r in rows:
        tag = route(p)
        if tag not in seen:
            yield p, r
            seen.add(tag)
            if len(seen) == count:
                return


@lru_cache(maxsize=1)
def search_version():
    """Reject an imported screen if the two hosts use different policies."""
    root = Path(__file__).parent
    digest = hashlib.sha256()
    for module in ('builds', 'composer', 'duet', 'controls', 'engine', 'evolve', 'feedback',
                   'roster', 'rotations', 'rules', 'search', 'support_moves', 'options', 'race', 'refit', 'exchange', '../model'):
        text = (root/f'{module}.py').read_text(encoding='utf8')
        digest.update(module.encode()+b'\0'+text.encode('utf8')+b'\0')
    return digest.hexdigest()


def inputs_key(pool, gold, stage, old, lower, higher, options):
    # Only the candidate plans propagate across budgets. Raw results and
    # validation scores do not influence later discovery or selection.
    inputs = [list(seed_plans(x)) for x in (old, lower, higher)]
    data = [search_version(), pool.team.key, gold, stage, inputs, (options or {}).get('options', [])]
    if old and old.get('peers'):
        data.append(old['peers'])
    if old and old.get('ordered'):
        data.append(old['ordered']['options'])
    payload = json.dumps(data, separators=(',', ':'), allow_nan=False).encode()
    return hashlib.sha256(payload).hexdigest()


def choose(ev, stage, old, lower, higher, options=None):
    """Screen and select. This part may run on a separate compute host."""
    from .composer import guard_release
    pool, gold = ev.pool, ev.gold
    rng = Random(stable_seed(stage.key, pool.team.key, gold))
    from .evolve import opening_trials, mutate, random_child, elite, family
    scores = {}
    tried = set()
    direct = []
    from .race import PILOT, admissions, progressive, refit_party
    quick = progressive(stage)
    refit = None

    def screen(plans, budget):
        used = 0
        for p in plans:
            if used >= budget:
                break
            p = guard_release(pool.team, p)
            if p in tried:
                continue
            tried.add(p)
            before = ev.samples
            pair = (ev.evaluate(p, PILOT, 'pilot') if quick
                    else ev.evaluate(p, stage.screen, 'screen'))
            if ev.samples > before:
                used += 1
                if pair and (not pool.team.goal or pair.samples[0]['eligible']):
                    scores[p] = pair

    neighbors = [(1,lower),(-1,higher)]
    if stage.reverse:
        neighbors.reverse()
    if old:
        screen(seed_plans(old),12 if stage.key=='survey' else 6)
    if stage.key in ('deep', 'review'):
        from .feedback import recover_weapon
        # Never spend the investment beam on one incumbent before the
        # cheaper neighbor's direct upgrades have had a chance to compete.
        # Include *all* affordable paid replacements and the reverse path.
        for delta, neighbor in neighbors:
            if not neighbor:
                continue
            parents = Plan.decode(neighbor['plan'])
            choices = list(pool.step(parents, gold, delta, wide=True))
            if delta == 1:
                direct.extend(guard_release(pool.team, p) for p in choices)
            screen(choices, len(choices))
            if delta == 1:
                screen(interleave(recover_weapon(pool, gold, q, parents) for q in choices), 18)
    shared = (old or {}).get('peers', [])
    if shared:
        screen((Plan.decode(raw) for _,_,raw in shared),len(shared))
    if options:
        screen((Plan.decode(raw) for raw in options['options']),len(options['options']))
    ordered = [Plan.decode(raw) for raw in (old or {}).get('ordered', {}).get('options', [])]
    if ordered:
        if stage.key != 'review':
            raise ValueError('ordered proposals require the final review')
        screen(ordered, len(ordered))
    screen(investments(pool, gold, old, neighbors, rng), stage.invest)
    if scores:
        best = rank(scores)[0][0]
        focus = pool.team.names[0] in ('hutao','yanfei','xiao')
        count = 34 if focus else 10
        if stage.key != 'survey':
            count = 78 if focus else 38
        screen(opening_trials(pool,gold,best,rng),count)
        if stage.key in ('deep', 'review'):
            from .controls import alternatives
            from .support_moves import variations
            screen((plan for _, plan in alternatives(pool.team, best)), 10)
            screen(variations(pool, best), 24)
    if not scores:
        raise RuntimeError(f'{pool.team.key} {gold} has no valid rotation: {ev.failures[:1]}')
    for i in range(stage.rounds):
        width = 1 if stage.key == 'survey' else 2 if i < stage.rounds-1 else 1
        leaders = rank(scores)
        if width > 1:
            leaders = list(distinct(leaders, 2)) + leaders[1:]
        screen(adjustments(pool, gold, leaders, rng, i, width),
               stage.tune // stage.rounds + int(i < stage.tune % stage.rounds))

    if stage.key != 'survey':
        # Grow several branches independently. A mutation can touch both
        # phrases, the cancellation, the ending and the support setup.
        for _ in range(3):
            parents = elite(scores,pool.team.names[0],7)
            streams = [mutate(pool,p,rng) for p in parents]
            streams.append((random_child(pool,rng.choice(parents),rng) for _ in range(60)))
            screen(interleave(streams),24 if stage.key == 'refine' else 40)
    if stage.key in ('deep', 'review'):
        from .feedback import crit_sweep, reaction_moves, recharge_ladder
        best, obs = rank(scores)[0]
        screen(reaction_moves(pool, best, obs), 26 if stage.key == 'deep' else 42)
        best, obs = rank(scores)[0]
        screen(interleave((recharge_ladder(pool, gold, best, obs),
                           crit_sweep(pool, gold, best, obs))),
               20 if stage.key == 'deep' else 32)
    if stage.key == 'review':
        # Guaranteed same-price sweep at the tuned point. Before this pass the
        # exploratory phase may only have sampled a few of the action axes.
        best = rank(scores)[0][0]
        screen(pool.actions(best, rng), max(80, sum(pool.dims)))
        if len(best.rotation) > 6:
            screen(pool.presets(best), pool.dims[1])
        best = rank(scores)[0][0]
        screen(interleave(pool.weapons(best, gold, s) for s in range(4)), 16)
        best, obs = rank(scores)[0]
        screen(pool.balance(best, gold, obs.observations), 5)
        screen(pool.redirect_excess(best, gold, obs.observations), 6)
        screen(pool.recharge(best, gold, obs.samples), 6)
        if quick:
            refit = refit_party(pool, gold, scores, screen)
    from .options import diverse
    # Cover other ways to spend the same gold with the leading rotation,
    # even when every near-duplicate leader has the same weapons.
    ranked=rank(scores)
    lead=ranked[0][0]
    if stage.key!='survey':
        screen(pool.transfer(lead,gold,rng),14 if stage.key=='refine' else 42)
        screen(interleave(pool.weapons(lead,gold,i) for i in range(4)),12)
        ranked=rank(scores)
        others=list(diverse(pool,[p for p,_ in ranked],6,[lead]))
        screen((p._replace(rotation=lead.rotation) for p in others),6)
        ranked=rank(scores)
    # The pilot can only nominate a plan. Every candidate reaching
    # selection must first rerun a fresh complete screen on common seeds.
    stats = dict(scripts=len({p.rotation for p in scores}),
                 composed=sum(len(p.rotation) > 6 for p in scores),
                 policies=len({family(p, pool.team.names[0]) for p in scores}))
    if shared:
        stats.update(peerPlans=len(shared), sources=list(dict.fromkeys(x[1] for x in shared)))
    if quick:
        anchor = guard_release(pool.team, Plan.decode(old['plan'])) if old else None
        recommended = [Plan.decode(row) for row in (options or {}).get('options', [])]
        recommended.extend(Plan.decode(row) for _,_,row in shared)
        recommended.extend(ordered)
        promoted = admissions(pool, scores, stage, anchor, direct, recommended)
        if ordered:
            # Reserve places independently of a lucky two-trial pilot. The
            # search has access only to proposals, never to training scores.
            promoted = list(dict.fromkeys([*promoted, *(p for p in ordered[:8] if p in scores)]))
            stats.update(orderedOffers=len(ordered),orderedScreened=sum(p in promoted for p in ordered))
        eligible = {}
        for plan in promoted:
            pair = ev.evaluate(plan, stage.screen, 'screen')
            if pair and (not pool.team.goal or pair.samples[0]['eligible']):
                eligible[plan] = pair
        if not eligible:
            raise RuntimeError('No eligible challenger after full screen')
        stats.update(pilot=PILOT, pilotPlans=len(scores), fullScreen=stage.screen,
                     promoted=len(promoted), selection=stage.select)
        if refit:
            stats.update(rollProbes=refit[0], rollJoins=refit[1])
        scores = eligible
        ranked = rank(scores)
    finalists = dict.fromkeys(p for p,_ in ranked[:stage.keep - 1])
    if old:
        previous = guard_release(pool.team, Plan.decode(old['plan']))
        if previous in scores:
            finalists[previous] = None
    if len(finalists) < stage.keep:
        for p,_ in distinct(ranked, stage.keep):
            if len(finalists) == stage.keep:
                break
            finalists[p] = None
    if ordered:
        reached = [p for p in ordered if p in scores]
        if not reached:
            raise RuntimeError('No ordered proposal reached the full screen')
        finalists[reached[0]] = None
        finalists[max(reached, key=lambda p: scores[p].mean)] = None
    covered = [p for p in direct if p in scores]
    if covered:
        # A direct upgrade can lose a short noisy screen yet be materially
        # stronger on fresh seeds. Give its best representative a rematch.
        finalists[max(covered, key=lambda p: scores[p].mean)] = None
    # Include a reaction-stable option if its trial score is competitive.
    if pool.team.goal and stage.key != 'survey':
        stable = [(p, r) for p, r in ranked if r.reaction is not None and r.mean >= .95*ranked[0][1].mean]
        if stable:
            extra, _ = max(stable, key=lambda x: x[1].reaction)
            finalists[extra] = None
    width=3 if stage.key=='review' else 2
    for other in diverse(pool,[p for p,_ in ranked],width,[ranked[0][0]]):
        finalists[other]=None
    selected = {}
    for p in finalists:
        pair = ev.evaluate(p, stage.select, 'select')
        if pair and (not pool.team.goal or pair.samples[0]['eligible']):
            selected[p] = pair
    if not selected:
        for p, _ in ranked:
            if p in finalists:
                continue
            pair = ev.evaluate(p, stage.select, 'select')
            if pair and (not pool.team.goal or pair.samples[0]['eligible']):
                selected[p] = pair
                break
    if not selected:
        raise RuntimeError('No valid finalists')
    if ordered:
        stats['orderedFinalists'] = sum(p in selected for p in ordered)
    result = rank(selected)
    winner, winner_pair = result[0]
    # Among effectively tied scores, prioritize the more reliable key reaction.
    if pool.team.goal:
        close = [(p, r) for p, r in result if r.reaction is not None
                 and winner_pair.mean-r.mean <= min(winner_pair.mean*.005,
                                                    (winner_pair.se**2+r.se**2)**.5)]
        if close:
            winner = max(close, key=lambda x: (x[1].reaction, x[1].mean))[0]
    shortlist = [p for p,_ in distinct(result + ranked, 5)]
    return dict(plan=winner, shortlist=shortlist,
                inputs=inputs_key(pool, gold, stage, old, lower, higher, options),
                finalists=[(p, round(r.mean, 2), r.reaction) for p, r in result],
                search=stats)


def import_choice(ev, stage, old, lower, higher, options, draft):
    """Validate a prescreened input. Never import held-out scores or samples."""
    pool, gold = ev.pool, ev.gold
    if draft['inputs'] != inputs_key(pool, gold, stage, old, lower, higher, options):
        raise ValueError('discovery inputs or adjacent winners changed')
    if draft['errors']:
        raise ValueError('cannot reuse an incomplete selection')
    sizes = {'screen': stage.screen, 'select': stage.select}
    from .race import PILOT, progressive
    quick = progressive(stage)
    if quick:
        sizes['pilot'] = PILOT
    tested = {}
    piloted = set()
    screened = set()
    for row in draft['trials']:
        phase, n = row[:2]
        if phase not in sizes or n != sizes[phase]:
            raise ValueError('unexpected phase in remote selection')
        plan = Plan.decode(row[-1])
        validate(plan, pool.team, pool.catalog, gold)
        if (len(row[2]) != 1 or not isfinite(row[2][0]) or row[2][0] <= 0
                or not isfinite(row[3]) or row[3] < 0
                or (row[4] is not None and not 0 <= row[4] <= 1)):
            raise ValueError('invalid trial statistics')
        body = render(plan, pool.team, DURATION, n).split('\n', 1)[1]
        ev.measured.add(body)
        if phase == 'pilot':
            if tested or screened or body in piloted:
                raise ValueError('duplicate or late pilot')
            piloted.add(body)
        elif phase == 'select':
            if body not in screened or plan in tested:
                raise ValueError('unexpected finalist')
            tested[plan] = row
        elif tested or body in screened or quick and body not in piloted:
            raise ValueError('duplicate, late or untested screen')
        else:
            screened.add(body)
        ev.samples += n
        ev.all_trials.append(row)
    if quick and (len(screened) != draft['search']['promoted'] or not piloted
                  or draft['search']['pilot'] != PILOT):
        raise ValueError('wrong progressive screen counts')
    choice = dict(plan=Plan.decode(draft['plan']),
                  shortlist=[Plan.decode(p) for p in draft['shortlist']],
                  finalists=[(Plan.decode(p), score, rate) for p, score, rate in draft['finalists']],
                  search=draft['search'])
    if (choice['plan'] not in tested or any(p not in tested for p, _, _ in choice['finalists'])
            or ev.samples != draft['samples'] or len(ev.measured) != draft['measured']):
        raise ValueError('invalid remote selection')
    scores = choice['finalists']
    if (len({p for p, _, _ in scores}) != len(scores)
            or choice['plan'] not in {p for p, _, _ in scores}
            or any(abs(tested[p][2][0]-value) > .00551 or rate != tested[p][4]
                   for p, value, rate in scores)
            or any(render(p, pool.team, DURATION, 1).split('\n', 1)[1] not in screened
                   for p in choice['shortlist'])):
        raise ValueError('selection does not match recorded trial results')
    return choice


def solve(pool, gold, bench, stage, old, lower, higher, notify, options=None, draft=None):
    ev = Evaluator(pool, gold, bench, stage.key, notify)
    if draft is None:
        choice = choose(ev, stage, old, lower, higher, options)
    else:
        choice = import_choice(ev, stage, old, lower, higher, options, draft)
    winner = choice['plan']
    final = ev.evaluate(winner, stage.verify, 'verify', detail=True)
    # Only invalid scripts can be disqualified here, never a low held-out score.
    def valid(pair):
        return pair is not None and (not pool.team.goal or pair.samples[0]['eligible'] > 0)

    if not valid(final):
        for alternative, _, _ in choice['finalists']:
            if alternative != winner:
                final = ev.evaluate(alternative, stage.verify, 'verify', detail=True)
                if valid(final):
                    winner = alternative
                    break
    if not valid(final):
        raise RuntimeError('Failed locked validation')
    summary = [dict(mean=v, rate=freq, winner=p == winner) for p, v, freq in choice['finalists']]
    # Isolate particle uncertainty with the same plan and the first 192
    # validation seeds in each scene. Never use this control for selection.
    extra = None
    if stage.key == 'review' and ASSUMED_PARTICLES.intersection(pool.team.names):
        extra = ev.evaluate(winner, min(192, stage.verify), 'control', particles=5, detail=True)
    # Preserve a paired comparison with the immediately preceding incumbent.
    # This check is descriptive only. The winner is already locked.
    previous = old and old.get('detail')
    incumbent = Plan.decode(old['plan']) if previous else None
    same = previous and previous['script'].split('\n',1)[1] == render(winner,pool.team,DURATION,1).split('\n',1)[1]
    compare = ev.evaluate(incumbent,min(192,stage.verify),'compare',detail=True) if previous and not same else None
    mixes = None
    if compare and stage.key in ('deep', 'review'):
        from .controls import crossover
        mixes = crossover(ev, incumbent, winner, compare.samples[0]['values'], final.samples[0]['values'])
    controls = None
    if stage.key == 'review':
        from .controls import experiment
        controls = experiment(ev, winner, final.samples[0]['values'])
    from .options import matched, spending
    options_detail, option_values = matched(ev, stage, winner, final, choice['finalists'])
    record = ev.output(winner, final, PHASES[stage.key], choice['shortlist'], summary)
    record['detail']['alternatives'] = options_detail
    record['detail']['cost'] = spending(pool,winner)
    record['alternatives'] = option_values
    if controls:
        record['detail']['actions'], record['inputValues'] = controls
    if mixes:
        record['detail']['switches'], record['mixValues'] = mixes
    d = record['detail']
    if previous:
        d['prior'] = dict(mean=previous['mean'],half=previous['half'],at=previous['at'],
                          phase=previous['phase'],same=same)
    if compare:
        n = compare.samples[0]['n']
        raw = compare.samples[0]['values']
        record['compareValues'] = raw
        diff = [v-r for v,r in zip(record['values'][0],raw)]
        d['prior'].update(n=n,delta=round(mean(diff),3),halfDelta=round(1.96*stdev(diff)/sqrt(n),3))
    from .support_moves import explanations
    d['search'] = dict(choice['search'], version=search_version())
    d['support'] = explanations(pool.team, winner)
    if old and old.get('ordered'):
        d['ordered'] = old['ordered']['stats']
    if draft:
        d['prescreen'] = dict(engine=draft['engine'], samples=draft['samples'],
                              trials=len(draft['trials']), seconds=draft['seconds'],
                              inputs=draft['inputs'])
    if options:
        d['discovery'] = options['meta']
    if extra is not None:
        n = extra.samples[0]['n']
        base = [s['values'][:n] for s in final.samples]
        alt = [s['values'] for s in extra.samples]
        deltas = [[b-a for a, b in zip(x, y)] for x, y in zip(base, alt)]
        record['controlValues'] = alt
        record['detail']['particles'] = dict(
            n=n, source=4, alternate=5, base=[round(mean(s), 3) for s in base],
            changed=extra.summary(), delta=round(mean(map(mean, deltas)), 3),
            half=round(1.96*stdev(deltas[0])/sqrt(n), 3) if n > 1 else None)
    return record
