"""Replay previously locked milestones separately from cold search."""
from hashlib import sha256
from pathlib import Path
import sys

from ..model import require
from .engine import Bench
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_pilot import write
from .roster import BY_KEY
from .rules import Plan, render, validate

MILESTONES = ('original','guided','deep','best')


def inputs(records, c):
    require(tuple(row['stage'] for row in records)==MILESTONES,'wrong record order')
    require(len({(row['seed'],row['n']) for row in records})==1,'mismatched replay streams')
    for row in records:
        p=Plan.decode(row['plan'])
        t=BY_KEY['lily']
        validate(p,t,c,4)
        digest=sha256(render(p,t,120,1).encode()).hexdigest()
        require(digest==row['digest'] and row['n']==2048,'changed replay script')
        yield row,render(p,t,120,row['n'])


def replay(source, output, binary):
    bench=Bench(binary)
    results=[]
    try:
        for row,script in inputs(read(source),setup(kits())):
            result=bench.run(script,row['n'],row['seed'],'vaporize',True)
            require(result['trace']['particleCount']==19*row['n'],'drop schedule')
            require(round(result['mean'],3)==row['dps'],'failed to reproduce '+row['stage'])
            results.append(dict(**row,mean=result['mean'],se=result['sd']/row['n']**.5,
                                values=result['values']))
            print(row['stage'],row['digest'],row['dps'],flush=True)
    finally:
        bench.close()
    write(output,results)
    print('verified',len(results),flush=True)


if __name__=='__main__':
    replay(Path(sys.argv[1]),Path(sys.argv[2]),Path('../dpsbench120'))
