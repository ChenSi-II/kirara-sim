"""Fixed benchmark for 4-gold Yanfei campaign search policies.

Inputs consist of team ids only. The screen, selector and verification use
separate random streams. No prior score, sequence or equipment is loaded.
"""
from pathlib import Path
import sys

from ..model import require
from . import party_deep as scout
from .party_gear import setup
from .party_kits import kits
from .party_pilot import VERSION, run_stage


def cases():
    # Include all seven earlier Nicole teams. The remaining three reached
    # the top four in the scout; selection is not evidence of generality.
    a = sorted(scout.legacy())
    return ['nicole+pingmo+xingqiu','alyosha+pingmo+xingqiu','fischl+nicole+pingmo',
            'pingmo+qingping+xingqiu',*(x for x in a if x!='nicole+pingmo+xingqiu')]


def replicate(i):
    return VERSION if not i else VERSION+'-restart-'+str(i)


def trial_name(key,i):
    return key+'-'+str(i)


def prefix(task):
    _,key = task
    a=scout.worker((key,'short',[]))
    b=scout.worker((key,'wide',a['rows']))
    return dict(key=key,short=a,wide=b)


def main(root,repeats):
    c=setup(kits())
    root.mkdir(exist_ok=True)
    binary=Path('../dpsbench120')
    names=cases()
    require(len(names)==len(set(names))==10,'missing team')
    for i in range(repeats):
        scout.VERSION=replicate(i)
        stock=run_stage(root,'start'+str(i),[(k,k) for k in names],prefix,c,binary)
        tasks=[(x['key'],'deep',x['wide']['rows']) for x in stock]
        finished=run_stage(root,'baseline'+str(i),tasks,scout.worker,c,binary)
        print('control',i,[x['rows'][0]['dps'] for x in finished],flush=True)
    print('done',flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]),int(sys.argv[2]))
