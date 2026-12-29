"""Automatic --team action coverage, bounded rotation trials and simulator regressions."""
import argparse
import json
import os
import random
import re
import sqlite3
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import gold_range
import investments
from action_blocks import action_tables, character_blocks
from model import DATA, load
from policy_search import PolicySpace, Search
from run import Paused
from team_inputs import PROFILES


NEUV = ("neuvillette", "furina", "fischl", "jean")
FLINS = ("flins", "ineffa", "columbina", "sucrose")
CHARACTERS = load(DATA / "character.dm.json")["data"]
PROFILE = load(PROFILES / "flins.json")


def blocks(name):
    return character_blocks(name, CHARACTERS[name]["weapon_class"], PROFILE["blocks"]["field"])


class ActionBlocksTests(unittest.TestCase):
    def test_catalog_options_use_available_actions_and_player_inputs(self):
        actions, params, _ = action_tables()
        for name in CHARACTERS:
            with self.subTest(name=name):
                options, support, drivers = blocks(name)
                self.assertTrue({"EQ", "QE", "E", "field", "extended", support, *drivers} <= options.keys())
                legal = {item["ability"] for item in actions[name] if not item["invalid"]}
                inputs = {(item["ability"], item["param"]) for item in params.get(name, [])}
                for lines in options.values():
                    self.assertTrue(all(lines))
                    sequences = re.findall(rf"\b{name} ([^;{{}}]+);", " ".join(lines))
                    self.assertTrue(sequences)
                    for sequence in sequences:
                        for token in sequence.split(", "):
                            action, _, arg = token.partition("[")
                            action = action.partition(":")[0]
                            self.assertIn(action, legal)
                            if arg:
                                param = arg.partition("=")[0]
                                self.assertIn((action, param), inputs)
                                if param == "duration":
                                    self.assertEqual((name, action), ("mitya", "charge"))
                                    self.assertGreaterEqual(int(arg.split("=")[1].rstrip("]")), 60)
                                else:
                                    self.assertIn(param, {"hold", "taps", "mount", "short_hold", "final"})

    def test_missing_parameter_or_field_drops_the_dependent_option(self):
        actions, params, fields = action_tables()
        with patch("action_blocks.action_tables", return_value=(actions, {}, {})):
            self.assertIn("E-plunge", blocks("kaedeharakazuha")[0])
            self.assertNotIn("hold-plunge", blocks("kaedeharakazuha")[0])
            self.assertNotIn("EQ-charge", blocks("neuvillette")[0])
        with patch("action_blocks.action_tables", return_value=({}, params, fields)):
            with self.assertRaisesRegex(ValueError, "basic action"):
                blocks("neuvillette")

    def test_driver_follows_supports_and_old_seed_picks_remain_available(self):
        space = PolicySpace(None, [2], True, NEUV)
        cfg = space.render(space.base, 1, 90, 1)
        self.assertLess(cfg.index("jean burst;"), cfg.index("neuvillette skill;"))
        self.assertIn(".neuvillette.droplets >= 3 { neuvillette charge; }", cfg)
        self.assertIn(".fischl.oz == 0", cfg)
        self.assertEqual(space.axes[2][0], "marechausseehunter")
        self.assertEqual(space.axes[3][0]["mains"][0], "hp%")
        self.assertTrue(any(space.render(space.base[:-1] + (r,), 1, 90, 1).count("neuvillette skill;") == 2
                            for r in space.anchors))
        old = "-".join(NEUV) + "/EQ/QE/E/field"
        [candidate] = investments.load_seeds(space, [dict(rotation=old, members={}, dps=1)], 1, True)
        self.assertEqual(space.axes[-1][candidate[-1]], old)
        self.assertNotIn("neuvillette charge;", space.render(candidate, 1, 90, 1))

    def test_flins_reuses_each_complete_cycle_even_with_reordered_team(self):
        space = PolicySpace(None, [3], True, FLINS[::-1])
        for key, order in PROFILE["rotations"].items():
            rotation = next(r for r in space.anchors if space.axes[-1][r].split("/")[0] == key)
            actual = space.profile["blocks"][space.axes[-1][rotation]]
            self.assertEqual(actual, [line for b in order for line in PROFILE["blocks"][b]])
        # Extra C1 actions disappear before deduplication at C0.
        first, third = space.anchors[:2]
        def render(cons, rotation):
            candidate = list(space.base)
            candidate[-1] = rotation
            candidate[12] = space.axes[12].index(cons)
            return space.render(tuple(candidate), 1, 90, 1)
        self.assertEqual(render(0, first), render(0, third))
        self.assertEqual(render(1, third).count("flins burst;"), 6)
        self.assertNotIn(".flins.cons", render(1, third))

    def test_state_and_sequence_requirements(self):
        for name, option, fragment in (
                ("kaedeharakazuha", "hold-plunge", ".kaedeharakazuha.skill.ready { kaedeharakazuha skill[hold=1], high_plunge; }"),
                ("hutao", "N2C-dash", ".hutao.cons > 0 || .stam"),
                ("sandrone", "rays", "sandrone skill, charge;"),
                ("zibai", "radiance", ".zibai.radiance >= 70"),
                ("kinich", "cannon", ".kinich.nightsoul.points >= 20"),
                ("mualani", "surf", ".mualani.momentum >= 3"),
                ("sethos", "aimed", ".sethos.status.sethos-burst == 0")):
            with self.subTest(name=name):
                self.assertIn(fragment, " ".join(blocks(name)[0][option]))
        for name in ("clorinde", "durin", "iansan", "nilou", "mualani"):
            self.assertNotIn("N1C", blocks(name)[0])
        for name in ("wanderer", "chasca", "ifa"):
            self.assertTrue(all(lines[-1].endswith(f"{{ {name} skill; }}") for lines in blocks(name)[0].values()))


