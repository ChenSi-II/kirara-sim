"""Investment, activity gates and persistence shared by screening and final races."""
from hashlib import sha256
from pathlib import Path
import gzip
import json
import os

from ..live.builds import Pool
from ..live.roster import Team, Role
from ..live.rules import Plan, limited, validate_build
from ..model import load, require
from .moves import combos, LAYOUT, ordered, support_choices
from .edition import DRIVERS,VERSION,attacks,driver_test,QIXUAN



def read(path):
    path=Path(path)
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf8') as f:
            return json.load(f)
    return load(path)


def save(path, obj):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    data=json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if path.suffix=='.gz':
        data=gzip.compress(data,compresslevel=3,mtime=0)
    tmp=path.with_name(path.name+'.tmp-'+str(os.getpid()))
    tmp.write_bytes(data)
    os.replace(tmp,path)


class Library:
    def __init__(self,path):
        doc=read(path)
        self.catalog=doc['catalog']
        self.chars=self.catalog['characters']
        self.keys=sorted(self.chars)
        self.free={k for k in self.keys if not limited(k,self.catalog)}
        self.moves={k:support_choices(k,moves) for k,moves in doc['moves'].items()}
        self.roles={k:Role(*map(tuple,row[:3]),row[3]) for k,row in doc['roles'].items()}
        # Keep the cheap discovery priors at the front. Any catalogued
        # four/five-star weapon of the right type can replace them later.
        self.priors=self.roles.copy()
        for k,r in self.priors.items():
            other=tuple(w for w,v in self.catalog['weapons'].items()
                        if v['type']==self.chars[k]['type'] and w not in r.weapons)
            self.roles[k]=r._replace(weapons=r.weapons+other)
        self.templates={}

    def party(self,names):
        k,*allies=names
        require(k in DRIVERS and len(set(names))==4 and allies==sorted(allies),'noncanonical roster')
        key=k+'-'+sha256(','.join(names).encode()).hexdigest()[:10]
        role=[self.roles[n] for n in names]
        if QIXUAN:
            from .qixuan_moves import field_gear
            role[0]=field_gear(k,role[0])
        timing=31 if k in ('mitya','sandrone') else 7 if k=='anastasya' else 1
        if QIXUAN and {'yelan','xingqiu'}.intersection(names):
            timing=8
        dims=(6,len(combos(k)),*(len(self.moves[n]) for n in allies),len(LAYOUT),121,timing)
        return FieldPool(Team(key,'',tuple(names),'','',''),self,role,dims)


class FieldPool(Pool):
    def __init__(self,team,lib,roles,dims):
        super().__init__(team,lib.catalog,roles=roles,dims=dims)
        self.lib=lib
        self.moves=lib.moves
        self.initial=(ordered(team.names,lib.chars),0,0,0,0,0,0,0)

    def gear(self,i,gold,weapon,aset,code=None,bias=0):
        name=self.team.names[i]
        cache=self.lib.templates
        # Liyue drivers can appear as supports on the very next job. Their
        # recommended mains and roll priorities need not match in both roles.
        role=self.roles[i]
        key=(name,role.mains,role.stats,'qingping' in self.team.names,gold>=12,weapon,aset,code,bias)
        if key not in cache:
            cache[key]=super().gear(i,gold,weapon,aset,code,bias)
        return cache[key]

    def seed(self,gold,rng=None):
        p=super().seed(gold,rng)
        return Plan(p.members,self.initial)

    def preset(self,gold,scheme='carry',rng=None):
        require(self.low<=gold<=self.high,'outside price range')
        p=self.seed(self.low)
        axes=[i for i,flag in enumerate(self.chars) if flag]+list(range(4,8))
        # Spend in several different valid orders, without ranking any allies.
        if scheme=='even':
            return self.seed(gold)
        if scheme=='random':
            return self.seed(gold,rng)
        if scheme=='weapon':
            axes=[4,*[a for a in axes if a!=4]]
        if scheme=='allies':
            axes=[a for a in axes if a!=0]+[0]
        extra=gold-self.low
        for a in axes:
            if not extra:
                break
            if a<4:
                delta=min(extra,6-p.members[a].cons)
                p=p.change(a,cons=p.members[a].cons+delta)
            else:
                delta=min(extra,5)
                p=self.switch_weapon(p,gold,a-4,self.paid[a-4][0],delta)
            extra-=delta
        return self.tier(p,gold)

    def check(self,p,gold):
        validate_build(p,self.team,self.catalog,gold)
        require(len(p.rotation)==len(self.dims) and all(type(v) is int and 0<=v<limit
                for v,limit in zip(p.rotation,self.dims)),'action index out of bounds')
        for i,m in enumerate(p.members):
            # Specialist gear tables prioritise the cheap passes. The later
            # equipment pass reopens the whole catalogue, including sets.
            require(m.weapon in self.roles[i].weapons and m.artifact in self.catalog['sets'],
                    'gear outside pool')


def valid_performance(row, *, strict=True, seconds=120):
    people=row['members']
    n=row['n']
    carry=people[0]
    require(seconds in (120,180),'unsupported activity window')
    if sum(x['fieldFrames'] for x in people)!=n*seconds*60:
        raise ValueError('activity does not cover the simulated duration')
    if min(x['skills']+x['bursts'] for x in people)<2*n:
        return False
    if attacks(carry)<4*n or carry['fieldFrames']<.27*(seconds*60)*n:
        return False
    if any(x['fieldFrames']>=carry['fieldFrames'] for x in people[1:]):
        return False
    return not strict or driver_test(people)


def inspect(row):
    return dict(mean=round(row['mean'],2),personal=round(row['members'][0]['damage']/row['n']/120,2),
                field=round(row['members'][0]['fieldFrames']/row['n']/60,2),
                skills=[round(m['skills']/row['n'],2) for m in row['members']],
                bursts=[round(m['bursts']/row['n'],2) for m in row['members']],
                normal=round(row['members'][0]['normals']/row['n'],2),
                charge=round(row['members'][0]['charges']/row['n'],2),
                valid=valid_performance(row,strict=False),strict=valid_performance(row))
