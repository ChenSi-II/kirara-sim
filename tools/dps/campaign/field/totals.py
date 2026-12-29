"""Independent accounting for finished, non-overlapping search batches.

Read the saved heats instead of inferred counts from CPU runtime. Auditing a
survey compares each slot with the canonical enumeration, including the last
partial chunk. Holdout samples are counted separately by publish.py.
"""
import argparse
from collections import Counter
from math import comb
from pathlib import Path

from ..live.bench import stable_seed
from ..live.rules import FIRST_FREE
from ..model import require
from .batch import digest, location
from .pool import DRIVERS, VERSION, Library, read, save
from .edition import rite
from .scout import groups


class Coverage:
    """Count unordered teams once per driver even when sources overlap.

    One byte per possible (sorted) triple. Distinguish attempts, accepted
    scripts, 4-gold attempts, and successful 4-gold screens.
    """
    def __init__(self,lib):
        self.lib=lib
        self.id={k:i for i,k in enumerate(lib.keys)}
        self.n=len(self.id)
        self.rows={k:bytearray(self.n**3) for k in DRIVERS}
        self.data={k:Counter() for k in DRIVERS}

    def add(self,k,trio,four,ok,valid4,*,qualified=False,screen=False):
        a,b,c=trio
        i,j,h=self.id[a],self.id[b],self.id[c]
        require(i<j<h and k not in trio and (not valid4 or four and ok),'invalid coverage entry')
        require(not qualified or valid4,'cannot qualify a rejected script')
        pos=(i*self.n+j)*self.n+h
        prev=self.rows[k][pos]
        flags=1|2*int(ok)|4*int(four)|8*int(valid4)|16*int(qualified)|32*int(screen and qualified)
        if prev|flags==prev:
            return
        self.rows[k][pos]|=flags
        d=self.data[k]
        for bit,key in ((1,'teams'),(2,'accepted'),(4,'four'),(8,'acceptedFour'),
                        (16,'qualifiedFour'),(32,'firstFour')):
            if flags&bit and not prev&bit:
                d[key]+=1
        if not prev:
            d['rite']+=int(rite((k,*trio)))

    def result(self):
        n=comb(self.n-1,3)
        total=sum(self.data.values(),Counter())
        return dict(**total,byDriver=self.data,possible=n,exhaustive=all(
                    r['four']==n for r in self.data.values()))


def check_coverage(coverage,rosters):
    if 'byDriver' not in coverage:
        # The original screen used the entire 125-character catalogue.
        require(coverage['teams']==len(DRIVERS)*310124,'incomplete historical screen')
        return
    rows=coverage['byDriver']
    require(set(rows)==set(DRIVERS) and coverage['possible']==310124,'wrong roster universe')
    for key in ('teams','accepted','four','acceptedFour','rite','qualifiedFour','firstFour'):
        require(coverage.get(key,0)==sum(r.get(key,0) for r in rows.values()),'wrong coverage total')
    require(coverage['exhaustive']==all(r['four']==coverage['possible'] for r in rows.values()),
            'incomplete four-gold enumeration')
    active=Counter(t['names'][0] for t in rosters.values())
    for k,r in rows.items():
        require(0<active[k]<=r['acceptedFour']<=r['four']<=r['teams']<=coverage['possible']
                and 0<=r.get('firstFour',0)<=r.get('qualifiedFour',0)<=r['acceptedFour']
                and r['acceptedFour']<=r['accepted']<=r['teams'] and 0<=r['rite']<=r['teams'],
                'invalid coverage for '+k)


