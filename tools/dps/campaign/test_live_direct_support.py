"""Diagnostic direct benefits include nonlinear interactions only once."""
import unittest
from tools.dps.campaign.live.direct_support import averages


class SupportAttribution(unittest.TestCase):
    def test_per_seed_joint(self):
        values = {}
        for off in range(8):
            x = 1 - (off & 1)
            y = int(not off & 2)
            z = int(not off & 4)
            delta = x + 5*y + 3*z + 4*x*y + 6*x*y*z
            values[off] = [10+delta, 100+delta*2]
        for actual, expected in zip(averages(values), ([5, 10], [9, 18], [5, 10])):
            for v, w in zip(actual, expected):
                self.assertAlmostEqual(v, w)

    def test_unpaired(self):
        for data in [{i:[1, 2] for i in range(7)}, {i:[1]*(2+i) for i in range(8)}]:
            with self.assertRaises(ValueError):
                averages(data)
