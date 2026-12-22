"""Seed new teams from checked plans for the same on-field character.

The transfer only uses inputs. It never reads the old DPS, ranks teams by
their old scores, or assumes that swapping in a new support is free.
"""
import argparse
from collections import Counter
import gzip
from pathlib import Path

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .engine import SEED_SPACE
from .evolve import xiao_c6_routes
from .exchange import match_driver, match_supports, partners
from .roster import ADDITIONS
from .rules import DURATION, Plan, cost, render, validate
from .run import atomic, encode, load_latest


def copy_inputs(pool, g, other, donor):
    """Match the actor by name, including after a slot permutation."""
    t = pool.team
    if t.names[0] != other.names[0]:
        return
    shared = set(t.names) & set(other.names)
    if len(shared) < 2:
        return
    # Keep an independent fresh build for the new supports. Do not carry
    # limited weapons or a level increase across different character names.
    p = pool.tier(pool.seed(pool.low), g)
    for i, name in enumerate(t.names):
        if name in shared:
            b = donor.members[other.names.index(name)]
            if b.weapon in pool.roles[i].weapons and b.artifact in pool.roles[i].sets:
                p = p.change(i, **b._asdict())
    p = pool.tier(p, g)
    p = next(match_driver(t, p, other, donor), p)
    p = next(match_supports(t, p, other, donor), p)
    used = cost(p, t.names, pool.catalog)
    step = 1 if used < g else -1
    for _ in range(abs(g-used)):
        # For spare copies favor the newcomer, then the carry. When the
        # switch costs more up front, give up refinements before character
        # breakpoints and preserve C6 Xiao where possible.
        def preference(candidate):
            i = next(i for i, pair in enumerate(zip(p.members, candidate.members))
                     if pair[0] != pair[1])
            if step > 0:
                return (t.names[i] in shared, i, candidate.members[i].cons == p.members[i].cons)
            return (i == 0, candidate.members[i].cons != p.members[i].cons, -i)
        p = min(pool.step(p, g, step), key=preference)
    validate(p, t, pool.catalog, g)
    yield p


def collect(root, targets, catalog, phase=1):
    manifest = load_latest(root/'manifest.json')
    require(manifest['duration'] == DURATION and manifest['seedSpace'] == SEED_SPACE, 'source series')
    rows = []
    counts = Counter()
    cache = {}
    for team in targets:
        pool = Pool(team, catalog)
        sources = [Pool(o, catalog) for o in partners(team) if team.names[0] == o.names[0]
                   and o not in targets and (root/o.key).is_dir()]
        for g in range(pool.low, pool.high+1):
            plans = {}
            for other in sources:
                n = max(other.low, min(g, other.high))
                key = other.team.key, n
                if key not in cache:
                    record = read_checkpoint(root, *key, phase)
                    donor = Plan.decode(record['plan'])
                    validate(donor, other.team, catalog, n)
                    detail = record['detail']
                    require(render(donor, other.team, DURATION, detail['n']) == detail['script'],
                            'donor mismatch')
                    cache[key] = donor
                for p in copy_inputs(pool, g, other.team, cache[key]):
                    plans[p] = None
                    counts['copied'] += 1
            if team.names[0] == 'xiao':
                for p in list(plans)[:2]:
                    for q in xiao_c6_routes(pool, g, p):
                        validate(q, team, catalog, g)
                        plans[q] = None
                        counts['c6'] += 1
            plans[pool.seed(g)] = None
            first, *rest = plans
            rows.append([team.key, g, dict(plan=first, shortlist=rest)])
            counts['points'] += 1
            counts['seeds'] += len(plans)
    return rows, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', required=True, type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    rows, counts = collect(args.baseline, ADDITIONS, read_catalog())
    require(not args.out.exists(), 'use a new output')
    atomic(args.out, gzip.compress(encode(rows), mtime=0))
    print(dict(counts))


if __name__ == '__main__':
    main()