def audit_screen(lib,root,meta,coverage=None,recall=None):
    counts=Counter()
    profiles={}
    modes=meta['levels']
    require(meta['drivers'] and set(meta['drivers'])<=set(DRIVERS),'wrong survey group')
    for k in meta['drivers']:
        by_tier=Counter()
        totals=Counter()
        triples=groups(lib,k,modes[0],meta['version'],meta.get('tiers',[1,2,3,4]),
                       meta.get('riteOnly',False),meta.get('scope','all'))
        seeds={mode:stable_seed(meta['version'],'rosters',k,mode) for mode in modes}
        for i,path in enumerate(sorted((root/k).glob('*.json.gz'))):
            doc=read(path)
            require(doc['driver']==k and doc['chunk']==i and doc['levels']==modes
                    and doc['seeds']==seeds,'mixed survey files')
            rows=doc['rows']
            require(0<len(rows)<=meta['chunk'] and path.name==f'{i:04d}.json.gz','wrong chunk')
            failures=0
            for names,*values in rows:
                require(tuple(names)==next(triples,None) and len(values)==len(modes),'triple missing or repeated')
                tier=int(k not in lib.free)+sum(n not in lib.free for n in names)
                by_tier[tier]+=1
                if coverage is not None:
                    coverage.add(k,names,any(v[4]==4 for v in values),any(v[0]>0 for v in values),
                                 any(v[4]==4 and v[0]>0 for v in values),
                                 qualified=any(v[4]==4 and v[3]==2 for v in values),screen=True)
                for mode,(team,personal,field,status,gold) in zip(modes,values):
                    if recall is not None and mode=='4':
                        recall.add(k,names,(team,personal,field,status,gold),root.name)
                    target=tier if mode=='low' else (tier*7+20-sum(n in FIRST_FREE for n in (k,*names))
                             if mode=='full' else int(mode))
                    require(gold==target and 0<=field<=120 and status in (0,1,2)
                            and 0<=personal<=team+.01,'invalid survey row')
                    failures+=int(team==0)
            require(failures==sum(doc['errors'].values()) and
                    doc['samples']+failures==len(rows)*len(modes),'incorrect screen count')
            reruns=sum(doc.get('fallback',{}).values())
            require(not reruns or meta.get('repair'),'unexpected fallback')
            totals.update(trials=doc['samples'],samples=doc['samples'],errors=failures+reruns,
                          retries=reruns,teams=len(rows))
        require(next(triples,None) is None and totals['teams']>0,'survey truncated')
        counts.update(totals)
        profiles[k]=dict(**totals,tiers=dict(by_tier))
    return dict(counts=counts,drivers=profiles,levels=modes,scheme=meta['scheme'])


def audit_queues(roots,engine,catalog,ids,coverage=None):
    counts=Counter()
    inputs={}
    for root in roots:
        meta=read(root/'manifest.json')
        require((meta['engine'],meta['catalog'],meta['version'])==(engine,catalog,VERSION),'wrong queue build')
        require(meta['id'] not in ids,'duplicate search round')
        ids.add(meta['id'])
        jobs=(meta.get('extra') or {}).get('points',meta['jobs'])
        paths=sorted(root.glob('*/*.json.gz'))
        require(len(paths)==jobs,'incomplete queue '+str(root))
        subtotal=Counter()
        for path in paths:
            d=read(path)
            require(location(root,d['key'],d['gold'])==path and d['round']==meta['id'],'inconsistent search output')
            if coverage is not None:
                coverage.add(d['names'][0],d['names'][1:],d['gold']==4,True,d['gold']==4,
                             qualified=d['gold']==4 and any(f['strict'] for f in d['finalists']))
            samples=trials=screen=0
            for tag,n,seed,qty,_ in d['heats']:
                require(seed==stable_seed(VERSION,'search',meta['id'],d['names'][0],d['gold'],tag)
                        and n>0 and qty>0,'unexpected heat')
                samples+=n*qty
                trials+=qty
                if tag==0:
                    screen+=qty
            require(samples==d['samples'] and screen==d['unique'] and d['finalists'],'wrong sample count')
            if d.get('retained'):
                winner=d['finalists'][0]
                held=d['retained']
                require(len({x['id'] for x in held})==len(held) and
                        all(x['n'] in (0,winner['n']) for x in held),'incomplete historical comparison')
                failed=sum(x['n']==0 for x in held)
                require(failed<=sum(d['errors'].values()),'unaccounted dropped incumbent')
                subtotal.update(retained=len(held)-failed,disqualified=failed,
                                recovered=int(winner['id'] in {x['id'] for x in held[1:]}),
                                incumbent=int(winner['id']==held[0]['id']))
            subtotal.update(trials=trials,samples=samples,unique=screen,errors=sum(d['errors'].values()),jobs=1)
        counts.update(subtotal)
        inputs[root.name]=dict(counts=subtotal,manifest=meta)
        print(root.name,dict(subtotal),flush=True)
    return counts,inputs


