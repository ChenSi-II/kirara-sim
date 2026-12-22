"""Cross the complete build and rotation of two fixed 120 s plans.

Use the joint archive as the source of both endpoints and their raw samples.
The other two corners have *exactly* the same start seeds. Nothing produced
here is read by search, training, or the review shortlist.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
from statistics import fmean, median, stdev
import time
from zipfile import ZipFile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .controls import metrics
from .discover import digest, inflate
from .duet_search import store
from .engine import Bench, SEED_SPACE
from .export import zip_write
from .network import NICOLE
from .roster import BY_KEY
from .rules import DURATION, Plan, render, validate
from .run import encode, public
from .sense_joint import N, VERSION as PARENT, key, modes

VERSION = 'rotation-cross-1'
COMPARISONS = ('guided-original', 'guided-tune', 'polish-original', 'polish-guided', 'polish-tune')
FIELDS = ('driver','q','e','double','charges','full','success','eligible')
COLUMNS = ('total','gearOnly','movesOnly','interaction','gear','moves','gearLast','movesLast')


def statistic(x, base):
    center = fmean(x)
    half = 1.96 * stdev(x) / math.sqrt(len(x))
    return [round(center, 3), round(half, 3), round(center / base, 9),
            'up' if center > half else 'down' if center < -half else 'same' if not half and not center else 'uncertain']


def decompose(aa, ab, ba, bb):
    """First letter is build, second letter is rotation. A is the reference."""
    n = len(aa)
    require(n > 1 and all(len(v) == n and all(math.isfinite(x) and x > 0 for x in v)
                           for v in (aa, ab, ba, bb)), 'invalid paired values')
    data = []
    for a, b, c, d in zip(aa, ab, ba, bb):
        data.append((d-a, c-a, b-a, (d-c)-(b-a), ((c-a)+(d-b))/2,
                     ((b-a)+(d-c))/2, d-b, d-c))
    return {name:statistic(values, fmean(aa)) for name, values in zip(COLUMNS, zip(*data))}


def corners(a, b):
    return [Plan(i.members, j.rotation) for i,j in product((a,b), repeat=2)]


def script(plan, team, count=N):
    return render(plan, team, DURATION, count)


def signature(body):
    return sha256(body.encode()).hexdigest()


def groups(a):
    require(digest(a.source) == a.sha256, 'wrong source digest')
    with ZipFile(a.source) as z:
        doc = json.loads(z.read('joint.json'))
        require(doc['version'] == PARENT and doc['seedSpace'] == SEED_SPACE and doc['n'] == N and
                doc['engine'] == digest(a.binary) and doc['part'] in ('guided','polish'), 'wrong source')
        samples = {}
        for line in z.open('replay.jsonl'):
            row = json.loads(line)
            k, g, name = row['team'], row['gold'], row['method']
            require((k,g,name) not in samples and row['n'] == N and row['seed'] == key(k,g) and
                    len(row['values']) == N, 'bad endpoint sample')
            samples[k,g,name] = row
    catalog = read_catalog()
    expected = set()
    for k in NICOLE:
        pool = Pool(BY_KEY[k], catalog)
        expected.update((k,g) for g in range(pool.low, pool.high+1))
    tasks = []
    for p in doc['points']:
        k, g = p['team'], p['gold']
        require((k,g) in expected and p['seed'] == key(k,g) and
                set(p['arms']) == set(modes(k,doc['part'])), 'unexpected or missing point')
        expected.remove((k,g))
        fixed = {}
        for name,r in p['arms'].items():
            raw = samples.pop((k,g,name))
            require(signature(raw['config']) == r['script'] and
                    abs(fmean(raw['values']) - r['mean']) < .001, 'invalid source endpoint')
            fixed[name] = raw['values']
        tasks.append((p, fixed))
    require(not expected and not samples and len(tasks) == 225, 'incomplete source archive')
    priority = ['oracle','prism','lily','spell','scroll','bloom','fable']
    tasks.sort(key=lambda item: (priority.index(item[0]['team']),item[0]['gold'] != 12,item[0]['gold']))
    return doc, tasks


def simulate(bench, plan, team, seed, n):
    raw = bench.run(script(plan,team,n), n, seed, team.goal, True)
    require(raw['trace']['particleCount'] == 19*n and len(raw['values']) == n,
            'benchmark conditions changed')
    s = metrics(raw)
    record = dict(driver=s['personal'], q=s['q'], e=s['e'], double=s['doubleHit'],
                  charges=s['charges'], full=s['full'], success=s['success'], eligible=s['eligible'])
    return raw['values'], record


def point(a, catalog, bench, job):
    p, fixed = job
    k, g, seed = p['team'], p['gold'], p['seed']
    t = BY_KEY[k]
    folder = a.out/k/f'{g:02d}'
    folder.mkdir(parents=True, exist_ok=True)
    plans = {}
    rows, handles, values = [], {}, []
    extra = []
    expect = {}
    tested = set()
    def track(plan, stats, vector):
        validate(plan,t,catalog,g)
        text = script(plan,t)
        h = signature(text)
        if h not in handles:
            handles[h] = len(rows)
            rows.append(dict(script=h, mean=round(fmean(vector),3), **{f:stats[f] for f in FIELDS}))
            values.append(vector)
        else:
            require(vector == values[handles[h]], 'identical scripts disagree')
        return handles[h]

    for name,r in p['arms'].items():
        plan = Plan.decode([r['equipment'],r['rotation']])
        plans[name] = plan
        expect[name] = track(plan,r,fixed[name])
        require(rows[expect[name]]['script'] == r['script'],'endpoint no longer renders')

    def run(plan):
        body = script(plan,t)
        h = signature(body)
        if h in handles:
            return handles[h]
        validate(plan,t,catalog,g)
        path = folder / (h+'.gz')
        meta = dict(version=VERSION, engine=a.engine, team=k,gold=g,seed=seed,n=N,script=h)
        if not path.is_file():
            require(not a.report, 'missing cross before report')
            v,s = simulate(bench,plan,t,seed,N)
            store(path, dict(**meta,values=v,metrics=s))
        data = inflate(path)
        require(all(data[x] == v for x,v in meta.items()) and len(data['values']) == N, 'bad cross')
        if a.report and a.replay:
            v,s = simulate(bench,plan,t,seed,a.replay)
            require(all(abs(x-y) < 1e-5 for x,y in zip(v,data['values'])) and
                    (a.replay != N or s == data['metrics']), 'replay mismatch')
        index = track(plan,data['metrics'],data['values'])
        extra.append(dict(team=k, gold=g, index=index, config=body, values=data['values'],
                          n=N, seed=seed, detail=True, goal=t.goal))
        return index

    comparisons = {}
    for name in COMPARISONS:
        new,old = name.split('-')
        if new not in plans or old not in plans:
            continue
        cells = list(map(run,corners(plans[old],plans[new])))
        require(cells[0] == expect[old] and cells[-1] == expect[new], 'endpoints changed')
        result = decompose(*(values[x] for x in cells))
        require(all(abs(v-w) < .0011 for v,w in zip(result['total'][:3],p['pairs'][name][:3])),
                'unmatched source change')
        comparisons[name] = dict(cells=cells, stats=result)
        tested.update(cells)
    require(tested == set(range(len(rows))), 'unused script')
    return dict(team=k, gold=g, seed=seed, endpoints=expect, arms=rows, tests=comparisons,
                samples=len(extra)*N), extra


def lane(a, jobs):
    catalog = read_catalog()
    bench = Bench(a.binary)
    try:
        for job in jobs:
            if (a.out/'pause').exists():
                break
            p,_ = point(a,catalog,bench,job)
            print(int(time.time()),p['team'],p['gold'],p['samples'],flush=True)
    finally:
        bench.close()


def summarize(rows):
    results = {}
    for key in COMPARISONS:
        items = [p['tests'][key]['stats'] for p in rows if key in p['tests']]
        if not items:
            continue
        entry = {}
        for tag in COLUMNS:
            ratios = [p[tag][2] for p in items]
            marks = Counter(p[tag][3] for p in items)
            entry[tag] = dict(count=len(items), median=median(ratios), average=fmean(ratios),
                              **{m:marks[m] for m in ('up','down','same','uncertain')})
        results[key] = entry
    return results


def main(a):
    require(1 <= a.workers <= 3 and 0 <= a.replay <= N and
            bool(a.report) == bool(a.bundle) and (not a.report or a.replay >= 4), 'options')
    a.engine = digest(a.binary)
    doc, jobs = groups(a)
    if not a.report:
        if a.workers == 1:
            lane(a,jobs)
        else:
            with ProcessPoolExecutor(a.workers) as pool:
                futures = [pool.submit(lane,a,jobs[i::a.workers]) for i in range(a.workers)]
                for f in futures:
                    f.result()
        print('paused' if (a.out/'pause').exists() else 'complete',flush=True)
        return
    catalog, rows, examples = read_catalog(), [], []
    bench = Bench(a.binary)
    try:
        for job in jobs:
            p,extra = point(a,catalog,bench,job)
            examples.extend(extra)
            rows.append(p)
            if len(rows)%25 == 0:
                print('checked',len(rows),flush=True)
    finally:
        bench.close()
    result = dict(version=VERSION, parent=doc['part'], source=a.sha256, engine=a.engine, n=N,
                  seedSpace=SEED_SPACE, replay=a.replay, points=rows, summary=summarize(rows),
                  samples=len(examples)*N)
    require(not a.report.exists() and not a.bundle.exists(), 'report already exists')
    with ZipFile(a.bundle,'x') as z:
        zip_write(z,'bridge.json',encode(result))
        zip_write(z,'replay.jsonl',b'\n'.join(map(encode,examples))+b'\n')
    public(a.report,result)
    print('bundle',digest(a.bundle),'data',digest(a.report),'samples',result['samples'],flush=True)
    for name,v in result['summary'].items():
        print(name, [(k, round(d['average']*100,3),round(d['median']*100,3),d['up'],d['down'])
                     for k,d in v.items()],flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('source','out','binary'):
        parser.add_argument('--'+arg, type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--bundle', type=Path)
    parser.add_argument('--replay',type=int,default=4)
    parser.add_argument('--workers',type=int,default=1)
    main(parser.parse_args())
