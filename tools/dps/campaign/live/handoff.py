"""Assemble independently completed team batches without merging scores.

The input for one budget is immutable. Each team must be complete and every
choice in the prescreen must match the same neighbours that the receiver will
see. No simulation runs here. The receiver repeats these checks before scoring.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import zipfile

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .engine import SEED_SPACE, Evaluator
from .prescreen import digest, path_for, read
from .roster import BY_KEY
from .rules import Plan, validate
from .run import atomic, encode, load_latest
from .search import PHASES, STAGES, import_choice, search_version


def collect(inputs, keys, engine, catalog):
    """Select complete teams from mutually disjoint source dictionaries."""
    by_id = {}
    for file in inputs:
        doc = read(file)
        require(doc['engine'] == engine and doc['seedSpace'] == SEED_SPACE, 'candidate origin')
        for item in doc['items']:
            key, g = item['team'], item['gold']
            require(key in BY_KEY and type(g) is int, 'unknown input')
            if key not in keys:
                continue
            require((key,g) not in by_id, f'overlapping candidate input {key}/{g}')
            version = item['meta']['version']
            require(version and (version == doc.get('version') or version in doc.get('versions', [])),
                    'candidate version mismatch')
            require(item['options'] and set(item) == {'team','gold','options','meta'}, 'candidate schema')
            for plan in item['options']:
                validate(Plan.decode(plan), BY_KEY[key], catalog, g)
            by_id[key,g] = item
    expected = []
    for key in keys:
        pool = Pool(BY_KEY[key], catalog)
        expected.extend((key, g) for g in range(pool.low,pool.high+1))
    require(len(expected)==len(by_id) and set(expected)==set(by_id), 'incomplete team batches')
    return {key: by_id[key] for key in expected}


def combine(offers, engine, dest):
    items = list(offers.values())
    versions = sorted({x['meta']['version'] for x in items})
    blob = dict(seedSpace=SEED_SPACE, engine=engine, versions=versions, items=items)
    data = gzip.compress(encode(blob), compresslevel=5, mtime=0)
    if dest.is_file():
        require(read(dest) == blob, 'different existing candidate batch')
    else:
        atomic(dest, data)
    print(dest.name,len(items),versions,sum(r['meta']['samples'] for r in items),digest(dest), flush=True)


def validate_team(source, key, stage, baseline, catalog, offers, engine):
    pool = Pool(BY_KEY[key], catalog)
    phase = PHASES[stage.key]
    golds = range(pool.low,pool.high+1)
    previous = {}
    for g in golds:
        rec = read_checkpoint(baseline,key,g,phase-1)
        d = rec['detail']
        require((d['team'],d['gold'],d['phase'],d['duration']) == (key,g,phase-1,120),
                'baseline mismatch')
        previous[g] = {k: rec[k] for k in ('plan','shortlist')}
    for g in reversed(golds) if stage.reverse else golds:
        f = path_for(source,stage,key,g)
        raw = f.read_bytes()
        draft = json.loads(gzip.decompress(raw))
        require((draft['team'],draft['gold'],draft['phase'],draft['engine'],draft['seedSpace']) ==
                (key,g,stage.key,engine,SEED_SPACE), 'selection origin')
        require('values' not in draft and 'detail' not in draft, 'unexpected validation data')
        ev = Evaluator(pool, g, None, stage.key, lambda *_: None)
        prior = [previous.get(n) for n in (g,g-1,g+1)]
        choice = import_choice(ev,stage,*prior,offers[key,g],draft)
        previous[g] = {k: choice[k] for k in ('plan','shortlist')}
        yield f.relative_to(source).as_posix(), raw, ev.samples, len(ev.all_trials)


def seal(sources, keys, stage, baseline, catalog, offers, engine, dest):
    prior = load_latest(baseline/'manifest.json')
    require(prior and prior['seedSpace'] == SEED_SPACE and
            prior['phases'][PHASES[stage.key]] == stage._asdict(), 'selection phase mismatch')
    total = Counter()
    tmp = dest.with_name('.'+dest.name+'.tmp')
    require(not dest.exists(), 'use a new file name for a different sealed package')
    fingerprint = search_version()
    with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_STORED) as z:
        for key in keys:
            roots = [s for s in sources if (s/stage.key/key).is_dir()]
            require(len(roots) == 1, f'expected one selection source for {key}')
            root, = roots
            cfg = load_latest(root/(stage.key+'-settings.json'))
            require(cfg and (cfg['stage'],cfg['seedSpace'],cfg['engine'],cfg['search']) ==
                    (stage.key,SEED_SPACE,engine,fingerprint), f'selection policy mismatch for {key}')
            for path, raw, samples, n in validate_team(root,key,stage,baseline,catalog,offers,engine):
                z.writestr(path,raw)
                total.update(points=1,samples=samples,trials=n)
            print(key,total['points'],total['samples'],flush=True)
    require(total['points'] == len(offers),'incomplete package')
    tmp.replace(dest)
    print(dest.name, dict(total), digest(dest),flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--teams')
    parser.add_argument('--offers',type=Path,action='append',required=True)
    parser.add_argument('--merged',type=Path)
    parser.add_argument('--selection',type=Path,action='append')
    parser.add_argument('--stage',choices=('deep','review'))
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--bundle',type=Path)
    args = parser.parse_args()
    keys = args.teams.split(',') if args.teams else list(BY_KEY)
    if len(set(keys)) != len(keys) or set(keys)-set(BY_KEY):
        parser.error('unknown or duplicate team')
    if not args.merged and not args.bundle:
        parser.error('specify --merged or --bundle')
    if args.bundle and not (args.selection and args.stage and args.baseline):
        parser.error('provide --selection, --stage and --baseline for a selection bundle')
    catalog = read_catalog()
    engine = digest(args.binary)
    offers = collect(args.offers,keys,engine,catalog)
    if args.merged:
        combine(offers,engine,args.merged)
    if args.bundle:
        stage = STAGES[PHASES[args.stage]]
        seal(args.selection,keys,stage,args.baseline,catalog,offers,engine,args.bundle)


if __name__ == '__main__':
    main()
