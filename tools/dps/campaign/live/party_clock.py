"""Read the energy and action windows of a subset of the factorial replays."""
from collections import Counter
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import statistics as stats
import subprocess
import sys

from ..model import require
from .party_gap import N, SEED
from .party_pilot import write

WATCH = (0, 15, 64, 112, 116, 120, 124, 127, 95, 111, 63)
SENSOR = '92d27f5d3997c4a1c8d5798b090d77686b6e69ccc48c594af2dfe90fc0860520'


def readout(row,lens):
    seq=[]
    sources=Counter()
    frames=Counter()
    for base in range(0,N,32):
        cfg=row['config'].replace(f'iteration={N} ', 'iteration=32 ')
        query=dict(config=cfg,n=32,seed=SEED+base,goal='vaporize',detail=True,profile=True,
                   timing=True,supply=True)
        data=json.loads(subprocess.check_output([str(lens.resolve())],
                        input=json.dumps(query).encode()+b'\n',env=dict(os.environ,GOMAXPROCS='1',GOMEMLIMIT='192MiB')))
        require('error' not in data and data['values']==row['values'][base:base+32],
                data.get('error','sensor changed a replay'))
        for m in data['profile']['members']:
            frames[m['name']]+=m['frames']
        for supply,windows in zip(data['supply'],data['windows']):
            gifts=[m['favUsed'] for m in supply['members']]
            for p in supply['packets'] or []:
                sources[p['source']]+=1
            shots=[(w['start'],w['energy'],w['hits'],w['vapes'],w['during'],w['bursts'] or [])
                   for w in windows if w['start']>=0]
            seq.append((gifts,shots,[m['bursts'] or [] for m in supply['members']]))
    require(len(seq)==N and sum(frames.values())==N*7200,'short profile')
    avg=lambda a:round(stats.fmean(a),3)
    energy=[avg(s[0][i] for s in seq) for i in range(4)]
    schedule=[]
    for j in range(max(len(s[1]) for s in seq)):
        rows=[s[1][j] for s in seq if len(s[1])>j]
        schedule.append(dict(n=len(rows),start=avg(w[0]/60 for w in rows),energy=avg(w[1] for w in rows),
                             Q=avg(len(w[-1]) for w in rows),hits=avg(w[2] for w in rows),
                             vape=avg(w[3] for w in rows),during=avg(w[4] for w in rows)))
    times=[]
    for i in range(4):
        times.append([dict(n=len(h),time=avg(x/60 for x in h))
                      for j in range(max(len(v[i]) for _,_,v in seq))
                      if (h:=[v[i][j] for _,_,v in seq if len(v[i])>j])])
    return dict(mask=row['mask'],seconds={k:round(v/(N*60),3) for k,v in frames.items()},
                favGifts=energy,sources={k:v/N for k,v in sources.items()},visits=schedule,casts=times)


def main(root):
    rows=json.loads(gzip.decompress((root/'factors.json.gz').read_bytes()))['rows']
    lens=Path('../benchLens4')
    require(sha256(lens.read_bytes()).hexdigest()==SENSOR,'different sensor')
    out=[]
    for i in WATCH:
        result=readout(rows[i],lens)
        print(i,result['favGifts'],result['seconds'],flush=True)
        out.append(result)
    write(root/'observed.json',out)


if __name__=='__main__':
    main(Path(sys.argv[1]))
