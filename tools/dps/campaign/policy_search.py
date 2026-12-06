"""Search investment, gear and composable GCSL policies for two combat lengths."""
import argparse
import contextlib
import fcntl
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from model import DATA, STANDARD_WEAPONS, Space, load, require
from run import Campaign, Paused, digest, identity, write

SCENARIOS = ((90, 1), (180, 0))
CONS_CHECK = re.compile(r"^([ ]*)if \.(\w+)\.cons > (\d+) \{ ([^{}]+) \}\n", re.M)


class PolicySpace(Space):
    def __init__(self, path):
        spec = load(path)
        profile = load(path.parent / spec["profile"])
        profile["caps"] = spec["caps"]
        for char in profile["team"]:
            for axis, values in spec["add"].get(char["name"], {}).items():
                char[axis].extend(values)
        # Preserve the original first member of every axis and materialize policies on demand.
        profile.update(rotations={"base": ["base"]}, blocks={"base": []})
        super().__init__(profile)
        self.spec = spec
        self.slots = list(spec["slots"])
        self.options = [list(spec["slots"][slot]) for slot in self.slots]
        self.policies = []
        self.policy_ids = {}
        self.axes[-1].clear()
        self.prices[-1].clear()
        self.profile["rotations"] = {}
        self.register(tuple(0 for _ in self.slots))
        self.allocations = tuple(self.investments())
        self.anchors = [self.register(tuple(self.options[i].index(choices[slot]) if slot in choices else 0
                                            for i, slot in enumerate(self.slots))) for choices in spec["anchors"]]
        self.references = {}
        self.reference_files = {}
        if spec.get("references"):
            for cap in self.caps:
                folder = path.parent / spec["references"] / f"cap-{cap}"
                saved = load(folder / "build.json")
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

    def register(self, policy):
        if policy in self.policy_ids:
            return self.policy_ids[policy]
        picks = dict(zip(self.slots, (axis[i] for axis, i in zip(self.options, policy))))
        def expand(items, path):
            for item in items:
                if not item.startswith("@"):
                    yield item
                    continue
                slot = item[1:]
                require(slot not in path, f"Recursive policy slot {slot}")
                yield from expand(self.spec["slots"][slot][picks[slot]], path + (slot,))
        lines = list(expand(self.spec["layout"], ()))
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

    def policy_neighbors(self, c):
        policy = self.policies[c[-1]]
        for pos, axis in enumerate(self.options):
            for index in range(len(axis)):
                if index != policy[pos]:
                    yield c[:-1] + (self.register(policy[:pos] + (index,) + policy[pos+1:]),)

    def render(self, candidate, iterations, duration, drops):
        config = super().render(candidate, iterations, duration, drops)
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

    def include_weapon_catalog(self):
        weapons = load(DATA / "weapon.dm.json")["data"]
        chars = load(DATA / "character.dm.json")["data"]
        max_copies = min(5, max(self.caps) - min(self.cost(c) for c in self.allocations))
        for i, char in enumerate(self.team):
            pos = 4*i + 1
            for key, weapon in sorted(weapons.items()):
                if weapon["weapon_class"] != chars[char["name"]]["weapon_class"] or weapon["rarity"] < 4:
                    continue
                paid = weapon["rarity"] == 5 and key not in STANDARD_WEAPONS
                refinements = range(1,max_copies+1) if paid else [1 if weapon["rarity"] == 5 else 5]
                for refine in refinements:
                    if (key,refine) not in self.axes[pos]:
                        self.axes[pos].append((key,refine))
                        self.prices[pos].append(refine if paid else 0)


