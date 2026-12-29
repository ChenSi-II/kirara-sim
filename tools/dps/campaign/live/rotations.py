"""Compose playable GCSL blocks. Search changes player inputs only."""
from itertools import permutations

from .support_moves import extra_block, first_extra, size

ORDERS = list(permutations((1, 2, 3)))
START = (0, 0, 0, 0, 0, 0)
ASSUMED_PARTICLES = frozenset(('pingmo','qingping','anastasya','danica'))
DRIVERS = {
    'kamisatoayaka': ('冲刺 A E Q · 4 组双普重', '冲刺 E A Q · 3 组普重', 'E 冲刺 A Q · 3 组三普重',
                      '冲刺 A Q E · 双普重', '冲刺重击 EQ · 重击收尾', '冲刺 E Q · 再 E'),
    'anastasya': ('荣耀 · 10 普裁灭', '荣耀 · 8 普裁灭', '荣耀 · 12 普裁灭',
                  '荣耀 · 9 普裁灭追击', '荣耀 · 10 普裁灭追击'),
    'mitya': ('过载 · 双普重', '过载 · 先引爆再普重', '过载 · 三普重',
              '稳态 · 短轴', '过载 · 四组普重', '过载 · 长按重击',
              '前置过载 · 重击 Q 重击', '前置过载 · 重击 Q 连续重击'),
    'danica': ('定锚 · 四普起步', '定锚 · 连续普攻穿插战技', '定锚 · 先 Q 后 E',
               '定锚 · 短轴', '定锚 · 首次荡除后爆发'),
    'ganyu': ('Q · 4 蓄', 'E 接 Q · 5 蓄', '纯蓄力 · 4 蓄', 'Q · 3 蓄', 'Q · 6 蓄',
              '纯蓄力 · 6 蓄', '3 蓄收尾 Q', 'Q · 双莲速切',
              'E 接 Q · 4 蓄', '先蓄后莲 · 5 蓄', '双莲穿插 · 3 蓄'),
    'yanfei': ('Q 重 E 重 · 2 普重', 'Q 重 E 重 · 3 普重', 'E 重 Q 重 · 2 普重', 'Q 重 · 2 普重穿 E',
               'Q 重 E 重 · 1 普重', 'E 重 Q 重 · 3 普重', 'Q 重 · 2 普重延长', '满印检查 · 普重',
               '2AZ · 无水补 A', 'AZ · 无水补 A', '3AZ · 无水补 A', '2AZ · 无水补 A 短轴',
               '1 普重冲 · 中段 E', '2 普重冲 · 中段 E', '满印检查 · 交替重击', '3 普重 · 短轴',
               'QZ EZ · AZ × 6 · EZ', 'QAZ EAZ · AZ × 6 · EAZ', 'QZ EZ · AZ × 6 · EZ AZ',
               'QZ EAZ · AZ × 6 · EAZ', 'QAZ EAZ · 2AZ × 5 · EAZ', 'QAZ EAZ · 3AZ × 3 · EAZ',
               'QAZ EAZ · AZ × 5', 'QAZ EAZ · 2AZ × 4', 'QAZ EAZ · 3AZ × 3',
               '双 E · AZ 等命中', '双 E · 2AZ 等命中', '双 E · AZ 缺水补 A',
               '双 E · 满印优先', '双 E · 交替 AZ 与 2AZ', 'QZ EZ · AZ × 7 · EZ',
               'QAZ EAZ · AZ × 6 · EZ AZ', 'QZ EAZ · AZ × 5', 'QZ EZ · AZ × 7',
               'QZ EAZ · AZ × 6', 'QAZ EAZ · AZ × 6', '双 E · 仅 Q 内 AZ',
               '双 E · QZ 后 AZ 等命中', '双 E · QZ 后交替 AZ', '双 E · 2AZ × 4 后等 E'),
    'hutao': ('2 普重冲', '1 普重冲', '2 普重跳', '1 普重跳', '2 普重冲 · 收尾 Q',
              '1 普重冲 · 收尾 Q', '长轴 2 普重冲', '短轴 1 普重冲'),
    'xiao': ('双 E · 连续高落', '双 E · 织入普攻', '单 E · 连续高落', '双 E · 短轴', '双 E · 末段 E',
             '奋羽 · 高落接双 E', '奋羽 · 高落接 E', '奋羽 · 连续穿梭', '奋羽 · 短轴穿梭'),
    'keqing': ('E Q E · 5 普重', 'Q 双 E · 5 普重', 'E Q E · 4 普重', 'E Q E · 3 普重再双 E',
               'Q 双 E · 4 组双普重', 'E Q E · 4 组双普重', 'E Q E · 6 普重'),
    'qingping': ('E Q · 12 普', 'E Q · 4 组普重', 'E Q · 8 普', 'E Q · 6 组普重', 'E Q · 15 普',
                 'E Q · 5 组普重冲', 'E Q · 3 组双普重冲', 'E Q · 连续重击'),
    'pingmo': ('E Q · 12 普', 'E Q · 9 普', 'E Q · 6 普', 'E Q · 15 普', 'E Q · 普重',
               'E Q · 4 组三普冲', 'E Q · 4 组三普重冲', 'E Q · 5 组三普冲'),
    'yelan': ('E Q · 12 普', 'Q E · 9 普', 'E Q · 6 普', 'E Q · 15 普', 'E Q · 穿插蓄力'),
    'zhongli': ('长 E Q · 普攻', '短 E Q · 共鸣', '长 E Q · 速切', 'Q 短 E · 普攻', '长 E Q · 站场'),
    'xianyun': ('E 落 Q · 追落', '三 E 落 Q · 追落', 'Q 三 E 落 · 短轴', 'Q 单 E 落 · 追落', 'E 落 Q · 速切',
                '三 E 落 Q · 连续三 E 落', '单 E 落 Q · 连续单 E 落'),
}
PLUNGE = ('普重下落', '普攻下落', '双普下落', '普重下落 · 收尾 Q', '双普重下落', '普攻下落 · 收尾 Q')
MELT = ('旋火轮窗口 · 收莲', '旋火轮窗口 · 纯蓄', '火底检查 · 4 蓄', '火底检查 · 6 蓄',
        '前置冰莲 · 后置挂火', '前置 Q · 后置挂火', '留火底 · 4 蓄')


