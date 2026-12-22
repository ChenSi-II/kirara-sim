"""Enrich the public CR comparison from its sealed records, without rerolling."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from zipfile import ZipFile

from ..model import require
from .crit_curve import N, VERSION, reading
from .discover import digest
from .rules import DURATION
from .run import public


def split_groups(groups, comparison, n):
    rows = []
    for v in groups:
        if v['kind'] != 'charged':
            continue
        seal = v['seals']
        require((seal == -1 and v['source'] == 'Blazing Eye (A4)') or
                (0 <= seal <= 4 and v['source'] == 'Charge Attack'), 'unknown charged attack')
        require(0 < v['hits'] and 0 < v['critWeight'] and
                all(0 <= v[k] <= v['hits'] for k in ('crits', 'capped', 'vapes')),
                'invalid critical record')
        rows.append([seal, v['hits'], v['crits'], v['vapes'], v['capped'],
                     v['damage'] / (DURATION*n), v['rawRate'] / v['critWeight'],
                     v['excess'] / v['critWeight']])
    ids = Counter(r[0] for r in rows)
    require(ids[-1] == 1 and all(v == 1 for v in ids.values()), 'ambiguous attack grouping')
    direct = [r for r in rows if r[0] >= 0]
    eye, = [r for r in rows if r[0] == -1]
    require(all(sum(r[i] for r in direct) == comparison[k] for i, k in
                enumerate(('hits', 'crits', 'vapes', 'full'), 1)) and
            abs(sum(r[5] for r in direct)-comparison['damage']) < 1e-6 and
            abs(eye[5]-comparison['bonus']) < 1e-6 and eye[1] == comparison['eye'],
            'inconsistent charged attack comparison')
    return sorted(rows, reverse=True)


def enrich(z):
    data = json.loads(z.read('crit.json'))
    require(data['n'] == N and data['version'] == VERSION and data['phase'] == 2,
            'unexpected source')
    for p in data['points']:
        prefix = 'trials/' + p['team'] + '-' + str(p['gold']) + '-'
        base = json.loads(gzip.decompress(z.read(prefix + 'base.gz')))
        for key, item in p['pairs'].items():
            trial = json.loads(gzip.decompress(z.read(prefix + key + '.gz')))
            require(trial['seed'] == p['seed'] and len(trial['values']) == N and
                    reading(trial, base) == item, 'different CR comparison')
            item['bySeal'] = split_groups(trial['groups'], item, N)
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('sha256')
    parser.add_argument('output', type=Path)
    a = parser.parse_args()
    require(digest(a.archive) == a.sha256 and not a.output.exists(), 'check input or output')
    with ZipFile(a.archive) as source:
        enriched = enrich(source)
    public(a.output, enriched)
    print('verified', len(enriched['points']), enriched['samples'], digest(a.output))
