"""Predict the consequences of changing a build before spending a trial.

A reference and a proposed build have the same schema. The static-only
control sees the exact same character, party, weapon, set and sheet.
The context branch reads only the *parent* rotation's measurements. No
candidate damage, holdout label, gold or hand-assigned role is an input.
"""
from functools import lru_cache
import math

from ..model import ROLL,require
from .network import NICOLE
from .perception import STATS,ELEMENT_STEP
from .perception_features import KINDS
from .roster import BY_KEY,get_role
from .sense_sheet import panel,verify_base

SCALES=(1.5,600,1,2,1.5,1,2,1)
STEPS=tuple(ROLL[x] for x in STATS)+(ELEMENT_STEP,)


@lru_cache(1)
def vocab():
    people,weapons,sets=set(),set(),set()
    for k in NICOLE:
        for i,name in enumerate(BY_KEY[k].names):
            role=get_role(BY_KEY[k],i)
            people.add(name)
            weapons.update(role.weapons)
            sets.update(role.sets)
    return tuple(tuple(sorted(row)) for row in (people,weapons,sets))


def hot(keys,val):
    require(val in keys,'outside supported vocabulary')
    return [int(key==val) for key in keys]


def clamp(x,a=-1.,b=1.):
    return min(b,max(a,x))


def totals(row,axes):
    return [row.get(k,0.) for k in axes]


def expected_weight(row,delta_cr,delta_cd):
    """Approximate crit discontinuities by source, including different seals.

    These summaries condition on the same hit events. Proc changes require
    actual simulation. The action stream can change even at unchanged Q count.
    """
    share,change,excess,charged=0.,0.,0.,0.
    for h in row['sources']:
        if not h['critShare'] or not row['total']['dps']:
            continue
        weight=h['dps']*h['critShare']/row['total']['dps']
        old=clamp(h['cr']-h['over'],0.,1.)
        # Estimate two subgroups inside the source. Capped counts are
        # hit-weighted, while rate and overflow are damage-weighted.
        # Constrain the proxy fraction to reproduce the observed mean at
        # a zero change, even when both subgroups occur on the same hit tag.
        cap=min(old,h['capped']/h['hits'])
        lower=(old-cap)/(1.-cap) if cap<1. else 0.
        upper=1.+h['over']/cap if cap else 1.
        low,high=lower+delta_cr,upper+delta_cr
        new=(1.-cap)*clamp(low,0.,1.)+cap*clamp(high,0.,1.)
        rel=(1+new*max(0,h['cd']+delta_cd))/(1+old*h['cd'])-1
        change+=weight*rel
        excess+=weight*((1.-cap)*max(0,low-1.)+cap*max(0,high-1.))
        share+=weight*((1.-cap)*(low>=1.)+cap*(high>=1.))
        if h['kind']=='charged':
            charged+=weight*rel
    return [share,excess,change,charged,change*row['share'],charged*row['share']]


def response(record,i,axes):
    rows={(v['group'],v['stat']):v for v in record['probes'] if v['slot']==i}
    out,slopes=[],[]
    for stat,step in zip(axes,STEPS):
        v=rows['increment',stat]
        require(math.isclose(step,v['step']),'mismatched stat increment')
        own=v['effects'][i]
        peer=sum(v['effects'])-own
        spread=v['spread']
        # Shrink unstable estimates towards zero, preserving raw channels.
        reliability=abs(own+peer)/(abs(own+peer)+spread+.0001)
        out.extend([clamp(own*35),clamp(peer*35),clamp(spread*35),reliability,
                    clamp(v['bursts'][i]),clamp(sum(v['bursts'])-v['bursts'][i])])
        slopes.append((own*reliability,peer*reliability))
    for stat in ('atk%','hp%','er'):
        v=rows.get(('remove',stat))
        if v:
            own=v['effects'][i]
            out.extend([1,clamp(-v['step']/2),clamp(own*5),clamp((sum(v['effects'])-own)*5),
                        clamp(v['bursts'][i]/3),clamp((sum(v['bursts'])-v['bursts'][i])/3)])
        else:
            out.extend([0]*6)
    return out,slopes


