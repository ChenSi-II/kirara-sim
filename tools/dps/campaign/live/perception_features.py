"""Party features from a passive sample. No character-to-role table.

These continuous descriptors can be reused with independent search seeds.
No reference DPS, verification result, budget number or hand-labelled role
is a model input here. Display labels are separate from numeric features.
"""
from collections import Counter

from ..model import require
from .perception import ELEMENT_STEP
from .rules import DURATION

KINDS=('normal','charged','plunge','skill','burst','weapon','artifact','reaction','other')
ELEMENTS=('pyro','hydro','electro','cryo','anemo','geo','dendro','physical')
BASE=('base_atk','base_hp','atk','atk%','hp','hp%','em','cr','cd','er')
SCALES=(1000,15000,500,1,5000,1,500,1,2,2)


def div(a,b):
    return a/b if b>0 else 0.


def block(hits,seconds):
    sums=Counter()
    for h in hits:
        sums.update({k:v for k,v in h.items() if isinstance(v,(int,float))})
    d=sums['damage']
    cw=sums['critWeight']
    return dict(dps=round(d/seconds,4),hits=sums['hits'],crits=sums['crits'],
                vapes=sums['vapes'],capped=sums['capped'],
                off=round(div(sums['off'],d),7),amp=round(div(sums['amplified'],d),7),
                cr=round(div(sums['rawRate'],cw),7),over=round(div(sums['excess'],cw),7),
                cd=round(div(sums['cd'],cw),7),critShare=round(div(cw,d),7),
                bonus=round(div(sums['bonus'],d),7),elementBonus=round(div(sums['elementBonus'],d),7),
                atk=round(div(sums['atk'],d),3),hp=round(div(sums['hp'],d),3),
                em=round(div(sums['em'],d),3),
                bonusStep=round(sums['bonusSlope']*ELEMENT_STEP/seconds,4))


def describe(raw):
    result=[]
    seconds=DURATION*raw['n']
    for i,m in enumerate(raw['profile']['members']):
        hits=m['groups'] or []
        groups={k:block([h for h in hits if h['kind']==k],seconds)
                for k in KINDS if any(h['kind']==k for h in hits)}
        sources=[dict(source=h['source'],kind=h['kind'],element=h['element'],
                      scale=h['scale'],seals=h['seals'],**block([h],seconds)) for h in hits]
        elements=Counter()
        for h in hits:
            elements[h['element']]+=h['damage']
        allhits=block(hits,seconds)
        d=raw['members'][i]['damage']
        require(abs(d/seconds-sum(x['dps'] for x in groups.values()))<.001,'damage class mismatch')
        result.append(dict(name=m['name'],element=m['element'],base=m['base'],
                           share=round(d/seconds/raw['mean'],8),total=allhits,
                           groups=groups,sources=sorted(sources,key=lambda h:-h['dps']),
                           seconds=round(m['frames']/60/raw['n'],5),
                           perElement={k:round(div(v,d),7) for k,v in elements.items()},
                           applications={k:round(v/raw['n'],4) for k,v in m['applied'].items()},
                           present={k:round(div(v,d),7) for k,v in m['present'].items()},
                           q=round(raw['members'][i]['bursts']/raw['n'],5),
                           e=round(raw['members'][i]['skills']/raw['n'],5)))
    return result


def roles(members):
    """Display hints for one observed rotation; no discrete decision enters the net."""
    top=max(x['share'] for x in members)
    return [('driver' if x['seconds']>=DURATION/4 else 'lead') if x['share']==top and top>0 else
            'support' if x['share']<.05 else 'offfield' if x['total']['off']>=.5 else 'second'
            for x in members]


def vector(row):
    # Shares are continuous, so two close damage dealers remain close.
    # Element-specific values are included even for support characters.
    t,b=row['total'],row['base']
    return [row['share'],row['seconds']/DURATION,t['off'],t['amp'],t['cr'],t['over'],t['cd']/3,
            div(t['capped'],t['hits']),t['critShare'],t['atk']/4000,t['hp']/40000,t['em']/600,
            t['bonus']/2,row['e']/10,row['q']/6,b.get(row['element']+'%',0),
            *[b.get(k,0)/scale for k,scale in zip(BASE,SCALES)],
            *[div(row['groups'].get(k,{}).get('dps',0),t['dps']) for k in KINDS],
            *[row['perElement'].get(k,0) for k in ELEMENTS],
            *[row['applications'].get(k,0)/80 for k in ELEMENTS]]


def strong_axes(measures):
    """Compact hints only. Keep all raw responses in reports and model inputs."""
    regular=[r for r in measures if r['group']=='increment' and r['stat']!='er']
    maximum=max([0]+[r['delta'] for r in regular])
    return [r['stat'] for r in regular if r['delta']>r['half'] and r['delta']>=maximum*.10]
