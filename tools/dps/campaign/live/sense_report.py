"""Independently reconstruct proposals, filter ordering and paired effects."""
import argparse
import hashlib
import math
from pathlib import Path
from random import Random
from statistics import fmean,median

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import file_at,targets
from .engine import Bench
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import load_latest,public
from .sense_corpus import anchor,bank
from .sense_duel import (ARMS,BANK,BASE,COST,LAST,LONG,MID,MODELS,NEXT,RAW,SHORT,
                         STAGES,VERIFY,VERSION,WIDTH,breed,command,eligible,finalists,
                         input_meta,ordered,overhead,seeds)
from .sense_net import Ranker

NAMES=(BASE,*ARMS,*RAW)
CONTRASTS=(('sense','sheet'),('sense','random'),('sense','evolution'),('sense','extended'),
           ('sense','parent'),('sheet','parent'),('random','parent'),('evolution','parent'),
           ('extended','parent'),('senseFirst','sheetFirst'),('senseFirst','parent'),('sheetFirst','parent'))


def reconstruct(args,pool,g,r,model,bench):
    k=pool.team.key
    p,obs=anchor(args.profiles,pool,g)
    require(eligible(pool,g,args.inner) and [k,g] not in model.info['training'] and
            (r['version'],r['team'],r['gold'],r['seeds'],r['weights'],r['credit'])==
            (VERSION,k,g,seeds(k,g),model.info['weights'],overhead(model,obs)) and
            Plan.decode(r['plan'])==p,'wrong held-out point')
    records=r['records']
    plans=[Plan.decode([x['plan'],p.rotation]) for x in records]
    ids={q:i for i,q in enumerate(plans)}
    require(len(ids)==len(plans) and plans[0]==p,'duplicate or missing reference')
    for q in plans:
        validate(q,pool.team,pool.catalog,g)
    require(all(0<v<1e10 for x in records for field in ('short','mid','long')
                if (v:=x[field]) is not None),'non-finite screening result')
    proposals=bank(args.root,pool,g,p,BANK,VERSION+'-test')
    pred=model.predict(model.context(pool,g),proposals)
    chosen={BASE:0}
    first={'random':[p,*Random(r['seeds']['random']).sample(proposals[1:],WIDTH-1)]}
    for name in MODELS:
        first[name],best=ordered(pool,proposals,pred[name])
        chosen[name+'First']=ids[best]
    def pilot(q):
        return records[ids[q]]['short']
    full=breed(pool,g,proposals,pilot,r['seeds']['breed'],WIDTH+r['credit']['extra'])
    first.update(evolution=full[:WIDTH],extended=full)
    stages=[set(),set(),set()]
    for name in ARMS:
        a,b,c=r['screens'][name]
        require(a==[ids[q] for q in first[name]] and len(a)==len(set(a)) and
                b==finalists([x['short'] for x in records],a,NEXT,0) and
                c==finalists([x['mid'] for x in records],b,LAST,0),'screen order changed')
        chosen[name]=max(c,key=lambda i:records[i]['long'])
        for j,items in enumerate((a,b,c)):
            stages[j].update(items)
    for field,members in zip(('short','mid','long'),stages):
        require(members=={i for i,x in enumerate(records) if x[field] is not None},'unused screen')
    require(chosen==r['choices'] and set(r['tests'])==set(map(str,chosen.values())),'winner changed')
    tests=r['tests']
    samples=sum(n*len(ids) for n,ids in zip(STAGES,[*stages,tests]))
    require(samples==r['samples']<=r['nominal']==len(ARMS)*COST+r['credit']['extra']*SHORT+
            len(NAMES)*VERIFY,'sample count')
    for i in set(chosen.values()):
        entry=tests[str(i)]
        values=entry['values']
        m=entry['counts']
        require(len(values)==VERIFY and all(0<x<1e10 for x in values)
                and 0<=m['success']<=m['eligible']<=m['hits'] and m['eligible']>0
                and 0<=m['doubleHit']<=m['q'],'check measurements')
        if bench:
            team=pool.team
            n=args.replay
            check=bench.run(render(plans[i],team,DURATION,n),n,r['seeds']['verify'],team.goal,True)
            require(all(abs(a-b)<1e-5 for a,b in zip(values,check['values']))
                    and len(check['values'])==n,'verification does not replay')
            if i in {chosen[k] for k in ARMS}:
                for j,field in enumerate(('short','mid','long')):
                    n=STAGES[j]
                    check=bench.run(render(plans[i],team,DURATION,n),n,r['seeds'][field],team.goal)
                    require(math.isclose(check['mean'],records[i][field],abs_tol=.00001),'screen does not replay')
    return plans,chosen


