"""Reaction denominators, aura reversals, fixed-gear proposals and checkpoint replay."""
import argparse
import json
import os
import sqlite3
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import gold_range
import reaction_search
import reactions
from policy_search import PolicySpace, Search
from run import Paused


TEAM = ("hutao", "xingqiu", "yelan", "sucrose")
VAPE = "vaporize:hutao:pyro:Charge Attack"
SWIRL = "swirl:sucrose:hydro"


def hit(frame, actor="hutao", element="pyro", source="Charge Attack", **kwargs):
    return dict(dict(frame=frame, target=1, actor=actor, source=source, element=element,
                     damage=10, applied=True, onField=True), **kwargs)


def evaluate(goals, *runs, seconds=90, count=1):
    rows = [dict(seed=str(i), hits=events) for i, events in enumerate(runs)]
    return reactions.summarize(rows, len(rows), seconds, reactions.parse_goals(goals, TEAM, count))


class MetricTests(unittest.TestCase):
    def test_direction_after_icd_only_and_key_damage(self):
        opposite = lambda f, target=1: hit(f, "xingqiu", "hydro", "Raincutter", amp="vaporize", target=target)
        events = [opposite(1), hit(2, before=["hydro"], amp="vaporize", damage=40),
                  hit(3, applied=False), hit(4, damage=0), hit(5, source="Blood Blossom"),
                  opposite(6, 2), opposite(7), hit(8, before=["pyro"]),
                  hit(9), hit(10, before=["electro"]), opposite(11)]
        data = evaluate([VAPE], events)
        check, = data["checks"]
        self.assertEqual((check["hits"], check["applications"], check["successes"]), (5, 4, 1))
        self.assertEqual((check["rate"], check["hitRate"], check["amplifiedDamageShare"]), (.25, .2, .5))
        self.assertEqual(check["outcomes"], dict(success=1, noAura=1, ownAura=1, otherAura=1))
        self.assertEqual(check["oppositeBetweenByActor"], {"xingqiu": 1})
        self.assertEqual(check["nextAfterOpposite"], {"ownAura": 1})
        self.assertEqual((check["longestMisses"], check["successToOwnAura"]), (3, 1))
        self.assertEqual([h["frame"] for h in check["example"]["oppositeBetween"]], [2, 7, 8])

    def test_melt_opposite_direction_and_recovery(self):
        names = ("ganyu", "xiangling", "bennett", "zhongli")
        goals = reactions.parse_goals(reactions.automatic(names), names, 1)
        shots = [hit(1, "ganyu", "cryo", "Frostflake Arrow", amp="melt"),
                 hit(2, "xiangling", "pyro", "Pyronado", amp="melt"),
                 hit(3, "ganyu", "cryo", "Frostflake Arrow Bloom", amp="melt")]
        check, = reactions.summarize([dict(seed=42, hits=shots)], 1, 90, goals)["checks"]
        self.assertEqual((check["rate"], check["successToOwnAura"]), (1, 0))
        self.assertEqual(check["nextAfterOpposite"], {"success": 1})

    def test_swirl_distinct_applications_onfield_and_requested_element(self):
        def wind(frame, elements, **kw):
            return hit(frame, "sucrose", "anemo", "Wind", swirls=elements, **kw)
        events = [wind(1, ["electro", "hydro"], damage=0), wind(2, ["pyro"]),
                  wind(3, []), wind(4, ["hydro"], onField=False), wind(5, [], applied=False)]
        first, any_ele, onfield = evaluate([SWIRL, "swirl:sucrose:any", "swirl-onfield:sucrose:hydro"],
                                           events)["checks"]
        self.assertEqual(first["swirlElements"], dict(electro=1, hydro=2, pyro=1))
        self.assertEqual(first["outcomes"], dict(success=2, noSwirl=1, otherSwirl=1))
        self.assertEqual((first["rate"], any_ele["rate"], onfield["rate"]), (.5, .75, 1/3))
        self.assertEqual(first["onFieldSuccesses"], 1)

    def test_no_attempts_short_samples_and_lopsided_iterations(self):
        success = hit(1, amp="vaporize")
        missed = evaluate([VAPE], [])["checks"][0]
        self.assertIsNone(missed["rate"])
        self.assertEqual(missed["tooFewRuns"], 1)
        self.assertFalse(reactions.passes(evaluate([VAPE], [success], seconds=180), .8))
        # Four successful runs cannot hide a long failed run, or vice versa.
        pooled = evaluate([VAPE], *([[success]]*4 + [[hit(1)]*5]))
        self.assertEqual(pooled["passFraction"], .8)
        self.assertFalse(reactions.passes(pooled, .8))
        individual = evaluate([VAPE], [success]*40, [hit(1)])
        self.assertGreater(individual["checks"][0]["rate"], .9)
        self.assertFalse(reactions.passes(individual, .8))
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            reactions.summarize([], 1, 90, reactions.parse_goals([VAPE], TEAM))

    def test_goals_must_pass_together(self):
        ok = hit(1, amp="vaporize")
        swirl = hit(2, "sucrose", "anemo", "E", swirls=["hydro"])
        row = evaluate([VAPE, SWIRL], [ok], [swirl])
        self.assertEqual(row["passFraction"], 0)
        self.assertEqual([x["passFraction"] for x in row["checks"]], [.5, .5])

    def test_goal_selection_and_validation(self):
        self.assertEqual(reactions.automatic(TEAM[::-1]), [VAPE, "swirl:sucrose:any"])
        self.assertEqual(reactions.automatic(("hutao", "xingqiu", "ganyu", "zhongli")), [])
        self.assertEqual(reactions.automatic(("mualani", "xiangling", "bennett", "zhongli")),
                         ["vaporize:mualani:hydro:Sharky's Surging Bite"])
        self.assertEqual(reactions.parse_goals([VAPE+"@0.95"], TEAM)[0]["minimum"], .95)
        for bad in ("melt:hutao:hydro", "swirl:sucrose:geo", VAPE+"@0", VAPE+"@nan", "swirl:jean:any"):
            with self.assertRaises(ValueError):
                reactions.parse_goals([bad], TEAM)


