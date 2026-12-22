"""No real scores, weights or server resources needed for these tests."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .test_party_value import Stub
from .campaign.live import party_value_direct as dr
from .campaign.live.party_deep import read
from .campaign.live.party_gear import setup,build,budgets
from .campaign.live.party_kits import kits
from .campaign.live.party_value_direct_report import examine,summarize
from .campaign.live.party_value_direct_run import DirectProgress,freeze
from .campaign.live.party_value_policy import checksum
from .campaign.live.party_value_search import wide_pool
from .campaign.live.roster import ROLES


class DirectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        roles=patch.dict(ROLES)
        roles.start()
        cls.addClassCleanup(roles.stop)
        cls.d=kits()
        cls.c=setup(cls.d)
        cls.keys=['bennett+nicole+thoma','ganyu+nicole+yelan','nicole+pingmo+xingqiu','iansan+nicole+yelan']
        cls.base={}
        cls.probes={}
        for i,k in enumerate(cls.keys):
            pool=wide_pool(k,cls.c)
            cls.base[k]=[build(pool,budgets(tuple(pool.chars),g)[0]) for g in (3,4)]
            cls.probes[k]=dr.collect(cls.c,k,cls.base[k],i<2,Stub())
        cls.info=dict(training=cls.keys[:2],groups={'final':cls.keys[2:]})
        cls.header,cls.rows=dr.examples(cls.d,cls.c,{k:cls.base[k] for k in cls.keys[:2]},
                            {k:cls.probes[k] for k in cls.keys[:2]})
        cls.model=dict(header=cls.header,nets=[([[0.]*len(cls.header['schema'])]*12,[0.]*12)])
        cls.sealed=freeze(cls.d,cls.c,cls.info,cls.base,cls.probes,cls.model)

    def test_no_label_leakage(self):
        z=deepcopy(self.probes)
        k=self.keys[-1]
        z[k]['edges'][1]['mean']=[1]
        with self.assertRaisesRegex(ValueError,'exposed test'):
            freeze(self.d,self.c,self.info,self.base,z,self.model)
        self.assertNotIn('ally:pingmo',self.header['schema'])
        self.assertIn('measured:inside',self.header['schema'])
        self.assertEqual(self.header['count'],len(self.rows))
        for k in self.keys[2:]:
            for a in self.sealed['slates'][k]:
                self.assertEqual(a['picks']['average'],a['picks']['neural'])
                self.assertEqual(len(set(a['picks']['neural'])),4)

    def test_separation_and_resume(self):
        first=list(range(228))
        held=first[:80]
        end=first[70:82]
        other=list(range(228,292))
        design=dr.split(first,held,other,end)
        self.assertFalse(set(design['training'])&set(held+end+other))
        with self.assertRaisesRegex(ValueError,'evaluation groups'):
            dr.split(first,held,other[1:]+[11],end)
        with TemporaryDirectory() as f:
            progress=DirectProgress(Path(f))
            progress.stage('measure',148)
            progress.tick(self.keys[0],0,'measure')
            progress.settle(self.keys[0],self.probes[self.keys[0]])
            progress.publish(True)
            body=read(progress.path)[0]
            self.assertEqual((body['series'],body['done'],body['rows']),(dr.SERIES,1,[]))

    def test_race_cannot_read_full_ranking(self):
        slate=self.sealed['slates'][self.keys[2]][0]
        n=len(slate['scores'])
        self.assertLess(n,128)
        fast=list(range(1,n+1))
        full=[1]*n
        z=dr.choose(slate,full,fast,[1,1,1,1])
        self.assertEqual(z['winners']['race'],n-4)
        hidden=next(i for i in range(n) if i not in slate['picks']['neural'] and i not in z['short'])
        full[hidden]=900
        alt=dr.choose(slate,full,fast,[1,1,1,1])
        self.assertEqual(alt['winners']['all'],hidden)
        self.assertEqual(alt['winners']['neural'],z['winners']['neural'])
        self.assertEqual(alt['winners']['race'],z['winners']['race'])

    def test_budget_and_held_pairs(self):
        records=[]
        for k in self.keys[2:]:
            for p,slate in zip(self.base[k],self.sealed['slates'][k]):
                b=Stub()
                pool=wide_pool(k,self.c)
                choice=dr.select(pool,p,slate,b)
                n=len(slate['scores'])
                self.assertEqual(b.count,n*128+512)
                self.assertEqual(len({s for s,_,_ in b.calls}),3)
                t=dr.test(pool,p,slate,choice,b)
                self.assertEqual(b.count,n*128+512+1024*len(dr.trials(choice)))
                self.assertFalse({s for s,_,d in b.calls if d}&{s for s,_,d in b.calls if not d})
                point=examine(pool,p,slate,choice,t,'test')
                records.append(point)
                self.assertEqual(point['methods']['all']['loss'],0)
                forged=deepcopy(t)
                forged['rows']['-1']['seed']+=1
                with self.assertRaisesRegex(ValueError,'wrong plan'):
                    examine(pool,p,slate,choice,forged,'test')
        sample=[dict(v,key=v['key']+str(i)) for i in range(6) for v in records]
        stats=summarize(sample)
        self.assertEqual((stats['count'],stats['teams']),(24,12))
        self.assertEqual(stats['results']['race']['trials'],24*512)
        self.assertEqual(stats['results']['all']['hits'],24)


if __name__=='__main__':
    unittest.main()
