"""Variable-length Yanfei sequences for discovery, including non-Nicole parties.

For a Nicole ally use the archived 18..26-field composer as is. Otherwise
only the portable subset is legal. The support skeleton and driver body are
compiled separately to keep archived fingerprints and replays unchanged.
"""
from ..model import require
from . import duet
from .composer import Writer, Sequence
from .party_deep import record
from .party_gear import script
from .party_reuse import config


def portable(team,p):
    r=p.rotation
    if len(r)<=14 or 'nicole' in team.names:
        return p
    # The projection count and Nicole CD do not exist in these parties.
    if r[15]!=5 and 29 not in r[17:]:
        return p
    v=list(r)
    if v[15]==5:
        v[15]=2
    v[17:]=[24 if n==29 else n for n in v[17:]]
    return p._replace(rotation=tuple(v))


def parts(team,p):
    if len(p.rotation)<=14 or 'nicole' in team.names:
        return p,None
    r=p.rotation
    require(team.names[0]=='yanfei' and duet.MIN_LENGTH<=len(r)<=duet.MAX_LENGTH and
            r[1]==r[5]==0 and r[15]<5 and 29 not in r[17:] and all(
                type(v) is int and 0<=v<n for v,n in zip(r[14:],duet.bounds(r))), 'bad sequence')
    return p._replace(rotation=r[:14]),(r[6:12],r[14:])


def ordinary(w):
    """Q and non-Q input blocks; same primitives without Nicole predicates."""
    s=w.seq
    where,stop,off=w.plan.rotation[14:17]
    duet.bridge(w)
    if s.start&4:
        w.put('A',w.cast('attack'))
    w.add('if .yanfei.burst.ready {')
    w.put('QAZ' if s.start&2 else 'QZ',
          w.cast('burst, attack, charge' if s.start&2 else 'burst, charge'))
    if s.start&8:
        w.put('A',w.cast('attack'))
    w.put('EAZ' if s.start&1 else 'EZ',
          w.cast('skill, attack, charge' if s.start&1 else 'skill, charge','.yanfei.skill.ready'))
    seq=duet.chain(w.plan.rotation)
    cond=('', '.yanfei.status.yanfei-q > 67', '.yanfei.status.yanfei-q > 0',
          '.element.t0.hydro > 0 || .yanfei.status.yanfei-q > 94',
          '.yanfei.status.yanfei-q > 103')[stop]
    if cond:
        w.names.append(duet.STOP[stop])
    second=duet.SECOND[(s.end-1)%7]
    where=min(where,len(seq))
    for i,k in enumerate(seq,1):
        w.names.append(duet.PHRASES[k])
        if cond:
            w.add('if '+cond+' {')
        duet.phrase(w,k)
        if cond:
            w.add('}')
        if s.end and (i==where or (not where and i>=3)):
            if i==where:
                w.names.append('再 '+second)
            duet.extra_skill(w,not where)
    if not where and s.end and len(seq)>=3:
        w.names.append('第3段起就绪穿 '+second)
    w.add('} else {')
    if off!=4:
        w.add('if .yanfei.skill.ready {')
        if off==3:
            w.add(w.cast('skill, attack'),w.cast('attack','.element.t0.hydro == 0'),w.cast('charge'))
        elif off==5:
            w.add(w.cast('skill, attack'),w.cast('attack','.yanfei.burst.ready == 0'),
                  w.cast('burst','.yanfei.burst.ready'),w.cast('charge'))
        else:
            w.add(w.cast(('skill, attack, charge','skill, charge','skill, attack:2, charge')[off]))
        w.add('}')
    for _ in range(s.length+1):
        duet.phrase(w,s.right)
    w.add('}')
    w.names.append('起手无Q · '+duet.OFF_E[off]+' → '+duet.PHRASES[s.right]+'×'+str(s.length+1))


def motion(team,p):
    w=Writer(team,p,4,Sequence(*p.rotation[6:14]))
    ordinary(w)
    pre,lines,title=w.finish()
    require(not pre and not any('nicole' in x for x in lines),'absent actor')
    return '\n'.join('  '+x for x in lines),title


def compile_plan(pool,p,n,gold=4):
    skeleton,alt=parts(pool.team,p)
    if alt is None:
        return script(pool,p,gold,n)
    return config(pool,skeleton,motion(pool.team,p),n,gold)


def summarize(pool,p,raw,seed):
    skeleton,alt=parts(pool.team,p)
    row=record(pool,skeleton,raw,seed)
    if alt is not None:
        row['plan']=p
        row['field'].update(field=motion(pool.team,p)[1],mode=duet.tag(p.rotation),
                            phrases=len(duet.chain(p.rotation)))
    row['inBurst']=round(sum(g['during'] for g in raw['trace']['yanfei']['groups'].values())/raw['n'],3)
    return row
