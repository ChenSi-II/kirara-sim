"""Portable evidence for the paired Yanfei catalyst trials.

Never submit these test results to the optimizer. Bind the original spending,
the public tables and the actual benchmark inputs into one offline archive.
"""
import argparse
import io
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .catalyst import KEEP, RACE, SCREEN, WEAPONS, arms, grid, metrics, sample
from .catalyst_path import VERSION as PATH_VERSION
from .catalyst_report import REPORT, check, overview
from .discover import digest, inflate
from .duet_search import file_at
from .engine import Bench, SEED_SPACE
from .export import csv_bytes, zip_write
from .network import NICOLE
from .pairwise import contrast
from .roster import BY_KEY
from .rules import DURATION, Plan, render, validate
from .run import atomic, encode, load_latest

VERSION = 'catalyst-ledger-1'
MODES = (('raw','fixed','固定圣遗物'),('fit','chosen','各自重配'))


def help_text(meta):
    return f"""# 烟绯 × 尼可的同价法器实测

第 {meta['phase']+1} 轮，{meta['points']} 档，共 {meta['samples']:,} 场，包含 {meta['locks']:,} 场锁定后的实测。120 秒单目标，每 6 秒掉一颗基础 2 能量无色微粒。

- weapons.csv 每档两种条件、各十把武器。限定武器精炼相同。零金组为四星精五和常驻五星精一。固定队友、命座、等级与轮转。限定组的差值相对冲浪时光，零金组相对该档原武器。比例用小数表示。
- 先固定原圣遗物，再为各把法器分别从同一组 {meta['width']} 套中选一套。原圣遗物也在其中。各套初筛 {SCREEN} 场，前 {KEEP} 套复测 {RACE} 场，全锁定后每套用 {meta['n']} 个新种子实测。候选范围会影响结果，重配也可能下降。
- pairs.csv 每档每种条件有 45 组配对差，方向为乙减甲。半宽为逐场差的样本标准差乘 1.96 再除以场数平方根。未做多重比较校正，差距小于半宽的条目不宜分高下。
- selection.csv 统计主榜各轮从初筛到选定的调用次数和场数。仅包含这个包覆盖的金档。迭代次数受起点与前一轮结果影响。第四轮的联合搜索另列起始配装数、初测、复赛和决选，不与主榜调用相加。
- trials/ 每档一份原始记录。grid 是烟绯的候选圣遗物，pilot 与 race 按从 0 起算的位置关联。fixedTest 和 chosenTest 保存逐场队伍 DPS 和战斗统计。
- replay.jsonl 和 order.csv 同序。每行是 dpsbench 的一次输入。复核请用项目的 catalyst_archive 模块，指定 --verify --binary 和 --bundle。加 --prefix 3 可只核对每条脚本前三场，加 --teams lily 可仅核对莲灯队。
- manifest.json 给出引擎、版本和文件摘要。实验只用于核对机制及换装收益，不会用测试分数回填主榜。
"""


def table_headers():
    return {
        'weapons': [['队伍','金数','条件','费用组','原案武器','比较基准','烟绯武器','精炼','名次',
                     '队伍 DPS','均值半宽','相对基准差值','配对半宽','相对变化','相对原配装差值',
                     '同武器重配收益','重配配对半宽','烟绯 DPS','普攻 DPS','重击含灼眼 DPS',
                     '重击蒸发率','暴击溢出','场均 E','场均 Q','圣遗物','沙杯冠','副词条',
                     '场数','起始种子','120 秒手法']],
        'pairs': [['队伍','金数','条件','甲','精炼甲','乙','精炼乙','DPS 甲','DPS 乙',
                   '乙减甲','配对半宽','相对甲变化','场数']],
        'selection': [['队伍','金数','轮次','法器','入选','入选精炼','主榜调用','主榜场数','两场提名',
                       '初筛','复选','复选最高 DPS','联合起始配装','联合初测','联合复赛','联合决选']],
        'order': [['行号','队伍','金数','条件','武器','精炼','场数','起始种子','脚本 SHA-256']]
    }


def rows_for_trace(history,k,g,phase,tables):
    stages = history['teams'][k][str(g)]
    require(len(stages)>phase,'missing weapon selection trace')
    for i,row in enumerate(stages[:phase+1]):
        for weapon in sorted(set(row['calls']) | set(row['joint'])):
            selected = weapon==row['weapon']
            opening,runoff,final,grid_count = row['joint'].get(weapon,[0]*4)
            tables['selection'].append([BY_KEY[k].title,g,i+1,history['gear'][weapon][0],
                int(selected),row['rank'] if selected else '',*row['calls'].get(weapon,[0]*6),
                grid_count,opening,runoff,final])
    return stages[phase]


def request(pool,g,p,n,seed):
    validate(p,pool.team,pool.catalog,g)
    return dict(config=render(p,pool.team,DURATION,n),n=n,seed=seed,goal=pool.team.goal,detail=True)


