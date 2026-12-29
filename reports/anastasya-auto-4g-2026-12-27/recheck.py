"""Replay saved winners and controls with a fresh dpsbench binary. No searches."""
import argparse
import json
import math
import re
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "anastasya-4g-2026-12-27"
sys.path.insert(0, str(HERE.parents[1] / "tools/dps/campaign"))
from live.bench import Bench
from model import artifact_stats, witness

SEED = 276515800
CASES = {"short": (90, 1024), "standard": (120, 1024),
         "no_drops": (120, 512), "long": (180, 512)}


def body(path):
    text = path.read_text(encoding="utf-8")
    return text[re.search(r"(?m)^\w+ char ", text).start():]


def combine(gear, moves):
    assert gear.count("\nactive ") == moves.count("\nactive ") == 1
    return gear.split("\nactive ")[0] + "\nactive " + moves.split("\nactive ")[1]


def reduce_rolls(steady):
    """Remove four damage rolls per character without changing recharge or timing."""
    builds = json.loads((OLD / "builds.json").read_text(encoding="utf-8"))["steady"]
    for name, sheet in builds.items():
        old = name + " add stats " + artifact_stats(sheet) + ";"
        assert old in steady
        for stat in ("atk%", "cd"):
            sheet["rolls"][stat] -= 2
        sheet["rolls"] = {k: n for k, n in sheet["rolls"].items() if n}
        assert sum(sheet["rolls"].values()) == 32
        witness(sheet["mains"], sheet["rolls"])
        steady = steady.replace(old, name + " add stats " + artifact_stats(sheet) + ";")
    return steady


def default_particles(script):
    # Preserve the original assumptions for Valeriy and Qingping.
    return re.sub(r"\b(anastasya|mitya|danica) skill\[(hold=1,)?particles=4,particle_delay=100\]",
                  lambda m: m[1] + " skill" + ("[hold=1]" if m[2] else ""), script)


def profiles():
    saved = {p.stem: body(p) for p in sorted(HERE.glob("*.gcsim"))}
    auto = saved["default"]
    hand = body(OLD / "steady.gcsim")
    hand32 = reduce_rolls(hand)
    assert re.findall(r"cons=(\d)", auto) == re.findall(r"cons=(\d)", hand)
    saved["steady"] = hand
    saved["peak"] = body(OLD / "diona.gcsim")
    saved["steady32"] = hand32
    saved["auto_gear_hand_moves"] = combine(auto, hand)
    saved["hand32_gear_auto_moves"] = combine(hand32, auto)
    saved["hand_gear_auto_moves"] = combine(hand, auto)
    saved["only_sets"] = re.sub(
        r'(?m)^(anastasya|odette|alyosha|diona) add set=.*$',
        lambda m: re.search("^" + m[1] + " add set=.*$", hand, re.M)[0], auto)
    for key in ("crown", "snowstar", "beacon", "anchor"):
        saved[key + "_default"] = default_particles(saved[key])
        assert saved[key + "_default"] != saved[key]
    return saved


def measure(binary, script, scenario):
    seconds, n = CASES[scenario]
    config = f"options iteration={n} duration={seconds} swap_delay=12 hitlag=true;\n"
    if scenario in ("short", "long"):
        drop = int(scenario == "short")
        config += f"target lvl=100 resist=0.1 particle_threshold=250000 particle_drop_count={drop};\n"
    else:
        config += "target lvl=100 resist=0.1;\n"
        if scenario == "standard":
            config += "energy every interval=360,361 amount=1;\n"
    bench = Bench(binary)
    try:
        z = bench.run(config + script, n, SEED, "", detail=True)
    finally:
        bench.close()
    names = re.findall(r"(?m)^(\w+) char ", script)
    assert "anastasya" in names and len(set(names)) == len(z["members"]) == 4
    assert math.isclose(z["mean"], statistics.mean(z["values"]))
    assert math.isclose(z["mean"], sum(m["damage"] for m in z["members"]) / (n * seconds))
    if scenario != "short":
        assert z["trace"]["particleCount"] == (19 * n if scenario == "standard" else 0)
    def rates(key, t=1):
        return {k: round(m[key] / (n * t), 4) for k, m in zip(names, z["members"])}
    sources = z["members"][names.index("anastasya")]["sources"]
    return {"mean": round(z["mean"], 2), "half95": round(1.96*z["sd"]/math.sqrt(n), 2),
            "dps": rates("damage", seconds), "bursts": rates("bursts"), "skills": rates("skills"),
            "annihilation_dps": [round(sum(d for k, d in sources.items()
                                      if k.startswith(f"Annihilation {i} ")) / (n*seconds), 2)
                                 for i in (1, 2, 3)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = profiles()
    result = {"first_seed": SEED, "seconds_n": CASES, "results": {}}
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = {k: {c: pool.submit(measure, args.binary, s, c) for c in CASES}
                for k, s in cases.items()}
        for k, tasks in jobs.items():
            data = {c: job.result() for c, job in tasks.items()}
            result["results"][k] = data
            print(k, *(round(d["mean"]) for d in data.values()), flush=True)
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
