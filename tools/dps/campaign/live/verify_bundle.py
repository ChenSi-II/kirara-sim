"""Check a 120 s release directly from its ZIP, optionally replaying every seed."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import statistics
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from ..model import require
from .audit import audit_build, near, verify_samples, verify_alternatives
from .engine import Bench, Score, SEED_SPACE, stable_seed
from .export import Tables, csv_bytes, digest, option_detail, replay_entry
from .pairwise import check_pairs
from .roster import BY_KEY
from .rules import DURATION, ENERGY, FIRST_FREE, Plan, gold_range, render, validate
from .run import atomic, encode
from .search import STAGES


def signature(path):
    result = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):
            result.update(block)
    return result.hexdigest()


def point(data, key, gold, phase, catalog, public, job):
    path = f'{key}/{gold:02d}'
    d = json.loads(data.read('details/'+path+'.json'))
    require((d['team'],d['gold'],d['phase']) == (key,gold,phase), 'identity')
    row = BY_KEY[key]
    audit_build(d['members'],row.names,catalog,gold)
    script = data.read('scripts/'+path+'.gcsim').decode()
    require(d['script'] == script and digest(script.encode()) == public['脚本SHA256'], 'GCSL digest')
    require(ENERGY in script.splitlines() and 'particle_threshold' not in script
            and 'ignore_burst_energy' not in script, 'timed energy')
    stage = STAGES[phase]
    require(d['duration']==DURATION and d['n']==stage.verify and len(d['scenes'])==1, 'duration')
    scene, = d['scenes']
    seed = stable_seed(SEED_SPACE,key,gold,stage.key,'verify',DURATION)
    require(scene['seed'] == seed == int(public['起始种子']), 'seed')
    require(job == replay_entry(d), 'replay job')
    values = json.loads(data.read('samples/'+path+'.json'))
    avg, sd = verify_samples(scene, values, d['n'], DURATION)
    near(d['mean'],avg,'average DPS')
    near(d['half'],1.96*sd/math.sqrt(d['n']),'95% half width')
    require(float(public['120秒DPS']) == d['mean'] and float(public['95%半宽']) == d['half']
            and int(public['独立复测场数']) == d['n'], 'table')
    require(d['trace']['drops'] == list(range(361,7200,360))
            and d['trace']['particleCount'] == 19*d['n'], 'neutral particles')
    if 'pairs' in d.get('actions', {}):
        check_pairs(d['actions'])
    return d, values


def check_options(data,d,values,catalog,extra,rows):
    key,gold=d['team'],d['gold']
    path=f'{key}/{gold:02d}'
    team=BY_KEY[key]
    rec=json.loads(data.read('options/'+path+'.json'))
    plan=Plan.decode(rec['plan'])
    validate(plan,team,catalog,gold)
    require(render(plan,team,DURATION,d['n'])==d['script'],'primary replay plan')
    rec.update(detail=d,values=[values])
    verify_alternatives(rec,team,gold,catalog,STAGES[d['phase']],check_trials=False)
    rows.add_alternatives(team,d)
    count=0
    for i,x in enumerate(d.get('alternatives',[]),1):
        require(data.read(f'options/{path}-{i}.gcsim').decode()==x['script'],'alternative GCSL')
        require(json.loads(next(extra))==replay_entry(option_detail(d,x)),'alternative replay job')
        count+=x['n']
    return count


def check_files(data):
    names = data.namelist()
    require(len(set(names)) == len(names), 'duplicate file names')
    listed = {}
    for line in data.read('SHA256SUMS').decode().splitlines():
        expected, key = line.split('  ', 1)
        require(key not in listed, f'duplicate manifest entry {key}')
        listed[key] = expected
    require(set(listed) == set(names)-{'SHA256SUMS'}, 'release manifest')
    for key, expected in listed.items():
        require(digest(data.read(key)) == expected, f'checksum mismatch at {key}')
    return len(listed)


def validate_zip(path):
    with zipfile.ZipFile(path) as data:
        files = check_files(data)
        info = json.loads(data.read('metrics.json'))
        require(info['meta']['seedSpace']==SEED_SPACE and info['meta']['duration']==120, 'campaign')
        catalog = json.loads(data.read('catalog.json'))
        table = list(csv.DictReader(io.StringIO(data.read('points.csv').decode('utf-8-sig'))))
        jobs = data.read('replay.jsonl').splitlines()
        require(info['points']==len(table)==len(jobs), 'points table count')
        require(info['meta']['freeC1']==sorted(FIRST_FREE),'free constellation policy')
        keys = {}
        n = 0
        extra=iter(data.read('replay-alternatives.jsonl').splitlines())
        rows=Tables(catalog)
        count=0
        for public, entry in zip(table, jobs):
            key, g = public['队伍编号'], int(public['实际金数'])
            d, values = point(data,key,g,info['phase'],catalog,public,json.loads(entry))
            count+=check_options(data,d,values,catalog,extra,rows)
            keys.setdefault(key,[]).append(g)
            n += len(values)
        require(not next(extra,None) and len(rows.alternatives)-1==info['options']['count'] and
                count==info['options']['samples'],'alternative totals')
        require(csv_bytes(rows.alternatives)==data.read('alternatives.csv'),'alternative summary')
        require(n == info['verified'] and len(keys) == info['teams'], 'counts')
        for key, golds in keys.items():
            low, high = gold_range(BY_KEY[key].names,catalog)
            require(golds == list(range(low,high+1)), f'non-contiguous gold ladder: {key}')
        return keys, dict(sha256=signature(path), files=files, teams=len(keys), points=len(jobs),
                          samples=n, alternatives=len(rows.alternatives)-1, extraSamples=count, phase=info['phase'], engine=info['meta']['engine'])


def compare_observation(expected, actual, label):
    """All counted actions must agree. Allow only arithmetic noise on sums."""
    if isinstance(expected, dict):
        require(isinstance(actual, dict) and actual.keys()==expected.keys(), label+' fields')
        for k, v in expected.items():
            compare_observation(v,actual[k],label+'.'+str(k))
    elif isinstance(expected,list):
        require(isinstance(actual,list) and len(expected)==len(actual),label+' size')
        for i,(x,y) in enumerate(zip(expected,actual)):
            compare_observation(x,y,f'{label}[{i}]')
    elif isinstance(expected,float):
        require(isinstance(actual,(int,float)) and math.isclose(expected,actual,abs_tol=1e-7,rel_tol=1e-12),
                f'{label} ({expected} vs {actual})')
    else:
        require(expected==actual,label)


def compare_scene(name, d, values, raw, n):
    """Recheck the response against the published samples, even on a cache hit."""
    cmd=replay_entry(d)
    require(0<n<=cmd['n'] and len(raw['values'])==raw['n']==n, 'replay size')
    for i, actual in enumerate(raw['values']):
        near(actual, values[i], f"{name} seed {cmd['seed']+i}", .00001)
    require(raw['trace']['particleCount'] == n*19, 'particle replay')
    require(d['trace']['events'] == raw['trace']['events'], 'first 35 s of inputs')
    near(raw['mean'],statistics.fmean(values[:n]),'sample mean',.00001)
    if n==cmd['n']:
        full = Score(raw,cmd['seed']).diagnostics()[0]
        compare_observation(d['scenes'][0],full,name+' scene')
        compare_observation(d['trace'],raw['trace'],name+' trace')


def replay_scene(d, values, bench, engine, n, directory=None):
    """Optionally preserve full replay data for independently released batches.

    A partial checkpoint may be available long before the final ZIP. Store
    the actual repeated samples, not just a passed flag. The final verifier
    checks the command, engine and response against the full archive again.
    """
    cmd=replay_entry(d)
    key=d['team']
    gold=d['gold']
    name=f'{key}/{gold:02d}'
    path=directory/key/f"{gold:02d}-{d['phase']}-{n}.json.gz" if directory else None
    cached=bool(path and path.is_file())
    if cached:
        obj=json.loads(gzip.decompress(path.read_bytes()))
        require(obj['command']==cmd and obj['engine']==engine and obj['name']==name
                and obj['n']==n, 'replay command mismatch')
        raw=obj['response']
        require(obj['digest']==digest(encode(raw)), 'replay response checksum')
    else:
        raw=bench.run(cmd['config'],n,cmd['seed'],cmd['goal'],True)
    compare_scene(name,d,values,raw,n)
    if path and not cached:
        obj=dict(engine=engine, command=cmd, n=n, name=name, response=raw, digest=digest(encode(raw)))
        path.parent.mkdir(exist_ok=True,parents=True)
        atomic(path,gzip.compress(encode(obj),compresslevel=3,mtime=0))
    return dict(points=1, samples=n, full=int(n==cmd['n']), savedSamples=n if cached else 0)


def replay_options(d,rec,bench,engine,prefix,scenes=None):
    counts=Counter()
    for i,(x,p) in enumerate(zip(d.get('alternatives',[]),rec.get('alternatives',[])),1):
        n=min(prefix or x['n'],x['n'])
        sub=scenes/f'alt{i}' if scenes else None
        r=replay_scene(option_detail(d,x),p['values'],bench,engine,n,sub)
        counts.update(alternatives=1,extraSamples=n,extraFull=r['full'],savedExtra=r['savedSamples'])
    return counts


def replay_team(path, key, golds, binary, prefix, cache, identity, scenes=None):
    """Replay the exact exported commands on a clean worker. Cache only verified rows."""
    bench = Bench(binary)
    total = Counter()
    try:
        with zipfile.ZipFile(path) as archive:
            for gold in golds:
                name = f'{key}/{gold:02d}'
                d = json.loads(archive.read('details/'+name+'.json'))
                check = cache/key/f'{gold:02d}.json' if cache else None
                if check and check.exists():
                    old = json.loads(check.read_bytes())
                    require(old['identity'] == identity and old['gold']==gold and old['team']==key,
                            'replay cache mismatch')
                    total.update(old['counts'])
                    continue
                cmd = replay_entry(d)
                n = min(prefix or cmd['n'],cmd['n'])
                values = json.loads(archive.read('samples/'+name+'.json'))
                counts = replay_scene(d,values,bench,identity[1],n,scenes)
                rec=json.loads(archive.read('options/'+name+'.json'))
                counts.update(replay_options(d,rec,bench,identity[1],prefix,scenes))
                if check:
                    check.parent.mkdir(exist_ok=True,parents=True)
                    atomic(check,encode(dict(identity=identity, team=key,gold=gold,counts=counts)))
                total.update(counts)
    finally:
        bench.close()
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--binary', type=Path, help='if present replay the samples with this dpsbench')
    parser.add_argument('--prefix',type=int,default=0,help='0 for all published seeds, else first N')
    parser.add_argument('--workers', type=int,default=2,choices=range(1,9))
    parser.add_argument('--report', type=Path)
    parser.add_argument('--cache',type=Path)
    parser.add_argument('--scenes',type=Path,help='load or retain full replay responses per command')
    args = parser.parse_args()
    if args.prefix < 0:
        parser.error('prefix must not be negative')
    if args.scenes and not args.binary:
        parser.error('a replay response directory requires --binary')
    if args.scenes and args.cache:
        parser.error('choose full raw responses or a specific ZIP pass cache')
    teams, results = validate_zip(args.archive)
    print(json.dumps(results,sort_keys=True),flush=True)
    if args.binary:
        identity = [results['sha256'],signature(args.binary),args.prefix]
        completed = Counter()
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            jobs = {pool.submit(replay_team, args.archive, key, golds, args.binary, args.prefix,
                                args.cache, identity, args.scenes): key for key, golds in teams.items()}
            for future in as_completed(jobs):
                counts = future.result()
                completed.update(counts)
                print(jobs[future], counts['points'], counts['samples'], completed['points'],
                      '/', results['points'],flush=True)
        require(completed['points']==results['points'], 'partial replay')
        require(completed['alternatives']==results['alternatives'],'partial alternative replay')
        if not args.prefix:
            require(completed['samples']==results['samples'] and completed['extraSamples']==results['extraSamples'],
                    'incomplete full replay')
        results['replay'] = dict(completed, engine=identity[1], prefix=args.prefix)
        print(json.dumps(results['replay'],sort_keys=True),flush=True)
    if args.report:
        atomic(args.report,encode(results))


if __name__ == '__main__':
    main()
