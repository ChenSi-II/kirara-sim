"""Verify a portable report and optionally rerun any exact build from its CSV.

No private candidate queue is needed. The default check verifies every saved
script, its row and links, coverage, and the winning team and personal files.
"""
import argparse
from collections import Counter,defaultdict
import csv
from hashlib import sha256
from pathlib import Path
import re
from statistics import fmean,stdev
from zipfile import ZipFile

from ..live.bench import Bench
from ..live.rules import ENERGY
from ..model import require
from .batch import digest
from .edition import COHORTS,NAMES,prices,schedule
from .pool import read
from .race import fingerprint


def rows(root,name):
    with (root/name).open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        require(reader.fieldnames and len(set(reader.fieldnames))==len(reader.fieldnames),name+' duplicate columns')
        for r in reader:
            require(None not in r and None not in r.values(),name+' broken row')
            yield r


def record(root,key,gold,alt=0):
    """Retrieve one row by public ID without loading the complete spreadsheet."""
    for r in rows(root,'configs.csv'):
        if (r['队伍ID'],int(r['实投']),int(r['方案序号']))==(key,gold,alt):
            with ZipFile(root/'scripts.zip') as archive:
                s=archive.read(r['脚本路径']).decode()
            require(fingerprint(s)==r['脚本指纹'],'configuration fingerprint mismatch')
            return r,s
    raise ValueError(f'no tested script for {key} at {gold} gold, option {alt}')


def run_script(binary,row,script):
    n=int(row['复测场次'])
    seed=int(row['起始种子'])
    bench=Bench(binary)
    try:
        r=bench.run(script,n,seed,'',True,per_member=True)
    finally:
        bench.close()
    require(r['trace']['particleCount']==19*n,'different particle count')
    result={}
    for k,values,tol in [('队伍',r['values'],.000501),('个人',r['members'][0]['dpsValues'],.00501)]:
        avg=fmean(values)
        half=1.96*stdev(values)/n**.5
        col='团队95%半宽' if k=='队伍' else '个人95%半宽'
        require(abs(avg-float(row[k+'DPS']))<=tol and abs(half-float(row[col]))<=.000501,
                f'{k} replay differs from report, got {avg:.6f} ± {half:.6f}')
        result[k]=f'{avg:,.3f} ± {half:,.3f}'
    print(row['阵容'],row['实投']+' 金',row['类型'],n,'场',seed,result,flush=True)


def check_script(s,k,n,digest):
    require(fingerprint(s)==digest and s.startswith(
        f'options iteration={n} duration=120 swap_delay=12 hitlag=true;\n'
        f'target lvl=100 resist=0.1;\n{ENERGY}\n{k} char '),'unexpected script or scene')
    names=re.findall(r'^([a-z0-9]+) char ',s,flags=re.M)
    require(len(names)==len(set(names))==4 and names[1:]==sorted(names[1:]),'wrong roster order')
    return 'f'+sha256(','.join(names).encode()).hexdigest()[:10]


