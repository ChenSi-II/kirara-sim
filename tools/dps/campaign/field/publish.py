"""Audit private verification files, then materialise inert dashboard data."""
import argparse
from collections import Counter
from collections import defaultdict
import math
from pathlib import Path
from statistics import fmean, stdev

from ..live.audit import audit_build, near, verify_samples
from ..live.bench import stable_seed
from ..live.controls import contrast
from ..live.rules import FIRST_FREE, Plan, allocation
from ..live.run import snapshot, recent_point
from ..model import require
from .batch import digest, location
from .cases import samples as planned_samples
from .edition import GROUP,QIXUAN,NAMES as DIRECT,PREFIX,prices,rite,schedule
from .moves import render
from .pool import DRIVERS, VERSION, Library, read, save
from .race import fingerprint
from .totals import check_coverage


def public_id(key):
    return 'f'+key.split('-')[-1]


def context(stats):
    n=stats['n']
    m=stats['scenes'][0]['members'][0]
    return [m['dps'],m['field'],m['half'],round(stats['first']/n,5),
            round(stats['longest']/n,5)]


def audit_doc(pool,g,p,d,raw,seed,n):
    require(d['n']==n and len(raw['personal'])==len(raw['field'])==4,'bad sample count')
    require(Plan.decode(raw['plan'])==p,'plan not locked')
    pool.check(p,g)
    require(d['script']==render(pool,p,n),'bad published script')
    require(list(allocation(p,pool.team.names,pool.catalog))==d['cost'],'display cost mismatch')
    audit_build(d['members'],pool.team.names,pool.catalog,g)
    for b,m in zip(p.members,d['members']):
        require((b.cons,b.weapon,b.refine,b.level,b.artifact,b.mains,dict(b.rolls))==
                (m['cons'],m['weapon'],m['refine'],m['level'],m['set'],tuple(m['mains']),m['rolls']),
                'display plan mismatch')
    s,=d['scenes']
    require(s['seed']==seed and s['n']==n,'new seeds required')
    avg,sd=verify_samples(s,raw['values'],n,120)
    near(avg,d['mean'],'score')
    near(1.96*sd/math.sqrt(n),d['half'],'CI')
    require(d['trace']['particleCount']==19*n and d['trace']['drops']==list(range(361,7201,360)),
            'particle count')
    first=longest=0
    for i,value in enumerate(raw['values']):
        personal=[m[i] for m in raw['personal']]
        frames=[m[i] for m in raw['field']]
        require(sum(frames)==7200 and min(frames)>=0,'field sample')
        near(sum(personal),value,'individual damage',.0001)
        first+=int(personal[0]>=max(personal[1:]))
        longest+=int(frames[0]>max(frames[1:]))
    require(first==d['first'] and longest==d['longest'],'leader counts')
    for i,m in enumerate(s['members']):
        values=raw['personal'][i]
        fields=raw['field'][i]
        require(len(values)==len(fields)==n,'personal trials')
        near(fmean(values),m['dps'],'personal mean',.00501)
        near(stdev(values)*1.96/math.sqrt(n),m['half'],'personal CI')
        near(fmean(fields)/60,m['field'],'time')
        require(m['skill']+m['burst']>=1.99,'support participation')
    lead,*others=s['members']
    inputs=lead['normal']+lead['charge']+(lead['aim']+lead['plungeInput'] if QIXUAN else 0)
    require(inputs>=3.98 and lead['field']>=32.4
            and lead['field']>max(m['field'] for m in others)
            and (QIXUAN or lead['dps']>=max(m['dps'] for m in others)),'not an on-field carry')


def check(lib,job,response,meta):
    pool=lib.party(tuple(job['names']))
    g=job['gold']
    d=response['detail']
    require(d and d['team']==pool.team.key==job['key'] and d['gold']==g,'missing verified point')
    seed=stable_seed(meta['version'],'holdout',meta['id'],pool.team.key,g)
    require(seed==response['seed'],'wrong holdout seed')
    require(len(response['raw'])==1+len(d['alternatives']),'lock count')
    lock=[Plan.decode(x) for x in job['plans']]
    require(Plan.decode(response['raw'][0]['plan'])==lock[0],'primary switched')
    personal_count=0
    for i,(doc,raw) in enumerate(zip([d,*d['alternatives']],response['raw'])):
        code=fingerprint(doc['script'])
        personal=job.get('special',{}).get('id')==code
        require(bool(doc.get('supplement'))==(code in job.get('supplement',{}).get('ids',())),
                'wrong spending-profile label')
        require(bool(doc.get('personalPick'))==personal,'wrong individual pick')
        if personal:
            require(job['special']['primary']==(i==0),'wrong personal index')
            personal_count+=1
        n=planned_samples(job,code,i==0)
        p=Plan.decode(raw['plan'])
        require(p in lock,'verification-only entry')
        audit_doc(pool,g,p,doc,raw,seed,n)
        if i:
            ref=response['raw'][0]['values'][:n]
            near(fmean(ref),doc['ref'],'paired reference')
            require(doc['paired']==contrast(ref,raw['values']),'incorrect paired delta')
            if personal:
                require(doc['personalDelta']==contrast(response['raw'][0]['personal'][0],
                                                       raw['personal'][0]),'incorrect personal delta')
    require(personal_count==int('special' in job),'missing verified personal entry')
    return d


