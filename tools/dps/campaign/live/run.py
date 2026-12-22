"""Finite, resumable campaign. Writes public snapshots beside the static site."""
import argparse
import gzip
import hashlib
import json
import os
import signal
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_EXCEPTION
from pathlib import Path

from .builds import Pool
from .catalog import read_catalog
from .engine import SEED_SPACE, Bench
from .roster import BY_KEY, TEAMS
from .rules import FIRST_FREE, Plan, validate
from .search import PHASES, STAGES, solve


def encode(obj):
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def atomic(path, data):
    # Readers see either the old complete snapshot or the new one.
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    tmp.write_bytes(data)
    # Windows may briefly deny rename while a reader has the previous
    # status open. Retrying the swap must not rerun an expensive trial.
    for delay in (0.01, 0.03, 0.08, 0.2, 0.5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if os.name != 'nt':
                raise
            time.sleep(delay)
    os.replace(tmp, path)


def public(path, row):
    # The existing static handler supports .js. Store only data: it is valid
    # JSON and a JS array literal. The browser fetches it as JSON, never evals it.
    atomic(path, encode([row]))


def load_latest(path):
    return json.loads(path.read_bytes()) if path.is_file() else None


def script_id(detail):
    """Exclude the sample count, which changes on every rerun."""
    body = detail['script'].split('\n', 1)[1]
    return hashlib.sha256(body.encode('utf8')).hexdigest()[:16]


def snapshot(detail, code=None):
    prior = detail.get('prior', {})
    return [detail['gold'], detail['mean'], prior.get('mean'), prior.get('delta'),
            detail['half'], detail['phase'], detail['n'], detail['rate'], detail['at'],
            prior.get('halfDelta'), prior.get('same'), detail['candidates'],
            code or script_id(detail)]


def recent_point(detail):
    # Existing visitors still expect the team key at index 9.
    point = snapshot(detail)
    return [*point[:9], detail['team'], *point[9:]]


def public_point(key, g):
    return f'kirara-120-c1-{key}-{g}.js'


def warm_start(source, out, catalog):
    """Copy legal candidates, never scores or old samples, across timing revisions."""
    archive = out/'seeds.json.gz'
    if archive.is_file():
        return json.loads(gzip.decompress(archive.read_bytes()))
    if not source:
        return []
    if not load_latest(source/'manifest.json') or source.resolve() == out:
        raise ValueError('expected another campaign as seed source')
    latest = {}
    for path in sorted(source.glob('*/*.json.gz'), reverse=True):
        key, g = path.parent.name, int(path.name.split('-')[0])
        if key not in BY_KEY or (key, g) in latest:
            continue
        row = json.loads(gzip.decompress(path.read_bytes()))
        names = tuple(m['name'] for m in row['detail']['members'])
        if names != BY_KEY[key].names:
            continue
        candidates = [row['plan'], *row['shortlist']]
        for candidate in candidates:
            validate(Plan.decode(candidate), BY_KEY[key], catalog, g)
        latest[key, g] = [key, g, dict(plan=row['plan'], shortlist=row['shortlist'])]
    data = list(latest.values())
    if not data:
        raise ValueError('seed source has no matching teams')
    atomic(archive, gzip.compress(encode(data), mtime=0))
    return data


def supplementary(path, pools, existing):
    """Add plans for a new roster without altering earlier archived seeds."""
    if not path:
        return {}
    seeds = {}
    for k, g, row in json.loads(gzip.decompress(path.read_bytes())):
        if (k, g) in existing or (k, g) in seeds or k not in pools:
            raise ValueError('duplicate or unknown supplementary seed')
        if set(row) != {'plan', 'shortlist'} or len(row['shortlist']) > 24:
            raise ValueError('supplementary seeds may contain only plans')
        pool = pools[k]
        for raw in [row['plan'], *row['shortlist']]:
            validate(Plan.decode(raw), pool.team, pool.catalog, g)
        seeds[k,g] = row
    return seeds


def activity(roots, pools, now):
    """Only forward current, structured stage fields from discovery workers."""
    rows = []
    for root in roots:
        for f in sorted(root.glob('*/status.json')):
            key = f.parent.name
            if key not in pools:
                continue
            item = load_latest(f)
            if not item or item.get('team') != key or 'gold' not in item:
                continue
            pool = pools[key]
            if not (pool.low <= item['gold'] <= pool.high and
                    item.get('stage') in ('weave','race') and 0 <= now-item['at'] < 180):
                continue
            rows.append(dict(id=len(rows)+1, team=key, gold=item['gold'],
                             step=item['stage'], updated=item['at'], since=item['started'],
                             trials=item['trials'], samples=item['samples']))
    return rows


def ordered_offers(path, pools, selected, engine):
    """Read only sealed nominations. Refuse a partial or cross-budget handoff."""
    from .duet_tune import VERSION as expected
    from .network import NICOLE
    payload = json.loads(gzip.decompress(path.read_bytes()))
    modern = payload.get('version') == 'party-offers-1'
    if ((not modern and payload.get('version') != expected) or
            (payload.get('seedSpace'),payload.get('phase'),payload.get('engine'))
            != (SEED_SPACE,3,engine) or not set(selected) <= NICOLE):
        raise ValueError('incompatible ordered candidates')
    if modern:
        from .sense_frontier import VERSION as method
        if (len(payload['items'])!=225 or len(payload.get('model',''))!=64 or
                payload['totals'].get('trainingSamples')!=543744):
            raise ValueError('incomplete party study')
    timing = modern and 'route' in payload
    if timing:
        from .tempo_tune import VERSION2, LEGACY
        if payload['route']!=VERSION2 or len(payload.get('tempo',''))!=64:
            raise ValueError('incomplete clock model')
    offers = {}
    for row in payload['items']:
        k,g = row['team'],row['gold']
        if k not in NICOLE or (k,g) in offers:
            raise ValueError('duplicate or unrelated point')
        pool = pools[k]
        stats = row['stats']
        if modern:
            from .ranker import holdout
            if (stats.get('method')!=method or stats.get('party')!=payload['model'] or
                stats.get('trainingSamples')!=(0 if holdout(pool,g) else 3072) or
                not all(type(stats.get(x)) is int and 0<stats[x]<stats['sampled']
                        for x in ('probes','refresh','screened')) or
                not stats.get('gearPredicted') or len(stats.get('rounds',[]))!=2):
                raise ValueError('unverified loadout nominations')
            if timing and (stats.get('route')!=payload['route'] or stats.get('tempo')!=payload['tempo'] or
                    stats.get('legacy')!=(k in LEGACY) or stats.get('reused')!=stats.get('trainingSamples') or
                    stats.get('clockWindows')!=4 or not 1<=stats.get('protected',0)<=1+int(k in LEGACY) or
                    not 0<stats.get('jointScreened',0)<stats.get('jointPredicted',0) or
                    not 0<stats.get('clockScreened',0)<stats['measured'] or
                    type(stats.get('axisTested')) is not int or not 0<=stats['axisTested']<=512 or
                    len(stats.get('axes',[]))!=4 or not all(isinstance(items,list) and
                      all(tag in ('em','atk%','hp%','def%') for tag in items) for items in stats['axes'])
                    or (stats['axisTested'] and not any(stats['axes']))):
                raise ValueError('unverified clock nomination')
            if not timing and 'route' in stats:
                raise ValueError('undeclared clock policy')
        elif stats.get('method'):
            raise ValueError('unexpected method on legacy nominations')
        proposals = list(map(Plan.decode,row['options']))
        if not (pool.low<=g<=pool.high and 1<=len(set(proposals))==len(proposals)==stats['nominees']
                and stats['sampled']>=stats['measured']>0 and stats['warm'] and len(stats['model'])==64):
            raise ValueError('incomplete ordered proposals')
        for p in proposals:
            validate(p,pool.team,pool.catalog,g)
        offers[k,g] = row
    if any((k,g) not in offers for k in selected for g in range(pools[k].low,pools[k].high+1)):
        raise ValueError('not all selected budgets have proposals')
    if modern:
        extra = ('jointScreened','jointPredicted','reused','clockScreened','axisTested') if timing else ()
        for k in ('measured','sampled','probes','trainingSamples','nominees','gearPredicted',*extra):
            if payload['totals'].get(k)!=sum(v['stats'][k] for v in offers.values()):
                raise ValueError('incorrect ordered counts')
    return offers


class Campaign:
    def __init__(self, args):
        self.args = args
        self.out = args.out.resolve()
        self.web = args.public.resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        self.web.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.started = time.monotonic()
        self.started_at = int(time.time())
        self.deadline = self.started + args.hours*3600
        self.catalog = read_catalog()
        self.pools = {t.key: Pool(t, self.catalog) for t in TEAMS}
        self.selected = args.teams.split(',') if args.teams else list(self.pools)
        if not set(self.selected) <= set(BY_KEY) or len(set(self.selected)) != len(self.selected):
            raise ValueError('Unknown or duplicate teams')
        digest = hashlib.sha256(args.binary.read_bytes()).hexdigest()
        self.meta = dict(schema=4, freeC1=sorted(FIRST_FREE), engine=digest, version='7.3.50', particles=4, levels=[8,12,16],
                         duration=120, dropFrames=360, dropCount=1,
                         seedSpace=SEED_SPACE,
                         phases=[s._asdict() for s in STAGES])
        existing = load_latest(self.out/'manifest.json')
        if existing and existing != self.meta:
            raise ValueError('Campaign settings or engine changed, use a new directory')
        self.seeds = {(key, g): plan for key, g, plan in warm_start(
            args.seed_from, self.out, self.catalog)}
        atomic(self.out/'manifest.json', encode(self.meta))
        self.seeds.update(supplementary(getattr(args,'additional',None), self.pools, self.seeds))
        self.archives = [1, 2]
        if (self.web/'kirara-120-c1-p0.js').is_file():
            self.archives.insert(0, 0)
        self.workers = {}
        self.trail = {}
        self.points = {}
        self.offers = {}
        self.peer_actions = {}
        self.ordered = (ordered_offers(args.ordered,self.pools,self.selected,digest)
                        if getattr(args,'ordered',None) else {})
        if getattr(args,'offers',None):
            for path in args.offers:
                payload = json.loads(gzip.decompress(path.read_bytes()))
                if payload['seedSpace'] != SEED_SPACE:
                    raise ValueError('incompatible discovery')
                for item in payload['items']:
                    key = (item['team'],item['gold'])
                    if key in self.offers:
                        raise ValueError(f'duplicate offers {key}')
                    self.offers[key] = item
        self.latest = {}
        self.recent = deque(maxlen=12)
        self.pairs = self.samples = self.errors = self.completed = 0
        self.pre_samples = self.pre_trials = 0
        self.discoveries = {}
        self.charge_samples = {}
        previous = load_latest(self.out/'progress.json') if existing else None
        # Retain the original start across lanes and process restarts so
        # browser visit baselines remain comparable down to the second.
        self.begin = previous['begin'] if previous else self.started_at
        self.phase = 0
        self.claimed = 0
        self.status = 'running'
        self.history = deque(maxlen=32)
        self.revision = int(time.time()*1000)
        self.since_last = self.started
        self.total = sum(p.high-p.low+1 for p in self.pools.values())
        self.resume()

    def resume(self):
        for pool in self.pools.values():
            (self.out/pool.team.key).mkdir(exist_ok=True)
        # Higher phase filenames for a team/budget sort first. Retain the
        # summary immediately, so recovery never decodes a checkpoint twice.
        current = {}
        for path in sorted(self.out.glob('*/*.json.gz'), reverse=True):
            with gzip.open(path, 'rt', encoding='utf8') as f:
                rec = json.load(f)
            d = rec['detail']
            ident = (d['team'], d['gold'], d['phase'])
            if (d['team'] not in self.pools or not 0 <= d['phase'] < len(STAGES)
                    or path.parent.name != d['team']
                    or path.name != f"{d['gold']:02d}-{d['phase']}.json.gz"):
                raise ValueError(f'Unexpected checkpoint {ident} in {path}')
            pool = self.pools[d['team']]
            if (tuple(m['name'] for m in d['members']) != pool.team.names
                    or not pool.low <= d['gold'] <= pool.high
                    or d['n'] != STAGES[d['phase']].verify):
                raise ValueError(f'Incompatible checkpoint {ident}')
            self.remember(d)
            self.archive(d)
            pre = d.get('prescreen', {})
            self.pre_samples += pre.get('samples', 0)
            self.pre_trials += pre.get('trials', 0)
            self.samples += d['samples']-pre.get('samples', 0)
            self.pairs += len(rec['trials'])-pre.get('trials', 0)
            self.errors += d['invalid']
            key = (d['team'], d['gold'])
            if key not in self.latest:
                self.latest[key] = self.compact(rec)
                dest = self.web/public_point(*key)
                data = encode([d])
                if not dest.is_file() or dest.read_bytes() != data:
                    atomic(dest, data)
                current[key] = recent_point(d)
            elif self.latest[key]['detail']['phase'] <= d['phase']:
                raise ValueError(f'Duplicate or misordered checkpoint {ident}')
            if self.begin > d['at']:
                self.begin = d['at']-int(d['seconds'])
        for p in sorted(current.values(), key=lambda x: (x[8],x[9],x[0])):
            self.recent.appendleft(p)
        self.index()

    @staticmethod
    def compact(row):
        detail = row['detail']
        # Later passes include large paired experiments and event traces.
        # Candidate generation only consumes the plan/shortlist. The prior
        # score and script are used after selection to describe the change.
        if detail['phase'] > 0:
            fields = ('team','gold','phase','at','mean','half','script')
            compact = {k:detail[k] for k in fields}
        else:
            compact = {k:v for k,v in detail.items() if k != 'alternatives'}
        return dict(detail=compact, plan=row['plan'], shortlist=row['shortlist'])

    def archive(self, d):
        # A new team needs a readable first round immediately. The optional
        # paired study can be added later, but the original numbers stay fixed.
        if d['phase'] not in (0, 1, 2):
            return
        dest = self.web / f"kirara-120-c1-p{d['phase']}-{d['team']}-{d['gold']}.js"
        data = encode([d])
        if not dest.is_file():
            atomic(dest, data)
        elif d['phase'] == 0:
            previous, = load_latest(dest)
            previous.pop('actions', None)
            if previous != d:
                raise ValueError(f'incompatible first round {dest.name}')
        elif dest.read_bytes() != data:
            raise ValueError(f'incompatible archived snapshot {dest.name}')

    def remember(self,d):
        prior = d.get('prior',{})
        row = [d['at'], d['mean'], d['half'], d['phase'], prior.get('same'),
               prior.get('delta'), prior.get('halfDelta'), d['candidates'], script_id(d)]
        key = (d['team'], d['gold'])
        meta = d.get('discovery')
        if meta:
            self.discoveries[(*key, meta['version'])] = meta['samples']
        if d.get('ordered'):
            self.charge_samples[key] = d['ordered']['sampled']
        self.trail.setdefault(key, {})[d['phase']] = row
        if key not in self.points or self.points[key][5] < d['phase']:
            self.points[key] = snapshot(d, row[-1])

    def history_file(self):
        data = [[k,g,*[steps[s] for s in sorted(steps)]] for (k,g),steps in sorted(self.trail.items())]
        public(self.web/'kirara-120-c1-changes.js',dict(rev=self.revision,history=data))

    def index(self):
        rows = []
        for team in TEAMS:
            p = self.pools[team.key]
            points = [self.points[team.key, g]
                      for g in range(p.low, p.high+1) if (team.key, g) in self.points]
            rows.append(dict(id=team.key, title=team.title, names=team.names, goal=team.goal,
                             why=team.rationale, family=team.family, min=p.low, max=p.high, points=points))
        self.revision += 1
        self.history_file()
        first = load_latest(self.web/'kirara-120-c1-p0.js') or [{}]
        measured = first[0].get('teams', []) if first[0].get('cases') else []
        public(self.web/'kirara-120-c1-index.js', dict(meta=self.meta, rev=self.revision, teams=rows, surveyTeams=measured,
               catalog=self.catalog, total=self.total, begin=self.begin, archives=self.archives))

    def tick(self):
        with self.lock:
            now = time.monotonic()
            at = int(time.time())
            if now - self.since_last >= 4 or not self.history:
                self.history.append([at, self.samples])
                self.since_last = now
            span = at - self.history[0][0]
            rate = round((self.samples-self.history[0][1])/span, 2) if span > 0 else 0
            counts = [sum(row['detail']['phase'] >= i for row in self.latest.values()) for i in range(len(STAGES))]
            pulse = dict(ts=at, start=self.started_at, begin=self.begin, status=self.status, rev=self.revision,
                         samples=self.samples, trials=self.pairs, errors=self.errors,
                         prescreenSamples=self.pre_samples, prescreenTrials=self.pre_trials,
                         discoverySamples=sum(self.discoveries.values())+sum(self.charge_samples.values()),
                         orderedSamples=sum(self.charge_samples.values()),
                         phase=self.phase, target=PHASES[self.args.through],
                         lanes=self.args.workers, workers=list(self.workers.values()), rate=rate if self.status=='running' else 0,
                         total=self.total, counts=counts, recent=list(self.recent),
                         batch=self.selected,
                         history=list(self.history), elapsed=round(now-self.started, 1))
            pulse['exploring'] = activity(getattr(self.args, 'activity', ()), self.pools, at)
            public(self.web/'kirara-120-c1-live.js', pulse)
            if self.args.announce:
                public(self.args.announce, pulse)
            atomic(self.out/'progress.json', encode(pulse))

    def notify(self, slot, stage, n, pair, failed):
        with self.lock:
            self.samples += n
            self.pairs += pair
            self.errors += failed
            worker = self.workers[slot]
            worker['step'] = stage
            worker['samples'] += n
            worker['trials'] += pair
            worker['updated'] = int(time.time())

    def save(self, rec):
        d = rec['detail']
        if 'actions' in d:
            from .pairwise import measure
            d['actions']['pairs'] = measure(rec)
        key, g = d['team'], d['gold']
        archive = self.out/key/f"{g:02d}-{d['phase']}.json.gz"
        atomic(archive, gzip.compress(encode(rec), compresslevel=3, mtime=0))
        public(self.web/public_point(key, g), d)
        self.archive(d)
        with self.lock:
            self.remember(d)
            self.latest[(key, g)] = self.compact(rec)
            self.recent.appendleft(recent_point(d))
            pre = d.get('prescreen', {})
            self.pre_samples += pre.get('samples', 0)
            self.pre_trials += pre.get('trials', 0)
            self.completed += 1
            self.index()
            print(d['at'], d['phase'], key, g, round(d['mean']), d['n'], d['samples'],
                  d['seconds'], 's', len(self.latest), '/', self.total, flush=True)
            if self.args.limit and self.completed >= self.args.limit:
                self.stop.set()

    def worker(self, slot, queue, stage):
        bench = Bench(self.args.binary)
        try:
            while not self.stop.is_set():
                with self.lock:
                    if time.monotonic() >= self.deadline:
                        self.stop.set()
                        break
                    if not queue:
                        break
                    if self.args.limit and self.claimed >= self.args.limit:
                        break
                    # Avoid racing the previous gold of a slower lane. The
                    # neighboring winner feeds the next round's candidates.
                    busy = {w['team'] for i, w in self.workers.items() if i != slot}
                    item = next((item for item in queue if item[0] not in busy), None)
                    if item is None:
                        break
                    queue.remove(item)
                    self.claimed += 1
                    key, gold = item
                    data = [self.latest.get((key, g), self.seeds.get((key, g)))
                            for g in (gold, gold-1, gold+1)]
                    if self.peer_actions.get((key, gold)):
                        data[0] = dict(data[0], peers=self.peer_actions[key, gold])
                    if self.phase == 3 and self.ordered:
                        data[0] = dict(data[0],ordered=self.ordered[key,gold])
                    self.workers[slot] = dict(id=slot+1, team=key, gold=gold, since=int(time.time()),
                                              updated=int(time.time()), samples=0, trials=0, step='screen')
                draft = None
                if getattr(self.args, 'prescreen', None) and self.phase >= 2:
                    from .prescreen import path_for, read
                    file = path_for(self.args.prescreen, stage, key, gold)
                    if file.exists():
                        draft = read(file)
                        if (draft['team'], draft['gold'], draft['phase'], draft['seedSpace']) != (
                                key, gold, stage.key, SEED_SPACE):
                            raise ValueError(f'incompatible selection {file}')
                rec = solve(self.pools[key], gold, bench, stage, *data,
                            lambda *args: self.notify(slot, *args),
                            self.offers.get((key,gold)) if self.phase>=2 else None, draft)
                self.save(rec)
        except Exception:
            self.stop.set()
            raise
        finally:
            bench.close()
            with self.lock:
                self.workers.pop(slot, None)

    def jobs(self, stage):
        # Keep adjacent budgets near one another without starving the other teams.
        rows = []
        for key in self.selected:
            pool = self.pools[key]
            gs = [g for g in range(pool.low, pool.high+1) if (key, g) not in self.latest
                  or self.latest[(key, g)]['detail']['phase'] < self.phase]
            if stage.reverse:
                gs.reverse()
            rows.append([(key, g) for g in gs])
        # Stride across teams in bands; even the slowest team gets visible progress.
        width = 4
        queue = deque()
        for offset in range(0, max(map(len, rows), default=0), width):
            for j in range(0, len(rows), self.args.workers):
                for depth in range(width):
                    for row in rows[j:j+self.args.workers]:
                        if offset+depth < len(row):
                            queue.append(row[offset+depth])
        return queue

    def run(self):
        try:
            with ThreadPoolExecutor(max_workers=self.args.workers) as executor:
                for i, stage in enumerate(STAGES[:PHASES[self.args.through]+1]):
                    self.phase = i
                    pending = self.jobs(stage)
                    if not pending:
                        continue
                    if self.ordered and i != 3:
                        raise ValueError('ordered search requires a closed third pass')
                    self.tick()
                    if i >= 2 and getattr(self.args, 'transfer', False):
                        from .exchange import transfer_inputs
                        cohort = getattr(self.args, 'peer_teams', None)
                        self.peer_actions = transfer_inputs(self.out, self.selected, i, self.catalog,
                                                           cohort.split(',') if cohort else None)
                        self.tick()
                    futures = [executor.submit(self.worker, slot, pending, stage)
                               for slot in range(self.args.workers)]
                    while True:
                        done, _ = wait(futures, timeout=4, return_when=FIRST_EXCEPTION)
                        self.tick()
                        for future in done:
                            future.result()
                        if len(done) == len(futures):
                            break
                    if self.stop.is_set():
                        break
            self.status = 'paused' if self.stop.is_set() else 'complete'
        except BaseException:
            self.status = 'error'
            raise
        finally:
            self.tick()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--public', required=True, type=Path)
    parser.add_argument('--workers', type=int, default=2, choices=range(1, 9))
    parser.add_argument('--hours', type=float, default=12)
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument('--ordered',type=Path,help='review candidates from a sealed variable-length search')
    parser.add_argument('--through', choices=PHASES, default='refine')
    parser.add_argument('--teams')
    parser.add_argument('--offers',type=Path,action='append',help='120 s discovery candidates')
    parser.add_argument('--prescreen', type=Path, help='directory with completed screen/select trials')
    parser.add_argument('--seed-from', type=Path,
                        help='import matching plans as candidates, always remeasure on this engine')
    parser.add_argument('--additional', type=Path, help='new-team input plans without scores')
    parser.add_argument('--activity', type=Path, action='append', default=[])
    parser.add_argument('--transfer', action='store_true', help='test inputs from other teams in the previous phase')
    parser.add_argument('--peer-teams', help='restrict transfer to a complete frozen cohort including recipients')
    parser.add_argument('--announce', type=Path,
                        help='optional secondary progress snapshot during a staged rollout')
    args = parser.parse_args()
    if args.ordered and (args.through!='review' or args.prescreen):
        parser.error('use ordered proposals only for a fresh review')
    if args.peer_teams and not args.transfer:
        parser.error('--peer-teams requires --transfer')
    if args.hours <= 0 or args.limit < 0:
        parser.error('expected positive runtime, nonnegative limit')
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out/'lock').open('a+b') as lock:
        if os.name == 'posix':
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        job = Campaign(args)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: job.stop.set())
        job.run()


if __name__ == '__main__':
    main()
