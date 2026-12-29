"""Fast invariants for scout generation, without invoking dpsbench."""
import math
import unittest
from unittest.mock import patch

from .campaign.live.party_gear import setup, build, budgets, pool_for, probes, script
from .campaign.live.party_kits import kits, assess, eligible
from .campaign.live.party_net import encode
from .campaign.live.party_reuse import config, splices
from .campaign.live.roster import ROLES, BY_KEY
from .campaign.live.rules import allocation, validate
from .campaign.live.duet import pack
from .campaign.live.builds import Pool


class TestPartyScout(unittest.TestCase):
    def setUp(self):
        registry = patch.dict(ROLES)
        registry.start()
        self.addCleanup(registry.stop)
        self.data = kits()
        self.catalog = setup(self.data)
        self.ids = eligible(self.data,'yanfei')

    def test_roster(self):
        self.assertEqual(len(self.data),140)
        self.assertEqual(math.comb(len(self.ids),3),95284)
        self.assertEqual(self.data['yanfei']['cost'],80)
        self.assertEqual(self.data['qingping']['polarity'],2)
        self.assertEqual(self.data['shenhe']['polarity'],2)
        self.assertEqual(self.data['chongyun']['polarity'],1)
        self.assertNotIn('xiao',self.ids)
        self.assertIn('ganyu',self.ids)
        self.assertIn('xingqiu',self.ids)

    def test_gates(self):
        def features(*a):
            return assess(self.data,('yanfei',*a))
        r=features('chevreuse','fischl','nicole')
        self.assertEqual(r['buff']['减抗'],3)
        self.assertFalse(r['rite'])
        mixed=features('chevreuse','fischl','yelan')
        self.assertNotIn('减抗',mixed['buff'])
        self.assertTrue(mixed['rite'])
        self.assertTrue(features('shenhe','xingqiu','bennett')['rite'])
        self.assertFalse(features('chongyun','xingqiu','bennett')['rite'])
        self.assertIn('水冰混合',features('pingmo','qingping','xingqiu')['paths'])
        self.assertNotIn('平伤',features('yunjin','xianyun','xingqiu')['buff'])
        m={k:i for i,k in enumerate(self.ids)}
        self.assertEqual(sorted(encode(features('pingmo','qingping','xingqiu'),m)),
                         sorted(encode(features('xingqiu','pingmo','qingping'),m)))

    def test_coverage_and_cost(self):
        for j in range(0,len(self.ids),3):
            pool=pool_for('+'.join(self.ids[j:j+3]),self.catalog)
            opts=budgets(tuple(pool.chars),4)
            for b in opts:
                p=build(pool,b)
                self.assertEqual(allocation(p,pool.team.names,self.catalog),b)
                validate(p,pool.team,self.catalog,4)
            for p in probes(pool):
                self.assertIn('duration=120',script(pool,p,4,1))
        for k,n in enumerate([35,35,21,7]):
            self.assertEqual(len(budgets((False,)+(True,)*k+(False,)*(3-k),4)),n)

    def test_transfer_removes_absent_actor(self):
        team=BY_KEY['lily']
        p=Pool(team,self.catalog).seed(4)
        p=pack(p,1,0,[7,29,7],0,0,5,0,3,0)
        pool=pool_for('alyosha+pingmo+xingqiu',self.catalog)
        inc=next(probes(pool))
        x,m,_=next(splices('unit',pool,[(team,p,'fixture')],inc))
        txt=config(pool,x,m,1)
        self.assertNotIn('nicole',txt)
        self.assertIn('delay(8)',txt)
        self.assertEqual(txt.count(' char lvl='),4)

    def test_canonical_keys(self):
        with self.assertRaises(ValueError):
            pool_for('yelan+pingmo+nicole',self.catalog)
        pool=pool_for('chevreuse+fischl+xilonen',self.catalog)
        text=script(pool,next(probes(pool)),4,1)
        self.assertIn('xilonen skill, attack:2;',text)
        self.assertIn('chevreuse skill[hold=1];',text)
