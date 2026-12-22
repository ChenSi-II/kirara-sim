"""Mechanism, diversity and control arms, each with identical probe cost."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import threading
import time

from ..model import require
from .engine import Bench, InvalidRotation, stable_seed
from .party_gear import pool_for, setup, probes, script
from .party_kits import kits, eligible, enumerate_parties

VERSION = 'pyro-outer-1'
LOCAL = threading.local()


def select(data, rows):
    chosen = {}
    def take(n, arm, seq):
        for r in seq:
            k = r['key']
            if k in chosen:
                continue
            chosen[k] = arm
            n -= 1
            if n == 0:
                break
    rng = random.Random(stable_seed(VERSION, 'teams'))
    # Lock the random audit before prioritization. Entire compositions never
    # seen by the training procedure, even under other budgets or rotations.
    take(384, '随机留出', rng.sample(rows,384))
    take(480, '标签前列', rows)
    for path in ('蒸发','融化','水冰混合','纯火','火扩散','超载','燃烧'):
        take(64, path, (r for r in rows if path in r['paths'] and
                        (path=='水冰混合' or '水冰混合' not in r['paths']) and
                        (path!='超载' or set(r['aura']) <= {'pyro','electro'})))
    take(128,'无合仪', (r for r in rows if not r['rite']))
    take(96,'无专职生存', (r for r in rows if r['sustain']=='无专职'))
    counts = Counter(k for key in chosen for k in key.split('+'))
    for k in eligible(data,'yanfei'):
        if counts[k]<6:
            take(6-counts[k],'低频队友',(r for r in rows if k in r['key'].split('+')))
    take(2560-len(chosen), '随机探索', rng.sample(rows,len(rows)))
    require(len(chosen)==2560, 'arm missing')
    return chosen


def write(p, obj):
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    tmp.replace(p)


def worker(args):
    key, arm = args
    bench = LOCAL.bench
    pool = pool_for(key, LOCAL.catalog)
    attempts = []
    for i, p in enumerate(probes(pool)):
        seed = stable_seed(VERSION, key, 'pilot', i)
        try:
            s = bench.run(script(pool,p,4,1),1,seed,'vaporize')
            attempts.append(round(s['mean'],3))
        except InvalidRotation as exc:
            return dict(key=key,arm=arm,error=str(exc)[:220])
    return dict(key=key,arm=arm,means=attempts)


def init(c, binary):
    LOCAL.bench = Bench(binary)
    LOCAL.catalog = c


def run_stage(root, stage, tasks, func, catalog, binary):
    folder = root/stage
    folder.mkdir(exist_ok=True)
    pending = []
    for a in tasks:
        if not (folder/(a[0]+'.json')).is_file():
            pending.append(a)
    start = time.time()
    with ThreadPoolExecutor(3, initializer=init, initargs=(catalog,binary)) as ex:
        for i,r in enumerate(ex.map(func,pending),1):
            write(folder/(r['key']+'.json'),r)
            if i==1 or i%32==0 or i==len(pending):
                status = dict(stage=stage,done=len(tasks)-len(pending)+i,total=len(tasks),
                              seconds=round(time.time()-start,1),timestamp=int(time.time()))
                write(root/'heartbeat.json',status)
                print(status,flush=True)
    records = [json.loads((folder/(a[0]+'.json')).read_bytes()) for a in tasks]
    errors = Counter(x['error'] for x in records if 'error' in x)
    print(stage, len(records), 'errors', sum(errors.values()),errors.most_common(3),flush=True)
    return records


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root',type=Path)
    ap.add_argument('--binary',type=Path,default=Path('../dpsbench120'))
    args = ap.parse_args()
    root = args.root
    root.mkdir(exist_ok=True)
    data = kits()
    c = setup(data)
    rows = sorted(enumerate_parties(data),key=lambda r:(-r['prior'],r['key']))
    chosen = select(data,rows)
    print(len(rows), Counter(chosen.values()),flush=True)
    write(root/'sample.json',dict(total=len(rows),chosen=chosen))
    # Interleave routes, so an early engine problem is apparent in the logs.
    tasks = list(chosen.items())
    random.Random(71).shuffle(tasks)
    rec = run_stage(root,'pilot',tasks,worker,c,args.binary)
    write(root/'pilot.json',rec)


if __name__=='__main__':
    main()
