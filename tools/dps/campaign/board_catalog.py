"""Build the embedded dashboard catalog. No player input, server or saved campaign state."""
import argparse
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

import gold_range
import rotation_search
from board_pool import BOARD, BoardSpace, defaults, legal_weapons, lineups
from model import require

# The interactive campaign modules use sibling imports. The live evaluator uses package imports.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from campaign.live.engine import Bench, InvalidRotation, stable_seed

OUTPUT = BOARD / "catalog.json"


def score(pair):
    return 3 * pair[0] + pair[1]


def playable(sample):
    return all(m["skills"] + m["bursts"] >= 2 * sample["n"] for m in sample["members"])


def measure(bench, space, candidate, stage, counts, stats, c0=False):
    pair = []
    for drops, n in zip((1, 0), counts):
        config = space.render(candidate, n, 120, drops, c0)
        seed = stable_seed("board", space.names, stage, drops)
        sample = bench.run(config, n, seed, "")
        stats["runs"] += n
        if not playable(sample):
            raise InvalidRotation("Missing repeated member actions")
        pair.append(sample["mean"])
    return tuple(pair)


def finalists(bench, space, stats):
    rng = random.Random(stable_seed("board", space.names))
    scores = {}
    tried = set()

    def screen(candidates):
        for c in candidates:
            if c in tried:
                continue
            tried.add(c)
            if not legal_weapons(space.gear(c, 1)):
                stats["excluded_equipment"] += 1
                continue
            stats["candidates"] += 1
            if space.gear(c, 1) != space.gear(space.base, 1):
                stats["weapon_trials"] += 1
            if space.gear(c, 2) != space.gear(space.base, 2):
                stats["set_trials"] += 1
            try:
                scores[c] = measure(bench, space, c, "screen", (3, 1), stats)
            except InvalidRotation:
                stats["invalid"] += 1

    screen([space.base])
    screen([space.base[:-1] + (idx,) for idx in space.anchors[:5]])
    if not scores:
        return []
    screen(rotation_search.rotation_trials(space, scores, 1, 5, rng, tried))
    for _ in range(3):
        leader = max(scores, key=lambda c: score(scores[c]))
        screen(gold_range.joint_neighbors(space, [leader], 9, 1, rng, scores))
    shortlist = sorted(scores, key=lambda c: -score(scores[c]))[:3]
    if space.base in scores and space.base not in shortlist:
        shortlist.append(space.base)
    review = {}
    for candidate in shortlist:
        try:
            review[candidate] = measure(bench, space, candidate, "review", (10, 5), stats)
        except InvalidRotation:
            stats["invalid"] += 1
    return sorted(review, key=lambda c: -score(review[c]))


def rotation_anchor(names, script):
    # A guarded script can poll many times between driver combos. Use the
    # burst for burst stances and the skill for skill-driven damage windows.
    burst_drivers = {"xiao", "raidenshogun", "cyno", "noelle", "gaming", "zibai", "skirk",
                     "aratakiitto", "flins", "varesa", "mavuika", "kamisatoayaka"}
    return "burst" if names[0] in burst_drivers and names[0] + " burst" in script else "skill"


def complete_rotation(names, script, samples):
    windows = [w for sample in samples for w in sample.get("cycles", [])]
    openings = [w for w in windows if w["start"] == 0]
    if not openings:
        raise InvalidRotation("Missing opening sequence")
    # Use an observed combo from the editor build, including repeated Skills
    # and animation-dependent attacks. Never learn quotas from a player build.
    common = Counter(json.dumps(w["moves"], sort_keys=True) for w in openings)
    required = json.loads(common.most_common(1)[0][0])
    for name, moves in zip(names, required):
        if name == "fischl" and ".fischl.oz" in script:
            # Either cast maintains Oz. The simulator requires an actual cast.
            moves["skill"] = moves["burst"] = 0
        elif not moves["skill"] or (name + " burst" in script and not moves["burst"]):
            raise InvalidRotation("Opening lacks a scripted Skill or Burst")

    def full(w):
        return all(actual.get(key, 0) >= n for actual, goal in zip(w["moves"], required)
                   for key, n in goal.items())

    selected = min((w for w in windows if full(w)),
                   key=lambda w: (w["start"] == 0, abs(w["start"] + w["end"] - 120 * 60)))
    return required, selected


