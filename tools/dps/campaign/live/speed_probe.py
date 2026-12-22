"""Probe memory/CPU tradeoffs on archived scripts without influencing search."""
import argparse
import os
from pathlib import Path

from ..model import require
from .audit import read_checkpoint
from .engine import Bench
from .roster import BY_KEY


def main():
    import resource
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--root',type=Path,required=True)
    args = p.parse_args()
    scripts = []
    for key in ('verdict','yaksha','butterfly','frost','board','torrent'):
        row = read_checkpoint(args.root,key,18,1)
        d = row['detail']
        scripts.append((key, d['script'], d['scenes'][0]['seed'], row['values'][0]))
    for gc in (300,700,1350,300):
        os.environ['GOGC'] = str(gc)
        prior = resource.getrusage(resource.RUSAGE_CHILDREN)
        b = Bench(args.binary)
        n = 0
        try:
            for key, text, seed, reference in scripts:
                response = b.run(text,len(reference),seed,BY_KEY[key].goal,True)
                require(response['values']==reference,'changed engine values at '+key)
                n+=len(reference)
        finally:
            b.close()
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = after.ru_utime+after.ru_stime-prior.ru_utime-prior.ru_stime
        print(gc,n,round(cpu,3),round(n/cpu,2),after.ru_maxrss,flush=True)


if __name__ == '__main__':
    main()
