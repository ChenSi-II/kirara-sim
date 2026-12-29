"""Reopen previous teams on the current engine. Never keep an old score."""
import argparse
from collections import Counter,defaultdict
from itertools import islice
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.roster import TEAMS
from ..live.rules import Plan
from ..model import require
from .batch import digest,pack,parse_levels,extract
from .edition import DRIVERS,QIXUAN,VERSION,rite
from .finish import changes
from .moves import render
from .pool import Library,read,save
from .propose import replace,resize,transplant
from .qualify import load_points
from .race import fingerprint
from .refine import leaders
from .wider import compatible


def describe(pool,kind,**extra):
    return dict(names=pool.team.names,low=pool.low,high=pool.high,kind=kind,
                rite=rite(pool.team.names),**extra)


def job(pool,g,plans,protect,**extra):
    ordered={}
    for p in plans:
        pool.check(p,g)
        ordered.setdefault(fingerprint(render(pool,p,1)),p)
    require(0<protect<=len(ordered),'incorrect protected seeds')
    return pack(dict(names=pool.team.names,key=pool.team.key,gold=g,
                     seeds=list(ordered.values()),protect=protect,**extra))


def qixuan_starts(lib,source,levels):
    from .heritage import archive
    from .qixuan import setup,HAND
    from .qixuan_technique import specials
    priors=archive(lib,read(source))
    data={}
    def add(k,names,tag):
        pool=lib.party((k,*sorted(names)))
        data.setdefault(pool.team.key,describe(pool,tag))
    for t in TEAMS:
        if t.names[0] in DRIVERS:
            add(t.names[0],t.names[1:],'archive')
    for k,rows in HAND.items():
        if k not in DRIVERS:
            continue
        for line in rows:
            add(k,line.split(),'manual')
    # Controls to make the original two zero-gold rosters comparable with
    # the new drivers even when their default team is not a screen winner.
    for k,trio in [('qingping','chongyun xingqiu sucrose'),('chongyun','qingping bennett xiangling')]:
        if k in DRIVERS:
            add(k,trio.split(),'manual')
    require(set(key for key,_ in priors)<=set(data),'omitted archive roster')
    jobs=[]
    for key,t in data.items():
        pool=lib.party(t['names'])
        for g in parse_levels(t,levels):
            plans=[]
            rng=random.Random(stable_seed(VERSION,'restore',key,g))
            prior=priors.get((key,g))
            if prior:
                plans.append(prior)
                for ng in (g-1,g+1,4,12,t['high'],t['low']):
                    if (key,ng) in priors:
                        p=priors[key,ng]
                        plans.extend((resize(pool,p,g,rng),prior._replace(rotation=p.rotation)))
            for i in range(5):
                p=setup(pool,g,i)
                plans.append(p)
                if prior:
                    plans.extend([prior._replace(rotation=p.rotation),p._replace(rotation=prior.rotation),
                                  replace(prior,1,p.rotation[1])])
            plans.extend(islice(specials(pool,plans[0],g,rng),20))
            jobs.append(job(pool,g,plans,1,retain=True))
    return dict(teams=data,jobs=jobs,origin=digest(source),preview='7.3.52')


