"""Same-budget direct vs online polishing of fresh four-gold searches.

Every team starts from its first cold 64-generation nomination. Inputs are
restricted to the pre-verification lock and static metadata. No warm sample,
score, previously trained weights or other team's observations are used.
"""
import argparse
from collections import Counter
from hashlib import sha256
import gzip
from pathlib import Path
from random import Random
import time

from ..model import require
from .duet_search import extend
from .engine import Bench,Score,stable_seed
from .four_online import Encoding,action,observation,hot,rank,target
from .party_clock import SENSOR
from .party_deep import read
from .party_gear import setup,budgets
from .party_kits import kits
from .party_pilot import write
from .party_refine import local_offers,fingerprint
from .party_scale import PAIRS, EXTRA, STAGES, WIDTH as BASE, team_pool, VERSION as SOURCE
from .party_strings import compile_plan, summarize, portable
from .perception import profile_run
from .rules import Plan
from .run import encode, public
from .sense_sheet import sheet_key, verify_base

VERSION='automatic-four-online-1'
ROUNDS=12
WIDTH=1024
BUDGET=((192,4),(16,16),(4,96))
SHARED=96
FINAL=2048
MODES=('direct','online')
PUBLIC='kirara-scale-polish-1.js'
SEED='first-cold-64'
COST=sum(n*m for n,m in BUDGET)


def start_point(path,key):
    # Do not open the verification summary, even to discover whether
    # a different checkpoint or another restart could have scored better.
    spec=read(path/'spec.json')
    require(spec['version']==SOURCE and not spec['history'] and key in spec['keys'],'wrong cohort')
    locks=read(path/(key+'-lock.json'))
    require([s['gen'] for s in locks]==list(STAGES) and locks[-1]['visited']==BASE*STAGES[-1],
            'not a complete cold search')
    chosen=locks[-1]['picks'][0]
    require(chosen==locks[-1]['ranking'][0][0],'unlocked center')
    return Plan.decode(chosen)


def seed(key,*values):
    return stable_seed(VERSION,key,*values)


def prepare(pool):
    # Include all driver choices in the one-hot vocabulary also on non-
    # Nicole teams. Do not change the simulated weapon menu.
    for i,role in enumerate(pool.roles):
        pool.roles[i]=role._replace(weapons=tuple(dict.fromkeys(
            (*role.weapons,*pool.free[i],*pool.paid[i]))))
    return pool


def stats(pool,p,observer):
    data={}
    lists=[r.weapons for r in pool.roles]
    for i in range(max(map(len,lists))):
        q=p
        for j,items in enumerate(lists):
            if i<len(items):
                w=items[i]
                q=q.change(j,weapon=w,refine=1)
        cfg=compile_plan(pool,p,1)
        lines=cfg.splitlines()
        for j,(name,b) in enumerate(zip(pool.team.names,q.members)):
            for idx,line in enumerate(lines):
                if line.startswith(name+' add weapon='):
                    lines[idx]=f'{name} add weapon="{b.weapon}" refine=1 lvl=90/90;'
        # These short, unscored calls are solely a lookup of unconditional
        # panel values, before set and artifact stats. No results are ranked.
        cfg='\n'.join(s for s in lines if ' add set=' not in s and ' add stats ' not in s)+'\n'
        raw=profile_run(observer,cfg,1,seed(pool.team.key,'sheet',i),'vaporize')
        for name,b,r in zip(pool.team.names,q.members,raw['profile']['members']):
            k=sheet_key(name,b.weapon,90)
            require(r['name']==name and data.setdefault(k,r['base'])==r['base'],'panel mismatch')
    check=profile_run(observer,compile_plan(pool,p,1),1,seed(pool.team.key,'sheet-check'),'vaporize')
    verify_base(data,pool.team.names,p,check['profile']['members'])
    return data,1+max(map(len,lists))


def moves(r,dims):
    # Fixed width, explicit preset / composer / variable-length distinction.
    header=hot(3,0 if len(r)==6 else 1 if len(r)==14 else 2)+hot(dims[1],r[1] if len(r)==6 else -1)
    if len(r)==6:
        r=(*r,0,0,0,0,0,0,0,7 if r[5] else 0,0,0,0)
    elif len(r)==14:
        r=(*r,0,0,0)
    return header+action(r,dims)


