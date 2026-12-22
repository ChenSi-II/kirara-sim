"""Redistribute substats at fixed spending, rotation, weapons, sets and main stats.

The incoming plan is the only input from an earlier round. Blind four-sample
probes explore each member separately, then whole-party combinations compete.
Only plans pass to the standard review screen. No validation score is read.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
from itertools import combinations, islice, permutations, product
import json
import math
from pathlib import Path
import time

from ..model import require
from .audit import near, read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .engine import Bench, Evaluator, ratio, SEED_SPACE, stable_seed
from .feedback import redistribute
from .handoff import collect, combine
from .prescreen import digest, read
from .roster import BY_KEY
from .rules import Plan, DURATION, freeze, render, valid_rolls, validate
from .run import atomic, encode, load_latest
from .search import interleave, search_version, STAGES


VERSION = 'refit-1'
PROBES = 4
RUNOFF = 24
PER_SLOT = 23
JOIN = 24
KEEP = 6


def move(b, gold, donor, to, n):
    rolls = dict(b.rolls)
    if donor == to or n < 1 or rolls.get(donor, 0) <= n or to not in rolls:
        return None
    rolls[donor] -= n
    rolls[to] += n
    key = freeze(rolls)
    if valid_rolls(b.mains, key, gold):
        return b._replace(rolls=key)
    return None


def variants(b, g, stats):
    """Keep each positive stat type. Include both sides of any crit threshold."""
    keys = tuple(dict(b.rolls))
    if len(keys) < 3:
        return
    power = [k for k in keys if k not in ('cr', 'cd', 'er')]
    over = stats['overflow']/max(stats['critable'], 1)
    cr = stats['rate']/max(stats['critable'], 1)
    cd = stats['critDamage']/max(stats['critable'], 1)
    gap = round((min(.99, .5*cr + .25*cd)-cr)/.03305)
    excess = max(1, round(over/.03305))

    def crit():
        for n in dict.fromkeys((excess, abs(gap), 2, 1, 4, 6, excess+1)):
            yield move(b, g, 'cr', 'cd', n)
            yield move(b, g, 'cd', 'cr', n)

    def scaling():
        for n in dict.fromkeys((excess if over > .01 else 2, 1, 3, 6, 4)):
            for donor in ('cr', 'cd'):
                for k in power:
                    yield move(b, g, donor, k, n)
                    yield move(b, g, k, donor, n)

    def energy():
        if 'er' not in keys:
            return
        for n in (3, 6, 1, 9, 2, 4):
            for target in (power or ['cd']):
                yield move(b, g, 'er', target, n)
            for donor in ('cr', 'cd') if over > .015 else ('cd', 'cr'):
                key = redistribute(b.mains, b.rolls, g >= 12, 'er', n, (donor, *power))
                if key:
                    yield b._replace(rolls=key)

    def all_pairs():
        for n in (2, 1, 4, 7):
            for donor, target in permutations(keys, 2):
                yield move(b, g, donor, target, n)

    seen = {b}
    streams = ((x for x in stream if x is not None)
               for stream in (crit(), energy(), scaling(), all_pairs()))
    for item in interleave(streams):
        if item not in seen:
            seen.add(item)
            yield item


def candidates(base, results):
    """Combine the two leading single-member variants with and without the base."""
    ranks = []
    for i in range(4):
        options = [p for p in results if p.members[i] != base.members[i]]
        options.sort(key=lambda p: -results[p])
        if options:
            ranks.append((i, options[:2]))
    for count in range(len(ranks), 1, -1):
        for slots in combinations(ranks, count):
            for group in product(*(choices for _, choices in slots)):
                combo = base
                for (i, _), parent in zip(slots, group):
                    combo = combo.change(i, rolls=parent.members[i].rolls)
                yield combo


def shortlist(base, scored):
    """Protect the best individual change on each teammate from crowding out."""
    ranked = sorted(scored, key=lambda p: -scored[p])
    offered = [base, *ranked[:6]]
    for i in range(4):
        for p in ranked:
            if p.members[i] != base.members[i] and all(
                    p.members[j] == base.members[j] for j in range(4) if j != i):
                offered.append(p)
                break
    return list(dict.fromkeys(offered))


def propose(pool, g, base, bench, phase):
    started = time.monotonic()
    ev = Evaluator(pool, g, bench, VERSION+'-'+str(phase), lambda *_: None)
    scores = {}
    def evaluate(p, k='probe'):
        result = ev.evaluate(p, PROBES if k=='probe' else RUNOFF, k)
        if result and (not pool.team.goal or result.samples[0]['eligible']):
            if k == 'probe':
                scores[p] = result.summary()[0]
            return result
        return None

    initial = evaluate(base)
    require(initial, 'missing initial reaction or execution')
    for i, b in enumerate(base.members):
        for changed in islice(variants(b, g, initial.observations[i]), PER_SLOT):
            evaluate(base.change(i, rolls=changed.rolls))
    combined = list(islice(candidates(base, scores), JOIN))
    for p in combined:
        evaluate(p)
    for p in shortlist(base, scores):
        evaluate(p, 'runoff')
    require(not ev.failures, 'failed refit simulation')
    return dict(team=pool.team.key, gold=g, version=VERSION, phase=phase, initial=base,
                trials=ev.all_trials, samples=ev.samples, seconds=round(time.monotonic()-started, 3))


def check_item(pool, g, base, phase, data, bench=None):
    """Audit the locked gear, the two races and every recorded trial."""
    require((data['team'], data['gold'], data['version'], data['phase']) ==
            (pool.team.key, g, VERSION, phase), 'wrong refit point')
    require(Plan.decode(data['initial']) == base, 'changed earlier plan')
    seen, scored, runoff, raced = set(), {}, {}, []
    singles = [set() for _ in range(4)]
    joint = 0
    skipped = samples = 0
    for step, n, values, se, reaction, raw in data['trials']:
        p = Plan.decode(raw)
        validate(p, pool.team, pool.catalog, g)
        require(p.rotation == base.rotation, 'changed actions')
        for b, old in zip(p.members, base.members):
            require(b._replace(rolls=old.rolls) == old and
                    set(dict(b.rolls)) == set(dict(old.rolls)) and
                    sum(dict(b.rolls).values()) == sum(dict(old.rolls).values()), 'changed gear')
        require(len(values)==1 and math.isfinite(values[0]) and values[0]>0
                and math.isfinite(se) and se>=0 and (reaction is None or 0<=reaction<=1),
                'invalid refit scores')
        good = not pool.team.goal or reaction is not None
        if step=='probe':
            require(not raced and n == PROBES and p not in seen, 'invalid probe')
            changes = [i for i in range(4) if p.members[i] != base.members[i]]
            if len(changes) == 1:
                require(not joint, 'single after joint probe')
                slot, = changes
                singles[slot].add(p.members[slot])
                require(len(singles[slot]) <= PER_SLOT, 'too many single probes')
            elif changes:
                joint += 1
                require(joint <= JOIN and all(p.members[i] in singles[i] for i in changes),
                        'unmeasured joint component')
            seen.add(p)
            if good:
                scored[p] = values[0]
            else:
                skipped += 1
        else:
            require(step=='runoff' and n == RUNOFF and p in scored and p not in raced, 'invalid runoff')
            raced.append(p)
            if good:
                runoff[p] = (values[0], se, reaction)
        samples += n
    require(scored and next(iter(scored)) == base and base in runoff, 'missing base')
    require(len(seen)<=1+4*PER_SLOT+JOIN and raced==shortlist(base,scored)
            and data['samples']==samples, 'trial count or shortlist mismatch')
    ranked = sorted(runoff, key=lambda p: -runoff[p][0])
    picks = [p for p in ranked if p!=base][:KEEP]
    if bench:
        for p in dict.fromkeys((base, ranked[0])):
            seed = stable_seed(SEED_SPACE, pool.team.key, g, VERSION+'-'+str(phase), 'runoff', DURATION)
            replay = bench.run(render(p,pool.team,DURATION,RUNOFF),RUNOFF,seed,pool.team.goal,True)
            m, err, rx = runoff[p]
            near(m,replay['mean'],'refit replay')
            near(err,replay['sd']/math.sqrt(RUNOFF),'refit error',.000051)
            require(rx == ratio(replay['success'],replay['eligible'])
                    and replay['trace']['particleCount']==19*RUNOFF,'refit reaction or drop')
    return picks, dict(version=VERSION, samples=samples, measured=len(seen),
                       excluded=skipped, raced=len(runoff), retained=len(picks))


def augmented(entry, extras, totals):
    """Charge the new simulations once. Retain the original search statistics."""
    known = {Plan.decode(x) for x in entry['options']}
    extra = [p for p in extras if p not in known]
    old = entry['meta']
    require('refit' not in old, 'refit already present')
    note = dict(totals, added=len(extra))
    meta = dict(old, refit=note, version=old['version']+'+'+VERSION,
                samples=old['samples']+note['samples'])
    return dict(entry, options=[*entry['options'], *json.loads(encode(extra))], meta=meta)


def records(root, pool, phase, partial):
    key = pool.team.key
    for g in range(pool.low, pool.high+1):
        if partial and not (root/key/f'{g:02d}-{phase}.json.gz').is_file():
            continue
        source = read_checkpoint(root, key, g, phase)
        d = source['detail']
        require((d['team'],d['gold'],d['phase'],d['duration']) == (key,g,phase,DURATION),
                'wrong input point')
        base = Plan.decode(source['plan'])
        validate(base, pool.team, pool.catalog, g)
        yield g, base


def filename(root, pool, g):
    return root/pool.team.key/f'{g:02d}.json.gz'


def lane(args, key):
    pool = Pool(BY_KEY[key], read_catalog())
    (args.out/key).mkdir(exist_ok=True)
    bench = Bench(args.binary)
    total = Counter()
    try:
        for g, base in records(args.baseline, pool, args.phase, args.available_only):
            if (args.out/'pause').exists():
                break
            f=filename(args.out,pool,g)
            if not f.exists():
                data = propose(pool, g, base, bench, args.phase)
                check_item(pool, g, base, args.phase, data)
                atomic(f, gzip.compress(encode(data), compresslevel=4, mtime=0))
            else:
                data = read(f)
                check_item(pool, g, base, args.phase, data)
            total.update(points=1, samples=data['samples'], trials=len(data['trials']))
    finally:
        bench.close()
    return total


def pack(args, keys, engine):
    c = read_catalog()
    entries = collect(args.offers,keys,engine,c)
    bench = Bench(args.binary)
    total = Counter()
    try:
        for key in keys:
            pool = Pool(BY_KEY[key], c)
            for g, base in records(args.baseline,pool,args.phase,False):
                data = read(filename(args.out,pool,g))
                options, counts = check_item(pool,g,base,args.phase,data,bench)
                entry = augmented(entries[key,g],options,counts)
                entries[key,g] = entry
                total.update(points=1, samples=counts['samples'], probed=counts['measured'],
                             added=entry['meta']['refit']['added'], excluded=counts['excluded'])
    finally:
        bench.close()
    require(len(entries)==total['points'], 'incomplete proposals')
    print('refit', dict(total), flush=True)
    combine(entries,engine,args.merged)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--workers', type=int, default=2, choices=range(1,9))
    p.add_argument('--teams')
    p.add_argument('--phase', type=int, choices=(0,1,2), default=2)
    p.add_argument('--available-only',action='store_true')
    p.add_argument('--offers',type=Path,action='append')
    p.add_argument('--merged',type=Path)
    p.add_argument('--pack-only',action='store_true')
    args=p.parse_args()
    keys=args.teams.split(',') if args.teams else list(BY_KEY)
    if len(keys)!=len(set(keys)) or set(keys)-set(BY_KEY):
        p.error('unknown or duplicate team')
    if bool(args.merged)!=bool(args.offers) or (args.pack_only and not args.merged):
        p.error('use --merged and --offers together')
    if args.available_only and args.merged:
        p.error('do not publish partial teams')
    manifest=load_latest(args.baseline/'manifest.json')
    require(manifest and manifest['seedSpace']==SEED_SPACE and manifest['duration']==DURATION and
            manifest['phases'][args.phase]==STAGES[args.phase]._asdict(), 'invalid input series')
    engine=digest(args.binary)
    settings=dict(version=VERSION, engine=engine, origin=manifest['engine'],
                  phase=args.phase, seedSpace=SEED_SPACE, search=search_version(),
                  policy=digest(Path(__file__)))
    args.out.mkdir(exist_ok=True, parents=True)
    cfg=args.out/'refit-settings.json'
    if cfg.exists():
        require(load_latest(cfg)==settings,'refit policy changed')
    else:
        require(not args.pack_only and not any(args.out.glob('*/*.json.gz')), 'missing refit policy')
        atomic(cfg, encode(settings))
    if not args.pack_only:
        total = Counter()
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futures={ex.submit(lane,args,k):k for k in keys}
            for future in as_completed(futures):
                total.update(future.result())
                print(futures[future],dict(total),flush=True)
    if args.merged and not (args.out/'pause').exists():
        pack(args,keys,engine)


if __name__=='__main__':
    main()
