"""Compile the low-gold opening for every eligible team before launching it."""
import argparse
from collections import Counter
from pathlib import Path

from ..model import require
from .party_gear import setup
from .party_kits import kits
from .party_deep import read
from .party_value_floor import tiers,reference_keys,opening
from .party_value_policy import checksum
from .party_value_report import verify_design
from .party_value_run import key_paths
from .party_value_search import wide_pool
from .party_value_transfer import training


def check(src,search):
    data=kits()
    c=setup(data)
    jobs,design,_,_=verify_design(src,search,data,c)
    donors={k:read(key_paths(search,0,k)[1]) for k in design['train']}
    library=training(donors,jobs,data)
    log={}
    counts=Counter()
    for k in sorted(jobs):
        fees=tiers(k,c)
        if not fees:
            continue
        pool=wide_pool(k,c)
        keys=reference_keys(k,data,library)
        log[k]={}
        for g in fees:
            candidates=opening(data,k,pool,g,library,keys)
            log[k][g]=[h for p,h in candidates]
            require(len(set(log[k][g]))==12,'duplicate opening in '+k)
            counts[g]+=1
        if len(log)%500==0:
            print('compiled',len(log),flush=True)
    require(counts=={1:1176,2:2842},'incomplete low-price audit')
    print('done',len(log),sum(counts.values())*12,checksum(log),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    check(a.src,a.search)
