"""Join kit hints to engine data. No historical teams or scores are read."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import re

from ..model import DATA, ROOT, load, require
from .catalog import ELEMENTS
from .kit_notes import KITS

ROLES = dict(前='前台', 后='后台', 辅='辅助', 盾='护盾', 治='治疗', 减='减伤', 保='自保')
STATS = dict(攻='攻击', 生='生命', 精='精通', 伤='元素伤害', 物='物伤', 防='防御',
             充='充能', 双='双暴', 疗='治疗加成')
HITS = dict(普='普攻', 重='重击', 蓄='蓄力', 技='战技', 爆='爆发', 落='下落', 扩='扩散')
# Contributions used by the matcher. Ordinal strength is a prior, never a buff
# injected into the simulation. Gate and start delay refer to the recipient.
EFFECTS = {
    'pingmo': [('攻', 2, 'major', 0), ('平伤', 3, 'dust', 0)],
    'qingping': [('伤', 2, 'major', 4), ('双', 2, 'major', 4), ('充', 2, 'major', 4)],
    'nicole': [('攻', 3, 'all', 0), ('攻', 1, 'active', 3)],
    'bennett': [('攻', 3, 'active', 0)],
    'yelan': [('伤', 3, 'normal', 3)],
    'furina': [('伤', 3, 'hp_change', 3)],
    'mona': [('伤', 3, 'all', 0), ('双', 1, 'all', 0)],
    'chevreuse': [('攻', 2, 'overload', 1), ('减抗', 3, 'only_pe', 1)],
    'citlali': [('减抗', 2, 'freeze_melt', 1)],
    'kaedeharakazuha': [('伤', 3, 'swirl', 1)],
    'sucrose': [('精', 3, 'reaction', 0)],
    'xilonen': [('减抗', 3, 'samples', 1)],
    'zhongli': [('减抗', 2, 'all', 0)],
    'diona': [('精', 2, 'reaction', 0)],
    'rosaria': [('双', 2, 'all', 0)],
    'nahida': [('精', 3, 'reaction', 0)],
    'albedo': [('精', 1, 'reaction', 0)],
    'xianyun': [('平伤', 3, 'plunge', 0)],
    'yunjin': [('平伤', 3, 'normalDamage', 0)],
    'thoma': [('伤', 1, 'normal', 0)],
    'lisa': [('减防', 2, 'all', 0)],
    'iansan': [('攻', 2, 'moving', 1)],
    'kujousara': [('攻', 2, 'all', 0)],
    'xiangling': [('减抗', 1, 'pyro', 1)],
}
NORMAL_PROC = {'xingqiu', 'yelan', 'thoma', 'candace', 'travelerelectro'}
PREVIEW = {'pingmo', 'qingping', 'anastasya', 'danica'}


def polarities():
    src = (ROOT/'pkg/core/player/character/qixuan.go').read_text(encoding='utf8')
    out = {}
    for case, value in re.findall(r'case ([^:]+):\s+return ([^\n]+)', src):
        flags = int('Xianyang' in value) + 2*int('Dongyin' in value)
        for key in re.findall(r'keys\.(\w+)', case):
            require(flags > 0, 'new polarity')
            out[key.lower()] = flags
    require(out.get('yanfei') == 1 and out.get('pingmo') == 3, 'polarity schema changed')
    return out


def build_kits():
    ch = load(DATA/'character.dm.json')['data']
    labels = load(ROOT/'ui/packages/localization/src/locales/names.dm.json')['Chinese']['character_names']
    pol = polarities()
    result = {}
    for line in KITS.strip().splitlines():
        key, roles, stats, hits, time, grades, window, gifts, note = line.split()
        field, *rest = map(float, time.split('/'))
        app, off, supply = map(int, grades)
        require(all(x in range(4) for x in (app, off, supply)), key)
        require(set(roles) <= ROLES.keys() and set(stats) <= STATS.keys() and set(hits) <= HITS.keys(), key)
        require((len(rest) == 1) == ('前' in roles and any(x in roles for x in '后辅')), key)
        ids = [key] if not key.startswith('traveler') else [x+key[8:] for x in ('aether', 'lumine')]
        for name in ids:
            require(name not in result and name in ch, name)
            v = ch[name]
            result[name] = dict(name=labels[name], element=ELEMENTS[v['element']], type=v['weapon_class'],
                                rarity=5 if v['rarity'].startswith('QUALITY_ORANGE') else 4,
                                region=v.get('region', ''), cost=v['skill_details'].get('burst_energy_cost'),
                                polarity=pol.get(name, 0), roles=roles, stats=stats, hits=hits,
                                field=field if '前' in roles else None,
                                setup=rest[0] if rest else None if '前' in roles else field,
                                app=app, off=off, supply=supply, window=float(window) or None,
                                gifts=[] if gifts == '-' else gifts.split(','), note=note,
                                effects=EFFECTS.get(key, []), normal=key in NORMAL_PROC,
                                assumedParticles=4 if key in PREVIEW else None)
    require(ch.keys() == result.keys(), str(ch.keys()-result.keys()))
    require(pol.keys() <= result.keys() and EFFECTS.keys() <= result.keys(), 'unknown actor')
    return result


def kits():
    p = Path(__file__).with_name('kits.json')
    return json.loads(p.read_bytes()) if p.exists() else build_kits()


def eligible(data, main):
    # The old campaign has no price rules for the Traveler or Aloy.
    return sorted(k for k, v in data.items() if v['setup'] and k != main
                  and not k.startswith(('aether', 'lumine')) and k != 'aloy')


def routes(e):
    paths = []
    for element, reaction in [('hydro', '蒸发'), ('cryo', '融化'), ('electro', '超载'),
                              ('anemo', '火扩散'), ('dendro', '燃烧')]:
        if e[element]:
            paths.append(reaction)
    if e['hydro'] and e['cryo']:
        paths.insert(0, '水冰混合')
    if e['pyro'] >= 2 and not sum(e[x] for x in ('hydro','cryo','electro','dendro')):
        paths.insert(0, '纯火')
    return paths or ['其他']


def assess(data, names):
    """Mechanism-aware Yanfei prior. No DPS labels and no bonuses keyed by team."""
    driver, *a = [data[k] for k in names]
    require(driver['element'] == 'pyro' and driver['field'], 'requires a Pyro driver')
    e = Counter(x['element'] for x in [driver, *a])
    mask = driver['polarity']
    for x in a:
        mask |= x['polarity']
    rite = mask == 3 and bool(driver['polarity']) and any(x['polarity'] for x in a)
    samples = sum(e[x] for x in ('hydro','cryo','electro','pyro'))
    heal = any('治' in x['roles'] and k != 'gorou' and (k != 'xilonen' or samples >= 2)
               for k,x in zip(names[1:], a))
    shield = any('盾' in x['roles'] for x in a)
    sustain = '治疗+护盾' if heal and shield else '治疗' if heal else '护盾' if shield else (
        '仅减伤' if any('减' in x['roles'] for x in a) else '无专职')
    buff = Counter()
    soak = driver['field']
    gate = dict(major=rite, dust=rite and bool(set(driver['hits']) & set('普重落')),
                all=True, active=True, normal='普' in driver['hits'],
                hp_change=1 if heal else .25, overload=bool(e['electro']),
                only_pe=e['pyro']+e['electro']==4 and bool(e['electro']),
                freeze_melt=True, swirl=.85 if e['pyro'] > 1 else .4, samples=samples >= 2,
                reaction=bool(e['cryo']+e['hydro']+e['electro']+e['dendro']),
                plunge='落' in driver['hits'], normalDamage=driver['hits'][0]=='普', moving=.35, pyro=True)
    aura = Counter()
    for x in a:
        aura[x['element']] += x['app'] * (1 if not x['normal'] or gate['normal'] else .1)
        for stat, strength, condition, delay in x['effects']:
            if stat in driver['stats'] or stat in ('平伤','减抗','减防'):
                duration = x['window'] or soak
                buff[stat] += strength * gate[condition] * max(0, min(duration-delay, soak)/soak)
    setup = sum(x['setup'] for x in a)
    bonus = sum(min(4,v) + .35*max(0,v-4) for v in buff.values())
    res = [k for k,n in e.items() if n > 1]
    affinity = min(4, aura['hydro'] + .72*aura['cryo']) + .45*min(3, aura['electro'])
    off = sum(x['off'] for x in a)
    energy = sum(x['supply']*(1 if x['element']==driver['element'] else .5) for x in a)
    score = (4*rite + 2*bool(heal or shield) + .6*heal + .8*off + affinity
             + bonus + 1.3*('pyro' in res) + .4*len(res) + .3*energy - .55*setup)
    return dict(key='+'.join(names[1:]), prior=round(score,3), paths=routes(e), rite=rite,
                sustain=sustain, res=res, setup=round(setup,2), off=off, energy=energy,
                aura=dict(aura), buff={k:round(v,2) for k,v in buff.items() if v})


def enumerate_parties(data, main='yanfei'):
    for allies in combinations(eligible(data, main), 3):
        yield assess(data, (main, *allies))
