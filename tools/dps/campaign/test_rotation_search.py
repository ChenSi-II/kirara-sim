"""Regression tests for budgeted, feedback-driven policy generation."""
import argparse
import itertools
import os
import random
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import gold_range
import investments
import reaction_search
import reactions
import rotation_search
from live import bench
from model import load
from policy_search import InvalidRotation, PolicySpace, Search, bench_trial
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

    def test_linked_supports_survive_a_short_search_and_a_reordered_team(self):
        for team in (RAIDEN, ("raidenshogun", "bennett", "xiangling", "yelan")):
            with self.subTest(team=team):
                hydro = "xingqiu" if "xingqiu" in team else "yelan"
                sp = PolicySpace(None, [2], True, team)
                scores = {sp.base: (100, 100)}
                batches = gold_range.rotation_batches(sp, scores, 1, 24, random.Random(17))
                for batch in batches:
                    self.assertEqual(len(batch), 8)
                    for c in batch:
                        self.assertEqual(c[:-1], sp.base[:-1])
                        # Make the early opener and dash independently promising.
                        cfg = sp.render(c, 1, 90, 1)
                        value = 101 + ("attack:4, dash" in cfg) + 2 * ("-E-" in sp.axes[-1][c[-1]])
                        scores[c] = (value, value)
                configs = {sp.render(c, 1, 90, 1) for c in scores}
                self.assertEqual(len(configs), 25)
                linked = [s for s in configs if "attack:4, dash" in s and
                          s.count("bennett attack;") > 1 and f".{hydro}.status.{hydro}burst" in s]
                self.assertTrue(linked)
                self.assertTrue(any(s.index(f"{hydro} burst;") < s.index("bennett burst;") for s in linked))
                self.assertTrue(any(s.index("raidenshogun skill;") < s.index(f"{hydro} burst;") for s in linked))

    def test_new_gear_retests_a_top_loop_with_the_same_investment(self):
        sp = PolicySpace(None, [2], True, RAIDEN)
        other = sp.base[:3] + (1,) + sp.base[4:-1] + (sp.anchors[-1],)
        foreign = (sp.axes[0].index(1),) + sp.base[1:-1] + (sp.anchors[-2],)
        scores = {sp.base: (120, 120), other: (110, 110), foreign: (150, 150)}
        trial = next(rotation_search.proposals(sp, sp.base, scores, random.Random(2)))
        self.assertEqual(trial, sp.policies[other[-1]])
        self.assertNotIn(sp.base[:-1] + (other[-1],), scores)

    def test_fixed_gear_gets_a_pyronado_setup_after_the_first_openings(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        parent = sp.base[:-1] + (sp.anchors[1],)
        scores = {sp.base: (100, 100), parent: (110, 110)}
        trials = gold_range.rotation_trials(sp, scores, 1, 8, random.Random(23))
        self.assertEqual(len(trials), 8)
        self.assertTrue(all(t[:-1] == sp.base[:-1] for t in trials))
        self.assertIn("bennett-xingqiu-xiangling-raidenshogun/burst-window/QA-EA/QA-EA/QA-EA",
                      [sp.axes[-1][t[-1]] for t in trials])

    def test_joint_search_rechecks_weapon_and_team_energy_together(self):
        sp = PolicySpace(None, [2], True, RAIDEN)
        sp.include_weapon_catalog()
        weapon = sp.axes[13].index(("balladofthefjords", 5))
        alternative = sp.base[:13] + (weapon,) + sp.base[14:]
        paid = next(i for i, price in enumerate(sp.prices[13]) if price)
        other_route = sp.base[:13] + (paid,) + sp.base[14:]
        scores = {sp.base: (100, 100), alternative: (105, 80), other_route: (150, 150)}
        trials = gold_range.joint_neighbors(sp, [sp.base], 48, 2, random.Random(8), scores)
        self.assertEqual(len(trials), 48)
        self.assertTrue(all(sp.cost(t) == 1 for t in trials))
        er = [next(i for i, s in enumerate(sp.axes[p]) if s["mains"][0] == "er") for p in (3, 15)]
        changed = alternative[:15] + (er[1], alternative[-1])
        self.assertIn(changed, trials)
        self.assertIn(changed[:3] + (er[0],) + changed[4:], trials)
        self.assertEqual(len(scores), 3)

    def test_pyronado_review_reuses_guarded_sequences_and_preserves_equipment(self):
        for hydro in ("xingqiu", "yelan"):
            with self.subTest(hydro=hydro):
                team = ("bennett", "xiangling", "raidenshogun", hydro)
                sp = PolicySpace(None, [2], True, team)
                goals = reactions.parse_goals(reactions.automatic(team), team)
                before = list(sp.policies)
                _, options = reaction_search.bodies(sp, sp.base, goals, 16)
                self.assertEqual(before, sp.policies)
                self.assertEqual(len(options), 16)
                scripts = [s for s, k in options.items() if k.startswith("Pyronado ")]
                self.assertTrue(any("attack:4, dash" in s and f".{hydro}.status.{hydro}burst" in s for s in scripts))
                self.assertTrue(any(s.index("bennett burst;") < s.index(f"{hydro} burst;") <
                                    s.index("xiangling burst;") < s.index("xiangling skill;") for s in scripts))
                self.assertTrue(all("if .xiangling.burst.ready" in s for s in scripts))

    def test_recharge_tuning_uses_legal_rolls_and_fills_unused_budget_without_duplicates(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        parent = sp.base[:15] + (3, 0)
        group = {parent: (100, 100)}
        trials = gold_range.tune_recharge(sp, [parent], group, 12, random.Random(3))
        self.assertEqual(len({sp.render(c, 1, 90, 1) for c in [parent, *trials]}), 13)
        self.assertTrue(all(sp.cost(c) == 1 for c in trials))
        for t in trials[:6]:
            self.assertEqual(t[:15], parent[:15])
            self.assertEqual(t[16], parent[16])
            member = sp.build(t)["members"][3]
            self.assertEqual(member["mains"][0], "er")
            self.assertEqual(len(member["pieces"]), 5)
            self.assertEqual(sum(member["rolls"].values()), 32)
            self.assertIn(member["rolls"]["er"], (4, 6, 7))

    def test_losing_two_favonius_weapons_rechecks_sands_only_on_affected_slots(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        sp.include_weapon_catalog()
        child = list(sp.base)
        child[1] = sp.axes[1].index(("thecatch", 5))
        self.assertFalse(list(gold_range.cover_lost_particles(sp, sp.base, child)))
        child[13] = sp.axes[13].index(("balladofthefjords", 5))
        both, first, last = gold_range.cover_lost_particles(sp, sp.base, child)
        for trial, changed in ((both, [3, 15]), (first, [3]), (last, [15])):
            self.assertEqual([i for i in range(len(child)) if trial[i] != child[i]], changed)
            self.assertTrue(all(sp.axes[i][trial[i]]["mains"][0] == "er" for i in changed))
            self.assertEqual(sp.cost(trial), 1)

    def test_final_mastery_trials_preserve_roll_and_gold_budgets_and_roundtrip(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        parent = sp.base[:15] + (3, 0)
        scores = {parent: (100, 100)}
        counts = [len(sp.axes[p]) for p in (11, 15)]
        trials = gold_range.tune_recharge(sp, [parent], scores, 5, random.Random(9), final=True)
        self.assertEqual(len(set(trials)), 5)
        self.assertEqual(list(gold_range.mastery_sands(sp, parent)), trials)
        self.assertEqual([len(sp.axes[p]) for p in (11, 15)], [n + 2 for n in counts])
        combined = trials[-1]
        self.assertEqual(combined[-1], parent[-1])
        self.assertEqual(sp.cost(combined), sp.cost(parent))
        build = sp.build(combined)
        for i, recharge in ((2, 0), (3, 8)):
            member = build["members"][i]
            self.assertEqual(member["mains"][:2], ["em", "pyro%"])
            self.assertEqual(member["rolls"].get("er", 0), recharge)
            self.assertEqual(sum(member["rolls"].values()), 32)
            self.assertEqual(len(member["pieces"]), 5)
        restored = PolicySpace(None, [1], True, RAIDEN)
        seed, = investments.load_seeds(restored, [dict(build, dps=100)], 1, include_target=True)
        self.assertEqual(sp.render(combined, 1, 90, 1), restored.render(seed, 1, 90, 1))
        dry = PolicySpace(None, [1], True, ("raidenshogun", "fischl", "bennett", "xiangling"))
        self.assertEqual(list(gold_range.mastery_sands(dry, dry.base)), [])

    def test_mastery_trials_recheck_a_recharge_set_and_same_investment_loops(self):
        sp = PolicySpace(None, [2], True, RAIDEN)
        parent = sp.base[:14] + (sp.axes[14].index("gildeddreams"), 3, sp.anchors[1])
        other = sp.base[:-1] + (sp.anchors[2],)
        foreign = (sp.axes[0].index(1),) + sp.base[1:]
        scores = {parent: (110, 110), other: (95, 95), foreign: (150, 150)}
        trials = list(gold_range.mastery_sands(sp, parent, scores))
        self.assertEqual(len(trials), len(set(trials)))
        original_set, recharge_set, new_loop = trials[-3:]
        self.assertEqual(original_set[14], parent[14])
        self.assertEqual(sp.axes[14][recharge_set[14]], "emblemofseveredfate")
        self.assertEqual(recharge_set[:14] + recharge_set[15:], original_set[:14] + original_set[15:])
        self.assertEqual(new_loop, recharge_set[:-1] + (other[-1],))
        self.assertEqual(sp.axes[15][new_loop[15]]["mains"], ["em", "pyro%", "cd"])
        self.assertTrue(all(sp.cost(t) == 1 and t[-1] != foreign[-1] for t in trials))

    def test_energy_followups_use_measured_team_score_within_the_combination_cap(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        sp.include_weapon_catalog()
        positions = (1, 5, 9, 13)
        for p in positions:
            sp.axes[p] = sp.axes[p][:3]
            sp.prices[p] = [0] * 3
        args = argparse.Namespace(screen=4, width=1)
        task = Search.__new__(Search)
        task.space, task.args = sp, args
        task.scores = {sp.base: (100, 100)}
        group, records = task.scores.copy(), []

        def measure(candidates, stage, n):
            scored = {}
            for c in candidates:
                team = [c[p] for p in positions]
                # The first member's runner-up becomes stronger on the combined team.
                value = 100 + sum((0, 10, 9)[w] for w in team)
                if all(team) and team[0] == 2:
                    value += 10
                if all(sp.axes[p][c[p]]["mains"][0] == "er" for p in (3, 15)):
                    value += 20
                scored[c] = (value, value)
            return scored

        task.measure = measure
        gold_range.screen_weapons(task, group, 24, random.Random(17), records)
        self.assertEqual(len(group), 25)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["combined"]["measured"], 16)
        self.assertEqual(max(group.values()), (169, 169))

    def test_partial_favonius_winner_does_not_block_a_full_swap_with_recharge(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        sp.include_weapon_catalog()
        positions = (1, 5, 9, 13)
        for p in positions:
            sp.axes[p] = sp.axes[p][:3]
            sp.prices[p] = [0] * 3
        task = Search.__new__(Search)
        task.space = sp
        task.args = argparse.Namespace(screen=2, width=1)
        task.scores = {sp.base: (100, 100)}
        group, records = task.scores.copy(), []

        def measure(candidates, stage, n):
            scores = {}
            for c in candidates:
                value = 100 + (0, 10, -1)[c[1]] + sum((0, 10, 9)[c[p]] for p in positions[1:])
                if not c[1] and all(c[p] for p in positions[1:]):
                    value += 15
                if c[1] and sp.axes[3][c[3]]["mains"][0] == "er":
                    value += 30
                scores[c] = (value, value)
            return scores

        task.measure = measure
        gold_range.screen_weapons(task, group, 24, random.Random(3), records)
        self.assertEqual(len(group), 25)
        self.assertEqual(records[0]["combined"]["recharge"], 8)
        self.assertEqual(max(group.values()), (170, 170))

    def test_second_sweep_can_replace_last_favonius_without_discarding_leader(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        sp.include_weapon_catalog()
        positions = (1, 5, 9, 13)
        for p in positions:
            sp.axes[p] = sp.axes[p][:3]
            sp.prices[p] = [0] * 3
        task = Search.__new__(Search)
        task.space = sp
        task.args = argparse.Namespace(screen=2, width=1)
        task.scores = {sp.base: (100, 100)}
        group, records = task.scores.copy(), []

        def measure(candidates, stage, n):
            scored = {}
            for c in candidates:
                value = 100 + sum((0, 10, 9)[c[p]] for p in positions[:3]) + (0, 10, -1)[c[13]]
                if all(c[p] for p in positions[:3]) and not c[13]:
                    value += 20
                if sp.axes[15][c[15]]["mains"][0] == "er":
                    value += 30 if c[13] == 2 else 5
                scored[c] = (value, value)
            return scored

        task.measure = measure
        gold_range.screen_weapons(task, group, 48, random.Random(9), records)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[1]["anchor"]["members"][3]["mains"][0], "er")
        self.assertIn((150, 150), group.values())
        self.assertEqual(max(group.values()), (159, 159))
        self.assertLessEqual(len(group), 49)

    def test_bench_rejects_engine_errors_and_inconsistent_damage(self):
        worker = Mock()
        worker.run.side_effect = bench.InvalidRotation("need to use attack right before charge")
        with self.assertRaises(InvalidRotation):
            bench_trial(worker, "bad combo", 90, 2, 7)
        worker.run.side_effect = bench.InvalidRotation("parse: unknown field")
        with self.assertRaisesRegex(ValueError, "dpsbench: parse"):
            bench_trial(worker, "bad syntax", 90, 2, 7)
        worker.run.side_effect = None
        worker.run.return_value = dict(members=[dict(damage=450)] * 4, sd=1, mean=10,
                                       wait={"swap_cd": 120, "skill_cd": 119})
        row = bench_trial(worker, "ok", 90, 2, 7)
        self.assertEqual(row["warnings"], {"swap_cd": True})
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            bench_trial(worker, "truncated", 180, 2, 7)

    def test_timeout_keeps_completed_scenario_and_closes_blocked_worker(self):
        args = argparse.Namespace(workers=2, hours=1, max_new_jobs=2, bench="worker",
                                  seed=17, timeout=.2)
        sp = PolicySpace(None, [1], True, RAIDEN)
        workers = [Mock(), Mock()]
        killed = threading.Event()
        for worker in workers:
            worker.abort.side_effect = killed.set

        def simulate(worker, cfg, secs, n, seed):
            if secs == 90:
                self.assertTrue(killed.wait(3))
                raise RuntimeError("worker stopped")
            return dict(mean=180, sd=1, iterations=n, seconds=secs)

        with closing(sqlite3.connect(":memory:")) as db, ThreadPoolExecutor(2) as pool:
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            task = Search(sp, args, db, pool, benches=workers)
            with patch("policy_search.bench_trial", simulate), self.assertRaises(subprocess.TimeoutExpired):
                task.measure([sp.base], "screen", 2)
            self.assertTrue(killed.is_set())
            self.assertEqual(sum(w.close.call_count for w in workers), 1)
            self.assertEqual(task.new_jobs, 1)
            resumed = Search(sp, args, db, pool, benches=workers)
            with patch("policy_search.bench_trial", return_value=dict(mean=90, sd=1)) as run:
                self.assertEqual(resumed.measure([sp.base], "screen", 2), {sp.base: (90, 180)})
                self.assertEqual(run.call_count, 1)

    def test_engine_failure_preserves_the_later_success_and_stops_scheduling(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        args = argparse.Namespace(workers=1, hours=1, max_new_jobs=20, timeout=3, binary=None, out=None)
        candidates = [sp.base, sp.base[:-1] + (sp.anchors[1],)]
        with closing(sqlite3.connect(":memory:")) as db, ThreadPoolExecutor(1) as pool:
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            task = Search(sp, args, db, pool)
            with patch("policy_search.simulate", side_effect=[dict(mean=180), ValueError("engine error")]) as run:
                with self.assertRaisesRegex(ValueError, "engine error"):
                    task.measure(candidates, "screen", 2)
                self.assertEqual(run.call_count, 2)
            self.assertEqual(task.new_jobs, 1)
            self.assertEqual(db.execute("SELECT config FROM jobs").fetchall(), [(sp.render(sp.base, 2, 180, 0),)])
            with patch("policy_search.simulate", return_value=dict(mean=12)) as run:
                resumed = Search(sp, args, db, pool)
                self.assertEqual(resumed.measure(candidates, "screen", 2)[sp.base], (12, 180))
                self.assertEqual(run.call_count, 3)

    @unittest.skipUnless(os.environ.get("KIRARA_BENCH"), "set KIRARA_BENCH for seeded worker tests")
    def test_persistent_screen_resumes_in_order_and_keeps_verification_separate(self):
        sp = PolicySpace(None, [1], True, RAIDEN)
        group = {sp.base: (100, 100)}
        trials = gold_range.rotation_trials(sp, group, 1, 8, random.Random(2))
        args = argparse.Namespace(workers=2, hours=1, max_new_jobs=3, gold_range="1,1",
                                  screen=4, timeout=30, out=None, binary=None, seed=57)
        workers = [bench.Bench(os.environ["KIRARA_BENCH"]) for _ in range(args.workers)]
        for worker in workers:
            self.addCleanup(worker.close)
        with closing(sqlite3.connect(":memory:")) as db, ThreadPoolExecutor(args.workers) as pool:
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            task = Search(sp, args, db, pool, benches=workers)
            with self.assertRaises(Paused):
                gold_range.measure_comparisons(task, group, trials)
            self.assertEqual(len(group), 2)
            old = [w.proc.pid for w in workers]
            args.max_new_jobs = 100
            resumed = Search(sp, args, db, pool, benches=workers)
            scores = resumed.measure(trials, "screen", 4)
            self.assertEqual(resumed.new_jobs, 13)
            self.assertEqual([w.proc.pid for w in workers], old)
            self.assertEqual(len(scores), 8)
            fresh = Search(sp, args, db, pool, benches=workers)
            self.assertEqual(scores, fresh.measure(trials, "screen", 4))
            self.assertEqual(fresh.new_jobs, 0)
            self.assertNotEqual(scores, fresh.measure(trials, "range-select", 4))
            with patch("policy_search.simulate", return_value=dict(mean=10, sd=1)) as simulate:
                self.assertEqual(fresh.measure(trials[:1], "range-verify", 4), {trials[0]: (10, 10)})
                self.assertEqual(simulate.call_count, 2)

    @unittest.skipUnless(os.environ.get("GCSIM_BINARY"), "set GCSIM_BINARY for real combat checks")
    def test_new_actions_in_combat(self):
        binary = Path(os.environ["GCSIM_BINARY"]).resolve()
        with tempfile.TemporaryDirectory() as tmp:
            for name, choice, action in (("raidenshogun", "burst-window", "attack"),
                                         ("raidenshogun", "burst-N4D", "dash"),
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