def static_features(b,axes,sheet):
    _,weapons,sets=vocab()
    rolls=dict(b.rolls)
    return [*hot(weapons,b.weapon),*hot(sets,b.artifact),
            *[int(b.cons>=c) for c in range(1,7)],*[int(b.refine>=r) for r in range(2,6)],
            int(b.level==100),sheet['base_atk']/1200,sheet['base_hp']/16000,sheet['base_def']/1000,
            *[v/scale for v,scale in zip(totals(sheet,axes),SCALES)],
            *[b.mains.count(s)/2 for s in axes],b.mains.count('heal'),
            *[rolls.get(s,0)/16 for s in axes]]


class Actor:
    def __init__(self,names,record,i,ref,stats):
        self.name=name=names[i]
        self.stats=stats
        self.row=record['actors'][i]
        self.axes=(*STATS,self.row['element']+'%')
        self.ref=ref
        self.base=panel(stats,name,ref)
        self.old=static_features(ref,self.axes,self.base)
        ids=vocab()[0]
        self.who=hot(ids,name)+[int(k in names) for k in ids]
        channels,self.slopes=response(record,i,self.axes)
        self.sense=record['vectors'][i]+channels
        # Retain the distribution over ATK, HP, DEF and EM scaling terms.
        # Elemental transformations and flat additions need their own channel.
        ds=self.row['total']['dps']
        for scale in ('atk','hp','def','em','flat'):
            self.sense.append(sum(h['dps'] for h in self.row['sources'] if h['scale']==scale)/ds if ds else 0.)
        for kind in KINDS:
            g=self.row['groups'].get(kind,{})
            self.sense.append(g.get('bonusStep',0)*20/ds if ds else 0.)

    def features(self,b):
        sheet=panel(self.stats,self.name,b)
        raw=static_features(b,self.axes,sheet)
        diff=[x-y for x,y in zip(raw,self.old)]
        delta=[x-y for x,y in zip(totals(sheet,self.axes),totals(self.base,self.axes))]
        # Convert changes in white ATK to a percentage at the candidate's
        # unconditional sheet multiplier. This approximation excludes buffs.
        for j,key,base in [(0,'atk%','base_atk'),(4,'hp%','base_hp'),(5,'def%','base_def')]:
            delta[j]+=(sheet[base]/self.base[base]-1)*(1+sheet.get(key,0.))
        units=[x/y for x,y in zip(delta,STEPS)]
        static=[*self.who,*self.old,*diff,*[clamp(v/12) for v in units],
                int(self.ref.weapon!=b.weapon),int(self.ref.artifact!=b.artifact),
                int(self.ref.cons!=b.cons),int(self.ref.mains!=b.mains),
                int(self.ref.rolls!=b.rolls),int(self.ref!=b)]
        own=[clamp(q*a*12) for q,(a,_) in zip(units,self.slopes)]
        peers=[clamp(q*a*12) for q,(_,a) in zip(units,self.slopes)]
        crit=expected_weight(self.row,delta[2],delta[3])
        # Multiplicative features allow the network to recover effects even
        # on very small changes and retain nonlinear CR thresholds.
        context=[*self.sense,*own,*peers,*crit,
                 *[clamp(v/8)*self.row['share'] for v in units],
                 *[v*self.row['share'] for v in diff[:len(vocab()[1])]]]
        return static+context,len(static)


class Party:
    def __init__(self,team,plan,record,stats):
        require(tuple(m['name'] for m in record['actors'])==team.names,'wrong party')
        verify_base(stats,team.names,plan,record['actors'])
        self.actors=[Actor(team.names,record,i,b,stats) for i,b in enumerate(plan.members)]
        self.plan=plan
        self.width=0
        self.common=0
        self.ids=[{} for _ in self.actors]
        self.table=[]
        for i,b in enumerate(plan.members):
            self.add(i,b)

    def add(self,i,b):
        if b not in self.ids[i]:
            values,cut=self.actors[i].features(b)
            if not self.width:
                self.width,self.common=len(values),cut
            require((self.width,self.common)==(len(values),cut),'feature shape')
            self.ids[i][b]=len(self.table)
            self.table.append(values)
        return self.ids[i][b]

    def encode(self,builds):
        import numpy as np
        rows=[[self.add(i,b) for i,b in enumerate(row)] for row in builds]
        return np.asarray(rows,dtype=np.int64)

    def array(self):
        import numpy as np
        data=np.asarray(self.table,dtype=np.float32)
        require(np.isfinite(data).all(),'invalid actor features')
        return data
