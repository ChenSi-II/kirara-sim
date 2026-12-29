"""Regression tests for the 7.3.52 on-field and support search.

Run FIELD_GROUP=expanded FIELD_DIRECTED=6 python -m unittest
tools.dps.campaign.test_qixuan_field. Set FIELD_CATALOG and KIRARA_BENCH
for the real-simulator checks. The default test process remains field-only.
"""
import os
from pathlib import Path
import random
import unittest
from itertools import islice
from collections import defaultdict

from .field.edition import (DRIVERS,EXPERIMENTS,MAIN,FREE_DRIVERS,LIYUE,
                            prices,driver_prices,rite,attacks,driver_test)
from .field.election import elect,include_reserves,schedule
from .field.grid import splits,sweep
from .field.totals import Coverage,check_coverage
from .field.pool import Library,valid_performance
from .field.qixuan import setup,HAND
from .field.qixuan_technique import specials,phrases,visits
from .field.heritage import translate,SPLIT_START
from .field.propose import replace,transplant
from .field.moves import combos,policy,render
from .field.validate import rotation,describe,audit
from .field.publish import audit_doc
from .live.bench import Bench
from .live.roster import BY_KEY
from .live.rules import render as orig

class Rules(unittest.TestCase):
    def test_deep_review_uses_attainable_spending_and_stability(self):
        from .field.refine import extended_review
        teams={name:{'names':['chongyun']} for name in 'abcd'}
        current={(name,g):dict(stable=name!='d',mean=i+1,sd=0.,n=32)
                 for i,name in enumerate('abcd') for g in (0,1,4,12,41)}
        self.assertEqual(extended_review(teams,current,2),
                         {('c',g) for g in (0,4,12,41)}|{('b',4)})
        self.assertEqual(extended_review(teams,current,0),set())

    def test_exactly_one_changed_support(self):
        from .field.partners_report import alternatives
        teams=[dict(names=s.split()) for s in (
               'xiao faruzan pingmo xianyun','xiao faruzan xianyun zhongli','xiao bennett furina xianyun',
               'xianyun faruzan pingmo xiao')]
        self.assertEqual(list(alternatives(teams,teams[0])),[(teams[1],'pingmo','zhongli')])
        self.assertEqual(list(alternatives(teams,teams[1])),[(teams[0],'zhongli','pingmo')])

    def test_locked_controls_do_not_promote_a_lucky_backup(self):
        from .field.practical import options
        catalog={'weapons':{'a':{'rarity':5},'b':{'rarity':4}}}
        def doc(mean,weapon,spend):
            return dict(members=[dict(weapon=weapon)]*4,mean=mean,cost=spend)
        d=doc(100,'a',[1,1,1,0,1,0,0,0])
        d.update(alternatives=[doc(90,'b',[2,0,1,0,1,0,0,0]),doc(103,'b',[1,0,2,0,1,0,0,0])])
        selected={label:i for label,i,c in options(d,catalog)}
        self.assertEqual(selected,dict(all=0,one=0,minimum=0,carry=0,standard=1,four=1,entry=2))

    def test_complementary_eligibility(self):
        for both in ('zhongli','pingmo'):
            self.assertFalse(rite((both,'mona','kamisatoayaka','furina')))
            for k in LIYUE:
                self.assertEqual(rite((k,both)),k!=both)
        self.assertTrue(rite(('shenhe','chongyun')))
        self.assertTrue(rite(('qingping','yanfei','xiangling','diona')))
        self.assertFalse(rite(('xianyun','shenhe','yelan','qingping')))
        self.assertFalse(rite(('hutao','xiao','ganyu','keqing')))
        self.assertTrue(rite(('kamisatoayaka','shenhe','chongyun','furina')))

    def test_price_extremes(self):
        for k in MAIN:
            self.assertEqual(prices(k),range(1,49))
        for k in FREE_DRIVERS:
            self.assertEqual(prices(k),range(42))
        for k in ('shenhe','xianyun','ganyu','hutao','xiao','kamisatoayaka'):
            self.assertEqual(prices(k),range(1,48))
        self.assertEqual(sum(len(prices(k)) for k in LIYUE),547)
        self.assertEqual(sum(len(prices(k)) for k in EXPERIMENTS),642)

    def test_checkpoint_substitutions_preserve_each_slot_when_available(self):
        from .field.election import substitutions
        lineups=['chongyun shenhe pingmo','chongyun shenhe qingping','bennett shenhe pingmo',
                 'chongyun ganyu pingmo','bennett zhongli qingping']
        teams={str(i):dict(names=['kamisatoayaka',*s.split()]) for i,s in enumerate(lineups)}
        scores={str(i):(v,0,4) for i,v in enumerate([150,148,133,103,145])}
        self.assertEqual(list(substitutions(teams,scores)),
                         [('2','replace:chongyun'),('1','replace:pingmo'),
                          ('3','replace:shenhe'),('4','omit:shenhe')])
        self.assertEqual(list(substitutions(teams,{})),[])

    def test_election(self):
        table=defaultdict(dict)
        teams={}
        base=[]
        for k in DRIVERS:
            for j in range(13):
                low=prices(k).start if j==0 else 2
                high=prices(k)[-1] if j==1 else 28
                key=k+str(j)
                teams[key]=dict(names=(k,'barbara','nahida','anastasya'),low=low,
                                high=high,rite=(j==5))
                for g in range(low,high+1):
                    table[k,str(g)][key]=(10+j,13-j,g)
                table[k,'low'][key]=(10+j,13-j,low)
                table[k,'full'][key]=(10+j,13-j,high)
                if j==2:
                    base.append(key)
        selected=elect(teams,table,base,8)
        self.assertEqual(len(selected),len(DRIVERS)*9)
        for k in DRIVERS:
            for j in (0,1,2,5,12):
                self.assertIn(k+str(j),selected)
        planned=include_reserves(selected,teams,{k:{g:True for g in schedule(t)} for k,t in teams.items()})
        self.assertEqual(len(planned),len(teams))
        self.assertEqual({k for k,t in planned.items() if not t.get('milestones')},set(selected))
        self.assertEqual(schedule(dict(low=0,high=20,milestones=True)),[0,4,8,12,20])
        self.assertEqual(schedule(dict(low=4,high=48,milestones=True)),[4,8,12,24,48])
        self.assertEqual(schedule(dict(low=1,high=47)),list(range(1,48)))
        with self.assertRaisesRegex(ValueError,'missing checkpoint'):
            include_reserves(selected,teams,defaultdict(dict))

