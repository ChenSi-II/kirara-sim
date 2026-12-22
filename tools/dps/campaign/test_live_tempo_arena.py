"""No training on held points or final-seed feedback into screens."""
import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.dps.campaign.live.rules import Build,Plan
from tools.dps.campaign.live.tempo_arena import ARMS,FIRST,METHODS,STAGES,WIDTH,NEXT,LAST,COST
from tools.dps.campaign.live.tempo_pool import recharge_axis
from tools.dps.campaign.live.tempo_report import (CONTRASTS,account,summary,
    verify_filters,check_replay,outcome)


class TestJointReport(unittest.TestCase):
    def experiment(self):
        extra=8
        screens={}
        total=WIDTH+extra
        first={name:list(range(total if name=='extra' else WIDTH)) for name in ARMS}
        short={str(i):total-i for i in range(total)}
        mid={str(i):total-i for i in range(NEXT)}
        last={str(i):total+i for i in range(LAST)}
        for name,idx in first.items():
            screens[name]=[list(idx),list(range(NEXT)),list(range(LAST))]
        raw={k:1 for k in FIRST}
        locked={'parent':0,**raw,**{k:LAST-1 for k in ARMS}}
        tests={str(i):dict(values=[100-i]*STAGES[-1],metrics=dict(success=4,eligible=4,hits=8,
                           doubleHit=5,q=5,charges=8,full=4)) for i in range(LAST)}
        return (dict(observation={'samples':32},extra=extra,short=short,mid=mid,long=last,
                    plans=list(range(total)),tests=tests,screens=screens,picks=locked,
                    samples=32+COST+extra*STAGES[0]+LAST*STAGES[-1],
                    nominal=32+len(ARMS)*COST+extra*STAGES[0]+len(METHODS)*STAGES[-1]),first,raw)

    def test_verification_is_never_a_selector(self):
        r,first,raw=self.experiment()
        results,picks=verify_filters(r,first,raw,int)
        self.assertEqual(picks['timed'],2)
        check_replay(r,None,None,results,picks,None,0)
        self.assertEqual(account(r,results),32)
        r['tests']['1']['values']=[1e9]*STAGES[-1]
        self.assertEqual(verify_filters(r,first,raw,int)[1],picks)
        r['picks']['timed']=1
        with self.assertRaises(ValueError):
            verify_filters(r,first,raw,int)

    def test_screen_rejects_extra_trial_and_reordering(self):
        r,first,raw=self.experiment()
        for mode in ('prior','extra','random','timed','evolution'):
            wrong=copy.deepcopy(r)
            wrong['screens'][mode][1].reverse()
            with self.assertRaises(ValueError):
                verify_filters(wrong,first,raw,int)
        r['long']['5']=300.
        with self.assertRaises(ValueError):
            verify_filters(r,first,raw,int)

    def test_prices_and_pairs(self):
        r,first,raw=self.experiment()
        tables,picks=verify_filters(r,first,raw,int)
        r['samples']-=1
        with self.assertRaises(ValueError):
            account(r,tables)
        r['tests']['1']['values'].pop()
        with self.assertRaises(ValueError):
            check_replay(r,None,None,tables,picks,None,0)
        names=[a+'-'+b for a,b in CONTRASTS]
        cases=[dict(pairs={k:[0,0,0,'same'] for k in names}),
               dict(pairs={k:[1,.3,.01,'up'] for k in names})]
        self.assertEqual(summary(cases)['timed-prior']['median'],.005)
        cases[1]['pairs'].pop(names[0])
        with self.assertRaises(ValueError):
            summary(cases)

    def test_opaque_fingerprint_is_json_safe(self):
        p=SimpleNamespace(members=[],rotation=())
        pool=SimpleNamespace(team=None)
        entry=dict(values=[100],metrics={k:1 for k in ('q','e','success','eligible','hits','doubleHit','personal')})
        with patch('tools.dps.campaign.live.tempo_report.fingerprint',return_value=b'\x91'*16), \
             patch('tools.dps.campaign.live.tempo_report.label',return_value={'order':[2,1,3,0],'field':'QZ → AZ'}):
            row=outcome(p,pool,entry)
            self.assertEqual((row['order'],row['field']),([2,1,3,0],'QZ → AZ'))
            self.assertEqual(json.loads(json.dumps(row))['script'],'91'*16)

    def test_recharge_checks_same_burst_count_both_directions(self):
        b=Build(6,'w',5,'a',('atk%','pyro%','cd'),(('atk%',8),('cd',17),('cr',11),('er',2)),90)
        p=Plan((b,)*4,(0,)*6)
        options=list(recharge_axis(p,12,1))
        er=[dict(x.members[1].rolls).get('er',0) for x in options]
        self.assertIn(4,er)
        self.assertIn(5,er)
        for x in options:
            self.assertEqual(sum(dict(x.members[1].rolls).values()),38)
            self.assertEqual(p.members[0],x.members[0])
            self.assertEqual(p.rotation,x.rotation)
        p2=next(x for x in options if dict(x.members[1].rolls).get('er')==5 and
                dict(x.members[1].rolls)['atk%']==5)
        self.assertIn(p,list(recharge_axis(p2,12,1)))


class TestTempoSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.dps.campaign.live.builds import Pool
        from tools.dps.campaign.live.catalog import read_catalog
        from tools.dps.campaign.live.roster import BY_KEY
        cls.pool=Pool(BY_KEY['oracle'],read_catalog())

    def test_legacy_survives_both_filters(self):
        from tools.dps.campaign.live.tempo_branch import reserve,stable_leaders
        protected=reserve(list(range(24)),[25,5,1,3,22])
        self.assertEqual(protected[:2],[0,25])
        self.assertEqual(len(protected),25)
        two={0:[10,1],1:[20,1],2:[0,0],3:[100,1]}
        six={0:[18,1],1:[8,1],2:[100,1]}
        self.assertEqual(stable_leaders(two,six,4),[0,1])

    def test_blends_at_price_and_level_boundaries(self):
        from random import Random
        from tools.dps.campaign.live.tempo_branch import blends
        from tools.dps.campaign.live.rules import validate
        pool=self.pool
        rng=Random(33)
        for g in (pool.low,7,8,11,12,15,16,pool.high):
            p,q=pool.seed(g,rng),pool.seed(g,rng)
            rows=list(blends(pool,g,p,q))
            self.assertEqual(len(rows),len(set(rows)))
            self.assertFalse(set(rows)&{p,q})
            for x in rows:
                validate(x,pool.team,pool.catalog,g)

    def test_joint_order_combines_heads_and_rejects_nonfinite(self):
        import numpy as np
        from random import Random
        from tools.dps.campaign.live.tempo_branch import consensus
        pool=self.pool
        rng=Random(44)
        plans=[pool.seed(12,rng) for _ in range(32)]
        pred=np.array([np.arange(len(plans))],dtype=np.float32)
        heads=np.zeros((len(plans),5),dtype=np.float32)
        pred=dict(timed=pred,untimed=pred,prior=pred,timedAux=heads,untimedAux=heads)
        subset=consensus(pool,plans,pred,12)
        self.assertEqual(len(set(subset)),12)
        self.assertEqual(subset[0],plans[-1])
        heads[-1,0]=np.nan
        with self.assertRaises(ValueError):
            consensus(pool,plans,pred,12)
