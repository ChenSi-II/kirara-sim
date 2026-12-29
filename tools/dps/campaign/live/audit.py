"""Audit raw samples, exact spends, and all five pieces without trusting the UI."""
import argparse
import gzip
import hashlib
import itertools
import json
import math
import statistics
from collections import Counter
from pathlib import Path

from ..model import ROLL, SLOTS, STANDARD_CHARACTERS, STANDARD_WEAPONS, require
from .catalog import read_catalog
from .engine import SEED_SPACE, Bench, ratio, stable_seed
from .roster import BY_KEY
from .rules import DURATION, Plan, gold_range, render, validate
from .run import public_point, snapshot
from .search import PHASES, STAGES


def near(actual, expected, label, eps=.000501):
    require(math.isfinite(actual) and abs(actual-expected) <= eps,
            f'{label}: {actual} vs {expected}')


def audit_build(members, names, catalog, gold):
    """Reconstruct spend and enumerate all subsets from public data."""
    require([m['name'] for m in members] == list(names), 'member order')
    max100 = 4 if gold >= 16 else 1 if gold >= 8 else 0
    require(sum(m['level'] == 100 for m in members) <= max100, 'level quota')
    spent = 0
    bonus = 4 if gold >= 12 else 0
    for m in members:
        name, weapon = m['name'], m['weapon']
        ch, w = catalog['characters'][name], catalog['weapons'][weapon]
        require(m['level'] in (90, 100) and 0 <= m['cons'] <= 6, 'character')
        require(m['set'] in catalog['sets'] and ch['type'] == w['type'], 'gear class')
        if ch['rarity'] == 5 and name not in STANDARD_CHARACTERS:
            if name in ('xianyun','shenhe','kamisatoayaka','ganyu','xiao','hutao'):
                spent += max(1, m['cons'])
            else:
                spent += m['cons'] + 1
        else:
            require(m['cons'] == 6, 'expected free C6')
        if w['rarity'] == 5 and weapon not in STANDARD_WEAPONS:
            require(1 <= m['refine'] <= 5, 'weapon rank')
            spent += m['refine']
        else:
            require(m['refine'] == (5 if w['rarity'] == 4 else 1), 'free weapon rank')
        rolls, mains = m['rolls'], m['mains']
        require(1 <= len(rolls) <= 5 and all(type(v) is int and v > 0 for v in rolls.values()),
                'roll types')
        if len(rolls) == 1:
            stat = next(iter(rolls))
            require(rolls[stat] <= (8 if stat in mains else 14), 'single stat')
        elif len(rolls) == 2:
            require(sum(rolls.values()) <= 20 and max(rolls.values()) <= 10, 'two stats')
        else:
            for count, limit in [(3, 32), (4, 34), (5, 36)]:
                for subset in itertools.combinations(rolls.values(), count):
                    require(sum(subset) <= limit+bonus, f'{count}-stat subset {subset}')
            require(rolls.get('cr', 0) + rolls.get('cd', 0) <= 24+bonus, 'double crit')
        pieces = m['pieces']
        require(len(pieces) == 5 and len(mains) == 3, 'five pieces required')
        allocated = Counter()
        for slot, main, piece in zip(SLOTS, ('hp', 'atk', *mains), pieces):
            sub = piece['substats']
            require(piece['slot'] == slot and piece['main'] == main, 'main stat')
            require(len(sub) == 4 and main not in sub and sum(sub.values()) == 9
                    and all(k in ROLL and type(v) is int and 1 <= v <= 6 for k, v in sub.items()),
                    'illegal substats')
            allocated.update(sub)
        require({k: allocated[k] for k in rolls} == rolls, 'allocated rolls')
    require(spent == gold, f'budget {gold}, spent {spent}')


def read_checkpoint(root, key, gold, phase):
    p = root/key/f'{gold:02d}-{phase}.json.gz'
    return json.loads(gzip.decompress(p.read_bytes()))


