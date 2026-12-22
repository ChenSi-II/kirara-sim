"""Checks for merging independent on-device batches before validation."""
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.dps.campaign.live import handoff
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.engine import SEED_SPACE
from tools.dps.campaign.live.prescreen import read
from tools.dps.campaign.live.run import encode


class HandoffTests(unittest.TestCase):
    def setUp(self):
        data = tempfile.TemporaryDirectory()
        self.addCleanup(data.cleanup)
        self.root = Path(data.name)
        self.catalog = read_catalog()

    def source(self, key, name, first=0):
        pool = Pool(handoff.BY_KEY[key], self.catalog)
        rows = [dict(team=key, gold=g, meta=dict(version=name, samples=g+1),
                     options=[pool.seed(g)]) for g in range(pool.low+first,pool.high+1)]
        path = self.root/(name+'.gz')
        path.write_bytes(gzip.compress(encode(dict(engine='demo', seedSpace=SEED_SPACE,
                                                    version=name, items=rows))))
        return path

    def test_batch_inputs_and_search_versions_survive_handoff(self):
        a, b = self.source('ink','one'), self.source('verdict','two')
        keys = ['verdict','ink']
        gathered = handoff.collect([a,b], keys, 'demo', self.catalog)
        self.assertEqual(len(gathered), 60)
        self.assertEqual(next(iter(gathered)), ('verdict',2))
        destination = self.root/'all.gz'
        with patch('builtins.print'):
            handoff.combine(gathered,'demo',destination)
            handoff.combine(gathered,'demo',destination)
        self.assertEqual(read(destination)['versions'], ['one','two'])
        subset = handoff.collect([destination], ['ink'], 'demo', self.catalog)
        self.assertEqual(len(subset),27)
        self.assertEqual(gathered['ink',5], subset['ink',5])
        with self.assertRaisesRegex(ValueError,'overlapping'):
            handoff.collect([destination,a],keys,'demo',self.catalog)

    def test_incomplete_or_mixed_candidates_cannot_reach_a_selection(self):
        a = self.source('ink','one',1)
        with self.assertRaisesRegex(ValueError,'incomplete'):
            handoff.collect([a],['ink'],'demo',self.catalog)
        with self.assertRaisesRegex(ValueError,'candidate origin'):
            handoff.collect([a],['ink'],'another',self.catalog)
        row = read(a)
        row['items'][0]['meta']['version'] = 'foo'
        a.write_bytes(gzip.compress(encode(row)))
        with self.assertRaisesRegex(ValueError,'version'):
            handoff.collect([a],['ink'],'demo',self.catalog)


class ReviewInputTests(unittest.TestCase):
    def test_fingerprints_include_each_budget_and_ignore_unrelated_files(self):
        from tools.dps.campaign.live.challenge import check_source, fixed, stopped
        from tools.dps.campaign.live.search import STAGES
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = dict(duration=120, seedSpace=SEED_SPACE, engine='x', phases=[s._asdict() for s in STAGES])
            fixed(root/'manifest.json', data)
            fixed(root/'manifest.json', data)
            with self.assertRaisesRegex(ValueError, 'changed settings'):
                fixed(root/'manifest.json', dict(data, duration=60))
            catalog = read_catalog()
            with self.assertRaisesRegex(ValueError, 'missing checkpoint'):
                check_source(root, 'deep', ['ink'], catalog)
            (root/'ink').mkdir()
            p = Pool(handoff.BY_KEY['ink'], catalog)
            for g in range(p.low, p.high+1):
                (root/'ink'/f'{g:02d}-2.json.gz').write_bytes(str(g).encode())
            before = check_source(root, 'deep', ['ink'], catalog)
            self.assertFalse(stopped(root))
            (root/'pause').touch()
            self.assertTrue(stopped(root))
            self.assertEqual(before, check_source(root, 'deep', ['ink'], catalog))
            (root/'ink'/f'{p.low:02d}-2.json.gz').write_bytes(b'wrong')
            self.assertNotEqual(before, check_source(root, 'deep', ['ink'], catalog))


if __name__ == '__main__':
    unittest.main()
