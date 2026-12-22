"""Hold out entire budgets and compare four fixed action-selection policies.

All predictions and the two winners from the 3-seed round are reconstructed
before simulation. Neither the 24-seed runoff scores nor the following data
participate in the ranking. Measure all legal picks, including weak reactions.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import json
import math
from pathlib import Path
from random import Random
from statistics import fmean, median, stdev
import time
import zipfile

from ..model import require
from . import guide, ranker
from .builds import Pool
from .catalog import read_catalog
from .discover import digest, inflate
from .engine import Bench, SEED_SPACE, stable_seed
from .export import csv_bytes, zip_write
from .roster import BY_KEY
from .rotations import label
from .rules import DURATION, Plan, render, validate
from .run import atomic, encode, load_latest
from .search import search_version

VERSION = 'rank-check-1'
N = 128
ARMS = ('base', 'top', 'guided', 'uniform')
NAMES = ('七代原案', '网络首选', '网络八选一', '随机八选一')
PAIRS = ((1, 0), (2, 0), (3, 0), (2, 3), (2, 1))


def reconstruct(pool, g, raw, source, model, meta, settings):
    """Recreate the pool and order of every pick, independently of runoff DPS."""
    require(ranker.holdout(pool, g) and raw['hold'], 'training budget in holdout test')
    args = argparse.Namespace(**settings)
    guide.check(pool, g, source, None, raw, meta, args)
    rng = Random(stable_seed(SEED_SPACE, pool.team.key, g, guide.VERSION))
    parents, donors = guide.parents(pool, source, None, args.parents)
    result = []
    for j, (parent, item) in enumerate(zip(parents, raw['groups'])):
        arms = guide.pick_arms(pool, g, parent, donors, model, args.size, args.width, rng)
        plans = [Plan(parent.members, tuple(x)) for x in item['rotation']]
        require(arms == [[plans[i] for i in arm] for arm in item['arms']], 'ranking order changed')
        # A failed arm cannot be compared. Count such cases explicitly.
        if None in item['best']:
            continue
        a, b = item['best']
        finalists = (parent, arms[0][0], plans[a], plans[b])
        for p in finalists:
            validate(p, pool.team, pool.catalog, g)
            require(p.members == parent.members, 'equipment changed in policy test')
        result.append((j, finalists))
    return result


def trials(key, g, j, finalists):
    team = BY_KEY[key]
    seed = stable_seed(SEED_SPACE, VERSION, key, g, j)
    scripts = [render(p, team, DURATION, N) for p in finalists]
    configs = list(dict.fromkeys(scripts))
    return dict(seed=seed, index=[configs.index(x) for x in scripts],
                configs=configs, actions=[label(team, p)['field'] for p in finalists])


def simulate(bench, job, goal, n=N):
    rows = []
    for script in job['configs']:
        data = bench.run(script, n, job['seed'], goal, True)
        rows.append(data['values'])
    return rows


def validate_rows(job, rows):
    require(len(job['index']) == 4 and set(job['index']) == set(range(len(job['configs'])))
            and len(rows) == len(job['configs']), 'arm indexes')
    for r in rows:
        require(len(r) == N and all(math.isfinite(x) and x > 0 for x in r), 'invalid policy samples')
    return [rows[i] for i in job['index']]


def comparison(x, y):
    require(len(x) == len(y) > 1 and fmean(y) > 0, 'mismatched policy samples')
    diff = [a-b for a, b in zip(x, y)]
    delta = fmean(diff)
    half = 1.96*stdev(diff)/math.sqrt(len(diff))
    return dict(delta=delta, half=half, relative=delta/fmean(y))


def describe(records):
    totals = {}
    for a, b in PAIRS:
        stats = [comparison(row[a], row[b]) for row in records]
        over = sum(r['delta'] > r['half'] for r in stats)
        down = sum(r['delta'] < -r['half'] for r in stats)
        totals[ARMS[a]+'_'+ARMS[b]] = dict(
            n=len(stats), up=over, down=down, uncertain=len(stats)-over-down,
            median=round(median(r['relative'] for r in stats), 7),
            aboveOne=sum(r['relative'] > .01 for r in stats),
            wins=sum(r['delta'] > 0 for r in stats), ties=sum(r['delta'] == 0 for r in stats))
    return totals


def check_settings(directory, key, engine):
    cfg = load_latest(directory/'settings.json')
    require(key in cfg['keys'] and cfg['engine'] == engine and cfg['version'] == guide.VERSION
            and cfg['seedSpace'] == SEED_SPACE and cfg['baseline'] == 'None'
            and cfg['search'] == search_version() and cfg['width'] == 8 and cfg['size'] == 768
            and cfg['guide'] == digest(Path(guide.__file__))
            and cfg['ranker'] == digest(Path(ranker.__file__)), 'ranking batch identity')
    return cfg


def lane(args, key, directory, engine):
    start = time.monotonic()
    pool = Pool(BY_KEY[key], read_catalog())
    trainer = getattr(args, 'origin', None) or engine
    settings = check_settings(directory, key, trainer)
    model, meta = ranker.load_model(pool, directory/'weights')
    budgets = list(range(pool.low, pool.high+1))
    require(sorted(meta['trainGold'] + meta['heldGold']) == budgets
            and meta['input'] == ranker.fingerprint(args.root, key, budgets), 'ranking source identity')
    dest = args.out/key
    dest.mkdir(exist_ok=True)
    bench = Bench(args.binary)
    try:
        for g in meta['heldGold']:
            if (args.out/'pause').exists():
                break
            path = dest/f'{g:02d}.json.gz'
            raw = inflate(directory/'runs'/key/path.name)
            source = inflate(args.root/key/path.name)
            picks = reconstruct(pool, g, raw, source, model, meta, settings)
            header = dict(team=key, gold=g, engine=engine, version=VERSION, seedSpace=SEED_SPACE,
                          model=meta['sha256'], source=digest(directory/'runs'/key/path.name),
                          skipped=len(raw['groups'])-len(picks), n=N)
            doc = inflate(path) if path.exists() else None
            if doc:
                previous = doc['meta']['engine']
                require(previous == engine or previous == trainer and args.replay >= 2, 'different CPU needs replay')
                require(doc['meta'] == dict(header, engine=previous) and len(doc['rows']) == len(picks),
                        'policy identity')
            records = []
            for i, (j, final) in enumerate(picks):
                job = trials(key, g, j, final)
                if doc:
                    saved = doc['rows'][i]
                    require(saved['j'] == j and saved['job'] == job, 'locked trial changed')
                    values = saved['values']
                    if args.replay:
                        repeated = simulate(bench, job, pool.team.goal, args.replay)
                        require(repeated == [r[:args.replay] for r in values], 'policy replay failed')
                else:
                    values = simulate(bench, job, pool.team.goal)
                validate_rows(job, values)
                records.append(dict(j=j, job=job, values=values))
            total = sum(len(x['values']) for x in records)*N
            if not doc:
                atomic(path, gzip.compress(encode(dict(meta=header, rows=records)), mtime=0))
            print(int(time.time()), key, g, total, len(picks), header['skipped'],
                  round(time.monotonic()-start, 3), flush=True)
    finally:
        bench.close()


def pack(args, teams, engine):
    all_rows, totals, summaries = [], Counter(), {}
    origins = Counter()
    csv = [['队伍', '金数', '配装', '种子', '每案场数', *NAMES, *[k+'动作' for k in NAMES]]]
    for a, b in PAIRS:
        name = NAMES[a]+'减'+NAMES[b]
        csv[0].extend([name, name+'近似95%半宽', name+'相对变化'])
    streams = []
    with zipfile.ZipFile(args.bundle, 'w') as out:
        for key, folder in teams.items():
            meta = load_latest(folder/'weights'/(key+'.json'))
            rows, counts = [], Counter()
            team = BY_KEY[key]
            for ext in ('.json', '.npz'):
                zip_write(out, 'weights/'+key+ext, (folder/'weights'/(key+ext)).read_bytes())
            for g in meta['heldGold']:
                obj = inflate(args.out/key/f'{g:02d}.json.gz')
                h = obj['meta']
                require((h['team'], h['gold'], h['model']) == (key, g, meta['sha256']) and
                        h['engine'] in {engine, getattr(args, 'origin', None)} and
                        h['seedSpace'] == SEED_SPACE and h['n'] == N and h['version'] == VERSION,
                        'holdout file mismatch')
                origins[h['engine']] += 1
                counts.update(budgets=1, skipped=h['skipped'])
                zip_write(out, f'trials/{key}/{g:02d}.json', encode(obj))
                for entry in obj['rows']:
                    job = entry['job']
                    data = validate_rows(job, entry['values'])
                    row = [team.title, g, entry['j']+1, str(job['seed']), N,
                           *[round(fmean(r), 3) for r in data], *job['actions']]
                    for a, b in PAIRS:
                        diff = comparison(data[a], data[b])
                        row.extend([round(diff['delta'], 3), round(diff['half'], 3), round(diff['relative'], 7)])
                    csv.append(row)
                    counts.update(samples=N*len(entry['values']), groups=1)
                    rows.append(data)
                    for script in job['configs']:
                        streams.append(encode(dict(n=N, seed=job['seed'], config=script,
                                                   goal=team.goal, detail=True)))
            totals.update(counts)
            all_rows.extend(rows)
            summaries[key] = dict(counts=counts, pairs=describe(rows), held=meta['heldGold'],
                                  trained=meta['trained'], sha256=meta['sha256'])
        doc = dict(seedSpace=SEED_SPACE, version=VERSION, n=N, screen=guide.SCREEN,
                   size=768, width=8, counts=totals, pairs=describe(all_rows), teams=summaries,
                   origins=origins)
        payload = encode([doc])
        zip_write(out, 'kirara-120-c1-network.js', payload)
        zip_write(out, 'holdout.csv', csv_bytes(csv))
        zip_write(out, 'replay.jsonl', b'\n'.join(streams)+b'\n')
    atomic(args.bundle.parent/'kirara-120-c1-network.js', payload)
    print(dict(totals), doc['pairs'], digest(args.bundle), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--batch', action='append', type=Path, required=True)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--origin', help='original model-training host executable SHA-256')
    parser.add_argument('--workers', type=int, default=3, choices=range(1, 9))
    parser.add_argument('--replay', type=int, default=0, choices=range(N+1))
    parser.add_argument('--bundle', type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    engine = digest(args.binary)
    if args.origin and args.origin != engine:
        require(args.replay >= 2, 'cross-platform transfer requires replay')
        require(load_latest(args.root/'settings.json')['engine'] == args.origin, 'wrong model origin')
    teams = {}
    for folder in args.batch:
        report = load_latest(folder/'report.json')
        require(report and report['version'] == guide.VERSION, 'unfinished training')
        for key in report['teams']:
            require(key in BY_KEY and key not in teams, 'unknown or duplicate team')
            teams[key] = folder
    with ProcessPoolExecutor(max_workers=args.workers) as workers:
        jobs = [workers.submit(lane, args, k, folder, engine) for k, folder in teams.items()]
        for job in as_completed(jobs):
            job.result()
    if args.bundle and not (args.out/'pause').exists():
        pack(args, teams, engine)


if __name__ == '__main__':
    main()