def document(pool,g,row,doc,tables,lines):
    """Use exact paired differences from the public table, never subtract error bars."""
    names = {r['id']:r['weapon'] for r in doc['rows']}
    team = pool.team.title
    n,seed = doc['verify'],doc['seed']
    for mode,slot,label in MODES:
        order = sorted(doc['rows'],key=lambda r:-r[mode]['dps'])
        for r,entry in zip(doc['rows'],row['rows']):
            p = Plan.decode(entry[slot])
            q = request(pool,g,p,n,seed)
            lines.append(encode(q))
            h = sha256(q['config'].encode()).hexdigest()
            tables['order'].append([len(lines),team,g,label,r['weapon'],r['rank'],n,seed,h])
            values = r[mode]
            gear,mains,stats = doc['source'] if mode=='raw' else r['build']
            tables['weapons'].append([team,g,label,'限定' if doc['paid'] else '零金',
                names[doc['weapon']],names[doc['ref']],r['weapon'],r['rank'],order.index(r)+1,
                values['dps'],values['half'],*values['vs'],values['original'][0],
                *(r['refit'][:2] if mode=='fit' else ('','')),values['driver'],values['a'],
                values['z'],values['rate'],values['over'],values['e'],values['q'],
                pool.catalog['sets'][gear],'/'.join(mains),' '.join(k+str(v) for k,v in stats.items()),
                n,seed,doc['rotation']])
        for i,j in combinations(range(len(doc['rows'])),2):
            a,b = doc['rows'][i],doc['rows'][j]
            x,y = a[mode]['dps'],b[mode]['dps']
            delta,half = contrast(doc['pairs'][mode],i,j)
            require(half>=0 and abs(y-x-delta)<.002,'different pair')
            tables['pairs'].append([team,g,label,a['weapon'],a['rank'],b['weapon'],b['rank'],
                x,y,delta,half,round(delta/x,8),n])


def dataset(meta):
    phase = meta['phase']
    require(meta['version']==REPORT and phase in (1,3) and meta['pilot']==(phase==1)
            and meta['seedSpace']==SEED_SPACE and set(meta['teams'])<=NICOLE,'unexpected weapon cohort')
    points = [(k,g) for k,info in sorted(meta['teams'].items()) for g in info['golds']]
    if phase==3:
        cat = read_catalog()
        all_points=set()
        for k in NICOLE:
            pool=Pool(BY_KEY[k],cat)
            all_points.update((k,g) for g in range(pool.low,pool.high+1))
        require(set(points)==all_points,'missing final weapon tests')
    require(len(points)==len(set(points))==meta['counts']['budgets']>0,'repeated record')
    return points


def trial_path(k,g):
    return f'trials/{k}-{g:02d}.json'


def gear_rows(pool,g,plan,width):
    return [[v.members[0].artifact,v.members[0].mains,v.members[0].rolls]
            for v in grid(pool,g,plan,width)]


def build(args):
    engine=digest(args.binary)
    meta,=load_latest(args.report/'kirara-120-c1-catalyst.js')
    hist,=load_latest(args.history)
    require(meta['engine']==engine==hist['engine']==load_latest(args.root/'manifest.json')['engine']
            and hist['version']==PATH_VERSION and hist['seedSpace']==SEED_SPACE,'source mismatch')
    jobs=dataset(meta)
    phase=meta['phase']
    cat=read_catalog()
    files={}
    full={}
    tables=table_headers()
    lines=[]
    for k,info in sorted(meta['teams'].items()):
        pool=Pool(BY_KEY[k],cat)
        f=args.report/('kirara-120-c1-catalyst-'+k+'-'+meta['rev']+'.js')
        require(digest(f)==info['sha256'],'wrong public report')
        data,=load_latest(f)
        items=data['items']
        require(data['id']==k and data['rev']==meta['rev'] and
                [d['gold'] for d in items]==info['golds'],'unexpected report')
        full[k]=items
        for item in items:
            g=item['gold']
            row=inflate(file_at(args.data,k,g))
            source=read_checkpoint(args.root,k,g,phase)
            require(check(pool,g,row,source,None,0)==item,'different public measurement')
            trace=rows_for_trace(hist,k,g,phase,tables)
            p=Plan.decode(row['source'])
            require(trace['weapon']==p.members[0].weapon and trace['rank']==p.members[0].refine
                    and trace['dps']==source['detail']['mean'],'wrong trace')
            row['grid']=gear_rows(pool,g,p,meta['width'])
            files[trial_path(k,g)]=encode(row)
            document(pool,g,row,item,tables,lines)
        print('checked',k,len(items),len(lines),flush=True)
    require(meta['overview']==overview(full),'wrong summary')
    n=meta['verify']
    require(len(lines)==len(jobs)*WEAPONS*2 and len(tables['pairs'])==1+90*len(jobs),'partial ledger')
    files.update({name+'.csv':csv_bytes(rows) for name,rows in tables.items()})
    files['replay.jsonl']=b'\n'.join(lines)+b'\n'
    files['report.json']=encode(meta)
    manifest=dict(version=VERSION,engine=engine,seedSpace=SEED_SPACE,n=n,points=len(jobs),phase=phase,
                  width=meta['width'],requests=len(lines),locks=n*len(lines),samples=meta['counts']['simulations'],
                  trace=digest(args.history))
    files['README.md']=help_text(manifest).encode('utf8')
    manifest['files']={k:sha256(v).hexdigest() for k,v in files.items()}
    files['manifest.json']=encode(manifest)
    buf=io.BytesIO()
    with ZipFile(buf,'w') as z:
        for name in sorted(files):
            zip_write(z,name,files[name])
    raw=buf.getvalue()
    require(not args.bundle.exists() or args.bundle.read_bytes()==raw,'another bundle already exists')
    atomic(args.bundle,raw)
    print('archive',len(jobs),len(lines),manifest['locks'],len(raw),digest(args.bundle),flush=True)


