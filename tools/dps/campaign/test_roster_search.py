"""Stellar gear, legal field strings, and roster discovery without seed plans."""
import itertools
import os
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import investments
import roster_search
import rotation_search
from live.bench import Bench
from model import witness
from policy_search import PolicySpace


TEAM = ("anastasya", "odette", "alyosha", "diona")


class StellarSearchTests(unittest.TestCase):
    def test_optional_beacon_timing_and_legacy_seeds(self):
        sp = PolicySpace(None, [4], True, ("mitya", "diona", "odette", "valeriy"))
        plan = next(v for v in sp.spec["anchors"] if v["order"].startswith("refresh-core2-"))
        old = "/".join(plan[n] for n in sp.slots if n != "beacon-return")
        c, = investments.load_seeds(sp, [dict(rotation=old, dps=1, members={})], 1, True)
        self.assertNotIn("delay(", sp.render(c, 1, 90, 1))
        trials = rotation_search.retime_trials(sp, {c: (1, 1)}, 100, random.Random(23))
        lines = [sp.render(t, 1, 90, 1) for t in trials]
        self.assertTrue(any("charge[duration=" in script and "delay(" in script for script in lines))
        # The optional timing slot must not interfere with scouting other drivers.
        sp = PolicySpace(None, [4], True, ("anastasya", "mitya", "valeriy", "odette"))
        self.assertTrue(list(roster_search.audition(sp, 4, True)))

    def test_mitya_scout_and_retime_keep_early_cores_and_split_visits(self):
        for others in (("sucrose", "valeriy", "odette"), ("odette", "valeriy", "diona"),
                       ("kaeya", "diona", "fischl")):
            sp = PolicySpace(None, [4], True, ("mitya", *others))
            trials = list(roster_search.audition(sp, 4, True))
            self.assertTrue(trials)
            self.assertIn("disenchantmentindeepshadow", sp.axes[2])
            self.assertIn(("ningxuechenxin", 5), sp.axes[1])
            self.assertTrue(any(s["mains"] == ["em", "em", "cd"] for s in sp.axes[3]))
            for c in trials:
                self.assertEqual(sp.cost(c), 4)
                text = sp.render(c, 1, 90, 1)
                self.assertNotIn("particles=", text)
                self.assertLess(text.index("mitya skill[hold=1]"), text.index("mitya charge;"))
                self.assertLess(text.index("mitya charge;"), text.index("mitya burst;"))
                if "valeriy" in others:
                    self.assertIn("valeriy skill, charge;", text)
                if "diona" in others:
                    self.assertIn("wait(.diona.burst.cd)", text)
            if "valeriy" in others:
                moves = rotation_search.retime_trials(sp, {trials[0]: (1, 1)}, 36, random.Random(23))
                self.assertTrue(any("core" in sp.axes[-1][c[-1]] for c in moves))
                self.assertTrue(any(sp.render(c, 1, 90, 1).count("valeriy skill, charge;") == 2
                                    for c in trials))

    @unittest.skipUnless(os.environ.get("KIRARA_BENCH"), "set KIRARA_BENCH for combat checks")
    def test_mitya_beacon_openings_in_combat(self):
        bench = Bench(os.environ["KIRARA_BENCH"])
        try:
            sp = PolicySpace(None, [4], True, ("mitya", "odette", "valeriy", "sucrose"))
            for c in roster_search.audition(sp, 4, True):
                if sp.axes[0][c[0]] != 2:
                    continue
                data = bench.run(sp.render(c, 1, 90, 1), 1, 7712, "", True)
                self.assertGreater(data["members"][0]["sources"].get("Gradation Beacon", 0), 0)
                self.assertGreater(data["members"][2]["sources"].get("Point-Blank Mortar", 0), 0)
        finally:
            bench.close()

    def test_sheets_are_legal_and_follow_the_character(self):
        sp = PolicySpace(None, [4], True, TEAM[::-1])
        self.assertIn("heartofthefurnace", sp.axes[6])
        for p in (8, 12):
            self.assertIn("epochaladvent", sp.axes[p+2])
            sheets = sp.axes[p+3]
            self.assertTrue(any(s["mains"] == ["atk%", "atk%", "cd"] for s in sheets))
            self.assertTrue(any(s["mains"] == ["er", "atk%", "cd"] for s in sheets))
            for s in sheets:
                self.assertEqual(sum(s["rolls"].values()), 32)
                self.assertEqual(len(witness(s["mains"], s["rolls"])), 5)
        other = PolicySpace(None, [1], True, ("kaeya", "diona", "fischl", "lisa"))
        self.assertNotIn("epochaladvent", other.axes[2])
        self.assertFalse(rotation_search.retime_trials(other, {other.base: (1, 1)}, 10, random.Random(4)))

    def test_old_actions_and_new_sequences_roundtrip(self):
        sp = PolicySpace(None, [4], True, TEAM)
        def render(option, first, second):
            plan = {"policy": {"anastasya": option, "odette": first, "alyosha": second},
                    "dps": 1, "members": {}}
            c, = investments.load_seeds(sp, [plan], 1, True)
            return sp.render(c, 1, 90, 1)
        original = render("glory", "duet", "EQ")
        self.assertIn("anastasya attack:10;", original)
        self.assertEqual(original.count("anastasya skill;"), 3)
        self.assertIn("odette burst;", original)
        cfg = render("glory-9-2-4", "EE", "EQ-N3")
        self.assertIn("anastasya burst, attack:9;", cfg)
        self.assertIn("anastasya skill, attack:2, skill, attack:2, skill;", cfg)
        self.assertIn("anastasya attack:4;", cfg)
        self.assertIn("if .alyosha.burst.ready { alyosha burst, attack:3; }", cfg)
        self.assertIn("odette skill, skill;", cfg)
        self.assertNotIn("odette burst;", cfg)
        self.assertNotIn("particles=", cfg)

    def test_retime_preserves_winning_gear_and_cost(self):
        for names in (TEAM, TEAM[::-1], ("anastasya", "odette", "fischl", "sucrose")):
            with self.subTest(names=names):
                sp = PolicySpace(None, [4], True, names)
                parent = list(sp.base)
                idx = names.index("anastasya") * 4
                parent[idx] = sp.axes[idx].index(2)
                parent[idx+3] = 1
                parent = tuple(parent)
                measured = {sp.base: (20, 10), parent: (90, 100)}
                trials = rotation_search.retime_trials(sp, measured, 48, random.Random(2))
                self.assertEqual(len(trials), 48)
                self.assertEqual(trials[:4], rotation_search.retime_trials(sp, measured, 4, random.Random(2)))
                self.assertTrue(all(c[:-1] == parent[:-1] and sp.cost(c) == 4 for c in trials))
                cfgs = {sp.render(c, 1, 90, 1) for c in [parent, *trials]}
                self.assertEqual(len(cfgs), 49)
                self.assertTrue(any("odette burst;" not in cfg for cfg in cfgs))
                self.assertTrue(any("anastasya burst, attack:" in cfg for cfg in cfgs))
                if "alyosha" in names:
                    self.assertTrue(any("alyosha burst, attack:" in cfg for cfg in cfgs))

    @unittest.skipUnless(os.environ.get("KIRARA_BENCH"), "set KIRARA_BENCH for combat checks")
    def test_all_glory_strings_in_combat(self):
        bench = Bench(os.environ["KIRARA_BENCH"])
        sp = PolicySpace(None, [4], True, TEAM)
        try:
            for name in sp.spec["drivers"]["anastasya"]:
                with self.subTest(name=name):
                    idx = sp.options[1].index(name)
                    c = sp.base[:-1] + (sp.register((0, idx, 0, 0, 0)),)
                    sample = bench.run(sp.render(c, 1, 90, 1), 1, 34, "", True)
                    anna = sample["members"][0]
                    self.assertGreater(anna["bursts"], 1)
                    for stage in (1, 2, 3):
                        self.assertGreater(anna["sources"].get(f"Annihilation {stage} Stellar", 0), 0)
        finally:
            bench.close()


