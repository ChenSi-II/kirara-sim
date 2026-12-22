"""Finish a fully measured guided batch on a compatible replay host."""
import argparse
from pathlib import Path

from ..model import require
from . import guide
from .discover import digest
from .rank_check import check_settings
from .run import atomic, encode, load_latest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--batch', type=Path, required=True)
    p.add_argument('--binary', type=Path, required=True)
    p.add_argument('--origin', required=True)
    args = p.parse_args()
    source = load_latest(args.root/'settings.json')
    require(source['engine'] == args.origin, 'old training binary')
    settings = load_latest(args.batch/'settings.json')
    keys = settings['keys']
    for k in keys:
        check_settings(args.batch, k, args.origin)
    args.models = args.batch/'weights'
    args.out = args.batch/'runs'
    args.offers = [args.batch/'original.json.gz']
    args.merged = args.batch/'offers.json.gz'
    args.report = args.batch/'report.json'
    args.size, args.width, args.parents = (settings[k] for k in ('size','width','parents'))
    args.baseline = None
    args.available_only = False
    resumed = []
    for k in keys:
        cfg = load_latest(args.models/(k+'.json'))
        absent = sorted(g for g in cfg['trainGold']+cfg['heldGold']
                        if not (args.out/k/f'{g:02d}.json.gz').is_file())
        if absent:
            resumed.append([k, absent])
            guide.lane(args, k)
    guide.pack(args, keys, args.origin)
    atomic(args.batch/'checked.json', encode(dict(origin=args.origin, replay=digest(args.binary), resumed=resumed,
           offers=digest(args.merged), report=digest(args.report))))


if __name__ == '__main__':
    main()
