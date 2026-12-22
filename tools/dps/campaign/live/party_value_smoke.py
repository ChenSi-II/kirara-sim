"""Exercise price and weapon coverage on the server before full training.

Select the first available example of each price floor, weapon family and
jump mechanism in the shuffled registry. No rankings or scores leave this
process. Use a separate seed namespace from the measured experiment.
"""
from pathlib import Path
from collections import Counter
import argparse
from unittest.mock import patch

from ..model import require
from .party_kits import kits
from .party_gear import setup,stellar_jump
from .party_value import GOLD,setup_job,take
from .party_value_policy import seed
from .party_value_run import worker_engine
from .party_value_search import wide_pool,init_state,evolve,size,RACE
from .party_value_buy import purchases,config
from .rules import Plan


def main(root,recovery):
    data=kits()
    c=setup(data)
    covered=set()
    checked=0
    trials=0
    for key in setup_job(data,c)['teams']:
        pool=wide_pool(key,c)
        path=(recovery if stellar_jump(pool) else root/'survey')/(key+'.gz')
        if not path.exists():
            continue
        flags={data[k]['type'] for k in pool.team.names}
        flags.add(pool.low)
        if stellar_jump(pool):
            flags.add('stellar')
        if 'xianyun' in pool.team.names:
            flags.add('jump')
        if flags<=covered:
            continue
        job=take(path)
        bench=worker_engine(pool)
        with patch('tools.dps.campaign.live.party_value_search.seed',lambda *args:seed('smoke',*args)):
            state=evolve(pool,bench,job,init_state(job),2,lambda _:None)
        trials+=2*sum(size(v) for v in RACE.values())
        axes=Counter()
        for g in GOLD[:-1]:
            p=Plan.decode(state['groups'][str(g)]['parents'][0][0])
            for q in purchases(pool,p):
                bench.run(config(pool,q,2,g+1,p),2,seed('smoke','plus',key),'vaporize')
                axes[g]+=1
                trials+=2
        print('covered',sorted(map(str,flags-covered)),list(axes.values()),flush=True)
        covered.update(flags)
        checked+=1
        if len(covered)==10:
            break
    require(len(covered)==10,'coverage incomplete')
    print('done',checked,trials,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('source',type=Path)
    ap.add_argument('recovery',type=Path)
    args=ap.parse_args()
    main(args.source,args.recovery)
