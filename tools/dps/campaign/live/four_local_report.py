"""Audit, lock and independently retest the two local four-gold searches.

Inputs for picking a winner contain only stage-12 finalists and the frozen
root. No outcome in the validation tracks can be used to choose a winner.
"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from statistics import fmean,median
import time
from zipfile import ZipFile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_follow import LABELS
from .duet_search import file_at,store
from .engine import Bench,SEED_SPACE
from .export import zip_write
from .four_controls import definitions
from .four_gold import G,key_for,measure,delta,pack,seed_for
from .four_local import (KEYS,STYLES,STEPS,SESSIONS,RUNS,MARKS,COST,POOL,CUTOFFS,SHARE,
                         checked,trial_path,decisions,parser,setting,evaluate)
from .four_online import Encoding,target,REPLICAS,HIDDEN
from .ladder_effects import decompose
from .options import spending
from .roster import BY_KEY
from .rules import Plan,render,validate,DURATION
from .run import public,encode,load_latest

VERSION='four-speed-1'
SCREEN=512
TEST=1024
FINAL=2048


def audit(a,pool,root,meta,bench):
    k=pool.team.key
    folder=a.out/k
    panels=load_latest(a.panels)['panels']
    times={}
    tracked={'anchor':root}
    selected={'anchor':root}
    widths=set()
    done=set()
    for rep in range(SESSIONS):
        for style in STYLES:
            obs=None
            parent=[root]
            history=[]
            lane=style+str(rep)
            times[lane]=[]
            for epoch in range(STEPS):
                src=trial_path(folder,rep,style,epoch)
                record=inflate(src)
                require(record['meta']==meta and record['step']==epoch and record['seed']==rep and
                        record['style']==(style if epoch else 'shared'),'different training record')
                row=record['row']
                plans,ordered=checked(pool,root,parent,row,rep,epoch,style)
                times[lane].append(record['seconds'])
                if src not in done and not a.report:
                    # Reconstruct every ordered proposal and network training prefix.
                    offered,selection=decisions(pool,panels,root,parent,obs,history,style,rep,epoch)
                    require(selection==row['selection'] and [p for p,_ in offered]==plans and
                            [q for _,q in offered]==row['groups'],'candidate order changed')
                    # Re-run the leader through each stage. Include every feature
                    # received from a completed final, even when it did not improve.
                    i=row['order'][0]
                    for j,n in enumerate(RUNS):
                        score,reading=evaluate(bench,pool,plans[i],row['seeds'][j],n,j==2)
                        require([i,*score] in row['race'][j] and (j!=2 or reading==row['after']),
                                'winner replay mismatch')
                    if epoch==0:
                        _,initial=evaluate(bench,pool,root,row['seeds'][0],RUNS[0],True)
                        require(initial==row['before'],'initial reading changed')
                done.add(src)
                if style=='online':
                    if epoch:
                        widths.add(row['selection']['width'])
                    enc=Encoding(pool,panels,plans[0],obs or row['before'])
                    initial=row['race'][0]
                    history.append(([enc.row(p) for p in plans],
                                    [target(z[1],initial[0][1]) for z in initial]))
                parent=ordered
                obs=row['after']
                if epoch+1 in MARKS:
                    tracked[lane+'-'+str(epoch+1)]=ordered[0]
                if epoch==STEPS-1:
                    selected[lane]=ordered[0]
    require(len(done)==SESSIONS*(STEPS*2-1) and len(widths)==1,'different design')
    width=widths.pop()
    info=dict(width=width,params=(width+1)*HIDDEN+HIDDEN+1,replicas=REPLICAS,
              preselected=(STEPS-1)*(POOL-SHARE),trained=(STEPS-1)*CUTOFFS[0],
              seconds=times,spent=len(done)*COST,perSearch=STEPS*COST)
    return tracked,selected,info,sorted(done)


def race(a,pool,bench,plans,stage,n):
    k=pool.team.key
    filename=a.check/k/(stage+'.gz')
    result,items,logs=measure(a,pool,bench,plans,n,VERSION+'-'+stage,filename,
                              a.replay if a.report else 0)
    for v in logs:
        v['test']=stage
    v={name:items[h]['values'] for name,h in result['source'].items()}
    tags={name:items[h]['arm'] for name,h in result['source'].items()}
    return v,tags,result['seed'],logs


def lock(a,pool,bench,plans):
    values,arms,seed,logs=race(a,pool,bench,plans,'pick',SCREEN)
    # The anchor participates in the selection. Only a clear paired
    # improvement can replace it. This rule is applied before final trials.
    winner=max(plans,key=lambda tag:fmean(values[tag]))
    changes={k:delta(values['anchor'],v) for k,v in values.items()}
    if changes[winner][0]<=changes[winner][1]:
        winner='anchor'
    doc=dict(seed=seed,n=SCREEN,tag=winner,scores={k:x['mean'] for k,x in arms.items()},
             ids={k:x['script'] for k,x in arms.items()},changes=changes)
    path=a.check/pool.team.key/'locked.gz'
    if not path.exists():
        require(not a.report,'missing lock')
        store(path,dict(doc=doc,at=int(time.time())))
    result=inflate(path)
    require(result['doc']==doc,'lock changed after measuring')
    return plans[winner],doc,result['at'],logs


def learning(a,pool,bench,tracked):
    v,t,s,logs=race(a,pool,bench,tracked,'curve',TEST)
    rows=[]
    for rep in range(SESSIONS):
        for mark in MARKS:
            u,w=[style+str(rep)+'-'+str(mark) for style in STYLES]
            require(mark!=1 or t[u]==t[w],'first trial not shared')
            rows.append(dict(rep=rep,round=mark,direct=t[u]['mean'],online=t[w]['mean'],
                             directId=t[u]['script'],onlineId=t[w]['script'],
                             difference=delta(v[u],v[w]),directGain=delta(v['anchor'],v[u]),
                             onlineGain=delta(v['anchor'],v[w])))
    summary=[]
    for m in MARKS:
        part=[q for q in rows if q['round']==m]
        summary.append(dict(round=m,budget=m*COST,direct=round(median(q['direct'] for q in part),3),
                            online=round(median(q['online'] for q in part),3),
                            median=round(median(q['difference'][2] for q in part),9),
                            average=round(fmean(q['difference'][2] for q in part),9)))
    return dict(seed=s,n=TEST,base=t['anchor']['mean'],records=rows,summary=summary),logs


def old_arms(a,pool):
    """Use only the old plan definitions after the two optimizers are locked."""
    k=pool.team.key
    row=next(p for p in load_latest(a.previous)[0]['points'] if p['team']==k)
    plans={tag:Plan.decode([v['members'],v['rotation']]) for tag,v in row['arms'].items()}
    require(all(key_for(p,pool.team)==row['arms'][tag]['script'] for tag,p in plans.items()),
            'prior script mismatch')
    return row,plans


def final_check(a,pool,bench,root,best,when):
    parent,plans=old_arms(a,pool)
    require(root==plans['best'] and spending(pool,best)==spending(pool,root),'wrong parent')
    plans.update(incumbent=root,best=best,split1=best)
    values,arms,seed,logs=race(a,pool,bench,plans,'confirm',FINAL)
    comparison={name:delta(sample,values['best']) for name,sample in values.items() if name!='best'}
    row=deepcopy(parent)
    at=inflate(a.check/pool.team.key/'confirm.gz')['at']
    row.update(seed=seed,arms=arms,changes=comparison,samples=len(logs)*FINAL,at=at,
               lockedAt=when,local=True)
    body=render(best,pool.team,DURATION,FINAL)
    return row,body,plans['guided'],logs


def controls(a,pool,bench,guided,best):
    k=pool.team.key
    definitions_by_name,active=definitions(pool,guided,best)
    seed=seed_for(k,VERSION+'-controls')
    cache={}
    records=[]
    arms={}
    samples={}
    for name,(p,n) in definitions_by_name.items():
        validate(p,pool.team,pool.catalog,G)
        text=render(p,pool.team,DURATION,TEST,n)
        h=sha256(text.encode()).hexdigest()
        path=a.check/k/(h+'.gz')
        if h not in cache:
            if not path.exists():
                require(not a.report,'missing control')
                raw=bench.run(text,TEST,seed,pool.team.goal,True)
                summary=pack(p,pool,raw,TEST)
                for key in ('rotation','field','order','members','script','payment'):
                    del summary[key]
                store(path,dict(seed=seed,engine=a.engine,values=raw['values'],summary=summary,id=h))
            data=inflate(path)
            require(data['engine']==a.engine and data['id']==h and data['seed']==seed and
                    len(data['values'])==TEST and abs(fmean(data['values'])-data['summary']['mean'])<.001,
                    'control sample mismatch')
            if a.report:
                repeat=bench.run(render(p,pool.team,DURATION,a.replay,n),a.replay,seed,pool.team.goal,True)
                require(all(abs(x-y)<1e-5 for x,y in zip(repeat['values'],data['values'])),
                        'control replay failed')
            records.append(dict(team=k,gold=G,seed=seed,n=TEST,goal=pool.team.goal,detail=True,
                          config=text,script=h,plan=p,values=data['values'],test='controls',
                          particles=n,engine=a.engine))
            cache[h]=data
        samples[name]=cache[h]['values']
        arms[name]=dict(**cache[h]['summary'],id=h,delta=delta(samples['base'],samples[name]))
    factors=decompose(*(samples[z] for z in ('guided','newMoves','newGear','base')))
    doc=dict(team=k,gold=G,seed=seed,baseline=key_for(best,pool.team),old=key_for(guided,pool.team),
             active=active,n=TEST,labels=list(LABELS),arms=arms,factors=factors,samples=len(records)*TEST)
    return doc,records

def one(a,k,bench,catalog):
    pool=Pool(BY_KEY[k],catalog)
    root,meta=setting(a,pool)
    (a.check/k).mkdir(parents=True,exist_ok=True)
    tracked,selected,stats,files=audit(a,pool,root,meta,bench)
    print('audit',k,len(files),stats['params'],flush=True)
    best,pick,when,logs=lock(a,pool,bench,selected)
    print('lock',k,pick['tag'],pick['changes'][pick['tag']],flush=True)
    curve,examples=learning(a,pool,bench,tracked)
    logs.extend(examples)
    print('curve',k,curve['summary'][-1],flush=True)
    review,body,guided,examples=final_check(a,pool,bench,root,best,when)
    logs.extend(examples)
    print('confirm',k,review['arms']['best']['mean'],review['changes']['incumbent'],flush=True)
    cross,examples=controls(a,pool,bench,guided,best)
    logs.extend(examples)
    cost={s:sum(t['n'] for t in logs if t['test']==s) for s in ('pick','curve','confirm','controls')}
    samples=sum(cost.values())+stats['spent']
    doc=dict(team=k,gold=G,settings=meta,training=stats,pick=pick,curve=curve,review=review,
             script=body,cross=cross,samples=samples,cost=cost)
    print('checked',k,cost,samples,flush=True)
    return doc,logs,files


def run(a):
    require((a.team in KEYS and not a.report and not a.bundle) or
            (not a.team and a.report and a.bundle and not a.report.exists() and not a.bundle.exists()),
            'need one worker or a complete report')
    require(digest(a.previous)==a.expected,'different previous review')
    catalog=read_catalog()
    tasks,logs,files=[],[],[]
    bench=Bench(a.binary)
    try:
        for k in KEYS if a.report else (a.team,):
            doc,items,paths=one(a,k,bench,catalog)
            tasks.append(doc)
            logs.extend(items)
            files.extend(paths)
    finally:
        bench.close()
    if a.report:
        gear,sets={},{}
        for row in tasks:
            for trial in row['review']['arms'].values():
                for _,weapon,_,artifact,*_ in trial['members']:
                    gear[weapon]=catalog['weapons'][weapon]['name']
                    sets[artifact]=catalog['sets'][artifact]
        total=sum(row['samples'] for row in tasks)
        doc=dict(version=VERSION,seedSpace=SEED_SPACE,engine=a.engine,previous=a.expected,gold=G,
                 at=max(row['review']['at'] for row in tasks),replay=a.replay,points=tasks,samples=total,
                 gear=gear,sets=sets)
        with ZipFile(a.bundle,'x') as z:
            zip_write(z,'four-speed.json',encode(doc))
            zip_write(z,'replay.jsonl',b'\n'.join(map(encode,logs))+b'\n')
            zip_write(z,'base.json',a.panels.read_bytes())
            for path in files:
                zip_write(z,'rounds/'+path.parent.name+'/'+path.name,path.read_bytes())
        public(a.report,doc)
        print('verified',total,digest(a.report),digest(a.bundle),flush=True)
    print('complete',len(tasks),flush=True)


if __name__=='__main__':
    p=parser()
    p.add_argument('--check',type=Path,required=True)
    p.add_argument('--previous',type=Path,required=True)
    p.add_argument('--expected',required=True)
    p.add_argument('--replay',type=int,choices=(4,8,16,32),default=8)
    p.add_argument('--team',choices=KEYS)
    p.add_argument('--report',type=Path)
    p.add_argument('--bundle',type=Path)
    args=p.parse_args()
    args.engine=digest(args.binary)
    run(args)
