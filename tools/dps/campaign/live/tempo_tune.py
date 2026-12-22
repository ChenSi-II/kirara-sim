"""Second optimization pass with re-observed party, clock and joint predictions.

The only inputs transferred between prices or passes are legal plans.
The independent policy comparison is not accepted as input. A development
run may use a single non-held point without borrowing; it cannot be packed.
"""
import argparse
from itertools import islice
from pathlib import Path
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_duel import load_inputs
from .duet_follow import branches
from .duet_net import Network
from .duet_search import file_at,run_lanes,settings,stamp,store,targets
from .duet_tune import Trial,checked,opening,perturb,typical,unique
from .engine import Bench
from .network import NICOLE
from .ranker import holdout
from .roster import BY_KEY
from .rules import Plan,validate
from .run import load_latest
from .search import interleave
from .sense_net import Ranker
from .sense_tune import (Guided,VERSION,configuration,parser,validated,weave)
from .tempo_arena import model_for,fingerprint
from .tempo_branch import consensus,cutovers,reserve,stable_leaders,ranked_batch
from .tempo_features import read_clock,time_moves
from .tempo_pool import cycle,proposals

from .stat_routes import bank as axis_bank

VERSION2='joint-pass-2'
LEGACY=('oracle','prism')


def dependencies(args):
    advisor=Ranker(argparse.Namespace(**{**vars(args),'models':args.advisor}))
    return advisor,model_for(argparse.Namespace(tempo=args.tempo,sensor=args.clock,pilot=args.pilot),advisor)


def parent_list(a,pool,g):
    k=pool.team.key
    if a.pilot:
        require(not holdout(pool,g) and a.gold==g,'development cannot see held-out prices')
        doc=inflate(file_at(a.earlier,k,g))
        parents=validated(pool,g,doc,load_latest(a.earlier/'settings.json'))
        original=load_inputs(a.root,pool,g)[0]
    else:
        parents,original=opening(a,pool,g)
    previous=[]
    if k in LEGACY:
        legacy=inflate(file_at(a.legacy,k,g))
        config=load_latest(a.legacy/'settings.json')
        previous=checked(pool,g,legacy,'tune',config['depth'],config['rounds'])[:12]
    refs=unique([parents[0],*previous[:1]])
    return (reserve(parents,previous),original),refs