def simulate(binary, directory, config, seconds, n, timeout):
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        path = Path(temp)
        (path/"input").write_text(config)
        proc = subprocess.run([str(binary), "-c", str(path/"input"), "-out", str(path/"result")],
                              capture_output=True, text=True, timeout=timeout, start_new_session=True)
        if proc.returncode:
            failed = directory/("failed-" + digest(config.encode())[:12] + ".gcsim")
            failed.write_text(config)
            raise ValueError(f"{failed}: {(proc.stderr or proc.stdout)[-2000:]}")
        raw = load(path/"result")
    stats = raw["statistics"]
    dps = stats["dps"]
    require(raw["config_file"].rstrip("\n") == config.rstrip("\n") and stats["iterations"] == n and
            stats["duration"]["min"] == stats["duration"]["max"] == seconds and dps["mean"] > 0 and
            math.isclose(stats["total_damage"]["mean"]/seconds, dps["mean"], rel_tol=1e-6) and
            math.isclose(sum(ch["mean"] for ch in stats["character_dps"]), dps["mean"], rel_tol=1e-6),
            "Engine returned inconsistent config, duration or damage")
    return dict(mean=dps["mean"], sd=dps["sd"], iterations=n, seconds=seconds, warnings=stats["warnings"])


class Search:
    def __init__(self, space, args, db, pool, warm=None):
        self.space, self.args, self.db, self.pool = space, args, db, pool
        self.warm = warm
        self.start = time.monotonic()
        self.new_jobs = 0
        self.stop = False
        self.cache = {key: json.loads(s) for key,s in db.execute("SELECT id,summary FROM jobs")}
        self.scores = {}
        self.seen_configs = set()
        self.stages = []
        self.predictions = []

    def measure(self, candidates, stage, n):
        candidates = sorted(set(candidates))
        refs, pending = {}, {}
        for c in candidates:
            keys = []
            for secs, drops in SCENARIOS:
                cfg = self.space.render(c, n, secs, drops)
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
        while True:
            count = min(self.args.workers, self.args.max_new_jobs-self.new_jobs)
            if count <= 0 or self.stop or time.monotonic()-self.start >= self.args.hours*3600:
                if any(k not in self.cache for k in pending):
                    raise Paused
                break
            batch = list(itertools.islice(queue, count))
            if not batch:
                break
            futures = [self.pool.submit(simulate, self.args.binary, self.args.out, cfg, secs, n, self.args.timeout)
                       for _, (cfg, secs) in batch]
            for (key, (cfg, _)), future in zip(batch, futures):
                row = future.result()
                with self.db:
                    self.db.execute("INSERT INTO jobs VALUES (?,?,?,NULL)", (key,json.dumps(row),cfg))
                self.cache[key] = row
                self.new_jobs += 1
            if self.new_jobs % 500 < len(batch):
                print(f"{stage}: {self.new_jobs} new batches", flush=True)
        return {c: tuple(self.cache[k]["mean"] for k in keys) for c,keys in refs.items()}

    def screen(self, candidates, label):
        new = []
        for c in sorted(set(candidates) - self.scores.keys()):
            fingerprint = digest(self.space.render(c, 1, 90, 1).encode())
            if fingerprint not in self.seen_configs:
                self.seen_configs.add(fingerprint)
                new.append(c)
        self.scores.update(self.measure(new, "screen", self.args.screen))
        self.stages.append(dict(stage=label, added=len(new), total=len(self.scores)))
        print(f"{label}: {len(self.scores)} builds", flush=True)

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
                investment = tuple(c[i] if i%4 == 0 or self.space.prices[i][c[i]] else -1
                                   for i in (0,1,4,5,8,9,12,13))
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
                            for c in sorted(selected)]

    def dataset(self):
        sp = self.space
        with gzip.open(self.args.out/"candidates.jsonl.gz","wt",encoding="utf-8") as fp:
            for c,means in sorted(self.scores.items()):
                fp.write(json.dumps(dict(candidate=c,gold=sp.cost(c),screenMeans=means))+"\n")
        write(self.args.out/"features.json", dict(team=[ch["name"] for ch in sp.team], gear=sp.axes[:-1],
              slotNames=sp.slots, choices=sp.options, rotationIndices=sp.policies))

    def run(self):
        sp = self.space
        self.screen([c[:-1]+(r,) for c in sp.allocations for r in sp.anchors] + list(sp.references.values()),
                    "investments and opening policies")
        rng = random.Random(self.args.seed)
        for step in range(self.args.rounds):
            parents = self.parents(self.args.width, diversify=step==0)
            if step == 0:
                parents = sorted(set(parents) | set(sp.references.values()))
            proposals = []
            for c in parents:
                proposals.extend(sp.policy_neighbors(c))
                proposals.extend(sp.gear_neighbors(c))
                for _ in range(12):
                    idx = sp.register(tuple(rng.randrange(len(axis)) for axis in sp.options))
                    proposals.append(c[:-1]+(idx,))
            self.screen(proposals, f"gear and rotations {step+1}")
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
        self.screen(swaps,"catalog weapon swaps")
        adjustments = []
        for c in self.parents(2,diversify=True):
            adjustments.extend(sp.policy_neighbors(c))
            adjustments.extend(sp.gear_neighbors(c))
        self.screen(adjustments,"adjust gear and policy after weapon swaps")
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
        report = dict(stages=self.stages, selectionCount=len(finalists), caps={}, selection=[],
                      additiveModel=self.predictions)
        for c in sorted(selected):
            report["selection"].append(dict(candidate=c,gold=sp.cost(c),rotation=sp.axes[-1][c[-1]],means=selected[c],
                                            members=[{k:m[k] for k in ("name","cons","weapon","refine","set","mains","rolls")}
                                                     for m in sp.build(c)["members"]]))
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
        report["batches"], = self.db.execute("SELECT COUNT(*) FROM jobs").fetchone()
        report["iterations"] = sum(json.loads(s)["iterations"] for s, in self.db.execute("SELECT summary FROM jobs"))
        self.dataset()
        write(self.args.out/"report.json",report)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reuse-screen", type=Path, help="reuse identical screened inputs from a local search")
    for name, default in (("workers",3),("screen",32),("select",600),("verify",3000),("width",3),
                          ("rounds",3),("finalists",4),("seed",20261206),("timeout",300),("max-new-jobs",sys.maxsize)):
        parser.add_argument("--"+name,type=int,default=default)
    parser.add_argument("--hours",type=float,default=math.inf)
    args=parser.parse_args()
    require(all(getattr(args,s)>0 for s in ("workers","screen","select","verify","width","rounds","finalists","timeout"))
            and args.hours>0 and args.max_new_jobs>=0, "Invalid budget")
    args.binary=args.binary.resolve()
    require(os.access(args.binary,os.X_OK), "Provide an executable simulator")
    args.preset="experiment"  # Reuse the standard independent verification/export path.
    space=PolicySpace(args.spec)
    manifest=identity(args,load(args.spec.parent/space.spec["profile"]))
    manifest.update(spec=space.spec, specSha256=digest(args.spec.read_bytes()), references=space.reference_files,
                    searchSha256=digest(Path(__file__).read_bytes()), scenarios=SCENARIOS,
                    search={k:getattr(args,k) for k in ("screen","select","verify","width","rounds","finalists","seed")})
    args.out.mkdir(parents=True,exist_ok=True)
    with (args.out/".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        mf=args.out/"manifest.json"
        if mf.exists():
            require(load(mf)==json.loads(json.dumps(manifest)), "Changed inputs: choose a fresh directory")
        else:
            require(all(p.name==".lock" for p in args.out.iterdir()), "Output directory must be new")
            write(mf,manifest)
        with contextlib.ExitStack() as stack:
            warm = None
            if args.reuse_screen:
                require(load(args.reuse_screen/"manifest.json")["binarySha256"] == manifest["binarySha256"],
                        "Screen cache belongs to another engine")
                uri = (args.reuse_screen/"checkpoint.sqlite3").resolve().as_uri()+"?mode=ro"
                warm = stack.enter_context(contextlib.closing(sqlite3.connect(uri,uri=True)))
            db = stack.enter_context(contextlib.closing(sqlite3.connect(args.out/"checkpoint.sqlite3")))
            pool = stack.enter_context(ThreadPoolExecutor(args.workers))
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
            task=Search(space,args,db,pool,warm)
            def stop(*_):
                task.stop=True
                if hasattr(task,"verifier"):
                    task.verifier.stop=True
            for sig in (signal.SIGTERM,signal.SIGINT):
                signal.signal(sig,stop)
            try:
                task.run()
            except Paused:
                print("Paused between batches. Repeat the command with the same output directory to resume.")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,sqlite3.Error,subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