class RotationBudgetTests(unittest.TestCase):
    def test_rotation_trials_are_unique_bounded_and_keep_gear(self):
        space = PolicySpace(None, [4], True, FLINS)
        other = (space.axes[0].index(1),) + space.base[1:]
        group = {space.base: (2, 2), other: (1, 1)}
        def trials(limit):
            return gold_range.rotation_trials(space, group, 2, limit, random.Random(9))
        self.assertEqual(trials(0), [])
        self.assertEqual([v[:-1] for v in trials(2)], [v[:-1] for v in group])
        choices = trials(200)
        self.assertEqual(trials(8), choices[:8])
        self.assertTrue(all(v[:-1] in (space.base[:-1], other[:-1]) for v in choices))
        configs = [space.render(v, 1, 90, 1) for v in [*group, *choices]]
        self.assertEqual(len(configs), len(set(configs)))

    def test_single_slot_comparisons_cover_sets_and_sheets_with_large_catalog(self):
        sp = PolicySpace(None, [2], True, NEUV)
        sp.include_weapon_catalog()
        expected = {pos: set(range(len(sp.axes[pos]))) for pos in range(16) if pos % 4 in (2, 3)}
        choices = gold_range.joint_neighbors(sp, [sp.base], 96, 4, random.Random(7))
        self.assertLessEqual(len(choices), 96)
        for pos, indices in expected.items():
            self.assertTrue(indices <= {v[pos] for v in [sp.base, *choices]
                                        if v[:pos] + v[pos+1:] == sp.base[:pos] + sp.base[pos+1:]})

    def test_partial_trials_resume_before_weapon_sweep_and_spend_its_allowance(self):
        def simulate(binary, directory, cfg, seconds, n, timeout):
            score = 100. + 10 * cfg.count("neuvillette charge;")
            return dict(mean=score, sd=0., seconds=seconds, iterations=n)

        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db, \
                ThreadPoolExecutor(1) as pool, patch("policy_search.simulate", simulate):
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            args = argparse.Namespace(out=Path(tmp), binary=None, workers=1, screen=2, select=4, verify=8,
                                      hours=24, width=1, rounds=1, near=1, finalists=1, investment_limit=8,
                                      seed=42, timeout=60, max_new_jobs=5, gold_range="2,2")
            def run():
                space = PolicySpace(None, [2], True, NEUV)
                space.include_weapon_catalog()
                gold_range.run(Search(space, args, db, pool), [])

            with self.assertRaises(Paused):
                run()
            partial = load(args.out / "report.json")
            self.assertNotIn("weaponScreen", partial)
            [batch] = partial["rotationScreen"]["2"]
            self.assertEqual((batch["scheduled"], batch["measured"], batch["invalid"]), (8, 1, 0))
            self.assertEqual((batch["before"], batch["after"]), (110., 120.))
            self.assertEqual(partial["exactGold"]["2"]["plans"][0]["mean"], 120.)
            configs = [row[0] for row in db.execute("SELECT config FROM jobs ORDER BY rowid")]
            self.assertEqual(len({c.split("while 1 {")[0].split("target")[1] for c in configs[::2]}), 1)
            self.assertEqual(len({c.split("while 1 {")[1] for c in configs[::2]}), 3)
            schedule, = db.execute("SELECT value FROM range_schedule WHERE key='work-2'").fetchone()
            args.max_new_jobs = 2000
            with patch("gold_range.screen_weapons", wraps=gold_range.screen_weapons) as sweep, \
                    patch("gold_range.joint_neighbors", wraps=gold_range.joint_neighbors) as tune, \
                    patch("gold_range.rotation_trials", wraps=gold_range.rotation_trials) as trials:
                run()
            self.assertEqual(sweep.call_args.args[2], json.loads(schedule)[1] - 8)
            opening, revisit = trials.call_args_list
            self.assertEqual((opening.args[3], revisit.args[3]), (8, 1))
            self.assertEqual(tune.call_args.args[2] + revisit.args[3], args.investment_limit)
            report = load(args.out / "report.json")
            self.assertTrue(report["complete"])
            self.assertEqual([b["measured"] for b in report["rotationScreen"]["2"]], [8, 1])
            self.assertEqual(report["weaponScreen"]["2"][0]["anchor"]["means"], [120, 120])
            self.assertEqual(report["exactGold"]["2"]["plans"][0]["mean"], 120.)


