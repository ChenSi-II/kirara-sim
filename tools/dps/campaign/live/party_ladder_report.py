"""Audit screening beyond the ten calibration teams without rerunning combat."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import median
from zipfile import ZipFile

from ..model import require
from .engine import stable_seed
from .export import zip_write
from .party_deep import read,route
from .party_gap_report import check,delta
from .party_gear import budgets,setup
from .party_kits import kits
from .party_ladder import (SIZES,STAGES,VERSION,VERIFY,WIDTH,PER_GEN,PER_LOCK,setting,validate_ids,
                           initial,counts,promote,rank,test_seed,team_pool)
from .party_refine import fingerprint
from .party_scale import opening
from .party_scale_report import display
from .party_strings import compile_plan
from .rules import Plan,allocation


def review(key,root,c,j):
    gen=STAGES[j]
    directory=root/str(gen)
    pool=team_pool(key,c)
    path=directory/(key+'.json')
    job=read(path)
    require(job['key']==key and job['version']==VERSION and job['gen']==gen,'foreign job')
    require(job['samples']==dict(evolve=gen*PER_GEN,choose=(j+1)*PER_LOCK)
            and job['validation']==VERIFY[j]*2,'sample budget')
    path=job['path']
    require(len(path)==gen and all(e['gen']==i and e['tried']==i*WIDTH and
            sum(e['channels'].values())==WIDTH for i,e in enumerate(path,1)),'incomplete search')
    locks=read(directory/(key+'-lock.json'))
    require(locks==job['locks'] and [v['gen'] for v in locks]==list(STAGES[:j+1]),'unlocked decision')
    if j:
        old=read(root/str(STAGES[j-1])/(key+'.json'))
        require(locks[:-1]==old['locks'] and path[:STAGES[j-1]]==old['path'],'training did not resume')
        require(len(old['stateHash'])==64,'missing checkpoint')
    else:
        ids=read(directory/(key+'-initial.json'))
        a=opening(pool,budgets(tuple(pool.chars),4),Random(stable_seed(VERSION,key,'draw',1)),None)
        require(len(set(ids))==WIDTH and [h for h,p in a]==ids and
                sha256(b''.join(bytes.fromhex(h) for h in ids)).hexdigest()==path[0]['digest'],'changed opening')
    last=locks[-1]
    choices=last['ranking']
    require(len(choices)==6 and choices==sorted(choices,key=lambda p:-p[1]) and
            last['visited']==gen*WIDTH,'invalid ranking')
    def cost(p):
        return allocation(Plan.decode(p),pool.team.names,c)
    starter=choices[0][0]
    second=next(p for p,_ in choices if cost(p)!=cost(starter))
    require(last['picks']==[starter,second]==[r['plan'] for r in job['rows']],'changed split')
    for r in job['rows']:
        check(r)
        require(sum(r['cost'])==4 and tuple(r['cost'])==cost(r['plan']) and
                r['n']==VERIFY[j] and r['seed']==test_seed(key,j) and
                abs(sum(r['share'])-100)<.21 and
                r['digest']==fingerprint(pool,Plan.decode(r['plan'])),'invalid trial')
    return job,pool


def screening(entries,tests,cut=24):
    """Which of these 96 lineups, at this fixed short budget, were anticipated?

    No claim about performance on unseen data; most were preselected.
    """
    require(set(tests)==set(entries),'incomplete lineups')
    rankers=('pilot','net','prior')
    measured=sorted(tests,key=lambda k:(-tests[k],k))
    screens={q:sorted(entries,key=lambda k:entries[k][q]) for q in rankers}
    return dict(size=len(entries),cut=cut,train=sum(t['train'] for t in entries.values()),
                top={s:len(set(keys[:cut])&set(measured[:cut])) for s,keys in screens.items()})


def audit(root,source,out,last):
    data=kits()
    c=setup(data)
    entries=initial(source)
    keys=list(entries)
    validate_ids(keys,c)
    spec=read(root/'settings.json')
    require(spec==setting(keys),'unexpected study')
    totals=[]
    tests={}
    stage={k:'新队' for k in keys}
    views=[]
    errors=[]
    previous={}
    with (out/'new-teams.csv').open('w',encoding='utf-8-sig',newline='') as f, \
            ZipFile(out/'new-teams-inputs.zip','w') as inputs,ZipFile(out/'new-teams-scripts.zip','w') as scripts:
        w=csv.writer(f)
        w.writerow(['队友','手法套数','首选或备选','入选','晋级原因','本轮选定名次','复测DPS','标准误','投入分配',
                    '烟绯Q','重击','Q内重击','双E命中','重击蒸发%','重击融化%','角色占比%','较首选','配对差95%半宽',
                    '队友生存','合仪条件','试跑序位','网络序位','标签序位','外层训练集','复测种子','场数','脚本','单场SHA256'])
        def save(p):
            zip_write(inputs,p.relative_to(root).as_posix(),p.read_bytes())
        save(root/'settings.json')
        for j,gen in enumerate(STAGES):
            directory=root/str(gen)
            chosen=read(directory/'ids.json')
            require(len(chosen)==SIZES[j] and stage==chosen,'wrong promotion')
            save(directory/'ids.json')
            order=rank(stage,directory)
            rows=[]
            total=0
            for position,k in enumerate(order,1):
                t=entries[k]
                job,pool=review(k,root,c,j)
                for suffix in (['.json','-lock.json'] if j else ['.json','-lock.json','-initial.json']):
                    save(directory/(k+suffix))
                total+=counts(j)
                if job['errors']:
                    errors.append([k,j,job['errors']])
                title='·'.join(data[n]['name'] for n in pool.team.names[1:])
                u=route(data,k)
                primary=job['rows'][0]
                if not j:
                    tests[k]=primary['dps']
                row=dict(key=k,stage='ladder',paths=u['paths'],minor=u['rite'],sustain=u['sustain'],
                         res=u['res'],splits=len(budgets(tuple(pool.chars),4)),checked=gen*WIDTH,
                         reason=stage[k],position=t,intake=t['entry'],pick=position,plans=[],
                         last=previous.get(k))
                for ix,r in enumerate(job['rows']):
                    a=delta(r,primary)
                    script=f'{gen}/{k}-{ix}.txt'
                    zip_write(scripts,script,compile_plan(pool,Plan.decode(r['plan']),r['n']))
                    w.writerow([title,gen*WIDTH,'备选' if ix else '首选',t['entry'],stage[k],position,r['dps'],
                                r['se'],'/'.join(map(str,r['cost'])),r['burst'][0],r['hits'],r['inBurst'],r['doubleE'],
                                r['vapor'],r['melt'],r['share'][0],a['value'],a['half'],u['sustain'],u['rite'],
                                t['pilot'],t['net'],t['prior'],t['train'],r['seed'],r['n'],script,r['digest']])
                    row['plans'].append(dict(display(k,pool,r,c),diff=a))
                previous[k]=primary['dps']
                rows.append(row)
            totals.append(total)
            views.append(rows)
            print(gen,len(order),total,[(r['key'],r['plans'][0]['dps']) for r in rows[:3]],flush=True)
            if gen==last:
                break
            stage=promote(data,order,j)
    if last==STAGES[-1]:
        require(sum(totals)==spec['total'],'incomplete project')
    perf=screening(entries,tests)
    print('summary',perf,sum(totals),errors[:4])
    return dict(series=VERSION,phases=views,ledger=totals,screen=perf,errors=len(errors),
                complete=last==STAGES[-1])


def main(a):
    a.out.mkdir(parents=True,exist_ok=True)
    doc=audit(a.root,a.source,a.out,a.until)
    wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    a.web.write_text('window.kiraraLadder='+wire+';\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key in ('root','source','out','web'):
        ap.add_argument(key,type=Path)
    ap.add_argument('--until',type=int,choices=STAGES,default=STAGES[-1])
    main(ap.parse_args())
