"""End-to-end rotation probes for the expanded Xiao and Yanfei roster."""
import os
import random
import unittest

from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import build_catalog
from tools.dps.campaign.live.composer import LIMITS, Sequence, attach
from tools.dps.campaign.live.controls import alternatives
from tools.dps.campaign.live.engine import Bench
from tools.dps.campaign.live.evolve import xiao_c6_routes
from tools.dps.campaign.live.roster import ADDITIONS, TEAMS, BY_KEY
from tools.dps.campaign.live.rules import render, validate


class ExtraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = build_catalog()

    def test_teams_cover_distinct_roles_and_all_points(self):
        self.assertEqual(len(TEAMS), len({tuple(sorted(t.names)) + (t.names[0],) for t in TEAMS}))
        yanfei = [t for t in ADDITIONS if t.names[0] == 'yanfei']
        self.assertEqual(len(yanfei), 7)
        self.assertEqual(sum('sucrose' in t.names for t in yanfei), 3)
        self.assertEqual(sum('pingmo' in t.names for t in yanfei), 3)
        self.assertEqual(sum(t.names[0] == 'xiao' for t in TEAMS), 8)
        total = 0
        for t in ADDITIONS:
            po = Pool(t, self.catalog)
            total += po.high - po.low + 1
            if t.names[0] == 'yanfei':
                self.assertIn('nicole', t.names)
                self.assertTrue(set(t.names) & {'pingmo', 'yelan', 'xingqiu'})
            else:
                self.assertTrue(set(t.names) & {'xianyun', 'pingmo', 'zhongli'})
                self.assertIn('faruzan', t.names)
        self.assertEqual(total, 401)

    def test_xiao_does_not_have_to_win_at_c5_to_try_c6(self):
        rng = random.Random(741)
        for t in TEAMS:
            if t.names[0] != 'xiao':
                continue
            pool = Pool(t, self.catalog)
            for g in range(pool.low, pool.high+1):
                for p in (pool.seed(g), pool.seed(g, rng)):
                    candidates = list(xiao_c6_routes(pool, g, p))
                    self.assertEqual(bool(candidates), g >= pool.low+5 and p.members[0].cons < 6)
                    for candidate in candidates:
                        self.assertEqual(candidate.members[0].cons, 6)
                        validate(candidate, t, self.catalog, g)
            p = pool.seed(pool.high)
            self.assertEqual(len(list(alternatives(t, p, extended=False))), 4)
            self.assertEqual(len(list(alternatives(t, p))), 10)


@unittest.skipUnless(os.getenv('KIRARA_BENCH'), 'real simulator binary required')
class CombatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = build_catalog()
        cls.bench = Bench(os.environ['KIRARA_BENCH'])
        cls.addClassCleanup(cls.bench.close)

    def first(self, t, p):
        raw = self.bench.run(render(p, t, 120, 1), 1, 4599, t.goal, True)
        self.assertEqual(raw['trace']['particleCount'], 19)
        self.assertGreater(raw['mean'], 0)
        return raw

    def test_single_enemy_plunge_and_actual_action_count(self):
        for t in TEAMS:
            if t.names[0] != 'xiao':
                continue
            pool = Pool(t, self.catalog)
            for g in (pool.low, pool.high):
                p = pool.seed(g)
                for code, kind, count in [(8, 'high_plunge', 3), (9, 'low_plunge', 3),
                                          (4, 'high_plunge', 2), (16, 'high_plunge', 3)]:
                    plan = attach(p, Sequence(2, code, 1, code, 0, 0))
                    raw = self.first(t, plan)
                    actions = [e[2] for e in raw['trace']['events'] if e[1] == 0]
                    i = actions.index('burst')
                    self.assertEqual(actions[i-3:i], ['skill']*3)
                    length = count if g == pool.high else 0
                    prefix = ['attack', 'charge'] if code == 16 else []
                    chain = prefix + ['jump', kind] + ['skill']*length
                    self.assertEqual(actions[i+1:i+1+len(chain)*2], chain*2, (t.key, g, code))
                    self.assertGreater(raw['members'][0]['sources']['Xiao: Feather'], 0)

    def test_every_phrase_opening_and_ending_runs(self):
        t = BY_KEY['cloudbell']
        pool = Pool(t, self.catalog)
        for g in (pool.low, pool.high):
            p = pool.seed(g)
            for i in range(max(LIMITS['xiao'])):
                plan = attach(p, Sequence(*(i % n for n in LIMITS['xiao'])))
                validate(plan, t, self.catalog, g)
                self.first(t, plan)

    def test_nicole_skills_and_projection_sources(self):
        for t in ADDITIONS:
            if 'nicole' not in t.names:
                continue
            pool = Pool(t, self.catalog)
            i = t.names.index('nicole')
            for g in (pool.low, pool.high):
                raw = self.first(t, pool.seed(g))
                self.assertGreater(raw['members'][i]['skills'], 0)
                self.assertGreater(raw['members'][i]['bursts'], 0)
                # The on-field unit is credited even when Nicole is off field.
                self.assertTrue(any('Arcane Projection' in name
                                    for m in raw['members'] for name in m['sources']), t.key)
                if t.names[0] == 'yanfei':
                    self.assertGreater(raw['eligible'], 0)
                    self.assertIn('yanfei', raw['trace'])


if __name__ == '__main__':
    unittest.main()