def field_starts(lib,original,roots,levels,legacy,catalog):
    compatible(legacy,catalog)
    rosters=read(original)['teams']
    histories=defaultdict(list)
    metadata=[read(path/'manifest.json') for path in roots]
    require(len({m['engine'] for m in metadata})==1 and
            all(m['catalog']==digest(legacy) and m['version']==VERSION for m in metadata),
            'inconsistent previous engine or rules')
    for root in roots:
        for token,path in load_points([root]).items():
            if token[0] in rosters:
                histories[token].append(path)
    data={}
    jobs=[]
    for key,t in rosters.items():
        pool=lib.party(tuple(t['names']))
        require(pool.team.key==key and (pool.low,pool.high)==(t['low'],t['high']),'changed roster')
        data[key]=describe(pool,'incumbent')
        for g in parse_levels(t,levels):
            seeds={}
            def add(p):
                pool.check(p,g)
                seeds.setdefault(fingerprint(render(pool,p,1)),p)
            files=histories[key,g]
            require(files,'missing historical price')
            founders=[leaders(path)[0] for path in reversed(files)]
            for f in founders:
                p=Plan.decode(f['plan'])
                require(fingerprint(render(pool,p,1))==f['id'],'changed previous script')
                add(p)
                if len(seeds)==1:
                    for proposed in changes(pool,p):
                        add(proposed)
            count=len(seeds)
            for path in reversed(files[-3:]):
                for f in leaders(path)[1:4]:
                    add(Plan.decode(f['plan']))
            front=next(iter(seeds.values()))
            rng=random.Random(stable_seed(VERSION,'restart',key,g))
            for other in (g-1,g+1,g-2,g+2,4,t['high']):
                if (key,other) not in histories:
                    continue
                neighbor=Plan.decode(leaders(histories[key,other][-1])[0]['plan'])
                add(resize(pool,neighbor,g,rng))
                add(front._replace(rotation=neighbor.rotation))
                if abs(other-g)==1:
                    for p in pool.step(neighbor,g,g-other):
                        add(p)
            jobs.append(job(pool,g,list(seeds.values()),count,retain=True))
    return dict(teams=data,jobs=jobs,origin=[digest(r/'manifest.json') for r in roots],
                oldEngine=metadata[0]['engine'],preview='7.3.52')


def survey_openings(pool,g,profile=None):
    """Include the trained probe, its untrained control and fresh runners-up."""
    base=pool.preset(g,'even' if g==4 else 'carry')
    if not profile:
        return [base]
    course=profile[pool.team.names[0]]['4']
    moves=[course['move'],*(v for v,_ in course['rounds'][-1]['top'])]
    # Probe the winning move from the exact survey build at four. Also try
    # transferring those actions to other budgets on their own legal builds.
    return list(dict.fromkeys([replace(base,1,moves[0]),base,*(replace(base,1,v) for v in moves[1:])]))


def scouts(lib,picks,source,levels,exclude=(),trained=None,catalog=None):
    """Challenge the common human choices with complete-roster screen winners."""
    data={}
    jobs=[]
    profile=None
    if trained:
        obj=read(trained)
        require(obj['catalog']==digest(catalog) and obj['version']==VERSION,'incompatible opening data')
        profile=obj['drivers']
        for f in picks:
            for item in read(f)['summary'].values():
                for survey in item.values():
                    meta=survey['meta']
                    require(meta.get('openings')==digest(trained) and meta['engine']==obj['engine']
                            and meta['scheme']=='even','different survey opening')
    omitted={k for f in exclude for k in read(f)['teams']}
    if QIXUAN:
        from .heritage import archive
        from .qixuan import setup
        records=archive(lib,read(source))
        donor={}
        for t in TEAMS:
            if t.names[0] in DRIVERS:
                pool=lib.party((t.names[0],*sorted(t.names[1:])))
                donor[pool.team.key]=pool.team.names
    else:
        records,donor={},{}
        for token,path in load_points([source]).items():
            key,g=token
            row=read(path)
            records[token]=Plan.decode(row['finalists'][0]['plan'])
            donor[key]=row['names']
    for f in picks:
        for key,t in read(f)['teams'].items():
            if key in omitted or key in data:
                continue
            names=tuple(t['names'])
            pool=lib.party(names)
            require(pool.team.key==key,'wrong screened team')
            kin=sorted((other for other,n in donor.items() if n[0]==names[0] and (other,4) in records),
                      key=lambda a:(-len(set(names)&set(donor[a])),a))
            data[key]=describe(pool,'survey')
            for g in parse_levels(t,levels):
                choices=survey_openings(pool,g,profile)
                if QIXUAN:
                    choices.extend(setup(pool,g,i) for i in range(5))
                for other in kin[:5]:
                    p=records.get((other,g),records[other,4])
                    q=transplant(pool,donor[other],p,g)
                    choices.extend((q,replace(choices[0],1,q.rotation[1])))
                jobs.append(job(pool,g,choices,1))
    return dict(teams=data,jobs=jobs,origin=[digest(p) for p in picks],preview='7.3.52',
                openings=digest(trained) if trained else None)


