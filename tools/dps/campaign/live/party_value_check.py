"""Isolated compatibility check before using the landing fix on the server.

The old binary is kept untouched. Choose controls by fee floor in the
pre-registered census order. Compare full decoded survey results rather than
rounded totals, and test every party able to trigger the alternate jump.
"""
import argparse
from pathlib import Path

from ..model import require
from .engine import Bench
from .party_value import setup_job,sweep,take,save,unpack
from .party_value_policy import checksum
from .party_gear import pool_for,setup,stellar_jump
from .party_kits import kits
from .party_pilot import write


def main(source,out,binary):
    data=kits()
    catalog=setup(data)
    keys=setup_job(data,catalog)['teams']
    controls={}
    affected=[]
    for key in keys:
        pool=pool_for(key,catalog)
        if stellar_jump(pool):
            affected.append(key)
        elif (source/'survey'/(key+'.gz')).exists():
            controls.setdefault(sum(pool.chars),key)
    require(len(controls)==3 and affected,'not enough controls')
    out.mkdir(exist_ok=True)
    record=dict(controls=list(controls.values()),changed=affected)
    report=out/'ids.json'
    if report.exists():
        import json
        require(json.loads(report.read_bytes())==record,'unstable controls')
    else:
        write(report,record)
    print('start',len(affected),record['controls'],flush=True)
    bench=Bench(binary)
    count=0
    try:
        for key in [*controls.values(),*affected]:
            pool=pool_for(key,catalog)
            path=out/(key+'.gz')
            if not path.exists():
                save(path,sweep(key,pool,bench))
            item=take(path)
            unpack(item,pool)
            previous=source/'survey'/(key+'.gz')
            if key in controls.values():
                require(checksum(item)==checksum(take(previous)),'changed trial '+key)
            print('verified',key,previous.exists(),flush=True)
            count+=sum(item['samples'].values())
    finally:
        bench.close()
    print('done',len(affected),count,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('source','out','binary'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    main(a.source,a.out,a.binary)
