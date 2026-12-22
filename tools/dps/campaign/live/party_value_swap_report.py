"""Rebuild all eligible groups, purchase menus, nominations and paired gains."""
import argparse
import csv
from pathlib import Path
from statistics import fmean,median
from zipfile import ZipFile

from ..model import require
from . import party_value_swap as swap
from . import party_value_swap_run as flow
from .export import zip_write
from .party_deep import read
from .party_gap_report import delta
from .party_gear import setup
from .party_kits import kits
from .party_value import take,by_score,digest
from .party_value_policy import checksum
from .party_value_report import panel,quality
from .party_value_roster import prices,layouts,placement,wallet,purchase,Layout
from .party_value_search import wide_pool
from .rules import Plan
from .run import encode

PAIRS=dict(adjust=('same','base'),stay=('paid','same'),change=('free','same'),
           extra=('open','paid'),gain=('open','free'),total=('open','base'))


def receipt(item,c):
    if not item:
        return '原投入'
    kind,k,n=item
    if kind in ('cons','join'):
        return ('新增 ' if kind=='join' else '')+c['characters'][k]['name']+str(n)+'命'
    return ('精炼 ' if kind=='refine' else '')+c['weapons'][k]['name']+'精'+str(n)


def audit_open(data,c,job,owned,g,lead,source,r):
    pool,estimate,offers=swap.propose(data,c,job,owned,g,lead,source)
    ids=list(range(len(offers)))
    require(len(r['values'])==len(swap.RACE) and r['hashes']==[h for p,h in offers]
            and len(set(r['hashes']))==len(offers),'altered auditions')
    for (n,_),values in zip(swap.RACE,r['values']):
        require(len(values)==n and min(values)>0,'partial audition')
        ids=[ids[i] for i in by_score(values)]
    require(r['scores']==[*estimate,max(r['values'][-1])] and
            [Plan.decode(p) for p in r['warm']]==[offers[i][0] for i in ids],
            'altered paid shortlist')
    return dict(scores=r['scores'],stamp=checksum(r))


def audit_final(c,k,owned,g,refs,early,r):
    pool=wide_pool(k,c)
    target={t for b in prices(owned,k,g,c) for t in layouts(owned,k,b,pool)}
    menu=[Layout.decode(x['item']) for x in r['menu']]
    require(len(target)==len(menu) and set(menu)==target and
            all(len(x['results'])>=2 and x['results']==sorted(x['results'],reverse=True)
                and min(x['results'])>0 for x in r['menu']) and
            r['menu']==sorted(r['menu'],key=lambda x:-x['results'][0]),
            'incomplete or altered payment menu')
    require(len(r['trace'])==len(swap.LIMITS) and r['counts']==swap.costs(r['menu'],len(r['final']))
            and r['ref']==early['stamp'],'unmatched selection ledger')
    order=swap.distinct(k,menu,swap.LIMITS[0])
    for stage,n in zip(r['trace'],swap.LIMITS):
        paid=[Layout.decode(x[0]) for x in stage]
        require(set(paid)==set(order[:n]) and len(paid)==len(order[:n]) and
                stage==sorted(stage,key=lambda x:-x[1]) and min(x[1] for x in stage)>0,
                'payment changed between rounds')
        order=paid
    final=[Plan.decode(p) for p,_ in r['final']]
    reference={p for p in refs.get(k,{}).get(g,[]) if placement(pool,p) in target}
    require(reference<=set(final) and len(set(final))==len(final) and
            all(placement(pool,p) in target and digest(pool,p,g) for p in final)
            and r['final']==sorted(r['final'],key=lambda x:-x[1]),'invalid payment or lost incumbent')


def verify_selection(spec,jobs,refs,c,data,root,archive=None):
    def load(folder,ident):
        path=root/folder/(ident+'.gz')
        r=take(path)
        require(r['series']==swap.SERIES and r['key']==ident,'wrong stored trial')
        if archive:
            zip_write(archive,folder+'/'+ident+'.gz',path.read_bytes())
        return r
    screen={}
    groups=spec['groups']
    for ident in flow.screen_ids(spec):
        group,g,k=flow.decode(groups,ident)
        own=group['owned']
        lead=group['lead']
        r=load('screen',ident)
        screen[ident]=audit_open(data,c,jobs[k],own,g,lead,refs[lead][own.cost][0],r)
    nomination=flow.decisions(spec,screen)
    require(nomination==read(root/'gate.json'),'altered nominations')
    locked={}
    for ident in flow.shortlist_ids(nomination):
        group,g,k=flow.decode(groups,ident)
        r=load('deep',ident)
        audit_final(c,k,group['owned'],g,refs,screen[ident],r)
        locked[ident]=r
    sealed=flow.selection(spec,refs,nomination,locked,c)
    require(checksum(sealed)==checksum(read(root/'choices.json')),'changed selection')
    amount=flow.ledger(screen,locked,flow.trials(sealed))
    require(amount==read(root/'ledger.json'),'wrong total')
    return nomination,locked,sealed,amount


