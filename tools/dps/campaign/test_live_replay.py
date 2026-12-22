"""A replay from a partial round is useful only for the same published command."""
import copy
import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from tools.dps.campaign.live.run import encode
from tools.dps.campaign.live.verify_bundle import compare_observation, replay_scene


class ResponseTests(unittest.TestCase):
    def test_replay_rechecks_full_response_and_pins_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            trace={'events': [[10,1,'attack',-1,False]]}
            d=dict(script='rotation', scenes=[dict(seed=24)], trace=trace, team='ink',gold=1,n=128,phase=0)
            bench=Mock()
            bench.run.return_value=dict(values=[100,104],n=2,mean=102,trace=dict(trace,particleCount=38))
            first=replay_scene(d,[100,104],bench,'engine-a',2,folder)
            self.assertEqual(first,dict(points=1,samples=2,full=0,savedSamples=0))
            self.assertEqual(replay_scene(d,[100,104],None,'engine-a',2,folder)['savedSamples'],2)
            bench.run.assert_called_once_with('rotation',2,24,'vaporize',True)
            with self.assertRaisesRegex(ValueError,'command mismatch'):
                replay_scene(dict(d,script='new'),[100,104],None,'engine-a',2,folder)
            with self.assertRaisesRegex(ValueError,'command mismatch'):
                replay_scene(d,[100,104],None,'engine-b',2,folder)
            with self.assertRaisesRegex(ValueError,'seed 24'):
                replay_scene(d,[99,105],None,'engine-a',2,folder)
            f,=folder.glob('*/*.gz')
            obj=json.loads(gzip.decompress(f.read_bytes()))
            obj['response']['values'][0]=102
            f.write_bytes(gzip.compress(encode(obj)))
            with self.assertRaisesRegex(ValueError,'checksum'):
                replay_scene(d,[100,104],None,'engine-a',2,folder)

    def test_diagnostics_compare_full_trace_and_named_sources(self):
        item=dict(yanfei=dict(doubleCast=33,doubleHit=30), events=[[1,0,'skill',-1,True]],
                  sources={'attack':150.05}, unobserved=None)
        actual=copy.deepcopy(item)
        compare_observation(item,actual,'point')
        actual['yanfei']['doubleHit']+=1
        with self.assertRaisesRegex(ValueError,'doubleHit'):
            compare_observation(item,actual,'point')
        actual=copy.deepcopy(item)
        del actual['sources']['attack']
        with self.assertRaisesRegex(ValueError,'fields'):
            compare_observation(item,actual,'point')


if __name__=='__main__':
    unittest.main()
