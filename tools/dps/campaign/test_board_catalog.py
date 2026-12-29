"""Check the public catalog against the editor defaults and campaign search."""
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

import board_catalog
from board_pool import BOARD, BoardSpace, defaults, legal_weapons, lineups
from model import load


class TestBoardCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = lineups()
        cls.builds = defaults(cls.groups)

    def test_only_published_rosters_and_legal_reference_equipment(self):
        presets = load(BOARD / "catalog.json")
        roster = {tuple(k.lower() for k in p["keys"]) for p in presets}
        self.assertEqual(len(roster), len(presets))
        self.assertTrue(roster <= {t for g in self.groups for t in g})
        for group in self.groups:
            self.assertEqual(len(roster.intersection(group)), min(2, len(group)))
        for p in presets:
            ref = p["reference"]
            self.assertTrue(legal_weapons(ref["weapons"]))
            self.assertLessEqual(ref["cycleStart"] + ref["cycleFrames"], 7200)
            self.assertIn(p["anchor"], ("skill","burst"))
            self.assertEqual(len(p["required"]),4)
            self.assertGreater(ref["cycleDamage"], 0)
            self.assertGreaterEqual(ref["noDrops"] + 1, ref["dps"] * .65)
            self.assertNotRegex(p["rotation"], r"\b(char|add|energy|target|options|active|particle)\b")
            for i, key in enumerate(p["keys"]):
                row = self.builds[key.lower()]
                self.assertEqual(key, row["key"])
                self.assertEqual(ref["cons"][i], row["cons"])
                self.assertIn(ref["weapons"][i], row["weapons"])
                self.assertIn(ref["sets"][i], row["sets"])
        self.assertFalse(legal_weapons(["thecatch", "thecatch", "ironsting", "rust"]))

    def test_search_edits_equipment_and_actions_only(self):
        class Bench:
            def __init__(self):
                self.configs = []

            def run(self, config, n, seed, goal):
                self.configs.append(config)
                return dict(n=n, mean=100, members=[dict(skills=2*n, bursts=n)] * 4)

        bench = Bench()
        stats = Counter()
        space = BoardSpace(self.groups[0][0], self.builds)
        self.assertTrue(board_catalog.finalists(bench, space, stats))
        self.assertGreater(stats["weapon_trials"], 0)
        self.assertGreater(stats["set_trials"], 0)
        self.assertGreater(len({c.split("while 1 {")[1] for c in bench.configs}), 1)
        fixed = {s for c in bench.configs for s in c.splitlines() if " char " in s or " add stats " in s}
        self.assertEqual(len(fixed), 8)
        self.assertIn("raidenshogun char lvl=90/90 cons=0 talent=9,9,9;", fixed)
        self.assertTrue(any("er=0.848480" in line for line in fixed))

    def test_one_real_window_matching_the_editor_combo(self):
        names = ("a", "b", "c", "d")
        moves = [dict(skill=1, burst=1, charge=2) for _ in names]
        first = dict(start=0, end=1200, moves=moves)
        partial = dict(start=3000, end=4200, moves=[*moves[:3], dict(skill=1, burst=0, charge=2)])
        late = dict(start=4800, end=6000, moves=moves)
        middle = dict(start=3100, end=4300, moves=moves)
        script = "\n".join(n + " burst;" for n in names)
        required, selected = board_catalog.complete_rotation(
            names, script, [{"cycles":[first, partial, middle, late]}])
        self.assertIs(selected,middle)
        self.assertEqual(required,moves)
        _, fallback = board_catalog.complete_rotation(names, script, [{"cycles":[first, partial]}])
        self.assertIs(fallback,first)

    def test_cli_has_no_roster_input(self):
        script = Path(board_catalog.__file__)
        for option in ("--box", "--team", "--roster", "--feedback"):
            result = subprocess.run([sys.executable, "-B", str(script), "--bench", "unused", option, "unused"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("unrecognized arguments", result.stderr)


if __name__ == "__main__":
    unittest.main()
