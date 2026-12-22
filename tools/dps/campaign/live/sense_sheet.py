"""Read character plus weapon base stats from the same passive observer.

There are no trial scores in this file. Artifact totals are added separately
and checked against every previously observed starting panel. Refinement,
set effects and passives are represented separately, never fabricated as
part of the unconditional weapon secondary.
"""
import argparse
import math
from pathlib import Path

from ..model import MAIN,ROLL,require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_search import file_at
from .engine import SEED_SPACE,stable_seed
from .network import NICOLE
from .perception import profile_run
from .roster import BY_KEY
from .rules import DURATION,Plan,render
from .run import atomic,encode,load_latest

VERSION='party-stats-1'


def sheet_key(actor,weapon,level):
    return f'{actor}/{weapon}/{level}'


def panel(stats,actor,b):
    result=stats[sheet_key(actor,b.weapon,b.level)].copy()
    result['hp']=result.get('hp',0)+4780
    result['atk']=result.get('atk',0)+311
    for name in b.mains:
        result[name]=result.get(name,0)+MAIN[name]
    for name,count in b.rolls:
        result[name]=result.get(name,0)+count*ROLL[name]
    return result


def verify_base(stats,names,p,actors):
    for name,b,row in zip(names,p.members,actors):
        est=panel(stats,name,b)
        actual=row['base']
        for field in set(est)|set(actual):
            require(math.isclose(est.get(field,0),actual.get(field,0),abs_tol=.000001),
                    f'{name} {b.level} {b.weapon} {field} {est.get(field)} vs {actual.get(field)}')


def collect(sensor,profiles,out):
    cfg=load_latest(profiles/'settings.json')
    require(cfg['sensor']==digest(sensor) and cfg['seedSpace']==SEED_SPACE,'observer mismatch')
    catalog=read_catalog()
    panels={}
    scripts=0
    for k in sorted(NICOLE):
        pool=Pool(BY_KEY[k],catalog)
        for level in (90,100):
            p=pool.seed(pool.low if level==90 else pool.high)
            todo=[[w for w in role.weapons if sheet_key(name,w,level) not in panels]
                  for name,role in zip(pool.team.names,pool.roles)]
            for i in range(max(map(len,todo))):
                q=p
                for j,weapons in enumerate(todo):
                    w=weapons[i] if i<len(weapons) else p.members[j].weapon
                    q=q.change(j,weapon=w,refine=1)
                text=render(q,pool.team,DURATION,1)
                text='\n'.join(line for line in text.splitlines()
                               if ' add stats ' not in line and ' add set=' not in line)+'\n'
                sample=profile_run(sensor,text,1,stable_seed(SEED_SPACE,VERSION,k,level,i),pool.team.goal)
                scripts+=1
                for name,b,row in zip(pool.team.names,q.members,sample['profile']['members']):
                    key=sheet_key(name,b.weapon,level)
                    require(name==row['name'] and b.level==level and
                            panels.setdefault(key,row['base'])==row['base'],'unexpected base stat')
    count=0
    for k in sorted(NICOLE):
        pool=Pool(BY_KEY[k],catalog)
        for g in range(pool.low,pool.high+1):
            ref=inflate(file_at(profiles,k,g))
            verify_base(panels,pool.team.names,Plan.decode(ref['plan']),ref['actors'])
            count+=4
    data=dict(version=VERSION,seedSpace=SEED_SPACE,engine=cfg['engine'],sensor=cfg['sensor'],
              panels=panels,count=count)
    require(not out.exists() or load_latest(out)==data,'base table changed')
    atomic(out,encode(data))
    print('base panels',len(panels),'readings',scripts,'verified',count,digest(out),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sensor',type=Path,required=True)
    parser.add_argument('--profiles',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    collect(args.sensor,args.profiles,args.out)
