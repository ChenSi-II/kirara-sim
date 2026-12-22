"""Structural, no-fit, no-simulator tests of forward purchase identities."""
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .test_party_value import Stub
from .campaign.live.party_gear import setup,budgets,build
from .campaign.live.party_kits import kits
from .campaign.live.party_value import GOLD,spend,take
from .campaign.live.party_value_buy import invoice,purchases,inspect
from .campaign.live.party_value_edge import run_edge
from .campaign.live.party_value_path import (METHODS,TEST,stages,enumerate_ends,select,check,
                                              qualify,ledger)
from .campaign.live.party_value_path_report import card
from .campaign.live.party_value_path_run import one
from .campaign.live.party_value_search import wide_pool
from .campaign.live.roster import ROLES
from .campaign.live.run import encode


class PaymentPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=patch.dict(ROLES)
        temp.start()
        cls.addClassCleanup(temp.stop)
        cls.c=setup(kits())
        cls.k='nicole+thoma+yelan'
        cls.pool=wide_pool(cls.k,cls.c)
        tiers=[]
        for g in GOLD:
            plans=[build(cls.pool,budgets(tuple(cls.pool.chars),g)[j],Random(j)) for j in range(3)]
            tiers.append(dict(g=g,locked=plans))
        cls.source=json.loads(encode(dict(key=cls.k,stage=2,levels=tiers)))
        cls.edge=json.loads(encode(run_edge(cls.pool,Stub(),cls.k,cls.source,4,lambda *a:None)))
        cls.low,cls.mid,cls.refs=stages(cls.pool,cls.source,cls.edge)
        cls.nodes=enumerate_ends(cls.pool,cls.mid)

    def test_all_orders_and_payment_identity(self):
        seen=set()
        count=0
        by_prefix={j:set() for j in range(len(self.mid))}
        for node in self.nodes:
            q=node['receipt']
            bill=invoice(self.pool,q)
            self.assertEqual(sum(spend(self.pool,q)),5)
            self.assertNotIn(bill,seen)
            seen.add(bill)
            count+=len(node['parents'])
            for i,axis in node['parents'].items():
                self.assertEqual(inspect(self.pool,self.mid[i]['initial'],q),axis)
                by_prefix[i].add(q)
        self.assertGreater(count,len(seen))
        self.assertTrue(any(len(t['parents'])==1 for t in self.nodes))
        for i,t in enumerate(self.mid):
            self.assertEqual(by_prefix[i],set(purchases(self.pool,t['initial'])))
        self.assertEqual(len(self.mid),len(set(purchases(self.pool,self.low))))

    def test_protected_second_choices(self):
        first=self.edge['flex']
        scores={j:n*100 for j,n in enumerate(range(len(self.nodes)))}
        allowed=qualify(self.mid,self.nodes,scores,scores,first)
        self.assertTrue(all(i in allowed for i,r in enumerate(self.nodes) if first in r['parents']))
        self.assertEqual(set().union(*(set(self.nodes[i]['parents']) for i in allowed)),set(range(len(self.mid))))
        choices=select(self.mid,self.nodes,allowed,scores,first)
        self.assertEqual(choices['front'][0],first)
        self.assertEqual(choices['end'][1],max(allowed))
        for name,(i,k) in choices.items():
            self.assertIn(i,self.nodes[k]['parents'])

    def test_objectives_can_disagree(self):
        mid=[dict(score=n) for n in (120,115,90)]
        options=[dict(parents={i:1},preferred=i) for i in range(3)]
        choice=select(mid,options,range(3),[121,145,151],0)
        self.assertEqual(choice,dict(front=[0,0],balanced=[1,1],end=[2,2]))

    def test_locked_before_new_seed_and_replay(self):
        bench=Stub()
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            def run():
                return one(path,self.c,self.source,self.edge,bench,lambda *a:None)
            row=run()
            self.assertEqual(row,run())
            self.assertEqual(row['selection']+row['verified'],bench.count)
            self.assertEqual(len({s for s,_,test in bench.calls if test}),1)
            self.assertFalse({s for s,_,test in bench.calls if test}&{s for s,_,test in bench.calls if not test})
            info,details=card(path,self.pool,self.source,self.edge)
            self.assertEqual(len(details['plans'])*TEST,row['verified'])
            starts=set()
            for name in METHODS:
                entry=details['choices'][name]
                ids=entry['positions']
                starts.add(ids[0])
                for j,axis in enumerate(entry['axes']):
                    a,b=[details['plans'][idx] for idx in ids[j:j+2]]
                    self.assertEqual([v-u for u,v in zip(a['slot'],b['slot'])],[int(i==axis) for i in range(8)])
                    self.assertTrue(all(not a['slot'][2*i+1] or a['gear'][i][1]==b['gear'][i][1]
                                        for i in range(4)))
            self.assertEqual(len(starts),1)
            locked=take(path/self.k/'choices.gz')
            self.assertEqual(locked['counts'],ledger(len(self.nodes),len(locked['trials']),len(locked['deep'])))
            locked['choices']['front'][0]=-1
            with self.assertRaisesRegex(ValueError,'changed decisions'):
                check(self.pool,self.source,self.edge,locked)


if __name__=='__main__':
    unittest.main()
