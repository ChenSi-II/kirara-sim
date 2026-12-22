"""Learn which single purchase to simulate, with a whole-party holdout.

Only the price census of non-test teams supplies training observations.
The independent search supplies the low-tier policy for each audit. A
different experiment evaluates the bonus of retuning after a purchase.
"""
import math
from collections import defaultdict
from hashlib import sha256
from random import Random
from statistics import fmean,pstdev

from ..model import require
from .party_deep import route
from .party_gear import budgets,pool_for
from .party_net import fit,forward
from .party_value import (GOLD,audition,by_score,apply_cost,draw_weapons,seed as pilot_seed,
                          spend,digest)
from .party_value_buy import inspect,purchases
from .party_value_policy import checksum,seed,HOLD
from .party_value_search import wide_pool
from .rules import Plan
from .run import encode

SERIES='blind-one-more-v1'
WIDTH=4
NMODELS=3
METHODS=('random','pilot','average','neural')
ALL=(*METHODS,'all')


def stable(*values):
    return seed(SERIES,*values)


def compare_costs(pool,job):
    """Reconstruct matched policies in the two shared families.

    In the cheap census weapon changes can adjust the circlet or the energy
    build and constellations can change emitted inputs. The training label is
    a noisy proxy. During evaluation all direct purchases freeze both.
    """
    k=job['key']
    opening=audition(k,pool)
    leads=[opening[i] for i in by_score(job['opening'])[:2]]
    outcomes=[]
    for j,leader in enumerate(leads):
        ws=draw_weapons(pool,Random(pilot_seed(k,'weapons',j)))
        costs=[budgets(tuple(pool.chars),g) for g in GOLD]
        for i,g in enumerate(GOLD[:-1]):
            options=costs[i]
            upper={b:r for r,b in enumerate(costs[i+1])}
            vals=job['levels'][i]['v']
            more=job['levels'][i+1]['v']
            # Each family donates one baseline at each price, one by its
            # scores and the other uniformly. This keeps full teams weighted
            # similarly despite their very different numbers of allocations.
            if j==0:
                idx=max(range(len(options)),key=lambda t:vals[t])
            else:
                idx=Random(stable(k,g,'any')).randrange(len(options))
            b=options[idx]
            p=apply_cost(pool,leader,b,ws)
            for axis in range(8):
                up=tuple(v+(pos==axis) for pos,v in enumerate(b))
                if up not in upper:
                    continue
                q=apply_cost(pool,leader,up,ws)
                y=math.log(more[j*len(upper)+upper[up]]/vals[j*len(options)+idx])
                require(spend(pool,q)==up,'cost mismatch')
                outcomes.append((p,q,axis,min(.5,max(-.5,y))))
    return outcomes


def action(pool,q,axis):
    i=axis//2
    m=q.members[i]
    name=pool.team.names[i]
    if axis%2:
        return (name,'w',m.weapon,m.refine)
    return (name,'c',str(m.cons),0)


def components(pool,p,q,axis,team):
    """Sparse tags. Use only information available before paying."""
    index=axis//2
    member=pool.team.names[index]
    char=pool.catalog['characters'][member]
    old=p.members[index]
    new=q.members[index]
    gold=sum(spend(pool,p))
    kind='cons' if axis%2==0 else 'refine' if new.refine>1 else 'weapon'
    unit=member+'/'+kind
    specific=unit+'/'+(str(new.cons) if kind=='cons' else new.weapon+'/'+str(new.refine))
    active=index==0
    x={'1':1,'kind:'+kind:1,'who:'+unit:1,'step:'+specific:1,'driver':int(active),
       'tier:'+str(gold):1,'level:'+kind+str(new.cons):1,'elem:'+char['element']:1,
       'weapontype:'+char['type']:1,'setup':(char['setup'] or 0)/4,'field':(char['field'] or 0)/14,'window':(char['window'] or 0)/20,
       'apply':char['app']/3,'offfield':char['off']/3,'supply':char['supply']/3,
       'rite':int(team['rite']),'old:'+old.weapon:.5,'until:'+unit+str(new.cons):1,
       'old-cr':dict(old.rolls).get('cr',0)/18,'old-er':dict(old.rolls).get('er',0)/12,
       'old-cd':dict(old.rolls).get('cd',0)/18}
    if kind!='cons':
        x['item:'+new.weapon]=1
        x['item-role:'+new.weapon+str(int(active))]=1
        x['item-rank:'+kind+str(new.refine)]=1
        x['item-old:'+unit+old.weapon]=.5
    for stat in old.mains:
        x['main:'+kind+stat]=.5
    x['set:'+kind+old.artifact]=.5
    for r in char['roles']:
        x['role:'+kind+r]=.7
    for stat in char['stats']:
        x['stat:'+kind+stat]=.7
    for tag in char['hits']:
        x['talent:'+tag]=.6
    for name,m in zip(pool.team.names,p.members):
        x['ally:'+name]=.4
        x['paid:'+name+str(m.cons)]=.4
    for name,v in team['aura'].items():
        x['aura:'+name]=v/4
    for name,v in team['buff'].items():
        x['buff:'+name]=v/5
    return [(k,v) for k,v in x.items() if v]