@unittest.skipUnless(DRIVERS==EXPERIMENTS and os.getenv('FIELD_CATALOG'),'need expanded catalogue')
class Cohort(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib=Library(Path(os.environ['FIELD_CATALOG']))

    def party(self,k,allies):
        return self.lib.party((k,*sorted(allies.split())))

    def test_reopening_sees_zero_gold_and_remaps_support_inputs(self):
        from .field import warmstart
        from .live.rules import Plan
        pool=self.party('keqing','xingqiu sucrose fischl')
        names,key=pool.team.names,pool.team.key
        teams={key:dict(names=names,low=pool.low,high=pool.high,milestones=True)}
        jobs=[]
        for g in schedule(teams[key]):
            p=replace(pool.preset(g),7,7)
            doc=dict(detail=dict(script=render(pool,p,2),alternatives=[]),raw=[dict(plan=p)])
            jobs.append(warmstart.entry(dict(names=names,key=key,gold=g),doc))
        doc=warmstart.archive(teams,jobs,'cat','lock')
        targets=['刻晴,重云,青枰,菲谢尔','keqing,xingqiu,zhongli,yelan']
        data=warmstart.prepare(self.lib,doc,rosters=targets,levels=['0','4','12','16','full'])
        self.assertEqual(len(data['jobs']),9)
        self.assertEqual(data['jobs'][0]['gold'],0)
        for j in data['jobs']:
            pool=self.lib.party(j['names'])
            p=Plan.decode(warmstart.extract(j)[0])
            pool.check(p,j['gold'])
            if 'xingqiu' not in j['names']:
                self.assertEqual(p.rotation[7],0)

    def test_coverage_union(self):
        c=Coverage(self.lib)
        teams={}
        for k in DRIVERS:
            p=self.party(k,'barbara sucrose fischl')
            c.add(k,p.team.names[1:],False,True,False)
            c.add(k,p.team.names[1:],True,False,False)
            c.add(k,p.team.names[1:],True,True,True,qualified=k in FREE_DRIVERS,screen=True)
            c.add(k,p.team.names[1:],True,True,True,qualified=True)
            teams[p.team.key]={'names':p.team.names}
        data=c.result()
        self.assertEqual(data['teams'],len(DRIVERS))
        self.assertEqual(data['acceptedFour'],len(DRIVERS))
        self.assertEqual(data['firstFour'],len(FREE_DRIVERS))
        self.assertEqual(data['qualifiedFour'],len(DRIVERS))
        self.assertFalse(data['exhaustive'])
        check_coverage(data,teams)
        data['exhaustive']=True
        with self.assertRaises(ValueError):
            check_coverage(data,teams)

    def test_scout_transfer_retains_probe_and_controls(self):
        from .field.restart import survey_openings
        from .field.training import apply_opening
        for k in DRIVERS:
            p=self.party(k,HAND[k][0])
            profile={k:{'4':dict(move=2,rounds=[dict(top=[[2,1.08],[3,1],[0,.98]])])}}
            scripts=survey_openings(p,4,profile)
            self.assertEqual(scripts[0],apply_opening(p,p.preset(4,'even'),4,profile[k]))
            self.assertEqual([s.rotation[1] for s in scripts],[2,0,3])
            for g in (p.low,12,p.high):
                for v in survey_openings(p,g,profile):
                    p.check(v,g)

    def test_allocation_archive_covers_all_prices_and_respects_locked_samples(self):
        from .field.allot import extend,variants,legal
        from .field.practical import distributions
        from .field.cases import samples
        from .field.race import fingerprint,investment
        import json
        for i,allies in enumerate(('sucrose fischl bennett','pingmo fischl bennett',
                                   'pingmo yelan bennett','pingmo yelan shenhe','pingmo yelan shenhe')):
            pool=self.party('keqing' if i<4 else 'ganyu',allies)
            self.assertEqual(pool.low,i)
            self.assertEqual(len(legal(pool)),(35,35,21,7,1)[i])
            p=pool.preset(4)
            code=fingerprint(render(pool,p,1))
            entry=dict(names=pool.team.names,key=pool.team.key,gold=4,n=256,alt_n=64,plans=[p])
            base=json.loads(json.dumps(entry))
            recorded=[dict(id=code,plan=p,cost=investment(pool,p))]
            for cost,shape in legal(pool).items():
                if tuple(recorded[0]['cost'])==cost:
                    continue
                v=list(variants(pool,[p],[pool.preset(5),pool.preset(12)],shape,cost,8))
                self.assertTrue(v)
                self.assertEqual(len(v),len({fingerprint(render(pool,q,1)) for q in v}))
                self.assertTrue(all(investment(pool,q)==cost for q in v))
                recorded.append(dict(id=fingerprint(render(pool,v[0],1)),plan=v[0],cost=cost))
            doc=dict(key=pool.team.key,gold=4,finalists=recorded,existing=1,eligible=len(recorded))
            counts=extend(pool,base,json.loads(json.dumps(doc)),32)
            self.assertEqual(counts['added'],len(legal(pool))-1)
            self.assertEqual(samples(base,code,True),256)
            self.assertEqual(samples(base,'unknown',False),64)
            self.assertTrue(all(samples(base,r['id'],False)==32 for r in recorded[1:]))
            members=[dict(name=k,cons=b.cons,weapon=b.weapon,refine=b.refine)
                     for k,b in zip(pool.team.names,p.members)]
            d=dict(team='example',alternatives=[],allocations=dict(published=1,possible=len(recorded)),
                   cost=investment(pool,p),members=members,n=256,mean=32720,half=20,
                   scenes=[dict(members=[dict(dps=16400,half=14)])],rotation=dict(field='A'))
            rows=list(distributions(d,'roster',str,self.lib.catalog['weapons']))
            self.assertEqual(len(rows),len(recorded))
            self.assertTrue(all(len(r)==28 for r in rows))
            self.assertEqual(sum(r[13] for r in rows),1)
            self.assertEqual({tuple(r[5:13]) for r in rows},set(legal(pool)))
            self.assertEqual(base['plans'][0],json.loads(json.dumps(p)))
            if len(recorded)>1:
                doc['finalists'].pop()
                with self.assertRaisesRegex(ValueError,'missing allocation'):
                    extend(pool,json.loads(json.dumps(entry)),json.loads(json.dumps(doc)),32)

    def test_four_gold_allocations(self):
        from .field.cases import classes,reserve
        for k,allies,count in [('qingping','bennett fischl chongyun',35),
                               ('hutao','bennett fischl chongyun',35),
                               ('hutao','bennett fischl shenhe',21),
                               ('hutao','bennett yelan shenhe',7),
                               ('hutao','pingmo yelan shenhe',1)]:
            pool=self.party(k,allies)
            self.assertEqual(len(set(splits(pool,4))),count)
            plans,coverage=sweep(pool,4,[setup(pool,4,0)])
            self.assertEqual(len(plans),coverage['total'])
            self.assertEqual(count,coverage['allocations'])
            self.assertGreaterEqual(coverage['set'],4*(len(pool.catalog['sets'])-1))
            retained=reserve(pool,plans,1)
            labels={s for p in retained for s in classes(pool,p)}
            self.assertIn('minimum',labels)
            if pool.low:
                self.assertIn('four',labels)
            else:
                self.assertNotIn('standard',labels)
            if pool.low<4:
                self.assertIn('one',labels)
            self.assertEqual(len(retained),len(set(retained)))

    def test_single_purchase_preserves_four_gold_inputs(self):
        from .field.increment import options,script,changed_lines
        from .live.rules import allocation
        pool=self.party('ganyu','shenhe chongyun pingmo')
        # A discounted carry can go directly from C0 to C2 for one gold.
        original=pool.preset(4,'weapon').change(0,cons=0)
        from .field.propose import resize
        raised=resize(pool,original,5)
        pool.check(raised,5)
        self.assertEqual(raised.members[0].cons,2)
        choices=dict(options(pool,original))
        self.assertEqual(choices[0][0].members[0].cons,2)
        self.assertEqual(choices[1][0].members[0].refine,2)
        self.assertNotIn(2,choices) # free Chongyun is already C6
        self.assertEqual(len(choices[3]),len(pool.paid[1]))
        for axis,plans in choices.items():
            for plan in plans:
                self.assertEqual(sum(allocation(plan,pool.team.names,pool.catalog)),5)
                self.assertEqual(changed_lines(render(pool,original,9),script(pool,original,axis,plan,9)),
                                 [3+4*(axis//2)+axis%2])
        with self.assertRaises(ValueError):
            script(pool,original,0,choices[1][0],4)
        with self.assertRaises(ValueError):
            script(pool,original,0,replace(choices[0][0],0,(original.rotation[0]+1)%6),4)

    def test_recall_compares_only_first_qualified_probes(self):
        from .field.recall import Recall
        teams={}
        for driver in DRIVERS:
            p=self.party(driver,'barbara sucrose fischl')
            teams[p.team.key]={'names':p.team.names}
        r=Recall(self.lib,teams)
        coverage={'exhaustive':True,'byDriver':{}}
        for i,k in enumerate(DRIVERS):
            coverage['byDriver'][k]={'four':310124,'firstFour':3-int(i==1)}
            r.add(k,['barbara','fischl','sucrose'],(10.,6.,69.,int(i!=1)*2,4),'all')
            r.add(k,['barbara','fischl','mona'],(10.,6.,69.,2,4),'all')
            r.add(k,['barbara','fischl','klee'],(20.,6.,69.,2,4),'all')
            r.add(k,['barbara','jean','klee'],(25.,6.,19.,0,4),'all')
        result=r.finish(coverage)
        self.assertEqual([x['rank'] for x in result.values()],[2,None]+[2]*(len(DRIVERS)-2))

    def test_substitute_inherits_personal_build_and_policy(self):
        from .field.partners import variants
        donor=self.party('ganyu','shenhe chongyun pingmo')
        incoming=donor.team.names.index('shenhe')
        taught=setup(donor,4,0)
        taught=replace(taught,incoming+1,4)
        profiles={'shenhe':[(100,donor.team.key,taught.members[incoming],4)]}
        old=self.party('chongyun','escoffier ganyu xianyun')
        new=self.party('chongyun','escoffier ganyu shenhe')
        placed=new.team.names.index('shenhe')
        p=transplant(new,old.team.names,setup(old,4,0),4)
        choices=list(variants(new,p,placed,profiles))
        self.assertIn(p,choices)
        self.assertTrue(any(v.rotation[placed+1]==4 for v in choices))
        for v in choices:
            new.check(v,4)
            self.assertEqual(p.rotation[1],v.rotation[1])

    def test_price_inputs_and_breakpoints(self):
        for k in DRIVERS:
            cheap=self.party(k,'barbara sucrose fischl')
            costly=self.party(k,'furina nahida kaedeharakazuha')
            self.assertEqual(cheap.low,prices(k).start)
            self.assertEqual(costly.high,prices(k)[-1])
            for pool in (cheap,costly,self.party(k,HAND[k][0])):
                for g in (pool.low,4,8,12,16,pool.high):
                    for i in range(5):
                        p=setup(pool,g,i)
                        pool.check(p,g)
                        rt,_=rotation(pool,p)
                        self.assertTrue(rt['field'])
                        self.assertEqual(render(pool,p,2).count('let firstdrive ='),
                                         int(k=='danica' and p.members[0].cons>=2))
                    rng=random.Random(g)
                    for q in specials(pool,p,g,rng):
                        pool.check(q,g)
                    for gen in (phrases(pool,p,rng),visits(pool,p,g,rng)):
                        for q in islice(gen,14):
                            pool.check(q,g)
                            self.assertIn('while 1 {',render(pool,q,1))

    def test_transfer_wave_and_preparation(self):
        pool=self.party('yanfei','xingqiu mona yelan')
        other=self.party('yanfei','bennett xingqiu yelan')
        plain=self.party('yanfei','bennett mona zhongli')
        p=replace(replace(setup(pool,4,0),5,SPLIT_START+1),7,1)
        for target in (other,plain):
            q=transplant(target,pool.team.names,p,4)
            target.check(q,4)
            self.assertEqual(q.rotation[7],int(target is other))
            rt,crew=rotation(target,q)
            self.assertEqual(rt['order'][-1],0)
            self.assertEqual(rt.get('weaveSlots',[]),[1] if target is other else [])
            self.assertTrue(all(0<=idx<=3 for idx in rt['order']))

    def test_activity_gate(self):
        lead=dict(normals=1,charges=0,aims=2,plungeInputs=1,fieldFrames=2001,damage=20,skills=2,bursts=1)
        crew=dict(lead,damage=40,fieldFrames=1733)
        members=[lead,crew,crew,crew]
        self.assertTrue(driver_test(members))
        self.assertEqual(attacks(lead),4)
        self.assertTrue(valid_performance(dict(n=1,members=members)))
        lead.update(aims=1)
        self.assertFalse(valid_performance(dict(n=1,members=members)))

    def test_linked_charges(self):
        p=self.party('hutao','xingqiu xianyun yelan')
        original=setup(p,4,0)
        linked=next(phrases(p,original,random.Random(1)))
        self.assertIn('if .airborne',render(p,original,2))
        self.assertNotIn('if .airborne',render(p,linked,2))
        self.assertIn('jump, high_plunge',render(p,linked,2))

    def test_extra_equipment_sweeps_cover_all_actual_spends_on_both_sides_of_tier_changes(self):
        from .field.combine import expanded
        from .field.grid import splits
        from .field.race import investment
        pool=self.party('xiao','faruzan qingping xianyun')
        for gold in (4,8,12,pool.high):
            start=setup(pool,gold,0)
            candidates,stats=expanded(pool,gold,[start],1)
            self.assertEqual(candidates[0],start)
            self.assertEqual(sum(stats.values()),len(candidates))
            self.assertTrue(all(stats[k]>0 for k in ('parent','rolls','driver','support','set')))
            if gold==4:
                self.assertEqual(len({investment(pool,p) for p in candidates}),len(list(splits(pool,4))))

    def test_qixuan_module_checks_follow_the_party_and_equipped_weapons(self):
        from .field.ablation import possible
        def mods(names,slots=()):
            return dict(possible([dict(name=k,weapon='jiegui' if k in slots else 'other') for k in names]))
        self.assertEqual(mods(['yelan','xianyun','fischl','kamisatoayaka']),{})
        self.assertEqual(mods(['zhongli','bennett','fischl','kirara'],['zhongli']),
                         dict(zhongli=['zhongli'],jiegui=['zhongli'],rite=[]))
        self.assertEqual(mods(['xiao','zhongli','shenhe','chongyun'],['xiao','zhongli'])['jiegui'],
                         ['xiao','zhongli'])
        self.assertNotIn('rite',mods(['xiao','zhongli','keqing','qingping']))
        self.assertIn('rite',mods(['xiao','zhongli','shenhe','chongyun']))

    def test_pair_substitution_moves_each_action_by_name_and_repairs_price(self):
        from .field.pair_search import borrow
        old=self.party('hutao','pingmo yelan zhongli')
        other=self.party('keqing','qingping shenhe zhongli')
        new=self.party('hutao','qingping shenhe yelan')
        source=setup(old,4,1)
        combo=setup(other,4,3)
        slots=('qingping','shenhe')
        obs={key:(other.team.key,other.team.names.index(key),combo) for key in slots}
        options=list(borrow(new,old.team.names,source,slots,obs,4))
        for p in options:
            new.check(p,4)
        for key in slots:
            a=new.team.names.index(key)
            b=other.team.names.index(key)
            self.assertEqual(options[1].rotation[a+1],combo.rotation[b+1])
        self.assertEqual(options[1].rotation[1],source.rotation[1])

    def test_hutao_grounded_variants_never_queue_airborne_actions(self):
        from .field.qixuan_moves import grounded_hutao
        for allies in ('anastasya kachina xianyun','odette sucrose shenhe'):
            pool=self.party('hutao',allies)
            base=setup(pool,4,0)
            self.assertTrue(grounded_hutao())
            for idx in grounded_hutao():
                candidate=replace(base,1,idx)
                pool.check(candidate,4)
                script=render(pool,candidate,1)
                self.assertIn('hutao dash;',script)
                self.assertNotIn('hutao jump',script)
                self.assertNotIn('hutao high_plunge',script)

    def test_crossed_historical_comparison(self):
        from .field.matched import swap,contrast_all
        pool=self.party('ganyu',HAND['ganyu'][0])
        old=setup(pool,4,0)
        new=setup(pool,4,2)
        u,a,b,v=swap(pool,4,old,new)
        self.assertEqual(a.members,old.members)
        self.assertEqual(a.rotation,new.rotation)
        self.assertEqual(b.members,new.members)
        self.assertEqual(b.rotation,old.rotation)
        samples=[[x+v for x in range(6)] for v in (80,81,83,90,100)]
        pieces=contrast_all(samples)
        self.assertEqual([x['delta'] for x in pieces],[1,3,10,20,6])
        samples[1]=None
        self.assertIsNone(contrast_all(samples)[4])

    def test_historical_parallel_comparisons_keep_paired_seeds_order_and_counts(self):
        from .field import matched
        from unittest.mock import patch
        from collections import Counter
        from concurrent.futures import ThreadPoolExecutor
        def fake(bench,cfg,n,seed):
            if cfg=='rejected':
                raise matched.InvalidRotation('not supported')
            return (cfg,n,seed)
        with patch.object(matched,'performances',fake),ThreadPoolExecutor(3) as executor:
            for workers in (1,2,3):
                totals=Counter()
                inputs=['base','rejected','gear','current','current']
                cases=matched.run_cases(executor,list(range(workers)),inputs,40,9,totals)
                self.assertEqual(cases,[(s,40,9) if s!='rejected' else None for s in inputs])
                self.assertEqual(totals,dict(samples=120,measured=3,failed=1))
                self.assertIs(cases[3],cases[4])

    def test_short_search_combines_disjoint_moves(self):
        from .field.blend import complementary,vary
        pool=self.party('hutao',HAND['hutao'][0])
        p=setup(pool,12,0)
        a=replace(p,6,20)
        b=replace(p,0,(a.rotation[0]+1)%6)
        self.assertEqual(list(complementary([a,b,p],[p],random.Random(0))),[replace(b,6,20)])
        self.assertFalse(list(complementary([a,replace(a,6,2),p],[p],random.Random(0))))
        raw=dict(n=1,members=[dict(rate=65,critable=100,critDamage=130,overflow=0,bursts=3,early=1)]*4)
        for k in DRIVERS:
            pool=self.party(k,HAND[k][0])
            for g in (pool.low,4,12,pool.high):
                p=setup(pool,g,0)
                for v in islice(vary(pool,p,g,1,random.Random(994),raw),40):
                    pool.check(v,g)

    def test_transferred_legacy_combos(self):
        from .field.qixuan_moves import candidates,build
        for k in DRIVERS:
            for j,move in enumerate(candidates(k)):
                for cons,cloud in ((0,False),(1,True),(6,False),(6,True)):
                    lines=build(k,cons,cloud,False,True,j)
                    for row in (*lines.pre,*lines.first,*lines.last):
                        self.assertNotIn(':-',row,(k,move.parameters))
                        self.assertNotIn(':0;',row,(k,move.parameters))

    @unittest.skipUnless(os.getenv('KIRARA_BENCH'),'real simulator')
    def test_one_extra_gold_replay(self):
        from .field.increment import assess,summary
        from .field.release import check_increment
        pool=self.party('zhongli','xiao pingmo shenhe')
        original=pool.preset(4)
        bench=Bench(os.environ['KIRARA_BENCH'])
        try:
            data=assess(bench,pool,original,4)
        finally:
            bench.close()
        inc=summary(pool,original,data)
        self.assertEqual(len(inc['checks']),8)
        job={'key':pool.team.key}
        doc=dict(n=12,script=render(pool,original,12),increment=inc,
                 members=[dict(name=k,cons=b.cons,weapon=b.weapon,refine=b.refine)
                          for k,b in zip(pool.team.names,original.members)])
        counts=check_increment(doc,pool.catalog,job,4)
        self.assertEqual(counts['pairs'],8)
        inc['checks'][0]['script']+='wait(1);\n'
        with self.assertRaises(ValueError):
            check_increment(doc,pool.catalog,job,4)

    @unittest.skipUnless(os.getenv('KIRARA_BENCH'),'real simulator')
    def test_real_drivers(self):
        bench=Bench(os.environ['KIRARA_BENCH'])
        try:
            for k in DRIVERS:
                pool=self.party(k,HAND[k][0])
                for g in (4,pool.high):
                    p=setup(pool,g,0)
                    r=bench.run(render(pool,p,4),4,20261229,'',True,per_member=True)
                    d=describe(pool,p,g,r,20261229)
                    self.assertTrue(audit(pool,p,g,r,d),k)
                    samples=dict(plan=p,values=r['values'],personal=[m['dpsValues'] for m in r['members']],
                                 field=[m['fieldValues'] for m in r['members']])
                    audit_doc(pool,g,p,d,samples,20261229,4)
        finally:
            bench.close()


if __name__=='__main__':
    unittest.main()
