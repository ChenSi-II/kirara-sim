"""Automatic cold search beyond the initial ten-team benchmark.

Only an unordered set of Yanfei + Nicole team ids reaches the simulation
process. Promotions read a separate, locked 224-trial ranking. Independent
validation values are never used as training, ranking or resumption inputs.
"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import time

from ..model import require
from .engine import stable_seed
from .party_benchmark import cases
from .party_deep import read, route
from .party_gear import setup
from .party_kits import kits
from .party_net import target
from .party_pilot import init,write,LOCAL
from .party_refine import fingerprint
from .party_scale import run,team_pool,STAGES,WIDTH
from .party_strings import compile_plan,summarize
from .rules import Plan,allocation
from .run import public,encode

VERSION='independent-yanfei-nicole-roster-1'
FILE='kirara-scout-ladder-1.js'
SIZES=(96,24,8)
VERIFY=(512,512,2048)
PER_GEN=1536
PER_LOCK=2368


def initial(source):
    """Recreate the experiment registry from the large census, with no builds."""
    short=read(source/'short-selection.json')
    seen=set(cases())
    ranking=read(source/'ranking.json')
    raw=read(source/'pilot.json')
    for path in sorted((source/'audit').glob('*.json')):
        raw.extend(read(path))
    ranking['pilot']=[t['key'] for t in sorted(raw,key=lambda t:(-target(t),t['key']))]
    require(len(raw)==95284 and all(len(set(keys))==len(raw) for keys in ranking.values()),'bad census')
    train=set(read(source/'frozen.json')['train'])
    def new(k):
        return 'nicole' in k.split('+') and k not in seen
    candidates={k:'原初选' for k in short if new(k)}
    require(len(candidates)==82,'check shortlist')
    order={key:[k for k in seq if new(k)] for key,seq in ranking.items()}
    for label,source_name,n in (('补入网络','net',5),('补入试跑','pilot',5),('补入标签','prior',2)):
        for k in [k for k in order[source_name] if k not in candidates][:n]:
            candidates[k]=label
    spare=sorted(set(order['pilot'])-set(candidates))
    for k in Random(stable_seed(VERSION,'extra')).sample(spare,2):
        candidates[k]='补入随机'
    require(len(candidates)==SIZES[0],'missing experiment id')
    pos={t:{k:i for i,k in enumerate(seq,1)} for t,seq in order.items()}
    return {k:dict(entry=candidates[k],train=k in train,**{s:pos[s][k] for s in pos})
            for k in sorted(candidates)}


def validate_ids(keys,c):
    require(len(set(keys))==len(keys)==SIZES[0] and sorted(keys)==keys,'invalid roster size')
    require(not set(keys).intersection(cases()),'overlap with benchmark')
    for k in keys:
        team=team_pool(k,c).team
        require(len(set(team.names))==4 and 'nicole' in team.names and team.names[0]=='yanfei',
                'invalid Yanfei + Nicole party')


def rank(keys,folder):
    """The callback reads lock files, never the independent measurement files."""
    scores={k:read(folder/(k+'-lock.json'))[-1]['ranking'][0][1] for k in keys}
    return sorted(keys,key=lambda k:(-scores[k],k))


def promote(data,ordered,j):
    require(j in (0,1) and len(ordered)==SIZES[j] and len(set(ordered))==len(ordered),'bad gate')
    quota=SIZES[j+1]
    picked={}
    def add(k,why):
        if len(picked)<quota and k not in picked:
            picked[k]=why
    for k in ordered[:(16,6)[j]]:
        add(k,'本轮前列')
    info={k:route(data,k) for k in ordered}
    if j==0:
        # Keep distinct roles and reactions alongside the leaders.
        for label,accept in (
                ('无合仪',lambda r:not r['rite']),
                ('冰队',lambda r:'融化' in r['paths']),
                ('纯火雷',lambda r:'超载' in r['paths'] and set(r['aura'])<={'pyro','electro'}),
                ('治疗',lambda r:'治疗' in r['sustain'])):
            choice=next((k for k in ordered if k not in picked and accept(info[k])),None)
            if choice:
                add(choice,label)
        remaining=[k for k in ordered if k not in picked]
        for k in Random(stable_seed(VERSION,'control')).sample(remaining,4):
            add(k,'随机保留')
    else:
        # Give one seat to each of two teams carrying an unseen ally, if any.
        for k in ordered:
            known=set().union(*(set(t.split('+')) for t in picked))
            if set(k.split('+'))-known:
                add(k,'新队友')
    for k in ordered:
        add(k,'递补')
    require(len(picked)==quota,'not enough promotions')
    return picked


def test_seed(key,j):
    return stable_seed(VERSION,key,'held',j)


def checkpoint(state,folder,key):
    doc=encode(state)
    temp=folder/(key+'-continue.tmp')
    temp.write_bytes(gzip.compress(doc,compresslevel=1,mtime=0))
    temp.replace(folder/(key+'-continue.gz'))
    return sha256(doc).hexdigest()


def execute(key,root,j,notify):
    gen=STAGES[j]
    folder=root/str(gen)
    pool=team_pool(key,LOCAL.catalog)
    n=VERIFY[j]
    begin=time.monotonic()
    resume=None
    if j:
        prior=root/str(STAGES[j-1])
        text=gzip.decompress((prior/(key+'-continue.gz')).read_bytes())
        require(sha256(text).hexdigest()==(prior/(key+'-digest.txt')).read_text(encoding='ascii'),
                'changed state')
        resume=json.loads(text)
        require(resume['locks']==read(prior/(key+'-lock.json')),'earlier lock changed')
    def step():
        row=read(folder/(key+'-progress.json'))
        notify(key,row['gen'])
    state=run(key,folder,None,step,VERSION,stop=gen,resume=resume)
    info={k:state[k] for k in ('key','version','gen','path','samples','errors','locks')}
    if j+1<len(STAGES):
        h=checkpoint(state,folder,key)
        (folder/(key+'-digest.txt')).write_text(h,encoding='ascii')
        info['stateHash']=h
    lock=state['locks'][-1]
    require(len(lock['picks'])==2,'missing alternative')
    s=test_seed(key,j)
    rows=[]
    for p in lock['picks']:
        cfg=compile_plan(pool,p,n)
        raw=LOCAL.bench.run(cfg,n,s,'vaporize',True)
        r=summarize(pool,p,raw,s)
        r.update(values=raw['values'],digest=fingerprint(pool,p))
        rows.append(r)
    require(rows[0]['cost']!=rows[1]['cost'],'collapsed allocation')
    info.update(rows=rows,validation=n*len(rows),seconds=round(time.monotonic()-begin,3))
    write(folder/(key+'.json'),info)
    print('confirmed',gen,key,[r['dps'] for r in rows],info['seconds'],flush=True)
    return info


def counts(j):
    g=STAGES[j]-(STAGES[j-1] if j else 0)
    return PER_GEN*g+PER_LOCK+VERIFY[j]*2


def setting(keys):
    return dict(version=VERSION,keys=keys,sizes=list(SIZES),stages=list(STAGES),verify=list(VERIFY),
                width=WIDTH,total=sum(counts(j)*size for j,size in enumerate(SIZES)))


def main(keys,root,folder):
    data=kits()
    c=setup(data)
    validate_ids(keys,c)
    root.mkdir(exist_ok=True)
    meta=setting(keys)
    dest=folder/FILE if folder else None
    if dest and dest.exists():
        require(read(dest)[0]['series']==VERSION,'unrelated public file')
    if (root/'settings.json').exists():
        require(read(root/'settings.json')==meta,'wrong experiment')
    else:
        write(root/'settings.json',meta)
    print('experiment',SIZES,meta['total'],flush=True)
    init(c,Path('../dpsbench120'))
    notes=[]
    at=0
    def notify(k,gen):
        if not dest:
            return
        value=dict(at=int(time.time()),series=VERSION,stage=j,gen=gen,team=k,
                   steps=notes,done=at,total=sum(SIZES))
        public(dest,value)
        dest.chmod(0o644)
    try:
        stage={k:'新队' for k in keys}
        for j,gen in enumerate(STAGES):
            path=root/str(gen)
            path.mkdir(exist_ok=True)
            if (path/'ids.json').exists():
                require(stage==read(path/'ids.json'),'changed gate')
            else:
                write(path/'ids.json',stage)
            notes.append([])
            for k,reason in stage.items():
                name=path/(k+'.json')
                if not name.exists():
                    notify(k,STAGES[j-1] if j else 0)
                    row=execute(k,root,j,notify)
                else:
                    row=read(name)
                require((row['version'],row['key'],row['gen'])==(VERSION,k,gen),'unexpected result')
                notes[j].append(dict(key=k,why=reason,dps=row['rows'][0]['dps']))
                at+=1
                notify('',gen)
            order=rank(stage,path)
            print('gate',gen,len(stage),order[:4],flush=True)
            if j+1<len(STAGES):
                stage=promote(data,order,j)
        require(at==sum(SIZES),'missing results')
        print('done',at,flush=True)
    finally:
        LOCAL.bench.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('keys',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    main(read(a.keys),a.out,a.public)