def examples(data,c,jobs,training):
    """Compile the dictionary on training examples only."""
    schema={}
    raw=[]
    h=sha256()
    aggregates=defaultdict(list)
    require(len(set(training))==len(training) and len(training)>0,'invalid training partition')
    for key in sorted(training):
        pool=pool_for(key,c)
        team=route(data,key)
        for p,q,axis,y in compare_costs(pool,jobs[key]):
            item=action(pool,q,axis)
            aggregates[item].append(y)
            x=[(schema.setdefault(term,len(schema)),v) for term,v in components(pool,p,q,axis,team)]
            raw.append((x,y,item))
            h.update(encode([key,axis,item,x,y]))
    avg=fmean(y for _,y,_ in raw)
    # Shrink a weapon or constellation with few observations toward the
    # grand mean. The MLP learns the remaining contextual residual.
    prior={item:(sum(v)+8*avg)/(len(v)+8) for item,v in aggregates.items()}
    error=[y-prior[item] for _,y,item in raw]
    scale=pstdev(error) or 1.
    rows=[(x,y/scale) for (x,_,_),y in zip(raw,error)]
    header=dict(version=SERIES,schema=schema,prior=[[key,val] for key,val in sorted(prior.items())],
                center=avg,scale=scale,training=len(training),digest=h.hexdigest(),observations=len(rows))
    return header,rows


def learn(header,rows):
    size=len(header['schema'])
    models=[]
    for i in range(NMODELS):
        models.append(fit(rows,size,stable('weights',i)))
        print('fit',i+1,NMODELS,len(rows),size,flush=True)
    return models


def raw_effects(pool,job,p):
    """Tier-only baseline. All untried same-price weapons tie at this stage."""
    b=spend(pool,p)
    g=sum(b)
    a=job['levels'][g-3]
    z=job['levels'][g-2]
    old=budgets(tuple(pool.chars),g)
    new=budgets(tuple(pool.chars),g+1)
    index=old.index(b)
    result={}
    for axis in range(8):
        up=tuple(v+int(i==axis) for i,v in enumerate(b))
        if up not in new:
            continue
        j=new.index(up)
        result[axis]=fmean(math.log(z['v'][j+n*len(new)]/a['v'][index+n*len(old)]) for n in (0,1))
    return result


def recommend(pool,data,job,p,header,models):
    k=job['key']
    team=route(data,k)
    purchases_=list(purchases(pool,p))
    g=sum(spend(pool,p))
    order=list(range(len(purchases_)))
    Random(stable(k,g,'tie')).shuffle(order)
    predicted=[]
    axes=raw_effects(pool,job,p)
    schema=header['schema']
    prior={tuple(a):y for a,y in header['prior']}
    for q in purchases_:
        i=inspect(pool,p,q)
        avg=prior.get(action(pool,q,i),header['center'])
        x=[(schema[t],v) for t,v in components(pool,p,q,i,team) if t in schema]
        residual=fmean(forward(x,*m)[0] for m in models)
        predicted.append(dict(axis=i,pilot=axes[i],average=avg,
                              neural=avg+min(3,max(-3,residual))*header['scale']))
    picks={'random':order[:WIDTH]}
    for method in METHODS[1:]:
        sorted_ids=sorted(order,key=lambda j:-predicted[j][method])
        if method=='pilot':
            # Give the cost-only heuristic four different fees. Resolve the
            # unobserved identity within a fee with the common stable order.
            first={}
            for idx in sorted_ids:
                first.setdefault(predicted[idx]['axis'],idx)
            sorted_ids=list(first.values())
        picks[method]=sorted_ids[:WIDTH]
    require(all(len(set(x))==len(x)==WIDTH for x in picks.values()),'missing equal-cost slate')
    return dict(key=k,g=g,digest=digest(pool,p,g),menu=checksum(purchases_),predicted=predicted,picks=picks)


def freeze(data,c,jobs,design,sources,header,models):
    keys=design['audit']
    require(set(sources)==set(keys) and len(keys)==HOLD,'changed test set')
    plan={}
    for k in keys:
        source=sources[k]
        require(source['stage']==0 and source['key']==k and [x['g'] for x in source['levels']]==list(GOLD),
                'wrong anchor')
        pool=wide_pool(k,c)
        plan[k]=[recommend(pool,data,jobs[k],Plan.decode(x['locked'][0]),header,models)
                 for x in source['levels'][:-1]]
    return dict(series=SERIES,source=checksum(sources),model=checksum([header,models]),
                survey=design['survey'],width=WIDTH,slates=plan)