def import_prices(lib,sources,levels):
    """Revalidate and union score-free job lists across roster groups."""
    data={}
    jobs=[]
    wanted=set()
    for path in sources:
        doc=read(path)
        for key,t in doc['teams'].items():
            pool=lib.party(tuple(t['names']))
            require(key==pool.team.key and key not in data and
                    (t['low'],t['high'])==(pool.low,pool.high),'duplicate or wrong input roster')
            data[key]=t
            wanted.update((key,g) for g in parse_levels(t,levels))
        for j in doc['jobs']:
            token=j['key'],j['gold']
            if token not in wanted:
                continue
            wanted.remove(token)
            pool=lib.party(tuple(j['names']))
            require(j['key']==pool.team.key,'wrong imported roster')
            for p in extract(j):
                pool.check(Plan.decode(p),j['gold'])
            jobs.append(j)
    require(not wanted,'requested levels missing')
    return dict(teams=data,jobs=jobs,origin=[digest(p) for p in sources],preview='7.3.52')


def retry_survey(lib,roots,catalog):
    """Reopen only rejected survey inputs, never carry forward a zero."""
    data={}
    jobs={}
    for path in roots:
        meta=read(path/'manifest.json')
        require(meta['catalog']==digest(catalog) and meta['version']==VERSION,'wrong survey data')
        for driver in meta['drivers']:
            for f in sorted((path/driver).glob('*.json.gz')):
                d=read(f)
                if not d['errors']:
                    continue
                for names,*rows in d['rows']:
                    for score,*_,g in rows:
                        if score>0:
                            continue
                        pool=lib.party((driver,*names))
                        data[pool.team.key]=describe(pool,'retry')
                        candidates=[pool.preset(g,mode) for mode in ('even','carry','weapon','allies')]
                        if QIXUAN:
                            from .qixuan import setup
                            candidates.extend(setup(pool,g,i) for i in range(5))
                        jobs[pool.team.key,g]=job(pool,g,candidates,1)
    return dict(teams=data,jobs=list(jobs.values()),
                origin=[digest(p/'manifest.json') for p in roots],preview='7.3.52')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--source',type=Path,required=True)
    ap.add_argument('--legacy',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--roots',type=Path,nargs='+')
    ap.add_argument('--picks',type=Path,nargs='+')
    ap.add_argument('--trained',type=Path,help='include moves from the four-gold training run')
    ap.add_argument('--join',type=Path,nargs='*')
    ap.add_argument('--retry',action='store_true')
    ap.add_argument('--exclude',type=Path,nargs='*',default=[])
    ap.add_argument('--levels',type=lambda s:s.split(','),default=['all'])
    a=ap.parse_args()
    lib=Library(a.catalog)
    if a.retry:
        doc=retry_survey(lib,[a.source,*(a.roots or ())],a.catalog)
    elif a.join is not None:
        doc=import_prices(lib,[a.source,*a.join],a.levels)
    elif a.picks:
        doc=scouts(lib,a.picks,a.source,a.levels,a.exclude,a.trained,a.catalog)
    elif QIXUAN:
        doc=qixuan_starts(lib,a.source,a.levels)
    else:
        doc=field_starts(lib,a.source,a.roots,a.levels,a.legacy,a.catalog)
    save(a.out,doc)
    print(len(doc['teams']),'teams',len(doc['jobs']),'prices',max((len(extract(j)) for j in doc['jobs']),default=0),
          'largest seed',Counter(t['names'][0] for t in doc['teams'].values()),flush=True)


if __name__=='__main__':
    main()
