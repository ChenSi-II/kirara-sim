"""Replay sealed points before the rest of a round is complete."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from ..model import require
from .audit import audit_record, read_checkpoint
from .catalog import read_catalog
from .engine import Bench, SEED_SPACE
from .roster import BY_KEY
from .rules import DURATION, gold_range
from .run import atomic, encode, load_latest
from .search import PHASES, STAGES
from .verify_bundle import replay_scene, replay_options, signature


def replay_ready(args,key,engine):
    bench=Bench(args.binary)
    c=read_catalog()
    t=BY_KEY[key]
    lo,hi=gold_range(t.names,c)
    results=Counter()
    try:
        for g in range(lo,hi+1):
            if (args.scenes/'pause').exists():
                break
            if not (args.root/key/f'{g:02d}-{args.phase}.json.gz').is_file():
                continue
            record=read_checkpoint(args.root,key,g,args.phase)
            d=audit_record(record,t,g,args.phase,c)
            n=min(args.prefix or d['n'],d['n'])
            results.update(replay_scene(d,record['values'][0],bench,engine,n,args.scenes))
            results.update(replay_options(d,record,bench,engine,args.prefix,args.scenes))
    finally:
        bench.close()
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--binary',required=True,type=Path)
    p.add_argument('--scenes',required=True,type=Path)
    p.add_argument('--phase',choices=PHASES,default='review')
    p.add_argument('--workers',type=int,default=2,choices=range(1,9))
    p.add_argument('--teams')
    p.add_argument('--prefix',type=int,default=0)
    p.add_argument('--report',type=Path)
    args=p.parse_args()
    manifest=load_latest(args.root/'manifest.json')
    args.phase=PHASES[args.phase]
    require(manifest and manifest['seedSpace']==SEED_SPACE and manifest['duration']==DURATION
            and manifest['phases'][args.phase]==STAGES[args.phase]._asdict(), 'different campaign')
    keys=args.teams.split(',') if args.teams else list(BY_KEY)
    if len(keys)!=len(set(keys)) or set(keys)-set(BY_KEY) or args.prefix<0:
        p.error('unknown team, duplicate team or invalid prefix')
    engine=signature(args.binary)
    total=Counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs={pool.submit(replay_ready,args,key,engine):key for key in keys}
        for job in as_completed(jobs):
            n=job.result()
            total.update(n)
            if n:
                print(jobs[job],dict(total),flush=True)
    if args.report:
        atomic(args.report,encode(dict(engine=engine,phase=args.phase,counts=dict(total))))


if __name__=='__main__':
    main()
