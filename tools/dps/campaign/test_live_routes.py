"""Check missing-axis activation without changing network training or the holdouts."""
import unittest

from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rules import Build,freeze,valid_rolls,validate
from tools.dps.campaign.live.stat_routes import additions,bank,options,mechanism,opportunities


def observed(pool,p):
    ms=[]
    probes=[]
    for i,k in enumerate(pool.team.names):
        ms.append(dict(name=k,total=dict(dps=100.,amp=.4),sources=[
            dict(kind='skill',dps=100.,scale=('hp' if k=='yelan' else 'atk'))]))
        y=[0]*4
        y[i]=.003
        probes.append(dict(slot=i,stat='em',group='increment',effects=y,spread=.0003))
        probes.append(dict(slot=i,stat='def%',group='increment',effects=y,spread=.0003))
    return dict(plan=p,actors=ms,probes=probes)


class TestRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=read_catalog()
        cls.pool=Pool(BY_KEY['oracle'],cls.catalog)

    def test_detect_new_reaction_stat_and_refuse_padding(self):
        b=self.pool.seed(12)
        r=observed(self.pool,b)
        hints,plans=bank(self.pool,12,b,r)
        self.assertEqual([(v['slot'],v['stat']) for v in hints],[(1,'em'),(2,'em'),(3,'em')])
        self.assertTrue(any(all('em' in dict(p.members[j].rolls) for j in (1,2,3)) for p in plans))
        self.assertTrue(all(p.rotation==b.rotation and p.members[0]==b.members[0] for p in plans))
        self.assertIn(1,{sum(x!=y for x,y in zip(p.members,b.members)) for p in plans})
        self.assertEqual(mechanism(r['actors'][1],'def%'),0)
        self.assertEqual(mechanism(r['actors'][2],'hp%'),1.)
        r['actors'][1]['total']['amp']=0.
        r['probes'][4]['spread']=.009
        r['probes'][6]['effects'][3]=.00001
        self.assertEqual(opportunities(self.pool,b,12,r),[])
        r['probes'][2]['effects'][0]=.002
        self.assertEqual([v['slot'] for v in opportunities(self.pool,b,12,r)],[1])
        r['actors'][1]['name']='wrong'
        with self.assertRaises(ValueError):
            bank(self.pool,12,b,r)

    def test_missing_axes_respect_subset_caps_and_cannot_inflate_two_stat_builds(self):
        for g in (3,7,8,11,12,15,16,31,41):
            p=self.pool.seed(g)
            hints,plans=bank(self.pool,g,p,observed(self.pool,p))
            self.assertTrue(plans)
            for q in plans:
                validate(q,self.pool.team,self.catalog,g)
                for a,b in zip(p.members,q.members):
                    self.assertEqual(a._replace(rolls=b.rolls),b)
                    self.assertLessEqual(sum(dict(b.rolls).values())-sum(dict(a.rolls).values()),2)
                    self.assertTrue(set(dict(a.rolls))<=set(dict(b.rolls)))
        b=Build(6,'dummy',5,'dummy',('em','em','em'),freeze({'em':10,'er':10}))
        with self.assertRaises(ValueError):
            list(additions(b,12,'cr'))
        c=Pool(BY_KEY['fable'],self.catalog)
        pos=c.team.names.index('sucrose')
        p=c.seed(11)
        self.assertEqual(len(p.members[pos].rolls),2)
        self.assertFalse(options(c,p,11,pos))
        self.assertTrue(valid_rolls(p.members[pos].mains,p.members[pos].rolls,11))

    def test_three_to_four_uses_only_the_new_allowance(self):
        b=Build(6,'dummy',5,'dummy',('atk%','pyro%','cd'),freeze({'cr':12,'cd':12,'atk%':8}))
        self.assertTrue(valid_rolls(b.mains,b.rolls,11))
        xs=list(additions(b,11,'em'))
        self.assertEqual(dict(xs[0].rolls)['em'],2)
        self.assertEqual(sum(dict(xs[0].rolls).values()),34)
        self.assertTrue(any(sum(dict(x.rolls).values())==32 for x in xs))
        for x in xs:
            self.assertTrue(valid_rolls(x.mains,x.rolls,11))
        with self.assertRaises(ValueError):
            list(additions(b,11,'cr'))

    def test_distinguish_open_slot_from_equal_count_exchange(self):
        from tools.dps.campaign.live.stat_impact import changed,designs
        p=self.pool.seed(12)
        r=observed(self.pool,p)
        for i,b in enumerate(p.members):
            for s in dict(b.rolls):
                if s!='em':
                    r['probes'].append(dict(slot=i,stat=s,group='increment',effects=[0,0,0,0],spread=.001))
        options,edits,combined=designs(self.pool,12,p,r)
        self.assertTrue(edits)
        self.assertEqual(options[0],p)
        self.assertGreater(len(options),3)
        for kind in ('add','swap'):
            self.assertTrue(combined[kind])
            q=options[combined[kind]]
            self.assertEqual(q.rotation,p.rotation)
            for v in edits:
                s=v['slot']
                parts=changed(p.members[s],q.members[s])
                self.assertEqual(parts['em'],v['amount'])
                self.assertNotIn('er',parts)
                self.assertEqual(sum(parts.values()),v['amount'] if kind=='add' else 0)
                self.assertEqual(options[v[kind]].members[s],q.members[s])
        for x in r['probes']:
            x['effects']=[0,0,0,0]
        self.assertEqual(designs(self.pool,12,p,r),([p],[],dict(add=None,swap=None)))

    def test_axis_telemetry_requires_current_metadata_and_completed_trials(self):
        import json
        from pathlib import Path
        import tempfile
        from tools.dps.campaign.live.network import NICOLE
        from tools.dps.campaign.live.engine import SEED_SPACE
        from tools.dps.campaign.live.workload import axis_progress,sample_window
        keys=sorted(NICOLE)
        limits={k:range(3,30) for k in keys}
        def empty():
            return dict(rows=[[k] for k in keys],recent=[],active=[],samples={'trial':6})
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            base=root/'axisCheck'
            local=base/'oracle'
            local.mkdir(parents=True)
            meta=dict(version='role-axis-test-1',engine='abc',seedSpace=SEED_SPACE,phase=2,n=256)
            (base/'settings.json').write_text(json.dumps(meta))
            def mark(g,used=1792,done=7,at=998,mode='done',stored=True):
                doc=dict(team='oracle',gold=g,at=at,samples=used,done=done,total=7,mode=mode)
                (local/f'{g:02d}.work').write_text(json.dumps(doc))
                if stored:
                    (local/f'{g:02d}.json.gz').touch()
            mark(12)
            mark(13,stored=False)
            mark(14,used=1789)
            mark(15,at=1001)
            mark(16,used=1024,done=4,mode='axes')
            mark(17,used=0,done=0,mode='axes',at=400)
            mark(31)
            seq=empty()
            axis_progress(seq,root,limits,'different',1000)
            self.assertNotIn('axes',seq)
            axis_progress(seq,root,limits,'abc',1000)
            self.assertEqual(seq['recent'],[[998,'oracle',12,22,1792]])
            self.assertEqual(seq['active'],[['oracle',16,'axes',998,1024,4,7,0,1]])
            self.assertEqual(dict(seq['axes']['points'])['oracle'],1)
            self.assertEqual(sample_window([],dict(ts=1000,charge=seq)),[[1000,1798]])

    def test_summarize_counts_each_gold_once_and_omits_unavailable_swaps(self):
        from tools.dps.campaign.live.stat_report import summarize
        up=dict(delta=10,half=5,ratio=.01)
        down=dict(delta=-10,half=5,ratio=-.01)
        tie=dict(delta=0,half=1,ratio=0)
        points=[dict(combined={'add':1,'swap':swap},observed=[tie,up,down]) for swap in (0,2,None)]
        summary=summarize(points+[dict(combined={'add':None,'swap':None},observed=[tie])])
        self.assertEqual(summary['add'],dict(count=3,up=3,down=0,uncertain=0,median=.01))
        self.assertEqual(summary['swap'],dict(count=2,up=0,down=1,uncertain=1,median=-.005))
        self.assertIsNone(summarize([])['add'])
