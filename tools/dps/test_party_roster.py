"""Roster choice tests use only catalog metadata and synthetic measurements."""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import unittest
from unittest.mock import patch

from .test_party_value import Stub
from .campaign.live import party_value_swap as swap
from .campaign.live import party_value_swap_run as flow
from .campaign.live import party_value_swap_report as audit
from .campaign.live.party_deep import read
from .campaign.live.party_gear import setup,build,budgets,pool_for
from .campaign.live.party_value import sweep
from .campaign.live.party_value_policy import checksum
from .campaign.live.party_kits import kits
from .campaign.live.party_strings import compile_plan
from .campaign.live.party_value_buy import purchases
from .campaign.live.party_value_roster import (Wallet,assign,layouts,placement,
    prices,purchase,signature,wallet)
from .campaign.live.party_value_search import wide_pool
from .campaign.live.roster import ROLES


class RosterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        table=patch.dict(ROLES)
        table.start()
        cls.addClassCleanup(table.stop)
        cls.data=kits()
        cls.c=setup(cls.data)
        cls.keys=['bennett+nicole+thoma','ganyu+nicole+shenhe','nicole+pingmo+xingqiu',
                  'fischl+nicole+yelan','nicole+sucrose+thoma']
        cls.pools={k:wide_pool(k,cls.c) for k in cls.keys}

    def test_one_purchase_contains_all_fixed_choices(self):
        for k in self.keys:
            pool=self.pools[k]
            for g in (3,4):
                bs=budgets(tuple(pool.chars),g)
                for b in dict.fromkeys([bs[0],bs[len(bs)//2],bs[-1]]):
                    p=build(pool,b)
                    start=placement(pool,p)
                    own=wallet(k,start)
                    self.assertEqual(own.cost,g)
                    self.assertIn(start,list(layouts(own,k,b,pool)))
                    candidates={t for cost in prices(own,k,g+1,self.c) for t in layouts(own,k,cost,pool)}
                    self.assertLessEqual({placement(pool,q) for q in purchases(pool,p)},candidates)
                    for t in sorted(candidates)[::9]:
                        q=assign(pool,p,t)
                        compile_plan(pool,q,1,g+1)
                        self.assertTrue(purchase(own,wallet(k,t)))
                        self.assertEqual(t,placement(pool,q))

    def test_character_and_weapon_identity(self):
        x=Wallet((('nicole',1),('pingmo',1)),(('staffofhoma',1),))
        self.assertFalse(prices(x,'fischl+nicole+yelan',4,self.c))
        self.assertFalse(prices(x,'nicole+pingmo+yelan',3,self.c))
        key='ganyu+nicole+pingmo'
        b,=prices(x,key,4,self.c)
        item,=layouts(x,key,b,wide_pool(key,self.c))
        self.assertEqual(purchase(x,wallet(key,item)),('join','ganyu',1))
        self.assertEqual(purchase(wallet(key,item),Wallet(
            (('ganyu',2),('nicole',1),('pingmo',1)),x.weapons)),('cons','ganyu',2))
        for changed in (Wallet(x.units,(('aquasimulacra',2),)),
                        Wallet((('nicole',2),('yelan',1)),x.weapons),
                        Wallet((('nicole',2),('pingmo',1)),(('aquasimulacra',1),))):
            with self.assertRaises(ValueError):
                purchase(x,changed)

    def test_duplicate_weapons_cannot_merge(self):
        k='nicole+sucrose+thoma'
        pool=self.pools[k]
        paid=pool.paid[0][0]
        x=Wallet((('nicole',1),),((paid,1),(paid,1)))
        b=prices(x,k,3,self.c)
        self.assertEqual(len(b),3)
        self.assertTrue(all(max(a[1::2])==1 for a in b))
        self.assertTrue(prices(x,'bennett+nicole+thoma',3,self.c))
        self.assertFalse(prices(x,'ganyu+nicole+shenhe',4,self.c))
        for price in prices(x,k,4,self.c):
            matches=list(layouts(x,k,price,pool))
            self.assertEqual(len(matches),len(set(matches)))
            for t in matches:
                kind,item,n=purchase(x,wallet(k,t))
                if kind=='refine':
                    self.assertEqual((item,n),(paid,2))
        with self.assertRaises(ValueError):
            purchase(x,Wallet(x.units,((paid,3),)))

    def test_matching_agrees_with_brute_force(self):
        k='nicole+sucrose+thoma'
        pool=self.pools[k]
        flags,_=signature(k,self.c)
        for w,a,b in product(pool.paid[0][:2],(1,2),(0,1)):
            x=Wallet((('nicole',3-a),),((w,a),)+((pool.paid[3][0],1),)*b)
            for g in (x.cost,x.cost+1):
                possible=set()
                for cost in budgets(flags,g):
                    if cost[2]<3-a:
                        continue
                    for i in range(3):
                        if cost[2*i+1]>=a and cost[7]>=b:
                            possible.add(cost)
                self.assertEqual(set(prices(x,k,g,self.c)),possible)


    def test_team_nomination_and_frozen_replay(self):
        k=self.keys[0]
        alt=self.keys[4]
        pool=self.pools[k]
        src={k:{g:[build(pool,(0,0,0,0,g,0,0,0))] for g in (3,4,5)}}
        initial=swap.accounts(self.c,src)
        jobs={name:sweep(name,pool_for(name,self.c),Stub()) for name in (k,alt)}
        spec=dict(groups=initial,eligible={i+'-'+str(g):list(jobs) for i,v in initial.items()
                  for g in (v['owned'].cost,v['owned'].cost+1)})
        with TemporaryDirectory() as temp,patch.object(flow,'design',return_value=(spec,jobs,src)), \
             patch.object(flow,'worker_engine',return_value=Stub()) as simulator:
            root=Path(temp)/'out'
            web=Path(temp)/'assets'
            web.mkdir()
            flow.run(None,None,root,1,web)
            self.assertEqual(read(web/flow.FEED)[0]['phase'],'done')
            before=checksum(read(root/'choices.json'))
            simulator.return_value.flip=True
            previous=simulator.return_value.count
            flow.run(None,None,root,1,web)
            self.assertEqual(simulator.return_value.count,previous)
            self.assertEqual(checksum(read(root/'choices.json')),before)
            self.assertEqual(read(root/'ledger.json')['total'],previous)
            audit.report(None,None,root,root,web)
            result=read(web/'kirara-swap-data.js')[0]
            details=read(web/'kirara-swap-0-data.js')[0]
            self.assertEqual(result['source'],details['source'])
            self.assertEqual(len(result['rows']),2)
            with ZipFile(root/'swap-scripts.zip') as pack:
                self.assertEqual(len(pack.namelist()),result['count'])
                for row in result['rows']:
                    for label,t in row['acts'].items():
                        item=details['plans'][t['index']]
                        self.assertEqual(item['key'],t['key'])
                        self.assertEqual(t['dps'],item['p']['dps'])
                        self.assertEqual(t['g'],row['g']-int(label not in ('paid','open')))
                        self.assertEqual(sum(item['p']['slot']),t['g'])
                        self.assertIn('duration=120',pack.read(str(t['index'])+'.txt').decode())
            (root/'choices.json').write_text('{}',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'changed selection'):
                audit.verify_selection(spec,jobs,src,self.c,self.data,root)

    def test_nontrivial_ties_do_not_use_measurements_for_nomination(self):
        lead=self.keys[0]
        arm=[f"slot-{i}" for i in range(8)]
        work={lead:dict(scores=[10,11,12])}
        for i,k in enumerate(arm):
            work[k]=dict(scores=[100-i,100-(i+7)%8,100-(i+6)%8],dps=1000*i)
        x=Wallet((('nicole',3),),())
        s=swap.nominate([lead],work,x,4)
        self.assertEqual(s['selected'][:5],[lead,*arm[:4]])
        self.assertEqual(len(s['selected']),6)
        for r in work.values():
            r['dps']=0
        self.assertEqual(s,swap.nominate([lead],work,x,4))
