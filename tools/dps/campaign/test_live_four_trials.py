"""Budget isolation and invariants of the four-gold experiments."""
import unittest
from random import Random

from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.duet import chain, pack
from tools.dps.campaign.live.four_controls import definitions, reset_chain
from tools.dps.campaign.live.four_cover import COST, allocations, aligned, modify, seeds_for
from tools.dps.campaign.live.four_gold import G, KEYS, identities, key_for, seed_for
from tools.dps.campaign.live.four_review import protect, qualified, final_order
from tools.dps.campaign.live.options import spending
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rules import render, validate


class GoldTrials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = read_catalog()
        cls.pools = {key: Pool(BY_KEY[key], cls.catalog) for key in KEYS}

    def test_all_legal_allocations_are_distinct(self):
        expect = dict(oracle=7, lily=21, scroll=35, prism=21, bloom=21, spell=21, fable=35)
        self.assertEqual(COST, 2816)
        self.assertEqual(sum(expect.values()), 161)
        self.assertEqual(set(expect), self.pools.keys())
        for k, p in self.pools.items():
            a = list(allocations(p))
            self.assertEqual(len(a), len(set(a)))
            self.assertEqual(len(a), expect[k])
            for v in a:
                self.assertEqual((len(v),sum(v)),(8,4))
                for i, paid in enumerate(p.chars):
                    self.assertEqual(v[2*i] > 0, bool(paid))
                    self.assertIn(v[2*i+1], range(4))

    def test_each_allocation_tries_every_enabled_weapon(self):
        for pool in self.pools.values():
            base = pool.seed(G)
            for budget in allocations(pool):
                bank = seeds_for(pool,budget,[base],{})
                options = [pool.paid[i] if budget[2*i+1] else pool.free[i] for i in range(4)]
                rest = list(map(set,options))
                limit = 1 + sum(len(o)-1 for o in options)
                self.assertLessEqual(limit,128)
                for _ in range(limit):
                    q = next(bank)
                    self.assertEqual(identities(pool,q),list(budget))
                    validate(q,pool.team,self.catalog,G)
                    for pending,b in zip(rest,q.members):
                        pending.discard(b.weapon)
                self.assertFalse(any(rest))

    def test_mutation_cannot_switch_payment(self):
        rng = Random(404)
        for pool in self.pools.values():
            p = pool.seed(G)
            for budget in allocations(pool):
                defaults = [(pool.paid[i] if budget[2*i+1] else pool.free[i])[0] for i in range(4)]
                q = aligned(pool,p,budget,defaults)
                alt = q
                for _ in range(6):
                    alt = modify(pool,alt,q,rng)
                    self.assertEqual(spending(pool,alt),budget)
                    validate(alt,pool.team,self.catalog,G)

    def test_protected_candidates_survive_with_no_double_votes(self):
        pool = self.pools['oracle']
        base = pool.seed(4)
        winners = [next(seeds_for(pool,b,[base],{})) for b in allocations(pool)]
        a = winners[0]
        b,c = list(pool.weapons(a,G,0))[:2]
        d = next(pool.weapons(a,G,1))
        locked = {'guided':b,'deep':d,'original':d}
        group = {'plans':[a,b,c,d],'slots':[2,1,0]}
        self.assertEqual(protect(pool,group,locked),[2,1,0,3])
        self.assertEqual(qualified([[5,0],[3,1],[4,1],[3,1]]),[2,1,3])
        groups = [dict(plans=[p],finalist=0) for p in winners]
        scores = {key_for(p,pool.team): [i+1,1] for i,p in enumerate([*winners,b,d])}
        scores[key_for(d,pool.team)] = [100,0]
        ranked = final_order(pool,groups,locked,scores)
        self.assertEqual(ranked,[b,*reversed(winners[1:])])
        self.assertEqual(len({spending(pool,p) for p in ranked}),7)

    def test_controlled_interventions_change_only_the_intended_inputs(self):
        for key,pool in self.pools.items():
            old = pool.seed(4)
            with self.assertRaises(ValueError):
                reset_chain(old,1)
            for length in (2,5,10):
                base = pack(old,5,1,[3]+[22]*(length-1),14,1,2,1,4,3)
                tests, active = definitions(pool,old,base)
                self.assertEqual(active,7)
                self.assertEqual(tests['e7'], (base,4))
                self.assertEqual(tests['guided'], (old,4))
                self.assertEqual(('five' in tests),bool({'pingmo','qingping'}&set(pool.team.names)))
                for tag,(plan,particles) in tests.items():
                    validate(plan,pool.team,self.catalog,G)
                    self.assertEqual(particles,5 if tag=='five' else 4)
                    if tag in ('az','two'):
                        self.assertEqual(chain(plan.rotation),(int(tag=='two'),)*length)
                        self.assertEqual(plan.members,base.members)
                        self.assertEqual(plan.rotation[:7],base.rotation[:7])
                        self.assertEqual(plan.rotation[8:17],base.rotation[8:17])
                    if tag.startswith('e'):
                        self.assertEqual(plan.rotation[:11],base.rotation[:11])
                        self.assertEqual(plan.rotation[12:],base.rotation[12:])
                        text = render(plan,pool.team,120,1)
                        if tag!='e0':
                            self.assertIn('.yanfei.skill.cd <= 84',text)
                        else:
                            self.assertNotIn('.yanfei.skill.cd <= 84',text)
            if key == 'lily':
                self.assertEqual(tests['noStop'][0].rotation[15],0)
                self.assertEqual(tests['both'][0].rotation,base.rotation)

    def test_validation_seeds_do_not_reuse_training_or_control_draws(self):
        seeds = [seed_for(k,s) for k in KEYS for s in
                 ('deep-check','split-shortlist','split-race','split-lock','review-check',
                  'fixed-cross',*(['cover',i] for i in range(3)))]
        self.assertEqual(len(set(seeds)),len(seeds))
