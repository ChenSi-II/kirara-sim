from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .test_party_value import Stub
from .campaign.live import party_value_order as perm
from .campaign.live.party_deep import read
from .campaign.live.party_gear import setup,pool_for
from .campaign.live.party_kits import kits
from .campaign.live.party_value import sweep
from .campaign.live.party_value_policy import checksum
from .campaign.live.party_value_run import directory,simulate,key_paths
from .campaign.live.party_value_search import per_team,wide_pool
from .campaign.live.roster import ROLES


class OrderTests(unittest.TestCase):
    def setUp(self):
        temp=patch.dict(ROLES)
        temp.start()
        self.addCleanup(temp.stop)
        self.c=setup(kits())
        self.k='ganyu+nicole+shenhe'

    def test_uniform_offset(self):
        free=[]
        paid=[]
        for i in range(12):
            p=wide_pool(self.k,self.c)
            a=wide_pool(self.k,self.c)
            pair=perm.rotate(p,i)
            free.append(pair[0][1])
            paid.append(pair[1][1])
            self.assertEqual(a.free[1:],p.free[1:])
            self.assertEqual(a.paid[1:],p.paid[1:])
            self.assertEqual(set(a.free[0]),set(p.free[0]))
            self.assertEqual(set(a.paid[0]),set(p.paid[0]))
        self.assertEqual(len(set(free)),12)
        self.assertEqual(len(set(paid)),12)

    def test_shared_seeds_and_opening(self):
        from .campaign.live.party_value_order_report import audit
        job=sweep(self.k,pool_for(self.k,self.c),Stub())
        with TemporaryDirectory() as folder,patch.object(perm,'STOP',0), \
                patch('tools.dps.campaign.live.party_value_order_report.STOP',0):
            source=Path(folder)/'original'
            target=Path(folder)/'control'
            for d in (source,target):
                directory(d,0).mkdir(parents=True)
            current=Stub()
            simulate(source,0,job,self.c,current,lambda *a:None)
            info=dict(index=2,pairs=perm.rotate(wide_pool(self.k,self.c),2),
                      lock=checksum(read(key_paths(source,0,self.k)[1])))
            trial=Stub()
            perm.one(job,self.c,target,info,trial)
            self.assertEqual(current.calls,trial.calls)
            self.assertEqual(current.count,per_team(0))
            perm.one(job,self.c,target,info,trial)
            self.assertEqual(current.count,trial.count)
            records=audit(job,self.c,source,target,info)
            self.assertEqual(len(records),3)
            self.assertEqual(records[0]['original']['first'],0)
            self.assertGreater(records[1]['original']['first'],0)
            self.assertGreater(records[1]['rotated']['first'],0)
            info['index']+=1
            with self.assertRaisesRegex(ValueError,'confounded'):
                audit(job,self.c,source,target,info)


if __name__=='__main__':
    unittest.main()