def verify_samples(scene, values, n, duration):
    require(len(values) == scene['n'] == n and scene['duration'] == duration, 'sample size')
    require(all(math.isfinite(v) and v > 0 for v in values), 'DPS samples')
    avg, sd = statistics.fmean(values), statistics.stdev(values)
    near(scene['mean'], avg, 'mean')
    near(scene['sd'], sd, 'standard deviation')
    require(0 <= scene['success'] <= scene['eligible'] <= scene['hits'], 'reaction denominator')
    require(scene['rate'] == ratio(scene['success'], scene['eligible']), 'reaction rate')
    require(0 <= scene['rite'] <= 1, 'major rite uptime')
    require(len(scene['members']) == 4, 'team statistics')
    near(sum(m['dps'] for m in scene['members']), avg, 'member total', .021)
    for m in scene['members']:
        near(sum(m['sources'].values()), m['dps'], 'source total', .00501*(1+len(m['sources'])))
        require(m['overflow'] is None or m['overflow'] >= 0, 'negative excess crit')
    return avg, sd


def verify_control(d, rec):
    control = d['particles']
    n = control['n']
    require(control['source'] == 4 and control['alternate'] == 5 and n == min(192, d['n']),
            'particle sampling')
    require(len(rec['controlValues']) == 1, 'particle samples')
    diffs = []
    for i, (base, alt) in enumerate(zip(rec['values'], rec['controlValues'])):
        require(len(alt) == n, 'particle sample count')
        near(control['base'][i], statistics.fmean(base[:n]), 'paired base')
        near(control['changed'][i], statistics.fmean(alt), 'paired control')
        diffs.append([b-a for a, b in zip(base, alt)])
    near(control['delta'], statistics.fmean(map(statistics.fmean, diffs)), 'particle change')
    near(control['half'], 1.96*math.sqrt(sum(statistics.variance(v)/n for v in diffs)),
         'paired uncertainty')


def verify_cross(d, rec, team, plan, bench=None, replay=0):
    from .composer import guard_release
    data, crossed = d['switches'], rec['mixValues']
    base = rec['compareValues']
    n = len(base)
    published = rec['values'][0][:n]
    require(data['n'] == n == d['prior']['n'], 'crossed sample count')
    near(data['origin'], statistics.fmean(base), 'old mean')
    prev, = [Plan.decode(x[-1]) for x in rec['trials'] if x[0] == 'compare']
    configurations = dict(gear=plan._replace(rotation=prev.rotation),
                          inputs=prev._replace(rotation=plan.rotation))
    for kind, values in [*crossed.items(), ('both', published)]:
        require(n == len(values) and all(v > 0 for v in values), 'crossed values')
        diff = [y-x for x, y in zip(base, values)]
        near(data[kind]['mean'], statistics.fmean(values), kind+' mean')
        near(data[kind]['delta'], statistics.fmean(diff), kind+' change')
        near(data[kind]['half'], 1.96*statistics.stdev(diff)/math.sqrt(n), kind+' uncertainty')
        if replay and kind != 'both':
            k = min(replay, n)
            seed = d['scenes'][0]['seed']
            trial = configurations[kind]
            if trial not in (plan, prev):
                trial = guard_release(team, trial)
            out = bench.run(render(trial, team, DURATION, k), k, seed, team.goal, True)
            for j, (actual, target) in enumerate(zip(out['values'], values)):
                near(actual, target, f'crossed {kind} seed {seed+j}', .00001)
    interaction = [z-x-y+a for a, x, y, z in zip(base, crossed['gear'], crossed['inputs'], published)]
    near(data['interaction']['delta'], statistics.fmean(interaction), 'interaction')
    near(data['interaction']['half'], 1.96*statistics.stdev(interaction)/math.sqrt(n),
         'interaction uncertainty')


