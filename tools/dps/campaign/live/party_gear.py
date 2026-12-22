"""Expand the existing builder for discovery workers without changing historic plans."""
from itertools import combinations_with_replacement
from functools import lru_cache
import random

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .composer import Sequence, attach
from .engine import stable_seed
from .party_kits import eligible
from .roster import Team, ROLES, role, NICOLE_CATALYSTS
from .rules import Plan, render, validate, weapon_cost, allocation
from .rotations import ORDERS

SCROLL = 'scrolloftheheroofcindercity'
GEAR = {
    'SWORD_ONE_HAND': 'favoniussword sacrificialsword skywardblade freedomsworn primordialjadecutter peakpatrolsong',
    'CLAYMORE': 'favoniusgreatsword sacrificialgreatsword wolfsgravestone beaconofthereedsea athousandblazingsuns',
    'CATALYST': 'favoniuscodex prototypeamber thewidsith skywardatlas starcallerswatch athousandfloatingdreams',
    'BOW': 'favoniuswarbow sacrificialbow skywardharp elegyfortheend aquasimulacra',
    'POLE': 'favoniuslance thecatch skywardspine staffofhoma engulfinglightning symphonistofscents',
}
EM = {'kaedeharakazuha','citlali','lauma','kukishinobu','illuga'}
# Single guarded statements so a split visit cannot separate required actions.
SKILLS = dict(kaedeharakazuha='skill, high_plunge', xilonen='skill, attack:2',
              chevreuse='skill[hold=1]', diona='skill[hold=1]', yaemiko='skill:3',
              durin='skill, skill', iansan='skill, attack', nilou='skill:4')


def inferred(x, k):
    sets = ['noblesseoblige', 'emblemofseveredfate', 'tenacityofthemillelith', 'goldentroupe']
    if x['off'] >= 2:
        sets.insert(0, 'goldentroupe' if x['hits'][0]=='技' else 'emblemofseveredfate')
    if x['element']=='anemo':
        sets.insert(0,'viridescentvenerer')
    if x['region']=='ASSOC_TYPE_NATLAN' or k=='kachina':
        sets.insert(0,SCROLL)
    v = 'm' if k in EM else {'生':'p','防':'d','精':'m'}.get(x['stats'][0], 'a')
    mains = [v+'xr', v+'xd', 'exr', 'exd', v*3, 'e'+v*2]
    if k in EM or (x['off']<2 and any(t in x['roles'] for t in '盾治辅')):
        mains = [v*3, 'e'+v*2, v+v+'r', *mains[:4]]
    if k=='sangonomiyakokomi':
        mains=['pph','pxh','eph']
    return role(GEAR[x['type'][7:]], ' '.join(dict.fromkeys(sets)), ' '.join(mains),
                v+'e'+('!' if k=='sangonomiyakokomi' else ''))


def setup(data):
    # Only add missing keys, in the isolated simulator worker.
    c = read_catalog()
    c['characters'].update(data)
    c['sets'][SCROLL] = '烬城勇者绘卷'
    for k in eligible(data, 'yanfei'):
        x = data[k]
        if k not in ROLES:
            ROLES[k] = inferred(x, k)
        w = ROLES[k].weapons
        require(all(c['weapons'][s]['type']==x['type'] for s in w), k)
        require({weapon_cost(s,c) for s in w}=={0,1} and set(ROLES[k].sets)<=c['sets'].keys(), k)
    return c


def party(key, c):
    names = ('yanfei', *key.split('+'))
    require(len(names)==4 and sorted(names[1:])==list(names[1:]), 'noncanonical')
    return Team('auto-'+key, ' · '.join(c['characters'][x]['name'] for x in names),
                names, 'vaporize', '自动组队', '探索')


def pool_for(key, c):
    pool = Pool(party(key,c),c)
    # Give every driver the same options irrespective of her teammates.
    for w in NICOLE_CATALYSTS:
        choices = pool.paid[0] if weapon_cost(w,c) else pool.free[0]
        if w not in choices:
            choices.append(w)
    if 'furina' in pool.team.names:
        pool.roles[0] = pool.roles[0]._replace(sets=(*pool.roles[0].sets,'marechausseehunter'))
    return pool


