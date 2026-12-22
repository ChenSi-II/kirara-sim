"""Unit checks for directory counts, missing data and recovery summaries."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.engine import SEED_SPACE
from tools.dps.campaign.live.run import Campaign
from tools.dps.campaign.live.workload import ladder, summarize


class ActivityTest(unittest.TestCase):
    def test_merge_ignores_duplicates_partial_files_and_old_or_unknown_jobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            def put(name, data=None):
                f = base/name
                f.parent.mkdir(parents=True,exist_ok=True)
                f.write_text(json.dumps(data or {}), encoding='utf8')
            keys = {'oracle':range(3,12),'crown':range(2,9)}
            for group in ('legacy34/runs','moreseek'):
                put(group+'/oracle/03.json.gz')
                put(group+'/oracle/04.json.gz')
                put(group+'/oracle/14.json.gz')
                put(group+'/oracle/.05.json.gz.tmp')
            put('moreseek/other/03.json.gz')
            status = dict(team='oracle', gold=5, stage='weave', samples=256, trials=128, at=40, private='ignored')
            put('moreseek/oracle/status.json',status)
            put('seekTail/crown/status.json',dict(status,team='other'))
            put('trainMore1/settings.json',dict(seedSpace=SEED_SPACE,keys=['oracle']))
            put('trainMore1/weights/oracle.json')
            put('trainMore1/weights/oracle.npz')
            put('trainMore1/runs/oracle/04.json.gz')
            put('legacy34/records/oracle/03.json.gz')
            put('legacy34/records/oracle/04.json.gz')  # in-sample
            put('yfReverse/oracle/05.json.gz')
            put('checksquest/crown/03.json.gz')
            put('checksmarginal/oracle/03.json.gz')
            put('checksmarginal/oracle/04.json.gz')
            state=summarize(base,keys,80)
            self.assertEqual(state['rows'],[['oracle',2,1,1,1,1],['crown',0,0,0,0,0]])
            self.assertEqual(state['active'],[['oracle',5,'weave',40,256,128,0]])
            self.assertNotIn('ignored',json.dumps(state))
            self.assertEqual(state['targets'],[14,9,9])
            self.assertEqual(state['checks'],[1,0,0])
            self.assertEqual(summarize(base,keys,141)['active'],[])

    def test_party_observations_and_holdout_cannot_be_counted_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def put(name, **data):
                path=root/name
                path.parent.mkdir(exist_ok=True,parents=True)
                path.write_text(json.dumps(data), encoding='utf8')
            keys={'oracle':range(3,12)}
            put('duetCorpus/settings.json',seedSpace=SEED_SPACE,depth=20,rounds=1,n=2,parents=1)
            for folder,mode in [('perceptionPool','profile'),('senseCandidates','gear'),('senseDuel','ablate')]:
                put(folder+'/settings.json',seedSpace=SEED_SPACE)
                for g in (3,4,5):
                    if g!=5:
                        put(f'{folder}/oracle/{g:02d}.json.gz')
                    put(f'{folder}/oracle/{g:02d}.work',mode=mode if g==5 else 'done',
                        team='oracle',gold=g,samples=16,at=25,epoch=0,rounds=0,total=3,done=2 if g==5 else 3)
            put('senseModels/summary.json',seedSpace=SEED_SPACE,teams=['oracle'],at=26,mode='ready')
            put('senseModels/weights.npz')
            public=summarize(root,keys,40)['charge']
            self.assertEqual(public['auxiliary'][0][7:],[2,1,1,1,0,0])
            self.assertEqual(public['sense'],dict(profile=48,gear=32,ablate=16,guided=0,polish=0))
            self.assertEqual(sorted(r[3] for r in public['recent']),[11,11,12,13,14])
            self.assertEqual(sorted(r[2] for r in public['active']),['gear','profile'])
            self.assertFalse(summarize(root,keys,160)['charge']['active'])

    def test_live_totals_match_the_eligible_population(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = summarize(Path(tmp),ladder(read_catalog()),23)
        self.assertEqual(len(d['rows']),58)
        self.assertEqual(d['total'],2037)
        self.assertEqual(d['holdout'],433)
        self.assertEqual(d['targets'],[1979,1877,562])

    def test_compacted_checkpoint_retains_comparison_and_candidates_only(self):
        before=dict(team='frost',gold=3,phase=2,script='run',mean=23,at=42,half=1)
        record=dict(detail=dict(before,trace={'events':[]},alternatives=[],members=[]),
                    plan=['original'],shortlist=['next'],trials=[1])
        self.assertEqual(Campaign.compact(record),dict(detail=before,plan=['original'],shortlist=['next']))
        self.assertIn('trace',record['detail'])
