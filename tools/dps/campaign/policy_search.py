"""Search investment, gear and composable GCSL policies for two combat lengths."""
import argparse
import contextlib
import gzip
import itertools
import json
import math
import os
import random
import re
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from functools import cached_property
from pathlib import Path

import investments
import gold_range
import reactions
import reaction_search
import rotation_search
import team_inputs
from live import bench
from model import DATA, STANDARD_WEAPONS, Space, load, require
from run import Campaign, Paused, digest, identity, lock_output, write

SCENARIOS = ((90, 1), (180, 0))
INVALID_INPUTS = ("need to use attack right before charge", "player must use low_plunge or high_plunge while airborne")
# A single guarded statement may itself be a readiness check or a short action loop.
CONS_CHECK = re.compile(r"^([ ]*)if \.(\w+)\.cons > (\d+) \{ ((?:[^{}\n]|\{[^{}\n]*\})+) \}\n", re.M)


class InvalidRotation(ValueError):
    """The engine rejected this action sequence in battle."""


class PolicySpace(Space):
    def __init__(self, path, caps=None, ranged=False, team=None):
        if path is not None:
            spec = load(path)
        if path is None:
            spec,profile = team_inputs.for_team(team)
        elif "baseSpec" in spec:
            variant = spec
            path = path.parent / variant["baseSpec"]
            spec = load(path)
            profile = load(path.parent / spec["profile"])
            replacements = variant["replaceMembers"]
            require(replacements.keys() <= {c["name"] for c in profile["team"]}, "Unknown replaced member")
            profile["team"] = [replacements.get(ch["name"],ch) for ch in profile["team"]]
            profile["active"] = variant.get("active",profile["active"])
            spec["slots"].update(variant["slots"])
            spec.pop("references",None)
            spec.update({k:v for k,v in variant.items() if k in ("caps","anchors","layout","owned")})
        else:
            profile = load(path.parent / spec["profile"])
        if team and [ch["name"] for ch in profile["team"]] != list(team):
            by_name = {ch["name"]:ch for ch in profile["team"]}
            profile["team"] = [by_name[name] for name in team]
            spec.pop("references",None)
        self.input_profile = json.loads(json.dumps(profile))
        requested = spec["caps"] if caps is None else caps
        profile["caps"] = [48] if ranged else requested
        self.owned = spec.get("owned", {})
        require(self.owned.keys() <= {ch["name"] for ch in profile["team"]}, "Unknown owned character")
        for char in profile["team"]:
            for axis, values in spec["add"].get(char["name"], {}).items():
                char[axis].extend(values)
            floor = self.owned.get(char["name"], {})
            require(floor.keys() <= {"cons","weapon","refine"} and
                    ("refine" not in floor or "weapon" in floor), "Invalid owned purchase")
            if "cons" in floor:
                require(type(floor["cons"]) is int and 0 <= floor["cons"] <= 6, "Invalid owned constellation")
                char["cons"] = [v for v in char["cons"] if v >= floor["cons"]]
                require(char["cons"], "No allowed constellation above owned floor")
            if "weapon" in floor:
                key, refine = floor["weapon"], floor.get("refine",1)
                require(type(refine) is int and 1 <= refine <= 5, "Invalid owned refinement")
                choices = [w.split("@") for w in char["weapons"]]
                char["weapons"] = [f"{key}@{r}" for r in sorted({refine} | {
                    int(parts[1]) for parts in choices if len(parts)==2 and parts[0]==key and int(parts[1])>=refine})]
        # Preserve the original first member of every axis and materialize policies on demand.
        profile.update(rotations={"base": ["base"]}, blocks={"base": []})
        super().__init__(profile)
        if ranged:
            self.caps = sorted(set(requested))
            for p in (0,4,8,12):
                if min(self.prices[p]) == 0:
                    continue
                floor = self.owned.get(self.team[p//4]["name"],{}).get("cons",0)
                for cons in range(floor,7):
                    if cons not in self.axes[p]:
                        self.axes[p].append(cons)
                        self.prices[p].append(1+cons)
        self.spec = spec
        self.slots = list(spec["slots"])
        self.options = [list(spec["slots"][slot]) for slot in self.slots]
        self.policies = []
        self.policy_ids = {}
        self.axes[-1].clear()
        self.prices[-1].clear()
        self.profile["rotations"] = {}
        self.register(tuple(0 for _ in self.slots))
        self._profile_investments = self.investments(rotations=(0,))
        self.anchors = [self.register(tuple(self.options[i].index(choices[slot]) if slot in choices else 0
                                            for i, slot in enumerate(self.slots))) for choices in spec["anchors"]]
        self.references = {}
        self.reference_files = {}
        if spec.get("references"):
            directory = path.parent / spec["references"]
            require(directory.is_dir(), f"Missing reference directory {directory}")
            for cap in sorted(c for c in set(spec["caps"]) if c <= max(self.caps)):
                folder = directory / f"cap-{cap}"
                if not folder.exists():
                    continue
                saved = load(folder / "build.json")
                if not self.allows_owned(saved["members"]):
                    continue
                c = list(self.base)
                for i, member in enumerate(saved["members"]):
                    require(member["name"] == self.team[i]["name"], "Reference team differs")
                    axes = self.axes[4*i:4*i+4]
                    sheet = {key: member[key] for key in ("mains", "rolls")}
                    c[4*i:4*i+4] = [axes[0].index(member["cons"]), axes[1].index((member["weapon"], member["refine"])),
                                     axes[2].index(member["set"]), axes[3].index(sheet)]
                c = tuple(c)
                original = (folder/"best.gcsim").read_text()
                require(self.cost(c) <= cap and self.render(c, 1000, 90, 1).splitlines()[1:] == original.splitlines()[1:],
                        f"Generated reference does not match {folder}")
                self.references[cap] = c
                self.reference_files[str(cap)] = digest(original.encode())

    @cached_property
    def allocations(self):
        """Exhaustive profile investments for standalone analyses that explicitly request them."""
        return tuple(self._profile_investments)

    def allows_owned(self, members):
        for m in members:
            floor = self.owned.get(m["name"], {})
            if m.get("cons",6) < floor.get("cons",0):
                return False
            if "weapon" in floor and "weapon" in m:
                if m["weapon"] != floor["weapon"] or m["refine"] < floor.get("refine",1):
                    return False
        return True

    def expand(self, policy, overrides=None):
        """Expand whole slots without registering transient timing experiments."""
        overrides = overrides or {}
        picks = dict(zip(self.slots, (axis[i] for axis, i in zip(self.options, policy))))
        def expand(items, path):
            for item in items:
                if not item.startswith("@"):
                    yield item
                    continue
                slot = item[1:]
                require(slot not in path, f"Recursive policy slot {slot}")
                lines = overrides.get(slot, self.spec["slots"][slot][picks[slot]])
                yield from expand(lines, path + (slot,))
        return list(expand(self.spec["layout"], ()))

    def register(self, policy):
        if policy in self.policy_ids:
            return self.policy_ids[policy]
        picks = dict(zip(self.slots, (axis[i] for axis, i in zip(self.options, policy))))
        lines = self.expand(policy)
        name = "/".join(picks.values())
        require(name not in self.profile["rotations"], f"Duplicate policy name {name}")
        self.profile["rotations"][name] = [name]
        self.profile["blocks"][name] = lines
        index = len(self.policies)
        self.policies.append(policy)
        self.policy_ids[policy] = index
        self.axes[-1].append(name)
        self.prices[-1].append(0)
        return index

    def policy_neighbors_by_slot(self, c):
        policy = self.policies[c[-1]]
        for pos, axis in enumerate(self.options):
            yield [c[:-1] + (self.register(policy[:pos] + (index,) + policy[pos+1:]),)
                   for index in range(len(axis)) if index != policy[pos]]

    def policy_neighbors(self, c):
        for variants in self.policy_neighbors_by_slot(c):
            yield from variants

    def render(self, candidate, iterations, duration, drops):
        config = super().render(candidate, iterations, duration, drops)
        return self.fold_constellations(candidate, config)

    def fold_constellations(self, candidate, config):
        cons = {char["name"]: self.axes[4*i][candidate[4*i]] for i,char in enumerate(self.team)}
        def fold(match):
            indent, name, threshold, action = match.groups()
            return indent + action + "\n" if cons[name] > int(threshold) else ""
        return CONS_CHECK.sub(fold, config)

    def gear_neighbors(self, c):
        for pos, axis in enumerate(self.axes[:-1]):
            for index in range(len(axis)):
                alt = c[:pos] + (index,) + c[pos+1:]
                if alt != c and self.cost(alt) <= max(self.caps):
                    yield alt

    def include_weapon_catalog(self, only=None):
        weapons = load(DATA / "weapon.dm.json")["data"]
        chars = load(DATA / "character.dm.json")["data"]
        min_cost = sum(min(prices) for prices in self.prices)
        for i, char in enumerate(self.team):
            pos = 4*i + 1
            floor = self.owned.get(char["name"], {})
            max_copies = min(5, max(self.caps) - min_cost + min(self.prices[pos]))
            for key, weapon in sorted(weapons.items()):
                if (only and key != only[0]) or ("weapon" in floor and key != floor["weapon"]):
                    continue
                if weapon["weapon_class"] != chars[char["name"]]["weapon_class"] or weapon["rarity"] < 4:
                    continue
                paid = weapon["rarity"] == 5 and key not in STANDARD_WEAPONS
                refinements = range(1,max_copies+1) if paid else [1 if weapon["rarity"] == 5 else 5]
                for refine in refinements:
                    if (only and refine != only[1]) or refine < floor.get("refine",1):
                        continue
                    if (key,refine) not in self.axes[pos]:
                        self.axes[pos].append((key,refine))
                        self.prices[pos].append(refine if paid else 0)


def simulate(binary, directory, config, seconds, n, timeout, goals=()):
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        path = Path(temp)
        (path/"input").write_bytes(config.encode())
        command = [str(binary), "-c", str(path/"input"), "-out", str(path/"result")]
        if goals:
            command.extend(["-reaction-trace", str(path/"trace.jsonl")])
        proc = subprocess.run(command,
                              capture_output=True, text=True, timeout=timeout, start_new_session=True)
        if proc.returncode:
            failed = directory/("failed-" + digest(config.encode())[:12] + ".gcsim")
            failed.write_text(config)
            reason = (proc.stderr or proc.stdout)[-2000:].strip()
            if reason.endswith(INVALID_INPUTS):
                raise InvalidRotation(reason)
            raise ValueError(f"{failed}: {reason}")
        raw = load(path/"result")
        if goals:
            coverage = reactions.read_trace(path/"trace.jsonl", n, seconds, goals)
    stats = raw["statistics"]
    dps = stats["dps"]
    require(raw["config_file"].rstrip("\n") == config.rstrip("\n") and stats["iterations"] == n and
            stats["duration"]["min"] == stats["duration"]["max"] == seconds and dps["mean"] > 0 and
            math.isclose(stats["total_damage"]["mean"]/seconds, dps["mean"], rel_tol=1e-6) and
            math.isclose(sum(ch["mean"] for ch in stats["character_dps"]), dps["mean"], rel_tol=1e-6),
            "Engine returned inconsistent config, duration or damage")
    row = dict(mean=dps["mean"], sd=dps["sd"], iterations=n, seconds=seconds, warnings=stats["warnings"])
    if goals:
        row["reactions"] = coverage
    return row


def bench_trial(worker, cfg, seconds, n, seed):
    """Run the same script with common seeds for comparisons within a stage."""
    try:
        sample = worker.run(cfg, n, seed, "")
    except bench.InvalidRotation as exc:
        if str(exc).endswith(INVALID_INPUTS):
            raise InvalidRotation(str(exc)) from exc
        # A malformed script or a broken worker must not be scored as a losing rotation.
        raise ValueError(f"dpsbench: {exc}") from exc
    except RuntimeError as exc:
        raise ValueError(f"dpsbench: {exc}") from exc
    total = math.fsum(member["damage"] for member in sample["members"])
    require(len(sample["members"]) == 4 and math.isfinite(sample["sd"]) and sample["sd"] >= 0
            and math.isclose(total / (n * seconds), sample["mean"], rel_tol=1e-6),
            "Inconsistent dpsbench result")
    return dict(mean=sample["mean"], sd=sample["sd"], iterations=n, seconds=seconds, seed=seed,
                warnings={k: True for k, frames in sample["wait"].items() if frames >= 60 * n})


class Search:
    scenarios = SCENARIOS

    def __init__(self, space, args, db, pool, warm=None, *, benches=()):
        self.space, self.args, self.db, self.pool = space, args, db, pool
        self.benches = benches
        require(not benches or len(benches) == args.workers, "Expected one bench per worker")
        self.warm = warm
        self.start = time.monotonic()
        self.new_jobs = 0
        self.stop = False
        self.cache = {key: json.loads(s) for key,s in db.execute("SELECT id,summary FROM jobs")}
        self.scores = {}
        self.seen_configs = {}
        self.stages = []
        self.predictions = []
        self.refinement_checks = []
        self.goals = getattr(args, "reaction_goals", [])

    def run_batch(self, batch, stage, n, deadline, extra):
        """Start long fights first. A worker owns its pipe until its reply arrives."""
        workers = self.benches if stage in ("screen", "select", "range-select") else ()
        free = list(workers) or [None] * self.args.workers
        queue = sorted(reversed(batch), key=lambda entry: entry[1][1])
        active, results, expired = {}, {}, {}
        while True:
            while free and queue and not self.stop and not expired and time.monotonic() < deadline:
                worker = free.pop()
                key, (cfg, secs) = queue.pop()
                timeout = min(self.args.timeout, max(.001, deadline - time.monotonic()))
                if worker is None:
                    future = self.pool.submit(simulate, self.args.binary, self.args.out, cfg, secs, n, timeout, **extra)
                else:
                    worker.start()
                    seed = bench.stable_seed("policy", self.args.seed, stage, secs)
                    future = self.pool.submit(bench_trial, worker, cfg, secs, n, seed)
                active[future] = worker, min(deadline, time.monotonic() + timeout)
                results[key] = future
            if not active:
                if expired:
                    wait(expired)
                    for worker in expired.values():
                        worker.close()
                return results, expired
            # subprocess.run enforces its own timeout. A stalled JSON Lines
            # request needs the parent to close that worker's pipe by killing it.
            timeout = None
            if workers:
                timeout = max(0, min(end for _, end in active.values()) - time.monotonic())
            done, pending = wait(active, timeout=timeout, return_when=FIRST_COMPLETED)
            for future in done:
                worker, _ = active.pop(future)
                free.append(worker)
                error = future.exception()
                if error is not None and not isinstance(error, InvalidRotation):
                    # Finish the other in-flight jobs, but never send another
                    # request to a broken process or retry a timeout mid-batch.
                    queue.clear()
            for future in pending:
                worker, end = active[future]
                if worker is not None and time.monotonic() >= end and not future.done():
                    worker.abort()
                    expired[future] = worker
                    del active[future]

    def measure(self, candidates, stage, n, render=None):
        # Preserve the scheduler's interleaving if a job cap cuts off a batch.
        # Sets (e.g. finalists) have no priority and need a stable replay order.
        if isinstance(candidates, (set, frozenset)):
            candidates = sorted(candidates)
        candidates = dict.fromkeys(candidates)
        render = render or self.space.render
        trace = stage == "range-verify" or stage.startswith("reaction-")
        extra = {"goals": self.goals} if trace and self.goals else {}
        refs, pending = {}, {}
        for c in candidates:
            keys = []
            for secs, drops in self.scenarios:
                cfg = render(c, n, secs, drops)
                key = f"{stage}-" + digest(cfg.encode())
                keys.append(key)
                if key not in self.cache:
                    prior = None
                    if self.warm and stage == "screen":
                        prior = self.warm.execute("SELECT summary FROM jobs WHERE id=? AND config=?", (key,cfg)).fetchone()
                    if prior:
                        row = json.loads(prior[0])
                        require(row["iterations"]==n and row["seconds"]==secs, "Invalid reused batch")
                        self.cache[key] = row
                        self.db.execute("INSERT OR IGNORE INTO jobs VALUES (?,?,?,NULL)",(key,prior[0],cfg))
                    else:
                        pending[key] = (cfg, secs)
            refs[c] = keys
        self.db.commit()
        queue = iter(pending.items())
        # Keep enough short jobs in flight to fill gaps between long ones.
        # Large verification batches checkpoint after one wave of workers.
        width = self.args.workers * (6 if stage == "screen" else 1)
        deadline = self.start + self.args.hours * 3600
        skip_invalid = getattr(self.args, "gold_range", None) or stage.startswith("reaction-")
        while True:
            count = min(width, self.args.max_new_jobs-self.new_jobs)
            if count <= 0 or self.stop or time.monotonic() >= deadline:
                if any(k not in self.cache for k in pending):
                    raise Paused
                break
            batch = list(itertools.islice(queue, count))
            if not batch:
                break
            futures, expired = self.run_batch(batch, stage, n, deadline, extra)
            completed = {}
            failure = None
            timeout_error = subprocess.TimeoutExpired(self.args.bench, self.args.timeout) if expired else None
            for key, (_, secs) in batch:
                future = futures.get(key)
                if future is None or future in expired:
                    continue
                error = future.exception()
                if error is None:
                    completed[key] = future.result()
                elif skip_invalid and isinstance(error, InvalidRotation):
                    completed[key] = dict(invalidAction=str(error), iterations=n, seconds=secs)
                elif isinstance(error, subprocess.TimeoutExpired):
                    timeout_error = error
                elif failure is None:
                    failure = error
            # Keep every successful scenario, including those after a failed
            # job in the input order. The failed job stays pending for resume.
            with self.db:
                self.db.executemany("INSERT INTO jobs VALUES (?,?,?,NULL)",
                                    ((key, json.dumps(row), pending[key][0]) for key, row in completed.items()))
            self.cache.update(completed)
            self.new_jobs += len(completed)
            if failure is not None:
                raise failure
            if timeout_error:
                if time.monotonic() >= deadline:
                    raise Paused
                raise timeout_error
            if self.new_jobs % 500 < len(batch):
                print(f"{stage}: {self.new_jobs} new batches", flush=True)
        return {c: tuple(self.cache[k]["mean"] for k in keys) for c,keys in refs.items()
                if all("invalidAction" not in self.cache[k] for k in keys)}

    def screen(self, candidates, label):
        new = []
        for c in sorted(set(candidates) - self.scores.keys()):
            fingerprint = digest(self.space.render(c, 1, 90, 1).encode())
            if fingerprint not in self.seen_configs:
                self.seen_configs[fingerprint] = c
                new.append(c)
        self.scores.update(self.measure(new, "screen", self.args.screen))
        self.stages.append(dict(stage=label, added=len(new), total=len(self.scores)))
        print(f"{label}: {len(self.scores)} builds", flush=True)

    def screen_refinements(self, candidates, label, exact_gold=None):
        direct, estimates = investments.refinement_anchors(self.space, self.scores, candidates)
        self.screen(direct, label)
        if not estimates:
            return
        def measured(c):
            if c not in self.scores:
                key = digest(self.space.render(c,1,90,1).encode())
                c = self.seen_configs[key]
            return self.scores.get(c)
        forecasts = {}
        for c,(low,high,fraction) in estimates.items():
            left,right = measured(low),measured(high)
            if left is not None and right is not None:
                forecasts[c] = tuple(a+(b-a)*fraction for a,b in zip(left,right))
            else:
                self.screen([c],label+" missing refinement endpoint")
        pool = self.scores | forecasts
        if exact_gold is not None:
            pool = {c:v for c,v in pool.items() if self.space.cost(c)==exact_gold}
        checks = set()
        if exact_gold is not None and getattr(self.args,"gold_range",None):
            checks.update(c for c in investments.leaders(self.space,pool,self.args.near) if c in forecasts)
        for cap in [exact_gold] if exact_gold is not None else self.space.caps:
            for metric in (None,0,1):
                ranked = self.rank(pool,cap,metric)
                if ranked and ranked[0] in forecasts:
                    checks.add(ranked[0])
        self.screen(checks, label + " refinement challengers")
        self.refinement_checks.append(dict(stage=label, estimated=len(forecasts), checked=len(checks),
                                           results=[dict(candidate=c,predicted=forecasts[c],measured=measured(c))
                                                    for c in sorted(checks) if measured(c) is not None]))

    def rank(self, scores, cap, metric=None):
        def key(c):
            values = scores[c]
            score = sum(values)/2 if metric is None else values[metric]
            return -score, self.space.cost(c), c
        return sorted((c for c in scores if self.space.cost(c) <= cap), key=key)

    def parents(self, width, diversify=False):
        picks = set()
        for cap in self.space.caps:
            ranked = self.rank(self.scores, cap)
            seen = set()
            count = 0
            for c in ranked:
                # Retain several different paid builds, even when multiple moves score similarly.
                investment = investments.investment(self.space, c)
                if diversify and investment in seen:
                    continue
                seen.add(investment)
                picks.add(c)
                count += 1
                if count >= width:
                    break
            for metric in (0,1):
                picks.add(self.rank(self.scores, cap, metric)[0])
        return sorted(picks)

    def combine_moves(self):
        """Predict pairs by summing two measured one-axis gains about the same center."""
        sp = self.space
        def factors(c):
            return c[:-1] + sp.policies[c[-1]]
        known = [(factors(c), self.scores[c]) for c in self.scores]
        proposals = {}
        for center in self.parents(2):
            origin, baseline = factors(center), self.scores[center]
            moves = {}
            for features, means in known:
                changes = [i for i,(a,b) in enumerate(zip(origin,features)) if a != b]
                if len(changes) == 1:
                    pos = changes[0]
                    moves.setdefault(pos,[]).append((sum(means),features[pos],means))
            for i,j in itertools.combinations(sorted(moves),2):
                for _,a,one in sorted(moves[i],reverse=True)[:3]:
                    for _,b,two in sorted(moves[j],reverse=True)[:3]:
                        f = list(origin)
                        f[i],f[j] = a,b
                        c = tuple(f[:16]) + (sp.register(tuple(f[16:])),)
                        if c in self.scores or sp.cost(c) > max(sp.caps):
                            continue
                        prediction = tuple(x+y-z for x,y,z in zip(one,two,baseline))
                        if c not in proposals or sum(prediction) > sum(proposals[c]):
                            proposals[c] = prediction
        selected = set()
        for cap in sp.caps:
            for metric in (None,0,1):
                selected.update(self.rank(proposals,cap,metric)[:12])
        self.screen(selected,"two changes proposed by local additive model")
        self.predictions = [dict(candidate=c, predicted=proposals[c], measured=self.scores[c])
                            for c in sorted(selected) if c in self.scores]

    def dataset(self):
        sp = self.space
        with gzip.open(self.args.out/"candidates.jsonl.gz","wt",encoding="utf-8") as fp:
            for c,means in sorted(self.scores.items()):
                fp.write(json.dumps(dict(candidate=c,gold=sp.cost(c),screenMeans=means))+"\n")
        write(self.args.out/"features.json", dict(team=[ch["name"] for ch in sp.team], gear=sp.axes[:-1],
              slotNames=sp.slots, choices=sp.options, rotationIndices=sp.policies))

    def screen_investments(self, seeds):
        sp = self.space
        cheapest = tuple(min(range(len(prices)), key=prices.__getitem__) for prices in sp.prices)
        initial = [cheapest, sp.base, *seeds, *sp.references.values()]
        self.screen(initial, "baselines and imported investment seeds")
        parents = []
        for gold in range(sp.cost(cheapest), max(sp.caps)+1):
            candidates = investments.tier_proposals(sp, self.scores, parents, gold,
                                                    self.args.investment_limit, self.args.seed)
            self.screen_refinements(candidates, f"investment proposals at {gold} gold", exact_gold=gold)
            measured = {c:v for c,v in self.scores.items() if sp.cost(c)==gold}
            parents = investments.leaders(sp, measured, self.args.width) + parents

    def named_plan(self, c, means):
        sp = self.space
        return dict(candidate=c, gold=sp.cost(c), rotation=sp.axes[-1][c[-1]], means=means,
                    policy=dict(zip(sp.slots,(opts[i] for opts,i in zip(sp.options,sp.policies[c[-1]])))),
                    members=[{k:m[k] for k in ("name","cons","weapon","refine","set","mains","rolls")}
                             for m in sp.build(c)["members"]])

    def run(self, seeds=()):
        sp = self.space
        self.screen_investments(seeds)
        rng = random.Random(self.args.seed)
        for step in range(self.args.rounds):
            parents = self.parents(self.args.width, diversify=step==0)
            if step == 0:
                parents = sorted(set(parents) | set(sp.references.values()))
            proposals = []
            for c in parents:
                proposals.extend(sp.policy_neighbors(c))
                proposals.extend(sp.gear_neighbors(c))
                # Use part of the existing twelve restarts for measured
                # crossovers and two-slot jumps. Keep independent restarts.
                jumps = rotation_search.jumps(sp, c, self.scores, rng, 8)
                proposals.extend(jumps)
                for _ in range(12 - len(jumps)):
                    idx = sp.register(tuple(rng.randrange(len(axis)) for axis in sp.options))
                    proposals.append(c[:-1]+(idx,))
            self.screen_refinements(proposals, f"gear and rotations {step+1}")
        # Sweep each weapon class on strong 3/4/5/6-cost centers; cheaper centers
        # allow conversion of a spare copy into a signature or a refinement.
        sp.include_weapon_catalog()
        centers = set(self.parents(1))
        cheapest = min(sp.cost(c) for c in self.scores)
        centers.add(self.rank(self.scores,cheapest)[0])
        swaps = []
        for c in sorted(centers):
            for pos in (1,5,9,13):
                for i in range(len(sp.axes[pos])):
                    alt = c[:pos]+(i,)+c[pos+1:]
                    if sp.cost(alt) <= max(sp.caps):
                        swaps.append(alt)
        self.screen_refinements(swaps,"catalog weapon swaps")
        adjustments = []
        for c in self.parents(2,diversify=True):
            adjustments.extend(sp.policy_neighbors(c))
            adjustments.extend(sp.gear_neighbors(c))
        self.screen_refinements(adjustments,"adjust gear and policy after weapon swaps")
        for step in (4,2,1):
            proposals = []
            for c in self.parents(1):
                proposals.extend(sp.redistribute(c,step))
                # Recheck timing after a change to energy or crit.
                proposals.extend(sp.policy_neighbors(c))
            self.screen(proposals, f"roll transfer {step}")
        self.combine_moves()
        finalists = set(sp.references.values())
        for cap in sp.caps:
            for metric in (None,0,1):
                finalists.update(self.rank(self.scores,cap,metric)[:self.args.finalists])
        selected = self.measure(finalists,"select",self.args.select)
        verifier = Campaign(self.args,self.db,sp)
        verifier.verify,verifier.long = self.args.verify,self.args.verify
        verifier.start = self.start
        verifier.new_jobs = self.new_jobs
        self.verifier = verifier
        report = dict(stages=self.stages, selectionCount=len(finalists), caps={},
                      selection=[self.named_plan(c,selected[c]) for c in sorted(selected)],
                      additiveModel=self.predictions, investmentSeeds=[], refinementPruning=self.refinement_checks)
        by_gold = {}
        for c,means in (self.scores | selected).items():
            by_gold.setdefault(sp.cost(c), {})[c] = means
        for _,group in sorted(by_gold.items()):
            report["investmentSeeds"].extend(self.named_plan(c,group[c])
                                            for c in investments.leaders(sp,group,self.args.width))
        for cap in sp.caps:
            verifier.new_jobs = self.new_jobs
            verifier.stop = self.stop
            leaders = [self.rank(selected,cap,metric)[0] for metric in (None,0,1)]
            alternatives = {}
            records = {}
            for role, c in zip(("balanced","short","long","reference"),leaders+[sp.references.get(cap,sp.base)]):
                if c not in records:
                    prefix = f"cap-{cap}-{role}"
                    record = verifier.export(c,prefix)
                    # Archive the exact long-run configuration next to the short-run config.
                    (self.args.out/prefix/"long.gcsim").write_text(sp.render(c,verifier.long,180,0))
                    records[c] = record
                alternatives[role] = records[c]
            self.new_jobs = verifier.new_jobs
            # Matched controls use the balanced winner's entire equipment or policy, respectively.
            win, ref = leaders[0], sp.references.get(cap,sp.base)
            controls = {"winnerGearOldRotation":win[:-1]+(ref[-1],), "oldGearWinnerRotation":ref[:-1]+(win[-1],)}
            ctrl = self.measure(controls.values(),"controls",self.args.select)
            report["caps"][str(cap)] = {**alternatives,"controls":{k:ctrl[v] for k,v in controls.items()}}
            if self.goals:
                report["caps"][str(cap)]["reactionReview"] = reaction_search.review(
                    self, win, f"cap-{cap}", self.args.verify)
        report["batches"], = self.db.execute("SELECT COUNT(*) FROM jobs").fetchone()
        report["iterations"] = sum(json.loads(s)["iterations"] for s, in self.db.execute("SELECT summary FROM jobs"))
        self.dataset()
        write(self.args.out/"report.json",report)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    roster = parser.add_mutually_exclusive_group(required=True)
    roster.add_argument("--spec", type=Path)
    roster.add_argument("--team",help="four comma-separated gcsim character keys")
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--bench", type=Path, help="optional persistent dpsbench for screening and selection")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reuse-screen", type=Path, help="reuse identical screened inputs from a local search")
    parser.add_argument("--seed-plans", action="append", type=Path, default=[],
                        help="prior plans or a policy report.json (repeat for additional sources)")
    parser.add_argument("--caps", help="override target budget ceilings, e.g. 6,8,12")
    parser.add_argument("--gold-range", help="inclusive target range, e.g. 0,48")
    parser.add_argument("--reaction", action="append",
                        help="KIND:ACTOR:ELEMENT[:SOURCE][@RATE], repeat for simultaneous goals, or off")
    parser.add_argument("--reaction-pass", type=float, default=0.8,
                        help="fraction of runs meeting all reaction goals in each scenario")
    parser.add_argument("--reaction-min-count", type=int, default=3,
                        help="minimum relevant applications per 90 seconds for each goal")
    parser.add_argument("--reaction-trials", type=int, default=16,
                        help="maximum fixed-gear rotation alternatives to test after a failed check")
    parser.add_argument("--reaction-only", action="store_true",
                        help="check just the starting build or a single supplied seed without gear search")
    for name, default in (("workers",3),("screen",32),("select",600),("verify",3000),("width",3),
                          ("rounds",3),("finalists",4),("near",5),("investment-limit",None),("seed",20261206),
                          ("timeout",300),("max-new-jobs",sys.maxsize)):
        parser.add_argument("--"+name,type=int,default=default)
    parser.add_argument("--hours",type=float,default=24.0)
    args=parser.parse_args()
    if args.investment_limit is None:
        args.investment_limit = 512 if args.gold_range or args.team else 96
    require(all(getattr(args,s)>0 for s in ("workers","screen","select","verify","width","rounds","finalists","near","investment_limit","timeout"))
            and args.hours>0 and args.max_new_jobs>=0, "Invalid budget")
    require(0 < args.reaction_pass <= 1 and args.reaction_min_count > 0 and args.reaction_trials >= 0,
            "Invalid reaction budget or pass rate")
    args.binary=args.binary.resolve()
    require(os.access(args.binary,os.X_OK), "Provide an executable simulator")
    if args.bench:
        args.bench = args.bench.resolve()
        require(args.bench.is_file() and os.access(args.bench, os.X_OK), "Provide an executable dpsbench")
        require(max(args.screen, args.select) <= 10000, "dpsbench accepts at most 10000 runs per batch")
    args.preset="experiment"  # Reuse the standard independent verification/export path.
    names = tuple(s.strip().lower() for s in args.team.split(",")) if args.team else None
    if names:
        require(not args.caps,"Use --gold-range with --team")
        args.gold_range = args.gold_range or "0,48"
        for roster,filename in team_inputs.CURATED.items():
            if len(names)==4 and set(names)==set(roster):
                args.spec = team_inputs.PROFILES/filename
                break
    require(not (args.caps and args.gold_range), "Use only one of --caps and --gold-range")
    if args.gold_range:
        caps = gold_range.parse_range(args.gold_range)
    else:
        caps = [int(x) for x in args.caps.split(",")] if args.caps else None
    space=PolicySpace(args.spec, caps, ranged=bool(args.gold_range),team=names)
    if args.gold_range:
        space.include_weapon_catalog()
    seeds, seed_hashes = [], []
    for source in args.seed_plans:
        data = source.read_bytes()
        seed_hashes.append(digest(data))
        seeds.extend(investments.load_seeds(space,json.loads(data),args.width,include_target=bool(args.gold_range)))
    seeds = list(dict.fromkeys(seeds))
    args.reaction_goals = reactions.configure(args, space)
    if args.reaction_only:
        require(args.reaction_goals, "No automatic reaction goal. Supply --reaction.")
        require(not args.seed_plans or len(seeds) == 1, "--reaction-only expects exactly one compatible seed")
        subject = seeds[0] if seeds else space.base
        require(space.cost(subject) <= max(space.caps), "Reaction check build exceeds budget")
    manifest=identity(args,space.input_profile)
    if args.bench:
        manifest["bench"] = dict(binary=digest(args.bench.read_bytes()), seed=args.seed,
                                 client=digest(Path(bench.__file__).read_bytes()))
    manifest.update(spec=space.spec, specSha256=digest(args.spec.read_bytes()) if args.spec else None,
                    references=space.reference_files,
                    searchSha256=digest(Path(__file__).read_bytes()), scenarios=SCENARIOS, caps=space.caps,
                    investmentsSha256=digest(Path(investments.__file__).read_bytes()),
                    rotationsSha256=digest(Path(rotation_search.__file__).read_bytes()),
                    reactionReview=dict(goals=args.reaction_goals, only=args.reaction_only,
                                        trials=args.reaction_trials, minimumPassFraction=args.reaction_pass,
                                        checksSha256=digest(Path(reactions.__file__).read_bytes()),
                                        searchSha256=digest(Path(reaction_search.__file__).read_bytes())),
                    seedPlansSha256=seed_hashes,
                    rangeSha256=digest(Path(gold_range.__file__).read_bytes()), goldRange=args.gold_range,
                    search={k:getattr(args,k) for k in ("screen","select","verify","width","rounds","finalists","near","investment_limit","seed")})
    args.out.mkdir(parents=True,exist_ok=True)
    with (args.out/".lock").open("a") as lock:
        lock_output(lock)
        mf=args.out/"manifest.json"
        if mf.exists():
            require(load(mf)==json.loads(json.dumps(manifest)), "Changed inputs: choose a fresh directory")
        else:
            require(all(p.name==".lock" for p in args.out.iterdir()), "Output directory must be new")
            write(mf,manifest)
        with contextlib.ExitStack() as stack:
            warm = None
            if args.reuse_screen:
                prior = load(args.reuse_screen/"manifest.json")
                require(prior["binarySha256"] == manifest["binarySha256"] and prior.get("bench") == manifest.get("bench"),
                        "Screen cache belongs to another engine or seed")
                uri = (args.reuse_screen/"checkpoint.sqlite3").resolve().as_uri()+"?mode=ro"
                warm = stack.enter_context(contextlib.closing(sqlite3.connect(uri,uri=True)))
            db = stack.enter_context(contextlib.closing(sqlite3.connect(args.out/"checkpoint.sqlite3")))
            benches = [stack.enter_context(contextlib.closing(bench.Bench(args.bench)))
                       for _ in range(args.workers)] if args.bench else []
            pool = stack.enter_context(ThreadPoolExecutor(args.workers))
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            task=Search(space,args,db,pool,warm,benches=benches)
            def stop(*_):
                task.stop=True
                if hasattr(task,"verifier"):
                    task.verifier.stop=True
            for sig in (signal.SIGTERM,signal.SIGINT):
                signal.signal(sig,stop)
            try:
                if args.reaction_only:
                    review = reaction_search.review(task, subject, "fixed", args.verify)
                    write(args.out/"report.json", dict(build=space.build(subject), reactionReview=review))
                    reaction_search.print_review(review)
                elif args.gold_range:
                    gold_range.run(task,seeds)
                else:
                    task.run(seeds)
            except Paused:
                print("Paused between batches. Repeat the command with the same output directory to resume.")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,sqlite3.Error,subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
