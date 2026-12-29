"""Start a new search from published plans, without importing their scores.

Reopen a single team, compare an entire driver group, fill in a missing price,
or try new teammates using the closest tested rotations. Never use a public
score to decide whether to promote the new challenger.
"""
import argparse
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from ..live.rules import Plan
from ..model import require
from .batch import digest,extract,pack,parse_levels
from .edition import DRIVERS,NAMES,VERSION,rite,schedule
from .moves import render
from .pool import Library,read,save
from .propose import resize,transplant
from .race import fingerprint


def entry(job,response):
    """Called after the final audit. Discard failures and all measurements."""
    d=response['detail']
    rows=[d,*d['alternatives']]
    ids=[fingerprint(r['script']) for r in rows]
    require(len(ids)==len(set(ids))==len(response['raw']),'duplicate or missing plan')
    personal=[i for i,r in enumerate(rows) if r.get('personalPick')]
    require(len(personal)<=1,'ambiguous personal plan')
    return pack(dict(key=job['key'],names=job['names'],gold=job['gold'],
                     seeds=[r['plan'] for r in response['raw']],ids=ids,
                     personal=personal,protect=1,retain=True))


def archive(teams,jobs,catalog,lock):
    rosters={key:{k:row[k] for k in ('names','low','high','milestones') if k in row}
             for key,row in teams.items()}
    return dict(preview='7.3.52',version=VERSION,teams=rosters,jobs=jobs,
                catalog=catalog,lock=lock)


def index(lib,doc):
    require(doc['preview']=='7.3.52' and doc['version']==VERSION,'check FIELD_GROUP and preview')
    points=defaultdict(dict)
    for j in doc['jobs']:
        key,g=j['key'],j['gold']
        require(tuple(j['names'])==tuple(doc['teams'][key]['names']) and g not in points[key],
                'roster mismatch or duplicate price')
        points[key][g]=j
    for key,t in doc['teams'].items():
        pool=lib.party(tuple(t['names']))
        require(pool.team.key==key and pool.low==t['low'] and pool.high==t['high']
                and sorted(points[key])==schedule(t),'incomplete or mispriced roster '+key)
    return points


def checked(lib,item):
    pool=lib.party(tuple(item['names']))
    plans=[Plan.decode(v) for v in extract(item)]
    require(plans and pool.team.key==item['key'],'missing or mismatched plans')
    for p in plans:
        pool.check(p,item['gold'])
    ids=[fingerprint(render(pool,p,1)) for p in plans]
    require(ids==item['ids'] and len(ids)==len(set(ids)),'changed build or action template')
    return plans


def prepare(lib,doc,*,driver=None,team=None,rosters=(),levels=('4',),objective='team',donors=6):
    points=index(lib,doc)
    names={v['name']:k for k,v in lib.chars.items()}
    names.update({v:k for k,v in NAMES.items()})
    def parse(name):
        key=names.get(name.strip(),name.strip())
        require(key in lib.chars,'unknown character '+key)
        return key
    targets={}
    require(objective in ('team','personal') and 1<=donors<=12,'invalid search settings')
    if rosters:
        require(not (driver or team),'choose either --roster or an existing team')
        for s in rosters:
            lead,*allies=map(parse,s.replace('，',',').split(','))
            pool=lib.party((lead,*sorted(allies)))
            targets[pool.team.key]=dict(names=pool.team.names,low=pool.low,high=pool.high)
    else:
        if driver:
            driver=parse(driver)
            require(driver in DRIVERS,'wrong driver group')
        for key,t in doc['teams'].items():
            if driver and t['names'][0]!=driver:
                continue
            if team and team not in (key,'f'+key.split('-')[-1]):
                continue
            targets[key]=t
    require(targets,'no matching roster')

    @lru_cache(maxsize=256)
    def seeds(key,g):
        record=points[key][g]
        arr=checked(lib,record)
        if objective=='personal' and record['personal']:
            arr.insert(0,arr.pop(record['personal'][0]))
        return arr

    jobs=[]
    active={}
    for key,t in targets.items():
        pool=lib.party(tuple(t['names']))
        eligible=[k for k,r in doc['teams'].items() if r['names'][0]==t['names'][0]]
        require(eligible,'no donors for '+t['names'][0])
        shared={k:len(set(t['names']) & set(doc['teams'][k]['names'])) for k in eligible}
        for g in parse_levels(t,list(levels)):
            def nearest(k):
                return min(points[k],key=lambda v:(abs(v-g),v))
            ranked=sorted(eligible,key=lambda k:(-shared[k],abs(nearest(k)-g),k))
            found={}
            exact=g in points.get(key,{})
            for k in ranked[:donors+int(key in points)]:
                price=nearest(k)
                for p in seeds(k,price):
                    if k!=key:
                        p=transplant(pool,doc['teams'][k]['names'],p,g)
                    elif price!=g:
                        p=resize(pool,p,g)
                    pool.check(p,g)
                    found.setdefault(fingerprint(render(pool,p,1)),p)
                    if len(found)==64:
                        break
                if len(found)==64:
                    break
            if exact:
                require(next(iter(found))==fingerprint(render(pool,seeds(key,g)[0],1)),
                        'failed to protect the original build')
            jobs.append(pack(dict(key=key,names=pool.team.names,gold=g,seeds=list(found.values()),
                                  protect=1,retain=exact,objective=objective)))
            active[key]=dict(names=pool.team.names,low=pool.low,high=pool.high,rite=rite(pool.team.names))
    require(jobs,'no attainable prices')
    return dict(preview='7.3.52',catalog=doc['catalog'],parent=doc['lock'],teams=active,jobs=jobs)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path,help='starts.json.gz in the report')
    parser.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    parser.add_argument('--driver')
    parser.add_argument('--team',help='public team ID')
    parser.add_argument('--roster',action='append',help='driver,ally,ally,ally in Chinese or English keys')
    parser.add_argument('--levels',type=lambda s:s.split(','),default=['4'],help='low,4,12,full or all')
    parser.add_argument('--objective',choices=['team','personal'],default='team')
    parser.add_argument('--donors',type=int,default=6)
    parser.add_argument('--out',type=Path,help='write a new batch, or omit to verify every saved plan')
    args=parser.parse_args()
    lib=Library(args.catalog)
    doc=read(args.source)
    require(doc['catalog']==digest(args.catalog),'wrong catalog')
    if not args.out:
        index(lib,doc)
        count=sum(len(checked(lib,j)) for j in doc['jobs'])
        print('checked',len(doc['teams']),'teams',len(doc['jobs']),'prices',count,'configurations')
        return
    require(args.source.resolve()!=args.out.resolve(),'choose a new output file')
    result=prepare(lib,doc,driver=args.driver,team=args.team,rosters=args.roster,levels=args.levels,
                   objective=args.objective,donors=args.donors)
    save(args.out,result)
    print(len(result['teams']),'teams',len(result['jobs']),'prices',
          sum(j['retain'] for j in result['jobs']),'incumbents retained')


if __name__=='__main__':
    main()
