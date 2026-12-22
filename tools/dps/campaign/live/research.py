"""Build small, read-only mobile views from checked result and diagnostic archives.

A visitor requests an index and at most one file per on-field character/round.
Rows preserve the original order of the paired alternatives and use their
actual matched differences. They are never used as search or ranking inputs.
"""
import argparse
import csv
import io
from collections import Counter
import json
from pathlib import Path
import zipfile

from ..model import require
from .engine import SEED_SPACE
from .export import digest, zip_write
from .pairwise import check_pairs
from .recompare import asset, tag
from .roster import BY_KEY, TEAMS
from .run import atomic, encode
from .search import STAGES
from .verify_bundle import signature, validate_zip


INDEX = 'kirara-120-c1-research.js'


def lab_name(stage, driver):
    return f'kirara-120-c1-lab{stage}-{driver}.js'


def lab_row(detail, labels):
    """No averaged standard errors. Keep the original lower triangle."""
    lab = detail['actions']
    require(lab['n'] == 128 and lab['cases'], 'expected 128-seed experiment')
    count = check_pairs(lab)
    names = [c['name'] for c in lab['cases']]
    require(len(names) == len(set(names)), 'duplicate action name')
    for name in names:
        if name not in labels:
            labels.append(name)
    ids = [labels.index(k) for k in names]
    means = [lab['reference']] + [c['mean'] for c in lab['cases']]
    enabled = detail['trace'].get('hutao', {}).get('enabled')
    return ([detail['team'], detail['gold'], detail['members'][0]['cons'],
             ids, means, lab['pairs'], enabled], count)


def stage_pairs(z, phase, combined_count, previous):
    """CSV covers every included round, whereas details cover this round only."""
    labels = {s.label: i for i, s in enumerate(STAGES[:phase+1])}
    by_phase = Counter()
    with z.open('input_pairs.csv') as stream, io.TextIOWrapper(
            stream, encoding='utf-8-sig', newline='') as source:
        rows = csv.reader(source)
        fields = next(rows, [])
        require('阶段' in fields, 'missing pair phase column')
        column = fields.index('阶段')
        for row in rows:
            require(len(row) == len(fields) and row[column] in labels, 'invalid pair phase')
            by_phase[labels[row[column]]] += 1
    require(sum(by_phase.values()) == combined_count, 'cumulative pair total')
    for i, n in by_phase.items():
        if i < phase:
            require(n == previous[i]['pairs'], 'inconsistent prior phase pairs')
    return by_phase[phase]


def read_stage(path, root, header, output):
    keys, info = validate_zip(path)
    require(set(keys) == set(BY_KEY), 'incomplete team roster')
    phase = info['phase']
    require(phase == len(header['stages']) < len(STAGES), 'reports must be in order starting at survey')
    stage = dict(phase=phase, points=info['points'], verified=info['samples'],
                 source=info['sha256'], labs=[])
    refs = {}
    with zipfile.ZipFile(path) as z:
        metrics = json.loads(z.read('metrics.json'))
        require(metrics['meta'] == root, 'mismatched report metadata')
        stage.update(latest=metrics['latest'], cases=metrics['cases'],
                     pairs=stage_pairs(z, phase, metrics['inputPairs'], header['stages']),
                     candidates=metrics['distinctThisPhase'], kinds=metrics['comparisons'][phase]['kinds'],
                     first=metrics['firstComparison'])
        require(sum(stage['kinds'].values()) == stage['points'], 'incomplete comparison')
        records = {}
        total = Counter()
        for key, golds in keys.items():
            driver = BY_KEY[key].names[0]
            for g in golds:
                d = json.loads(z.read(f'details/{key}/{g:02d}.json'))
                refs[key, g] = (tag(d), d['scenes'][0]['seed'])
                if 'actions' not in d:
                    continue
                group = records.setdefault(driver, dict(seedSpace=root['seedSpace'], engine=root['engine'],
                                           phase=phase, begin=header['begin'], driver=driver, n=128,
                                           labels=[], rows=[]))
                row, pairs = lab_row(d, group['labels'])
                group['rows'].append(row)
                total.update(pairs=pairs, points=1, cases=len(row[3]))
        require(total['pairs'] == stage['pairs'] and total['cases'] == stage['cases'], 'lab totals')
        if phase in (0, 3):
            require(total['points'] == stage['points'], 'missing input experiments')
        for driver, group in records.items():
            payload = encode([group])
            stage['labs'].append(dict(driver=driver, points=len(group['rows']), sha=digest(payload)))
            zip_write(output, lab_name(phase, driver), payload)
    header['stages'].append(stage)
    return refs


