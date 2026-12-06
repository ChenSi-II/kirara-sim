#!/usr/bin/env python3
"""Measure single-target VV uptime and the resistance modifiers actually used by each hit."""
import argparse
import gzip
import hashlib
import json
import re
import shutil
import statistics
import subprocess
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ELEMENTS = ("electro", "hydro")
KEYS = {"vv" + element: element for element in ELEMENTS}


def merge(spans, frames):
    result = []
    for start, end in sorted(spans):
        end = min(end, frames)
        if start >= end:
            continue
        if result and start <= result[-1][1]:
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result


def length(spans):
    return sum(end - start for start, end in spans)


def analyze(sample, frames):
    if len(sample["target_details"]) != 1:
        raise ValueError("Single-target traces required")
    chars = [c["name"] for c in sample["character_details"]]
    spans = defaultdict(list)
    all_damage = 0
    # [hit count, covered hits, damage, damage with VV]
    buckets = defaultdict(lambda: [0, 0, 0., 0.])
    first = {}
    unresolved = []
    procs = set()
    for e in sample["logs"]:
        p, f = e["logs"], e["frame"]
        if f > frames:
            raise ValueError("Trace longer than requested duration")
        if e["event"] == "artifact" and e["msg"].startswith("vv 4pc proc:"):
            if p["target"] != 1 or chars[e["char_index"]] != "sucrose":
                raise ValueError("Expected Sucrose as VV holder against target 1")
            procs.add((p["reaction"], f))
        if e["event"] == "status" and p.get("key") in KEYS:
            element = KEYS[p["key"]]
            if e["msg"] in ("enemy mod added", "enemy mod refreshed"):
                if p["expiry"] != f + 600:
                    raise ValueError("Unexpected base VV duration")
                spans[element].append((f, p["expiry"]))
                first.setdefault(element, f)
            elif e["msg"] == "mod extended":
                spans[element].append((f, p["expiry"]))
        if e["event"] != "damage" or p["damage"] <= 0:
            continue
        if p["target"] != 1:
            raise ValueError("Unexpected target")
        dmg, ele = p["damage"], p["ele"]
        all_damage += dmg
        if ele not in ELEMENTS:
            continue
        mods = p.get("resist_mods") or []
        covered = "vv" + ele in mods[::2]
        # The optional fixed-hit counterfactual below assumes exactly 10% base
        # resistance and no other modifiers on the two elements.
        if (sample["target_details"][0]["resist"][ele] != .1
                or any(key != "vv"+ele for key in mods[::2])
                or (covered and "amount: -0.4" not in mods[1])):
            raise ValueError("Resistance assumptions differ; disable the fixed-hit calculation")
        unresolved.append((ele, f, covered))
        for key in ("element/"+ele, "character/"+chars[e["char_index"]]+"/"+ele, "source/"+p["abil"]+"/"+ele):
            row = buckets[key]
            row[0] += 1
            row[1] += int(covered)
            row[2] += dmg
            row[3] += dmg if covered else 0
    intervals = {el: merge(spans[el], frames) for el in ELEMENTS}
    times = {el: length(r) for el, r in intervals.items()}
    both = times["electro"] + times["hydro"] - length(merge(intervals["electro"] + intervals["hydro"], frames))
    # The attack log knows which modifier applied even when a refresh and a hit
    # share a frame. Any disagreement outside a transition frame signals a data error.
    edge_hits = 0
    for el, f, covered in unresolved:
        if covered != any(a <= f < b for a, b in intervals[el]):
            if ("vv" + el, f) not in procs and f != frames:
                raise ValueError(f"Unexplained damage/uptime mismatch at {f} ({el})")
            edge_hits += 1
    return {"seed": sample["seed"], "frames": frames, "intervals": intervals, "first": first,
            "coveredFrames": {**times, "both": both}, "damage": dict(buckets),
            "totalDamage": all_damage, "sameFrameExceptions": edge_hits}


def describe(values):
    return {"mean": statistics.mean(values), "sd": statistics.stdev(values) if len(values)>1 else 0,
            "min": min(values), "max": max(values)}


def summarize(runs):
    frames = runs[0]["frames"]
    total_seconds = len(runs) * frames / 60
    totals = defaultdict(lambda: [0, 0, 0., 0.])
    for run in runs:
        for key, row in run["damage"].items():
            for i, val in enumerate(row):
                totals[key][i] += val
    damage = {}
    for key, (hits, covered, value, covered_value) in totals.items():
        damage[key] = {"hitFraction": covered/hits, "actualDamageFraction": covered_value/value,
                       "hits": hits, "coveredHits": covered, "dps": value/total_seconds,
                       "fixedHitPerfectCoverageGainDps": (value-covered_value)*(1.15/.9-1)/total_seconds}
    return {"runs": len(runs), "seconds": frames/60, "meanDps": sum(r["totalDamage"] for r in runs)/total_seconds,
            "timeFraction": {k: describe([r["coveredFrames"][k]/frames for r in runs]) for k in (*ELEMENTS, "both")},
            "firstProcSeconds": {el: describe([r["first"][el]/60 for r in runs if el in r["first"]])
                                 for el in ELEMENTS if any(el in r["first"] for r in runs)},
            "runsWithProc": {el: sum(el in r["first"] for r in runs) for el in ELEMENTS},
            "sameFrameExceptions": sum(r["sameFrameExceptions"] for r in runs), "damage": damage}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--samples", type=int, default=128)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if min(args.samples, args.workers) < 1:
        parser.error("Need at least one sample and worker")
    cfg = args.config.read_text()
    duration = re.search(r"^options\s+[^;]*?\bduration=(\d+)\b", cfg, re.M)
    if not duration:
        parser.error("Provide a fixed duration in seconds")
    frames = int(duration[1]) * 60
    args.out.mkdir(parents=True, exist_ok=False)
    def collect(i):
        with tempfile.TemporaryDirectory() as path:
            log = Path(path)/"sample.json"
            subprocess.run([str(args.binary.resolve()), "-nr", "-c", str(args.config),
                            "-sample", str(log)], capture_output=True, check=True)
            with log.open() as fp:
                trace = json.load(fp)
            if trace["config"].rstrip("\n") != cfg.rstrip("\n"):
                raise ValueError("The engine returned a different config")
            if i == 0:
                with log.open("rb") as src, gzip.open(args.out/"sample.json.gz", "wb") as dst:
                    shutil.copyfileobj(src, dst)
            return analyze(trace, frames)
    with ThreadPoolExecutor(args.workers) as pool:
        runs = list(pool.map(collect, range(args.samples)))
    if len({r["seed"] for r in runs}) != len(runs):
        raise ValueError("Duplicate sample seed")
    (args.out/"config.gcsim").write_text(cfg)
    with gzip.open(args.out/"runs.jsonl.gz", "wt") as fp:
        for run in runs:
            fp.write(json.dumps(run, separators=(",", ":"))+"\n")
    summary = summarize(runs)
    summary["configSha256"] = hashlib.sha256(cfg.encode()).hexdigest()
    summary["binarySha256"] = hashlib.sha256(args.binary.read_bytes()).hexdigest()
    (args.out/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(args.out, {el: round(stats["mean"]*100, 2) for el, stats in summary["timeFraction"].items()})


if __name__ == "__main__":
    main()
