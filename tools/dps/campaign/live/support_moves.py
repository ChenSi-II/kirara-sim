"""Support sequences with bounded particle reception and conditional follow-ups.

The original indices remain fixed so archived GCSL stays byte-identical.
These additional choices use the in-game energy, cooldown and status checks
that the engine exposes. No energy, charge or aura is inserted by the search.
"""
from itertools import permutations

# One token compiles to one complete GCSL statement or guarded block. Split
# visits must never cut a skill from its plunge, or a guard from its body.
RECEIVE = ('E · 接球再 Q', 'E receive')
EXTRA = {
    'xingqiu': (
        ('E · 接球再 Q · 可再 E', 'E receive E'),
        ('Q A E A · 可再 E', 'Q wave E wave E'),
        ('E A Q A · 可再 E A', 'E A Q wave E wave'),
        ('Q E · 接球补 Q · 可再 E', 'Q E receive E'),
    ),
    'yelan': (
        ('E 接球 Q · 穿 A 再 E · 余箭', 'E receive two E arrows'),
        ('Q A E · 两普再 E · 余箭', 'Q wave E two E arrows'),
        ('E Q · 六命打完破局 · 再 E', 'E Q arrows E'),
        ('E · 可再 E · 接球再 Q', 'E E receive'),
    ),
    'nicole': (RECEIVE, ('Q · E 接球补 Q', 'Q E receive'),
               ('E A Q', 'E A Q'), ('E Q A', 'E Q A'), ('Q · 不刷新盾', 'Q')),
    'bennett': (RECEIVE, ('Q E · 战技回能后补 Q', 'Q E receive')),
    'xiangling': (RECEIVE, ('Q 锅巴 · 接球补 Q', 'Q E receive')),
    'shenhe': (('长 E · 接球再 Q', 'hold receive'),
               ('短 E · 接球再 Q · 可再长 E', 'E receive hold'),
               ('Q · 短 E', 'Q E')),
    'pingmo': (RECEIVE, ('E 接球 Q · 附魔再打 3A', 'E receive lotus3'),
               ('E 接球 Q · 附魔再打 5A', 'E receive lotus5')),
    'qingping': (RECEIVE, ('Q E · 接球补 Q', 'Q E receive')),
    'xianyun': (('单 E 落 · 接球再 Q', 'leap receive'),
                ('单 E 落 Q · 可再单 E 落', 'leap Q leap')),
    'faruzan': (RECEIVE, ('E 蓄 · 接球再 Q', 'arrow receive')),
    'fischl': (('奥兹将退场时 Q · 否则补 E', 'oz E'),
               ('先补 E · 奥兹将退场时 Q', 'E oz')),
    'ganyu': (('E 快蓄 · Q · 可再 E 快蓄', 'E quick Q E quick'),
              ('Q · E 快蓄 · 可再 E 快蓄', 'Q E quick E quick')),
    'sucrose': (('双 E 接球 Q · 可再 E', 'E E receive E'),
                ('A E 接球 Q · 可再 E', 'A E receive E')),
    'furina': (RECEIVE, ('E Q · 六命打 3A', 'E Q salon3'),
               ('E Q · 六命打 6A', 'E Q salon6')),
    'zhongli': (('Q 后长 E', 'Q hold'), ('战技后接球 Q', 'hold receive')),
    'escoffier': (RECEIVE,),
    'mona': (RECEIVE,),
    'charlotte': (RECEIVE,),
    'mitya': (RECEIVE,),
    'danica': (RECEIVE,),
    'valeriy': (('E 普重 · 接球再 Q', 'command receive'),),
}


def first_extra(name):
    return 5 if name == 'yelan' else 3


def size(name):
    return first_extra(name) + len(EXTRA.get(name, ()))


def extra_block(name, build, index, particles, cast, skill):
    n = name
    commands = EXTRA[n][index - first_extra(n)][1].split()
    blocks = []
    for action in commands:
        if action == 'E':
            blocks.append(skill(n, particles))
        elif action == 'hold':
            blocks.append(skill(n, particles, 'skill[hold=1]'))
        elif action == 'leap':
            blocks.append(skill(n, particles, 'skill, high_plunge'))
        elif action == 'arrow':
            blocks.append(skill(n, particles, 'skill, aim'))
        elif action == 'command':
            blocks.append(cast(n, f'skill[particles={particles},particle_delay=100], attack, charge',
                               f'.{n}.skill.ready'))
        elif action == 'Q':
            blocks.append(cast(n, 'burst', f'.{n}.burst.ready'))
        elif action == 'A':
            blocks.append(cast(n, 'attack', f'.{n}.onfield'))
        elif action == 'receive':
            # No unbounded wait. If a skill just fired, use up to two
            # normals and a short pause to collect the traveling particles.
            # Check readiness again after each input, including at low ER.
            close = (f'.{n}.onfield && .{n}.burst.ready == 0 && .{n}.burst.cd < 90 '
                     f'&& .{n}.energy + 32 >= .{n}.energymax')
            once = cast(n, 'attack', close)
            blocks.append(f'{once} {once} if {close} {{ wait(16); }} '
                          + cast(n, 'burst', f'.{n}.burst.ready'))
        elif action in ('wave', 'two'):
            blocks.append(cast(n, 'attack' if action == 'wave' else 'attack:2',
                               f'.{n}.status.{n}burst > 0'))
        elif action == 'arrows' and build.cons >= 6:
            # N4 fires two arrows. Check the state after every input
            # instead of unconditionally forcing another full string.
            arrow = cast(n, 'attack', '.status.yelan_c6 > 0')
            blocks.append(' '.join([arrow]*5))
        elif action.startswith('lotus') and build.cons >= 6:
            normal = cast(n, 'attack', '.pingmo.status.pingmo-c6-infusion > 24')
            blocks.append(' '.join([normal]*int(action[-1])))
        elif action.startswith('salon') and build.cons >= 6:
            normal = cast(n, 'attack', '.furina.status.center-of-attention > 24')
            blocks.append(' '.join([normal]*int(action[-1])))
        elif action == 'quick' and build.cons >= 6:
            blocks.append(cast(n, 'aim', '.ganyu.status.ganyu-c6 > 0'))
        elif action == 'oz':
            blocks.append(cast(n, 'burst', '.fischl.oz-duration < 75 && .fischl.burst.ready'))
        elif action not in ('arrows', 'lotus3', 'lotus5', 'salon3', 'salon6', 'quick'):
            raise ValueError(f'unknown support input {n} {action}')
    return blocks


