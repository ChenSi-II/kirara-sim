"""Re-open the exported dashboard as a client and seal its complete file list."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from ..live.run import snapshot
from ..live.rules import character_cost,weapon_cost
from ..live.bench import stable_seed
from ..model import require
from .batch import digest
from .edition import prices,driver_prices,rite,GROUP,QIXUAN,schedule
from .totals import check_coverage
from .pool import DRIVERS, VERSION, read, save
from .publish import PREFIX, context, public_id, build_rows
from .race import fingerprint


def payload(path):
    require(path.is_file() and not path.is_symlink(), 'missing or unsafe file: '+path.name)
    def invalid(number):
        raise ValueError('non-finite JSON number '+number)
    doc=json.loads(path.read_bytes(),parse_constant=invalid)
    require(isinstance(doc,list) and len(doc)==1 and isinstance(doc[0],dict),'expected a single JSON record')
    return doc[0]


def check_increment(doc,catalog,job,n):
    """Audit the published scripts without access to the proposal code."""
    data=doc['increment']
    require(data['n']==n and data['seed']==stable_seed(VERSION,'increment-paired',job['key']),
            'wrong paired samples')
    before=doc['script'].replace(f"iteration={doc['n']} ",f'iteration={n} ',1)
    seen=set()
    tally=data['tally']
    require(tally['pairs']==len(data['checks']) and
            tally.get('probe',0)+(1+tally['pairs'])*n==tally['samples'],'bad purchase totals')
    for row in data['checks']:
        axis=row['axis']
        require(0<=axis<8 and axis not in seen,'duplicate purchase')
        seen.add(axis)
        i=axis//2
        member=doc['members'][i]
        k=member['name']
        old=member['weapon']
        w,r=row['weapon'],row['refine']
        lines=before.splitlines(keepends=True)
        if axis%2:
            require(row['cons']==member['cons'] and catalog['weapons'][w]['type']==catalog['characters'][k]['type']
                    and weapon_cost(w,catalog) and r==1+member['refine']*weapon_cost(old,catalog)
                    and (r==1 or w==old) and r<=5,'not a one-gold weapon change')
            lines[4+i*4]=f'{k} add weapon="{w}" refine={r} lvl=90/90;\n'
        else:
            c=row['cons']
            require(w==old and r==member['refine'] and 0<=c<=6
                    and character_cost(k,c,catalog)==1+character_cost(k,member['cons'],catalog),
                    'not a one-gold constellation change')
            lines[3+i*4]=lines[3+i*4].replace(f"cons={member['cons']} ",f'cons={c} ',1)
        require(''.join(lines)==row['script'],'another change in the paired script')
        for key in ('team','own'):
            stats=row[key]
            require(stats['half']>=0 and abs(stats['mean']-data[key]-stats['delta'])<.0016,
                    'inconsistent paired comparison')
    return Counter(tally,rosters=1,valid=sum(c['valid'] for c in data['checks']))


def inventory(directory,lock,totals,binary):
    require(directory.is_dir() and not directory.is_symlink(),'unsafe data root')
    files={}
    def entry(stem):
        path=directory/(PREFIX+stem+'.js')
        require(path.name not in files,'duplicate path '+path.name)
        result=payload(path)
        files[path.name]=digest(path)
        return result
    idx=entry('index')
    live=entry('live')
    log=entry('changes')
    meta=idx['meta']
    report=read(totals)
    locked=read(lock)
    require(meta['demo'] is False and not locked['partial'] and not locked['bad'],'test data')
    require(live['status']=='complete' and idx['rev']==live['rev']==log['rev'],'not a single release')
    require(meta['seedSpace']==locked['version']==VERSION and meta['duration']==120,'wrong format')
    require(meta['lock']==digest(lock) and meta['catalog']==report['catalog']==locked['catalog'],'wrong inputs')
    require(meta['engine']==meta['searchEngine']==report['engine']==digest(binary),'mixed binaries')
    require(meta.get('controls')==locked.get('controls',{}).get('counts'),'different control coverage')
    require(meta['stages'][:-1]==report['stages'] and
            live['samples']==sum(s['samples'] for s in meta['stages']),'wrong search accounting')
    require(tuple(meta['drivers'])==DRIVERS and meta['coverage']==report['coverage'],'incomplete search')
    check_coverage(meta['coverage'],locked['teams'])
    if 'ranges' in meta:
        require(meta['ranges']=={k:[prices(k).start,prices(k).stop-1] for k in DRIVERS}
                and meta['edition']==GROUP and meta['requireDamageLead'] is (not QIXUAN),
                'incorrect edition rules')
    teams={public_id(k):v for k,v in locked['teams'].items()}
    modules=Counter()
    require(len(teams)==len(locked['teams'])==len(idx['teams']),'wrong party count')
    jobs={(public_id(j['key']),j['gold']):j for j in locked['jobs']}
    require(len(jobs)==len(locked['jobs'])==idx['total']==live['total']==len(log['history']),'wrong point count')
    history={(key,g):record for key,g,record in log['history']}
    require(history.keys()==jobs.keys(),'wrong history')
    covered=defaultdict(set)
    counts=Counter()
    increments=Counter()
    splits=Counter()
    require(('allocations' in meta)==('supplement' in locked),'missing spending audit')
    checkpoint_teams=0
    builds=defaultdict(dict)
    extra=idx.get('specialists',{})
    if locked.get('personal'):
        require(set(extra)==set(DRIVERS) and all(len(v)==len(prices(k)) for k,v in extra.items()),
                'incomplete specialist data')
    else:
        require(not extra,'unlocked specialist data')
    for t in idx['teams']:
        key=t['id']
        require(re.fullmatch('f[0-9a-f]{10}',key) and key in teams,'bad identifier')
        target=teams.pop(key)
        if 'screen' in report:
            require(t['screen']==report['screen'][jobs[key,4]['key']],'wrong nomination record')
        names=t['names']
        driver=names[0]
        require(names==target['names'] and t['min']==target['low'] and t['max']==target['high'],'bad roster')
        if 'rite' in t:
            require(t['rite']==rite(names),'wrong Rite status')
        checkpoints=bool(target.get('milestones'))
        require(bool(t.get('milestones'))==checkpoints,'changed coverage after lock')
        checkpoint_teams+=checkpoints
        require(prices(driver).start<=t['min']<=4 and t['max'] in prices(driver) and
                [p[0] for p in t['points']]==schedule(target),'skipped budget')
        for point in t['points']:
            g=point[0]
            job=jobs.pop((key,g))
            doc=entry(f'{key}-{g}')
            if g==4 and 'revisions' in meta:
                from .revisions import check_parent
                check_parent(t['revision'],doc)
                require(t['revision']['n']==meta['revisions']['n'],'version sample size')
            if g==4 and 'ablation' in meta:
                from .ablation import check_detail,decision
                check_detail(doc,doc['ablation'],meta['ablation']['n'])
                modules.update(decision(row) for row in doc['ablation'])
                for r in doc['ablation']:
                    require(all(r[v]==t['revision'][v] for v in ('n','mean','personal','id','seed')),
                            'mismatched paired script')
            require(('increment' in doc)==(g==4 and 'increment' in meta),'unexpected purchase comparison')
            if 'increment' in doc:
                increments.update(check_increment(doc,idx['catalog'],job,meta['increment']['n']))
            if 'configurations' in meta:
                builds[g][key]=build_rows(doc)
            require(doc['n']==job['n'] and doc['n']>=2 and doc['team']==key and doc['gold']==g,
                    'incorrect verification')
            require(point==[*snapshot(doc),*context(doc)],'index differs from detail: '+key)
            choices=[doc,*doc['alternatives']]
            if g==4 and 'supplement' in locked:
                from .cases import samples
                supplement=job['supplement']
                counted=len({tuple(c['cost']) for c in choices})
                require(doc['allocations']==dict(published=counted,possible=supplement['possible'])
                        and counted<=supplement['possible'],'incorrect allocation count')
                splits.update(published=counted,possible=supplement['possible'],
                              complete=int(counted==supplement['possible']))
                for i,c in enumerate(choices):
                    code=fingerprint(c['script'])
                    require(c['n']==samples(job,code,i==0) and
                            bool(c.get('supplement'))==(code in supplement['ids']),'wrong allocation depth')
            personal=[i for i,c in enumerate(choices) if c.get('personalPick')]
            require(len(personal)==int('special' in job),'unexpected personal selection')
            if personal:
                i,=personal
                c=choices[i]
                row=dict(c,at=doc['at'],phase=0,candidates=1,gold=g)
                require(c['n']==job['n'] and fingerprint(c['script'])==job['special']['id']
                        and extra[driver][g-prices(driver).start]==dict(team=key,alt=i,point=[*snapshot(row),*context(row)]),
                        'personal result differs from lock or summary')
                counts.update(personal=1,personalExtra=c['n'] if i else 0)
            require([m['name'] for m in doc['members']]==names==job['names'] and
                    sum(doc['cost'])==g and doc['duration']==120,'wrong roster or price')
            require(history[key,g]==[doc['at'],doc['mean'],doc['half'],0,None,None,None,
                                      doc['candidates'],point[12]],'wrong visit history')
            if g==t['max']:
                require(all(m['cons']==6 and m['refine']==5 and m['level']==100
                            for m in doc['members']),'not a full build')
            if not checkpoints:
                covered[driver].add(g)
            counts.update(points=1,primary=doc['n'],alternatives=len(doc['alternatives']))
    require(not teams and not jobs and all(covered[k]==set(prices(k)) for k in DRIVERS),'missing points')
    require(checkpoint_teams==meta.get('milestones',0),'wrong number of checkpoint teams')
    if 'revisions' in meta:
        require(meta['revisions']['supported']==sum(not t['revision']['unavailable'] for t in idx['teams'])
                and meta['revisions']['overlay']!=meta['engine'],'wrong version total')
    if 'ablation' in meta:
        require(modules==meta['ablation']['counts'],'incorrect module totals')
    if 'supplement' in locked:
        require(meta['allocations']=={**locked['supplement'],**splits},'changed allocation coverage')
    if 'increment' in meta:
        require(increments['rosters']==len(idx['teams']) and
                dict(increments,n=meta['increment']['n'])==meta['increment'],'missing increment results')
    if 'configurations' in meta:
        require(meta['configurations']=={str(g):sum(map(len,v.values())) for g,v in builds.items()},
                'incorrect number of configurations')
        for g,rows in builds.items():
            require(entry(f'builds-{g}')==dict(rev=idx['rev'],gold=g,teams=rows),
                    'build directory differs from verified detail')
        require(sum(meta['configurations'].values())==counts['points']+counts['alternatives'],
                'build count mismatch')
    require(set(files)=={f.name for f in directory.iterdir()},'unexpected files in data release')
    require(counts['primary']==meta['stages'][-1]['n'] and
            counts['alternatives']==meta['stages'][-1]['alts'],'wrong verification totals')
    if extra:
        require(counts['personal']==meta['stages'][-1]['personal']==len(driver_prices())
                and counts['personalExtra']==meta['stages'][-1]['personalExtra'],'wrong specialist totals')
    return dict(engine=meta['engine'],lock=meta['lock'],catalog=meta['catalog'],rev=idx['rev'],
                teams=len(idx['teams']),counts=counts,files=files)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('directory','lock','totals','binary','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    args=ap.parse_args()
    result=inventory(args.directory,args.lock,args.totals,args.binary)
    save(args.out,result)
    print(result['teams'],'teams',dict(result['counts']),len(result['files']),'files')
    print('manifest sha256',digest(args.out))
