"""The comparison changes only the intended qixuan switches."""
import unittest
from tools.dps.campaign.live.quest import disabled, groups, summarize, AFFECTED
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.rules import render


class PreviewSwitchTests(unittest.TestCase):
    def test_does_not_modify_support_inputs_or_party_builds(self):
        catalog = read_catalog()
        self.assertEqual(len(AFFECTED),55)
        self.assertEqual(list(groups(BY_KEY['whiteheron'])), [('all', ['shenhe'])])
        for t in AFFECTED:
            s=render(Pool(t,catalog).seed(8),t,120,128)
            for _,off in groups(t):
                cfg=disabled(s,off)
                self.assertEqual(s,cfg.replace(' +params=[qixuan=0]',''))
                self.assertEqual([row.split(' ')[0] for row in cfg.splitlines()
                                  if 'qixuan=0' in row],off)
            with self.assertRaises(ValueError):
                disabled(s,['invalid'])
        self.assertEqual(list(groups(BY_KEY['relay'])), [('all',['qingping'])])
        self.assertFalse(list(groups(BY_KEY['crown'])))

    def test_diagnostic_uses_enabled_minus_disabled(self):
        def result(values,frames):
            return dict(values=values,frames=frames,skills=[5,5,5,5],bursts=[4,0,0,1],
                        damage=[120*sum(values),0,0,0],eligible=4,success=2)
        t=BY_KEY['ink']
        d=dict(team=t.key,gold=8,at=10,phase=3,mean=100,n=4,scenes=[dict(seed=1122)],
               script='options iteration=4;\nactive yanfei;')
        rec=dict(detail=d,values=[[99,101,102,98]])
        raw=dict(on=result([99,101],200),driver=result([90,95],0),all=result([40,42],0))
        out=summarize(t,rec,2,raw)
        self.assertEqual(out['all']['delta'],59)
        self.assertEqual(out['all']['half'],0)
        self.assertEqual(out['driver']['delta'],7.5)
        self.assertEqual(out['on']['q'][0],2)
        raw['all']['frames']=1
        with self.assertRaisesRegex(ValueError,'no major rite'):
            summarize(t,rec,2,raw)
        raw['on']['values'][0]=101
        with self.assertRaisesRegex(ValueError,'locked reference'):
            summarize(t,rec,2,raw)


if __name__ == '__main__':
    unittest.main()
