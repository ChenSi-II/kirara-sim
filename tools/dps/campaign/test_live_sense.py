"""Input isolation, sensitivity and accounting for the loadout models."""
from types import SimpleNamespace
import unittest

from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.network import NICOLE
from tools.dps.campaign.live.perception import STATS
from tools.dps.campaign.live.perception_features import roles
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rules import validate
from tools.dps.campaign.live.sense_duel import (COST,SHORT,WIDTH,NEXT,MID,LAST,LONG,
    eligible,finalists,overhead,seeds)
from tools.dps.campaign.live.sense_features import Party,expected_weight,STEPS
from tools.dps.campaign.live.sense_net import net,infer
from tools.dps.campaign.live.sense_report import compare
from tools.dps.campaign.live.sense_sheet import panel,sheet_key,verify_base


def example():
    team=BY_KEY['oracle']
    pool=Pool(team,read_catalog())
    p=pool.seed(12)
    stats={}
    actors,probes=[],[]
    for i,(actor,b) in enumerate(zip(team.names,p.members)):
        element=pool.catalog['characters'][actor]['element']
        stats[sheet_key(actor,b.weapon,b.level)]={'base_atk':700.,'base_hp':10000.,
                                                 'base_def':650.,'cr':.05,'cd':.5,'er':1.}
        x=panel(stats,actor,b)
        actors.append(dict(name=actor,element=element,base=x,share=.25,total={'dps':500},
                           sources=[],groups={}))
        for stat,step in zip((*STATS,element+'%'),STEPS):
            probes.append(dict(slot=i,group='increment',stat=stat,step=step,
                               effects=[.01,.002,0,.003],bursts=[0]*4,spread=.001))
    row=dict(actors=actors,vectors=[[.1]*51 for _ in range(4)],probes=probes)
    return pool,p,stats,row


