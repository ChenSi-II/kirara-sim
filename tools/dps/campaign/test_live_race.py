"""Progressive screen, cross-platform handoff and discovery heartbeat."""
import argparse
from collections import Counter
from copy import deepcopy
import gzip
import json
import os
from pathlib import Path
import tempfile
import unittest

from tools.dps.campaign.live.audit import audit_record
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.engine import Bench, Evaluator, SEED_SPACE, stable_seed
from tools.dps.campaign.live.prescreen import draft_point
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.run import activity, encode, supplementary
from tools.dps.campaign.live.search import import_choice, solve, STAGES


class TransferTests(unittest.TestCase):
    def test_private_fields_and_stale_workers_not_exposed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'oracle'
            path.mkdir()
            state = dict(team='oracle',gold=8,samples=1234,trials=220,stage='weave',
                         started=8,at=10,extra='internal')
            (path/'status.json').write_bytes(encode(state))
            pools = dict(oracle=Pool(BY_KEY['oracle'],read_catalog()))
            self.assertEqual(activity([path.parent], pools, 190), [])
            row, = activity([path.parent], pools, 12)
            self.assertEqual(row['step'],'weave')
            self.assertNotIn('extra',row)
            self.assertEqual(row['gold'],8)

    def test_new_teams_cannot_rewrite_an_existing_seed(self):
        pool = Pool(BY_KEY['oracle'], read_catalog())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'incoming.gz'
            row = ['oracle', 8, dict(plan=pool.seed(8), shortlist=[])]
            def load(rows, old=None):
                path.write_bytes(gzip.compress(encode(rows)))
                return supplementary(path, dict(oracle=pool), old or {})
            first = load([row])
            self.assertEqual(list(first),[('oracle',8)])
            with self.assertRaises(ValueError):
                load([row], first)
            with self.assertRaises(ValueError):
                load([row, row])
            row[2]['score'] = 1
            with self.assertRaises(ValueError):
                load([row])


@unittest.skipUnless(os.getenv('KIRARA_BENCH'),'requires the real engine')
class ProgressiveTests(unittest.TestCase):
    def test_checkpoint_replays_full_screen_and_disallows_pilot_as_result(self):
        pool = Pool(BY_KEY['gale'], read_catalog())
        b = Bench(os.environ['KIRARA_BENCH'])
        self.addCleanup(b.close)
        stage = STAGES[2]
        g = 7
        seed = dict(plan=pool.seed(g), shortlist=[])
        inputs = (pool, g, b, stage, seed, None, None)
        draft = json.loads(encode(draft_point(*inputs, None, 'host')))
        n = Counter(x[0] for x in draft['trials'])
        self.assertGreater(n['pilot'], n['screen'])
        self.assertGreater(n['screen'], n['select'])
        self.assertGreater(n['select'], 3)
        self.assertEqual(draft['search']['promoted'], n['screen'])
        recorded = []
        result = solve(*inputs, lambda *x: recorded.append(x), draft=draft)
        self.assertNotIn('pilot',[x[0] for x in recorded])
        audit_record(result, pool.team, g, 2, pool.catalog, True, b, 2)
        self.assertEqual(result['detail']['n'],512)
        self.assertEqual(result['detail']['scenes'][0]['seed'],
                         stable_seed(SEED_SPACE, 'gale', g, 'deep', 'verify', 120))
        wrong = deepcopy(draft)
        wrong['trials'][0][0] = 'select'
        ev = Evaluator(pool,g,b,'deep',lambda *_:None)
        with self.assertRaises(ValueError):
            import_choice(ev,stage,seed,None,None,None,wrong)

    def test_full_blind_review_of_new_driver_controls(self):
        pool = Pool(BY_KEY['cloudbell'], read_catalog())
        b = Bench(os.environ['KIRARA_BENCH'])
        self.addCleanup(b.close)
        g = pool.high
        start = dict(plan=pool.seed(g),shortlist=[])
        result = solve(pool,g,b,STAGES[3],start,None,None,lambda *_:None)
        audit_record(result, pool.team,g,3,pool.catalog,True,b,2)
        d = result['detail']
        self.assertEqual(d['n'],1024)
        self.assertEqual(d['invalid'],0)
        self.assertEqual(len(d['actions']['cases']),10)
        self.assertIn('rollProbes', d['search'])
        self.assertIn('Xiao: Feather',d['scenes'][0]['members'][0]['sources'])


if __name__ == '__main__':
    unittest.main()
