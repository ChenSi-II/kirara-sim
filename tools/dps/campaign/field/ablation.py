"""Compare the current four-gold scripts to one older module at a time.

The modified binaries are diagnostic counterfactuals, not historical builds.
Keep the other modules current and do not add up differences with interactions.
"""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from pathlib import Path
from statistics import median

from ..live.bench import Bench
from ..model import require
from .batch import digest,location
from .edition import LIYUE,NAMES,PREFIX
from .pool import read,save
from .publish import public_id
from .release import payload
from .report import write_csv,url
from .revisions import OVERLAY,measure,decision,public,check_parent


KIT=('chongyun','ganyu','hutao','keqing','pingmo','qingping','shenhe','xiao','yanfei','zhongli')
TITLES={**{k:NAMES[k] for k in KIT},'jiegui':'金滕之镗','rite':'启玄归属与组队条件'}


def possible(members):
    names=[r['name'] for r in members]
    for name in names:
        if name in KIT:
            yield name,[name]
    equipped=[r['name'] for r in members if r['weapon']=='jiegui']
    if equipped:
        yield 'jiegui',equipped
    # The old party logic accepted a sole dual-polarity member and did
    # not assign Chongyun or Shenhe a polarity. Other teams are invariant.
    active=set(names).intersection(LIYUE)
    if active.intersection(('shenhe','chongyun')) or active in ({'zhongli'},{'pingmo'}):
        yield 'rite',[]


def check_detail(doc,rows,n):
    targets=list(possible(doc['members']))
    require([(r['module'],r['owners']) for r in rows]==targets,'wrong module list')
    for row in rows:
        check_parent(row,doc)
        require(row['n']==n and row['label']==TITLES[row['module']],'incorrect module metadata')
        if row['unavailable']:
            require('subject' not in row,'unexpected failed script score')
            continue
        require(('subject' in row)==bool(row['owners']),'missing component output')
        if row['owners']:
            sub=row['subject']
            require(sub['half']>=0 and sub['mean']>=0 and isfinite(sub['delta']),'invalid member effect')
            if row['owners']==[doc['members'][0]['name']]:
                require(sub==row['own'],'different driver estimate')


def derive(row,tag,owners):
    data=dict(public(row),module=tag,label=TITLES[tag],owners=owners)
    if 'subject' in row:
        data['subject']=row['subject']
    return data


def scan(a):
    document=a.controls/'ablation.json'
    info=read(document)
    meta=read(a.source/'manifest.json')
    require(2<=a.n<=10000 and 1<=a.workers<=6,'bad module experiment size')
    require(meta['source']==digest(a.lock) and meta['engine']==info['engine'] and
            info['overlay']==a.overlay and set(info['controls'])==set(TITLES),
            'different matched release or lock')
    spec=dict(controls=digest(document),verification=meta,n=a.n)
    guard=a.cache/'experiment.json'
    require(not guard.exists() or read(guard)==spec,'module cache mismatch')
    save(guard,spec)
    queue=defaultdict(list)
    names={}
    for job in read(a.lock)['jobs']:
        if job['gold']!=4:
            continue
        key=job['key']
        d=read(location(a.source,key,4))['detail']
        require(d and d['team']==key and d['n']>=a.n,'missing primary for '+key)
        names[key]=[(tag,owners) for tag,owners in possible(d['members'])]
        for tag,owners in names[key]:
            queue[tag].append((key,owners))
    def run(tag):
        control=info['controls'][tag]
        exe=a.controls/control['binary']
        require(exe.name in (tag,tag+'.exe') and exe.parent==a.controls and digest(exe)==control['sha256'],
                'unexpected control '+tag)
        bench=Bench(exe)
        try:
            for i,(key,owners) in enumerate(queue[tag],1):
                path=location(a.cache/tag,key,4)
                if path.exists():
                    continue
                response=read(location(a.source,key,4))
                team=dict(id=public_id(key),names=[m['name'] for m in response['detail']['members']])
                save(path,measure(bench,team,response,a.n,subjects=owners))
                if i%75==0:
                    print(tag,i,len(queue[tag]),flush=True)
            print('tested',tag,len(queue[tag]),flush=True)
        finally:
            bench.close()
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(run,sorted(queue,key=lambda t:-len(queue[t]))))
    rows={}
    counters=Counter()
    for key,tests in names.items():
        d=read(location(a.source,key,4))['detail']
        d['team']=public_id(key)
        rows[key]=[derive(read(location(a.cache/tag,key,4)),tag,owners) for tag,owners in tests]
        check_detail(d,rows[key],a.n)
        counters.update(decision(r) for r in rows[key])
    save(a.cache/'four.json.gz',dict(engine=info['engine'],lock=meta['source'],controls=info,
                                    rows=rows,n=a.n,counts=counters))
    print('finished',len(rows),'teams',sum(counters.values()),dict(counters))


