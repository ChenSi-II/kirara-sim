"""Commit the entrants before new simulation seeds are used. Never rank on holdout."""
import math
from statistics import fmean,stdev
import time

from ..live.audit import audit_build, near, verify_samples
from ..live.bench import InvalidRotation, stable_seed
from ..live.controls import contrast
from ..live.engine import Score
from ..live.rules import Plan, proof
from ..model import require
from . import batch
from .cases import samples as planned_samples
from .edition import schedule
from .moves import current_combo,policy,render
from .pool import read, save, valid_performance
from .qualify import load_points
from .race import fingerprint, investment


def lock(pool,row,alternatives):
    """Select a different spend, then different equipment or rotation if necessary."""
    g=row['gold']
    chosen=[]
    ids=set()
    ordered=[]
    for f in row['finalists']:
        if not f['stable']:
            continue
        p=Plan.decode(f['plan'])
        pool.check(p,g)
        code=fingerprint(render(pool,p,1))
        require(code==f['id'],'configuration changed after race')
        if code in ids:
            continue
        ids.add(code)
        ordered.append(p)
    for signature in (lambda p:investment(pool,p), lambda p:tuple(b.weapon for b in p.members),lambda p:p):
        used={signature(p) for p in chosen}
        for p in ordered:
            key=signature(p)
            if key not in used and len(chosen)<=alternatives:
                used.add(key)
                chosen.append(p)
    return chosen


def lock_all(lib,roots,teams,n,alt_n,alts,bonus=0,partial=False):
    points=load_points(roots)
    jobs=[]
    bad=[]
    for key,t in teams.items():
        pool=lib.party(tuple(t['names']))
        require((t.get('low',pool.low),t.get('high',pool.high))==(pool.low,pool.high),'wrong team bounds')
        for g in schedule(dict(t,low=pool.low,high=pool.high)):
            if (key,g) not in points:
                if not partial:
                    bad.append([key,g,'unsearched'])
                continue
            row=read(points[key,g])
            chosen=lock(pool,row,alts)
            if not chosen:
                bad.append([key,g,'unstable'])
                continue
            check=max(n,bonus) if g in (pool.low,4,8,12,16,24,pool.high) else n
            jobs.append(dict(key=key,gold=g,names=t['names'],n=check,alt_n=alt_n,
                       plans=chosen,unique=row['unique'],samples=row['samples'],
                       errors=sum(row['errors'].values()),round=row['round'],
                       search_n=row['finalists'][0]['n'],selection=[
                           dict(id=f['id'],n=f['n'],mean=f['mean'],stable=f['stable'])
                           for f in row['finalists']]))
    return jobs,bad


SUPPORT={
    'duet':'EE → Q','late-duet':'E → Q → E','hold':'长 E','hold-Q':'长 E → Q',
    'hold-sync-Q':'长 E → 等 Q（最多 2 秒）','refresh-oz':'E → 奥兹不在时 Q',
    'turrets':'EEE → Q → EEE','hold-plunge':'长 E → 下落 → Q','E-plunge':'E → 下落 → Q',
    'EEE-plunge':'EEE → 下落 → Q','white':'EE → Q','black':'EA → Q','center':'QE → 六命补 A',
    'mount':'Q → 骑乘 E → 4A','roll':'短暂长按 E → Q','aura':'4E → Q','sword':'E3A → Q → 6A',
    'five':'连按 E 五次','shatter':'Q → EE → 3A → EE','swirl-N1':'E → A','swift':'EA → Q',
    'dew':'有露时长 E → E → Q','aim':'E → 瞄准 → Q','N1C':'E → Q → AZ','N1':'EA → Q',
    'EZ':'E → 重击','EZ-Q':'E → 重击 → Q','Q-EZ':'Q → E → 重击',
    'EQ-N1':'E → Q 接 1A','EQ-N2':'E → Q 接 2A','EQ-N3':'E → Q 接 3A',
    'Q-E-N2':'Q → E 接 2A','E-N2':'E 接 2A'
}


