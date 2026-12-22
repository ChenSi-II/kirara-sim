"""Finite, resumable local simulation lanes. Export *candidates* for remeasurement.

One process owns a team at a time. Cross-budget inheritance is directional
and independent of the worker count. Only local, task-specific files are used.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path
import time
import sys

from .builds import Pool
from .catalog import read_catalog
from .engine import SEED_SPACE, Bench
from .evolve import search
from .roster import BY_KEY, TEAMS
from .rules import Plan, validate
from .run import atomic, encode, load_latest


def inflate(f):
    return json.loads(gzip.decompress(f.read_bytes()))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pack(out, keys, version, engine, partial=False):
    items = []
    catalog = read_catalog()
    for k in keys:
        pool = Pool(BY_KEY[k],catalog)
        for g in range(pool.low,pool.high+1):
            file = out/k/f'{g:02d}.json.gz'
            if partial and not file.is_file():
                continue
            row = inflate(file)
            if row['team']!=k or row['gold']!=g or not row['options']:
                raise ValueError(f'bad result {file}')
            for raw in row['options']:
                validate(Plan.decode(raw),pool.team,catalog,g)
            items.append({field:row[field] for field in ('team','gold','meta','options')})
    payload = dict(seedSpace=SEED_SPACE,items=items,version=version,engine=engine)
    blob = gzip.compress(encode(payload),compresslevel=5,mtime=0)
    file = out/('partial.json.gz' if partial else 'offers.json.gz')
    atomic(file,blob)
    print(file.name,len(items),len(blob),digest(file),flush=True)


def load_seeds(args, team):
    seeds = {g:p for key,g,p in inflate(args.plans) if key==team} if args.plans else {}
    if args.prior:
        # The filenames sort by two-digit budget then by campaign phase.
        # Keep only the newest plan for each budget, never an old score.
        for f in sorted((args.prior/team).glob('*.json.gz')):
            row = inflate(f)
            d = row['detail']
            if (d.get('duration') != 120 or d.get('team') != team
                    or f.name != f"{d['gold']:02d}-{d['phase']}.json.gz"):
                raise ValueError('wrong benchmark in prior')
            seeds[d['gold']] = dict(plan=row['plan'],shortlist=row['shortlist'])
    if args.chain:
        for f in sorted((args.chain/team).glob('*.json.gz')):
            row = inflate(f)
            if row['team'] != team or row['gold'] not in seeds or f.name != f"{row['gold']:02d}.json.gz":
                raise ValueError(f'wrong team or budget in {f}')
            seeds[row['gold']]['routes'] = row['options'][:12]
    return seeds


def lane(args, team):
    out = args.out/team
    out.mkdir(exist_ok=True)
    seeds = load_seeds(args,team)
    pool = Pool(BY_KEY[team],read_catalog())
    budgets = range(pool.low,pool.high+1)
    missing = set(budgets)-set(seeds)
    if missing:
        raise ValueError(f'{team} missing initial plans at {sorted(missing)}')
    bench = Bench(args.binary)
    delta = -1 if args.reverse else 1
    count = args.focus if pool.team.names[0] in ('hutao','yanfei','xiao') else args.depth
    previous = []
    completed = 0
    failure = None
    try:
        for g in (reversed(budgets) if args.reverse else budgets):
            if (args.out/'pause').exists():
                return
            file = out/f'{g:02d}.json.gz'
            if file.exists():
                previous = inflate(file)['options']
                completed += 1
                continue
            began = time.time()
            state = dict(team=team,gold=g,samples=0,trials=0,invalid=0,started=int(began))
            def progress(stage,n,trials,invalid):
                state['samples'] += n
                state['invalid'] += invalid
                state['trials'] += trials
                if state['trials']%64 == 0 or invalid:
                    state.update(at=int(time.time()),stage=stage)
                    atomic(out/'status.json',encode(state))
            batch = search(pool,g,bench,count,seeds[g],[(delta,previous)],progress,args.version)
            meta = batch['meta']
            meta.update(seconds=round(time.time()-began,2),at=int(time.time()),version=args.version)
            previous = batch['options']
            # Trial plans are compressed with a per-point member dictionary.
            members, rotations = {},{}
            for x in batch['trials']:
                p = x[-1]
                x[-1] = [members.setdefault(p.members,len(members)),rotations.setdefault(p.rotation,len(rotations))]
            batch['members'] = list(members)
            batch['rotations'] = list(rotations)
            atomic(file,gzip.compress(encode(batch),compresslevel=3,mtime=0))
            completed += 1
            print(meta['at'],team,g,meta['samples'],meta['measured'],meta['scripts'],
                  meta['invalid'],meta['seconds'],round(bench_speed(meta)),flush=True)
    except Exception as err:
        failure = f'{type(err).__name__}: {err}'[:300]
        print(f'{team} after {completed} points: {failure}', file=sys.stderr, flush=True)
        raise
    finally:
        bench.close()
        atomic(out/'status.json', encode(dict(team=team, done=completed == len(budgets),
                                             completed=completed, error=failure, at=int(time.time()))))


def bench_speed(meta):
    return meta['samples']/max(meta['seconds'],.001)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--plans',type=Path,help='optional compressed seed list from a warm start')
    parser.add_argument('--prior',type=Path,help='complete 120 s checkpoints, overriding --plans')
    parser.add_argument('--chain',type=Path)
    parser.add_argument('--reverse',action='store_true')
    parser.add_argument('--version',required=True)
    parser.add_argument('--depth',type=int,default=1600)
    parser.add_argument('--focus',type=int,default=3200)
    parser.add_argument('--workers',type=int,choices=range(1,9),default=4)
    parser.add_argument('--teams')
    parser.add_argument('--partial',action='store_true')
    args = parser.parse_args()
    if not (args.plans or args.prior):
        parser.error('provide --prior or --plans for the starting proposals')
    if args.prior:
        settings = load_latest(args.prior/'manifest.json')
        if not settings or settings.get('seedSpace') != SEED_SPACE or settings.get('duration') != 120:
            parser.error('incompatible --prior benchmark')
    args.out.mkdir(parents=True,exist_ok=True)
    manifest = dict(seedSpace=SEED_SPACE,engine=digest(args.binary),plans=digest(args.plans) if args.plans else None,
                    version=args.version,depth=args.depth,focus=args.focus,reverse=args.reverse,
                    prior=str(args.prior),chain=str(args.chain))
    old = load_latest(args.out/'settings.json')
    if old and old != manifest:
        raise ValueError('Use a new directory when the discovery settings change')
    keys = args.teams.split(',') if args.teams else [t.key for t in TEAMS]
    if len(set(keys))!=len(keys) or not set(keys)<=set(BY_KEY):
        raise ValueError('invalid or duplicate teams')
    if not args.partial:
        atomic(args.out/'settings.json',encode(manifest))
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            pending = [executor.submit(lane,args,key) for key in keys]
            for future in as_completed(pending):
                future.result()
    pack(args.out,keys,args.version,manifest['engine'],args.partial or (args.out/'pause').exists())


if __name__=='__main__':
    main()