@unittest.skipUnless(os.environ.get("GCSIM_BINARY"), "set GCSIM_BINARY for real combat checks")
class CombatTests(unittest.TestCase):
    def test_repeated_swaps_and_special_hits(self):
        binary = Path(os.environ["GCSIM_BINARY"]).resolve()
        for name, hit in (("wanderer", "Windfavored"), ("kinich", "Scalespiker Cannon"),
                          ("neuvillette", "Equitable Judgment"), ("flins", "Thunderous Symphony"),
                          ("mualani", "Surging Bite"), ("sandrone", "Condensed Beam")):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                space = PolicySpace(None, [48], True, (name, "bennett", "xiangling", "xingqiu"))
                config = Path(tmp) / "input"
                result = Path(tmp) / "result"
                config.write_bytes(space.render(space.base, 3, 90, 1).encode())
                subprocess.run([binary, "-c", config, "-out", result], check=True, timeout=30, capture_output=True)
                stats = load(result)["statistics"]
                hits = stats["source_damage_instances"][0]["sources"]
                self.assertGreater(sum(v["mean"] for key, v in hits.items() if hit in key), 1)
                self.assertGreater(stats["character_actions"][0]["sources"]["swap"]["mean"], 2)
                self.assertLess(stats["failed_actions"][0]["swap_cd"]["mean"], 10)


if __name__ == "__main__":
    unittest.main()