class OnlineInput(Encoding):
    """Reuse measured rates and raw stat changes from four_online.

    Extend the previous actor encoder with paid refinement, constellation,
    battery roles, and observed coverage for this specific team.
    """
    def __init__(self,pool,panels,center,obs):
        virtual=center
        if len(center.rotation)<=14:
            virtual=extend(center,center,Random(0))
        super().__init__(pool,panels,virtual,obs)
        self.center=center
        self.start=moves(center.rotation,pool.dims)

    def moves(self,r):
        return [a-b for a,b in zip(moves(r,self.pool.dims),self.start)]

    def actor(self,i,b):
        base=super().actor(i,b)
        ref=self.center.members[i]
        return base+[(b.cons-ref.cons)/2,(b.refine-ref.refine)/2,
                     int(b.weapon.startswith('favonius'))-int(ref.weapon.startswith('favonius'))]

    def row(self,p):
        return super().row(p)+list(self.obs['extra'])


def inspect(raw):
    obs=observation(raw)
    groups=raw['trace']['yanfei']['groups'].values()
    hits=max(1,sum(g['hits'] for g in groups))
    obs['extra']=[sum(g[k] for g in groups)/hits for k in ('vaped','melted','during')]
    obs['extra']+=[hits/raw['n']/60,raw['riteFrames']/(7200*raw['n'])]
    return obs


def candidates(pool,base,pop,opts,rng):
    rows={}
    def add(p,tag):
        q=portable(pool.team,p)
        h=fingerprint(pool,q)
        if h not in rows:
            rows[h]=(q,tag)
    add(pop[0][0],'leader')
    add(base,'initial')
    for p,s in pop[1:]:
        add(p,'runner')
    for p,tag in local_offers(pool,pop,opts,rng):
        add(p,tag)
        if len(rows)==WIDTH:
            return list(rows.values()),sha256(encode(list(rows))).hexdigest()
    raise ValueError('candidate generator exhausted')


def plan_batch(pool,base,pop,opts,key,i,mode,panels,obs,history):
    rng=Random(seed(key,'batch',i))
    records,digest=candidates(pool,base,pop,opts,rng)
    n=BUDGET[0][0]
    ids=list(range(n))
    width=0
    if i>0 and mode=='online':
        encoder=OnlineInput(pool,panels,pop[0][0],obs)
        rows=[encoder.row(p) for p,_ in records[SHARED:]]
        ranked,width=rank(history,rows,seed(key,'net',i))
        ids=list(range(SHARED))+[j+SHARED for j in ranked[:n-SHARED]]
    picked=[records[k][0] for k in ids]
    require(picked[0]==pop[0][0] and base in picked and len(set(picked))==n,'dropped center')
    return picked,dict(indices=ids,digest=digest,features=width,
                       labels=[records[k][1] for k in ids],trained=n*i if width else 0)


