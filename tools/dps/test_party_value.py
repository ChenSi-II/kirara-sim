"""Data contracts and structural checks. No simulator or fit() is run here."""
from itertools import islice
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .campaign.live.engine import stable_seed
from .campaign.live.party_deep import read
from .campaign.live.party_gear import setup,pool_for,build,budgets
from .campaign.live.party_kits import kits
from .campaign.live.party_strings import compile_plan
from .campaign.live.party_value import (GOLD,setup_job,sweep,unpack,spend,audition,take,save)
from .campaign.live.party_value_buy import inspect,purchases,invoice,pin,config
from .campaign.live.party_value_policy import (TRAIN,HOLD,QUOTA,METHODS,SEATS,partition,
                                                gate,features,decisions,checksum)
from .campaign.live.party_value_run import bind,locks,simulate,key_paths,directory,Heartbeat
from .campaign.live.party_value_search import (STAGES,VERIFY,per_team,start,choose,RACE,
                                              evolve,init_state,restore,wide_pool)
from .campaign.live.roster import ROLES


class Stub:
    """Stable CPU-free policy ordering with independent verification toggles."""
    def __init__(self):
        self.count=0
        self.flip=False
        self.calls=[]
    def run(self,cfg,n,s,goal,detail=False):
        self.count+=n
        self.calls.append((s,n,detail))
        val=100000+stable_seed(s,cfg)%100000
        if self.flip and detail:
            val=300000-val
        actor=dict(early=2*n,bursts=3*n,rate=0,critDamage=0,critable=0,overflow=0,damage=30*n*val)
        return dict(mean=val,sd=0,n=n,success=1,eligible=1,members=[actor]*4,
                    values=[val]*n if detail else [],riteFrames=n*7200,reactions={},
                    trace=dict(particleCount=19*n,extra={},yanfei=dict(groups={
                        'a':dict(hits=n,during=n,vaped=n,melted=0)},doubleHit=0)))


class AutonomousTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reg=patch.dict(ROLES)
        reg.start()
        cls.addClassCleanup(reg.stop)
        cls.data=kits()
        cls.c=setup(cls.data)
        cls.meta=setup_job(cls.data,cls.c)
        cls.keys=cls.meta['teams']
        cls.examples=['ganyu+nicole+shenhe','nicole+pingmo+xingqiu','bennett+nicole+thoma']

    def survey(self,k):
        pool=pool_for(k,self.c)
        s=Stub()
        job=sweep(k,pool,s)
        self.assertEqual(s.count,sum(job['samples'].values()))
        return pool,job

    def test_distinct_combinations(self):
        self.assertEqual(len(set(self.keys)),3403)
        self.assertEqual(len(set().union(*(k.split('+') for k in self.keys))),84)
        self.assertTrue(all('nicole' in k.split('+') and 'yanfei' not in k for k in self.keys))
        self.assertEqual(self.meta['counts'],{'3':28197,'4':80073,'5':191324})
        self.assertEqual(sum(self.meta['trials'].values()),2142092)

    def test_landing_when_elevated(self):
        for k in ('durin+nicole+xianyun','faruzan+nicole+odette','collei+kaedeharakazuha+nicole'):
            pool=pool_for(k,self.c)
            cfg='\n'.join(compile_plan(pool,p,1) for p in audition(k,pool))
            self.assertGreater(cfg.count('yanfei jump;'),0)
            count=cfg.count('yanfei jump;')
            self.assertEqual(cfg.count('if .airborne { yanfei high_plunge; }'),
                             count*(2 if 'odette' in k else 0 if 'collei' in k else 1))
            self.assertEqual(cfg.count('wait(11);'),count if 'odette' in k else 0)

    def test_survey_integrity_and_opening_prices(self):
        for key in self.examples:
            pool,job=self.survey(key)
            warm=unpack(job,pool)
            for g in GOLD:
                opts=budgets(tuple(pool.chars),g)
                self.assertEqual(set(spend(pool,p) for p,_ in islice(
                    start(pool,opts,warm,Random(2)),2+len(opts))),set(opts))
                self.assertEqual(len(warm[g]),2)
                self.assertEqual(sum(spend(pool,warm[g][0])),g)
            job['levels'][1]['options'][0]['digest']='not the same policy'
            with self.assertRaisesRegex(ValueError,'retained policy'):
                unpack(job,pool)

    def test_purchase_options_fixed_script_and_receipt(self):
        count=0
        for k in self.examples:
            pool=pool_for(k,self.c)
            for g in GOLD[:2]:
                for b in budgets(tuple(pool.chars),g):
                    p=build(pool,b)
                    buy=list(purchases(pool,p))
                    self.assertEqual(len(set(invoice(pool,q) for q in buy)),len(buy))
                    expected=sum(pool.chars)+sum(1 if b[2*i+1] else len(pool.paid[i]) for i in range(4))
                    self.assertEqual(len(buy),expected)
                    for q in buy:
                        j=inspect(pool,p,q)
                        self.assertEqual(spend(pool,q)[j],b[j]+1)
                        self.assertEqual(invoice(pool,pin(pool,p,q)),invoice(pool,q))
                        self.assertEqual(sum(spend(pool,q)),g+1)
                        count+=1
                    for q in buy[:1]+buy[-1:]:
                        direct=config(pool,q,3,g+1,p).splitlines()
                        old=compile_plan(pool,p,3,g).splitlines()
                        self.assertEqual(len(old),len(direct))
                        self.assertEqual(sum(a!=b for a,b in zip(old,direct)),1)
                    fake=q._replace(rotation=((q.rotation[0]+1)%6,*q.rotation[1:]))
                    with self.assertRaises(ValueError):
                        inspect(pool,p,fake)
        self.assertGreater(count,1000)

    def test_actual_constellation_branch_frozen(self):
        pool=pool_for('nicole+thoma+yelan',self.c)
        b=next(b for b in budgets(tuple(pool.chars),3) if b[-2]==1)
        p=build(pool,b)
        p=p._replace(rotation=(*p.rotation[:4],2,0))
        q=p.change(3,cons=1)
        def actions(t):
            return t.split('\nactive ')[1]
        self.assertNotEqual(actions(compile_plan(pool,p,1,3)),actions(compile_plan(pool,q,1,4)))
        self.assertEqual(actions(compile_plan(pool,p,1,3)),actions(config(pool,q,1,4,p)))

    def test_selection_has_no_old_names_or_test_leakage(self):
        test=partition(self.keys)
        self.assertEqual(test,partition(self.keys[::-1]))
        self.assertEqual(len(set(test)),HOLD)
        fake={k:[i+100,2*i+100,3*i+100] for i,k in enumerate(self.keys) if k not in test}
        train=gate(fake,0)
        self.assertEqual(len(train),TRAIN)
        self.assertFalse(set(test)&set(train))
        self.assertEqual(len(gate(fake,2)),sum(SEATS[2]))
        rows={k:([(0,1)],v,1) for k,v in fake.items()}
        rows.update({k:([(0,1)],[1,2,3],0) for k in test})
        disabled=[dict(mean=0,scale=1,nets=[([[0]],[1])])]*3
        referral=decisions(rows,disabled,dict(train=train,audit=test))
        self.assertFalse(set(referral['extra'])&set(train))
        self.assertTrue(set(test)<=set(referral['extra']))
        self.assertEqual(set(referral['full']),set(METHODS))
        for ids in referral['audit'].values():
            self.assertEqual(len(set(ids)),QUOTA)
            self.assertFalse(set(ids)-set(test))
        jobs={k:self.survey(k)[1] for k in self.examples}
        feat,n=features(self.data,jobs)
        self.assertTrue(all(0<=j<n for x,_,_ in feat.values() for j,w in x))

    def test_generation_checkpoint_and_blind_validation(self):
        k=self.examples[0]  # Only one 3-gold vector, still preserve different actions.
        _,job=self.survey(k)
        pool=wide_pool(k,self.c)
        s=Stub()
        with TemporaryDirectory() as td:
            root=Path(td)
            directory(root,0).mkdir()
            ps,pl,pv,pc=key_paths(root,0,k)
            paused=evolve(pool,s,job,init_state(job),2,lambda x:None)
            save(pc,paused)
            h=Heartbeat(root)
            h.set_size()
            row=simulate(root,0,job,self.c,s,h.tick)
            h.finish(k,row)
            h.publish()
            self.assertEqual(s.count,per_team(0))
            self.assertEqual(read(h.path)[0]['rows'],[row])
            from .campaign.live.party_value_report import audit_stage
            audit_stage(root,0,job,self.c)
            saved=take(ps)
            self.assertTrue(all(len(saved['groups'][str(g)]['seen'])==STAGES[0]*RACE[g][0][0]
                                for g in GOLD))
            for g in GOLD:
                group=saved['groups'][str(g)]
                self.assertEqual(group['trace'][0]['priceCount'],len(budgets(tuple(pool.chars),g)))
            self.assertEqual(len(choose(pool,restore(pool,job,saved)[3][1],3)),3)
            lock=locks(root,0,[k])
            original=checksum(read(pl))
            s.flip=True
            pv.rename(root/'old-verify.gz')
            newer=simulate(root,0,job,self.c,s,h.tick)
            self.assertNotEqual(newer['dps'],row['dps'])
            self.assertEqual(checksum(read(pl)),original)
            self.assertEqual(locks(root,0,[k]),lock)
            self.assertEqual(s.count,per_team(0)+3*VERIFY[0][1])
            held={t[0] for t in s.calls if t[2]}
            self.assertFalse(held&{t[0] for t in s.calls if not t[2]})
            self.assertEqual(len(held),1)
            saved['groups']['4']['seen'].pop()
            with self.assertRaises(ValueError):
                restore(pool,job,saved)
            bind(root/'choice.json',{'a':1})
            with self.assertRaisesRegex(ValueError,'changed frozen'):
                bind(root/'choice.json',{'a':2})


    def test_every_catalyst_unlocked_without_prior_team_knowledge(self):
        key=self.examples[2]
        pool=wide_pool(key,self.c)
        _,job=self.survey(key)
        warm=unpack(job,pool_for(key,self.c))
        for g in GOLD:
            opts=budgets(tuple(pool.chars),g)
            opening=list(islice(start(pool,opts,warm,Random(7)),RACE[g][0][0]))
            self.assertEqual(len(pool.paid[0]),13)
            self.assertEqual(len(pool.free[0]),15)
            for i,name in enumerate(pool.team.names):
                wanted={w for w,v in self.c['weapons'].items()
                        if v['rarity'] in (4,5) and v['type']==self.c['characters'][name]['type']}
                self.assertEqual({p.members[i].weapon for p,_ in opening},wanted)

    def test_paired_purchase_locks_and_altered_budget(self):
        import json
        from .campaign.live.party_value_edge import TEST,shortlist,winners
        from .campaign.live.party_value_receipts import run
        from .campaign.live.party_value_receipts_report import cards,decisions
        k=self.examples[2]
        pool=wide_pool(k,self.c)
        source=dict(key=k,stage=2,levels=[])
        for g in GOLD:
            opts=budgets(tuple(pool.chars),g)
            plans=[build(pool,opts[j],Random(j)) for j in range(3)]
            source['levels'].append(dict(g=g,locked=plans))
        source=json.loads(json.dumps(source))
        bench=Stub()
        with TemporaryDirectory() as td:
            d=Path(td)/k
            result=run(d,source,self.c,bench,lambda *args:None)
            self.assertEqual(result['verified']+result['selection'],bench.count)
            seeds={s for s,_,detail in bench.calls if detail}
            self.assertEqual(len(seeds),1)
            self.assertFalse(seeds&{s for s,_,detail in bench.calls if not detail})
            self.assertTrue(all(n==TEST for _,n,detail in bench.calls if detail))
            same=run(d,source,self.c,bench,lambda *args:None)
            self.assertEqual(result,same)
            self.assertEqual(bench.count,result['verified']+result['selection'])
            summary,data=cards(d,pool,source,None,None,None)
            self.assertEqual(summary['verified'],len(data['plans'])*TEST)
            self.assertEqual(data['edges'][0]['open'],data['edges'][1]['base'])
            for g in GOLD[1:]:
                z=take(d/f'edge{g}.gz')
                self.assertEqual((z['fixed'],z['flex']),winners(z['rows']))
                self.assertEqual(z['extra'],shortlist(z['rows']))
                axes={r['axis'] for r in z['rows']}
                self.assertEqual({z['rows'][i]['axis'] for i in z['extra']},axes)
                z['rows'][0]['switch']=not z['rows'][0]['switch']
                with self.assertRaises(ValueError):
                    decisions(pool,source,z,g)
            z=take(d/'edge4.gz')
            z['rows'][0]['proposal']=z['rows'][1]['receipt']
            with self.assertRaises(ValueError):
                decisions(pool,source,z,4)


if __name__=='__main__':
    unittest.main()
