"""The additional A4 hit has its own critical calculation."""
import unittest

from tools.dps.campaign.live.crit_hits import split_groups


class ChargedBreakdown(unittest.TestCase):
    def setUp(self):
        self.direct = dict(kind="charged", source="Charge Attack", seals=4, hits=2, crits=2,
                           capped=2, vapes=1, damage=1200, critWeight=1200, rawRate=1224, excess=24)
        self.eye = dict(kind="charged", source="Blazing Eye (A4)", seals=-1, hits=2, crits=1,
                        capped=0, vapes=0, damage=240, critWeight=240, rawRate=192, excess=0)
        self.view = dict(hits=2, crits=2, vapes=1, full=2, damage=5, bonus=1, eye=2)

    def test_separate_a4(self):
        self.assertEqual(split_groups([self.eye, self.direct, dict(kind="skill")], self.view, 2),
                         [[4, 2, 2, 1, 2, 5., 1.02, .02], [-1, 2, 1, 0, 0, 1., .80, 0.]])

    def test_overlapping_missing_inconsistent(self):
        for bad in ([self.direct], [self.eye, self.eye, self.direct],
                    [self.eye, dict(self.direct, vapes=0)], [self.eye, dict(self.direct, seals=-1)]):
            with self.assertRaises(ValueError):
                split_groups(bad, self.view, 2)
