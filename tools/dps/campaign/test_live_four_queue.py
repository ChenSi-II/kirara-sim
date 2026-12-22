import json
import tempfile
import unittest
from pathlib import Path

from tools.dps.campaign.live.engine import SEED_SPACE
from tools.dps.campaign.live.workload import four_progress


class FocusTests(unittest.TestCase):
    def test_read_only_four(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            base = root/'goldFour'
            self.assertIsNone(four_progress(root,root,'engine',5))
            folder = base/'oracle'
            folder.mkdir(parents=True)
            cfg = dict(mode='polish',depth=32768,rounds=64,pilot=False,seedSpace=SEED_SPACE,engine='engine')
            (base/'settings.json').write_text(json.dumps(cfg))
            f = folder/'04.work'
            task = dict(team='oracle',gold=4,done=110,total=32768,epoch=1,rounds=64,
                        samples=220,at=5,mode='polish')
            f.write_text(json.dumps(task))
            data = four_progress(root,root,'engine',6)
            self.assertEqual(data['rows'][0],['oracle',[110,32768,1,64,220,5,0],None,None])
            self.assertEqual(len(data['rows']),7)
            self.assertEqual(data['published'],[0,0])
            task.update(mode='done',epoch=64,done=32768)
            f.write_text(json.dumps(task))
            self.assertIsNone(four_progress(root,root,'engine',6))
            (folder/'04.json.gz').touch()
            self.assertEqual(four_progress(root,root,'engine',6)['rows'][0][1][-1],1)
            for change in [dict(team='lily'),dict(gold=5),dict(at=29),dict(total=32767)]:
                f.write_text(json.dumps({**task,**change}))
                self.assertIsNone(four_progress(root,root,'engine',6))
