"""Check and release an independent same-build second-E comparison."""
import argparse
from collections import Counter
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest, inflate
from .duet_follow import LABELS, VERSION, branches, sample, seed_for, source
from .duet_search import file_at, targets
from .engine import Bench, SEED_SPACE
from .export import csv_bytes, zip_write
from .network import NICOLE
from .pairwise import triangle
from .roster import BY_KEY
from .rotations import label
from .rules import DURATION, Plan, render, validate
from .run import atomic, encode, load_latest


def first_window(events):
    """The simulator retains the opening 35 seconds from one sample only."""
    skills=begin=0
    for i,event in enumerate(events):
        frame,actor,op,value,state=event
        if actor:
            continue
        if op=='burst':
            begin=frame
            skills=0
        if op=='skill' and state is True:
            skills+=1
            if skills==2:
                return [e for e in events[max(0,i-3):i+11] if e[1]==0 and e[0]>=begin]
    return []


def check(args,pool,g,d,bench):
    k,stage=pool.team.key,args.source
    p,at,identity=source(args,pool,g)
    validate(p,pool.team,pool.catalog,g)
    original,plans=branches(p)
    n,seed=d['n'],seed_for(k,g,stage)
    require(0<args.replay<=n and
            (d['version'],d['team'],d['gold'],d['stage'],d['seed'])==(VERSION,k,g,stage,seed)
            and d['completed']==at and d['identity']==identity and Plan.decode(d['original'])==p
            and d['field']==label(pool.team,p)['field'] and d['start']==original
            and d['samples']==n*len(plans) and len(d['rows'])==len(plans),'source changed')
    if not plans:
        return None,[]
    values=[x['values'] for x in d['rows']]
    comparisons=triangle(values[0],values[1:])
    scripts=[]
    lines=[]
    for i,(q,row) in enumerate(zip(plans,d['rows'])):
        script=render(q,pool.team,DURATION,n)
        h=sha256(script.encode()).hexdigest()
        require(len(values[i])==n and row['script']==h
                and row['pair']==contrast(values[original],values[i]),'incorrect paired data')
        back=sample(pool,g,q,bench,args.replay,seed)
        require(len(back['values'])==args.replay and
                all(abs(x-y)<1e-5 for x,y in zip(back['values'],values[i])),'outcome changed')
        if args.replay==n:
            require(row['metrics']==back['metrics'],'event data changed')
        scripts.append(encode(dict(n=n,seed=seed,config=script,goal=pool.team.goal,detail=True)))
        first=bench.run(render(q,pool.team,DURATION,1),1,seed,pool.team.goal,True)
        require(abs(first['values'][0]-values[i][0])<1e-5,'opening event mismatch')
        lines.append(dict(**row['pair'],**row['metrics'],example=first_window(first['trace']['events'])))
    body=render(p,pool.team,DURATION,n).split('\n',1)[1]
    result=dict(gold=g,start=original,source=at,seed=seed,field=d['field'],rows=lines,
                tag=sha256(body.encode()).hexdigest()[:16],pairs=comparisons,
                members=[[b.cons,pool.catalog['weapons'][b.weapon]['name'],b.refine,b.level]
                         for b in p.members])
    return result,scripts


