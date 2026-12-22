"""Rebuild the proposal bank and every selector before inspecting verification.

Only a pilot may read a non-held price. An actual report accounts for each
unique rendered script, includes every original screen and archives raw
paired observations. The 512 verification seeds never take part in ranking.
"""
import argparse
from collections import Counter
import hashlib
import math
from pathlib import Path
from statistics import fmean,median
import zipfile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import metrics
from .discover import digest,inflate
from .duet_net import Network
from .duet_search import file_at
from .engine import Bench
from .export import zip_write
from .network import NICOLE
from .ranker import holdout
from .roster import BY_KEY
from .rotations import label
from .rules import DURATION,Plan,render,validate
from .run import encode,load_latest,public
from .sense_duel import finalists
from .sense_features import Party
from .sense_frontier import refresh,key_seed,OBSERVE
from .sense_net import Ranker
from .sense_report import compare
from .tempo_arena import (ARMS,BANK,COST,FIRST,LAST,METHODS,MODELS,NEXT,STAGES,
    VERSION,WIDTH,bank,cfg,chosen,fingerprint,grow,model_for,options,seeds,selectors,source)
from .tempo_features import read_clock

CONTRASTS=(('timed','untimed'),('timed','prior'),('timed','random'),
           ('timed','evolution'),('timed','extra'),('timedFirst','untimedFirst'),
           ('timedFirst','priorFirst'),('timed','timedFirst'),('untimed','prior'),
           ('untimed','evolution'),('prior','evolution'),
           *((a,'parent') for a in (*ARMS,*FIRST)))
SCREEN=('short','mid','long')
VERIFY=STAGES[-1]


def verify_filters(r,first,raw,index):
    """Return the decision made without looking at the final score table."""
    scores=[]
    for tag in SCREEN:
        t={int(k):v for k,v in r[tag].items()}
        require(len(t)==len(r[tag]) and all(0<v<1e10 for v in t.values()),'invalid screen')
        scores.append(t)
    used=[set(),set(),set()]
    order={'parent':0,**{a:index(p) for a,p in raw.items()}}
    require(set(r['screens'])==set(first)==set(ARMS),'comparison arms')
    for name in ARMS:
        line=[index(p) for p in first[name]]
        require(len(line)==len(set(line))==WIDTH+int(name=='extra')*r['extra'] and line[0]==0,
                'unequal opening or duplicate')
        second=finalists(scores[0],line,NEXT,0)
        last=finalists(scores[1],second,LAST,0)
        require(r['screens'][name]==[line,second,last],'altered selection')
        for s,t in zip(used,(line,second,last)):
            s.update(t)
        order[name]=max(last,key=scores[2].get)
    require(set(order)==set(METHODS) and order==r['picks'] and
            all(set(x)==s for x,s in zip(scores,used)) and used[0]==set(range(len(r['plans']))),
            'unreproducible nominations')
    return scores,order


def account(r,scores):
    n=r['observation']['samples']
    require(r['extra']==math.ceil(n/STAGES[0]) and r['nominal']==
            n+len(ARMS)*COST+r['extra']*STAGES[0]+len(METHODS)*VERIFY,'incorrect allowance')
    require(r['samples']==n+sum(len(x)*v for x,v in zip([*scores,r['tests']],STAGES))
            <=r['nominal'],'incorrect deduplicated cost')
    return n


def check_replay(r,pool,plans,scores,picks,bench,n):
    require(set(r['tests'])==set(map(str,picks.values())),'unknown endpoint')
    for idx in sorted(set(picks.values())):
        row=r['tests'][str(idx)]
        v,m=row['values'],row['metrics']
        require(len(v)==VERIFY and all(0<x<1e10 for x in v) and
                0<=m['success']<=m['eligible']<=m['hits'] and m['eligible']>0 and
                0<=m['doubleHit']<=m['q'] and 0<=m['full']<=m['charges'],'incorrect metrics')
        if not n:
            continue
        def play(t,count,full=False):
            return bench.run(render(plans[idx],pool.team,DURATION,count),count,
                             r['seed'][t],pool.team.goal,full)
        trial=play('verify',n,True)
        require(len(trial['values'])==n and trial['trace']['particleCount']==19*n and
                all(abs(a-b)<1e-5 for a,b in zip(trial['values'],v)) and
                (n!=VERIFY or m==metrics(trial)),'changed validation')
        for tag,x,count in zip(SCREEN,scores,STAGES):
            if idx in x:
                require(math.isclose(x[idx],play(tag,count)['mean'],abs_tol=1e-5),
                        'selected proposal screen does not replay')


