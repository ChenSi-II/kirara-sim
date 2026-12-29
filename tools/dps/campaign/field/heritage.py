"""Translate a free-C1 Liyue policy into editable, canonical field inputs.

Only integer action IDs and legal character builds can enter the simulator.
Keep the archived GCSL as a reference for equivalence checks, never as code.
"""
from collections import Counter
from functools import lru_cache
from types import SimpleNamespace

from ..live.roster import BY_KEY,TEAMS
from ..live.rotations import support,ORDERS,cast,skill
from ..live.rules import Plan,render as original
from ..live.support_moves import original_labels,EXTRA,first_extra,size
from ..model import require
from .edition import EXPERIMENTS, DRIVERS

ALLIES={name for t in TEAMS if t.names[0] in EXPERIMENTS for name in t.names[1:]}
SPLIT_START=22
SPLITS=tuple(f'prepare{i}' for i in range(1,10))
RECAST={'bennett','xingqiu','yelan','ganyu','shenhe','zhongli','sucrose','faruzan'}


def canonical_block(name,cons,code):
    block=support(name,SimpleNamespace(cons=cons),code,4,'')
    # A conditional visit must remain intact when moving half a support's
    # actions before or after a teammate. Keep the seal check on every line.
    return [' '.join(block)] if name=='anastasya' else block


def supplements(name,moves):
    """Match by executable block, since a label can cover several C6 cases."""
    if name not in ALLIES:
        return
    seen={tuple(lines) for _,lines in moves}
    for cons in (0,1,4,6):
        for code in range(size(name)):
            block=canonical_block(name,cons,code)
            if tuple(block) in seen:
                continue
            seen.add(tuple(block))
            extra=code-first_extra(name)
            if extra<0:
                label=original_labels(name,cons)[code]
            else:
                label=EXTRA[name][extra][0]
                if cons<6:
                    label=(label.replace(' · 余箭','').replace(' · 六命打完破局','')
                           .replace(' 快蓄','').split(' · 附魔')[0].split(' · 六命打')[0])
            require(all(x.count('{')==x.count('}') for x in block),'unsafe support split')
            yield [label,block]


def on_wave(names,slot,mask):
    name=names[slot]
    signal=' || '.join(f'.{n}.status.{n}burst > 0' for n in ('yelan','xingqiu') if n in names)
    if signal and name!='anastasya' and mask & (1<<(slot-1)):
        return [cast(name,'attack',f'.{name}.onfield && ({signal})')]
    return []


def preparation(names,order,chosen,style,mask):
    """Split an ally *before* the driver enters. Preserve actual visit order."""
    visits,front,back=[],[],[]
    mode,pos=divmod(style-SPLIT_START,3)
    for j,i in enumerate(order):
        name=names[i]
        lines=chosen[i][1]
        if j==pos and name!='anastasya':
            if mode==0 and j>0 and len(lines)>1:
                front.append((i,lines[:1]))
                lines=lines[1:]
            elif mode==1 and j<2 and len(lines)>1:
                back.append((i,lines[-1:]))
                lines=lines[:-1]
            elif mode==2 and j<2 and name in RECAST:
                back.append((i,[skill(name,4)]))
        visits.append((i,lines))
    visits=front+visits+back
    body=[]
    for i,lines in visits:
        body.extend(lines)
        body.extend(on_wave(names,i,mask))
    return [i for i,_ in visits],body


@lru_cache(None)
def index_of(k):
    from .moves import combos
    return {m.parameters:i for i,m in enumerate(combos(k))}