def verify_inputs(d, rec, team, plan, bench=None, replay=0):
    """Rebuild each alternative rotation, retaining equipment and support order."""
    from .controls import alternatives

    lab = d['actions']
    seed = d['scenes'][0]['seed']
    n = lab['n']
    base = rec['values'][0][:n]
    expected = dict(alternatives(team, plan, extended=d['phase'] == 3))
    require(2 <= n <= d['n'], 'input sample count')
    if 'pairs' in lab:
        from .pairwise import measure
        measure(rec)
    require(len(lab['cases']) == len(expected) == len(rec['inputValues']), 'missing control')
    near(lab['reference'], statistics.fmean(base), 'control reference')
    for case, data in zip(lab['cases'], rec['inputValues']):
        trial = expected.pop(case['name'])
        require(trial.members == plan.members and trial.rotation[0] == plan.rotation[0], 'control build')
        require(trial.rotation[2:5] == plan.rotation[2:5], 'control support skills')
        config = render(trial, team, DURATION, n)
        require(config[config.index('active '):] == case['body'], 'control script')
        require(len(data) == n and all(x > 0 for x in data), 'control sample data')
        near(case['mean'], statistics.fmean(data), 'control mean')
        near(case['sd'], statistics.stdev(data), 'control deviation')
        changes = [x-y for x, y in zip(data, base)]
        near(case['delta'], statistics.fmean(changes), 'control difference')
        near(case['half'], 1.96*statistics.stdev(changes)/math.sqrt(n), 'control half width')
        stats = case['stats']
        require(0 <= stats['success'] <= stats['eligible'] <= stats['hits'], 'control reaction')
        require(stats['rate'] == ratio(stats['success'], stats['eligible']), 'control rate')
        if replay:
            k = min(n, replay)
            out = bench.run(render(trial, team, DURATION, k), k, seed, team.goal, True)
            for i, (actual, target) in enumerate(zip(out['values'], data)):
                near(actual, target, f"input {case['name']} seed {seed+i}", .00001)


def verify_alternatives(rec,team,gold,catalog,stage,bench=None,replay=0,*,check_trials=True):
    from .options import VERIFY, equipment
    from .rules import allocation
    d=rec['detail']
    plans=rec.get('alternatives',[])
    rows=d.get('alternatives',[])
    primary=Plan.decode(rec['plan'])
    base=allocation(primary,team.names,catalog)
    require(list(base)==list(d['cost']), 'primary investment')
    require(len(rows)==len(plans)<= (3 if stage.key=='review' else 2), 'alternative count')
    existing={equipment(primary)}
    for x,rt in zip(rows,plans):
        plan=Plan.decode(rt['plan'])
        validate(plan,team,catalog,gold)
        audit_build(x['members'],team.names,catalog,gold)
        for b,m in zip(plan.members,x['members']):
            require((b.cons,b.weapon,b.refine,b.artifact,list(b.mains),dict(b.rolls),b.level)==
                    (m['cons'],m['weapon'],m['refine'],m['set'],m['mains'],m['rolls'],m['level']),
                    'alternative member')
        paid=allocation(plan,team.names,catalog)
        require(tuple(x['cost'])==paid and sum(paid)==gold and x['different']==(paid!=base), 'alternate investment')
        require(equipment(plan) not in existing,'repeated investment and weapon')
        existing.add(equipment(plan))
        n=x['n']
        require(n==VERIFY[stage.key] and x['script']==render(plan,team,DURATION,n), 'alternative config')
        require(x['trace']['particleCount']==19*n and x['trace']['drops']==list(range(361,7200,360)), 'alternative drops')
        values=rt['values']
        sample=x['scenes'][0]
        avg,sd=verify_samples(sample,values,n,DURATION)
        require(sample['seed']==d['scenes'][0]['seed'] and x['rate']==sample['rate'],'alternative seed or rate')
        if check_trials:
            require(any(r[0]=='select' and Plan.decode(r[-1])==plan for r in rec['trials']), 'not shortlisted')
            require(any(r[0]=='alternative' and r[1]==n and Plan.decode(r[-1])==plan for r in rec['trials']), 'not verified')
        near(x['mean'],avg,'alternative mean')
        near(x['half'],1.96*sd/math.sqrt(n),'alternative half')
        base_sample=rec['values'][0][:n]
        near(x['ref'],statistics.fmean(base_sample),'alternative reference')
        diff=[a-b for a,b in zip(values,base_sample)]
        near(x['paired']['delta'],statistics.fmean(diff),'alternative paired delta')
        near(x['paired']['half'],1.96*statistics.stdev(diff)/math.sqrt(n),'alternative paired error')
        if replay:
            k=min(n,replay)
            replayed=bench.run(render(plan,team,DURATION,k),k,sample['seed'],team.goal,True)
            for expected,actual in zip(values,replayed['values']):
                near(expected,actual,'alternative replay',.00001)


