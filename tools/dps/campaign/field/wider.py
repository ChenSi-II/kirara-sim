"""Reopen roster selection using transferred rotations and the 7.3.52 changes.

A legacy result is a source of legal scripts only. Decide on the current
simulator. Distinguish nearest-neighbor, two-member Rite and unassisted picks.
"""
import argparse
from collections import Counter,defaultdict
from itertools import combinations,product
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import digest,extract,pack,parse_levels
from .directed import attack_ids,play
from .edition import LIYUE,MAIN,rite
from .moves import render
from .pool import DRIVERS, Library, VERSION,read,save
from .propose import replace,transplant
from .qualify import rankval,load_points,seeds_for
from .race import fingerprint
from .refine import leaders

PREVIEW='7.3.52'
TIERS=('low','4','12','full')
COMMON=('odette','anastasya','diona','alyosha','mitya','danica','yumemizukimizuki',
        'faruzan','sucrose','valeriy','prune','vodyanitsa','bennett','fischl','qiqi')
BONUS={
    'wriothesley':('shenhe','chongyun','furina','escoffier','qingping','pingmo','mavuika','xiangling','emilie',
                   'xilonen','xianyun','yelan','zhongli','durin'),
    'cyno':('keqing','zhongli','chongyun','xianyun','pingmo','columbina','nahida','ineffa',
            'lauma','fischl','chevreuse','iansan','baizhu','furina','yelan'),
    'odette':('zhongli','shenhe','chongyun','pingmo','ganyu','qingping','escoffier','kamisatoayaka'),
    'sandrone':('zhongli','shenhe','chongyun','pingmo','ganyu','qingping','escoffier','keqing'),
    'vesna':('xianyun','zhongli','shenhe','chongyun','pingmo','ganyu','venti','furina'),
    'mitya':('keqing','chongyun','ganyu','shenhe','zhongli','pingmo','qingping','iansan'),
    'anastasya':('zhongli','keqing','shenhe','chongyun','pingmo','ganyu','qingping','yelan')}


def compatible(previous,catalog):
    """Allow the same weapon identity to acquire its official display name."""
    prev,new=read(previous),read(catalog)
    old=prev['catalog']['weapons']['jiegui']
    current=new['catalog']['weapons']['jiegui']
    require(old['id']==current['id']==13519,'different weapon identity')
    old['name']=current['name']
    require(prev==new,'build or action definitions changed during migration')


def bases(lib,original,stage):
    active=read(original)['teams']
    prior=load_points([stage])
    indexed=defaultdict(list)
    for (key,g),path in sorted(prior.items()):
        if key not in active:
            continue
        k=active[key]['names'][0]
        for f in leaders(path)[:2]:
            if f['stable']:
                indexed[k,g].append((rankval(f),key,f))
    for k,g in indexed:
        indexed[k,g].sort(key=lambda t:(t[0],t[1]),reverse=True)
    return active,indexed