def stellar_jump(pool):
    """An enabled Stellar Swirl and an Anemo ally can change jump height."""
    return bool({'odette','sandrone','anastasya','travelercryo'}&set(pool.team.names)) and any(
        pool.catalog['characters'][name]['element']=='anemo' for name in pool.team.names)


def script(pool, plan, gold, n):
    validate(plan, pool.team, pool.catalog, gold)
    cfg = render(plan, pool.team, 120, n)
    for k in pool.team.names:
        if k in SKILLS:
            prefix = 'if .'+k+'.skill.ready { '+k+' '
            cfg = cfg.replace(prefix+'skill; }', prefix+SKILLS[k]+'; }')
    # With a jump-height buff a charged-attack jump cancel can leave the
    # driver airborne. Finish the actual landing before any attack or swap.
    team=pool.team.names
    elevated=('xianyun' in team or stellar_jump(pool) or
              ('albedo' in team and plan.members[team.index('albedo')].cons>=4))
    if team[0]=='yanfei' and elevated:
        landing='if .airborne { yanfei high_plunge; }'
        if stellar_jump(pool):
            # A vortex can still upgrade a normal jump in its first 10 frames.
            # Use wait(), not a queued input delay, so the condition is re-read.
            landing+=' else { wait(11); if .airborne { yanfei high_plunge; } }'
        cfg=cfg.replace('yanfei jump;', 'yanfei jump; '+landing)
    return cfg


@lru_cache(None)
def budgets(chars, gold):
    floor = tuple(v for flag in chars for v in (int(flag),0))
    axes = [i for i in range(8) if i%2 or floor[i]]
    return tuple(tuple(v+extra.count(i) for i,v in enumerate(floor))
                 for extra in combinations_with_replacement(axes, gold-sum(floor)))


def build(pool, budget, rng=None):
    gold = sum(budget)
    members = []
    for i, name in enumerate(pool.team.names):
        g, w = budget[2*i:2*i+2]
        cons = g-1+pool.free_c1[i] if g else 6
        options = pool.paid[i] if w else pool.free[i]
        weapon = rng.choice(options) if rng and rng.random()<.55 else options[0]
        sets = pool.roles[i].sets
        aset = rng.choice(sets) if rng and rng.random()<.25 else sets[0]
        if not rng and aset in {'noblesseoblige','empyreansojourn',SCROLL} and any(
                b.artifact==aset for b in members) and len(sets)>1:
            aset = sets[1]
        members.append(pool.select(i,gold,weapon,w or pool.free_rank(weapon),cons,90,aset))
    names = pool.team.names
    data = pool.catalog['characters']
    order = tuple(sorted(range(1,4), key=lambda i: -(data[names[i]]['window'] or 13)))
    variants = [2 if name not in ('pingmo','yelan','qingping','xingqiu','nicole','zhongli',
                                  'ganyu','xianyun','bennett','dehya','fischl','chiori',
                                  'furina','anastasya','shenhe','faruzan','xiangling','nahida',
                                  'mona','kirara','charlotte','escoffier','valeriy','mitya','danica')
                else 0 for name in names[1:]]
    variants = [1 if k=='sucrose' else 0 if k in ('raidenshogun','sangonomiyakokomi','mavuika')
                else v for k,v in zip(names[1:],variants)]
    p = Plan(tuple(members), (ORDERS.index(order),16,*variants,0))
    require(allocation(p,names,pool.catalog)==budget, 'bad spend')
    return p


def probes(pool):
    # Equal-size pilot. Compare a driver weapon, concentrated constellations,
    # and a random split with different timings. No historic seeds or scripts.
    opts = budgets(tuple(pool.chars),4)
    rng = random.Random(stable_seed('scout-probe',pool.team.key))
    loaded = sorted(opts, key=lambda b: (b[1]==1, -sum(b[3::2]), -b[1], max(b[::2])),reverse=True)
    p = build(pool,loaded[0])
    yield p
    stacks = [b for b in opts if b[1]==0 and sum(b[3::2])==0]
    q = build(pool,rng.choice(stacks or list(opts)))
    yield q._replace(rotation=((q.rotation[0]+3)%6,20,*q.rotation[2:]))
    r = build(pool,rng.choice(opts),rng)
    yield attach(r,Sequence(7,0,2,1,1,17,0,0))
