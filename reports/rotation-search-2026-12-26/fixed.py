"""Compare only the rotation proposals before the first weapon change."""
import argparse
import math
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from compare import SCREEN, SELECT, TEAM, VERIFY, digest, load, policy_search, require, write
from controls import GOALS, TAGS, choose
from live.bench import Bench
from reaction_search import assess

LIMITS = (24, 48)


def verify(args, pair):
    configs = [cfg.replace(f"iteration={SCREEN} ", f"iteration={VERIFY} ", 1) for cfg in pair]
    rows = [policy_search.simulate(args.binary, args.out, cfg, seconds, VERIFY, 300, GOALS)
            for cfg, seconds in zip(configs, (90, 180))]
    data = assess(rows, .8)
    require(math.isfinite(data["meanSE"]), "Invalid standard error")
    return dict(mean=data["meanDps"], se=data["meanSE"], dps=[r["mean"] for r in rows],
                passed=data["passes"], rates=data["rates"],
                passFractions=[r["reactions"]["passFraction"] for r in rows],
                scripts=[digest(cfg.encode()) for cfg in configs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("binary", "bench", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    source = load(args.out / "measurements.json")
    require(source["team"] == TEAM and source["screen"] == SCREEN and
            source["select"] == SELECT and source["verify"] == VERIFY, "Different search settings")
    for name in ("binary", "bench"):
        require(source[name] == digest(getattr(args, name).read_bytes()), "Mismatched engine")
    data = dict(team=TEAM, limits=LIMITS, screen=SCREEN, select=SELECT, verify=VERIFY, comparisons=[])
    baseline = None
    with closing(Bench(args.bench)) as worker, ThreadPoolExecutor(2) as pool:
        for item in source["comparisons"]:
            seed = item["seed"]
            picks = {}
            for tag in TAGS:
                path = args.out / f"{tag}-{seed}"
                with closing(sqlite3.connect(path / "checkpoint.sqlite3")) as db:
                    configs = [c for c, in db.execute("SELECT config FROM jobs WHERE id LIKE 'screen-%' "
                                                       "ORDER BY rowid LIMIT ?", (2 * (1 + max(LIMITS)),))]
                baseline = baseline or tuple(configs[:2])
                require(tuple(configs[:2]) == baseline and len(set(configs)) == 2 * (1 + max(LIMITS)),
                        "Different opening or repeated script")
                require(all(c.partition("while 1 {")[0] == baseline[i % 2].partition("while 1 {")[0]
                            for i, c in enumerate(configs)), "Gear changed in fixed-gear trials")
                for limit in LIMITS:
                    winner, pair = choose(path, seed, worker, limit + 1)
                    picks[f"{tag}-{limit}"] = (winner, tuple(pair))
            # Lock both shortlists first. Identical winners within one seed share validation.
            pairs = dict.fromkeys([baseline, *(pair for _, pair in picks.values())])
            jobs = {pair: pool.submit(verify, args, pair) for pair in pairs}
            result = {name: dict(**winner, **jobs[pair].result()) for name, (winner, pair) in picks.items()}
            data["comparisons"].append(dict(seed=seed, baseline=jobs[baseline].result(), **result))
            print(seed, {k: round(v["mean"]) for k, v in result.items()}, flush=True)
            write(args.out / "fixed.json", data)


if __name__ == "__main__":
    main()
