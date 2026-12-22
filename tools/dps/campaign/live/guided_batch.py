"""Build a finite, independently checked batch for a chosen set of complete teams.

The output is an offer set only. CPU-only ranking, simulation and merge use
disjoint directories for each batch. Repeating the same command verifies
existing files, completing any missing points without replacing scores.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from types import SimpleNamespace

from ..model import require
from . import guide,ranker
from .audit_discovery import audit
from .builds import Pool
from .catalog import read_catalog
from .discover import digest, inflate
from .engine import SEED_SPACE
from .handoff import combine
from .roster import BY_KEY
from .run import atomic, encode, load_latest
from .search import search_version


def train_team(args,k):
    folder=args.out/'weights'
    pool=Pool(BY_KEY[k],read_catalog())
    golds=list(range(pool.low,pool.high+1))
    if (folder/f'{k}.json').exists():
        _,meta=ranker.load_model(pool,folder)
        require(meta['input']==ranker.fingerprint(args.root,k,golds) and len(meta['loss'])==args.epochs,
                'different training inputs')
    else:
        meta=ranker.train(args.root,folder,k,golds,args.epochs)
    return meta['trained'],meta['held'],meta['metrics']['accuracy']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--binary',required=True,type=Path)
    p.add_argument('--teams',required=True)
    p.add_argument('--workers',type=int,default=2,choices=range(1,9))
    p.add_argument('--baseline',type=Path)
    p.add_argument('--phase',type=int,choices=range(3),default=1)
    p.add_argument('--size',type=int,default=768)
    p.add_argument('--parents',type=int,default=4)
    p.add_argument('--width',type=int,default=8)
    p.add_argument('--epochs',type=int,default=10)
    args=p.parse_args()
    keys=args.teams.split(',')
    require(set(keys)<=set(BY_KEY) and len(set(keys))==len(keys),'unrecognized or duplicate team')
    require(2<=args.width<=args.size and 1<=args.parents<=8 and args.epochs>0,'counts')
    engine=digest(args.binary)
    cfg=load_latest(args.root/'settings.json')
    require(cfg and cfg['seedSpace']==SEED_SPACE and cfg['engine']==engine,'different discovery')
    if args.baseline:
        require(load_latest(args.baseline/'manifest.json')['seedSpace']==SEED_SPACE,'baseline')
    args.out.mkdir(exist_ok=True,parents=True)
    models=args.out/'weights'
    models.mkdir(exist_ok=True)
    settings=dict(engine=engine,seedSpace=SEED_SPACE,search=search_version(),keys=keys,
                  source=cfg['version'],baseline=str(args.baseline),phase=args.phase,epochs=args.epochs,
                  size=args.size,width=args.width,parents=args.parents,version=guide.VERSION,
                  guide=digest(Path(guide.__file__)),ranker=digest(Path(ranker.__file__)))
    settings_file=args.out/'settings.json'
    if settings_file.is_file():
        require(load_latest(settings_file)==settings,'batch settings mismatch')
    else:
        atomic(settings_file,encode(settings))
    base=args.out/'original.json.gz'
    params=SimpleNamespace(**vars(args))
    params.models=models
    params.out=args.out/'runs'
    params.out.mkdir(exist_ok=True)
    params.available_only=False
    params.offers=[base]
    params.merged=args.out/'offers.json.gz'
    params.report=args.out/'report.json'
    # Inspect every discovery file and rerun an initial screen and a finalist.
    catalog=read_catalog()
    entries={}
    for k in keys:
        pool=Pool(BY_KEY[k],catalog)
        for g in range(pool.low,pool.high+1):
            obj=inflate(args.root/k/f'{g:02d}.json.gz')
            entries[k,g]={f:obj[f] for f in ('team','gold','meta','options')}
    combine(entries,engine,base)
    result=audit(args.root,keys,args.binary,base)
    del entries
    atomic(args.out/'audit.json',encode(result))
    print('audited',result['total'],flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        jobs={ex.submit(train_team,args,k):k for k in keys}
        lanes={}
        for f in as_completed(jobs):
            k=jobs[f]
            print('trained',k,*f.result(),flush=True)
            if not (params.out/'pause').exists():
                lanes[ex.submit(guide.lane,params,k)]=k
        for f in as_completed(lanes):
            f.result()
            print('measured',lanes[f],flush=True)
    if not (params.out/'pause').exists():
        guide.pack(params,keys,engine)


if __name__=='__main__':
    main()
