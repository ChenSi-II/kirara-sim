"""A learned ordering must stand on fresh, matched simulations."""
import unittest

from tools.dps.campaign.live import rank_check as rc
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.roster import BY_KEY


class PolicyTest(unittest.TestCase):
    def test_matched_noise_and_interval(self):
        parent = [10, 20, 30, 40]
        win = [11, 21, 31, 41]
        stats = rc.comparison(win, parent)
        self.assertEqual(stats, dict(delta=1, half=0, relative=.04))
        rows = rc.describe([[parent, parent, win, parent], [win, parent, parent, parent]])
        pair = rows['guided_base']
        self.assertEqual((pair['up'], pair['down'], pair['uncertain']), (1, 1, 0))
        self.assertEqual(rows['guided_uniform']['ties'], 1)
        with self.assertRaises(ValueError):
            rc.comparison(win, parent[:-1])

    def test_identical_scripts_share_measurements(self):
        pool = Pool(BY_KEY['butterfly'], read_catalog())
        origin = pool.seed(pool.low)
        item = rc.trials(pool.team.key, pool.low, 0, [origin]*4)
        self.assertEqual(item['index'], [0, 0, 0, 0])
        self.assertEqual(len(item['configs']), 1)
        self.assertNotEqual(item['seed'], rc.trials(pool.team.key, pool.low, 1, [origin]*4)['seed'])
        dps = [45.]*rc.N
        self.assertEqual(rc.validate_rows(item, [dps]), [dps]*4)
        for corrupt in ([dps, dps], [dps[1:]], [[float("nan")]*rc.N], []):
            with self.assertRaises(ValueError):
                rc.validate_rows(item, corrupt)

    def test_training_budgets_are_rejected(self):
        pool = Pool(BY_KEY['ink'], read_catalog())
        with self.assertRaisesRegex(ValueError, 'training budget'):
            rc.reconstruct(pool, pool.low+1, {'hold': True}, {}, None, {}, {})
