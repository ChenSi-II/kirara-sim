"""Audit and export a completed subset of the depth experiment.

The underlying worker and its checkpoint fingerprint stay unmodified. Only
complete teams are accepted, including every preassigned holdout budget.
"""
import argparse
from pathlib import Path

from ..model import require
from . import duet_curve as curve
from .builds import Pool
from .catalog import read_catalog
from .discover import digest
from .duet_publish import check
from .duet_search import arguments, targets
from .engine import SEED_SPACE
from .ranker import holdout
from .roster import BY_KEY
from .run import load_latest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--tune',type=Path,required=True)
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--replay',type=int,default=3)
    a=p.parse_args()
    catalog=read_catalog()
    jobs=[(k,g) for k,g in targets(a) if holdout(Pool(BY_KEY[k],catalog),g)]
    require(jobs and not a.gold and 3<=a.replay<=curve.VERIFY,'whole teams required')
    cfg=load_latest(a.tune/'settings.json')
    meta=load_latest(a.root/'manifest.json')
    engine=digest(a.binary)
    require(meta['engine']==cfg['engine']==engine and cfg['mode']=='tune' and
            meta['seedSpace']==cfg['seedSpace']==SEED_SPACE and cfg['depth']>=2048,
            'wrong source')
    require(load_latest(a.out/'settings.json')==dict(version=curve.VERSION,engine=engine,
            seedSpace=SEED_SPACE,source=cfg,code=digest(Path(curve.__file__))),
            'depth worker changed')
    curve.report(a,jobs)
    data,=load_latest(a.report)
    check(data,meta,set(a.teams.split(',')),'curve')


if __name__=='__main__':
    main()
