"""Alternating party measurement, gear proposals and action evolution.

The initial run is independent of legacy joint winners. A cross-budget pass
can use the completed nominees, never their scores, as additional parents.
Official validation campaigns are deliberately not command-line inputs.
"""
import argparse
from collections import Counter
from itertools import islice
from pathlib import Path
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_follow import branches
from .duet_net import Network
from .duet_search import arguments,file_at,run_lanes,settings,stamp,store,targets
from .duet_tune import (Trial,checked,opening,perturb,typical,unique,ranking)
from .engine import Bench,SEED_SPACE
from .perception import token
from .perception_features import vector
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import load_latest
from .search import interleave,search_version
from .sense_frontier import VERSION,OBSERVE,refresh,candidates,order_candidates,key_seed
from .sense_net import Ranker

MODES=('guided','polish')


def refresh_epochs(rounds):
    return [1+rounds*i//4 for i in range(4)]


def prior(args,pool,g):
    source,anchor=opening(args,pool,g)
    if args.mode=='polish' and args.legacy:
        # The first pass has already closed before legacy plans can be read.
        # Pick only complete legacy teams, at the same exact spending.
        path=file_at(args.legacy,pool.team.key,g)
        if path.exists():
            old=inflate(path)
            require((old['team'],old['gold'],old['mode'])==(pool.team.key,g,'tune'),
                    'invalid legacy joint source')
            extra=[Plan.decode(x) for x in old['options'][:12]]
            for q in extra:
                validate(q,pool.team,pool.catalog,g)
            source=unique([*source[:8],*extra,*source[8:]])
    return source,anchor


def weave(builds,actions):
    for i,q in enumerate(builds):
        if i%4==0:
            yield q
        elif i%4==1:
            yield q._replace(rotation=actions[0].rotation)
        else:
            yield q._replace(rotation=actions[i%len(actions)].rotation)


class Guided(Trial):
    def __init__(self,args,pool,g,bench,policy,advisor):
        self.advisor=advisor
        self.measured=[]
        self.windows=[]
        self.pending=[]
        self.probe_samples=0
        self.schedule=refresh_epochs(args.rounds)
        self.attribution=Counter()
        super().__init__(args,pool,g,bench,policy)

    def telemetry(self):
        stamp(self.state,self.pool.team.key,self.g,self.args.mode,len(self.results[0]),
              self.args.depth,self.epoch,self.args.rounds,self.samples+self.probe_samples)

    def offer(self,source,stream,limit):
        if limit<=0:
            return
        n=self.add(stream,limit)
        self.attribution[source]+=n

    def next_window(self,guide,initial,frontier):
        args,pool,g=self.args,self.pool,self.g
        i=self.epoch
        if i==1 and args.mode=='guided':
            # Always use the original third-round gear, not a trial label.
            ctx=self.advisor.context(pool,g)
        else:
            if i==1:
                guide=initial[0]
            else:
                # Use a measured survivor from the current trace when
                # possible, instead of only following a lucky two-seed max.
                recent=ranking(self.results[1])
                ready=[p for p in recent if self.results[1][p][-1]]
                if ready:
                    guide=ready[0] if len(self.windows)%2 else guide
            ctx,record=refresh(self.advisor,self.bench,args.sensor,pool,g,guide,args.mode,i)
            self.measured.append(record)
            self.probe_samples+=record['samples']
            self.telemetry()
        planned=args.gear_width
        rows=candidates(pool,g,ctx,[*frontier,*initial],self.rng,planned)
        scores=self.advisor.predict(ctx,rows)
        until=next((k for k in self.schedule if k>i),args.rounds+1)
        n=min(len(rows)-1,max(96,(until-i)*max(10,args.depth//args.rounds//3)))
        picks=order_candidates(pool,ctx,rows,scores,n)
        self.pending=list(reversed(picks))
        self.windows.append(dict(epoch=i,plan=ctx.plan,n=planned,top=picks[:4],count=n))

    def burst(self,initial,frontier,quota):
        rng,pool,g=self.rng,self.pool,self.g
        elite=frontier[:3]+rng.sample(frontier,min(7,len(frontier)))
        lead=elite[0] if self.epoch%3 else rng.choice(elite)
        start=len(self.results[0])
        if self.epoch in self.schedule:
            self.next_window(lead,initial,frontier)
        # Preserve an independent exploration stream even if both models
        # propose the same current weapon, player order and crit split.
        traced=next((q for q in elite if q not in self.results[1]),None)
        if traced is not None:
            score=self.test(traced,1)
            hints=self.refit(traced,score,self.epoch%4==0)
            self.offer('trace',hints,quota//6)
        self.offer('second',interleave(branches(q)[1] for q in elite[:4]),min(18,quota//12))
        # The gear model always scores at a fixed rotation. Crossover and
        # adjacent-action changes below are evaluated by the actual engine.
        size=min(len(self.pending),max(1,quota//4))
        picks=[self.pending.pop() for _ in range(size)]
        self.offer('gear',weave(picks,elite),size)
        opt=picks[0] if picks and self.epoch%2==1 else lead
        self.offer('policy',self.advice(opt,frontier,max(16,quota//5)),quota//5)
        self.offer('local',interleave(typical(pool,g,p,rng) for p in elite[:4]),quota//9)
        self.offer('explore',perturb(pool,g,frontier,initial,rng),quota-len(self.results[0])+start)

    def run(self):
        start=time.monotonic()
        previous=prior(self.args,self.pool,self.g)
        body=super().run(previous)
        body.update(algorithm=VERSION,party=self.advisor.info['weights'],windows=self.windows,
                    refresh=self.measured,probes=self.probe_samples,acquired=self.attribution,
                    proposed=sum(r['n'] for r in self.windows),seconds=round(time.monotonic()-start,3))
        return body


def validated(pool,g,record,settings,bench=None):
    """Verify every refresher, engine budget, stage order and active leader."""
    cfg=settings
    mode=cfg['mode']
    require((record.get('algorithm'),record.get('party'),record.get('mode'))==
            (VERSION,cfg['party'],mode) and mode in MODES,'different joint study')
    windows=record['windows']
    times=refresh_epochs(cfg['rounds'])
    require([r['epoch'] for r in windows]==times and
            record['proposed']==sum(r['n'] for r in windows)==4*cfg['gearWidth'],'missing gear window')
    fresh=record['refresh']
    start=int(mode=='guided')
    require([r['epoch'] for r in fresh]==times[start:] and
            sum(x['samples'] for x in fresh)==record['probes'],'wrong observations')
    for r in windows:
        require(0<r['count']<r['n'] and len(r['top'])==4,'empty window')
        x=Plan.decode(r['plan'])
        validate(x,pool.team,pool.catalog,g)
        for data in r['top']:
            p=Plan.decode(data)
            validate(p,pool.team,pool.catalog,g)
            require(x.rotation==p.rotation,'scored with different inputs')
    for r,w in zip(fresh,windows[start:]):
        q=Plan.decode(r['plan'])
        require(Plan.decode(w['plan'])==q and r['seed']==key_seed(mode,pool.team.key,g,r['epoch']) and
                r['n']==OBSERVE and len(r['probes'])>=32 and r['samples']==OBSERVE*(1+len(r['probes']))
                and r['script']==token(render(q,pool.team,DURATION,OBSERVE))
                and [vector(t) for t in r['actors']]==r['vectors'],'incorrect observation')
    extra=record['acquired']
    require(sum(extra.values())==cfg['depth']-max(256,cfg['depth']//10) and
            all(extra[name]>0 for name in ('gear','policy','explore')),'no independent branch')
    return checked(pool,g,record,mode,cfg['depth'],cfg['rounds'],bench)


def lane(args,jobs):
    catalog=read_catalog()
    advisor=Ranker(argparse.Namespace(**{**vars(args),'models':args.advisor}))
    policies={}
    bench=Bench(args.binary)
    config=load_latest(args.out/'settings.json')
    try:
        for k,g in jobs:
            if (args.out/'pause').is_file():
                break
            pool=Pool(BY_KEY[k],catalog)
            if k not in policies:
                policies[k]=Network(pool,args.models)
            trial=Guided(args,pool,g,bench,policies[k],advisor)
            result=trial.run()
            validated(pool,g,result,config)
            total=result['samples']+result['probes']
            store(file_at(args.out,k,g),result)
            stamp(trial.state,k,g,'done',args.depth,args.depth,args.rounds,args.rounds,total)
            print(result['at'],k,g,total,result['predicted'],result['proposed'],result['seconds'],
                  result['acquired'],flush=True)
    finally:
        bench.close()


def configuration(args):
    require((args.mode=='polish')==bool(args.earlier) and (not args.legacy or args.mode=='polish')
            and args.depth>=max(1024,args.rounds*90) and 8<=args.rounds<=80 and
            8<=args.select<=args.race<=args.depth and 1024<=args.gear_width<=16384,'invalid joint run')
    model=Ranker(argparse.Namespace(**{**vars(args),'models':args.advisor}))
    engine=digest(args.binary)
    require(engine==model.info['engine'] and digest(args.sensor)==model.info['source']['profiles']['sensor'],
            'prediction and observation engine mismatch')
    for folder in (args.corpus,args.discover,args.root,args.earlier,args.legacy):
        if not folder:
            continue
        d=load_latest(folder/('manifest.json' if folder==args.root else 'settings.json'))
        require(d and d['engine']==engine and d['seedSpace']==SEED_SPACE,'sources no longer agree')
        if folder==args.earlier:
            require(d['party']==model.info['weights'] and d['mode']=='guided','unverified earlier search')
    return dict(algorithm=VERSION,seedSpace=SEED_SPACE,engine=engine,mode=args.mode,depth=args.depth,
                rounds=args.rounds,race=args.race,select=args.select,gearWidth=args.gear_width,
                search=search_version(),models=load_latest(args.models/'settings.json'),
                party=model.info['weights'],legacy=bool(args.legacy),
                code={s:digest(Path(__file__).with_name(s+'.py')) for s in
                      ('sense_frontier','sense_tune','duet_tune','duet_duel','duet_follow','catalyst')})


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--mode',choices=MODES,required=True)
    for key in ('models','corpus','profiles','data','advisor','panels','sensor'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--earlier',type=Path)
    p.add_argument('--legacy',type=Path)
    p.add_argument('--depth',type=int,default=8192)
    p.add_argument('--rounds',type=int,default=32)
    p.add_argument('--race',type=int,default=128)
    p.add_argument('--select',type=int,default=24)
    p.add_argument('--gear-width',type=int,default=3072)
    return p


if __name__=='__main__':
    args=parser().parse_args()
    cfg=configuration(args)
    jobs=targets(args)
    settings(args,cfg)
    run_lanes(args,jobs,lane)
