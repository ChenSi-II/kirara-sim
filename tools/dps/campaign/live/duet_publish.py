"""Cross-check and publish a versioned holdout study, without touching scores."""
import argparse
import hashlib
import math
from pathlib import Path
from statistics import fmean, median

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .engine import SEED_SPACE
from .network import NICOLE
from .ranker import holdout
from .roster import BY_KEY
from .run import atomic, load_latest

PAIRS = dict(network_old=(1,0), evolution_old=(3,0), random_old=(2,0),
             network_random=(1,2), network_evolution=(1,3), evolution_random=(3,2))


def outcome(pair, scores, first, second):
    a, b = scores[first], scores[second]
    require(abs(pair['mean']-a)<.001 and abs(pair['delta']-(a-b))<.002 and
            abs(pair['ratio']-(a/b-1))<(.001*(1+a/b)/b+1e-7) and
            math.isfinite(pair['half']) and pair['half']>=0, 'invalid individual comparison')


def summary(data, pairs):
    rows = list(pairs)
    better = sum(p['delta']>p['half'] for p in rows)
    worse = sum(p['delta']<-p['half'] for p in rows)
    rates = [p['ratio'] for p in rows]
    require(rows and (data['n'],data['up'],data['down'],data['uncertain'])==
            (len(rows),better,worse,len(rows)-better-worse) and
            abs(data['median']-median(rates))<1e-7 and abs(data['mean']-fmean(rates))<1e-7,
            'inconsistent comparison totals')


def check(data, meta, teams, kind):
    require(teams and teams<=NICOLE and meta['engine']==data['engine'] and
            data['seedSpace']==meta['seedSpace']==SEED_SPACE and meta['duration']==120 and
            data.get('replay',0)>=3, 'incompatible holdout experiment')
    catalog = read_catalog()
    expected = {}
    for k in teams:
        pool = Pool(BY_KEY[k], catalog)
        expected[k] = [g for g in range(pool.low,pool.high+1) if holdout(pool,g)]
    if kind=='duet':
        require((data['version'],data['candidates'],data['width'],data['n'],data['gens'],
                 data['select'],data['pilot'],data['keep'])==
                ('charge-test-1',4096,96,256,8,32,2,3) and set(data['teams'])==teams,
                'different network trial')
        groups = []
        count = 0
        for k,t in data['teams'].items():
            require(t['held']==expected[k] and t['trained']>0 and len(t['model'])==64,
                    'incorrect held-out set')
            count += t['samples']
            seen = {(r['gold'],r['j']) for r in t['groups']}
            require(len(t['groups'])==len(seen) and {g for g,_ in seen}==set(t['held']) and
                    all([j for j in range(3) if (g,j) in seen]==list(range(sum(v==g for v,j in seen)))
                        for g in t['held']), 'missing parent')
            for row in t['groups']:
                scores = row['scores']
                require(len(scores)==len(row['stats'])==4 and min(scores)>0, 'empty arm')
                for name,(i,j) in PAIRS.items():
                    outcome(row['pairs'][name],scores,i,j)
            for name in PAIRS:
                summary(t['pairs'][name],(row['pairs'][name] for row in t['groups']))
            groups.extend(t['groups'])
        for name in PAIRS:
            summary(data['pairs'][name],(row['pairs'][name] for row in groups))
        require(data['counts']==dict(samples=count,groups=len(groups),budgets=sum(map(len,expected.values()))),
                'incorrect sample count')
    else:
        points = data['points']
        depth = data['counts'][-1]
        require(kind=='curve' and (data['version'],data['promote'],data['race'],data['keep'],
                data['select'],data['verify'])==('charge-curve-1',40,12,6,48,256) and
                data['counts']==[max(256,depth//10),depth//4,depth//2,depth*3//4,depth] and
                sorted((r['team'],r['gold']) for r in points)==sorted((k,g) for k in teams for g in expected[k]) and
                data['samples']==sum(p['samples'] for p in points), 'different depth experiment')
        for name,n in [('pairs',5),('deeper',4)]:
            require(len(data[name])==n,'missing depth')
            for i in range(n):
                for r in points:
                    require(len(r[name])==n and len(r['scores'])==6 and min(r['scores'])>0,'empty depth')
                    a,b = (i+1,0) if name=='pairs' else (5,i+1)
                    outcome(r[name][i],r['scores'],a,b)
                summary(data[name][i],(r[name][i] for r in points))
    return expected


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind', choices=('duet','curve'))
    p.add_argument('file', type=Path)
    p.add_argument('--teams', required=True)
    p.add_argument('--sha256', required=True)
    p.add_argument('--previous')
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--public', type=Path)
    args = p.parse_args()
    require(digest(args.file)==args.sha256, 'report changed')
    data, = load_latest(args.file)
    keys = set(args.teams.split(','))
    expected = check(data,load_latest(args.root/'manifest.json'),keys,args.kind)
    print('validated',len(keys),sum(map(len,expected.values())),args.sha256)
    if args.public is None:
        return
    dest = args.public/f'kirara-120-c1-{args.kind}.js'
    if dest.exists():
        require(args.previous and digest(dest)==args.previous, 'unexpected existing study')
        prev, = load_latest(dest)
        if args.kind=='duet':
            require(all(data['teams'].get(k)==t for k,t in prev['teams'].items()),'earlier results changed')
        else:
            require(prev['counts']==data['counts'] and all(r in data['points'] for r in prev['points']),
                    'earlier depth results changed')
    else:
        require(not args.previous, 'missing existing study')
    raw = args.file.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==args.sha256, 'report changed during checks')
    atomic(dest,raw)
    dest.chmod(0o644)
    require(digest(dest)==args.sha256, 'publish mismatch')
    print('installed',dest.name,len(raw),digest(dest))


if __name__=='__main__':
    main()