def publish_group(i,c,group,seal,summary,root,lines,plans,writer,archive,scripts):
    owned=group['owned']
    scores={}
    simple={}
    for h,t in seal['tasks'].items():
        k,g=t['team'],t['g']
        pool=wide_pool(k,c)
        path=f"tests/{i}-{g}-{k}-{h}.gz"
        test=take(root/path)
        r=test['result']
        require(test['series']==swap.SERIES and test['key']+'.gz'==Path(path).name,'wrong test')
        quality(r,k,pool,g,t['plan'],swap.VERIFY,swap.fixed(owned,'test'))
        action=purchase(owned,wallet(k,t['item']))
        name=receipt(action,c)
        view,cfg=panel(pool,k,r,lines)
        index=len(plans)
        plans.append(dict(key=k,g=g,p=view))
        scores[h]=r
        simple[h]=dict(key=k,g=g,dps=r['dps'],buy=name,kind=action[0] if action else '',index=index)
        zip_write(scripts,f'{index}.txt',cfg)
        zip_write(archive,path,(root/path).read_bytes())
    result=[]
    lo=owned.cost
    sizes=[summary[i+'-'+str(g)]['eligible'] for g in (lo,lo+1)]
    selected=[len(summary[i+'-'+str(g)]['selected']) for g in (lo,lo+1)]
    for k,link in seal['choices'].items():
        acts={m:simple[h] for m,h in link.items()}
        diffs={m:delta(scores[link[a]],scores[link[b]]) for m,(a,b) in PAIRS.items()}
        require(all(acts[m]['key']==k for m in ('base','same','paid')) and
                all(abs(acts[a]['dps']-acts[b]['dps']-diffs[m]['value'])<=1
                    for m,(a,b) in PAIRS.items()),'wrong delta')
        public=dict(key=k,g=lo+1,group=int(i),counts=sizes,selected=selected,
                    acts=acts,diffs=diffs)
        result.append(public)
        writer.writerow([int(i),k,lo+1,*sizes,*selected,
          *[v for m in ('base','same','paid','free','open') for v in
             (acts[m]['key'],acts[m]['buy'],acts[m]['dps'],str(acts[m]['index'])+'.txt')],
          *[v for d in diffs.values() for v in (d['value'],d['half'])],
          swap.fixed(owned,'test'),swap.VERIFY])
    return result


def summarize(rows,g):
    subset=[v for v in rows if v['g']==g]
    change=[v for v in subset if v['counts'][1]>1]
    picked=[v for v in change if v['acts']['open']['key']!=v['key']]
    stat=dict(g=g,n=len(subset),eligible=len(change),swaps=len(picked),
              clear=sum(v['diffs']['extra']['value']>v['diffs']['extra']['half'] for v in picked),
              joined=sum(v['acts']['open']['kind']=='join' for v in change))
    if change:
        stat['means']={m:round(fmean(v['diffs'][m]['value'] for v in change)) for m in PAIRS}
        stat['median']=round(median(v['diffs']['extra']['value'] for v in change))
    return stat


def report(src,search,root,out,web):
    data=kits()
    c=setup(data)
    spec,jobs,refs=flow.design(src,search,data,c)
    require(all(checksum(x)==checksum(read(root/(name+'.json')))
                for name,x in [('design',spec),('sources',refs)]),'altered experiment')
    out.mkdir(parents=True,exist_ok=True)
    web.mkdir(parents=True,exist_ok=True)
    lines={}
    plans=[]
    rows=[]
    with ZipFile(out/'swap-inputs.zip','w') as archive,ZipFile(out/'swap-scripts.zip','w') as scripts, \
         (out/'swap.csv').open('w',encoding='utf-8-sig',newline='') as f:
        for name in ('design','sources','gate','choices','ledger'):
            zip_write(archive,name+'.json',(root/(name+'.json')).read_bytes())
        nomination,locked,sealed,amount=verify_selection(spec,jobs,refs,c,data,root,archive)
        writer=csv.writer(f)
        writer.writerow(['持有组','原队','目标金数','原档可用队','加金可用队','原档复选','加金复选',
          *[title+s for title in ('起点','原队不买','原队加金','自由不买','自由加金') for s in
            ('队伍','购买','DPS','脚本')],
          *[t+s for t in ('原队调整','原队加金','免费换人','加金后换人','允许换人时加金','从起点到加金')
           for s in ('增量','半宽')],'配对种子','复测场次'])
        for i,group in spec['groups'].items():
            rows.extend(publish_group(i,c,group,sealed[i],nomination['batches'],root,
                        lines,plans,writer,archive,scripts))
    stats=dict(series=swap.SERIES,test=swap.VERIFY,groups=len(sealed),
      reachable=len(flow.screen_ids(spec)),selected=len(locked),
      placements=sum(len(q['menu']) for q in locked.values()),count=len(plans),counts=amount,
      metrics=[summarize(rows,g) for g in (4,5)],rows=rows)
    stats['source']=checksum([stats,plans,list(lines)])
    packet=dict(series=swap.SERIES,source=stats['source'],lines=list(lines),plans=plans)
    (web/'kirara-swap-data.js').write_bytes(encode([stats]))
    (web/'kirara-swap-0-data.js').write_bytes(encode([packet]))
    (out/'swap-metrics.json').write_bytes(encode(stats))
    print('metrics',stats['metrics'],flush=True)
    print('done',len(sealed),len(rows),len(plans),amount['total'],flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('src','search','root','out','web'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    report(a.src,a.search,a.root,a.out,a.web)
