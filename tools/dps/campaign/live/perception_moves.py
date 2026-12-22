"""Complete directed one-roll exchanges among invested stats. Deduplicate existing runs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..model import require
from .catalog import read_catalog
from .discover import digest
from .perception import anchor,arguments,run_part,token
from .rules import freeze,Plan,render,DURATION,valid_rolls,validate
from .run import load_latest,atomic,encode


def extend_jobs(args,team,rec,prior):
    p=Plan.decode(rec['plan'])
    catalog=read_catalog()
    seen={token(job[-1]) for file,job in prior}
    extra=[]
    for i,b in enumerate(p.members):
        for source,_ in b.rolls:
            for target,_ in b.rolls:
                if source==target:
                    continue
                values=dict(b.rolls)
                values[source]-=1
                values[target]+=1
                rolls=freeze(values)
                if not valid_rolls(b.mains,rolls,args.gold):
                    continue
                other=p.change(i,rolls=rolls)
                validate(other,team,catalog,args.gold)
                script=render(other,team,DURATION,args.n)
                if token(script) in seen:
                    continue
                seen.add(token(script))
                extra.append((args.out/f'move-{len(extra):03d}.gz',
                              (i,'transfer',source+'>'+target,1,script)))
    return extra


def prepare(args):
    team,rec,config,script,prior=anchor(args)
    require(load_latest(args.out/'settings.json')==config and
            all(path.exists() for path,_ in prior),'finish the primary experiment first')
    jobs=extend_jobs(args,team,rec,prior)
    info=dict(code=digest(Path(__file__)),source=config,scripts=[token(t[-1]) for _,t in jobs])
    return team,rec,config,script,prior,jobs,info


def main(args):
    team,rec,config,script,prior,jobs,info=prepare(args)
    cfg=args.out/'moves.json'
    if cfg.exists():
        require(info==load_latest(cfg),'different transfer grid')
    else:
        atomic(cfg,encode(info))
    with ThreadPoolExecutor(max_workers=args.workers) as workers:
        futures=[workers.submit(run_part,args,team,config['seed'],jobs[i::args.workers])
                 for i in range(args.workers)]
        for f in futures:
            f.result()
    print('complete',len(jobs),'extra',len(prior)+len(jobs),'total')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    main(p.parse_args())
