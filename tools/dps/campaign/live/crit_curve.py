"""Revisit only inconclusive CR increments; never send these outcomes to search.

Use an unspent diagnostic increment for comparison with the 16-seed probe.
The additional fixed-count exchanges (CD <-> CR) are full legal equipment.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import fmean
import time
import zipfile

from ..model import require,ROLL
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import store
from .engine import Bench,SEED_SPACE,stable_seed
from .export import zip_write
from .network import NICOLE
from .perception import check_profile,compact,offset,profile_run,token
from .perception_pool import source
from .roster import BY_KEY
from .rules import DURATION,Plan,freeze,render,validate,valid_rolls
from .run import encode,load_latest,atomic,public

VERSION='critical-diagnosis-1'
N=2048
STEPS=(0,-1,1,-2,2)


def selected(a):
    with zipfile.ZipFile(a.atlas) as z:
        hashes=json.loads(z.read('hashes.json'))
        tables=[json.loads(z.read(f))[0] for f in hashes]
    require({t['team'] for t in tables}==NICOLE and all(t['phase']==2 and t['engine']==digest(a.binary)
            and t['seedSpace']==SEED_SPACE and t['pairs']==16 for t in tables),'wrong profile release')
    all_rows=[p for t in tables for p in t['points']]
    require(len(all_rows)==225,'missing budget')
    result=[]
    for p in all_rows:
        m=p['actors'][0]
        probe,=[v for v in m['probes'] if v[0]=='increment' and v[1]=='cr']
        require(m['name']=='yanfei' and probe[2]==ROLL['cr'],'wrong target')
        if probe[3]<=probe[4]:
            result.append((p,probe))
    require(len(result)>0,'no unresolved comparisons')
    return sorted(result,key=lambda p:(p[0]['team'],p[0]['gold']))


def variants(pool,p,g,n):
    cfg=render(p,pool.team,DURATION,n)
    yield 'base',cfg
    yield 'extra',offset(cfg,pool.team.names[0],'cr',ROLL['cr'])
    b=p.members[0]
    for step in STEPS[1:]:
        weights=Counter(dict(b.rolls))
        weights.update(cr=step,cd=-step)
        rolls=freeze(weights)
        if not valid_rolls(b.mains,rolls,g):
            continue
        q=p.change(0,rolls=rolls)
        validate(q,pool.team,pool.catalog,g)
        yield str(step),render(q,pool.team,DURATION,n)


def trial(a,bench,pool,seed,code):
    observed=profile_run(a.sensor,code,N,seed,pool.team.goal)
    r=bench.run(code,N,seed,pool.team.goal,True)
    check_profile(observed,r,pool.team)
    lead=observed['profile']['members'][0]
    return dict(at=int(time.time()),config=code,seed=seed,groups=lead['groups'],**compact(r))


def reading(row,base):
    normal=[v for v in row['groups'] if v['source']=='Charge Attack']
    bonus=[v for v in row['groups'] if v['source']=='Blazing Eye (A4)']
    def total(group,key):
        return sum(h[key] for h in group)
    require(total(normal,'hits')==row['hits'] and total(normal,'vapes')==row['success'] and
            abs(total(row['groups'],'damage')/(DURATION*N)-row['members'][0])<.001,'wrong breakdown')
    return dict(**contrast(base['values'],row['values']),personal=row['members'][0],
                hits=row['hits'],vapes=row['success'],eye=total(bonus,'hits'),crits=total(normal,'crits'),
                damage=total(normal,'damage')/(DURATION*N),bonus=total(bonus,'damage')/(DURATION*N),
                over=total(normal,'excess')/total(normal,'critWeight'),
                full=total(normal,'capped'),q=row['bursts'][0],script=token(row['config']))


def main(a):
    cases=selected(a)
    catalog=read_catalog()
    meta=dict(version=VERSION,engine=digest(a.binary),sensor=digest(a.sensor),seedSpace=SEED_SPACE,n=N,
              atlas=digest(a.atlas),phase=2,code=digest(Path(__file__)))
    a.out.mkdir(mode=0o700,parents=True,exist_ok=True)
    setting=a.out/'settings.json'
    if not setting.exists():
        atomic(setting,encode(meta))
    require(load_latest(setting)==meta,'changed experiment')
    points,lines,files=[],[],[]
    bench=Bench(a.binary)
    try:
        for anchor,probe in cases:
            k,g=anchor['team'],anchor['gold']
            pool=Pool(BY_KEY[k],catalog)
            plan,text,prior=source(argparse.Namespace(root=a.root,n=512),pool,g)
            seed=stable_seed(SEED_SPACE,VERSION,k,g)
            require(seed not in (anchor['seed'],anchor['probeSeed'],prior) and token(text)==anchor['script'] and
                    encode(plan.members)==encode(anchor['equipment']),'wrong starting point')
            pairs={}
            for (key,script),(idx,replay) in zip(variants(pool,plan,g,N),variants(pool,plan,g,8)):
                if (a.out/'pause').exists():
                    return
                dest=a.out/(k+'-'+str(g)+'-'+key+'.gz')
                if not dest.exists():
                    store(dest,trial(a,bench,pool,seed,script))
                doc=inflate(dest)
                require(idx==key and doc['config']==script and doc['seed']==seed and len(doc['values'])==N and
                    bench.run(replay,8,seed,pool.team.goal,True)['values']==doc['values'][:8],'failed replay')
                if key=='base':
                    base=doc
                pairs[key]=reading(doc,base)
                lines.append(encode(dict(team=k,gold=g,n=N,key=key,seed=seed,values=doc['values'],
                                         config=script,goal=pool.team.goal,detail=True)))
                files.append(dest)
                print(doc['at'],k,g,key,pairs[key]['delta'],pairs[key]['half'],flush=True)
            points.append(dict(team=k,gold=g,seed=seed,locked=anchor['script'],pairs=pairs,prior=probe[3:5]))
    finally:
        bench.close()
    doc=dict(**meta,points=points,samples=N*len(lines),at=max(int(x.stat().st_mtime) for x in files))
    with zipfile.ZipFile(a.bundle,'x') as z:
        zip_write(z,'crit.json',encode(doc))
        zip_write(z,'replay.jsonl',b'\n'.join(lines)+b'\n')
        for f in files:
            zip_write(z,'trials/'+f.name,f.read_bytes())
    public(a.out/'crit.js',doc)
    print('verified',len(points),doc['samples'],digest(a.out/'crit.js'),digest(a.bundle))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ('root','binary','sensor','atlas','out','bundle'):
        parser.add_argument('--'+k,type=Path,required=True)
    main(parser.parse_args())
