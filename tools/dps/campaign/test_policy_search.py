"""Regression checks for composable rotations, weapon budgets and the local ranker."""
import argparse
import json
import sqlite3
import unittest
from pathlib import Path

from compare_spends import restore
from policy_search import PolicySpace, Search, digest

SPEC = Path(__file__).resolve().parent / "profiles/zibai-456.json"


class PolicySearchTests(unittest.TestCase):
    def setUp(self):
        self.space = PolicySpace(SPEC)

    def test_reconstructs_incumbents_and_jointly_compiles_moves(self):
        space = self.space
        self.assertEqual({cap: space.cost(c) for cap,c in space.references.items()}, {4:4,5:5,6:6})
        base = space.references[5]
        policy = list(space.policies[base[-1]])
        for name, choice in (("order","LCI"), ("L","five"), ("entry","C1-EQ")):
            pos = space.slots.index(name)
            policy[pos] = space.options[pos].index(choice)
        candidate = base[:-1] + (space.register(tuple(policy)),)
        text = space.render(candidate,120,180,0).split("while 1 {")[1]
        self.assertLess(text.index("linnea skill[taps=5]"), text.index("columbina skill"))
        self.assertNotIn("if .zibai.cons", text)
        self.assertEqual(text.count("  zibai skill;\n"), 1)
        c1 = (1,) + candidate[1:]
        self.assertEqual(space.render(c1,120,180,0).count("  zibai skill;\n"), 2)
        self.assertEqual(space.cost(candidate),5)

    def test_catalog_sweep_charges_all_limited_copies(self):
        space = self.space
        space.include_weapon_catalog()
        for pos,base,refine,price in [(1,"lightbearingmoonshard",3,3),(1,"skywardblade",1,0),
                                      (5,"favoniuswarbow",5,0),(9,"nocturnescurtaincall",2,2)]:
            self.assertEqual(space.prices[pos][space.axes[pos].index((base,refine))], price)
        self.assertNotIn(("skywardblade",2),space.axes[1])
        self.assertNotIn(("harbingerofdawn",5),space.axes[1])
        self.assertNotIn(("deathmatch",5),space.axes[1])

    def test_combinations_use_actual_simulator_labels(self):
        space = self.space
        base = space.base
        change = lambda pos: base[:pos]+(1,)+base[pos+1:]
        one,two = change(2),change(6)
        pair = one[:6]+(1,)+one[7:]
        task = Search.__new__(Search)
        task.space = space
        task.scores = {base:(100.,110.),one:(105.,115.),two:(112.,113.)}
        task.parents = lambda width:[base]
        def measure(candidates, label):
            self.assertEqual(candidates,{pair})
            task.scores[pair] = (108.,120.)
        task.screen = measure
        task.combine_moves()
        self.assertEqual(task.predictions[0]["predicted"],(117.,118.))
        self.assertEqual(task.predictions[0]["measured"],(108.,120.))

    def test_cache_only_reuses_matching_config_and_phase(self):
        args = argparse.Namespace(screen=32,workers=1,max_new_jobs=0,hours=1)
        space = self.space
        with sqlite3.connect(":memory:") as db, sqlite3.connect(":memory:") as warm:
            for conn in (db,warm):
                conn.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, summary TEXT, config TEXT, raw BLOB)")
            for seconds,drops in ((90,1),(180,0)):
                cfg = space.render(space.base,32,seconds,drops)
                row = {"mean":float(seconds),"seconds":seconds,"iterations":32}
                warm.execute("INSERT INTO jobs VALUES (?,?,?,NULL)",("screen-"+digest(cfg.encode()),json.dumps(row),cfg))
            from run import Paused
            search = Search(space,args,db,None,warm)
            self.assertEqual(search.measure([space.base],"screen",32)[space.base],(90.,180.))
            with self.assertRaises(Paused):
                search.measure([space.base],"select",32)
            with self.assertRaises(Paused):
                search.measure([space.base],"screen",33)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],2)

    def test_dataset_recreates_dynamic_sheet_and_rotation(self):
        first = self.space
        first.include_weapon_catalog()
        with_new_sheet = next(first.redistribute(first.references[4], 2))
        candidate = next(first.policy_neighbors(with_new_sheet))
        features = json.loads(json.dumps({"gear":first.axes[:-1],"rotationIndices":first.policies}))
        other = PolicySpace(SPEC)
        other.include_weapon_catalog()
        reconstructed = restore(other, features, candidate)
        self.assertEqual(first.render(candidate,32,180,0),other.render(reconstructed,32,180,0))


if __name__ == "__main__":
    unittest.main()