def reconstruct(a,pool,g,r,advisor,policy,model,bench):
    k=pool.team.key
    require((r['version'],r['pilot'],r['team'],r['gold'],r['weights'],r['source'],r['seed'])==
            (VERSION,a.pilot,k,g,model.info['weights'],digest(file_at(a.guided,k,g)),seeds(k,g)),
            'case identity')
    require(holdout(pool,g)!=a.pilot and (a.pilot or
            ([k,g] not in model.info['fit'] and [k,g] not in advisor.info['training']
             and g in policy.meta['heldGold'])),'incorrect training split')
    parents=source(a,pool,g)
    plans=[Plan.decode(x) for x in r['plans']]
    require(parents[0]==plans[0],'reference changed')
    for p in plans:
        validate(p,pool.team,pool.catalog,g)
    codes={fingerprint(p,pool):i for i,p in enumerate(plans)}
    require(len(codes)==len(plans),'duplicate script')
    def index(p):
        return codes[fingerprint(p,pool)]
    obs=r['observation']
    require(obs['seed']==key_seed(VERSION,k,g,1) and obs['n']==OBSERVE and
            obs['samples']==(1+len(obs['probes']))*OBSERVE and Plan.decode(obs['plan'])==parents[0],
            'changed start')
    if bench:
        ctx,test=refresh(advisor,bench,a.sensor,pool,g,parents[0],VERSION,1)
        require(encode(test)==encode(obs) and
                read_clock(a.sensor,pool,parents[0],test)==r['timing'],'reference mismatch')
    else:
        ctx=Party(pool.team,parents[0],obs,advisor.panels)
    offers=bank(pool,g,ctx,r['timing'],parents,r['seed']['bank'])
    require(len(offers)==BANK and hashlib.sha256(encode(offers)).hexdigest()==r['bank'],'changed bank')
    predictions=model.score(ctx,r['timing'],offers[1:],advisor,policy)
    raw,first=selectors(offers,predictions,pool,r['seed']['random'])
    evo=grow(pool,g,parents[0],parents,lambda p:r['short'][str(index(p))],r['seed']['breed'],WIDTH+r['extra'])
    first.update(evolution=evo[:WIDTH],extra=evo)
    scores,picks=verify_filters(r,first,raw,index)
    account(r,scores)
    check_replay(r,pool,plans,scores,picks,bench,a.replay)
    return plans,picks


def outcome(p,pool,entry):
    m=entry['metrics']
    action=label(pool.team,p)
    return dict(members=p.members,rotation=p.rotation,order=action['order'],field=action['field'],
                mean=round(fmean(entry['values']),3),q=m['q'],e=m['e'],vape=m['success'],
                charges=m['eligible'],hits=m['hits'],double=m['doubleHit'],driver=m['personal'],
                script=fingerprint(p,pool).hex())


def point(pool,r,plans,picks):
    ids=sorted(set(picks.values()))
    results=[outcome(plans[i],pool,r['tests'][str(i)]) for i in ids]
    where={k:ids.index(picks[k]) for k in METHODS}
    pairs={a+'-'+b:compare(r['tests'],picks[a],picks[b]) for a,b in CONTRASTS}
    screens={a:[len(row) for row in r['screens'][a]] for a in ARMS}
    overlap={k:len(set(r['screens'][k][0][1:])&set(r['screens']['timed'][0][1:])) for k in ARMS}
    return dict(team=r['team'],gold=r['gold'],at=r['at'],samples=r['samples'],nominal=r['nominal'],
                observation=r['observation']['samples'],extra=r['extra'],seed=r['seed']['verify'],
                tested=ids,choices=where,outcomes=results,pairs=pairs,screens=screens,overlap=overlap)


