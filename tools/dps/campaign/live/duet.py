"""Independently editable Yanfei charge strings, preserving the old decoder.

The support order and variants occupy their usual slots. This is a separate
grammar, disjoint from six-field presets and the original 14-field composer.
One to nine further inputs follow the first Q-window phrase. Only GCSL
conditionals can count energy or auras. No damage or cooldown is injected.
"""
from ..model import require
from .composer import Sequence, YF_PHRASES, attach, yf_phrase

VERSION = 'duet-1'
MIN_LENGTH = 18
MAX_LENGTH = 26
EXTRA = (11, 6, 6)
PHRASES = (*YF_PHRASES, '2AZ闪', 'AZ稍停闪', 'AZ等水闪', 'AZ等水跳',
           '满印且有水直Z闪', '2AZ等水闪', 'AZ三印闪', 'AZ四印闪',
           'AZ等水8帧', '2AZ等印', 'AZ看协同', 'AZ等水5帧',
           'AZ等水12帧', 'AZ等投影', '2AZ等命中闪', 'AZ看印补普跳')
BRIDGES = ('', '近 Q 接普攻', '缺能 E 接球', '缺能 EAZ 再 Q', '近 Q 最多补两普')
STOP = ('', '余时不足收手', 'Q 结束收手', '无水且 Q 将尽收手',
        '留足一重再出手', 'Q 将尽且辅助就绪收手')
OFF_E = ('EAZ', 'EZ', 'E2AZ', 'E 看水补普重', '无 E 只补普重', 'E 接球等 Q')
SECOND = ('EZ', 'EAZ', 'E2AZ', 'AEZ', 'EAZ缺水补普', 'EAZ等水', 'EAZ闪')


def compatible(team):
    return team.names[0] == 'yanfei' and 'nicole' in team.names[1:]


def bounds(r):
    return (*EXTRA, *([len(PHRASES)]*(len(r)-17)))


def check(team, r):
    require(compatible(team) and MIN_LENGTH <= len(r) <= MAX_LENGTH,
            'unsupported independent charge string')
    require(r[1] == r[5] == 0 and all(type(v) is int and 0 <= v < n
            for v,n in zip(r[14:],bounds(r))), 'invalid duet input')


def pack(plan, opening, gate, chain, end, after, retire, fallback, off_count, off_e,
         split=0, weave=0):
    require(2 <= len(chain) <= 10, 'expected two to ten phrases')
    require(chain[0] < len(YF_PHRASES), 'unsupported first phrase')
    seq = Sequence(opening, chain[0], gate, fallback, off_count-1, end, split, weave)
    base = attach(plan, seq)
    return base._replace(rotation=(*base.rotation, after, retire, off_e, *chain[1:]))


def chain(r):
    return (r[7], *r[17:])


def phrase(w, k):
    if k < 16:
        yf_phrase(w, k, True)
        return
    # Each short delay is an input, never a simulated seal or guaranteed hit.
    if k == 20:
        w.add(w.cast('attack', '.yanfei.seal-count < 4 || .element.t0.hydro == 0'))
    else:
        w.add(w.cast('attack:2' if k in (16, 21, 25, 30) else 'attack'))
    if k in (17, 22, 23, 25, 31):
        w.add('delay(2);')
    if k in (18, 19, 21, 24, 27, 28, 29):
        delay = {24:8, 27:5, 28:12, 29:14}.get(k, 4)
        cond = '.element.t0.hydro == 0'
        if k == 29:
            cond += ' && .nicole.status.silent-contemplation > 0 && .nicole.projections < 4'
        w.add(f'if {cond} {{ delay({delay}); }}')
    if k == 30:
        w.add('delay(11);')
    if k in (18, 19, 21):
        w.add(w.cast('attack', '.element.t0.hydro == 0'))
    if k in (22, 23, 25, 31):
        w.add(w.cast('attack', '.yanfei.seal-count < '+('4' if k in (23,25) else '3')))
    if k == 26:
        w.add(w.cast('attack', '.element.t0.hydro == 0 && .yanfei.status.yanfei-q > 112'))
    w.add(w.cast('charge'))
    if k in (16, 17, 18, 20, 21, 22, 23, 30):
        w.add(w.cast('dash', '.stam >= 65 && .yanfei.dash.cd == 0'))
    if k in (19, 31):
        w.add(w.cast('jump'))


def bridge(w):
    k = w.seq.times
    if not k:
        return
    low = '.yanfei.burst.ready == 0 && .yanfei.burst.cd < 135'
    close = low + ' && .yanfei.energy + 25 >= .yanfei.energymax'
    w.names.append(BRIDGES[k])
    if k in (2, 3):
        w.add('if '+close+' && .yanfei.skill.ready {',
              w.cast('skill, attack' if k == 2 else 'skill, attack, charge'),
              w.cast('attack', low), '}')
    if k in (1, 4):
        test = low + ' && .yanfei.energy + 12 >= .yanfei.energymax'
        w.add(w.cast('attack',test))
        if k == 4:
            w.add(w.cast('attack',test))


