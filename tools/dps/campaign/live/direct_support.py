"""Paired diagnostic of three sources of direct buffs received by Yanfei.

The switches deliberately leave hydro application, personal damage of other
actors, enemy effects, charge use and equipment intact. This is not a bench
for replacing a character. All effects are measured against a frozen book.
"""
import argparse
from collections import Counter
from itertools import permutations
import json
import math
import os
from pathlib import Path
from statistics import fmean, stdev
import subprocess
import time
from zipfile import ZipFile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import contrast
from .discover import digest, inflate
from .duet_search import store, stamp
from .engine import Bench, SEED_SPACE
from .export import zip_write
from .party_atlas import reference
from .perception import check_profile, token
from .roster import BY_KEY
from .rules import DURATION, render
from .run import atomic, encode, load_latest, public

VERSION = 'direct-support-1'
TEAM = 'oracle'
EFFECTS = ('pingmo', 'yelan', 'nicole')
LABELS = (
    ('pingmo-major', 'pingmo-a4', 'pingmo-c6', 'pingmo-dust'),
    ('yelan-a4',),
    ('grace-of-kenosis', 'guidance-of-theosis', 'nicole-c2'),
)


def averages(cells):
    """Per seed Shapley gains, including all 6 orders of switching on effects."""
    require(set(cells) == set(range(8)) and len({len(x) for x in cells.values()}) == 1, 'missing cell')
    n = len(cells[0])
    out = [[0.] * n for _ in EFFECTS]
    for order in permutations(range(3)):
        left = 7
        for i in order:
            right = left ^ (1 << i)
            for j, (low, high) in enumerate(zip(cells[left], cells[right])):
                out[i][j] += (high-low) / 6
            left = right
    for j in range(n):
        require(abs(sum(x[j] for x in out) - (cells[0][j]-cells[7][j])) < 1e-5, 'allocation')
    return out


def describe(v):
    return [round(fmean(v), 3), round(1.96 * stdev(v) / math.sqrt(len(v)), 3)]


def profile(a, request, omit):
    data = json.loads(subprocess.check_output(
        [str(a.sensor.resolve())], env=dict(os.environ, GOMAXPROCS='1', GOMEMLIMIT='192MiB'),
        input=encode(dict(request, omit=omit, profile=True)) + b'\n'))
    require('error' not in data, data.get('error', 'unreadable response'))
    require(data['omit'] == omit and len(data['sequence']) == 64 and data['n'] == request['n'],
            'different condition, binary or n')
    return data


def verify_reference(sample, raw, team):
    require(sample['omit'] == 0, 'baseline must be fully enabled')
    check_profile({k: v for k, v in sample.items() if k not in ('omit', 'sequence')}, raw, team)


def invariants(row):
    # Changes in the number of actions, reactions, hit tags, active effects,
    # third-party damage, critical flags or energy would change the estimand.
    direct = row['profile']['members'][0]
    names = ('source', 'kind', 'scale', 'element', 'seals', 'hits', 'crits', 'vapes', 'capped')
    return dict(sequence=row['sequence'], members=row['members'][1:],
                onField=direct['frames'], applied=direct['applied'],
                spells=sorted(tuple(h[k] for k in names) for h in direct['groups']),
                **{k: row[k] for k in ('n', 'reactions', 'success', 'eligible', 'hits', 'wait')})


def measure(r):
    n = r['n']
    members = [m['damage']/(n*DURATION) for m in r['members']]
    require(r['trace']['particleCount'] == n*19 and len(r['values']) == n and
            abs(sum(members)-fmean(r['values'])) < 1e-5, 'wrong profile totals')
    h = r['profile']['members'][0]['groups']
    total = Counter()
    for q in h:
        total[q['source']] += q['damage']/(n*DURATION)
    require(abs(sum(total.values())-members[0]) < 1e-5, 'damage accounting')
    return dict(omit=r['omit'], mean=round(fmean(r['values']), 3), members=members,
                direct=total['Charge Attack'], eye=total['Blazing Eye (A4)'])


def point(g, script, seed, rows):
    require([r['omit'] for r in rows] == list(range(8)), 'missing condition')
    n = rows[0]['n']
    fixed = invariants(rows[0])
    require(all(invariants(r) == fixed for r in rows), 'trajectory changed')
    cells = {j: r['values'] for j, r in enumerate(rows)}
    scores = list(map(measure, rows))
    credited = list(map(describe, averages(cells)))
    total = contrast(cells[7], cells[0])
    require(abs(sum(s[0] for s in credited) - total['delta']) < .003, 'sum of effects')
    for j, item in enumerate(scores):
        item['lift'] = contrast(cells[j], cells[0])
    return dict(team=TEAM, gold=g, sequence=rows[0]['sequence'], script=token(script),
                seed=seed, n=n, effects=credited, total=total, cells=scores,
                hits=rows[0]['hits'], vapes=rows[0]['success'])


