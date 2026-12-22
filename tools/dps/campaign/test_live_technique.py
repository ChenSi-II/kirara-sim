"""Paired signals and the cheaper configuration limits in the hand tests."""
import copy
from hashlib import sha256
import os
from pathlib import Path
import unittest

from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.controls import experiment
from tools.dps.campaign.live.engine import Bench, Evaluator
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rules import cost, validate, render
from tools.dps.campaign.live.technique import (
    COUNT, SUBJECTS, analyze, effects, hutao_pair, run_grid, table,
)


class TechniqueTests(unittest.TestCase):
    def test_interaction_uses_each_four_cell_block(self):
        noise = [3, -3] * (COUNT//2)
        raw = [[[100+t for t in noise], [120-t for t in noise]],
               [[170+t for t in noise], [185-t for t in noise]]]
        arms, pairs = effects(raw)
        self.assertEqual(arms, [[70,0], [65,0]])
        self.assertEqual(len(pairs),1)
        i,j,a,ha,b,hb,c,hc = pairs[0]
        self.assertEqual((i,j,a,b,c,hc), (0,1,20,15,-5,0))
        self.assertGreater(ha,0)
        self.assertEqual(ha,hb)
        raw[0][0].pop()
        with self.assertRaises(ValueError):
            effects(raw)
        raw[0][0].append(float('nan'))
        with self.assertRaises(ValueError):
            effects(raw)

    def test_zero_and_one_pair_uses_same_legal_build_at_every_price(self):
        catalog = read_catalog()
        budgets = 0
        adjusted = set()
        for key in SUBJECTS:
            t = BY_KEY[key]
            if t.names[0] != 'hutao':
                continue
            pool = Pool(t,catalog)
            for g in range(pool.low,pool.high+1):
                start = pool.seed(g)
                (a,b), changes = hutao_pair(start,t,catalog,g)
                base = g-max(0,start.members[0].cons-1)
                self.assertEqual(cost(a,t.names,catalog),base)
                self.assertEqual(cost(b,t.names,catalog),base)
                self.assertEqual(a.change(0,cons=1),b)
                self.assertEqual(a.rotation,start.rotation)
                validate(a,t,catalog,base)
                validate(b,t,catalog,base)
                if changes:
                    adjusted.add(g)
                for original, current in zip(start.members,a.members):
                    self.assertEqual(original.weapon, current.weapon)
                    self.assertEqual(original.refine, current.refine)
                    self.assertEqual(original.mains, current.mains)
                    self.assertEqual(original.artifact, current.artifact)
                    self.assertLessEqual(current.level, original.level)
                    self.assertEqual(set(dict(original.rolls)),set(dict(current.rolls)))
                    for k,n in current.rolls:
                        self.assertLessEqual(n,dict(original.rolls)[k])
                budgets += 1
        self.assertTrue({8,12,16}<=adjusted)
        self.assertEqual(budgets,163)

    def test_tagged_scripts_retain_support_order_and_opener(self):
        catalog = read_catalog()
        for k in SUBJECTS:
            t = BY_KEY[k]
            pool = Pool(t,catalog)
            plan = pool.seed(12)
            text = render(plan,t,120,1024)
            rec = dict(plan=plan, detail=dict(duration=120,script=text,team=k,n=1024,phase=3,
                       gold=12,at=10,scenes=[dict(seed=135)],actions=dict(n=128),mean=1))
            info,scripts = table(t,rec,catalog)
            self.assertEqual(info['origin'],sha256(text.split('\n',1)[1].encode()).hexdigest()[:16])
            self.assertEqual(info['seed'],135)
            self.assertEqual(len(scripts),2)
            self.assertEqual(len(scripts[0]),6 if t.names[0]=='hutao' else 2)
            self.assertEqual(len(set(scripts[0]+scripts[1])),2*len(scripts[0]))
            if t.names[0]=='yanfei':
                self.assertEqual(info['price'],[12,12])
                self.assertNotIn('.yanfei.skill.cd <= 76',scripts[0][0])
                self.assertIn('.yanfei.skill.cd <= 76',scripts[1][0])
            else:
                self.assertIn('&& .stam >= 26',scripts[0][0])
                self.assertNotIn('&& .stam >= 26',scripts[1][0])
            rec['detail']['script'] += 'wait(100);'
            with self.assertRaises(ValueError):
                table(t,rec,catalog)

    @unittest.skipUnless(os.environ.get('KIRARA_BENCH'), 'requires the 120s simulator')
    def test_cached_yanfei_cells_are_bound_to_the_unchanged_plan(self):
        bench = Bench(Path(os.environ['KIRARA_BENCH']))
        try:
            catalog = read_catalog()
            team = BY_KEY['ink']
            pool = Pool(team,catalog)
            ev = Evaluator(pool,1,bench,'review',lambda *_:None)
            plan = pool.seed(1)
            score = ev.evaluate(plan,COUNT,'verify',detail=True)
            rec = ev.output(plan,score,3,[],[])
            rec['detail']['actions'],rec['inputValues'] = experiment(ev,plan,rec['values'][0])
            info,scripts = table(team,rec,catalog)
            # All four columns already exist. No simulator should be necessary.
            raw = run_grid(team,rec,info,scripts,None)
            data = analyze(team,rec,info,scripts,raw,bench,2)
            self.assertEqual(data['simulated'],0)
            changed = copy.deepcopy(raw)
            changed['rows'][0][0]['values'][0] += 200
            with self.assertRaisesRegex(ValueError,'cached control'):
                analyze(team,rec,info,scripts,changed)
        finally:
            bench.close()


if __name__=='__main__':
    unittest.main()
