"""Propose simultaneous two-ally changes using four-gold search data.

A replacement may only work with its own partner. Keep one original ally,
borrow a pair from a different lineup or combine independent single changes.
The parent scores nominate proposals, never settle their ranking.
"""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import argparse
import random

from ..live.bench import stable_seed
from ..live.rules import Plan
from ..model import require
from .batch import digest,extract
from .edition import DRIVERS,LIYUE,QIXUAN,VERSION,prices,rite
from .moves import render
from .personal import check_inputs
from .pool import Library,read,save
from .propose import transplant,resize,replace
from .qualify import load_points,rankval
from .race import fingerprint
from .restart import describe,job


def scores(inputs):
    """Gather strongest eligible plans and cap an ally's vote at one per driver."""
    data=defaultdict(dict)
    frozen=set()
    for (key,g),path in sorted(load_points(inputs).items()):
        if g!=4:
            continue
        d=read(path)
        k,*peers=d['names']
        frozen.add(tuple(d['names']))
        top=next((v for v in d['finalists'] if v['stable']),None)
        if top:
            data[k][key]=(rankval(top),rankval(top,True),tuple(peers),top)
    return data,frozen


def quality(data):
    """Make team and personal scores relative to one driver's search level."""
    party=defaultdict(float)
    allies=defaultdict(float)
    examples={}
    for k,rows in data.items():
        best=max(v[0] for v in rows.values())
        own=max(v[1] for v in rows.values())
        for key,(s,d,trio,entry) in rows.items():
            vote=.78*s/best+.22*d/max(own,1)
            for pair in combinations(trio,2):
                party[k,pair]=max(vote,party[k,pair])
            for i,member in enumerate(trio,1):
                if vote>allies[k,member]:
                    allies[k,member]=vote
                    examples[k,member]=(key,i,entry['plan'])
    return party,allies,examples


def top_origins(rows):
    ranked=sorted(rows,key=lambda r:(-rows[r][0],r))[:3]
    ranked.append(max(rows,key=lambda r:(rows[r][1],r)))
    return list(dict.fromkeys(ranked))


def suggestions(lib,k,rows,signals,excluded,n):
    """Test complementary and independent pairs, both with and without Rite."""
    votes,allies,_=signals
    # A pair that works for another on-field character is useful evidence,
    # even when neither of the two passed the original single-change cut.
    order=[v for v in lib.keys if v!=k]
    singles={a:max([allies.get((d,a),0) for d in DRIVERS]) for a in order}
    likely={a:.8*allies.get((k,a),0)+.2*singles[a] for a in order}
    pairings={}
    for a,b in combinations(order,2):
        pair=a,b
        cross=sorted([votes.get((driver,pair),0) for driver in DRIVERS if driver!=k],reverse=True)
        together=.7*(cross[0] if cross else 0)+.3*sum(cross[:3])/3
        separate=(likely[a]*likely[b])**.5
        pairings[pair]=(.54*separate+.46*max(together,votes.get((k,pair),0)),together,separate)
    tracks=defaultdict(dict)
    for offset,key in enumerate(top_origins(rows)):
        old=rows[key][2]
        for keep in old:
            for pair,(value,joint,individual) in pairings.items():
                if set(old).intersection(pair):
                    continue
                names=(k,*sorted((*pair,keep)))
                if names in excluded:
                    continue
                activated=rite(names)
                low=sum(ch not in lib.free for ch in names)
                signal=value+.033*likely[keep]-.016*offset
                if joint>0:
                    tag='pair'
                    score=.64*joint+.36*signal
                else:
                    tag='separate'
                    score=.67*individual+.33*signal
                labels=[(tag,score)]
                if set(pair).intersection(LIYUE) and activated:
                    labels.append(('rite',signal))
                if set(pair).issubset(LIYUE):
                    labels.append(('dual',signal))
                if low<=int(k not in lib.free)+1:
                    labels.append(('low',signal))
                for label,v in labels:
                    row=(v,key,keep,pair)
                    group=tracks[label]
                    if names not in group or group[names]<row:
                        group[names]=row
    pools={name:sorted((info,roster) for roster,info in group.items()) for name,group in tracks.items()}
    selected={}
    usage=Counter()
    while any(pools.values()) and len(selected)<n:
        for tag in ('pair','rite','separate','dual','pair','low','separate','rite'):
            options=pools.get(tag)
            while options:
                (_,parent,kept,pair),roster=options.pop()
                if roster in selected:
                    continue
                # Limit repeated pairs across different retained teammates.
                if usage[pair]>=4:
                    continue
                usage[pair]+=1
                selected[roster]=(parent,kept,pair,tag)
                break
            if len(selected)==n:
                break
    return selected


def borrow(pool,names,plan,slots,observations,g):
    """Combine two real support kits, repairing spend after the second edit."""
    base=transplant(pool,names,plan,g)
    pool.check(base,g)
    yield base
    current=base
    for who in slots:
        if who not in observations:
            continue
        _,j,rec=observations[who]
        p=Plan.decode(rec)
        i=pool.team.names.index(who)
        r=replace(current,i+1,p.rotation[j+1])
        current=Plan((*r.members[:i],p.members[j],*r.members[i+1:]),r.rotation)
    combined=resize(pool,current,g)
    yield combined
    yield base._replace(rotation=combined.rotation)
    rng=random.Random(stable_seed(VERSION,'two-ally',pool.team.key,g))
    yield resize(pool,current,g,rng)
    yield transplant(pool,names,plan,g,rng)
    options=opening(pool,g)
    for alt in options[:2]:
        yield replace(alt,1,base.rotation[1])
        yield alt._replace(rotation=combined.rotation)
        yield combined._replace(rotation=alt.rotation)
    yield replace(combined,5,0)
    yield replace(combined,0,pool.initial[0])