def compare(tests,a,b):
    x=tests[str(a)]['values']
    y=tests[str(b)]['values']
    c=contrast(y,x)
    delta=c['delta']
    verdict='same' if a==b else ('up' if delta>c['half'] else 'down' if delta<-c['half'] else 'uncertain')
    return [delta,c['half'],round((fmean(x)-fmean(y))/fmean(y),9),verdict]


def shorten(plan,entry):
    m=entry['counts']
    return dict(members=plan.members,mean=round(fmean(entry['values']),3),q=m['q'],e=m['e'],
                vape=m['success'],charges=m['eligible'],double=m['doubleHit'],driver=m['personal'])


def summary(points):
    out={}
    for a,b in CONTRASTS:
        name=a+'-'+b
        triples=[v['pairs'][name] for v in points]
        out[name]=dict(count=len(points),median=median(x[2] for x in triples),
                       **{z:sum(x[3]==z for x in triples) for z in ('up','same','uncertain','down')})
    return out


def main(args):
    cfg=input_meta(args)
    require(load_latest(args.out/'settings.json')==cfg and 0<=args.replay<=VERIFY,'changed experiment')
    model=Ranker(args,inner=args.inner)
    bench=Bench(args.binary) if args.replay else None
    catalog=read_catalog()
    keys=args.teams.split(',')
    points=[]
    arms,sets={},{}
    log=hashlib.sha256()
    try:
        for k,g in sorted(targets(args)):
            pool=Pool(BY_KEY[k],catalog)
            if not eligible(pool,g,args.inner):
                continue
            file=file_at(args.out,k,g)
            r=inflate(file)
            log.update(file.read_bytes())
            plans,chosen=reconstruct(args,pool,g,r,model,bench)
            ids=sorted(set(chosen.values()))
            outcomes=[shorten(plans[i],r['tests'][str(i)]) for i in ids]
            variants={k:ids.index(chosen[k]) for k in NAMES}
            pairs={a+'-'+b:compare(r['tests'],chosen[a],chosen[b]) for a,b in CONTRASTS}
            for i in ids:
                for m in plans[i].members:
                    arms[m.weapon]=catalog['weapons'][m.weapon]['name']
                    sets[m.artifact]=catalog['sets'][m.artifact]
            points.append(dict(team=k,gold=g,at=r['at'],samples=r['samples'],credit=r['credit'],
                               choices=variants,outcomes=outcomes,pairs=pairs,
                               seed=r['seeds']['verify'],rotation=plans[0].rotation))
            print('verified',len(points),k,g,r['samples'],flush=True)
    finally:
        if bench:
            bench.close()
    require(points,'nothing to report')
    doc=dict(**cfg,n=VERIFY,at=max(p['at'] for p in points),teams=keys,points=points,
             summary=summary(points),replayed=args.replay,gear=arms,sets=sets,
             samples=sum(p['samples'] for p in points),hash=log.hexdigest(),
             fit={k:model.info[k] for k in ('params','replicas','common','width','rows','samples','epochs')})
    require(not args.report.exists(),'choose a fresh report name')
    public(args.report,doc)
    print('complete',len(points),doc['samples'],digest(args.report),flush=True)
    for k,v in doc['summary'].items():
        print(k,v['up'],v['same'],v['uncertain'],v['down'],round(100*v['median'],4),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    command(parser)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--replay',type=int,default=4)
    main(parser.parse_args())