class RosterTests(unittest.TestCase):
    def test_discovery_covers_catalog_without_duplicate_traveler(self):
        pool = roster_search.eligible("anastasya")
        self.assertNotIn("anastasya", pool)
        self.assertFalse(any(map(roster_search.traveler, roster_search.eligible("luminecryo"))))
        teams = list(roster_search.initial(pool, 2, random.Random(18)))
        self.assertEqual(set(pool), set(itertools.chain.from_iterable(teams)))
        for t in itertools.chain(teams, roster_search.neighbors(pool, teams[:5])):
            self.assertEqual(tuple(sorted(set(t))), t)
            self.assertEqual(len(t), 3)
            self.assertLessEqual(sum(map(roster_search.traveler, t)), 1)

    def test_no_overbudget_pilot_and_no_paid_weapons(self):
        sp = PolicySpace(None, [4], True, TEAM)
        self.assertFalse(list(roster_search.audition(sp, 1, True)))
        trials = list(roster_search.audition(sp, 4, True))
        self.assertEqual(len(set(trials)), 12)
        for c in trials:
            self.assertEqual(sp.cost(c), 4)
            self.assertTrue(all(sp.prices[i][c[i]] == 0 for i in (1, 5, 9, 13)))
            self.assertTrue(sp.axes[-1][c[-1]].split("/")[0].endswith("-anastasya"))

    def test_scoring_excludes_invalid_pairs_and_propagates_failures(self):
        with patch("roster_search.bench_trial", side_effect=roster_search.InvalidRotation("invalid")):
            row = roster_search.score(None, TEAM, 4, 12, False)
            self.assertIsNone(row["best"])
            self.assertEqual(row["invalid"], row["tried"])
        with patch("roster_search.bench_trial", side_effect=ValueError("engine failed")):
            with self.assertRaisesRegex(ValueError, "engine failed"):
                roster_search.score(None, TEAM, 4, 12, False)

    def test_promotion_uses_preview_results_but_only_forwards_names(self):
        teams = [TEAM, ("anastasya", "fischl", "odette", "sucrose")]
        def discover(args):
            return dict(seed=args.seed, finalists=[dict(team=t, mean=20-i) for i, t in enumerate(teams)])
        with tempfile.TemporaryDirectory() as tmp, patch("roster_search.discover", discover):
            args = SimpleNamespace(seed=77, out=Path(tmp), promote=2, full_teams=1, scout_only=False,
                                   gold=4, binary="gcsim", bench="dpsbench", workers=1)
            def simulate(command, check):
                self.assertTrue(check)
                self.assertNotIn("--seed-plans", command)
                self.assertNotIn("--spec", command)
                folder = command[command.index("--out")+1]
                folder.mkdir(exist_ok=True)
                dps = {"preview-1": 100, "preview-2": 120, "team": 119, "team-2": 128}[folder.name]
                tier = dict(status="verified", leaders=dict(balanced=dict(dps=dps)))
                roster_search.write(folder / "report.json", dict(complete=True, budgetGold={"4": tier}))
            with patch("roster_search.subprocess.run", side_effect=simulate) as launch:
                roster_search.run(args)
                self.assertEqual(launch.call_count, 3)
                command = launch.call_args.args[0]
                self.assertEqual(command[command.index("--team")+1], ",".join(teams[1]))
                self.assertNotIn("--screen", command)
            path = args.out / "scout.json"
            self.assertEqual(roster_search.load(path)["winner"]["dps"], 119)
            args.full_teams = 2
            with patch("roster_search.subprocess.run", side_effect=simulate) as launch:
                roster_search.run(args)
                self.assertEqual(launch.call_count, 4)
                command = launch.call_args.args[0]
                self.assertEqual(command[command.index("--team")+1], ",".join(teams[0]))
                self.assertNotIn("--screen", command)
            reranked = roster_search.load(path)
            self.assertEqual(reranked["winner"]["folder"], "team-2")
            self.assertEqual([row["dps"] for row in reranked["fullTeams"]], [128, 119])
            previous = path.read_bytes()
            args.scout_only = True
            roster_search.run(args)
            args.seed += 1
            with self.assertRaisesRegex(ValueError, "changed"):
                roster_search.run(args)
            self.assertEqual(previous, path.read_bytes())


if __name__ == "__main__":
    unittest.main()
