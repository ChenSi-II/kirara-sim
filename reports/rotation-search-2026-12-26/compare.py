"""Compare one-gold Raiden searches and replay an identical screening workload."""
import argparse
import contextlib
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAMPAIGN = ROOT / "tools/dps/campaign"
sys.path.insert(0, str(CAMPAIGN))

import policy_search
from live.bench import Bench
from model import load, require
from run import digest, write

BASE = "df42eb44db3ebc8f0092af8a60d42d81566dcf50"
TEAM = "raidenshogun,xingqiu,bennett,xiangling"
SEEDS = range(96421, 96429)
SCREEN, SELECT, VERIFY = 12, 192, 1200
ROUNDS, WIDTH, LIMIT = 4, 3, 96


def previous(name):
    return subprocess.check_output(["git", "show", f"{BASE}:tools/dps/campaign/{name}"], cwd=ROOT)


def before(directory):
    # Share the current measurement path, including the same random-number
    # streams. Only the candidate generators come from the older revision.
    for filename in ("gold_range.py", "action_blocks.py", "rotation_search.py",
                     "team_inputs.py", "reaction_search.py", "profiles/flins.json", "profiles/zibai.json"):
        path = directory / filename
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(previous(filename))
    return shutil.copyfile(CAMPAIGN / "policy_search.py", directory / "policy_search.py")


def search(args, program, tag, seed):
    out = args.out / f"{tag}-{seed}"
    command = [sys.executable, "-B", program, "--team", TEAM, "--gold-range", "1,1",
               "--binary", args.binary, "--bench", args.bench, "--out", out,
               "--workers", str(args.workers), "--investment-limit", str(LIMIT), "--rounds", str(ROUNDS),
               "--width", str(WIDTH), "--screen", str(SCREEN), "--select", str(SELECT),
               "--verify", str(VERIFY), "--seed", str(seed), "--reaction-trials", "0"]
    subprocess.run(command, check=True, env=dict(os.environ, PYTHONPATH=str(CAMPAIGN)),
                   stdout=subprocess.DEVNULL, cwd=ROOT)
    report = load(out / "report.json")
    tier = report["exactGold"]["1"]
    require(report["complete"] and tier["status"] == "verified" and
            tier["iterationsPerScenario"] == VERIFY, "Incomplete or shortened campaign")
    plan, = tier["plans"]
    review = report["reactionReview"]["1"]["original"]
    require(plan["gold"] == 1 and plan["passesReactions"] == review["passes"] and
            plan["means"] == [s["mean"] for s in review["scenarios"]], "Review differs from winner")
    with contextlib.closing(sqlite3.connect(out / "checkpoint.sqlite3")) as db:
        jobs = db.execute("SELECT COUNT(*) FROM jobs WHERE id LIKE 'screen-%'").fetchone()[0]
        for stage, n in (("screen", SCREEN), ("range-select", SELECT), ("range-verify", VERIFY)):
            counts = {json.loads(row[0])["iterations"] for row in db.execute(
                "SELECT summary FROM jobs WHERE id LIKE ?", (stage + "-%",))}
            require(counts == {n}, f"Unexpected sample count for {stage}")
    print(tag, seed, jobs, round(plan["mean"]), review["passes"], flush=True)
    return dict(screenJobs=jobs, invalidJobs=report["invalidActionBatches"], rotation=plan["rotation"],
                dps=plan["means"], mean=plan["mean"], se=plan["meanSE"], passed=review["passes"],
                rates=review["rates"], passFractions=[x["reactions"]["passFraction"] for x in review["scenarios"]],
                warnings=[x["warnings"] for x in review["scenarios"]],
                scripts=[digest((out / f).read_bytes()) for f in review["scripts"]])


def replay(args, runner, persistent, rows):
    def render(index, n, seconds, drops):
        cfg = rows[2 * index + int(seconds == 180)][2]
        require(f"iteration={n} duration={seconds} " in cfg and f"particle_drop_count={drops};" in cfg,
                "Unpaired replay workload")
        return cfg

    with contextlib.ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=args.out)))
        db = stack.enter_context(contextlib.closing(sqlite3.connect(out / "checkpoint.sqlite3")))
        db.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, summary TEXT, config TEXT, raw BLOB)")
        options = {}
        if persistent:
            options["benches"] = [stack.enter_context(contextlib.closing(Bench(args.bench)))
                                  for _ in range(args.workers)]
        pool = stack.enter_context(ThreadPoolExecutor(args.workers))
        job = argparse.Namespace(**vars(args), seed=SEEDS[0], hours=1, timeout=300,
                                 max_new_jobs=len(rows), gold_range="1,1")
        job.out = out
        task = runner.Search(None, job, db, pool, **options)
        start = time.perf_counter()
        results = task.measure(range(len(rows) // 2), "screen", SCREEN, render)
        elapsed = time.perf_counter() - start
        measured = db.execute("SELECT id,summary,config FROM jobs ORDER BY rowid").fetchall()
        require(len(results) * 2 == len(measured) == len(rows), "Missing trials")
        for (a, b, c), (d, e, f) in zip(rows, measured):
            require((a, c) == (d, f), "Replay inputs differ")
            if persistent:
                require(json.loads(b) == json.loads(e), "Seeded replay differs")
        return elapsed


def timing(args, tmp):
    # Use the original scheduler and per-row commits for the timing baseline.
    path = tmp / "previous_runner.py"
    path.write_bytes(previous("policy_search.py"))
    spec = importlib.util.spec_from_file_location("previous_runner", path)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    source = args.out / f"after-{SEEDS[0]}" / "checkpoint.sqlite3"
    with contextlib.closing(sqlite3.connect(source)) as db:
        rows = db.execute("SELECT id,summary,config FROM jobs WHERE id LIKE 'screen-%' ORDER BY rowid LIMIT 420").fetchall()
    require(len(rows) == 420, "Expected 210 pairs")
    modes = ["original", "batched", "persistent"]
    durations = {k: [] for k in modes}
    for i in range(3):
        for mode in modes[i:] + modes[:i]:
            duration = replay(args, old if mode == "original" else policy_search, mode == "persistent", rows)
            print(mode, round(duration, 3), flush=True)
            durations[mode].append(duration)
    return dict(jobs=len(rows), inputDigest=digest("".join(row[0] for row in rows).encode()), seconds=durations)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("binary", "bench", "out"):
        parser.add_argument("--" + name, required=True, type=lambda s: Path(s).resolve())
    parser.add_argument("--workers", type=int, default=7)
    parser.add_argument("--time", action="store_true", help="also time three cold replays per mode")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    data = dict(base=BASE, workers=args.workers, team=TEAM, screen=SCREEN, select=SELECT, verify=VERIFY,
                gold=1, rounds=ROUNDS, width=WIDTH, investmentLimit=LIMIT, reactionTrials=0,
                binary=digest(args.binary.read_bytes()), bench=digest(args.bench.read_bytes()), comparisons=[])
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        programs = [("before", before(Path(tmp))), ("after", CAMPAIGN / "policy_search.py")]
        for seed in SEEDS:
            record = {tag: search(args, path, tag, seed) for tag, path in programs}
            data["comparisons"].append(dict(seed=seed, **record))
            write(args.out / "measurements.json", data)
            programs.reverse()
        if args.time:
            data["timing"] = timing(args, Path(tmp))
            write(args.out / "measurements.json", data)


if __name__ == "__main__":
    main()
