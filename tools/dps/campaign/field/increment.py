"""One more gold from each locked four-gold team, without a rebuild.

These are isolated purchases, separate from the unrestricted five-gold
leaderboard. Even constellation-specific changes to the generated action
program are suppressed. Only game-side effects may change its execution.
"""
from collections import Counter
import math
from statistics import fmean

from ..live.bench import InvalidRotation,stable_seed
from ..live.controls import contrast
from ..live.rules import Plan,allocation
from ..model import require
from . import batch
from .compare import compose
from .moves import render
from .pool import VERSION,read,save,valid_performance
from .race import fingerprint


def options(pool,base):
    """Yield the complete legal purchase list for each paid cost axis."""
    pool.check(base,4)
    for i,b in enumerate(base.members):
        if pool.chars[i] and b.cons<6:
            yield 2*i,[base.change(i,cons=max(b.cons,pool.free_c1[i])+1)]
        if b.weapon in pool.paid[i]:
            if b.refine<5:
                yield 2*i+1,[base.change(i,refine=b.refine+1)]
        else:
            yield 2*i+1,[base.change(i,weapon=w,refine=1) for w in pool.paid[i]]


def script(pool,base,axis,p,n):
    """Prove that exactly one gold and one declaration changed."""
    pool.check(p,5)
    before=allocation(base,pool.team.names,pool.catalog)
    after=allocation(p,pool.team.names,pool.catalog)
    require(after==tuple(x+int(i==axis) for i,x in enumerate(before)),'wrong marginal price')
    require(base.rotation==p.rotation,'changed policy')
    i=axis//2
    b,pick=base.members[i],p.members[i]
    if axis%2:
        if b.weapon in pool.paid[i]:
            same=p==base.change(i,refine=b.refine+1)
        else:
            same=p==base.change(i,weapon=pick.weapon,refine=1)
    else:
        same=p==base.change(i,cons=max(b.cons,pool.free_c1[i])+1)
    require(same,'investment moved or equipment changed')
    old=render(pool,base,n)
    config=compose(render(pool,p,n),old)
    require(changed_lines(old,config)==[3+4*i+axis%2],'changed more than one declaration')
    return config


def changed_lines(a,b):
    one,two=a.splitlines(),b.splitlines()
    require(len(one)==len(two),'line count changed')
    return [i for i,(x,y) in enumerate(zip(one,two)) if x!=y]


def screen(bench,pool,base):
    """Select one first weapon per member before seeing paired outcomes."""
    picked={}
    tally=Counter()
    for axis,plans in options(pool,base):
        tally['options']+=len(plans)
        if len(plans)>1:
            for n,keep in ((2,2),(12,1)):
                seed=stable_seed(VERSION,'increment-screen',pool.team.key,axis,n)
                rows=[]
                for p in plans:
                    try:
                        r=bench.run(script(pool,base,axis,p,n),n,seed,'')
                    except InvalidRotation:
                        tally['errors']+=1
                        continue
                    tally['probe']+=n
                    rows.append(((valid_performance(r),r['mean']-.5*r['sd']/math.sqrt(n)),p))
                plans=[p for _,p in sorted(rows,key=lambda x:x[0],reverse=True)[:keep]]
                if len(plans)<=1:
                    break
        if plans:
            picked[axis]=plans[0]
    return picked,tally


def samples(bench,config,n,seed):
    r=bench.run(config,n,seed,'',True,per_member=True)
    require(r['trace']['particleCount']==19*n and len(r['values'])==n,'incorrect scenario')
    for j,value in enumerate(r['values']):
        require(abs(value-sum(m['dpsValues'][j] for m in r['members']))<.0001,'team damage')
        require(sum(m['fieldValues'][j] for m in r['members'])==7200,'field frames')
    return dict(valid=valid_performance(r),team=r['values'],own=r['members'][0]['dpsValues'],
                fingerprint=fingerprint(config))


def assess(bench,pool,base,n):
    picked,tally=screen(bench,pool,base)
    seed=stable_seed(VERSION,'increment-paired',pool.team.key)
    ref=samples(bench,render(pool,base,n),n,seed)
    data=[]
    for axis,p in picked.items():
        try:
            r=samples(bench,script(pool,base,axis,p,n),n,seed)
        except InvalidRotation:
            tally['errors']+=1
            continue
        data.append(dict(axis=axis,plan=p,**r))
    tally['pairs']=len(data)
    tally['samples']=tally['probe']+(1+len(data))*n
    return dict(key=pool.team.key,ref=ref,checks=data,seed=seed,n=n,tally=tally)


def summary(pool,base,d):
    seed=stable_seed(VERSION,'increment-paired',pool.team.key)
    n=d['n']
    ref=d['ref']
    require(d['key']==pool.team.key and d['seed']==seed and n>=2,'wrong incremental test')
    require(fingerprint(render(pool,base,n))==ref['fingerprint'],'wrong four-gold parent')
    tally=d['tally']
    require(tally['pairs']==len(d['checks']) and
            tally['samples']==tally.get('probe',0)+(1+len(d['checks']))*n,'sample count mismatch')
    def check(v):
        require(len(v['team'])==len(v['own'])==n and all(
            0<=b<=a+.0001 and math.isfinite(a) for a,b in zip(v['team'],v['own'])),'invalid values')
    check(ref)
    rows=[]
    axes=set()
    for item in d['checks']:
        axis=item['axis']
        check(item)
        require(0<=axis<8 and axis not in axes,'duplicate investment')
        axes.add(axis)
        p=Plan.decode(item['plan'])
        config=script(pool,base,axis,p,n)
        require(fingerprint(config)==item['fingerprint'],'changed five-gold script')
        b=p.members[axis//2]
        rows.append(dict(axis=axis,cons=b.cons,weapon=b.weapon,refine=b.refine,script=config,
                         team=contrast(ref['team'],item['team']),own=contrast(ref['own'],item['own']),
                         valid=ref['valid'] and item['valid']))
    require(tally['options']==sum(len(ps) for _,ps in options(pool,base)),'incomplete purchase list')
    return dict(n=n,seed=seed,tally=tally,team=round(fmean(ref['team']),3),
                own=round(fmean(ref['own']),3),checks=rows)


def evaluate(job):
    path=batch.location(batch.ARGS.out,job['key'],4)
    if path.exists():
        return 0,0,0
    pool=batch.LIB.party(tuple(job['names']))
    require(job['key']==pool.team.key and job['gold']==4,'bad parent')
    base=Plan.decode(job['plans'][0])
    d=assess(batch.BENCH,pool,base,batch.ARGS.n)
    summary(pool,base,d)
    save(path,d)
    return d['tally']['options'],d['tally']['samples'],d['tally']['errors']


def main():
    ap=batch.cli(__doc__)
    ap.add_argument('--n',type=int,default=96)
    a=ap.parse_args()
    require(2<=a.n<=10000 and a.version==VERSION,'bad paired sample settings')
    locked=read(a.source)
    require(not locked.get('bad') and locked['catalog']==batch.digest(a.catalog)
            and locked['version']==VERSION,'invalid locked source')
    jobs=[j for j in locked['jobs'] if j['gold']==4]
    require(len(jobs)==len(locked['teams']) and {j['key'] for j in jobs}==locked['teams'].keys(),
            'missing four-gold parent')
    batch.run(a,jobs,task=evaluate,extra={'n':a.n,'type':'increment'})


if __name__=='__main__':
    main()
