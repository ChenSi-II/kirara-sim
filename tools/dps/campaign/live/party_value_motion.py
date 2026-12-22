"""Learn which rotations work in new teams. No same-team demonstrations.

The reference library is the first gate's three selected actions on 112
teams. Neither their verification nor any previously optimized build is
available. Each arm sees the exact same local party, stats and equipment.
"""
from collections import Counter
from hashlib import sha256
import math
from random import Random
from statistics import fmean,pstdev

from ..model import require
from .duet import chain
from .party_gear import budgets,pool_for
from .party_joint import fresh,shuffle_supports
from .party_net import fit,forward
from .party_value import (DRIVER,GOLD,apply_cost,digest,draw_weapons,spend,unpack)
from .party_value_policy import (TRAIN,HOLD,checksum,pilot,seed as original)
from .party_value_transfer import align,mapping,style
from .run import encode

SERIES='open-motion-selection-1'
ARM=('native','random','strong','neural')
LABELS=('本队生成','随机借用','按来源分数','网络挑选')
TEST_GROUP=64
LEARN=512
BLOCKS=6
PER=4
TEACH=16
GROUPS=2
OBS=3
ENSEMBLE=3
RACE=((BLOCKS*PER+2,2),(8,8),(3,32))
VERIFY=512
DEPTH=(24,8)
METRICS=('four','step4','step5')
NAMES=dict(zip(ARM,LABELS))
TRAIN_TRIALS=LEARN*len(GOLD)*GROUPS*TEACH*OBS
COST=len(GOLD)*(sum(x*n for x,n in RACE)+VERIFY)


def seed(*x):
    return original(SERIES,*x)


