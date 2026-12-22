"""Check who actually catches each neutral packet. Reuse the same 1024 seeds."""
import argparse
from collections import Counter
import json
from pathlib import Path
import zipfile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .engine import SEED_SPACE
from .export import zip_write
from .roster import BY_KEY
from .rules import Plan,render,DURATION
from .run import encode,load_latest,public
from .supply_case import (BLOCK,GOLD,N,SLOT,TEAM,VERSION,controls,match,table,unpack)


def run(a):
    ref,=load_latest(a.source/'supply.js')
    require((ref['version'],ref['engine'],ref['sensor'],ref['seedSpace'],ref['n'])==
            (VERSION,digest(a.binary),digest(a.sensor),SEED_SPACE,N),'wrong source')
    pool=Pool(BY_KEY[TEAM],read_catalog())
    records={k:inflate(a.source/(k+'.gz')) for k in ref['points']}
    options=controls(pool,Plan.decode(records['base']['plan']))
    points,subsets=table(records)
    require(ref['points']==points and ref['subsets']==subsets and options.keys()==records.keys(),
            'changed outcome')
    all_counts={}
    packets={}
    with zipfile.ZipFile(a.original) as z:
        require(z.testzip() is None and json.loads(z.read('supply.json'))==ref and
                all(z.read('trials/'+k+'.gz')==(a.source/(k+'.gz')).read_bytes() for k in records),
                'source trials changed')
    for k,p in options.items():
        if (a.source/'pause').exists():
            return
        r=records[k]
        require(Plan.decode(r['plan'])==p and r['seed']==ref['seed'] and len(r['rows'])==N,
                'source plan changed')
        counts=Counter()
        groups=[]
        for i in range(0,N,BLOCK):
            m=min(N-i,BLOCK)
            cfg=render(p,pool.team,DURATION,m)
            b=match(a.sensor,cfg,m,ref['seed']+i,pool.team.goal)
            require(b['values']==r['values'][i:i+m] and b['trace']['particleCount']==m*19,
                    'new outcomes')
            for j,items in enumerate(zip(b['supply'],b['windows'],b['values'])):
                row=r['rows'][i+j]
                require(unpack(*items)==row,'new energy events')
                who=[v['active'] for v in items[0]['packets'] or []]
                require(len(who)==len(row['packets']) and all(t in range(4) for t in who),'slot error')
                groups.append(who)
                counts.update(who)
        all_counts[k]=[counts[i] for i in range(4)]
        packets[k]=groups
        print(k,all_counts[k],flush=True)
    doc=dict(**ref,received=all_counts,original=digest(a.original))
    with zipfile.ZipFile(a.bundle,'x') as out,zipfile.ZipFile(a.original) as z:
        for name in z.namelist():
            if name!='supply.json':
                zip_write(out,name,z.read(name))
        zip_write(out,'supply.json',encode(doc))
        zip_write(out,'received.json',encode(packets))
    require(not a.destination.exists(),'would overwrite')
    public(a.destination,doc)
    print('verified',len(records),N*len(records),digest(a.destination),digest(a.bundle))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('binary','sensor','source','destination','original','bundle'):
        parser.add_argument('--'+key,type=Path,required=True)
    run(parser.parse_args())
