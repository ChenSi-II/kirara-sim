"""Joint budget, artifact and action optimization of the seven Nicole teams.

One lane owns a single independent (team, gold). Initial plans are frozen
before a pass starts. Only proposals, never scores, move between budgets.
A final pass can borrow from *completed* joint searches at adjacent budgets
and from compatible teammates. Every nomination is measured again.
"""
import argparse
from collections import Counter
from itertools import islice
from pathlib import Path
from random import Random
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest, inflate
from .duet_duel import collect, guided, load_inputs
from .duet_net import Network
from .duet_search import (N, arguments, change, draw, extend, file_at, measure,
                          run_lanes, script_id, settings, stamp, store, targets, variations, work_at)
from .engine import Bench, SEED_SPACE, Score, stable_seed
from .evolve import family, mutate
from .exchange import match_driver, match_supports
from .feedback import crit_sweep, recharge_ladder, reaction_moves
from .network import NICOLE
from .options import diverse, equipment, spending
from .refit import candidates, variants
from .roster import BY_KEY
from .rules import DURATION, Plan, render, validate
from .run import load_latest
from .search import interleave, search_version
from .support_moves import variations as supports

VERSION='charge-tune-2'
NAMES=('pilot','trace','race','select')
TRIALS=(N,6,12,48)


def unique(plans):
    return list(dict.fromkeys(plans))


def borrow(pool,g,base,source,out,source_mode='tune'):
    """Read only closed joint-search points. Never read the challenge results."""
    key=pool.team.key
    for delta in (1,-1,2,-2):
        other=g-delta
        if not pool.low<=other<=pool.high:
            continue
        doc=inflate(file_at(source,key,other))
        require((doc['team'],doc['gold'],doc['mode'])==(key,other,source_mode),'neighbor provenance')
        for data in doc['options'][:6]:
            p=Plan.decode(data)
            out.append(base._replace(rotation=p.rotation))
            if abs(delta)==1:
                out.extend(pool.step(p,g,delta,True))
    for k in sorted(NICOLE-{key}):
        remote=Pool(BY_KEY[k],pool.catalog)
        price=min(remote.high,max(remote.low,g))
        doc=inflate(file_at(source,k,price))
        require((doc['team'],doc['gold'],doc['mode'])==(k,price,source_mode),'donor provenance')
        for raw in doc['options'][:5]:
            p=Plan.decode(raw)
            out.extend(match_driver(pool.team,base,remote.team,p))
            out.extend(match_supports(pool.team,base,remote.team,p))


def opening(args,pool,g):
    k=pool.team.key
    previous=load_inputs(args.root,pool,g)
    original=inflate(file_at(args.discover,k,g))
    require((original['team'],original['gold'])==(k,g),'first discovery')
    source=previous+[Plan.decode(v) for v in original['options'][:12]]
    row=inflate(file_at(args.corpus,k,g))
    require((row['team'],row['gold'])==(k,g),'ordered discovery')
    for group in row['groups']:
        p=Plan.decode(group['parent'])
        for r in group['picks'][:16]:
            source.append(Plan(p.members,tuple(r)))
            source.append(Plan(previous[0].members,tuple(r)))
    if args.mode in ('final','polish'):
        source_mode='tune' if args.mode=='final' else 'guided'
        anchor=inflate(file_at(args.earlier,k,g))
        require((anchor['team'],anchor['gold'],anchor['mode'])==(k,g,source_mode),'opening provenance')
        best=[Plan.decode(v) for v in anchor['options']]
        source=best[:8]+source[:8]+best[8:]+source[8:]
        neighbors=[]
        borrow(pool,g,best[0],args.earlier,neighbors,source_mode)
        source.extend(neighbors)
    elif args.mode in ('tune','guided'):
        for delta in (1,-1):
            if pool.low<=g-delta<=pool.high:
                near=load_inputs(args.root,pool,g-delta)
                for p in near[:3]:
                    source.extend(pool.step(p,g,delta,True))
    result=unique(source)
    for p in result:
        validate(p,pool.team,pool.catalog,g)
    return result,previous[0]


