"""Fixed 120-second trials. Score on fresh seeds after the policy is locked."""
import hashlib
import json
import math
import os
import subprocess
import time
from pathlib import Path

from .rules import DURATION, render, validate, proof
from .rotations import label

SEED_SPACE = 'live-7350-120s-drop6-firstfree-v2'


def stable_seed(*parts):
    data = json.dumps(parts, separators=(',', ':')).encode()
    # Go uses a 64-bit generator. Keep public seeds safely representable in JS.
    return int(hashlib.sha256(data).hexdigest()[:12], 16)


class InvalidRotation(RuntimeError):
    pass


class Bench:
    def __init__(self, binary):
        self.binary = str(Path(binary).resolve())
        self.proc = None

    def close(self):
        if self.proc:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
            self.proc = None

    def run(self, config, n, seed, goal, detail=False):
        if self.proc is None:
            env = dict(os.environ, GOMAXPROCS='1', GOMEMLIMIT='192MiB')
            self.proc = subprocess.Popen([self.binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         env=env, text=True, encoding='utf8')
        q = dict(config=config, n=n, seed=seed, goal=goal, detail=detail)
        self.proc.stdin.write(json.dumps(q, separators=(',', ':')) + '\n')
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError('Simulator closed its output stream')
        data = json.loads(line)
        if 'error' in data:
            raise InvalidRotation(data['error'])
        if data['n'] != n or data['mean'] <= 0 or not math.isfinite(data['mean']):
            raise RuntimeError('Incomplete or invalid simulation output')
        return data


def ratio(x, y):
    return None if not y else round(x / y, 5)


class Score:
    def __init__(self, sample, seed):
        self.samples = [sample]
        self.seeds = [seed]
        self.mean = sample['mean']
        self.se = sample['sd']/math.sqrt(sample['n'])
        self.damage = [m['damage']/(sample['n']*DURATION) for m in sample['members']]
        self.observations = [{k: m[k] for k in ('rate', 'critDamage', 'critable', 'overflow')}
                             for m in sample['members']]
        self.reaction = ratio(sample['success'],sample['eligible'])

    def summary(self):
        return [round(s['mean'], 3) for s in self.samples]

    def diagnostics(self):
        parts = []
        for duration, seed, s in zip((DURATION,), self.seeds, self.samples):
            n = s['n']
            stats = []
            for m in s['members']:
                stats.append(dict(dps=round(m['damage']/(duration*n), 2),
                                  skill=round(m['skills']/n, 2), burst=round(m['bursts']/n, 2),
                                  plunge=round(m['plunges']/n, 2), early=round(m['early']/n, 2),
                                  cr=ratio(m['rate'], m['critable']), cd=ratio(m['critDamage'], m['critable']),
                                  overflow=ratio(m['overflow'], m['critable']),
                                  sources={a: round(v/(duration*n), 2) for a, v in
                                           sorted(m.get('sources', {}).items(), key=lambda x: -x[1])}))
            parts.append(dict(duration=duration, n=n, seed=seed, mean=round(s['mean'], 3),
                              sd=round(s['sd'], 3), members=stats, hits=s['hits'],
                              eligible=s['eligible'], success=s['success'],
                              rate=ratio(s['success'], s['eligible']),
                              fraction=ratio(s['reactedDamage'], s['keyDamage']),
                              rite=ratio(s['riteFrames'], n*duration*60), activations=round(s['rites']/n, 2),
                              reactions={k: round(v/n, 2) for k, v in {**s['reactions'],**s['trace']['extra']}.items()},
                              wait={k: round(v/(60*n), 3) for k, v in s['wait'].items()}))
        return parts


class Evaluator:
    def __init__(self, pool, gold, bench, phase, notify):
        self.pool, self.gold, self.bench = pool, gold, bench
        self.phase, self.notify = phase, notify
        self.samples = self.errors = 0
        self.cache = {}
        self.measured = set()
        self.all_trials = []
        self.failures = []
        self.started = time.time()

    def evaluate(self, plan, n, stage, particles=4, detail=False):
        team = self.pool.team
        validate(plan, team, self.pool.catalog, self.gold)
        config = render(plan, team, DURATION, n, particles)
        key = (config,n,stage,detail)
        if key in self.cache:
            return self.cache[key]
        # Controls and incumbent replays use exactly the final seed prefix.
        seed_stage = 'verify' if stage in ('control', 'compare', 'inputs', 'cross', 'alternative') else stage
        seed = stable_seed(SEED_SPACE,team.key,self.gold,self.phase,seed_stage,DURATION)
        try:
            raw = self.bench.run(config,n,seed,team.goal,detail)
        except InvalidRotation as exc:
            self.errors += 1
            self.cache[key] = None
            self.failures.append([str(exc)[:200],plan])
            self.notify(stage,0,0,1)
            if self.errors >= 8 and not self.measured:
                raise
            return None
        self.samples += n
        self.notify(stage,n,1,0)
        score = Score(raw, seed)
        self.cache[key] = score
        self.measured.add(config.split('\n',1)[1])
        self.all_trials.append([stage,n,score.summary(),round(score.se,4),score.reaction,plan])
        return score

    def output(self, plan, result, phase, review, finalists):
        team = self.pool.team
        n = result.samples[0]['n']
        members = [dict(name=name, cons=b.cons, weapon=b.weapon, refine=b.refine,
                        set=b.artifact, mains=list(b.mains), rolls=dict(b.rolls), level=b.level,
                        pieces=proof(b.mains, b.rolls, self.gold >= 12))
                   for name, b in zip(team.names, plan.members)]
        obj = dict(team=team.key, gold=self.gold, phase=phase, at=int(time.time()), n=n,
                   mean=round(result.mean, 3), half=round(1.96*result.se, 3),
                   rate=result.reaction, scenes=result.diagnostics(), members=members,
                   script=render(plan, team, DURATION, n), rotation=label(team, plan),
                   trace=result.samples[0]['trace'], duration=DURATION,
                   candidates=len(self.measured), samples=self.samples,
                   invalid=self.errors, seconds=round(time.time()-self.started, 2),
                   selection=finalists)
        record = dict(detail=obj, plan=plan, trials=self.all_trials, errors=self.failures,
                      values=[s['values'] for s in result.samples], shortlist=review)
        return record
