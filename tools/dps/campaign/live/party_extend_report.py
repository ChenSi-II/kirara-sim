"""Verify the original-grammar budget extension against unchanged prior trials."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_benchmark import cases
from .party_deep import choose,read
from .party_extend import VERSION, STOPS, FINAL, matched_seed
from .party_gap_report import check,delta,pack
from .party_gear import setup, pool_for, script
from .party_kits import kits
from .rules import allocation, Plan


def verify(pool,root,batch,source):
    key='+'.join(pool.team.names[1:])
    job=read(root/(key+'.json'))
    selections=read(root/(key+'-locks.json'))
    start=read(batch/'start0'/(key+'.json'))
    original=read(batch/'baseline0'/(key+'.json'))
    require(job['key']==key and job['version']==VERSION and not job['errors'],'incomplete trajectory')
    require([p['plan'] for p in start['wide']['rows']]==source[key],'different starting point')
    require(job['initial']==original['rows'] and len(job['initial'])==3,'failed 1536 reference replay')
    require(job['locks']==selections and len(selections)==len(job['results'])==len(STOPS),'modified lock')
    expected=dict(screen=2*STOPS[-1],select=len(STOPS)*18*32,verify=3*256,independent=len(STOPS)*FINAL)
    require(job['samples']==expected,'sample ledger')
    def cost(encoded):
        return allocation(Plan.decode(encoded),pool.team.names,pool.catalog)
    for index,(count,step,r) in enumerate(zip(STOPS,selections,job['results'])):
        require(step['count']==count and len(step['screenDigest'])==64,'bad checkpoint')
        rank=step['rank']
        require(len(rank)==len(step['pool'])==18 and rank==sorted(rank,key=lambda v:-v[1]),'wrong order')
        require({Plan.decode(a) for a,_ in rank}=={Plan.decode(a) for a,_ in step['pool']},'inconsistent rerank')
        picked=[p for p,_ in choose(rank,cost,3,3)]
        require(len(picked)==3 and picked==step['chosen'] and picked[0]==r['plan'],'policy mismatch')
        if index==0:
            require(picked==[v['plan'] for v in job['initial']],'different first lock')
        for p,_ in rank:
            require(len(p[1]) in (6,14) and sum(cost(p))==4,'non-original grammar')
        check(r)
        require(r['seed']==matched_seed(key) and r['n']==FINAL and tuple(r['cost'])==cost(r['plan']),'invalid test')
    return job


def main(root,batch,out,web):
    c=setup(kits())
    out.mkdir(exist_ok=True,parents=True)
    spec=read(root/'settings.json')
    start=root/'startDeep6.json'
    require(spec==dict(version=VERSION,budgets=list(STOPS),source=sha256(start.read_bytes()).hexdigest()),
            'wrong policy')
    source=read(start)
    require(set(source)==set(cases()),'incomplete roster')
    ledger=Counter()
    results={}
    with (out/'original.csv').open('w',encoding='utf-8-sig',newline='') as f, \
         ZipFile(out/'original-inputs.zip','w') as z,ZipFile(out/'original-scripts.zip','w') as scripts:
        writer=csv.writer(f)
        writer.writerow(['烟绯队友','候选数','最初256场首选','复测DPS','标准误','较1536套差','配对差95%半宽',
                         '种子','场数','烟绯Q','重击','Q内重击','重击蒸发率%','投入向量','手法字段数','脚本'])
        for name in ('settings.json','startDeep6.json'):
            zip_write(z,name,(root/name).read_bytes())
        for k in cases():
            pool=pool_for(k,c)
            job=verify(pool,root,batch,source)
            for name in (k+'.json',k+'-locks.json'):
                zip_write(z,name,(root/name).read_bytes())
            ledger.update(job['samples'])
            initial=job['initial'][0]['dps']
            title='·'.join(c['characters'][k]['name'] for k in pool.team.names[1:])
            rows=[]
            for n,r in zip(STOPS,job['results']):
                p=Plan.decode(r['plan'])
                name=f'{k}/{n}.txt'
                zip_write(scripts,name,script(pool,p,4,FINAL))
                d=delta(r,job['results'][0])
                writer.writerow([title,n,initial,r['dps'],r['se'],d['value'],d['half'],r['seed'],r['n'],
                                 r['burst'][0],r['hits'],r['inside'],r['vapor'],'/'.join(map(str,r['cost'])),
                                 len(p.rotation),name])
                rows.append(dict(pack(p,r,c),inside=round(r['inside'],2),diff=d))
            results[k]=dict(initial=initial,plans=rows)
            print(k,initial,[t['dps'] for t in rows],flush=True)
    relative=[[100*v['plans'][i]['diff']['value']/v['plans'][0]['dps'] for v in results.values()]
              for i in range(len(STOPS))]
    doc=dict(results=results,ledger=dict(ledger),widths=STOPS,
             median=[round(median(z),2) for z in relative],up=[sum(x>0 for x in z) for z in relative])
    print(doc['median'],doc['up'],doc['ledger'])
    wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    web.write_text('window.kiraraOriginal='+wire+';\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('root','batch','out','web'):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    main(a.root,a.batch,a.out,a.web)
