"""Small server-side checks restricted to Yanfei and Nicole."""
import argparse
from itertools import islice
from pathlib import Path
from random import Random

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .controls import alternatives
from .duet import PHRASES, chain, pack
from .engine import Bench, stable_seed
from .evolve import cross, mutate
from .network import NICOLE
from .rotations import label
from .rules import DURATION, Plan, validate, render


def check(root, binary):
    bench = Bench(binary)
    catalog = read_catalog()
    from .roster import BY_KEY
    rng = Random(7350)
    samples, skills, follow, attempts = 0, 0, 0, 0
    used = set()
    try:
        for j,key in enumerate(sorted(NICOLE)):
            team = BY_KEY[key]
            pool = Pool(team,catalog)
            base = read_checkpoint(root,key,12,1)
            anchor=Plan.decode(base['plan'])
            require(render(anchor,team,120,256)==base['detail']['script'], 'existing script changed')
            other=anchor
            for k in range(32):
                n = 2+(k+j)%9
                parts=[k%16,k]+[(k+i+j)%32 for i in range(n-2)]
                candidate=pack(anchor, k%16,k%5,parts,k%22, k%11,k%6,(k+1)%16,1+k%5,k%6,k%10,
                               k%8 if pool.dims[5]>1 else 0)
                require(tuple(parts)==chain(candidate.rotation),'order')
                require(len(label(team,candidate)['field'])>6,'missing label')
                used.update(parts)
                for p in (candidate,*[x[1] for x in alternatives(team,candidate)],
                          *islice(pool.actions(candidate,rng),44),*islice(mutate(pool,candidate,rng),35),
                          *cross(candidate,other,rng),*cross(other,candidate,rng)):
                    validate(p,team,catalog,12)
                    attempts+=1
                sample=bench.run(render(candidate,team,DURATION,2),2,stable_seed('duet-syntax',key,k),
                                 team.goal,True)
                samples+=sample['n']
                tr=sample['trace']['yanfei']
                require(tr['followVape']<=tr['followUp']<=tr['doubleHit']<=tr['doubleCast']<=tr['bursts'],
                        'Q-window violations')
                skills+=tr['doubleHit']
                follow+=tr['followUp']
                other=candidate
            print(key,samples,skills,follow,attempts,flush=True)
        require(used==set(range(len(PHRASES))) and follow>0 and skills>=follow,'unexercised actions')
    finally:
        bench.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--binary',type=Path,required=True)
    a=p.parse_args()
    check(a.root,a.binary)
