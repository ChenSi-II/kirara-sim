"""Split the expensive input search from server-side measurement.

Only screen/select trials can travel with a selection. The server must rerun
the winner, comparisons, and all published diagnostics on the held-out seeds.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path
import time
import zipfile

from .builds import Pool
from .catalog import read_catalog
from .engine import SEED_SPACE, Bench, Evaluator
from .roster import BY_KEY
from .run import atomic, encode, load_latest
from .search import PHASES, STAGES, choose, inputs_key, search_version


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def path_for(root, stage, key, g):
    return root/stage.key/key/f'{g:02d}.json.gz'


def draft_point(pool, g, bench, stage, before, lower, higher, options, engine):
    start = time.monotonic()
    ev = Evaluator(pool, g, bench, stage.key, lambda *_: None)
    choice = choose(ev, stage, before, lower, higher, options)
    return dict(**choice, team=pool.team.key, gold=g, phase=stage.key, seedSpace=SEED_SPACE,
                engine=engine, seconds=round(time.monotonic()-start, 3), samples=ev.samples,
                errors=ev.failures, measured=len(ev.measured), trials=ev.all_trials)


def lane(args, key, options, engine):
    stage = STAGES[PHASES[args.stage]]
    pool = Pool(BY_KEY[key], read_catalog())
    directory = args.out/args.stage/key
    directory.mkdir(exist_ok=True, parents=True)
    golds = range(pool.low, pool.high+1)
    previous = {}
    for g in golds:
        src = args.baseline/key/f'{g:02d}-{PHASES[args.stage]-1}.json.gz'
        row = read(src)
        d = row['detail']
        if (d['team'], d['gold'], d['phase'], d['duration']) != (key, g, PHASES[args.stage]-1, 120):
            raise ValueError(f'wrong baseline {src}')
        previous[g] = {k: row[k] for k in ('plan', 'shortlist')}
    bench = Bench(args.binary)
    try:
        for g in reversed(golds) if stage.reverse else golds:
            if (args.out/'pause').exists():
                return
            prior = [previous.get(p) for p in (g, g-1, g+1)]
            candidates = options.get(g)
            dst = path_for(args.out, stage, key, g)
            if dst.is_file():
                choice = read(dst)
                if choice['inputs'] != inputs_key(pool, g, stage, *prior, candidates):
                    raise ValueError(f'different predecessors for {dst}')
            else:
                choice = draft_point(pool, g, bench, stage, *prior, candidates, engine)
                atomic(dst, gzip.compress(encode(choice), compresslevel=4, mtime=0))
                print(int(time.time()), key, g, choice['samples'], choice['measured'],
                      len(choice['errors']), choice['seconds'], flush=True)
            previous[g] = {k: choice[k] for k in ('plan', 'shortlist')}
    finally:
        bench.close()


def pack(root, stage, teams, dest):
    catalog = read_catalog()
    count = samples = invalid = 0
    with zipfile.ZipFile(dest, 'w', compression=zipfile.ZIP_STORED) as batch:
        for key in teams:
            pool = Pool(BY_KEY[key], catalog)
            for g in range(pool.low, pool.high+1):
                file = path_for(root, stage, key, g)
                data = read(file)
                if (data['team'], data['gold'], data['phase']) != (key, g, stage.key):
                    raise ValueError(f'wrong checkpoint {file}')
                if data['errors']:
                    # A changed winner can invalidate all downstream neighbors.
                    # Run this team normally on the server instead.
                    raise ValueError(f'incomplete selection {file}')
                batch.write(file, file.relative_to(root))
                count += 1
                samples += data['samples']
    print(dest.name, count, samples, invalid, digest(dest), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--binary', type=Path, required=True)
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--stage', choices=('deep','review'), required=True)
    p.add_argument('--teams', required=True)
    p.add_argument('--offers', type=Path)
    p.add_argument('--workers', type=int, default=4, choices=range(1, 9))
    p.add_argument('--pack-only', action='store_true')
    p.add_argument('--bundle', type=Path)
    args = p.parse_args()
    keys = args.teams.split(',')
    if len(keys) != len(set(keys)) or not set(keys) <= set(BY_KEY):
        p.error('unknown or duplicate team')
    stage = STAGES[PHASES[args.stage]]
    engine = digest(args.binary)
    args.out.mkdir(exist_ok=True, parents=True)
    manifest = load_latest(args.baseline/'manifest.json')
    if not manifest or manifest['seedSpace'] != SEED_SPACE or manifest['phases'][PHASES[args.stage]] != stage._asdict():
        raise ValueError('incompatible campaign manifest')
    settings = dict(stage=stage.key, seedSpace=SEED_SPACE, engine=engine, search=search_version(),
                    offers=digest(args.offers) if args.offers else None)
    file = args.out/(args.stage+'-settings.json')
    if file.exists() and load_latest(file) != settings:
        raise ValueError('prescreen settings changed')
    options = {k: {} for k in keys}
    if args.offers:
        payload = read(args.offers)
        if payload['seedSpace'] != SEED_SPACE:
            raise ValueError('incompatible offers')
        for row in payload['items']:
            if row['team'] in options:
                options[row['team']][row['gold']] = row
    if not args.pack_only:
        atomic(file, encode(settings))
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            jobs = [pool.submit(lane, args, k, options[k], engine) for k in keys]
            for job in as_completed(jobs):
                job.result()
    if args.bundle and not (args.out/'pause').exists():
        pack(args.out, stage, keys, args.bundle)


if __name__ == '__main__':
    main()
