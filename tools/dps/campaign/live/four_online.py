"""Online surrogate for the neighbourhood of one fixed four-gold party.

Only the previous leader's observations, unbuffed sheets and proposed inputs
are available when making predictions. Each replicate starts from scratch.
"""
from functools import lru_cache
from math import log

from ..model import require
from .duet import chain
from .sense_sheet import panel

HIDDEN = 24
REPLICAS = 2
CYCLES = 8
BATCH = 96


def observation(raw):
    """No extra evaluations. Reuse the pilot or the last race's leader."""
    actors = []
    n = raw['n']
    total = sum(a['damage'] for a in raw['members'])
    for m in raw['members']:
        hits = max(1, m['critable'])
        heavy = sum(m.get('sources', {}).get(k, 0.) for k in ('Charge Attack', 'Blazing Eye (A4)'))
        actors.append([m['damage']/total, heavy/total, m['rate']/hits, m['critDamage']/hits,
                       m['overflow']/hits, m['skills']/n, m['bursts']/n])
    return dict(actors=actors, vapor=raw['success']/max(1,raw['eligible']),
                double=raw['trace']['yanfei']['doubleHit']/n)


def hot(n, value):
    out = [0.]*n
    if 0 <= value < n:
        out[value] = 1.
    return out


def phrasing(k):
    if k is None:
        return [0.]*8
    return [float(k in ids) for ids in (
        {1,4,8,11,16,21,25,30}, {2}, {7,14,16,17,18,20,21,22,23,30},
        {8,9,19,31}, {5,10,11,13,15,18,19,20,21,24,27,28,29,31},
        {6,10,12,14,15,20,22,23,25,31}, {15,20}, {3,4,17,24,26,27,28,29,30})]


def limit(x):
    return max(-3.,min(3.,x))


def action(r,dims):
    seq=chain(r)
    info=[]
    for i,width in ((0,6),(2,dims[2]),(3,dims[3]),(4,dims[4]),(6,16),(8,5),(9,16),
                    (10,5),(11,22),(12,10),(13,8),(14,11),(15,6),(16,6)):
        info.extend(hot(width,r[i]))
    info.extend([len(seq)/10, r[10]/5, int(r[11]>0), int(r[14]==0), r[14]/max(1,len(seq))])
    info.extend(hot(7,(r[11]-1)%7 if r[11] else -1))
    for i in range(10):
        info.extend(phrasing(seq[i] if i<len(seq) else None))
    info.extend([seq.count(k)/3 for k in range(32)])
    info.extend(phrasing(r[9]))
    return info


class Encoding:
    def __init__(self,pool,panels,center,obs):
        self.pool=pool
        self.panels=panels
        self.center=center
        self.obs=obs
        self.names=pool.team.names
        self.start=action(center.rotation,pool.dims)
        self.actors=[panel(panels,k,b) for k,b in zip(self.names,center.members)]
        self.vectors=lru_cache(maxsize=8192)(self.actor)
        self.acts=lru_cache(maxsize=8192)(self.moves)

    def actor(self,i,b):
        ref=self.center.members[i]
        tag=self.pool.roles[i]
        p=panel(self.panels,self.names[i],b)
        q=self.actors[i]
        share,heavy,cr,cd,over,e,burst=self.obs['actors'][i]
        def change(stat):
            return p.get(stat,0)-q.get(stat,0)
        def moment(o,stat):
            return o['base_'+stat]*(1+o.get(stat+'%',0))+o.get(stat,0)
        attack=moment(p,'atk')/moment(q,'atk')-1
        health=moment(p,'hp')/moment(q,'hp')-1
        element=sum(change(k+'%') for k in ('hydro','pyro'))
        em,er,rate,damage=map(change,('em','er','cr','cd'))
        # The crit cap proxy is a feature only. It cannot adjudicate DPS.
        before=min(1.,max(0.,cr-over))
        after=min(1.,max(0.,cr+rate-over))
        crit=(1+after*(cd+damage))/(1+before*cd)-1
        amp=self.obs['vapor']*heavy
        values=[attack*6,health*6,element*3,em/80,er*5,rate*6,damage*3,crit*12,
                max(0.,cr+rate-1)*8,crit*share*24,em/50*amp,element*share*4,
                attack*share*8,health*share*8,rate*over*120,er*burst,rate*e,share,heavy,
                cr,cd/2,over*10,burst/4,e/10,int(ref.mains!=b.mains),
                int(ref.weapon!=b.weapon),int(ref.artifact!=b.artifact)]
        return [limit(x) for x in values]+hot(len(tag.weapons),tag.weapons.index(b.weapon))+hot(
            len(tag.sets),tag.sets.index(b.artifact))

    def moves(self,r):
        current=action(r,self.pool.dims)
        return [x-y for x,y in zip(current,self.start)]

    def row(self,p):
        obs=self.obs
        x=[obs['vapor'],obs['double']/4]
        for i,b in enumerate(p.members):
            x.extend(self.vectors(i,b))
        x.extend(self.moves(p.rotation))
        return x


def target(value,base):
    return max(-1.,min(1.,log(value/base)*24.))


def fit(x,y,seed):
    """One small hidden layer, bounded regression target, deterministic Adam."""
    import numpy as np
    rng=np.random.default_rng(seed)
    width=x.shape[1]
    weights=[rng.normal(0,.05,(width,HIDDEN)).astype('f'),np.zeros(HIDDEN,'f'),
             rng.normal(0,.07,(HIDDEN,1)).astype('f'),np.zeros(1,'f')]
    first=[np.zeros_like(w) for w in weights]
    second=[v.copy() for v in first]
    count=0
    for _ in range(CYCLES):
        permutation=rng.permutation(len(y))
        for i in range(0,len(y),BATCH):
            ids=permutation[i:i+BATCH]
            u=x[ids]
            h=np.tanh(u@weights[0]+weights[1])
            pred=h@weights[2]+weights[3]
            diff=np.clip(pred-y[ids],-.28,.28)/len(ids)
            step=(diff@weights[2].T)*(1-h*h)
            grads=[u.T@step,step.sum(0),h.T@diff,diff.sum(0)]
            count+=1
            for w,m,v,g in zip(weights,first,second,grads):
                m *= .9
                m += .1*g
                v *= .999
                v += .001*g*g
                w -= .004*(m/(1-.9**count))/(np.sqrt(v/(1-.999**count))+1e-7)
    return weights


def rank(history,candidates,seed):
    import numpy as np
    x=np.asarray([q for xx,yy in history for q in xx],dtype='f')
    y=np.asarray([t for xx,yy in history for t in yy],dtype='f').reshape(-1,1)
    u=np.asarray(candidates,dtype='f')
    require(len(y)==len(x)>0 and x.shape[1]==u.shape[1], 'training shape')
    values=[]
    for i in range(REPLICAS):
        a,b,c,d=fit(x,y,seed+i)
        values.append((np.tanh(u@a+b)@c+d).reshape(-1))
    values=np.asarray(values)
    predictions=values.mean(axis=0)+.2*values.std(axis=0)
    require(np.isfinite(predictions).all(),'non-finite predictions')
    return np.argsort(-predictions,kind='stable').tolist(),x.shape[1]
