"""Supplement a pair of frozen phases with a matched gear × inputs study.

Read the old and new builds from the original checkpoints. Reuse the new
validation prefix and, where possible, the old build's published retest.
Only standalone diagnostic files are written. Search never reads this data.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path
import zipfile

from ..model import require
from .audit import audit_record, near, read_checkpoint, verify_cross
from .builds import Pool
from .catalog import read_catalog
from .controls import crossover
from .engine import Bench, Evaluator, SEED_SPACE
from .export import csv_bytes, digest, verify_chain, zip_write
from .roster import BY_KEY, TEAMS
from .rules import DURATION, Plan, gold_range, render
from .run import atomic, encode, load_latest, script_id
from .search import PHASES, STAGES


def tag(d):
    return [d['phase'], d['at'], script_id(d), d['mean']]


def identity(old, new):
    a, b = old['detail'], new['detail']
    require(a['team'] == b['team'] and a['gold'] == b['gold'] and a['phase'] < b['phase'],
            'wrong pair of checkpoints')
    return dict(team=b['team'], gold=b['gold'], old=tag(a), new=tag(b), seed=b['scenes'][0]['seed'])


def matched(pool, old, new, bench):
    head = identity(old, new)
    if head['old'][2] == head['new'][2]:
        return dict(**head, samples=0)
    d = new['detail']
    key = STAGES[d['phase']].key
    ev = Evaluator(pool, d['gold'], bench, key, lambda *_: None)
    previous, current = Plan.decode(old['plan']), Plan.decode(new['plan'])
    prior = next((Plan.decode(t[-1]) for t in new['trials'] if t[0] == 'compare'), None)
    if prior == previous:
        base = new['compareValues']
    else:
        score = ev.evaluate(previous, min(192, d['n']), 'compare', detail=True)
        require(score is not None, f"old plan cannot be replayed for {head}")
        base = score.samples[0]['values']
    mix = crossover(ev, previous, current, base, new['values'][0])
    require(mix and not ev.failures, f"invalid diagnostic for {head}")
    data, raw = mix
    return dict(**head, samples=ev.samples, switches=data, mixValues=raw, compareValues=base)


def check(row, old, new, team, bench=None, count=0):
    head = identity(old, new)
    require(all(row[k] == v for k, v in head.items()), 'mismatched build or seed')
    if head['old'][2] == head['new'][2]:
        require(row == dict(**head, samples=0), 'unexpected retest of unchanged script')
        return
    base = row['compareValues']
    d = new['detail']
    n = min(192, d['n'])
    require(len(base) == n and all(v > 0 for v in base), 'old plan samples')
    require(row['samples'] in (0, n, 2*n, 3*n), 'unexpected diagnostic count')
    if head['old'][0]+1 == head['new'][0]:
        require(new['compareValues'] == base, 'published incumbent samples changed')
        near(row['switches']['both']['delta'], d['prior']['delta'], 'official change')
        near(row['switches']['both']['half'], d['prior']['halfDelta'], 'official half width')
    require(set(row['mixValues']) == {'gear', 'inputs'}, 'both isolated changes are required')
    check_data = dict(d, prior=dict(n=n), switches=row['switches'])
    rec = dict(values=new['values'], compareValues=base, mixValues=row['mixValues'],
               trials=[['compare', n, old['plan']]])
    verify_cross(check_data, rec, team, Plan.decode(new['plan']), bench, count)
    if count:
        m = min(count, n)
        script = render(Plan.decode(old['plan']), team, DURATION, m)
        result = bench.run(script, m, head['seed'], team.goal, True)
        for i, v in enumerate(result['values']):
            near(v, base[i], 'old plan replay', .00001)


def filename(args, team, g):
    return args.out/team.key/f'{g:02d}.json.gz'


def load_pair(args, team, g, catalog):
    old = read_checkpoint(args.baseline, team.key, g, args.a)
    new = read_checkpoint(args.target, team.key, g, args.b)
    for rec, phase in ((old, args.a), (new, args.b)):
        audit_record(rec, team, g, phase, catalog)
    if args.b == args.a+1:
        verify_chain(old, new, team)
    return old, new


def lane(args, team):
    c = read_catalog()
    pool = Pool(team, c)
    (args.out/team.key).mkdir(exist_ok=True, parents=True)
    b = Bench(args.binary)
    counts = Counter()
    try:
        for g in range(pool.low, pool.high+1):
            if (args.out/'pause').exists():
                break
            if args.available_only and not (args.target/team.key/f'{g:02d}-{args.b}.json.gz').is_file():
                continue
            old, new = load_pair(args, team, g, c)
            path = filename(args, team, g)
            if path.is_file():
                row = json.loads(gzip.decompress(path.read_bytes()))
                check(row, old, new, team)
            else:
                row = matched(pool, old, new, b)
                check(row, old, new, team)
                atomic(path, gzip.compress(encode(row), compresslevel=4, mtime=0))
            counts.update(points=1, studies=int('switches' in row), samples=row['samples'])
    finally:
        b.close()
    return counts


def asset(a, b, key):
    return f'kirara-120-c1-compare{a}{b}-{key}.js'


def pack(args):
    catalog = read_catalog()
    counts = Counter()
    header = ['队伍编号','队名','实际金数','较早阶段','较新阶段','起始种子','场数','原方案DPS',
              '仅换配装','仅换配装95%半宽','仅换手法','仅换手法95%半宽','两者都换',
              '两者都换95%半宽','交互项','交互项95%半宽','额外模拟场数']
    table = [header]
    replay = Bench(args.binary) if args.replay else None
    tmp = args.bundle.with_name('.'+args.bundle.name+'.tmp')
    try:
        with zipfile.ZipFile(tmp, 'w') as archive:
            for team in args.selected:
                rows = {}
                lo, hi = gold_range(team.names, catalog)
                for g in range(lo, hi+1):
                    path = filename(args, team, g)
                    row = json.loads(gzip.decompress(path.read_bytes()))
                    old, new = load_pair(args, team, g, catalog)
                    check(row, old, new, team, replay, args.replay)
                    rows[g] = {k: v for k, v in row.items() if k not in ('mixValues', 'compareValues')}
                    counts.update(points=1, samples=row['samples'])
                    if 'switches' not in row:
                        continue
                    x = row['switches']
                    counts.update(studies=1, pairs=x['n'])
                    table.append([team.key, team.title, g, STAGES[args.a].label, STAGES[args.b].label,
                                  row['seed'], x['n'], x['origin'],
                                  *[x[k][v] for k in ('gear','inputs','both','interaction')
                                    for v in ('delta','half')], row['samples']])
                save = dict(seedSpace=SEED_SPACE, engine=args.engine, team=team.key, rows=rows)
                zip_write(archive, asset(args.a, args.b, team.key), encode([save]))
            meta = dict(args.settings, counts=dict(counts), teams=[t.key for t in args.selected])
            zip_write(archive, 'study.json', encode(meta))
            zip_write(archive, 'cross.csv', csv_bytes(table))
    finally:
        if replay:
            replay.close()
    tmp.replace(args.bundle)
    atomic(args.out/'cross.csv', csv_bytes(table))
    print(args.bundle.name, json.dumps(dict(counts)), digest(args.bundle.read_bytes()), flush=True)


def install(bundle, checksum, root, public):
    """Check against the public campaign and every original score before publishing."""
    require(digest(bundle.read_bytes()) == checksum, 'study checksum')
    manifest = load_latest(root/'manifest.json')
    catalog = read_catalog()
    pending = []
    with zipfile.ZipFile(bundle) as z:
        meta = json.loads(z.read('study.json'))
        a, b = meta['a'], meta['b']
        require(0 <= a < b < len(STAGES), 'phase order')
        require(manifest['seedSpace'] == meta['seedSpace'] == SEED_SPACE and
                manifest['engine'] == meta['origin'], 'campaign mismatch')
        keys = [t.key for t in TEAMS]
        require(set(keys) == set(meta['teams']) and len(meta['teams']) == len(keys), 'team list')
        counts = Counter()
        for key in keys:
            name = asset(a, b, key)
            payload = z.read(name)
            doc, = json.loads(payload)
            require(doc['seedSpace'] == SEED_SPACE and doc['engine'] == meta.get('engines', {}).get(key, meta['engine'])
                    and doc['team'] == key, 'study metadata')
            lo, hi = gold_range(BY_KEY[key].names, catalog)
            require(list(doc['rows']) == [str(g) for g in range(lo, hi+1)], 'missing gold')
            for k, item in doc['rows'].items():
                old, new = (read_checkpoint(root, key, int(k), p) for p in (a, b))
                expected = identity(old, new)
                require(all(item[j] == x for j, x in expected.items()), 'different original measurement')
                counts.update(points=1, samples=item['samples'])
                if expected['old'][2] == expected['new'][2]:
                    require('switches' not in item, 'unexpected same-plan study')
                    continue
                x = item['switches']
                require(x['n'] == min(192, new['detail']['n']), 'paired sample length')
                if b == a+1:
                    near(x['both']['delta'], new['detail']['prior']['delta'], 'paired mean')
                    near(x['both']['half'], new['detail']['prior']['halfDelta'], 'paired error')
                counts.update(studies=1, pairs=x['n'])
            target = public/name
            if target.exists():
                require(target.read_bytes() == payload, 'different published comparison')
            else:
                pending.append((target, payload))
        require(counts == Counter(meta['counts']), 'study totals')
    for target, payload in pending:
        atomic(target, payload)
    print('published', len(pending), json.dumps(dict(counts)), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline', type=Path)
    p.add_argument('--target', type=Path, required=True)
    p.add_argument('--from-phase', choices=PHASES, default='survey')
    p.add_argument('--to-phase', choices=PHASES, default='refine')
    p.add_argument('--out', type=Path)
    p.add_argument('--binary', type=Path)
    p.add_argument('--teams')
    p.add_argument('--workers', type=int, default=2, choices=range(1, 9))
    p.add_argument('--bundle', type=Path)
    p.add_argument('--pack-only', action='store_true')
    p.add_argument('--available-only', action='store_true',
                   help='compare completed target points in a partial snapshot without publishing')
    p.add_argument('--replay', type=int, default=0)
    p.add_argument('--public', type=Path, help='with --sha256, install an already verified package')
    p.add_argument('--sha256')
    args = p.parse_args()
    if args.available_only and (args.pack_only or args.bundle or args.public or args.replay):
        p.error('partial studies cannot be packaged, replayed or published')
    if args.public:
        if not args.sha256 or not args.bundle:
            p.error('provide --bundle and --sha256 to publish')
        install(args.bundle, args.sha256, args.target, args.public)
        return
    if not args.out or not args.binary or args.replay < 0 or args.pack_only and not args.bundle:
        p.error('need --out, --binary and nonnegative --replay. Use --bundle with --pack-only')
    args.a, args.b = PHASES[args.from_phase], PHASES[args.to_phase]
    if args.a >= args.b:
        p.error('select an earlier baseline phase')
    args.selected = [BY_KEY[k] for k in args.teams.split(',')] if args.teams else TEAMS
    require(len(set(t.key for t in args.selected)) == len(args.selected), 'duplicate team')
    args.baseline = args.baseline or args.target
    first = load_latest(args.baseline/'manifest.json')
    require(first == load_latest(args.target/'manifest.json') and first['seedSpace'] == SEED_SPACE,
            'campaign mismatch')
    args.engine = hashlib.sha256(args.binary.read_bytes()).hexdigest()
    args.settings = dict(a=args.a, b=args.b, seedSpace=SEED_SPACE, engine=args.engine, origin=first['engine'])
    args.out.mkdir(exist_ok=True, parents=True)
    file = args.out/'settings.json'
    if file.exists():
        require(load_latest(file) == args.settings, 'different study settings')
    if not args.pack_only:
        atomic(file, encode(args.settings))
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            jobs = {executor.submit(lane, args, t): t.key for t in args.selected}
            totals = Counter()
            for job in as_completed(jobs):
                totals.update(job.result())
                print(jobs[job], totals['points'], totals['studies'], totals['samples'], flush=True)
    if args.bundle and not (args.out/'pause').exists():
        pack(args)


if __name__ == '__main__':
    main()