def read_study(path, root, refs):
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read('study.json'))
        a, b = meta['a'], meta['b']
        require(0 <= a < b < len(refs), 'study needs both reports')
        require(meta['seedSpace'] == root['seedSpace'] and meta['origin'] == root['engine'],
                'wrong study campaign')
        item = dict(a=a, b=b, sha=signature(path), files={})
        totals = Counter()
        for t in TEAMS:
            data = z.read(asset(a, b, t.key))
            item['files'][t.key] = digest(data)
            doc, = json.loads(data)
            require(doc['team'] == t.key and doc['seedSpace'] == SEED_SPACE and
                    doc['engine'] == meta.get('engines',{}).get(t.key,meta['engine']), 'mixed study data')
            for g, r in doc['rows'].items():
                key = (t.key, int(g))
                require(key == (r['team'], r['gold']) and refs[a][key][0] == r['old'] and
                        refs[b][key] == (r['new'], r['seed']), 'wrong study checkpoint')
                totals.update(points=1, samples=r['samples'])
                if 'switches' in r:
                    totals.update(studies=1, pairs=r['switches']['n'])
        require(totals['points'] == len(refs[b]) and totals == Counter(meta['counts']), 'study count')
        return dict(item, **totals)


def build(root, reports, studies, bundle):
    meta = json.loads((root/'manifest.json').read_bytes())
    require(meta['seedSpace'] == SEED_SPACE, 'campaign')
    begin = json.loads((root/'progress.json').read_bytes())['begin']
    header = dict(schema=1, seedSpace=meta['seedSpace'], engine=meta['engine'], begin=begin,
                  stages=[], studies=[])
    temporary = bundle.with_name('.'+bundle.name+'.tmp')
    with zipfile.ZipFile(temporary, 'w') as output:
        refs = [read_stage(path, meta, header, output) for path in reports]
        for path in studies:
            row = read_study(path, meta, refs)
            require(not any(x['a']==row['a'] and x['b']==row['b'] for x in header['studies']),
                    'duplicate study')
            header['studies'].append(row)
        zip_write(output, INDEX, encode([header]))
    temporary.replace(bundle)
    print('rounds', len(reports), 'studies', len(studies), signature(bundle), flush=True)
    return header

def confirm_extension(older, header, public, bundle):
    """Permit more complete team coverage only if old measurements agree."""
    require(all(older[k] == header[k] for k in ('schema','seedSpace','engine','begin')),
            'wrong extension series')
    stages = header['stages']
    require(len(stages) >= len(older['stages']), 'dropped an existing stage')
    added = set()
    for before, after in zip(older['stages'], stages):
        require(before['phase'] == after['phase'] and after['points'] > before['points'] and
                all(after[k] >= before[k] for k in ('verified','cases','pairs','candidates')),
                'expected a larger verified cohort')
        current = {lab['driver']:lab for lab in after['labs']}
        for group in before['labs']:
            key = group['driver']
            require(key in current, 'removed a driver')
            name = lab_name(after['phase'],key)
            payload = (public/name).read_bytes()
            after_raw = bundle.read(name)
            old_lab, = json.loads(payload)
            new_lab, = json.loads(after_raw)
            require(digest(after_raw) == current[key]['sha'], 'new experiment digest')
            if payload == after_raw:
                # Also covers a retry after data files but before the index.
                continue
            require(digest(payload) == group['sha'], 'unexpected previous experiment')
            require(all(old_lab[k] == new_lab[k] for k in ('seedSpace','engine','phase','begin','driver','n'))
                    and new_lab['labels'][:len(old_lab['labels'])] == old_lab['labels'],
                    'changed labels or identity')
            rows = {(r[0], r[1]):r for r in new_lab['rows']}
            require(len(rows) == len(new_lab['rows']) and
                    all(rows.get((r[0],r[1]))==r for r in old_lab['rows']),
                    'different existing action measurement')
            added.add(name)
    current = {(row['a'],row['b']):row for row in header['studies']}
    for item in older['studies']:
        now = current.get((item['a'],item['b']))
        require(now and all(now['files'].get(k)==sha for k,sha in item['files'].items()),
                'existing study data changed')
    return added


