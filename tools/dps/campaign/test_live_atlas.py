"""Per-hit role table and dashboard accounting."""
import json
from pathlib import Path
import tempfile
import unittest

from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.engine import SEED_SPACE
from tools.dps.campaign.live.party_atlas import view
from tools.dps.campaign.live.atlas_report import publish_point,summarize
from tools.dps.campaign.live.workload import atlas_progress,ladder


class TestAtlas(unittest.TestCase):
    def test_frequent_axes_and_per_slot_probes(self):
        group=dict(dps=400.,hits=10,cr=1.04,over=.04,vapes=5,critShare=.9)
        total=dict(group,dps=500.,off=.4,cd=2.1,atk=2000,hp=13000,em=100,elementBonus=1.02)
        actor=dict(name='yanfei',element='pyro',share=.75,total=total,groups={'charged':group},
                   seconds=80,q=6,e=12,applications={'pyro':60})
        stats=['atk%','em','cr','cd','hp%','def%','er','pyro%']
        tests=[dict(slot=0,group='increment',stat=k,effects=[.025,0,.001,.002],bursts=[0]*4,spread=.001,step=.04)
               for k in stats]
        tests[4]['effects']=tests[5]['effects']=[0.,0.,0.,0.]
        sample=view(actor,'driver',0,tests)
        self.assertEqual(sample['axes'],['atk%','em','cr','cd','pyro%'])
        self.assertEqual(sample['probes'][0][6],.003)
        tests[2]['spread']=.05
        partial=view(actor,'driver',0,tests)
        self.assertNotIn('cr',partial['axes'])
        self.assertEqual(partial['groups']['charged'][3],.04)
        points=[{'gold':g,'actors':[m]*4} for g,m in [(5,sample),(6,partial)]]
        self.assertEqual(summarize(points)[0]['axes']['cr'],1)
        self.assertEqual(summarize(points)[0]['charged'],.8)
        with self.assertRaises(ValueError):
            summarize([points[1]]*2)

    def test_stat_recipients_and_actual_charges_stay_separate(self):
        group=dict(dps=440.,hits=17,cr=1.04,over=.04,vapes=13,critShare=.9)
        base=dict(group,kind='charged',cd=2.)
        samples=[dict(base,source='Charge Attack',seals=3,hits=10,vapes=9,dps=350.),
                 dict(base,source='Blazing Eye (A4)',seals=-1,hits=7,vapes=4,dps=90.)]
        actors=[dict(name=name,groups={'charged':[440.,17,1.04,.04,13,.9]},probes=[])
                for name in ('yanfei','pingmo','yelan','nicole')]
        actors[1]['probes'].append(['increment','er',.05508,.013,.001,.003,.010,0])
        doc=dict(point=dict(actors=actors),profile=[dict(sources=samples)]+[{}]*3,probes=[
            dict(slot=1,group='increment',stat='er',step=.05508,
                 effects=[.009,.003,.001,0.],bursts=[.01,0,0,0])])
        extended=publish_point(doc)
        self.assertNotIn('flow',actors[1])
        self.assertEqual(extended['actors'][1]['flow'][0],[.009,.003,.001,0.,.01,0,0,0])
        self.assertEqual([(h[0],h[2]) for h in extended['charges']],[(3,10),(-1,7)])
        samples[1]['hits']=8
        with self.assertRaises(ValueError):
            publish_point(doc)
        samples[1]['hits']=7
        doc['probes'][0]['effects'][0]+=.1
        with self.assertRaises(ValueError):
            publish_point(doc)

    def test_activity_retains_the_team_price_and_excludes_reused_runs(self):
        from tools.dps.campaign.live.workload import study_events,sample_window
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            keys='oracle prism lily spell scroll bloom fable'.split()
            limits={k:range(3,42) for k in keys}
            def record(folder,k,g,mode,x,n,used,t=220):
                base=root/folder/k
                base.mkdir(parents=True,exist_ok=True)
                d=dict(team=k,gold=g,mode=mode,done=x,total=n,samples=used,at=t)
                (base/f'{g:02d}.work').write_text(json.dumps(d))
                if mode=='done':
                    (base/f'{g:02d}.json.gz').touch()
            record('tempoArena','oracle',3,'joint-test',0,1,0)
            record('tempoArena','oracle',8,'done',1,1,3400)
            record('portraitPre','prism',9,'done',39,39,0)
            record('portraitFinal','lily',22,'atlas',8,41,1024,t=221)
            record('portraitFinal','lily',23,'atlas',16,41,2048,t=1)
            record('portraitFinal','lily',24,'done',41,41,5248)
            record('portraitFinal','lily',25,'done',41,41,5249)
            seq=dict(rows=[[k] for k in keys],recent=[],active=[],samples={'corpus':1},
                     timing=dict(at=210,epochs=48,done=48,trained=True,rows=543744,samples=3400),
                     atlas=[dict(phase=2,samples=0),dict(phase=3,samples=5248)])
            study_events(seq,root,limits,250)
            self.assertEqual([(x[0],x[1],x[2]) for x in seq['active']],
                             [('oracle',3,'tempoTest'),('lily',22,'atlas3')])
            self.assertEqual(sorted(t[3] for t in seq['recent']),[18,19,20,21])
            self.assertEqual(sample_window([],dict(ts=250,charge=seq)),[[250,8649]])
            seq.update(recent=[],active=[])
            seq['timing'].update(done=3,trained=False)
            study_events(seq,root,limits,250)
            self.assertEqual(seq['active'][0],['oracle',None,'tempoFit',210,543744,3,48,3,48])
            self.assertEqual(sorted(r[3] for r in seq['recent']),[20,21])

    def test_replay_is_not_a_fresh_simulation(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            limits=ladder(read_catalog())
            def add(k,d):
                path=base/k
                path.parent.mkdir(exist_ok=True,parents=True)
                path.write_text(json.dumps(d))
            for name,j,n,s in [('portraitPre',2,16,0),('portraitFinal',3,128,40*128)]:
                add(name+'/settings.json',dict(version='party-atlas-1',engine='a',phase=j,pairs=n,seedSpace=SEED_SPACE))
                for g in (3,4):
                    add(name+'/oracle/0'+str(g)+'.json.gz',{})
                    add(name+'/oracle/0'+str(g)+'.work',dict(team='oracle',gold=g,mode='done',at=1,samples=s+g-3))
            self.assertIsNone(atlas_progress(base,limits,'b'))
            a,b=atlas_progress(base,limits,'a')
            self.assertEqual(dict(a['actors'])['oracle'],1)
            self.assertEqual(dict(b['actors'])['oracle'],1)
            self.assertEqual(a['samples'],0)
            self.assertEqual(b['samples'],40*128)