def extra_skill(w, automatic):
    """A legal second opportunity. The script may still miss or lose Hydro."""
    style = (w.seq.end-1) % 7
    mode = (w.seq.end-1) // 7
    window = (82, 112, 144, 113, 137, 122, 112)[style]
    if not automatic and mode == 2:
        w.add(w.cast('attack, charge', '.yanfei.skill.cd > 94 && .yanfei.skill.cd <= 188 '
                      '&& .yanfei.status.yanfei-q > 218'))
    if automatic:
        cond = '.yanfei.skill.ready && .yanfei.status.yanfei-q > '+str((55,window,window+15)[mode])
    else:
        cap = (43, 84, 104)[mode]
        cond = (f'.yanfei.skill.cd <= {cap} && .yanfei.status.yanfei-q > '
                f'.yanfei.skill.cd + {48 if mode == 0 else window}')
    w.add('if '+cond+' {')
    if style == 3:
        w.add(w.cast('attack'))
    elif mode == 2 and not automatic:
        w.add(w.cast('attack','.yanfei.skill.cd > 40'))
    w.add(w.cast('skill'))
    if style not in (0, 3):
        w.add(w.cast('attack:2' if style == 2 else 'attack'))
    if style == 4:
        w.add(w.cast('attack', '.element.t0.hydro == 0 && .yanfei.status.yanfei-q > 80'))
    elif style == 5:
        w.add('if .element.t0.hydro == 0 { delay(9); }')
    w.add(w.cast('charge'))
    if style == 6:
        w.add(w.cast('dash', '.stam >= 65 && .yanfei.dash.cd == 0'))
    w.add('}')


def driver(w):
    s, r = w.seq, w.plan.rotation
    check(w.team, r)
    where, stop, off = r[14:17]
    bridge(w)
    if s.start & 4:
        w.put('A', w.cast('attack'))
    w.add('if .yanfei.burst.ready {')
    q_normal, e_normal = (s.start & 2) != 0, (s.start & 1) != 0
    w.put('QAZ' if q_normal else 'QZ',
          w.cast('burst, attack, charge' if q_normal else 'burst, charge'))
    if s.start & 8:
        # A normal triggers the next off-field attack before E.
        w.put('A', w.cast('attack'))
    w.put('EAZ' if e_normal else 'EZ',
          w.cast('skill, attack, charge' if e_normal else 'skill, charge', '.yanfei.skill.ready'))
    values = chain(r)
    where = min(where, len(values))
    second = SECOND[(s.end-1)%len(SECOND)]
    if stop:
        w.names.append(STOP[stop])
    for i, k in enumerate(values, 1):
        cond = ('', '.yanfei.status.yanfei-q > 67', '.yanfei.status.yanfei-q > 0',
                '.element.t0.hydro > 0 || .yanfei.status.yanfei-q > 94',
                '.yanfei.status.yanfei-q > 103',
                '.yanfei.status.yanfei-q > 155 || .nicole.skill.ready == 0')[stop]
        w.names.append(PHRASES[k])
        if cond:
            w.add('if '+cond+' {')
        phrase(w, k)
        if cond:
            w.add('}')
        if s.end and (i == where or (not where and i >= 3)):
            if i == where:
                w.names.append('再 '+second)
            extra_skill(w, not where)
    if not where and s.end and len(values) >= 3:
        w.names.append('第3段起就绪穿 '+second)
    w.add('} else {')
    if off != 4:
        w.add('if .yanfei.skill.ready {')
        if off == 3:
            w.add(w.cast('skill, attack'), w.cast('attack', '.element.t0.hydro == 0'), w.cast('charge'))
        elif off == 5:
            w.add(w.cast('skill, attack'), w.cast('attack', '.yanfei.burst.ready == 0'),
                  w.cast('burst', '.yanfei.burst.ready'), w.cast('charge'))
        else:
            w.add(w.cast(('skill, attack, charge','skill, charge','skill, attack:2, charge')[off]))
        w.add('}')
    for _ in range(s.length+1):
        phrase(w, s.right)
    w.add('}')
    w.names.append('起手无Q · '+OFF_E[off]+' → '+PHRASES[s.right]+'×'+str(s.length+1))


def edits(r):
    """Each follow-up is independently mutable, including its cancel."""
    for pos, stop in enumerate(bounds(r), 14):
        yield pos, stop


def tag(r):
    return '逐段' + (' · 单 E' if not r[11] else ' · 就绪穿 E' if not r[14] else ' · 指定段穿 E')
