"""Compare proposal methods on matched, fixed builds with fresh verification."""
import argparse
import itertools
import random
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/dps/campaign"))

import gold_range
import team_inputs
from policy_search import PolicySpace, Search, digest
from run import write


TEAMS = (
    "neuvillette furina fischl jean",
    "flins ineffa columbina sucrose",
    "hutao xingqiu yelan zhongli",
    "raidenshogun xingqiu bennett xiangling",
    "xiangling xingqiu bennett sucrose",
    "arlecchino bennett kaedeharakazuha yelan",
    "xiao faruzan furina xianyun",
    "zibai linnea columbina illuga",
)
SEEDS = (20261206, 20261207, 20261208)


def old_library(names, out):
    """Recover the pre-experiment --team inputs by removing only the new choices."""
    spec, profile = team_inputs.for_team(names)
    spec.pop("drivers", None)
    for slot, options in spec["slots"].items():
        for label in list(options):
            if slot == "order" and "-E-" in label:
                name = label.split("-E-")[0]
                previous = "-".join([n for n in names if n != name] + [name])
                if name == "raidenshogun" or label != f"{name}-E-{previous}":
                    del options[label]
            elif label.endswith("-wave") or label in ("plunge-window", "burst-window", "harvest-N3", "harvest-N5"):
                del options[label]
    spec["anchors"] = [a for a in spec["anchors"] if all(v in spec["slots"][k] for k, v in a.items())]
    spec["profile"] = names[0] + ".base.json"
    write(out / spec["profile"], profile)
    path = out / (names[0] + ".spec.json")
    write(path, spec)
    return path


def original_trials(space, rng):
    """Original single-investment order. All starts followed by shuffled single edits."""
    for r in space.anchors:
        yield space.base[:-1] + (r,)
    slots = list(space.policy_neighbors_by_slot(space.base))
    for options in slots:
        rng.shuffle(options)
    for row in itertools.zip_longest(*slots):
        yield from (c for c in row if c is not None)


def compare(space, args, db, pool, seed, adaptive):
    task = Search(space, args, db, pool)
    rng = random.Random(seed + space.cost(space.base))
    scores = task.measure([space.base], "screen", args.screen)
    if adaptive:
        batches = gold_range.rotation_batches(space, scores, 3, 24, rng)
    else:
        seen = {space.render(space.base, 1, 90, 1)}
        trials = []
        for c in original_trials(space, rng):
            cfg = space.render(c, 1, 90, 1)
            if cfg not in seen:
                seen.add(cfg)
                trials.append(c)
                if len(trials) == 24:
                    break
        batches = [trials]
    history = []
    for batch in batches:
        scores.update(task.measure(batch, "screen", args.screen))
        history.append(dict(trials=len(batch), validTotal=len(scores), best=max(map(sum, scores.values()))/2))
    if sum(h["trials"] for h in history) != 24 or len(scores) != 25:
        raise ValueError("Comparison requires the baseline and 24 distinct, valid trials")

    def rank(table):
        return sorted(table, key=lambda c: (-sum(table[c]), space.axes[-1][c[-1]]))

    selected = task.measure(rank(scores)[:3], "select", args.select)
    winner = rank(selected)[0]
    verified = task.measure([winner], "verify", args.verify)[winner]
    sd, warnings = [], []
    for seconds, drops in task.scenarios:
        cfg = space.render(winner, args.verify, seconds, drops)
        stats = task.cache["verify-" + digest(cfg.encode())]
        sd.append(stats["sd"])
        warnings.append(stats["warnings"])
    return dict(history=history, rotation=space.axes[-1][winner[-1]], means=verified,
                sd=sd, warnings=warnings, mean=sum(verified)/2,
                configSha256=digest(space.render(winner, 1, 90, 1).encode()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.set_defaults(workers=3, screen=16, select=120, verify=600, max_new_jobs=10000,
                        hours=1, timeout=60, gold_range="0,4")
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    result = dict(binarySha256=digest(args.binary.read_bytes()), screen=args.screen,
                  select=args.select, verify=args.verify, runs=rows)
    with ThreadPoolExecutor(args.workers) as pool:
        for team in TEAMS:
            names = tuple(team.split())
            profile = team_inputs.CURATED.get(names)
            current = team_inputs.PROFILES / profile if profile else None
            old = current or old_library(names, args.out)
            for seed in SEEDS:
                # Within a seed, share exactly matching batches across arms.
                # Each stage and each repetition has an independent cache.
                with closing(sqlite3.connect(args.out / f"{names[0]}-{seed}.sqlite3")) as db:
                    db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,summary TEXT,config TEXT,raw BLOB)")
                    row = dict(team=names, seed=seed)
                    baseline = None
                    for arm, spec in (("original", old), ("expanded", current), ("adaptive", current)):
                        space = PolicySpace(spec, [4], True, names)
                        cfg = space.render(space.base, 1, 90, 1)
                        if baseline is not None and cfg != baseline:
                            raise ValueError("Starting configurations differ across methods")
                        baseline = cfg
                        row[arm] = compare(space, args, db, pool, seed, arm == "adaptive")
                    rows.append(row)
                    write(args.out / "measurements.json", result)
                    print(names[0], seed, *(round(row[a]["mean"]) for a in ("original", "expanded", "adaptive")),
                          flush=True)


if __name__ == "__main__":
    main()
