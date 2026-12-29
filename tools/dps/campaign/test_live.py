"""Regression and integration tests for the preview budget search."""
import argparse
import copy
import gzip
import json
import os
import random
import tempfile
import unittest
from pathlib import Path

from tools.dps.campaign.live.audit import audit_build, audit_record
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import build_catalog
from tools.dps.campaign.live.composer import Sequence, attach, guard_release, mixed_digits
from tools.dps.campaign.live.controls import alternatives
from tools.dps.campaign.live.engine import Bench, InvalidRotation
from tools.dps.campaign.live.evolve import c1_routes, opening_trials, random_child
from tools.dps.campaign.live.feedback import reaction_moves
from tools.dps.campaign.live.prescreen import draft_point
from tools.dps.campaign.live.support_moves import EXTRA, explanations, variations
from tools.dps.campaign.live.roster import BY_KEY, TEAMS
from tools.dps.campaign.live.rules import (Plan, cost, freeze, gold_range, levels, proof, render,
                                            roll_check, validate, weapon_cost)
from tools.dps.campaign.live.run import Campaign, public_point, recent_point, script_id, snapshot
from tools.dps.campaign.live.search import PHASES, STAGES, solve

MAINS = ('atk%', 'pyro%', 'cd')
BINARY = os.getenv('KIRARA_BENCH')


class BudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = build_catalog()

    def test_level_inclusive_boundaries(self):
        self.assertEqual([levels(g) for g in (0, 7, 8, 11, 12, 15, 16, 48)], [0, 0, 1, 1, 1, 1, 4, 4])
        pool = Pool(BY_KEY['frost'], self.catalog)
        for g in (7, 8, 15, 16):
            p = pool.seed(g)
            validate(p, pool.team, self.catalog, g)
            self.assertEqual(sum(m.level == 100 for m in p.members), levels(g))
            if g < 16:
                with self.assertRaises(ValueError):
                    validate(p.change(3, level=100), pool.team, self.catalog, g)
            for alt in pool.level_moves(p, g):
                validate(alt, pool.team, self.catalog, g)

    def test_single_two_stats_never_gain_bonus(self):
        for g in (0, 11, 12, 16, 48):
            for allowed in ({'atk%': 8}, {'cr': 14}, {'er': 10, 'em': 10}):
                roll_check(MAINS, allowed, g)
            for invalid in ({}, {'atk%': 9}, {'cr': 15}, {'em': 9, 'er': 11}, {'cr': 0},
                            {'cd': 1.2}, {'foo': 2}, {'er': True}):
                with self.assertRaises(ValueError, msg=invalid):
                    roll_check(MAINS, invalid, g)

    def test_three_four_five_subsets(self):
        for g, bonus in ((11, 0), (12, 4), (48, 4)):
            for n, tail in [(3, {}), (4, {'em': 2}), (5, {'em': 2, 'er': 2})]:
                good = {'cr': 12, 'cd': 12+bonus, 'atk%': 8, **tail}
                self.assertEqual(len(good), n)
                roll_check(MAINS, good, g)
                for failure in [dict(good, cr=13), dict(good, cd=13+bonus)]:
                    with self.assertRaises(ValueError):
                        roll_check(MAINS, failure, g)
            for invalid in [
                {'cr': 13, 'cd': 12+bonus, 'em': 1},  # double crit only
                {'cr': 16+bonus, 'cd': 8, 'em': 9, 'er': 1},  # three of four
                {'cr': 12, 'cd': 12+bonus, 'er': 8, 'em': 3, 'atk%': 1},  # four of five
                {'cr': 11, 'cd': 11+bonus, 'er': 8, 'em': 4, 'atk%': 3},
                {'cr': 2, 'cd': 3, 'atk%': 2, 'er': 4, 'hp%': 5, 'em': 6},
            ]:
                with self.assertRaises(ValueError, msg=invalid):
                    roll_check(MAINS, invalid, g)

    def test_physical_limits_and_duplicates(self):
        with self.assertRaises(ValueError):
            proof(MAINS, (('cr', 2), ('cr', 3)), False)
        with self.assertRaises(ValueError):
            proof(('em', 'em', 'em'), freeze({'cr': 8, 'cd': 8, 'em': 15}), True)
        with self.assertRaises(ValueError):
            proof(('cr', 'atk%', 'cd'), freeze({'er': 10}), False)
        rolls = {'cr': 12, 'cd': 16, 'atk%': 6, 'em': 4, 'er': 2}
        allocation = proof(MAINS, freeze(rolls), True)
        self.assertEqual(sum(sum(piece['substats'].values()) for piece in allocation), 45)
        for stat, count in rolls.items():
            self.assertEqual(sum(piece['substats'].get(stat, 0) for piece in allocation), count)

    def test_free_and_limited_routes(self):
        t = BY_KEY['quicken']
        p = Pool(t, self.catalog).seed(2)
        self.assertEqual(p.members[0].cons, 6)  # standard Keqing
        self.assertEqual(p.members[3].cons, 6)  # four-star Fischl
        self.assertEqual(cost(p, t.names, self.catalog), 2)
        self.assertEqual(weapon_cost('amosbow', self.catalog), 0)
        self.assertEqual(weapon_cost('thefirstgreatmagic', self.catalog), 1)
        self.assertEqual(gold_range(t.names, self.catalog), (2, 34))
        with self.assertRaises(ValueError):
            validate(p.change(0, cons=5), t, self.catalog, 2)
        with self.assertRaises(ValueError):
            validate(p.change(0, weapon='amosbow'), t, self.catalog, 2)
        with self.assertRaises(ValueError):
            validate(p, t, self.catalog, 3)

    def test_c1_discounts_on_every_team_and_price_endpoint(self):
        from tools.dps.campaign.live.rules import allocation, character_cost, FIRST_FREE
        self.assertEqual(FIRST_FREE, {'hutao','ganyu','kamisatoayaka','xiao','shenhe','xianyun'})
        for name in FIRST_FREE:
            self.assertEqual([character_cost(name,j,self.catalog) for j in range(7)], [1,1,2,3,4,5,6])
        self.assertEqual(character_cost('pingmo',1,self.catalog),2)
        self.assertEqual(character_cost('keqing',6,self.catalog),0)
        self.assertEqual(sum(Pool(t,self.catalog).high-Pool(t,self.catalog).low+1 for t in TEAMS),2037)
        for key, bounds in [('snowblade',(4,46)),('butterfly',(4,47)),('updraft',(2,32)),
                            ('verdict',(2,34)),('appeal',(0,20))]:
            team = BY_KEY[key]
            pool = Pool(team,self.catalog)
            self.assertEqual((pool.low,pool.high),bounds)
            for g in range(pool.low,pool.high+1):
                plan = pool.seed(g)
                self.assertEqual(sum(allocation(plan,team.names,self.catalog)),g)
                for i,m in enumerate(plan.members):
                    if team.names[i] in FIRST_FREE:
                        self.assertGreaterEqual(m.cons,1)
                        if m.cons==1:
                            demoted=plan.change(i,cons=0)
                            validate(demoted,team,self.catalog,g)
                            for delta in (-1,1):
                                for p in pool.step(demoted,g+delta,delta):
                                    validate(p,team,self.catalog,g+delta)

    def test_every_price_and_neighbor(self):
        rng = random.Random(44)
        for t in TEAMS:
            pool = Pool(t, self.catalog)
            for g in range(pool.low, pool.high + 1):
                p = pool.seed(g, rng)
                self.assertEqual(p, Plan.decode(json.loads(json.dumps(p))))
                validate(p, t, self.catalog, g)
                for delta in (-1, 1):
                    steps = list(pool.step(p, g+delta, delta, wide=True))
                    self.assertEqual(bool(steps), pool.low <= g+delta <= pool.high)
                    for candidate in steps:
                        validate(candidate, t, self.catalog, g+delta)
                if g in (7, 8, 11, 12, 15, 16):
                    for candidate in pool.transfer(p, g, rng):
                        validate(candidate, t, self.catalog, g)
            self.assertEqual(len(t.names), len(set(t.names)))

    def test_investment_carries_energy_and_obeys_real_roll_bounds(self):
        team = BY_KEY['verdict']
        pool = Pool(team, self.catalog)
        plan = pool.seed(13)
        rolls = freeze({'atk%': 6, 'em': 4, 'er': 6, 'cr': 10, 'cd': 14})
        plan = plan.change(0, rolls=rolls)
        validate(plan, team, self.catalog, 13)
        self.assertEqual(pool.tier(plan, 14).members[0].rolls, rolls)
        # Reducing a tier should leave a legal three/four/five-stat proof
        # even if the crit total is already under the lower ceiling.
        cheap = pool.tier(plan, 11)
        self.assertEqual(cheap.members[0].mains, plan.members[0].mains)
        self.assertEqual(sum(dict(cheap.members[0].rolls).values()), 36)
        proof(cheap.members[0].mains, cheap.members[0].rolls, False)
        boosted = pool.tier(cheap, 12)
        self.assertEqual(sum(dict(boosted.members[0].rolls).values()), 40)

    def test_bad_rotation_rejected_before_calling_the_engine(self):
        t = BY_KEY['ink']
        p = Pool(t, self.catalog)
        base = p.seed(12)
        for index, v in enumerate(p.dims):
            r = list(base.rotation)
            r[index] = v
            with self.assertRaises(ValueError):
                validate(base._replace(rotation=tuple(r)), t, self.catalog, 12)
        for extra in ((0,), (0,)*7, (0,)*6+(10, 0)):
            with self.assertRaises(ValueError):
                validate(base._replace(rotation=base.rotation+extra), t, self.catalog, 12)

    def test_shared_configuration_and_particles(self):
        t = BY_KEY['frost']
        plan = Pool(t, self.catalog).seed(12)
        short = render(plan, t, 120, 128)
        self.assertIn('energy every interval=360,361 amount=1;', short)
        self.assertNotIn('particle_threshold', short)
        with self.assertRaises(ValueError):
            render(plan,t,180,128)
        self.assertEqual(short.count('particles=4,particle_delay=100'), 2)
        self.assertEqual(short.replace('particles=4', 'particles=5'), render(plan, t, 120, 128, 5))
        self.assertNotIn('ignore_burst_energy', short)

    def test_beacon_presets_use_measured_particle_counts(self):
        team = BY_KEY['beacon']
        plan = Pool(team, self.catalog).seed(4)
        for index in (6, 7):
            script = render(plan._replace(rotation=(0, index, 0, 0, 0, 0)), team, 120, 1)
            self.assertIn('mitya skill[hold=1];', script)
            self.assertIn('valeriy skill, charge;', script)
            self.assertLess(script.index('mitya charge;'), script.index('mitya burst;'))
            self.assertNotIn('valeriy skill[particles=', script)
            self.assertNotIn('mitya skill[hold=1,particles=', script)

    def test_actions_use_live_axes_and_comparisons_preserve_team(self):
        rng = random.Random(7350)
        for team in TEAMS:
            pool = Pool(team, self.catalog)
            p = random_child(pool, pool.seed(8), rng)
            self.assertEqual(len(p.rotation), 14)
            for v in pool.actions(p, rng):
                changed = [i for i, (x, y) in enumerate(zip(p.rotation, v.rotation)) if x != y]
                self.assertEqual(len(changed), 1)
                self.assertNotIn(changed[0], (1, 5))
                if team.names[0] == 'hutao' and changed[0] == 6:
                    a, b = (mixed_digits(x.rotation[6]) for x in (p, v))
                    self.assertEqual(sum(x != y for x, y in zip(a, b)), 1)
            back = list(pool.presets(p))
            self.assertEqual(len(back), pool.dims[1])
            self.assertTrue(all(len(x.rotation) == 6 for x in back))
            cases = list(alternatives(team, p))
            self.assertGreaterEqual(len(cases), 3)
            self.assertEqual(len(dict(cases)), len(cases))
            for _, alt in cases:
                self.assertEqual(alt.members, p.members)
                self.assertEqual(alt.rotation[:6], p.rotation[:6])
                self.assertEqual(alt.rotation[12:], p.rotation[12:])
                validate(alt, team, self.catalog, 8)

    def test_extended_supports_preserve_driver_and_prices(self):
        seen = set()
        for team in TEAMS:
            pool = Pool(team, self.catalog)
            for g in (pool.low, pool.high):
                base = attach(pool.seed(g), Sequence(0, 0, 0, 0, 0, 0))
                for plan in variations(pool, base):
                    validate(plan, team, self.catalog, g)
                    self.assertEqual(plan.members, base.members)
                    self.assertEqual(plan.rotation[6:], base.rotation[6:])
                    self.assertTrue(all(0 <= x < dim for x, dim in zip(plan.rotation, pool.dims)))
                    desc = explanations(team, plan)
                    self.assertEqual([v['slot'] for v in desc], [1, 2, 3])
                    self.assertTrue(all(v['label'] for v in desc))
                    seen.update(team.names[v['slot']] for v in desc if v['extended'])
                    text = render(plan, team, 120, 1)
                    self.assertEqual(text.count('energy every interval=360,361 amount=1;'), 1)
                    self.assertNotIn('ignore_burst_energy', text)
        self.assertEqual(seen, set(EXTRA))

    def test_hutao_search_seeds_three_shadow_opener(self):
        pool = Pool(BY_KEY['butterfly'], self.catalog)
        trial = next(opening_trials(pool, 7, pool.seed(7), random.Random(17)))
        self.assertEqual(mixed_digits(trial.rotation[6]), (6, 6, 6))
        self.assertIn('hutao attack:3, charge;', render(trial, pool.team, 120, 128))

    def test_free_first_investment_route(self):
        t = BY_KEY['butterfly']
        pool = Pool(t, self.catalog)
        p = pool.seed(4).change(0, cons=0).change(1, cons=1).change(2, cons=1).change(3, cons=1)
        variants = list(c1_routes(pool, 7, p))
        self.assertEqual(variants, [p.change(0,cons=1)])
        for v in variants:
            validate(v, t, self.catalog, 7)
            self.assertEqual(v.members[0].cons, 1)

