"""Regression cases for the seven-team controlled search (no network access)."""
from collections import Counter
import gzip
from itertools import product
from math import isclose
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.catalyst import arms, grid, paired
from tools.dps.campaign.live.duet import PHRASES, chain, pack
from tools.dps.campaign.live.duet_net import Encoder, PAD, sheet
from tools.dps.campaign.live.duet_search import change, draw, extend, script_id
from tools.dps.campaign.live.duet_tune import VERSION, catalyst_bases, catalyst_opening
from tools.dps.campaign.live.engine import SEED_SPACE
from tools.dps.campaign.live.network import NICOLE
from tools.dps.campaign.live.ranker import holdout
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rules import cost, render, validate
from tools.dps.campaign.live.run import encode, ordered_offers
from tools.dps.campaign.live.search import STAGES, combine, inputs_key


class NicoleInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = read_catalog()
        cls.pools = {k:Pool(BY_KEY[k],cls.c) for k in sorted(NICOLE)}

    def test_schedule(self):
        points = [(k,g) for k,p in self.pools.items() for g in range(p.low,p.high+1)]
        self.assertEqual(len(points),225)
        self.assertEqual(sum(holdout(self.pools[k],g) for k,g in points),48)

    def test_chain(self):
        for pool in self.pools.values():
            base = pool.seed(12)
            for length in range(2,11):
                phrase = [length] + [(3*i+length)%len(PHRASES) for i in range(1,length)]
                p = pack(base,3,1,phrase,1,length,1,3,4,3)
                validate(p,pool.team,self.c,12)
                self.assertEqual(tuple(phrase),chain(p.rotation))
                self.assertEqual(len(p.rotation),length+16)
                a = render(p,pool.team,120,1)
                self.assertEqual(script_id(a),script_id(render(p,pool.team,120,2)))
                changed = script_id(a)!=script_id(render(p,pool.team,120,1,5))
                self.assertEqual(changed,bool({'pingmo','qingping'}.intersection(pool.team.names)))
                for bad in (p.rotation[:17],p.rotation+(1,)*10,(*p.rotation[:-1],len(PHRASES))):
                    with self.assertRaises(ValueError):
                        validate(p._replace(rotation=bad),pool.team,self.c,12)

    def test_crossing_6_14_18_26_fields(self):
        rng = Random(231)
        for pool in self.pools.values():
            p = pool.seed(8)
            short = pack(p,1,3,[0,5],0,0,2,4,4,1)
            long = pack(p,0,2,[15]+[29]*9,7,6,2,4,4,1)
            bank = [p,short._replace(rotation=short.rotation[:14]),short,long]
            for a,b in product(bank,repeat=2):
                for q in combine(a,[b],rng):
                    validate(q,pool.team,self.c,8)
            for i in range(81):
                q = draw(pool,p,bank,rng,i)
                validate(q,pool.team,self.c,8)
                r = change(pool,q,extend(p,rng.choice(bank),rng),rng)
                validate(r,pool.team,self.c,8)
                self.assertEqual(q.members,r.members)

    def test_legal_price_classes_and_equal_grid(self):
        rng = Random(7)
        for p in self.pools.values():
            self.assertEqual((len(p.free[0]),len(p.paid[0])),(10,10))
            for g in sorted({p.low,p.low+1,7,8,11,12,15,16,p.high-5,p.high-4,p.high}):
                for start in (p.seed(g),p.seed(g,rng)):
                    seen=set()
                    for base in catalyst_bases(p,g,start,[start],rng):
                        validate(base,p.team,self.c,g)
                        seen.add(base.members[0].weapon in p.paid[0])
                        for q in arms(p,base):
                            self.assertEqual(q.members[1:],base.members[1:])
                            self.assertEqual(cost(q,p.team.names,self.c),g)
                            self.assertEqual(q.rotation,base.rotation)
                            validate(q,p.team,self.c,g)
                    expected = ({True} if g>p.low else set()) | ({False} if g<=p.high-5 else set())
                    self.assertEqual(seen,expected)
            plans,width=catalyst_opening(p,8,p.seed(8),[],rng,900)
            freq=Counter(v.members[0].weapon for v in plans)
            self.assertEqual(len(freq),20)
            self.assertEqual(set(freq.values()),{width})
            self.assertEqual(len(plans),len(set(plans)))
            for g in (p.low,12,p.high):
                v=p.seed(g)
                rows=list(grid(p,g,v,80))
                self.assertEqual(len(set(rows)),80)
                self.assertEqual(rows[0],v)
                for r in rows:
                    validate(r,p.team,self.c,g)

    def test_paired_sign(self):
        self.assertEqual(paired([4,5,6],[3,4,5]),[1.,0.,.25])
        self.assertTrue(isclose(paired([3,4,5],[4,5,6])[2],-.2))
        with self.assertRaises(ValueError):
            paired([5],[1,2])

    def test_representation_includes_actions_and_gear(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('optional CPU training dependency')
        pool = self.pools['lily']
        p = pool.seed(12)
        first = pack(p,3,1,[0,1,4,30],2,3,1,1,2,0)
        second = pack(p,3,1,[0,4,1,30],2,3,1,1,2,0)
        encoder = Encoder(pool)
        x,t = encoder.batch(p.members,[first.rotation,second.rotation])
        self.assertEqual(x.shape,(2,encoder.width))
        self.assertEqual(t.shape,(2,10))
        self.assertTrue((t[0,4:]==PAD).all())
        self.assertTrue((x[0]==x[1]).all())
        self.assertFalse(np.array_equal(t[0],t[1]))
        v = list(grid(pool,12,p,2))[-1]
        self.assertNotEqual(list(sheet(p.members)),list(sheet(v.members)))
        y,_ = encoder.batch(v.members,[first.rotation])
        self.assertFalse(np.array_equal(x[0],y[0]))

    def test_handoff_rejects_wrong_engine_missing_budget_and_duplicate(self):
        key = 'fable'
        p = self.pools[key]
        rows = [dict(team=key,gold=g,options=[p.seed(g)],
                     stats=dict(nominees=1,measured=200,warm=5,sampled=500,model='a'*64))
                for g in range(p.low,p.high+1)]
        with TemporaryDirectory() as tmp:
            f = Path(tmp)/'offers.gz'
            def load(r,engine='a'*64):
                d=dict(version=VERSION,seedSpace=SEED_SPACE,phase=3,engine=engine,items=r)
                f.write_bytes(gzip.compress(encode(d)))
                return ordered_offers(f,self.pools,[key],'a'*64)

            self.assertEqual(len(load(rows)),len(rows))
            for subset in (rows[:-1],rows+rows[:1]):
                with self.assertRaises(ValueError):
                    load(subset)
            with self.assertRaises(ValueError):
                load(rows,'b'*64)
            other = dict(rows[0],options=rows[1]['options'])
            with self.assertRaises(ValueError):
                load([other,*rows[1:]])

    def test_handoff_hash_only_uses_candidates(self):
        p = self.pools['lily']
        old = dict(plan=p.seed(12))
        def value():
            return inputs_key(p,12,STAGES[3],old,None,None,None)
        before=value()
        old['ordered']=dict(options=[p.seed(12,Random(7))],stats={'used':10})
        after=value()
        self.assertNotEqual(before,after)
        old['ordered']['stats']['used']=100
        self.assertEqual(after,value())


    def test_focus_and_scoped_assets(self):
        from tools.dps.campaign.live.study_scope import selected,index_path
        allowed=list(p.team for p in self.pools.values())
        sub=selected('oracle,fable',allowed)
        path=index_path(Path('here'),'results.js',sub,allowed)
        self.assertEqual(path,index_path(Path('here'),'results.js',sub[::-1],allowed))
        self.assertNotEqual(path,index_path(Path('here'),'results.js',allowed,allowed))
        for invalid in ('','oracle,oracle','lily,','other'):
            with self.assertRaises(ValueError):
                selected(invalid,allowed)

    def test_worker_totals_do_not_double_count(self):
        from tools.dps.campaign.live.workload import charge_progress
        from tools.dps.campaign.live.duet_search import file_at, work_at
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            base=root/'duetCorpus'
            (base/'lily').mkdir(parents=True)
            info=dict(seedSpace=SEED_SPACE,depth=2048,rounds=16,parents=3,n=2)
            (base/'settings.json').write_bytes(encode(info))
            def run(folder,g,mode,ts,n):
                target=root/folder
                (target/'lily').mkdir(exist_ok=True,parents=True)
                work_at(target,'lily',g).write_bytes(encode(dict(team='lily',gold=g,mode=mode,
                     at=ts,done=2,total=10,epoch=1,rounds=1,samples=n,private=1234567)))
                if mode=='done':
                    file_at(target,'lily',g).write_bytes(b'complete')
            run('duetCorpus',2,'done',5,4096)
            run('duetCorpus',3,'corpus',1000,1800)
            run('duetTune',4,'tune',800,12)
            run('weaponTable',5,'weapons',999,1300)
            run('weaponTable',6,'done',10,7920)
            run('duetDuel',7,'corpus',1000,1333)
            limits={'lily':range(2,35)}
            work=charge_progress(root,limits,1010)
            self.assertEqual(work['samples'],dict(corpus=5896,tune=0,final=0,duel=0,weapons=9220,curve=0))
            self.assertEqual([a[2] for a in work['active']],['corpus','weapons'])
            self.assertEqual(work['auxiliary'][0][1],1)
            self.assertNotIn(b'private',encode(work))
            self.assertEqual(work['recent'],[[10,'lily',6,5,7920],[5,'lily',2,0,4096]])
            run('checksmarginal',2,'done',988,800)
            run('checksmarginal',3,'done',989,256)
            run('checksquest',4,'quest',990,0)
            run('checkstechnique',5,'done',991,128)
            moved=charge_progress(root,limits,1010)
            self.assertEqual(moved['auxiliary'][0],['lily',1,0,1,0,1,0])
            self.assertEqual(moved['post'],dict(marginal=256,quest=0,technique=128,follow=0))
            self.assertEqual(moved['recent'][:2],[[991,'lily',5,9,128],[989,'lily',3,7,256]])
            self.assertEqual(moved['active'][-1][2],'quest')
            run('checksfollow',4,'done',1000,1536)
            run('checksfollow',2,'follow',1005,192)
            test=charge_progress(root,limits,1010)
            self.assertEqual(test['post']['follow'],1728)
            self.assertEqual(test['auxiliary'][0][-1],1)
            self.assertEqual(test['recent'][0],[1000,'lily',4,10,1536])
            self.assertEqual(test['active'][0][2],'follow')
            stale=charge_progress(root,limits,1200)
            self.assertFalse(stale['active'])
            self.assertEqual(stale['samples']['corpus'],4096)


    def test_throughput_resets_on_stale_data_and_regressions(self):
        from tools.dps.campaign.live.workload import sample_window
        def put(h,t,n):
            return sample_window(h,dict(ts=t,charge=dict(samples={'tune':n},post={'quest':120})))
        history=put([],100,100)
        self.assertEqual(put(history,116,400),[[100,220],[116,520]])
        self.assertEqual(put(history,180,710),[[180,830]])
        self.assertEqual(put(history,116,50),[[116,170]])
        for i in range(60):
            history=put(history,130+i*16,500+i*64)
        self.assertEqual(len(history),31)


    def test_append_only_observations_and_counter_index(self):
        from tools.dps.campaign.live.duet_progress import extend, totals, N, VERSION
        from tools.dps.campaign.live.workload import latest_match
        points=[]
        for gold,(same,delta) in enumerate([(False,4),(False,1),(False,-3),(True,0)],2):
            points.append(dict(team='lily',gold=gold,seed=1,old=dict(mean=100),
                tests=[dict(same=same,delta=delta,ratio=delta/100,half=1)]))
        conf=dict(version=VERSION,seedSpace=SEED_SPACE,engine='x',n=N,at=100)
        old=dict(**conf,points=points,summary=[totals(points,i) for i in range(2)],samples=N*8)
        self.assertEqual(old['summary'][0],dict(count=4,up=1,down=1,same=1,uncertain=1,median=.005))
        extend(old,old)
        altered=dict(old,points=[*points[:-1],dict(points[-1],tests=[points[0]['tests'][0]])])
        with self.assertRaises(ValueError):
            extend(old,altered)
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'kirara-120-c1-advance.js'
            path.write_bytes(encode([old]))
            self.assertEqual(latest_match(path.parent,'x')['counts'][0],[4,1,1,1,1])
            self.assertIsNone(latest_match(path.parent,'y'))
            path.write_bytes(encode([dict(old,samples=N)]))
            self.assertIsNone(latest_match(path.parent,'x'))



    def test_catalyst_ledger_scope_and_columns(self):
        from tools.dps.campaign.live.catalyst_archive import (REPORT, dataset, request,
                rows_for_trace, table_headers, gear_rows)
        key='lily'
        pool=self.pools[key]
        gold=25
        source=pool.seed(gold)
        w=source.members[0]
        meta=dict(version=REPORT,seedSpace=SEED_SPACE,teams={key:dict(golds=[gold])},
                  pilot=True,phase=1,counts=dict(budgets=1))
        self.assertEqual(dataset(meta),[(key,gold)])
        with self.assertRaises(ValueError):
            dataset(dict(meta,pilot=False,phase=3))
        with self.assertRaises(ValueError):
            dataset(dict(meta,teams={key:dict(golds=[gold,gold])},counts=dict(budgets=2)))
        q=request(pool,gold,source,256,11)
        self.assertEqual((q['n'],q['seed'],q['detail'],q['config']),
                         (256,11,True,render(source,pool.team,120,256)))
        rows=gear_rows(pool,gold,source,80)
        self.assertEqual(len(set(encode(r) for r in rows)),80)
        self.assertEqual(rows[0],[w.artifact,w.mains,w.rolls])
        stages=[dict(weapon=w.weapon,rank=w.refine,calls={w.weapon:[6,40,3,2,1,101]},joint={}),
                dict(weapon=w.weapon,rank=w.refine,calls={w.weapon:[5,32,3,1,1,90]},
                     joint={'surfsup':[45,3,1,22]})]
        history=dict(teams={key:{str(gold):stages}},
                     gear={k:[k] for k in {w.weapon,'surfsup'}})
        tables=table_headers()
        self.assertEqual(rows_for_trace(history,key,gold,1,tables),stages[-1])
        self.assertTrue(all(len(r)==len(tables['selection'][0]) for r in tables['selection']))
        self.assertIn([22,45,3,1],[r[-4:] for r in tables['selection']])



    def test_followups_only_replace_second_branch(self):
        from tools.dps.campaign.live.duet_follow import branches, LABELS
        from tools.dps.campaign.live.duet_follow_report import first_window
        self.assertEqual(len(LABELS),8)
        for pool in self.pools.values():
            base=pool.seed(8)
            self.assertEqual(branches(base),(None,[]))
            for end,after in ((0,0),(6,4),(11,0),(21,3)):
                p=pack(base,5,1,[0,3,8,9],end,after,0,1,3,2)
                active,opts=branches(p)
                self.assertEqual(opts[active],p)
                self.assertEqual(len(opts),8)
                self.assertEqual(opts[0].rotation[11],0)
                for q in opts:
                    validate(q,pool.team,self.c,8)
                    self.assertEqual(q.members,p.members)
                    self.assertEqual(q.rotation[:11],p.rotation[:11])
                    self.assertEqual(q.rotation[12:],p.rotation[12:])
                self.assertEqual(len({render(t,pool.team,120,1) for t in opts}),8)
            short=pack(base,5,1,[0,3],0,0,0,1,3,2)
            idx,opts=branches(short)
            self.assertEqual(opts[idx],short)
            self.assertEqual(opts[4].rotation[14],2)
        events=[[4,0,'burst',0,False],[6,0,'skill',0,True],[60,0,'skill',0,True],
                [61,1,'skill',0,True],[88,0,'hitZ',123,'vape']]
        self.assertEqual(first_window(events),[events[j] for j in (0,1,2,4)])
        self.assertEqual(first_window(events[:2]),[])


if __name__=='__main__':
    unittest.main()