def drivers(team):
    if team.key == 'stream':
        return DRIVERS['pingmo'] + ('普攻接下落', '三普接下落')
    if team.key == 'kindling':
        return DRIVERS['ganyu'] + ('燃烧 · 收莲', '燃烧 · 纯蓄', *MELT[2:])
    if team.goal == 'melt':
        return DRIVERS['ganyu'] + MELT
    return PLUNGE if team.goal == 'plunge-vape' else DRIVERS[team.names[0]]


def dimensions(team):
    return (len(ORDERS), len(drivers(team)), *(size(name) for name in team.names[1:]),
            2 if {'xingqiu', 'yelan'}.intersection(team.names) else 1)


def cast(n, seq, cond=None):
    text = f'{n} {seq};'
    return f'if {cond} {{ {text} }}' if cond else text


def skill(n, particles, seq='skill'):
    if n in ASSUMED_PARTICLES:
        hold = 'hold=1,' if 'hold=1' in seq else ''
        seq = f'skill[{hold}particles={particles},particle_delay=100]'
    return cast(n, seq, f'.{n}.skill.ready')


def support(n, b, variant, particles, wave):
    e = skill(n, particles)
    q = cast(n, 'burst', f'.{n}.burst.ready')
    atk = cast(n, 'attack')
    if n == 'zhongli':
        hold = skill(n, particles, 'skill[hold=1]')
        blocks = ([hold, q] if b.cons >= 4 else [hold],
                  [hold] if b.cons >= 4 else [hold, q], [e, q])
    elif n == 'xianyun':
        leap = skill(n, particles, 'skill, high_plunge')
        triple = skill(n, particles, 'skill:3, high_plunge')
        blocks = ([leap, q], [triple, q], [q, leap])
    elif n == 'chiori':
        ee = skill(n, particles, 'skill, skill')
        blocks = ([ee], [q, ee], [e, q])
    elif n == 'fischl':
        refill = cast(n, 'burst', '.fischl.oz == 0 && .fischl.burst.ready')
        blocks = ([e, refill], [q, e], [refill, e])
    elif n == 'shenhe':
        hold = skill(n, particles, 'skill[hold=1]')
        blocks = ([q, hold], [hold, q], [e, q, hold] if b.cons >= 1 else [e, q])
    elif n == 'pingmo':
        # Do not reset the upgraded field with E before the burst animation.
        blocks = ([e, q], [e, q, cast(n, 'attack:3')], [e, atk, q])
    elif n == 'qingping':
        blocks = ([e, q], [e], [e, atk, q])
    elif n == 'yelan':
        double = [e, q, e] if b.cons else [e, atk, q]
        finish = [cast(n, 'attack:5')] if b.cons >= 6 else []
        # Preserve a C5 rotation when buying C6. Extra arrows compete with
        # the driver's field time and must not be forced into every option.
        blocks = ([e, q, *finish], [q, e], [*double, *finish], [e, q], double)
    elif n == 'furina':
        blocks = ([e, q], [q, e], [q, e, cast(n, 'attack:6')] if b.cons >= 6 else [e, q, atk])
    elif n == 'xingqiu':
        blocks = ([q, e, e], [e, q, e], [q, atk, e])
    elif n == 'faruzan':
        blocks = ([q], [e, q], [e, cast(n, 'aim'), q])
    elif n == 'bennett':
        blocks = ([e, q], [q, e], [e, q, atk])
    elif n == 'xiangling':
        blocks = ([q, e], [e, q], [e, atk, q])
    elif n == 'sucrose':
        blocks = ([e, atk], [e, q], [atk, e, e])
    elif n == 'dehya':
        blocks = ([e, e], [e], [e, atk, e])
    elif n == 'mona':
        blocks = ([e, q], [q, e], [e, cast(n, 'attack:2'), q])
    elif n in ('charlotte', 'kirara'):
        blocks = ([e, q], [q, e], [e])
    elif n == 'ningguang':
        blocks = ([e, q, e], [e, q, cast(n, 'charge')], [q, e])
    elif n == 'ganyu':
        blocks = ([e, q], [q, e, cast(n, 'aim')], [e, q, cast(n, 'aim'), e])
    elif n == 'valeriy':
        ec = skill(n, particles, 'skill, charge')
        blocks = ([ec, q], [q, ec], [ec])
    elif n == 'anastasya':
        # Mercy seals the character on exit. Only swap back when legal.
        blocks = ([e, q], [e], [e, q, atk])
        return ['if .anastasya.sealed == 0 {', *blocks[variant], '}']
    elif n in ('mitya', 'danica'):
        blocks = ([e, q], [q, e], [e])
    elif n in ('nahida', 'escoffier', 'nicole'):
        blocks = ([e, q], [q, e], [e])
    else:
        blocks = ([e], [q, e], [e, q])
    out = (extra_block(n, b, variant, particles, cast, skill)
           if variant >= first_extra(n) else list(blocks[variant]))
    if wave:
        out.append(cast(n, 'attack', f'.{n}.onfield && ({wave})'))
    return out


