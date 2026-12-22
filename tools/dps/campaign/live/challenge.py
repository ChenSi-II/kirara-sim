"""Finite review pass for complete teams. Perform no online reads or writes.

A common, fully surveyed phase is the source for cross-team ideas. Each
recipient's newer results supply only plans. Reapply costs before evaluation,
check every recorded candidate and keep the review validation seeds untouched.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from types import SimpleNamespace

from ..model import require
from . import audit_discovery, discover, exchange, handoff, prescreen, refit
from .builds import Pool
from .catalog import read_catalog
from .engine import SEED_SPACE
from .roster import BY_KEY
from .rules import DURATION
from .run import atomic, encode, load_latest
from .search import PHASES, STAGES, search_version


def fixed(path, data):
    if path.is_file():
        require(load_latest(path) == data, 'changed settings or inputs at '+str(path))
    else:
        atomic(path, encode(data))


def check_source(root, stage, teams, catalog):
    """Identify each eligible snapshot by content, independent of path."""
    header = load_latest(root/'manifest.json')
    phase = PHASES[stage]
    require(header and header['duration'] == DURATION and header['seedSpace'] == SEED_SPACE and
            header['phases'][phase] == STAGES[phase]._asdict(), 'incompatible source')
    hashes = {}
    for k in teams:
        pool = Pool(BY_KEY[k], catalog)
        for g in range(pool.low, pool.high+1):
            path = root/k/f'{g:02d}-{phase}.json.gz'
            require(path.is_file(), 'missing checkpoint '+str(path))
            hashes[f'{k}-{g}'] = discover.digest(path)
    return dict(engine=header['engine'], phase=phase, sha=hashes)


def prepare(args):
    keys = args.teams.split(',')
    require(set(keys) <= set(BY_KEY) and len(keys) == len(set(keys)), 'unknown or duplicate team')
    require(128 <= args.depth <= args.focus, 'invalid proposal count')
    require(args.version and args.version not in PHASES and not args.version.startswith('refit-'),
            'overlapping search namespace')
    engine = discover.digest(args.binary)
    catalog = read_catalog()
    phase = PHASES[args.stage]-1
    prior = check_source(args.baseline, STAGES[phase].key, keys, catalog)
    source = check_source(args.donors, args.donor_phase, list(BY_KEY), catalog)
    require(PHASES[args.donor_phase] <= phase and source['engine'] == prior['engine'], 'donor origin')
    previous = load_latest(args.previous/'settings.json')
    require(previous['engine'] == engine and previous['seedSpace'] == SEED_SPACE and
            previous['version'] != args.version, 'previous discovery')
    incoming = {k:[discover.digest(x) for x in sorted((args.previous/k).glob('*.json.gz'))] for k in keys}
    for name in ('runs', 'seeds', 'tuned', 'staged', 'sealed'):
        (args.out/name).mkdir(parents=True, exist_ok=True)
    config = dict(seedSpace=SEED_SPACE, engine=engine, search=search_version(), keys=keys,
                  depth=args.depth, focus=args.focus, prior=prior, source=source, incoming=incoming,
                  version=args.version, reverse=True, stage=args.stage, prescreen=args.prescreen,
                  refit=discover.digest(Path(refit.__file__)), exchange=discover.digest(Path(exchange.__file__)))
    fixed(args.out/'settings.json', config)
    counts = exchange.prepare(args.donors, PHASES[args.donor_phase], args.previous,
                              args.out/'seeds', [BY_KEY[k] for k in keys])
    print('transfer', dict(counts), flush=True)
    fixed(args.out/'runs'/'settings.json',
          dict(seedSpace=SEED_SPACE, engine=engine, plans=None, version=args.version,
               depth=args.depth, focus=args.focus, reverse=True, prior=str(args.baseline),
               chain=str(args.out/'seeds')))
    fixed(args.out/'tuned'/'refit-settings.json',
          dict(version=refit.VERSION, engine=engine, origin=prior['engine'], phase=phase,
               seedSpace=SEED_SPACE, search=search_version(), policy=config['refit']))
    if args.prescreen:
        fixed(args.out/'staged'/(args.stage+'-settings.json'),
              dict(stage=args.stage, seedSpace=SEED_SPACE, engine=engine, search=search_version(),
                   source=discover.digest(args.out/'settings.json')))
    return keys, engine, phase


def stopped(root):
    return any((folder/'pause').exists() for folder in [root, root/'runs', root/'tuned', root/'staged'])


def lane(args, key, engine, phase):
    """Keep a team on one worker, including its two directional searches."""
    out = args.out
    team = out/'sealed'/key
    team.mkdir(exist_ok=True)
    if stopped(out):
        return
    discovery = SimpleNamespace(binary=args.binary, out=out/'runs', plans=None, prior=args.baseline,
                                chain=out/'seeds', reverse=True, version=args.version,
                                depth=args.depth, focus=args.focus)
    discover.lane(discovery, key)
    if stopped(out):
        return
    check = audit_discovery.audit(discovery.out, [key], args.binary)
    fixed(team/'audit.json', check)
    pool = Pool(BY_KEY[key], read_catalog())
    original = {}
    for g in range(pool.low, pool.high+1):
        row = discover.inflate(discovery.out/key/f'{g:02d}.json.gz')
        original[key,g] = {field:row[field] for field in ('team', 'gold', 'meta', 'options')}
    initial = team/'before.json.gz'
    handoff.combine(original, engine, initial)
    tuned = SimpleNamespace(binary=args.binary, out=out/'tuned', baseline=args.baseline, phase=phase,
                            available_only=False, offers=[initial], merged=team/'offers.json.gz')
    counts = refit.lane(tuned, key)
    if stopped(out):
        return
    require(counts['points'] == len(original), 'incomplete refit')
    refit.pack(tuned, [key], engine)
    if args.prescreen:
        entries = handoff.collect([tuned.merged], [key], engine, pool.catalog)
        params = SimpleNamespace(stage=args.stage, out=out/'staged', binary=args.binary, baseline=args.baseline)
        prescreen.lane(params, key, {g:r for (k,g),r in entries.items()}, engine)
        if stopped(out):
            return
        # Check that the packaged trials really selected these winners.
        total = sum(n for _, _, n, _ in handoff.validate_team(
            params.out, key, STAGES[phase+1], args.baseline, pool.catalog, entries, engine))
        require(total > 0, 'empty selection')
    fixed(team/'complete.json', dict(key=key, digest=discover.digest(tuned.merged), refit=counts,
                                     samples=check['total']['samples'], prescreen=args.prescreen))
    print('ready', key, counts['points'], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ('binary', 'out', 'baseline', 'donors', 'previous'):
        p.add_argument('--'+flag, type=Path, required=True)
    p.add_argument('--teams', required=True)
    p.add_argument('--version', required=True)
    p.add_argument('--stage', choices=('deep','review'), default='review')
    p.add_argument('--donor-phase', choices=('survey','refine','deep'), default='refine')
    p.add_argument('--depth', type=int, default=1000)
    p.add_argument('--focus', type=int, default=2000)
    p.add_argument('--workers', choices=range(1, 13), type=int, default=6)
    p.add_argument('--prescreen', action='store_true')
    args = p.parse_args()
    keys, engine, phase = prepare(args)
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        submitted = [ex.submit(lane, args, k, engine, phase) for k in keys]
        for f in as_completed(submitted):
            f.result()
    if stopped(args.out):
        return
    catalog = read_catalog()
    sources = [args.out/'sealed'/k/'offers.json.gz' for k in keys]
    offers = handoff.collect(sources, keys, engine, catalog)
    handoff.combine(offers, engine, args.out/'merged.json.gz')
    if args.prescreen:
        path = args.out/'selected.zip'
        stamp = load_latest(args.out/'receipt.json')
        if path.exists() and stamp:
            require(stamp['sha256'] == discover.digest(path), 'different sealed selection')
        else:
            # A previous interruption may have happened just before the receipt.
            # Validate from scratch to a new file before replacing our own copy.
            scratch = args.out/'rebuilt.zip' if path.exists() else path
            handoff.seal([args.out/'staged'], keys, STAGES[phase+1], args.baseline, catalog,
                         offers, engine, scratch)
            if scratch != path:
                scratch.replace(path)
            fixed(args.out/'receipt.json', dict(sha256=discover.digest(path), points=len(offers)))


if __name__ == '__main__':
    main()
