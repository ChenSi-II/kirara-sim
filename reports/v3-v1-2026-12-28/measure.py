"""Run each archived script twice with identical seeds and the same simulator core."""

import argparse
import concurrent.futures
import gzip
import hashlib
import json
import re
import sys
import threading
import time

from build import ROOT, WORK

sys.path.insert(0, str(ROOT))
from tools.dps.campaign.live.bench import Bench, stable_seed
from tools.dps.campaign.live.roster import BY_KEY

INPUT = WORK / "inputs"
LOCAL = threading.local()
WORKERS = []
RESULTS = WORK / "pairs"


def client(v):
    if not hasattr(LOCAL, "bins"):
        LOCAL.bins = {}
    if v not in LOCAL.bins:
        b = Bench(WORK / (v + ".exe"))
        LOCAL.bins[v] = b
        WORKERS.append(b)
    return LOCAL.bins[v]


def script_n(text, n):
    assert text.startswith("options iteration=")
    return re.sub(r"^options iteration=\d+", f"options iteration={n}", text, count=1)


def run(d, v, script, n, seed, detail=True):
    config = script_n(script, n)
    raw = client(v).run(config, n, seed, BY_KEY[d["team"]].goal, detail, per_member=detail)
    if not detail:
        return raw["mean"]
    assert len(raw["values"]) == n and len(raw["members"]) == 4
    for m in raw["members"]:
        assert len(m["dpsValues"]) == n
        m.pop("fieldValues", None)
    raw["hutao"] = raw["trace"].get("hutao")
    del raw["trace"]
    return raw


def save(file, record):
    temp = file.with_suffix(".tmp")
    data = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    temp.write_bytes(gzip.compress(data, compresslevel=2, mtime=0))
    temp.replace(file)


def read(file):
    return json.loads(gzip.decompress(file.read_bytes()))


def trial(file):
    d = json.loads(file.read_bytes())
    dest = RESULTS / (file.stem + ".gz")
    if dest.exists():
        return
    key, g = d["team"], d["gold"]
    n = 256 if d["members"][0]["name"] == "hutao" or g == 4 else 128
    seed = stable_seed("qixuan-v1-v3", key, g, "holdout")
    script = d["script"]
    row = {
        "team": key,
        "gold": g,
        "seed": seed,
        "n": n,
        "source": d["phase"],
        "digest": hashlib.sha256(script.encode()).hexdigest(),
    }
    for v in ("v1", "v3"):
        row[v] = run(d, v, script, n, seed)
    save(dest, row)


def parallel(fn, files, workers):
    tic = time.monotonic()
    failures = []
    try:
        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            todo = {pool.submit(fn, file): file for file in files}
            for i, task in enumerate(concurrent.futures.as_completed(todo), 1):
                exc = task.exception()
                if exc is not None:
                    if len(failures) < 10:
                        print("error", todo[task], str(exc)[:230], flush=True)
                        if not failures:
                            import traceback

                            traceback.print_exception(exc)
                    failures.append(getattr(todo[task], "stem", str(todo[task])[:80]))
                if i % 50 == 0 or i == len(files):
                    print(
                        i,
                        "/",
                        len(files),
                        "elapsed",
                        round(time.monotonic() - tic, 1),
                        "errors",
                        len(failures),
                        flush=True,
                    )
    finally:
        for b in WORKERS:
            b.close()
    if failures:
        raise RuntimeError(f"{len(failures)} failed: {failures[:20]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=10)
    args = ap.parse_args()
    RESULTS.mkdir(exist_ok=True)

    def order(p):
        key, g = p.stem.split("-")
        return (int(g) != 4, BY_KEY[key].names[0] != "hutao", int(g), key)

    files = sorted(INPUT.glob("*.json"), key=order)
    assert len(files) == 2037
    parallel(trial, files, args.workers)
