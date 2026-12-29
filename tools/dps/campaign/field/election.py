"""Nominate, cross-pollinate and re-race new rosters at matched prices.

Input scores are never publication evidence. Survey, directed and archival
origins are recorded independently of the final lineup. Before the complete
per-gold sweep, all selected rosters are challenged on the current engine.
"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import digest,pack,parse_levels,extract
from .edition import DRIVERS,VERSION,GUESTS,LIYUE,QIXUAN,prices,rite,schedule
from .moves import render
from .pool import Library,read,save
from .propose import transplant,replace
from .qualify import load_points,rankval,seeds_for
from .race import fingerprint
from .refine import leaders

ANCHORS=('low','4','8','12','24','full')


def read_scores(lib,pairs,catalog):
    """Use one score per roster-price, with later comparable races prevailing."""
    rosters={}
    paths=defaultdict(dict)
    table=defaultdict(dict)
    engine=None
    sources={}
    for filename,root in pairs:
        meta=read(root/'manifest.json')
        if engine is None:
            engine=meta['engine']
        require(meta['engine']==engine and meta['catalog']==catalog and meta['version']==VERSION
                and meta.get('preview')=='7.3.52' and meta['id'] not in sources
                and digest(filename)==meta['source'],'wrong or repeated input race')
        sources[meta['id']]=digest(root/'manifest.json')
        teams=read(filename)['teams']
        for key,t in teams.items():
            pool=lib.party(tuple(t['names']))
            require(pool.team.key==key and pool.low==t['low'] and pool.high==t['high'],
                    'invalid election roster')
            rosters.setdefault(key,dict(names=t['names'],low=pool.low,high=pool.high,
                    kind=t.get('kind','open'),rite=rite(t['names']),origin=meta['id']))
        for (key,g),path in load_points([root]).items():
            f=leaders(path)
            require(key in teams and teams[key]['low']<=g<=teams[key]['high'],'unlisted price')
            paths[key][g]=path
            t=rosters[key]
            viable=[v for v in f if v['stable']]
            for mode in [str(g)]+(['low'] if g==t['low'] else [])+(['full'] if g==t['high'] else []):
                group=table[t['names'][0],mode]
                if not viable:
                    group.pop(key,None)
                else:
                    group[key]=(rankval(viable[0]),max(rankval(v,True) for v in viable),g)
    return rosters,paths,table,sources


def substitutions(teams,scores):
    """Offer one useful replacement for each ally on the top four-gold team.

    Compare exactly one slot where possible. If the best direct replacement
    trails the best complete refit by over 10%, also consider the refit.
    """
    ranked=sorted(scores,key=lambda key:(scores[key][0],key),reverse=True)
    if not ranked:
        return
    core=set(teams[ranked[0]]['names'][1:])
    for ally in sorted(core):
        others=[key for key in ranked if ally not in teams[key]['names']]
        if not others:
            continue
        one=next((key for key in others if core-{ally}<=set(teams[key]['names'])),None)
        if one:
            yield one,'replace:'+ally
        if not one or scores[one][0]<.9*scores[others[0]][0]:
            yield others[0],'omit:'+ally


def elect(teams,table,base,more,guest=None):
    """Keep actual winners at benchmark prices and both spending extremes.

    The remaining slots target credible alternatives in different brackets,
    including at least one pair with compatible traits and one comparison
    without them where there is room.
    """
    require(set(base)<=teams.keys(),'missing retained lineup')
    elected={k:dict(teams[k],reason='base') for k in sorted(base)}
    for k in DRIVERS:
        n=guest if guest is not None and k in GUESTS else more
        first=len(elected)
        legal=prices(k)
        covered=set()
        def add(key,reason):
            if key not in elected:
                elected[key]=dict(teams[key],reason=reason)
            t=elected[key]
            covered.update(range(t['low'],t['high']+1))
        for key,t in list(elected.items()):
            if t['names'][0]==k:
                add(key,'base')
        def ordered(mode,metric,fn):
            scores=table[k,mode]
            return sorted((key for key in scores if fn(teams[key])),
                     key=lambda a:(scores[a][metric],a),reverse=True)
        def take(mode,count=1,fn=lambda t:True,metric=0,*,absolute=False,required=False):
            rows=ordered(mode,metric,fn)
            if absolute:
                rows=rows[:count]
            for key in rows:
                if not required and (len(elected)>=first+n or count<=0):
                    break
                if key not in elected:
                    add(key,('own:' if metric else 'team:')+mode)
                    count-=1
                if count==0:
                    break
        for g in (legal.start,legal.stop-1):
            take(str(g),absolute=True,required=True)
            require(g in covered,f'{k} cannot cover {g} gold')
        for mode,metric in [('4',0),('4',1),('12',0),('full',0)]:
            take(mode,metric=metric,absolute=True)
        # Preserve a Rite control even if 8, 12 and 24 each have a
        # different top team. A choice here never changes a team's score.
        for block in (True,False):
            if not any(t['rite']==block and t['names'][0]==k for t in elected.values()):
                take('4',fn=lambda t:t['rite']==block)
        for mode,metric in [('8',0),('24',0),('12',1),('full',1),('1',0),('2',0),('3',0)]:
            take(mode,metric=metric,absolute=True)
        if n>=18:
            # Use the broad checkpoint cut to keep close runners-up and
            # attainable substitutions. The later per-gold cut stays open.
            take('4',3,absolute=True)
            take('4',2,metric=1,absolute=True)
            take('12',2,absolute=True)
            if legal.start==0:
                take('0',3,absolute=True)
            if QIXUAN:
                take('4',fn=lambda t:all(a in LIYUE for a in t['names'][1:]),absolute=True)
            for key,reason in substitutions(teams,table[k,'4']):
                if len(elected)<first+n and key not in elected:
                    add(key,reason)
        if n>=8:
            for tier in range(legal.start,5):
                take('low',max(1,n//22),lambda t:t['low']==tier)
            for mode in ('4','12','full'):
                take(mode,max(1,n//13))
                take(mode,max(1,n//18),lambda t:t['rite'])
                take(mode,max(1,n//20),metric=1)
        # Compare relative placement across several prices. Mild penalties
        # on recurring allies keep the last few slots useful as controls.
        weights=defaultdict(float)
        for mode,mult in [('low',1),('4',4),('8',1),('12',2),('24',1),('full',2)]:
            for metric,scale in ((0,1),(1,.54)):
                rows=ordered(mode,metric,lambda _:True)
                if rows:
                    best=max(1,table[k,mode][rows[0]][metric])
                    for j,key in enumerate(rows):
                        rel=table[k,mode][key][metric]/best
                        weights[key]+=scale*mult*rel**3/(1+.14*j)
        used=Counter(a for t in elected.values() if t['names'][0]==k for a in t['names'][1:])
        while len(elected)<first+n:
            def rate(key):
                overlap=sum(used[n] for n in teams[key]['names'][1:])
                return (weights[key]/(1+.045*overlap),key)
            best=max((key for key in weights if key not in elected),key=rate,default=None)
            require(best is not None,'not enough new rosters for '+k)
            add(best,'balanced')
            used.update(teams[best]['names'][1:])
        require(set(legal)==covered,'incorrect spending range')
        if n>=8:
            for block in (True,False):
                if ordered('4',0,lambda t:t['rite']==block):
                    require(any(t['rite']==block and t['names'][0]==k for t in elected.values()),
                            'missing Rite comparison for '+k)
    return elected


def anchors(lib,chosen,teams,paths,table,levels=ANCHORS):
    """Challenge new rosters with the best team and personal scripts.

    The driver and shared allies retain their own actions and investments.
    Unshared players receive their own gear. Never average distinct builds.
    """
    for key,t in sorted(chosen.items()):
        names=tuple(t['names'])
        k=names[0]
        pool=lib.party(names)
        for g in parse_levels(t,levels):
            candidates={}
            def offer(p):
                pool.check(p,g)
                candidates.setdefault(fingerprint(render(pool,p,1)),p)
            for p in seeds_for(pool,g,paths[key],limit=16):
                offer(p)
            front=next(iter(candidates.values()),pool.preset(g))
            offer(front)
            entries=table[k,str(g)]
            others=[x for x in entries if x!=key]
            ranks=[]
            for metric in (0,1):
                ranks+=sorted(others,key=lambda x:(entries[x][metric],x),reverse=True)[:3]
            ranks+=sorted(others,key=lambda x:(len(set(names)&set(teams[x]['names'])),
                                    entries[x][0],x),reverse=True)[:3]
            for donor in dict.fromkeys(ranks):
                fs=[v for v in leaders(paths[donor][g]) if v['stable']]
                for row in (fs[0],max(fs,key=lambda f:rankval(f,True))):
                    base=Plan.decode(row['plan'])
                    other=transplant(pool,teams[donor]['names'],base,g)
                    offer(other)
                    offer(replace(front,1,other.rotation[1]))
                    offer(front._replace(rotation=other.rotation))
                    offer(other._replace(rotation=front.rotation))
            if QIXUAN:
                from .qixuan import setup
                from .qixuan_technique import specials
                from itertools import islice
                for i in range(5):
                    p=setup(pool,g,i)
                    offer(p)
                    offer(front._replace(rotation=p.rotation))
                rng=random.Random(stable_seed('specials',VERSION,key,g))
                for p in islice(specials(pool,front,g,rng),18):
                    offer(p)
            else:
                from .wider import opening
                for i in range(4):
                    p=opening(pool,g,i)
                    offer(p)
                    offer(front._replace(rotation=p.rotation))
            for i in range(6):
                offer(replace(front,0,i))
            yield pack(dict(key=key,names=names,gold=g,seeds=list(candidates.values()),
                            protect=1,retain=True))


def include_reserves(chosen,teams,paths):
    """The finalist cut changes depth only. Keep the other anchor teams."""
    require(chosen and chosen.keys()<=teams.keys(),'unexpected finalists')
    planned=chosen.copy()
    for key in sorted(teams.keys()-chosen.keys()):
        t=dict(teams[key],milestones=True,reason='milestones')
        require(set(schedule(t))<=paths[key].keys(),'missing checkpoint for '+key)
        planned[key]=t
    return planned


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pool',action='append',nargs=2,type=Path,required=True,metavar=('LIST','RUN'))
    ap.add_argument('--base',nargs='+',type=Path,required=True)
    ap.add_argument('--include',action='append',default=[],metavar='DRIVER,ALLY1,ALLY2,ALLY3',
                    help='keep an explicit comparison team in the additional sweeps')
    ap.add_argument('--more',type=int,required=True)
    ap.add_argument('--guest',type=int)
    ap.add_argument('--final',action='store_true')
    ap.add_argument('--added',type=Path)
    ap.add_argument('--schedule',type=Path,help='full-price finalists plus predeclared checkpoints of the reserves')
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--levels',type=lambda s:s.split(','),default=ANCHORS)
    ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args()
    lib=Library(a.catalog)
    base={k for path in a.base for k in read(path)['teams']}
    teams,paths,table,inputs=read_scores(lib,a.pool,digest(a.catalog))
    controls=set()
    for line in a.include:
        k,*allies=line.split(',')
        key=lib.party((k,*sorted(allies))).team.key
        require(key in teams and key not in base,'missing or duplicate comparison roster')
        controls.add(key)
    chosen=elect(teams,table,base|controls,a.more,a.guest)
    for key in controls:
        chosen[key]['reason']='explicit comparison'
    print('drivers',Counter(t['names'][0] for t in chosen.values()),
          'reasons',Counter(t['reason'] for t in chosen.values()),flush=True)
    print('all',len(teams),'nominated',len(chosen),'new',len(chosen)-len(base),
          'with rite',sum(t['rite'] for t in chosen.values()),
          'full prices',sum(t['high']-t['low']+1 for t in chosen.values()),flush=True)
    data=dict(teams=chosen,preview='7.3.52',inputs=inputs)
    if a.added:
        save(a.added,dict(data,teams={k:t for k,t in chosen.items() if k not in base}))
    if a.schedule:
        require(a.final,'combined schedule requires a final election')
        planned=include_reserves(chosen,teams,paths)
        print('planned teams',len(planned),'including',len(planned)-len(chosen),
              'checkpoint teams, total points',sum(len(schedule(t)) for t in planned.values()))
        save(a.schedule,dict(data,teams=planned))
    if not a.final:
        data['jobs']=list(anchors(lib,chosen,teams,paths,table,a.levels))
        print('anchor jobs',len(data['jobs']),'max seed',max(len(extract(j)) for j in data['jobs']))
    save(a.out,data)


if __name__=='__main__':
    main()
