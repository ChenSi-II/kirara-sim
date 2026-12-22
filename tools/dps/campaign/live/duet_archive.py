"""Offline ledger for independent action-selection and depth experiments.

The archive can be rebuilt without rerunning the expensive optimization.
Scoring and lock hashes come from the simulator, not the network. Outputs
contain plain benchmark requests, aligned individual outcomes and weights.
"""
import argparse
from collections import Counter
from hashlib import sha256
import io
import json
from math import isfinite, sqrt
from pathlib import Path
from statistics import fmean, stdev
from zipfile import ZipFile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import metrics
from .discover import digest, inflate
from .duet_curve import seeds_for
from .duet_duel import check as check_group, compare, load_inputs, rng_at
from .duet_net import Network
from .duet_publish import check
from .duet_search import file_at
from .engine import Bench, SEED_SPACE
from .export import csv_bytes, zip_write
from .network import NICOLE
from .ranker import fingerprint
from .roster import BY_KEY
from .rules import Plan, render, validate
from .run import atomic, encode, load_latest

N=256
LABELS=('第三轮原案','网络','随机','进化')
VERSION='duet-ledger-1'


def section_args(p):
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--teams',default=','.join(sorted(NICOLE)))
    p.add_argument('--verify',action='store_true')
    p.add_argument('--prefix',type=int,default=0)
    for option in ('root','corpus','models','duel','curve','network-report','depth-report'):
        p.add_argument('--'+option,type=Path)


def matched(ref,values):
    diffs=[a-b for a,b in zip(values,ref)]
    return [round(fmean(diffs),3),round(stdev(diffs)*1.96/sqrt(N),3),
            round(fmean(values)/fmean(ref)-1,8)]


def describe(metadata):
    return f"""# 烟绯 × 尼可的训练与搜索深度实验

{metadata['budgets']} 个留出金档，{metadata['groups']} 组固定配装。每个锁定方案使用 256 个新种子，120 秒单目标，每隔 6 秒一颗 2 能量无色微粒。

- `models.csv` 是训练规模与留出数据校验。准确率只看初测差距超过 1% 的手法对，每组只有两场初测。它不衡量最终 DPS 提升。
- `scores.csv` 的第一种实验固定第三轮配装，记录原手法、网络、随机和进化四组。三种选招器各试 96 条，每条 2 场，前 3 条各跑 32 场。网络和随机共用 4,096 条新手法，进化搜索跑 8 代。配装编号在同队同金下有效。
- 若含深度实验，第二种实验在联合搜索的五个位置截断并重新选拔。各晋级 40 案，每案 12 场，前 6 名每案 48 场。联合搜索可改变装备。只在同一实验、同队、同金、同配装组内按行号对齐种子。
- 变化为相对该组第三轮原案的差值，半宽为配对差的样本标准差乘以 1.96 再除以 16。比例列用小数，未校正多重比较。这里的独立测试不参与正式排名。
- `models/` 含双网络 NPZ 权重和输入词表。使用项目的 duet_net.Network，读取权重时禁用 pickle。命座、等级与武器影响同一配装内的动作排序，禁止跨配装用模型分数决定胜负。
- `replay.jsonl` 按行发送给对应摘要的 dpsbench，`results.jsonl` 按同行顺序给出来源、计划和每场 DPS。模型权重、脚本与数据文件均列出 SHA-256。
- `studies/` 存放看板对照数据，`manifest.json` 记录口径和引擎版本。使用同版项目的 duet_archive --verify，指定 --binary 和 --bundle 即可逐场核对。若只验证前几场，额外指定 --prefix 3。
"""


