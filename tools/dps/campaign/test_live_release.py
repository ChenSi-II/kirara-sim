"""Offline results, exchange and restart invariants for the 120 s ladder."""
import copy
import gzip
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools.dps.campaign.live import run
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import build_catalog
from tools.dps.campaign.live.composer import Sequence, attach
from tools.dps.campaign.live.discover import load_seeds
from tools.dps.campaign.live.engine import Bench, Evaluator
from tools.dps.campaign.live.exchange import match_artifacts, match_driver, match_supports, mix, partners
from tools.dps.campaign.live.export import (add_lab, csv_bytes, difference, digest, load_roots,
                                             rows_for_budget, zip_write)
from tools.dps.campaign.live.install_archive import compatible
from tools.dps.campaign.live.pairwise import check_pairs, comparisons, contrast, measure, triangle
from tools.dps.campaign.live.recompare import check as check_study, matched
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rotations import ORDERS
from tools.dps.campaign.live.rules import DURATION, cost, render, validate
from tools.dps.campaign.live.search import STAGES
from tools.dps.campaign.live.verify_bundle import check_files


class SeedExchangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = build_catalog()

    def base(self, key, gold=8):
        return BY_KEY[key], Pool(BY_KEY[key], self.catalog).seed(gold)

    def test_driver_transfer_keeps_recipient_weaves_and_supports(self):
        team, plan = self.base('verdict')
        source, donor = self.base('ink')
        parent = attach(plan._replace(rotation=(2, 0, 1, 2, 1, 1)),
                        Sequence(10, 0, 2, 0, 2, 0, 1, 5))
        donor = attach(donor, Sequence(11, 1, 1, 1, 2, 2, 2, 3))
        child, = match_driver(team, parent, source, donor)
        self.assertEqual(child.rotation[:6], parent.rotation[:6])
        self.assertEqual(child.rotation[6:12], donor.rotation[6:12])
        self.assertEqual(child.rotation[12:], parent.rotation[12:])
        self.assertEqual(child.members, parent.members)
        validate(child, team, self.catalog, 8)
        other, unrelated = self.base('frost')
        self.assertFalse(list(match_driver(team, parent, other, unrelated)))

    def test_plunge_team_converts_a_charge_idea_to_a_plunging_route(self):
        team, plan = self.base('plum')
        source, donor = self.base('butterfly')
        wrapped = attach(donor, Sequence(57, 2, 3, 0, 6, 0))
        child, = match_driver(team, plan, source, wrapped)
        validate(child, team, self.catalog, 8)
        self.assertEqual(child.rotation[9], 4)
        self.assertLessEqual(child.rotation[8], 1)
        self.assertIn('high_plunge', render(child, team, DURATION, 1))

    def test_support_slots_are_mapped_by_name(self):
        team, plan = self.base('ink')  # Yelan, Xingqiu, Bennett
        source, donor = self.base('verdict')  # Pingmo, Yelan, Bennett
        donor = donor._replace(rotation=(ORDERS.index((3, 1, 2)), 0, 1, 2, 1, 1))
        child, = match_supports(team, plan, source, donor)
        self.assertEqual(ORDERS[child.rotation[0]], (3, 2, 1))
        self.assertEqual(child.rotation[2:5], (2, 0, 1))
        self.assertEqual(child.rotation[5], plan.rotation[5])
        self.assertEqual(child.members, plan.members)
        validate(child, team, self.catalog, 8)

    def test_exchange_never_imports_donor_investments(self):
        team, plan = self.base('ink', 11)
        source, donor = self.base('verdict', 16)
        transfers = list(match_artifacts(team, plan, source, donor))
        self.assertTrue(transfers)
        for trial in transfers:
            self.assertEqual(cost(trial, team.names, self.catalog), 11)
            for before, after in zip(plan.members, trial.members):
                self.assertEqual((before.cons, before.weapon, before.refine, before.level),
                                 (after.cons, after.weapon, after.refine, after.level))
        donor = attach(donor, Sequence(10, 1, 1, 1, 2, 2, 2, 3))
        candidate = plan._replace(rotation=(0, 1, 0, 0, 0, 0))
        row = mix(team, 11, {(team.key, 11): plan}, [(source, donor)], [candidate]*20, self.catalog)
        self.assertEqual(set(row), {'team', 'gold', 'options', 'origin'})
        self.assertEqual(row['origin'].count(['evolved', team.key]), 1)
        self.assertIn(['driver', source.key], row['origin'])
        self.assertLessEqual(len(row['options']), 12)
        scripts = {render(plan, team, DURATION, 1)}
        for child in row['options']:
            validate(child, team, self.catalog, 11)
            text = render(child, team, DURATION, 1)
            self.assertNotIn(text, scripts)
            scripts.add(text)

    def test_prioritize_same_driver_then_shared_supports(self):
        for team in BY_KEY.values():
            peers = partners(team)
            self.assertTrue(peers)
            self.assertNotIn(team, peers)
            self.assertEqual(peers, partners(team))
            for peer in peers:
                self.assertTrue(peer.names[0] == team.names[0] or
                                len(set(peer.names[1:]).intersection(team.names[1:])) >= 2)

    def test_discovery_from_checkpoints_keeps_only_the_latest_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = SimpleNamespace(prior=root/'axis', chain=root/'extras', plans=None)
            (args.prior/'ink').mkdir(parents=True)
            (args.chain/'ink').mkdir(parents=True)
            team, plan = self.base('ink')
            for phase in (1, 0):
                choice = plan._replace(rotation=(0, phase, 0, 0, 0, 0))
                d = dict(team=team.key, gold=8, phase=phase, duration=120, mean=42+phase)
                path = args.prior/'ink'/f'08-{phase}.json.gz'
                path.write_bytes(gzip.compress(run.encode(dict(plan=choice, shortlist=[plan], detail=d))))
            extra = args.chain/'ink'/'08.json.gz'
            extra.write_bytes(gzip.compress(run.encode(dict(team='ink', gold=8, options=[plan]))))
            data = load_seeds(args, 'ink')
            self.assertEqual(list(data), [8])
            self.assertEqual(set(data[8]), {'plan', 'shortlist', 'routes'})
            self.assertEqual(data[8]['plan'][1][1], 1)
            self.assertEqual(data[8]['shortlist'], data[8]['routes'])
            extra.write_bytes(gzip.compress(run.encode(dict(team='frost', gold=8, options=[plan]))))
            with self.assertRaises(ValueError):
                load_seeds(args, 'ink')


class ReleaseTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv('KIRARA_BENCH'), 'requires dpsbench')
    def test_cross_phase_comparison_uses_the_destination_prefix(self):
        team = BY_KEY['ink']
        pool = Pool(team, build_catalog())
        earlier = pool.seed(8)
        later = next(pool.level_moves(earlier, 8))._replace(rotation=(2, 1, 0, 0, 0, 0))
        b = Bench(os.environ['KIRARA_BENCH'])
        self.addCleanup(b.close)
        records = []
        for phase, plan in [(0, earlier), (2, later)]:
            ev = Evaluator(pool, 8, b, STAGES[phase].key, lambda *_: None)
            result = ev.evaluate(plan, 4, 'verify', detail=True)
            records.append(ev.output(plan, result, phase, [], []))
        old, new = records
        snapshot = run.encode(records)
        study = matched(pool, old, new, b)
        self.assertEqual(study['samples'], 12)
        self.assertEqual(study['seed'], new['detail']['scenes'][0]['seed'])
        self.assertEqual(study['switches']['n'], 4)
        check_study(study, old, new, team, b, 2)
        self.assertEqual(run.encode(records), snapshot)
        changed = copy.deepcopy(study)
        changed['mixValues']['inputs'][0] += 1000
        with self.assertRaises(ValueError):
            check_study(changed, old, new, team)
        with self.assertRaises(ValueError):
            check_study(dict(study, seed=1), old, new, team)

    def test_paired_triangle_uses_correlated_values_and_reverses_sign(self):
        initial = [100, 200, 300, 400]
        tests = [[75, 250, 300, 375], [80, 255, 305, 380]]
        rows = triangle(initial, tests)
        self.assertEqual(contrast(rows, 1, 2), (5., 0.))
        self.assertEqual(contrast(rows, 2, 1), (-5., 0.))
        self.assertEqual(contrast(rows, 1, 1), (0., 0.))
        self.assertGreater(contrast(rows, 0, 1)[1], 0)
        with self.assertRaises(ValueError):
            contrast(rows, 1, 3)
        with self.assertRaises(ValueError):
            triangle(initial, [tests[0][:-1]])
        with self.assertRaises(ValueError):
            triangle(initial, [[75, float('inf'), 300, 375]])
        cases = [dict(name=name, mean=250+i*5, delta=d[0][0], half=d[0][1])
                 for i,(name,d) in enumerate(zip(['AZ', '2AZ'], rows))]
        old = dict(n=4, reference=250, cases=cases)
        lab = dict(old, pairs=rows)
        record = dict(values=[initial+[8888]], inputValues=tests, detail=dict(actions=lab))
        self.assertEqual(measure(record), rows)
        self.assertEqual(check_pairs(lab), 3)
        self.assertEqual(list(comparisons(lab))[-1], ('AZ', '2AZ', 250, 255, 5., 0.))
        self.assertTrue(compatible(old, lab))
        self.assertTrue(compatible(lab, lab))
        self.assertFalse(compatible(lab, old))
        self.assertFalse(compatible(old, dict(lab, reference=251)))
        rows[1][1][0] = 10
        with self.assertRaises(ValueError):
            check_pairs(lab)
        with self.assertRaises(ValueError):
            measure(record)

    def test_reader_blocking_one_windows_swap_does_not_lose_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'status.json'
            target.write_bytes(b'old')
            ops = Mock(name='os', getpid=os.getpid)
            ops.name = 'nt'
            def replace(src, dest):
                self.assertEqual(dest.read_bytes(), b'old')
                self.assertEqual(src.read_bytes(), b'new')
                if ops.replace.call_count == 1:
                    raise PermissionError('open by another reader')
                os.replace(src, dest)
            ops.replace.side_effect = replace
            with patch.object(run, 'os', ops), patch.object(run.time, 'sleep') as sleep:
                run.atomic(target, b'new')
            self.assertEqual(target.read_bytes(), b'new')
            self.assertEqual(list(target.parent.iterdir()), [target])
            sleep.assert_called_once()
            self.assertEqual(ops.replace.call_count, 2)

    def test_non_windows_permission_error_is_not_silenced(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'status.json'
            target.write_bytes(b'old')
            ops = Mock(name='os', getpid=os.getpid)
            ops.name = 'posix'
            ops.replace.side_effect = PermissionError('not writable')
            with patch.object(run, 'os', ops), self.assertRaises(PermissionError):
                run.atomic(target, b'new')
            self.assertEqual(target.read_bytes(), b'old')
            ops.replace.assert_called_once()

    def test_do_not_count_reruns_or_contradictory_paired_scores_as_gains(self):
        old = dict(mean=100, half=2, phase=0, script='iteration=128\nabc')
        current = dict(mean=120, half=2, phase=1, script='iteration=256\nabc')
        self.assertEqual(difference(None, old)['kind'], '新档')
        self.assertEqual(difference(old, current)['kind'], '同案复测')
        current.update(script='iteration=256\ndef', prior=dict(phase=0, delta=-10, halfDelta=1))
        self.assertEqual(difference(old, current)['kind'], '波动内')
        current['prior']['delta'] = 1
        self.assertEqual(difference(old, current)['kind'], '波动内')
        current['prior']['delta'] = 12
        result = difference(old, current)
        self.assertEqual((result['kind'], result['method'], result['change'], result['ratio']),
                         ('提升', '同种子', 12, .2))
        current.update(mean=80, phase=3, prior=dict(phase=2, delta=1, halfDelta=3))
        self.assertEqual(difference(old, current)['kind'], '下降')
        self.assertEqual(difference(old, current)['method'], '独立均值')

    def test_cap_shows_real_spending_and_exact_can_fall(self):
        points = dict(a=[dict(team='a', gold=1, mean=90), dict(team='a', gold=2, mean=89)],
                      b=[dict(team='b', gold=1, mean=90), dict(team='b', gold=2, mean=90)],
                      c=[dict(team='c', gold=3, mean=110)])
        self.assertEqual(rows_for_budget(points, 0, True), [])
        self.assertEqual(rows_for_budget(points, 2), [points['b'][1], points['a'][1]])
        self.assertEqual(rows_for_budget(points, 2, True), [points['a'][0], points['b'][0]])
        self.assertEqual(rows_for_budget(points, 4), [])

    def test_wrong_initial_mean_cannot_be_added_to_the_lab(self):
        detail = dict(team='ink', gold=8, mean=150000, n=128)
        actions = dict(replays=128, n=128, reference=detail['mean'], simulations=1024, cases=[{}]*8)
        data = Mock()
        data.read.return_value = run.encode([dict(detail, actions=actions)])
        d = copy.deepcopy(detail)
        counts = add_lab(data, d)
        self.assertEqual((counts['labReplays'], counts['labSamples'], counts['labCases']), (128, 1024, 8))
        self.assertEqual(d['actions'], actions)
        with self.assertRaises(ValueError):
            add_lab(data, dict(detail, mean=150002))

    def test_inconsistent_manifests_or_missing_phases_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp)/k for k in ('a', 'b')]
            meta = dict(seedSpace=run.SEED_SPACE, freeC1=sorted(run.FIRST_FREE),
                        duration=120, levels=[8, 12, 16], particles=4,
                        dropFrames=360, dropCount=1, engine='same', phases=[s._asdict() for s in STAGES])
            for i, root in enumerate(roots):
                (root/'ink').mkdir(parents=True)
                (root/'ink'/f'08-{i}.json.gz').touch()
                (root/'manifest.json').write_bytes(run.encode(meta))
            self.assertEqual(load_roots(list(reversed(roots)), 1), (meta, roots))
            with self.assertRaises(ValueError):
                load_roots(roots, 2)
            for root in roots:
                (root/'manifest.json').write_bytes(run.encode(dict(meta,freeC1=[])))
            with self.assertRaises(ValueError):
                load_roots(roots,1)
            (roots[0]/'manifest.json').write_bytes(run.encode(meta))
            (roots[1]/'manifest.json').write_bytes(run.encode(dict(meta, engine='changed')))
            with self.assertRaises(ValueError):
                load_roots(roots, 1)

    def test_deterministic_zip_includes_every_file_and_rejects_changes(self):
        payload = csv_bytes([['中文', '列'], ['逗,号', '双"引号']])
        self.assertTrue(payload.startswith(b'\xef\xbb\xbf'))
        self.assertIn('"逗,号","双""引号"', payload.decode('utf-8-sig'))
        def bundle(content, listed=True):
            data = io.BytesIO()
            with zipfile.ZipFile(data, 'w') as archive:
                zip_write(archive, 'points.csv', content)
                checks = f'{digest(payload)}  points.csv\n' if listed else ''
                zip_write(archive, 'SHA256SUMS', checks.encode())
            return data.getvalue()

        original = bundle(payload)
        self.assertEqual(bundle(payload), original)
        with zipfile.ZipFile(io.BytesIO(original)) as archive:
            self.assertEqual(check_files(archive), 1)
        for invalid in (bundle(b'bad data'), bundle(payload, False)):
            with zipfile.ZipFile(io.BytesIO(invalid)) as archive, self.assertRaises(ValueError):
                check_files(archive)


if __name__ == '__main__':
    unittest.main()