def partition(jobs,initial,relay,design):
    """Original audit plus pre-screened contenders absent from both waves."""
    require(not set(initial)&set(relay) and len(design['audit'])==HOLD and
            len(design['train'])==TRAIN and not set(design['audit'])&set(design['train']) and
            (set(design['audit'])|set(design['train']))<=set(initial) and
            set(initial)|set(relay)<=set(jobs),'wrong exclusions')
    keys=sorted(set(jobs)-set(initial)-set(relay),key=lambda k:(-pilot(jobs[k])[1],k))
    new=keys[:TEST_GROUP]
    upper=keys[TEST_GROUP:TEST_GROUP+640]
    lower=keys[TEST_GROUP+640:]
    rng=Random(seed('split'))
    learning=rng.sample(upper,LEARN//2)+rng.sample(lower,LEARN//2)
    groups=dict(random=list(design['audit']),new=new)
    require(len(set(learning+new+groups['random']))==LEARN+TEST_GROUP+HOLD,
            'motion partition overlap')
    return dict(series=SERIES,survey=design['survey'],excluded=sorted(set(initial)|set(relay)),
                library=sorted(design['train']),learning=learning,groups=groups,
                trial=OBS,teaching=TEACH,blocks=BLOCKS,groupSize=PER,race=[list(p) for p in RACE],
                validation=VERIFY,arms=list(ARM),expansion=list(DEPTH))


def allocation_grid(job,pool,anchors,g):
    """No external arm can choose the target's equipment.

    In addition to the top two pilots alternate high-scoring price vectors
    and the rest of a shuffled deck. Some 3-gold pairs have only one price.
    """
    opts=budgets(tuple(pool.chars),g)
    values=job['levels'][g-3]['v']
    scored=sorted(range(len(opts)),key=lambda i:(-max(values[i::len(opts)]),i))
    rng=Random(seed(job['key'],g,'allocations'))
    shuffled=list(range(len(opts)))
    rng.shuffle(shuffled)
    used={spend(pool,p) for p in anchors}
    out=list(anchors)
    for r in range(4):
        if len(used)==len(opts):
            used.clear()
        target=next(opts[j] for j in (scored if r%2==0 else shuffled) if opts[j] not in used)
        used.add(target)
        out.append(apply_cost(pool,anchors[r//2],target,draw_weapons(pool,rng)))
    require(len(out)==BLOCKS and all(sum(spend(pool,p))==g for p in out),'bad grid')
    return out


def profile(data,job):
    # All inputs measurable before any transfer is proposed. Identity-free.
    return dict(style=style(data,job['key']),names=job['key'].split('+'),
                context=[[x['share']/100,x['burst']/6,x['hits']/56,x['inside']/40,
                    x['rite']/100,x['vapor']/100,x['melt']/100,x['over']/12,
                    x['sd']/x['mean']] for x in (a['options'][0] for a in job['levels'])])


def library_context(data,jobs,library,c):
    result={}
    for k,entry in library.items():
        row=profile(data,jobs[k])
        faces=[]
        for j,p in enumerate(entry['plans']):
            r=p.rotation
            tokens=chain(r) if len(r)>14 else ()
            names=(DRIVER,*k.split('+'))
            count=Counter(tokens)
            feats={'donorScore':entry['score'][j]/160000,
                   'growth':min(2,entry['growth'][j]),'extended':int(len(r)>14),
                   'sequence':int(len(r)==14),'length':len(tokens)/10,
                   'fallback':(r[10]+1)/6 if len(r)>=14 else 0,
                   'skill':int(len(r)>=14 and r[11]>0),
                   'woven':int(len(r)>=14 and r[13]>0)}
            for label,num in zip(('order','preset','v1','v2','v3','tempo','start','first',
                                  'bridge','off','amount','end','split','weave','where','stop','offE'),r):
                feats[label+':'+str(num)]=.65
            for token,n in count.items():
                feats['phrase:'+str(token)]=n/max(1,len(tokens))
            for idx,b in enumerate(p.members):
                feats['burst-cost:'+str(idx)]=(data[names[idx]]['cost'] or 0)/90
            faces.append(dict(plan=p,feats=feats))
        row['faces']=faces
        result[k]=row
    return result


def inputs(receiver,teacher,base,g,mode,slots):
    """Features for one reference and one actual recipient plan.

    Include match quality, skill window and reaction observations, timing
    grammar and loadout similarities. No party or weapon-name indicators.
    """
    j=g-3
    source=teacher['faces'][j]
    names,other=receiver['names'],teacher['names']
    z=source['feats'].copy()
    z.update({'bias':1,'gold:'+str(g):1,'mode:'+str(mode):1,
              'shared':len(set(names)&set(other))-1,
              'same-order':int(source['plan'].rotation[0]==base.rotation[0])})
    for label,left,right in [('t',receiver['style'],teacher['style']),
                             ('p',receiver['context'][j],teacher['context'][j])]:
        z[label+'-distance']=min(2,math.sqrt(sum((a-b)**2 for a,b in zip(left,right)))/3)
        for t,(a,b) in enumerate(zip(left,right)):
            # The interaction terms let a small model assess similarity.
            z[label+'-target:'+str(t)]=a
            z[label+'-match:'+str(t)]=a*b
            z[label+'-gap:'+str(t)]=abs(a-b)
    for i,t in enumerate(slots):
        role='d' if not i else 's'
        u,v=source['plan'].members[i],base.members[t]
        for k,val in [('cons',abs(u.cons-v.cons)/6),('weapon',int(u.weapon==v.weapon)),
                      ('main',int(u.mains==v.mains)),('artifact',int(u.artifact==v.artifact))]:
            key=role+'-'+k
            z[key]=z.get(key,0)+val/(3 if i else 1)
    return [(name,max(-2.,min(2.,float(v)))) for name,v in z.items() if v]


def rotation(pool,key,source,p,base,slots,mode):
    # align() maps every common support, including order and weave bits.
    # Discard its suggested equipment, even for the driver.
    require(key!=source,'self reference')
    mapped=align(pool,source,p,base,slots,mode)
    return base._replace(rotation=mapped.rotation)


def blocks(data,c,job,context):
    k=job['key']
    pool=pool_for(k,c)
    warm=unpack(job,pool)
    recipient=profile(data,job)
    require(k not in context,'receiver in library')
    slots={src:mapping(src,k,data) for src in sorted(context)}
    return pool,warm,recipient,slots


def grid(job,pool,warm,g):
    return [(base,2 if i%2 else 0) for i,base in
            enumerate(allocation_grid(job,pool,warm[g],g))]


def sample(data,c,job,context):
    """Draw groups with many donors at identical price, roles and stats."""
    k=job['key']
    pool,warm,recipient,slots=blocks(data,c,job,context)
    for g in GOLD:
        choices=grid(job,pool,warm,g)
        rng=Random(seed(k,g,'train'))
        for b in rng.sample(range(BLOCKS),GROUPS):
            base,mode=choices[b]
            rows=[]
            for source in rng.sample(sorted(slots),TEACH):
                teacher=context[source]
                p=rotation(pool,k,source,teacher['faces'][g-3]['plan'],base,slots[source],mode)
                x=inputs(recipient,teacher,base,g,mode,slots[source])
                rows.append((source,p,x))
            yield pool,g,b,rows


def training_rows(data,c,jobs,context,observations):
    """Centered targets give each price and each team the same weight."""
    schema={}
    dataset=[]
    h=sha256()
    for k in sorted(observations):
        item=observations[k]
        require(k==item['key'] and len(item['groups'])==GROUPS*3 and k not in context,'training shape')
        for (pool,g,b,offers),a in zip(sample(data,c,jobs[k],context),item['groups']):
            require((g,b)==(a['g'],a['block']) and a['seed']==seed(k,g,b,'observe') and
                    len(a['scores'])==TEACH and min(a['scores'])>0 and
                    a['digest']==checksum([(n,digest(pool,p,g)) for n,p,x in offers]),
                    'changed training group')
            y=[math.log(v) for v in a['scores']]
            center=fmean(y)
            for (source,p,x),t in zip(offers,y):
                f=[(schema.setdefault(label,len(schema)),v) for label,v in x]
                target=min(.5,max(-.5,t-center))
                dataset.append((f,target))
                h.update(encode([k,g,b,source,f,target]))
    sd=pstdev(v for _,v in dataset) or 1.
    header=dict(series=SERIES,schema=schema,digest=h.hexdigest(),rows=len(dataset),scale=sd)
    return header,[(x,y/sd) for x,y in dataset]


def train(header,rows):
    nets=[]
    for i in range(ENSEMBLE):
        nets.append(fit(rows,len(header['schema']),seed('weights',i)))
        print('fit',i+1,len(rows),len(header['schema']),flush=True)
    return dict(header=header,nets=nets)


def predict(x,model):
    schema=model['header']['schema']
    encoded=[(schema[k],v) for k,v in x if k in schema]
    return fmean(forward(encoded,*net)[0] for net in model['nets'])


def propose(data,c,job,context,model):
    """Generate and lock all arms before looking at a candidate's damage."""
    k=job['key']
    pool,warm,recipient,slots=blocks(data,c,job,context)
    tiers=[]
    for g in GOLD:
        initial=warm[g]
        proposals={m:[(p,'') for p in initial] for m in ARM}
        seen={m:{digest(pool,p,g) for p in initial} for m in ARM}
        require(len(seen[ARM[0]])==len(initial)==2,'identical survey anchors')
        for b,(base,mode) in enumerate(grid(job,pool,warm,g)):
            rng=Random(seed(k,g,b,'native'))
            def local():
                for _ in range(1000):
                    r=fresh(pool,shuffle_supports(pool,base,rng),rng).rotation
                    yield base._replace(rotation=r),''
            shuffled=sorted(slots)
            Random(seed(k,g,b,'random')).shuffle(shuffled)
            scores={}
            for n in shuffled:
                x=inputs(recipient,context[n],base,g,mode,slots[n])
                scores[n]=predict(x,model)
            ranked=dict(random=shuffled,
                        strong=sorted(shuffled,key=lambda name:-context[name]['faces'][g-3]['feats']['donorScore']),
                        neural=sorted(shuffled,key=lambda name:-scores[name]))
            def imported(arm):
                for n in ranked[arm]:
                    p=context[n]['faces'][g-3]['plan']
                    yield rotation(pool,k,n,p,base,slots[n],mode),n
            for arm in ARM:
                added=0
                for q,origin in local() if arm=='native' else imported(arm):
                    h=digest(pool,q,g)
                    if h in seen[arm]:
                        continue
                    require(q.members==base.members,'equipment changed')
                    seen[arm].add(h)
                    proposals[arm].append((q,origin))
                    added+=1
                    if added==PER:
                        break
                require(added==PER,'insufficient unique rotations')
        for arm,rows in proposals.items():
            require(len(rows)==len(seen[arm])==RACE[0][0] and
                    [p.members for p,_ in rows]==[p.members for p,_ in proposals['native']],
                    'unmatched budget')
        tiers.append(dict(g=g,arms=proposals))
    return dict(series=SERIES,key=k,tiers=tiers)
