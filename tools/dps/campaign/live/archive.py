"""Create immutable public details for a completed 120 s phase.

For the first phase an optional independent replay on another host checks
every original DPS sample and adds fixed-build action comparisons. The score,
sample count and winning script stay exactly as originally published.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path
import time
import zipfile

from .audit import audit_record, near, read_checkpoint, verify_inputs
from .builds import Pool
from .catalog import read_catalog
from .controls import experiment
from .engine import SEED_SPACE, Bench, Evaluator
from .pairwise import measure
from .roster import BY_KEY
from .rules import DURATION, Plan, render
from .run import atomic, encode, load_latest, script_id
from .search import PHASES, STAGES


def filename(phase, key, gold):
    return f'kirara-120-c1-p{phase}-{key}-{gold}.js'


def control_replay(pool, g, rec, bench, engine):
    d = rec['detail']
    stage = STAGES[d['phase']]
    p = Plan.decode(rec['plan'])
    reference = rec['values'][0]
    seed = d['scenes'][0]['seed']
    check = bench.run(render(p, pool.team, DURATION, d['n']), d['n'], seed, pool.team.goal, True)
    for j, (actual, target) in enumerate(zip(check['values'], reference)):
        near(actual, target, f'replay at seed {seed+j}', .00001)
    ev = Evaluator(pool, g, bench, stage.key, lambda *_: None)
    d['actions'], rec['inputValues'] = experiment(ev, p, reference)
    if ev.errors:
        raise ValueError(f'failed comparisons at {pool.team.key}/{g}: {ev.failures[:1]}')
    verify_inputs(d, rec, pool.team, p)
    d['actions'].update(engine=engine, replays=d['n'], simulations=ev.samples)
    return dict(actions=d['actions'], inputValues=rec['inputValues'], engine=engine,
                seed=seed, gold=g, team=pool.team.key, stage=stage.key, script=script_id(d))


def lane(args, key):
    phase = PHASES[args.phase]
    folder = args.out/str(phase)/key
    folder.mkdir(exist_ok=True, parents=True)
    pool = Pool(BY_KEY[key], read_catalog())
    bench = Bench(args.binary) if args.binary else None
    try:
        for g in range(pool.low, pool.high+1):
            if (args.out/'pause').exists():
                return
            dest = folder/f'{g:02d}.json.gz'
            if dest.is_file():
                continue
            start = time.monotonic()
            rec = read_checkpoint(args.root, key, g, phase)
            audit_record(rec, pool.team, g, phase, pool.catalog)
            if bench:
                controls = control_replay(pool, g, rec, bench, args.engine)
                atomic(dest, gzip.compress(encode(controls), compresslevel=4, mtime=0))
                a = controls['actions']
                print(int(time.time()), key, g, a['replays'], a['simulations'],
                      len(a['cases']), round(time.monotonic()-start, 2), flush=True)
    finally:
        if bench:
            bench.close()


def pack(args):
    phase = PHASES[args.phase]
    c = read_catalog()
    n = samples = replays = cases = 0
    with zipfile.ZipFile(args.bundle, 'x', zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for key in args.keys:
            pool = Pool(BY_KEY[key], c)
            for g in range(pool.low, pool.high+1):
                rec = read_checkpoint(args.root, key, g, phase)
                d = rec['detail']
                if args.binary:
                    f = args.out/str(phase)/key/f'{g:02d}.json.gz'
                    if getattr(args, 'partial', False) and not f.is_file():
                        z.writestr(filename(phase, key, g), encode([d]))
                        n += 1
                        continue
                    test = json.loads(gzip.decompress(f.read_bytes()))
                    if (test['gold'], test['team'], test['stage'], test['seed'], test['script'], test['engine']) != (
                            g, key, args.phase, d['scenes'][0]['seed'], script_id(d), args.engine):
                        raise ValueError(f'mismatched controls {f}')
                    lab = d['actions'] = test['actions']
                    rec['inputValues'] = test['inputValues']
                    lab['pairs'] = measure(rec)
                    verify_inputs(d, rec, pool.team, Plan.decode(rec['plan']))
                    samples += lab['simulations']
                    replays += lab['replays']
                    cases += len(lab['cases'])
                z.writestr(filename(phase, key, g), encode([d]))
                n += 1
        meta = dict(phase=phase, seedSpace=SEED_SPACE, origin=args.meta['engine'], teams=args.keys,
                    points=n, samples=samples, replays=replays, cases=cases, engine=args.engine)
        z.writestr(f'kirara-120-c1-p{phase}.js', encode([meta]))
    print(n, samples, replays, cases, hashlib.sha256(args.bundle.read_bytes()).hexdigest(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--phase', choices=PHASES, default='survey')
    parser.add_argument('--binary', type=Path, help='replay the full original selection, add input controls')
    parser.add_argument('--workers', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--teams')
    parser.add_argument('--bundle', type=Path)
    parser.add_argument('--pack-only', action='store_true')
    parser.add_argument('--partial', action='store_true', help='include finished comparisons during replay')
    args = parser.parse_args()
    args.keys = args.teams.split(',') if args.teams else list(BY_KEY)
    if len(set(args.keys)) != len(args.keys) or not set(args.keys) <= set(BY_KEY):
        parser.error('unknown or duplicate team')
    args.meta = load_latest(args.root/'manifest.json')
    if args.meta['seedSpace'] != SEED_SPACE or args.meta['duration'] != DURATION:
        parser.error('incompatible source')
    args.engine = hashlib.sha256(args.binary.read_bytes()).hexdigest() if args.binary else None
    if args.binary and args.phase != 'survey':
        parser.error('use extra replay on initial measurements only')
    args.out.mkdir(exist_ok=True, parents=True)
    if not args.pack_only:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            jobs = [pool.submit(lane, args, key) for key in args.keys]
            for job in as_completed(jobs):
                job.result()
    if args.bundle and not (args.out/'pause').exists():
        pack(args)


if __name__ == '__main__':
    main()
