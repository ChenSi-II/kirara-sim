"""Save the published V1 scripts referenced by the C1 board, plus isolated supplemental teams."""

import concurrent.futures
import gzip
import hashlib
import json
import sys
import threading
import time
import zipfile
from collections import Counter
from pathlib import Path

import requests
from build import ROOT, WORK

sys.path.insert(0, str(ROOT))
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.rotations import label
from tools.dps.campaign.live.rules import render, validate

URL = "https://caomao.wiki/assets/kirara-120-c1-"
CACHED = ROOT / ".gcsim-runs/live-20261214"
FROZEN = ROOT / "reports/live-120-2026-12-14/evidence/stage3Archive.zip"
SESS = threading.local()
INPUT = WORK / "inputs"
ARCHIVE = Path(__file__).resolve().with_name("scripts.zip")


def get(name):
    if not hasattr(SESS, "http"):
        SESS.http = requests.Session()
    for attempt in range(4):
        try:
            r = SESS.http.get(URL + name + ".js", timeout=15)
            r.raise_for_status()
            return r.json()[0]
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def save(d):
    file = INPUT / (d["team"] + "-" + str(d["gold"]) + ".json")
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf8")
    tmp.replace(file)


def matched(d, team, p):
    return (
        d["team"] == team["id"]
        and d["gold"] == p[0]
        and d["phase"] == p[5]
        and hashlib.sha256(d["script"].split("\n", 1)[1].encode()).hexdigest()[:16] == p[12]
        and d["at"] == p[8]
        and abs(d["mean"] - p[1]) < 0.002
        and d["duration"] == 120
        and [m["name"] for m in d["members"]] == team["names"]
    )


def fetch(pair):
    t, p = pair
    k = t["id"]
    d = get(k + "-" + str(p[0]))
    if not matched(d, t, p):
        raise ValueError((k, p[0], p[5], d["phase"], p[8], d["at"]))
    save(d)


def restore(archive, directory):
    """Recreate the minimal benchmark inputs without consulting a changing live board."""
    directory.mkdir(exist_ok=True, parents=True)
    dest = directory / "inputs"
    dest.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        snapshot = json.loads(z.read("snapshot.json"))
        meta = snapshot["index"]
        assert meta["meta"]["version"] == "7.3.50" and meta["rev"] == 1797256925479
        teams = {t["id"]: t for t in meta["teams"]}
        assert len(snapshot["points"]) == 2037
        for path, d in snapshot["points"].items():
            k, g = d["team"], d["gold"]
            team = teams[k]
            assert team["min"] <= g <= team["max"] and isinstance(g, int)
            d["script"] = z.read(path).decode("utf8")
            assert hashlib.sha256(d["script"].encode()).hexdigest() == d.pop("sha256")
            if team["points"]:
                assert matched(d, team, next(p for p in team["points"] if p[0] == g))
            else:
                assert d["phase"] == -1 and team["names"][0] == "xiao"
            target = dest / f"{k}-{g}.json"
            if target.exists():
                assert json.loads(target.read_bytes())["script"] == d["script"]
            else:
                target.write_bytes(json.dumps(d, ensure_ascii=False).encode())
    index = directory / "index.js"
    if index.exists():
        assert json.loads(index.read_bytes()) == [meta]
    else:
        index.write_bytes(json.dumps([meta]).encode())
    print("offline scripts", len(snapshot["points"]))


def main():
    if ARCHIVE.exists():
        restore(ARCHIVE, WORK)
        return
    INPUT.mkdir(exist_ok=True, parents=True)
    index = WORK / "index.js"
    if not index.exists():
        index.write_text(json.dumps([get("index")]), encoding="utf8")
    meta = json.loads(index.read_bytes())[0]
    assert meta["meta"]["version"] == "7.3.50" and meta["rev"] == 1797256925479
    z = zipfile.ZipFile(FROZEN) if FROZEN.exists() else None
    remote = []
    counts = Counter()
    for team in meta["teams"]:
        k = team["id"]
        t = BY_KEY[k]
        assert team["names"] == list(t.names)
        if not team["points"]:
            assert t.names[0] == "xiao"
            catalog = read_catalog()
            pool = Pool(t, catalog)
            for g in range(team["min"], team["max"] + 1):
                plan = pool.seed(g)
                validate(plan, t, catalog, g)
                save(
                    {
                        "team": k,
                        "gold": g,
                        "phase": -1,
                        "duration": 120,
                        "rotation": label(t, plan),
                        "members": [dict(m._asdict(), name=name) for m, name in zip(plan.members, t.names)],
                        "script": render(plan, t, 120, 128),
                    }
                )
                counts["extra"] += 1
        for p in team["points"]:
            g, ph = p[0], p[5]
            name = f"details/{k}/{g:02}.json"
            path = CACHED / ("part2A" if ph == 2 else "c1axis1") / "results" / k / f"{g:02}-{ph}.json.gz"
            cache = INPUT / f"{k}-{g}.json"
            d = None
            if cache.exists():
                d = json.loads(cache.read_bytes())
            elif path.exists():
                d = json.loads(gzip.decompress(path.read_bytes()))["detail"]
            elif z and name in z.namelist():
                d = json.loads(z.read(name))
            if d and matched(d, team, p):
                save(d)
                counts["cached"] += 1
            else:
                remote.append((team, p))
    if z:
        z.close()
    remote.sort(key=lambda a: (a[0]["names"][0] != "hutao", a[1][0] != 4, a[1][0]))
    print(counts, "public scripts to read", len(remote), flush=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = [pool.submit(fetch, p) for p in remote]
        for i, f in enumerate(results, 1):
            f.result()
            if i % 100 == 0:
                print("read", i, flush=True)
    print("inputs", len(list(INPUT.glob("*.json"))), flush=True)


if __name__ == "__main__":
    main()