def verify(bench, space, c, stats):
    # Lock the route and equipment before both fresh batches. Count actual Bursts
    # per encounter since readiness guards can skip an entire cast.
    config = space.render(c, 1, 120, 1)
    rotation = space.rotation(c)
    anchor = rotation_anchor(space.names, rotation)
    samples = []
    for batch in range(2):
        seed = stable_seed("board", space.names, "holdout", batch)
        for i in range(12):
            sample = bench.run(config, 1, seed + i, "", cycles=anchor)
            stats["runs"] += 1
            if not playable(sample) or not sample.get("cycles"):
                raise InvalidRotation("Missing member in holdout")
            samples.append(sample)
    required, window = complete_rotation(space.names, rotation, samples)
    mean = math.fsum(s["mean"] for s in samples) / len(samples)
    stress = bench.run(space.render(c, 12, 120, 0), 12, stable_seed("board", space.names, "stress"), "")
    stats["runs"] += 12
    if not playable(stress) or stress["mean"] < mean * 0.65:
        raise InvalidRotation("Unstable without enemy particles")
    # Exercise the same script at C0, without using the result to optimize constellations.
    measure(bench, space, c, "c0", (4, 4), stats, c0=True)
    planned = [sorted(s["members"][i]["bursts"] for s in samples)[2] for i in range(4)]
    keys = [row["key"] for row in space.rows]
    version = stable_seed(keys, rotation, planned, anchor, required)
    return dict(id=f"sim-{space.names[0]}-{version:012x}", keys=keys, rotation=rotation, planned=planned,
                anchor=anchor, required=required,
                reference=dict(weapons=space.gear(c, 1), sets=space.gear(c, 2),
                               cons=[row["cons"] for row in space.rows],
                               cycleDamage=round(window["damage"]), cycleStart=window["start"],
                               cycleFrames=window["end"] - window["start"],
                               dps=round(mean), noDrops=round(stress["mean"])))


def generate(bench):
    groups = lineups()
    builds = defaults(groups)
    result = []
    stats = Counter()
    for group in groups:
        valid = []
        for names in group:
            space = BoardSpace(names, builds)
            stats["rosters"] += 1
            for c in finalists(bench, space, stats):
                try:
                    preset = verify(bench, space, c, stats)
                except InvalidRotation:
                    stats["failed_checks"] += 1
                    continue
                stats["verified"] += 1
                valid.append(preset)
                break
        require(valid, f"No verified lineup for {group[0][0]}")
        valid.sort(key=lambda p: -score((p["reference"]["dps"], p["reference"]["noDrops"])))
        result.extend(valid[:2])
        print(f"{stats['rosters']} lineups, {len(result)} selected", flush=True)
    stats["published"] = len(result)
    stats["characters"] = len({k for p in result for k in p["keys"]})
    for p in result:
        for axis in ("weapon", "set"):
            if any(builds[k.lower()][axis] != value for k, value in zip(p["keys"], p["reference"][axis+"s"])):
                stats[axis + "_swaps"] += 1
    return result, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--bench", type=Path, required=True, help="local dpsbench executable")
    args = parser.parse_args()
    bench = Bench(args.bench)
    try:
        catalog, stats = generate(bench)
    finally:
        bench.close()
    # Never leave the compiler a partial catalog on interruption.
    tmp = OUTPUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf8", newline="\n")
    tmp.replace(OUTPUT)
    print(json.dumps(stats, sort_keys=True))


if __name__ == "__main__":
    main()
