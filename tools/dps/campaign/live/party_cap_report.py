"""Compare two-phrase and variable-length policies at matched candidate budgets.

The extended original (optional separate report) does not use the same
racing policy. It shares only the final verification seeds and three budget
checkpoints with the two arms of the matched experiment.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import median
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_cap import SERIES, spec, tasks, restricted, restrict
from .party_deep import read
from .party_extend import STOPS
from .party_extend_report import verify as original_run
from .party_gear import pool_for,setup
from .party_kits import kits
from .party_repeat_report import folder, compare, version
from .party_scale import PAIRS, EXTRA, WIDTH, team_pool
from .party_scale_report import MARKS, validate_result, display
from .party_strings import compile_plan
from .rules import Plan


def describe(rows):
    require(bool(rows),'empty statistics')
    return dict(n=len(rows),dps=round(median(x['value'] for x in rows),1),
                higher=sum(x['value']>0 for x in rows),lower=sum(x['value']<0 for x in rows),
                pct=round(median(x['pct'] for x in rows),3))


def metrics(pairs):
    return [describe([r['delta'][i] for r in pairs]) for i in range(len(MARKS))]


def title(c,pool):
    return '·'.join(c['characters'][k]['name'] for k in sorted(pool.team.names[1:]))


def cross(root,source,start,out,c):
    """Common-seed checks for the historical grammar extension, ten teams."""
    first=read(source/'startDeep6.json')
    require(STOPS[:3]==tuple(int(i)*WIDTH for i in MARKS),'different budgets')
    pairs={}
    with (out/'same-width.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['队友','原广筛套数','联合套数','原广筛','联合从零','联合减原','配对差95%半宽','增量%',
                    '原Q','联合Q','原重击','联合重击','原Q内重击','联合Q内重击','原蒸发%','联合蒸发%','种子','场数'])
        for k in PAIRS+EXTRA:
            pool=team_pool(k,c)
            key='+'.join(sorted(pool.team.names[1:]))
            _,cold=validate_result(k,root/'scale6cold',pool,None)
            job=original_run(pool_for(key,c),source,start,first)
            diffs=[]
            for count,m,a in zip(STOPS,(*MARKS,MARKS[-1]),job['results']):
                b=cold['results'][m]
                d=compare(a,b)
                diffs.append(d)
                w.writerow([title(c,pool),count,int(m)*WIDTH,a['dps'],b['dps'],d['value'],d['half'],
                            d['pct'],a['burst'][0],b['burst'][0],a['hits'],b['hits'],a['inside'],
                            b['inBurst'],a['vapor'],b['vapor'],a['seed'],b['n']])
            pairs[key]=dict(delta=diffs)
    summary=[describe([r['delta'][i] for r in pairs.values()]) for i in range(4)]
    return dict(teams=pairs,summary=summary)


def audit(k,i,source,root,c):
    pool=team_pool(k,c)
    v=version(i)
    a,cap=validate_result(k,source/str(i),pool,None,v,project=restrict)
    restricted(cap,i,k)
    b,joint=validate_result(k,folder(root,'cold',i),pool,None,v)
    require(cap['samples']==joint['samples'] and not cap['errors'] and not joint['errors'],'unmatched cost')
    require(a!=b and a[0]==b[0],'unexpected opening')
    return cap,joint,pool,len(set(a)&set(b))


def calculate(root,source,out,c):
    require(read(source/'spec.json')==spec(),'bad task list')
    pairs=[]
    ledger=Counter()
    with (out/'two-phrases.csv').open('w',encoding='utf-8-sig',newline='') as f, \
            ZipFile(out/'two-phrases-scripts.zip','w') as scripts,ZipFile(out/'two-phrases-inputs.zip','w') as inputs:
        w=csv.writer(f)
        w.writerow(['队友','重复','唯一候选','相同首代数','限两段','开放逐段','逐段减限两段','配对差95%半宽',
                    '增量%','限两段Q','逐段Q','限两段重击','逐段重击','限两段Q内重击','逐段Q内重击',
                    '限两段蒸发%','逐段蒸发%','种子','场数','限两段脚本','逐段脚本'])
        zip_write(inputs,'spec.json',(source/'spec.json').read_bytes())
        for rep,k in tasks():
            a,b,pool,shared=audit(k,rep,source,root,c)
            ledger.update(a['samples'])
            for tail in ('.json','-lock.json','-initial.json'):
                p=source/str(rep)/(k+tail)
                zip_write(inputs,p.relative_to(source).as_posix(),p.read_bytes())
            files={}
            for tag,x in (('cap',a),('full',b)):
                for m,v in x['results'].items():
                    name=f'{k}/{rep}-{tag}-{m}.txt'
                    files[tag,m]=name
                    zip_write(scripts,name,compile_plan(pool,Plan.decode(v['plan']),v['n']))
            diffs=[]
            for m in MARKS:
                r,s=a['results'][m],b['results'][m]
                d=compare(r,s)
                diffs.append(d)
                w.writerow([title(c,pool),rep,int(m)*WIDTH,shared,r['dps'],s['dps'],d['value'],d['half'],
                            d['pct'],r['burst'][0],s['burst'][0],r['hits'],s['hits'],r['inBurst'],s['inBurst'],
                            r['vapor'],s['vapor'],r['seed'],r['n'],files['cap',m],files['full',m]])
            item=dict(key=k,run=rep,shared=shared,delta=diffs,
                      dps=[a['results'][m]['dps'] for m in MARKS],
                      full=[b['results'][m]['dps'] for m in MARKS],
                      plan=display(k,pool,a['results']['64'],c),
                      alt=display(k,pool,a['results']['second'],c))
            pairs.append(item)
            print(rep,k,shared,item['dps'],item['full'],diffs[-1]['value'],flush=True)
    first=[r for r in pairs if r['run']==1]
    repeated=[r for r in pairs if r['key'] in PAIRS]
    require(len(first)==10 and len(repeated)==21,'cohort mismatch')
    return dict(series=SERIES,rows=pairs,first=metrics(first),repeated=metrics(repeated),samples=dict(ledger))


def main(a):
    a.out.mkdir(exist_ok=True,parents=True)
    c=setup(kits())
    if a.original:
        require(a.start is not None,'supply the original baseline folder')
        doc=cross(a.root,a.source,a.start,a.out,c)
        name='kiraraMatched'
        print(doc['summary'])
    else:
        doc=calculate(a.root,a.source,a.out,c)
        name='kiraraCap'
        print(doc['first'],doc['repeated'],doc['samples'])
    wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    a.web.write_text('window.'+name+'='+wire+';\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for key in ('root','source','out','web'):
        ap.add_argument(key,type=Path)
    ap.add_argument('--original',action='store_true')
    ap.add_argument('--start',type=Path)
    main(ap.parse_args())
