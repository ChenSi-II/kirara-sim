"""Summarize three paired searches for each of the seven historical teams.

Report each locked trajectory and the median of paired differences. The
fixed sample describes the selected teams, not an unseen-character benchmark.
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
from .party_deep import read
from .party_gap_report import delta
from .party_gear import setup
from .party_kits import kits
from .party_repeat import version, REPEATS
from .party_scale import PAIRS, STAGES, WIDTH, team_pool
from .party_scale_report import ARMS, MARKS, validate_result, display
from .party_strings import compile_plan
from .rules import Plan

RUNS=(1,*REPEATS)


def compare(a,b):
    """Report b relative to a on a single verification stream."""
    return dict(**delta(b,a),pct=round(100*(b['dps']/a['dps']-1),3))


def describe(values):
    require(len(values)==len(PAIRS)*len(RUNS),'wrong paired denominator')
    return dict(dps=median(r['value'] for r in values),
                pct=median(r['pct'] for r in values),
                up=sum(r['value']>0 for r in values),
                equal=sum(r['value']==0 for r in values),
                reported=len(values))


def folder(root,mode,rep):
    if rep==1:
        return root/('scale6'+mode)
    return root/('scaleX'+mode)/str(rep)


def audit_specs(root):
    for rep in REPEATS:
        for m in ARMS:
            meta=read(folder(root,m,rep)/'spec.json')
            require(meta==dict(version=version(rep),keys=list(PAIRS),stages=list(STAGES),
                               width=WIDTH,history=m=='early'),'unexpected repetition settings')


def repeated(root,out):
    audit_specs(root)
    source=read(root/'early6a.json')
    require(set(source)==set(PAIRS),'incorrect team ids')
    c=setup(kits())
    result={}
    totals=Counter()
    errors=Counter()
    with (out/'restarts.csv').open('w',encoding='utf-8-sig',newline='') as file, \
            ZipFile(out/'restart-inputs.zip','w') as inputs,ZipFile(out/'restart-scripts.zip','w') as scripts:
        writer=csv.writer(file)
        writer.writerow(['队名','搜索轮次','唯一候选','从零','继承','继承相对从零','配对差95%半宽',
                         '相对差%','从零重击','继承重击','从零Q','继承Q','种子','场数','从零脚本','继承脚本'])
        for rep in REPEATS:
            for m in ARMS:
                f=folder(root,m,rep)/'spec.json'
                zip_write(inputs,f.relative_to(root).as_posix(),f.read_bytes())
        for key in PAIRS:
            pool=team_pool(key,c)
            pair=[]
            seeds=set()
            for rep in RUNS:
                data={}
                for m in ARMS:
                    sub=folder(root,m,rep)
                    previous=source[key] if m=='early' else None
                    initial,item=validate_result(key,sub,pool,previous,version(rep))
                    if rep>1:
                        for suffix in ('.json','-lock.json','-initial.json'):
                            f=sub/(key+suffix)
                            zip_write(inputs,f.relative_to(root).as_posix(),f.read_bytes())
                    totals.update(item['samples'])
                    errors.update(item['errors'])
                    data[m]=(initial,item['results'])
                a,x=data['cold']
                b,y=data['early']
                require(a[:-1]==b[:-1] and a[-1]!=b[-1],'not paired at start')
                require(x['3']['seed'] not in seeds,'reused restart')
                seeds.add(x['3']['seed'])
                spells={}
                for m,rows in [('cold',x),('early',y)]:
                    for n,r in rows.items():
                        filename=f'{key}/{rep}-{m}-{n}.txt'
                        spells[m,n]=filename
                        zip_write(scripts,filename,compile_plan(pool,Plan.decode(r['plan']),r['n']))
                differences=[compare(x[n],y[n]) for n in MARKS]
                for j,n in enumerate(MARKS):
                    change=differences[j]
                    writer.writerow([pool.team.title,rep,int(n)*WIDTH,x[n]['dps'],y[n]['dps'],change['value'],
                                     change['half'],change['pct'],x[n]['hits'],y[n]['hits'],x[n]['burst'][0],
                                     y[n]['burst'][0],x[n]['seed'],x[n]['n'],spells['cold',n],spells['early',n]])
                row=dict(rep=rep,delta=differences)
                for mode,p in (('cold',x),('early',y)):
                    row[mode]=dict(scores=[p[n]['dps'] for n in MARKS],gain=compare(p['3'],p['64']),
                                   final=display(key,pool,p['64'],c),alt=display(key,pool,p['second'],c))
                pair.append(row)
            medians={m:[median(r[m]['scores'][j] for r in pair) for j in range(len(MARKS))]
                     for m in ARMS}
            median_delta=[median(r['delta'][j]['value'] for r in pair) for j in range(len(MARKS))]
            result[key]=dict(key='+'.join(sorted(pool.team.names[1:])),runs=pair,
                             median=medians,net=median_delta)
            print(key,medians,median_delta,flush=True)
    trials=[a for t in result.values() for a in t['runs']]
    summary=[describe([a['delta'][j] for a in trials]) for j in range(len(MARKS))]
    growth={m:describe([r[m]['gain'] for r in trials]) for m in ARMS}
    return dict(teams=result,summary=summary,growth=growth,ledger=dict(totals),errors=dict(errors))


def main(root,out,web):
    out.mkdir(exist_ok=True,parents=True)
    doc=repeated(root,out)
    wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    web.write_text('window.kiraraRestarts='+wire+';\n',encoding='utf8',newline='\n')
    print('summary',doc['summary'],doc['growth'],doc['ledger'],doc['errors'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('web',type=Path)
    args=parser.parse_args()
    main(args.root,args.out,args.web)