class Timed(Guided):
    def __init__(self,a,pool,g,bench,policy,advisor,model):
        self.judge=model
        self.snapshots=[]
        self.joint=iter(())
        self.timeline=iter(())
        self.first_add=[]
        self.axes=iter(())
        self.swap=iter(())
        self.guards=[]
        super().__init__(a,pool,g,bench,policy,advisor)

    def admit(self,stage,size):
        rows=super().admit(stage,size)
        if stage==0 and self.results[1]:
            reliable=stable_leaders(*self.results[:2],max(3,size//4))
            # Include six-run checks while preserving freshly discovered leaders.
            rows=unique([*reliable[:2],*rows[:size//3],*reliable,*rows])[:size]
        # Give a low-noise recheck to feasible first additions and one
        # combined loadout before they can lose a two-sample tie.
        if ((stage==0 and size==self.args.race) or (stage==2 and size==self.args.select)) and size>8:
            used=self.results[stage]
            known=[p for p in self.first_add if p in used and used[p][-1]>0]
            keep=known[:min(4,size//4)]
            rows=unique([*rows[:3],*keep,*rows])[:size]
        return rows

    def next_window(self,guide,initial,frontier):
        a,pool,g,rng=self.args,self.pool,self.g,self.rng
        super().next_window(guide,initial,frontier)
        record=self.measured[-1]
        p=record['plan']
        from .sense_features import Party
        ctx=Party(pool.team,p,record,self.advisor.panels)
        clock=read_clock(a.clock,pool,p,record)
        leader=unique([p,*frontier,*initial[:16]])
        seed=rng.randrange(1<<48)
        rows=proposals(pool,g,ctx,clock,leader,seed,a.joint_width,self.tried)
        scores=self.judge.score(ctx,clock,rows,self.advisor,self.net)
        end=next((x for x in self.schedule if x>self.epoch),a.rounds+1)
        window=end-self.epoch
        n=min(a.joint_width-1,max(80,(a.depth//a.rounds)*window//2))
        picks=consensus(pool,rows,scores,n)
        self.joint=iter(picks)
        self.swap=iter(cutovers(pool,g,p,unique([*self.guards,*initial[:6],*frontier])))
        self.timeline=interleave((cycle(p,g,ctx),time_moves(p,clock,rng)))
        # This branch uses direct simulator calls so that an unseen fifth
        # attribute can enter a bank even if neither ranker expects it.
        hints,extras=axis_bank(pool,g,p,record)
        if self.epoch==1:
            self.first_add=list(extras[:4])
        self.axes=iter(extras)
        self.snapshots.append(dict(epoch=self.epoch,seed=seed,n=len(rows),count=n,
                clock=clock,top=picks[:6],source=record['script'],
                statHints=hints,statOptions=len(extras),statIndices=[]))
        self.telemetry()

    def burst(self,initial,frontier,quota):
        rng,pool,g=self.rng,self.pool,self.g
        start=len(self.results[0])
        elite=unique(frontier[:4]+rng.sample(frontier,min(8,len(frontier))))
        main=elite[0]
        # Trace a few leaders on fresh seeds before reusing them for crossover.
        # Measurements are cached in the same trial log as ordinary refits.
        if self.epoch==1:
            protected=[p for p in self.guards if p in self.results[0]]
            for p in protected:
                self.test(p,1)
        guided=[]
        for p in islice((q for q in elite if q not in self.results[1]),4):
            observation=self.test(p,1)
            if observation:
                guided.append((p,observation))
        if self.epoch in self.schedule:
            leaders=stable_leaders(*self.results[:2],8)
            guide=leaders[0] if leaders else main
            self.next_window(guide,initial,frontier)
        # Exact proposals get measured before any mutation. Reserve separate
        # channels for transfers, ER thresholds, timing and independent search.
        def take(name,items,part):
            self.offer(name,items,min(quota+start-len(self.results[0]),max(1,quota*part//100)))
        joint=ranked_batch(self.joint,quota*32//100)
        take('joint',joint,32)
        take('clock',self.timeline,10)
        take('cross',self.swap,5)
        hints=(self.refit(p,m,self.epoch%4==0 and not i) for i,(p,m) in enumerate(guided))
        take('trace',interleave(hints),10)
        take('second',interleave(branches(q)[1] for q in elite[:4]),5)
        size=min(len(self.pending),max(1,quota*10//100))
        picks=[self.pending.pop() for _ in range(size)]
        take('gear',weave(picks,elite),10)
        take('policy',self.advice(main if self.epoch%3 else rng.choice(elite),frontier,max(16,quota//10)),10)
        # Draw only from the local-move quota, preserving the original
        # action, timing, network and independent proposal budgets.
        left=max(0,min(quota+start-len(self.results[0]),max(1,quota*6//100)))
        offset=len(self.results[0])
        self.offer('axis',self.axes,min(left,max(1,quota*4//100)))
        end=len(self.results[0])
        self.snapshots[-1]['statIndices'].extend(range(offset,end))
        self.offer('local',interleave(typical(pool,g,q,rng) for q in elite[:4]),left-(end-offset))
        take('recombine',cutovers(pool,g,main,elite[1:]),4)
        self.offer('explore',perturb(pool,g,frontier,initial,rng),quota+start-len(self.results[0]))

    def run(self):
        start=time.monotonic()
        prepared,self.guards=parent_list(self.args,self.pool,self.g)
        row=Trial.run(self,prepared)
        row.update(algorithm=VERSION,party=self.advisor.info['weights'],windows=self.windows,
             refresh=self.measured,probes=self.probe_samples,acquired=self.attribution,
             proposed=sum(r['n'] for r in self.windows),seconds=round(time.monotonic()-start,3),
             route=VERSION2,tempo=self.judge.info['weights'],snapshots=self.snapshots,
             scored=sum(t['n'] for t in self.snapshots),protected=self.guards,pilot=self.args.pilot)
        return row


def protected(row,pool):
    plans=[Plan.decode(x) for x in row['protected']]
    def decode(i,j,*v):
        return Plan.decode([row['members'][i],row['rotations'][j]])
    locked={fingerprint(decode(*r),pool) for r in row['stages'][3]}
    require(plans and len(plans)<=1+int(pool.team.key in LEGACY) and
            all(fingerprint(p,pool) in locked for p in plans),'omitted a protected leader')
    return plans


def verified(pool,g,row,cfg,bench=None,allow_pilot=False):
    require(cfg['mode']=='polish' and row.get('route')==cfg['route']==VERSION2 and
            row['tempo']==cfg['tempo'] and row['pilot']==cfg['pilot'] and
            (allow_pilot or not row['pilot']),'unverified timing policy')
    picks=validated(pool,g,row,cfg,bench)
    require(row['scored']==4*cfg['jointWidth'] and len(row['snapshots'])==4 and
            row['acquired']['joint']>0 and row['acquired']['clock']>0,'missing tempo proposals')
    tested=set()
    for data,f in zip(row['snapshots'],row['refresh']):
        clock=data['clock']
        require(data['source']==f['script'] and data['epoch']==f['epoch'] and
                data['n']==cfg['jointWidth'] and 6<=data['count']<data['n'] and
                len(data['top'])==6 and clock['n']==f['n'] and
                clock['details']['vapes']<=clock['details']['eligible'] and
                sum(t['frames'] for t in clock['inputs'].values())==f['n']*7200,
                'missing or inconsistent timing snapshot')
        for raw in data['top']:
            validate(Plan.decode(raw),pool.team,pool.catalog,g)
        p=Plan.decode(f['plan'])
        hints,moves=axis_bank(pool,g,p,f)
        require(data['statHints']==hints and data['statOptions']==len(moves),
                'unverified stat opening')
        full=set(moves)
        for i in data['statIndices']:
            require(type(i) is int and 0<=i<len(row['stages'][0]) and i not in tested,
                    'incorrect stat trial position')
            m,r,*_=row['stages'][0][i]
            q=Plan.decode([row['members'][m],row['rotations'][r]])
            require(q in full,'unmeasured or mismatched stat proposal')
            tested.add(i)
    require(len(tested)==row['acquired'].get('axis',0),'incorrect stat proposal count')
    for p in protected(row,pool):
        validate(p,pool.team,pool.catalog,g)
    return picks


def lane(a,jobs):
    catalog=read_catalog()
    advisor,model=dependencies(a)
    nets={}
    bench=Bench(a.binary)
    cfg=load_latest(a.out/'settings.json')
    try:
        for k,g in jobs:
            if (a.out/'pause').exists():
                break
            pool=Pool(BY_KEY[k],catalog)
            if k not in nets:
                nets[k]=Network(pool,a.models)
            trial=Timed(a,pool,g,bench,nets[k],advisor,model)
            row=trial.run()
            verified(pool,g,row,cfg,bench if a.pilot else None,a.pilot)
            total=row['samples']+row['probes']
            store(file_at(a.out,k,g),row)
            stamp(trial.state,k,g,'done',a.depth,a.depth,a.rounds,a.rounds,total)
            print(row['at'],k,g,total,row['predicted'],row['proposed'],row['scored'],row['seconds'],
                  dict(row['acquired']),flush=True)
    finally:
        bench.close()


def config(a):
    require(a.mode=='polish' and a.earlier and a.legacy and 1024<=a.joint_width<=16384,
            'requires both previous runs')
    cfg=configuration(a)
    advisor,model=dependencies(a)
    require(model.info['origin']['source']==digest(a.earlier/'settings.json') and
            model.info['origin']['sensor']==digest(a.clock),'different clock or source')
    if not a.pilot:
        catalog=read_catalog()
        count=0
        for key in NICOLE:
            pool=Pool(BY_KEY[key],catalog)
            for g in range(pool.low,pool.high+1):
                require(file_at(a.earlier,key,g).is_file() and
                        (key not in LEGACY or file_at(a.legacy,key,g).is_file()),'incomplete previous pass')
                count+=1
        require(count==225 and not model.info['pilot'],'training incomplete')
    else:
        require(a.gold is not None and len(a.teams.split(','))==1,'one development case')
    cfg.update(tempo=model.info['weights'],clock=digest(a.clock),jointWidth=a.joint_width,
               route=VERSION2,pilot=a.pilot,earlier=digest(a.earlier/'settings.json'),
               old=digest(a.legacy/'settings.json'))
    cfg['code'].update({s:digest(Path(__file__).with_name(s+'.py')) for s in
        ('tempo_tune','tempo_branch','tempo_pool','tempo_arena','tempo_features','tempo_net','stat_routes')})
    return cfg


def main():
    p=parser()
    p.add_argument('--clock',required=True,type=Path)
    p.add_argument('--tempo',required=True,type=Path)
    p.add_argument('--joint-width',type=int,default=8192)
    p.add_argument('--pilot',action='store_true')
    a=p.parse_args()
    jobs=targets(a)
    settings(a,config(a))
    run_lanes(a,jobs,lane)


if __name__=='__main__':
    main()
