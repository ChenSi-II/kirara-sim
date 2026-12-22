"""Development-only check. Never open a held-out budget or use a lock."""
import argparse
from pathlib import Path
from statistics import median

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import inflate
from .duet_search import file_at
from .ranker import holdout
from .roster import BY_KEY
from .rules import Plan
from .sense_corpus import WIDTH
from .sense_net import Ranker,ARMS,arguments


def describe(pred,truth,base):
    import numpy as np
    order=np.argsort(-pred)
    actual=np.argsort(-truth)
    # Simple rank correlation, separated from the paired end-to-end trial.
    rank=np.corrcoef(np.argsort(order),np.argsort(actual))[0,1]
    i,j=np.tril_indices(len(pred),-1)
    def accuracy(mask):
        u,v=i[mask],j[mask]
        return ((pred[u]-pred[v])*(truth[u]-truth[v])>0).mean()
    gap=np.abs(truth[i]-truth[j])>.02*base
    top=(truth[i]>.93*base)&(truth[j]>.93*base)
    hit=lambda n:max(truth[order[:n]])/base-1
    return [float(v) for v in (rank,accuracy(gap),accuracy(top&gap) if (top&gap).any() else .5,
                              truth[order[0]]/base-1,hit(8),hit(48),hit(len(pred)))]


def run(args):
    import numpy as np
    model=Ranker(args,inner=True)
    rows=[]
    for k in args.teams.split(','):
        pool=Pool(BY_KEY[k],read_catalog())
        for g in range(pool.low+4,pool.high+1,5):
            require(not holdout(pool,g) and [k,g] not in model.info['training'],'invalid inner split')
            ctx=model.context(pool,g)
            group=inflate(file_at(args.data,k,g))
            p=Plan.decode(group['plan'])
            require(p==ctx.plan and len(group['trials'])==WIDTH,'reference mismatch')
            designs=[Plan.decode([q[0],p.rotation]) for q in group['trials']]
            pred=model.predict(ctx,designs)
            truth=np.array([q[1] for q in group['trials']])
            for arm in ARMS:
                v=describe(pred[arm].mean(0)[1:],truth[1:],truth[0])
                print(k,g,arm,*[round(x,4) for x in v],flush=True)
                rows.append((arm,v))
    for arm in ARMS:
        vals=[v for n,v in rows if n==arm]
        print('median',arm,len(vals),*[round(median(col),5) for col in zip(*vals)],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--models',type=Path,required=True)
    run(p.parse_args())
