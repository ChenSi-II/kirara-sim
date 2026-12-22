"""Tests for optional action ranking and its locked-budget control."""
import copy
import importlib.util
import unittest
from random import Random
from types import SimpleNamespace

from tools.dps.campaign.live import guide, ranker
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.evolve import random_child
from tools.dps.campaign.live.roster import TEAMS, BY_KEY
from tools.dps.campaign.live.rules import validate


class RankingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = read_catalog()

    def test_only_screen_scores_enter_fixed_gear_training(self):
        p=Pool(BY_KEY['butterfly'],self.c)
        base=p.seed(4)
        rng=Random(0)
        rotations=[random_child(p,base,rng).rotation for _ in range(8)]
        src=dict(members=[base.members],rotations=rotations,
                 trials=[['weave',2,[100+i],.2,.9,[0,i]] for i in range(6)]
                        +[['race',9,[999],.1,.9,[0,6]],['verify',1024,[888],0,.9,[0,7]]])
        (members,rows),=ranker.groups(src)
        self.assertEqual(members,base.members)
        self.assertEqual([v for r,v in rows],list(range(100,106)))
        self.assertTrue(ranker.holdout(p,4))
        self.assertFalse(ranker.holdout(p,8))
        self.assertTrue(ranker.holdout(p,9))

    def test_all_drivers_produce_legal_distinct_inputs_without_changing_gear(self):
        for team in TEAMS:
            with self.subTest(key=team.key):
                pool=Pool(team,self.c)
                seed=pool.seed(pool.high)
                plans=guide.population(pool,pool.high,seed,[seed],24,Random(4))
                self.assertEqual(len(set(plans)),24)
                for p in plans:
                    self.assertEqual(p.members,seed.members)
                    validate(p,team,self.c,pool.high)

    @unittest.skipUnless(importlib.util.find_spec('numpy'),'optional ranking features')
    def test_one_hot_features_cover_all_driver_and_weapon_domains(self):
        for team in TEAMS:
            pool=Pool(team,self.c)
            f=ranker.Features(pool)
            plan=pool.seed(pool.low)
            rotations=[random_child(pool,plan,Random(i)).rotation for i in range(12)]
            x=f.batch(plan.members,rotations)
            self.assertEqual(x.shape,(12,f.width))
            self.assertTrue((x[:,:sum(f.dims)].sum(axis=1)==len(f.dims)).all())
            self.assertTrue((x[:,sum(f.dims):]==x[0,sum(f.dims):]).all())

    def test_replay_must_recover_both_screen_winners(self):
        class Fake:
            calls=0
            def run(self,config,n,seed,goal,detail):
                self.calls+=1
                return dict(mean=self.calls,eligible=1)
        def scores(members,rotations):
            return list(range(len(rotations)))
        pool=Pool(BY_KEY['verdict'],self.c)
        args=SimpleNamespace(parents=1,width=4,size=32)
        raw=dict(options=[pool.seed(5)])
        meta=dict(sha256='abc')
        result=guide.study(pool,5,raw,None,Fake(),scores,meta,args)
        picked,counts,comparisons=guide.check(pool,5,raw,None,result,meta,args)
        self.assertEqual(len(comparisons),1)
        self.assertTrue(picked)
        self.assertEqual(counts['samples'],counts['measured']*3+(counts['raced']+1)*24)
        bad=copy.deepcopy(result)
        bad['groups'][0]['best'][0]=bad['groups'][0]['arms'][0][0]
        with self.assertRaisesRegex(ValueError,'after lock'):
            guide.check(pool,5,raw,None,bad,meta,args)
        result['seeds'][1]+=1
        with self.assertRaisesRegex(ValueError,'identity'):
            guide.check(pool,5,raw,None,result,meta,args)

    def test_equal_effort_and_incumbent_are_distinct_comparisons(self):
        data=guide.stats([(100,85,98),(99,99,101),(102,100,102)])
        self.assertEqual((data['pairs'],data['wins'],data['ties']),(3,2,1))
        self.assertEqual((data['overParent'],data['overParentByOne']),(1,1))
        self.assertEqual(data['medianVsParent'],0)
