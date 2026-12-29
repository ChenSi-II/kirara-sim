"""Exercise the finite, independent on-field search and publication rules."""
from collections import Counter
from copy import deepcopy
import csv
from itertools import islice
import math
import os
from pathlib import Path
import random
import tempfile
import unittest

from tools.dps.campaign.field.batch import digest,extract,pack,parse_levels,location
from tools.dps.campaign.field.compare import align,compose,split
from tools.dps.campaign.field.ladder import prepare,propagate
from tools.dps.campaign.field.moves import DIRECTED,combos,policy,render,variants,support_choices
from tools.dps.campaign.field.neighborhood import arms,capital,sections,equipment
from tools.dps.campaign.field.pool import DRIVERS,Library,VERSION,save,valid_performance
from tools.dps.campaign.field.prepare import stage
from tools.dps.campaign.field.progression import checkpoint,trials
from tools.dps.campaign.field.propose import replace,transplant,resize,cross,random_start,nudge
from tools.dps.campaign.field.publish import PREFIX, check, context, public_id
from tools.dps.campaign.field.qualify import select,load_points
from tools.dps.campaign.field.race import BUDGETS, Race, fingerprint, stable_driver
from tools.dps.campaign.field.refine import prepare as refine, record_points, leaders
from tools.dps.campaign.field.release import inventory
from tools.dps.campaign.field.report import export
from tools.dps.campaign.field.scout import groups
from tools.dps.campaign.field.sensitivity import measure,scenario,selected
from tools.dps.campaign.field.share import Exchange
from tools.dps.campaign.field.shortlist import Bucket
from tools.dps.campaign.field.validate import describe,audit,lock,rotation,timeline
from tools.dps.campaign.live.bench import Bench,stable_seed
from tools.dps.campaign.live.rules import Plan,allocation,cost,levels
from tools.dps.campaign.live.run import snapshot

BINARY=os.getenv('KIRARA_BENCH')