def build(args,keys):
    campaign=load_latest(args.root/'manifest.json')
    require(digest(args.binary)==campaign['engine'],'wrong engine')
    catalog=read_catalog()
    net,=load_latest(args.network_report)
    expected=check(net,campaign,keys,'duet')
    curves={}
    if args.depth_report:
        curve,=load_latest(args.depth_report)
        require(args.curve and keys==NICOLE and expected==check(curve,campaign,keys,'curve'),
                'different held-out set')
        curves={(p['team'],p['gold']):p for p in curve['points']}
    files={'studies/duet.json':encode(net)}
    if curves:
        files['studies/curve.json']=encode(curve)
    models=[['队伍','训练金档','留出金档','训练脚本','留出脚本','比较对数','排序正确','正确率',
             '副本数','每副本轮数','训练数据 SHA-256','权重 SHA-256']]
    scores=[['实验','队伍','金数','配装组','手法来源或候选数','场数','种子','队伍 DPS','均值半宽',
             '相对原案差值','配对半宽','相对变化','烟绯 DPS','Q 次数','Q 内两次 E 命中',
             '第二次 E 后重击','其中蒸发','满印重击','重击总数','脚本 SHA-256']]
    requests,results=[],[]
    checksums={}
    for k in sorted(keys):
        pool=Pool(BY_KEY[k],catalog)
        t=net['teams'][k]
        model=Network(pool,args.models).meta
        require(model['input']==fingerprint(args.corpus,k,range(pool.low,pool.high+1)) and
                model['sha256']==t['model'] and model['trained']==t['trained'],'model mismatch')
        for ext in ('.json','.npz'):
            files['models/'+k+ext]=(args.models/(k+ext)).read_bytes()
        m=model['metrics']
        models.append([pool.team.title,'、'.join(map(str,model['trainGold'])),
                       '、'.join(map(str,model['heldGold'])),model['trained'],model['held'],
                       m['comparisons'],m['correct'],m['accuracy'],model['replicas'],model['epochs'],
                       model['input'],model['sha256']])
        for g in expected[k]:
            def group(kind,j,labels,locked,plans,seed,averages):
                require(len(locked)==len(labels)==len(plans)==len(averages),'partial test')
                for pos,(label,r,p,avg) in enumerate(zip(labels,locked,plans,averages)):
                    validate(p,pool.team,catalog,g)
                    nums=r['values']
                    require(len(nums)==N and all(isfinite(x) and x>0 for x in nums) and
                            abs(fmean(nums)-avg)<.001, 'bad DPS')
                    script=render(p,pool.team,120,N)
                    h=sha256(script.encode()).hexdigest()
                    require(h==r.get('script',h),'changed replay')
                    ident=[kind,k,g,j,pos]
                    requests.append(encode(dict(config=script,n=N,seed=seed,goal=pool.team.goal,detail=True)))
                    results.append(encode(dict(id=ident,plan=p,seed=seed,values=nums,script=h,metrics=r['metrics'])))
                    stats=r['metrics']
                    scores.append([kind,pool.team.title,g,j,label,N,seed,avg,round(stdev(nums)*1.96/sqrt(N),3),
                        *matched(locked[0]['values'],nums),stats['personal'],stats['q'],stats['doubleHit'],
                        stats['follow'],stats['vaped'],stats['full'],stats['charges'],h])

            base=load_inputs(args.root,pool,g)
            source=inflate(file_at(args.duel,k,g))
            rows=[r for r in t['groups'] if r['gold']==g]
            require(source['model']==model['sha256'] and len(rows)==len(source['groups'])==min(3,len(base)),
                    'missing experimental group')
            for j,(row,trial) in enumerate(zip(rows,source['groups'])):
                values=check_group(pool,g,j,base[j],trial)
                require(row['j']==j and row['pairs']==compare(values) and
                        row['stats']==[x['metrics'] for x in trial['locked']], 'control record changed')
                plans=[Plan(base[j].members,tuple(r['rotation'])) for r in trial['locked']]
                group('手法',j+1,LABELS,trial['locked'],plans,rng_at(pool,g,j,'locked'),row['scores'])
            if curves:
                item=curves[k,g]
                row=inflate(file_at(args.curve,k,g))
                seed=seeds_for(pool,g)
                require(seed==row['seeds'] and row['team']==k and row['gold']==g,'wrong curve')
                plans=[Plan.decode(r['plan']) for r in row['locked']]
                require(plans[0]==base[0],'curve baseline changed')
                group('深度',1,['第三轮原案',*curve['counts']],row['locked'],plans,seed['verify'],item['scores'])
        print('archived',k,len(expected[k]),len(results),flush=True)
    files.update({'models.csv':csv_bytes(models),'scores.csv':csv_bytes(scores),
                  'replay.jsonl':b'\n'.join(requests)+b'\n',
                  'results.jsonl':b'\n'.join(results)+b'\n'})
    metadata=dict(version=VERSION,teams=sorted(keys),engine=campaign['engine'],seedSpace=SEED_SPACE,
                  groups=net['counts']['groups'],budgets=net['counts']['budgets'],n=N,curves=len(curves),
                  scripts=len(results),samples=len(results)*N,sha256=checksums)
    files['README.md']=describe(metadata).encode()
    checksums.update({n:sha256(raw).hexdigest() for n,raw in files.items()})
    files['manifest.json']=encode(metadata)
    buf=io.BytesIO()
    with ZipFile(buf,'w') as z:
        for name in sorted(files):
            zip_write(z,name,files[name])
    raw=buf.getvalue()
    require(not args.bundle.exists() or args.bundle.read_bytes()==raw,'avoid overwriting a different release')
    atomic(args.bundle,raw)
    print('archive',len(requests),metadata['samples'],len(raw),digest(args.bundle),flush=True)


