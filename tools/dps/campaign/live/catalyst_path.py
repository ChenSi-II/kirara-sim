"""Trace actual catalyst trials by round, team and exact spend.

Reports the successful engine calls, distinguishing selection from validation
and counters from the two larger upstream search passes. This records exposure
and the locked choice. It is not a controlled head-to-head weapon comparison.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .discover import inflate
from .duet_search import file_at
from .engine import SEED_SPACE
from .network import NICOLE
from .roster import BY_KEY
from .rules import Plan, validate, weapon_cost
from .run import atomic, encode, load_latest
from .search import STAGES

VERSION='weapon-history-1'
MARKS=('pilot','screen','select')


def exposure(detail,pool,g,folders):
    counts = defaultdict(lambda:[0,0,0,0])
    grids=[]
    modes=('guided','polish') if detail['ordered'].get('method') else ('tune','final')
    for name,folder in zip(modes,folders):
        row=inflate(file_at(folder,pool.team.key,g))
        require((row['team'],row['gold'],row['mode'],row['model'])==
                (pool.team.key,g,name,detail['ordered']['model']), 'joint source changed')
        if name in ('guided','polish'):
            require(row['party']==detail['ordered']['party'],'different party model')
        if name=='polish' and 'tempo' in detail['ordered']:
            require(row['tempo']==detail['ordered']['tempo'] and not row['pilot'],'different clock model')
        initial,_,race,final = row['stages']
        gear = [m[0][1] for m in row['members']]
        start = Counter(gear[p[0]] for p in initial[:row['arms']*row['grid']])
        require(len(start)==row['arms'] and set(start.values())=={row['grid']},'imbalanced initial arms')
        grids.append(row['grid'])
        for j,stage in enumerate((initial,race,final)):
            for v in stage:
                counts[gear[v[0]]][j]+=1
        for w,n in start.items():
            counts[w][3]+=n
    require(grids==detail['ordered']['grids'] and
            sum(v[0] for v in counts.values())==detail['ordered']['measured'], 'combined count')
    return counts


def history(pool,g,idx,record,folders):
    d=record['detail']
    winner=Plan.decode(record['plan'])
    validate(winner,pool.team,pool.catalog,g)
    w=winner.members[0]
    cfg=STAGES[idx]
    require((d['team'],d['gold'],d['phase'],d['n'],d['members'][0]['weapon'])==
            (pool.team.key,g,idx,cfg.verify,w.weapon), 'wrong checkpoint')
    counts=defaultdict(lambda:[0]*6)
    selected=verified=False
    for tag,n,means,se,rate,raw in record['trials']:
        weapon=raw[0][0][1]
        require(weapon in pool.roles[0].weapons and n>0,'unknown trial')
        v=counts[weapon]
        v[0]+=1
        v[1]+=n
        if tag in MARKS:
            v[2+MARKS.index(tag)]+=1
        if tag=='select':
            require(n==cfg.select,'different selection profile')
            v[5]=max(v[5],round(means[0]))
        if raw==record['plan']:
            selected |= tag=='select'
            verified |= tag=='verify' and means[0]==d['mean'] and n==cfg.verify
    require(selected and verified and sum(v[1] for v in counts.values())==d['samples'],
            f'no complete choice trace for {pool.team.key} {g} {idx}')
    joint=exposure(d,pool,g,folders) if idx==3 else {}
    return dict(weapon=w.weapon,rank=w.refine,n=d['n'],dps=d['mean'],at=d['at'],
                calls=dict(counts),joint=dict(joint))


def build(root,through,folders):
    meta=load_latest(root/'manifest.json')
    require(meta['duration']==120 and meta['seedSpace']==SEED_SPACE,'scenario mismatch')
    cat=read_catalog()
    rows={}
    gear={}
    counts=[Counter() for _ in range(through+1)]
    for k in sorted(NICOLE):
        pool=Pool(BY_KEY[k],cat)
        for key in pool.roles[0].weapons:
            gear[key]=[cat['weapons'][key]['name'],weapon_cost(key,cat)]
        team={}
        for g in range(pool.low,pool.high+1):
            stages=[]
            for i in range(through+1):
                r=history(pool,g,i,read_checkpoint(root,k,g,i),folders)
                counts[i][r['weapon']]+=1
                stages.append(r)
            team[str(g)]=stages
        print(k,len(team),flush=True)
        rows[k]=team
    total=sum(map(len,rows.values()))
    require(total==225 and all(sum(c.values())==total for c in counts),'missing price point')
    return dict(version=VERSION,engine=meta['engine'],seedSpace=meta['seedSpace'],
                teams=rows,through=through,gear=gear,total=total,wins=counts)


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--through',type=int,choices=(2,3),default=2)
    p.add_argument('--tune',type=Path)
    p.add_argument('--final',type=Path)
    p.add_argument('--public',type=Path)
    p.add_argument('--sha256')
    p.add_argument('--previous')
    a=p.parse_args()
    if not a.public:
        require(a.through==2 or (a.tune and a.final),'supply both joint search passes')
        doc=build(a.root,a.through,(a.tune,a.final))
        raw=encode([doc])
        require(not a.out.exists() or a.out.read_bytes()==raw,'unexpected archive')
        atomic(a.out,raw)
        print('verified',doc['wins'],len(raw),digest(a.out),flush=True)
        return
    raw=a.out.read_bytes()
    require(a.sha256==sha256(raw).hexdigest(),'source mismatch')
    doc,=load_latest(a.out)
    require(doc['version']==VERSION and doc['engine']==load_latest(a.root/'manifest.json')['engine'] and
            set(doc['teams'])==NICOLE and doc['through']==a.through,'unexpected release')
    dest=a.public/'kirara-120-c1-path.js'
    if dest.exists():
        require(a.previous==digest(dest),'earlier archive changed')
        before,=load_latest(dest)
        require(a.through==3 and before['through']==2 and all(doc['teams'][k][g][:3]==row
                for k,t in before['teams'].items() for g,row in t.items()), 'earlier history mismatch')
    else:
        require(not a.previous,'missing earlier archive')
    atomic(dest,raw)
    dest.chmod(0o644)
    print('installed',dest.name,digest(dest))


if __name__=='__main__':
    main()
