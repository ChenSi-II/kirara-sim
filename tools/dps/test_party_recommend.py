"""Purchase selection controls. Uses dummy scores and zero weights only."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .test_party_value import Stub
from .campaign.live.party_deep import read
from .campaign.live.party_gear import pool_for,setup
from .campaign.live.party_kits import kits
from .campaign.live.party_value import GOLD,save,sweep,take,unpack
from .campaign.live.party_value_buy import config,inspect,purchases
from .campaign.live.party_value_policy import HOLD,checksum
from .campaign.live.party_value_recommend import (ALL,METHODS,WIDTH,compare_costs,examples,
                                                   freeze,raw_effects,recommend)
from .campaign.live.party_value_recommend_run import (SCREEN,TEST,lock_choices,menu,one,trial_ids)
from .campaign.live.party_value_recommend_report import audit,paired,stats
from .campaign.live.party_value_search import wide_pool
from .campaign.live.roster import ROLES
from .campaign.live.rules import Plan
from .campaign.live.run import encode


class RecommendationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        roles=patch.dict(ROLES)
        roles.start()
        cls.addClassCleanup(roles.stop)
        cls.data=kits()
        cls.c=setup(cls.data)
        cls.keys=['ganyu+nicole+shenhe','bennett+nicole+thoma','nicole+pingmo+xingqiu',
                  'collei+kaedeharakazuha+nicole','nicole+thoma+yelan']
        cls.jobs={k:sweep(k,pool_for(k,cls.c),Stub()) for k in cls.keys}
        cls.header,cls.rows=examples(cls.data,cls.c,cls.jobs,cls.keys[2:])
        cls.blank=[([[0]*len(cls.header['schema'])],[1.0])]

    def source(self,k):
        job=self.jobs[k]
        group=wide_pool(k,self.c)
        policies=unpack(job,pool_for(k,self.c))
        source=dict(stage=0,key=k,levels=[dict(g=g,locked=[z[0]]) for g,z in policies.items()])
        source=json.loads(encode(source))
        choices=[recommend(group,self.data,job,policies[g][0],self.header,self.blank) for g in GOLD[:2]]
        return group,source,choices

    def test_training_only_partition_and_unseen_tags(self):
        altered=deepcopy(self.jobs)
        for k in self.keys[:2]:
            altered[k]=None
        meta,rows=examples(self.data,self.c,altered,self.keys[2:][::-1])
        self.assertEqual((meta,rows),(self.header,self.rows))
        self.assertEqual(meta['observations'],len(rows))
        self.assertNotIn('ally:ganyu',meta['schema'])
        self.assertTrue(all(v and max(i for i,x in v)<len(meta['schema']) and abs(y)<100
                            for v,y in rows))
        with self.assertRaisesRegex(ValueError,'training partition'):
            examples(self.data,self.c,self.jobs,[self.keys[2]]*2)
        with self.assertRaisesRegex(ValueError,'test set'):
            freeze(self.data,self.c,altered,{'audit':self.keys[:2]}, {},meta,self.blank)

    def test_four_choices_and_exact_one_more(self):
        for k in self.keys:
            pool,source,slates=self.source(k)
            job=self.jobs[k]
            train=compare_costs(pool_for(k,self.c),job)
            self.assertGreaterEqual(len(train),20)
            for s in slates:
                p,options=menu(pool,source,s)
                self.assertEqual(Plan.decode(source['levels'][s['g']-3]['locked'][0]),p)
                self.assertEqual(list(purchases(pool,p)),options)
                fees=raw_effects(pool,job,p)
                self.assertEqual(set(fees),{inspect(pool,p,q) for q in options})
                self.assertEqual(s['picks']['average'],s['picks']['neural'])
                self.assertEqual(len({s['predicted'][i]['axis'] for i in s['picks']['pilot']}),WIDTH)
                for method in METHODS:
                    self.assertEqual(len(set(s['picks'][method])),WIDTH)
                lines=config(pool,p,SCREEN,s['g']).splitlines()
                for q in options:
                    current=config(pool,q,SCREEN,s['g']+1,p).splitlines()
                    self.assertEqual(len(lines),len(current))
                    self.assertEqual(sum(a!=b for a,b in zip(lines,current)),1)
                damaged=deepcopy(s)
                damaged['picks']['random'][1]=damaged['picks']['random'][0]
                with self.assertRaisesRegex(ValueError,'shortlists'):
                    menu(pool,source,damaged)

    def test_unseen_scores_do_not_affect_partial_choice(self):
        _,_,slates=self.source(self.keys[1])
        for s in slates:
            n=len(s['predicted'])
            for m in METHODS:
                ids=s['picks'][m]
                scores=[100]*n
                initial=lock_choices(s,scores)
                self.assertEqual(initial['winners'][m],min(ids))
                another=next(i for i in range(n) if i not in ids)
                scores[another]=999
                lock=lock_choices(s,scores)
                self.assertEqual(lock['winners'][m],min(ids))
                self.assertEqual(lock['winners']['all'],another)
                self.assertEqual(len(trial_ids(lock)),len(set(lock['winners'].values()))+1)

    def test_resume_audit_and_full_budget(self):
        k=self.keys[0]
        pool,source,slates=self.source(k)
        bench=Stub()
        with TemporaryDirectory() as td:
            root=Path(td)
            run=lambda:one(root,source,slates,self.c,bench,lambda *a:None)
            summary=run()
            self.assertEqual(run(),summary)
            points,verified=audit(root,pool,source,slates)
            self.assertEqual(bench.count,verified+sum(x['ranking'] for x in summary['edges']))
            self.assertEqual(verified,sum(n for _,n,test in bench.calls if test))
            self.assertTrue(all(n==(TEST if test else SCREEN) for _,n,test in bench.calls))
            self.assertFalse({s for s,_,t in bench.calls if t}&{s for s,_,t in bench.calls if not t})
            self.assertEqual(len(set(s for s,_,_ in bench.calls)),4)
            sealed={g:checksum(read(root/f'selected-{g}.json')) for g in GOLD[:2]}
            for g in GOLD[:2]:
                (root/f'paired-{g}.gz').rename(root/f'initial-{g}.gz')
            bench.flip=True
            self.assertEqual(run(),summary)
            self.assertEqual(sealed,{g:checksum(read(root/f'selected-{g}.json')) for g in GOLD[:2]})
            new,_=audit(root,pool,source,slates)
            self.assertNotEqual(new,points)
            path=root/'paired-3.gz'
            item=take(path)
            item['rows']['-1']['seed']+=1
            save(path,item)
            with self.assertRaises(ValueError):
                audit(root,pool,source,slates)

    def test_two_edges_are_clustered_by_party(self):
        records=[]
        for i in range(HOLD):
            for g in GOLD[1:]:
                methods={m:dict(width=17 if m=='all' else WIDTH,hit=True,gain=10,loss=0) for m in ALL}
                methods['neural']['gain']+=i if g==4 else -i
                records.append(dict(key=str(i),g=g,methods=methods,offers=17))
        diff=paired(records,'neural','all')
        self.assertEqual(diff,dict(diff=0,half=0,wins=0,losses=0))
        pooled=stats(records)
        self.assertEqual(pooled['offers'],2*HOLD*17)
        self.assertEqual(pooled['shortlist'],2*HOLD*WIDTH)
        self.assertEqual(pooled['results']['neural']['trials'],2*HOLD*WIDTH*SCREEN)
        self.assertGreater(stats(records[::2])['vs']['all']['half'],0)
        with self.assertRaises(ValueError):
            stats(records[:-1])


if __name__=='__main__':
    unittest.main()
