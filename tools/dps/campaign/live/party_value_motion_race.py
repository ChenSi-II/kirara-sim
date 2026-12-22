"""Equal-price trial, sealed nominations and paired verification for actions."""
from collections import Counter
from statistics import fmean

from ..model import require
from .party_strings import compile_plan,summarize
from .party_value import GOLD,digest
from .party_value_motion import (ARM,BLOCKS,PER,DEPTH,METRICS,OBS,RACE,SERIES,VERIFY,NAMES,
                                sample,seed)
from .party_value_policy import checksum,outcomes,pilot,QUOTA
from .rules import Plan


def observe(data,c,job,context,bench):
    k=job['key']
    groups=[]
    for pool,g,b,items in sample(data,c,job,context):
        s=seed(k,g,b,'observe')
        def measure(plan):
            return bench.run(compile_plan(pool,plan,OBS,g),OBS,s,'vaporize')['mean']
        groups.append(dict(g=g,block=b,seed=s,scores=[measure(p) for n,p,x in items],
                           digest=checksum([(n,digest(pool,p,g)) for n,p,x in items])))
    return dict(key=k,series=SERIES,groups=groups)


def decode(pool,doc):
    key=doc['key']
    require(doc['series']==SERIES and pool.team.names[1:]==tuple(key.split('+')) and
            [x['g'] for x in doc['tiers']]==list(GOLD),'misidentified proposals')
    tiers=[]
    for t in doc['tiers']:
        g=t['g']
        arms=t['arms']
        require(tuple(arms)==ARM and all(len(a)==RACE[0][0] for a in arms.values()),
                'unmatched sizes')
        items={}
        for arm,rows in arms.items():
            plans=[Plan.decode(p) for p,n in rows]
            require(all((not n)==(arm=='native' or i<2) and n!=key for i,(p,n) in enumerate(rows)),
                    'bad motion source')
            hashes=[digest(pool,p,g) for p in plans]
            require(len(set(hashes))==len(hashes),'duplicate input')
            if items:
                require(all(p.members==v[0].members for p,v in zip(plans,items['native']))
                    and hashes[:2]==[x[1] for x in items['native'][:2]],'altered gear or anchors')
            items[arm]=list(zip(plans,hashes))
        for i in range(BLOCKS):
            lo=2+i*PER
            require(len(set(p.members for p,h in items['native'][lo:lo+PER]))==1,'altered block')
        tiers.append(items)
    return tiers


def choose(values,stage):
    """Break ties by the order in the previous round, identically per arm."""
    width=RACE[stage][0]
    nxt=RACE[stage+1][0] if stage+1<len(RACE) else 1
    require(len(values)==width and min(values)>0,'incomplete motion selection')
    ranked=sorted(range(width),key=lambda i:(-values[i],i))
    return ranked[:nxt]


def rank(pool,doc,bench=None,prior=None):
    """Replay from the record or run a new race, never both."""
    require((prior is None)!=(bench is None),'ambiguous replay')
    k=doc['key']
    all_rows=[]
    count=0
    for g,arms in zip(GOLD,decode(pool,doc)):
        short={m:list(range(RACE[0][0])) for m in ARM}
        runs=[]
        for pos,(_,n) in enumerate(RACE):
            s=seed(k,'contest',pos)
            measured={}
            r=None if prior is None else prior['rows'][g-3]['runs'][pos]['values']
            for m in ARM:
                for i in short[m]:
                    p,h=arms[m][i]
                    if h in measured:
                        continue
                    measured[h]=r[h] if r is not None else bench.run(
                        compile_plan(pool,p,n,g),n,s,'vaporize')['mean']
                ids=short[m]
                picks=choose([measured[arms[m][i][1]] for i in ids],pos)
                short[m]=[ids[i] for i in picks]
            count+=len(measured)*n
            runs.append(dict(n=n,seed=s,values=measured))
        winners={m:z[0] for m,z in short.items()}
        scores={m:measured[arms[m][i][1]] for m,i in winners.items()}
        all_rows.append(dict(g=g,runs=runs,winners=winners,scores=scores))
    result=dict(key=k,series=SERIES,source=checksum(doc),rows=all_rows,spent=count)
    if prior is not None:
        require(checksum(result)==checksum(prior),'changed motion choice')
    return result


def points(locked,arm):
    return outcomes([t['scores'][arm] for t in locked['rows']])


def nominations(spec,jobs,locks):
    """No test outputs are read before the expansion roster is chosen."""
    audit=spec['groups']['random']
    new=spec['groups']['new']
    require(set(locks)==set(new)|set(audit) and not set(new)&set(audit),'missing contenders')
    def pick(keys,method,j,n):
        eligible=keys
        if n!=QUOTA and j:
            eligible=sorted(keys,key=lambda k:(-pilot(jobs[k])[j],k))[:len(keys)//2]
        return sorted(eligible,key=lambda k:(-points(locks[k],method)[j],k))[:n]
    def refer(keys,n):
        return {m:{t:pick(keys,m,j,n) for j,t in enumerate(METRICS)} for m in ARM}
    tested=refer(audit,QUOTA)
    full=refer(new,2)
    ranks=Counter()
    invited={}
    for m,labels in full.items():
        for goal,teams in labels.items():
            for k in teams:
                invited.setdefault(k,[]).append(m+'/'+goal)
        for i,k in enumerate(pick(new,m,0,len(new))):
            ranks[k]+=i
    for k in sorted(new,key=lambda k:(ranks[k],k)):
        if len(invited)>=DEPTH[0]:
            break
        invited.setdefault(k,['blend'])
    require(len(invited)==DEPTH[0] and set(invited)<=set(new),'failed to fill quota')
    return dict(series=SERIES,random=tested,new=full,first=invited,
                source=checksum({k:checksum(locks[k]) for k in sorted(locks)}))


def descriptions(records):
    metrics=dict(zip(METRICS,['四金','第四金增量','第五金增量']))
    def render(label):
        if label=='blend':
            return '四金综合'
        method,goal=label.split('/')
        return NAMES[method]+' · '+metrics[goal]
    return {k:' / '.join(map(render,labels)) for k,labels in records.items()}


def advance(scores):
    require(len(scores)==DEPTH[0],'incomplete motion promotion')
    selected={}
    for j,(name,slots) in enumerate([('四金前列',4),('第四金增量',2),('第五金增量',2)]):
        for k in sorted(scores,key=lambda k:(-outcomes(scores[k])[j],k)):
            if k not in selected:
                selected[k]=name
                slots-=1
            if not slots:
                break
    require(len(selected)==DEPTH[1],'incorrect promotion')
    return selected


def verify(pool,doc,lock,bench):
    k=doc['key']
    require(lock['source']==checksum(doc) and lock['key']==k,'wrong lock')
    s=seed(k,'unseen')
    results=[]
    spent=0
    for g,arms in zip(GOLD,decode(pool,doc)):
        winners=lock['rows'][g-3]['winners']
        cache={}
        rows={}
        for m,i in winners.items():
            p,h=arms[m][i]
            if h not in cache:
                cache[h]=bench.run(compile_plan(pool,p,VERIFY,g),VERIFY,s,'vaporize',True)
                spent+=VERIFY
            raw=cache[h]
            item=summarize(pool,p,raw,s)
            item.update(digest=h,values=raw['values'])
            rows[m]=item
        results.append(rows)
    return dict(key=k,series=SERIES,lock=checksum(lock),results=results,spent=spent)


def compare(rows,arm):
    return [fmean(group[arm]['values']) for group in rows]