def opening(pool,g):
    if QIXUAN:
        from .qixuan import setup
        return [setup(pool,g,i) for i in range(5)]
    from .wider import opening
    return [opening(pool,g,i) for i in range(4)]


def propose(lib,roots,exclude,n):
    data,frozen=scores(roots)
    for path in exclude:
        frozen.update(tuple(t['names']) for t in read(path)['teams'].values())
    seen=quality(data)
    _,support,rec=seen
    teams={}
    jobs=[]
    for k in DRIVERS:
        profiles={}
        for member in lib.keys:
            peers=[(vote*(1.08 if driver==k else 1),driver)
                   for driver in DRIVERS if (vote:=support.get((driver,member)))]
            if peers:
                profiles[member]=rec[max(peers)[1],member]
        proposed=suggestions(lib,k,data[k],seen,frozen,n)
        require(len(proposed)==n,'insufficient distinct substitutions')
        for names,(parent,kept,added,tag) in proposed.items():
            pool=lib.party(names)
            key=pool.team.key
            t=describe(pool,'double',origin=parent,kept=kept,added=added,method=tag)
            require(key not in teams and len(set(added))==2,'duplicate pair')
            teams[key]=t
            _,_,old,entry=data[k][parent]
            source=(k,*old)
            plan=Plan.decode(entry['plan'])
            require(fingerprint(render(lib.party(source),plan,1))==entry['id'],'changed starting plan')
            jobs.append(job(pool,4,borrow(pool,source,plan,added,profiles,4),1))
        print(k,n,dict(Counter(v[3] for v in proposed.values())),
              'distinct new allies',len({a for v in proposed.values() for a in v[2]}),flush=True)
    return dict(teams=teams,jobs=jobs,inputs=[digest(path/'manifest.json') for path in roots],
                exclude=[digest(path) for path in exclude],preview='7.3.52')


def choose(teams,results,n):
    drivers=defaultdict(list)
    for key,t in teams.items():
        winner=next((f for f in read(results[key,4])['finalists'] if f['stable']),None)
        if winner:
            drivers[t['names'][0]].append((rankval(winner),rankval(winner,True),key,winner))
    chosen={}
    for k in DRIVERS:
        ordered=sorted(drivers[k],reverse=True)
        group={}
        def take(rows,amount):
            for _,_,key,v in rows:
                if amount<=0 or len(group)>=n:
                    break
                if key not in group:
                    group[key]=v
                    amount-=1
        take(ordered,n//3)
        take(sorted(ordered,key=lambda row:row[1],reverse=True),n//7)
        for band in range(prices(k).start,5):
            take((r for r in ordered if teams[r[2]]['low']==band),max(1,n//16))
        for label in ('dual','low','pair','separate','rite'):
            take((r for r in ordered if teams[r[2]]['method']==label),max(1,n//24))
        # Keep an alternative with each adjusted Liyue support when available.
        for who in LIYUE:
            take((r for r in ordered if who in teams[r[2]]['added']),1)
        take(ordered,n)
        require(len(group)==n,'missing stable substitutions for '+k)
        chosen.update(group)
    return chosen


def promote(lib,root,source,n):
    data=read(source)
    results=load_points([root])
    require({(k,4) for k in data['teams']}==results.keys(),'missing pair results')
    selected=choose(data['teams'],results,n)
    jobs=[]
    teams={k:data['teams'][k] for k in selected}
    for key,f in selected.items():
        t=teams[key]
        pool=lib.party(tuple(t['names']))
        old=Plan.decode(f['plan'])
        require(fingerprint(render(pool,old,1))==f['id'],'changed qualifying script')
        for g in sorted({v for v in (pool.low,4,8,12,pool.high) if pool.low<=v<=pool.high}):
            rng=random.Random(stable_seed(VERSION,'two-ally-levels',key,g))
            seed=resize(pool,old,g)
            plans=[seed,resize(pool,old,g,rng),resize(pool,old,g,rng)]
            for p in opening(pool,g):
                plans.extend((p,p._replace(rotation=seed.rotation),seed._replace(rotation=p.rotation)))
            plans.extend(replace(seed,0,idx) for idx in range(6))
            jobs.append(job(pool,g,plans,1,retain=g==4))
    return dict(teams=teams,jobs=jobs,inputs=[digest(root/'manifest.json')],preview='7.3.52')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--roots',type=Path,nargs='+',required=True)
    ap.add_argument('--exclude',type=Path,nargs='*',default=[])
    ap.add_argument('--source',type=Path)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--limit',type=int,required=True)
    a=ap.parse_args()
    meta=check_inputs(a.roots,a.catalog)
    lib=Library(a.catalog)
    require(a.limit>=1,'invalid number of pairs')
    if a.source:
        require(len(meta)==1 and not a.exclude and meta[0]['source']==digest(a.source),
                'wrong first round')
        doc=promote(lib,a.roots[0],a.source,a.limit)
    else:
        doc=propose(lib,a.roots,a.exclude,a.limit)
    print('teams',len(doc['teams']),'jobs',len(doc['jobs']),'max seeds',max(len(extract(j)) for j in doc['jobs']),
          'rite',sum(t['rite'] for t in doc['teams'].values()),flush=True)
    save(a.out,doc)


if __name__=='__main__':
    main()