def label_for(doc):
    r=doc['scenes'][0]['reactions']
    labels={'stellar':'星超导','stellarSwirl':'星扩散','aggravate':'超激化',
            'melt':'融化','vaporize':'蒸发','freeze':'冻结','superconduct':'超导',
            'overload':'超载','swirlCryo':'冰扩散','swirlElectro':'雷扩散','electrocharged':'感电'}
    above=[(k,r.get(k,0)) for k in labels if r.get(k,0)>=1]
    if r.get('stellar',0)>0 and r.get('stellarSwirl',0)>0:
        return '双星反应'
    if above:
        return labels[max(above,key=lambda pair:pair[1])[0]]
    return '直伤'


def title_for(names,lib):
    # Arbitrary prefixes make different characters look like the same ally.
    labels=[DIRECT.get(k,lib.chars[k]['name']) for k in names[1:]]
    return DIRECT[names[0]]+' · '+' / '.join(labels)


def point_file(root,key,g):
    return root/f'{PREFIX}{public_id(key)}-{g}.js'


def build_rows(d):
    """A small, per-price directory, without the much larger replay payload.

    Positions are the published option indices. Never reorder by verification
    score. The detail and CSV links use the same indices and timestamps.
    """
    return [[p['mean'],p['half'],p['n'],p['scenes'][0]['members'][0]['dps'],
             bool(p.get('personalPick')),
             [[m['cons'],m['weapon'],m['refine'],m['set'],m['level']] for m in p['members']]]
            for p in [d,*d['alternatives']]]