def audit_record(rec, team, gold, phase, catalog, every_trial=False, bench=None, replay=0,
                 seed_space=SEED_SPACE):
    d = rec['detail']
    stage = STAGES[phase]
    require((d['team'], d['gold'], d['phase']) == (team.key, gold, phase), 'checkpoint key')
    plan = Plan.decode(rec['plan'])
    validate(plan, team, catalog, gold)
    audit_build(d['members'], team.names, catalog, gold)
    for b, m in zip(plan.members, d['members']):
        require((b.cons, b.weapon, b.refine, b.artifact, list(b.mains), dict(b.rolls), b.level) ==
                (m['cons'], m['weapon'], m['refine'], m['set'], m['mains'], m['rolls'], m['level']),
                'member does not match plan')
    require(d['script'] == render(plan, team, DURATION, d['n']), 'GCSL differs from plan')
    require(len(d['scenes']) == len(rec['values']) == 1 and d['n'] == stage.verify, 'verification')
    require(len(rec['errors']) == d['invalid'], 'invalid count')
    require(sum(pair[1] for pair in rec['trials']) == d['samples'], 'simulated count')
    require(sum(v['winner'] for v in d['selection']) == 1, 'winner marker')
    require(any(pair[0] == 'verify' and pair[1] == d['n'] and pair[-1] == rec['plan']
                for pair in rec['trials']), 'winner not tested')
    if every_trial:
        for entry in rec['trials']:
            validate(Plan.decode(entry[-1]), team, catalog, gold)
    results = []
    for i, seconds in enumerate((DURATION,)):
        scene, values = d['scenes'][i], rec['values'][i]
        seed = stable_seed(seed_space, team.key, gold, stage.key, 'verify', seconds)
        require(scene['seed'] == seed, 'independent validation seed')
        results.append(verify_samples(scene, values, stage.verify, seconds))
        if replay:
            k = min(replay, d['n'])
            data = bench.run(render(plan, team, seconds, k), k, seed, team.goal, True)
            for j, (observed, expected) in enumerate(zip(data['values'], values)):
                near(observed, expected, f'{seconds}s seed {seed+j}', .00001)
            if 'particles' in d:
                k = min(replay, d['particles']['n'])
                data = bench.run(render(plan, team, seconds, k, 5), k, seed, team.goal, True)
                for j, (observed, expected) in enumerate(zip(data['values'], rec['controlValues'][i])):
                    near(observed, expected, f'control {seconds}s seed {seed+j}', .00001)
    near(d['mean'], statistics.fmean(v for v, _ in results), 'combined mean')
    near(d['half'], 1.96*math.sqrt(sum(sd**2/stage.verify for _, sd in results)), 'uncertainty')
    require(d['rate'] == ratio(sum(s['success'] for s in d['scenes']),
                               sum(s['eligible'] for s in d['scenes'])), 'combined rate')
    trace = d['trace']
    require(trace['drops'] == list(range(361,7200,360)), 'wrong particle delivery frames')
    require(trace['particleCount'] == 19*d['n'], 'wrong neutral particle total')
    require(d['duration']==120, 'duration')
    if 'yanfei' in trace:
        y = trace['yanfei']
        counts = list(y['groups'].values())
        require(sum(a['hits'] for a in counts)==scene['hits'], 'charge hit count')
        require(sum(a['vaped'] for a in counts)==scene['success'], 'charge vaporize count')
        require(y['followVape']<=y['followUp']<=y['doubleHit']<=y['doubleCast']<=y['bursts'], 'Q window')
        for a in counts:
            require(a['hits']<=sum(a['seals']) and all(x<=y for x,y in zip(a['burst'],a['seals'])),
                    'seal count')
    if 'hutao' in trace:
        h = trace['hutao']
        require(sum(h['hits'])<=h['charges'], 'charged attack casts')
        for i,row in enumerate(h['shadows']):
            require(sum(row)<=h['windows'] and h['fullVapes'][i]<=row[-1], 'shadow count')
        if team.goal=='vaporize':
            require(sum(h['vaped'])==scene['success'], 'Hu Tao vaporize count')
    if 'compareValues' in rec:
        raw = rec['compareValues']
        prior = d['prior']
        require(not prior['same'] and len(raw)==prior['n'], 'paired count')
        diff = [a-b for a,b in zip(values,raw)]
        near(prior['delta'],statistics.fmean(diff),'paired improvement')
        near(prior['halfDelta'],1.96*statistics.stdev(diff)/math.sqrt(len(diff)), 'paired error')
    verify_alternatives(rec,team,gold,catalog,stage,bench,replay)
    if 'particles' in d:
        verify_control(d, rec)
    if 'actions' in d:
        verify_inputs(d, rec, team, plan, bench, replay)
    if 'switches' in d:
        verify_cross(d, rec, team, plan, bench, replay)
    return d

