"""The substat pass may give the review candidates, never revised validation scores."""
from copy import deepcopy
import json
import unittest

from tools.dps.campaign.live import refit
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rules import Plan, validate
from tools.dps.campaign.live.run import encode


class RefitTests(unittest.TestCase):
    def setUp(self):
        self.catalog = read_catalog()
        self.pool = Pool(BY_KEY['ink'], self.catalog)
        self.g = 12
        self.base = self.pool.seed(self.g)
        self.mods = dict(rate=120, critDamage=240, critable=100, overflow=20)

    def test_substats_only_and_both_sides_of_crit(self):
        for name in ('frost', 'butterfly', 'appeal', 'crown', 'lotus'):
            pool = Pool(BY_KEY[name], self.catalog)
            for g in (pool.low, 8, 11, 12, 16, pool.high):
                base = pool.seed(g)
                for i, b in enumerate(base.members):
                    moves = list(refit.variants(b, g, self.mods))
                    self.assertEqual(len(set(moves)),len(moves))
                    for item in moves:
                        self.assertEqual(b, item._replace(rolls=b.rolls))
                        self.assertEqual(set(dict(item.rolls)),set(dict(b.rolls)))
                        self.assertEqual(sum(dict(item.rolls).values()),sum(dict(b.rolls).values()))
                        validate(base.change(i,rolls=item.rolls),pool.team,self.catalog,g)
        b=self.base.members[0]
        cr = dict(b.rolls)['cr']
        rates = [dict(x.rolls)['cr'] for x in refit.variants(b,self.g,self.mods)]
        self.assertTrue(min(rates)<cr<max(rates))

    def example(self):
        base=self.base
        scores={base:100}
        for i in (0,1):
            changed=next(refit.variants(base.members[i],self.g,self.mods))
            scores[base.change(i,rolls=changed.rolls)] = 104+i
        joint, = refit.candidates(base, scores)
        scores[joint]=115
        items=[['probe',4,[v],.5,1,p] for p,v in scores.items()]
        items.extend(['runoff',24,[scores[p]],.3,1,p] for p in refit.shortlist(base,scores))
        data=dict(phase=2,team='ink',version=refit.VERSION,gold=self.g,initial=base,trials=items,
                  samples=sum(row[1] for row in items))
        return joint,json.loads(encode(data))

    def test_missing_probe_and_wrong_gear_are_rejected(self):
        joint, data = self.example()
        options, totals = refit.check_item(self.pool,self.g,self.base,2,data)
        self.assertEqual(options[0],joint)
        self.assertEqual(totals['measured'],4)
        altered=deepcopy(data)
        altered['trials'][2][-1][0][1][3]='noblesseoblige'
        with self.assertRaises(ValueError):
            refit.check_item(self.pool,self.g,self.base,2,altered)
        bad=deepcopy(data)
        bad['trials'].pop(1)
        with self.assertRaisesRegex(ValueError, 'joint component'):
            refit.check_item(self.pool,self.g,self.base,2,bad)
        data['trials'][-1][1]=1024
        with self.assertRaisesRegex(ValueError,'runoff'):
            refit.check_item(self.pool,self.g,self.base,2,data)

    def test_handoff_includes_only_distinct_candidates_and_counts_samples_once(self):
        joint, data = self.example()
        options, totals = refit.check_item(self.pool,self.g,self.base,2,data)
        original=json.loads(encode(dict(team='ink',gold=12,options=[joint],
                                        meta=dict(version='seek',retained=1,samples=3000))))
        result=refit.augmented(original, options, totals)
        self.assertEqual(result,json.loads(encode(result)))
        self.assertEqual(len(result['options']),len(options))
        self.assertEqual(Plan.decode(result['options'][0]),joint)
        self.assertEqual(result['meta']['refit']['added'],len(options)-1)
        self.assertEqual(result['meta']['samples'],3000+data['samples'])
        self.assertNotIn('trials',result)
        self.assertEqual(original['meta']['samples'],3000)
        with self.assertRaisesRegex(ValueError,'already present'):
            refit.augmented(result,options,totals)


if __name__ == '__main__':
    unittest.main()