def field(team, b, k, particles):
    n = team.names[0]
    e = skill(n, particles)
    q = cast(n, 'burst', f'.{n}.burst.ready')
    def a(s):
        return cast(n, s)
    if n == 'kamisatoayaka':
        dash = cast(n, 'dash', '.stam >= 12')
        na = a('attack')
        def charged(m):
            return cast(n, f'attack:{m}, charge', '.stam >= 22')
        opens = ([dash,na,e,q],[dash,e,na,q],[e,dash,na,q],[dash,na,q,e],
                 [dash,charged(1),e,q],[dash,e,q])
        out = list(opens[k])
        for i in range((4,3,3,4,4,5)[k]):
            if i in (0,2):
                out.append(dash)
            out.append(charged((2,1,3,2,1,2)[k]))
            if i==2 or k==5:
                out.append(e)
        return out+[e,na]
    if n == 'anastasya':
        # The C6 strike is available before the party is unsealed. Once
        # released, the next three taps instead consume the three releases.
        hold = f'skill[hold=1,particles={particles},particle_delay=100]'
        out = [cast(n, hold, '.anastasya.skill.cd == 0'),
               'if .anastasya.glory && .anastasya.burst.ready {', a('burst')]
        if b.cons >= 6:
            out.append(cast(n, 'skill', '.anastasya.skill.cd > 0 && .anastasya.skill.ready'))
        out += [a(f'attack:{(10,8,12,9,10)[k]}'),
                'if .anastasya.skill.ready && .anastasya.paused {', a('skill:3'), '}']
        if k >= 3:
            out += [a('attack:3' if k == 3 else 'attack:5')]
        return [*out, '} else { anastasya attack:5; }']
    if n == 'mitya':
        if k in (6, 7):
            return [a('charge'), q, a('charge' if k == 6 else 'charge:5')]
        hold = 'skill[hold=1]'
        start = e if k == 3 else cast(n, hold, '.mitya.skill.cd == 0')
        out = [start, q]
        if k == 3:
            return [*out, a('attack:6')]
        if k in (1, 5):
            out.append(a('charge' if k == 1 else 'charge[duration=330]'))
        seq = 'attack:3, charge' if k == 2 else 'attack:2, charge'
        return out + [f'if .stam >= 55 {{ {a(seq)} }} else {{ mitya attack:3; }}'] * (3,2,3,0,4,1)[k]
    if n == 'danica':
        # C2's special charge is legal only within six seconds of the
        # opening guard on her first swap. Never request it on later visits.
        out = []
        if b.cons >= 2:
            out += ['if firstdrive {', a('charge'), 'firstdrive = 0;', '} else {']
        out += [q, e] if k == 2 else [e]
        if b.cons >= 2:
            out += ['}']
        if k != 4:
            out += [q]
        for i, length in enumerate(((4,2,2,1,1), (2,2,2,1,1,1,1), (4,2,2,1,1),
                                    (4,2,2), (4,2,2,1,1))[k]):
            out += [a(f'attack:{length}'), e]
            if i == 0 and k == 4:
                out += [q, e]
        return out
    if n == 'ganyu':
        if k in (15, 16, 17):
            # Apply Cryo before setting up the Pyro aura, or omit intervening
            # Cryo actions. Let off-field Pyro re-establish after the arrow.
            out = []
            for i in range(4):
                if i and k == 15:
                    out.append(e)
                out += ['if .element.t0.pyro == 0 && .element.t0.burning == 0 { wait(20); }',
                        a('aim')]
            return out
        if k >= 11:
            out = []
            if k == 11 or k == 12:
                if 'xiangling' not in team.names:
                    for i in range(5):
                        if k == 11 and i in (0, 3):
                            out.append(e)
                        out += ['if .element.t0.pyro == 0 && .element.t0.burning == 0 { wait(30); }',
                                a('aim')]
                    return out
                for _ in range(5):
                    out.append('if .status.xianglingburst > 145 {')
                    if k == 11:
                        out.append(e)
                    out += [a('aim'), '}']
                return out + ['if .status.xianglingburst == 0 { ganyu aim; }']
            for i in range(4 if k == 13 else 6):
                if i < 2:
                    out.append(e)
                out += ['if .element.t0.pyro == 0 && .element.t0.burning == 0 { wait(18); }', a('aim')]
            return out
        if k == 8:
            return [e, q, a('aim')] + [e, a('aim')]*3
        if k == 9:
            return [q, a('aim')] + [e, a('aim')]*4
        if k == 10:
            return [e, a('aim'), q, e, a('aim'), e, a('aim')]
        count = (4, 5, 4, 3, 6, 6, 3, 2)[k]
        lines = [e, q] if k == 1 else [q] if k not in (2, 5, 6) else []
        for i in range(count):
            if k != 1 or i:
                lines.append(e)
            lines.append(a('aim'))
        return lines + ([q] if k == 6 else [])
    if n == 'yanfei':
        if k >= 16:
            return yanfei_weave(k)
        if k >= 12:
            out = [a('attack'), cast(n, 'burst, charge', '.yanfei.burst.ready')]
            for i in range((6, 5, 5, 3)[k-12]):
                if i == 2:
                    out.append(cast(n, 'skill, charge', '.yanfei.skill.ready'))
                out.append(a(f'attack:{(1, 2, 1, 3)[k-12]}'))
                if k == 14:
                    out.append(cast(n, 'attack', '.yanfei.seal-count < 4'))
                if k in (12, 13):
                    out.append('if .stam >= 65 { yanfei charge, dash; } else { yanfei charge; }')
                else:
                    out.append(a('charge'))
            return out
        if k >= 8:
            out = [a('attack'), cast(n, 'burst, attack, charge', '.yanfei.burst.ready'),
                   cast(n, 'skill, attack, charge', '.yanfei.skill.ready')]
            for _ in range((4, 5, 4, 3)[k-8]):
                out.append(a(f'attack:{(2, 1, 3, 2)[k-8]}'))
                out.append('if .element.t0.hydro == 0 { yanfei attack; }')
                out.append(a('charge'))
            return out
        hits = (2, 3, 2, 2, 1, 3, 2, 2)[k]
        combos = (4, 4, 4, 5, 5, 3, 6, 4)[k]
        qc = cast(n, 'burst, charge', '.yanfei.burst.ready')
        ec = cast(n, 'skill, charge', '.yanfei.skill.ready')
        out = [ec, qc] if k in (2, 5) else [qc, ec] if k not in (3, 6) else [qc]
        for i in range(combos):
            if i == 2 and k in (3, 6):
                out.append(ec)
            if k == 7:
                out.extend([a('attack:2'), cast(n, 'attack', '.yanfei.seal-count < 4'), a('charge')])
            else:
                out.append(a(f'attack:{hits}, charge'))
        return out
    if n == 'hutao':
        out = ['if .hutao.skill.ready {', a('skill')]
        if team.goal == 'plunge-vape':
            base = 'attack:2' if k in (2, 4) else 'attack'
            if k in (0, 3, 4):
                base += ', charge'
            for _ in range(6):
                out.append(f'if .hutao.status.xianyun-airborne-buff > 105 {{ hutao {base}; '
                           'if .hutao.status.xianyun-airborne-buff > 24 { hutao jump, high_plunge; } '
                           '} else { hutao attack, charge; }')
            if k in (3, 5):
                out.append(q)
        else:
            count = (8, 9, 7, 8, 7, 8, 9, 7)[k]
            prefix = 'attack:2' if k in (0, 2, 4, 6) else 'attack'
            jump = a(prefix + ', charge, jump')
            dash = a(prefix + ', charge, dash')
            if k in (2, 3):
                combo = jump
            elif b.cons:
                combo = dash
            else:
                combo = f'if .stam >= 210 {{ {dash} }} else {{ {jump} }}'
            out.extend([combo] * count)
            if k in (4, 5):
                out.append(q)
        return out + ['} else { hutao attack:2; }']
    if n == 'xiao':
        out = [e] if k == 2 else [e, e]
        if k >= 5:
            out += ['if .xiao.burst.ready {', a('burst'),
                    'while .xiao.status.xiaoburst > ' + ('180' if k == 8 else '60') + ' {',
                    a('jump, high_plunge')]
            for _ in range((2, 1, 3, 3)[k-5]):
                out.append(cast(n, 'skill', '.xiao.status.xiao-c6 > 0 && .xiao.skill.ready'))
            return out + ['}', '} else { xiao attack:3; }']
        seq = 'attack, jump, high_plunge' if k == 1 else 'jump, high_plunge'
        stop = 190 if k == 3 else 80 if k == 4 else 55
        out += ['if .xiao.burst.ready {', a('burst'), f'while .xiao.status.xiaoburst > {stop} {{ xiao {seq}; }}']
        if k == 4:
            out.append(e)
        return out + ['} else { xiao attack:3; }']
    if n == 'keqing':
        seq = 'attack:2, charge' if k in (4, 5) else 'attack, charge'
        out = [q, e, e] if k in (1, 4) else [e, q, e]
        out += [a(seq)] * (5, 5, 4, 3, 4, 4, 6)[k]
        if k == 3:
            out += [e, e, a(seq), a(seq)]
        return out
    if n == 'qingping':
        if k in (5, 6, 7):
            combo = ('attack, charge, dash', 'attack:2, charge, dash', 'charge')[k-5]
            reserve = 78 if k != 7 else 51
            block = f'if .stam >= {reserve} {{ {a(combo)} }} else {{ qingping attack:2; }}'
            return [e, q] + [block] * (5, 3, 5)[k-5]
        combo = 'attack:2, charge' if k in (1, 3) else 'attack'
        return [e, q] + [a(combo)] * (12, 4, 8, 6, 15)[k]
    if n == 'pingmo':
        if k in (8, 9):
            block = [a('attack' if k == 8 else 'attack:3'),
                     cast(n, 'jump, high_plunge', '.pingmo.status.xianyun-airborne-buff > 30')]
            return [e, q] + block*(6 if k == 8 else 4)
        if k in (5, 6, 7):
            seq = 'attack:3, charge, dash' if k == 6 else 'attack:3, dash'
            block = f'if .stam >= 51 {{ {a(seq)} }} else {{ pingmo attack:3; }}'
            return [e, q] + [block]*(5 if k == 7 else 4)
        if k == 4:
            return [e, q] + [a('attack:3, charge')] * 3
        return [e, q, a(f'attack:{(12, 9, 6, 15)[k]}')]
    if n == 'yelan':
        out = [q, e] if k == 1 else [e, q]
        if b.cons:
            out.extend([a('attack'), e])
        if k == 4:
            return out + [a('attack:5, aim'), a('attack:4')]
        return out + [a(f'attack:{(12, 9, 6, 15)[k]}'), e]
    if n == 'zhongli':
        hold = skill(n, particles, 'skill[hold=1]')
        return ([hold, q, a('attack:5')], [e, q, a('attack:3'), e],
                [hold, q, a('attack:2')], [q, e, a('attack:5')], [hold, q, a('attack:9')])[k]
    if n == 'xianyun':
        leap = skill(n, particles, 'skill:3, high_plunge' if k in (1, 2, 5) else 'skill, high_plunge')
        if k in (5, 6):
            block = leap + ' else { xianyun attack:2; }'
            return [leap, q, a('attack')] + [block] * (5 if k == 5 else 8)
        out = [q, leap] if k in (2, 3) else [leap, q]
        for _ in range((6, 6, 4, 7, 3)[k]):
            if b.cons >= 6:
                out.append(leap)
            out.append('if .xianyun.status.xianyun-airborne-buff > 100 { xianyun jump, high_plunge; } else { xianyun attack:2; }')
        return out
    raise ValueError(n)


