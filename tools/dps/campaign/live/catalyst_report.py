"""Check raw paired weapon tests against their source and export small phone tables."""
import argparse
from collections import Counter
from hashlib import sha256
from math import isfinite, sqrt
from pathlib import Path
from statistics import fmean, median, stdev

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .catalyst import (KEEP, RACE, SCREEN, VERSION, WEAPONS, arms, grid, paired, sample)
from .discover import digest, inflate
from .duet_search import file_at
from .engine import Bench, SEED_SPACE, stable_seed
from .network import NICOLE
from .pairwise import triangle, contrast
from .roster import BY_KEY
from .rules import Plan, validate, weapon_cost
from .run import atomic, encode, load_latest

REPORT = 'weapon-test-1'


def delta(a, b):
    return [*paired(a,b)]


def compact(data, ref, original):
    values = data['values']
    na = sum(n for source,n in data['sources'].items() if source.startswith('Normal'))
    charge = sum(n for source,n in data['sources'].items()
                 if source in ('Charge Attack','Blazing Eye (A4)'))
    return dict(dps=data['mean'],half=data['half'],driver=data['driver'],vs=delta(values,ref),
                original=delta(values,original),cr=data['cr'],over=data['overflow'],
                rate=data['rate'],q=data['burst'],e=data['skill'],a=round(na,2),z=round(charge,2))


def artifact(p):
    b=p.members[0]
    return [b.artifact,list(b.mains),dict(b.rolls)]


def check(pool,g,record,source,bench,replay):
    k = pool.team.key
    phase = record['phase']
    p=Plan.decode(source['plan'])
    require(record['version']==VERSION and (k,g,phase)==(record['team'],record['gold'],source['detail']['phase'])
            and source['detail']['team']==k and source['detail']['gold']==g
            and Plan.decode(record['source'])==p,'mismatched reference')
    width,n=record['width'],record['verify']
    require(32<=width<=128 and 32<=n<=2048 and 0<=replay<=n,'reference samples')
    require(record['samples']==WEAPONS*(width*SCREEN+KEEP*RACE+2*n),'unexpected experiment count')
    require(record['seeds']==[stable_seed(SEED_SPACE,VERSION,k,g,phase,job)
            for job in ('pilot','race','lock')],'seed mismatch')
    rows=record['rows']
    name=p.members[0].weapon
    paid=weapon_cost(name,pool.catalog)
    ref='surfsup' if paid else name
    require(len(rows)==WEAPONS and ref==record['reference'] and paid==record['paid'],'wrong class')
    weapons={r['weapon']:r for r in rows}
    baseline=weapons[name]['fixedTest']['values']
    refrow=weapons[ref]
    options=list(grid(pool,g,p,width))
    result=[]
    for base,r in zip(arms(pool,p),rows):
        require(Plan.decode(r['fixed'])==base and r['weapon']==base.members[0].weapon and
                r['rank']==base.members[0].refine,'fixed arm')
        fixed=base
        require([v[0] for v in r['pilot']]==list(range(width)),'missing screen')
        require(all(isfinite(m) and m>0 and (rate is None or 0<=rate<=1)
                    for i,m,rate in r['pilot']+r['race']),'nonfinite trial')
        top=sorted((x for x in r['pilot'] if x[2] is not None),key=lambda t:-t[1])[:KEEP]
        require(len(r['race'])==KEEP and [t[0] for t in top]==[t[0] for t in r['race']],'bad promotion')
        winner=max(r['race'],key=lambda t:t[1])[0]
        b=options[winner].members[0]
        tuned=base.change(0,artifact=b.artifact,mains=b.mains,rolls=b.rolls)
        require(r['index']==winner and Plan.decode(r['chosen'])==tuned,'refit changed after lock')
        item=dict(id=r['weapon'],weapon=pool.catalog['weapons'][r['weapon']]['name'],
                  rank=r['rank'],build=artifact(tuned))
        for test,plan,col in (('fixedTest',fixed,'raw'),('chosenTest',tuned,'fit')):
            validate(plan,pool.team,pool.catalog,g)
            s=r[test]
            values=s['values']
            require(len(values)==n and all(isfinite(v) and 0<v<1e10 for v in values),'bad sample')
            require(abs(fmean(values)-s['mean'])<.001 and abs(1.96*stdev(values)/sqrt(n)-s['half'])<.002,
                    'lock summary')
            require(s['pair']==paired(values,refrow[test]['values']),'wrong gap')
            if replay:
                back=sample(bench,pool,g,plan,replay,record['seeds'][2],True)
                re=back.samples[0]
                require(re['trace']['particleCount']==19*replay and
                        all(abs(a-b)<1e-5 for a,b in zip(re['values'],values[:replay])),'replay mismatch')
            item[col]=compact(s,refrow[test]['values'],baseline)
        item['refit']=delta(r['chosenTest']['values'],r['fixedTest']['values'])
        result.append(item)
    pairs = {}
    for field,stage in [('raw','fixedTest'),('fit','chosenTest')]:
        values = [r[stage]['values'] for r in rows]
        pairs[field] = triangle(values[0], values[1:])
        ref_index = next(j for j,r in enumerate(result) if r['id']==ref)
        for j,r in enumerate(result):
            delta_v,half_v=contrast(pairs[field],ref_index,j)
            require(max(abs(x-y) for x,y in zip([delta_v,half_v],r[field]['vs']))<.0011,
                    'invalid reference comparison')
    return dict(team=k,gold=g,phase=phase,weapon=name,ref=ref,paid=paid,source=artifact(p),pairs=pairs,
                teamGear=[[b.cons,b.weapon,b.refine,b.level] for b in p.members],
                rotation=source['detail']['rotation']['field'],count=record['samples'],verify=n,width=width,
                seed=record['seeds'][-1],at=record['at'],rows=result)