def current(lib,engine,catalog,surveys,openings,stages,recall=None):
    """Only the current engine's campaigns contribute to these numbers."""
    ids=set()
    coverage=Coverage(lib)
    times=[]
    fit=Counter()
    stats=Counter()
    trained={}
    used=set()
    pools={}
    for path in openings:
        d=read(path)
        require(d['version']==VERSION and d['engine']==engine and d['catalog']==catalog and
                set(d['drivers'])<=set(DRIVERS) and digest(path) not in trained,'wrong training input')
        trained[digest(path)]=path.name
        for k,profile in d['drivers'].items():
            for r in profile.values():
                fit.update(trials=r['trials'],samples=r['samples'],errors=sum(r['errors'].values()))
    for root in surveys:
        path=root/'manifest.json'
        meta=read(path)
        times.append(int(path.stat().st_mtime))
        require(meta['engine']==engine and meta['catalog']==catalog and meta['version']==VERSION
                and root.name not in pools,'mixed or repeated survey')
        if 'openings' in meta:
            require(meta['openings'] in trained,'missing training data')
            used.add(meta['openings'])
        data=audit_screen(lib,root,meta,coverage,recall)
        pools[root.name]=dict(**data,manifest=meta)
        stats.update(data['counts'])
        print(root.name,dict(data['counts']),flush=True)
    require(used==set(trained),'unused training results')
    phases=[]
    if openings:
        phases.append(dict(label='跨队连招比较',**fit))
    if surveys:
        phases.append(dict(label='分档阵容初筛',**stats))
    runs={}
    for label,*paths in stages:
        roots=list(map(Path,paths))
        require(roots,'empty stage')
        times.extend(int((p/'manifest.json').stat().st_mtime) for p in roots)
        tally,data=audit_queues(roots,engine,catalog,ids,coverage)
        runs.update(data)
        phases.append(dict(label=label,**tally))
    return dict(begin=min(times),engine=engine,catalog=catalog,coverage=coverage.result(),
                search=runs,stages=phases,surveys=pools,training=trained)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    p.add_argument('--surveys',type=Path,nargs='+')
    p.add_argument('--openings',type=Path)
    p.add_argument('--binary',type=Path,help='count a new, independently screened cohort')
    p.add_argument('--trained',type=Path,nargs='+',default=[])
    p.add_argument('--teams',type=Path,help='retain four-gold screen ranks for the final lineup')
    p.add_argument('--nominees',action='append',nargs='+',default=[],metavar=('LABEL','LIST'))
    p.add_argument('--screen-report',type=Path)
    p.add_argument('--stage',action='append',nargs='+',default=[],metavar=('LABEL','PATH'))
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    lib=Library(args.catalog)
    catalog=digest(args.catalog)
    if args.binary:
        require(not args.screen_report and not args.openings,'duplicate reporting modes')
        recall=None
        if args.teams:
            from .recall import Recall
            recall=Recall(lib,read(args.teams)['teams'],[(key,files) for key,*files in args.nominees])
        doc=current(lib,digest(args.binary),catalog,args.surveys or [],args.trained,args.stage,recall)
        if recall:
            doc['screen']=recall.finish(doc['coverage'])
        save(args.out,doc)
        print('coverage',doc['coverage'],'samples',sum(r['samples'] for r in doc['stages']))
        return
    if args.screen_report:
        doc=read(args.screen_report)
        require(doc['catalog']==catalog and not doc['search'],'need an unmodified survey report')
    else:
        require(args.surveys and args.openings,'need surveys and learned openings')
        opened=read(args.openings)
        engine=opened['engine']
        require(opened['version']==VERSION and opened['catalog']==catalog,'wrong opening catalog')
        source=opened['source']
        coverage={}
        stats=Counter()
        fit=Counter()
        for k in DRIVERS:
            for item in opened['drivers'][k].values():
                fit.update(trials=item['trials'],samples=item['samples'],errors=sum(item['errors'].values()))
        begin=min(int((path/'manifest.json').stat().st_mtime) for path in args.surveys)
        per=comb(len(lib.keys)-1,3)
        for path in args.surveys:
            meta=read(path/'manifest.json')
            require(path.name not in coverage and meta['engine']==engine and meta['catalog']==catalog
                    and meta['version']==VERSION,'mixed or duplicate survey')
            if 'openings' in meta:
                require(meta['openings']==digest(args.openings),'alternate opening inputs')
            result=audit_screen(lib,path,meta)
            stats.update(result['counts'])
            coverage[path.name]=result
            print(path.name,dict(result['counts']),flush=True)
        require(any(digest(root/'manifest.json')==source for root in args.surveys),'opening survey missing')
        levels=Counter()
        for item in coverage.values():
            for level in item['levels']:
                levels[level]+=item['counts']['teams']
        require(levels['4']==levels['full']==levels['12']==per*len(DRIVERS),'incomplete coverage')
        require(levels['1']+levels['low']==(per-comb(len(lib.keys)-1-len(lib.free),3))*len(DRIVERS),
                'incomplete minimum-cost coverage')
        coverage.update(perDriver=per,teams=per*len(DRIVERS),levels=levels)
        doc=dict(begin=begin,engine=engine,catalog=catalog,coverage=coverage,search={},
                 stages=[dict(label='阵容枚举与分档初筛',**stats),dict(label='跨队连招比较',**fit)])
    ids=set()
    for label,*paths in args.stage:
        roots=list(map(Path,paths))
        require(roots,'empty stage')
        stats,entries=audit_queues(roots,doc['engine'],catalog,ids)
        doc['search'].update(entries)
        doc['stages'].append(dict(label=label,**stats))
    save(args.out,doc)
    print('search samples',sum(r['samples'] for r in doc['stages']))


if __name__=='__main__':
    main()
