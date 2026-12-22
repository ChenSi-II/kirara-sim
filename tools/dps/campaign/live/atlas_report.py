"""Check locked damage and each perturbation, then publish one small file per roster."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
from statistics import fmean,median
import zipfile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest,inflate
from .duet_search import file_at,work_at
from .engine import Bench
from .export import zip_write
from .network import NICOLE
from .party_atlas import COUNTS,options,previous,reference,setup,view
from .perception import probes,token
from .perception_features import roles
from .roster import BY_KEY
from .rules import DURATION,Plan,render
from .run import atomic,encode,load_latest


def raw_trials(doc,rows,values):
    p=doc['point']
    n=COUNTS[3]
    start,*trials=doc['raw']
    require(len(trials)==len(rows)==len(doc['probes']) and start['values']==values[:n] and
            abs(fmean(start['values'])-p['base'])<.001 and p['probeSeed']==p['seed'],'wrong probe prefix')
    mean=fmean(start['values'])
    for obs,r,(i,group,key,step,s) in zip(doc['probes'],trials,rows):
        require(len(r['values'])==n and all(0<v<1e10 for v in r['values']),'incomplete perturbation')
        c=contrast(start['values'],r['values'])
        effects=[(y-x)/mean for x,y in zip(start['members'],r['members'])]
        bursts=[y-x for x,y in zip(start['bursts'],r['bursts'])]
        require(obs==dict(slot=i,group=group,stat=key,step=step,key=token(s),
                effects=effects,bursts=bursts,spread=c['half']/mean) and
                abs(sum(effects)*mean-c['delta'])<.001,'different probe summary')


def validate(a,pool,g,doc,bench):
    k=pool.team.key
    p,d,seed,values=reference(a,pool,g)
    point=doc['point']
    phase=a.phase
    n=COUNTS[phase]
    status=load_latest(work_at(a.out,k,g))
    require(point['team']==k and point['gold']==g and point['at']==d['at'] and
            point['phase']==phase and point['n']==d['n'] and point['seed']==seed and
            point['script']==token(d['script']) and point['locked']==d['mean'] and
            Plan.decode(doc['plan'])==p and encode(p.members)==encode(point['equipment']) and
            doc['hash']==hashlib.sha256(encode(values)).hexdigest() and status['mode']=='done',
            'changed plan, seed, or source')
    source=doc['profile']
    require([m['name'] for m in source]==list(pool.team.names) and
            abs(sum(m['seconds'] for m in source)-DURATION)<.001 and
            abs(sum(m['total']['dps'] for m in source)-d['mean'])<.001 and
            all(abs(m['total']['dps']-t['dps'])<.006 for m,t in zip(source,d['scenes'][0]['members'])),
            'invalid per-person accounting')
    text=render(p,pool.team,DURATION,n)
    rows=list(probes(pool.team,p,text,pool.catalog,g,n,False))
    require(point['samples']==len(rows)*n and status['samples']==(point['samples'] if phase==3 else 0),
            'perturbation cost')
    if phase==2:
        expected,mean,tests,_=previous(a,pool,g,p,rows)
        require(point['probeSeed']==expected and point['base']==round(mean,3) and
                doc['probes']==tests and not doc['raw'],'different prior')
    else:
        raw_trials(doc,rows,values)
    hints=roles(source)
    for i,m in enumerate(source):
        member=view(m,hints[i],i,doc['probes'])
        require(point['actors'][i]==member and abs(sum(row[0] for row in member['groups'].values())-
                member['dps'])<.002 and abs(member['dps']/point['locked']-member['share'])<1e-6,
                'inconsistent displayed member')
    if bench:
        count=a.replay
        b=bench.run(render(p,pool.team,DURATION,count),count,seed,pool.team.goal,True)
        require(b['trace']['particleCount']==19*count and len(b['values'])==count and
                all(abs(v-w)<1e-5 for v,w in zip(b['values'],values)),'incorrect replay')
        if phase==3:
            pos=g%len(rows)
            config=rows[pos][-1]
            head=render(p,pool.team,DURATION,count).split('\n',1)[0]
            b=bench.run(head+'\n'+config.split('\n',1)[1],count,seed,pool.team.goal,True)
            require(len(b['values'])==count and all(abs(x-y)<1e-5 for x,y in
                    zip(b['values'],doc['raw'][pos+1]['values'])),'probe replay failed')
    return dict(team=k,gold=g,seed=seed,n=d['n'],goal=pool.team.goal,config=d['script'],detail=True,
                values=values,interventions=[s.split('\n',1)[1].split(pool.team.names[i]+' add stats ',1)[1].split(';',1)[0]
                                           for i,group,key,step,s in rows])


def publish_point(doc):
    """Retain the recipient of every measured effect and split manual hits from A4."""
    point=doc['point']
    actors=[]
    for i,(actor,source) in enumerate(zip(point['actors'],doc['profile'])):
        flow=[]
        for v in doc['probes']:
            if v['slot']!=i:
                continue
            row=actor['probes'][len(flow)]
            parts=[round(x,9) for x in v['effects']]
            require(len(parts)==len(v['bursts'])==4 and
                    [v['group'],v['stat'],v['step']]==row[:3] and
                    abs(sum(parts)-row[3])<3e-9 and parts[i]==row[5] and v['bursts'][i]==row[7],
                    'recipient attribution mismatch')
            flow.append(parts+list(v['bursts']))
        require(len(flow)==len(actor['probes']),'unmatched stat effects')
        actors.append(dict(actor,flow=flow))
    require(len(actors)==4 and actors[0]['name']=='yanfei','missing Yanfei')
    # Hit groups are distinct by source, element, scaling stat and seal count.
    # A triggered hit (A4) counts for damage but never as a cast or a consumed seal.
    charges=[]
    for h in doc['profile'][0]['sources']:
        if h['kind']!='charged':
            continue
        mark=h['seals'] if h['source']=='Charge Attack' else -1 if h['source']=='Blazing Eye (A4)' else -2
        require((0<=mark<=4 if h['source']=='Charge Attack' else h['seals']==-1)
                and 0<=h['vapes']<=h['hits'] and h['dps']>0,'wrong charge source')
        charges.append([mark,h['dps'],h['hits'],h['vapes'],h['cr'],h['over'],h['cd']])
    charges.sort(key=lambda h:-h[0])
    total=actors[0]['groups'].get('charged',[0]*6)
    require(abs(sum(h[1] for h in charges)-total[0])<.002 and
            sum(h[2] for h in charges)==total[1] and sum(h[3] for h in charges)==total[4],
            'incorrect manual hit accounting')
    return dict(point,actors=actors,charges=charges)


def summarize(points):
    require(len({p['gold'] for p in points})==len(points),'duplicate gold')
    result=[]
    for i in range(4):
        members=[p['actors'][i] for p in points]
        require(len({m['name'] for m in members})==1,'mixed slot')
        result.append(dict(name=members[0]['name'],roles=Counter(m['role'] for m in members),
            primary=Counter(m['main'] or 'none' for m in members),
            axes=Counter(key for m in members for key in m['axes']),
            share=round(median(m['share'] for m in members),8),
            charged=round(median(m['groups'].get('charged',[0])[0]/m['dps'] if m['dps'] else 0
                                 for m in members),8)))
    return result


def build(a,keys,cfg,bench):
    catalog=read_catalog()
    output={}
    archive=[]
    for k in keys:
        pool=Pool(BY_KEY[k],catalog)
        points=[]
        gear,sets={},{}
        log=hashlib.sha256()
        for g in range(pool.low,pool.high+1):
            file=file_at(a.out,k,g)
            doc=inflate(file)
            log.update(file.read_bytes())
            archive.append(validate(a,pool,g,doc,bench))
            point=publish_point(doc)
            for b in Plan.decode(doc['plan']).members:
                gear[b.weapon]=catalog['weapons'][b.weapon]['name']
                sets[b.artifact]=catalog['sets'][b.artifact]
            points.append(point)
        summary=summarize(points)
        output[k]=dict(**cfg,team=k,points=points,summary=summary,replayed=a.replay,gear=gear,
                       sets=sets,hash=log.hexdigest(),samples=sum(p['samples'] for p in points))
        print('checked',k,len(points),summary[0],flush=True)
    require(len(archive)==225,'incomplete table')
    return output,archive


def asset(key,phase):
    return 'kirara-120-c1-roles'+str(phase)+'-'+key+'.js'


def handle(a):
    keys=sorted(a.teams.split(','))
    cfg=setup(a)
    require(len(keys)==7 and set(keys)==NICOLE and 4<=a.replay<=COUNTS[a.phase] and
            load_latest(a.out/'settings.json')==cfg,'wrong atlas')
    bench=Bench(a.binary) if not a.public else None
    try:
        tables,archive=build(a,keys,cfg,bench)
    finally:
        if bench:
            bench.close()
    files={asset(k,a.phase):encode([v]) for k,v in tables.items()}
    hashes={k:hashlib.sha256(v).hexdigest() for k,v in files.items()}
    lines=b'\n'.join(map(encode,archive))+b'\n'
    if not a.public:
        require(not a.bundle.exists(),'archive exists')
        with zipfile.ZipFile(a.bundle,'x') as z:
            for k,v in files.items():
                zip_write(z,k,v)
            zip_write(z,'hashes.json',encode(hashes))
            zip_write(z,'replay.jsonl',lines)
            for k in keys:
                for v in tables[k]['points']:
                    g=v['gold']
                    zip_write(z,f'trials/{k}/{g:02d}.gz',file_at(a.out,k,g).read_bytes())
    else:
        require(a.sha256==digest(a.bundle),'changed archive')
        with zipfile.ZipFile(a.bundle) as z:
            require(z.testzip() is None and z.read('hashes.json')==encode(hashes)
                    and z.read('replay.jsonl')==lines and
                    all(z.read(k)==v for k,v in files.items()),'different replay tables')
        for name,v in files.items():
            dest=a.public/name
            require(not dest.exists() or digest(dest)==hashes[name],'would replace a different profile')
        for name,v in files.items():
            dest=a.public/name
            atomic(dest,v)
            dest.chmod(0o644)
            require(digest(dest)==hashes[name],'failed to publish')
    print('hashes',encode(hashes).decode(),flush=True)
    print('verified',len(archive),sum(x['samples'] for x in tables.values()),digest(a.bundle),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    options(parser)
    parser.add_argument('--replay',type=int,default=4)
    parser.add_argument('--bundle',type=Path,required=True)
    parser.add_argument('--public',type=Path)
    parser.add_argument('--sha256')
    handle(parser.parse_args())