def overview(report):
    """Count matched wins within each weapon class, without conflating prices."""
    all_rows=[row for items in report.values() for row in items]
    groups={}
    for paid in (False, True):
        items=[row for row in all_rows if bool(row['paid'])==paid]
        if not items:
            continue
        group={}
        for j,first in enumerate(items[0]['rows']):
            key=first['id']
            require(all(item['rows'][j]['id']==key for item in items),'inconsistent class')
            row=dict(name=first['weapon'],selected=sum(v['weapon']==key for v in items))
            for mode in ('fit','raw'):
                pairs=[v['rows'][j][mode]['vs'] for v in items]
                leads=sum(v['rows'][j][mode]['dps']==max(r[mode]['dps'] for r in v['rows'])
                          for v in items)
                row[mode]=dict(first=leads,median=round(median(d[2] for d in pairs),7),
                               up=sum(x>h for x,h,_ in pairs),down=sum(x<-h for x,h,_ in pairs))
            group[key]=row
        groups['paid' if paid else 'free']=dict(n=len(items),arms=group)
    return groups


def build(args):
    catalog=read_catalog()
    header=load_latest(args.root/'manifest.json')
    engine=digest(args.binary)
    cfg=load_latest(args.data/'settings.json')
    require(cfg['engine']==header['engine']==engine and cfg['seedSpace']==header['seedSpace']==SEED_SPACE,
            'wrong engine')
    require(args.replay>0 and (cfg['phase']==3 or args.pilot and cfg['phase']==1),'wrong stage')
    report={}
    counts=Counter()
    wins=Counter()
    inputs=[]
    bench=Bench(args.binary)
    try:
        for k in sorted(NICOLE):
            pool=Pool(BY_KEY[k],catalog)
            items=[]
            for g in range(pool.low,pool.high+1):
                f=file_at(args.data,k,g)
                if not f.is_file() and args.pilot:
                    continue
                row=inflate(f)
                require((row['phase'],row['width'],row['verify'])==(cfg['phase'],cfg['width'],cfg['verify']),
                        'profile changed')
                frozen=read_checkpoint(args.root,k,g,row['phase'])
                item=check(pool,g,row,frozen,bench,args.replay)
                items.append(item)
                inputs.append(digest(f))
                best=max(item['rows'],key=lambda a:a['fit']['dps'])
                wins[best['id']]+=1
                counts.update(budgets=1,paid=row['paid'],simulations=row['samples'])
            if items:
                report[k]=items
                print('checked',k,len(items),flush=True)
    finally:
        bench.close()
    require(counts['budgets'] and (args.pilot or counts['budgets']==225),'incomplete tests')
    rev=sha256(encode([REPORT,inputs,digest(Path(__file__))])).hexdigest()[:16]
    folder=args.out
    folder.mkdir(parents=True,exist_ok=True)
    def emit(name,doc):
        raw=encode([doc])
        file=folder/('kirara-120-c1-catalyst'+name+'.js')
        if file.exists():
            require(file.read_bytes()==raw,'report version changed')
        else:
            atomic(file,raw)
        return sha256(raw).hexdigest()
    teams={}
    for k,items in report.items():
        name='-'+k+'-'+rev
        h=emit(name,dict(version=REPORT,rev=rev,id=k,items=items))
        teams[k]=dict(golds=[q['gold'] for q in items],sha256=h)
    index=dict(version=REPORT,engine=engine,seedSpace=SEED_SPACE,rev=rev,pilot=args.pilot,phase=cfg['phase'],
               verify=cfg['verify'],width=cfg['width'],keep=KEEP,screen=SCREEN,race=RACE,
               replay=args.replay,teams=teams,counts=counts,best=wins,overview=overview(report))
    print('verified',rev,counts,wins,emit('',index),flush=True)


