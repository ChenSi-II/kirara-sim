"""Synthetic scores exercise learning input isolation and independent races."""
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .test_party_value import Stub
from .campaign.live import party_value_motion as mo,party_value_motion_race as race
from .campaign.live.party_deep import read
from .campaign.live.party_gear import pool_for,setup,build,budgets
from .campaign.live.party_kits import kits
from .campaign.live.party_joint import fresh
from .campaign.live.party_value import GOLD,sweep,setup_job
from .campaign.live.party_value_policy import checksum,partition
from .campaign.live.party_value_transfer import style
from .campaign.live.party_value_motion_run import Progress,RESEARCH,cached
from .campaign.live.roster import ROLES


class MotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reg=patch.dict(ROLES)
        reg.start()
        cls.addClassCleanup(reg.stop)
        cls.d=kits()
        cls.c=setup(cls.d)
        cls.keys=setup_job(cls.d,cls.c)['teams']
        cls.k='ganyu+nicole+yelan'
        cls.second='bennett+nicole+thoma'
        cls.jobs={}
        library={}
        for i,k in enumerate(cls.keys[:36]+[cls.k,cls.second]):
            if k in (cls.k,cls.second) and i<36:
                continue
            p=pool_for(k,cls.c)
            rng=Random(i)
            plans=[fresh(p,build(p,rng.choice(budgets(tuple(p.chars),g)),rng),rng) for g in GOLD]
            if k in (cls.k,cls.second):
                cls.jobs[k]=sweep(k,p,Stub())
            else:
                cls.jobs[k]={'key':k,'levels':[{'options':[dict(share=75,burst=3,hits=41,inside=18,rite=70,
                            vapor=10,melt=9,over=2,sd=3800,mean=130000)]} for _ in GOLD]}
                library[k]=dict(style=style(cls.d,k),members=set(k.split('+')),
                                plans=plans,score=[90000+i,2*i+103000,3*i+136000],growth=[1,1.25,1.32])
        cls.context=mo.library_context(cls.d,cls.jobs,library,cls.c)
        cls.stub=dict(header={'schema':{}},nets=[([[]]*12,[0.]*12)]*3)
        cls.doc=mo.propose(cls.d,cls.c,cls.jobs[cls.k],cls.context,cls.stub)

    def test_partition_and_promotion(self):
        rng=Random(11)
        held=partition(self.keys)
        remaining=sorted(set(self.keys)-set(held))
        design=dict(audit=held,train=dict.fromkeys(remaining[:112]),survey='abc')
        jobs={k:dict(levels=[{'options':[dict(mean=rng.randrange(120000)) for _ in range(2)]}
                            for _ in GOLD]) for k in self.keys}
        spec=mo.partition(jobs,held+remaining[:148],remaining[148:212],design)
        self.assertEqual(spec['groups']['random'],held)
        self.assertEqual(len(set(spec['learning']+spec['groups']['new'])),576)
        self.assertFalse(set(spec['learning']+spec['groups']['new'])&set(spec['excluded']))
        locks={k:{'rows':[dict(scores={m:rng.randrange(200000) for m in mo.ARM}) for _ in GOLD]}
               for k in held+spec['groups']['new']}
        r=race.nominations(spec,jobs,locks)
        self.assertEqual(len(r['first']),24)
        self.assertFalse(set(r['first'])&set(held))
        for arm in mo.ARM:
            for goal in mo.METRICS:
                self.assertEqual(len(r['new'][arm][goal]),2)
                self.assertEqual(len(r['random'][arm][goal]),12)
                self.assertTrue(set(r['new'][arm][goal])<=set(r['first']))
        self.assertEqual(len(race.advance({k:[rng.random() for g in GOLD] for k in r['first']})),8)
        self.assertEqual((mo.COST,mo.TRAIN_TRIALS,RESEARCH),(2172,147456,791040))

    def test_observations_have_identical_gear_and_no_self_teaching(self):
        bench=Stub()
        a=race.observe(self.d,self.c,self.jobs[self.k],self.context,bench)
        self.assertEqual(bench.count,288)
        for pool,g,b,group in mo.sample(self.d,self.c,self.jobs[self.k],self.context):
            self.assertEqual(len({p.members for k,p,x in group}),1)
            self.assertEqual(len({k for k,p,x in group}),16)
        head,rows=mo.training_rows(self.d,self.c,self.jobs,self.context,{self.k:a})
        self.assertEqual(head['rows'],96)
        self.assertEqual(len(rows),96)
        a['groups'][0]['digest']='tampered'
        with self.assertRaisesRegex(ValueError,'changed training group'):
            mo.training_rows(self.d,self.c,self.jobs,self.context,{self.k:a})
        with self.assertRaisesRegex(ValueError,'receiver in library'):
            mo.propose(self.d,self.c,self.jobs[self.k],{**self.context,self.k:{}},self.stub)

    def test_scope_and_common_inputs(self):
        for k in (self.k,self.second):
            p=pool_for(k,self.c)
            doc=mo.propose(self.d,self.c,self.jobs[k],self.context,self.stub)
            for tier in race.decode(p,doc):
                self.assertEqual(len(tier['native']),26)
                for arm in mo.ARM:
                    self.assertEqual([x[0].members for x in tier[arm]],[x[0].members for x in tier['native']])
                    self.assertEqual(len({h for _,h in tier[arm]}),26)
            bad=deepcopy(doc)
            v=bad['tiers'][0]['arms']['neural']
            v[3]=v[2]
            with self.assertRaisesRegex(ValueError,'duplicate input'):
                race.decode(p,bad)

    def test_seal_replay_and_verification(self):
        bench=Stub()
        pool=pool_for(self.k,self.c)
        lock=race.rank(pool,self.doc,bench)
        self.assertEqual(bench.count,lock['spent'])
        self.assertTrue(all(not detail for _,_,detail in bench.calls))
        prior=checksum(lock)
        with TemporaryDirectory() as f:
            root=Path(f)
            doc=cached(root,self.k,lambda:self.doc)
            self.assertEqual(prior,checksum(race.rank(pool,doc,prior=lock)))
            self.assertEqual(doc,cached(root,self.k,lambda:None))
            h=Progress(root)
            h.stage('learn',512)
            h.tick(self.k,0,'learn')
            h.settle(self.k,doc)
            h.publish(True)
            pulse=read(h.path)[0]
            self.assertEqual((pulse['done'],pulse['active'],pulse['rows']),(1,[],[]))
        result=race.verify(pool,self.doc,lock,bench)
        self.assertEqual(bench.count,lock['spent']+result['spent'])
        from .campaign.live.party_value_motion_report import check_test,summary
        check_test(pool,self.doc,lock,result)
        metrics=summary(['a','b'],dict(a=result,b=result))
        self.assertEqual(metrics['4']['vs']['random']['half'],0)
        bad=deepcopy(result)
        bad['results'][0]['native']['seed']+=1
        with self.assertRaisesRegex(ValueError,'wrong plan'):
            check_test(pool,self.doc,lock,bad)
        self.assertLess(bench.count,mo.COST*len(mo.ARM))
        self.assertEqual(len({s for s,n,d in bench.calls if d}),1)
        self.assertFalse({s for s,n,d in bench.calls if d}&{s for s,n,d in bench.calls if not d})
        bench.flip=True
        alt=race.verify(pool,self.doc,lock,bench)
        self.assertNotEqual(result['results'],alt['results'])
        self.assertEqual(prior,checksum(lock))
        lock['rows'][0]['winners']['random']=-1
        with self.assertRaisesRegex(ValueError,'changed motion choice'):
            race.rank(pool,self.doc,prior=lock)


if __name__=='__main__':
    unittest.main()