def near(lib,k,active,old,limit):
    # Reconstruct families around 1/4/12-gold winners. Also test a Qixuan
    # pair with just one existing ally: a one-member edit cannot reach it.
    existing={tuple(t['names']) for t in active.values()}
    table=defaultdict(set)
    def add(group,allies):
        names=(k,*sorted(allies))
        if len(names)==len(set(names))==4 and names not in existing:
            table[group].add(names)
    anchors=[]
    for g in (1,4,12,24,48):
        for _,key,_ in old[k,g][:4]:
            team=active[key]['names']
            for n in team[1:]:
                if n not in anchors:
                    anchors.append(n)
            for duo in combinations(team[1:],2):
                for other in lib.keys:
                    add('neighbor',(*duo,other))
    for duo in combinations(LIYUE,2):
        if rite(duo):
            for name in dict.fromkeys([*anchors,*COMMON]):
                add('rite',(*duo,name))
    for triple in combinations(dict.fromkeys([*COMMON,*BONUS[k]]),3):
        if len(set(triple).intersection(BONUS[k]))>=2:
            add('changes',triple)
        elif not set(triple).intersection(LIYUE):
            add('supports',triple)
    rng=random.Random(stable_seed(VERSION,'wide',k))
    groups={}
    for group,rows in table.items():
        groups[group]=sorted(rows)
        rng.shuffle(groups[group])
    result={}
    # Cover each pairing with an appropriate anchor before any sampling.
    for duo in combinations(LIYUE,2):
        if rite(duo):
            for n in ('odette','anastasya','alyosha'):
                names=(k,*sorted((*duo,n)))
                if names in table['rite']:
                    result[names]='rite'
    for pair in combinations(anchors[:9],2):
        for n in dict.fromkeys([*COMMON,*BONUS[k]]):
            names=(k,*sorted((*pair,n)))
            if names in table['neighbor']:
                result.setdefault(names,'neighbor')
        if len(result)>=limit//2:
            break
    while len(result)<limit and any(groups.values()):
        for key in ('rite','neighbor','changes','supports','changes','neighbor','rite','neighbor'):
            while groups[key]:
                names=groups[key].pop()
                if names not in result:
                    result[names]=key
                    break
            if len(result)>=limit:
                break
    return result


def opening(pool,g,i):
    k=pool.team.names[0]
    seq=tuple(pool.team.names[j] for j in sorted((1,2,3),key=lambda j:-(pool.lib.chars[pool.team.names[j]]['window'] or 13)))
    ids=attack_ids(k)
    base=pool.preset(g,('carry','even','allies','weapon')[i%4])
    return play(pool,base,seq,ids[i%len(ids)],i%4,41 if k=='mitya' else 0,13 if k=='mitya' else 0)


def offered(pool,g,active,old,more=0):
    k=pool.team.names[0]
    result={}
    def offer(p):
        pool.check(p,g)
        result.setdefault(fingerprint(render(pool,p,1)),p)
    group=old[k,g]
    source=sorted(group,key=lambda item:-len(set(active[item[1]]['names']).intersection(pool.team.names)))
    p0=opening(pool,g,0)
    for j in range(3+more):
        if j<len(group):
            for score,key,f in (group[j],source[j]):
                donor=active[key]['names']
                v=transplant(pool,donor,Plan.decode(f['plan']),g)
                offer(v)
                offer(v._replace(rotation=(p0.rotation[0],v.rotation[1],*p0.rotation[2:5],*v.rotation[5:])))
        offer(opening(pool,g,j))
    for i,name in enumerate(pool.team.names[1:],1):
        if name in ('shenhe','zhongli','ganyu','xianyun','yelan'):
            wanted={'shenhe':'hold-Q','zhongli':'hold','ganyu':'QE','yelan':'Q','xianyun':'EEE-plunge'}[name]
            code=next((j for j,t in enumerate(pool.moves[name]) if t[0]==wanted),None)
            if code is not None:
                offer(replace(next(iter(result.values())),i+1,code))
    return list(result.values())


def build(lib,original,stage,limit):
    active,old=bases(lib,original,stage)
    data={}
    jobs=[]
    for k in MAIN:
        rosters=near(lib,k,active,old,limit)
        print(k,len(rosters),Counter(rosters.values()),flush=True)
        for names,kind in sorted(rosters.items()):
            pool=lib.party(names)
            t=data[pool.team.key]=dict(names=names,low=pool.low,high=pool.high,kind=kind)
            for g in parse_levels(t,TIERS):
                plans=offered(pool,g,active,old)[:16]
                jobs.append(pack(dict(names=names,key=pool.team.key,gold=g,seeds=plans,protect=1)))
    return dict(teams=data,jobs=jobs,origin=digest(stage/'manifest.json'),preview=PREVIEW)


def scored(teams,points):
    table=defaultdict(dict)
    for (key,g),path in sorted(points.items()):
        if key not in teams:
            continue
        t=teams[key]
        f=leaders(path)
        best=next((v for v in f if v['stable']),None)
        if not best:
            continue
        for mode in [str(g)]+(['low'] if g==t['low'] else [])+(['full'] if g==t['high'] else []):
            table[t['names'][0],mode][key]=(rankval(best),max(rankval(v,True) for v in f if v['stable']))
    return table


