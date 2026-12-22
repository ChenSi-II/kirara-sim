"""Tiny run of the four-gold online ranker and control on fresh seeds."""
import importlib.util
import os
from pathlib import Path
from random import Random
import unittest
from unittest.mock import patch

from tools.dps.campaign.live import four_local as local
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.duet import pack
from tools.dps.campaign.live.engine import Bench
from tools.dps.campaign.live.four_gold import key_for
from tools.dps.campaign.live.four_online import Encoding,target
from tools.dps.campaign.live.options import spending
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rules import validate
from tools.dps.campaign.live.run import load_latest


class LocalSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog=read_catalog()
        cls.teams=[Pool(BY_KEY[k],catalog) for k in local.KEYS]

    def test_payment_cannot_move_between_characters_or_weapons(self):
        for pool in self.teams:
            p=pack(pool.seed(4),5,1,[0,7,8,9,10,11],14,6,1,3,4,2)
            bank=local.proposals(pool,p,[p],Random(2026))
            self.assertEqual(len({key_for(q,pool.team) for q,g in bank}),local.POOL)
            self.assertEqual({g for q,g in bank},
                             {'build','phrase','skill','support','mix','leader'})
            self.assertEqual(bank[0],(p,'leader'))
            for q,g in bank:
                validate(q,pool.team,pool.catalog,4)
                self.assertEqual(spending(pool,q),spending(pool,p))
            self.assertEqual({q.rotation[11] for q in local.followups(p)},set(range(22)))
            self.assertEqual({len(q.rotation) for q in local.motions(p)},{21,22,23})

    def test_shared_first_round_and_hard_budget(self):
        for pool in self.teams:
            p=pack(pool.seed(4),0,3,[3,2,1],0,0,2,0,3,0)
            data=[local.decisions(pool,None,p,[p],None,[],k,0,0) for k in local.STYLES]
            self.assertEqual(data[0],data[1])
            self.assertEqual(len(data[0][0]),192)
            self.assertEqual(local.COST,1408)
            self.assertEqual(local.promoted([[0,1,2],[1,3,2],[2,10,0],[3,4,1]],[0],2),[0,3])

    @unittest.skipUnless(os.getenv('KIRARA_BENCH') and Path('../basePanel.json').is_file() and
                         importlib.util.find_spec('numpy'),'requires preview sheets, CPU and simulator')
    def test_online_candidate_has_no_access_to_own_outcome(self):
        stats=load_latest(Path('../basePanel.json'))['panels']
        bench=Bench(os.environ['KIRARA_BENCH'])
        try:
            with patch.multiple(local,POOL=56,CUTOFFS=(24,10,4),SHARE=12,RUNS=(2,4,8)):
                for pool in self.teams:
                    p=pack(pool.seed(4),5,1,[0,7,8,9,10,11],14,6,1,3,4,2)
                    picks,sel=local.decisions(pool,stats,p,[p],None,[],'online',37,0)
                    first=local.play(bench,pool,p,picks,sel,37,0)
                    plans,parents=local.checked(pool,p,[p],first,37,0,'online')
                    ctx=Encoding(pool,stats,p,first['before'])
                    rows=first['race'][0]
                    hist=[([ctx.row(q) for q in plans],[target(s[1],rows[0][1]) for s in rows])]
                    before=first['after']
                    direct,meta=local.decisions(pool,stats,p,parents,before,[],'direct',37,1)
                    learned,choice=local.decisions(pool,stats,p,parents,before,hist,'online',37,1)
                    self.assertEqual(meta['digest'],choice['digest'])
                    self.assertEqual(direct[:12],learned[:12])
                    self.assertNotEqual(direct[12:],learned[12:])
                    self.assertEqual(choice['train'],24)
                    self.assertGreater(choice['width'],120)
                    actual=local.play(bench,pool,p,learned,choice,37,1)
                    local.checked(pool,p,parents,actual,37,1,'online')
                    choice['train']=48
                    with self.assertRaises(ValueError):
                        local.checked(pool,p,parents,actual,37,1,'online')
        finally:
            bench.close()

    def test_complete_factorial_is_paired_and_averages_order_effects(self):
        from tools.dps.campaign.live.four_explain import build,dimensions,fair
        left=self.teams[0].seed(4)
        right=pack(left.change(3,cons=4).change(1,cons=2),0,3,[3,2,1],0,0,2,0,3,0)
        dims=dimensions(left,right)
        self.assertEqual(dims,[1,3,4])
        self.assertEqual(build(left,right,dims,0),left)
        self.assertEqual(build(left,right,dims,7),right)
        self.assertEqual(build(left,right,dims,4).members,left.members)
        self.assertEqual(build(left,right,dims,1).rotation,left.rotation)
        effects=fair([[10.,20.],[12.,18.],[16.,23.],[26.,25.]])
        self.assertEqual(effects,[[6.,0.],[10.,5.]])
        with self.assertRaises(ValueError):
            fair([[10.,20.],[12.,18.],[16.,23.]])
