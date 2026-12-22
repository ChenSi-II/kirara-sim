"""Build recommendations after freezing the search comparisons.

All spending vectors, including those that lost an earlier short screen,
are revisited. The practical search can use historical configurations.
A cold control, the earlier champion and a one-gold rollback are evaluated
without using their validation outputs in candidate generation.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
import argparse
import gzip
import json
import time

from ..model import require
from .engine import Bench,Score,stable_seed
from .party_challenge import SERIES as SOURCE,COHORTS,validate
from .party_deep import read
from .party_gear import setup,build,budgets
from .party_joint import exchange,fresh,gear,shuffle_supports
from .party_kits import kits
from .party_pilot import write
from .party_refine import fingerprint,local_offers
from .party_strings import compile_plan,portable,summarize
from .rules import Plan,allocation
from .run import encode,public

SERIES='yanfei-payment-revisit-2'
RACE=((256,3),(16,24),(4,128))
POLISH=((192,4),(16,16),(4,96))
ROUNDS=14
PRE=512
CHOOSE=512
VERIFY=2048
SWAPS=1024
FINALISTS=4


def seed(k,*parts):
    return stable_seed(SERIES,k,*parts)


def cost(pool,p):
    return allocation(p,pool.team.names,pool.catalog)


def weapons(pool,b,i):
    return pool.paid[i] if b[2*i+1] else pool.free[i]


def adjust(pool,p,b,donor=None):
    """Apply a different price while keeping actual artifacts when possible."""
    for i,member in enumerate(p.members):
        g,w=b[2*i:2*i+2]
        allowed=weapons(pool,b,i)
        cons=g-1+pool.free_c1[i] if g else 6
        name=member.weapon
        if name not in allowed:
            source=donor.members[i].weapon if donor else None
            name=source if source in allowed else allowed[0]
        p=pool.switch_weapon(p,4,i,name,w or pool.free_rank(name))
        p=p.change(i,cons=cons)
    require(cost(pool,p)==b,'unable to apply payment')
    return p


def transfer(pool,b,ranked,rng):
    """Try every driver weapon of this price, plus crossed stat and motion edits."""
    fixed=[p for p,_ in ranked if cost(pool,p)==b]
    refs=[p for p,_ in ranked[:6]]
    anchor=fixed[0] if fixed else build(pool,b)
    for p in fixed[:3]:
        yield p,'kept'
    for p in refs:
        yield adjust(pool,p,b,anchor),'retarget'
        yield anchor._replace(rotation=p.rotation),'rotation'
    for p in (adjust(pool,refs[0],b,anchor),anchor):
        for i in range(4):
            for w in weapons(pool,b,i):
                q=pool.switch_weapon(p,4,i,w,b[i*2+1] or pool.free_rank(w))
                yield q,'weapon'
                if i==0:
                    for code in pool.roles[0].mains:
                        mains,rolls=pool.gear(0,4,w,q.members[0].artifact,code)
                        yield q.change(0,mains=mains,rolls=rolls),'main'
    # Each parent can donate one member's equipment to the common rotation.
    for donor in refs:
        q=adjust(pool,donor,b,anchor)
        for i in range(4):
            yield Plan(q.members[:i]+(anchor.members[i],)+q.members[i+1:],q.rotation),'swap'
    options=budgets(tuple(pool.chars),4)
    stream=local_offers(pool,ranked[:6],options,rng)
    for j in range(RACE[0][0]*40):
        ref,s=rng.choice(ranked[:6])
        q=adjust(pool,ref,b,build(pool,b,rng))
        if j%7 in (0,1):
            q=exchange(pool,q,adjust(pool,rng.choice(refs),b,anchor),rng)
            label='cross'
        elif j%7==2:
            q=shuffle_supports(pool,q,rng)
            if rng.random()<.3:
                q=fresh(pool,q,rng)
            label='charge'
        elif j%7==3:
            q=gear(pool,q,s,options,rng)
            label='gear'
        else:
            q,label=next(stream)
        yield portable(pool.team,adjust(pool,q,b,anchor)),label


def remove_one(pool,p):
    """Exactly one paid copy, without retuning stats or changing the rotation."""
    for i,b in enumerate(p.members):
        if pool.chars[i] and b.cons>pool.free_c1[i]:
            yield p.change(i,cons=b.cons-1),i*2
        if b.weapon in pool.paid[i]:
            if b.refine>1:
                yield p.change(i,refine=b.refine-1),i*2+1
            else:
                for item in pool.free[i]:
                    yield p.change(i,weapon=item,refine=pool.free_rank(item)),i*2+1


def compact_plans(pool,stream,n):
    items={}
    for p,tag in stream:
        h=fingerprint(pool,p)
        items.setdefault(h,(p,tag))
        if len(items)==n:
            break
    require(len(items)==n,'proposal generator exhausted')
    return items


def swatches(pool,prices,catalog):
    """Keep the artifacts, rotation, constellations and expenditure fixed within each panel."""
    seen=set()
    for h in prices:
        p=Plan.decode(catalog[h]['plan'])
        b=cost(pool,p)
        tier='paid' if b[1] else 'free'
        if tier in seen:
            continue
        seen.add(tier)
        for w in weapons(pool,b,0):
            q=pool.switch_weapon(p,4,0,w,b[1] or pool.free_rank(w),adjust=False)
            require(cost(pool,q)==b,'changed payment during catalyst swap')
            yield tier,h,q


def ranking(key,pool,entries,reference,bench,progress):
    ledger=Counter()
    allocation_set=budgets(tuple(pool.chars),4)
    scores={}
    archive={}
    labels={}
    def remember(p,tag):
        h=fingerprint(pool,p)
        archive.setdefault(h,p)
        labels.setdefault(h,[]).append(tag)
        return h
    by_id={t['id']:remember(Plan.decode(t['plan']),t['id']) for t in entries}

    def play(p,qty,phase,*stream,g=4,detail=False):
        cfg=compile_plan(pool,p,qty,gold=g)
        s=seed(key,phase,*stream)
        raw=bench.run(cfg,qty,s,'vaporize',detail)
        ledger[phase]+=qty
        return Score(raw,s)

    # Re-score all inputs on a new sample. Do not consult prior validations.
    for i,(h,p) in enumerate(archive.items(),1):
        scores[h]=play(p,PRE,'input')
        if i==1 or i%6==0 or i==len(archive):
            progress(i,len(archive),'input')
    initial=sorted(scores,key=lambda h:-scores[h].mean)
    training=[(archive[h],scores[h]) for h in initial]
    cold=[by_id['start-'+str(i)] for i in (1,2,3) if 'start-'+str(i) in by_id]
    picked={'first':cold[0],'restart':max(cold,key=lambda h:scores[h].mean),'input':initial[0]}
    if 'legacy-1' in by_id:
        picked['legacy']=by_id['legacy-1']
    for label,tag in [('original','original'),('hybrid','cross-126')]:
        if tag in by_id:
            picked[label]=by_id[tag]
    warm=[by_id['warm-'+str(i)] for i in (1,2,3) if 'warm-'+str(i) in by_id]
    if warm:
        picked['inherited']=max(warm,key=lambda h:scores[h].mean)
        # Which spends the exploration budget better? Compare a single 64-gen
        # run to the independent pick among the three 16-gen runs. Their
        # 512-game tie break was already paid for in the input phase.
        mid=[by_id[f'start-{i}-mid'] for i in (1,2,3)]
        picked['mid']=mid[0]
        picked['midRestart']=max(mid,key=lambda h:scores[h].mean)
    progress(0,len(allocation_set),'search')
    archive_rank={h:scores[h].mean for h in initial}

    def race(offers,phase,j,budget,keep):
        items=compact_plans(pool,offers,budget[0][0])
        ids=list(items)
        require(set(keep)<=set(ids),'protected plan missing')
        trace=[]
        for depth,(m,qty) in enumerate(budget):
            chosen=list(dict.fromkeys([*keep,*ids]))[:m]
            require(len(chosen)==m and set(keep)<=set(chosen),'short screen')
            measured={h:play(items[h][0],qty,phase,j,depth) for h in chosen}
            ids=sorted(measured,key=lambda h:-measured[h].mean)
            trace.append([(h,measured[h].mean) for h in ids])
        outcome=[(items[h][0],measured[h]) for h in ids]
        return outcome,dict(race=trace,keep=keep,tags=dict(Counter(t for p,t in items.values())),
                            offers=[[p,t] for p,t in items.values()],
                            drivers={h:p.members[0].weapon for h,(p,_) in items.items()},
                            weapons=sorted({p.members[0].weapon for p,t in items.values()}))

    trace=[]
    podium=[]
    for j,b in enumerate(allocation_set):
        rng=Random(seed(key,'allocation',j))
        keep=[h for h in initial if cost(pool,archive[h])==b][:1]
        pop,log=race(transfer(pool,b,training,rng),'payment',j,RACE,keep)
        require(set(weapons(pool,b,0))==set(log['weapons']) and all(cost(pool,p)==b for p,s in pop),
                'missing catalyst experiment')
        log.update(cost=b)
        trace.append(log)
        for i,(p,s) in enumerate(pop[:2]):
            h=remember(p,f'payment-{j+1}-{i+1}')
            podium.append((p,s))
        progress(j+1,len(allocation_set),'search')

    # Local rounds can move a gold copy. The original top input stays eligible.
    pop=sorted(podium,key=lambda v:-v[1].mean)[:5]
    pop=[pop[0],training[0],*pop[1:]]
    polish=[]
    for j in range(ROUNDS):
        rng=Random(seed(key,'polish',j))
        def offers():
            for p,s in [pop[0],training[0],*pop[1:]]:
                yield p,'incumbent'
            yield from local_offers(pool,pop,allocation_set,rng)
        keep=list(dict.fromkeys([fingerprint(pool,pop[0][0]),initial[0]]))
        pop,log=race(offers(),'polish',j,POLISH,keep)
        for i,(p,s) in enumerate(pop[:2]):
            remember(p,f'polish-{j+1}-{i+1}')
        polish.append(log)
        progress(j+1,ROUNDS,'polish')
    merits={}
    for j,(h,p) in enumerate(archive.items(),1):
        merits[h]=play(p,CHOOSE,'choice').mean
        if j==1 or j%8==0 or j==len(archive):
            progress(j,len(archive),'choose')
    ordered=sorted(merits,key=lambda h:-merits[h])
    finalists=ordered[:FINALISTS]
    rerank={h:play(archive[h],1024,'rerank').mean for h in finalists}
    chosen=max(finalists,key=rerank.get)
    # The winner is locked using selection samples. Retain a configuration
    # for every other legal expenditure vector, without peeking at the test.
    per={}
    for h in [chosen,*ordered]:
        per.setdefault(cost(pool,archive[h]),h)
    require(set(per)==set(allocation_set),'incomplete final prices')
    picked['winner']=chosen
    primary=archive[chosen]
    previous=[(p,ix,play(p,128,'withdraw',g=3).mean) for p,ix in remove_one(pool,primary)]
    rollback,ix,score=max(previous,key=lambda r:r[2])
    diff=tuple(x-y for x,y in zip(cost(pool,primary),cost(pool,rollback)))
    require(diff==tuple(int(i==ix) for i in range(8)),'withdrawal not exactly one unit')
    lock=dict(key=key,version=SERIES,source=reference,picked=picked,prices=list(per.values()),
              catalog={h:dict(plan=archive[h],tags=labels[h],score=merits[h]) for h in archive},
              inputs=archive_rank,rerank=rerank,withdraw=previous,axis=ix,before=rollback,ledger=dict(ledger))
    return lock,dict(payment=trace,polish=polish)


def verify(pool,lock,bench,notify):
    ids=list(dict.fromkeys([*lock['prices'],*lock['picked'].values()]))
    key=lock['key']
    score={}
    s=seed(key,'held')
    for j,h in enumerate([*ids,'before']):
        g=3 if h=='before' else 4
        p=Plan.decode(lock['before'] if g==3 else lock['catalog'][h]['plan'])
        config=compile_plan(pool,p,VERIFY,gold=g)
        raw=bench.run(config,VERIFY,s,'vaporize',True)
        row=summarize(pool,p,raw,s)
        row['values']=raw['values']
        row['digest']=sha256(compile_plan(pool,p,1,gold=g).encode()).hexdigest()
        require(g==3 or h==row['digest'],'different locked script')
        score[h]=row
        notify(j+1,len(ids)+1,'verify')
    # Pure swaps are independent of both the screen and the final selection.
    # They do not change which catalyst goes on the leaderboard.
    swaps=list(swatches(pool,lock['prices'],lock['catalog']))
    fixed=[]
    s=seed(key,'swap')
    for j,(tier,h,p) in enumerate(swaps,1):
        raw=bench.run(compile_plan(pool,p,SWAPS),SWAPS,s,'vaporize',True)
        row=summarize(pool,p,raw,s)
        row.update(values=raw['values'],digest=fingerprint(pool,p),tier=tier,ref=h)
        fixed.append(row)
        notify(j,len(swaps),'swap')
    return dict(version=SERIES,key=key,lock=sha256(encode(lock)).hexdigest(),
                results=score,fixed=fixed,ledger=dict(**lock['ledger'],verify=VERIFY*len(score),
                                                     swaps=SWAPS*len(fixed)))


def main(source,out,folder):
    c=setup(kits())
    doc=read(source)
    require(doc['version']==SOURCE and doc['cohort'] in COHORTS,'unrecognized collection')
    batch=doc['cohort']
    dest=folder/f'kirara-scout-practical-{batch}.js' if folder else None
    if dest and dest.exists():
        last=read(dest)[0]
        require((last['series'],last['batch'])==(SERIES,batch),'foreign output')
    out.mkdir(exist_ok=True)
    sig=sha256(source.read_bytes()).hexdigest()
    if (out/'source.json').exists():
        require((out/'source.json').read_bytes()==source.read_bytes(),'source changed')
    else:
        (out/'source.json').write_bytes(source.read_bytes())
    bench=Bench(Path('../dpsbench120'))
    rows=[]
    def notify(n,total,phase):
        if dest:
            info=dict(series=SERIES,batch=batch,at=int(time.time()),team='+'.join(sorted(pool.team.names[1:])),
                      n=n,total=total,phase=phase,count=len(doc['teams']),rows=rows)
            public(dest,info)
            dest.chmod(0o644)
    try:
        for k,entries in doc['teams'].items():
            pool,plans=validate(k,entries,c,batch)
            start=time.monotonic()
            path=out/(k+'-lock.json')
            trace=out/(k+'-trace.gz')
            final=out/(k+'.gz')
            print('begin',k,len(entries),flush=True)
            if not path.exists():
                notify(0,len(set(cost(pool,p) for p in plans)),'start')
                lock,detail=ranking(k,pool,entries,sig,bench,notify)
                trace.write_bytes(gzip.compress(encode(detail),mtime=0))
                lock['trace']=sha256(trace.read_bytes()).hexdigest()
                write(path,lock)
            lock=read(path)
            require(lock['version']==SERIES and lock['source']==sig and
                    lock['trace']==sha256(trace.read_bytes()).hexdigest(),'different study')
            if not final.exists():
                summary=verify(pool,lock,bench,notify)
                summary['seconds']=round(time.monotonic()-start,2)
                tmp=final.with_suffix('.tmp')
                tmp.write_bytes(gzip.compress(encode(summary),compresslevel=3,mtime=0))
                tmp.replace(final)
            summary=json.loads(gzip.decompress(final.read_bytes()))
            require(summary['lock']==sha256(encode(lock)).hexdigest(),'changed lock')
            view={m:summary['results'][h]['dps'] for m,h in lock['picked'].items()}
            rows.append(dict(key='+'.join(sorted(pool.team.names[1:])),values=view,prices=len(lock['prices'])))
            notify(1,1,'complete')
            print('verified',k,view,len(lock['prices']),sum(summary['ledger'].values()),flush=True)
        print('done',batch,len(rows),flush=True)
    finally:
        bench.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('source',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    main(a.source,a.out,a.public)
