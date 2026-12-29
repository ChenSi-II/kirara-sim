"""Challenge the field with near misses from the last roster elimination.

Choose the contenders before the final tuning sweep. Give both sides the same
budget, start with their own scripts, and try the other side's schedule with
the shared characters' builds. This is search evidence, never holdout data.
"""
import argparse
import csv
from pathlib import Path
import random

from ..live.bench import Bench, stable_seed
from ..live.controls import contrast
from ..live.rules import Plan
from ..model import require
from .batch import digest,pack,location
from .moves import render
from .personal import check_inputs
from .pool import Library, VERSION, read,save,valid_performance
from .propose import transplant,replace
from .qualify import load_points,rankval
from .race import fingerprint
from .refine import leaders


def finalists(results,exclude=()):
    best={}
    for (key,g),file in sorted(results.items()):
        if key in exclude:
            continue
        f=leaders(file)[0]
        if not f['stable']:
            continue
        token=(key.split('-')[0],g)
        if token not in best or rankval(f)>best[token][0]:
            best[token]=(rankval(f),key,file)
    return best


def pairs(reference,older,ratio):
    incumbents=finalists(reference)
    others=finalists(older,{key for key,_ in reference})
    for token,entry in sorted(others.items()):
        if token in incumbents and entry[0]>=incumbents[token][0]*ratio:
            yield token,incumbents[token][2],entry[2]


def prepare(lib,reference,older,ratio=.95):
    result=dict(teams={},jobs=[],pairs=[],threshold=ratio)
    for (driver,g),a,b in pairs(reference,older,ratio):
        rows=[read(a),read(b)]
        keys=[v['key'] for v in rows]
        result['pairs'].append([driver,g,*keys])
        for row,peer in (rows,rows[::-1]):
            pool=lib.party(tuple(row['names']))
            key=pool.team.key
            require(key==row['key'] and pool.team.names[0]==driver,'team mismatch')
            result['teams'][key]=dict(names=pool.team.names,low=pool.low,high=pool.high)
            rng=random.Random(stable_seed(VERSION,'rematch',key,g))
            seeds={}
            def offer(p):
                pool.check(p,g)
                seeds.setdefault(fingerprint(render(pool,p,1)),p)
            first=Plan.decode(row['finalists'][0]['plan'])
            require(fingerprint(render(pool,first,1))==row['finalists'][0]['id'],'old input changed')
            offer(first)
            for index,f in enumerate(peer['finalists']):
                other=Plan.decode(f['plan'])
                q=transplant(pool,peer['names'],other,g)
                offer(q)
                offer(first._replace(rotation=q.rotation))
                offer(q._replace(rotation=first.rotation))
                if index==0:
                    protect=len(seeds)
                offer(transplant(pool,peer['names'],other,g,rng))
                # Let the new support take the dropped member's position
                # with each of its own rotations instead of just the default.
                for i,name in enumerate(pool.team.names[1:],1):
                    if name not in peer['names']:
                        for j in range(pool.dims[i+1]):
                            offer(replace(q,i+1,j))
            for f in row['finalists'][1:]:
                offer(Plan.decode(f['plan']))
            result['jobs'].append(pack(dict(key=key,gold=g,names=pool.team.names,
                                         seeds=list(seeds.values()),retain=True,protect=protect)))
    return result


def matched(lib,source,results,binary,n,out):
    meta=read(results/'manifest.json')
    require(meta['source']==digest(source) and meta['engine']==digest(binary),'rematch sources changed')
    request=read(source)
    require(len(request['jobs'])==len(load_points([results])),'rematch incomplete')
    out.mkdir(parents=True,exist_ok=True)
    bench=Bench(binary)
    data=[]
    try:
        for driver,g,key,challenger in request['pairs']:
            seed=stable_seed(VERSION,'rematch-check',driver,g)
            def run(k):
                pool=lib.party(tuple(request['teams'][k]['names']))
                f=leaders(location(results,k,g))[0]
                p=Plan.decode(f['plan'])
                pool.check(p,g)
                s=render(pool,p,n)
                require(fingerprint(s)==f['id'] and f['stable'],'unsafe rematch candidate')
                raw=bench.run(s,n,seed,'',True,per_member=True)
                require(valid_performance(raw),'inactive rematch')
                (out/f'{k}-{g}.gcsim').write_text(s,encoding='utf8')
                return raw,'/'.join(lib.chars[k]['name'] for k in pool.team.names)
            x,names=run(key)
            y,opponent=run(challenger)
            c=contrast(x['values'],y['values'])
            m=contrast(x['members'][0]['dpsValues'],y['members'][0]['dpsValues'])
            print(driver,g,round(x['mean']),round(y['mean']),round(c['delta']),round(c['half']),
                  'promote' if c['delta']>0 else 'stay',flush=True)
            data.append([driver,g,key,challenger,names,opponent,n,seed,
                         round(x['mean'],3),c['mean'],c['delta'],c['half'],m['delta'],m['half']])
    finally:
        bench.close()
    with (out/'rematch.csv').open('w',encoding='utf-8-sig',newline='') as out_file:
        writer=csv.writer(out_file)
        writer.writerow(['主 C 代码','实投','留队标识','挑战标识','留队','挑战队','每队场次','种子',
                         '留队 DPS','挑战 DPS','挑战减留队','配对 95% 半宽','个人差值','个人 95% 半宽'])
        writer.writerows(data)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--out',type=Path,required=True)
    op=ap.add_subparsers(dest='command',required=True)
    stage=op.add_parser('prepare')
    stage.add_argument('reference',type=Path)
    stage.add_argument('older',type=Path)
    stage.add_argument('--ratio',type=float,default=.95)
    test=op.add_parser('compare')
    test.add_argument('source',type=Path)
    test.add_argument('results',type=Path)
    test.add_argument('--binary',type=Path,required=True)
    test.add_argument('--n',type=int,default=512)
    args=ap.parse_args()
    lib=Library(args.catalog)
    if args.command=='prepare':
        check_inputs([args.reference,args.older],args.catalog)
        data=prepare(lib,load_points([args.reference]),load_points([args.older]),args.ratio)
        save(args.out,data)
        print(len(data['pairs']),'pairs,',len(data['jobs']),'entries',digest(args.out))
    else:
        require(2<=args.n<=10000,'invalid comparison size')
        check_inputs([args.results],args.catalog)
        matched(lib,args.source,args.results,args.binary,args.n,args.out)


if __name__=='__main__':
    main()
