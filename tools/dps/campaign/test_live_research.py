"""Verify the independent mobile action tables and partial diagnostic workflow."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.dps.campaign.live import recompare, research
from tools.dps.campaign.live.engine import SEED_SPACE
from tools.dps.campaign.live.export import digest, zip_write
from tools.dps.campaign.live.run import encode


class MobileStudyTests(unittest.TestCase):
    def test_action_rows_keep_the_full_triangle_and_name_order(self):
        labels = ['AZ']
        pairs = [[[30, 10]], [[20, 7], [-10, 2]]]
        actions = dict(n=128, reference=100, pairs=pairs, cases=[
            dict(name='2AZ', mean=130, delta=30, half=10),
            dict(name='AZ', mean=120, delta=20, half=7)])
        d = dict(team='ink', gold=8, members=[dict(cons=6)], actions=actions, trace={})
        row, count = research.lab_row(d, labels)
        self.assertEqual(labels, ['AZ', '2AZ'])
        self.assertEqual(row, ['ink', 8, 6, [1, 0], [100, 130, 120], pairs, None])
        self.assertEqual(count, 3)
        d['trace'] = dict(hutao=dict(enabled=False))
        self.assertIs(research.lab_row(d, labels)[0][-1], False)
        pairs[-1][-1][0] = 10
        with self.assertRaisesRegex(ValueError, 'inconsistent pair'):
            research.lab_row(d, labels)

    def test_only_current_phase_pairs_are_counted_in_the_lab(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'report.zip'
            with zipfile.ZipFile(path, 'w') as z:
                z.writestr('input_pairs.csv', ('阶段,手法\r\n120 秒建档,"A,Z"\r\n120 秒建档,B\r\n'
                                                '交叉复核,C\r\n').encode('utf-8-sig'))
            with zipfile.ZipFile(path) as z:
                prior = [dict(pairs=2), dict(pairs=0), dict(pairs=0)]
                self.assertEqual(research.stage_pairs(z, 3, 3, prior), 1)
                with self.assertRaisesRegex(ValueError, 'cumulative'):
                    research.stage_pairs(z, 3, 2, prior)
                with self.assertRaisesRegex(ValueError, 'invalid pair phase'):
                    research.stage_pairs(z, 2, 3, prior[:2])
                with self.assertRaisesRegex(ValueError, 'prior phase pairs'):
                    research.stage_pairs(z, 3, 3, [dict(pairs=1)] + prior[1:])
            with zipfile.ZipFile(path, 'w') as z:
                z.writestr('input_pairs.csv', '阶段\n120 秒建档\n'.encode())
            with zipfile.ZipFile(path) as z:
                self.assertEqual(research.stage_pairs(z, 1, 1, [dict(pairs=1)]), 0)

    def test_available_only_skips_missing_points_but_does_not_accept_corruption(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            args = SimpleNamespace(out=path/'out', target=path/'target', available_only=True,
                                   b=1, binary=None)
            with patch.object(recompare, 'Bench'), patch.object(recompare, 'load_pair') as read:
                self.assertFalse(recompare.lane(args, recompare.BY_KEY['ink']))
                read.assert_not_called()
                sample = path/'target'/'ink'/'08-1.json.gz'
                sample.parent.mkdir(parents=True)
                sample.write_bytes(b'error')
                read.side_effect = ValueError('bad checkpoint')
                with self.assertRaisesRegex(ValueError, 'bad checkpoint'):
                    recompare.lane(args, recompare.BY_KEY['ink'])

    def test_publication_checks_the_campaign_and_leaves_scores_untouched(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            web = root/'web'
            web.mkdir()
            path = root/'results.zip'
            source = dict(seedSpace=SEED_SPACE, engine='linux', begin=100)
            live = [dict(begin=100, total=1, meta=source, teams=[
                dict(id='ink',points=[[8, 100, None, None, 5, 1]])])]
            current = web/'kirara-120-c1-index.js'
            current.write_bytes(encode(live))
            lab = encode([dict(**source, phase=0, driver='yanfei', rows=[['ink', 8]])])
            stage = dict(phase=0, points=1, labs=[dict(driver='yanfei', points=1, sha=digest(lab))])
            header = dict(schema=1, **source, stages=[stage], studies=[])
            def make():
                with zipfile.ZipFile(path,'w') as z:
                    zip_write(z, research.INDEX, encode([header]))
                    zip_write(z, research.lab_name(0, 'yanfei'), lab)
                return digest(path.read_bytes())
            header['begin'] += 1
            with self.assertRaisesRegex(ValueError, 'live manifest mismatch'):
                research.install(web, path, make())
            self.assertEqual(list(web.iterdir()), [current])
            header['begin'] -= 1
            with patch('builtins.print'):
                research.install(web, path, make())
                research.install(web, path, make())
            self.assertEqual(json.loads((web/research.INDEX).read_bytes()), [header])
            self.assertEqual(current.read_bytes(), encode(live))
            header['stages'][0]['points'] += 1
            with self.assertRaisesRegex(ValueError, 'monotonic'):
                research.install(web, path, make())


if __name__ == '__main__':
    unittest.main()