def audit(root, phase, teams, catalog=None, every_trial=False, binary=None, replay=0, public=None):
    catalog = catalog or read_catalog()
    manifest = json.loads((root/'manifest.json').read_bytes())
    require(manifest['phases'][phase] == STAGES[phase]._asdict(), 'phase mismatch')
    require(manifest['levels'] == [8, 12, 16] and manifest['particles'] == 4, 'rules mismatch')
    require(manifest['duration'] == DURATION and manifest['dropFrames'] == 360
            and manifest['dropCount'] == 1 and manifest['seedSpace'] == SEED_SPACE, 'campaign context')
    if public:
        idx = json.loads((public/'kirara-120-c1-index.js').read_bytes())[0]
        require(idx['meta'] == manifest, 'manifest mismatch')
        points = {t['id']: t['points'] for t in idx['teams']}
    if replay and not binary:
        raise ValueError('expected --binary for replay')
    bench = Bench(binary) if replay else None
    result = Counter()
    try:
        for key in teams:
            team = BY_KEY[key]
            low, high = gold_range(team.names, catalog)
            rows = []
            for g in range(low, high+1):
                try:
                    rec = read_checkpoint(root, key, g, phase)
                    d = audit_record(rec, team, g, phase, catalog, every_trial, bench, replay,
                                     manifest.get('seedSpace', 'live-7350-v1'))
                    rows.append(snapshot(d))
                    if public:
                        data = json.loads((public/public_point(key, g)).read_bytes())
                        require(data == [d], 'public data mismatch')
                    result.update(dict(points=1, members=4, artifacts=20, samples=d['samples'],
                                       trials=len(rec['trials']), invalid=d['invalid'],
                                       alternatives=len(d.get('alternatives',[])),
                                       extraArtifacts=20*len(d.get('alternatives',[])),
                                       extraSamples=sum(r['n'] for r in d.get('alternatives',[])),
                                       controls=int('particles' in d),
                                       inputTests=len(d.get('actions', {}).get('cases', [])),
                                       crossChecks=int('switches' in d)))
                except Exception as exc:
                    raise ValueError(f'{key} {g}g {STAGES[phase].key}: {exc}') from exc
            if public:
                require(points[key] == rows, f'{key} index mismatch')
            result['teams'] += 1
    finally:
        if bench:
            bench.close()
    data = dict(result, phase=STAGES[phase].key, engine=manifest['engine'], checkTrials=every_trial,
                replayPerScene=replay)
    if replay:
        data['replayEngine'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--phase', choices=PHASES, default='review')
    parser.add_argument('--teams', help='optional comma-separated keys')
    parser.add_argument('--check-trials', action='store_true')
    parser.add_argument('--replay', type=int, default=0, help='seeds per scene to re-simulate')
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--public', type=Path, help='also compare a completed public snapshot')
    args = parser.parse_args()
    if args.replay < 0:
        parser.error('expected nonnegative replay count')
    keys = args.teams.split(',') if args.teams else list(BY_KEY)
    report = audit(args.root, PHASES[args.phase], keys, every_trial=args.check_trials,
                   binary=args.binary, replay=args.replay, public=args.public)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
