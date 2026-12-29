"""Replay locked 4-gold teams under the same four scenarios as the original benchmark."""
import argparse
import json
import runpy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BEFORE = HERE.parent / "anastasya-auto-4g-2026-12-27"
benchmark = runpy.run_path(str(BEFORE / "recheck.py"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    old = benchmark["profiles"]()
    cases = {"old_" + key: old[key] for key in ("default", "team", "repeat")}
    cases["hand32"] = old["steady32"]
    for name in json.loads((HERE / "search.json").read_text(encoding="utf-8")):
        cases[name] = benchmark["body"](HERE / f"{name}.gcsim")
    scenes = benchmark["CASES"]
    report = dict(first_seed=benchmark["SEED"], seconds_n=scenes, results={})
    with ThreadPoolExecutor(args.workers) as pool:
        for name, script in cases.items():
            jobs = {key: pool.submit(benchmark["measure"], args.binary, script, key) for key in scenes}
            result = {key: job.result() for key, job in jobs.items()}
            print(name, *(round(result[key]["mean"]) for key in scenes), flush=True)
            report["results"][name] = result
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