def check_extension(folder, web, old, new):
    """A matching pilot can add comparisons but cannot revise a result."""
    omitted={'overview','teams','rev'}
    def core(obj):
        return {k:v for k,v in obj.items() if k not in omitted}
    require(core(old)==core(new) and set(old['teams'])==set(new['teams']), 'different pilot')
    for k in old['teams']:
        def read(src,meta):
            f=src/('kirara-120-c1-catalyst-'+k+'-'+meta['rev']+'.js')
            require(digest(f)==meta['teams'][k]['sha256'],'pilot release changed')
            doc,=load_latest(f)
            return [{name:v for name,v in row.items() if name!='pairs'} for row in doc['items']]
        require(read(web,old)==read(folder,new),'cannot revise earlier arms')


def publish(folder,web,expected,previous):
    file=folder/'kirara-120-c1-catalyst.js'
    src=file.read_bytes()
    require(sha256(src).hexdigest()==expected,'unverified report')
    info,=load_latest(file)
    require(info['version']==REPORT and set(info['teams'])<=NICOLE,'unexpected team')
    existing=web/file.name
    if existing.exists():
        if digest(existing)==expected:
            return
        require(previous and digest(existing)==previous,'previous report changed')
        old,=load_latest(existing)
        require(old.get('pilot'),'no downgrade')
        if info.get('pilot'):
            check_extension(folder,web,old,info)
        raw = existing.read_bytes()
        require(sha256(raw).hexdigest()==previous,'old report changed while publishing')
        atomic(folder/'previous.js',raw)
        # Keep the published pilot addressable after replacing the default index.
        if not info.get('pilot'):
            old_index = web/'kirara-120-c1-catalyst-pilot.js'
            if old_index.exists():
                require(digest(old_index)==previous,'pilot history conflict')
            else:
                atomic(old_index,raw)
    for k,row in info['teams'].items():
        path=folder/('kirara-120-c1-catalyst-'+k+'-'+info['rev']+'.js')
        target=web/path.name
        raw=path.read_bytes()
        require(sha256(raw).hexdigest()==row['sha256'],'unverified details')
        if target.exists():
            require(digest(target)==row['sha256'],'detail conflict')
        else:
            atomic(target,raw)
    atomic(existing,src)
    print('published',info['counts'],digest(existing))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary',type=Path)
    p.add_argument('--root',type=Path)
    p.add_argument('--data',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--replay',type=int,default=3)
    p.add_argument('--pilot',action='store_true')
    p.add_argument('--sha256')
    p.add_argument('--previous')
    p.add_argument('--public',type=Path)
    args=p.parse_args()
    if args.public:
        publish(args.out,args.public,args.sha256,args.previous)
    else:
        build(args)


if __name__=='__main__':
    main()