def install(public, bundle, checksum, extend=False):
    require(signature(bundle) == checksum, 'research bundle digest')
    current, = json.loads((public/'kirara-120-c1-index.js').read_bytes())
    require(current['meta']['seedSpace'] == SEED_SPACE, 'live campaign')
    expected = dict(schema=1, seedSpace=SEED_SPACE, engine=current['meta']['engine'],
                    begin=current['begin'])
    before = public/INDEX
    older = json.loads(before.read_bytes())[0] if before.is_file() else None
    budget = {(t['id'], p[0]): p[5] for t in current['teams'] for p in t['points']}
    require(len(budget) == current['total'], 'unfinished first round')
    pending = []
    with zipfile.ZipFile(bundle) as z:
        data = z.read(INDEX)
        header, = json.loads(data)
        require(all(header[k] == v for k,v in expected.items()), 'live manifest mismatch')
        stages = header['stages']
        require(stages and len(stages)-1 <= min(budget.values()), 'target phase unfinished')
        extended = set()
        if older and extend and older['stages'][0]['points'] < stages[0]['points']:
            extended = confirm_extension(older,header,public,z)
        elif older:
            require(stages[:len(older['stages'])] == older['stages'] and
                    all(x in header['studies'] for x in older['studies']),
                    'expected a monotonic research index')
        expected_files = [INDEX]
        for i, stage in enumerate(stages):
            require(i == stage['phase'] and stage['points'] == len(budget), 'stage mismatch')
            for group in stage['labs']:
                driver = group['driver']
                require(driver in {t.names[0] for t in TEAMS}, 'unknown driver')
                name = lab_name(i, driver)
                expected_files.append(name)
                payload = z.read(name)
                require(digest(payload) == group['sha'], 'different action payload')
                doc, = json.loads(payload)
                require(doc['driver'] == driver and doc['phase'] == i and
                        doc['engine'] == header['engine'] and doc['begin'] == header['begin'] and
                        doc['seedSpace'] == SEED_SPACE and len(doc['rows']) == group['points'],
                        'wrong experiments')
                require({(r[0], r[1]) for r in doc['rows']} ==
                        {k for k in budget if BY_KEY[k[0]].names[0]==driver}, 'driver coverage')
                target = public/name
                if target.is_file() and name not in extended:
                    require(payload == target.read_bytes(), 'different existing action payload')
                else:
                    pending.append((target, payload))
        require(sorted(z.namelist()) == sorted(expected_files), 'unexpected files')
        for comparison in header['studies']:
            a, b = comparison['a'], comparison['b']
            require(0 <= a < b < len(stages), 'unavailable source or target')
            for team in TEAMS:
                path = public/asset(a, b, team.key)
                require(digest(path.read_bytes()) == comparison['files'][team.key],
                        'install the same study on the server first')
    for path, payload in pending:
        atomic(path, payload)
    atomic(before, data)
    print('published', len(pending), 'lab groups,', len(header['studies']), 'studies', digest(data))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, help='survey run containing progress.json and manifest.json')
    p.add_argument('--report', type=Path, action='append', help='full export ZIP, once per phase')
    p.add_argument('--study', type=Path, action='append', default=[], help='published comparisons')
    p.add_argument('--bundle', type=Path, required=True)
    p.add_argument('--public', type=Path)
    p.add_argument('--sha256')
    p.add_argument('--extend', action='store_true', help='grow a roster while preserving old measurements')
    args = p.parse_args()
    if args.public:
        if not args.sha256:
            p.error('use --sha256 to install an existing bundle')
        install(args.public, args.bundle, args.sha256, args.extend)
    else:
        if not args.report or not args.root:
            p.error('use --root and --report to create a bundle')
        build(args.root, args.report, args.study, args.bundle)


if __name__ == '__main__':
    main()
