"""Independent arithmetic checks for the Yanfei + Nicole archives (Python 3.10+).

Run without options to check all evidence against SHA256SUMS and recompute
statistics from individual 120 s runs. No simulator, third-party packages,
network, trained weights or private checkpoints are required. Statistical
intervals use paired samples within a single budget and rotation comparison.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
import statistics as stats
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
ENGINE = "c80fbd5639cee737e248f868660ccb247d1c8b5b5e8eb6c5af433aadff65e0df"
TEAMS = {"oracle", "prism", "lily", "spell", "scroll", "bloom", "fable"}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def near(a, b, tol=.001):
    require(math.isfinite(a) and math.isfinite(b) and abs(a - b) <= tol, f"{a} differs from {b}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def index(path):
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read(z, name):
    data = z.read(name)
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data)


def samples(z, filename="replay.jsonl"):
    with z.open(filename) as fh:
        for raw in fh:
            r = json.loads(raw)
            n = r.get("n", len(r.get("values", [])))
            body = r.get("config", r.get("script"))
            require(n and r["seed"] > 0, "missing sample count or seed")
            require(body.startswith(f"options iteration={n} duration=120 swap_delay=12 hitlag=true;\n"
                                    "target lvl=100 resist=0.1;\nenergy every interval=360,361 amount=1;\n"),
                    "unexpected benchmark conditions")
            require(body.count(" char lvl=") == 4 and "\nyanfei char " in body and
                    "\nnicole char " in body, "wrong roster")
            if "values" in r:
                series(r["values"], n)
            yield r


def series(x, n):
    require(len(x) == n and n > 1 and all(0 < v < 1e10 for v in x), "bad per-run DPS")
    return x


def paired(new, old, report):
    """Recompute the mean paired gain and its unadjusted two-sided 95% half-width."""
    require(len(new) == len(old) > 1, "incomplete pair")
    diffs = [x - y for x, y in zip(new, old)]
    delta = stats.fmean(diffs)
    half = 1.96 * stats.stdev(diffs) / math.sqrt(len(diffs))
    if isinstance(report, dict):
        if "mean" in report:
            near(stats.fmean(new), report["mean"])
        near(delta, report["delta"])
        near(half, report["half"])
    else:
        near(delta, report[0])
        near(half, report[1])
        if len(report) > 2:
            near(delta / stats.fmean(old), report[2], 1e-7)
        if len(report) > 3:
            if report[3] == "same":
                require(new == old, "different results for an identical plan")
            else:
                near(report[0], delta)
                require(report[3] == ("up" if delta > half else "down" if delta < -half else "uncertain"),
                        "wrong paired conclusion")


def table(z, name):
    data = read(z, name)
    require(data["engine"] == ENGINE, "engine version")
    return data


def single(z, name, count):
    data = table(z, name)
    rows = list(samples(z))
    require(len(rows) == count and len({r["config"] for r in rows}) == count and
            all((r["seed"], r["n"]) == (data["seed"], data["n"]) for r in rows), "unpaired rows")
    require(data["team"] == "oracle" and data["gold"] == 12 and
            data["samples"] == count * data["n"], "wrong teaching example")
    return data, rows, [r["values"] for r in rows]


def profile(z):
    doc = table(z, "profile.json")
    rows = list(samples(z))
    base = rows[0]["values"]
    require(rows[0]["kind"] == "archive" and len(base) == doc["n"] and
            sum(len(r["values"]) for r in rows) == doc["unique"], "profile coverage")
    near(stats.fmean(base), doc["mean"])
    near(sum(m["seconds"] for m in doc["members"]), 120)
    near(sum(m["total"]["dps"] for m in doc["members"]), doc["mean"])
    keys = {(r["slot"], r["kind"], r["stat"]): r for r in rows
            if r["kind"] in ("increment", "remove", "transfer")}
    require(len(keys) == doc["trials"], "duplicated one-stat probe")
    for i, m in enumerate(doc["members"]):
        total = m["total"]["dps"]
        near(sum(v["dps"] for v in m["groups"].values()), total)
        near(total / doc["mean"], m["share"], 1e-7)
        for t in m["trials"]:
            r = keys.pop((i, t["group"], t["stat"]))
            require(r["seed"] == doc["seed"], "unpaired probe seed")
            paired(r["values"], base, t)
            near(sum(t["members"]), t["delta"])
            near(t["own"] + t["others"], t["delta"])
            near(t["own"], t["members"][i])
    require(not keys, "unlinked profile rows")
    for p in doc["timing"]:
        item = read(z, f"timing/{p['mode']}-{p['rolls']}.gz")
        require(item["config"]["seed"] == doc["seed"], "unpaired timing seed")
        paired(item["raw"]["values"], base, p)
    subset = [r for r in rows if r["kind"] == "confirm"]
    c = doc["confirm"]
    require(len(subset) == len(c["rows"]) + 1 and subset[0]["stat"] == "original" and
            all(v["seed"] == c["seed"] and len(v["values"]) == c["n"] for v in subset) and
            c["seed"] != doc["seed"], "incorrect confirmation")
    near(stats.fmean(subset[0]["values"]), c["base"])
    for entry, p in zip(subset[1:], c["rows"]):
        require((entry["slot"], entry["stat"]) == (p["slot"], p["stat"]), "incorrect intervention")
        paired(entry["values"], subset[0]["values"], p)
    return len(rows), doc["unique"]


def crossing(z):
    data, requests, xs = single(z, "cross.json", 32)
    require(len(data["rows"]) == 32, "incomplete 2^5 crossing")
    for i, row in enumerate(data["rows"]):
        require(row["index"] == requests[i]["index"] == i and len(row["edges"]) == 5, "grid index")
        paired(xs[i], xs[0], row)
        for bit, edge in enumerate(row["edges"]):
            paired(xs[i], xs[i ^ (1 << bit)], edge)
    return len(xs), data["samples"]


def clock(z):
    data, requests, xs = single(z, "clock.json", 4)
    arms = {r["method"]: x for r, x in zip(requests, xs)}
    require(arms.keys() == data["arms"].keys() == {"aa", "ab", "ba", "bb"}, "factorial cells")
    for key, entry in data["arms"].items():
        near(stats.fmean(arms[key]), entry["mean"])
    for key, entry in data["pairs"].items():
        a, b = key.split("-")
        paired(arms[a], arms[b], entry)
    return len(xs), data["samples"]


def effects(z):
    data, requests, xs = single(z, "effects.json", 32)
    require(len(data["points"]) == 32 and len(data["effects"]) == 5, "incomplete factor comparison")
    for i, entry in enumerate(data["points"]):
        require(entry["mask"] == requests[i]["mask"] == i, "factor index")
        near(stats.fmean(xs[i]), entry["mean"])
    paired(xs[-1], xs[0], data["total"])
    # Average the marginal contribution along every possible ordering, per seed.
    coeffs = [[0] * 32 for _ in range(5)]
    for order in itertools.permutations(range(5)):
        mask = 0
        for i in order:
            coeffs[i][mask] -= 1
            mask |= 1 << i
            coeffs[i][mask] += 1
    for i, item in enumerate(data["effects"]):
        gain = [sum(v * w for v, w in zip(row, coeffs[i])) / 120 for row in zip(*xs)]
        paired(gain, [0] * len(gain), item)
        paired(xs[1 << i], xs[0], item["solo"][0])
        paired(xs[-1], xs[31 ^ (1 << i)], item["solo"][1])
        near(sum(item["dps"]), item["delta"])
    near(sum(t["delta"] for t in data["effects"]), data["total"]["delta"], .003)
    return len(xs), data["samples"]


def ally(z):
    data, rows, xs = single(z, "ally.json", 28)
    require(len(data["points"]) == 28, "ally grid")
    for i, p in enumerate(data["points"]):
        require(rows[i]["index"] == i and p["er"] == 2 + i % 7 and
                len(p["against"]) == 7, "ally index")
        near(stats.fmean(xs[i]), p["mean"])
        s = p["support"]
        require(s["noNormal"] + s["one"] + s["many"] == s["q"] == s["paired"], "burst count")
        for j, pair in enumerate(p["against"]):
            paired(xs[i], xs[i // 7 * 7 + j], pair)
        paired(xs[i], xs[i + (-7 if p["crit"] else 7)], p["critSwap"])
        paired(xs[i], xs[i // 14 * 14], p["reference"])
    return len(xs), data["samples"]


def archive_index(z):
    meta = table(z, "manifest.json")
    for k, v in meta["files"].items():
        require(sha(z.read(k)) == v, f"internal hash {k}")
    return [read(z, k) for k in meta["files"] if k.startswith("trials/") and k.endswith(".json")]


def follow(z):
    queries = iter(samples(z))
    count = n = 0
    for trial in archive_index(z):
        base = trial["rows"][trial["start"]]["values"]
        require(trial["team"] in TEAMS and trial["samples"] == len(trial["rows"]) * trial["n"], "follow")
        for r in trial["rows"]:
            q = next(queries)
            require(sha(q["config"].encode()) == r["script"] and q["n"] == trial["n"] and
                    q["seed"] == trial["seed"], "different AZ input")
            paired(series(r["values"], q["n"]), base, r["pair"])
            count += 1
            n += q["n"]
    require(count and next(queries, None) is None, "extra AZ rows")
    return count, n


def ledger(z, file):
    lines = iter(csv.reader(z.read(file).decode("utf-8-sig").splitlines()))
    next(lines)
    return lines


def catalysts(z):
    inputs, pair_rows, order = samples(z), ledger(z, "pairs.csv"), ledger(z, "order.csv")
    trials = archive_index(z)
    count = n = 0
    for trial in trials:
        arms = trial["rows"]
        ref = next(i for i, row in enumerate(arms) if row["weapon"] == trial["reference"])
        require(len({r["weapon"] for r in arms}) == 10 and trial["team"] in TEAMS, "catalyst choices")
        for mode in ("fixedTest", "chosenTest"):
            xs = []
            labels = []
            for row in arms:
                req, item = next(inputs), next(order)
                require(req["seed"] == trial["seeds"][-1] == int(item[-2]) and
                        req["n"] == trial["verify"] == int(item[-3]) and
                        int(item[2]) == trial["gold"] and sha(req["config"].encode()) == item[-1] and
                        f'yanfei add weapon="{row["weapon"]}" refine={row["rank"]} ' in req["config"],
                        "changed catalyst or script order")
                xs.append(series(row[mode]["values"], req["n"]))
                near(stats.fmean(xs[-1]), row[mode]["mean"])
                labels.append(item[4])
                count += 1
                n += req["n"]
            for i, row in enumerate(arms):
                paired(xs[i], xs[ref], row[mode]["pair"])
            for i, j in itertools.combinations(range(10), 2):
                pair = next(pair_rows)
                require((pair[3], pair[5]) == (labels[i], labels[j]) and
                        int(pair[1]) == trial["gold"] and int(pair[-1]) == len(xs[i]), "catalyst pair")
                paired(xs[j], xs[i], [float(v) for v in pair[9:12]])
    require(count == len(trials) * 20 > 0 and
            all(next(it, None) is None for it in (inputs, pair_rows, order)), "extra catalyst rows")
    return count, n


def wins(doc):
    keys = {tag for p in doc["points"] for tag in p["pairs"]}
    require(keys == doc["summary"].keys(), "missing comparison")
    for key, result in doc["summary"].items():
        rows = [p["pairs"][key] for p in doc["points"] if key in p["pairs"]]
        take = Counter(t[3] for t in rows)
        require(len(rows) == result["count"] and
                all(take[k] == result[k] for k in ("up", "down", "same", "uncertain")), "win count")
        near(stats.median(x[2] for x in rows), result["median"], 1e-8)
        if "average" in result:
            near(stats.fmean(x[2] for x in rows), result["average"], 1e-8)


def head_to_head(z, study="study.json", pilot=False):
    doc = table(z, study)
    joint = study == "joint.json"
    n = doc["n"]
    total = 225 if joint else 1 if pilot else 48
    require(n == (384 if joint else 512) and len(doc["points"]) == total and
            bool(doc.get("pilot")) == pilot, "wrong comparison set")
    grouped = defaultdict(dict)
    for r in samples(z):
        key = r["team"], r["gold"]
        name = r["method" if joint else "index"]
        require(r["n"] == n and name not in grouped[key], "duplicate arm or wrong sample size")
        grouped[key][name] = r
    require(len(grouped) == total and (pilot or {key[0] for key in grouped} == TEAMS), "missing budgets")
    count = 0
    for p in doc["points"]:
        group = grouped.pop((p["team"], p["gold"]))
        require(all(r["seed"] == p["seed"] for r in group.values()), "not paired")
        outcomes = p["arms"] if joint else dict(enumerate(p["outcomes"]))
        require(group.keys() == outcomes.keys(), "incomplete outcomes")
        for name, row in outcomes.items():
            near(stats.fmean(group[name]["values"]), row["mean"])
        if joint:
            options = {k: k for k in outcomes}
            require(set(options) >= {"original", "guided"}, "missing baseline")
            if doc["part"] == "polish":
                require("polish" in options, "missing second search")
        else:
            options = p["choices"]
            require(set(options.values()) == group.keys(), "unaccounted test request")
        for pair, report in p["pairs"].items():
            a, b = pair.split("-")
            left, right = group[options[a]], group[options[b]]
            paired(left["values"], right["values"], report)
            require((left["config"] == right["config"]) == (report[3] == "same"), "identity label")
        count += len(group)
    require(not grouped, "extra budget")
    wins(doc)
    return count, count * n


def atlas(z):
    """Recompute the 900 ownership, timing, effect and hit totals from raw tables."""
    hashes = read(z, "hashes.json")
    require(len(hashes) == 7 and all(sha(z.read(file)) == digest for file, digest in hashes.items()),
            "atlas assets")
    tables = [json.loads(z.read(k))[0] for k in hashes]
    require({d["team"] for d in tables} == TEAMS and len({d["phase"] for d in tables}) == 1,
            "mixed atlas")
    grouped = {(item["team"], item["gold"]): item for item in samples(z)}
    require(len(grouped) == 225, "missing observations")
    n_trials = n_runs = 0
    for doc in tables:
        key, phase = doc["team"], doc["phase"]
        require(doc["engine"] == ENGINE and doc["pairs"] == (128 if phase == 3 else 16)
                and doc["n"] == (1024 if phase == 3 else 512), "atlas version")
        digest = hashlib.sha256()
        points = doc["points"]
        low = points[0]["gold"]
        require(sum(p["samples"] for p in points) == doc["samples"], "probe count")
        for i, p in enumerate(points):
            g = low + i
            entry = grouped.pop((key, g))
            file = f"trials/{key}/{g:02d}.gz"
            digest.update(z.read(file))
            row = read(z, file)
            require((p["team"], p["gold"], p["n"], p["phase"]) == (key, g, doc["n"], phase) and
                    entry["seed"] == p["seed"] and entry["n"] == p["n"] and
                    sha(entry["config"].encode()) == p["script"], "different locked profile")
            near(stats.fmean(entry["values"]), p["locked"])
            near(sum(m["dps"] for m in p["actors"]), p["locked"])
            near(sum(m["field"] for m in p["actors"]), 120)
            require(len(p["actors"]) == len(row["profile"]) == 4 and
                    len(row["probes"]) * doc["pairs"] == p["samples"], "actor or probe count")
            for j, (m, raw) in enumerate(zip(p["actors"], row["profile"])):
                near(m["share"], m["dps"] / p["locked"], 1e-7)
                near(sum(v[0] for v in m["groups"].values()), m["dps"], .002)
                near(m["dps"], raw["total"]["dps"])
                require(m["name"] == raw["name"] and m["groups"].keys() == raw["groups"].keys(),
                        "changed member")
                for k, h in raw["groups"].items():
                    require(m["groups"][k] == [h[c] for c in ("dps", "hits", "cr", "over", "vapes", "critShare")],
                            "skill group")
                probes = [v for v in row["probes"] if v["slot"] == j]
                require(len(probes) == len(m["probes"]) == len(m["flow"]) and
                        len({v["stat"] for v in probes if v["group"] == "increment"}) == 8, "stat coverage")
                for orig, test, shares in zip(probes, m["probes"], m["flow"]):
                    require(test[:3] == [orig["group"], orig["stat"], orig["step"]] and
                            shares == [round(x, 9) for x in orig["effects"]] + orig["bursts"], "stat recipients")
                    near(test[3], sum(shares[:4]), 3e-9)
                    near(test[4], orig["spread"], 1e-9)
                    near(test[5], shares[j], 1e-9)
                    near(test[6], test[3] - test[5], 2e-9)
                    near(test[7], shares[j + 4])
            totals = p["actors"][0]["groups"].get("charged", [0] * 6)
            near(sum(v[1] for v in p["charges"]), totals[0], .002)
            require(sum(v[2] for v in p["charges"]) == totals[1] and
                    sum(v[3] for v in p["charges"]) == totals[4], "manual vs follow-up hit count")
            raw_hits = []
            for h in row["profile"][0]["sources"]:
                if h["kind"] == "charged":
                    mark = h["seals"] if h["source"] == "Charge Attack" else (
                        -1 if h["source"] == "Blazing Eye (A4)" else -2)
                    raw_hits.append([mark, h["dps"], h["hits"], h["vapes"], h["cr"], h["over"], h["cd"]])
            require(sorted(raw_hits) == sorted(p["charges"]), "source-level highlights")
            n_trials += 1
            n_runs += p["n"]
            if phase == 3:
                # Compare probes only against the exact same 128 reference seeds.
                start, *tested = row["raw"]
                base = start["values"]
                avg = stats.fmean(base)
                near(p["base"], avg)
                require(p["seed"] == p["probeSeed"] and len(tested) == len(row["probes"]) and
                        base == entry["values"][:doc["pairs"]], "changed intervention baseline")
                for v, t in zip(row["probes"], tested):
                    observed = sum(v["effects"]) * avg
                    paired(series(t["values"], doc["pairs"]), base, (observed, v["spread"] * avg))
                    for a in range(4):
                        near(v["effects"][a] * avg, t["members"][a] - start["members"][a])
                        near(v["bursts"][a], t["bursts"][a] - start["bursts"][a])
                n_trials += len(tested)
                n_runs += p["samples"]
            else:
                require(row["raw"] is None and doc["reused"], "mislabelled first survey")
        require(digest.hexdigest() == doc["hash"], "changed source table")
        for i, item in enumerate(doc["summary"]):
            roster = [p["actors"][i] for p in points]
            require(Counter(x["role"] for x in roster) == item["roles"] and
                    Counter(s for x in roster for s in x["axes"]) == item["axes"], "cross-tier counts")
            near(item["share"], stats.median(x["share"] for x in roster), 1e-8)
    require(not grouped, "unaccounted observations")
    return n_trials, n_runs


ROLL = {"cr": .03305, "cd": .0661, "hp%": .04959, "atk%": .04959, "def%": .06199,
        "er": .05508, "em": 19.8135}


def changed_stats(original, modified):
    """Identify exact roll changes from the two rendered scripts."""
    a, b = original.splitlines(), modified.splitlines()
    require(len(a) == len(b), "script length")
    order = [line.split()[0] for line in a if " char lvl=" in line]
    changes = {}
    for x, y in zip(a, b):
        if x == y:
            continue
        key = x.split()[0]
        prefix = key + " add stats "
        require(x.startswith(prefix) and y.startswith(prefix), "non-stat change")
        def decode(line):
            return {k: float(v) for k, v in (field.split("=") for field in line[len(prefix):-1].split())}
        old, new = decode(x), decode(y)
        for k in old.keys() | new.keys():
            gap = new.get(k, 0.) - old.get(k, 0.)
            if abs(gap) < 1e-7:
                continue
            shift = gap / ROLL[k]
            near(shift, round(shift), 1e-6)
            changes[order.index(key), k] = round(shift)
    return changes


def axes(z):
    data = table(z, "axes.json")
    grouped = defaultdict(list)
    for r in samples(z):
        grouped[r["team"], r["gold"]].append(r)
    require(len(grouped) == len(data["points"]) == 225 and {k for k, _ in grouped} == TEAMS and
            data["phase"] == 2 and data["n"] == 256 and data["training"] == 16, "roll design")
    merged = {"add": [], "swap": []}
    count = 0
    for item in data["points"]:
        k, g = item["team"], item["gold"]
        trials = read(z, f"trials/{k}/{g:02d}.gz")
        rows = grouped.pop((k, g))
        require(all(trials[key] == value for key, value in item.items() if key != "locked") and
                len(rows) == len(trials["results"]) == len(item["observed"]) == len(item["scripts"]) and
                item["samples"] == 256 * len(rows) and item["anchor"] != item["seed"], "roll experiment")
        original = rows[0]["config"]
        require(sha(original.replace("iteration=256 ", "iteration=512 ", 1).encode()) == item["locked"],
                "different locked profile")
        plans = {0: {}}
        for mode in merged:
            combined = {}
            indices = []
            for e in item["edits"]:
                i, s, n = e["slot"], e["stat"], e["amount"]
                require(1 <= n <= 2 and e["estimated"] > max(e["spread"], .0001), "unsupported increment")
                indices.append(e[mode])
                if e[mode] is None:
                    require(mode == "swap" and e["donor"] is None, "missing addition")
                    continue
                changes = {(i, s): n}
                if mode == "swap":
                    require(e["donor"] not in (None, "er", s), "wrong donor")
                    changes[i, e["donor"]] = -n
                plans[e[mode]] = changes
                require(not changes.keys() & combined.keys(), "duplicate edit")
                combined.update(changes)
            pos = item["combined"][mode]
            require((pos is not None) == bool(indices and None not in indices), "combined availability")
            if pos is not None:
                plans[pos] = combined
                merged[mode].append(item["observed"][pos])
        require(set(plans) == set(range(len(rows))), "extra or absent variant")
        first = trials["results"][0]
        for i, (row, raw, obs) in enumerate(zip(rows, trials["results"], item["observed"])):
            require(row["index"] == i and row["n"] == 256 and row["seed"] == item["seed"] and
                    sha(row["config"].encode()) == item["scripts"][i] and
                    changed_stats(original, row["config"]) == plans[i] and
                    row["values"] == raw["values"], "different intervention")
            paired(raw["values"], first["values"], obs)
            near(obs["ratio"], stats.fmean(raw["values"]) / stats.fmean(first["values"]) - 1, 1e-9)
            near(sum(raw["members"]), stats.fmean(raw["values"]))
            near(sum(obs["changes"]), obs["delta"])
            for a, b, v in zip(first["members"], raw["members"], obs["changes"]):
                near(b - a, v, 1e-4)
            require(obs["q"] == raw["bursts"] and 0 <= obs["success"] <= obs["eligible"] <= obs["hits"]
                    and all(raw[name] == obs[name] for name in ("hits", "eligible", "success")), "reaction table")
        count += len(rows)
    require(not grouped and data["samples"] == count * 256, "sample total")
    for mode, rows in merged.items():
        summary = data["summary"][mode]
        if not rows:
            require(summary is None, "empty summary")
            continue
        near(summary["median"], stats.median(x["ratio"] for x in rows), 1e-9)
        up = sum(x["delta"] > x["half"] for x in rows)
        down = sum(x["delta"] < -x["half"] for x in rows)
        require((summary["count"], summary["up"], summary["down"], summary["uncertain"]) ==
                (len(rows), up, down, len(rows) - up - down), "outcome counts")
    return count, count * 256


def supply(z):
    doc, scripts, _ = single(z, "supply.json", 10)
    packets = read(z, "received.json")
    records = {x["key"]: read(z, "trials/" + x["key"] + ".gz") for x in scripts}
    require(doc["n"] == 1024 and records.keys() == doc["points"].keys() == packets.keys() and
            sha(scripts[0]["config"].replace("iteration=1024 ", "iteration=512 ", 1).encode()) ==
            doc["locked"], "support experiment")
    base = records["base"]
    original = dict(base["plan"][0][2][5])
    require(base["plan"][0][2][1:3] == ["favoniuswarbow", 5], "different support")
    def check(rows, p):
        funcs = dict(packets=lambda v: len(v["packets"]), q=lambda v: len(v["bursts"]),
                     e=lambda v: len(v["skill"]))
        require(len(rows) == p["n"] and p["full"] == sum(len(v["bursts"]) >= 6 for v in rows),
                "missing burst or trial")
        for k in ("vapes", "hits", "q", "e", "water", "hydro", "raw", "used", "packets", "driver", "ally"):
            near(p[k], stats.fmean(funcs.get(k, lambda v: v[k])(v) for v in rows), 1e-6)
        for j in range(4):
            near(p["gifts"][j], stats.fmean(v["gifts"][j] for v in rows), 1e-6)
    for trial in scripts:
        k = trial["key"]
        log = records[k]
        p = doc["points"][k]
        rows = log["rows"]
        expected = {(2, s): p["rolls"].get(s, 0) - original.get(s, 0)
                    for s in original.keys() | p["rolls"].keys() if p["rolls"].get(s) != original.get(s)}
        require(log["values"] == trial["values"] and log["config"] == trial["config"] and
                changed_stats(base["config"], log["config"]) == expected and log["seed"] == doc["seed"] and
                dict(log["plan"][0][2][5]) == p["rolls"] and sum(p["rolls"].values()) == (40 if k == "add" else 38)
                and len(rows) == len(packets[k]) == doc["n"], "unexpected support adjustment")
        check(rows, p)
        near(p["mean"], stats.fmean(log["values"]))
        near(p["rate"], log["rate"], 1e-9)
        for ref, r in records.items():
            paired(log["values"], r["values"], p["against"][ref])
        totals = [0] * 4
        # A Favonius proc yields 3 colorless particles. Off-field recipients
        # get 60% in a party of 4. All 10 cases use the same bow and ER sands.
        er = 1 + .612532 + .518 + ROLL["er"] * p["rolls"]["er"]
        for raw, actors in zip(rows, packets[k]):
            require(len(actors) == len(raw["packets"]) and all(x in range(4) for x in actors) and
                    raw["vapes"] <= raw["hits"] and raw["used"] <= raw["raw"] + 1e-6, "packet or hit mismatch")
            for x in actors:
                totals[x] += 1
            near(raw["raw"], er * 6 * sum(1 if x == 2 else .6 for x in actors), .001)
            near(raw["used"], raw["gifts"][2])
        require(totals == doc["received"][k], "packet assignments")
    swap = records["swap"]
    for name, groups in doc["subsets"].items():
        field = "bursts" if name == "lost" else "packets"
        parts = defaultdict(list)
        for i, (a, b) in enumerate(zip(base["rows"], swap["rows"])):
            diff = len(b[field]) - len(a[field])
            parts["less" if diff < 0 else "more" if diff > 0 else "same"].append(i)
        require(parts.keys() == groups.keys(), "stratum mismatch")
        for k, indices in parts.items():
            check([base["rows"][i] for i in indices], groups[k]["before"])
            check([swap["rows"][i] for i in indices], groups[k]["after"])
            near(sum(swap["values"][i] - base["values"][i] for i in indices) / doc["n"],
                 groups[k]["contribution"])
    return len(scripts), doc["samples"]


def crit(z):
    data = table(z, "crit.json")
    n = data["n"]
    require(n == 2048 and data["phase"] == 2, "critical study size")
    keyed = {(p["team"], p["gold"]): p for p in data["points"]}
    atlas_file = ROOT / "evidence" / "atlas2.zip"
    require(index(atlas_file) == data["atlas"], "wrong selection archive")
    with ZipFile(atlas_file) as base:
        picked = {}
        for name in read(base, "hashes.json"):
            for p in read(base, name)[0]["points"]:
                v, = [v for v in p["actors"][0]["probes"] if v[:2] == ["increment", "cr"]]
                if v[3] <= v[4]:
                    picked[p["team"], p["gold"]] = (p["script"], v[3:5], p["seed"], p["probeSeed"])
    require(keyed.keys() == picked.keys() and len(keyed) == len(data["points"]), "missed a borderline case")
    frames = defaultdict(dict)
    for r in samples(z):
        sub = frames[r["team"], r["gold"]]
        require(r["key"] not in sub and r["n"] == n, "duplicate condition")
        sub[r["key"]] = r
    require(keyed.keys() == frames.keys(), "different selection")
    count = 0
    for (k, g), item in keyed.items():
        variants = frames[k, g]
        orig = variants["base"]
        cfg = orig["config"]
        h, prior, anchor_seed, probe_seed = picked[k, g]
        require(h == item["locked"] == sha(cfg.replace("iteration=2048 ", "iteration=512 ", 1).encode()) and
                item["prior"] == prior and item["seed"] not in (anchor_seed, probe_seed) and
                item["pairs"].keys() == variants.keys() and "extra" in variants, "different CR anchor")
        for name, r in variants.items():
            obs = item["pairs"][name]
            trial = read(z, f"trials/{k}-{g}-{name}.gz")
            require(trial["values"] == r["values"] and r["config"] == trial["config"] and
                    sha(r["config"].encode()) == obs["script"] and
                    r["seed"] == item["seed"] == trial["seed"], "CR case mismatch")
            if name == "base":
                edits = {}
            elif name == "extra":
                edits = {(0, "cr"): 1}
            else:
                require(int(name) in (1, 2, -1, -2), "unexpected CR exchange")
                edits = {(0, "cr"): int(name), (0, "cd"): -int(name)}
            require(changed_stats(cfg, r["config"]) == edits, "changed another attribute")
            paired(r["values"], orig["values"], obs)
            direct = [v for v in trial["groups"] if v["source"] == "Charge Attack"]
            eye = [v for v in trial["groups"] if v["source"] == "Blazing Eye (A4)"]
            near(sum(v["damage"] for v in trial["groups"]) / (120*n), obs["personal"])
            near(sum(v["damage"] for v in direct) / (120*n), obs["damage"])
            near(sum(v["damage"] for v in eye) / (120*n), obs["bonus"])
            near(sum(v["excess"] for v in direct) / sum(v["critWeight"] for v in direct), obs["over"], 1e-9)
            require(all(sum(v[a] for v in direct) == obs[b] for a, b in
                        (("hits", "hits"), ("vapes", "vapes"), ("crits", "crits"), ("capped", "full")))
                    and sum(v["hits"] for v in eye) == obs["eye"], "changed skill summary")
            count += 1
    require(count * n == data["samples"], "wrong CR total")
    return count, count * n


# The two checkpoint books have the same seven fixed rosters. Validate cost and
# artifacts from their serialized five-piece witnesses, without importing the search.
ROSTERS = {
    "oracle": ("pingmo", "yelan"), "prism": ("yelan", "xingqiu"),
    "lily": ("pingmo", "xingqiu"), "spell": ("yelan", "sucrose"),
    "scroll": ("xingqiu", "qingping"), "bloom": ("pingmo", "sucrose"),
    "fable": ("xingqiu", "sucrose"),
}
ORDINARY = {"aquilafavonia", "skywardblade", "wolfsgravestone", "skywardpride",
            "primordialjadewingedspear", "skywardspine", "lostprayertothesacredwinds",
            "skywardatlas", "amosbow", "skywardharp"}
ROLLS = {"atk": 16.535, "def": 19.675, "hp": 253.94, "em": 19.8135,
         "atk%": .04959, "hp%": .04959, "def%": .06199, "er": .05508,
         "cr": .03305, "cd": .0661}
HEADS = {"atk%": .466, "hp%": .466, "def%": .583, "em": 186.5, "er": .518,
         "cr": .311, "cd": .622, "heal": .359, "phys%": .583,
         **{k + "%": .466 for k in ("hydro", "pyro", "anemo", "cryo", "geo", "electro", "dendro")}}


def limits(mains, rolls, g):
    basic = {"hp%", "atk%", "def%", "em"}
    allowed = [basic | {"er"}, HEADS.keys() - {"cr", "cd", "heal", "er"}, basic | {"cr", "cd", "heal"}]
    require(len(mains) == 3 and all(v in ok for v, ok in zip(mains, allowed)), "main stats")
    require(1 <= len(rolls) <= 5 and rolls.keys() <= ROLLS.keys() and
            all(type(x) is int and x > 0 for x in rolls.values()), "roll counts")
    b = int(g >= 12) * 4
    if len(rolls) == 1:
        k, = rolls
        require(rolls[k] <= (8 if k in mains else 14), "one-stat cap")
    elif len(rolls) == 2:
        require(max(rolls.values()) <= 10 and sum(rolls.values()) <= 20, "two-stat cap")
    else:
        require(rolls.get("cr", 0) + rolls.get("cd", 0) <= 24 + b, "crit cap")
        for count in range(3, len(rolls) + 1):
            for subset in itertools.combinations(rolls.values(), count):
                require(sum(subset) <= 26 + 2 * count + b, "subset roll cap")


def pieces(actor, g):
    mains, rolls = actor["mains"], actor["rolls"]
    limits(mains, rolls, g)
    proof = actor["pieces"]
    require(len(proof) == 5, "wrong number of artifacts")
    merged = Counter()
    for part, slot, main in zip(proof, ("flower", "plume", "sands", "goblet", "circlet"), ("hp", "atk", *mains)):
        s = part["substats"]
        require(part["slot"] == slot and part["main"] == main and main not in s and
                s.keys() <= ROLLS.keys() and len(s) == 4 and sum(s.values()) == 9 and
                all(type(v) is int and 1 <= v <= 6 for v in s.values()), "artifact witness")
        merged.update(s)
    require(all(merged[k] == n for k, n in rolls.items()), "artifact count mismatch")
    totals = Counter(hp=4780, atk=311)
    for stat in mains:
        totals[stat] += HEADS[stat]
    for stat, n in rolls.items():
        totals[stat] += ROLLS[stat] * n
    return " ".join(f"{k}={totals[k]:.6f}" for k in sorted(totals))


def cost_detail(row, plan, ids, g, catalog):
    slots = row["members"]
    require([m["name"] for m in slots] == ids and len(plan[0]) == 4, "member mismatch")
    require(sum(m["level"] == 100 for m in slots) <= (4 if g >= 16 else int(g >= 8)), "level cap")
    cost = []
    lines = row["script"].splitlines()
    for i, (m, raw, k) in enumerate(zip(slots, plan[0], ids)):
        c, w, r, s, main, rolls, lv = raw
        require(0 <= c <= 6 and 1 <= r <= 5 and s in catalog["sets"] and lv in (90, 100) and
                (c, w, r, s, main, dict(rolls), lv) ==
                tuple(m[x] for x in ("cons", "weapon", "refine", "set", "mains", "rolls", "level")),
                "inconsistent plan")
        paid = k in {"pingmo", "yelan", "nicole"}
        weapon = catalog["weapons"][w]
        require((paid or c == 6) and weapon["rarity"] in (4, 5) and
                weapon["type"] == catalog["characters"][k]["type"], "wrong equipment")
        limited = weapon["rarity"] == 5 and w not in ORDINARY
        require(limited or r == (5 if weapon["rarity"] == 4 else 1), "free refinement")
        cost.extend([1 + c if paid else 0, r if limited else 0])
        require(lines[3 + 4*i:7 + 4*i] == [
            f"{k} char lvl={lv}/{lv} cons={c} talent=10,10,10;",
            f'{k} add weapon="{w}" refine={r} lvl=90/90;',
            f'{k} add set="{s}" count=4;',
            f"{k} add stats {pieces(m, g)};",
        ], "script equipment mismatch")
    require(row["cost"] == cost and sum(cost) == g, "wrong gold allocation")


def book(z):
    info = read(z, "metrics.json")
    m, phase = info["meta"], info["phase"]
    require(m["engine"] == ENGINE and m["duration"] == 120 and m["dropFrames"] == 360 and
            m["particles"] == 4 and m["dropCount"] == 1 and m["levels"] == [8, 12, 16] and
            phase in (2, 3) and info["points"] == 225 and info["teams"] == 7, "invalid book")
    manifest = [line.split("  ", 1) for line in z.read("SHA256SUMS").decode().splitlines()]
    require({f for h, f in manifest} == set(z.namelist()) - {"SHA256SUMS"} and
            len(manifest) + 1 == len(z.namelist()) and
            all(sha(z.read(f)) == h for h, f in manifest), "inner book checksum")
    catalog = read(z, "catalog.json")
    expected = set()
    for team, others in ROSTERS.items():
        low = 1 + sum(x in ("yelan", "pingmo") for x in others)
        expected.update((team, g) for g in range(low, 7*low + 21))
    require(len(expected) == 225, "invalid grid")
    requests = [iter(samples(z)), iter(samples(z, "replay-alternatives.jsonl"))]
    options = iter(ledger(z, "alternatives.csv"))
    n = 512 if phase == 2 else 1024
    alternatives = alternative_points = changed_points = 0
    for line in ledger(z, "points.csv"):
        key, g = line[0], int(line[2])
        expected.remove((key, g))
        path = f"{key}/{g:02}"
        d = read(z, f"details/{path}.json")
        plans = read(z, f"options/{path}.json")
        raw = read(z, f"samples/{path}.json")
        require(d["phase"] == phase and d["team"] == key and d["gold"] == g and
                d["n"] == n == int(line[7]) and int(line[8]) == d["scenes"][0]["seed"] and
                len(d["alternatives"]) == len(plans["alternatives"]) <= 2, "different budget")
        near(float(line[5]), d["mean"])
        near(float(line[6]), d["half"])
        require(sha(d["script"].encode()) == line[-2], "wrong main script digest")
        alternative_points += int(bool(d["alternatives"]))
        changed_points += int(any(x["cost"] != d["cost"] for x in d["alternatives"]))
        ids = ["yanfei", *ROSTERS[key], "nicole"]
        for i, r in enumerate([d, *d["alternatives"]]):
            record = next(requests[int(i > 0)])
            sample = plans["alternatives"][i-1] if i else {"values": raw, "plan": plans["plan"]}
            cost_detail(r, sample["plan"], ids, g, catalog)
            amount = n//4 if i else n
            v = series(sample["values"], amount)
            scene, = r["scenes"]
            require(r["n"] == amount == record["n"] == scene["n"] and record["goal"] == "vaporize" and
                    record["detail"] and record["focus"] == 0 and record["config"] == r["script"] and
                    scene["seed"] == record["seed"] == d["scenes"][0]["seed"], "different trial")
            near(stats.fmean(v), r["mean"])
            near(stats.stdev(v) * 1.96 / math.sqrt(amount), r["half"])
            near(scene["mean"], r["mean"])
            # Per-character values are rounded to .01 and the party to .001.
            near(sum(actor["dps"] for actor in scene["members"]), r["mean"], 4*.005 + .000501)
            f = f"options/{path}-{i}.gcsim" if i else f"scripts/{path}.gcsim"
            require(z.read(f) == r["script"].encode(), "wrong GCSL")
            if i:
                alt = next(options)
                require(alt[0] == key and int(alt[2]) == g and int(alt[3]) == i and
                        sha(r["script"].encode()) == alt[-2] and
                        r["different"] == (r["cost"] != d["cost"]), "alternative metadata")
                near(float(alt[6]), r["mean"])
                near(r["ref"], stats.fmean(raw[:amount]))
                paired(v, raw[:amount], r["paired"])
                alternatives += 1
    opt = info["options"]
    require(not expected and not any(next(it, None) for it in [*requests, options]) and
            alternatives == opt["count"] and alternatives * (n//4) == opt["samples"] and
            alternative_points == opt["points"] and changed_points == opt["allocations"], "book coverage")
    return 225 + alternatives, 225*n + opt["samples"]


def direct(z):
    """Reconstruct all eight cells and allocate interactions by subset size."""
    d = table(z, "direct.json")
    phase = d["phase"]
    require(phase in (2, 3) and d["team"] == "oracle" and d["version"] == "direct-support-1" and
            d["labels"] == [["pingmo-major", "pingmo-a4", "pingmo-c6", "pingmo-dust"], ["yelan-a4"],
                           ["grace-of-kenosis", "guidance-of-theosis", "nicole-c2"]], "effect scope")
    n = 512 if phase == 2 else 1024
    require(d["sensor"] != d["engine"] and d["replay"] >= 4 and
            d["samples"] == 39*8*n and d["comparisons"] == 39*7*n, "trial accounting")
    path = ROOT / "evidence" / ("stage3Archive.zip" if phase == 2 else "nBook.zip")
    sums = (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    require(f"{index(path)}  evidence/{path.name}" in sums, "wrong primary book")
    itr = iter(samples(z))
    require([p["gold"] for p in d["points"]] == list(range(3, 42)), "support range")
    with ZipFile(path) as anchor:
        for p in d["points"]:
            g = p["gold"]
            main = read(anchor, f"details/oracle/{g:02}.json")
            original = read(anchor, f"samples/oracle/{g:02}.json")
            require(p["n"] == n == main["n"] and p["team"] == "oracle" and
                    p["seed"] == main["scenes"][0]["seed"] and
                    p["script"] == sha(main["script"].encode()), "wrong experimental reference")
            values = []
            state = None
            require([r["omit"] for r in p["cells"]] == list(range(8)), "incomplete factorial grid")
            for i, summary in enumerate(p["cells"]):
                q = next(itr)
                t = read(z, f"trials/{g:02}-{i}.gz")
                r = t["result"]
                require(q["n"] == r["n"] == n and q["seed"] == p["seed"] and
                        q["team"] == "oracle" and q["gold"] == g and q["omit"] == r["omit"] == i and
                        q["config"] == main["script"] and q["profile"] and r["values"] == q["values"] and
                        t["query"] == {k: q[k] for k in ("n", "seed", "goal", "config", "detail")} and
                        r["sequence"] == p["sequence"] and r["trace"]["particleCount"] == n*19,
                        "wrong support trial")
                vals = q["values"]
                m = r["profile"]["members"][0]
                invariant = [r["members"][1:], r["wait"], r["reactions"], r["hits"], r["eligible"],
                             r["success"], m["frames"], m["applied"],
                             sorted(tuple(h[k] for k in ("source", "kind", "scale", "element", "seals",
                                                         "hits", "crits", "vapes", "capped"))
                                    for h in m["groups"])]
                if i == 0:
                    require(original == vals and p["hits"] == r["hits"] and p["vapes"] == r["success"],
                            "baseline mismatch")
                    state = invariant
                require(invariant == state, "changed action, reaction, or teammate damage")
                near(stats.fmean(vals), summary["mean"])
                near(sum(summary["members"]), summary["mean"])
                for member, score in zip(r["members"], summary["members"]):
                    near(member["damage"]/(n*120), score)
                for name, label in (("Charge Attack", "direct"), ("Blazing Eye (A4)", "eye")):
                    src = [v for v in m["groups"] if v["source"] == name]
                    near(sum(v["damage"] for v in src)/(n*120), summary[label])
                paired(original, vals, summary["lift"])
                values.append(vals)
            paired(original, values[7], p["total"])
            require(len(p["effects"]) == 3, "missing support comparison")
            for j in range(3):
                weighted = [0.] * n
                for subset in range(8):
                    if subset & (1 << j):
                        continue
                    weight = 1 / (3 * math.comb(2, subset.bit_count()))
                    for u, (a, b) in enumerate(zip(values[subset], values[subset + (1 << j)])):
                        weighted[u] += (a-b) * weight
                paired(weighted, [0.]*n, p["effects"][j])
            near(sum(t[0] for t in p["effects"]), p["total"]["delta"], .0021)
    require(next(itr, None) is None, "unknown support trials")
    return 39*8, d["samples"]


def cross_ladder(z):
    """Rebuild each counterfactual by splicing the original script texts."""
    d = table(z, "bridge.json")
    n = 384
    require(d["version"] == "rotation-cross-1" and d["n"] == n and d["replay"] >= 4 and
            d["parent"] in ("guided", "polish"), "invalid crossing")
    book = "jointFull.zip" if d["parent"] == "guided" else "polishFull.zip"
    path = ROOT / "evidence" / book
    require(index(path) == d["source"], "unknown source of fixed endpoints")
    with ZipFile(path) as parent:
        baseline = table(parent, "joint.json")
        fixed = {(p["team"], p["gold"], p["method"]): p for p in samples(parent)}
    require(baseline["seedSpace"] == d["seedSpace"] and baseline["part"] == d["parent"] and
            len(baseline["points"]) == 225 == len(d["points"]), "missing parents")
    original = {(p["team"], p["gold"]): p for p in baseline["points"]}
    raw = list(samples(z))
    added = {(p["team"], p["gold"], p["index"]): p for p in raw}
    require(len(raw) == len(added) and d["samples"] == n*len(raw), "duplicate crossing")
    grouped = defaultdict(lambda: defaultdict(list))
    for p in d["points"]:
        k, g = p["team"], p["gold"]
        a = original.pop((k,g))
        require(a["seed"] == p["seed"] and a["arms"].keys() == p["endpoints"].keys() and
                a["pairs"].keys() == p["tests"].keys(), "coverage")
        data = {}
        for name, i in p["endpoints"].items():
            q = fixed.pop((k,g,name))
            require(sha(q["config"].encode()) == a["arms"][name]["script"] and
                    (i not in data or data[i]["values"] == q["values"]), "endpoint mismatch")
            data[i] = q
        count = len(p["arms"])
        require(p["samples"] == (count-len(data))*n, "cross sample count")
        for i, arm in enumerate(p["arms"]):
            if i not in data:
                data[i] = added.pop((k,g,i))
            q = data[i]
            require(q["n"] == n and q["seed"] == p["seed"] and
                    sha(q["config"].encode()) == arm["script"], "wrong script or seed")
            near(stats.fmean(q["values"]), arm["mean"])
        used = set()
        for key, r in p["tests"].items():
            b, a0 = [p["endpoints"][m] for m in key.split("-")]
            i, j, l, m = r["cells"]
            require(i == a0 and m == b, "cross direction")
            used.update(r["cells"])
            scripts = [data[h]["config"] for h in (i,j,l,m)]
            parts = [x.split("\nactive ", 1) for x in scripts]
            require(all(len(t) == 2 for t in parts) and parts[1] == [parts[0][0],parts[3][1]]
                    and parts[2] == [parts[3][0],parts[0][1]], "crossed more than one input")
            x, y, w, t = [data[h]["values"] for h in (i,j,l,m)]
            def diff(u, v):
                return [r1-r2 for r1,r2 in zip(u, v)]
            def middle(u,v):
                return [(r1+r2)/2 for r1,r2 in zip(u, v)]
            columns = dict(total=diff(t,x), gearOnly=diff(w,x), movesOnly=diff(y,x),
                           gearLast=diff(t,y), movesLast=diff(t,w))
            columns.update(gear=middle(columns["gearOnly"],columns["gearLast"]),
                           moves=middle(columns["movesOnly"],columns["movesLast"]),
                           interaction=diff(columns["gearLast"],columns["gearOnly"]))
            require(columns.keys() == r["stats"].keys(), "missing term")
            for name, vector in columns.items():
                v = r["stats"][name]
                mean = stats.fmean(vector)
                half = 1.96*stats.stdev(vector)/math.sqrt(n)
                near(mean,v[0])
                near(half,v[1])
                near(mean/stats.fmean(x),v[2],1e-8)
                verdict = ("same" if not any(vector) else "up" if mean > half else
                           "down" if mean < -half else "uncertain")
                require(verdict == v[3], "factor conclusion")
                grouped[key][name].append(v)
            near(r["stats"]["total"][0], a["pairs"][key][0])
            near(r["stats"]["total"][1], a["pairs"][key][1])
        require(used == set(range(count)), "unaccounted corner")
    require(not original and not fixed and not added and grouped.keys() == d["summary"].keys(),
            "unmatched scripts")
    for key, values in grouped.items():
        for name, data in values.items():
            s = d["summary"][key][name]
            c = Counter(row[3] for row in data)
            require(all(s[m] == c[m] for m in ("up","down","same","uncertain")) and
                    len(data) == s["count"], "term counts")
            near(stats.fmean(t[2] for t in data),s["average"],1e-9)
            near(stats.median(t[2] for t in data),s["median"],1e-9)
    return len(raw),len(raw)*n


@lru_cache(50000)
def four_limits(mains, spent):
    require(len(dict(spent)) == len(spent), "duplicate useful substat")
    limits(mains,dict(spent),4)


@lru_cache(4096)
def physical(mains, spent):
    """Prove each displayed 4-gold roll vector fits five four-line artifacts.

    Enumerate legal useful lines on each piece. Filler lines are taken from
    unused attributes, at most six rolls per line. Recheck the constructed
    witness using the same strict rules as the archived leaderboard.
    """
    four_limits(mains,spent)
    useful = dict(spent)
    names = list(useful)
    main = ["hp", "atk", *mains]
    @lru_cache(None)
    def fill(slot, need):
        if slot == 5:
            return [] if not any(need) else None
        if sum(need) > 9*(5-slot):
            return None
        available = [min(n,6) if name != main[slot] else 0 for name,n in zip(names,need)]
        must = [max(0,n-6*sum(x != name for x in main[slot+1:])) for name,n in zip(names,need)]
        if any(a<m for a,m in zip(available,must)):
            return None
        extras = sorted(ROLLS.keys()-useful.keys()-{main[slot]})
        allowed = sorted((i for i,n in enumerate(available) if n), key=lambda i:-need[i])
        for count in range(min(4,len(allowed)),-1,-1):
            if 4-count > len(extras):
                continue
            for group in itertools.combinations(allowed,count):
                if any(q and i not in group for i,q in enumerate(must)):
                    continue
                for v in itertools.product(*(range(available[i],max(0,must[i]-1),-1) for i in group)):
                    room = 9-sum(v)
                    if not 4-count <= room <= 6*(4-count):
                        continue
                    left = list(need)
                    lines = {}
                    for i,n in zip(group,v):
                        left[i] -= n
                        lines[names[i]]=n
                    rest = fill(slot+1,tuple(left))
                    if rest is None:
                        continue
                    for j,name in enumerate(extras[:4-count]):
                        n = min(6,room-(3-count-j))
                        room -= n
                        lines[name] = n
                    return [lines,*rest]
        return None
    lines = fill(0,tuple(useful.values()))
    require(lines is not None,"infeasible useful rolls")
    slots = ("flower","plume","sands","goblet","circlet")
    witness = [dict(slot=s,main=m,substats=r) for s,m,r in zip(slots,main,lines)]
    return pieces(dict(mains=mains,rolls=useful,pieces=witness),4)


def four_cost(members, team, catalog):
    names = ["yanfei", *ROSTERS[team], "nicole"]
    require(len(members) == 4, "wrong team")
    result = []
    for name, (c,w,r,s,mains,rolls,lvl) in zip(names, members):
        four_limits(tuple(mains),tuple(map(tuple,rolls)))
        limited = name in {"pingmo","yelan","nicole"}
        arm = catalog["weapons"][w]
        paid = arm["rarity"] == 5 and w not in ORDINARY
        require(lvl == 90 and 0 <= c <= 6 and (limited or c == 6) and 1 <= r <= 5 and
                (paid or r == (5 if arm["rarity"] == 4 else 1)) and s in catalog["sets"] and
                arm["type"] == catalog["characters"][name]["type"], "illegal equipment")
        result += [c+1 if limited else 0, r if paid else 0]
    require(sum(result) == 4, "expected exactly 4 gold")
    return tuple(result)


def four_spending(team):
    base = []
    for name in ["yanfei", *ROSTERS[team], "nicole"]:
        base += [int(name in ("pingmo", "yelan", "nicole")), 0]
    slots = [i for i,v in enumerate(base) if i%2 or v]
    return {tuple(v+seq.count(i) for i,v in enumerate(base))
            for seq in itertools.combinations_with_replacement(slots,4-sum(base))}


def review_allocations(z,d,p,catalog,possible):
    team = p["team"]
    coverage = read(z,f"coverage/{team}.gz")
    selection = read(z,f"selection/{team}.gz")
    require(selection["team"] == coverage["team"] == team and selection["gold"] == coverage["gold"] == 4
            and selection["coverage"] == sha(z.read(f"coverage/{team}.gz")) and
            selection["proposals"] == coverage["source"] == sha(z.read(f"proposals/{team}.gz")) and
            coverage["engine"] == selection["engine"] == ENGINE, "allocation provenance")
    require(len(coverage["groups"]) == len(selection["groups"]) == len(possible) and
            coverage["quotas"] == [512,24,6] and coverage["runs"] == [4,16,64] and
            d["race"] == selection["counts"] == [96,384,1024] and len(p["splits"]) == len(possible) and
            selection["at"] == p["lockedAt"] <= p["at"] and
            set(selection["seeds"]).isdisjoint(set(coverage["seeds"])) and
            p["seed"] not in selection["seeds"] + coverage["seeds"], "selection settings")
    require(p["covered"] == coverage["samples"] == len(possible)*(512*4+24*16+6*64), "coverage budget")
    pending = possible.copy()
    runs = 0
    def rank(stage):
        return sorted((i for i,v in enumerate(stage) if v[-1]), key=lambda i:-stage[i][0])
    candidates = []
    weapon_pools = {}
    for g,r in zip(coverage["groups"],selection["groups"]):
        cost = tuple(g["budget"])
        require(cost in pending and cost == tuple(r["budget"]), "duplicate paid configuration")
        pending.remove(cost)
        require(len(g["plans"]) == 512 and len(g["stages"]) == 3 and 0 < g["starts"] <= 128,
                "incorrect search depth")
        require(len(set(map(str,g["plans"]))) == 512, "repeated allocation proposal")
        paid = cost[1] > 0
        weapons = {plan[0][0][1] for plan in g["plans"]}
        require(len(weapons)==10 and ("surfsup" in weapons)==paid and
                weapons==weapon_pools.setdefault(paid,weapons), "incomplete catalyst coverage")
        eligible = set(range(512))
        for stage,num in zip(g["stages"],coverage["quotas"]):
            used = {item[0] for item in stage}
            require(len(used) == len(stage) == num and used<=eligible, "allocation selection")
            eligible = {t[0] for t in stage if t[-1]}
        ids = [t[0] for t in sorted(g["stages"][-1],key=lambda row:-row[1]) if t[-1]]
        require(ids and ids == g["rank"] and r["plans"][0] == g["plans"][ids[0]], "wrong allocation winner")
        for plan in itertools.chain(g["plans"],r["plans"]):
            require(four_cost(plan[0],team,catalog)==cost,"allocation drift")
        require(len(r["plans"]) == len(r["screen"]) and rank(r["screen"])[:3] == r["slots"] and
                set(r["slots"])<=set(r["ids"]) and
                len(r["second"]) == len(r["ids"]) == len(set(r["ids"])) and
                r["ids"][rank(r["second"])[0]] == r["finalist"], "shortlist selection")
        runs += len(r["plans"])*96 + len(r["ids"])*384
        candidates.append(r["plans"][r["finalist"]])
    require(len(weapon_pools)==2 and not weapon_pools[True].intersection(weapon_pools[False]),
            "free and premium catalysts overlap")
    require(not pending and len(selection["locked"])==len(possible) and
            runs+len(selection["final"])*1024 == selection["samples"] == p["select"], "race budget")
    require(p["splits"] == [f"split{i+1}" for i in range(len(possible))] and
            p["arms"]["best"] == p["arms"][p["pick"]] == p["arms"]["split1"], "selection changed")
    for tag in ("original","guided","tune","deep"):
        a = p["arms"].get(tag)
        if a:
            candidates.append([a["members"],a["rotation"]])
    nominees = []
    for tag in p["splits"]:
        row=p["arms"][tag]
        plan=[row["members"],row["rotation"]]
        require(plan in candidates and row["script"] in selection["final"], "proposal provenance")
        nominees.append(plan)
    require(nominees == selection["locked"] and
            {tuple(p["arms"][tag]["payment"]) for tag in p["splits"]} == possible, "omitted allocation")
    # The only eligible non-allocation finalists are pre-existing anchors.
    aliases = {r["script"]:tuple(r["payment"]) for r in p["arms"].values()}
    scores = selection["final"]
    picked = {}
    for h in sorted((x for x in scores if scores[x][-1]),key=lambda x:-scores[x][0]):
        if h in aliases:
            picked.setdefault(aliases[h],h)
    require(list(picked.values()) == [p["arms"][tag]["script"] for tag in p["splits"]],
            "ranking changed after verification")


def four_check(z):
    d = table(z,"four.json")
    n = 2048
    require(d["gold"] == 4 and d["n"] == n and d["version"] == "four-focus-1" and
            d["kind"] in ("deep", "review") and d["replay"] >= 4 and len(d["points"]) == 7 and
            {p["team"] for p in d["points"]} == TEAMS, "wrong four-gold coverage")
    cfg = table(z,"settings.json")
    require(cfg["depth"] == 32768 and cfg["rounds"] == 64 and not cfg["pilot"] and
            cfg["jointWidth"] == 16384 and cfg["mode"] == "polish", "wrong deep settings")
    with ZipFile(ROOT/"evidence"/"stage3Archive.zip") as primary:
        catalog = read(primary,"catalog.json")
    tests = list(samples(z))
    raw = {(r["team"],r["id"]): r for r in tests}
    require(len(tests) == len(raw) == d["samples"]//n and len(raw)*n == d["samples"],
            "sample accounting")
    for p in d["points"]:
        k = p["team"]
        possible = four_spending(k)
        a = p["arms"]
        m = read(z,"proposals/"+k+".gz")
        w = p["work"]
        require(m["team"] == k and m["gold"] == p["gold"] == 4 and
                m["tempo"] == cfg["tempo"] and not m["pilot"] and
                len(m["stages"]) == 4 and len(m["curve"]) == 64 and len(m["stages"][0]) == 32768 and
                w["samples"] == m["samples"]+m["probes"] and m["arms"] == 20 and
                m["samples"] == sum(len(s)*n for s,n in zip(m["stages"],(2,6,12,48))) and
                m["proposed"] == 32768 and m["scored"] == w["scored"] == 65536 and
                sum(m["acquired"].values()) == 32768-32768//10, "incomplete depth")
        expenses = [four_cost(b,k,catalog) for b in m["members"]]
        stages = []
        for j,stage in enumerate(m["stages"]):
            ids = {(i,r) for i,r,*_ in stage}
            require(len(ids)==len(stage) and all(0<=i<len(m["members"]) and 0<=r<len(m["rotations"])
                                                for i,r in ids), "missing depth or repeated plan")
            prices = {expenses[i] for i,r in ids}
            catalysts = {m["members"][i][0][1] for i,r in ids}
            require(w["stages"][j] == [len(stage),len(prices),len(catalysts)] and
                    (j or len(catalysts)==20) and prices <= possible and
                    (not j or ids<=stages[2 if j==3 else 0]), "stage summary")
            stages.append(ids)
        i,j,*_ = max((x for x in m["stages"][-1] if x[-1]),key=lambda v:v[2])
        require([a["deep"]["members"],a["deep"]["rotation"]] == m["options"][0] ==
                [m["members"][i],m["rotations"][j]], "wrong deep nominee")
        source = {key:(raw[k,v["script"]]) for key,v in a.items()}
        ids = {row["id"] for row in source.values()}
        require(len(ids)*n == p["samples"], "team sample count")
        for label, arm in a.items():
            row = source[label]
            require(row["gold"] == 4 and row["seed"] == p["seed"] and row["n"] == arm["n"] == n and
                    sha(row["config"].replace("iteration=2048 ","iteration=1 ",1).encode()) == arm["script"]
                    and four_cost(arm["members"],k,catalog) == tuple(arm["payment"]), "wrong plan")
            near(stats.fmean(row["values"]),arm["mean"])
            near(1.96*stats.stdev(row["values"])/math.sqrt(n),arm["half"])
            near(sum(arm["units"]),arm["mean"],.004)
            lines = row["config"].splitlines()
            for pos, (actor,build) in enumerate(zip(["yanfei",*ROSTERS[k],"nicole"],arm["members"])):
                c,weapon,ref,art,mains,rolls,lvl = build
                stats_text = physical(tuple(mains),tuple(map(tuple,rolls)))
                require(lines[3+pos*4:7+pos*4] == [
                    f"{actor} char lvl=90/90 cons={c} talent=10,10,10;",
                    f'{actor} add weapon="{weapon}" refine={ref} lvl=90/90;',
                    f'{actor} add set="{art}" count=4;',
                    f"{actor} add stats {stats_text};"], "rendered build mismatch")
        base = "deep" if d["kind"] == "deep" else "best"
        require(set(p["changes"]) == a.keys()-{base}, "contrast coverage")
        for label, result in p["changes"].items():
            paired(source[base]["values"],source[label]["values"],result)
        for h in ids:
            raw.pop((k,h))
        if d["kind"] == "review":
            review_allocations(z,d,p,catalog,possible)
    require(not raw, "unexplained verification run")
    return len(tests),len(tests)*n


def four_cross(z):
    """Verify the frozen 4-gold interventions against the locked finalists."""
    d = table(z, "four-cross.json")
    n = 1024
    require(d["version"] == "four-cross-1" and d["gold"] == 4 and d["n"] == n and
            d["replay"] >= 4 and len(d["points"]) == 7 and
            {q["team"] for q in d["points"]} == TEAMS, "incomplete controls")
    with ZipFile(ROOT/"evidence"/"reviewFour.zip") as parent:
        base = table(parent,"four.json")
        locked = {q["team"]:q for q in base["points"]}
    with ZipFile(ROOT/"evidence"/"stage3Archive.zip") as primary:
        catalog = read(primary,"catalog.json")
    require(d["seedSpace"] == base["seedSpace"] and base["kind"] == "review", "different parent")
    tests = list(samples(z))
    raw = {(r["team"],sha(r["config"].encode())):r for r in tests}
    require(len(tests) == len(raw) and len(tests)*n == d["samples"], "duplicate control or count")
    controls_check(d["points"],raw,locked,catalog)
    return len(tests),len(tests)*n


def controls_check(points,raw,locked,catalog):
    n = 1024
    for p in points:
        team = p["team"]
        rep = locked[team]
        a = p["arms"]
        h = {key:v["id"] for key,v in a.items()}
        expected = {"guided","newGear","newMoves","base","az","two",*(f"e{i}" for i in range(8))}
        if set(ROSTERS[team]) & {"qingping","pingmo"}:
            expected.add("five")
        if team == "lily":
            expected.update({"spear","sword","both","noStop"})
        require(a.keys() == expected and p["gold"] == 4 and p["n"] == n and
                p["seed"] != rep["seed"] and p["samples"] == n*len(set(h.values())) and
                len(p["labels"]) == 8 and 0 <= p["active"] <= 7 and
                h["e"+str(p["active"])] == h["base"], "incorrect controls")
        entries = {tag:raw[team,fp] for tag,fp in h.items()}
        for tag,field,source in (("guided","old","guided"),("base","baseline","best")):
            arm = rep["arms"][source]
            script = entries[tag]["config"].replace("iteration=1024 ","iteration=1 ",1)
            require(sha(script.encode()) == arm["script"] == p[field] and
                    entries[tag]["plan"] == [arm["members"],arm["rotation"]], "incumbent changed")
        equip, actions = entries["base"]["plan"]
        old_eq, old_actions = entries["guided"]["plan"]
        require(entries["newGear"]["plan"] == [equip,old_actions] and
                entries["newMoves"]["plan"] == [old_eq,actions], "incorrect crossover")
        require(len(actions) >= 18 and (1+(actions[11]-1)%7 if actions[11] else 0) == p["active"],
                "wrong second E")
        for j,tag in enumerate(("az","two")):
            target = actions[:]
            target[7] = j
            target[17:] = [j]*(len(actions)-17)
            require(entries[tag]["plan"] == [equip,target], "altered AZ control")
        for i in range(8):
            target = actions[:]
            target[11] = max(0,(actions[11]-1)//7)*7+i if i else 0
            if i and not actions[11] and not actions[14] and len(actions) < 19:
                target[14] = len(actions)-16
            require(entries[f"e{i}"]["plan"] == [equip,target], "altered second E control")
        if "five" in expected:
            script = entries["base"]["config"].replace("particles=4,", "particles=5,")
            require(script != entries["base"]["config"] and script == entries["five"]["config"] and
                    entries["five"]["plan"] == [equip,actions], "altered particle control")
        if team == "lily":
            target = actions[:]
            target[15] = 0
            require(entries["noStop"]["plan"] == [equip,target], "altered exit")
            for tag,indices in (("spear",(1,)),("sword",(2,)),("both",(1,2))):
                before = [b[:] for b in equip]
                for i in indices:
                    before[i][1:3] = old_eq[i][1:3]
                require(entries[tag]["plan"] == [before,actions], "altered weapon control")
        for tag,r in entries.items():
            v = a[tag]
            require(r["script"] == h[tag] and r["seed"] == p["seed"] and r["gold"] == 4 and
                    r["n"] == v["n"] == n and r["engine"] == ENGINE and
                    r["particles"] == (5 if tag == "five" else 4), "control record mismatch")
            four_cost(r["plan"][0],team,catalog)
            near(stats.fmean(r["values"]),v["mean"])
            near(1.96*stats.stdev(r["values"])/math.sqrt(n),v["half"])
            near(sum(v["units"]),v["mean"],.004)
            paired(r["values"],entries["base"]["values"],v["delta"])
        # Average the two possible orders of changing gear and rotation.
        x,y,u,v = [entries[s]["values"] for s in ("guided","newMoves","newGear","base")]
        vectors = defaultdict(list)
        for old,moves,gear,new in zip(x,y,u,v):
            for col,diff in dict(total=new-old,gearOnly=gear-old,movesOnly=moves-old,
                                 interaction=new-moves-gear+old,
                                 gear=((gear-old)+(new-moves))/2,moves=((moves-old)+(new-gear))/2,
                                 gearLast=new-moves,movesLast=new-gear).items():
                vectors[col].append(diff)
        require(vectors.keys() == p["factors"].keys(), "missing factors")
        for col,values in vectors.items():
            report = p["factors"][col]
            mu = stats.fmean(values)
            half = 1.96*stats.stdev(values)/math.sqrt(n)
            near(report[0],mu)
            near(report[1],half)
            near(report[2],mu/stats.fmean(x),1e-8)
            require(report[3] == ("same" if not any(values) else "up" if mu > half else
                                  "down" if mu < -half else "uncertain"), "wrong factor conclusion")
        for fp in set(h.values()):
            raw.pop((team,fp))
    require(not raw, "unreported interventions")


def speed_rounds(z,p,parent,catalog):
    """Reconstruct budget checks and shortlist membership for both optimizers."""
    meta, train = p["settings"],p["training"]
    team = p["team"]
    anchor = parent["arms"]["best"]
    payment = tuple(anchor["payment"])
    root = [anchor["members"],anchor["rotation"]]
    sizes = (192,16,4)
    n = (4,16,96)
    width=train["width"]
    require(meta["root"]==anchor["script"] and meta["team"]==team and meta["engine"]==ENGINE and
            tuple(meta["payment"])==payment and meta["gold"]==4 and meta["version"]=="four-local-1" and
            tuple(meta["race"])==n and tuple(meta["sizes"])==sizes and meta["width"]==1280 and
            meta["rounds"]==12 and meta["starts"]==4 and meta["shared"]==96 and
            meta["styles"]==["direct","online"] and meta["marks"]==[1,3,6,12] and
            meta["panels"]==sha(z.read("base.json")) and meta["hidden"]==24 and meta["replicas"]==2 and
            train["params"]==(width+2)*24+1 and train["preselected"]==11*(1280-96) and
            train["trained"]==11*192 and train["perSearch"]==16896 and width>100,"wrong network design")
    def seed(*rest):
        pieces=[meta["seedSpace"],meta["version"],team,4,*rest]
        return int(sha(json.dumps(pieces,separators=(",",":")).encode())[:12],16)
    def winners(rows, keep, count):
        order = [r[0] for r in sorted(rows,key=lambda s:-s[1]) if r[2]]
        return list(dict.fromkeys([*keep,*order]))[:count]
    budget = 0
    pending = {v for v in z.namelist() if v.startswith("rounds/"+team+"/")}
    tracks = {"anchor":root}
    final = {"anchor":root}
    round_seeds = set()
    for rep in range(4):
        first_pool = None
        for style in meta["styles"]:
            lane=style+str(rep)
            prev=[root]
            for step in range(12):
                side = style if step else "shared"
                path = f"rounds/{team}/{rep}-{side}-{step+1:02}.gz"
                rec=read(z,path)
                row=rec["row"]
                selection=row["selection"]
                plans=row["plans"]
                require(rec["meta"]==meta and rec["style"]==side and rec["step"]==step and
                        rec["seed"]==rep and rec["seconds"]==train["seconds"][lane][step] and
                        selection["pool"]==seed("pool",rep,step) and
                        row["seeds"]==[seed("race",rep,step,i) for i in range(3)] and
                        len(plans)==len(row["groups"])==192 and plans[0]==prev[0] and root in plans and
                        len({str(q) for q in plans})==192 and len(row["race"])==3,"missing trial")
                round_seeds.update(row["seeds"])
                if step==1:
                    if first_pool is None:
                        first_pool=selection["digest"],plans[:96]
                    require(first_pool==(selection["digest"],plans[:96]),"unequal first online proposals")
                for plan in plans:
                    require(four_cost(plan[0],team,catalog)==payment,"changed payment within optimizer")
                used=selection["indices"]
                require(len(used)==len(set(used))==192 and min(used)>=0 and max(used)<1280 and
                        used[:96]==list(range(96)), "unbalanced selection")
                if style=="online" and step:
                    require(selection["width"]==width and selection["train"]==step*192,"future signal")
                else:
                    require(not selection["train"] and not selection["width"] and
                            used==list(range(192)), "changed non-neural baseline")
                keep=list(dict.fromkeys([0,plans.index(root)]))
                ids=list(range(192))
                for j,scores in enumerate(row["race"]):
                    require(len(scores)==sizes[j] and [s[0] for s in scores]==ids and
                            all(0<v<1e10 and 0<=success<=hits for _,v,hits,success,q in scores),"stage failed")
                    if j<2:
                        ids=winners(scores,keep,sizes[j+1])
                if path in pending:
                    budget+=sum(len(r)*c for r,c in zip(row["race"],n))
                    pending.remove(path)
                require(row["order"]==winners(row["race"][-1],[],4),"different final action")
                prev=[plans[i] for i in row["order"]]
                if step+1 in meta["marks"]:
                    tracks[lane+"-"+str(step+1)]=prev[0]
            final[lane]=prev[0]
    require(not pending and budget==train["spent"]==92*1408 and len(round_seeds)==144,
            "wrong number of training trials")
    return tracks,final,round_seeds


def speed(z):
    d=table(z,"four-speed.json")
    require(d["version"]=="four-speed-1" and d["gold"]==4 and d["replay"]>=4 and
            len(d["points"])==2 and {q["team"] for q in d["points"]}=={"oracle","lily"},
            "local comparison scope")
    with ZipFile(ROOT/"evidence"/"reviewFour.zip") as primary:
        require(sha(b"["+primary.read("four.json")+b"]")==d["previous"],"different comparison root")
        root=table(primary,"four.json")
        parent={q["team"]:q for q in root["points"]}
    with ZipFile(ROOT/"evidence"/"stage3Archive.zip") as primary:
        catalog=read(primary,"catalog.json")
    logs=list(samples(z))
    all_rows={(r["team"],r["test"],r.get("id",r.get("script"))):r for r in logs}
    require(len(logs)==len(all_rows),"reused record")
    runs=sum(r["n"] for r in logs)
    total=0
    for p in d["points"]:
        k=p["team"]
        old=parent[k]
        anchor=old["arms"]["best"]
        q,curve,pick,cross=p["review"],p["curve"],p["pick"],p["cross"]
        tracks,final,seen=speed_rounds(z,p,old,catalog)
        require(p["gold"]==q["gold"]==cross["gold"]==4 and k==q["team"]==cross["team"] and
                q["lockedAt"]<=q["at"]<=d["at"] and pick["n"]==512 and curve["n"]==1024 and
                cross["n"]==1024 and d["seedSpace"]==root["seedSpace"]==p["settings"]["seedSpace"],
                "incorrect validation inputs")
        seeds={stage:x["seed"] for stage,x in zip(("pick","curve","confirm","controls"),(pick,curve,q,cross))}
        require(len(set(seeds.values()))==4 and set(seeds.values()).isdisjoint(seen|{old["seed"]}),
                "test seeds not independent")
        invoices=Counter()
        used=set()
        def fetch(test,h,plan):
            key=(k,test,h)
            entry=all_rows[key]
            cfg=entry["config"]
            n={"pick":512,"curve":1024,"confirm":2048}[test]
            require(entry["seed"]==seeds[test] and entry["n"]==n and entry["gold"]==4 and
                    sha(cfg.replace(f"iteration={n} ","iteration=1 ",1).encode())==h,"wrong script")
            if key not in used:
                invoices[test]+=n
                used.add(key)
            four_cost(plan[0],k,catalog)
            lines=cfg.splitlines()
            for i,(name,m) in enumerate(zip(["yanfei",*ROSTERS[k],"nicole"],plan[0])):
                c,w,r,art,mains,rolls,lvl=m
                stats_text=physical(tuple(mains),tuple(map(tuple,rolls)))
                require(lines[3+4*i:7+4*i]==[f"{name} char lvl=90/90 cons={c} talent=10,10,10;",
                        f'{name} add weapon="{w}" refine={r} lvl=90/90;',
                        f'{name} add set="{art}" count=4;',f"{name} add stats {stats_text};"],
                        "simulation used the wrong build")
            return entry["values"]
        require(pick["ids"].keys()==final.keys() and pick["ids"]["anchor"]==anchor["script"],
                "missing optimizer run")
        results={name:fetch("pick",pick["ids"][name],plan) for name,plan in final.items()}
        for name,v in results.items():
            near(stats.fmean(v),pick["scores"][name])
            paired(v,results["anchor"],pick["changes"][name])
        chosen=max(results,key=lambda key:stats.fmean(results[key]))
        if pick["changes"][chosen][0]<=pick["changes"][chosen][1]:
            chosen="anchor"
        require(pick["tag"]==chosen and pick["ids"][chosen]==q["arms"]["best"]["script"],
                "winner changed after lock")
        control=fetch("curve",anchor["script"],tracks["anchor"])
        near(curve["base"],stats.fmean(control))
        require(len(curve["records"])==16 and len(curve["summary"])==4,"missing learning curve")
        for i,row in enumerate(curve["records"]):
            rep,mark=divmod(i,4)
            step=(1,3,6,12)[mark]
            require((row["rep"],row["round"])==(rep,step),"learning curve order")
            samples_by_style=[]
            for style in ("direct","online"):
                code=style+str(rep)
                h=row[style+"Id"]
                if step==12:
                    require(pick["ids"][code]==h,"changed nominee")
                v=fetch("curve",h,tracks[code+"-"+str(step)])
                samples_by_style.append(v)
                near(stats.fmean(v),row[style])
                paired(v,control,row[style+"Gain"])
            paired(samples_by_style[1],samples_by_style[0],row["difference"])
            if step==1:
                require(row["directId"]==row["onlineId"],"unshared initial measurements")
        for i,row in enumerate(curve["summary"]):
            step=(1,3,6,12)[i]
            require(row["round"]==step and row["budget"]==step*1408,"learning curve cost")
            checkpoints=curve["records"][i::4]
            for code in ("direct","online"):
                near(stats.median(x[code] for x in checkpoints),row[code])
            for fn,tag in ((stats.median,"median"),(stats.fmean,"average")):
                near(fn(x["difference"][2] for x in checkpoints),row[tag],1e-8)
        arms=q["arms"]
        require(arms.keys()==old["arms"].keys()|{"incumbent"} and
                arms["incumbent"]["script"]==anchor["script"] and arms["best"]==arms["split1"] and
                arms["best"]["payment"]==anchor["payment"] and
                [arms["best"]["members"],arms["best"]["rotation"]]==final[chosen] and
                q["splits"]==old["splits"] and q["changes"].keys()==arms.keys()-{"best"},
                "wrong locked allocation or incomplete controls")
        for tag in old["arms"].keys()-{"best","split1"}:
            require(arms[tag]["script"]==old["arms"][tag]["script"],"unrelated setup changed")
        finals={}
        for tag,arm in arms.items():
            values=fetch("confirm",arm["script"],[arm["members"],arm["rotation"]])
            require(arm["n"]==2048 and sum(arm["payment"])==4 and
                    four_cost(arm["members"],k,catalog)==tuple(arm["payment"]),"wrong budget")
            near(stats.fmean(values),arm["mean"])
            near(1.96*stats.stdev(values)/math.sqrt(2048),arm["half"])
            near(sum(arm["units"]),arm["mean"],.004)
            finals[tag]=values
        for tag,gain in q["changes"].items():
            paired(finals["best"],finals[tag],gain)
        require(all_rows[k,"confirm",arms["best"]["script"]]["config"]==p["script"] and
                invoices["confirm"]==q["samples"],"wrong public script")
        extra={}
        for key in list(all_rows):
            if key[0]==k and key[1]=="controls":
                extra[k,key[2]]=all_rows.pop(key)
        invoices["controls"]=sum(r["n"] for r in extra.values())
        require(invoices["controls"]==cross["samples"],"wrong control count")
        controls_check([cross],extra,{k:q},catalog)
        require(p["cost"]==invoices and p["samples"]==sum(invoices.values())+p["training"]["spent"],
                "training or validation counted twice")
        total+=p["samples"]
        for key in used:
            all_rows.pop(key)
    require(not all_rows and total==d["samples"]==runs+2*92*1408,"unaccounted local measurement")
    return len(logs),runs


def explain(z):
    """Rebuild the 16 scripts, then evaluate Shapley values by subset size, not by order."""
    d=table(z,"four-explain.json")
    n=2048
    require(d["version"]=="four-explain-1" and d["n"]==n and d["gold"]==4 and d["replay"]>=4 and
            d["samples"]==28*n and len(d["points"])==2 and
            {p["team"] for p in d["points"]}=={"oracle","lily"},"incomplete factorial")
    with ZipFile(ROOT/"evidence"/"localFour.zip") as parent:
        require(d["source"]==sha(b"["+parent.read("four-speed.json")+b"]"),"changed endpoints")
        base=table(parent,"four-speed.json")
        reviews={p["team"]:p["review"] for p in base["points"]}
        finals={(r["team"],r["id"]):r for r in samples(parent) if r["test"]=="confirm"}
    require(d["seedSpace"]==base["seedSpace"],"changed randomness")
    records=list(samples(z))
    raw={(r["team"],r["mask"]):r for r in records}
    require(len(raw)==len(records)==28,"unexpected number of combinations")
    for p in d["points"]:
        team=p["team"]
        q=reviews[team]
        old,new=[q["arms"][t] for t in ("incumbent","best")]
        axes=[j for j in range(4) if old["members"][j]!=new["members"][j]]
        require(len(axes)==3 and axes+[4]==p["axes"] and old["rotation"]!=new["rotation"] and
                old["payment"]==new["payment"] and
                all(x[:5]==y[:5] and x[-1]==y[-1]==90 for x,y in zip(old["members"],new["members"])) and
                p["gold"]==4 and p["orders"]==24 and p["seed"]==q["seed"] and
                p["samples"]==14*n and p["n"]==n and len(p["arms"])==16 and
                len(p["average"])==len(p["remove"])==4,"unexpected change dimensions")
        endpoints={i:finals[team,a["script"]] for i,a in [(0,old),(15,new)]}
        scripts=[r["config"].splitlines(keepends=True) for r in endpoints.values()]
        require(scripts[0][:3]==scripts[1][:3],"different simulation settings")
        values=[]
        for mask,a in enumerate(p["arms"]):
            r=endpoints[mask] if mask in endpoints else raw.pop((team,mask))
            active={v for j,v in enumerate(p["axes"]) if (1<<j)&mask}
            lines=scripts[0][:3]
            for i in range(4):
                lines+=scripts[int(i in active)][3+4*i:7+4*i]
            lines+=scripts[int(4 in active)][19:]
            cfg="".join(lines)
            require(cfg==r["config"] and r["seed"]==p["seed"] and r["n"]==n and r["gold"]==4 and
                    r["id"]==a["script"]==sha(cfg.replace("iteration=2048 ","iteration=1 ",1).encode()),
                    "wrong intervention or seed")
            v=r["values"]
            near(a["mean"],stats.fmean(v))
            near(a["half"],1.96*stats.stdev(v)/math.sqrt(n))
            near(sum(a["units"]),a["mean"],.004)
            values.append(v)
            paired(v,values[0],a["delta"])
        require(len({a["script"] for a in p["arms"]})==16 and
                p["arms"][-1]["delta"]==q["changes"]["incumbent"],"endpoint discrepancy")
        totals=[0.0]*n
        for i in range(4):
            bit=1<<i
            paired(values[15^bit],values[15],p["remove"][i])
            effect=[0.0]*n
            for mask in range(16):
                if mask&bit:
                    continue
                weight=1/(4*math.comb(3,mask.bit_count()))
                for j,(a,b) in enumerate(zip(values[mask],values[mask|bit])):
                    effect[j]+=(b-a)*weight
            paired([x+y for x,y in zip(values[0],effect)],values[0],p["average"][i])
            totals=[x+y for x,y in zip(totals,effect)]
        for a,b,c in zip(values[0],values[-1],totals):
            near(b-a,c,1e-5)
    require(not raw,"unmapped interventions")
    return len(records),len(records)*n


def verify(path):
    with ZipFile(path) as z:
        names = set(z.namelist())
        require(len(names) == len(z.namelist()) and z.testzip() is None, "duplicate or corrupt evidence")
        for key, check in [
            ("metrics.json", book),
            ("four.json", four_check),
            ("four-speed.json", speed),
            ("four-explain.json", explain),
            ("four-cross.json", four_cross),
            ("direct.json", direct),
            ("bridge.json", cross_ladder),
            ("profile.json", profile),
            ("cross.json", crossing),
            ("clock.json", clock),
            ("effects.json", effects),
            ("ally.json", ally),
            ("study.json", head_to_head),
            ("joint.json", lambda x: head_to_head(x, "joint.json")),
            ("hashes.json", atlas),
            ("axes.json", axes),
            ("supply.json", supply),
            ("crit.json", crit),
            ("weapons.csv", catalysts),
            ("results.csv", follow),
        ]:
            if key in names:
                return check(z)
    raise ValueError(f"Unsupported evidence {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="*", help="Select archive filenames. The default checks every archive.")
    args = parser.parse_args()
    entries = (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    sums = {Path(name).name: digest for digest, name in (t.split("  ", 1) for t in entries)}
    files = {path.name: path for path in (ROOT / "evidence").glob("*.zip")}
    require(files.keys() == sums.keys() and len(sums) == len(entries) > 0, "evidence index does not match")
    for name in args.archives or sorted(sums):
        path = files[name]
        require(index(path) == sums[name], "SHA-256 mismatch for " + name)
        try:
            records, rows = verify(path)
        except Exception as e:
            raise ValueError(f"Failed {name}: {e}") from e
        print(f"{name:<24} {records:>6,} records   {rows:>10,} per-run values   OK")


if __name__ == "__main__":
    main()