def summary(points):
    keys=[a+'-'+b for a,b in CONTRASTS]
    require(points and all(set(r['pairs'])==set(keys) for r in points),'incomplete comparison')
    out={}
    for tag in keys:
        rows=[r['pairs'][tag] for r in points]
        count=Counter(x[3] for x in rows)
        out[tag]=dict(count=len(rows),median=median(x[2] for x in rows),
                      average=fmean(x[2] for x in rows),
                      **{z:count[z] for z in ('up','same','uncertain','down')})
    return out


def fit_info(model):
    return {k:model[k] for k in ('epochs','params','width','replicas','rows','maxError','clock','actors')}


def archive(z,a,doc,logs):
    zip_write(z,'study.json',encode(doc))
    for name in ('summary.json','weights.npz'):
        zip_write(z,'model/'+name,(a.tempo/name).read_bytes())
        zip_write(z,'party/'+name,(a.models/name).read_bytes())
    for k in doc['teams']:
        for ext in ('.json','.npz'):
            zip_write(z,'policies/'+k+ext,(a.policies/(k+ext)).read_bytes())
    zip_write(z,'panels.json',a.panels.read_bytes())
    zip_write(z,'settings.json',(a.out/'settings.json').read_bytes())
    zip_write(z,'replay.jsonl',b'\n'.join(map(encode,logs))+b'\n')
    for p in doc['points']:
        k,g=p['team'],p['gold']
        zip_write(z,f'trials/{k}/{g:02d}.gz',file_at(a.out,k,g).read_bytes())


def main(a):
    config=cfg(a)
    require(config==load_latest(a.out/'settings.json') and 0<=a.replay<=VERIFY and
            not a.report.exists(),'experiment changed or report exists')
    advisor=Ranker(a)
    model=model_for(a,advisor)
    catalog=read_catalog()
    points=[]
    gear,sets={},{}
    log=hashlib.sha256()
    archive_rows=[]
    keys=a.teams.split(',')
    jobs=sorted(chosen(a))
    require(a.pilot or (len(jobs)==48 and set(keys)==NICOLE and len(model.info['fit'])==177 and
            not model.info['check']),'must report every held-out point')
    bench=Bench(a.binary) if a.replay else None
    try:
        for k,g in jobs:
            pool=Pool(BY_KEY[k],catalog)
            path=file_at(a.out,k,g)
            r=inflate(path)
            log.update(path.read_bytes())
            plans,picks=reconstruct(a,pool,g,r,advisor,Network(pool,a.policies),model,bench)
            row=point(pool,r,plans,picks)
            for idx,j in enumerate(row['tested']):
                p=plans[j]
                for b in p.members:
                    gear[b.weapon]=catalog['weapons'][b.weapon]['name']
                    sets[b.artifact]=catalog['sets'][b.artifact]
                if a.bundle:
                    archive_rows.append(dict(team=k,gold=g,index=idx,config=render(p,pool.team,DURATION,VERIFY),
                        seed=row['seed'],goal=pool.team.goal,n=VERIFY,detail=True,values=r['tests'][str(j)]['values']))
            points.append(row)
            print('checked',len(points),k,g,r['samples'],len(row['tested']),flush=True)
    finally:
        if bench:
            bench.close()
    doc=dict(**config,teams=keys,n=VERIFY,points=points,summary=summary(points),hash=log.hexdigest(),
             at=max(v['at'] for v in points),samples=sum(v['samples'] for v in points),
             replayed=a.replay,fit=fit_info(model.info),gear=gear,sets=sets)
    if a.bundle:
        with zipfile.ZipFile(a.bundle,'x') as z:
            archive(z,a,doc,archive_rows)
        print('archived',len(archive_rows),digest(a.bundle),flush=True)
    public(a.report,doc)
    print('complete',len(points),doc['samples'],digest(a.report),flush=True)
    for tag,v in doc['summary'].items():
        print(tag,v['up'],v['same'],v['uncertain'],v['down'],round(100*v['median'],4),
              round(100*v['average'],4),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    options(parser)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--bundle',type=Path)
    parser.add_argument('--replay',type=int,default=4)
    main(parser.parse_args())
