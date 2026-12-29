"""Build a portable action and gear catalog. No team lists, rotations or scores are imported."""
import argparse
import json
from pathlib import Path

from ..action_blocks import character_blocks
from ..live.party_gear import inferred
from ..live.party_kits import build_kits
from ..live.roster import ROLES, role
from ..live.rules import weapon_cost
from ..model import DATA, ROOT, load, require

DRIVERS = ('sandrone', 'odette', 'vesna', 'mitya', 'anastasya', 'cyno', 'wriothesley')
# Equipment is associated only with a wielder. Sets, primary attributes, weapons,
# substats and investment are reopened after discovery. First entries make the
# single-trial roster comparison affordable.
EQUIPMENT = {
    'sandrone': role('wolfsgravestone blazinglionfang serpentspine skywardpride masterkey '
                     'ateaspoonoftranscendence beaconofthereedsea athousandblazingsuns torrentsofspring',
                     'epochaladvent disenchantmentindeepshadow gladiatorsfinale heartofthefurnace',
                     'aad aar axd axr mad ear ead aam', 'ame'),
    'odette': role('newbough silverlight skywardblade favoniussword blackclifflongsword '
                   'whitelakefrostfeather beyondthechrysalis primordialjadecutter freedomsworn mistsplitterreforged',
                   'epochaladvent heartofthefurnace goldentroupe disenchantmentindeepshadow noblesseoblige',
                   'aad aar axd axr ead ear aaa', 'ae'),
    'vesna': role('silverlight newbough favoniussword skywardblade theblacksword '
                  'beyondthechrysalis whitelakefrostfeather primordialjadecutter mistsplitterreforged',
                  'scarletproof viridescentvenerer gildeddreams gladiatorsfinale goldentroupe',
                  'aar aad axr axd mar mad mxr mxd mmm ear ead', 'ame'),
    'mitya': role('ningxuechenxin dawningfrost thewidsith sacrificialfragments wanderingevenstar favoniuscodex '
                  'starsealededict athousandfloatingdreams kagurasverity sunnymorningsleepin',
                  'disenchantmentindeepshadow gildeddreams epochaladvent heartofthefurnace',
                  'mmd mmr mmm emd emr mxd mxr aad', 'me'),
    'anastasya': role('skywardharp covenantoffrostandsnow thestringless favoniuswarbow breezebornerefrain '
                      'silverdawn aquasimulacra polarstar goldenfrostboundoath',
                      'epochaladvent disenchantmentindeepshadow heartofthefurnace noblesseoblige',
                      'aad aar axd axr ear ead mad mar', 'ame'),
    'cyno': role('primordialjadewingedspear deathmatch frostbreath balladofthefjords favoniuslance '
                 'staffofthescarletsands staffofhoma engulfinglightning disasterandremorse',
                 'disenchantmentindeepshadow gildeddreams thunderingfury gladiatorsfinale heartofthefurnace',
                 'mad mar mxd mxr aad aar axr axd exr exd mmd mmr', 'ame'),
    'wriothesley': role('skywardatlas thewidsith lostprayertothesacredwinds flowingpurity dawningfrost '
                        'cashflowsupervision starsealededict tulaytullahsremembrance memoryofdust',
                        'marechausseehunter epochaladvent disenchantmentindeepshadow blizzardstrayer shimenawasreminiscence',
                        'axd axr aar aad mxd mxr mad mar', 'ame'),
    'valeriy': role('favoniussword newbough skywardblade silverlight freedomsworn whitelakefrostfeather '
                    'primordialjadecutter peakpatrolsong',
                    'heartofthefurnace noblesseoblige epochaladvent emblemofseveredfate',
                    'aaa aar aad ear eaa axd', 'ae'),
    'diona': role('breezebornerefrain favoniuswarbow sacrificialbow covenantoffrostandsnow '
                  'elegyfortheend goldenfrostboundoath silverdawn',
                  'noblesseoblige heartofthefurnace tenacityofthemillelith',
                  'epp epr eph ppp pph pxr exr exd', 'pe'),
    'yaemiko': role('thewidsith lostprayertothesacredwinds skywardatlas favoniuscodex dawningfrost '
                    'kagurasverity starsealededict athousandfloatingdreams',
                    'goldentroupe disenchantmentindeepshadow heartofthefurnace gildeddreams',
                    'axr axd aar aad mar mad mxr mxd exd', 'ame'),
}
# Resolve known aliases of a single inventory item before ranking.
ALIAS = {'xinzhi', 'yingang', 'diebian', 'roufengyouxian', 'wintersheavyheart', 'chernaya'}