def original_labels(n, c):
    """Short labels for the original blocks in rotations.support."""
    if n == 'zhongli':
        return ('长 E Q', '长 E', '短 E Q') if c >= 4 else ('长 E', '长 E Q', '短 E Q')
    if n == 'yelan':
        both = 'E Q E' if c else 'E A Q'
        tail = ' 5A' if c >= 6 else ''
        return ('E Q'+tail, 'Q E', both+tail, 'E Q', both)
    return {
        'xianyun': ('单 E 落 Q', '三 E 落 Q', 'Q 单 E 落'),
        'chiori': ('双 E', 'Q 双 E', 'E Q'),
        'fischl': ('E · 无奥兹补 Q', 'Q E', '无奥兹 Q · E'),
        'shenhe': ('Q 长 E', '长 E Q', '短 E Q 长 E' if c else '短 E Q'),
        'pingmo': ('E Q', 'E Q 3A', 'E A Q'),
        'qingping': ('E Q', 'E', 'E A Q'),
        'furina': ('E Q', 'Q E', 'Q E 6A' if c >= 6 else 'E Q A'),
        'xingqiu': ('Q E · 可再 E', 'E Q · 可再 E', 'Q A E'),
        'faruzan': ('Q', 'E Q', 'E 蓄 Q'),
        'bennett': ('E Q', 'Q E', 'E Q A'),
        'xiangling': ('Q 锅巴', '锅巴 Q', '锅巴 A Q'),
        'sucrose': ('E A', 'E Q', 'A 双 E'),
        'dehya': ('双 E', 'E', 'E A E'),
        'mona': ('E Q', 'Q E', 'E 2A Q'),
        'ningguang': ('E Q E', 'E Q Z', 'Q E'),
        'ganyu': ('E Q', 'Q E 蓄', 'E Q 蓄 E'),
        'valeriy': ('E A Z Q', 'Q E A Z', 'E Q A Z'),
        'anastasya': ('未封存 E Q', '未封存 E', '未封存 E Q A'),
        'albedo': ('E', 'Q E', 'E Q'),
    }.get(n, ('E Q', 'Q E', 'E'))


def explanations(team, plan):
    """Describe the state-dependent support changes in the public detail."""
    out = []
    for i, n in enumerate(team.names[1:], 1):
        index = plan.rotation[i+1] - first_extra(n)
        if index >= 0:
            text = EXTRA[n][index][0]
            if plan.members[i].cons < 6:
                text = (text.replace(' · 余箭', '').replace(' · 六命打完破局', '')
                        .replace(' 快蓄', '').split(' · 附魔')[0].split(' · 六命打')[0])
        else:
            text = original_labels(n, plan.members[i].cons)[plan.rotation[i+1]]
        out.append(dict(slot=i, label=text, extended=index >= 0))
    return out


def variations(pool, best):
    """Try every new support input on the same driver and equipment.

    Also try consecutive hand-offs where one member can feed a teammate or
    provide an active burst for the next character's normal attacks.
    """
    names = pool.team.names
    for slot in (1, 2, 3):
        n = names[slot]
        for index in range(first_extra(n), size(n)):
            r = list(best.rotation)
            r[slot+1] = index
            yield best._replace(rotation=tuple(r))
    orders = tuple(permutations((1, 2, 3)))
    for first, second, a, b in (
        ('bennett', 'xiangling', 1, 4),
        ('bennett', 'xiangling', 4, 3),
        ('xingqiu', 'yelan', 4, 5),
        ('yelan', 'xingqiu', 6, 3),
        ('faruzan', 'xianyun', 3, 3),
        ('shenhe', 'qingping', 4, 3),
        ('pingmo', 'yelan', 3, 5),
    ):
        if first not in names[1:] or second not in names[1:]:
            continue
        i, j = names.index(first), names.index(second)
        for k, order in enumerate(orders):
            if order.index(j) == order.index(i)+1:
                r = list(best.rotation)
                r[0], r[i+1], r[j+1] = k, a, b
                yield best._replace(rotation=tuple(r))