def verify(args,keys):
    catalog=read_catalog()
    bench=Bench(args.binary)
    done=Counter()
    try:
        with ZipFile(args.bundle) as z:
            meta=json.loads(z.read('manifest.json'))
            require(meta['version']==VERSION and digest(args.binary)==meta['engine'] and
                    meta['seedSpace']==SEED_SPACE and meta['n']==N and set(meta['teams'])<=NICOLE and
                    len(z.namelist())==len(meta['sha256'])+1,'unsupported experiment')
            for k,h in meta['sha256'].items():
                require(sha256(z.read(k)).hexdigest()==h,'corrupt '+k)
            requests=z.read('replay.jsonl').splitlines()
            results=z.read('results.jsonl').splitlines()
        require(len(requests)==len(results)==meta['scripts']==meta['groups']*4+meta['curves']*6
                and len(results)*N==meta['samples'], 'wrong ledger size')
        seen=set()
        for request,row in zip(requests,results):
            data=json.loads(row)
            q=json.loads(request)
            kind,k,g,j,pos=data['id']
            require(k in meta['teams'] and kind in ('手法','深度') and 0<=pos<(4 if kind=='手法' else 6)
                    and tuple(data['id']) not in seen,'unrecognized request')
            seen.add(tuple(data['id']))
            if k not in keys:
                continue
            team=BY_KEY[k]
            p=Plan.decode(data['plan'])
            validate(p,team,catalog,g)
            seed=(rng_at(Pool(team,catalog),g,j-1,'locked') if kind=='手法'
                  else seeds_for(Pool(team,catalog),g)['verify'])
            script=render(p,team,120,N)
            require(data['script']==sha256(script.encode()).hexdigest() and seed==data['seed']
                    and len(data['values'])==N and q==dict(config=script,n=N,seed=seed,goal=team.goal,detail=True),
                    'wrong request')
            n=args.prefix or N
            back=bench.run(render(p,team,120,n),n,seed,team.goal,True)
            require(len(back['values'])==n and back['trace']['particleCount']==19*n and
                    all(abs(x-y)<1e-5 for x,y in zip(data['values'],back['values'])),'sample mismatch')
            if n==N:
                require(metrics(back)==data['metrics'],'trace mismatch')
            done[k]+=n
            if sum(done.values())%(n*50)==0:
                print('checked',k,g,sum(done.values())//n,flush=True)
        require(set(done)==set(meta['teams'])&keys and done,'missing replay target')
    finally:
        bench.close()
    print('verified',dict(done),sum(done.values()),digest(args.bundle))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    section_args(p)
    args=p.parse_args()
    keys=set(args.teams.split(','))
    require(keys and keys<=NICOLE and 0<=args.prefix<=N,'bad experiment')
    if args.verify:
        verify(args,keys)
    else:
        require(not args.prefix and args.network_report and args.duel and args.models
                and args.root and args.corpus,'missing simulation inputs')
        build(args,keys)


if __name__=='__main__':
    main()