def report(directory,manifest,out,data):
    seal=read(manifest)
    require(data['engine']==seal['engine'] and data['lock']==seal['lock'],'wrong module report')
    def get(stem):
        f=directory/(PREFIX+stem+'.js')
        require(digest(f)==seal['files'][f.name],'different release')
        return payload(f)
    idx=get('index')
    require(not idx['meta']['demo'] and idx['meta']['ablation']['counts']==data['counts'],
            'report needs the final edition')
    save(out/'module-sources.json',data['controls'])
    rows=[]
    stats=defaultdict(list)
    for t in idx['teams']:
        key=t['names'][0]+'-'+t['id'][1:]
        d=get(t['id']+'-4')
        require(d['ablation']==data['rows'][key],'website differs from controls')
        check_detail(d,d['ablation'],data['n'])
        for r in d['ablation']:
            w=r['module']
            stats[w].append(r)
            def name(k):
                return NAMES.get(k,idx['catalog']['characters'][k]['name'])
            def effect(field):
                return [r.get(field,{}).get(k,'') for k in ('delta','half')]
            rows.append([name(t['names'][0]),t['id'],' / '.join(map(name,t['names'])),r['label'],
                         ' / '.join(map(name,r['owners'])),decision(r),r.get('old',''),r['mean'],
                         r.get('change',''),*effect('delta'),*effect('own'),*effect('subject'),
                         '' if r['unavailable'] else '是' if r['qualified'] else '否',
                         r['n'],r['seed'],r['id'],url(t['id'],4)])
    require(len(rows)==sum(data['counts'].values()),'wrong row total')
    write_csv(out/'modules.csv',['主C','队伍ID','队伍','仅回退项','影响对象','团队判定','回退团队DPS',
             '当前团队DPS','团队变化%','团队差值','团队差95%半宽','站场者差值','站场者差95%半宽',
             '影响对象差值','影响对象差95%半宽','回退后站场达标','计划场数','起始种子','脚本指纹','当前主案'],rows)
    lines=['# 哪些调整影响当前的 4 金配队','',
           '[逐队对照](modules.csv) · [同一队伍整体回退](revisions.md) · '
           '[各组替换文件与引擎指纹](module-sources.json)','',
           f'每套新版 4 金团队主案固定配装与动作脚本，沿用复测前 {data["n"]} 场种子，'
           '每次只把表中的一项换回 7.3.50 对应代码。差值等于完整新版减单项回退。'
           '这是为了区分角色自身、队友和组队条件的影响，单项回退不代表实际发布过的版本。'
           '独立于搜索和排行，模拟次数单列。','',
           '| 回退项 | 可比 / 测试 | 提高 | 降低 | 逐场相同 | 区间含零 | 团队变化中位数 | 该角色或持有者伤害变化中位数 |',
           '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for w,label in TITLES.items():
        if not stats[w]:
            continue
        valid=[r for r in stats[w] if not r['unavailable']]
        decisions=Counter(decision(r) for r in valid)
        self_change=[r['subject']['delta'] for r in valid if r['owners']]
        summary=[label,f'{len(valid)} / {len(stats[w])}',*[str(decisions[x]) for x in ('提高','降低','逐场相同','区间含零')],
                 f'{median(r["change"] for r in valid):+.2f}%' if valid else '—',
                 f'{median(self_change):+,.0f}' if self_change else '—']
        lines.append('| '+' | '.join(summary)+' |')
    lines+=['','只有进队的角色和实际使用的金滕之镗会触发相应对照。武器列汇总所有持有者。'
            '申鹤和重云按新版启玄身份回退各自技能。另一次只回退两人的启玄身份和小合仪组队判定，'
            '包含只有一名双特性角色的阵容。魈的控制同时回退其专用的敌人入场事件，胡桃的控制使用旧版蝶影计数表。','',
            '区间使用逐场差的约 95% 半宽，未校正多重比较。旧版动作无法运行的样本不记零，'
            '只统计两边能执行的对照，回退后站场资格另列。组队与配装是在新版选出的，实际出手可能随机制改变。'
            '各项可能互相影响，单项差值不能直接相加，跨项队伍也不同。','']
    (out/'modules.md').write_text('\n'.join(lines),encoding='utf8')
    print('checked',len(rows),'single-module cases')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    test=sub.add_parser('scan')
    for name in ('controls','source','lock','cache'):
        test.add_argument('--'+name,type=Path,required=True)
    test.add_argument('--n',type=int,default=96)
    test.add_argument('--workers',type=int,default=2)
    test.add_argument('--overlay',default=OVERLAY)
    emit=sub.add_parser('report')
    for name in ('manifest','directory','out','data'):
        emit.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    if args.action=='scan':
        scan(args)
    else:
        report(args.directory,args.manifest,args.out,read(args.data))
