"""Offer a missing effective stat only after measuring a parent.

Keep template constraints on one- and two-stat builds. For three or four
positive substats, an unrepresented axis must have a demonstrated mechanism
and a positive paired response. Every proposal is a new feasible five-piece
assignment, including the cases in which adding two rolls is impossible.
"""
from itertools import combinations, islice

from ..model import require
from .rules import Plan, caps, freeze, valid_rolls, validate
from .search import interleave

VERSION='measured-axis-1'
THRESHOLD=.0001


def mechanism(actor,stat):
    """Fraction of personal damage that can respond, independent of the name."""
    total=actor['total']['dps']
    if not total:
        return 0.
    if stat=='em':
        return min(1.,actor['total']['amp']+sum(h['dps']/total for h in actor['sources']
                      if h['scale']=='em' or h['kind']=='reaction'))
    scale={'atk%':'atk','hp%':'hp','def%':'def'}.get(stat)
    if not scale:
        return 0.
    return min(1.,sum(h['dps']/total for h in actor['sources'] if h['scale']==scale))


def options(pool,p,g,i):
    b=p.members[i]
    if len(b.rolls) not in (3,4) or pool.roles[i].stats.endswith('!'):
        return ()
    return tuple(s for s in ('em','atk%','hp%','def%') if s not in dict(b.rolls))


def opportunities(pool,p,g,record):
    """One strongest missing stat per slot, justified by pre-move data only."""
    require(Plan.decode(record['plan'])==p and
            list(pool.team.names)==[x['name'] for x in record['actors']],'parent or members changed')
    out=[]
    for i,actor in enumerate(record['actors']):
        additions=options(pool,p,g,i)
        supported=[]
        for v in record['probes']:
            if v['slot']!=i or v['group']!='increment' or v['stat'] not in additions:
                continue
            gain=sum(v['effects'])
            half=v['spread']
            weight=mechanism(actor,v['stat'])
            # Outside a meaningful personal scaling channel, require a
            # repeatable impact on the rest of the party (e.g. a shared buff).
            peers=gain-v['effects'][i]
            if (gain<=max(THRESHOLD,half) or
                (weight<.01 and peers<=max(THRESHOLD,2*half))):
                continue
            supported.append(dict(slot=i,stat=v['stat'],gain=gain,half=half,
                                  own=v['effects'][i],weight=weight))
        if supported:
            out.append(max(supported,key=lambda x:(x['gain']-x['half'],x['weight'])))
    return sorted(out,key=lambda t:-(t['gain']-t['half']))


def additions(b,g,axis):
    """Try all directly affordable increments, then exchanges at constant cost."""
    source=dict(b.rolls)
    require(len(source) in (3,4) and axis not in source,'expected a new stat')
    ceiling=caps(g)[len(source)-2]
    room=max(0,min(2,ceiling-sum(source.values())))
    seen=set()
    # Pure additions go first. Each redistribution keeps all original axes.
    for n in range(room,0,-1):
        rolls=freeze({**source,axis:n})
        if valid_rolls(b.mains,rolls,g):
            seen.add(rolls)
            yield b._replace(rolls=rolls)
    donors=sorted(source,key=lambda k:(k=='er',k in ('cr','cd'),-source[k],k))
    for shift in (1,2,4,6,8):
        for donor in donors:
            if source[donor]<=shift:
                continue
            for extra in dict.fromkeys((room,0)):
                rolls=freeze({**source,donor:source[donor]-shift,axis:shift+extra})
                if rolls not in seen and valid_rolls(b.mains,rolls,g):
                    seen.add(rolls)
                    yield b._replace(rolls=rolls)


def generate(pool,p,g,suggestions):
    """Cover single changes, all mixtures and later more aggressive transfers."""
    choices={}
    for v in suggestions:
        i,axis=v['slot'],v['stat']
        require(i not in choices and axis in options(pool,p,g,i),'unusable route')
        trials=list(additions(p.members[i],g,axis))
        if trials:
            choices[i]=trials
    def put(changes):
        q=p
        for slot,b in changes:
            q=q.change(slot,rolls=b.rolls)
        validate(q,pool.team,pool.catalog,g)
        return q
    def single():
        for pos in range(max((len(v) for v in choices.values()),default=0)):
            for i,rows in choices.items():
                if pos<len(rows):
                    yield put([(i,rows[pos])])
    def joint():
        for count in range(len(choices),1,-1):
            for subset in combinations(choices,count):
                yield put([(i,choices[i][0]) for i in subset])
        for j in range(1,10):
            if len(choices)>1:
                for i,vals in choices.items():
                    if j<len(vals):
                        yield put([(k,v[j if k==i else 0]) for k,v in choices.items()])
    yield from interleave((single(),joint()))


def bank(pool,g,p,record):
    suggestions=opportunities(pool,p,g,record)
    plans=list(islice(generate(pool,p,g,suggestions),128))
    require(len(plans)==len(set(plans)) and p not in plans,'duplicate activation')
    return suggestions,plans