@unittest.skipUnless(BINARY, 'set KIRARA_BENCH to run engine integration tests')
class LiveIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = build_catalog()

    def test_adaptive_reaction_branches_are_real_conditionals(self):
        from tools.dps.campaign.live.engine import Score
        b = Bench(BINARY)
        self.addCleanup(b.close)
        for key in ('ink', 'butterfly', 'lotus', 'frost', 'kindling'):
            t = BY_KEY[key]
            pool = Pool(t, self.catalog)
            start = pool.seed(pool.high)
            score = Score(b.run(render(start, t, 120, 1), 1, 553, t.goal), 553)
            choices = list(reaction_moves(pool, start, score))
            self.assertGreater(len(choices), 8)
            for trial in choices:
                self.assertEqual(trial.members, start.members)
                validate(trial, t, self.catalog, pool.high)
                raw = b.run(render(trial, t, 120, 1), 1, 551, t.goal, True)
                self.assertEqual(raw['trace']['particleCount'], 19)
                self.assertGreater(raw['mean'], 0)

    def test_support_sequences_run_in_the_real_simulator(self):
        bench = Bench(BINARY)
        self.addCleanup(bench.close)
        seen = set()
        for team in TEAMS:
            p = Pool(team, self.catalog)
            for g in (p.low, p.high):
                for plan in variations(p, p.seed(g)):
                    tags = {(team.names[i], plan.members[i].cons, plan.rotation[i+1])
                            for i in (1, 2, 3)}
                    if tags <= seen:
                        continue
                    result = bench.run(render(plan, team, 120, 1), 1, 9231, team.goal, True)
                    self.assertEqual(result['trace']['particleCount'], 19)
                    self.assertGreater(result['mean'], 0)
                    seen.update(tags)

    def test_rejected_request_does_not_kill_worker(self):
        b = Bench(BINARY)
        self.addCleanup(b.close)
        with self.assertRaises(InvalidRotation):
            b.run('invalid;', 1, 222, 'melt')
        for team in TEAMS:
            pool = Pool(team, self.catalog)
            p = pool.seed(pool.low)
            cfg = render(p, team, 120, 1)
            row = b.run(cfg, 1, 222, team.goal, True)
            self.assertGreater(row['mean'], 0)
            self.assertEqual(row['values'], [row['mean']])
            self.assertEqual(row['trace']['drops'], list(range(361, 7200, 360)))
            self.assertEqual(row['trace']['particleCount'], 19)
            if team.goal:
                self.assertGreater(row['eligible'], 0, team.key)

    def test_complete_c6_release_before_the_implicit_swap(self):
        # On this seed a delayed C6 attack can take the first tap of the
        # last three. The following teammate click would be release 3.
        team = BY_KEY['crown']
        pool = Pool(team, self.catalog)
        old = pool.seed(pool.high)._replace(rotation=(3, 0, 1, 2, 2, 0, 1, 3, 0, 1, 2, 1, 7, 0))
        guarded = guard_release(team, old)
        self.assertEqual(guard_release(team, guarded), guarded)
        self.assertEqual(old.members, guarded.members)
        self.assertEqual(old.rotation[8], 0)
        self.assertNotIn('release-stage', render(old, team, 120, 1))
        self.assertEqual(guard_release(team, old.change(0, cons=5)), old.change(0, cons=5))
        validate(guarded, team, self.catalog, pool.high)
        script = render(guarded, team, 120, 1)
        self.assertIn('anastasya attack:7;', script)
        self.assertIn('.anastasya.paused && .anastasya.release-stage == 2', script)
        b = Bench(BINARY)
        self.addCleanup(b.close)
        scene = b.run(script, 1, 115691065648685, team.goal, True)
        self.assertGreater(scene['members'][0]['sources']['Annihilation 3 Stellar'], 0)
        self.assertEqual(scene['trace']['particleCount'], 19)

    def test_hutao_openers_count_actual_shadows(self):
        team = BY_KEY['butterfly']
        base = Pool(team, self.catalog).seed(4)
        self.assertEqual(base.members[0].cons, 1)
        b = Bench(BINARY)
        self.addCleanup(b.close)
        for start, parts, counts in [(0, (0, 0, 0), (3, 3, 3)), (57, (1, 1, 1), (3, 3, 3)),
                                     (225, (1, 4, 4), (3, 2, 2)), (342, (6, 6, 6), (3, 3, 3))]:
            self.assertEqual(mixed_digits(start), parts)
            p = attach(base, Sequence(start, 2, 0, 0, 5, 0))
            r = b.run(render(p, team, 120, 3), 3, 1111, team.goal, True)
            hu = r['trace']['hutao']
            self.assertTrue(hu['enabled'])
            self.assertGreater(hu['hits'][3], 0, 'expected a separate tail after charge 3')
            for row, expected in zip(hu['shadows'], counts):
                self.assertGreater(row[expected], 0)
                self.assertEqual(row[expected], sum(row))
            self.assertEqual(sum(hu['vaped']), r['success'])
            self.assertEqual(sum(hu['hits']), r['hits'])

    def test_yanfei_az_and_second_skill_really_land(self):
        b = Bench(BINARY)
        self.addCleanup(b.close)
        for key in ('ink', 'verdict'):
            team = BY_KEY[key]
            p = attach(Pool(team, self.catalog).seed(5), Sequence(1, 0, 2, 0, 2, 2))
            r = b.run(render(p, team, 120, 3), 3, 1111, team.goal, True)
            yf = r['trace']['yanfei']
            self.assertGreater(sum(yf['groups']['AZ']['burst']), 0)
            self.assertGreater(yf['followUp'], 0)
            self.assertLessEqual(yf['followVape'], yf['followUp'])
            self.assertLessEqual(yf['followUp'], yf['doubleHit'])
            self.assertLessEqual(yf['doubleHit'], yf['doubleCast'])
            self.assertLessEqual(yf['doubleCast'], yf['bursts'])
            self.assertEqual(sum(x['hits'] for x in yf['groups'].values()), r['hits'])
            self.assertEqual(sum(x['vaped'] for x in yf['groups'].values()), r['success'])

    def test_resumable_snapshots_and_fresh_remeasurement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = argparse.Namespace(binary=Path(BINARY), out=root/'results', public=root/'assets',
                                      workers=2, through='survey', limit=2, hours=.1,
                                      teams='frost,verdict', announce=root/'next.js', seed_from=None)
            job = Campaign(args)
            job.run()
            self.assertEqual(job.status, 'paused')
            self.assertEqual(len(job.latest), 2)
            self.assertEqual((args.public/'kirara-120-c1-live.js').read_bytes(), args.announce.read_bytes())
            job = Campaign(args)
            job.run()
            self.assertEqual(len(job.latest), 4)
            self.assertEqual(job.completed, 2)
            index = json.loads((args.public/'kirara-120-c1-index.js').read_bytes())[0]
            for (key, g), rec in job.latest.items():
                d = rec['detail']
                row = json.loads((args.public/public_point(key, g)).read_bytes())[0]
                self.assertEqual({k:v for k,v in row.items() if k!='alternatives'}, json.loads(json.dumps(d)))
                self.assertGreaterEqual(len(row['alternatives']),1)
                self.assertIn(snapshot(d), next(t for t in index['teams'] if t['id']==key)['points'])
                recent = recent_point(d)
                self.assertEqual(recent[9], key)
                self.assertEqual(recent[:9]+recent[10:], snapshot(d))
                changed = dict(d, script=d['script'].replace('iteration=128', 'iteration=1024'))
                self.assertEqual(script_id(changed), script_id(d))
                archive = args.out/key/f'{g:02d}-0.json.gz'
                saved = json.loads(gzip.decompress(archive.read_bytes()))
                self.assertEqual(row, saved['detail'])
                audit_record(saved, BY_KEY[key], g, 0, self.catalog, True)
                bad=copy.deepcopy(saved)
                bad['alternatives'][0]['values'][0]+=1000
                with self.assertRaises(ValueError):
                    audit_record(bad, BY_KEY[key], g, 0, self.catalog, True)
                wrong = copy.deepcopy(d['members'])
                wrong[0]['pieces'][0]['substats']['hp'] = 2
                with self.assertRaises(ValueError):
                    audit_build(wrong, BY_KEY[key].names, self.catalog, g)
                saved['values'][0][0] += 400
                with self.assertRaises(ValueError):
                    audit_record(saved, BY_KEY[key], g, 0, self.catalog)
            args.seed_from = args.out
            args.out = root/'recheck'
            args.public = root/'rechecked'
            renewed = Campaign(args)
            self.assertEqual(len(renewed.seeds), 4)
            self.assertFalse(renewed.latest)
            self.assertEqual(renewed.samples, 0)
            self.assertTrue(all(set(v) == {'plan', 'shortlist'} for v in renewed.seeds.values()))

    def test_paired_five_particle_control(self):
        b = Bench(BINARY)
        self.addCleanup(b.close)
        team = BY_KEY['frost']
        pool = Pool(team, self.catalog)
        stage = STAGES[PHASES['review']]._replace(invest=2, tune=2, rounds=1, screen=1, select=2, keep=2)
        record = solve(pool, 12, b, stage, None, None, None, lambda *args: None)
        d = audit_record(record, team, 12, PHASES['review'], self.catalog, True, b, 2)
        self.assertEqual(d['particles']['n'], 192)
        self.assertEqual(d['n'], stage.verify)
        self.assertEqual(d['invalid'], 0)
        self.assertEqual(d['actions']['n'], 128)
        self.assertEqual(len(d['actions']['cases']), 5)
        record['inputValues'][0][0] += 500
        with self.assertRaises(ValueError):
            audit_record(record, team, 12, PHASES['review'], self.catalog)

    def test_split_screening_has_identical_locked_results(self):
        b = Bench(BINARY)
        self.addCleanup(b.close)
        team = BY_KEY['butterfly']
        pool = Pool(team, self.catalog)
        stage = STAGES[2]._replace(screen=1, invest=2, tune=3, rounds=1, select=3, keep=2)
        seed = dict(plan=pool.seed(5), shortlist=[pool.seed(5)])
        previous = dict(plan=pool.seed(4), shortlist=[])
        args = (pool, 5, b, stage, seed, previous, None)
        draft = json.loads(json.dumps(draft_point(*args, None, 'test')))
        self.assertEqual({x[0] for x in draft['trials']}, {'screen', 'select'})
        events = []
        split = solve(*args, lambda *evt: events.append(evt), draft=draft)
        self.assertEqual([x[0] for x in events], ['verify','alternative','alternative'])
        self.assertTrue(all(item['different'] for item in split['detail']['alternatives']))
        self.assertEqual(len({tuple(x['cost']) for x in split['detail']['alternatives']}),2)
        actual = solve(*args, lambda *_: None)
        for field in ('plan', 'shortlist', 'values'):
            self.assertEqual(actual[field], split[field])
        for field in ('mean', 'n', 'trace', 'scenes', 'samples', 'candidates', 'search'):
            self.assertEqual(actual['detail'][field], split['detail'][field])
        audit_record(split, team, 5, 2, self.catalog, True, b, 2)
        with self.assertRaises(ValueError):
            solve(pool, 5, b, stage, seed, None, None, lambda *_: None, draft=draft)
        tampered = copy.deepcopy(draft)
        tampered['finalists'][0][1] += 10
        with self.assertRaises(ValueError):
            solve(*args, lambda *_: None, draft=tampered)
        tampered = copy.deepcopy(draft)
        tampered['trials'][0][2] = [-1]
        with self.assertRaises(ValueError):
            solve(*args, lambda *_: None, draft=tampered)
        draft['trials'][0][0] = 'verify'
        with self.assertRaises(ValueError):
            solve(*args, lambda *_: None, draft=draft)


if __name__ == '__main__':
    unittest.main()