def yanfei_weave(k):
    """Compare matching openers, direct AZ, and two skills within Brilliance.

    A queued second skill waits for its normal cooldown. No particle grant,
    cooldown reset, change of projectile speed or forced reaction is used.
    If Q is unavailable, keep the field segment shorter to refill energy.
    """
    lead = k not in (16, 18, 19, 30, 32, 33, 34, 36, 37, 38, 39)
    weave_e = k not in (16, 18, 30, 33)
    second = k not in (22, 23, 24, 32, 33, 34, 35)
    num = 2 if k in (20, 23, 26, 39) else 3 if k in (21, 24) else 1
    count = {20:5, 21:3, 22:5, 23:4, 24:3, 26:4, 27:5, 28:5, 29:5,
             30:7, 32:5, 33:7, 38:5, 39:4}.get(k, 6)
    def segment(i):
        size = 1 + i % 2 if k in (29, 38) else num
        lines = [cast('yanfei', 'attack' if size == 1 else f'attack:{size}')]
        if k == 27:
            lines.append(cast('yanfei', 'attack', '.element.t0.hydro == 0'))
        elif k == 28:
            lines.append(cast('yanfei', 'attack', '.yanfei.seal-count < 4'))
        elif k in (25, 26, 37):
            # N1 hits after 22f, N2 after 26f. Delay is added to the
            # earliest legal cancellation (21 or 16 frames respectively).
            lines.append('delay(11);' if k == 26 else 'delay(2);')
        return [*lines, cast('yanfei', 'charge')]
    ez = 'skill, attack, charge' if weave_e else 'skill, charge'
    out = [cast('yanfei', 'attack')] if lead else []
    out += ['if .yanfei.burst.ready {',
            cast('yanfei', 'burst, attack, charge' if lead else 'burst, charge'),
            cast('yanfei', ez, '.yanfei.skill.ready')]
    for i in range(count):
        out.extend(segment(i))
    if second:
        out.append(cast('yanfei', 'skill, charge' if k == 31 else ez))
    if k in (18, 31):
        out.append(cast('yanfei', 'attack, charge'))
    out += ['} else {', cast('yanfei', ez, '.yanfei.skill.ready')]
    for i in range(min(count, 4)):
        out.extend([cast('yanfei', 'attack:2, charge')] if k == 36 else segment(i))
    return [*out, '}']


