import unittest
from tools.dps.campaign.live.ladder_effects import corners, decompose, summarize
from tools.dps.campaign.live.rules import Plan


class TestCross(unittest.TestCase):
    def test_gear_first_axis_and_moves_second_axis(self):
        a, b = Plan((1,), (11,)), Plan((2,), (22,))
        self.assertEqual(corners(a,b), [a, Plan((1,), (22,)), Plan((2,), (11,)), b])
        cells = ([80,120], [86,126], [90,130], [102,142])
        v = decompose(*cells)
        self.assertEqual(v['total'], [22,0,.22,'up'])
        self.assertEqual(v['gearOnly'][0], 10)
        self.assertEqual(v['movesOnly'][0], 6)
        self.assertEqual(v['interaction'][0], 6)
        self.assertEqual(v['gear'][0], 13)
        self.assertEqual(v['moves'][0], 9)
        self.assertEqual(v['gearLast'][0], 16)
        self.assertEqual(v['movesLast'][0], 12)
        w = decompose(*reversed(cells))
        self.assertEqual(w['gear'][0], -13)
        self.assertEqual(w['moves'][0], -9)
        self.assertEqual(w['interaction'][0], 6)

    def test_intervals_use_paired_values(self):
        x, y = [99,101,90,110], [100,100,89,111]
        v = decompose(x,y,x,y)
        self.assertEqual(v['gear'],[0,0,0,'same'])
        self.assertEqual(v['moves'],v['total'])
        self.assertAlmostEqual(v['moves'][1],1.132,places=3)
        self.assertEqual(v['moves'][3],'uncertain')
        self.assertEqual(v['interaction'][3],'same')
        p = {'tests': {'guided-original': {'stats': v}}}
        report = summarize([p,p])
        self.assertEqual(set(report),{'guided-original'})
        self.assertEqual(report['guided-original']['moves']['uncertain'],2)
        for bad in ([], x[:-1], x+[77], [0]*4, [float('nan')]*4):
            with self.assertRaises((ValueError, AssertionError, RuntimeError)):
                decompose(x,y,x,bad)
