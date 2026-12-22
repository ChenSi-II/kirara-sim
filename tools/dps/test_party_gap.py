"""Reproducibility and isolation checks that do not invoke the simulator."""
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .campaign.live.builds import Pool
from .campaign.live.duet import pack
from .campaign.live.engine import stable_seed
from .campaign.live.party_benchmark import cases, replicate
from .campaign.live.party_gap import ALL, KEY, N, NAMES, attribution, cross, remap
from .campaign.live.party_gap_report import check, delta
from .campaign.live.party_gear import budgets, build, setup, pool_for, probes
from .campaign.live.party_joint import fresh
from .campaign.live.party_kits import kits
from .campaign.live.party_pilot import write
from .campaign.live.party_refine import fingerprint, nominations
from .campaign.live.party_scale import opening, progress, VERSION, WIDTH, STAGES
from .campaign.live.party_strings import compile_plan, portable
from .campaign.live.roster import BY_KEY, ROLES
from .campaign.live.rules import allocation, render


class PartyGapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        registry=patch.dict(ROLES)
        registry.start()
        cls.addClassCleanup(registry.stop)
        cls.c=setup(kits())

    def test_slot_remapping_retains_execution(self):
        old=Pool(BY_KEY['lily'],self.c)
        p=pack(old.seed(4),1,3,[7,20,24,29],8,0,1,1,4,0)
        new=pool_for(KEY,self.c)
        q=remap(new.team,p,old.team)
        self.assertNotEqual(old.team.names,new.team.names)
        self.assertEqual(render(p,old.team,120,1).split('active ')[1],
                         compile_plan(new,q,1).split('active ')[1])

    def test_factor_payments_and_supports(self):
        pool=pool_for(KEY,self.c)
        opts=budgets(tuple(pool.chars),4)
        b=next(b for b in opts if not sum(b[1::2]))
        a=build(pool,b)
        a=pool.switch_weapon(a,4,2,'thecatch',5)
        a=pool.switch_weapon(a,4,3,'sacrificialsword',5)
        p=pool.switch_weapon(a,4,2,'favoniuslance',5)
        p=pool.switch_weapon(p,4,3,'favoniussword',5)
        p=pack(p._replace(rotation=(5,1,1,2,3,0)),2,0,[2,16,29],1,2,0,1,3,0)
        self.assertEqual(cross(a,p,0),a)
        self.assertEqual(cross(a,p,ALL),p)
        for m in range(ALL+1):
            q=cross(a,p,m)
            self.assertEqual(q.rotation[0],(p if m&16 else a).rotation[0])
            self.assertEqual(q.rotation[2:5],(p if m&32 else a).rotation[2:5])
            self.assertEqual(len(q.rotation),len((p if m&64 else a).rotation))
            for slot in (2,3):
                self.assertEqual(q.members[slot].weapon,(p if m&(1<<slot) else a).members[slot].weapon)
            self.assertEqual(allocation(q,pool.team.names,self.c),b)
            self.assertEqual(compile_plan(pool,q,1).count(' char lvl='),4)

    def test_share_splits_interaction(self):
        data=[]
        for m in range(ALL+1):
            v=1000+3*(m&1)+8*int(m&6==6)
            data.append(dict(mask=m,mean=v,values=[v]*N))
        result=attribution(data)
        self.assertEqual(len(result),len(NAMES))
        for row,expected in zip(result,(3,4,4,0,0,0,0)):
            self.assertAlmostEqual(row['share'],expected)
            self.assertAlmostEqual(row['half'],0)

    def test_absent_support(self):
        pool=pool_for('alyosha+pingmo+xingqiu',self.c)
        a=next(probes(pool))
        p=pack(a,1,3,[7,29,20,29],8,0,5,1,4,0)
        with self.assertRaises(ValueError):
            compile_plan(pool,p,1)
        q=portable(pool.team,p)
        s=compile_plan(pool,q,1)
        self.assertNotIn('nicole',s)
        self.assertIn('delay(8)',s)
        self.assertEqual(q.members,p.members)
        self.assertEqual(portable(pool.team,q),q)
        for i in range(35):
            f=fresh(pool,a,Random(i))
            self.assertNotIn('nicole',compile_plan(pool,f,1))

    def test_no_specialization_for_the_compatible_composer(self):
        for key in cases():
            if 'nicole' not in key:
                continue
            pool=pool_for(key,self.c)
            for i in range(12):
                p=fresh(pool,next(probes(pool)),Random(i))
                self.assertEqual(compile_plan(pool,p,8),render(p,pool.team,120,8))

    def test_paired_uncertainty(self):
        a=dict(seed=9,n=3,values=[10,11,12],dps=11,se=.58)
        check(a)
        self.assertEqual(delta(a,{**a,'values':[7,8,9]}),dict(value=3,half=0))
        with self.assertRaises(ValueError):
            delta(a,{**a,'seed':8})
        with self.assertRaises(ValueError):
            check({**a,'dps':10})

    def test_restart_nominations_ignore_dps(self):
        self.assertEqual(len(set(replicate(i) for i in range(3))),3)
        pool=pool_for(KEY,self.c)
        p=next(probes(pool))
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            def fill(marker):
                for mode in ('joint','baseline'):
                    for i in range(3):
                        folder=root/(mode+str(i))
                        folder.mkdir(exist_ok=True)
                        write(folder/(KEY+'.json'),dict(key=KEY,checked=1536,rows=[
                            dict(plan=p,dps=marker) for _ in range(3)]))
                return nominations(root,KEY,self.c)
            first=fill(100)
            self.assertEqual(len(first),18)
            self.assertEqual(first,fill('unreadable'))

    def test_only_one_initial_configuration_changes(self):
        pool=Pool(BY_KEY['lily'],self.c)
        opts=budgets(tuple(pool.chars),4)
        rng=lambda:Random(stable_seed(VERSION,'lily','draw',1))
        a=opening(pool,opts,rng(),None)
        self.assertEqual(len(set(h for h,_ in a)),WIDTH)
        p=pack(a[0][1],1,3,[14,22,20,29],11,3,5,1,4,0)
        h=fingerprint(pool,p)
        b=opening(pool,opts,rng(),dict(plan=p,digest=h))
        self.assertEqual(a[:-1],b[:-1])
        self.assertNotEqual(a[-1],b[-1])
        self.assertEqual(b[-1],(h,p))

    def test_public_progress_omits_short_tests(self):
        with TemporaryDirectory() as tmp:
            out=Path(tmp)
            update=progress(out,out,['lily'],'cold')
            name=out/'kirara-scale-v1-cold.js'
            write(out/'lily-progress.json',dict(gen=3,samples=6976,top=99999))
            update()
            current=lambda:json.loads(name.read_bytes())[0]['teams'][0]
            self.assertEqual(current(),dict(key='lily',gen=3,samples=6976,done=False))
            write(out/'lily.json',dict(samples={'verify':1},results={str(j):dict(dps=j) for j in STAGES}))
            update()
            self.assertEqual(current()['dps'],list(STAGES))
            self.assertTrue(current()['done'])

    def test_path_can_take_detour(self):
        from .campaign.live.party_barrier import barrier
        scores=[1.0]*(ALL+1)
        scores[0]=10.0
        scores[3]=14.0
        scores[1]=scores[2]=2.0
        scores[4]=scores[5]=scores[7]=9.0
        path=barrier(scores,3)
        self.assertEqual(path,dict(floor=9,loss=1,path=[0,4,5,7,3]))
        with self.assertRaises(ValueError):
            barrier(scores[:-1])

    def test_alphabetical_cards_preserve_actor_mapping(self):
        from .campaign.live.party_scale_report import display
        team=BY_KEY['lily']
        pool=Pool(team,self.c)
        p=pool.seed(4)
        row=dict(plan=p,dps=200,se=1,cost=allocation(p,team.names,self.c),inBurst=30,n=2048,
                 hits=46,vapor=75,melt=0,rite=90,doubleE=2,share=[71,16,10,3],
                 burst=[4,5,6,0],excess=[0,1,2,3],field=dict(order=[2,1,3,0],field='AZ'))
        panel=display('lily',pool,row,self.c)
        self.assertEqual(panel['share'],[71,3,16,10])
        self.assertEqual(panel['order'],[3,2,1,0])
        self.assertEqual(panel['burst'],[4,0,5,6])
        self.assertEqual(row['share'],[71,16,10,3])

    def test_repeated_search_seed_separation(self):
        from .campaign.live.party_repeat import version, progress as more
        from .campaign.live.party_scale import PAIRS
        versions=[version(i) for i in (1,2,3)]
        self.assertEqual(versions[0],VERSION)
        seeds={stable_seed(v,k,'verify',0,0) for k in PAIRS for v in versions}
        self.assertEqual(len(seeds),3*len(PAIRS))
        with self.assertRaises(ValueError):
            version(4)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            sub=root/'2'
            sub.mkdir()
            write(sub/'lily-progress.json',dict(gen=64,samples=105408,top=999999))
            update=more(root,root,'early')
            update()
            get=lambda:json.loads((root/'kirara-scale-repeats-early.js').read_bytes())[0]['teams']
            self.assertEqual(len(get()),14)
            self.assertNotIn('dps',get()[0])
            self.assertNotIn('top',get()[0])
            write(sub/'lily.json',dict(key='lily',history=True,version=version(2),samples={'verify':2048},
                                       results={str(m):dict(dps=m) for m in STAGES}))
            update()
            self.assertEqual(get()[0]['dps'],list(STAGES))
            self.assertFalse(get()[7]['done'])

    def test_declared_cost_diversity_matches_full_ranking(self):
        from .campaign.live.party_extend import compact
        from .campaign.live.party_deep import choose
        rng=Random(513)
        for splits in [7,21,35]:
            rows=[]
            kept=[]
            cost=lambda i:i%splits
            for batch in range(25):
                extra=[(24*batch+i,rng.randrange(40)) for i in range(24)]
                rows.extend(extra)
                order=lambda x:-x[1]
                full=sorted(rows,key=order)
                kept=compact(sorted(kept+extra,key=order),cost)
                for count,diverse in [(12,5),(18,min(9,splits))]:
                    self.assertEqual(choose(full,cost,count,diverse),choose(kept,cost,count,diverse))

    def test_original_architecture_seed_link(self):
        from .campaign.live.party_extend import matched_seed
        for k in cases():
            self.assertNotEqual(matched_seed(k),stable_seed(replicate(0),k,'deep','verify'))
        self.assertEqual(matched_seed(KEY),stable_seed(VERSION,'lily','verify',0,0))

    def test_short_actions_keep_support_and_budget(self):
        from .campaign.live.party_cap import restrict,tasks
        from .campaign.live.duet import chain
        self.assertEqual(len(set(tasks())),24)
        for key in cases():
            pool=pool_for(key,self.c)
            p=next(probes(pool))
            self.assertIs(restrict(p),p)
            for i in range(20):
                a=fresh(pool,p,Random(i))
                b=restrict(a)
                self.assertEqual(a.members,b.members)
                self.assertEqual(a.rotation[:6],b.rotation[:6])
                self.assertEqual(a.rotation[12:14],b.rotation[12:14])
                self.assertEqual(len(chain(a.rotation)),2+b.rotation[8]+b.rotation[10])
                self.assertEqual(len(b.rotation),14)
                self.assertIs(restrict(b),b)
                self.assertIn('yanfei charge',compile_plan(pool,b,1))

    def test_online_reads_cold_lock_without_verification(self):
        from .campaign.live.party_online import start_point,seed,prepare,moves
        pool=Pool(BY_KEY['lily'],self.c)
        picks=list(probes(pool))
        p=fresh(pool,picks[0],Random(7))
        self.assertEqual(len({len(moves(t.rotation,pool.dims)) for t in [*picks,p]}),1)
        h=fingerprint(pool,p)
        self.assertEqual(fingerprint(prepare(pool),p),h)
        with TemporaryDirectory() as temp:
            base=Path(temp)
            spec=dict(version=VERSION,history=False,keys=['lily'])
            write(base/'spec.json',spec)
            rank=[dict(gen=j,visited=j*WIDTH,picks=[p],ranking=[(p,1)]) for j in STAGES]
            write(base/'lily-lock.json',rank)
            (base/'lily.json').write_bytes(b'not readable')
            self.assertEqual(start_point(base,'lily'),p)
            write(base/'spec.json',dict(spec,history=True))
            with self.assertRaises(ValueError):
                start_point(base,'lily')
            write(base/'spec.json',spec)
            rank[-1]['picks']=[picks[0]]
            write(base/'lily-lock.json',rank)
            with self.assertRaises(ValueError):
                start_point(base,'lily')
        self.assertNotEqual(seed('lily','verify'),seed('lily','choose'))
        self.assertNotEqual(seed('lily','verify'),stable_seed(VERSION,'lily','verify',0,0))

    def test_online_inputs_prior_history_only(self):
        from .campaign.live import party_online as algo
        pool=Pool(BY_KEY['lily'],self.c)
        base=next(probes(pool))
        bank=[(base._replace(rotation=(j,)),str(j)) for j in range(1,algo.WIDTH)]
        population=[(base,object())]
        records=[(base,'current'),*bank]
        hist=[object()]
        with patch.object(algo,'candidates',return_value=(records,'h')), \
             patch.object(algo,'OnlineInput') as enc, patch.object(algo,'rank') as net:
            enc.return_value.row.side_effect=lambda p:p.rotation
            net.return_value=(list(reversed(range(algo.WIDTH-algo.SHARED))),400)
            def batch(i,m):
                return algo.plan_batch(pool,base,population,[], 'lily',i,m,{},None,hist)
            self.assertEqual(batch(0,'direct'),batch(0,'online'))
            a,_=batch(1,'direct')
            net.assert_not_called()
            b,info=batch(1,'online')
            self.assertEqual(a[:algo.SHARED],b[:algo.SHARED])
            self.assertNotEqual(a[-1],b[-1])
            self.assertEqual(info['trained'],len(b))
            self.assertEqual(len(a),len(b))
            self.assertIs(net.call_args.args[0],hist)
            self.assertEqual(len(net.call_args.args[1]),algo.WIDTH-algo.SHARED)

    def test_staged_resume_is_independent_of_verification(self):
        from .campaign.live import party_scale as sc
        from .campaign.live import party_ladder as ladder
        from contextlib import redirect_stdout
        from io import StringIO
        class Fixture:
            def run(self,cfg,n,s,goal,detail):
                sig=stable_seed(s,cfg)%100000
                actor=dict(early=2*n,bursts=3*n,rate=0,critDamage=0,critable=0,
                           overflow=0,damage=1)
                return dict(n=n,mean=100000+sig,sd=0,members=[actor]*4,success=1,eligible=1,values=[100000+sig]*n)
        def stub(pool,p,raw,s):
            return dict(plan=p,dps=int(raw['mean']),values=[],seed=s)
        with TemporaryDirectory() as tmp, patch.object(sc,'STAGES',(1,2,3)), \
            patch.object(sc,'FINAL',2), patch.object(sc,'WIDTH',64), \
            patch.object(sc,'QUOTAS',(64,40,8)), patch.object(sc,'summarize',stub), \
            patch.object(sc.LOCAL,'bench',Fixture(),create=True), \
            patch.object(sc.LOCAL,'catalog',self.c,create=True), redirect_stdout(StringIO()):
            obj=Path(tmp)
            args=('lily',obj,None,lambda:None,ladder.VERSION)
            # Original continuous trajectory with deterministic synthetic scores.
            sc.run(*args)
            reference=json.loads((obj/'lily.json').read_bytes())
            state=None
            for gen in (1,2,3):
                state=json.loads(json.dumps(sc.run(*args,stop=gen,resume=state)))
                self.assertNotIn('results',state)
                self.assertEqual(state['path'],reference['path'][:gen])
                self.assertEqual(state['locks'],reference['locks'][:gen])
                self.assertEqual(len(set(state['visited'])),gen*64)
            state['visited'].pop()
            with self.assertRaises(ValueError):
                sc.run(*args,stop=3,resume=state)
    def test_ladder_never_selects_by_holdout(self):
        from .campaign.live.party_ladder import rank,counts,SIZES,STAGES,test_seed
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            for i,k in enumerate(('low','high')):
                write(path/(k+'-lock.json'),[dict(ranking=[[{},i]])])
                (path/(k+'.json')).write_bytes(b'no scores')
            self.assertEqual(rank(['low','high'],path),['high','low'])
        self.assertEqual(sum(counts(i) for i in range(3)),64*1536+3*2368+2*(512+512+2048))
        self.assertEqual(sum(SIZES),128)
        self.assertEqual(len({test_seed('test',i) for i in range(len(STAGES))}),3)
