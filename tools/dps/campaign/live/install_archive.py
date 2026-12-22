"""Publish the verified first-phase replay bundle into the dashboard asset directory."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from .archive import filename
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .engine import SEED_SPACE
from .pairwise import check_pairs
from .roster import TEAMS
from .run import atomic, encode, load_latest


def compatible(old, controls):
    """Allow adding the pairwise table. Never change an already published number."""
    if not old or old == controls:
        return True
    return (bool(controls) and 'pairs' in controls and 'pairs' not in old
            and old == {k: v for k, v in controls.items() if k != 'pairs'})


def install(bundle, digest, root, public):
    manifest = load_latest(root/'manifest.json')
    if not manifest or manifest['seedSpace'] != SEED_SPACE:
        raise ValueError('wrong campaign')
    if hashlib.sha256(bundle.read_bytes()).hexdigest() != digest:
        raise ValueError('wrong archive digest')
    label = 'kirara-120-c1-p0.js'
    catalog = read_catalog()
    names = []
    to_publish = []
    samples = replays = cases = pairs = 0
    with zipfile.ZipFile(bundle) as z:
        metadata = json.loads(z.read(label))[0]
        if (metadata['phase'], metadata['seedSpace'], metadata['origin']) != (0, SEED_SPACE, manifest['engine']):
            raise ValueError('wrong archive version')
        for team in TEAMS:
            pool = Pool(team, catalog)
            for g in range(pool.low, pool.high+1):
                target = filename(0, team.key, g)
                names.append(target)
                item, = json.loads(z.read(target))
                reference = read_checkpoint(root, team.key, g, 0)['detail']
                controls = item.pop('actions', None)
                if item != reference:
                    raise ValueError(f'different official result in {target}')
                if controls:
                    if (controls['engine'] != metadata.get('engines', {}).get(team.key, metadata['engine']) or controls['replays'] != item['n']
                            or controls['simulations'] != controls['n']*len(controls['cases'])
                            or abs(controls['reference'] - item['mean']) > .001):
                        raise ValueError(f'inconsistent control in {target}')
                    if 'pairs' in controls:
                        pairs += check_pairs(controls)
                    replays += controls['replays']
                    samples += controls['simulations']
                    cases += len(controls['cases'])
                if (public/target).exists():
                    previous, = load_latest(public/target)
                    old = previous.pop('actions', None)
                    if previous != reference or not compatible(old, controls):
                        raise ValueError(f'refusing to replace a different snapshot {target}')
                    if old == controls:
                        continue
                to_publish.append(target)
        if sorted(z.namelist()) != sorted(names+[label]):
            raise ValueError('expected one entry per price and one manifest')
        if [metadata[k] for k in ('points', 'replays', 'samples', 'cases')] != [len(names), replays, samples, cases]:
            raise ValueError('bundle totals are inconsistent')
        if (public/label).exists():
            prev, = load_latest(public/label)
            if prev['origin'] != metadata['origin'] or prev['seedSpace'] != SEED_SPACE or prev['samples'] > samples:
                raise ValueError('dashboard has a newer or different campaign')
        # Check all file names and all scores before making anything visible.
        for target in to_publish:
            atomic(public/target, z.read(target))
        atomic(public/label, encode([metadata]))
        print('published', len(to_publish), 'points', len(names), 'replays', replays,
              'samples', samples, 'cases', cases, 'matched pairs', pairs, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle', type=Path, required=True)
    p.add_argument('--sha256', required=True)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--public', type=Path, required=True)
    args = p.parse_args()
    install(args.bundle, args.sha256, args.root, args.public)


if __name__ == '__main__':
    main()