def arsenal(key, k, catalog):
    spec = EQUIPMENT.get(key) or ROLES.get(key) or inferred(k, key)
    legal = {w for w, obj in catalog['weapons'].items() if obj['type'] == k['type']}
    sets = list(dict.fromkeys(s for s in spec.sets if s in catalog['sets']))
    if k['element'] in ('anemo', 'cryo', 'electro'):
        sets.extend(['heartofthefurnace', 'noblesseoblige'])
        if k['element'] == 'cryo':
            sets.append('epochaladvent')
        if k['element'] == 'electro':
            sets.append('disenchantmentindeepshadow')
    if k['element'] == 'anemo':
        sets.append('viridescentvenerer')
    if k['type'] == 'WEAPON_BOW':
        spec = spec._replace(weapons=(*spec.weapons, 'breezebornerefrain', 'goldenfrostboundoath'))
    if k['type'] == 'WEAPON_SWORD_ONE_HAND':
        spec = spec._replace(weapons=(*spec.weapons, 'newbough', 'whitelakefrostfeather'))
    if k['type'] == 'WEAPON_CATALYST':
        spec = spec._replace(weapons=(*spec.weapons, 'wanderingevenstar'))
    weapons = tuple(dict.fromkeys(w for w in spec.weapons if w in legal))
    require({weapon_cost(w, catalog) for w in weapons} == {0, 1}, 'incomplete weapons '+key)
    require(sets and set(sets) <= catalog['sets'].keys(), 'incomplete sets '+key)
    return spec._replace(weapons=weapons, sets=tuple(dict.fromkeys(sets)))


def support_inputs(key, k, flins):
    blocks, main, drivers = character_blocks(key, k['type'], flins)
    e = f'if .{key}.skill.ready {{ {key} skill; }}'
    q = f'if .{key}.burst.ready {{ {key} burst; }}'
    blocks['Q'] = [q]
    if key == 'odette':
        # Re-check recast availability after every E and Q. A follow-up is
        # impossible while the separate Coda cooldown is running.
        blocks.update(EE=[e,e], QEE=[q,e,e], EEQ=[e,e,q], duet=[e,e,q])
        main = 'EE'
    elif key == 'mitya':
        blocks['hold'] = ['if .mitya.skill.cd == 0 { mitya skill[hold=1]; }']
        blocks['hold-Q'] = [*blocks['hold'], q]
    elif key == 'yaemiko':
        blocks.update(EEE=[e]*3, QEEE=[q,e,e,e])
        main = 'EEE'
    elif key == 'anastasya':
        main = 'EQ'
    elif key == 'vodyanitsa':
        blocks['N1'] = [e, f'{key} attack;', q]
    elif key == 'valeriy':
        blocks['EZ-Q'] = [*blocks['EZ'], q]
    if key in ('pingmo', 'qingping'):
        for name, lines in blocks.items():
            blocks[name] = [s.replace(key+' skill;', key+' skill[particles=4,particle_delay=100];') for s in lines]
    # Driver-only options cannot turn an ally into the actual on-field carry.
    order = [main, 'EQ', 'E', 'QE', 'Q', *blocks]
    result = {}
    for label in order:
        if label in ('field', 'extended') or label in drivers or label not in blocks:
            continue
        lines = tuple(blocks[label])
        if lines not in result.values() and all(lines):
            result[label] = lines
    require(result, f'missing moves for {key}')
    return list(result.items())


def build():
    data = build_kits()
    texts = load(ROOT/'ui/packages/localization/src/locales/names.dm.json')['Chinese']
    weapons = load(DATA/'weapon.dm.json')['data']
    sets = load(DATA/'artifact.dm.json')['data']
    catalog = dict(characters={}, weapons={}, sets={})
    for w, obj in weapons.items():
        if w not in ALIAS and obj['rarity'] in (4,5):
            catalog['weapons'][w] = dict(name=texts['weapon_names'][w], type=obj['weapon_class'],
                                         rarity=obj['rarity'], id=obj['id'])
    for s, obj in sets.items():
        if obj['id'] >= 14001:
            catalog['sets'][s] = texts['artifact_names'][s]
    roles, moves = {}, {}
    flins = load(Path(__file__).parents[1]/'profiles/flins.json')['blocks']['field']
    for key, k in sorted(data.items()):
        # The original investment policy does not define the Traveler or Aloy.
        if key == 'aloy' or key.startswith(('aether', 'lumine')):
            continue
        row = {n:k[n] for n in ('name','type','element','rarity','window','setup','roles','region','off')}
        catalog['characters'][key] = row
        roles[key] = arsenal(key,k,catalog)
        moves[key] = support_inputs(key,k,flins)
    return dict(catalog=catalog, roles=roles, moves=moves)


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('output', type=Path)
    args=p.parse_args()
    doc=build()
    args.output.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    print(len(doc['roles']), 'characters,',len(doc['catalog']['weapons']), 'weapons,',
          len(doc['catalog']['sets']), 'sets')