def setup(a):
    require(a.phase in (2, 3) and a.binary.resolve() != a.sensor.resolve(), 'separate binaries')
    pool = Pool(BY_KEY[TEAM], read_catalog())
    require(pool.team.names == ('yanfei', *EFFECTS), 'incorrect example team')
    meta = dict(version=VERSION, team=TEAM, phase=a.phase, labels=[list(x) for x in LABELS],
                engine=digest(a.binary), sensor=digest(a.sensor), seedSpace=SEED_SPACE,
                code=digest(Path(__file__)), overlay=digest(Path(__file__).with_name('support_overlay.py')))
    return pool, meta


def run(a):
    pool, meta = setup(a)
    a.out.mkdir(exist_ok=True, mode=0o700)
    settings = a.out/'settings.json'
    if not settings.exists():
        atomic(settings, encode(meta))
    require(load_latest(settings) == meta, 'changed study')
    priority = (12, 3, 8, 16, 41)
    budgets = list(dict.fromkeys([*priority, *range(pool.low, pool.high + 1)]))
    if a.gold:
        require(a.gold in budgets, 'invalid budget')
        budgets = [a.gold]
    bench = Bench(a.binary)
    try:
        for g in budgets:
            p, d, seed, values = reference(a, pool, g)
            n, script = d['n'], d['script']
            query = dict(n=n, config=script, seed=seed, goal=pool.team.goal, detail=True)
            record = a.out/f'{g:02}.work'
            observations = []
            for i in range(8):
                if (a.out/'pause').exists():
                    return
                stamp(record, TEAM, g, 'buff', i, 8, 0, 1, n*max(0, i-1))
                f = a.out/f'{g:02}-{i}.gz'
                if not f.exists():
                    data = profile(a, query, i)
                    if not i:
                        raw = bench.run(script, n, seed, pool.team.goal, True)
                        verify_reference(data, raw, pool.team)
                    elif observations:
                        require(invariants(data) == invariants(observations[0]), 'trajectory changed')
                    store(f, dict(query=query, result=data))
                old = inflate(f)
                require(old['query'] == query and old['result']['omit'] == i, 'changed condition')
                observations.append(old['result'])
            require(values == observations[0]['values'], 'different point values')
            output = point(g, script, seed, observations)
            dest = a.out/f'{g:02}.json'
            if not dest.exists():
                atomic(dest, encode(output))
            require(load_latest(dest) == output, 'changed decomposition')
            stamp(record, TEAM, g, 'done', 8, 8, 1, 1, n*7)
            print(int(time.time()), g, output['total'], output['effects'], flush=True)
    finally:
        bench.close()
    print('complete', len(budgets), flush=True)


def report(a):
    pool, meta = setup(a)
    require(load_latest(a.out/'settings.json') == meta and not a.gold and 4 <= a.replay <= 512,
            'missing source or replay')
    points, replays = [], []
    trials = []
    for g in range(pool.low, pool.high+1):
        p, d, seed, values = reference(a, pool, g)
        observed = []
        state = load_latest(a.out/f'{g:02}.work')
        require(state['mode'] == 'done' and state['samples'] == d['n']*7, 'unverified budget')
        for i in range(8):
            path = a.out/f'{g:02}-{i}.gz'
            trial = inflate(path)
            q = trial['query']
            r = trial['result']
            require(q == dict(config=d['script'], n=d['n'], detail=True, seed=seed, goal=pool.team.goal)
                    and r['omit'] == i, 'different budget or activation')
            replay = dict(q, n=a.replay, config=render(p, pool.team, DURATION, a.replay))
            actual = profile(a, replay, i)
            require(actual['values'] == r['values'][:a.replay] and
                    (a.replay < d['n'] or actual == r), 'replay mismatch')
            observed.append(r)
            replays.append(encode(dict(q, omit=i, profile=True, values=r['values'], gold=g, team=TEAM)))
            trials.append(path)
        v = point(g, d['script'], seed, observed)
        require(values == observed[0]['values'] and v == load_latest(a.out/f'{g:02}.json'),
                'wrong anchor or decomposition')
        points.append(v)
        if len(points) % 10 == 0:
            print(g, 'checked', flush=True)
    require(len(points) == 39, 'incomplete gold range')
    amount = sum(x['n'] for x in points)
    doc = dict(**meta, points=points, replay=a.replay, comparisons=amount*7, samples=amount*8)
    with ZipFile(a.archive, 'x') as z:
        zip_write(z, 'direct.json', encode(doc))
        zip_write(z, 'replay.jsonl', b'\n'.join(replays)+b'\n')
        for f in trials:
            zip_write(z, 'trials/'+f.name, f.read_bytes())
    public(a.out/'direct.js', doc)
    print('verified', len(points), amount*8, digest(a.out/'direct.js'), digest(a.archive))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('sensor', 'binary', 'root', 'out'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--phase', choices=(2, 3), type=int, required=True)
    parser.add_argument('--gold', type=int)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--replay', type=int, default=4)
    args = parser.parse_args()
    (report if args.archive else run)(args)
