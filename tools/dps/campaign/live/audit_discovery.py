"""Reconstruct the compressed action search and sample both rounds of the race."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

from ..model import require
from .audit import near
from .builds import Pool
from .catalog import read_catalog
from .composer import decode
from .discover import inflate
from .engine import SEED_SPACE, Bench, ratio, stable_seed
from .evolve import family
from .roster import BY_KEY
from .rules import DURATION, Plan, render, validate
from .search import route


def check_point(row, pool, gold, version, expected, bench=None):
    team, catalog = pool.team, pool.catalog
    meta = row['meta']
    require(row['gold'] == gold and row['team'] == team.key, 'location')
    require(meta['version'] == version and len(meta['rounds']) == 7, 'search protocol')
    require(len(row['errors']) == meta['invalid'], 'invalid count')
    members = []
    for m in row['members']:
        p = Plan.decode([m, [0]*6])
        validate(p, team, catalog, gold)
        members.append(p.members)
    rotations = []
    for raw in row['rotations']:
        r = tuple(raw)
        require(len(r) in (6, 14), 'rotation length')
        require(all(type(z) is int and 0 <= z < dim for z, dim in zip(r, pool.dims)), 'base input')
        if len(r) == 14:
            decode(team, Plan(members[0], r))
        rotations.append(r)
    require(len(set(members)) == len(members) and len(set(rotations)) == len(rotations), 'duplicate dictionary')
    samples = excluded = 0
    screened, raced, counted = {}, {}, {}
    families = Counter()
    spans = []
    for item in row['trials']:
        stage, n, values, se, reaction, (a, b) = item
        require(stage in ('weave', 'race') and n == (2 if stage == 'weave' else 9), 'trial count')
        require(len(values) == 1 and math.isfinite(values[0]) and values[0] > 0 and se >= 0, 'trial')
        require(reaction is None or 0 <= reaction <= 1, 'reaction rate')
        require(0 <= a < len(members) and 0 <= b < len(rotations), 'dictionary index')
        current = Plan(members[a], rotations[b])
        bucket = screened if stage == 'weave' else raced
        require(current not in bucket, 'duplicate trial')
        bucket[current] = item
        samples += n
        if stage == 'race':
            require(current in counted, 'unscreened race entrant')
            continue
        if team.goal and reaction is None:
            excluded += 1
            continue
        counted[current] = values[0]
        families[family(current, team.names[0])] += 1
        spans.append((len(screened), values[0]))
    require(samples == meta['samples'] and excluded == meta['excluded'], 'total samples')
    require(len(screened) == meta['measured'], 'input screen count')
    require(len(screened) <= expected, 'larger than requested campaign')
    require(len(screened) == meta['rounds'][-1][0], 'missing final round')
    require(meta['families'] == dict(families), 'input families')
    require(meta['routes'] == len({route(p) for p in counted}), 'different investment paths')
    require(meta['scripts'] == len({p.rotation for p in counted}), 'different input sequences')
    require(meta['composed'] == sum(len(p.rotation) > 6 for p in counted), 'composed inputs')
    for end, maximum in meta['rounds']:
        near(maximum, max(score for i, score in spans if i <= end), 'round winner', .00551)
    finalists = {p: rec for p, rec in raced.items() if not team.goal or rec[4] is not None}
    offers = [Plan.decode(x) for x in row['options']]
    require(len(finalists) == meta['raced'], 'retained race count')
    require(len(set(offers)) == len(offers) == meta['retained'], 'retained options')
    require(offers and all(p in finalists for p in offers), 'missing race score')
    require(finalists[offers[0]][2][0] == max(x[2][0] for x in finalists.values()), 'best nominee')
    if bench:
        for p, trial in [(next(iter(counted)), screened[next(iter(counted))]),
                         (offers[0], finalists[offers[0]])]:
            step, n, values, error, rx, _ = trial
            start = stable_seed(SEED_SPACE, team.key, gold, version, step, DURATION)
            scene = bench.run(render(p, team, DURATION, n), n, start, team.goal, True)
            near(values[0], scene['mean'], 'replay mean')
            near(error, scene['sd']/math.sqrt(n), 'replay standard error', .000051)
            require(rx == ratio(scene['success'], scene['eligible']), 'replay reaction')
            require(scene['trace']['particleCount'] == 19*n, 'replay drops')
    return Counter(points=1, samples=samples, trials=len(row['trials']), invalid=meta['invalid'],
                   measured=meta['measured'], composed=meta['composed'], excluded=excluded,
                   raced=meta['raced'], retained=len(offers), scripts=meta['scripts'],
                   routes=meta['routes'], replayed=11 if bench else 0)


def audit(root, teams, binary=None, offered=None):
    catalog = read_catalog()
    cfg = json.loads((root/'settings.json').read_bytes())
    require(cfg['seedSpace'] == SEED_SPACE, 'seed domain')
    if binary:
        require(hashlib.sha256(binary.read_bytes()).hexdigest() == cfg['engine'], 'replay engine')
    offers = None
    if offered:
        payload = inflate(offered)
        versions=payload.get('versions',[payload.get('version')])
        require((payload['seedSpace'], payload['engine'], versions) ==
                (cfg['seedSpace'], cfg['engine'], [cfg['version']]), 'wrong delivery')
        offers = {(item['team'],item['gold']): item for item in payload['items']}
        require(len(offers) == len(payload['items']), 'duplicate offers')
    bench = Bench(binary) if binary else None
    totals = Counter()
    per_team = {}
    try:
        for key in teams:
            pool = Pool(BY_KEY[key], catalog)
            expected = cfg['focus'] if pool.team.names[0] in ('hutao','yanfei','xiao') else cfg['depth']
            summary = Counter()
            for g in range(pool.low, pool.high+1):
                f = root/key/f'{g:02d}.json.gz'
                try:
                    row = inflate(f)
                    if offers is not None:
                        item = offers[(key, g)]
                        require(item == {k: row[k] for k in ('team','gold','options','meta')}, 'delivery')
                    summary.update(check_point(row, pool, g, cfg['version'], expected, bench))
                except Exception as err:
                    raise ValueError(f'{f}: {err}') from err
            totals.update(summary)
            per_team[key] = dict(summary)
            print(key, summary['points'], summary['measured'], summary['samples'],
                  summary['excluded'], summary['invalid'], flush=True)
    finally:
        if bench:
            bench.close()
    return dict(meta=cfg, total=dict(totals), teams=per_team)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--teams')
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--offers', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    keys = args.teams.split(',') if args.teams else list(BY_KEY)
    summary = audit(args.root, keys, args.binary, args.offers)
    print(json.dumps(summary['total'], sort_keys=True))
    if args.report:
        args.report.write_text(json.dumps(summary, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
