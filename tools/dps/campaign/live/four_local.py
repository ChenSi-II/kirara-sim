"""Two equal-simulation-budget optimizers on locked four-gold teams.

Round one is shared. From round two, either screen the stratified proposals
directly, or keep half and let a freshly fit local network pick the rest.
Results from held-out simulations and previous model weights are never read.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from random import Random
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet import chain
from .duet_search import change,file_at,make,store
from .engine import Bench,SEED_SPACE,stable_seed
from .four_gold import G,key_for
from .four_online import Encoding,HIDDEN,REPLICAS,CYCLES,observation,rank,target
from .options import spending
from .roster import BY_KEY
from .rules import Plan,render,validate,DURATION
from .run import encode,load_latest,public
from .search import search_version

VERSION='four-local-1'
KEYS=('oracle','lily')
STYLES=('direct','online')
SESSIONS=4
STEPS=12
POOL=1280
CUTOFFS=(192,16,4)
RUNS=(4,16,96)
COST=sum(count*n for count,n in zip(CUTOFFS,RUNS))
MARKS=(1,3,6,12)
SHARE=CUTOFFS[0]//2


def seed(k,*args):
    return stable_seed(SEED_SPACE,VERSION,k,G,*args)


def source():
    return [search_version(),*[digest(Path(__file__).with_name(f+'.py'))
                   for f in ('four_local','four_online','duet_search','four_gold','sense_sheet')]]


def setting(a,pool):
    k=pool.team.key
    path=file_at(a.review,k,G)
    old=inflate(path)
    require((old['team'],old['gold'],old['version'],old['engine'])==
            (k,G,'four-lock-1',a.engine),'wrong search input')
    root=Plan.decode(old['locked'][0])
    validate(root,pool.team,pool.catalog,G)
    require(len(root.rotation)>=18 and all(b.level==90 for b in root.members),'not a composed plan')
    meta=dict(version=VERSION,seedSpace=SEED_SPACE,engine=a.engine,team=k,gold=G,
              root=key_for(root,pool.team),review=digest(path),payment=list(spending(pool,root)),
              panels=digest(a.panels),code=source(),rounds=STEPS,starts=SESSIONS,
              sizes=list(CUTOFFS),race=list(RUNS),width=POOL,styles=list(STYLES),shared=SHARE,
              hidden=HIDDEN,epochs=CYCLES,replicas=REPLICAS,marks=list(MARKS))
    return root,meta


def axes(pool,p):
    r=p.rotation
    for i,limit in ((0,6),(2,pool.dims[2]),(3,pool.dims[3]),(4,pool.dims[4]),
                    (6,16),(8,5),(9,16),(10,5),(12,10),(13,8),(15,6),(16,6)):
        for v in range(limit):
            if v!=r[i]:
                yield p._replace(rotation=r[:i]+(v,)+r[i+1:])


def followups(p):
    r=p.rotation
    count=len(chain(r))
    for i in range(22):
        for j in range(count+1) if i else (0,):
            if (i,j)==(r[11],r[14]) or (i and not j and count<3):
                continue
            yield p._replace(rotation=(*r[:11],i,*r[12:14],j,*r[15:]))


def motions(p):
    r=p.rotation
    c=chain(r)
    def emit(seq):
        return make(p,r,r[6],r[8],seq,r[11],r[14],r[15],r[9],r[10]+1,r[16])
    for pos,old in enumerate(c):
        for value in range(32 if pos else 16):
            if value!=old:
                yield emit((*c[:pos],value,*c[pos+1:]))
        if len(c)>2 and (pos or c[1]<16):
            yield emit((*c[:pos],*c[pos+1:]))
    if len(c)<10:
        for pos in range(1,len(c)+1):
            for value in (0,1,7,10,14,15,17,18,20,23,27,29):
                yield emit((*c[:pos],value,*c[pos:]))


def garments(pool,p,rng):
    # Legal per-piece shifts; ER, crit, and every other active substat can move.
    for i in range(4):
        yield from pool.weapons(p,G,i)
        yield from pool.gear_moves(p,G,i)
        for n in (1,2,3,4,6):
            yield from pool.shifts(p,G,i,n)
        b=p.members[i]
        for o in pool.roles[i].mains:
            for bias in (-4,-1,1,4):
                s=rng.choice(pool.roles[i].sets)
                mains,rolls=pool.gear(i,G,b.weapon,s,o,bias)
                yield p.change(i,mains=mains,rolls=rolls,artifact=s)


def combine(base,left,right,rng):
    # Exchange independent changes. Preserve the cost of every unit.
    mm=tuple(l if r==b else r if l==b else rng.choice((l,r))
             for b,l,r in zip(base.members,left.members,right.members))
    if left.rotation==base.rotation or right.rotation==base.rotation:
        r=left.rotation if right.rotation==base.rotation else right.rotation
    elif len(base.rotation)==len(left.rotation)==len(right.rotation):
        r=tuple(l if u==b else u if l==b else rng.choice((l,u))
                for b,l,u in zip(base.rotation,left.rotation,right.rotation))
    else:
        r=rng.choice((left.rotation,right.rotation))
    return Plan(mm,r)


def proposals(pool,root,parents,rng):
    center=parents[0]
    tested=set()
    distinct=set()
    rows=[]
    def put(p,tag):
        if p in tested:
            return
        tested.add(p)
        h=key_for(p,pool.team)
        if h not in distinct:
            rows.append((p,tag))
            distinct.add(h)
    for p in [center,root,*parents[1:]]:
        put(p,'leader')
    banks=[list(x) for x in (garments(pool,center,rng),motions(center),followups(center),
                              axes(pool,center))]
    for bank in banks:
        rng.shuffle(bank)
    def mix():
        base=rng.choice(parents)
        if rng.random()<.5:
            q=rng.choice(banks[0])
            r=rng.choice(rng.choice(banks[1:]))
            return combine(center,q,r,rng)
        if rng.random()<.3:
            return change(pool,base,rng.choice(parents),rng)
        a=rng.choice(rng.choice(banks))
        b=rng.choice(rng.choice(banks))
        return combine(center,combine(center,base,a,rng),b,rng)
    for _ in range(10000):
        # Give distinct edit types a chance even when replacements do not fire.
        for i,tag in enumerate(('build','phrase','skill','support')):
            if banks[i] and rng.random() < (.97,.84,.48,.35)[i]:
                put(rng.choice(banks[i]),tag)
        for _ in range(3):
            put(mix(),'mix')
        if len(rows)>=POOL:
            return rows[:POOL]
    raise ValueError('failed to form local neighbourhood')


def evaluate(bench,pool,p,s,n,detail):
    validate(p,pool.team,pool.catalog,G)
    out=bench.run(render(p,pool.team,DURATION,n),n,s,pool.team.goal,detail)
    result=[round(out['mean'],5),out['eligible'],out['success'],out['members'][0]['bursts']]
    return result,observation(out) if detail else None


def promoted(rows,protected=(),limit=4):
    order=sorted((r for r in rows if r[2]>0),key=lambda r:-r[1])
    next_ids=list(dict.fromkeys([*protected,*(r[0] for r in order)]))[:limit]
    require(len(next_ids)==limit,'missing eligible candidates')
    return next_ids


def decisions(pool,panels,root,parents,obs,feedback,style,rep,stage):
    k=pool.team.key
    s=seed(k,'pool',rep,stage)
    rows=proposals(pool,root,parents,Random(s))
    width=0
    if stage and style=='online':
        encoder=Encoding(pool,panels,parents[0],obs)
        X=[encoder.row(p) for p,tag in rows[SHARE:]]
        order,width=rank(feedback,X,seed(k,'fit',rep,stage))
        accepted=[*range(SHARE),*(i+SHARE for i in order[:CUTOFFS[0]-SHARE])]
    else:
        accepted=list(range(CUTOFFS[0]))
    return [rows[i] for i in accepted],dict(pool=s,digest=sha256(encode(rows)).hexdigest(),
           indices=accepted,width=width,train=len(feedback)*CUTOFFS[0] if width else 0)


def play(bench,pool,root,picked,selection,rep,stage):
    k=pool.team.key
    seeds=[seed(k,'race',rep,stage,j) for j in range(3)]
    plans,labels=zip(*picked)
    require(plans[0] and root in plans and len(set(plans))==CUTOFFS[0] and
            all(spending(pool,q)==spending(pool,root) for q in plans),'escaped payment')
    guard=list(dict.fromkeys([0,plans.index(root)]))
    ids=range(CUTOFFS[0])
    outcomes=[]
    first=None
    observations={}
    for j,n in enumerate(RUNS):
        scores=[]
        for i in ids:
            result,stats=evaluate(bench,pool,plans[i],seeds[j],n,j==2 or (j==0 and i==0))
            if j==0 and i==0:
                first=stats
            if j==2:
                observations[i]=stats
            scores.append([i,*result])
        outcomes.append(scores)
        if j<2:
            ids=promoted(scores,guard,CUTOFFS[j+1])
    final=promoted(scores,(),len(scores))
    winner=final[0]
    return dict(plans=plans,groups=labels,selection=selection,seeds=seeds,race=outcomes,
                order=final,before=first,after=observations[winner])


def checked(pool,root,parents,row,rep,stage,style):
    require(row['seeds']==[seed(pool.team.key,'race',rep,stage,j) for j in range(3)],'seed mismatch')
    plans=list(map(Plan.decode,row['plans']))
    require(plans[0]==parents[0] and root in plans and len(plans)==CUTOFFS[0] and
            len({key_for(p,pool.team) for p in plans})==len(plans) and
            len(row['race'])==3 and len(row['groups'])==len(plans),'input mismatch')
    for q in plans:
        validate(q,pool.team,pool.catalog,G)
        require(spending(pool,q)==spending(pool,root),'escaped budget')
    sel=row['selection']
    used=sel['indices']
    net=style=='online' and stage>0
    require(len(set(used))==len(used)==len(plans) and all(0<=v<POOL for v in used) and
            sel['pool']==seed(pool.team.key,'pool',rep,stage) and
            used[:SHARE]==list(range(SHARE)) and
            (sel['width']>0 and sel['train']==stage*CUTOFFS[0] if net else
             used==list(range(CUTOFFS[0])) and not sel['train'] and not sel['width']),'bad proposal')
    guard=list(dict.fromkeys([0,plans.index(root)]))
    ids=list(range(len(plans)))
    for i,stage_scores in enumerate(row['race']):
        require([s[0] for s in stage_scores]==ids and
                all(a>0 and 0<=c<=b and q>=0 for _,a,b,c,q in stage_scores),'race mismatch')
        if i<2:
            ids=promoted(stage_scores,guard,CUTOFFS[i+1])
    final=promoted(stage_scores,(),len(stage_scores))
    require(final==row['order'],'wrong leader')
    return plans,[plans[i] for i in final]

def track(a,meta,rows,phase,finished=False):
    if not a.public:
        return
    # Never publish a candidate score while the selection is still moving.
    k=meta['team']
    target=a.public/('kirara-120-c1-four-work-'+k+'.js')
    prior=load_latest(target)
    if prior:
        require(prior[0]['id']==a.label and prior[0]['version']==VERSION and
                prior[0]['team']==k and prior[0]['gold']==G,'progress file already in use')
        if prior[0]['done']>rows:
            return
    tmp=a.out/k/'telemetry'
    item=dict(id=a.label,version=VERSION,team=k,gold=G,engine=meta['engine'],seedSpace=SEED_SPACE,
              state='locked' if finished else phase,at=int(time.time()),done=rows,total=SESSIONS*(STEPS*2-1),
              rounds=STEPS,starts=SESSIONS,samples=rows*COST,perRound=COST)
    public(tmp,item)
    tmp.chmod(0o644)
    tmp.replace(target)


def trial_path(folder,rep,style,step):
    key=style if step else 'shared'
    return folder/f'{rep}-{key}-{step+1:02}.gz'


def optimize(a):
    k=a.team
    pool=Pool(BY_KEY[k],read_catalog())
    root,meta=setting(a,pool)
    stats=load_latest(a.panels)
    require((stats['engine'],stats['seedSpace'])==(a.engine,SEED_SPACE),'incorrect base stats')
    panels=stats['panels']
    folder=a.out/k
    folder.mkdir(parents=True,exist_ok=True)
    tally=0
    bench=Bench(a.binary)
    try:
        for rep in range(SESSIONS):
            for style in STYLES[::(-1 if rep%2 else 1)]:
                history=[]
                parents=[root]
                obs=None
                for epoch in range(STEPS):
                    if (a.out/'pause').is_file():
                        print('pause',rep,style,epoch,flush=True)
                        return
                    dst=trial_path(folder,rep,style,epoch)
                    identity=dict(meta=meta,seed=rep,step=epoch,style=style if epoch else 'shared')
                    if not dst.exists():
                        track(a,meta,tally,style)
                        begin=time.monotonic()
                        cpu=time.process_time()
                        chosen,info=decisions(pool,panels,root,parents,obs,history,style,rep,epoch)
                        record=play(bench,pool,root,chosen,info,rep,epoch)
                        store(dst,dict(**identity,row=record,seconds=round(time.monotonic()-begin,4),
                                       pythonSeconds=round(time.process_time()-cpu,4)))
                    obj=inflate(dst)
                    require(all(obj[x]==v for x,v in identity.items()),'changed local search identity')
                    data=obj['row']
                    plans,parents=checked(pool,root,parents,data,rep,epoch,style)
                    if style=='online':
                        encoder=Encoding(pool,panels,plans[0],obs or data['before'])
                        first=data['race'][0]
                        history.append(([encoder.row(q) for q in plans],
                                        [target(row[1],first[0][1]) for row in first]))
                    obs=data['after']
                    if epoch or style==STYLES[rep%2]:
                        tally+=1
                    print(k,rep,style,epoch+1,tally,round(max(s[1] for s in data['race'][-1])),
                          data['selection']['width'],obj['seconds'],flush=True)
        require(tally==SESSIONS*(STEPS*2-1),'wrong total')
        track(a,meta,tally,'complete',True)
        print('complete',k,tally,tally*COST,flush=True)
    finally:
        bench.close()


def parser():
    cli=argparse.ArgumentParser(description=__doc__)
    for item in ('review','panels','binary','out'):
        cli.add_argument('--'+item,type=Path,required=True)
    return cli


if __name__=='__main__':
    p=parser()
    p.add_argument('--team',choices=KEYS,required=True)
    p.add_argument('--label',default='local-a')
    p.add_argument('--public',type=Path)
    a=p.parse_args()
    require(a.label.isascii() and a.label.replace('-','').isalnum(),'invalid label')
    a.engine=digest(a.binary)
    optimize(a)
