"""Resume an interrupted seven-generation search on a second CPU platform.

The old engine hash, byte digest of every imported checkpoint and its full
input identity remain on disk. Verify every imported point and replay both
branches using the receiving executable before reusing candidates.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from ..model import require
from .audit_discovery import check_point
from .builds import Pool
from .catalog import read_catalog
from .discover import digest, inflate, lane, pack
from .engine import Bench, SEED_SPACE
from .roster import BY_KEY
from .run import atomic, encode, load_latest
from .search import search_version


def manifest(args, teams):
    original = load_latest(args.out/'origin.json')
    require(original and original['seedSpace'] == SEED_SPACE and
            original['engine'] == args.from_engine and original['version'] == args.version and
            original['plans'] == digest(args.plans) and not original['reverse'] and
            original['prior'] == original['chain'] == 'None', 'incompatible source search')
    receipt = args.out/'transfer.json'
    prior = load_latest(receipt)
    if prior:
        frozen = prior['files']
    else:
        require(not (args.out/'settings.json').exists(), 'unidentified existing search')
        frozen = {f.relative_to(args.out).as_posix():digest(f)
                  for k in teams for f in sorted((args.out/k).glob('*.json.gz'))}
    engine = digest(args.binary)
    current = dict(original,engine=engine)
    document = dict(origin=original,engine=engine,teams=teams,files=frozen,search=search_version())
    if not prior:
        atomic(receipt,encode(document))
    require(load_latest(receipt) == document and len(frozen) == args.expected, 'transfer manifest')
    cfg = args.out/'settings.json'
    if not cfg.is_file():
        atomic(cfg,encode(current))
    require(load_latest(cfg) == current, 'resume settings changed')
    return document


def verify(args, doc):
    catalog = read_catalog()
    engine = Bench(args.binary)
    totals = Counter()
    try:
        for k in doc['teams']:
            pool = Pool(BY_KEY[k], catalog)
            n = doc['origin']['focus' if pool.team.names[0] in ('yanfei','hutao') else 'depth']
            missing = False
            for g in range(pool.low,pool.high+1):
                key = f'{k}/{g:02d}.json.gz'
                if key not in doc['files']:
                    missing = True
                    continue
                path = args.out/key
                require(not missing and digest(path) == doc['files'][key], 'expected unbroken prefix')
                data = inflate(path)
                totals.update(check_point(data, pool, g, args.version, n, engine))
    finally:
        engine.close()
    require(totals['points'] == args.expected, 'transfer coverage')
    atomic(args.out/'verified.json', encode(dict(manifest=digest(args.out/'transfer.json'), counts=totals)))
    print('Transferred', dict(totals), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--plans', required=True, type=Path)
    p.add_argument('--binary', required=True, type=Path)
    p.add_argument('--from-engine', required=True)
    p.add_argument('--version', required=True)
    p.add_argument('--expected', required=True, type=int)
    p.add_argument('--teams', required=True)
    p.add_argument('--workers', type=int, choices=range(1, 5), default=1)
    args = p.parse_args()
    keys = args.teams.split(',')
    require(len(keys)==len(set(keys)) and set(keys)<=set(BY_KEY), 'unknown or duplicate team')
    doc = manifest(args, keys)
    verify(args, doc)
    args.depth, args.focus = doc['origin']['depth'], doc['origin']['focus']
    args.reverse, args.chain, args.prior = False, None, None
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        jobs = [executor.submit(lane, args, key) for key in keys]
        for job in as_completed(jobs):
            job.result()
    if not (args.out/'pause').exists():
        pack(args.out, keys, args.version, doc['engine'])


if __name__ == '__main__':
    main()