def verify_point(pool,g,row,lines,bench,prefix):
    source=Plan.decode(row['source'])
    require((row['team'],row['gold'])==(pool.team.key,g)
            and len(row['rows'])==WEAPONS and len(lines)==WEAPONS*2,'wrong replay scope')
    validate(source,pool.team,pool.catalog,g)
    width=row['width']
    gear=gear_rows(pool,g,source,width)
    require(encode(gear)==encode(row['grid']),'artifact grid changed')
    n=row['verify']
    seed=row['seeds'][2]
    steps=prefix or n
    require(1<=steps<=n,'replay size')
    fixed=list(arms(pool,source))
    for i,(_,slot,_) in enumerate(MODES):
        for j,(entry,p) in enumerate(zip(row['rows'],fixed)):
            if slot=='chosen':
                artifact,mains,rolls=gear[entry['index']]
                p=p.change(0,artifact=artifact,mains=mains,rolls=rolls)
            r=entry[slot+'Test']
            q=request(pool,g,p,n,seed)
            require(Plan.decode(entry[slot])==p and len(r['values'])==n and
                    q==json.loads(lines[i*WEAPONS+j]),'different benchmark input')
            result=sample(bench,pool,g,p,steps,seed,True)
            raw=result.samples[0]
            require(len(raw['values'])==steps and raw['trace']['particleCount']==19*steps and
                    all(abs(a-b)<1e-5 for a,b in zip(r['values'],raw['values'])),'outcome changed')
            if steps==n:
                expected={k:v for k,v in r.items() if k not in ('values','pair')}
                replayed=metrics(result)
                replayed.pop('values')
                require(expected==replayed,'different damage breakdown')
    return steps*len(lines)


def verify(args):
    counts=Counter()
    bench=Bench(args.binary)
    cat=read_catalog()
    try:
        with ZipFile(args.bundle) as z:
            info=json.loads(z.read('manifest.json'))
            require(info['version']==VERSION and info['engine']==digest(args.binary)
                    and info['seedSpace']==SEED_SPACE,'wrong replay engine')
            files=info['files']
            require(len(z.namelist())==len(files)+1 and
                    all(sha256(z.read(f)).hexdigest()==v for f,v in files.items()),'archive checksum')
            report=json.loads(z.read('report.json'))
            jobs=dataset(report)
            keys=set(args.teams.split(',')) if args.teams else set(report['teams'])
            require(keys and keys<=set(report['teams']),'missing requested team')
            lines=z.read('replay.jsonl').splitlines()
            width=WEAPONS*2
            require(len(lines)==info['requests']==len(jobs)*width and
                    info['points']==len(jobs) and report['engine']==info['engine'] and
                    info['locks']==len(lines)*info['n'] and report['verify']==info['n'],'archive scope')
            for i,(k,g) in enumerate(jobs):
                if k not in keys:
                    continue
                row=json.loads(z.read(trial_path(k,g)))
                require(row['phase']==report['phase'] and row['verify']==report['verify']
                        and row['width']==report['width'],'profile changed')
                pool=Pool(BY_KEY[k],cat)
                counts[k]+=verify_point(pool,g,row,lines[width*i:width*(i+1)],bench,args.prefix)
                print('replayed',k,g,sum(counts.values()),flush=True)
    finally:
        bench.close()
    require(set(counts)==keys,'incomplete verification')
    print('verified',dict(counts),sum(counts.values()),digest(args.bundle))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--verify',action='store_true')
    p.add_argument('--prefix',type=int,default=0)
    p.add_argument('--teams')
    for k in ('data','root','report','history'):
        p.add_argument('--'+k,type=Path)
    args=p.parse_args()
    if args.verify:
        verify(args)
    else:
        require(args.data and args.root and args.report and args.history and
                args.teams is None and args.prefix==0,'missing export source')
        build(args)


if __name__=='__main__':
    main()
