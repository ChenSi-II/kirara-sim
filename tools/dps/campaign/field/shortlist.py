"""Bounded-memory, stratified selection from full roster surveys.

A noisy first trial cannot settle a comparison. Keep high personal scores,
potential teams where the carry still needs tuning, and distinct teammates.
Every elected roster will have to race again with new builds and seeds.
"""
import argparse
from collections import Counter
from heapq import heappush, heapreplace
from math import comb
from pathlib import Path

from ..model import require
from .pool import DRIVERS, Library, read, save

METRICS = ('strict', 'personal', 'potential', 'activity', 'raw')


def scores(team, own, field, valid, gold):
    # Penalize a pure passenger in the exploratory quota without excluding a
    # team that may fix an energy or rotation problem in later rounds.
    return (team if valid == 2 else 0, own,
            min(team, 2.6*own) + .3*own,
            team if valid else 0, team)


class Bucket:
    def __init__(self, keep):
        self.keep = keep
        self.heaps = [[] for _ in METRICS]
        self.reps = {}
        self.counts = Counter()

    def add(self, names, row):
        votes = scores(*row)
        self.counts[row[3]] += 1
        for heap, v in zip(self.heaps, votes):
            if v <= 0:
                continue
            record = v, names, row
            if len(heap) < self.keep:
                heappush(heap, record)
            elif heap[0] < record:
                heapreplace(heap, record)
        value = votes[2]*(1 if row[3] == 2 else .85 if row[3] else .7)
        if value:
            for name in names:
                record = (value, names, row)
                if name not in self.reps or self.reps[name] < record:
                    self.reps[name] = record

    def elect(self, limit):
        # Lists overlap, so cycle through them until the full quota is used.
        queues = [sorted(heap) for heap in self.heaps]
        queues.append(sorted(set(self.reps.values())))
        labels = [*METRICS, 'diversity']
        result = {}
        while any(queues):
            for i in (0, 0, 1, 2, 0, 1, 2, 3, 0, 5, 4, 0):
                while queues[i]:
                    _, names, row = queues[i].pop()
                    if names in result:
                        continue
                    result[names] = (row, labels[i])
                    break
                if len(result) >= limit:
                    return result
        return result


def survey(lib, driver, root, keep=240, partial=False):
    meta = read(root/'manifest.json')
    levels = meta['levels']
    buckets = {}
    errors = Counter()
    n = samples = 0
    for f in sorted((root/driver).glob('*.json.gz')):
        obj = read(f)
        require(obj['driver'] == driver and obj['levels'] == levels, 'mixed surveys')
        errors.update(obj['errors'])
        n += len(obj['rows'])
        samples += obj['samples']
        for triple, *rows in obj['rows']:
            names = tuple(triple)
            low = int(driver not in lib.free) + sum(k not in lib.free for k in names)
            for mode, row in zip(levels, rows):
                if (low, mode) not in buckets:
                    buckets[low, mode] = Bucket(keep)
                buckets[low, mode].add(names, tuple(row))
    require(samples+sum(errors.values()) == n*len(levels), 'wrong sample count')
    if not partial:
        max_low = min(4, int(levels[0]) if levels[0] not in ('full','low') else 4)
        base=int(driver not in lib.free)
        for low in range(base, min(max_low,base+3)+1):
            if low not in meta.get('tiers',[1,2,3,4]):
                continue
            expected = comb(len(lib.free)-(1-base),3-low+base)*comb(len(lib.keys)-len(lib.free)-base,low-base)
            if meta.get('riteOnly') or 'scope' in meta:
                from .scout import groups
                expected=sum(1 for _ in groups(lib,driver,levels[0],meta['version'],[low],
                                 meta.get('riteOnly',False),meta.get('scope','all')))
            if not expected:
                require(not any((low,level) in buckets for level in levels),'unexpected cost tier')
                continue
            for level in levels:
                require((low, level) in buckets and sum(buckets[low, level].counts.values()) == expected,
                        f'partial {driver} {low} {level}: expected {expected} rows')
    return buckets, dict(n=n, samples=samples, errors=errors, levels=levels, scheme=meta['scheme'],
                         meta=meta)


def nominate(lib, root, driver, quota, partial=False, verbose=False):
    buckets, stat = survey(lib, driver, root, max(3*quota,12), partial)
    chosen = {}
    stat['buckets'] = {}
    for (low, mode), g in sorted(buckets.items()):
        key = f'{low}/{mode}'
        selection = g.elect(quota)
        for rank,(names,(row,method)) in enumerate(selection.items()):
            chosen.setdefault(names, []).append([root.name, mode, row, method, rank])
        stat['buckets'][key] = dict(counts=dict(g.counts), elected=len(selection))
        if verbose:
            best = next(iter(selection), ())
            print(key, [g.counts[x] for x in (2,1,0)], ','.join(best),
                  selection[best][0][:3] if best else '-')
    print(driver, root.name, stat['n'], stat['samples'], 'elected',len(chosen),
          'errors',sum(stat['errors'].values()), flush=True)
    return chosen,stat


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('roots',nargs='+',type=Path)
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--out',type=Path)
    ap.add_argument('--partial',action='store_true')
    ap.add_argument('--quota',type=int,default=120)
    ap.add_argument('--verbose',action='store_true')
    ap.add_argument('--drivers',type=lambda x:x.split(','),default=list(DRIVERS))
    args=ap.parse_args()
    lib=Library(args.catalog)
    teams={}
    summary={}
    for driver in args.drivers:
        for root in args.roots:
            chosen,stat=nominate(lib,root,driver,args.quota,args.partial,args.verbose)
            summary.setdefault(driver,{})[root.name]=stat
            for names,evidence in chosen.items():
                pool=lib.party((driver,*names))
                team=teams.setdefault(pool.team.key,dict(names=pool.team.names,low=pool.low,
                            high=pool.high,evidence=[]))
                team['evidence'].extend(evidence)
    if args.out:
        save(args.out,dict(teams=teams,summary=summary))
    print('total',len(teams))


if __name__=='__main__':
    main()
