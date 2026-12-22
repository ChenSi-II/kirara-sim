"""Check both rounds of the seven-switch study from the recorded values."""
import argparse
import csv
import gzip
import json
from pathlib import Path
from zipfile import ZipFile

from ..model import require
from .engine import stable_seed
from .export import zip_write
from .party_barrier import VERSION, INPUT, MATRIX, PRECISION, FIXED, summarize, load_matrix
from .party_deep import read
from .party_gap import N, ALL
from .party_gap_report import check, delta


def matching(root,base,key,size):
    r=json.loads(gzip.decompress((root/f'{size}-{key}.gz').read_bytes()))
    require(r['n']==size and r['mask']==key and r['seed']==stable_seed(VERSION,size) and
            r['config']==base[key]['config'].replace(f'iteration={N} ',f'iteration={size} '),'invalid input')
    check(r)
    require(len(r['values'])==size and r['seed']!=base[key]['seed'],'validation samples')
    return r


def compact(row):
    return dict(dps=round(row['mean']),half=round(1.96*row['se']),q=row['bursts']['yanfei'],
                hits=round(row['hits'],2),inside=round(row['inQ'],2),vape=round(row['vape'],2),
                rite=round(row['rite'],2))


def evidence(work,out,base):
    original=load_matrix(base)
    full=[matching(work,original,k,MATRIX) for k in range(ALL+1)]
    tight=[matching(work,original,k,PRECISION) for k in FIXED]
    obj=read(work/'result.json')
    require((obj['version'],obj['source'])==(VERSION,INPUT),'unrelated report')
    summary=lambda rows:[{k:v for k,v in r.items() if k not in ('config','values')} for r in rows]
    details=[summarize(rows) for rows in (original,full)]
    require(details[1]==obj['matrix'] and summary(full)==obj['cell'] and summary(tight)==obj['extra'],
            'replication mismatch')
    require([delta(r,tight[0]) for r in tight]==obj['vsFirst'] and
            [delta(r,tight[-1]) for r in tight]==obj['vsOld'],'precision mismatch')
    with (out/'replication.csv').open('w',encoding='utf-8-sig',newline='') as f, \
         ZipFile(out/'replication.zip','w') as inputs:
        writer=csv.writer(f)
        writer.writerow(['编号','替换项数','DPS','标准误','相对广筛差','配对差95%半宽','种子','场数',
                         '烟绯Q','重击','Q内重击','重击蒸发率%','大合仪覆盖%','原始记录'])
        zip_write(inputs,'result.json',(work/'result.json').read_bytes())
        for rows in (full,tight):
            for r in rows:
                name=f"{r['n']}-{r['mask']}.gz"
                zip_write(inputs,name,(work/name).read_bytes())
                diff=delta(r,rows[0])
                writer.writerow([r['mask'],r['mask'].bit_count(),r['mean'],r['se'],diff['value'],diff['half'],
                                 r['seed'],r['n'],r['bursts']['yanfei'],r['hits'],r['inQ'],r['vape'],r['rite'],name])
    for d in details:
        print('cells',[(v['size'],v['above'],v['best'],v['score']) for v in d['bins']],d['barrier'],d['high'])
    print('precision',[(r['mask'],round(r['mean']),delta(r,tight[-1])) for r in tight])
    return dict(details=details,cells=[compact(r) for r in full],precision={
        r['mask']:dict(compact(r),vsOld=delta(r,tight[-1]),vsFirst=delta(r,tight[0])) for r in tight})


def main(work,out,base,web):
    out.mkdir(parents=True,exist_ok=True)
    report=evidence(work,out,base)
    wire=json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    web.write_text('window.kiraraReplication='+wire+';\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('work',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('base',type=Path)
    parser.add_argument('web',type=Path)
    a=parser.parse_args()
    main(a.work,a.out,a.base,a.web)