def verify(root):
    meta=read(root/'run.json')['meta']
    group=meta['edition']
    require(not meta['demo'] and group in ('field','liyue'),'wrong edition')
    drivers=COHORTS['field' if group=='field' else 'expanded']
    role='主 C' if group=='field' else '站场角色'
    by_name={NAMES[k]:k for k in drivers}
    url='https://caomao.wiki/?edition='+group+'#view=board&team='
    counts=Counter()
    slots={}
    for t in rows(root,'rosters.csv'):
        key=t['队伍ID']
        costs=list(map(int,t['实测金数'].split(' / ')))
        k=by_name[t[role]]
        lo,hi=int(t['起步金数']),int(t['满配金数'])
        require(key not in slots and costs==schedule(dict(low=lo,high=hi,milestones=t['覆盖档位']=='重点档'))
                and lo in prices(k) and hi in prices(k) and 4 in costs,'invalid roster '+key)
        slots[key]=(k,costs)
    counts['teams']=len(slots)
    primary={}
    optimum={}
    for row in rows(root,'teams.csv'):
        key,g=row['队伍ID'],int(row['实投'])
        k,gs=slots[key]
        require(g in gs and (key,g) not in primary and by_name[row[role]]==k,'unexpected team row')
        require(row['链接']==url+key+'&g='+str(g),'wrong primary link')
        primary[key,g]=row
        if (k,g) not in optimum or float(row['队伍DPS'])>float(optimum[k,g]['队伍DPS']):
            optimum[k,g]=row
    require(len(primary)==sum(len(gs) for k,gs in slots.values()),'missing primary results')
    check={(k,g) for k in drivers for g in prices(k)}
    require(optimum.keys()==check,'missing on-field price')
    best_files={(d['队伍ID'],g):root/'scripts'/f'{k}-{g}.gcsim'
                for (k,g),d in optimum.items() if g in (4,12,prices(k).start,prices(k)[-1])}
    totals=Counter()
    own={}
    variants=defaultdict(int)
    four={}
    starts={}
    if 'starts' in meta:
        path=root/'starts.json.gz'
        require(digest(path)==meta['starts'],'wrong search archive')
        archive=read(path)
        require(archive['catalog']==meta['catalog'] and archive['lock']==meta['lock'],
                'unrelated search archive')
        for j in archive['jobs']:
            token='f'+j['key'].split('-')[-1],j['gold']
            require(token not in starts and token in primary and j['names'][0]==slots[token[0]][0],
                    'unexpected archive point')
            starts[token]=j['ids'],j['personal']
        require(starts.keys()==primary.keys(),'incomplete search archive')
        del archive
    with ZipFile(root/'scripts.zip') as z:
        files=set(z.namelist())
        require(len(files)==len(z.infolist()),'duplicate script path')
        for r in rows(root,'configs.csv'):
            key,g,i=r['队伍ID'],int(r['实投']),int(r['方案序号'])
            k=slots[key][0]
            base=primary[key,g]
            if starts:
                ids,personal=starts[key,g]
                require(i<len(ids) and r['脚本指纹']==ids[i] and (r['个人优先']=='是')==(i in personal),
                        'archive entry differs from configuration')
            path=f'{k}/{key}/{g:02d}-{i}.gcsim'
            require(path==r['脚本路径'] and path in files and i==variants[key,g],'missing build')
            variants[key,g]+=1
            files.remove(path)
            s=z.read(path).decode()
            require(check_script(s,k,int(r['复测场次']),r['脚本指纹'])==key,'team identifier mismatch')
            link=r['详情链接']
            if not i:
                require(all(r[col]==base[col] for col in ('阵容','队伍DPS','个人DPS','复测场次','起始种子'))
                        and link==base['链接'],'primary and configuration differ')
                if (key,g) in best_files:
                    require(best_files[key,g].read_text(encoding='utf8')==s,'wrong top script')
                if g==4:
                    four[key]=s
            else:
                require(re.fullmatch(re.escape(base['链接']+f'&alt={i}&at=')+r'[0-9]+',link)
                        and r['起始种子']==base['起始种子'],'unpaired variant or stale link')
            if r['个人优先']=='是':
                require((k,g) not in own and (root/'personal'/f'{k}-{g}.gcsim').read_text(encoding='utf8')==s,
                        'personal script mismatch')
                own[k,g]=r
            totals[str(g)]+=1
        require(not files and variants.keys()==primary.keys(),'incomplete script export')
        require(all(len(ids)==variants[t] for t,(ids,_) in starts.items()),'unpublished archive configuration')
    require(dict(totals)==meta['configurations'] and own.keys()==check,'missing published builds')
    for d in rows(root,'personal.csv'):
        r=own.pop((by_name[d[role]],int(d['实投'])))
        require(r['详情链接']==d['详情链接'] and r['队伍DPS']==d['对应队伍DPS']
                and r['个人DPS']==d['个人DPS'],'wrong personal winner')
    require(not own,'missing personal exports')
    for d in rows(root,'frontier.csv'):
        r=optimum.pop((by_name[d[role]],int(d['预算'])))
        require(d['队伍DPS']==r['队伍DPS'] and d['实投队伍链接']==r['链接'],'wrong leaderboard')
    require(not optimum,'missing prices in overview')
    if 'increment' in meta:
        with ZipFile(root/'five.zip') as z:
            seen=set()
            for row in rows(root,'five.csv'):
                key=row['队伍ID']
                path=row['5金脚本路径']
                s=z.read(path).decode()
                require(path not in seen and check_script(s,slots[key][0],int(row['场数']),
                    row['5金脚本指纹'])==key and fingerprint(four[key])==row['4金脚本指纹'],'mismatched purchase')
                a=four[key].splitlines()[1:]
                b=s.splitlines()[1:]
                slot=int(row['位置'])-1
                require(len(a)==len(b) and [i for i,(l,r) in enumerate(zip(a,b)) if l!=r]
                        ==[2+slot*4+int(row['类别']=='武器')],'changed second parameter')
                seen.add(path)
            require(len(seen)==len(z.infolist())==meta['increment']['pairs'],'missing upgrades')
            counts['upgrades']=len(seen)
    counts.update(points=len(primary),prices=len(check),configurations=sum(totals.values()),
                  keyScripts=len(best_files))
    print('verified',group,dict(counts),flush=True)
    return counts


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('report',type=Path)
    ap.add_argument('--binary',type=Path)
    ap.add_argument('--team',help='public team ID, e.g. f1234567890')
    ap.add_argument('--gold',type=int,default=4)
    ap.add_argument('--alt',type=int,default=0)
    ap.add_argument('--driver',help='English driver key or report name. Select the top team at this exact price.')
    args=ap.parse_args()
    if not (args.team or args.driver):
        verify(args.report)
        return
    require(args.binary and not (args.team and args.driver),'supply --binary and one of --team or --driver')
    if args.driver:
        who=NAMES.get(args.driver,args.driver)
        best=[r for r in rows(args.report,'teams.csv')
              if r.get('主 C',r.get('站场角色'))==who and int(r['实投'])==args.gold]
        require(best,'no tested price for '+who)
        args.team=max(best,key=lambda r:float(r['队伍DPS']))['队伍ID']
    run_script(args.binary,*record(args.report,args.team,args.gold,args.alt))


if __name__=='__main__':
    main()