def rotation(pool,p):
    _,_,labels=policy(pool,p)
    names=pool.team.names
    style=p.rotation[5]
    k=names[0]
    combo=current_combo(pool,p)
    sequence=[names.index(k) for k in labels['order']]
    supports=[]
    for slot,code in zip(sequence,labels['support']):
        label,_,extra=code.partition('@')
        detail=dict(slot=slot,label=SUPPORT.get(label,label),extended=bool(extra))
        supports.append(detail)
        who=names[detail['slot']]
        if label=='aim' and who=='jahoda':
            detail['label']='EE → 瞄准 → Q'
        if label in ('E','EQ','QE') and who=='jahoda':
            detail['label']=label.replace('E','EE')
        if label in ('E','EQ','QE','N1C') and who in ('ifa','wanderer','chasca'):
            detail['label']+=' → 视状态补 E'
        detail['label']+={'e':'（首个 E 最多等 90 帧）','q':'（Q 最多等 90 帧）',
                          'catch':'（开 Q 前接球）','':''}[extra]
    if style in (5,6,7):
        sequence.remove(style-4)
    if 'prepared' in labels:
        sequence=labels['prepared'].copy()
    if combo.pre:
        sequence.insert(style-10 if style in (11,12) else 0,0)
    sequence.append(0)
    revisit=''
    for lo in (1,5,8,13,16,19):
        if lo<=style<=lo+2:
            i=style-lo+1
            lines=pool.moves[names[i]][p.rotation[i+1]][1]
            if lo==8 and len(lines)==1:
                break
            sequence.append(i)
            who=pool.lib.chars[names[i]]['name']
            revisit={1:f'{who}再次出场',5:f'{who}后置',8:f'{who}分两段出场',
                     13:f'{who}回场先尝试 Q',16:f'{who}回场先尝试 Q，等 E 最多 2 秒',
                     19:'两名队友回场'}[lo]
            if lo==19:
                order=labels['order']
                sequence.append(names.index(order[(order.index(names[i])+1)%3]))
            if combo.last:
                sequence.append(0)
    field=labels['driver']
    custom=combo.label.startswith('★')
    if k=='sandrone' and not custom:
        count,n,when,kind=combo.parameters
        if kind=='rays':
            cap=6 if p.members[0].cons>=1 else 3
            steps=[f'重击至第 {cap-n} 条射线']*count
        else:
            tune=p.rotation[7]
            first=n+(tune+1)//2*(-1 if tune%2 else 1)
            steps=[f'重击 {first} 帧']+[f'重击 {n} 帧']*(count-1)
        q={'first':0,'tail':count-1,'mid':count//2}.get(when,-1)
        field=' → '.join(('EQ 接 ' if i==q else 'E 接 ')+s for i,s in enumerate(steps))
        if when=='after':
            field+=' → Q'
    if k=='anastasya':
        n,left,right,tail,_=combo.parameters
        tune=p.rotation[7] if p.members[0].cons==6 else 0
        chain=['长 E 进入荣耀']
        if tune==1:
            chain+=['六命 E']
        chain+=['Q']
        if tune>=2:
            if tune>2:
                chain.append(f'{tune-2}A')
            chain.append('六命 E')
            n-=tune-2
        for num in (n,left,right):
            if num:
                chain.append(f'{num}A')
            chain.append('E')
        if tail:
            chain.append(f'{tail}A')
        field=' → '.join(chain)+'，Q 未就绪时改打 6A'
        if tail:
            field+=f'，再补 {tail}A'
    if k=='vesna' and not custom:
        n,burst,phase,groups=combo.parameters
        move=f'{n}A' if n else '两次 AZ'
        timing=('不开 Q','开场连 E 后 Q','第二段首组后 Q','收尾 Q')[burst]
        field=f'E → {move} × {phase} → 连 E → {move} 接 E × {groups} 组，{timing}'
        if not phase:
            field=field.replace(f'{move} × 0 → ','')
    if k=='mitya':
        length,tail,mode=combo.parameters
        tune=p.rotation[7]
        actual=length+(tune+1)//2*(-1 if tune%2 else 1)
        charge=f'重击 {actual} 帧' if length else '完整重击'
        if mode.startswith('open'):
            charge=f'首轮重击 {mode[4:]} 帧、后续轮{charge}'
        timing='后置长 E' if mode=='late' else '前置长 E'
        start='Q → '+charge if mode=='earlyQ' else charge+(' → Q' if mode!='noQ' else '')
        field=f'{timing} → {start} → 再重击 {tail} 次'
        if mode.startswith('stop'):
            field=f'{timing} → {start} → 重击 {mode[4:]} 帧'
            if tail>1:
                field+=' → 完整重击'
        if revisit:
            field+='，第'+('1' if mode=='middle' else '2')+'次重击后切人'
    if k=='odette' and field.startswith('pre'):
        field=field.replace('pre','前置 E → 回场 E')
    if k=='wriothesley' and not custom:
        n,count,burst,finish=combo.parameters
        # "A" is the absence of a finisher, not an extra normal input.
        suffix={'A':'','Z':'Z','auto':'，有强化时重击','dash':'，可闪避时闪避'}[finish]
        field=('Q → ' if burst=='first' else '')+f'E → {count} ×（{n}A{suffix}）'
        if burst=='tail':
            field+=' → Q'
    if k=='cyno' and not custom:
        count,n,setup,mode=combo.parameters
        if mode.startswith('lead'):
            field=f'{setup} → {mode[4:]}A 接可用的 E → {count*n}A，逐次判眼开 E'
        else:
            suffix={'eye':'，每次普攻后判眼开 E','fixed':' → E','ready':' → 可用时开 E'}[mode]
            field=f'{setup} → {count} ×（{n}A{suffix}）'
    if custom:
        field=combo.label[1:]
    for eng,cn in (('earlyQ','先Q'),('early','前置'),('middle','分段'),('late','后置'),
                   ('noQ','跳过Q'),('tail','末尾'),('mid','中段'),('first','起手'),
                   ('none','跳过'),('after','结束后'),('ready','转好开E'),('fixed','固定E'),
                   ('eye','判眼开E'),('skip','跳过'),('auto','条件重击'),('dash','闪避')):
        field=field.replace(eng,cn)
    if revisit:
        field+=' · '+revisit
    if labels['pause']:
        field+=' · 延迟 '+str(labels['pause'])+'f'
    meta=dict(order=sequence,field=field,wave=style==4,split=bool(revisit or combo.pre or len(sequence)>4),
              layout=labels['layout'],pause=labels['pause'])
    if labels.get('weaveSlots'):
        meta.update(weaveSlots=labels['weaveSlots'],wave=True)
    return meta,supports


def describe(pool,p,g,raw,seed):
    n=raw['n']
    score=Score(raw,seed)
    scenes=score.diagnostics()
    for m,r in zip(scenes[0]['members'],raw['members']):
        m.update(field=round(r['fieldFrames']/60/n,3),normal=round(r['normals']/n,2),
                 aim=round(r.get('aims',0)/n,2),plungeInput=round(r.get('plungeInputs',0)/n,2),
                 charge=round(r['charges']/n,2),half=round(1.96*stdev(r['dpsValues'])/math.sqrt(n),3))
    lead,*others=raw['members']
    first=sum(all(x>=m['dpsValues'][i] for m in others) for i,x in enumerate(lead['dpsValues']))
    longest=sum(all(x>m['fieldValues'][i] for m in others) for i,x in enumerate(lead['fieldValues']))
    members=[dict(name=name,cons=b.cons,weapon=b.weapon,refine=b.refine,set=b.artifact,
                  mains=list(b.mains),rolls=dict(b.rolls),level=b.level,pieces=proof(b.mains,b.rolls,g>=12))
             for name,b in zip(pool.team.names,p.members)]
    rt,support=rotation(pool,p)
    return dict(n=n,mean=round(score.mean,3),half=round(score.se*1.96,3),rate=score.reaction,
                scenes=scenes,members=members,rotation=rt,support=support,trace=raw['trace'],
                cost=list(investment(pool,p)),script=render(pool,p,n),first=first,longest=longest)


def audit(pool,p,g,raw,doc):
    pool.check(p,g)
    audit_build(doc['members'],pool.team.names,pool.catalog,g)
    require(doc['script']==render(pool,p,raw['n']),'script does not match the lock')
    scene=doc['scenes'][0]
    n=raw['n']
    mean,sd=verify_samples(scene,raw['values'],n,120)
    near(mean,doc['mean'],'published mean')
    near(1.96*sd/math.sqrt(n),doc['half'],'published CI')
    require(doc['trace']['particleCount']==19*n and doc['trace']['drops']==list(range(361,7201,360)),
            'wrong neutral particle timer')
    for i,v in enumerate(raw['values']):
        near(sum(m['dpsValues'][i] for m in raw['members']),v,'per-trial team DPS',1e-4)
        frames=[m['fieldValues'][i] for m in raw['members']]
        require(sum(frames)==7200 and min(frames)>=0,'per-trial activity mismatch')
    for m,r in zip(scene['members'],raw['members']):
        near(fmean(r['dpsValues']),m['dps'],'personal DPS',.0051)
        near(stdev(r['dpsValues'])*1.96/math.sqrt(n),m['half'],'personal CI')
        near(fmean(r['fieldValues'])/60,m['field'],'field seconds')
    return valid_performance(raw)


def timeline(replay,original):
    """Join the first-sample trace and a one-seed, all-input replay.

    Full schedules lack the long-press flag. Keep the first 35 s tags, and
    show generic E after that. Discard a divergent replay instead of splicing
    unrelated results. The replay never increases the statistical sample size.
    """
    if any(abs(a['dpsValues'][0]-b['dpsValues'][0])>1e-4 or a['fieldValues'][0]!=b['fieldValues'][0]
           for a,b in zip(replay['members'],original['members'])):
        return None
    actions=[]
    blocked=[]
    for i,row in enumerate(replay['schedule'][0]):
        for v in row.get('inputs') or ():
            if v['action']!='swap':
                actions.append([v['frame'],i,v['action']])
        for v in row.get('blocked') or ():
            if v['end']>v['start']:
                blocked.append([v['start'],i,v['reason'],v['end']])
    actions.sort(key=lambda v:v[0])
    prefix=[[f,i,'skill' if a=='hold' else a] for f,i,a,*_ in original['trace']['events']]
    if prefix!=[a for a in actions if a[0]<2100]:
        return None
    return dict(actions=actions[len(prefix):],blocked=sorted(blocked))


def evaluate(item):
    args=batch.ARGS
    pool=batch.LIB.party(tuple(item['names']))
    g=item['gold']
    require(pool.team.key==item['key'],'roster ID mismatch')
    target=batch.location(args.out,item['key'],g)
    if target.exists():
        return 0,0,0
    seed=stable_seed(args.version,'holdout',args.id,pool.team.key,g)
    begin=time.monotonic()
    samples=0
    errors=[]
    primary=None
    raw_results=[]
    alts=[]
    for i,rec in enumerate(item['plans']):
        p=Plan.decode(rec)
        pool.check(p,g)
        code=fingerprint(render(pool,p,1))
        special=item.get('special',{}).get('id')==code
        n=planned_samples(item,code,i==0)
        s=render(pool,p,n)
        try:
            r=batch.BENCH.run(s,n,seed,'',True,per_member=True)
        except InvalidRotation as exc:
            errors.append([i,str(exc)[:180]])
            if i==0:
                break
            continue
        samples+=n
        doc=describe(pool,p,g,r,seed)
        if special:
            doc['personalPick']=True
        if code in item.get('supplement',{}).get('ids',()):
            doc['supplement']=True
        accepted=audit(pool,p,g,r,doc)
        if not accepted:
            errors.append([i,'activity'])
            if i==0:
                break
            continue
        # Only re-run the first seed. Recording every sample's action stream
        # would cost hundreds of MB per worker and add no statistical evidence.
        replay=batch.BENCH.run(s,1,seed,'',True,per_member=True,schedule=True)
        extended=timeline(replay,r)
        if extended:
            doc['trace']['replay']=extended
        raw_results.append(dict(plan=p,values=r['values'],
                           personal=[m['dpsValues'] for m in r['members']],
                           field=[m['fieldValues'] for m in r['members']]))
        if not i:
            primary=doc
        else:
            ref=raw_results[0]['values'][:n]
            doc.update(different=doc['cost']!=primary['cost'],ref=round(fmean(ref),3),
                       paired=contrast(ref,r['values']))
            if special:
                doc['personalDelta']=contrast(raw_results[0]['personal'][0],r['members'][0]['dpsValues'])
            alts.append(doc)
    seconds=round(time.monotonic()-begin,3)
    if primary:
        primary.update(team=pool.team.key,gold=g,duration=120,phase=0,at=int(time.time()),
                       candidates=item['unique'],samples=item['samples']+samples,invalid=item['errors']+len(errors),
                       seconds=seconds,round=item['round'],searchN=item['search_n'],selection=item['selection'],
                       alternatives=alts)
    save(target,dict(detail=primary,raw=raw_results,errors=errors,seed=seed,samples=samples))
    return len(raw_results),samples,len(errors)


def main():
    ap=batch.cli(__doc__)
    args=ap.parse_args()
    doc=read(args.source)
    require(not doc.get('bad') or doc.get('partial'),'incomplete lock')
    require(doc['jobs'] and doc['version']==args.version,'empty or incompatible lock')
    require(doc['catalog']==batch.digest(args.catalog),'catalog changed since locking')
    batch.run(args,doc['jobs'],task=evaluate)


if __name__=='__main__':
    main()
