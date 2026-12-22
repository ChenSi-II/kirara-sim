"""Evaluate the first differing local selections on held-out simulation seeds."""
import argparse
import csv
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import fmean,median,stdev
from zipfile import ZipFile

from ..model import require
from .export import zip_write
from .party_deep import read
from .party_gear import setup
from .party_kits import kits
from .party_network_probe import N,CONFIRM,SERIES,MODES,PAIRS,EXTRA,subset,samples,seed,SHARED
from .run import encode


def difference(a,b):
    require(len(a)==len(b) and len(a)>=2,'unmatched values')
    values=[x-y for x,y in zip(a,b)]
    return dict(value=round(fmean(values),2),half=round(1.96*stdev(values)/math.sqrt(len(a)),2))


def aggregate(slots):
    return dict(n=len(slots),median=round(median(z[0] for z in slots),3),
                mean=round(fmean(z[0] for z in slots),3),
                higher=sum(z[0]>0 for z in slots),equal=sum(z[0]==0 for z in slots),
                over=sum(z[0]>1 for z in slots),down=sum(z[0]<-10 for z in slots),
                clear=sum(z[1]['value']>z[1]['half'] for z in slots))


def audit(k,c,root,source):
    pool,task=subset(source,k,c)
    lock=read(root/(k+'-lock.json'))
    job=json.loads(gzip.decompress((root/(k+'.gz')).read_bytes()))
    require(lock==task and job['key']==k and job['series']==SERIES and
            job['lock']==sha256(encode(task)).hexdigest(),'wrong round')
    total=0
    for n in (N,CONFIRM):
        a=job[samples(n)]
        wanted=set(task['candidates']) if n==N else {'0',*[str(v['winner']) for v in task['choices'].values()]}
        require(a['seed']==seed(k,n) and a['n']==n and set(a['values'])==wanted and
                all(len(v)==n and all(math.isfinite(y) and y>0 for y in v) for v in a['values'].values()),
                'unmatched sample')
        total+=n*len(wanted)
    return pool,task,job,total


def main(root,source,out,web):
    c=setup(kits())
    out.mkdir(exist_ok=True,parents=True)
    rows={}
    total=0
    allslots={m:[] for m in MODES}
    with (out/'round-two.csv').open('w',encoding='utf-8-sig',newline='') as f, \
            ZipFile(out/'round-two-inputs.zip','w') as inputs:
        w=csv.writer(f)
        w.writerow(['队伍','分支','候选编号','首选','含父本首选','单场脚本SHA256','首测4场','父本128场','候选128场',
                    '较父本','配对差95%半宽','变化%','种子','父本2048场','首选2048场','首选配对差','95%半宽','种子'])
        for k in (*PAIRS,*EXTRA):
            pool,task,r,n=audit(k,c,root,source)
            total+=n
            for suffix in ('-lock.json','.gz'):
                path=root/(k+suffix)
                zip_write(inputs,path.name,path.read_bytes())
            title='·'.join(c['characters'][n]['name'] for n in pool.team.names[1:])
            screen=r['screen']['values']
            confirm=r['compare']['values']
            rec={}
            winners={}
            for m,choice in task['choices'].items():
                slots=[]
                win=str(choice['winner'])
                best=confirm[win]
                winners[m]=best
                parent=confirm['0']
                high=confirm[str(choice['protected'])]
                dif=difference(best,parent)
                for idx in choice['ids']:
                    a=str(idx)
                    score=task['candidates'][a]
                    z=difference(screen[a],screen['0'])
                    pct=100*(fmean(screen[a])/fmean(screen['0'])-1)
                    slots.append((pct,z))
                    detail=[round(fmean(parent),3),round(fmean(best),3),dif['value'],dif['half'],
                            seed(k,CONFIRM)] if a==win else ['']*5
                    w.writerow([title,m,a,a==win,idx==choice['protected'],score['digest'],score['score'],
                                round(fmean(screen['0']),3),round(fmean(screen[a]),3),z['value'],z['half'],
                                round(pct,5),seed(k,N),*detail])
                require(len(slots)==SHARED,'slot count')
                allslots[m].extend(slots)
                rec[m]=dict(**aggregate(slots),best=round(fmean(best)),parent=round(fmean(parent)),
                            protected=round(fmean(high)),gain=dif)
            rec['overlap']=len(set(task['choices']['direct']['ids'])&set(task['choices']['online']['ids']))
            rec['delta']=difference(winners['online'],winners['direct'])
            rows[k]=rec
            print(k,[(rec[m]['median'],rec[m]['higher'],rec[m]['over'],rec[m]['gain']['value']) for m in MODES],
                  rec['delta'],flush=True)
    results={m:aggregate(s) for m,s in allslots.items()}
    doc=dict(series=SERIES,rows=rows,overall=results,tests=total,
             delta=round(median(r['delta']['value'] for r in rows.values()),2))
    wire=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    web.write_text('window.kiraraProbe='+wire+';\n',encoding='utf8',newline='\n')
    print('summary',total,results,doc['delta'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('root','source','out','web'):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    main(a.root,a.source,a.out,a.web)
