"""Verify the crossed comparison and seal the 32 legal replayable scripts."""
import argparse
from pathlib import Path
import zipfile

from ..model import require
from .controls import contrast
from .discover import digest,inflate
from .engine import Bench,SEED_SPACE
from .export import zip_write
from .perception import token
from .rules import DURATION,render
from .run import load_latest,atomic,encode
from .sense_grid import VERSION,N,BUDGET,SEED,trial_list


def check(args):
    pool,plans,cfg=trial_list(args)
    report=args.out/'report.js'
    require(digest(report)==args.sha256 and 3<=args.replay<=N,'report changed or empty replay')
    doc,=load_latest(report)
    require((doc['version'],doc['team'],doc['seedSpace'],doc['engine'],doc['phase'],doc['gold'],
             doc['n'],doc['seed'],doc['samples'],doc['example'],len(doc['rows']),doc['source'])==
            (VERSION,'oracle',SEED_SPACE,cfg['engine'],2,BUDGET,N,SEED,N*32,15,32,
             token(render(plans[0],pool.team,DURATION,512))),'different profile')
    trials=[inflate(args.out/f'{j:02d}.gz') for j in range(32)]
    entries=[]
    bench=Bench(args.binary)
    try:
        for j,(p,r,entry) in enumerate(zip(plans,doc['rows'],trials)):
            q=render(p,pool.team,DURATION,N)
            values=entry['values']
            require(entry['script']==token(q) and entry['seed']==SEED and len(values)==N and
                    r['index']==j and encode(p.members[0])==encode(r['member']) and
                    0<=r['vape']<=r['total'] and 0<=r['double']<=r['q'] and 0<=r['over']<=r['rate'],
                    'misidentified loadout')
            test=contrast(trials[0]['values'],values)
            require(all(test[k]==r[k] for k in test) and len(r['edges'])==5,'baseline contrast changed')
            for i,(delta,half) in enumerate(r['edges']):
                step=contrast(trials[j^(1<<i)]['values'],values)
                require((delta,half)==(step['delta'],step['half']),'toggle contrast changed')
            n=args.replay
            raw=bench.run(render(p,pool.team,DURATION,n),n,SEED,pool.team.goal,True)
            require(len(raw['values'])==n and all(abs(a-b)<1e-5 for a,b in zip(raw['values'],values)),
                    'cannot replay comparison')
            entries.append(dict(index=j,config=q,seed=SEED,goal=pool.team.goal,n=N,detail=True,
                                values=values))
    finally:
        bench.close()
    if args.bundle:
        with zipfile.ZipFile(args.bundle,'x') as b:
            zip_write(b,'cross.json',encode(doc))
            zip_write(b,'replay.jsonl',b'\n'.join(encode(r) for r in entries)+b'\n')
        print('bundle',digest(args.bundle),flush=True)
    if args.public:
        dest=args.public/'kirara-120-c1-cross.js'
        require(not dest.exists() or digest(dest)==args.sha256,'unexpected published comparison')
        atomic(dest,encode([doc]))
        dest.chmod(0o644)
        require(digest(dest)==args.sha256,'bad publication')
        print('installed',dest.name,digest(dest),flush=True)
    print('verified',len(entries),doc['samples'],args.replay,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('root','dev','out','binary'):
        p.add_argument('--'+field,type=Path,required=True)
    p.add_argument('--bundle',type=Path)
    p.add_argument('--public',type=Path)
    p.add_argument('--sha256',required=True)
    p.add_argument('--replay',type=int,default=6)
    check(p.parse_args())
