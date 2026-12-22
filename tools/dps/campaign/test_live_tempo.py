"""Intervention attribution and joint input invariants."""
import unittest
from random import Random

from tools.dps.campaign.live.party_effects import FULL,attribute,weights,substitute
from tools.dps.campaign.live.rules import Build,Plan
from tools.dps.campaign.live.tempo_data import WINDOW,sample_indices
from tools.dps.campaign.live.tempo_features import clip_clock,labels,phrase
from tools.dps.campaign.live.tempo_net import CLOCK,WIDTH,MODES,architecture,forward,normalize,pairs


class TestEffects(unittest.TestCase):
    def test_marginal_average_splits_interaction(self):
        values=[[10.+2*(k&1)+4*(k>>4)+6*((k&3)==3)+seed for seed in range(6)]
                for k in range(FULL+1)]
        result=attribute(values)
        for i,x in enumerate((5,3,0,0,4)):
            self.assertAlmostEqual(sum(w for _,_,w in weights(i)),1.)
            for value in result[i]:
                self.assertAlmostEqual(value,x)
        with self.assertRaises(ValueError):
            attribute(values[:-1])

    def test_combinations_are_roll_only(self):
        b=Build(6,'w',5,'a',('em','pyro%','cr'),(('cr',8),),90)
        a=Plan((b,)*4,(1,2))
        c=Plan((b._replace(rolls=(('cd',8),)),)*4,(4,5))
        self.assertEqual(substitute(a,c,0),a)
        self.assertEqual(substitute(a,c,31),c)
        self.assertEqual(substitute(a,c,20),a._replace(rotation=c.rotation).change(2,rolls=(('cd',8),)))
        with self.assertRaises(ValueError):
            substitute(a,c.change(3,refine=1),31)


class TestTempo(unittest.TestCase):
    def test_no_candidate_scores_or_ranks_in_sampling(self):
        trial=dict(team='oracle',gold=12,curve=[[256*i,100] for i in range(1,33)])
        all_ids=set()
        for e in (9,17,25):
            origin=sample_indices(trial,dict(epoch=e))
            trial['curve']=[[n,0] for n,_ in trial['curve']]
            self.assertEqual(origin,sample_indices(trial,dict(epoch=e)))
            self.assertTrue(all((e-1)*256<=i<(e+7)*256 for i in origin))
            all_ids.update(origin)
        self.assertEqual(len(all_ids),3*WINDOW)
        with self.assertRaises(ValueError):
            sample_indices(trial,dict(epoch=1))

    def test_features_across_grammars(self):
        self.assertEqual(len(clip_clock(dict(n=8,inputs={},details={},wait={}))),CLOCK)
        for n in (6,14,18,26):
            self.assertEqual(len(labels((0,)*n)),70)
        self.assertEqual(phrase(7)[:3],(1,1,0))
        self.assertEqual(phrase(8)[:3],(2,0,1))
        with self.assertRaises(ValueError):
            phrase(-1)

    def test_training_pairs_dont_cross_parents_and_clock_is_switchable(self):
        import numpy as np
        import torch
        torch.set_num_threads(1)
        rng=np.random.default_rng(4)
        z=rng.normal(size=(128,WIDTH)).astype(np.float32)
        y=rng.normal(size=(WINDOW*4,6)).astype(np.float32)
        i,j=pairs(y,rng)
        self.assertTrue((i//WINDOW==j//WINDOW).all())
        self.assertTrue((i!=j).all())
        normalize(z)
        torch.manual_seed(11)
        net=architecture()
        weights={k:v.detach().numpy() for k,v in net.state_dict().items()}
        for m in MODES:
            timed=m=='timed'
            actual=forward(weights,z,timed)
            expected=net(torch.from_numpy(z),timed).detach().numpy()
            self.assertLess(np.abs(expected-actual).max(),2e-5)
            copy=z.copy()
            copy[:,-CLOCK:]=0
            self.assertEqual(np.allclose(actual,forward(weights,copy,timed)),not timed)
