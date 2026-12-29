"""Directed search for 7.3.52 Liyue on-field teams.

Cover the Rite cores, all Liyue-only quadruples, reference parties and
nearby non-Rite controls. The budget is not spent on single-build trials of
unrelated triples. Each elected party has to compete again at every price.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations,product
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.roster import TEAMS
from ..live.rules import Plan
from ..model import require
from .batch import digest,pack,parse_levels
from .edition import LIYUE, QIXUAN, rite
from .moves import ORDERS, render
from .pool import DRIVERS,VERSION,Library,read,save
from .propose import replace,transplant
from .qualify import load_points,rankval,seeds_for
from .race import fingerprint
from .refine import leaders
from .wider import TIERS,scored

ALLIES={
 'kamisatoayaka':'shenhe chongyun pingmo qingping ganyu escoffier furina yelan xilonen kaedeharakazuha mona rosaria diona odette anastasya zhongli',
 'danica':'mitya anastasya valeriy odette alyosha shenhe chongyun pingmo qingping zhongli fischl diona sucrose bennett yelan',
 'chongyun':'shenhe qingping pingmo zhongli ganyu xianyun yelan escoffier furina bennett xiangling xilonen sucrose rosaria diona odette anastasya',
 'ganyu':'shenhe pingmo qingping zhongli chongyun escoffier furina bennett xiangling mona nahida dehya xilonen mavuika layla anastasya odette',
 'keqing':'zhongli pingmo qingping xianyun yelan shenhe fischl nahida kirara kujousara chevreuse iansan xiangling bennett alyosha mitya odette anastasya',
 'xiao':'xianyun zhongli pingmo faruzan bennett furina iansan yelan zhongli qingping venti mona jean xilonen sucrose',
 'hutao':'yelan xianyun zhongli pingmo qingping xingqiu furina mona bennett sucrose citlali xilonen kaedeharakazuha albedo chiori',
 'yanfei':'yelan xianyun zhongli pingmo qingping xingqiu furina bennett sucrose mona citlali xilonen nicole kaedeharakazuha fischl',
 'yelan':'zhongli pingmo xingqiu qingping chongyun keqing xianyun hutao furina xilonen kaedeharakazuha mona citlali ganyu escoffier',
 'pingmo':'zhongli yelan xingqiu qingping chongyun keqing shenhe ganyu xianyun bennett furina escoffier xilonen kaedeharakazuha sucrose yunjin',
 'qingping':'shenhe ganyu pingmo chongyun zhongli yelan furina escoffier mona sucrose kaedeharakazuha bennett odette anastasya',
 'shenhe':'chongyun ganyu pingmo qingping zhongli yelan xianyun furina escoffier rosaria bennett xilonen odette anastasya',
 'zhongli':'pingmo chongyun shenhe qingping xianyun yelan keqing gorou yunjin chiori albedo xilonen linnea columbina furina bennett ningguang',
 'xianyun':'xiao zhongli pingmo chongyun keqing qingping faruzan furina bennett iansan jean sucrose venti xilonen yelan'}
HAND={
 'kamisatoayaka':['shenhe chongyun escoffier','shenhe ganyu escoffier','shenhe pingmo chongyun','shenhe qingping pingmo'],
 'danica':['mitya anastasya odette','mitya shenhe pingmo','mitya chongyun shenhe','mitya qingping zhongli'],
 'chongyun':['shenhe pingmo zhongli','shenhe pingmo qingping','shenhe xianyun zhongli','shenhe escoffier pingmo'],
 'shenhe':['chongyun pingmo zhongli','chongyun pingmo qingping','chongyun pingmo escoffier','chongyun ganyu zhongli'],
 'zhongli':['chongyun pingmo shenhe','pingmo yelan qingping','pingmo chiori albedo','pingmo chiori xilonen'],
 'pingmo':['chongyun shenhe zhongli','qingping ganyu shenhe','qingping chongyun zhongli','yelan shenhe zhongli'],
 'yanfei':['nicole pingmo yelan','nicole pingmo sucrose','nicole yelan xingqiu','nicole sucrose xingqiu'],
 'ganyu':['qingping shenhe escoffier','chongyun pingmo shenhe','shenhe pingmo escoffier','zhongli xiangling bennett'],
 'qingping':['ganyu shenhe escoffier','ganyu shenhe pingmo','ganyu shenhe zhongli','chongyun pingmo shenhe'],
 'yelan':['pingmo shenhe chongyun','pingmo shenhe zhongli','pingmo ganyu shenhe'],
 'hutao':['pingmo yelan zhongli','xianyun yelan furina','pingmo xianyun yelan'],
 'xiao':['pingmo zhongli xianyun','xianyun zhongli faruzan','xianyun pingmo faruzan'],
 'xianyun':['faruzan pingmo zhongli','faruzan pingmo furina','zhongli pingmo bennett'],
 'keqing':['zhongli fischl nahida','pingmo zhongli qingping','pingmo zhongli yelan','odette anastasya alyosha']}
HAND_PICK={'ganyu':(1,2,3,4,0),'hutao':(0,1,2,4,3),'xiao':(0,1,2,3,4),'yanfei':(0,1,2,3,4),
   'kamisatoayaka':(0,1,2,3,4),'danica':(0,1,2,3,4),
   'keqing':(0,1,2,4,3),'qingping':(0,1,2,3,0),'pingmo':(0,1,2,3,0),'yelan':(0,1,2,3,0),
   'xianyun':(0,1,2,3,0),'zhongli':(0,1,2,3,0),'chongyun':(0,6,91,12,3),'shenhe':(0,6,91,12,3)}


def rosters(lib,k,limit):
    peers=list(dict.fromkeys(ALLIES[k].split()))
    require(not set(peers).difference(lib.keys) and k not in peers,'unknown teammates')
    old=[t.names[1:] for t in TEAMS if t.names[0]==k]
    result={}
    def add(names,family):
        roster=(k,*sorted(names))
        if len(set(roster))!=4 or all(n in lib.free for n in roster):
            return
        result.setdefault(roster,family)
    for names in old:
        add(names,'archive')
    for names in HAND[k]:
        add(names.split(),'manual')
    for trio in combinations([a for a in LIYUE if a!=k],3):
        add(trio,'liyue')
    for combo in combinations(peers[:10],3):
        add(combo,'mechanic')
    # Complete each legal dual core with varied assistants. Stratification
    # prevents all high-cost lineups from being excluded by the larger pools.
    groups=defaultdict(list)
    for trio in combinations(dict.fromkeys([*peers,'sucrose','bennett','diona','fischl','xingqiu',
                                            'xiangling','qiqi','rosaria','chongyun','keqing']),3):
        ids=(k,*trio)
        g=sum(m not in lib.free for m in ids)
        if g:
            groups[g,rite(ids)].append(trio)
    rng=random.Random(stable_seed(VERSION,k,'groups'))
    for key in sorted(groups):
        rng.shuffle(groups[key])
    while len(result)<limit and any(groups.values()):
        for g,active in product((1,2,3,4),(True,True,True,False)):
            options=groups[g,active]
            while options:
                before=len(result)
                add(options.pop(),'pair' if active else 'reference')
                if before<len(result):
                    break
            if len(result)>=limit:
                break
    return result


def setup(pool,g,i,driver=None):
    k=pool.team.names[0]
    driver=HAND_PICK[k][i%5] if driver is None else driver
    p=pool.preset(g,('carry','even','allies','weapon','even')[i%5])
    moves={'shenhe':('Q 接长 E','点 E、Q、长 E','长 E、Q、点 E','hold-Q','EQ'),
           'zhongli':('hold-Q','Q 接长 E','hold','EQ','Q'),
           'ganyu':('EQ','QE 后接霜华矢','E 蓄 Q E 蓄','QE','Q'),
           'xianyun':('E-plunge','EEE-plunge','Q 后三 E 落','E-plunge','E-plunge'),
           'chongyun':('EQ','QE','E','E、Q 后四普','E 后普重接 Q'),
           'yelan':('EQ','E、Q 后补 E','E 后接破局，再 Q E','QE','EQ'),
           'pingmo':('EQ','EQ','E','E、Q 后三普','QE'),
           'qingping':('EQ','E、Q、A 接可用的 E','E','QE','EQ'),
           'odette':('EE','优先 Q 接终奏','duet','EE','双 E（等冷却）')}
    labels=[]
    for n in pool.team.names[1:]:
        options=[move[0] for move in pool.moves[n]]
        key=moves[n][i%5] if n in moves else options[0]
        labels.append(options.index(key))
    positions=list(ORDERS[pool.initial[0]])
    if i%4==1:
        positions.reverse()
    elif i%4==2:
        positions=positions[1:]+positions[:1]
    seq=ORDERS.index(tuple(positions))
    return p._replace(rotation=(seq,driver,*labels,4 if i%5==4 else 0,0,0))


def build(lib,limit):
    entries={}
    jobs=[]
    for k in DRIVERS:
        options=rosters(lib,k,limit)
        print(k,len(options),Counter(options.values()),flush=True)
        for names,family in options.items():
            pool=lib.party(names)
            t=entries[pool.team.key]=dict(names=names,low=pool.low,high=pool.high,kind=family,rite=rite(names))
            for g in parse_levels(t,TIERS):
                plans=[setup(pool,g,j) for j in range(5)]
                for p in plans:
                    pool.check(p,g)
                jobs.append(pack(dict(key=pool.team.key,names=names,gold=g,seeds=plans,protect=1)))
    return dict(teams=entries,jobs=jobs)


def elect(teams,points,n):
    table=scored(teams,points)
    selected={}
    for k in DRIVERS:
        start=len(selected)
        def add(mode,amount,filter_fn=lambda t:True,metric=0):
            rows=table.get((k,mode),{})
            picked=0
            for key in sorted(rows,key=lambda x:(rows[x][metric],x),reverse=True):
                if len(selected)>=start+n or picked>=amount:
                    break
                if key not in selected and filter_fn(teams[key]):
                    selected[key]=dict(teams[key],elected=mode)
                    picked+=1
        add('4',1)
        add('4',1,lambda t:t['rite'])
        add('12',1,lambda t:t['rite'])
        add('full',1,lambda t:t['rite'])
        add('1',1)
        add('4',1,lambda t:t['rite'],1)
        if n>=8:
            for i in (2,3,4):
                add('low',max(1,n//11),lambda t:t['low']==i)
            for mode in ('4','12','full'):
                add(mode,max(1,n//10))
                add(mode,max(1,n//12),lambda t:t['rite'],1)
                add(mode,max(1,n//14),lambda t:t['kind'] in ('manual','archive','liyue'))
            add('4',2,lambda t:not t['rite'])
        for mode in ('4','12','full','low'):
            add(mode,n)
        require(len(selected)==start+n,'too few eligible teams for '+k)
    return selected


def prepare(lib,source,results,limit,levels):
    data=read(source)
    teams=data['teams']
    points=load_points([results])
    elected=elect(teams,points,limit)
    ranked=scored(teams,points)
    jobs=[]
    for key,t in elected.items():
        pool=lib.party(tuple(t['names']))
        files={g:path for (party,g),path in points.items() if key==party}
        k=t['names'][0]
        for g in parse_levels(t,levels):
            offer={}
            def add(p):
                pool.check(p,g)
                offer.setdefault(fingerprint(render(pool,p,1)),p)
            for p in seeds_for(pool,g,files,limit=15):
                add(p)
            for i in range(5):
                add(setup(pool,g,i))
            entries=ranked.get((k,str(g)),{})
            for other in sorted(entries,key=lambda k:(entries[k][0],k),reverse=True)[:3]:
                f=leaders(points[other,g])[0]
                parent=transplant(pool,teams[other]['names'],Plan.decode(f['plan']),g)
                add(parent)
                add(replace(next(iter(offer.values())),1,parent.rotation[1]))
            for i in range(6):
                add(replace(next(iter(offer.values())),0,i))
            jobs.append(pack(dict(names=t['names'],key=key,gold=g,seeds=list(offer.values()),protect=2)))
    return dict(teams=elected,jobs=jobs)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--limit',type=int,default=680)
    ap.add_argument('--source',type=Path)
    ap.add_argument('--results',type=Path)
    ap.add_argument('--levels',type=lambda v:v.split(','),default=TIERS)
    args=ap.parse_args()
    require(QIXUAN,'set FIELD_GROUP=liyue')
    lib=Library(args.catalog)
    if args.source:
        manifest=read(args.results/'manifest.json')
        require(manifest['source']==digest(args.source) and manifest['catalog']==digest(args.catalog)
                and manifest['preview']=='7.3.52' and manifest['version']==VERSION,'different run')
        data=prepare(lib,args.source,args.results,args.limit,args.levels)
    else:
        data=build(lib,args.limit)
    counts=Counter(t['names'][0] for t in data['teams'].values())
    save(args.out,data)
    print('teams',len(data['teams']),'prices',len(data['jobs']),'rite',sum(t['rite'] for t in data['teams'].values()),counts)


if __name__=='__main__':
    main()