class ReviewTests(unittest.TestCase):
    def test_reaction_leader_excludes_unverified_and_preserves_dps_ranking(self):
        def plan(dps, passes):
            return dict(mean=dps, means=[dps, dps], passesReactions=passes)
        exact = {"1": dict(status="verified", plans=[plan(90, False), plan(70, True)]),
                 "2": dict(status="verified", plans=[plan(100, False)]),
                 "3": dict(status="screened", plans=[plan(120, True)])}
        reviews = {"2": dict(alternative=dict(passes=True, meanDps=80, change="swap order",
                                               scripts=["90", "180"], scenarios=[dict(mean=81), dict(mean=79)]))}
        budgets = gold_range.budget_rankings(exact, [1, 2, 3], 1, reviews)
        self.assertEqual(budgets["1"]["reactionLeader"]["rankAtSpend"], 2)
        self.assertEqual(budgets["2"]["leaders"]["balanced"]["dps"], 100)
        self.assertEqual(budgets["2"]["reactionLeader"]["mean"], 80)
        self.assertEqual(budgets["3"]["reactionLeader"]["scripts"], ["90", "180"])

    def test_bounded_timing_and_order_search_does_not_modify_policy_space(self):
        sp = PolicySpace(None, [4], True, TEAM)
        policies = list(sp.policies)
        goals = reactions.parse_goals([VAPE, SWIRL], TEAM)
        original, variants = reaction_search.bodies(sp, sp.base, goals, 16)
        self.assertEqual(len(variants), 16)
        self.assertNotIn(original, variants)
        self.assertTrue(any("wait(6)" in s and ".element.t0.hydro" in s for s in variants))
        self.assertTrue(any("N2C-dash" in s for s in variants.values()))
        self.assertTrue(any(s.startswith("order ") for s in variants.values()))
        self.assertEqual(policies, sp.policies)
        self.assertIn(original, sp.render(sp.base, 1, 90, 1))

    def test_verify_both_lengths_and_resume_half_a_probe(self):
        sp = PolicySpace(None, [4], True, TEAM)
        goals = reactions.parse_goals([VAPE], TEAM)
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as db, \
                ThreadPoolExecutor(2) as pool:
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            args = argparse.Namespace(reaction_goals=goals, reaction_pass=.8, reaction_trials=8,
                                      workers=2, max_new_jobs=5, screen=2, select=6, hours=1,
                                      timeout=30, binary=None, out=Path(tmp))

            def simulate(binary, directory, cfg, seconds, n, timeout, goals):
                # A high DPS candidate passes in short fights only.
                success = "wait(6);" in cfg or seconds == 90
                events = [hit(1, amp="vaporize") if success else hit(1)] * 8
                rows = [dict(seed=i, hits=events) for i in range(n)]
                data = reactions.summarize(rows, n, seconds, goals)
                return dict(mean=80 if "wait(6);" in cfg else 100, sd=1, seconds=seconds, iterations=n,
                            reactions=data)

            def run():
                task = Search(sp, args, db, pool)
                return reaction_search.review(task, sp.base, "test", 30)

            with patch("policy_search.simulate", simulate):
                with self.assertRaises(Paused):
                    run()
                self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone(), (5,))
                args.max_new_jobs = 100
                data = run()
                self.assertEqual(data["status"], "alternative-passed")
                self.assertEqual(data["original"]["meanDps"], 100)
                self.assertEqual(data["alternative"]["meanDps"], 80)
                self.assertEqual(len(data["selection"]), 3)
                self.assertTrue(all((Path(tmp)/p).exists() for p in data["alternative"]["scripts"]))
                self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone(), (26,))
                args.max_new_jobs = 0
                self.assertEqual(run(), data)

    @unittest.skipUnless(os.environ.get("GCSIM_BINARY"), "set GCSIM_BINARY to check event totals")
    def test_trace_matches_engine_source_totals(self):
        binary = Path(os.environ["GCSIM_BINARY"]).resolve()
        help_text = subprocess.run([binary, "-h"], capture_output=True)
        if b"-reaction-trace " not in help_text.stderr + help_text.stdout:
            self.skipTest("rebuild gcsim for -reaction-trace")
        sp = PolicySpace(None, [4], True, TEAM)
        goals = reactions.parse_goals([VAPE, SWIRL], TEAM)
        with tempfile.TemporaryDirectory() as tmp:
            config, output, trace = [Path(tmp)/name for name in ("input", "result", "trace")]
            config.write_bytes(sp.render(sp.base, 12, 90, 1).encode())
            subprocess.run([binary, "-c", config, "-out", output, "-reaction-trace", trace],
                           capture_output=True, check=True, timeout=30)
            stats = json.loads(output.read_bytes())["statistics"]
            vape, swirl = reactions.read_trace(trace, 12, 90, goals)["checks"]
            hits = stats["source_damage_instances"][0]["sources"]
            self.assertGreater(vape["applications"], 0)
            self.assertAlmostEqual(vape["successes"]/12, hits["Charge Attack (vaporize)"]["mean"])
            self.assertAlmostEqual(vape["hits"]/12, sum(x["mean"] for s, x in hits.items()
                                                       if s.startswith("Charge Attack")))
            by_element = stats["source_reactions"][3]["sources"]
            self.assertGreater(swirl["applications"], 0)
            self.assertAlmostEqual(swirl["successes"]/12, by_element["swirl-hydro"]["mean"])


if __name__ == "__main__":
    unittest.main()
