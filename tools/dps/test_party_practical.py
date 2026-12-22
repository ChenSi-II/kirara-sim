"""Small structural tests only. No combat simulation or network training."""
import json
import unittest
from unittest.mock import patch

from .campaign.live.duet import pack
from .campaign.live.party_challenge import reorder, validate
from .campaign.live.party_gear import setup, pool_for, budgets, build
from .campaign.live.party_kits import kits
from .campaign.live.party_practical import adjust, cost, remove_one, swatches
from .campaign.live.party_practical_report import replay
from .campaign.live.party_refine import fingerprint
from .campaign.live.party_scale import PAIRS, EXTRA, team_pool
from .campaign.live.party_strings import compile_plan
from .campaign.live.roster import ROLES


class PracticalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        registry=patch.dict(ROLES)
        registry.start()
        cls.addClassCleanup(registry.stop)
        cls.c=setup(kits())

    def test_exhaustive_prices(self):
        count=0
        for k in PAIRS+EXTRA:
            pool=team_pool(k,self.c)
            choices=budgets(tuple(pool.chars),4)
            start=build(pool,choices[0])
            count+=len(choices)
            for b in choices:
                p=adjust(pool,start,b)
                self.assertEqual(cost(pool,p),b)
                self.assertEqual(p.rotation,start.rotation)
                self.assertTrue(compile_plan(pool,p,1))
                tested=[]
                for q,axis in remove_one(pool,p):
                    tested.append(axis)
                    self.assertEqual(q.rotation,p.rotation)
                    self.assertEqual([v.mains for v in p.members],[v.mains for v in q.members])
                    self.assertEqual([v.rolls for v in p.members],[v.rolls for v in q.members])
                    self.assertEqual([a-z for a,z in zip(b,cost(pool,q))],[int(axis==i) for i in range(8)])
                    self.assertTrue(compile_plan(pool,q,1,gold=3))
                self.assertTrue(tested)
        self.assertEqual(count,252)

    def test_preserve_rotation_across_canonical_order(self):
        pool=team_pool('lily',self.c)
        sorted_pool=pool_for('+'.join(sorted(pool.team.names[1:])),self.c)
        for mask in range(8):
            x=pack(pool.seed(4),1,3,[1,7,14,29],9,3,4,1,4,0)
            p=x._replace(rotation=(*x.rotation[:13],mask,*x.rotation[14:]))
            q=reorder(sorted_pool,p,pool)
            self.assertEqual(p,reorder(pool,q,sorted_pool))
            self.assertEqual(compile_plan(pool,p,1).split('active ')[1],
                             compile_plan(sorted_pool,q,1).split('active ')[1])

    def test_tier_matched_swaps_keep_all_artifacts(self):
        pool=team_pool('oracle',self.c)
        prices=budgets(tuple(pool.chars),4)
        catalog={str(j):dict(plan=build(pool,b)) for j,b in enumerate(prices)}
        checked={'free':set(),'paid':set()}
        for tier,h,p in swatches(pool,list(catalog),catalog):
            initial=catalog[h]['plan']
            self.assertEqual(p.members[1:],initial.members[1:])
            self.assertEqual(p.members[0][3:],initial.members[0][3:])
            self.assertEqual(p.rotation,initial.rotation)
            self.assertEqual(cost(pool,p),cost(pool,initial))
            self.assertEqual(tier,'paid' if cost(pool,p)[1] else 'free')
            checked[tier].add(p.members[0].weapon)
        self.assertEqual(checked['free'],set(pool.free[0]))
        self.assertEqual(checked['paid'],set(pool.paid[0]))
        self.assertIn('surfsup',checked['paid'])

    def test_protected_halving_and_falsified_trace(self):
        pool=team_pool('oracle',self.c)
        plans=[build(pool,b) for b in budgets(tuple(pool.chars),4)[:3]]
        a,b,c=[fingerprint(pool,p) for p in plans]
        drivers=dict(zip((a,b,c),(p.members[0].weapon for p in plans)))
        row=dict(offers=[[p,'input'] for p in plans],drivers=drivers,tags={'input':3},keep=[c],
                 weapons=sorted(set(drivers.values())),race=[[[a,3],[b,2],[c,1]],[[c,2],[a,1]]])
        winner=replay(pool,row,[(3,3),(2,24)],[c])[0]
        self.assertEqual(winner,(plans[2],2))
        with self.assertRaises(ValueError):
            replay(pool,row,[(3,3),(2,24)],[a])
        row['race'][1][0][0]=b
        with self.assertRaises(ValueError):
            replay(pool,row,[(3,3),(2,24)],[c])

    def test_score_cannot_be_smuggled_into_input(self):
        k='lily'
        pool=team_pool(k,self.c)
        p=pool.seed(4)
        row=dict(id='start-1',plan=p,digest=fingerprint(pool,p),dps=200000)
        with self.assertRaisesRegex(ValueError,'non-blind entry'):
            validate(k,json.loads(json.dumps([row])),self.c,'bench')


if __name__=='__main__':
    unittest.main()