def archive(args,header):
    cfg=load_latest(args.out/'settings.json')
    require(cfg['version']==VERSION and header['engine']==cfg['engine']==digest(args.binary)
            and cfg['source']==args.source and cfg['seedSpace']==SEED_SPACE,'wrong experiment')
    jobs=targets(args)
    if args.source=='review':
        require(len(jobs)==225,'final review must be complete')
    else:
        require(jobs==[('prism',8)],'limited pilot')
    catalog=read_catalog()
    tables={}
    files={}
    counts=Counter()
    bench=Bench(args.binary)
    results=[['编号','队伍','金数','条件','原案','场数','队伍 DPS','相对原案','配对半宽',
              '烟绯 DPS','场均 Q','场均 E','一个 Q 内放两次 E','一个 Q 内两次 E 命中',
              '紧接重击','其中蒸发','蒸发比例','全部重击蒸发率','满印重击','主动重击',
              '普攻 DPS','重击含灼眼 DPS','暴击溢出','种子','原案手法']]
    requests=[]
    try:
        for k,g in jobs:
            file=file_at(args.out,k,g)
            d=inflate(file)
            require(d['n']==cfg['n'],'changed sample size')
            item,scripts=check(args,Pool(BY_KEY[k],catalog),g,d,bench)
            doc=tables.setdefault(k,dict(version=VERSION,stage=args.source,engine=cfg['engine'],
                seedSpace=SEED_SPACE,team=k,n=cfg['n'],labels=LABELS,points={},skipped=[]))
            files[f'trials/{k}-{g:02d}.json']=encode(d)
            if item is None:
                counts['skipped']+=1
                doc['skipped'].append(g)
                continue
            doc['points'][g]=item
            counts.update(points=1,scripts=len(scripts),samples=d['samples'],replayed=len(scripts)*(args.replay+1))
            n=cfg['n']
            for i,(r,q) in enumerate(zip(item['rows'],scripts)):
                requests.append(q)
                results.append([len(requests),BY_KEY[k].title,g,LABELS[i],int(i==item['start']),n,r['mean'],
                    r['delta'],r['half'],r['personal'],r['q']/n,r['e']/n,r['doubleCast'],r['doubleHit'],
                    r['follow'],r['vaped'],r['vaped']/r['follow'] if r['follow'] else '',r['rate'],
                    r['full'],r['charges'],r['normal'],r['charged'],r['overflow'],item['seed'],item['field']])
            if counts['points']%10==0:
                print('checked',k,g,counts['points'],counts['replayed'],flush=True)
    finally:
        bench.close()
    require(counts['points']>0 and counts['skipped']+counts['points']==len(jobs),'empty study')
    for k,doc in sorted(tables.items()):
        files[f'tables/{k}.json']=encode(doc)
    files['replay.jsonl']=b'\n'.join(requests)+b'\n'
    files['results.csv']=csv_bytes(results)
    files['README.md']=(
        '# 烟绯的第二次 E 对照\n\n'
        '120 秒单体，同一金档固定原案、配装、辅助动作、Q 起手、分段普重和收尾策略。'
        '只调整第二次 E 的分支，沿用原动作组合器根据相应动作时长判断剩余时间的规则。'
        '不插第二次 E 时移除整段，包括该段内的等待和补招。技能冷却、能量和后续动作会随时间自然改变。\n\n'
        '各行只比较同一队同一金，使用新的一组共同种子。'
        '样本均值较高不一定有明确优势。差值的约 95% 半宽按单组配对计算，未校正多重比较。'
        '第二次 E 后的蒸发率以 Q 期间两次 E 都命中且紧随重击命中的次数为分母。'
        '全部重击蒸发率以主动重击可附着的机会数为分母。\n\n'
        'results.csv 与 replay.jsonl 按行号对应。trials 为原始结果，tables 为手机查阅版。'
        '没有独立第二次 E 字段的旧式手法跳过。所有测试都不参与榜单选拔。\n').encode()
    manifest=dict(version=VERSION,source=args.source,engine=cfg['engine'],seedSpace=SEED_SPACE,n=cfg['n'],
                  teams=sorted(tables),counts=counts,files={k:sha256(v).hexdigest() for k,v in files.items()})
    files['manifest.json']=encode(manifest)
    buf=io.BytesIO()
    with ZipFile(buf,'w') as z:
        for name in sorted(files):
            zip_write(z,name,files[name])
    raw=buf.getvalue()
    require(not args.bundle.exists() or args.bundle.read_bytes()==raw,'different archive')
    atomic(args.bundle,raw)
    print('checked',dict(counts),len(raw),digest(args.bundle),flush=True)


def publish(args,header):
    require(args.sha256 and digest(args.bundle)==args.sha256,'different experiment')
    writes={}
    with ZipFile(args.bundle) as z:
        meta=json.loads(z.read('manifest.json'))
        require(meta['engine']==header['engine'] and meta['seedSpace']==SEED_SPACE
                and meta['version']==VERSION and meta['source']==args.source,'wrong report')
        pilot=args.source=='tune'
        require(set(meta['teams'])==({'prism'} if pilot else NICOLE),'partial cohort')
        for k in meta['teams']:
            key=f'tables/{k}.json'
            raw=z.read(key)
            require(sha256(raw).hexdigest()==meta['files'][key],'wrong table')
            d=json.loads(raw)
            require(d['stage']==args.source and d['team']==k and d['version']==VERSION,'bad table')
            dest=args.public/('kirara-120-c1-follow-'+('pilot' if pilot else k)+'.js')
            data=encode([d])
            require(not dest.exists() or dest.read_bytes()==data,'refusing to change published sample')
            writes[dest]=data
    for dest,data in writes.items():
        atomic(dest,data)
        dest.chmod(0o644)
        require(dest.read_bytes()==data,'publication failed')
        print(dest.name,len(data),digest(dest),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--source',choices=('tune','review'),required=True)
    p.add_argument('--bundle',type=Path,required=True)
    for key in ('binary','tune','out','public'):
        p.add_argument('--'+key,type=Path)
    p.add_argument('--teams',default=','.join(sorted(NICOLE)))
    p.add_argument('--gold',type=int)
    p.add_argument('--replay',type=int,default=3)
    p.add_argument('--sha256')
    args=p.parse_args()
    header=load_latest(args.root/'manifest.json')
    require(header['seedSpace']==SEED_SPACE,'unexpected campaign')
    if args.public:
        publish(args,header)
    else:
        require(args.binary and args.out and (args.source=='review' or args.tune),'missing sources')
        archive(args,header)


if __name__=='__main__':
    main()
