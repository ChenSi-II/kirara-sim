"""Project an existing unassisted queue onto one price for a fixed control."""

import argparse
from pathlib import Path

from ..model import require
from .batch import pack
from .moves import DIRECTED
from .pool import save,read


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--gold',type=int,default=4)
    args=ap.parse_args()
    require(not DIRECTED,'use the original action library')
    source=read(args.source)
    jobs=[pack(j) for j in source['jobs'] if j['gold']==args.gold]
    teams={j['key']:source['teams'][j['key']] for j in jobs}
    require(len(teams)==len(jobs)>0,'missing or duplicate teams')
    save(args.out,dict(teams=teams,jobs=jobs))
    print(args.gold,'gold',len(jobs),'points',flush=True)


if __name__=='__main__':
    main()
