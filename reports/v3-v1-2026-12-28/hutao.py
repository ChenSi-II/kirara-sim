"""Change only Hu Tao's opener. Keep teammates, gear, charged cancels and ending fixed."""

import argparse
import json
from collections import OrderedDict

from measure import BY_KEY, INPUT, WORK, parallel, run, save, stable_seed

DIR = WORK / "opener"
ORIG = "原手法"
THREE = "3AZ ×3"
FOUR = "4AZ ×3"
SEP = "  hutao skill;\n"
START = "  if .hutao.status.paramita > "
# All published Hu Tao builds have at least C1. Only the first three charged inputs can spend Shadows.
MOVES = {
    "1": "hutao attack, charge;",
    "2": "hutao attack:2, charge;",
    "3": "hutao attack:3, charge;",
    "4": "hutao attack:4, charge;",
    "a": "hutao attack:2, dash, attack, charge;",
    "b": "hutao attack, dash, attack:2, charge;",
}
LABELS = {"1": "AZ", "2": "2AZ", "3": "3AZ", "4": "4AZ", "a": "2A闪AZ", "b": "A闪2AZ"}
PATTERNS = [
    "333",
    "444",
    "222",
    "111",
    "233",
    "323",
    "332",
    "334",
    "343",
    "433",
    "a33",
    "b33",
    "3a3",
    "33a",
    "aaa",
    "bbb",
    "223",
    "331",
    "322",
    "311",
]


def label(key):
    if len(set(key)) == 1:
        return LABELS[key[0]] + " ×3"
    return " → ".join(LABELS[part] for part in key)


def make_candidates(d):
    assert d["members"][0]["name"] == "hutao" and d["members"][0]["cons"] >= 1
    base = d["script"]
    head, body = base.split(SEP)
    parts = body.split(START, 3)
    assert parts[0] == ""
    opens = []
    for i, part in enumerate(parts[1:]):
        lines = part.splitlines(keepends=True)
        assert lines[0] in ["24 {\n", "72 {\n"]
        end = 6 if lines[0].startswith("72") else 2
        assert "charge;" in lines[2 if end == 6 else 1]
        assert ("hutao jump;" in lines[end] or "hutao dash;" in lines[end]) and lines[end + 1] == "  }\n"
        opens.append("".join(lines[end : end + 2]))
        if i == 2:
            tail = "".join(lines[end + 2 :])
    assert tail and "wait(1)" in tail
    options = OrderedDict([(ORIG, base)])
    for key in PATTERNS:
        blocks = []
        for part, cancel in zip(key, opens):
            if part in "ab":
                move = (
                    "72 {\n  if .stam >= 23 && .hutao.dash.cd == 0 {\n  "
                    + MOVES[part]
                    + "\n  } else {\n  hutao attack:3, charge;\n  }\n"
                )
            else:
                move = "24 {\n  " + MOVES[part] + "\n"
            blocks.append(START + move + cancel)
        options[label(key)] = head + SEP + "".join(blocks) + tail
    return options


def trial(file):
    dest = DIR / (file.stem + ".gz")
    if dest.exists():
        return
    d = json.loads(file.read_bytes())
    key, g = d["team"], d["gold"]
    scripts = make_candidates(d)
    seeds = [stable_seed("qixuan-v1-v3", key, g, kind) for kind in ["opener", "finalists", "holdout"]]
    assert len(set(seeds)) == 3

    def measure(names, n, seed):
        lookup = {}
        scores = {}
        for name in names:
            code = scripts[name]
            if code not in lookup:
                lookup[code] = run(d, "v3", code, n, seed, False)
            scores[name] = lookup[code]
        return scores

    unique = list({v: k for k, v in reversed(list(scripts.items()))}.values())
    scores = measure(unique, 12, seeds[0])
    top = sorted(scores, key=scores.get, reverse=True)[:4]
    check = measure(list(dict.fromkeys([ORIG, THREE, *top])), 48, seeds[1])
    best = max(check, key=check.get)
    result = {
        "team": key,
        "gold": g,
        "seeds": seeds,
        "screen": scores,
        "refine": check,
        "choice": best,
        "confirm": {},
    }
    by_code = {}
    for name in dict.fromkeys([THREE, FOUR, best]):
        code = scripts[name]
        if code == d["script"]:
            result["confirm"][name] = ORIG
        elif code in by_code:
            result["confirm"][name] = by_code[code]
        else:
            result["confirm"][name] = run(d, "v3", code, 256, seeds[2])
            by_code[code] = name
    save(dest, result)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    files = [p for p in INPUT.glob("*.json") if BY_KEY[p.stem.split("-")[0]].names[0] == "hutao"]
    assert len(files) == 163
    DIR.mkdir(exist_ok=True)
    files.sort(key=lambda p: (int(p.stem.split("-")[1]) != 4, int(p.stem.split("-")[1])))
    for p in files:
        make_candidates(json.loads(p.read_bytes()))
    parallel(trial, files, args.workers)