def choose(teams,points,limits,drivers=MAIN,*,rite_priority=True):
    table=scored(teams,points)
    result={}
    for k in drivers:
        def select(mode,count,fn,m=0):
            count=min(count,n-(len(result)-initial))
            if count<=0:
                return
            rows=table.get((k,mode),{})
            ordered=sorted(rows,key=lambda key:(rows[key][m],key),reverse=True)
            take=0
            for key in ordered:
                if key not in result and fn(teams[key]):
                    result[key]=teams[key]
                    take+=1
                    if take>=count:
                        break
        any_team=lambda t:True
        has_pair=lambda t:rite(t['names'])
        n=limits
        initial=len(result)
        if n>=8:
            for tier in range(1,5):
                select('low',max(1,n//13),lambda t:t['low']==tier)
            select('4',n//6,any_team)
            select('4',n//9,any_team,1)
            select('12',n//9,any_team)
            select('full',n//9,any_team)
            if rite_priority:
                for mode in ('4','12','full'):
                    select(mode,max(1,n//11),has_pair)
        else:
            select('4',1,any_team)
            if rite_priority:
                select('4',1,has_pair)
            if n>=3:
                select('12',1,any_team)
            if n>=4:
                select('full',1,any_team)
        for mode in ('4','12','full','low'):
            gap=n-(len(result)-initial)
            if gap>0:
                select(mode,gap,any_team)
        require(len(result)-initial==n,'candidate quota for '+k)
    return result


def refine(lib,teams,points,original,stage,levels):
    active,old=bases(lib,original,stage)
    jobs=[]
    for key,t in teams.items():
        pool=lib.party(tuple(t['names']))
        files={g:f for (name,g),f in points.items() if name==key}
        for g in parse_levels(t,levels):
            seeds=seeds_for(pool,g,files,limit=8)
            seeds.extend(offered(pool,g,active,old,3))
            plans={}
            for p in seeds:
                pool.check(p,g)
                plans.setdefault(fingerprint(render(pool,p,1)),p)
            jobs.append(pack(dict(names=t['names'],key=key,gold=g,seeds=list(plans.values()),protect=2)))
    return dict(teams=teams,jobs=jobs,preview=PREVIEW)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--legacy-catalog',type=Path,required=True)
    ap.add_argument('--original',type=Path,required=True)
    ap.add_argument('--stage',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--source',type=Path)
    ap.add_argument('--results',type=Path)
    ap.add_argument('--limit',type=int,default=700)
    ap.add_argument('--levels',type=lambda v:v.split(','),default=TIERS)
    ap.add_argument('--combine',type=Path)
    args=ap.parse_args()
    compatible(args.legacy_catalog,args.catalog)
    require(digest(args.legacy_catalog)==read(args.stage/'manifest.json')['catalog'],'legacy input mismatch')
    lib=Library(args.catalog)
    require(DRIVERS==MAIN,'wrong group')
    if args.source:
        manifest=read(args.results/'manifest.json')
        require(manifest['source']==digest(args.source) and manifest['catalog']==digest(args.catalog)
                and manifest['preview']==PREVIEW,'wrong search stage')
        teams=read(args.source)['teams']
        points=load_points([args.results])
        elected=choose(teams,points,args.limit)
        data=refine(lib,elected,points,args.original,args.stage,args.levels)
    else:
        data=build(lib,args.original,args.stage,args.limit)
    if args.combine:
        base=read(args.original)['teams']
        require(not set(base).intersection(data['teams']),'already a finalist')
        save(args.combine,dict(teams={**base,**data['teams']}))
    save(args.out,data)
    print('teams',len(data['teams']),'prices',len(data['jobs']),'warm',max(len(extract(j)) for j in data['jobs']),
          'with rite',sum(rite(q['names']) for q in data['teams'].values()),flush=True)


if __name__=='__main__':
    main()
