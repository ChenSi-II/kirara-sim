"""Composable, bounded input sequences for the live DPS campaign.

The first six rotation entries keep their original meaning. The optional
extension stores an opening, two independently editable action phrases and
their lengths, an ending, a support split and a per-support weave mask.
Only ordinary GCSL inputs are emitted. The simulator owns timing, cancels,
energy, particle pickup, hit confirmation and the order of reaction events.
"""
from typing import NamedTuple

from .rotations import ORDERS, cast, skill, support


class Sequence(NamedTuple):
    start: int
    left: int
    times: int
    right: int
    length: int
    end: int
    split: int = 0
    weave: int = 0


# Number of choices for each field. Never materialize the Cartesian product.
LIMITS = {
    'kamisatoayaka': (8, 8, 4, 8, 4, 6),
    'hutao': (7**3, 4, 4, 9, 8, 7),
    'yanfei': (16, 16, 5, 16, 5, 22),
    'ganyu': (11, 10, 4, 10, 4, 8),
    'keqing': (7, 7, 4, 7, 4, 5),
    'xiao': (11, 22, 5, 22, 5, 16),
    'xianyun': (7, 6, 4, 6, 5, 4),
    'yelan': (7, 7, 4, 7, 4, 5),
    'pingmo': (7, 8, 4, 8, 4, 5),
    'qingping': (6, 7, 4, 7, 4, 5),
    'zhongli': (6, 7, 3, 7, 3, 5),
    'anastasya': (4, 4, 5, 5, 3, 4),
    'mitya': (5, 6, 3, 6, 3, 4),
    'danica': (4, 5, 3, 5, 4, 4),
}


def limits(team):
    dims = LIMITS[team.names[0]]
    if team.names[0] == 'pingmo' and 'xianyun' in team.names:
        dims = (dims[0], 10, dims[2], 10, *dims[4:])
    return (*dims, 10, 8 if {'xingqiu', 'yelan'}.intersection(team.names) else 1)


def decode(team, plan):
    if len(plan.rotation) > 14:
        from .duet import check
        check(team, plan.rotation)
    seq = Sequence(*plan.rotation[6:14])
    if not all(type(value) is int and 0 <= value < bound
               for value, bound in zip(seq, limits(team))):
        raise ValueError(f'bad sequence for {team.key}: {seq}')
    return seq


def attach(plan, seq):
    # The old driver index and all-or-nothing weave bit are dormant. Keep a
    # canonical value to make equality and deduplication stable.
    base = plan.rotation
    return plan._replace(rotation=(base[0], 0, *base[2:5], 0, *seq))


def guard_release(team, plan):
    """Use the guarded seven-normal route for new C6 candidates only.

    A historical script must still decode exactly as published. The fifth
    code is the same opening followed by a check of the actual release stage.
    """
    r = plan.rotation
    if (team.names[0] == 'anastasya' and len(r) == 14 and r[8] == 0
            and plan.members[0].cons == 6):
        return plan._replace(rotation=(*r[:8], 4, *r[9:]))
    return plan


