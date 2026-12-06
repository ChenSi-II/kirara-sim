"""Regression checks for composable rotations, weapon budgets and the local ranker."""
import argparse
import gzip
import json
import random
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import investments
import gold_range
from compare_spends import restore
from model import ROOT, load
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
        with closing(sqlite3.connect(":memory:")) as db, closing(sqlite3.connect(":memory:")) as warm:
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

    def test_lower_gold_merges_recover_archived_six_gold_winner(self):
        sp = self.space
        archive = ROOT / "reports/zibai-456-search-2026-12-06"
        openings = {c[:-1]+(r,) for c in sp.allocations for r in sp.anchors}
        scores = {}
        with gzip.open(archive/"candidates.jsonl.gz","rt") as fp:
            for line in fp:
                row = json.loads(line)
                c = tuple(row["candidate"])
                if row["gold"] in (3,4,5) and c in openings:
                    scores[c] = row["screenMeans"]
        parents = []
        for gold in (4,5):
            group = {c:v for c,v in scores.items() if sp.cost(c)==gold}
            parents.extend(investments.leaders(sp,group,3))
        candidates = investments.tier_proposals(sp,scores,parents,6,96,42)
        merged = {investments.investment(sp,c) for c in investments.merged_candidates(sp,parents,scores,6,96)}
        winner = load(archive/"report.json")["caps"]["6"]["balanced"]["replicates"][0]["candidate"]
        # The archived winner has dynamically registered gear. Compare its named investment.
        features = load(archive/"features.json")
        sp.include_weapon_catalog()
        win = investments.investment(sp,restore(sp,features,winner))
        self.assertEqual(len(merged),8)
        self.assertIn(win,merged)
        self.assertIn(win,{investments.investment(sp,c) for c in candidates})
        self.assertTrue(all(sp.cost(c)==6 for c in candidates))
        self.assertLessEqual(len(candidates),96)

    def test_seed_import_named_builds_and_history_only_prioritizes(self):
        sp = self.space
        raw = [{"members":{"zibai":{"cons":1}}, "dps":100},
               {"members":{"zibai":{"cons":1}}, "dps":90, "rotation":{"L":"five"}},
               {"members":{"linnea":{"cons":1}}, "dps":80}]
        seeds = investments.load_seeds(sp,raw,2)
        self.assertEqual(len(seeds),2)
        self.assertEqual(sp.axes[-1][seeds[0][-1]],sp.axes[-1][0])
        task = Search.__new__(Search)
        task.space = sp
        saved = [task.named_plan(c,(100.-i,99.-i)) for i,c in enumerate(seeds)]
        self.assertEqual(investments.load_seeds(sp,{"investmentSeeds":saved},2), seeds)
        self.assertEqual(investments.load_seeds(sp,{"selection":saved},2), seeds)
        with self.assertRaises(ValueError):
            investments.load_seeds(sp,[dict(raw[0],gold=3)],2)
        with self.assertRaises(ValueError):
            investments.load_seeds(sp,[dict(raw[0],dps=float("nan"))],2)
        # Measure from scratch. The lower-DPS imported plan now beats the original leader.
        task.args = argparse.Namespace(investment_limit=4,width=2,seed=42)
        task.scores = {}
        task.refinement_checks = []
        def screen(candidates,label):
            for c in candidates:
                task.scores[c] = (1+c[4],1+c[4])
        task.screen = screen
        task.screen_investments(seeds)
        self.assertGreater(sum(task.scores[seeds[1]]),sum(task.scores[seeds[0]]))
        self.assertNotIn("allocations",sp.__dict__)

    def test_partial_seed_from_related_team_maps_shared_investment(self):
        sp = PolicySpace(SPEC.with_name("zibai-xilonen.json"),[4,10],ranged=True)
        source = {
            "investmentSeeds": [{
                "gold": 4,
                "means": [300., 310.],
                "members": [
                    {"name": "zibai", "cons": 1},
                    {"name": "linnea", "cons": 0},
                    {"name": "columbina", "cons": 2},
                    {"name": "illuga", "cons": 6, "weapon": "prospectorsshovel", "refine": 1},
                ],
                "policy": {"entry": "C1-EQ", "missing_source_slot": "ignored"},
            }],
        }
        seeds = investments.load_seeds(sp, source, 3)
        self.assertEqual(len(seeds), 1)
        seed = seeds[0]
        self.assertEqual(sp.axes[0][seed[0]], 1)
        self.assertEqual(sp.axes[8][seed[8]], 2)
        self.assertEqual(sp.cost(seed), 7)
        # The source-only character is not copied into the target team and an
        # incompatible source policy value falls back to the target baseline.
        self.assertEqual(sp.axes[12][seed[12]], 0)
        self.assertEqual(sp.axes[13][seed[13]], ("favoniussword",5))
        self.assertEqual(seed[-1],sp.base[-1])

    def test_gold_range_parser_is_inclusive_and_bounded(self):
        for value, expected in (("0,0", [0]), ("3,6", [3,4,5,6]), ("47,48", [47,48])):
            self.assertEqual(gold_range.parse_range(value), expected)
        for value in ("48,0","1,49","3","1,2,3","a,8"):
            with self.assertRaises(ValueError):
                gold_range.parse_range(value)

    def test_exact_gold_distinct_c2_paths_and_joint_variants(self):
        import random
        sp = self.space
        pure = [sp.base[:p]+(sp.axes[p].index(2),)+sp.base[p+1:] for p in (0,4,8)]
        signature = {investments.investment(sp,c) for c in pure}
        # Gear duplicates of the top path must not hide either other character's C2.
        scores = {c:(100-i,101-i) for i,c in enumerate(pure)}
        scores[next(sp.policy_neighbors(pure[0]))] = (99.9,100.9)
        picked = gold_range.comparison_plans(sp,scores,1,signature)
        self.assertEqual(len(picked),3)
        self.assertEqual({investments.investment(sp,c) for c in picked},signature)
        variants = gold_range.joint_neighbors(sp,[pure[0]],32,2,random.Random(7))
        self.assertTrue(all(sp.cost(c)==5 for c in variants))
        self.assertTrue(any(c[-1]!=pure[0][-1] and c[:-1]!=pure[0][:-1] for c in variants))

    def test_budget_ceiling_retains_cheaper_winners_and_ranks_each_scenario(self):
        def tier(*scores):
            return dict(status="verified",plans=[dict(means=pair,mean=sum(pair)/2,meanSE=1) for pair in scores])
        exact = {"5":tier((100,100),(120,78)), "6":tier((91,107)), "7":tier((100,100)),
                 "8":dict(status="unreachable",plans=[]), "9":tier((103,107))}
        budgets = gold_range.budget_rankings(exact,[6,7,8,9],2)
        for cap in ("6","7","8"):
            w = budgets[cap]["leaders"]
            self.assertEqual((w["balanced"]["dps"],w["balanced"]["spentGold"]),(100,5))
            self.assertEqual((w["short"]["dps"],w["short"]["rankAtSpend"]),(120,2))
            self.assertEqual((w["long"]["dps"],w["long"]["spentGold"]),(107,6))
            self.assertEqual(budgets[cap]["status"],"verified")
        self.assertEqual(budgets["6"]["plans"][-1]["gapDps"],1)
        self.assertEqual(budgets["6"]["plans"][-1]["scenarioGaps"],[9,-7])
        self.assertEqual(budgets["9"]["leaders"]["balanced"]["dps"],105)

    def test_tight_high_gold_search_continues_equipped_weapon_before_catalog_swaps(self):
        sp = PolicySpace(SPEC.with_name("zibai-xilonen.json"),[32,48],ranged=True)
        sp.include_weapon_catalog()
        c = list(sp.base)
        for p in (0,4,8,12):
            c[p] = sp.axes[p].index(6)
        c[1] = sp.axes[1].index(("lightbearingmoonshard",3))
        parent = tuple(c)
        self.assertEqual(sp.cost(parent),31)
        for target in (32,48):
            [child] = investments.tier_proposals(sp,{parent:(100,100)},[parent],target,1,10,parent)
            self.assertEqual(sp.cost(child),target)
            self.assertEqual(sp.axes[1][child[1]],("lightbearingmoonshard",4 if target==32 else 5))
            self.assertEqual(child[-1],parent[-1])
            for p in range(16):
                if p%4!=1:
                    self.assertEqual(child[p],parent[p])

    def test_catalog_winners_outside_profile_combine_and_unlock_another_weapon(self):
        sp = PolicySpace(SPEC.with_name("zibai-xilonen.json"), [48], ranged=True)
        sp.include_weapon_catalog()
        base = list(sp.base)
        targets = []
        positions = investments.POSITIONS[1::2]
        for p in positions:
            same_cost = [i for i, price in enumerate(sp.prices[p]) if price == 5]
            base[p] = same_cost[0]
            listed = {w.split("@")[0] for w in sp.team[p//4]["weapons"]}
            targets.append(next(i for i in reversed(same_cost)
                                if sp.axes[p][i][0] not in listed and i != base[p]))
        base = tuple(base)
        task = Search.__new__(Search)
        task.space, task.args = sp, argparse.Namespace(width=1,screen=4)
        task.scores = {base:(100,100)}
        group = task.scores.copy()
        def measure(cs, stage, n):
            scores = {}
            for c in cs:
                self.assertEqual(sp.cost(c),sp.cost(base))
                self.assertTrue(all(c[p] == base[p] for p in range(len(c)) if p not in positions))
                a,b,_,d = [c[p] == i for p,i in zip(positions,targets)]
                # The last slot's weapon is harmful until the first slot changes.
                dps = 100 + 30*a + 20*b + (15 if a else -20)*d
                scores[c] = (dps,dps)
            return scores
        task.measure = measure
        records = []
        gold_range.screen_weapons(task,group,512,random.Random(42),records)
        best = max(group,key=group.get)
        self.assertEqual(group[best],(165,165))
        self.assertEqual(len(records),2)
        for record in records:
            for slot in record["slots"]:
                self.assertEqual(slot["measured"],slot["eligible"])
            self.assertGreater(record["combined"]["measured"],0)
            self.assertLessEqual(record["combined"]["measured"],16)

    def test_interrupted_weapon_screen_counts_only_completed_pairs_and_resumes(self):
        from run import Paused
        sp = self.space
        sp.include_weapon_catalog()
        args = argparse.Namespace(width=1,screen=4,workers=1,max_new_jobs=5,hours=1,
                                  gold_range="3,6",binary=None,out=None,timeout=60)
        def simulate(binary, directory, cfg, seconds, n, timeout):
            return dict(mean=100., seconds=seconds, iterations=n)
        with closing(sqlite3.connect(":memory:")) as db, ThreadPoolExecutor(1) as pool, \
                patch("policy_search.simulate",simulate):
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            def screen(records):
                task = Search(sp,args,db,pool)
                task.screen([sp.base],"baseline")
                gold_range.screen_weapons(task,task.scores.copy(),8,random.Random(42),records)
                return task.new_jobs
            partial = []
            with self.assertRaises(Paused):
                screen(partial)
            slots = partial[0]["slots"]
            self.assertEqual(sum(s["measured"]-1 for s in slots),1)
            self.assertTrue(all(s["measured"] < s["eligible"] for s in slots))
            args.max_new_jobs = 30
            resumed = []
            self.assertLessEqual(screen(resumed),2*(8+1)-5)
            self.assertTrue(all(s["measured"]>=2 for s in resumed[0]["slots"]))
            replay = []
            self.assertEqual(screen(replay),0)
            self.assertEqual(resumed,replay)

    def test_range_resume_keeps_provisional_golds_and_exports_independent_scores(self):
        from run import Paused
        def simulate(binary,directory,cfg,seconds,n,timeout):
            mean = 100 + cfg.count("cons=2") + seconds/100
            return dict(mean=mean,sd=2,seconds=seconds,iterations=n,warnings={})
        with tempfile.TemporaryDirectory() as directory, closing(sqlite3.connect(":memory:")) as db, \
                ThreadPoolExecutor(2) as pool, patch("policy_search.simulate",simulate):
            args = argparse.Namespace(out=Path(directory),binary=None,workers=2,screen=2,select=4,verify=8,
                                      hours=24,width=2,rounds=1,near=2,finalists=2,investment_limit=10,
                                      seed=42,timeout=60,max_new_jobs=2,gold_range="0,5")
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            def run():
                space = PolicySpace(SPEC,gold_range.parse_range(args.gold_range),ranged=True)
                gold_range.run(Search(space,args,db,pool),[])
            with self.assertRaises(Paused):
                run()
            report = load(args.out/"report.json")
            self.assertFalse(report["complete"])
            self.assertEqual(report["exactGold"]["3"]["status"],"screened")
            self.assertEqual(report["exactGold"]["0"]["status"],"unreachable")
            args.max_new_jobs = 500
            run()
            report = load(args.out/"report.json")
            self.assertTrue(report["complete"])
            self.assertTrue((args.out/"ranking.csv").exists())
            for gold in (3,4,5):
                entry = report["exactGold"][str(gold)]
                slots = report["weaponScreen"][str(gold)][0]["slots"]
                self.assertTrue(all(s["measured"] == s["eligible"] for s in slots))
                self.assertEqual((entry["status"],entry["iterationsPerScenario"]),("verified",8))
                self.assertTrue(all(plan["gold"]==gold for plan in entry["plans"]))
                self.assertTrue(all("gap95HalfWidth" in plan for plan in entry["plans"]))
                self.assertEqual(entry["plans"][0]["gapDps"],0)
            batches, = db.execute("SELECT COUNT(*) FROM jobs").fetchone()
            run()
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone(),(batches,))

    def test_pause_publishes_completed_weapon_improvement(self):
        from run import Paused
        sp = PolicySpace(SPEC,[3],ranged=True)
        sp.include_weapon_catalog()
        def simulate(binary,directory,cfg,seconds,n,timeout):
            score = 100. if cfg == sp.render(sp.base,n,seconds,int(seconds==90)) else 120.
            return dict(mean=score,sd=0,seconds=seconds,iterations=n)
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db, \
                ThreadPoolExecutor(1) as pool, patch("policy_search.simulate",simulate):
            args = argparse.Namespace(out=Path(tmp),binary=None,workers=1,screen=2,select=4,verify=8,
                                      hours=24,width=1,rounds=1,near=1,finalists=1,investment_limit=1,
                                      seed=42,timeout=60,max_new_jobs=5,gold_range="3,3")
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            with self.assertRaises(Paused):
                gold_range.run(Search(sp,args,db,pool),[])
            report = load(args.out/"report.json")
            self.assertFalse(report["complete"])
            self.assertEqual(report["budgetGold"]["3"]["leaders"]["balanced"]["dps"],120.)
            slots = report["weaponScreen"]["3"][0]["slots"]
            self.assertEqual(sum(slot["measured"]-1 for slot in slots),1)

    def test_illegal_rotation_is_excluded_and_cached(self):
        from policy_search import InvalidRotation
        sp = self.space
        good,bad = sp.base,next(sp.policy_neighbors(sp.base))
        excluded = sp.render(bad,2,90,1)
        def simulate(binary,directory,cfg,seconds,n,timeout):
            if cfg==excluded:
                raise InvalidRotation("need to use attack right before charge")
            return dict(mean=100,sd=2,seconds=seconds,iterations=n)
        with closing(sqlite3.connect(":memory:")) as db, ThreadPoolExecutor(2) as pool, \
                patch("policy_search.simulate",simulate):
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            args = argparse.Namespace(workers=2,hours=24,max_new_jobs=10,gold_range="3,4",
                                      screen=2,timeout=60,out=None,binary=None)
            task = Search(sp,args,db,pool)
            self.assertEqual(task.measure([good,bad],"screen",2),{good:(100,100)})
            resumed = Search(sp,args,db,pool)
            self.assertEqual(resumed.measure([good,bad],"screen",2),{good:(100,100)})
            self.assertEqual(resumed.new_jobs,0)

    def test_owned_purchases_and_duplicate_weapon_copies(self):
        spec = load(SPEC)
        spec["profile"] = str(SPEC.parent/spec["profile"])
        spec.pop("references")
        spec["owned"] = {"zibai":{"cons":1,"weapon":"lightbearingmoonshard","refine":1}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"spec.json"
            path.write_text(json.dumps(spec))
            sp = PolicySpace(path,[5,6,7])
        sp.include_weapon_catalog()
        self.assertEqual({w for w,_ in sp.axes[1]},{"lightbearingmoonshard"})
        self.assertEqual(min(sp.axes[0]),1)
        self.assertEqual(investments.load_seeds(sp,[{"members":{"zibai":{"cons":0}},"dps":100}],3),[])
        base = sp.base
        refine = base[:1]+(sp.axes[1].index(("lightbearingmoonshard",2)),)+base[2:]
        cons = (sp.axes[0].index(2),)+base[1:]
        union = investments.merge(sp,refine,cons)
        self.assertEqual(sp.cost(union),7)
        samples = investments.tier_proposals(sp,{base:(1,1),refine:(2,2),cons:(3,3)},[refine,cons],7,7,13)
        self.assertIn(union,samples)
        self.assertTrue(all(sp.cost(c)==7 for c in samples))
        self.assertEqual(len(samples),len(set(samples)))
        self.assertLessEqual(len(samples),7)
        a = self.space.base
        sword1,sword2 = [a[:1]+(i,)+a[2:] for i in (1,2)]
        self.assertIsNone(investments.merge(self.space,sword1,sword2))

    def test_refinements_use_real_endpoints_and_retest_budget_leaders(self):
        sp = PolicySpace(SPEC,[6,8])
        sp.include_weapon_catalog()
        def rank_build(r):
            i = sp.axes[1].index(("lightbearingmoonshard",r))
            return sp.base[:1]+(i,)+sp.base[2:]
        builds = [rank_build(r) for r in range(1,6)]
        one,two,three,four,five = builds
        task = Search.__new__(Search)
        task.space, task.scores, task.refinement_checks = sp, {}, []
        measured = {c:(100+10*i,200+10*i) for i,c in enumerate(builds)}
        measured[three] = (118,219)
        measured[sp.base] = (90,190)
        def screen(candidates,label):
            task.scores.update((c,measured[c]) for c in candidates)
        task.screen = screen
        task.screen_refinements([sp.base,*builds],"weapons")
        self.assertEqual(set(task.scores),{sp.base,one,three,five})
        self.assertEqual(task.scores[three],(118,219))
        report = task.refinement_checks[0]
        self.assertEqual((report["estimated"],report["checked"]),(3,1))
        self.assertEqual(report["results"][0]["predicted"],(120,220))
        # A different weapon, constellation or rotation can change the slope.
        other = (1,)+five[1:]
        direct, estimates = investments.refinement_anchors(sp,{one:(1,2),other:(5,6)},[three])
        self.assertEqual((direct,estimates),({three},{}))
        prior = {one:(1,2),two:(3,4)}
        direct, estimates = investments.refinement_anchors(sp,prior,[three])
        self.assertEqual((direct,estimates),(set(),{three:(one,two,2.)}))
        self.assertEqual(investments.refinement_anchors(sp,prior,[five]),({five},{}))

    def test_refinement_predictions_never_depend_on_other_predictions(self):
        sp = PolicySpace(SPEC,[12])
        sp.include_weapon_catalog()
        builds = []
        for r in (1,2,3):
            for s in (1,2,3):
                c = list(sp.base)
                c[1] = sp.axes[1].index(("lightbearingmoonshard",r))
                c[5] = sp.axes[5].index(("goldenfrostboundoath",s))
                builds.append(tuple(c))
        direct, estimates = investments.refinement_anchors(sp,{},builds)
        self.assertTrue(estimates)
        for low,high,_ in estimates.values():
            self.assertTrue({low,high} <= direct)


if __name__ == "__main__":
    unittest.main()