def materialise(lib,lock,source,out,report,demo=False,increments=None,starts=None,revisions=None,ablation=None):
    meta=read(source/'manifest.json')
    require(meta['source']==digest(lock),'wrong lock for batch')
    batch=read(lock)
    require(demo or not batch['partial'] and not batch['bad'],'incomplete lock')
    require(meta['version']==batch['version']==VERSION and meta['catalog']==batch['catalog'],
            'verification manifest differs from lock')
    if not demo:
        require(report['engine']==meta['engine'] and report['catalog']==meta['catalog'],
                'search and verification use different builds')
        require(report['search'] and meta.get('preview')=='7.3.52','missing current search accounting')
        check_coverage(report['coverage'],batch['teams'])
        require(set(batch['teams'])=={j['key'] for j in batch['jobs']},'unverified team')
    require(len(batch['jobs'])==meta['jobs'],'unverified jobs')
    out.mkdir(parents=True,exist_ok=True)
    by_party=defaultdict(list)
    rejected=[]
    counts=Counter()
    specialists={}
    builds=defaultdict(dict)
    if revisions:
        from .revisions import check_parent
        pairs=read(revisions)
        require(pairs['lock']==meta['source'] and pairs['engine']==meta['engine'] and
                pairs['overlay']!=meta['engine'] and pairs['rows'].keys()==batch['teams'].keys(),
                'wrong version controls')
    if ablation:
        from .ablation import check_detail
        modules=read(ablation)
        require(revisions and modules['engine']==meta['engine'] and modules['lock']==meta['source']
                and modules['rows'].keys()==batch['teams'].keys() and modules['n']==pairs['n']
                and modules['controls']['overlay']==pairs['overlay'],'wrong module inputs')
    split_counts=Counter()
    if starts:
        from .warmstart import archive,entry
        require(not demo and starts.suffix=='.gz','starts require a sealed, complete run and a .gz destination')
        portable=[]
    if increments:
        from .increment import summary
        inc=read(increments/'manifest.json')
        require(inc['extra']['type']=='increment' and inc['jobs']==len(batch['teams'])
                and all(inc[k]==meta[k] for k in ('catalog','version','source','engine','preview')),
                'different increment lock or engine')
        step_counts=Counter()
    for job in batch['jobs']:
        key,g=job['key'],job['gold']
        path=location(source,key,g)
        response=read(path)
        if not response['detail']:
            rejected.append((key,g,response['errors']))
            continue
        d=check(lib,job,response,meta)
        if g==4 and 'supplement' in batch:
            from .allot import legal
            costs=legal(lib.party(tuple(job['names'])))
            shown={tuple(point['cost']) for point in (d,*d['alternatives'])}
            require(shown<=costs.keys() and job['supplement']['possible']==len(costs),
                    'invalid expenditure profile')
            d['allocations']=dict(possible=len(costs),published=len(shown))
            split_counts.update(published=len(shown),possible=len(costs),complete=int(len(shown)==len(costs)))
        if starts:
            portable.append(entry(job,response))
        d['team']=public_id(key)
        if revisions and g==4:
            check_parent(pairs['rows'][key],d,response['raw'][0])
        if ablation and g==4:
            d['ablation']=modules['rows'][key]
            check_detail(d,d['ablation'],modules['n'])
            for entry in d['ablation']:
                check_parent(entry,d,response['raw'][0])
        if increments and g==4:
            step=summary(lib.party(tuple(job['names'])),Plan.decode(job['plans'][0]),
                         read(location(increments,key,4)))
            require(step['n']==inc['extra']['n'],'incorrect paired sample count')
            d['increment']=step
            step_counts.update(step['tally'])
            step_counts.update(rosters=1,valid=sum(c['valid'] for c in step['checks']))
        if 'special' in job:
            driver=job['names'][0]
            require(g not in specialists.setdefault(driver,{}),'duplicate personal entry')
            for i,doc in enumerate([d,*d['alternatives']]):
                if doc.get('personalPick'):
                    row=dict(doc,gold=g,at=d['at'],candidates=1,phase=0)
                    specialists[driver][g]=dict(team=d['team'],alt=i,point=[*snapshot(row),*context(row)])
                    counts.update(personal=1,personalExtra=doc['n'] if i else 0)
        counts.update(samples=response['samples'],trials=len(response['raw']),
                      n=d['n'],alts=len(d['alternatives']),checked=1,
                      replays=sum('replay' in row['trace'] for row in [d,*d['alternatives']]),
                      errors=len(response['errors']))
        save(point_file(out,key,g),[d])
        builds[g][d['team']]=build_rows(d)
        # A team may have dozens of points with replays and alternatives.
        # Retain only the summary fields used by the index and recent rows.
        by_party[key].append(dict(mean=d['mean'],gold=g,family=label_for(d),
                                  point=[*snapshot(d),*context(d)],
                                  recent=[*recent_point(d),*context(d)]))
    require(not rejected,f'failed points: {rejected[:15]}')
    player_ids=[public_id(key) for key in by_party]
    require(len(set(player_ids))==len(player_ids),'ID collision')
    ordered=[]
    log=[]
    times=[]
    recent=[]
    for key,items in by_party.items():
        roster=batch['teams'][key]
        names=roster['names']
        pool=lib.party(tuple(names))
        items.sort(key=lambda d:d['gold'])
        milestones=bool(roster.get('milestones'))
        require(demo or [d['gold'] for d in items]==schedule(dict(roster,low=pool.low,high=pool.high)),
                'missing price')
        base=next((d for d in items if d['gold']==4),items[0])
        family=base['family']
        why=f'{DIRECT[names[0]]}站场，最低 {pool.low} 金，满配 {pool.high} 金。'
        if rite(names):
            why+='队伍满足小合仪的角色与特性条件。'
        if QIXUAN:
            why+='按站场时长筛选，队友的个人伤害可以更高。'
        why+=('只测起步、4、8、12、24 金与满配中的可用档位。' if milestones
              else '每一金重新比较命座、武器、圣遗物与出场顺序。')
        points=[]
        for d in items:
            p=d['point']
            points.append(p)
            log.append([public_id(key),d['gold'],[p[8],p[1],p[4],0,None,None,None,p[11],p[12]]])
            times.append(p[8])
            recent.append(d['recent'])
        row=dict(id=public_id(key),title=title_for(names,lib),names=names,rite=rite(names),
                 goal='',family=family,why=why,min=pool.low,max=pool.high,points=points)
        if milestones:
            row['milestones']=True
        if revisions:
            row['revision']=pairs['rows'][key]
        if 'screen' in report:
            r=report['screen'][key]
            row['screen']=r
            start=(f'在 {r["qualified"]:,} 支单场达标队中排第 {r["rank"]:,}' if r['passed'] else
                   '未满足站场等条件' if r['score'] else '首次输入未跑通')
            row['why']+='4 金预设初筛'+start+'。'
            if r['lists']:
                row['why']+='入围来源包括'+'、'.join(r['lists'])+'。'
        ordered.append((DRIVERS.index(names[0]),-base['mean'],key,row))
    teams=[v[-1] for v in sorted(ordered)]
    if not demo:
        for driver in DRIVERS:
            covered={p[0] for t in teams if t['names'][0]==driver and not t.get('milestones') for p in t['points']}
            require(covered==set(prices(driver)),f'{driver} has incomplete coverage')
    rev=max(times)
    begin=report.get('begin',min(times))
    end=rev
    stages=report.get('stages',[])+[dict(label='独立复测与同金对照',**counts)]
    ns=sorted({j['n'] for j in batch['jobs']})
    phase=dict(key=GROUP,label='站场独立复测' if QIXUAN else '主 C 独立复测',verify=ns[0])
    header=dict(engine=meta['engine'],version=meta['preview'],duration=120,seedSpace=meta['version'],
                edition=GROUP,requireDamageLead=not QIXUAN,
                ranges={k:[prices(k).start,prices(k).stop-1] for k in DRIVERS},
                freeC1=sorted(FIRST_FREE),phases=[phase],drivers=list(DRIVERS),
                samples=ns,stages=stages,lock=meta['source'],demo=demo,
                searchEngine=report.get('engine'),catalog=meta['catalog'],
                coverage=report.get('coverage',{}))
    total=len(times)
    header['milestones']=sum(bool(t.get('milestones')) for t in teams)
    if batch.get('controls'):
        header['controls']=batch['controls']['counts']
    if revisions:
        header['revisions']=dict(n=pairs['n'],overlay=pairs['overlay'],supported=sum(
            not entry['unavailable'] for entry in pairs['rows'].values()))
    if ablation:
        header['ablation']=dict(n=modules['n'],counts=modules['counts'])
    if 'supplement' in batch:
        require(split_counts['possible']==batch['supplement']['possible'],'incomplete pricing grid')
        header['allocations']={**batch['supplement'],**split_counts}
    if increments:
        require(step_counts['rosters']==len(teams),'missing increment checks')
        # This experiment has a separate sample count and never changes the
        # five-gold board, milestone list, or ranking under a spending cap.
        header['increment']=dict(step_counts,n=inc['extra']['n'])
    header['configurations']={g:sum(map(len,rows.values())) for g,rows in sorted(builds.items())}
    require(sum(header['configurations'].values())==total+counts['alts'],'different build counts')
    if starts:
        save(starts,archive(batch['teams'],portable,meta['catalog'],meta['source']))
        header['starts']=digest(starts)
    for g,rows in builds.items():
        save(out/f'{PREFIX}builds-{g}.js',[dict(rev=rev,gold=g,teams=rows)])
    idx=dict(meta=header,rev=rev,teams=teams,surveyTeams=[],catalog=lib.catalog,
             total=total,begin=begin,archives=[])
    if batch.get('personal'):
        require(all(set(specialists.get(k,{}))==set(prices(k)) for k in DRIVERS),
                'incomplete personal selection')
        idx.update(specialists={k:[specialists[k][g] for g in prices(k)] for k in DRIVERS})
    samples=sum(s['samples'] for s in stages)
    pulse=dict(status='complete',ts=end,start=begin,begin=begin,rev=rev,total=total,
               phase=0,target=0,counts=[total],samples=samples,rate=0,lanes=4,
               trials=sum(s.get('trials',0) for s in stages),workers=[],history=[],
               recent=sorted(recent,key=lambda row:row[8],reverse=True)[:24],
               elapsed=end-begin,errors=sum(s.get('errors',0) for s in stages))
    save(out/(PREFIX+'changes.js'),[dict(rev=rev,history=log)])
    save(out/(PREFIX+'index.js'),[idx])
    save(out/(PREFIX+'live.js'),[pulse])
    print(len(teams),'teams',total,'points',dict(counts),'total',samples,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    p.add_argument('--lock',type=Path,required=True)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--report',type=Path)
    p.add_argument('--increments',type=Path,help='paired 4 to 5 gold checks on locked parents')
    p.add_argument('--starts',type=Path,help='export score-free plans to the report directory')
    p.add_argument('--revisions',type=Path,help='fixed-script four-gold Qixuan version checks')
    p.add_argument('--ablation',type=Path,help='one module at a time on the same verification prefix')
    p.add_argument('--demo',action='store_true')
    args=p.parse_args()
    require(args.report or args.demo,'campaign totals required')
    require(digest(args.catalog)==read(args.lock)['catalog'],'catalog mismatch')
    materialise(Library(args.catalog),args.lock,args.source,args.out,
                read(args.report) if args.report else {},args.demo,args.increments,args.starts,args.revisions,
                args.ablation)
