"""Compare individual constellation steps on identical equipment in Zibai's team."""
import argparse
import itertools
import math
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from model import load, require
from policy_search import SCENARIOS, simulate
from run import digest, write


ROOT = Path(__file__).resolve().parents[3]
GEAR = ROOT / "reports/zibai-456-search-2026-12-06/c1-search/cap-4/five-90.gcsim"
SPEC = Path(__file__).parent / "profiles/zibai-456.json"
LEVELS = {"zibai": 2, "linnea": 2, "columbina": 6}
BASE = ("base", 0)


def policies(case):
    patterns = ["4444"]
    if case[0] == "zibai":
        patterns = ["E2444", "E4444"]
    return itertools.product(("EQ", "QE"), ("tap", "five"), patterns, ("once", "recheck"))


def config(gear, slots, case, policy, n, seconds, drops):
    name, level = case
    columbina, linnea, pattern, recheck = policy
    header = [f"options iteration={n} workers=4 duration={seconds} swap_delay=12 hitlag=true;",
              f"target lvl=100 resist=0.1 particle_threshold=250000 particle_drop_count={drops};"]
    # Copy all equipment and stats verbatim. Reset only the three five-star constellations.
    for line in gear:
        match = re.match(r"(\w+) char ", line)
        if match and match[1] in LEVELS:
            line = re.sub(r"cons=\d+", f"cons={level if name == match[1] else 0}", line)
        header.append(line)
    actions = slots["C"][columbina] + slots["L"][linnea] + slots["I"]["EQ"] + ["zibai skill;"]
    if pattern.startswith("E"):
        actions.append("zibai skill;")
    burst = "if .zibai.burst.ready { zibai burst; }"
    actions.append(burst)
    for i, count in enumerate(pattern.lstrip("E")):
        actions.append(f"zibai attack:{count}, skill;")
        if i == 0 and recheck == "recheck":
            actions.append(burst)
    return "\n".join(header + ["while 1 {"] + ["  " + a for a in actions + ["wait(1);"]] + ["}", ""])


def case_id(case):
    return f"{case[0]}-{case[1]}" if case != BASE else "baseline"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--character", choices=LEVELS, help="Rerun one character and the shared C0 baseline")
    args = parser.parse_args()
    binary, out = args.binary.resolve(), args.out
    out.mkdir(parents=True, exist_ok=False)
    gear = GEAR.read_text().split("while 1 {", 1)[0].splitlines()[2:]
    slots = load(SPEC)["slots"]
    levels = {args.character: LEVELS[args.character]} if args.character else LEVELS
    cases = [BASE] + [(name, level) for name, last in levels.items() for level in range(1, last+1)]
    pairs = [(case, p) for case in cases for p in policies(case)]

    with ThreadPoolExecutor(max_workers=3) as pool:
        def measure(pairs, n):
            futures = {}
            for case, p in pairs:
                for sec, drops in SCENARIOS:
                    cfg = config(gear, slots, case, p, n, sec, drops)
                    futures[case, p, sec] = pool.submit(simulate, binary, out, cfg, sec, n, 300)
            return {k: f.result() for k, f in futures.items()}

        def rank(scores, shortlist, case):
            def key(p):
                return -sum(scores[case, p, sec]["mean"] for sec, _ in SCENARIOS), p
            return sorted((p for c, p in shortlist if c == case), key=key)

        def rows(scores):
            return [dict(case=case_id(case), policy=p, **stats) for (case, p, _), stats in scores.items()]

        screen = measure(pairs, 96)
        shortlist = [(case, p) for case in cases for p in rank(screen, pairs, case)[:3]]
        select = measure(shortlist, 700)
        write(out / "selection.json", {"screen": rows(screen), "select": rows(select)})
        winners = {c: rank(select, shortlist, c)[0] for c in cases}
        # The extra fixed rotation measures every step with C0's literal action script.
        arms = sorted(set((c, p) for c in cases for p in (winners[c], winners[BASE])))
        n = 2000
        batches = [measure(arms, n) for _ in range(2)]
    result = {}
    for c in cases:
        entry = result[case_id(c)] = {}
        for label, p in [("adapted", winners[c]), ("fixed", winners[BASE])]:
            entry[label] = {"policy": p}
            for sec, drops in SCENARIOS:
                samples = [b[c, p, sec] for b in batches]
                mean = sum(s["mean"] for s in samples) / 2
                se = math.sqrt(sum(s["sd"]**2 / n for s in samples)) / 2
                entry[label][sec] = dict(mean=mean, standardError=se, batches=samples)
                if label == "adapted" or winners[c] != winners[BASE]:
                    directory = out / case_id(c)
                    directory.mkdir(exist_ok=True)
                    (directory / f"{label}-{sec}.gcsim").write_text(config(gear, slots, c, p, n, sec, drops))
    for name, limit in levels.items():
        for level in range(1, limit+1):
            current = result[case_id((name, level))]
            previous = result[case_id((name, level-1) if level > 1 else BASE)]
            for label in current:
                for sec, _ in SCENARIOS:
                    row = current[label][sec]
                    for ref, other in [("previous", previous), ("base", result["baseline"])]:
                        ref_mean = other[label][sec]["mean"]
                        row[ref + "Delta"] = row["mean"] - ref_mean
                        row[ref + "Percent"] = 100 * (row["mean"] / ref_mean - 1)
    require(all(r[label][sec]["mean"] > 0 for r in result.values()
                for label in ("adapted", "fixed") for sec, _ in SCENARIOS), "Missing result")
    write(out / "results.json", dict(binarySha256=digest(binary.read_bytes()),
          gearSource=str(GEAR.relative_to(ROOT)), gearSourceSha256=digest(GEAR.read_bytes()),
          policySourceSha256=digest(SPEC.read_bytes()), cases=result))


if __name__ == "__main__":
    main()