def translate(pool,t,p,g):
    """Reorder all references to member indices, including weave-mask bits."""
    names=pool.team.names
    require(t.names[0]==names[0] and set(t.names)==set(names),'mismatched archive roster')
    change={old:names.index(name) for old,name in enumerate(t.names)}
    members=tuple(p.members[t.names.index(n)] for n in names)
    r=p.rotation
    require(len(r) in (6,14),'unrecognized historical rotation')
    order=ORDERS.index(tuple(change[j] for j in ORDERS[r[0]]))
    key=(r[1],t.key) if len(r)==6 else r[6:12]
    if names[0]=='keqing' and 'xianyun' in names and len(key)==6 and (key[1]==4 or key[3]==4):
        key=(*key,'archive')
    move=index_of(names[0])[key]
    split,mask=(0,7 if r[-1] else 0) if len(r)==6 else r[12:14]
    result=[order,move,0,0,0,SPLIT_START-1+split if split else 0,0,0]
    for i,n in enumerate(t.names[1:],1):
        slot=change[i]
        lines=canonical_block(n,p.members[i].cons,r[i+1])
        result[slot+1]=next(j for j,m in enumerate(pool.moves[n]) if list(m[1])==lines)
        if mask & (1<<(i-1)):
            result[7]|=1<<(slot-1)
    new=Plan(members,tuple(result))
    pool.check(new,g)
    return new


def archive(lib,history):
    """Verify the action program of every source point before reuse."""
    from .moves import render
    require(history['archive']=='7.3.50','unexpected source edition')
    result={}
    for key,items in history['plans'].items():
        t=BY_KEY[key]
        pool=lib.party((t.names[0],*sorted(t.names[1:])))
        for value,old in items.items():
            g=int(value)
            p=Plan.decode(old['plan'])
            new=translate(pool,t,p,g)
            prev=original(p,t,120,1)
            curr=render(pool,new,1)
            if t.names[0]=='danica':
                # Her two historical teams used the obsolete 4-particle
                # overrides for Mitya and Valeriy, and an older command
                # charge. Rebuild the input codes with today's blocks.
                # These teams may seed search, never an unchanged-script test.
                require('mitya' in t.names and 'mitya skill[particles=4,particle_delay=100]' in
                        old['reference'],'unexpected historical Danica inputs')
            else:
                require(prev.partition('while 1 {')[2]==old['reference'] and
                        prev.partition('active ')[2].split(';')[0]==old['active'],'old action changed')
            require(curr.partition('active ')[2].split()==prev.partition('active ')[2].split(),
                    f'conversion changed actions for {key} at {g}')
            result[pool.team.key,g]=new
    return result


def extract(root):
    """Extract a score-free, versioned warm start from the previous campaign."""
    from .pool import read
    manifest=read(root/'manifest.json')
    require(manifest['version']=='7.3.50' and manifest['duration']==120,'unrecognized archive')
    plans={}
    axes={}
    for t in TEAMS:
        k=t.names[0]
        if k not in DRIVERS:
            continue
        latest={int(p.name.split('-')[0]):p for p in sorted((root/t.key).glob('*.json.gz'))}
        plans[t.key]={}
        for g,path in sorted(latest.items()):
            row=read(path)
            d=row['detail']
            p=Plan.decode(row['plan'])
            require(g==d['gold'] and tuple(m['name'] for m in d['members'])==t.names,
                    'incorrect historical point')
            require(k=='danica' or original(p,t,120,d['n'])==d['script'],'mismatched archived script')
            r=p.rotation
            axes.setdefault(k,set()).add((r[1],t.key) if len(r)==6 else r[6:12])
            plans[t.key][g]=dict(plan=p,reference=d['script'].partition('while 1 {')[2],
                                 active=d['script'].partition('active ')[2].split(';')[0])
    bank={k:sorted(rows,key=lambda x:(len(x),x)) for k,rows in axes.items()}
    return dict(archive=manifest['version'],plans=plans),bank


if __name__=='__main__':
    import argparse
    from pathlib import Path
    from .pool import save,Library
    from .qixuan_moves import ARCHIVE
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source',type=Path)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--out',required=True,type=Path)
    a=ap.parse_args()
    history,bank=extract(a.source)
    require(all([list(x) for x in rows]==ARCHIVE[k] for k,rows in bank.items()),'different input vocabulary')
    checked=archive(Library(a.catalog),history)
    print('converted',len(checked),Counter(k.split('-')[0] for k,g in checked))
    save(a.out,history)