def script(team, plan, particles):
    if len(plan.rotation) > 6:
        from .composer import compose
        return compose(team, plan, particles)[:2]
    order, driver, *variants, weave = plan.rotation
    wave = ' || '.join(f'.{n}.status.{n}burst > 0' for n in ('yelan', 'xingqiu')
                       if weave and n in team.names)
    slots = ORDERS[order]
    body = []
    pre = team.goal == 'melt' and driver in (15, 16)
    if team.names[0] == 'mitya' and driver in (6, 7):
        pre = True
        body.append(cast('mitya', 'skill[hold=1]'))
    elif pre:
        body.append(skill('ganyu', particles))
        if driver == 16:
            body.append(cast('ganyu', 'burst', '.ganyu.burst.ready'))
    for slot in slots:
        body.extend(support(team.names[slot], plan.members[slot], variants[slot-1], particles, wave))
    body.extend(field(team, plan.members[0], driver, particles))
    return team.names[0 if pre else slots[0]], body


def label(team, plan):
    if len(plan.rotation) > 6:
        from .composer import compose
        return compose(team, plan, 4)[2]
    order, driver = plan.rotation[:2]
    pre = [0] if (team.goal == 'melt' and driver in (15, 16) or
                  team.names[0] == 'mitya' and driver in (6, 7)) else []
    return {'order': [*pre, *ORDERS[order], 0], 'field': drivers(team)[driver], 'wave': bool(plan.rotation[-1])}