def run(key,source,out,c,bench,observer,notify):
    pool=prepare(team_pool(key,c))
    root=start_point(source,key)
    start=time.monotonic()
    panels,lookups=stats(pool,root,observer)
    opts=budgets(tuple(pool.chars),4)
    ledger=Counter()
    history=[]
    roots={}
    traces={}
    identified={}
    def trial(p,n,channel,s):
        cfg=compile_plan(pool,p,n)
        raw=bench.run(cfg,n,s,'vaporize',True)
        ledger[channel]+=n
        return Score(raw,s)

    def result(p,s):
        raw=s.samples[0]
        row=summarize(pool,p,raw,s.seeds[0])
        row.update(values=raw['values'],digest=fingerprint(pool,p))
        return row

    initial=trial(root,32,'observe',seed(key,'first'))
    original=inspect(initial.samples[0])
    # Center and next-stage observations are fresh. The held-out scores
    # from the 64-generation search are unavailable to either method.
    shared=None
    for mode in MODES:
        pop=[(root,initial)]
        obs=original
        rounds=[]
        for i in range(ROUNDS):
            if i==0 and mode=='online':
                pop,obs,rec=shared
                items=rec['plans']
            else:
                items,choice=plan_batch(pool,root,pop,opts,key,i,mode,panels,obs,history)
                protected=list(dict.fromkeys((0,items.index(root))))
                order=list(range(len(items)))
                review=[]
                for d,(qty,n) in enumerate(BUDGET):
                    ids=list(dict.fromkeys([*protected,*order]))[:qty] if d else order
                    require(len(ids)==qty and set(protected)<=set(ids),'unprotected')
                    scores={ix:trial(items[ix],n,'shared' if i==0 else mode,seed(key,'race',i,d))
                            for ix in ids}
                    order=sorted(ids,key=lambda k:-scores[k].mean)
                    review.append([(ix,scores[ix].mean) for ix in order])
                pop=[(items[ix],scores[ix]) for ix in order]
                obs=inspect(pop[0][1].samples[0])
                rec=dict(plans=items,choice=choice,race=review,observation=obs)
                if i==0:
                    shared=pop,obs,rec
            if mode=='online':
                before=original if not i else rounds[-1]['observation']
                encoder=OnlineInput(pool,panels,items[0],before)
                means=dict(rec['race'][0])
                history.append(([encoder.row(p) for p in items],
                                [target(means[j],means[0]) for j in range(len(items))]))
            rounds.append(rec)
            if i==0 and mode=='online':
                continue
            completed=i+1 if mode=='direct' else ROUNDS+i
            if completed%3==0 or i==0 or i==ROUNDS-1:
                notify(key,completed,mode,sum(ledger.values()))
                print('round',key,completed,mode,round(time.monotonic()-start),flush=True)
        roots[mode]=pop[0][0]
        traces[mode]=rounds if mode=='direct' else rounds[1:]
        identified[mode]=[fingerprint(pool,q) for q,s in pop]
    require(ledger==dict(observe=32,shared=COST,direct=(ROUNDS-1)*COST,online=(ROUNDS-1)*COST),
            'unmatched simulation budget')
    frozen=dict(base=root,**roots)
    # Selection can retain the input. Validation never reassigns the champion.
    select={m:trial(p,512,'choose',seed(key,'choose')).mean for m,p in frozen.items()}
    chosen=max(select,key=select.get)
    lock=dict(key=key,version=VERSION,picks=frozen,scores=select,winner=chosen,ids=identified)
    write(out/(key+'-lock.json'),lock)
    compressed=out/(key+'-trace.gz')
    compressed.write_bytes(gzip.compress(encode(dict(panels=panels,obs=original,tracks=traces)),mtime=0))
    tested={}
    for m,p in frozen.items():
        score=trial(p,FINAL,'verify',seed(key,'verify'))
        tested[m]=result(p,score)
    require(ledger['verify']==FINAL*3 and ledger['choose']==3*512,'final test cost')
    record=dict(key=key,version=VERSION,source=SEED,lookups=lookups,ledger=dict(ledger),
                lock=lock,results=tested,seconds=round(time.monotonic()-start,3),
                trace=sha256(compressed.read_bytes()).hexdigest())
    write(out/(key+'.json'),record)
    notify(key,2*ROUNDS-1,'complete',sum(ledger.values()))
    print('verified',key,chosen,[(m,s['dps']) for m,s in tested.items()],flush=True)


def main(source,out,folder=None):
    c=setup(kits())
    observer=Path('../benchLens4')
    require(sha256(observer.read_bytes()).hexdigest()==SENSOR,'wrong sensor')
    keys=(*PAIRS,*EXTRA)
    out.mkdir(exist_ok=True)
    dest=folder/PUBLIC if folder else None
    if dest and dest.exists():
        require(read(dest)[0]['series']==VERSION,'unrelated output')
    def notify(k,steps,state,samples):
        write(out/(k+'-progress.json'),dict(key=k,steps=steps,stage=state,samples=samples))
        if not dest:
            return
        rows=[]
        for name in keys:
            progress=out/(name+'-progress.json')
            path=out/(name+'.json')
            if path.is_file():
                item=read(path)
                require(item['version']==VERSION and item['key']==name,'wrong result')
                rows.append(dict(key=name,steps=2*ROUNDS-1,done=True,samples=sum(item['ledger'].values()),
                                 dps=[item['results'][m]['dps'] for m in ('base',*MODES)],
                                 chosen=item['lock']['winner']))
            elif progress.exists():
                rows.append(dict(**read(progress),done=False))
            else:
                rows.append(dict(key=name,steps=0,samples=0,done=False))
        public(dest,dict(series=VERSION,teams=rows,at=int(time.time())))
        dest.chmod(0o644)
    bench=Bench(Path('../dpsbench120'))
    try:
        for k in keys:
            if not (source/(k+'-lock.json')).exists() or len(read(source/(k+'-lock.json')))<3:
                print('waiting for independent lock',k,flush=True)
                break
            if not (out/(k+'.json')).exists():
                notify(k,0,'start',0)
                run(k,source,out,c,bench,observer,notify)
        print('completed',sum((out/(k+'.json')).exists() for k in keys),flush=True)
    finally:
        bench.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('source',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--public',type=Path)
    args=ap.parse_args()
    main(args.source,args.out,args.public)