class OnFieldTests(unittest.TestCase):
    def test_point_compression_round_trip(self):
        p=self.party().preset(4)
        job=dict(seeds=[p,p],gold=4)
        self.assertEqual(extract(job),[p,p])
        packed=pack(job)
        self.assertNotIn('seeds',packed)
        self.assertEqual([Plan.decode(v) for v in extract(packed)],[p,p])
        self.assertEqual(packed['gold'],4)
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            extract(dict(packed,seeds=[]))

    @unittest.skipUnless(DIRECTED,'directed move set disabled')
    def test_equipped_rehearsal_covers_every_driver_string(self):
        from tools.dps.campaign.field.rehearse import offer_lines
        from tools.dps.campaign.field.directed import TEAMS,directed_seeds
        for k in DRIVERS:
            order=TEAMS[k][0]
            pool=self.lib.party((k,*sorted(order)))
            for g in (4,pool.high):
                p=next(directed_seeds(pool,g,order))
                seeds,counts=offer_lines(pool,g,[p])
                ids={fingerprint(render(pool,q,1)) for q in seeds}
                self.assertEqual(len(ids),len(seeds))
                self.assertEqual(sum(counts.values()),len(seeds)-1)
                self.assertTrue(all(q.members==p.members for q in seeds))
                self.assertTrue({fingerprint(render(pool,replace(p,1,i),1)) for i in range(pool.dims[1])} <= ids)
                self.assertEqual({q.rotation[6] for q in seeds},set(range(121)))
                if k=='mitya' and g==4:
                    self.assertTrue({(113,d) for d in range(121)} <= {
                        (113,q.rotation[6]) for q in seeds if 'charge[duration=113]' in render(pool,q,1)})

    @unittest.skipUnless(DIRECTED,'directed move set disabled')
    def test_window_and_stat_drills_respect_budget(self):
        from tools.dps.campaign.field.drill import drills
        from tools.dps.campaign.field.directed import TEAMS,directed_seeds
        rng=random.Random(64)
        raw=dict(members=[dict(rate=88,critable=100)]*4)
        for k in DRIVERS:
            order=TEAMS[k][0]
            pool=self.lib.party((k,*sorted(order)))
            for g in (4,pool.high):
                p=next(directed_seeds(pool,g,order))
                for j in range(1,12):
                    for q in islice(drills(pool,p,g,j,rng,raw),32):
                        pool.check(q,g)
                        self.assertTrue(render(pool,q,1))

    @classmethod
    def setUpClass(cls):
        cls.folder=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.root=Path(cls.folder.name)
        if os.getenv('FIELD_CATALOG'):
            path=Path(os.environ['FIELD_CATALOG'])
        else:
            from tools.dps.campaign.field import catalog
            path=cls.root/'catalog.json'
            save(path,catalog.build())
        cls.lib=Library(path)

    def party(self,k='mitya',allies=('barbara','fischl','kaedeharakazuha')):
        return self.lib.party((k,*sorted(allies)))

    def test_score_free_search_archive(self):
        from .field import warmstart
        pool=self.party()
        names,key=pool.team.names,pool.team.key
        teams={key:dict(names=names,low=pool.low,high=pool.high,milestones=True,mean=123)}
        jobs=[]
        for g in warmstart.schedule(teams[key]):
            p=pool.preset(g)
            q=replace(p,0,(p.rotation[0]+1)%6)
            item=dict(names=names,key=key,gold=g)
            response=dict(detail=dict(script=render(pool,p,32),mean=200,alternatives=[
                          dict(script=render(pool,q,16),personalPick=True,mean=201)]),
                          raw=[dict(plan=x,values=[11,12]) for x in (p,q)])
            jobs.append(warmstart.entry(item,response))
        doc=warmstart.archive(teams,jobs,'cat','lock')
        self.assertNotIn('mean',str(doc))
        self.assertNotIn('values',str(doc))
        review=warmstart.prepare(self.lib,doc,team=public_id(key),levels=['4','9','16','full'],
                                 objective='personal')
        self.assertEqual([j['retain'] for j in review['jobs']],[True,False,False,True])
        first=warmstart.checked(self.lib,jobs[1])[1]
        self.assertEqual(Plan.decode(extract(review['jobs'][0])[0]),first)
        changed=warmstart.prepare(self.lib,doc,rosters=['米提亚，芭芭拉，瓦列里，菲谢尔'])
        self.assertEqual(len(changed['jobs']),1)
        other=changed['jobs'][0]
        self.assertFalse(other['retain'])
        self.assertIn('valeriy',other['names'])
        for raw in extract(other):
            self.lib.party(other['names']).check(Plan.decode(raw),4)
        jobs[1]['ids'][0]='wrong'
        with self.assertRaisesRegex(ValueError,'changed build'):
            warmstart.prepare(self.lib,doc,driver='mitya')
        jobs.pop()
        with self.assertRaisesRegex(ValueError,'incomplete'):
            warmstart.index(self.lib,doc)

    def test_cartesian_prices(self):
        self.assertEqual(len(self.lib.keys),125)
        self.assertEqual(len(self.lib.free),61)
        self.assertEqual(len(set(DRIVERS)),7)
        self.assertFalse(any(v.startswith(('aether','lumine','aloy')) for v in self.lib.keys))
        self.assertTrue(all(k not in self.lib.free for k in DRIVERS))
        driver=DRIVERS[0]
        counts=Counter(1+sum(n not in self.lib.free for n in allies)
                       for allies in groups(self.lib,driver,'4',VERSION))
        self.assertEqual(sum(counts.values()),math.comb(124,3))
        self.assertEqual(counts[1],35990)
        for i in range(1,5):
            self.assertEqual(counts[i],math.comb(61,4-i)*math.comb(63,i-1))
        limited=list(islice(groups(self.lib,driver,'low',VERSION,[2,3]),64))
        self.assertEqual(len(set(limited)),64)
        self.assertTrue(all(1<=sum(n not in self.lib.free for n in names)<=2 for names in limited))
        self.assertEqual(sum(1 for _ in groups(self.lib,driver,'1',VERSION)),counts[1])
        self.assertEqual(parse_levels(dict(low=4,high=48),['low','1','4','12','full']),[4,12,48])

    def test_top_of_range_means_everyone_c6_and_paid_r5(self):
        for k in DRIVERS:
            for allies,lo,hi in (
                (('barbara','diona','fischl'),1,27),
                (('diona','fischl','kaedeharakazuha'),2,34),
                (('ganyu','shenhe','jean'),3,39),
                (('kaedeharakazuha','furina','yelan'),4,48)):
                pool=self.party(k,allies)
                self.assertEqual((pool.low,pool.high),(lo,hi))
                for scheme in ('even','carry','weapon','allies'):
                    p=pool.preset(hi,scheme)
                    pool.check(p,hi)
                    self.assertTrue(all(m.level==100 and m.cons==6 and m.refine==5
                                        for m in p.members))
                    self.assertEqual(sum(allocation(p,pool.team.names,self.lib.catalog)),hi)
                p=pool.preset(lo)
                pool.check(p,lo)
                self.assertEqual(p.members[0].cons,0)
                self.assertEqual(sum(b.level==100 for b in p.members),0)
                for slot,role in enumerate(pool.roles):
                    self.assertTrue(pool.free[slot] and pool.paid[slot])
                    self.assertEqual(set(role.weapons),set(pool.paid[slot]+pool.free[slot]))

    def test_breakpoints_nudges_and_replacements_are_legal(self):
        rng=random.Random(1214)
        for k in DRIVERS:
            pool=self.party(k)
            remap=self.party(k,('diona','fischl','xianyun'))
            a=pool.preset(pool.low)
            for g in (4,7,8,11,12,15,16,pool.high,13,10,4,pool.low):
                a=resize(pool,a,g,rng)
                pool.check(a,g)
                self.assertEqual(sum(x.level==100 for x in a.members),levels(g))
                b=random_start(pool,g,rng)
                for p in (b,cross(pool,a,b,g,rng),*(nudge(pool,a,g,rng) for _ in range(3))):
                    pool.check(p,g)
                    self.assertEqual(Plan.decode(p),p)
                    self.assertEqual(cost(p,pool.team.names,pool.catalog),g)
                    x=min(g,remap.high)
                    other=transplant(remap,pool.team.names,p,x,rng)
                    remap.check(other,x)
                    self.assertEqual(other.rotation[1],p.rotation[1])
                    self.assertEqual(other.rotation[4],0)
                    self.assertEqual(other.rotation[3],p.rotation[3])

    def test_input_blocks_and_action_vocabulary(self):
        for k in DRIVERS:
            pool=self.party(k)
            self.assertEqual(len(combos(k,True)),pool.dims[1])
            self.assertEqual(len(variants(k)),pool.dims[1])
            p=pool.preset(4)
            text=render(pool,p,20)
            self.assertIn('duration=120 swap_delay=12 hitlag=true',text)
            self.assertIn('energy every interval=360,361 amount=1;',text)
            self.assertEqual('community_frames=1' in text,k in ('odette','sandrone'))
            self.assertNotIn('ignore_burst_energy',text)
            self.assertEqual(fingerprint(text),fingerprint(render(pool,p,2)))
            for j in range(0,pool.dims[1],max(1,pool.dims[1]//11)):
                point=replace(pool.preset(pool.high),1,j)
                for i in range(pool.dims[5]):
                    x=replace(point,5,i)
                    a,body,labels=policy(pool,x)
                    info,support=rotation(pool,x)
                    self.assertIn(a,pool.team.names)
                    self.assertTrue(body and info['field'])
                    self.assertEqual(set(info['order']),{0,1,2,3})
                    self.assertEqual(sorted(s['slot'] for s in support),[1,2,3])
            with self.assertRaises(ValueError):
                pool.check(replace(p,1,pool.dims[1]),4)
        pool=self.party('anastasya')
        q=replace(pool.preset(pool.high),1,len(combos('anastasya'))-1)
        for tune in range(1,7):
            x=replace(q,7,tune)
            self.assertIn('六命 E',rotation(pool,x)[0]['field'])
            self.assertIn('release-stage < 3',render(pool,x,1))
        self.assertNotIn('六命 E',rotation(pool,replace(pool.preset(4),7,1))[0]['field'])
        pool=self.party('mitya')
        j=next(i for i,c in enumerate(combos('mitya')) if c.parameters==(120,2,'early'))
        p=replace(replace(pool.preset(4),1,j),7,11)
        self.assertIn('duration=114]',render(pool,p,1))
        self.assertIn('114 帧',rotation(pool,p)[0]['field'])

    def test_driver_notes_match_inputs(self):
        def policy_for(name,params):
            pool=self.party(name)
            i=next(i for i,c in enumerate(combos(name)) if c.parameters==params)
            plan=replace(replace(pool.preset(4),1,i),5,0)
            return rotation(pool,plan)[0]['field'],policy(pool,plan)[1]
        label,actions=policy_for('wriothesley',(5,3,'first','A'))
        self.assertEqual(label,'Q → E → 3 ×（5A）')
        self.assertEqual(actions.count('wriothesley attack:5;'),3)
        self.assertFalse(any('wriothesley charge' in v for v in actions))
        label,_=policy_for('wriothesley',(3,4,'tail','auto'))
        self.assertEqual(label,'E → 4 ×（3A，有强化时重击） → Q')
        label,actions=policy_for('cyno',(2,4,'EQ','lead3'))
        self.assertEqual(label,'EQ → 3A 接可用的 E → 8A，逐次判眼开 E')
        self.assertEqual(sum('.cyno.status.cyno-a1' in v for v in actions),8)

    @unittest.skipUnless(os.getenv('FIELD_DIRECTED') in ('4','5','6'),'extended templates disabled')
    def test_final_templates_are_append_only_and_holds_are_independent(self):
        from tools.dps.campaign.field.finish import changes
        sizes=(276,348,402,300,743,925,405)
        expected=(200,108,186,{'4':132,'5':144,'6':372}[os.getenv('FIELD_DIRECTED')],228,126,136)
        for k,size,new in zip(DRIVERS,sizes,expected):
            self.assertEqual(len(combos(k)),size+new)
            self.assertEqual(len(combos(k,True)),size+new)
            pool=self.party(k)
            p=pool.preset(pool.high)
            for i in range(size,size+new):
                q=replace(p,1,i)
                pool.check(q,pool.high)
                self.assertTrue(rotation(pool,q)[0]['field'])
                self.assertIn('while 1',render(pool,q,1))
        pool=self.party('mitya')
        j=next(i for i,c in enumerate(combos('mitya')) if c.parameters==(120,2,'stop120'))
        p=replace(replace(pool.preset(4),1,j),7,13)
        s=render(pool,p,1)
        self.assertIn('duration=113]',s)
        self.assertEqual(s.count('duration=120]'),1)
        note=rotation(pool,p)[0]['field']
        self.assertIn('重击 113 帧 → Q → 重击 120 帧 → 完整重击',note)
        for k,original,target in (('wriothesley',398,497),('odette',60,387),('mitya',150,429)):
            pool=self.party(k)
            p=replace(pool.preset(pool.high),1,original)
            q,=changes(pool,p)
            self.assertEqual(q,replace(p,1,target))

    @unittest.skipUnless(os.getenv('FIELD_DIRECTED') in ('5','6'),'separate first round disabled')
    def test_first_channel_is_independent_and_preserved(self):
        from tools.dps.campaign.field.finish import changes
        pool=self.party('mitya',('valeriy','odette','diona'))
        p=pool.preset(4)._replace(rotation=(0,50,19,20,0,15,41,13))
        new,=changes(pool,p)
        script=render(pool,new,1)
        self.assertIn('let firstdrive = 1;\nwhile 1 {',script)
        self.assertIn('首轮重击 90 帧、后续轮重击 113 帧',rotation(pool,new)[0]['field'])
        self.assertEqual(script.count('duration=90]'),1)
        self.assertEqual(script.count('duration=113]'),1)
        self.assertEqual(script.count('delay(41);'),1)
        index=next(i for i,c in enumerate(combos('mitya')) if c.parameters==(90,2,'open90'))
        tweaked=render(pool,replace(new,1,index),1)
        self.assertIn('firstdrive {\n  mitya charge[duration=90];',tweaked)
        self.assertIn('} else {\n  mitya charge[duration=83];',tweaked)
        if os.getenv('FIELD_DIRECTED')=='6':
            options={m.parameters:i for i,m in enumerate(combos('mitya'))}
            for first in (75,105,113,115,128,150,255,345):
                variant=replace(new,1,options[120,2,'open'+str(first)])
                self.assertIn(f'首轮重击 {first} 帧、后续轮重击 113 帧',rotation(pool,variant)[0]['field'])
                self.assertIn(f'firstdrive {{\n  mitya charge[duration={first}];',render(pool,variant,1))
        if BINARY:
            bench=Bench(Path(BINARY))
            self.addCleanup(bench.close)
            ordinary=render(pool,p,1)
            before,_,body=ordinary.partition('while 1 {')
            inline=before+body[:-2].replace('duration=113]','duration=90]',1)+'while 1 {'+body
            def play(s):
                r=bench.run(s,1,415,'',True,per_member=True,schedule=True)
                return r['schedule'][0],r['values'][0]
            schedule,value=play(script)
            original,matched=play(inline)
            self.assertEqual(schedule,original)
            self.assertAlmostEqual(value,matched,places=3)

    @unittest.skipUnless(DIRECTED,'directed move set disabled')
    def test_directed_openings_and_gear(self):
        from tools.dps.campaign.field.directed import TEAMS,directed_seeds,nominate,outfit
        from tools.dps.campaign.field.technique import SECOND
        teams=nominate(self.lib,DRIVERS)
        self.assertEqual(len(teams),282 if SECOND else 194)
        for k in DRIVERS:
            order=TEAMS[k][0]
            pool=self.lib.party((k,*sorted(order)))
            for g in (pool.low,4,8,12,16,pool.high):
                for i in range(7):
                    p=outfit(pool,g,i)
                    pool.check(p,g)
                    if g==pool.high:
                        self.assertTrue(all(b.level==100 and b.cons==6 and b.refine==5 for b in p.members))
            for j,p in enumerate(directed_seeds(pool,4,order)):
                pool.check(p,4)
                text=render(pool,p,1)
                label=rotation(pool,p)[0]['field']
                self.assertNotIn('★',label)
                if j==0 and k=='mitya':
                    self.assertIn('charge[duration=114]',text)
                    self.assertIn('delay(43)',text)
                    self.assertIn('em=729.643',text)
                    self.assertEqual(text.count('valeriy skill, charge;'),2)
                if j==0 and k=='anastasya':
                    self.assertEqual([a.cons for a in p.members],[0,6,6,2])
                    self.assertIn('if .diona.energy >= 74',text)
                    self.assertIn('if .alyosha.energy >= 70',text)
                    self.assertIn('8A → E → 1A → E → 1A → E → 7A',label)

    @unittest.skipUnless(DIRECTED and BINARY,'needs directed bench')
    def test_directed_actions_can_execute(self):
        from tools.dps.campaign.field.directed import TEAMS,directed_seeds
        b=Bench(BINARY)
        self.addCleanup(b.close)
        for k in DRIVERS:
            order=TEAMS[k][0]
            pool=self.lib.party((k,*sorted(order)))
            for g in (4,pool.high):
                candidates=list(directed_seeds(pool,g,order))
                for p in (candidates[0],*candidates[-12::3]):
                    r=b.run(render(pool,p,2),2,17,'',True,per_member=True)
                    self.assertEqual(sum(m['fieldFrames'] for m in r['members']),14400)
                    self.assertGreater(r['members'][0]['damage'],0)

    def test_bounded_support_synchronization(self):
        original=[['EQ',['if .qiqi.skill.ready { qiqi skill; }','if .qiqi.burst.ready { qiqi burst; }']]]
        extended=support_choices('qiqi',original)
        self.assertEqual(extended[:1],original)
        moves=dict(extended)
        self.assertEqual(set(moves),{'EQ','EQ@e','EQ@q','EQ@catch'})
        self.assertIn('skill.cd <= 90',moves['EQ@e'][0])
        self.assertIn('burst.cd <= 90',moves['EQ@q'][1])
        self.assertIn('wait(16)',moves['EQ@catch'][1])
        self.assertEqual(moves['EQ@catch'][1].count('.qiqi.onfield'),3)
        self.assertEqual(moves['EQ@catch'][1].count('qiqi attack;'),2)
        for name,items in self.lib.moves.items():
            self.assertEqual(len({tuple(x[1]) for x in items}),len(items),name)
            self.assertEqual(len({x[0] for x in items}),len(items),name)

    def test_structured_search_preserves_pricing_and_tries_every_weapon(self):
        rng=random.Random(7135)
        for k in DRIVERS:
            pool=self.party(k,('barbara','ganyu','xilonen'))
            for g in (pool.low,4,6,12,pool.high-2,pool.high):
                p=pool.preset(g,'random',rng)
                group=[p,*arms(pool,p,g,rng)]
                for i,member in enumerate(p.members):
                    eligible=pool.paid[i] if member.weapon in pool.paid[i] else pool.free[i]
                    self.assertEqual(set(eligible),{q.members[i].weapon for q in group})
                for q in group:
                    pool.check(q,g)
                for tag in ('inputs','driver','money','gear','crew','rolls','tempo'):
                    for q in islice(sections(pool,p,g,rng,tag),30):
                        pool.check(q,g)
            for g,n in ((4,7),(5,28),(6,84)):
                p=pool.preset(g)
                shapes={allocation(q,pool.team.names,pool.catalog)
                        for q in [p,*capital(pool,p,g,rng)]}
                self.assertEqual(len(shapes),n)

    def test_final_review_checks_paired_gaps_before_locking(self):
        def member(time,values):
            return dict(fieldFrames=time*len(values),fieldValues=[time]*len(values),dpsValues=values,
                        damage=sum(values)*120,skills=9,bursts=0,normals=30,charges=0)
        x=dict(n=4,members=[member(4000,[90,90,100,100]),member(1300,[80,80,90,90]),
                            member(900,[8,6,7,6]),member(1000,[1,1,1,0])])
        self.assertTrue(stable_driver(x))
        x['members'][1]['dpsValues']=[115,40,125,60]
        self.assertTrue(valid_performance(x))
        self.assertFalse(stable_driver(x))
        x['members'][1]['dpsValues']=[80,80,90,90]
        x['members'][2]['skills']=8
        self.assertTrue(valid_performance(x))
        self.assertFalse(stable_driver(x))
        self.assertFalse(BUDGETS['filter'].guard)
        self.assertTrue(BUDGETS['decide'].guard)
        self.assertTrue(BUDGETS['reserve'].guard)

    def test_activity_requires_damage_time_inputs_and_participation(self):
        def member(t,d):
            return dict(fieldFrames=t,damage=d,skills=4,bursts=0,normals=9,charges=0)
        x=dict(n=2,members=[member(6000,550),member(4400,400),member(2000,200),member(2000,50)])
        self.assertTrue(stable_driver(x))
        x['members'][0]['damage']=402
        self.assertTrue(valid_performance(x))
        self.assertFalse(stable_driver(x))
        x['members'][0]['damage']=350
        self.assertFalse(valid_performance(x))
        self.assertTrue(valid_performance(x,strict=False))
        x['members'][0]['damage']=600
        x['members'][0]['normals']=7
        self.assertFalse(valid_performance(x))
        x['members'][0]['normals']=10
        x['members'][2]['skills']=3
        self.assertFalse(valid_performance(x))
        x['members'][2]['skills']=4
        x['members'][0]['fieldFrames']=4400
        with self.assertRaisesRegex(ValueError,'activity'):
            valid_performance(x)
        x['members'][1]['fieldFrames']=6000
        self.assertFalse(valid_performance(x))

    def test_nominations_merge_without_retesting_prices(self):
        b=Bucket(18)
        for i in range(50):
            b.add(('a','b',str(i)),(100+i,96-i,45,int(i%3),4))
        names=b.elect(9)
        self.assertEqual(len(names),9)
        self.assertEqual(len(set(names)),9)
        self.assertEqual(next(iter(names.values()))[0][3],2)
        pool=self.party()
        key=pool.team.key
        doc=dict(teams={key:dict(names=pool.team.names,low=pool.low,high=pool.high,evidence=[])})
        profiles={'mitya':dict(low=dict(move=1),medium=dict(move=2))}
        prep=stage(self.lib,[doc,doc],profiles,['low','4','12','full'],{(key,4)})
        self.assertEqual([item['gold'] for item in prep['jobs']],[2,12,34])
        self.assertEqual([item['seeds'][0].rotation[1] for item in prep['jobs']],[1,2,2])

    def test_lock_selects_one_policy_per_spend_before_similar_gear(self):
        pool=self.party()
        p=pool.preset(4)
        q=replace(p,0,(p.rotation[0]+1)%6)
        r=pool.preset(4,'weapon')
        def f(a):
            return dict(plan=a,stable=True,id=fingerprint(render(pool,a,1)))
        row=dict(gold=4,finalists=[f(x) for x in (p,q,q,r)])
        self.assertEqual(lock(pool,row,1),[p,r])
        self.assertEqual(lock(pool,row,2),[p,r,q])
        row['finalists'][0]['id']='changed'
        with self.assertRaisesRegex(ValueError,'changed'):
            lock(pool,row,1)

    def test_ladder_and_selection_are_complete_and_contiguous(self):
        root=self.root/'queue'
        pool=self.party()
        key=pool.team.key
        team=dict(names=pool.team.names,low=pool.low,high=pool.high)
        def item(gold):
            x=pool.preset(gold)
            return dict(gold=gold,names=pool.team.names,finalists=[
                dict(plan=x,id=fingerprint(render(pool,x,1)),stable=True,strict=True,mean=500,sd=6,n=24,personal=401)])
        for g in (pool.low,4,12,pool.high):
            save(location(root,key,g),item(g))
        save(root/'manifest.json',dict(jobs=4))
        points=load_points([root])
        teams=select(self.lib,points,('low','4','12','full'),2,1)
        self.assertEqual(list(teams),[key])
        for reverse in (False,True):
            queue=prepare(self.lib,{key:team},points,reverse)
            steps=queue[0]['steps']
            self.assertEqual(len(steps),pool.high-pool.low+1)
            self.assertEqual(steps[0]['gold'],pool.high if reverse else pool.low)
            for i,step in enumerate(steps):
                g=step['gold']
                self.assertTrue(step['seeds'])
                for p in step['seeds']:
                    pool.check(p,g)
                if i:
                    prev=item(steps[i-1]['gold'])
                    parents=list(propagate(pool,prev,g,random.Random(19)))
                    self.assertTrue(parents)
                    for p in parents:
                        pool.check(p,g)
        packed=prepare(self.lib,{key:team},points,reverse=True,packed=True,retain=True)
        for step in packed[0]['steps']:
            self.assertNotIn('seeds',step)
            g=step['gold']
            self.assertEqual(step.get('retain',False),(key,g) in points)
            if step.get('retain'):
                self.assertEqual(Plan.decode(extract(step)[0]),pool.preset(g))
        from .field.ladder import previous_rounds
        earlier=self.root/'earlier-grid'
        one=item(4)
        plan=one['finalists'][0]['plan']
        other=replace(plan,0,(plan.rotation[0]+1)%6)
        one['finalists'][0].update(plan=other,id=fingerprint(render(pool,other,1)))
        save(location(earlier,key,4),one)
        save(earlier/'manifest.json',dict(jobs=1))
        final,prior=previous_rounds([earlier,root,earlier])
        multi=prepare(self.lib,{key:team},final,reverse=True,packed=True,retain=True,previous=prior)
        step=next(j for j in multi[0]['steps'] if j['gold']==4)
        self.assertEqual(step['protect'],2)
        self.assertEqual([Plan.decode(x) for x in extract(step)[:2]],[other,plan])
        save(root/'manifest.json',dict(jobs=5))
        with self.assertRaisesRegex(ValueError,'expected'):
            load_points([root])

    def test_both_sweeps_are_protected_before_refinement(self):
        pool=self.party()
        key=pool.team.key
        t=dict(names=pool.team.names,low=pool.low,high=pool.high)
        teams={key:t}
        roots=[self.root/'ascend',self.root/'descend']
        for index,root in enumerate(roots):
            for g in range(pool.low,pool.high+1):
                plan=replace(pool.preset(g),0,index)
                f=dict(plan=plan,stable=True,strict=True,n=24,mean=420 if (g==10 and index) else 490,
                       personal=400,sd=16)
                save(location(root,key,g),dict(heats=[],finalists=[f],gold=g,names=pool.team.names))
            save(root/'manifest.json',dict(jobs=pool.high-pool.low+1))
        parents=record_points(teams,roots)
        jobs=refine(self.lib,teams,parents,'risk')
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0]['gold'],10)
        self.assertEqual(jobs[0]['protect'],2)
        self.assertEqual([p.rotation[0] for p in jobs[0]['seeds'][:2]],[1,0])
        self.assertIn('lost',jobs[0]['tags'])
        self.assertIn('dip',jobs[0]['tags'])
        packed=refine(self.lib,teams,parents,'risk',packed=True)
        self.assertEqual([Plan.decode(p) for p in extract(packed[0])],jobs[0]['seeds'])
        for job in refine(self.lib,teams,parents):
            for p in job['seeds']:
                pool.check(p,job['gold'])
        fake=self.root/'holdout.json'
        save(fake,dict(detail={},raw=[]))
        with self.assertRaisesRegex(ValueError,'search heats'):
            leaders(fake)

    def test_recharge_swaps_keep_cost_and_do_not_touch_rotation_or_equipment(self):
        from tools.dps.campaign.field.reserve_energy import changes,propose
        pool=self.party('mitya',('valeriy','odette','diona'))
        p=pool.preset(4)
        rows=list(propose(pool,p))
        self.assertEqual(rows[0],p)
        self.assertGreater(len(rows),5)
        self.assertEqual(len(set(rows)),len(rows))
        for q in rows[1:]:
            self.assertEqual(q.rotation,p.rotation)
            self.assertIn('充能+',changes(pool,p,q))
            diff=[(a,b) for a,b in zip(p.members,q.members) if a!=b]
            self.assertEqual(len(diff),1)
            a,b=diff[0]
            self.assertEqual(a._replace(rolls=b.rolls),b)
            self.assertEqual(sum(dict(a.rolls).values()),sum(dict(b.rolls).values()))
            pool.check(q,4)
        if BINARY:
            from tools.dps.campaign.field.reserve_energy import measure
            bench=Bench(Path(BINARY))
            self.addCleanup(bench.close)
            for seconds,drops in ((120,True),(120,False),(180,False)):
                scores,bursts,_=measure(bench,pool,rows[-1],seconds,drops,3,99992)
                self.assertEqual(len(scores),3)
                self.assertEqual(len(bursts),4)

    def test_revisit_only_stable_losing_rosters_near_the_lead(self):
        from tools.dps.campaign.field.rematch import prepare as reenter
        pools=[self.party('odette',('anastasya','yumemizukimizuki',third))
               for third in ('sucrose','faruzan','qiqi','diona')]
        def score(i,mean,stable=True):
            pool=pools[i]
            plan=pool.preset(4)
            f=dict(id=fingerprint(render(pool,plan,1)),plan=plan,n=32,sd=0,mean=mean,
                   stable=stable,strict=True)
            file=location(self.root/'losers',pool.team.key,4)
            save(file,dict(key=pool.team.key,names=pool.team.names,finalists=[f],heats=[[1]]))
            return (pool.team.key,4),file
        reference=dict([score(0,100)])
        other=dict([score(1,96),score(2,94),score(3,102,False)])
        out=reenter(self.lib,reference,{**reference,**other})
        self.assertEqual(out['pairs'],[['odette',4,pools[0].team.key,pools[1].team.key]])
        self.assertFalse(reenter(self.lib,reference,other,.97)['pairs'])
        self.assertEqual(len(out['jobs']),2)
        for pool,job in zip(pools,out['jobs']):
            self.assertEqual(job['key'],pool.team.key)
            self.assertTrue(job['retain'] and job['protect']>=1)
            for p in extract(job):
                pool.check(Plan.decode(p),4)

    def test_individual_spend_selection_and_script_reuse(self):
        from tools.dps.campaign.field.personal import attach,nominate,prepare,own
        base=dict(n=100,sd=20,personal=500)
        self.assertAlmostEqual(own(base),498.9)
        self.assertAlmostEqual(own(dict(base,personalSD=10)),499.45)
        pool=self.party('cyno',('alyosha','anastasya','odette'))
        key=pool.team.key
        root=self.root/'own'
        teams={key:dict(names=pool.team.names,low=pool.low,high=pool.high)}
        def candidate(p,personal):
            return dict(id=fingerprint(render(pool,p,1)),plan=p,n=80,sd=.5,mean=600,
                        personal=personal,stable=True,strict=True)
        p=pool.preset(4)
        q=replace(p,0,(p.rotation[0]+1)%6)
        save(location(root,key,4),dict(key=key,names=pool.team.names,gold=4,objective='personal',
                                       heats=[[1]],finalists=[candidate(p,200),candidate(q,320)]))
        save(root/'manifest.json',dict(jobs=1))
        generated=prepare(self.lib,teams,[root])
        self.assertEqual(generated[0]['objective'],'personal')
        self.assertEqual(Plan.decode(extract(generated[0])[0]),q)
        for plan in ([p],[p,q],[q,p]):
            job=dict(key=key,gold=4,names=pool.team.names,plans=plan.copy())
            attach(self.lib,teams,[job],root,complete=False)
            self.assertEqual(len(job['plans']),2)
            self.assertEqual(job['plans'][0],plan[0])
            self.assertEqual(job['special']['primary'],plan[0]==q)
            self.assertEqual(job['special']['id'],candidate(q,320)['id'])
        samples=[(100,'A',None),(97,'B',None),(90,'C',None)]
        self.assertEqual(len(nominate({('cyno',4):samples})),3)
        self.assertEqual(len(nominate({('cyno',12):samples})),2)
        self.assertEqual(nominate({('cyno',12):samples},True),{('A',12)})

    def test_saved_winners_can_recover_from_a_low_first_heat(self):
        pool=self.party()
        g=4
        seeds=[replace(pool.preset(g),0,i) for i in range(6)]
        ids=[fingerprint(render(pool,q,1)) for q in seeds]
        self.assertEqual(len(set(ids)),6)
        class FakeBench:
            def run(self,script,n,seed,goal):
                last=fingerprint(script)==ids[-1]
                score=100 if last and n==8 else 1 if last else 60
                members=[dict(fieldFrames=x*n,skills=3*n,bursts=2*n,normals=10*n,charges=1*n,
                              damage=x*n,critable=0,overflow=0,early=n) for x in (4200,1000,1000,1000)]
                return dict(n=n,mean=score,sd=.2,members=members)
        result=Race(pool,FakeBench(),g,'test-retain',BUDGETS['test']).run(seeds,protect=6,retain=True)
        self.assertEqual(result['finalists'][0]['id'],ids[-1])
        self.assertEqual([(r['id'],r['n']) for r in result['retained']],[(i,8) for i in ids])
        self.assertEqual(result['samples'],sum(n*count for _,n,_,count,_ in result['heats']))
        with self.assertRaisesRegex(ValueError,'insufficient room'):
            Race(pool,FakeBench(),g,'test-retain',BUDGETS['test']).run(seeds,protect=7,retain=True)

    def test_exchange_preserves_identity_cost_and_own_seats(self):
        pool=self.party()
        allies=('diona','fischl','barbara')
        root=self.root/'share'
        donors=(self.party(allies=allies),self.party('sandrone',allies),pool)
        points={}
        for i,donor in enumerate(donors):
            key=donor.team.key
            for g in (4,donor.high):
                p=replace(donor.preset(g),1,15+i)
                f=dict(plan=p,stable=True,strict=True,n=12,mean=700,personal=400,sd=16)
                path=location(root,key,g)
                save(path,dict(gold=g,key=key,heats=[[0]],names=donor.team.names,finalists=[f]))
                points[key,g]=path
        book=Exchange(self.lib,points)
        for g in (4,pool.high):
            sources=list(book.donors(pool,g,6))
            self.assertEqual([s.key for s in sources],[donors[0].team.key])
            base=[pool.preset(g)]
            new=book.enrich(pool,g,base,12)
            self.assertTrue(new and any(q.rotation[1]==15 for q in new))
            self.assertFalse(set(base)&set(new))
            self.assertEqual(len(set(new)),len(new))
            for p in new:
                pool.check(p,g)
        self.assertEqual(book.enrich(pool,7,[pool.preset(7)],12),[])
        save(path,dict(raw=[],detail=None))
        with self.assertRaisesRegex(ValueError,'search results'):
            Exchange(self.lib,points)

    def test_weapon_sweep_runs_on_fixed_entrant_in_late_rounds_only(self):
        pool=self.party()
        g=4
        p=pool.preset(g)
        self.assertFalse(BUDGETS['cup'].coverage)
        class FakeBench:
            def __init__(self):
                self.visited=set()
            def run(self,script,n,seed,goal):
                self.visited.add(fingerprint(script))
                members=[dict(fieldFrames=x*n,skills=3*n,bursts=2*n,normals=10*n,charges=1*n,
                              damage=x*n,critable=0,overflow=0,early=n) for x in (4200,1000,1000,1000)]
                return dict(n=n,mean=60,sd=.2,members=members)
        bench=FakeBench()
        result=Race(pool,bench,g,'test-weapons',BUDGETS['sweep']).run([p],protect=1)
        fixed=[q for i in range(4) for q in pool.weapons(p,g,i)]
        self.assertEqual(result['arms'],[len(fixed)]*2)
        self.assertTrue(all(fingerprint(render(pool,q,1)) in bench.visited for q in fixed))
        bench=FakeBench()
        result=Race(pool,bench,g,'test-sets',BUDGETS['equipment']).run([p],protect=1)
        self.assertEqual(result['gear']['weapon'],len(fixed))
        self.assertEqual(result['gear']['set'],4*(len(pool.catalog['sets'])-1))
        for tag,q in equipment(pool,p,g,random.Random(7)):
            if tag in ('weapon','set','main'):
                self.assertIn(fingerprint(render(pool,q,1)),bench.visited)

    def test_serialized_release_and_reports(self):
        # Small, temporary schema fixtures. Each driver needs one team at 1
        # gold and a four-limited team to reach the 48-gold endpoint.
        root=self.root/'release-test'
        assets=root/'data'
        fake=root/'fixture'
        lock=root/'lock.gz'
        totals=root/'totals.json'
        save(fake,{})
        engine=digest(fake)
        coverage=dict(teams=7*310124)
        stages=[dict(samples=7*310124,label='screen')]
        save(totals,dict(catalog='test',engine=engine,coverage=coverage,stages=stages))
        docs=[]
        history=[]
        jobs=[]
        teams={}
        specialists={k:[] for k in DRIVERS}
        from .field.publish import build_rows
        from .field import warmstart
        portable=[]
        from .field.edition import schedule,rite
        initial={}
        directory={g:{} for g in range(1,49)}
        for k in DRIVERS:
            for allies in [('barbara','fischl','diona'),('furina','kaedeharakazuha','yelan'),('bennett','kaedeharakazuha','yelan')]:
                pool=self.party(k,allies)
                team=pool.team
                key=public_id(team.key)
                sparse='bennett' in allies
                teams[team.key]=dict(names=team.names,low=pool.low,high=pool.high,milestones=sparse)
                series=[]
                for g in schedule(teams[team.key]):
                    jobs.append(dict(names=team.names,key=team.key,gold=g,n=2))
                    p=pool.preset(g)
                    people=[dict(name=name,cons=b.cons,level=b.level,weapon=b.weapon,refine=b.refine,
                                 set=b.artifact,rolls=dict(b.rolls),mains=list(b.mains))
                            for name,b in zip(team.names,p.members)]
                    sample=dict(dps=50,field=60,half=.5,normal=8,charge=0,skill=3,burst=3)
                    scene=dict(members=[sample]*4,seed=5)
                    d=dict(team=key,gold=g,first=2,longest=2,n=2,mean=100+g,half=1,rate=None,
                           members=people,at=1000,phase=0,candidates=1,duration=120,script=render(pool,p,2),
                           scenes=[scene],cost=list(allocation(p,team.names,pool.catalog)),
                           rotation={'field':'test'},alternatives=[])
                    point=[*snapshot(d),*context(d)]
                    if g>len(specialists[k]):
                        specialists[k].append(dict(team=key,alt=0,point=point))
                        d.update(personalPick=True)
                        jobs[-1].update(special=dict(id=fingerprint(d['script'])))
                    portable.append(warmstart.entry(jobs[-1],dict(detail=d,raw=[dict(plan=p)])))
                    save(assets/f'{PREFIX}{key}-{g}.js',[d])
                    directory[g][key]=build_rows(d)
                    series.append(point)
                    history.append([key,g,[1000,d['mean'],1,0,None,None,None,1,point[12]]])
                initial[team.key]=dict(lists=['全池提名'],passed=True,rank=10,
                                      score=80,own=50,field=60,source='test',qualified=100)
                docs.append(dict(id=key,names=team.names,min=pool.low,max=pool.high,points=series,
                                 milestones=sparse,screen=initial[team.key],rite=rite(team.names)))
        save(totals,dict(catalog='test',engine=engine,coverage=coverage,stages=stages,screen=initial))
        coverage4=dict(teams=len(teams))
        save(lock,dict(teams=teams,jobs=jobs,partial=False,bad=[],version=VERSION,catalog='test',
                       personal=dict(counts=dict(shared=336)),controls=dict(counts=coverage4)))
        stages.append(dict(samples=2*len(jobs),alts=0,n=2*len(jobs),label='verify',
                           personal=336,personalExtra=0))
        meta=dict(engine=engine,lock=digest(lock),catalog='test',demo=False,coverage=coverage,edition='field',
                  drivers=DRIVERS,duration=120,seedSpace=VERSION,searchEngine=engine,
                  stages=stages,samples=[2],milestones=len(DRIVERS),controls=coverage4)
        idx=dict(meta=meta,teams=docs,catalog=self.lib.catalog,rev=91,total=len(jobs),specialists=specialists)
        starts=root/'summary/starts.json.gz'
        save(starts,warmstart.archive(teams,portable,'test',digest(lock)))
        meta['starts']=digest(starts)
        meta['configurations']={g:sum(len(x) for x in entries.values()) for g,entries in directory.items()}
        for g,entries in directory.items():
            save(assets/f'{PREFIX}builds-{g}.js',[dict(gold=g,rev=91,teams=entries)])
        save(assets/f'{PREFIX}index.js',[idx])
        save(assets/f'{PREFIX}live.js',[dict(rev=91,total=len(jobs),samples=sum(v['samples'] for v in stages),
                                               status='complete')])
        save(assets/f'{PREFIX}changes.js',[dict(rev=91,history=history)])
        data=inventory(assets,lock,totals,fake)
        self.assertEqual(len(data['files']),len(jobs)+3+48)
        docs[-1]['milestones']=False
        save(assets/f'{PREFIX}index.js',[idx])
        with self.assertRaisesRegex(ValueError,'changed coverage'):
            inventory(assets,lock,totals,fake)
        docs[-1]['milestones']=True
        save(assets/f'{PREFIX}index.js',[idx])
        save(assets/f'{PREFIX}builds-1.js',[dict(gold=1,rev=90,teams=directory[1])])
        with self.assertRaisesRegex(ValueError,'build directory'):
            inventory(assets,lock,totals,fake)
        save(assets/f'{PREFIX}builds-1.js',[dict(gold=1,rev=91,teams=directory[1])])
        manifest=root/'manifest.json'
        save(manifest,data)
        out=root/'summary'
        export(assets,manifest,out)
        with (out/'frontier.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(len(list(csv.DictReader(f))),336)
        with (out/'four.csv').open(encoding='utf-8-sig') as f:
            data4=list(csv.DictReader(f))
            self.assertEqual(sum(r['限制']=='主案' for r in data4),len(teams))
            self.assertTrue(all(r['方案序号']=='0' and r['较主案配对差']=='0' for r in data4))
        self.assertIn('起步命座',(out/'four.md').read_text(encoding='utf-8'))
        with (out/'rosters.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(sum(r['覆盖档位']=='重点档' for r in csv.DictReader(f)),len(DRIVERS))
        with (out/'screen.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(len([r for r in csv.DictReader(f) if r['单场队伍名次']=='10']),len(teams))
        with (out/'partners.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(len(list(csv.DictReader(f))),len(DRIVERS)*2*4)
        with (out/'allies.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(len(list(csv.DictReader(f))),len(DRIVERS)*2*4)
        from .field.replay import verify,record
        self.assertEqual(verify(out)['prices'],336)
        self.assertIn('starts.json.gz',(out/'README.md').read_text(encoding='utf8'))
        self.assertEqual(sum(len(warmstart.checked(self.lib,j)) for j in portable),len(jobs))
        row,program=record(out,docs[0]['id'],4)
        self.assertEqual(row['脚本指纹'],fingerprint(program))
        with self.assertRaisesRegex(ValueError,'no tested'):
            record(out,docs[-1]['id'],5)
        docs[-1]['screen']['rank']=1
        save(assets/f'{PREFIX}index.js',[idx])
        with self.assertRaisesRegex(ValueError,'nomination'):
            inventory(assets,lock,totals,fake)
        docs[-1]['screen']['rank']=10
        save(assets/f'{PREFIX}index.js',[idx])
        self.assertEqual(len(list((out/'scripts').glob('*.gcsim'))),28)
        self.assertEqual(len(list((out/'personal').glob('*.gcsim'))),336)
        with (out/'personal.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(len(list(csv.DictReader(f))),336)
        cases=list(selected(assets,data,(1,4,12,48)))
        self.assertEqual(len(cases),28)
        self.assertTrue(all(d['gold']==g and d['members'][0]['name']==k for k,g,_,d in cases))
        meta['demo']=True
        save(assets/f'{PREFIX}index.js',[idx])
        with self.assertRaisesRegex(ValueError,'test data'):
            inventory(assets,lock,totals,fake)
        meta['demo']=False
        docs[-1]['points'].pop()
        save(assets/f'{PREFIX}index.js',[idx])
        with self.assertRaisesRegex(ValueError,'skipped budget'):
            inventory(assets,lock,totals,fake)

    def test_post_search_crossover_preserves_gear_and_refuses_foreign_rosters(self):
        pool=self.party('mitya',('odette','diona','valeriy'))
        alt=self.party('mitya',('odette','fischl','valeriy'))
        old=render(pool,pool.preset(4),17)
        new=render(pool,replace(pool.preset(4,'weapon'),1,5),17)
        self.assertNotEqual(split(old)[:2],split(new)[:2])
        self.assertEqual(align(old),old)
        self.assertEqual(align(old.replace(' +params=[community_frames=1]','')),old)
        self.assertEqual(compose(old,new),split(old)[0]+split(new)[1])
        with self.assertRaisesRegex(ValueError,'lineups'):
            compose(old,render(alt,alt.preset(4),17))

    def test_stage_replay_only_exchanges_rotations(self):
        pool=self.party('sandrone')
        root=self.root/'stage-check'
        base=pool.preset(4)
        latest=replace(pool.preset(4,'weapon'),1,7)
        item=dict(plan=base,id=fingerprint(render(pool,base,1)))
        row=dict(names=pool.team.names,gold=4,heats=[[0,1,1]],finalists=[item])
        path=location(root,pool.team.key,4)
        save(path,row)
        self.assertEqual(checkpoint(pool,4,root),base)
        plans=trials(pool,4,[base]*4,latest)
        self.assertEqual(len(plans),7)
        self.assertNotEqual(base.members,latest.members)
        self.assertEqual(plans['定案配装和入围循环'].members,latest.members)
        self.assertEqual(plans['入围配装和定案循环'].members,base.members)
        self.assertEqual(plans['定案配装和入围循环'].rotation,base.rotation)
        self.assertEqual(plans['入围配装和定案循环'].rotation,latest.rotation)
        item['id']='changed'
        save(path,row)
        with self.assertRaisesRegex(ValueError,'checkpoint script'):
            checkpoint(pool,4,root)

    def test_combination_retests_disjoint_edits_without_violating_level_cap(self):
        from .field.combine import combine,rolls
        from .field.propose import replace
        pool=self.party()
        start=pool.preset(8)
        for i in range(4):
            start=start.change(i,level=90)
        changed=replace(start,0,(start.rotation[0]+1)%6)
        a,b=start.change(0,level=100),start.change(1,level=100)
        # The support level alternative loses by itself. It can still be
        # considered together with a turn-order edit.
        ordered=[changed,a,start,b]
        combos=list(combine(start,ordered,dict(zip(ordered,[20,19,18,17])),8))
        self.assertIn(changed.change(0,level=100),combos)
        self.assertIn(changed.change(1,level=100),combos)
        self.assertEqual(len(combos),len(set(combos)))
        self.assertTrue(set(combos).isdisjoint(ordered))
        for p in [*combos,*rolls(pool,start,8)]:
            pool.check(p,8)

    def test_pair_proposals_only_change_two_and_never_reoffer_the_excluded(self):
        from .field.pair_search import quality,suggestions
        rows={'base':(100,65,('alyosha','diona','odette'),dict(plan=None))}
        signals=quality({'mitya':rows})
        found=suggestions(self.lib,'mitya',rows,signals,set(),48)
        self.assertEqual(len(found),48)
        for names,(source,kept,pair,tag) in found.items():
            self.assertEqual(names[0],'mitya')
            self.assertEqual(set(names[1:])&set(rows[source][2]),{kept})
            self.assertEqual(set(names[1:])-set(rows[source][2]),set(pair))
        self.assertFalse(set(found)&set(suggestions(self.lib,'mitya',rows,signals,set(found),48)))

    def test_two_member_holdout_does_not_promote_a_short_origin(self):
        from .field.expansion_check import nominate
        def case(members,value):
            return (list(members),dict(stable=True,mean=value,sd=0,n=2))
        old={'A':case('abcd',88),'B':case('abce',90),'S':case('abcf',96)}
        new={'T':case('abgh',89),'U':case('abin',85)}
        inputs={k:dict(origin='S',names=v[0],added=v[0][2:],kept='b') for k,v in new.items()}
        selected=nominate(old,new,['a'],origins=inputs,eligible={'A','B'},limit=1)
        self.assertEqual(selected,[('a',1,'T','B','原先领先'),('a',1,'T','S','直接来源')])
        inputs['T']['kept']='f'
        with self.assertRaises(ValueError):
            nominate(old,new,['a'],origins=inputs,limit=1)
        repeat=nominate(old,{'A':case('abcd',99),'B':case('abce',92)},['a'])
        self.assertEqual([x[2] for x in repeat],['B','A'])
        self.assertTrue(all(x[2]==x[3] for x in repeat))

    def test_substitution_pairs_compare_the_original_leader_and_actual_source(self):
        from .field.swap_check import choose,decision
        def row(score,crew):
            return dict(stable=True,score=score,names=['x',*crew])
        base={'a':row(110,'abc'),'b':row(125,'ade'),'c':row(105,'abf')}
        new={'d':row(130,'abg'),'e':row(126,'abh')}
        sources={'d':dict(changes=[('c','f','g'),('a','c','g')]),'e':dict(changes=[('a','c','h')])}
        self.assertEqual(choose(base,new,sources,'x'),[('d','b','a','c','g'),('e','b','a','c','h')])
        self.assertEqual(decision(dict(delta=5,half=5)),'区间含零')
        self.assertEqual(decision(dict(delta=-6,half=5)),'降低')
        sources['d']['changes'][1]=('a','a','g')
        with self.assertRaises(ValueError):
            choose(base,new,sources,'x')

    def test_revision_replay_selects_every_four_and_only_three_more_per_driver(self):
        from .field.revisions import decision,selected
        teams=[]
        for i in range(2):
            for k in DRIVERS:
                teams.append(dict(names=[k],id=k+str(i),points=[[j,100+i] for j in range(1,49)]))
        jobs=list(selected(dict(teams=teams)))
        self.assertEqual(len(jobs),35)
        self.assertEqual(sum(g==4 for _,g,_ in jobs),14)
        self.assertTrue(all(t['id'].endswith('1') and g in (1,12,48) for t,g,extra in jobs if extra))
        self.assertEqual(decision(dict(error='unsupported')),'旧版未能执行')
        self.assertEqual(decision(dict(identical=True)),'逐场相同')
        self.assertEqual(decision(dict(identical=False,delta=dict(delta=-2,half=1))),'降低')
        self.assertEqual(decision(dict(identical=False,delta=dict(delta=2,half=3))),'区间含零')
        test=dict(identical=True,ownIdentical=False,own=dict(delta=3,half=2))
        self.assertEqual(decision(test,personal=True),'提高')
        self.assertEqual(decision(dict(test,ownIdentical=True),personal=True),'逐场相同')
        self.assertEqual(decision(dict(error='旧版未执行'),personal=True),'旧版未能执行')

    def test_report_overview_only_uses_matched_prices_and_conditions(self):
        from .field.summary import changes
        from .field.report import write_csv
        from .field.edition import NAMES
        from .field.practice import SWAP
        out=self.root/'overview'
        out.mkdir()
        names=[NAMES[k] for k in DRIVERS]
        write_csv(out/'frontier.csv',['主C','预算','实投最高队','队伍DPS','队伍95%半宽','该队主C个人DPS','实投队伍链接'],
                  [[n,4,'a',10000,1,7000,n+'link'] for n in names])
        write_csv(out/'personal.csv',['主C','实投','个人优先阵容','个人DPS','对应队伍DPS','详情链接'],
                  [[n,4,'b',8000,9000,n+'own'] for n in names])
        write_csv(out/'timing.csv',['主C','切人帧','团队DPS','团队差值','主C条件'],
                  [[n,t,10000,12-t,'通过'] for n in names for t in SWAP])
        write_csv(out/'recharge.csv',['主C','秒','敌方掉球','主案链接','副词条调整','差值','配对95%半宽'],
                  [[n,t,d,n+'link','none',2,1] for n in names for t,d in [(120,'有'),(120,'无'),(180,'无')]])
        write_csv(out/'sensitivity.csv',['主C','实投','时长秒','外部无元素微粒','原榜链接','相对120秒有球变化%'],
                  [[n,g,t,d,n+'link',-1] for n in names for g in (1,4,12,48)
                   for t,d in [(120,0),(120,19),(180,0),(180,29)]])
        self.assertIn('安娜',''.join(changes(out)))
        with (out/'overview.csv').open(encoding='utf-8-sig') as f:
            data=list(csv.DictReader(f))
        self.assertEqual(len(data),len(DRIVERS))
        self.assertTrue(all(r['换人18帧变化%']=='-0.06' for r in data))
        with (out/'sensitivity.csv').open('a',encoding='utf8') as f:
            f.write('安娜,4,120,19,安娜link,-2\n')
        with self.assertRaisesRegex(ValueError,'sensitivity'):
            changes(out)

    def test_execution_timing_is_one_variable_at_a_time(self):
        from tools.dps.campaign.field.practice import cases,visits,SWAP
        s='before; delay(1); after;'
        tests=list(cases(s,1))
        self.assertEqual(tests[:len(SWAP)],[(i,1,s) for i in SWAP])
        self.assertEqual(tests[len(SWAP)],(12,0,'before;  after;'))
        self.assertEqual(tests[-1],(12,4,'before; delay(4); after;'))
        self.assertEqual(len(list(cases('test;',0))),len(SWAP))
        with self.assertRaisesRegex(ValueError,'unexpected delay'):
            list(cases(s,0))
        events=[[1,1,'hold',-1,False],[31,0,'attack'],[59,0,'attack'],[62,0,'skill'],[88,1,'burst']]
        self.assertEqual(list(visits(events,['主','辅'])),
                         [(1,'辅','长 E'),(31,'主','2A → E'),(88,'辅','Q')])

    def test_sensitivity_only_changes_scene(self):
        pool=self.party()
        source=render(pool,pool.preset(4),75)
        self.assertEqual(scenario(source,75,120,True),source)
        modified=scenario(source,5,180,False)
        self.assertEqual(modified.splitlines()[0],'options iteration=5 duration=180 swap_delay=12 hitlag=true;')
        self.assertEqual(modified.splitlines()[1:],source.splitlines()[1:2]+source.splitlines()[3:])
        with self.assertRaisesRegex(ValueError,'particle supply'):
            scenario(source.replace('amount=1','amount=2'),1,180,True)
        with self.assertRaisesRegex(ValueError,'unknown source'):
            scenario(source.replace('hitlag=true','hitlag=false'),1,180,True)

    @unittest.skipUnless(BINARY,'set KIRARA_BENCH to run sensitivity integration tests')
    def test_bench_sensitivity_counts_and_matching_seeds(self):
        bench=Bench(BINARY)
        self.addCleanup(bench.close)
        pool=self.party()
        outcomes=measure(bench,render(pool,pool.preset(4),3),3,57)
        self.assertEqual([r['particles'] for r in outcomes.values()],[19,0,29,0])
        self.assertEqual(outcomes[120,True]['change'],0)
        self.assertEqual(outcomes[120,True]['dhalf'],0)
        self.assertTrue(all(0<r['personal']<r['mean'] and 0<r['field']<t
                            for (t,_),r in outcomes.items()))

    @unittest.skipUnless(BINARY,'set KIRARA_BENCH to run verification integration tests')
    def test_bench_holdout_cannot_be_edited(self):
        bench=Bench(BINARY)
        self.addCleanup(bench.close)
        pool=self.party('anastasya',('alyosha','diona','kaeya'))
        g=12
        j=next(i for i,c in enumerate(combos('anastasya')) if c.parameters==(6,1,4,4,'check'))
        p=replace(replace(pool.preset(g),1,j),7,5)
        meta=dict(id='field-test',version=VERSION)
        seed=stable_seed(VERSION,'holdout',meta['id'],pool.team.key,g)
        raw=bench.run(render(pool,p,6),6,seed,'',True,per_member=True)
        replay=bench.run(render(pool,p,6),1,seed,'',True,per_member=True,schedule=True)
        extra=timeline(replay,raw)
        self.assertIsNotNone(extra)
        self.assertTrue(extra['actions'] and all(2100<=v[0]<=7200 for v in extra['actions']))
        replay['members'][0]['fieldValues'][0]+=1
        self.assertIsNone(timeline(replay,raw))
        info=describe(pool,p,g,raw,seed)
        self.assertTrue(audit(pool,p,g,raw,info))
        info.update(team=pool.team.key,gold=g,alternatives=[])
        job=dict(names=pool.team.names,key=pool.team.key,gold=g,n=6,plans=[p])
        results=[dict(plan=p,values=raw['values'],personal=[m['dpsValues'] for m in raw['members']],
                      field=[m['fieldValues'] for m in raw['members']])]
        response=dict(detail=info,raw=results,seed=seed)
        self.assertEqual(check(self.lib,job,response,meta),info)
        for mutate in ('field','personal'):
            bad=deepcopy(response)
            bad['raw'][0][mutate][1][0]+=1
            with self.assertRaises(ValueError):
                check(self.lib,job,bad,meta)
        bad=deepcopy(response)
        bad['detail']['mean']+=8
        with self.assertRaises(ValueError):
            check(self.lib,job,bad,meta)


if __name__=='__main__':
    unittest.main()
