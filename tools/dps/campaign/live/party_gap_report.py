"""Reconstruct and verify the paired search report and public crossover data."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import gzip
import json
import math
from pathlib import Path
import statistics as stats
from zipfile import ZipFile, ZIP_DEFLATED

from .export import zip_write

from ..model import require
from .engine import stable_seed
from .party_benchmark import cases,replicate
from .party_deep import read
from .party_gap import NAMES,configs,attribution
from .party_gear import setup,pool_for
from .party_kits import kits
from .party_refine import VERSION,nominations,RACE,FINAL
from .party_strings import compile_plan
from .rules import Plan,allocation


def delta(a,b):
    require(a['seed']==b['seed'] and a['n']==b['n']==len(a['values'])==len(b['values']),'unpaired')
    d=[v-w for v,w in zip(a['values'],b['values'])]
    return dict(value=round(stats.fmean(d)),half=round(1.96*stats.stdev(d)/math.sqrt(len(d))))


def check(row):
    n=row['n']
    v=row['values']
    require(len(v)==n and abs(row.get('dps',row.get('mean'))-stats.fmean(v))<=.501 and
            abs(row['se']-stats.stdev(v)/math.sqrt(n))<=.006,'value mismatch')


def factorial(root,work,c,out,z):
    data=json.loads(gzip.decompress((root/'gap1.json.gz').read_bytes()))
    rows=data['rows']
    parts=attribution(rows)
    require(parts==data['parts'] and len(rows)==131,'factor summary')
    view=[]
    with (out/'matrix.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['组合',*NAMES,'DPS','标准误','Q','重击命中','Q内重击','蒸发率%','大合仪覆盖%','种子','场数','脚本'])
        for i,text,n,seed in configs(work,c):
            r=rows[i]
            require(r['mask']==i and r['config']==text and r['seed']==seed and r['n']==n,'replay')
            check(r)
            bits=i if i<128 else (0 if i==129 else 127)
            name=f'matrix/{i:03d}.txt'
            zip_write(z,name,text)
            summary=dict(dps=round(r['mean']),half=round(1.96*r['se']),q=r['bursts']['yanfei'],
                         hits=round(r['hits'],2),inside=round(r['inQ'],2),vape=round(r['vape'],2),
                         rite=round(r['rite'],2))
            if i<128:
                view.append(summary)
            w.writerow([i,*[(bits>>j)&1 for j in range(7)],r['mean'],r['se'],summary['q'],
                        r['hits'],r['inQ'],r['vape'],r['rite'],seed,n,name])
    require(len(view)==128 and len({r['config'] for r in rows[:128]})==128,'lost matrix cell')
    require(rows[127]['values']==rows[128]['values'],'slot order')
    sensors=read(root/'gapClock1.json')
    from .party_clock import WATCH
    require(tuple(t['mask'] for t in sensors)==WATCH,'missing sensor replay')
    obs={}
    for r in sensors:
        k=r['mask']
        validate=rows[k]
        require(abs(sum(r['seconds'].values())-120)<.01 and
                abs(sum(v['n']*v['hits'] for v in r['visits'])/validate['n']-validate['hits'])<.01,
                'incomplete visit log')
        if k in (0,127):
            obs[k]=dict(seconds=r['seconds']['yanfei'],q=[v['time'] for v in r['casts'][0]],
                        energy=r['visits'][1]['energy'],fav=r['favGifts'][0])
    return dict(cells=view,observed=obs,paired=delta(rows[130],rows[129]),
                verify=[round(rows[i]['mean']) for i in (129,130)],
                names=NAMES,shapley=[round(x['share']) for x in parts])


def pack(p,row,c):
    return dict(dps=row['dps'],se=row['se'],gear=[[b.cons,c['weapons'][b.weapon]['name'],
                b.refine,c['sets'][b.artifact]] for b in p.members],
                slot=row['cost'],order=row['field']['order'],action=row['field']['field'],
                **{k:row[k] for k in ('hits','vapor','melt','rite','share','burst','doubleE','excess','n')})


def trials(root,c,out,z):
    diff=[]
    by_key={}
    ledger=Counter()
    with (out/'pairs.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['队友','重启序号','原算法','联合搜索','差值','相对差%','原Q','新Q','试过逐段手法数','种子','场数','原脚本','新脚本'])
        for k in cases():
            pool=pool_for(k,c)
            names=pool.team.names
            title='·'.join(c['characters'][n]['name'] for n in names[1:])
            values=[]
            by_key[k]=values
            for i in range(3):
                lookup=lambda m:read(root/(m+str(i))/(k+'.json'))
                start=lookup('start')
                require(start['key']==k and start['short']['checked']==48 and start['wide']['checked']==384,
                        'bad prefix')
                ledger['prefix']+=sum(sum(start[m]['samples'].values()) for m in ('short','wide'))
                group=[]
                scripts=[]
                for mode in ('baseline','joint'):
                    r=lookup(mode)
                    # The baseline also verifies one 3-gold counterfactual after the ranking is locked.
                    n3=r['before']['n'] if mode=='baseline' else 0
                    sizes=[r['samples'][t] for t in ('screen','select','verify')]
                    require(r['key']==k and r['checked']==1536 and len(r['rows'])==3 and not r['errors'] and
                            sizes==[3072,576,768+n3],'unmatched trials')
                    ledger[mode]+=sum(sizes)-n3
                    ledger['withdrawal']+=r['samples'].get('remove',0)+n3
                    a=r['rows'][0]
                    require(a['n']==256 and a['seed']==stable_seed(replicate(i),k,'deep','verify'),'unpaired')
                    p=Plan.decode(a['plan'])
                    require(tuple(a['cost'])==allocation(p,names,c),'cost')
                    text=compile_plan(pool,p,256)
                    filename=f'pairs/{k}-{i}-{mode}.txt'
                    scripts.append(filename)
                    zip_write(z,filename,text)
                    group.append(a)
                a,b=group
                check(b)
                require(r['selection'][0][0]==b['plan'] and len(r['selection'])==18,'nomination')
                values.append([a['dps'],b['dps']])
                gain=b['dps']-a['dps']
                diff.append(gain/a['dps'])
                w.writerow([title,i+1,a['dps'],b['dps'],gain,round(100*gain/a['dps'],3),a['burst'][0],
                            b['burst'][0],r['strings'],a['seed'],256,*scripts])
    require(ledger['baseline']==ledger['joint']==30*4416,'bad budget')
    print('paired trials',dict(ledger),flush=True)
    return dict(byKey=by_key,wins=sum(d>0 for d in diff),median=round(100*stats.median(diff),3),
                count=len(diff),spend=dict(ledger))



def verify_trace(item,trace,pool):
    seen=set()
    prior=None
    require(len(trace)==item['rounds']==len(item['log'])==12,'round count')
    for i,(t,step) in enumerate(zip(trace,item['log'])):
        entries=t['screen']
        require(len(entries)==len({h for h,_ in entries})==RACE[0][0] and
                sum(step['counts'].values())==len(entries) and step['step']==i+1,'screen')
        seen.update(h for h,_ in entries)
        require(len(seen)==step['unique'],'dedup')
        require(len(t['further'])==len(RACE)-1,'selection depth')
        indices=set(range(len(entries)))
        for results,(size,_) in zip(t['further'],RACE[1:]):
            picked={idx for idx,_ in results}
            require(len(picked)==size==len(results) and picked<=indices and
                    results==sorted(results,key=lambda x:-x[1]),'halving')
            if prior:
                require(prior in [entries[k][0] for k in picked],'lost incumbent')
            indices=picked
        j,value=results[0]
        prior=sha256(compile_plan(pool,Plan.decode(step['leader']),1).encode()).hexdigest()
        require(round(step['score'],3)==value and entries[j][0]==prior,'changed winner')
    require(len(seen)==item['unique'],'wrong total')


def refine(root,batch,c,out,z):
    listing=[]
    ledger=Counter()
    with (out/'polish.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['队友','来源','DPS','标准误','相对原算法差','配对差95%半宽','种子','场数',
                    '烟绯Q','重击','Q内重击','蒸发率%','脚本'])
        for key in cases():
            pool=pool_for(key,c)
            names=pool.team.names
            title='·'.join(c['characters'][n]['name'] for n in names[1:])
            item=read(root/(key+'.json'))
            require(item['key']==key and item['version']==VERSION and not item['failed'],'polish input')
            verify_trace(item,read(root/(key+'-trace.json')),pool)
            opens=[(Plan.decode(p),tags,score) for p,tags,score in item['opening']]
            claims={tag:p for p,tags,_ in opens for tag in tags}
            require(claims==dict(nominations(batch,key,c)) and len(claims)==18 and
                    opens==sorted(opens,key=lambda x:-x[2]),'bad starting point')
            results=item['results']
            for m in ('baseline','joint'):
                best=next(p for p,tags,_ in opens if any(t.startswith(m) for t in tags))
                require(Plan.decode(results[m]['plan'])==best,'opening mismatch')
            selection=item['selection']
            require(selection==sorted(selection,key=lambda x:-x[1]) and
                    all(results[m]['plan']==selection[j][0] for j,m in enumerate(('polish','alternate'))),
                    'changed policy lock')
            planned=dict(pool=96*len(opens),search=item['rounds']*sum(n*size for size,n in RACE),
                         select=192*len(selection),verify=FINAL*len({Plan.decode(v['plan']) for v in results.values()}))
            require(planned==item['ledger'],'ledger mismatch')
            ledger.update(planned)
            panel={}
            for m,a in results.items():
                p=Plan.decode(a['plan'])
                check(a)
                require(a['n']==FINAL and a['seed']==stable_seed(VERSION,key,'verify',0,0) and
                        tuple(a['cost'])==allocation(p,names,c) and sum(a['cost'])==4 and
                        a['script']==compile_plan(pool,p,a['n']),'polish verification')
                filename=f'polish/{key}-{m}.txt'
                zip_write(z,filename,a['script'])
                change=delta(a,results['baseline'])
                w.writerow([title,m,a['dps'],a['se'],change['value'],change['half'],a['seed'],a['n'],
                            a['burst'][0],a['hits'],a['inBurst'],a['vapor'],filename])
                panel[m]=dict(pack(p,a,c),diff=change,inside=a['inBurst'])
            listing.append(dict(key=key,unique=item['unique'],plans=panel))
    print('polish',dict(ledger),flush=True)
    return dict(rows=listing,spend=dict(ledger))


def history(root,c,out,z):
    from .party_replay import inputs
    records=read(root/'replay6a.json')
    source=read(root/'locked6a.json')
    require(len(records)==len(source) and
            all(all(row[k]==v for k,v in src.items()) for row,src in zip(records,source)),'changed record')
    with (out/'replay.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['阶段','旧DPS','重放DPS','标准误','种子','场数','脚本','单场脚本SHA256'])
        for r,text in inputs(records,c):
            check(r)
            require(round(r['mean'],3)==r['dps'],'failed replay')
            filename='replay/'+r['stage']+'.txt'
            w.writerow([r['stage'],r['dps'],round(r['mean'],3),round(r['se'],3),
                        r['seed'],r['n'],filename,r['digest']])
            zip_write(z,filename,text)
    return [round(r['dps']) for r in records]


def public_inputs(root,out,batch):
    # Only numeric trials, character plans, simulator scripts and their hashes.
    # Do not copy process logs or any private operational files.
    paths=[root/name for name in ('gap1.json.gz','gapClock1.json','replay6a.json','locked6a.json',
                                  'scoutRun01/deep.json','scoutRun01/donors.json')]
    for key in cases():
        paths.extend(batch/(arm+str(i))/(key+'.json')
                     for i in range(3) for arm in ('start','baseline','joint'))
        paths.extend(root/'gapRefined1'/(key+suffix) for suffix in ('.json','-trace.json'))
    with ZipFile(out/'inputs.zip','w') as z:
        for p in paths:
            zip_write(z,p.relative_to(root).as_posix(),p.read_bytes())


def main(root,out,web):
    c=setup(kits())
    out.mkdir(exist_ok=True,parents=True)
    batch=root/'gapBatches6'
    with ZipFile(out/'scripts.zip','w',compression=ZIP_DEFLATED) as z:
        matrix=factorial(root,root/'scoutRun01',c,out,z)
        paired=trials(batch,c,out,z)
        final=refine(root/'gapRefined1',batch,c,out,z)
        replay=history(root,c,out,z)
    public_inputs(root,out,batch)
    from .party_scale import PAIRS, BY_KEY
    labels={k:['+'.join(sorted(BY_KEY[k].names[1:])),BY_KEY[k].title.split(' · ')[-1]] for k in PAIRS}
    doc=dict(matrix=matrix,paired=paired,final=final,replay=replay,labels=labels)
    wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    web.write_text('window.kiraraGap='+wire+';\n',encoding='utf8',newline='\n')
    print('summary',len(wire),paired['wins'],paired['median'],replay)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('web',type=Path)
    a=parser.parse_args()
    main(a.root,a.out,a.web)
