"""Synthetic full run, audit, checkpoint replay and exact spending checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from .test_party_value import Stub
from .campaign.live import party_value_floor as fl
from .campaign.live import party_value_floor_run as runner
from .campaign.live import party_value_floor_report as report
from .campaign.live.party_deep import read
from .campaign.live.party_gear import build,budgets,pool_for,setup
from .campaign.live.party_kits import kits
from .campaign.live.party_value import GOLD,lineups,spend,sweep
from .campaign.live.party_value_buy import config,inspect,purchases
from .campaign.live.party_value_search import wide_pool
from .campaign.live.party_value_transfer import style
from .campaign.live.roster import ROLES


class FloorTests(TestCase):
    @classmethod
    def setUpClass(cls):
        track=patch.dict(ROLES)
        track.start()
        cls.addClassCleanup(track.stop)
        cls.data=kits()
        c=cls.c=setup(cls.data)
        low=['bennett+nicole+thoma','diona+nicole+xingqiu','mona+nicole+sucrose',
             'jean+nicole+xiangling','dahlia+fischl+nicole','layla+nicole+rosaria']
        high=['fischl+nicole+yelan','bennett+nicole+shenhe','nicole+pingmo+xingqiu']
        cls.keys=low+high
        cls.donors={}
        cls.refs={}
        for i,k in enumerate(cls.keys):
            pool=wide_pool(k,c)
            choices={g:[build(pool,budgets(tuple(pool.chars),g)[0])] for g in GOLD}
            if k in (low[0],high[0]):
                cls.refs[k]=choices
            cls.donors[k]=dict(members=set(k.split('+')),style=style(cls.data,k),
                plans=[q[0] for q in choices.values()],score=[i+100]*3,growth=[i+1]*3)
        cls.jobs={k:sweep(k,pool_for(k,c),Stub()) for k in cls.keys}

    def test_fees_and_paired_auditions(self):
        groups=lineups(self.data)
        self.assertEqual([sum(g in fl.tiers(k,self.c) for k in groups) for g in fl.LOW],[1176,2842])
        for k in self.keys:
            pool=wide_pool(k,self.c)
            ids=fl.reference_keys(k,self.data,self.donors)
            self.assertEqual(len(set(ids)),6)
            self.assertNotIn(k,ids)
            for g in fl.tiers(k,self.c):
                starts=fl.opening(self.data,k,pool,g,self.donors,ids)
                self.assertEqual(len({h for p,h in starts}),12)
                self.assertEqual({spend(pool,p) for p,h in starts},set(budgets(tuple(pool.chars),g)))
                for j in range(6):
                    own=starts[2*j][0]
                    self.assertEqual(own.members,starts[2*j+1][0].members)
                    self.assertEqual(own.rotation[0],j)

    def test_fixed_script_across_new_boundaries(self):
        for k in (self.keys[0],self.keys[-2]):
            pool=wide_pool(k,self.c)
            for g in fl.tiers(k,self.c):
                p=build(pool,budgets(tuple(pool.chars),g)[0])
                for q in purchases(pool,p):
                    before=config(pool,p,128,g)
                    after=config(pool,q,128,g+1,p)
                    self.assertEqual(before.partition('active ')[2],after.partition('active ')[2])
                    self.assertEqual(sum(a!=b for a,b in zip(before.splitlines(),after.splitlines())),1)
                    self.assertGreaterEqual(inspect(pool,p,q),0)

    def test_measured_choices_and_replay(self):
        c=self.c
        k=self.keys[0]
        pool=wide_pool(k,c)
        plans={g:[build(pool,budgets(tuple(pool.chars),g)[0])] for g in fl.ALL}
        lock=fl.buy(pool,k,plans,Stub())
        self.assertEqual(fl.buy(pool,k,plans,prior=lock),lock)
        for r in lock['edges']:
            self.assertEqual(r['values'][r['index']],max(r['values']))
        lock['edges'][0]['index']=-1
        with self.assertRaisesRegex(ValueError,'changed direct purchase'):
            fl.buy(pool,k,plans,prior=lock)

    def test_whole_flow_with_tiny_gates(self):
        spec=dict(prices={k:fl.tiers(k,self.c) for k in self.keys},
                  controls=list(self.refs),counts=[6,9])
        bench=Stub()
        for module in (fl,report,runner):
            self.enterContext(patch.object(module,'STAGES',(1,2,3)))
        self.enterContext(patch.object(fl,'SEATS',(3,2,1)))
        self.enterContext(patch.object(runner,'worker_engine',return_value=bench))
        self.enterContext(patch.object(runner,'design',return_value=(spec,self.jobs,self.refs,self.donors)))
        with TemporaryDirectory() as path:
            root=Path(path)/'run'
            web=Path(path)/'web'
            out=Path(path)/'out'
            web.mkdir()
            runner.run(None,None,root,1,web)
            used=bench.count
            self.assertEqual(used,read(root/'ledger.json')['total'])
            self.assertEqual(read(web/runner.FEED)[0]['phase'],'done')
            runner.run(None,None,root,1,web)
            self.assertEqual(bench.count,used)
            report.report(None,None,root,out,web)
            doc=read(web/'kirara-floor-data.js')[0]
            self.assertEqual(doc['stages'],[8,6,4])
            self.assertEqual(sorted(x['origin'] for x in doc['rows']),[0,0,1,2])
            with ZipFile(out/'floor-scripts.zip') as z:
                for row in doc['rows']:
                    part=read(web/f"kirara-floor-{row['bucket']}-data.js")[0]
                    self.assertEqual(part['key'],row['key'])
                    for g,x in row['edges'].items():
                        plan=part['plans'][x['index']]
                        self.assertEqual(plan['dps'],x['dps'])
                        self.assertEqual(sum(plan['slot']),int(g))
                        self.assertIn('duration=120',z.read(row['key']+'/'+str(x['index'])+'.txt').decode())
            (root/'gate0.json').write_text('{}',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'advancing roster'):
                report.replay(root,spec,self.jobs,self.data,self.c,self.donors)