def catalyst_bases(pool,g,base,initial,rng):
    """One fixed spending split in every feasible driver-price category.

    A free driver and an R1 driver cannot use identical supports at the same
    total gold. Borrow an existing valid price split first. Otherwise, refund
    one actual copy to fund R1 or spend the whole refund on other slots.
    """
    def price(p):
        return p.members[0].weapon in pool.paid[0]

    yield base
    target = not price(base)
    if (target and g==pool.low) or (not target and g>pool.high-5):
        return
    source=next((p for p in initial if price(p)==target),None)
    if source:
        yield source._replace(rotation=base.rotation)
        return
    if target:
        lower=list(pool.step(base,g,-1))
        require(lower,'no support to refund')
        yield rng.choice(lower).change(0,weapon=pool.paid[0][0],refine=1)
    else:
        w=pool.free[0][0]
        p=base.change(0,weapon=w,refine=pool.free_rank(w))
        for _ in range(base.members[0].refine):
            rows=[q for q in pool.step(p,g,1,True) if not price(q)]
            require(rows,'no place to reinvest')
            p=rng.choice(rows)
        yield p


def catalyst_opening(pool,g,base,initial,rng,limit):
    from .catalyst import WEAPONS, spread
    sources=list(catalyst_bases(pool,g,base,initial,rng))
    width=min(56,max(1,limit//(WEAPONS*len(sources))))
    return [p for q in sources for p in spread(pool,g,q,width)],width


def ranking(items):
    return sorted(items,key=lambda p:-items[p][0])


def leaders(ranked,key,count):
    seen=set()
    for p in ranked:
        sig=key(p)
        if sig not in seen:
            seen.add(sig)
            yield p
            if len(seen)>=count:
                break


def stage_pool(pool,values,size):
    rows=ranking(values)
    top=values[rows[0]][0]
    close=[p for p in rows if values[p][0]>.91*top]
    # Auxiliary selectors only retain branches. All rankings at lock use DPS.
    streams=[iter(rows),leaders(rows,lambda p:spending(pool,p),max(2,size//5)),
             leaders(rows,equipment,max(2,size//4)),
             leaders(rows,lambda p:p.members[0].weapon,max(3,size//4)),
             leaders(rows,lambda p:(len(p.rotation),family(p,'yanfei')),size//3),
             leaders(rows,lambda p:(p.rotation[0],p.rotation[4]),size//4),
             leaders(rows,lambda p:tuple(b.artifact for b in p.members),size//6)]
    keep=dict.fromkeys(rows[:max(3,size//3)])
    for idx in (1,2,3,4):
        keep[max(close,key=lambda p:values[p][idx])]=None
    for p in interleave(streams):
        keep[p]=None
        if len(keep)>=size:
            break
    return list(keep)


def typical(pool,g,p,rng):
    """Spend and refund at the same budget in all arms, even at a threshold."""
    slots=list(range(4))
    rng.shuffle(slots)
    return interleave((pool.transfer(p,g,rng),pool.level_moves(p,g),
        interleave(pool.weapons(p,g,i) for i in slots),
        interleave(pool.gear_moves(p,g,i) for i in slots),
        interleave(pool.shifts(p,g,i,rng.choice((1,2,4,7))) for i in slots),
        supports(pool,p),pool.actions(p,rng)))


def build_child(pool,g,p,q,rng):
    x=p
    for _ in range(rng.choice((1,1,1,2,2,3))):
        slot=rng.randrange(4)
        kind=rng.randrange(6)
        if kind==0:
            y=q.members[slot]
            x=x.change(slot,artifact=y.artifact,mains=y.mains,rolls=y.rolls)
            continue
        if kind==1:
            moves=list(pool.weapons(x,g,slot))
        elif kind==2:
            moves=list(pool.gear_moves(x,g,slot))
        elif kind==3:
            moves=list(pool.shifts(x,g,slot,rng.choice((1,2,3,5,8))))
        elif kind==4:
            moves=list(islice(pool.transfer(x,g,rng),20))
        else:
            moves=list(pool.level_moves(x,g))
        if moves:
            x=rng.choice(moves)
    if rng.random()<.35:
        x=x._replace(rotation=q.rotation)
    return x


def perturb(pool,g,elites,donors,rng):
    for i in range(100000):
        p=elites[0] if i%5==0 else rng.choice(elites)
        q=rng.choice(donors if i%11==0 else elites)
        if i%40==13:
            a=pool.seed(g,rng)
            yield a._replace(rotation=q.rotation)
        elif i%12<4:
            yield build_child(pool,g,p,q,rng)
        elif i%12==4:
            yield next(mutate(pool,p,rng))
        elif i%12==5:
            yield draw(pool,p,elites,rng,rng.randrange(65536))
        elif i%12==6:
            yield Plan(p.members,q.rotation)
        else:
            y=change(pool,extend(p,p,rng),extend(q,q,rng),rng)
            yield y if i%12!=7 else build_child(pool,g,y,q,rng)


def seed_for(mode,k,g,phase):
    return stable_seed(SEED_SPACE,VERSION,mode,k,g,phase)


class Trial:
    """Store compact trials, not thousands of simulator configurations in RAM."""
    def __init__(self,args,pool,g,bench,network):
        self.args,self.pool,self.g,self.bench,self.net=args,pool,g,bench,network
        self.rng=Random(seed_for(args.mode,pool.team.key,g,'search'))
        self.state=work_at(args.out,pool.team.key,g)
        self.seeds=[seed_for(args.mode,pool.team.key,g,s) for s in NAMES]
        self.tried=set()
        self.bodies=set()
        self.results=[{} for _ in NAMES]
        self.samples=self.epoch=self.predicted=0
        self.telemetry()

    def telemetry(self):
        stamp(self.state,self.pool.team.key,self.g,self.args.mode,len(self.results[0]),
              self.args.depth,self.epoch,self.args.rounds,self.samples)

    def test(self,p,stage):
        dest=self.results[stage]
        if p in dest or (stage>=2 and p not in self.results[0]) or (stage==3 and p not in self.results[2]):
            return None
        if stage==0:
            if p in self.tried:
                return None
            self.tried.add(p)
            fingerprint=script_id(render(p,self.pool.team,DURATION,1))
            if fingerprint in self.bodies:
                return None
            self.bodies.add(fingerprint)
        n=TRIALS[stage]
        seed=self.seeds[stage]
        validate(p,self.pool.team,self.pool.catalog,self.g)
        if stage==1:
            raw=self.bench.run(render(p,self.pool.team,DURATION,n),n,seed,self.pool.team.goal,True)
            score=Score(raw,seed)
            c=raw['members']
            values=[round(raw['mean'],3),round(raw['success']/max(1,raw['eligible']),5),
                    c[0]['bursts'],c[0]['skills'],c[3]['bursts'],raw['eligible']]
        else:
            score=None
            values=measure(self.bench,self.pool,self.g,p,seed,n)
        self.samples+=n
        dest[p]=values
        if stage==0 and len(dest)%64==0:
            self.telemetry()
        return score

    def add(self,stream,quantity):
        count=len(self.results[0])
        stop=min(self.args.depth,count+quantity)
        if stop<=count:
            return 0
        for n,p in enumerate(stream):
            self.test(p,0)
            if len(self.results[0])>=stop or n>80*quantity+200:
                break
        return len(self.results[0])-count

    def admit(self,stage,size):
        qualified={p:v for p,v in self.results[stage].items() if v[-1]>0}
        require(qualified,'empty eligible pool')
        return stage_pool(self.pool,qualified,size)

    def advice(self,anchor,donors,count):
        if not self.net:
            return
        rng=self.rng
        base=[extend(anchor,p,rng) for p in donors[:14]]
        # Both networks see exactly this budget/build. They can rank actions
        # but cannot compare a change of weapon with a change of constellation.
        stream=variations(self.pool,anchor,donors,base,rng)
        raw=collect(self.pool,anchor,stream,max(512,count*22),set(),False)
        self.predicted+=len(raw)
        yield from guided(self.net,anchor.members,raw,count)

    def refit(self,p,score,wide):
        pool,g=self.pool,self.g
        yield from islice(interleave((recharge_ladder(pool,g,p,score),crit_sweep(pool,g,p,score),
                                      pool.redirect_excess(p,g,score.observations),
                                      pool.balance(p,g,score.observations),
                                      pool.recharge(p,g,score.samples))),44 if wide else 20)
        if wide:
            tests={}
            for i,m in enumerate(p.members):
                for b in islice(variants(m,g,score.observations[i]),20):
                    q=p.change(i,rolls=b.rolls)
                    if q in self.results[0]:
                        tests[q]=self.results[0][q][0]
                    else:
                        yield q
                        if q in self.results[0]:
                            tests[q]=self.results[0][q][0]
            yield from islice(candidates(p,tests),24)
        yield from reaction_moves(pool,p,score)

    def burst(self,initial,leaders,quota):
        pool,g,rng=self.pool,self.g,self.rng
        order=leaders[:3]+rng.sample(leaders,min(6,len(leaders)))
        guide=order[0] if self.epoch%3 else rng.choice(order)
        # Advice and feedback have reserved places. Preserve a large
        # independent mutation stream, even if both model replicas agree.
        start=len(self.results[0])
        chosen=next((p for p in order if p not in self.results[1]),None)
        if chosen:
            score=self.test(chosen,1)
            self.add(self.refit(chosen,score,self.epoch%4==0),quota//3)
        if self.net:
            self.add(self.advice(guide,leaders,max(16,quota//5)),quota//5)
        moves=interleave(typical(pool,g,p,rng) for p in order[:5])
        self.add(moves,quota//5)
        self.add(perturb(pool,g,leaders,initial,rng),quota-len(self.results[0])+start)

    def export(self):
        members,rotations={},{}
        stages=[]
        for result in self.results:
            stages.append([[members.setdefault(p.members,len(members)),
                            rotations.setdefault(p.rotation,len(rotations)),*v] for p,v in result.items()])
        return dict(members=list(members),rotations=list(rotations),stages=stages,
                    samples=self.samples,seeds=self.seeds,predicted=self.predicted)

    def run(self,prepared=None):
        pool,g,args=self.pool,self.g,self.args
        initial,base=opening(args,pool,g) if prepared is None else prepared
        began=time.monotonic()
        warm=max(256,args.depth//10)
        balanced,width=catalyst_opening(pool,g,base,initial,self.rng,warm*2//3)
        self.add(balanced,len(balanced))
        require(len(self.results[0])==len(balanced),'incomplete balanced weapon grid')
        self.add([base,*initial],warm-len(self.results[0]))
        self.add(perturb(pool,g,initial[:16],initial,self.rng),warm-len(self.results[0]))
        curve=[]
        for epoch in range(1,args.rounds+1):
            self.epoch=epoch
            frontier=self.admit(0,36)
            want=warm+(args.depth-warm)*epoch//args.rounds
            self.burst(initial,frontier,want-len(self.results[0]))
            require(len(self.results[0])==want,'search did not attain planned depth')
            top=max(v[0] for v in self.results[0].values() if v[-1])
            curve.append([want,top])
            self.telemetry()
        pool1=self.admit(0,args.race)
        # Keep at least one challenger per eligible weapon through a fresh
        # 12-seed screen. Only the last two stages produce joint proposals.
        eligible=[p for p in ranking(self.results[0]) if self.results[0][p][-1]]
        arms=list(leaders(eligible, lambda p:p.members[0].weapon,20))
        for q in unique([*pool1,*arms,base,*initial[:5]]):
            self.test(q,2)
        self.telemetry()
        pool2=self.admit(2,args.select)
        for q in unique([*pool2,base,*initial[:2]]):
            self.test(q,3)
        keep=self.admit(3,args.select)
        ranked=[p for p in ranking(self.results[3]) if self.results[3][p][-1]]
        routes=list(diverse(pool,ranked,8,ranked[:1]))
        choices=unique([*ranked[:6],*routes,*keep,*self.admit(2,12)])
        return dict(self.export(),version=VERSION,team=pool.team.key,gold=g,mode=args.mode,options=choices,
                    model=self.net.meta['sha256'] if self.net else None,curve=curve,at=int(time.time()),
                    grid=width,arms=len(balanced)//width,
                    seconds=round(time.monotonic()-began,2))


def checked(pool,g,row,mode,depth,rounds,bench=None):
    require((row['team'],row['gold'],row['mode'],row['version'])==(pool.team.key,g,mode,VERSION),
            'different optimization point')
    require(row['seeds']==[seed_for(mode,pool.team.key,g,k) for k in NAMES],'optimization seeds')
    require(len(row['curve'])==rounds and row['curve'][-1][0]==depth and
            len(row['stages'])==len(TRIALS) and len(row['stages'][0])==depth,'incomplete optimization')
    require(sum(len(xs)*n for xs,n in zip(row['stages'],TRIALS))==row['samples'],'sample count')
    members=[Plan.decode([m,[0]*6]).members for m in row['members']]
    rotations=list(map(tuple,row['rotations']))
    require(len(set(members))==len(members) and len(set(rotations))==len(rotations),'plan dictionary')
    measured=[]
    for j,stage in enumerate(row['stages']):
        trials={}
        for mi,ri,*v in stage:
            require(0<=mi<len(members) and 0<=ri<len(rotations),'invalid plan index')
            p=Plan(members[mi],rotations[ri])
            require(p not in trials and 0<v[0]<1e11 and 0<=v[1]<=1 and len(v)==6,'invalid scored trial')
            if bench or j:
                validate(p,pool.team,pool.catalog,g)
            trials[p]=v
        require(j==0 or trials.keys()<=measured[0].keys(),'missing pilot')
        require(j!=3 or trials.keys()<=measured[2].keys(),'missing race')
        measured.append(trials)
        if bench:
            best=max(trials,key=lambda p:trials[p][0])
            require(measure(bench,pool,g,best,row['seeds'][j],TRIALS[j])==trials[best],'nonreproducible rank')
    for n,score in row['curve']:
        require(score==max(y[2] for y in row['stages'][0][:n] if y[-1]),'pilot history')
    pilots=list(measured[0])
    count=row['grid']*row['arms']
    weights=Counter(p.members[0].weapon for p in pilots[:count])
    require(len(weights)==row['arms'] and set(weights.values())=={row['grid']}
            and row['arms']==10*(int(g>pool.low)+int(g<=pool.high-5)),'weapon positions')
    viable={p.members[0].weapon for p,v in measured[0].items() if v[-1]}
    require(viable<={p.members[0].weapon for p in measured[2]},'weapon missed the race')
    options=[Plan.decode(raw) for raw in row['options']]
    winners=[p for p in ranking(measured[3]) if measured[3][p][-1]]
    require(winners and options[:6]==winners[:6] and len(set(options))==len(options)
            and set(options)<=measured[2].keys(),'invalid proposals')
    for p in options:
        validate(p,pool.team,pool.catalog,g)
    return options


def lane(args,jobs):
    net={}
    bench=Bench(args.binary)
    catalog=read_catalog()
    try:
        for k,g in jobs:
            if (args.out/'pause').exists():
                break
            pool=Pool(BY_KEY[k],catalog)
            if args.models and k not in net:
                net[k]=Network(pool,args.models)
            trial=Trial(args,pool,g,bench,net.get(k))
            data=trial.run()
            checked(pool,g,data,args.mode,args.depth,args.rounds)
            store(file_at(args.out,k,g),data)
            stamp(trial.state,k,g,'done',args.depth,args.depth,args.rounds,args.rounds,data['samples'])
            print(data['at'],k,g,data['samples'],data['predicted'],len(data['options']),
                  int(data['samples']/max(.01,data['seconds'])),data['seconds'],flush=True)
    finally:
        bench.close()


def pack(args,jobs):
    catalog=read_catalog()
    seen=set()
    totals=Counter()
    entries=[]
    bench=Bench(args.binary)
    try:
        for k,g in jobs:
            require((k,g) not in seen,'repeated budget')
            seen.add((k,g))
            pool=Pool(BY_KEY[k],catalog)
            row=inflate(file_at(args.out,k,g))
            before=inflate(file_at(args.earlier,k,g))
            old=load_latest(args.earlier/'settings.json')
            model=load_latest(args.models/(k+'.json'))
            require(before['model']==row['model']==model['sha256'],'model changed')
            inputs=checked(pool,g,before,'tune',old['depth'],old['rounds'],bench)
            final=checked(pool,g,row,'final',args.depth,args.rounds,bench)
            options=unique(final+inputs[:12])
            corpus=inflate(file_at(args.corpus,k,g))
            metrics=dict(groups=len(corpus['groups']),warm=corpus['measured'],
                         warmRounds=len(corpus['groups'][0]['rounds'])-1,
                         predicted=row['predicted']+before['predicted'],
                         measured=sum(len(rec['stages'][0]) for rec in (before,row)),
                         rounds=[len(before['curve']),len(row['curve'])],
                         weapons=row['arms'],grids=[before['grid'],row['grid']],
                         sampled=sum(rec['samples'] for rec in (corpus,before,row)),
                         nominees=len(options),model=model['sha256'])
            totals.update({x:v for x,v in metrics.items() if type(v) is int})
            entries.append(dict(team=k,gold=g,options=options,stats=metrics))
            if len(entries)%10==0:
                print(int(time.time()),k,g,len(entries),'checked',flush=True)
    finally:
        bench.close()
    data=dict(version=VERSION,seedSpace=SEED_SPACE,engine=digest(args.binary),phase=3,
              totals=totals,items=entries)
    require(not args.offers.exists(),'do not overwrite offers')
    store(args.offers,data)
    print('checked',len(entries),totals,digest(args.offers),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--mode',choices=('tune','final'),required=True)
    p.add_argument('--models',type=Path)
    p.add_argument('--corpus',type=Path,required=True)
    p.add_argument('--earlier',type=Path)
    p.add_argument('--offers',type=Path)
    p.add_argument('--depth',type=int,default=16384)
    p.add_argument('--rounds',type=int,default=32)
    p.add_argument('--race',type=int,default=128)
    p.add_argument('--select',type=int,default=24)
    args=p.parse_args()
    jobs=targets(args)
    require((args.models or (args.gold and not args.offers)) and ((args.mode=='final')==bool(args.earlier))
            and 1<=args.rounds<=80 and args.depth>=max(512,args.rounds*80)
            and 8<=args.select<=args.race<=args.depth,'run profile')
    require(not args.offers or (args.mode=='final' and args.gold is None),'complete final pass required')
    engine=digest(args.binary)
    for folder in (args.corpus,args.discover,args.root,args.earlier):
        if not folder:
            continue
        data=load_latest(folder/('manifest.json' if folder==args.root else 'settings.json'))
        require(data and data['seedSpace']==SEED_SPACE and data['engine']==engine,'benchmark mismatch')
    models=load_latest(args.models/'settings.json') if args.models else None
    settings(args,dict(version=VERSION,seedSpace=SEED_SPACE,engine=engine,mode=args.mode,depth=args.depth,
                       rounds=args.rounds,race=args.race,select=args.select,models=models,search=search_version(),
                       code=digest(Path(__file__)),duel=digest(Path(__file__).with_name('duet_duel.py')),
                       weapons=digest(Path(__file__).with_name('catalyst.py'))))
    if args.offers:
        pack(args,jobs)
    else:
        run_lanes(args,jobs,lane)


if __name__=='__main__':
    main()
