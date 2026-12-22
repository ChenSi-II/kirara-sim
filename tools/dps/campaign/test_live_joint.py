"""Independent comparisons, timestamps and observation summaries."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.dps.campaign.live.engine import SEED_SPACE
from tools.dps.campaign.live.joint_release import extend,overview,install_summary
from tools.dps.campaign.live.played_clock import clocks,F,intervals
from tools.dps.campaign.live.sense_joint import summarize,N,VERSION
from tools.dps.campaign.live.workload import latest_joint
from tools.dps.campaign.live.run import public


class TestJoint(unittest.TestCase):
    def setUp(self):
        self.row=dict(team='oracle',gold=12,seed=4,at=10,
                      pairs={'guided-original':[3,1,.3,'up'],'guided-tune':[-5,2,-.3,'down']},
                      arms={'guided':3,'original':1,'tune':7},samples=3*N)
        self.doc=dict(points=[self.row],at=10,version=VERSION,seedSpace=SEED_SPACE,
                      engine='compiled',model='weights',costPerPoint=10,n=N,samples=3*N,
                      summary=summarize([self.row]))
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)

    def publish(self,d):
        public(self.folder/'kirara-120-c1-joint.js',d)
        return latest_joint(self.folder,'compiled')

    def test_same_locked_samples_allow_direct_legacy_comparison(self):
        self.row['pairs'].update({'polish-original':[3,1,.3,'up'],
                                  'polish-guided':[0,0,0,'same'],
                                  'polish-tune':[-4,2,-.24,'down']})
        self.doc['summary']=summarize([self.row])
        self.assertEqual(self.doc['summary']['polish-tune']['median'],-.24)
        self.doc['samples']=4*N
        brief=self.publish(self.doc)
        self.assertEqual(brief['samples'],4*N)
        self.assertEqual(len(brief['counts']),4)

    def test_mobile_summary_has_each_available_mean_and_pair(self):
        self.doc['n']=N
        self.row['arms']={k:dict(mean=v) for k,v in self.row['arms'].items()}
        small=overview(self.doc)
        self.assertEqual(small['rows'],[['oracle',12,1,7,3,None,self.row['pairs']]])
        install_summary(self.folder,self.doc,None)
        f=self.folder/'kirara-120-c1-joint-brief.js'
        old=deepcopy(self.doc)
        self.row['arms']['polish']=dict(mean=5)
        install_summary(self.folder,self.doc,old)
        self.assertEqual(overview(self.doc)['rows'][0][5],5)
        f.write_bytes(b'not from this experiment')
        with self.assertRaises(ValueError):
            install_summary(self.folder,self.doc,old)
        self.assertEqual(f.read_bytes(),b'not from this experiment')

    def test_identical_reference_is_required(self):
        d=deepcopy(self.doc)
        d['points'][0]['arms']['polish']=12
        extend(self.doc,d)
        for key,value in [('seed',8),('gold',1),('samples',700),('arms',{}),('pairs',{})]:
            after=deepcopy(d)
            after['points'][0][key]=value
            with self.assertRaises(ValueError):
                extend(self.doc,after)

    def test_telemetry(self):
        self.assertIsNone(latest_joint(self.folder,'compiled'))
        brief=self.publish(self.doc)
        self.assertEqual(brief['samples'],3*N)
        self.assertEqual(brief['counts'],[[1,1,0,0,0],[0]*5,[0]*5,[1,0,0,0,1]])
        self.assertIsNone(latest_joint(self.folder,'different'))
        self.row['pairs']['polish-guided']=[0,0,0,'same']
        self.row['pairs']['polish-original']=[3,1,.3,'up']
        self.doc['summary']=summarize([self.row])
        self.assertIsNone(self.publish(self.doc))
        self.doc['samples']+=N
        self.assertEqual(self.publish(self.doc)['counts'][2],[1,0,1,0,0])
        self.doc['summary']['polish-guided']['up']+=1
        self.assertIsNone(self.publish(self.doc))

    def test_cutoff_is_not_a_hit(self):
        data=[dict(inputs=[dict(action='charge',frame=F-30)],blocked=None),
              dict(inputs=[dict(action='skill',frame=1),dict(action='swap',frame=80)],
                   blocked=[dict(start=60,end=80,reason='swap_cd')])]
        self.assertEqual(intervals(data),[(0,-1,'start',1),(1,1,'skill',79),
                         (80,1,'swap',F-110),(F-30,0,'charge',30)])
        start=dict(start=-1,charges=0,normals=0,skills=[],bursts=[])
        visit=dict(start=F-30,charges=1,normals=0,hits=0,vapes=0,during=0,skills=[],bursts=[],
                   charged=0,damage=0,energy=4)
        totals,wait,visits=clocks(dict(windows=[[start,visit]],schedule=[data],wait={'swap_cd':20}))
        self.assertEqual(totals['charge']['frames'],30)
        self.assertEqual(wait['1-swap_cd'],20)
        self.assertEqual(visits[0][1]['hits'],0)
        self.assertEqual(visits[0][1]['charges'],1)
