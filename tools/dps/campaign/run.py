#!/usr/bin/env python3
"""Run a bounded local DPS campaign. Repeating a command resumes its checkpoint."""
import argparse
import contextlib
import gzip
import hashlib
import json
import math
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from model import DATA, ROOT, Space, load, require

LOCAL = ROOT / "tools/dps/scripts/gcsim-local.cjs"
# screen trials, beam width per cap, expansion rounds, finalists per cap, selection,
# independent validation (twice), 180 s without enemy drops
PRESETS = {"experiment": (60, 2, 3, 3, 400, 1000, 500),
           "overnight": (250, 6, 8, 8, 1500, 5000, 2000)}
ROLL_STEPS = {"experiment": (2,), "overnight": (4, 2, 1)}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def lock_output(file):
    if os.name == "nt":
        import msvcrt
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def serialize(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False)


def write(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",encoding="utf-8")
    tmp.replace(path)


class Paused(Exception):
    pass


class Campaign:
    def __init__(self, args, db, space):
        self.args, self.db, self.space = args, db, space
        self.start = time.monotonic()
        self.new_jobs = 0
        self.stop = False
        self.scores = {}
        self.screen, self.width, self.rounds, self.finalists, self.select, self.verify, self.long = PRESETS[args.preset]

    def run_job(self, candidate, phase, n, seconds=90, drops=None):
        drops = self.space.profile["drops"] if drops is None else drops
        config = self.space.render(candidate, n, seconds, drops)
        key = phase + "-" + digest(config.encode())
        cached = self.db.execute("SELECT summary FROM jobs WHERE id=?", (key,)).fetchone()
        if cached:
            return json.loads(cached[0])
        if (self.stop or self.new_jobs >= self.args.max_new_jobs
                or time.monotonic() - self.start >= self.args.hours * 3600):
            raise Paused
        with tempfile.TemporaryDirectory(prefix="attempt-", dir=self.args.out) as directory:
            path = Path(directory)
            config_file, output = path / "team.gcsim", path / "engine"
            config_file.write_bytes(config.encode())
            cmd = ["node", str(LOCAL), "--binary", str(self.args.binary), "--config", str(config_file),
                   "--out", str(output), "--timeout", str(self.args.timeout)]
            # Let a live iteration batch finish on SIGINT/SIGTERM; the parent checkpoints it.
            # The local runner enforces the child timeout even if the parent is killed.
            proc = subprocess.run(cmd, capture_output=True, text=True, start_new_session=True)
            if proc.returncode:
                log = output / "run.log"
                detail = log.read_text() if log.is_file() else proc.stderr
                (self.args.out / "failed.gcsim").write_text(config)
                raise ValueError(f"{phase} simulator failure (see failed.gcsim): {detail[-3000:]}")
            summary = load(output / "summary.json")
            require(summary["iterations"] == n and summary["durationSeconds"] == seconds
                    and summary["dpsCrossCheckPassed"] is True and summary["meanDps"] > 0
                    and math.isclose(sum(c["meanDps"] for c in summary["characters"]), summary["meanDps"],
                                     rel_tol=1e-6), f"{key}: invalid engine statistics")
            result = {"id": key, "phase": phase, "candidate": candidate, "gold": self.space.cost(candidate),
                      "iterations": n, "seconds": seconds, "drops": drops, "mean": summary["meanDps"],
                      "sd": summary["statistics"]["sd"], "median": summary["statistics"]["q2"],
                      "warnings": summary["warnings"], "version": summary["simulatorVersion"],
                      "energyWait": sum(c["failedActions"]["insufficient_energy"]["mean"]
                                        for c in summary["characters"]),
                      "staminaWait": sum(c["failedActions"]["insufficient_stamina"]["mean"]
                                         for c in summary["characters"])}
            raw = None
            if phase in ("verify-a", "verify-b", "sustain"):
                raw = gzip.compress((output / "result.json").read_bytes(), compresslevel=4, mtime=0)
            with self.db:
                self.db.execute("INSERT INTO jobs VALUES (?,?,?,?)", (key, serialize(result), config, raw))
        self.new_jobs += 1
        if self.new_jobs == 1 or self.new_jobs % 25 == 0:
            print(f'{phase}: {self.new_jobs} new jobs; {result["mean"]:.0f} DPS', flush=True)
        return result

    def shortlist(self, scores, size):
        # Upper bounds: cheaper builds remain eligible, including the winners at lower caps.
        ranked = sorted(scores, key=lambda c: (-scores[c]["mean"], self.space.cost(c), c))
        groups = {cap: [c for c in ranked if self.space.cost(c) <= cap][:size] for cap in self.space.caps}
        require(all(groups.values()), "No candidate within one or more caps")
        return groups

    def screen_all(self, candidates):
        for c in candidates:
            if c not in self.scores:
                self.scores[c] = self.run_job(c, "screen", self.screen)

    def export(self, c, label):
        a = self.run_job(c, "verify-a", self.verify)
        b = self.run_job(c, "verify-b", self.verify)
        sustain = self.run_job(c, "sustain", self.long, seconds=180, drops=0)
        out = self.args.out / label
        out.mkdir(exist_ok=True)
        for result in (a, b, sustain):
            config, raw = self.db.execute("SELECT config, raw FROM jobs WHERE id=?", (result["id"],)).fetchone()
            (out / (result["phase"] + ".json.gz")).write_bytes(raw)
            if result is a:
                (out / "best.gcsim").write_text(config)
        build = self.space.build(c)
        write(out / "build.json", build)
        record = {"gold": build["gold"], "rotation": build["rotation"], "build": label + "/build.json",
                  "config": label + "/best.gcsim", "mean": (a["mean"] + b["mean"]) / 2,
                  "mean95HalfWidth": 1.96 * math.sqrt((a["sd"]**2 + b["sd"]**2) / self.verify) / 2,
                  "replicates": [a, b], "sustain": sustain,
                  "passesWaitCheck": all(r["energyWait"] == 0 and r["staminaWait"] == 0 for r in (a,b,sustain))}
        return record

    def run(self):
        self.screen_all(self.space.investments())
        for step in range(self.rounds):
            count = len(self.scores)
            leaders = self.shortlist(self.scores, self.width)
            for c in sorted({c for group in leaders.values() for c in group}):
                self.screen_all(self.space.neighbors(c))
            print(f"round {step+1}: {len(self.scores)} screened builds", flush=True)
            if len(self.scores) == count:
                break
        for step in ROLL_STEPS[self.args.preset]:
            leaders = self.shortlist(self.scores, self.width)
            for c in sorted({c for group in leaders.values() for c in group}):
                self.screen_all(self.space.redistribute(c, step))
            print(f"roll transfers of {step}: {len(self.scores)} screened builds", flush=True)
        contenders = self.shortlist(self.scores, self.finalists)
        selection = {c: self.run_job(c, "select", self.select)
                     for c in sorted({self.space.base, *(c for group in contenders.values() for c in group)})}
        # Keep independent verification out of ranking. Include the matched baseline in selection.
        leaders = self.shortlist(selection, 1)
        baseline = self.export(self.space.base, "baseline")
        records = {cap: self.export(group[0], f"cap-{cap}") for cap, group in leaders.items()}
        for cap, r in records.items():
            r["gainVsBaselinePercent"] = 100 * (r["mean"] / baseline["mean"] - 1)
            # Reset one selected axis at a time, holding the rest of the winner fixed.
            winner = leaders[cap][0]
            controls = []
            for pos, index in enumerate(winner):
                if index == self.space.base[pos]:
                    continue
                control = winner[:pos] + (self.space.base[pos],) + winner[pos+1:]
                if self.space.cost(control) > cap:
                    continue
                axis = "rotation" if pos == 16 else "{}.{}".format(
                    self.space.team[pos // 4]["name"], ("cons", "weapon", "set", "artifacts")[pos % 4])
                result = self.run_job(control, "control", self.select)
                controls.append({"axis": axis, "original": self.space.axes[pos][0],
                                 "selected": self.space.axes[pos][index], "control": result,
                                 "deltaMean": r["mean"] - result["mean"]})
            r["controls"] = controls
        report = {"preset": self.args.preset, "team": [c["name"] for c in self.space.team],
                  "screenCount": len(self.scores), "selectionCount": len(selection),
                  "baseline": baseline, "caps": records,
                  "jobs": self.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
                  "iterations": sum(json.loads(row[0])["iterations"] for row in self.db.execute("SELECT summary FROM jobs")),
                  "selection": list(selection.values())}
        write(self.args.out / "report.json", report)
        print("Completed " + str(self.args.out / "report.json"), flush=True)


def identity(args, profile):
    code = [Path(__file__), Path(__file__).with_name("model.py"), LOCAL,
            LOCAL.parent / "lib/gcsim-remote.cjs", LOCAL.parent / "lib/gcsim-default-build.cjs"]
    catalog = [DATA / f"{key}.dm.json" for key in ("character", "weapon", "artifact")]
    return {"profile": profile, "profileSha256": digest(json.dumps(profile).encode()),
            "preset": args.preset, "settings": list(PRESETS[args.preset]),
            "binarySha256": digest(args.binary.read_bytes()),
            "inputs": {str(p.resolve().relative_to(ROOT)): digest(p.read_bytes()) for p in code + catalog}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--preset", choices=PRESETS, default="experiment")
    parser.add_argument("--caps", help="override profile budget ceilings, e.g. 3,4,5,6")
    parser.add_argument("--hours", type=float, default=math.inf, help="wall-time slice, checked between jobs")
    parser.add_argument("--max-new-jobs", type=int, default=sys.maxsize, help="slice by number of new simulations")
    parser.add_argument("--timeout", type=int, default=600, help="timeout for one simulation, seconds")
    args = parser.parse_args()
    require(args.hours > 0 and args.max_new_jobs >= 0 and args.timeout > 0, "Invalid run limits")
    args.binary = args.binary.resolve()
    require(args.binary.is_file() and os.access(args.binary, os.X_OK), "Provide an executable local gcsim")
    profile = load(args.profile)
    if args.caps:
        profile["caps"] = [int(c) for c in args.caps.split(",")]
    space = Space(profile)
    manifest = identity(args, profile)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / ".campaign.lock").open("a") as lock:
        try:
            lock_output(lock)
        except BlockingIOError:
            raise ValueError("Another campaign process owns this directory")
        manifest_file = args.out / "manifest.json"
        if manifest_file.exists():
            require(load(manifest_file) == manifest, "Inputs changed; use a new output directory")
        else:
            require(not any(f.name != ".campaign.lock" for f in args.out.iterdir()), "Expected empty output directory")
            write(manifest_file, manifest)
        with contextlib.closing(sqlite3.connect(args.out / "checkpoint.sqlite3")) as db:
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, summary TEXT NOT NULL, "
                       "config TEXT NOT NULL, raw BLOB)")
            task = Campaign(args, db, space)
            def stop(signum, frame):
                task.stop = True
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, stop)
            try:
                task.run()
            except Paused:
                print(f"Checkpoint saved ({args.out}); repeat the command to resume.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, sqlite3.Error) as error:
        sys.exit(str(error))
