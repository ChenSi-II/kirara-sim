"""Assemble one immutable survey from ordinary trials and the landing rerun."""
import argparse
from collections import Counter
from pathlib import Path
import time

from ..model import require
from .party_deep import read
from .party_gear import pool_for,setup,stellar_jump
from .party_kits import kits
from .party_pilot import write
from .party_value import VERSION,LIVE,take,setup_job,ledger,unpack
from .party_value_policy import census
from .run import public


def assemble(raw,landing,dest,folder):
    data=kits()
    c=setup(data)
    spec=setup_job(data,c)
    require(read(raw/'spec.json')==spec,'wrong survey input')
    roster=read(landing/'ids.json')
    teams=spec['teams']
    jumps=[k for k in teams if stellar_jump(pool_for(k,c))]
    require(roster['changed']==jumps and len(roster['controls'])==3,'incomplete landing check')
    for k in roster['controls']:
        require(take(landing/(k+'.gz'))==take(raw/'survey'/(k+'.gz')),'changed control')
    dest.mkdir(exist_ok=True)
    target=dest/'survey'
    target.mkdir(exist_ok=True)
    write(dest/'spec.json',spec)
    used=Counter()
    redundant=[]
    for k in teams:
        path=raw/'survey'/(k+'.gz')
        if k in jumps:
            if path.exists():
                redundant.append(k)
            path=landing/(k+'.gz')
        job=take(path)
        require(job['key']==k and job['samples']==ledger(job['counts']),'invalid trial')
        pool=pool_for(k,c)
        # Every selected survey policy must be regenerable on the same device.
        unpack(job,pool)
        out=target/path.name
        if out.exists():
            require(out.read_bytes()==path.read_bytes(),'attempted replacement')
        else:
            out.write_bytes(path.read_bytes())
        used.update(job['samples'])
    jobs,design=census(dest,data,c)
    require(len(jobs)==len(teams) and used==spec['trials'],'unfinished')
    write(dest/'engines.json',dict(controls=roster['controls'],stellar=jumps,
                                  ignored=redundant,survey=design['survey']))
    if folder:
        active=folder/LIVE
        require(read(active)[0]['series']==VERSION,'wrong public feed')
        public(active,dict(series=VERSION,at=int(time.time()),latest=teams[-1],done=len(teams),
                           total=len(teams),counts=list(spec['counts'].values()),
                           targets=list(spec['counts'].values()),samples=sum(used.values()),
                           planned=sum(used.values())))
        active.chmod(0o644)
    print('done',len(jobs),sum(used.values()),len(jumps),len(redundant),design['survey'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('raw','landing','out'):
        p.add_argument(name,type=Path)
    p.add_argument('--public',type=Path)
    a=p.parse_args()
    assemble(a.raw,a.landing,a.out,a.public)
