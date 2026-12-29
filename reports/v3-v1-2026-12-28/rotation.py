"""Compare mixed openers and follow-ups without touching the V1 team setup."""

import argparse
import json
from types import SimpleNamespace

from hutao import DIR as OPENER
from hutao import ORIG, SEP, START, THREE, make_candidates
from measure import BY_KEY, INPUT, WORK, parallel, read, run, save, stable_seed

from tools.dps.campaign.live.composer import Sequence, Writer, collapse, hutao

DIR = WORK / "rotation"
END = "  } else { hutao attack:2; }"


def variants(d, op):
    base = d["script"]
    key = d["team"]
    team = BY_KEY[key]
    plunge = key == "plum"
    plan = SimpleNamespace(members=[SimpleNamespace(cons=d["members"][0]["cons"])])
    first = make_candidates(d)
    best = op["choice"]
    initial = base.split("  if .hutao.skill.ready {")[0]
    rest = base.split(END)[1]
    scripts = {ORIG: base, best: first[best]}
    top = sorted(op["refine"], key=op["refine"].get, reverse=True)
    for name in [THREE, *top[:2]]:
        src = first[name]
        before, body = src.split(SEP)
        # Cut at the first follow-up after the three opening discharges.
        parts = body.split(START, 4)
        assert len(parts) == 5
        head = before + SEP + START.join(parts[:4])
        assert head.endswith("  }\n")
        for title, right, ending in (
            [("AZ跳落", 2, 3), ("2AZ跳落", 3, 0), ("A跳落", 5, 3), ("AZ闪/跳", 0, 0)]
            if plunge
            else [("AZ闪/跳", 0, 0), ("2AZ闪/跳", 1, 0), ("AZ缺水补A", 7, 0), ("2AZ闪/跳接Q", 1, 3)]
        ):
            w = Writer(team, plan, 4, Sequence(342, 1 if plunge else 2, 0, right, 7, ending))
            hutao(w)
            lines = "".join("  " + s + "\n" for s in w.lines)
            tail = START + lines.split(SEP)[1].split(START, 4)[4]
            assert tail.endswith(END + "\n")
            combo = head + tail.rstrip("\n") + rest
            if combo not in scripts.values():
                scripts[name + "，后续" + title] = combo
    # Try alternative charged cancels and the first input after each plunge.
    for start, how, right, end in (
        [
            (342, 2, 2, 3),
            (342, 1, 5, 0),
            (342, 2, 5, 0),
            (342, 1, 7, 3),
            (342, 1, 4, 0),
            (336, 1, 5, 3),
            (285, 1, 4, 3),
            (228, 1, 4, 3),
            (342, 2, 1, 0),
            (342, 0, 4, 0),
        ]
        if plunge
        else [
            (342, 1, 1, 0),
            (342, 3, 1, 0),
            (342, 0, 0, 0),
            (342, 1, 2, 3),
            (342, 3, 7, 0),
            (342, 2, 2, 0),
            (342, 2, 1, 4),
            (342, 2, 0, 4),
        ]
    ):
        w = Writer(team, plan, 4, Sequence(start, how, 0, right, 7, end))
        hutao(w)
        combo = initial + "\n".join("  " + s for s in w.lines) + rest
        if combo not in scripts.values():
            scripts[collapse(w.names)] = combo
    for name, s in scripts.items():
        assert s.startswith(initial) and s.endswith(END + rest)
        assert s.count("hutao skill;") == 1 and s.count("{") == s.count("}")
    return scripts


def trial(file):
    dest = DIR / (file.stem + ".gz")
    if dest.exists():
        return
    opfile = OPENER / dest.name
    if not opfile.exists():
        return
    op = read(opfile)
    d = json.loads(file.read_bytes())
    key, g = d["team"], d["gold"]
    seeds = [stable_seed("qixuan-v1-v3", key, g, kind) for kind in ["tail", "tail-review", "holdout"]]
    assert seeds[-1] == op["seeds"][-1] and not set(seeds[:2]) & set(op["seeds"])
    scripts = variants(d, op)
    scores = {name: run(d, "v3", script, 10, seeds[0], False) for name, script in scripts.items()}
    finalists = list(dict.fromkeys([ORIG, op["choice"], *sorted(scores, key=scores.get, reverse=True)[:4]]))
    check = {name: run(d, "v3", scripts[name], 48, seeds[1], False) for name in finalists}
    best = max(check, key=check.get)
    result = {"team": key, "gold": g, "seeds": seeds, "screen": scores, "refine": check, "choice": best}
    for old, script in make_candidates(d).items():
        if script == scripts[best] and (old == ORIG or old in op["confirm"]):
            result["confirm"] = old
            break
    else:
        result["confirm"] = run(d, "v3", scripts[best], 256, seeds[2])
    save(dest, result)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    DIR.mkdir(exist_ok=True)
    files = [p for p in INPUT.glob("*.json") if BY_KEY[p.stem.split("-")[0]].names[0] == "hutao"]
    files.sort(key=lambda p: (int(p.stem.split("-")[1]) != 4, int(p.stem.split("-")[1])))
    assert len(files) == 163
    for p in files:
        variants(json.loads(p.read_bytes()), {"choice": THREE, "refine": {THREE: 1, ORIG: 0}})
    while True:
        pending = [p for p in files if not (DIR / (p.stem + ".gz")).exists()]
        if not pending:
            break
        ready = [p for p in pending if (OPENER / (p.stem + ".gz")).exists()]
        if not ready:
            raise FileNotFoundError("Complete hutao.py before rotation.py")
        parallel(trial, ready, args.workers)
        print("remaining", len(pending) - len(ready), flush=True)
