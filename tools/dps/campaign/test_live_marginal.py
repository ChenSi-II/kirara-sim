"""Controlled unlocks keep the higher gold's actual gear and inputs."""
import unittest

from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.marginal import (changes_at_cap, derive, old_levels, old_rolls, valid_control)
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rules import Plan, render, valid_rolls


class UnlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = read_catalog()
        cls.team = BY_KEY['ink']
        cls.pool = Pool(cls.team,cls.catalog)

    def test_levels_allow_one_then_all(self):
        for g,count in [(8,1),(16,5)]:
            current = self.pool.seed(g)
            options = list(old_levels(current,g))
            self.assertEqual(len(options),count)
            for option in options:
                self.assertEqual(option.rotation,current.rotation)
                valid_control(option,current,self.team,g,self.catalog)
                with self.assertRaisesRegex(ValueError,'changed threshold inputs'):
                    valid_control(option._replace(rotation=()),current,self.team,g,self.catalog)
            with self.assertRaisesRegex(ValueError,'old level quota'):
                valid_control(current,current,self.team,g,self.catalog)

    def test_12_gold_retreat_preserves_piece_legality_and_main_stats(self):
        current = self.pool.seed(12)
        trimmed = []
        for b in current.members:
            all_options = list(old_rolls(b))
            self.assertEqual(len(set(all_options)),len(all_options))
            self.assertEqual(len({sum(dict(x).values()) for x in all_options}),1)
            for kind in all_options:
                self.assertTrue(valid_rolls(b.mains,kind,11))
                self.assertEqual(set(dict(kind)),set(dict(b.rolls)))
                self.assertTrue(all(n <= dict(b.rolls)[k] for k,n in kind))
            trimmed.append(b._replace(rolls=all_options[0]))
        capped = Plan(tuple(trimmed),current.rotation)
        valid_control(capped,current,self.team,12,self.catalog)
        self.assertTrue(all(sum(row['add'].values())<=4 for row in changes_at_cap(current,capped)))
        bad = capped.change(0, level=90 if capped.members[0].level==100 else 100)
        with self.assertRaises(ValueError):
            valid_control(bad,current,self.team,12,self.catalog)

    def test_pair_uses_validation_prefix_and_recomputes_total_uncertainty(self):
        def rec(g,values):
            p = self.pool.seed(g)
            d = dict(team=self.team.key, gold=g, phase=3, at=123, mean=sum(values)/len(values),
                     n=len(values), script=render(p,self.team,120,len(values)), scenes=[dict(seed=123)])
            return dict(detail=d, plan=p, values=[values])
        old=rec(7,[50,51,53,54])
        new=rec(8,[130,132,50,50])
        raw=dict(n=2, previous=[100,102], limited=[120,119],
                 capped=next(old_levels(new['plan'],8)), search={})
        x=derive(old,new,self.team,self.catalog,raw)
        self.assertEqual(x['total']['mean'],131)
        self.assertEqual(x['total']['from'],101)
        self.assertEqual(x['total']['delta'],30)
        self.assertEqual(x['total']['half'],0)
        self.assertEqual(x['unlocked']['delta'],11.5)
        self.assertEqual(x['other']['delta'],18.5)
        self.assertGreater(x['other']['half'],0)
        raw['limited'].pop()
        with self.assertRaisesRegex(ValueError,'control samples'):
            derive(old,new,self.team,self.catalog,raw)


if __name__ == '__main__':
    unittest.main()
