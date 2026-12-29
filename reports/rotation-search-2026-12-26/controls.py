"""Match the number of tested builds per seed, then cross gear and rotations."""
import argparse
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from compare import SCREEN, SELECT, TEAM, VERIFY, digest, load, policy_search, require, write
from live.bench import Bench, stable_seed
from reactions import automatic, parse_goals, passes

CAP = 700
TAGS = ("before", "after")
GOALS = parse_goals(automatic(TEAM.split(",")), TEAM.split(","))


def choose(path, seed, worker, count):
    """The one-gold team has just one investment, so the top two enter selection."""
    with closing(sqlite3.connect(path / "checkpoint.sqlite3")) as db:
        rows = db.execute("SELECT config,summary FROM jobs WHERE id LIKE 'screen-%' "
                          "ORDER BY rowid LIMIT ?", (2 * count,)).fetchall()
        cache = dict(db.execute("SELECT config,summary FROM jobs WHERE id LIKE 'range-select-%'"))
    require(len(rows) == 2 * count and count >= 3, "Short screening run")
    candidates = []
    for offset in range(0, len(rows), 2):
        pair = rows[offset:offset+2]
        a, b = (cfg.split("\n", 2)[2] for cfg, _ in pair)
        scores = [json.loads(s) for _, s in pair]
        require(a == b and [s["seconds"] for s in scores] == [90, 180] and
                all(s["iterations"] == SCREEN and s["seed"] == stable_seed(
                    "policy", seed, "screen", s["seconds"]) for s in scores), "Unpaired scenarios")
        candidates.append((sum(s["mean"] for s in scores), offset // 2 + 1, pair))
    candidates.sort(reverse=True)
    require(candidates[1][0] > candidates[2][0], "Screening cutoff tie")
    selected = []
    for _, index, pair in candidates[:2]:
        means = []
        for cfg, summary in pair:
            seconds = json.loads(summary)["seconds"]
            cfg = cfg.replace(f"iteration={SCREEN} ", f"iteration={SELECT} ", 1)
            trial_seed = stable_seed("policy", seed, "range-select", seconds)
            row = (json.loads(cache[cfg]) if cfg in cache else
                   policy_search.bench_trial(worker, cfg, seconds, SELECT, trial_seed))
            require(row["iterations"] == SELECT and row["seed"] == trial_seed, "Selection mismatch")
            means.append(row["mean"])
        selected.append((sum(means) / 2, index, [cfg for cfg, _ in pair]))
    score, index, configs = max(selected)
    return dict(index=index, score=score, finalists=[i for _, i, _ in selected]), configs


def cross(args, builds, gear, rotation):
    configs = []
    for cfg, other in zip(builds[gear], builds[rotation]):
        head, marker, _ = cfg.partition("while 1 {")
        start, _, tail = other.partition(marker)
        require(tail and head.splitlines()[:2] == start.splitlines()[:2] and
                head.endswith("active raidenshogun;\n") and start.endswith("active raidenshogun;\n"),
                "Different combat settings")
        configs.append(head.replace(f"iteration={SCREEN} ", f"iteration={VERIFY} ", 1) + marker + tail)
    rows = [policy_search.simulate(args.binary, args.out, cfg, seconds, VERIFY, 300, GOALS)
            for cfg, seconds in zip(configs, (90, 180))]
    checks = [r["reactions"] for r in rows]
    return dict(gear=gear, rotation=rotation, dps=[r["mean"] for r in rows],
                mean=sum(r["mean"] for r in rows) / 2, passed=all(passes(c, .8) for c in checks),
                rates=[c["checks"][0]["rate"] for c in checks],
                passFractions=[c["passFraction"] for c in checks],
                scripts=[digest(cfg.encode()) for cfg in configs])


def sustain(out, worker, first):
    """Count actual casts on a fresh long-fight stream for the first pair of winners."""
    n = 1000
    seed = stable_seed("sustain", first["seed"], 180)
    data = dict(iterations=n, seconds=180, seed=seed, team=TEAM.split(","))
    for tag in TAGS:
        path = out / f"{tag}-{first['seed']}" / "reactions/gold-1/original-180.gcsim"
        config = path.read_bytes()
        require(digest(config) == first[tag]["scripts"][1], "Mismatched long-fight input")
        record = worker.run(config.decode(), n, seed, "")
        data[tag] = dict(bursts=[m["bursts"] / n for m in record["members"]],
                         memberDps=[m["damage"] / (n * 180) for m in record["members"]],
                         waitSeconds={k: frames / (60 * n) for k, frames in record["wait"].items()})
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("binary", "bench", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    source = load(args.out / "measurements.json")
    require(source["team"] == TEAM and source["screen"] == SCREEN and
            source["select"] == SELECT and source["verify"] == VERIFY,
            "Incompatible search inputs")
    for name in ("binary", "bench"):
        require(source[name] == digest(getattr(args, name).read_bytes()), "Mismatched engine")
    data = dict(maxCandidates=CAP, select=SELECT, verify=VERIFY, goals=GOALS, comparisons=[])
    with closing(Bench(args.bench)) as worker, ThreadPoolExecutor(2) as pool:
        data["sustain"] = sustain(args.out, worker, source["comparisons"][0])
        for item in source["comparisons"]:
            seed = item["seed"]
            # Deduplication can exhaust a weapon shortlist before the nominal
            # cap. Never pad one side with duplicate or unmeasured builds.
            count = min(CAP, *(item[tag]["screenJobs"] // 2 for tag in TAGS))
            winners, builds = {}, {}
            for tag in TAGS:
                winners[tag], builds[tag] = choose(args.out / f"{tag}-{seed}", seed, worker, count)
            jobs = [pool.submit(cross, args, builds, gear, rotation) for gear in TAGS for rotation in TAGS]
            tests = [job.result() for job in jobs]
            print(seed, [round(t["mean"]) for t in tests], flush=True)
            data["comparisons"].append(dict(seed=seed, candidates=count, winners=winners, tests=tests))
            write(args.out / "controls.json", data)


if __name__ == "__main__":
    main()
