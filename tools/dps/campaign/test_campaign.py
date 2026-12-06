import argparse
import gzip
import json
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from model import Space, load, witness
from run import Campaign, Paused, identity

HERE = Path(__file__).resolve().parent


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.profile = load(HERE / "profiles/zibai.json")
        self.space = Space(self.profile)

    def test_each_seed_has_a_physical_allocation(self):
        for name in ["zibai", "flins"]:
            space = Space(load(HERE / f"profiles/{name}.json"))
            for i, char in enumerate(space.team):
                for sheet, pieces in zip(char["artifacts"], space.proofs[i]):
                    totals = dict.fromkeys(sheet["rolls"], 0)
                    self.assertEqual(len(pieces), 5)
                    for piece in pieces:
                        lines = piece["substats"]
                        self.assertNotIn(piece["main"], lines)
                        self.assertEqual(len(lines), 4)
                        self.assertEqual(sum(lines.values()), 9)
                        self.assertTrue(all(1 <= v <= 6 for v in lines.values()))
                        for stat in totals:
                            totals[stat] += lines.get(stat, 0)
                    self.assertEqual(totals, sheet["rolls"])

    def test_invalid_aggregate_and_piece_budgets(self):
        for rolls in [dict(em=13, er=19), dict(cr=13, cd=12), dict(er=33), dict(er=2.5)]:
            with self.assertRaises(ValueError):
                witness(["em"] * 3, rolls)
        with self.assertRaises(ValueError):
            witness(["cd", "em", "em"], {})

    def test_gold_is_copies_and_standard_r1_is_free(self):
        self.profile["team"][0]["weapons"] += ["lightbearingmoonshard@2", "skywardblade"]
        space = Space(self.profile)
        self.assertEqual(space.cost(space.base), 3)
        self.assertEqual(space.cost((1, 1) + space.base[2:]), 5)
        self.assertEqual(space.cost((1, 4) + space.base[2:]), 6)
        self.assertEqual(space.cost((1, 5) + space.base[2:]), 4)
        self.assertTrue(all(space.cost(c) <= 6 for c in space.investments()))
        self.profile["team"][0]["weapons"] += ["skywardblade@2"]
        with self.assertRaises(ValueError):
            Space(self.profile)

    def test_disallow_wrong_weapon_and_four_star_artifact_set(self):
        for axis, value in [("weapons", "deathmatch"), ("sets", "instructor")]:
            profile = load(HERE / "profiles/zibai.json")
            profile["team"][0][axis] = [value]
            with self.assertRaises(ValueError):
                Space(profile)

    def test_rotation_priority_changes_checkpoint_identity(self):
        args = argparse.Namespace(binary=Path(sys.executable), preset="experiment")
        original = identity(args, self.profile)
        self.profile["rotations"] = dict(reversed(list(self.profile["rotations"].items())))
        self.assertNotEqual(original["profileSha256"], identity(args, self.profile)["profileSha256"])

    def test_redistribution_and_cheaper_winner(self):
        candidates = list(self.space.redistribute(self.space.base, 2))
        self.assertTrue(candidates)
        self.assertEqual(len(set(candidates)), len(candidates))
        self.assertTrue(all(self.space.cost(c) == 3 for c in candidates))
        original = self.space.build(self.space.base)["members"]
        for c in candidates:
            members = self.space.build(c)["members"]
            self.assertEqual(sum(x != y for x, y in zip(original, members)), 1)
            for m in members:
                self.assertEqual(sum(m["rolls"].values()), 32)
        task = Campaign(argparse.Namespace(preset="experiment"), None, self.space)
        expensive = (1,) + self.space.base[1:]
        leaders = task.shortlist({self.space.base: {"mean": 100}, expensive: {"mean": 95}}, 1)
        self.assertTrue(all(group == [self.space.base] for group in leaders.values()))

    def test_interrupted_batches_never_mix_or_double_count(self):
        # Stub only the external CLI. Use the real per-phase cache, transactions and limits.
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, summary TEXT, config TEXT, raw BLOB)")
            args = argparse.Namespace(preset="experiment", binary=Path(sys.executable), out=Path(tmp),
                                      max_new_jobs=1, hours=1, timeout=1)
            def engine(cmd, **kwargs):
                out = Path(cmd[cmd.index("--out") + 1])
                out.mkdir()
                if fail[0]:
                    return subprocess.CompletedProcess(cmd, 1, "", "failed")
                s = dict(iterations=100, durationSeconds=90, dpsCrossCheckPassed=True, meanDps=100,
                         statistics={"sd": 2, "q2": 101}, warnings={}, simulatorVersion="stub",
                         characters=[{"meanDps": 100, "failedActions": {
                             "insufficient_energy": {"mean": 0}, "insufficient_stamina": {"mean": 0}}}])
                (out / "summary.json").write_text(json.dumps(s))
                (out / "result.json").write_text("{}")
                return subprocess.CompletedProcess(cmd, 0, "", "")
            fail = [True]
            with patch("run.subprocess.run", side_effect=engine) as calls:
                task = Campaign(args, db, self.space)
                with self.assertRaises(ValueError):
                    task.run_job(self.space.base, "verify-a", 100)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 0)
                fail[0] = False
                a = task.run_job(self.space.base, "verify-a", 100)
                with self.assertRaises(Paused):
                    task.run_job(self.space.base, "verify-b", 100)
                resumed = Campaign(args, db, self.space)
                self.assertEqual(a["id"], resumed.run_job(self.space.base, "verify-a", 100)["id"])
                b = resumed.run_job(self.space.base, "verify-b", 100)
                self.assertNotEqual(a["id"], b["id"])
                self.assertEqual(calls.call_count, 3)
                for raw, in db.execute("SELECT raw FROM jobs"):
                    self.assertEqual(gzip.decompress(raw), b"{}")


if __name__ == "__main__":
    unittest.main()
