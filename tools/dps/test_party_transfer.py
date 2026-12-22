"""Cross-team activation, matching, nomination and isolation checks."""
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .test_party_value import Stub
from .campaign.live import party_value_transfer as tr
from .campaign.live.party_deep import read
from .campaign.live.party_gear import budgets,pool_for,setup,build
from .campaign.live.party_kits import kits
from .campaign.live.party_joint import fresh
from .campaign.live.party_value import GOLD,spend,sweep,unpack
from .campaign.live.party_value_policy import partition
from .campaign.live.party_value_search import wide_pool
from .campaign.live.party_value_transfer_run import Pulse,run_screen,motivation
from .campaign.live.roster import ROLES
from .campaign.live.rotations import ORDERS
from .campaign.live.rules import validate


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=patch.dict(ROLES)
        temp.start()
        cls.addClassCleanup(temp.stop)
        cls.d=kits()
        cls.c=setup(cls.d)
        cls.train={}
        for n,k in enumerate(['nicole+thoma+yelan','bennett+nicole+shenhe','ganyu+nicole+shenhe',
                              'kaedeharakazuha+nicole+pingmo','fischl+nicole+pingmo']):
            pool=wide_pool(k,cls.c)
            rng=Random(n)
            plans=[fresh(pool,build(pool,rng.choice(budgets(tuple(pool.chars),g)),rng),rng)
                   for g in GOLD]
            cls.train[k]=dict(style=tr.style(cls.d,k),members=set(k.split('+')),
                              plans=plans,score=[n+1,2*n+2,3*n+3],growth=[2,3,1])
        cls.keys=['anastasya+nicole+xianyun','ganyu+nicole+yelan','bennett+nicole+thoma',
                  'dehya+nicole+xingqiu','nicole+pingmo+xilonen']
        cls.jobs={k:sweep(k,pool_for(k,cls.c),Stub()) for k in cls.keys}
        cls.tasks={k:tr.donors(k,cls.d,cls.train) for k in cls.keys}

    def test_shared_slots_and_weaves(self):
        k='ganyu+nicole+yelan'
        origin='nicole+thoma+yelan'
        slots=tr.mapping(origin,k,self.d)
        self.assertEqual(slots,(0,2,1,3))
        pool=wide_pool(k,self.c)
        base=build(pool,budgets(tuple(pool.chars),3)[0])
        p=self.train[origin]['plans'][0]
        p=p._replace(rotation=(*p.rotation[:13],5,*p.rotation[14:]))
        r=tr.align(pool,origin,p,base,slots,0)
        self.assertEqual(r.rotation[13],6)
        self.assertEqual(r.rotation[3],p.rotation[2])
        self.assertEqual(r.rotation[2],base.rotation[2])
        self.assertEqual(ORDERS[r.rotation[0]],tuple(slots[i] for i in ORDERS[p.rotation[0]]))
        none=wide_pool(self.keys[2],self.c)
        base=build(none,budgets(tuple(none.chars),3)[0])
        r=tr.align(none,origin,p,base,tr.mapping(origin,self.keys[2],self.d),0)
        self.assertEqual((r.rotation[5],r.rotation[13]),(0,0))

    def test_comparability_and_replay(self):
        for k in self.keys:
            pool=wide_pool(k,self.c)
            job=self.jobs[k]
            ids=self.tasks[k]
            warm=unpack(job,pool_for(k,self.c))
            bench=Stub()
            record=tr.run(job,ids,self.d,self.c,self.train,bench)
            self.assertEqual(bench.count,tr.CHECKS)
            self.assertTrue(all(not flag for _,_,flag in bench.calls))
            tr.audit(job,ids,self.d,self.c,self.train,record)
            for g,subset in zip(GOLD,ids):
                groups,trace=tr.construct(pool,k,self.d,self.train,warm[g],subset,g)
                self.assertEqual(len(set(subset)),tr.DONORS)
                self.assertEqual(len(trace),tr.RACE[0][0])
                for a,b in zip(groups['native'],groups['transfer']):
                    validate(a,pool.team,pool.catalog,g)
                    validate(b,pool.team,pool.catalog,g)
                    self.assertEqual(spend(pool,a),spend(pool,b))
            bad=deepcopy(record)
            bad['tiers'][0]['results']['native']['choice']=-1
            with self.assertRaisesRegex(ValueError,'different duel winner'):
                tr.audit(job,ids,self.d,self.c,self.train,bad)
        with self.assertRaisesRegex(ValueError,'into a donor'):
            tr.donors(next(iter(self.train)),self.d,self.train)

    def test_manifest_resume_and_snapshots(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            (root/'screen').mkdir()
            pulse=Pulse(root,len(self.keys))
            bench=Stub()
            with patch('tools.dps.campaign.live.party_value_transfer_run.worker_engine',return_value=bench):
                for k in self.keys:
                    def run():
                        return run_screen(root,k,self.c,self.d,self.jobs,self.train,self.tasks)
                    pulse.tick(k,0,'duel')
                    row=run()
                    self.assertEqual(run(),row)
                    pulse.accept(k,row)
            pulse.publish(True)
            self.assertEqual(bench.count,len(self.keys)*tr.CHECKS)
            doc=read(pulse.path)[0]
            self.assertEqual((doc['done'],doc['completed']),(len(self.keys),bench.count))
            self.assertFalse(doc['rows'])
            self.assertFalse(doc['active'])

    def test_shared_export_contract(self):
        from .campaign.live.party_value_run import simulate,directory
        from .campaign.live.party_value_report import export_tables
        k=self.keys[1]
        with TemporaryDirectory() as td:
            root=Path(td)
            directory(root,0).mkdir()
            (root/'gate0.json').write_bytes(b'{}')
            row=simulate(root,0,self.jobs[k],self.c,Stub(),lambda *a:None)
            totals,items,files,_=export_tables(root,root,[{k:'test'}],self.d,self.c,
                     self.jobs,{'audit':[]},{'full':{}},stem='example',manifest=())
            self.assertEqual(totals,[16896])
            self.assertEqual(row['byTier'],items[0]['byTier'])
            self.assertEqual(row['steps'],items[0]['steps'])
            self.assertEqual(row['dps'],[v[0]['dps'] for v in files['0-0'][k]['levels']])
            self.assertTrue((root/'example-scripts.zip').exists())

    def test_disjoint_recommendations(self):
        keys=[f'ally{i}+nicole+other{i}' for i in range(500)]
        test=partition(keys)
        others=[k for k in keys if k not in test]
        initial=others[:112]
        excluded=[*initial,*test,*others[112:140]]
        rng=Random(9876)
        pred={k:{m:[rng.uniform(100,200) for j in range(3)] for m in tr.METHODS}
              for k in keys if k not in initial}
        design={'audit':test,'train':initial}
        selection=tr.decide(pred,design,excluded)
        self.assertFalse(set(excluded)&set(selection['first']))
        self.assertEqual(len(selection['first']),tr.SIZES[0])
        self.assertEqual(selection,tr.decide(dict(reversed(list(pred.items()))),design,excluded))
        for method in tr.METHODS:
            for i,target in enumerate(tr.GOALS):
                offered=selection['full'][method][target]
                self.assertEqual(len(offered),tr.SPOTS[i])
                self.assertTrue(set(offered)<=set(selection['first']))
                sample=selection['audit'][method][target]
                self.assertEqual(len(sample),tr.QUOTA)
                self.assertTrue(set(sample)<=set(test))
        from .campaign.live.party_value_transfer_report import evaluate
        audit={k:[rng.randint(45000,230000),rng.randint(-2500,42000),0] for k in test}
        cohort=[dict(key=k,stage=0,dps=[1,2,3],steps=[dict(value=1),dict(value=1)])
                for k in selection['first']]
        observed=evaluate(selection,design,cohort,audit)
        self.assertEqual(observed['full']['step5']['native']['n'],tr.SPOTS[2])
        self.assertLessEqual(observed['audit']['four']['transfer']['hits'],tr.QUOTA)
        for reasons in selection['first'].values():
            self.assertTrue(motivation(reasons))
        keys=selection['first']
        for j in (1,2):
            keys=tr.advance({k:pred[k]['native'] for k in keys},j)
            self.assertEqual(len(keys),tr.SIZES[j])


if __name__=='__main__':
    unittest.main()
