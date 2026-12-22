"""Regression tests for budgeted, feedback-driven policy generation."""
import argparse
import itertools
import os
import random
import sqlite3
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import gold_range
import rotation_search
from model import load
from policy_search import InvalidRotation, PolicySpace, Search
from run import Paused
from team_inputs import PROFILES


RAIDEN = ("raidenshogun", "xingqiu", "bennett", "xiangling")
ZIBAI = PROFILES / "zibai-456.json"


class RotationSearchTests(unittest.TestCase):
    def test_single_and_pair_streams_cover_their_neighborhood_once(self):
        sp = PolicySpace(ZIBAI)
        origin = sp.policies[sp.anchors[-1]]
        streams = rotation_search.mutations(sp, origin, random.Random(4))
        for distance, stream in enumerate(streams, 1):
            policies = list(stream)
            expected = 0
            for slots in itertools.combinations(sp.options, distance):
                count = 1
                for choices in slots:
                    count *= len(choices) - 1
                expected += count
            self.assertEqual(len(policies), expected)
            self.assertEqual(len(set(policies)), expected)
            for policy in policies:
                self.assertEqual(sum(a != b for a, b in zip(policy, origin)), distance)

    def test_pair_jump_crosses_a_valley_without_a_profitable_single_change(self):
        sp = PolicySpace(ZIBAI)
        single = {sp.render(c, 1, 90, 1) for c in sp.policy_neighbors(sp.base)}
        scores = {sp.base: (100, 100)}
        # A two-slot change can win even if *all* single edits lose.
        cs = rotation_search.jumps(sp, sp.base, scores, random.Random(5), 8)
        self.assertEqual(len(cs), 8)
        configs = {sp.render(c, 1, 90, 1) for c in cs}
        self.assertTrue(configs.isdisjoint(single | {sp.render(sp.base, 1, 90, 1)}))
        self.assertEqual(len(configs), len(cs))
        self.assertTrue(all(c[:-1] == sp.base[:-1] for c in cs))
        # A tiny search with just two binary decisions actually tests the pair.
        sp.options = [axis[:2] if i in (0, 1) else axis[:1] for i, axis in enumerate(sp.options)]
        sp.anchors = [0]
        trials = gold_range.rotation_trials(sp, scores, 1, 50, random.Random(1))
        self.assertEqual(len(trials), 3)
        for c in trials:
            dps = 150 if sp.policies[c[-1]][:2] == (1, 1) else 80
            scores[c] = (dps, dps)
        self.assertEqual(max(scores.values()), (150, 150))
        self.assertFalse(gold_range.rotation_trials(sp, scores, 1, 50, random.Random(2)))

    def test_second_batch_crosses_winners_on_matching_gear(self):
        sp = PolicySpace(None, [2], True, ("neuvillette", "furina", "fischl", "jean"))
        group = {sp.base: (100, 100)}
        batches = gold_range.rotation_batches(sp, group, 1, 16, random.Random(7))
        first = next(batches)
        self.assertEqual(len(first), 8)
        # Two independent changes in the first batch dominate the old opening.
        one, two = sp.anchors[2:4]
        for c in first:
            group[c] = {one: (150, 150), two: (145, 145)}.get(c[-1], (90, 90))
        self.assertTrue({one, two} <= {c[-1] for c in first})
        child = (sp.policies[two][0], *sp.policies[one][1:])
        second = next(batches)
        self.assertIn(child, [sp.policies[c[-1]] for c in second])
        self.assertTrue(set(first).isdisjoint(second))
        self.assertEqual(list(batches), [])
        # A different sheet is not a matched action comparison.
        parent = sp.base[:-1] + (one,)
        foreign = sp.base[:3] + (1,) + sp.base[4:-1] + (two,)
        self.assertFalse(list(rotation_search.recombine(sp, parent, {foreign: (200, 200)})))

    def test_joint_moves_exclude_prior_configs_and_pair_equipment_on_one_member(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        group = {sp.base: (100, 100)}
        group[sp.base[:-1] + (sp.anchors[1],)] = (99, 99)
        self.assertFalse(gold_range.joint_neighbors(sp, [sp.base], 0, 2, random.Random(4), group))
        choices = gold_range.joint_neighbors(sp, [sp.base], 60, 2, random.Random(4), group)
        configs = [sp.render(c, 1, 90, 1) for c in [*group, *choices]]
        self.assertEqual(len(set(configs)), len(configs))
        self.assertTrue(all(sp.cost(c) == sp.cost(sp.base) for c in choices))
        self.assertTrue(any(c[-1] == sp.anchors[1] and c[:-1] != sp.base[:-1] for c in choices))
        self.assertTrue(any(c[-1] == 0 and any(c[p] and c[p+1] for p in (2, 6, 10, 14)) for c in choices))

    def test_resume_keeps_batch_order_and_skips_invalid_pairs(self):
        def simulate(binary, directory, cfg, seconds, n, timeout):
            if "linnea skill[taps=5]" in cfg and seconds == 180:
                raise InvalidRotation("invalid test combo")
            return dict(mean=100 + cfg.count("zibai attack"), sd=1, iterations=n, seconds=seconds)

        def search(db, limit):
            sp = PolicySpace(ZIBAI, [3], True)
            args = argparse.Namespace(binary=None, out=None, hours=1, timeout=60, workers=2,
                                      screen=2, max_new_jobs=limit, gold_range="3,3")
            task = Search(sp, args, db, pool)
            group = {sp.base: (100, 100)}
            expected = []
            for trials in gold_range.rotation_batches(sp, group, 1, 24, random.Random(6)):
                expected.extend(sp.render(c, args.screen, s, d) for c in trials for s, d in task.scenarios)
                gold_range.measure_comparisons(task, group, trials)
            self.assertEqual(expected, [cfg for cfg, in db.execute("SELECT config FROM jobs ORDER BY rowid")])
            return group

        with closing(sqlite3.connect(":memory:")) as interrupted, closing(sqlite3.connect(":memory:")) as fresh, \
                ThreadPoolExecutor(2) as pool, patch("policy_search.simulate", simulate):
            for db in (interrupted, fresh):
                db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            with self.assertRaises(Paused):
                search(interrupted, 19)
            self.assertEqual(interrupted.execute("SELECT COUNT(*) FROM jobs").fetchone(), (19,))
            resumed = search(interrupted, 48 - 19)
            self.assertLess(len(resumed), 25)
            self.assertEqual(resumed, search(fresh, 48))
            sql = "SELECT id,summary FROM jobs ORDER BY rowid"
            self.assertEqual(interrupted.execute(sql).fetchall(), fresh.execute(sql).fetchall())
            self.assertEqual(len(fresh.execute(sql).fetchall()), 48)
            self.assertEqual(resumed, search(interrupted, 0))

    def test_early_skills_and_optional_normals_preserve_guards(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        self.assertEqual(sum(key.startswith("raidenshogun-E-") for key in sp.options[0]), 6)
        weave = next(r for r in sp.anchors if "-wave" in sp.axes[-1][r])
        cfg = sp.render(sp.base[:-1] + (weave,), 1, 90, 1)
        self.assertIn("if .bennett.onfield && (.xingqiu.status.xingqiuburst > 0) { bennett attack; }", cfg)
        self.assertNotIn(".yelan.", cfg)
        self.assertIn("raidenshogun burst, attack:3, charge", cfg)
        self.assertNotIn("xingqiuburst", sp.render(sp.base, 1, 90, 1))

    @unittest.skipUnless(os.environ.get("GCSIM_BINARY"), "set GCSIM_BINARY for real combat checks")
    def test_new_actions_in_combat(self):
        binary = Path(os.environ["GCSIM_BINARY"]).resolve()
        with tempfile.TemporaryDirectory() as tmp:
            for name, choice, action in (("raidenshogun", "burst-window", "attack"),
                                         ("xiao", "plunge-window", "high_plunge"),
                                         ("arlecchino", "harvest-N5", "attack")):
                with self.subTest(name=name):
                    sp = PolicySpace(None, [4], True, (name, "xingqiu", "bennett", "yelan"))
                    start = next(r for r in sp.anchors if "-wave" in sp.axes[-1][r])
                    policy = list(sp.policies[start])
                    policy[1] = sp.options[1].index(choice)
                    cfg = sp.render(sp.base[:-1] + (sp.register(tuple(policy)),), 4, 90, 1)
                    path = Path(tmp) / "input"
                    result = Path(tmp) / "result"
                    path.write_bytes(cfg.encode())
                    subprocess.run([binary, "-c", path, "-out", result], check=True, timeout=30, capture_output=True)
                    stats = load(result)["statistics"]
                    main, xq, _, yelan = stats["character_actions"]
                    self.assertGreater(main["sources"][action]["mean"], 5)
                    self.assertGreater(main["sources"]["swap"]["mean"], 1)
                    for support in (xq, yelan):
                        self.assertGreater(support["sources"]["attack"]["mean"], 0)
                    for index, hit in ((1, "Raincutter"), (3, "Exquisite Throw")):
                        sources = stats["source_damage_instances"][index]["sources"]
                        self.assertGreater(sum(v["mean"] for k, v in sources.items() if hit in k), 1)


if __name__ == "__main__":
    unittest.main()
