"""Recheck the seven four-gold Yanfei / Nicole teams and a separate Chongyun example."""

import csv
import hashlib
import json
import zipfile
from pathlib import Path

from measure import ROOT, WORK, client, parallel, run, save, script_n, stable_seed

HERE = Path(__file__).resolve().parent
EVIDENCE = ROOT / "reports/live-120-2026-12-14"
FOUR = WORK / "four"


def splits():
    pack = HERE / "scripts.zip"
    if pack.is_file():
        with zipfile.ZipFile(pack) as z:
            if "snapshot.json" in z.namelist():
                items = json.loads(z.read("snapshot.json"))["special"]
                assert len(items) == 161
                for path, row in items.items():
                    code = script_n(z.read(path).decode("utf8"), 1)
                    assert hashlib.sha256(code.encode()).hexdigest() == row["脚本 SHA-256"]
                    yield row, code
                return
    scripts = {}
    for archive in ("reviewFour", "localFour"):
        with zipfile.ZipFile(EVIDENCE / "evidence" / (archive + ".zip")) as records:
            for item in map(json.loads, records.read("replay.jsonl").splitlines()):
                code = script_n(item["config"], 1)
                scripts[hashlib.sha256(code.encode()).hexdigest()] = code
    with (EVIDENCE / "four-results.csv").open(encoding="utf-8-sig") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 161
    for row in rows:
        yield row, scripts[row["脚本 SHA-256"]]


def trial(item):
    row, code = item
    key, plan = row["编号"], row["分配编号"]
    target = FOUR / (key + "-" + plan + ".gz")
    if target.exists():
        return
    seed = stable_seed("qixuan-v1-v3", "yanfei-four", key, plan)
    r = {"seed": seed, "n": 256, "digest": row["脚本 SHA-256"]}
    for v in ["v1", "v3"]:
        r[v] = run({"team": key}, v, code, r["n"], seed)
    save(target, r)


def chongyun(cons):
    target = WORK / f"chongyun-{cons}.gz"
    if target.exists():
        return
    text = (HERE / "chongyun.txt").read_text(encoding="utf8")
    script = text.replace("chongyun char lvl=90/90 cons=6", f"chongyun char lvl=90/90 cons={cons}")
    seed = stable_seed("qixuan-v1-v3", "chongyun", cons, "holdout")
    r = {"seed": seed, "n": 512, "script": script}
    for v in ["v1", "v3"]:
        x = client(v).run(script, 512, seed, "", True, per_member=True)
        del x["trace"]
        r[v] = x
    save(target, r)


if __name__ == "__main__":
    FOUR.mkdir(exist_ok=True)
    for c in (0, 6):
        chongyun(c)
    parallel(trial, list(splits()), 8)