class Sense(unittest.TestCase):
    def test_role_labels_follow_observations(self):
        actors=[dict(seconds=3,share=.01,total=dict(off=.95)),
                dict(seconds=8,share=.2,total=dict(off=.88)),
                dict(seconds=95,share=.7,total=dict(off=.15)),
                dict(seconds=14,share=.09,total=dict(off=.25))]
        self.assertEqual(roles(actors),['support','offfield','driver','second'])
        self.assertEqual(roles(actors[::-1]),roles(actors)[::-1])

    def test_overflow_is_applied_to_each_source(self):
        samples=[dict(dps=7,cr=1.08,over=.08,hits=7,capped=7,cd=2.,critShare=1.,kind='charged'),
                 dict(dps=3,cr=.80,over=0.,hits=3,capped=0,cd=2.,critShare=1.,kind='charged')]
        profile=dict(total=dict(dps=10),share=.8,sources=samples)
        a=expected_weight(profile,.05,0.)
        self.assertAlmostEqual(a[0],.7)
        self.assertAlmostEqual(a[1],.7*.13)
        self.assertAlmostEqual(a[2],.3*.10/2.60)
        self.assertAlmostEqual(a[3],a[2])
        self.assertAlmostEqual(a[4],a[3]*.8)
        self.assertAlmostEqual(expected_weight(profile,0.,0.)[2],0.)
        mixed=dict(samples[0],dps=10,cr=1.01,over=.03,hits=10,capped=6)
        result=expected_weight(dict(profile,sources=[mixed]),.01,0.)
        self.assertAlmostEqual(result[0],.6)
        self.assertAlmostEqual(result[2],.4*.02/(1+2*.98))
        self.assertEqual(expected_weight(dict(profile,sources=[]),.05,.1),[0]*6)

    def test_static_stats_are_checked_on_non_damage_support(self):
        pool,p,stats,row=example()
        verify_base(stats,pool.team.names,p,row['actors'])
        row['actors'][3]['base']['atk%']+=.1
        with self.assertRaises(ValueError):
            Party(pool.team,p,row,stats)

    def test_inclusive_budgets_and_independent_splits(self):
        n=tests=dev=0
        for k in NICOLE:
            pool=Pool(BY_KEY[k],read_catalog())
            for g in range(pool.low,pool.high+1):
                n+=1
                tests+=int(eligible(pool,g,False))
                dev+=int(eligible(pool,g,True))
                self.assertFalse(eligible(pool,g,True) and eligible(pool,g,False))
                values=list(seeds(k,g).values())
                self.assertEqual(len(values),len(set(values)))
        self.assertEqual((n,n-tests,tests),(225,177,48))
        self.assertGreater(dev,35)
        self.assertEqual(COST,WIDTH*SHORT+NEXT*MID+LAST*LONG)
        self.assertEqual(COST,896)
        costs=overhead(SimpleNamespace(info=dict(teams=list(NICOLE),samples=177*768*4)),
                       dict(samples=41*16,n=16))
        self.assertEqual(costs['profile'],672)
        self.assertLess(abs(costs['extra']*4-672-177*768*4/n),4)

    def test_reference_survives_filter_and_ties_do_not_count_as_gain(self):
        self.assertEqual(finalists([0,4,9,10,11],[0,1,2,3,4],3,0),[0,4,3])
        v={'0':{'values':[98,90,104,110]},'1':{'values':[105,97,111,117]},
           '2':{'values':[104,95,103,100]}}
        self.assertEqual(compare(v,0,0)[3],'same')
        self.assertEqual(compare(v,1,0)[:2],[7.,0.])
        self.assertEqual(compare(v,1,0)[3],'up')
        self.assertEqual(compare(v,0,1)[3],'down')
        self.assertEqual(compare(v,2,0)[3],'uncertain')

    def test_control_and_treatment_use_identical_sheet_inputs(self):
        import numpy as np
        pool,p,stats,row=example()
        gear=next(pool.shifts(p,12,0,1))
        validate(gear,pool.team,pool.catalog,12)
        ctx=Party(pool.team,p,row,stats)
        ids=ctx.encode([p.members,gear.members])
        x=ctx.array()
        self.assertEqual(ids.shape,(2,4))
        self.assertEqual(x.shape[0],5)
        self.assertEqual(list(x[ids[0],ctx.common-1]),[0,0,0,0])
        self.assertEqual(list(x[ids[1],ctx.common-1]),[1,0,0,0])
        row['probes'][0]['effects']=[0,0,.03,0]
        ctx2=Party(pool.team,p,row,stats)
        ctx2.encode([p.members,gear.members])
        y=ctx2.array()
        self.assertTrue(np.array_equal(x[:,:ctx.common],y[:,:ctx.common]))
        self.assertFalse(np.array_equal(x,y))

    def test_model_is_permutation_invariant_and_numpy_equals_torch(self):
        import numpy as np
        import torch
        torch.set_num_threads(1)
        pool,p,stats,row=example()
        ctx=Party(pool.team,p,row,stats)
        builds=[p.members,*[next(pool.shifts(p,12,j,1)).members for j in range(4)]]
        ids=ctx.encode(builds)
        x=ctx.array()
        torch.manual_seed(617)
        model=net(ctx.width,ctx.common)
        w={k:v.detach().numpy() for k,v in model.state_dict().items()}
        for sense in (False,True):
            a=infer(w,x,ids,ctx.common,sense)
            b=model(torch.from_numpy(x),torch.from_numpy(ids),sense)[:,0].detach().numpy()
            self.assertTrue(np.allclose(a,b,atol=1e-6))
            self.assertTrue(np.allclose(a,infer(w,x,ids[:,::-1],ctx.common,sense),atol=1e-6))
            alt=x.copy()
            alt[:,ctx.common:]+=1.
            self.assertEqual(np.allclose(a,infer(w,alt,ids,ctx.common,sense)),not sense)

    def test_gear_refresh_generates_correlated_moves_at_exact_cost(self):
        from random import Random
        from tools.dps.campaign.live.sense_frontier import candidates
        from tools.dps.campaign.live.sense_tune import refresh_epochs
        pool,p,stats,row=example()
        for i,name in enumerate(pool.team.names):
            src=stats[sheet_key(name,p.members[i].weapon,p.members[i].level)]
            for w in pool.roles[i].weapons:
                stats[sheet_key(name,w,p.members[i].level)]=src
        context=Party(pool.team,p,row,stats)
        results=candidates(pool,12,context,[p],Random(615),1024)
        self.assertEqual(len(results),len(set(results)))
        self.assertEqual(len(results),1024)
        self.assertTrue(all(x.rotation==p.rotation for x in results))
        self.assertTrue(any(m.members[0].mains!=p.members[0].mains and
                            m.members[0].weapon!=p.members[0].weapon for m in results))
        self.assertEqual(refresh_epochs(32),[1,9,17,25])

    def test_none_of_the_verification_sources_clashes(self):
        from tools.dps.campaign.live.sense_joint import key as joint
        from tools.dps.campaign.live.sense_frontier import key_seed
        from tools.dps.campaign.live.sense_corpus import rng_id
        all_keys=[]
        for name in sorted(NICOLE):
            pool=Pool(BY_KEY[name],read_catalog())
            for g in range(pool.low,pool.high+1):
                all_keys.extend([joint(name,g),rng_id(name,g,'train-values'),*seeds(name,g).values()])
                for mode in ('guided','polish'):
                    all_keys.extend([key_seed(mode,name,g,e) for e in range(1,33,8)])
        all_keys.sort()
        self.assertGreater(min(b-a for a,b in zip(all_keys,all_keys[1:])),512)

    def test_legacy_offer_cannot_masquerade_as_checked_party_release(self):
        import tempfile
        import gzip
        from pathlib import Path
        from tools.dps.campaign.live.engine import SEED_SPACE
        from tools.dps.campaign.live.run import encode,ordered_offers
        from tools.dps.campaign.live.sense_frontier import VERSION
        from tools.dps.campaign.live.sense_pack import VERSION as SCHEMA
        from tools.dps.campaign.live.duet_tune import VERSION as LEGACY
        from collections import Counter
        pools={k:Pool(BY_KEY[k],read_catalog()) for k in NICOLE}
        entries=[]
        sums=Counter()
        for k,p in pools.items():
            for g in range(p.low,p.high+1):
                train=0 if eligible(p,g,False) else 3072
                stats=dict(method=VERSION,model='a'*64,party='b'*64,warm=2,measured=100,sampled=4010,
                           probes=250,refresh=7,trainingSamples=train,nominees=1,screened=48,
                           rounds=[32,24],gearPredicted=12000)
                sums.update({k:v for k,v in stats.items() if type(v) is int})
                entries.append(dict(team=k,gold=g,options=[p.seed(g)],stats=stats))
        packet=dict(version=SCHEMA,model='b'*64,engine='c'*64,seedSpace=SEED_SPACE,phase=3,
                    items=entries,totals=sums)
        with tempfile.TemporaryDirectory() as tmp:
            dst=Path(tmp)/'offers.gz'
            def check():
                dst.write_bytes(gzip.compress(encode(packet)))
                return ordered_offers(dst,pools,NICOLE,'c'*64)
            self.assertEqual(len(check()),225)
            packet['version']=LEGACY
            with self.assertRaises(ValueError):
                check()
            packet['version']=SCHEMA
            entries[0]['stats']['trainingSamples']=3072
            with self.assertRaises(ValueError):
                check()
            entries[0]['stats']['trainingSamples']=0
            from tools.dps.campaign.live.tempo_tune import VERSION2
            packet.update(tempo='d'*64,route=VERSION2)
            for r in entries:
                ext=dict(tempo='d'*64,route=VERSION2,legacy=r['team'] in ('oracle','prism'),
                         clockWindows=4,protected=1,reused=r['stats']['trainingSamples'],
                         jointPredicted=1024,jointScreened=32,clockScreened=12,
                         axisTested=12,axes=[[],['em'],[],[]])
                sums.update({key:v for key,v in ext.items() if type(v) is int})
                r['stats'].update(ext)
            self.assertEqual(len(check()),225)
            for key,v in (('tempo','e'*64),('clockWindows',3),('reused',3072),('protected',0),('axisTested',600),('axes',[[],[],[],[]])):
                original=entries[0]['stats'][key]
                entries[0]['stats'][key]=v
                with self.assertRaises(ValueError):
                    check()
                entries[0]['stats'][key]=original
            entries.pop()
            with self.assertRaises(ValueError):
                check()
