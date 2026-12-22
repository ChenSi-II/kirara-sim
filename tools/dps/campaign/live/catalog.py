"""Build a small validated catalog from the same workspace as dpsbench."""
import argparse
import json
from pathlib import Path

from ..model import DATA, ROOT, load, require
from .roster import ROLES, TEAMS, get_role
from .rules import gold_range, weapon_cost

ELEMENTS = {'Water': 'hydro', 'Ice': 'cryo', 'Fire': 'pyro', 'Electric': 'electro',
            'Wind': 'anemo', 'Rock': 'geo', 'Grass': 'dendro'}


def build_catalog():
    ch, gear, sets = (load(DATA / f'{k}.dm.json')['data'] for k in ('character', 'weapon', 'artifact'))
    labels = load(ROOT / 'ui/packages/localization/src/locales/names.dm.json')['Chinese']
    out = {'characters': {}, 'weapons': {}, 'sets': {}}
    for team in TEAMS:
        for i, name in enumerate(team.names):
            role = get_role(team, i)
            row = ch[name]
            out['characters'][name] = {'name': labels['character_names'][name],
                                       'rarity': 5 if row['rarity'] == 'QUALITY_ORANGE' else 4,
                                       'element': ELEMENTS[row['element']], 'type': row['weapon_class'],
                                       'icon': row['icon_name']}
            for key in role.weapons:
                w = gear[key]
                require(w['weapon_class'] == row['weapon_class'], f'{key} not usable by {name}')
                out['weapons'][key] = {'name': labels['weapon_names'][key], 'rarity': w['rarity'],
                                       'type': w['weapon_class']}
            for key in role.sets:
                require(sets[key]['id'] >= 14001, f'{key} has no 5-star drops')
                out['sets'][key] = labels['artifact_names'][key]
            require({weapon_cost(key, out) for key in role.weapons} == {0, 1}, f'incomplete costs {name}')
        require(team.names[0] in ROLES, 'missing driver')
    return out


def read_catalog():
    packed = Path(__file__).with_name('catalog.json')
    return load(packed) if packed.is_file() else build_catalog()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    data = build_catalog() if args.out else read_catalog()
    if args.out:
        args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf8')
    total = 0
    for t in TEAMS:
        low, high = gold_range(t.names, data)
        print(t.key, low, high)
        total += high - low + 1
    print(len(TEAMS), 'teams,', total, 'budgets')