def mixed_digits(n, radix=7, count=3):
    return tuple((n // radix**i) % radix for i in range(count))


def collapse(items):
    """Group consecutive copies of the same phrase for a compact legend."""
    out = []
    for item in items:
        if not item:
            continue
        if out and out[-1][0] == item:
            out[-1][1] += 1
        else:
            out.append([item, 1])
    return ' → '.join(s if count == 1 else f'{s}×{count}' for s, count in out)


def repeat(a, n):
    return [a]*n


def attack(count):
    return 'attack' if count == 1 else f'attack:{count}'


def norm(count):
    return ('A' if count == 1 else f'{count}A') if count else ''


class Writer:
    """Build each named phrase together with its executable statements."""
    def __init__(self, team, plan, particles, seq):
        self.team = team
        self.name = team.names[0]
        self.plan = plan
        self.b = plan.members[0]
        self.seq = seq
        self.particles = particles
        self.pre = []
        self.lines = []
        self.names = []
        self.e = skill(self.name, particles)
        self.q = self.cast('burst', f'.{self.name}.burst.ready')

    def cast(self, text, cond=None):
        return cast(self.name, text, cond)

    def put(self, title, *lines):
        self.names.append(title)
        self.lines.extend(x for x in lines if x)

    def add(self, *lines):
        self.lines.extend(x for x in lines if x)

    def pair(self, text, count=1):
        for _ in range(count):
            self.put(*text)

    def finish(self):
        return self.pre, self.lines, collapse(self.names)


# Hu Tao earns one shadow per normal INPUT, not per hit, up to three per
# charge. The first three Paramita charges can spend them with C1 + Minor Rite.
# Indices are independent for charge 1, 2 and 3 so mixed openers can evolve.
HU_OPEN = ((4,), (2, 2), (3, 1), (1, 3), (2,), (1,), (3,))


def hutao(w):
    s = w.seq
    c1 = w.b.cons > 0
    plunge = 'xianyun' in w.team.names
    w.add('if .hutao.skill.ready {')
    w.put('E', w.cast('skill'))
    def cancel(how):
        down = ' if .airborne { hutao high_plunge; }' if plunge else ''
        if how == 0:
            return ''
        if how == 1:
            return w.cast('jump')+down
        if how == 3:
            return w.cast('dash', '.stam >= 22 && .hutao.dash.cd == 0')
        reserve = 22 if c1 else 75
        return (f'if .stam >= {reserve} && .hutao.dash.cd == 0 '
                '{ hutao dash; } else { hutao jump;'+down+' }')

    def charge(parts, how, stop, last=False):
        label = '闪'.join(norm(i) for i in parts) + 'Z'
        label += ('', '跳', '闪/跳', '闪')[how]
        w.names.append(label)
        guard = f'.hutao.status.paramita > {stop}'
        if not c1:
            guard += ' && .stam >= 26'
        w.add(f'if {guard} {{')
        if len(parts) == 2:
            reserve = 23 if c1 else 50
            w.add(f'if .stam >= {reserve} && .hutao.dash.cd == 0 {{',
                  w.cast(attack(parts[0])+', dash, '+attack(parts[1])+', charge'),
                  '} else {', w.cast('attack:4, charge'), '}')
        else:
            w.add(w.cast(attack(parts[0])+', charge'))
        if not last:
            w.add(cancel(how))
        w.add('}')

    for i, x in enumerate(mixed_digits(s.start)):
        parts = HU_OPEN[x]
        how = s.left
        if how == 3 and i == 1:
            how = 1
        charge(parts, how, 72 if len(parts)==2 else 24)
    # The ending is separate from the first three discharges. C0 has to
    # budget stamina, while C1 can switch from stacked hits to quick N1C.
    for _ in range(s.times):
        charge((2,), s.left, 28)
    for i in range(1+s.length):
        if s.right in (7, 8):
            need = '' if c1 else ' && .stam >= 26'
            guard = '.hutao.status.paramita > 52'
            w.put('AZ无水补A'+('闪/跳' if s.right == 7 else '跳'),
                  f'if .hutao.status.paramita > 28{need} {{', w.cast('attack'),
                  w.cast('attack', f'.element.t0.hydro == 0 && {guard}'),
                  w.cast('charge'), cancel(2 if s.right == 7 else 1), '}')
        elif plunge and s.right >= 4:
            prefix = ('attack, charge', 'attack', 'attack:2, charge')[s.right-4]
            w.put(('AZ落','A落','2AZ落')[s.right-4],
                  'if .hutao.status.paramita > 55 && .hutao.status.xianyun-airborne-buff > 95 {',
                  w.cast(prefix), w.cast('jump, high_plunge', '.hutao.status.xianyun-airborne-buff > 26'),
                  '}')
        else:
            hits, how = ((1,2),(2,2),(1,1),(2,1),(3,2),(1,0),(2,0))[s.right]
            charge((hits,), how, 10 if s.end == 4 else 28 if hits == 1 else 42,
                   last=i == s.length and s.end in (1, 2, 3))
    if s.end == 1:
        w.put('Q', w.q)
    elif s.end == 2:
        w.put('残血 Q', w.cast('burst', '.hutao.hpratio < 0.42 && .hutao.burst.ready'))
    elif s.end == 3:
        w.put('E 内 Q', w.cast('burst', '.hutao.status.paramita > 0 && .hutao.burst.ready'))
    elif s.end == 5:
        w.put('余时补 AZ', w.cast('attack, charge',
              '.hutao.status.paramita > 25 && .stam >= 26' if not c1 else '.hutao.status.paramita > 25'))
    elif s.end == 6:
        w.put('水底 E 内 Q', w.cast('burst', '.hutao.status.paramita > 0 '
              '&& .element.t0.hydro > 0 && .hutao.burst.ready'))
    w.add('} else { hutao attack:2; }')


YF_PHRASES = ('AZ', '2AZ', '3AZ', 'AZ等命中', '2AZ等命中', 'AZ缺水补A',
              'AZ缺印补A', 'AZ闪', '2AZ跳', 'AZ跳', 'AZ看印与水', '2AZ缺水补A', 'AZ等印补A',
              'AZ等水至多三普', 'AZ补印闪', '满印有水直Z')


def yf_phrase(w, kind, hide=False):
    if not hide:
        w.names.append(YF_PHRASES[kind])
    if kind == 15:
        w.add(w.cast('attack', '.yanfei.seal-count < 4 || .element.t0.hydro == 0'))
    else:
        w.add(w.cast(attack((1,2,3,1,2,1,1,1,2,1,1,2,1,1,1)[kind])))
    if kind in (12, 14):
        w.add('delay(2);', w.cast('attack', '.yanfei.seal-count < 3'))
    if kind == 13:
        for _ in range(2):
            w.add(w.cast('attack', '.element.t0.hydro == 0 && .yanfei.status.yanfei-q > 95'))
    if kind == 3:
        w.add('delay(2);')
    if kind == 4:
        w.add('delay(11);')
    if kind in (5, 11):
        w.add(w.cast('attack', '.element.t0.hydro == 0'))
    if kind == 10:
        w.add('delay(2);')
        w.add(w.cast('attack', '.yanfei.seal-count < 3 || .element.t0.hydro == 0'))
    if kind == 6:
        w.add(w.cast('attack', '.yanfei.seal-count < 4'))
    w.add(w.cast('charge'))
    if kind in (7,14):
        w.add(w.cast('dash', '.stam >= 65 && .yanfei.dash.cd == 0'))
    if kind in (8, 9):
        w.add(w.cast('jump'))


def yanfei(w):
    s = w.seq
    # New start choices decouple the fallback from the Q-window phrase.
    # This also enables controlled comparisons with identical off-Q inputs.
    start = s.start if s.start < 10 else (1, 7, 1, 7, 1, 7)[s.start-10]
    # A direct Q, or a normal to trigger a coordinated Hydro attack before Q.
    lead, qa, ea = bool(start & 4), bool(start & 2), bool(start & 1)
    if start >= 8:
        lead, qa, ea = False, start == 9, True
    ez = 'skill, attack, charge' if ea else 'skill, charge'
    qz = 'burst, attack, charge' if qa else 'burst, charge'
    if s.start in (14, 15):
        # Close a modest burst-energy gap with a real skill. This can
        # trade the first in-burst E for another Q later in the rotation.
        w.put('缺能先 EAZ',
              'if .yanfei.burst.ready == 0 && .yanfei.skill.ready && .yanfei.burst.cd < 160 '
              '&& .yanfei.energy + 25 >= .yanfei.energymax { yanfei skill, attack, charge; '
              'if .yanfei.burst.ready == 0 { yanfei attack; } }')
    if lead:
        w.put('A', w.cast('attack'))
    if start == 8:
        w.put('EAZ', w.cast(ez, '.yanfei.skill.ready'))
    w.add('if .yanfei.burst.ready {')
    w.put('QAZ' if qa else 'QZ', w.cast(qz))
    if start != 8 and start != 9:
        w.put('EAZ' if ea else 'EZ', w.cast(ez, '.yanfei.skill.ready'))

    def phrase(kind, hide=False):
        yf_phrase(w, kind, hide)

    # Do not burn half a rotation waiting for E. A short cooldown can be
    # queued. If it is farther away, bridge with another AZ first.
    def second(use_a):
        text = 'skill, attack, charge' if use_a else 'skill, charge'
        w.put('再 EAZ' if use_a else '再 EZ',
              'if .yanfei.skill.cd > 75 && .yanfei.skill.cd <= 168 { yanfei attack, charge; }',
              w.cast(text, '.yanfei.skill.cd <= 76 && .yanfei.status.yanfei-q > 35'))

    for _ in range(1+s.times):
        phrase(s.left)
    if start == 9:
        w.put('EAZ', w.cast(ez, '.yanfei.skill.ready'))
    if s.end in (4, 5):
        second(s.end == 5)
    for _ in range(1+s.length):
        phrase(s.right)
    if s.end in (1, 2, 3, 6, 7):
        second(s.end in (2, 6, 7))
    if 8 <= s.end < 16:
        # The second skill can consume the remaining Hydro. Compare an
        # extra coordinated attack, a delayed charge, or skipping the cast
        # when there is no room for a follow-up in the 15 s burst.
        title, text, remaining = (
            ('E2AZ', 'yanfei skill, attack:2, charge;', 60),
            ('E3AZ', 'yanfei skill, attack:3, charge;', 60),
            ('EAZ等水', 'yanfei skill, attack; delay(8); yanfei charge;', 60),
            ('AEZ', 'yanfei attack, skill, charge;', 60),
            ('EAZ缺水补A', 'yanfei skill, attack; if .element.t0.hydro == 0 { yanfei attack; } yanfei charge;', 60),
            ('EAZ留足窗口', 'yanfei skill, attack, charge;', 128),
            ('E2AZ留足窗口', 'yanfei skill, attack:2, charge;', 150),
            ('E2AZ等命中', 'yanfei skill, attack:2; delay(11); yanfei charge;', 60),
        )[s.end-8]
        w.put('再 '+title,
              'if .yanfei.skill.cd > 75 && .yanfei.skill.cd <= 168 { yanfei attack, charge; }',
              f'if .yanfei.skill.cd <= 76 && .yanfei.status.yanfei-q > {remaining} {{ {text} }}')
    if s.end >= 16:
        # Bridge only the remaining skill cooldown. Require a usable burst
        # window including that cooldown, not just a live buff before E.
        tags = ('再 EZ · 留窗', '再 EAZ · 留窗', '再 E 看水补 A', '再 E2AZ · 留窗',
                '再 EAZ · 余时补 AZ', '再 EAZ · 等水')
        need = (85, 118, 145, 142, 118, 135)[s.end-16]
        w.put(tags[s.end-16],
              'if .yanfei.skill.cd > 94 && .yanfei.skill.cd <= 196 '
              '&& .yanfei.status.yanfei-q > 210 { yanfei attack, charge; }',
              f'if .yanfei.skill.cd <= 104 && .yanfei.status.yanfei-q > .yanfei.skill.cd + {need} {{')
        # A short normal can already trigger coordinated attacks. E still
        # obeys the normal cooldown if a few frames remain after the input.
        w.add(w.cast('attack', '.yanfei.skill.cd > 36'), w.cast('skill'))
        if s.end != 16:
            w.add(w.cast('attack:2' if s.end == 19 else 'attack'))
        if s.end in (18, 21):
            if s.end == 21:
                w.add('delay(10);')
            w.add(w.cast('attack', '.element.t0.hydro == 0 && .yanfei.status.yanfei-q > 82'))
        w.add(w.cast('charge'))
        if s.end == 20:
            w.add(w.cast('attack, charge', '.yanfei.status.yanfei-q > 84'))
        w.add('}')
    if s.end in (3, 6):
        phrase(0)
    if s.end == 7:
        phrase(1)
    w.add('} else {')
    if start != 8:
        w.add(w.cast(ez, '.yanfei.skill.ready'))
    # The unbuffed fallback is intentionally a separate phrase. It should
    # not force an empty-seal AZ just because the Q window favors it.
    off = s.right if s.right in (1,2,4,5,6) else (1 if s.end%2 else 5)
    repeats = min(4, 2+s.length)
    if s.start >= 10:
        off = 1 if s.start < 12 else 5
        repeats = 3
    for _ in range(repeats):
        phrase(off, hide=True)
    w.add('}')
    w.names.append('无Q用'+YF_PHRASES[off]+(f'×{repeats}' if s.start >= 10 else ''))



def ganyu(w):
    s = w.seq
    # Vary lotus timing relative to buffs AND to the projectile. An aim
    # after E can consume a lotus or C6 even when no burst was cast.
    a, e, q = w.cast('aim'), w.e, w.q
    begin = (('Q', q), ('EQ',e,q), ('QE',q,e), ('E',e), ('蓄',a),
             ('莲先置',), ('先置 EQ',), ('先置 Q',), ('E蓄Q',e,a,q),
             ('先 E · 快蓄 Q',w.cast('aim', '.ganyu.status.ganyu-c6 > 0'),q),
             ('先 Q · E蓄',e,a))[s.start]
    w.put(*begin)
    if s.start in (5,6,7,9,10):
        w.pre = {5:[e],6:[e,q],7:[q],9:[e],10:[q]}[s.start]
    if w.team.goal == 'melt':
        no_aura = '.element.t0.pyro == 0 && .element.t0.burning == 0'
        paced = (f'if {no_aura} {{ wait(20); }}',)
        guard = '.element.t0.pyro > 0 || .element.t0.burning > 0'
        gated = ('火底蓄', w.cast('aim', guard))
    else:
        paced = ('if .element.t0.frozen == 0 { wait(10); }',)
        gated = ('满莲蓄', w.cast('skill', '.ganyu.skill.charge > 1'), a)
    ready = '.ganyu.status.ganyu-c6 > 0'
    quick = ('E快蓄', e, w.cast('aim', ready)) if w.b.cons == 6 else ('E蓄', e, a)
    # A charge takes time to reach the target. The state at the instant
    # of the input is only a candidate signal, never a forced reaction.
    if w.team.goal == 'melt':
        if 'xiangling' in w.team.names:
            timed = ('旋火轮内蓄', w.cast('aim', '.status.xianglingburst > 104 || '
                                         f'({ready} && .status.xianglingburst > 20)'))
        else:
            timed = ('等燃烧蓄', 'if .element.t0.burning == 0 { wait(24); }', a)
        paced_e = ('缺火底先蓄', w.cast('skill', f'.ganyu.skill.ready && ({guard})'), a)
    else:
        timed = ('冻结蓄 · 否则 E蓄', w.cast('skill', '.element.t0.frozen == 0 && .ganyu.skill.ready'), a)
        paced_e = ('E 快蓄补蓄',e,w.cast('aim', ready),a)
    phrases = (('蓄', a), ('E蓄',e,a), ('蓄E',a,e), ('蓄Q',a,q),
               ('等底蓄',*paced,a), gated, ('E等底蓄',e,*paced,a), quick, timed, paced_e)
    for idx, count in [(s.left,s.times+1),(s.right,s.length+1)]:
        for _ in range(count):
            w.put(*phrases[idx])
    endings = (('',), ('Q',q), ('E',e),('E蓄',e,a),('Q蓄',q,a),
               ('快蓄', w.cast('aim', '.ganyu.status.ganyu-c6 > 0')),
               ('E 快蓄 Q',e,w.cast('aim',ready),q),('Q E快蓄',q,e,w.cast('aim',ready)))
    w.put(*endings[s.end])


def keqing(w):
    s = w.seq
    a, e, q = w.cast('attack'), w.e, w.q
    if s.start == 6:
        w.pre = [e]
    w.put(*(('EQE',e,q,e), ('QEE',q,e,e), ('EEQ',e,e,q),
            ('EAEQ',e,a,e,q), ('EAQ E',e,a,q,e), ('A EQE',a,e,q,e),
            ('前置 E · QE',q,e))[s.start])
    for kind, size in [(s.left,s.times+1),(s.right,s.length+1)]:
        n = (1,2,3,4,1,2,2)[kind]
        for i in range(size):
            if kind == 6:
                w.put('2A',w.cast('attack:2'))
                continue
            ac = (w.cast(attack(n))+' '+w.cast('attack', '.keqing.normal == 1')
                  +' '+w.cast('charge'))
            if kind == 4:
                ac += ' keqing jump;'
                if 'xianyun' in w.team.names:
                    ac += ' if .airborne { keqing high_plunge; }'
            if kind == 5:
                w.add(e,e)
            w.put(('EE' if kind==5 else '')+norm(n)+'Z'+('跳' if kind==4 else ''),
                  f'if .stam >= 26 {{ {ac} }} else {{ keqing attack:2; }}')
    w.put(*(('',),('EE',e,e),('Q',q),('EQE',e,q,e),
            ('再 AZ','if .stam >= 26 { keqing attack; if .keqing.normal == 1 { keqing attack; } keqing charge; }'))[s.end])


# 0..7 and ends 0..4 are frozen so historical scripts stay reproducible.
# A charged third E can land just outside the 60-frame C6 status. Check
# the actual cooldown on that cast. Never force a queued cast with no charge.
XIAO_PHRASES = (
    '落','A落','落E','落EE','落EEE（仅窗内）','A落EE','E落','AE落E',
    '落EEE','低落EEE','A落EEE','低落EE','低落','A低落','AZ落','A低落EEE',
    'AZ落EEE','落EEE再A','低落EEE再A','落EE再A','低落E','AZ低落',
)
XIAO_REPEATS = (0,0,1,2,3,2,0,1,3,3,3,2,0,0,0,3,3,3,3,2,1,0)
XIAO_LOW = frozenset((9,11,12,13,15,18,20,21))


def xiao(w):
    s = w.seq
    count = (2,1,3,0,2,1,0,2,1,0,3)[s.start]
    early = (0,0,0,0,1,2,3,0,0,0,0)[s.start]
    w.pre.extend(repeat(w.e,early))
    title = ('前置 '+'E'*early+' · ' if early else '')+'E'*count
    w.add(*repeat(w.e,count))
    if s.start >= 7:
        # Give in-flight particles time to arrive just before the burst.
        close = '.xiao.onfield && .xiao.burst.ready == 0 && .xiao.burst.cd < 75 && .xiao.energy + 28 >= .xiao.energymax'
        w.add(w.cast('attack',close), w.cast('attack',close), 'if '+close+' { wait(15); }')
        title += '接球'
    w.names.append(title+'Q')
    w.add('if .xiao.burst.ready {',w.cast('burst'))

    def one(kind, guard):
        lines = []
        if kind in (1,5,7,10,13,15):
            lines.append(w.cast('attack'))
        if kind in (14,16,21):
            lines.append(w.cast('attack, charge', '.stam >= 30'))
        if kind in (6,7):
            lines.append(w.e)
        lines.append(w.cast('jump, low_plunge' if kind in XIAO_LOW else 'jump, high_plunge'))
        if w.b.cons >= 6:
            check = '.xiao.status.xiao-c6 > 0 && .xiao.skill.ready'
            if XIAO_REPEATS[kind] == 3 and kind != 4:
                # If this landing never triggered C6, do not consume a normal
                # charge intended for the following opening. After the first
                # two free casts, make the third conditional on a real charge.
                lines.extend(['if '+check+' {', w.cast('skill'), 'if '+check+' {',
                              w.cast('skill'), w.e, '}', '}'])
            else:
                lines.extend(repeat(w.cast('skill', check), XIAO_REPEATS[kind]))
        if kind in (17,18,19):
            lines.append(w.cast('attack'))
        w.add('if .xiao.status.xiaoburst > '+str(guard)+' {',*lines,'}')

    def phrase(kind):
        if s.start < 5 and s.end < 5 and s.left < 8 and s.right < 8:
            # Preserve the exact legend of an archived sequence.
            return ('落','A落','落E','落EE','落EEE','A落EE','E落','AE落E')[kind]
        if w.b.cons >= 6 or kind == 6:
            return XIAO_PHRASES[kind]
        if kind == 7:
            return 'AE落'
        return XIAO_PHRASES[kind].replace('E','').replace('（仅窗内）','')

    for i in range(1+s.times):
        one(s.left,90)
        w.names.append(phrase(s.left))
    for i in range(2+s.length):
        one(s.right,70)
        w.names.append(phrase(s.right))
    if s.end < 4:
        cutoff = (45,95,155,55)[s.end]
        w.add(f'while .xiao.status.xiaoburst > {cutoff} {{')
        one(s.right,cutoff-1)
        w.add('}')
        w.names.append(f'续至余{cutoff}帧')
    if s.end in (2,3):
        w.put('E',w.e)
    if s.end >= 5:
        # Choose a separate finisher for the remaining burst duration,
        # e.g. EEE in the early buff window, then EE, then unbroken plunges.
        kind, cutoff = ((0,58),(3,90),(8,120),(9,106),(12,53),(1,72),
                        (11,80),(8,56),(9,55),(17,118),(18,110))[s.end-5]
        w.add(f'while .xiao.status.xiaoburst > {cutoff} {{')
        one(kind,cutoff-1)
        w.add('}')
        w.names.append(f'续{phrase(kind)}至余{cutoff}帧')
    w.add('} else { xiao attack:3; }')


def xianyun(w):
    s = w.seq
    def leap(n):
        return skill('xianyun', w.particles, f'skill:{n}, high_plunge')
    start = (1,3,1,3,2,2,0)[s.start]
    if start:
        first = leap(start)
        title = 'E'*start+'落'
        if s.start in (2,3,5):
            w.put('Q'+title,w.q,first)
        else:
            w.put(title+'Q',first,w.q)
    else:
        w.put('Q',w.q)
    for t, n in [(s.left,1+s.times),(s.right,1+s.length)]:
        for _ in range(n):
            block = []
            if t in (1,5):
                block.append(w.cast('attack'))
            if t >= 2:
                block.append(leap((1,2,3,1)[t-2])+' else {')
            block.append('if .xianyun.status.xianyun-airborne-buff > 90 '
                         '{ xianyun jump, high_plunge; } else { xianyun attack:2; }')
            if t >= 2:
                block.append('}')
            w.put(('落','A落','E落','EE落','EEE落','AE落')[t], *block)
    w.put(*(('',),('E落',leap(1)),('三E落',leap(3)),('Q',w.q))[s.end])


def yelan(w):
    s = w.seq
    a, e, q = w.cast('attack'), w.e, w.q
    barb = w.cast('aim', '.yelan.breakthrough')
    if s.start == 6:
        w.pre = [e]
    w.put(*(('EQ',e,q), ('QE',q,e), ('EAEQ',e,a,e,q), ('QAE',q,a,e),
            ('破局EQ',barb,e,q),('EQE',e,q,e),('前置 E · Q',q))[s.start])
    for kind, n in [(s.left,1+s.times),(s.right,1+s.length)]:
        shots = (2,3,4,5,2,3,2)[kind]
        for _ in range(n):
            inp = [w.cast(attack(shots))]
            if kind in (4,5):
                inp += [e]
            if kind == 6:
                inp += [barb]
            w.put(norm(shots)+('E' if kind in (4,5) else '破局' if kind==6 else ''),*inp)
    w.put(*(('',),('E',e),('破局',barb),('E破局',e,barb),('五箭',w.cast('attack:5')))[s.end])


def quick(w):
    s = w.seq
    n = w.name
    a,e,q = w.cast('attack'),w.e,w.q
    if n == 'zhongli':
        hold = skill(n,w.particles,'skill[hold=1]')
        if s.start == 5:
            w.pre.append(hold)
        w.put(*(('长EQ',hold,q),('短EQ',e,q),('Q长E',q,hold),('Q短E',q,e),
                ('长E',hold),('先盾后Q',q))[s.start])
    else:
        if s.start == 5:
            w.pre.append(e)
        w.put(*(('EQ',e,q),('E',e),('EAQ',e,a,q),('AEQ',a,e,q),('Q 或 E',q+' else { '+e+' }'),
                ('前置 E · Q',q),('E三A Q',e,w.cast('attack:3'),q))[s.start])
    for kind, size in [(s.left,1+s.times),(s.right,1+s.length)]:
        for _ in range(size):
            if kind < 3:
                w.put(norm(kind+2),w.cast(attack(kind+2)))
            elif kind in (3,4,5):
                length = kind - 2
                reset = w.cast('attack',f'.{n}.normal == 1') if n != 'qingping' else ''
                w.put(norm(length)+'Z',
                      f'if .stam >= 51 {{ {w.cast(attack(length))} {reset} {w.cast("charge")} }} '
                      f'else {{ {w.cast("attack:2")} }}')
            elif kind == 6:
                w.put('3A闪',w.cast('attack:3'),w.cast('dash', f'.stam >= 30 && .{n}.dash.cd == 0'))
            elif kind == 7:
                w.put('3AZ闪',w.cast('attack:3'), w.cast('attack', '.pingmo.normal == 1'),
                      w.cast('charge, dash', '.stam >= 78'))
            else:
                w.put(('A落','三A落')[kind-8],w.cast(attack(1 if kind==8 else 3)),
                      w.cast('jump, high_plunge', '.pingmo.status.xianyun-airborne-buff > 36'))
    if n == 'pingmo' and s.end == 4 and w.b.cons >= 6:
        w.put('补附魔', *repeat(w.cast('attack', '.pingmo.status.pingmo-c6-infusion > 28'),5))
    else:
        w.put(*(('',),('E',e),('Q',q),('EQ',e,q),('3A',w.cast('attack:3')))[s.end])



def stars(w):
    s, b = w.seq,w.b
    n = w.name
    e,q = w.e,w.q
    held = 'skill[hold=1]' if n == 'mitya' else f'skill[hold=1,particles={w.particles},particle_delay=100]'
    hold = w.cast(held, f'.{n}.skill.cd == 0')
    if n == 'anastasya':
        if s.start == 3:
            w.pre = [hold]
        w.put('荣耀', hold)
        if s.start in (1,2):
            w.put(norm(s.start), w.cast(attack(s.start)))
        w.put('Q','if .anastasya.glory && .anastasya.burst.ready {', w.cast('burst'))
        if b.cons >= 6:
            w.put('六命追击',w.cast('skill','.anastasya.skill.cd > 0 && .anastasya.skill.ready'))
        # Per the current preview a regular normal shortens all three seals.
        # The release check is event-based, so a changed lock time or skipped
        # hit cannot force a plain tap into a purported annihilation.
        hits = 7+s.times%4
        w.put(norm(hits),w.cast(attack(hits)))
        for _ in range(1+s.left):
            w.add(w.cast('attack', '.anastasya.skill.ready == 0'))
        w.put('裁灭', 'if .anastasya.skill.ready && .anastasya.paused {',w.cast('skill:3'),'}')
        if s.times == 4 and b.cons >= 6:
            # If the bonus C6 tap was still available when we started the
            # three presses, the third press can be release 2. A teammate
            # swap at that moment would itself become the third release.
            w.put('二段后补裁灭', w.cast('skill',
                  '.anastasya.paused && .anastasya.release-stage == 2'))
        if s.right:
            length = s.right+s.length
            w.put(norm(length),w.cast(attack(length)))
        w.add('} else {', w.cast(attack(3+s.end*2)), '}')
        return
    if n == 'danica':
        if b.cons >= 2:
            w.put('首轮清扫', 'if firstdrive {',w.cast('charge'), 'firstdrive = 0;', '} else {')
        w.put('定锚', q if s.start == 1 else '', e)
        if b.cons >= 2:
            w.add('}')
        if s.start in (0,1):
            w.put('Q',q)
        for step,(kind,size) in enumerate([(s.left,1+s.times),(s.right,1+s.length)]):
            for turn in range(size):
                hits = (4,2,3,1,2)[kind]
                if step == 0 and turn == 0 and b.cons < 2:
                    hits = max(3, hits)
                w.put(norm(hits)+'E',w.cast(attack(hits)),e)
                if step == 0 and turn == 0 and s.start == 2:
                    w.put('Q', q, e)
                if kind == 4:
                    w.add(e)
            if step == 0 and s.start == 3:
                w.put('Q',q,e)
        w.put(*(('',),('E',e),('AE',w.cast('attack'),e),('双 AE',w.cast('attack'),e,w.cast('attack'),e))[s.end])
        return
    w.put(*(('过载 Q',hold,q), ('Q 过载',q,hold), ('稳态 Q',e,q),
            ('过载 QZ',hold,q,w.cast('charge')),('过载 A Q',hold,w.cast('attack'),q))[s.start])
    for t,size in [(s.left,1+s.times),(s.right,1+s.length)]:
        for _ in range(size):
            if t == 5:
                w.put('3A',w.cast('attack:3'))
            else:
                count = (1,2,3,2,1)[t]
                duration = ('','','','[duration=210]','[duration=330]')[t]
                w.put(norm(count)+'Z'+duration.replace('[duration=', '·').replace(']','帧'),
                      w.cast(attack(count)),w.cast('charge'+duration,'.stam >= 51'))
    w.put(*(('',),('Q',q),('Z',w.cast('charge','.stam >= 51')),('3A',w.cast('attack:3')))[s.end])


def ayaka(w):
    s = w.seq
    dash = w.cast('dash','.stam >= 12')
    na = w.cast('attack')
    az = w.cast('attack, charge','.stam >= 22')
    e,q = w.e,w.q
    # A pre-cast can recover cooldown while the supports do their setup.
    if s.start == 6:
        w.pre.append(e)
        w.names.append('前置 E')
    opening = (('冲 A E Q', dash,na,e,q), ('冲 E A Q',dash,e,na,q), ('E 冲 A Q',e,dash,na,q),
               ('冲 A Q E',dash,na,q,e), ('冲 AZ E Q',dash,az,e,q), ('冲 E Q',dash,e,q),
               ('冲 A Q',dash,na,q), ('冲 A E AZ Q',dash,na,e,az,q))
    w.put(*opening[s.start])
    for part,count in ((s.left,s.times+1),(s.right,s.length+1)):
        # Cryo infusion expires. Reapply before a fresh block and every two
        # charged strings. Probe E on actual readiness to exploit C1 refunds.
        for i in range(count):
            if i%2==0 or part in (5,6):
                w.put('冲',dash)
            m = (1,2,3,4,4,1,2,3)[part]
            normal = attack(m)
            if part in (4,7):
                w.put(norm(m),w.cast(normal))
            else:
                w.put(norm(m)+'Z',f'if .stam >= 22 {{ {w.cast(normal+", charge")} }} else {{ {na} }}')
            if part in (2,5,6,7) or i==count-1:
                w.put('查 E', e)
    w.put(*[('',),('再 E',e),('冲 AZ',dash,az),('E 后补 Q',e,q),('冲 E AZ',dash,e,az),
            ('冲 A Q',dash,na,q)][s.end])


BUILDERS = dict(kamisatoayaka=ayaka,hutao=hutao,yanfei=yanfei,ganyu=ganyu,xiao=xiao,xianyun=xianyun,
                keqing=keqing,yelan=yelan,pingmo=quick,qingping=quick,zhongli=quick,
                anastasya=stars,danica=stars,mitya=stars)


def compose(team, plan, particles):
    seq = decode(team,plan)
    w = Writer(team,plan,particles,seq)
    if len(plan.rotation) > 14:
        from .duet import driver
        driver(w)
    else:
        BUILDERS[w.name](w)
    pre, lines, title = w.finish()
    order = ORDERS[plan.rotation[0]]
    # Split at *statement* boundaries only. Keep a sealed character guard
    # and its closing brace together. E and its mandatory plunge also stay
    # together. Each resulting visit can have its own normal-attack trigger.
    wave = ' || '.join(f'.{n}.status.{n}burst > 0' for n in ('yelan','xingqiu')
                       if n in team.names)
    visits = []
    front, back = [], []
    for pos,slot in enumerate(order):
        n = team.names[slot]
        block = support(n, plan.members[slot], plan.rotation[slot+1], particles, '')
        if n != 'anastasya' and seq.split and (seq.split-1)%3 == pos:
            mode = (seq.split-1)//3
            if mode == 0 and pos > 0 and len(block)>1:
                front.append((slot,block[:1]))
                block=block[1:]
            if mode == 1 and pos < 2 and len(block)>1:
                back.append((slot,block[-1:]))
                block=block[:-1]
            if mode == 2 and pos < 2 and n in (
                    'bennett','xingqiu','yelan','ganyu','shenhe','zhongli','sucrose','faruzan'):
                back.append((slot,[skill(n,particles)]))
        visits.append((slot,block))
    visits = front+visits+back
    body = list(pre)
    for slot,block in visits:
        body.extend(block)
        n = team.names[slot]
        if wave and seq.weave & (1 << (slot-1)) and n != 'anastasya':
            body.append(cast(n,'attack',f'.{n}.onfield && ({wave})'))
    body.extend(lines)
    steps = ([0] if pre else [])+[i for i,_ in visits]+[0]
    label = dict(order=steps,field=title,wave=bool(seq.weave),split=bool(front or back),
                 weaveSlots=[i for i in (1,2,3) if seq.weave & (1 << (i-1))],
                 composed=True)
    if len(plan.rotation) > 14:
        from .duet import chain, tag
        label.update(mode=tag(plan.rotation), phrases=len(chain(plan.rotation)))
    return team.names[steps[0]],body,label
