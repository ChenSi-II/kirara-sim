"""Reproduce the four test conditions using cmd/dpsbench and Python 3.10+."""
import argparse
import json
import math
import re
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 276515800
DROP = "energy every interval=360,361 amount=1;\n"
# duration, enemy particles, swap delay, independent trials
CASES = {
    "standard": (120, True, 12, 1024),
    "no_drops": (120, False, 12, 512),
    "long_no_drops": (180, False, 12, 512),
    "slower_swap": (120, True, 18, 256),
}


def measure(binary, filename, scenario):
    duration, drops, delay, n = CASES[scenario]
    config = (HERE / filename).read_text(encoding="utf-8")
    assert config.count(DROP) == 1 and "duration=120 swap_delay=12" in config
    config = config.replace("duration=120 swap_delay=12", f"duration={duration} swap_delay={delay}")
    if not drops:
        config = config.replace(DROP, "")
    req = {"config": config, "seed": SEED, "n": n, "detail": True}
    response = subprocess.run([binary], input=json.dumps(req) + "\n", text=True,
                              encoding="utf-8", stdout=subprocess.PIPE, check=True)
    z = json.loads(response.stdout)
    if "error" in z:
        raise RuntimeError(f"{filename} {scenario} {z['error']}")
    assert z["n"] == n == len(z["values"])
    assert math.isclose(statistics.mean(z["values"]), z["mean"])
    assert math.isclose(statistics.stdev(z["values"]), z["sd"])
    assert math.isclose(sum(m["damage"] for m in z["members"]) / (n * duration), z["mean"])
    assert z["trace"]["particleCount"] == n * (19 if drops else 0)
    names = re.findall(r"(?m)^(\w+) char ", config)
    assert len(set(names)) == len(z["members"]) == 4
    assert all(m["damage"] > 0 for m in z["members"])
    percentiles = statistics.quantiles(z["values"], n=100, method="inclusive")
    return {
        "mean": round(z["mean"], 2),
        "sd": round(z["sd"], 2),
        "ci95_half_width": round(1.96 * z["sd"] / math.sqrt(n), 2),
        "p05": round(percentiles[4]), "p95": round(percentiles[94]),
        "dps": {k: round(m["damage"] / (n * duration), 2) for k, m in zip(names, z["members"])},
        "bursts": {k: round(m["bursts"] / n, 4) for k, m in zip(names, z["members"])},
        "wait_seconds": {k: round(frames / (n * 60), 4) for k, frames in z["wait"].items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to the built dpsbench executable")
    parser.add_argument("profiles", nargs="*", help="Optional names without .gcsim")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path, help="Write results to a JSON file")
    args = parser.parse_args()
    files = {p.stem: p.name for p in sorted(HERE.glob("*.gcsim"))}
    chosen = args.profiles or list(files)
    if set(chosen) - files.keys():
        parser.error("Unknown profile")
    report = {"first_seed": SEED,
              "cases": {k: {"seconds": t, "drops": d, "swap_delay": s, "n": n}
                        for k, (t, d, s, n) in CASES.items()}}
    report["profiles"] = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = {key: {c: pool.submit(measure, args.binary.resolve(), files[key], c) for c in CASES}
                for key in chosen}
        for key, cases in jobs.items():
            values = {c: job.result() for c, job in cases.items()}
            print(key, *(round(v["mean"]) for v in values.values()), flush=True)
            report["profiles"][key] = values
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
