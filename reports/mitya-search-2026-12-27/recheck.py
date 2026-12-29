"""Replay exported 4-gold builds on the same target with fresh random seeds."""
import argparse
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools/dps/campaign"))
from live.bench import Bench
from model import Space, load

SEED = 276515800
CASES = {"standard": (120, 1024), "no_drops": (120, 512), "long": (180, 512)}


def header(seconds, n, drops):
    return (f"options iteration={n} duration={seconds} swap_delay=12 hitlag=true;\n"
            "target lvl=100 resist=0.1;\n"
            + ("energy every interval=360,361 amount=1;\n" if drops else "") + "\n")


def profiles():
    builds = load(HERE / "builds.json")
    scripts = {}
    for key, members in builds.items():
        text = (HERE / (key + ".gcsim")).read_text(encoding="utf-8")
        assert text.startswith(header(*CASES["standard"], True))
        team = []
        for m in members:
            assert sum(m["rolls"].values()) == 32
            team.append(dict(name=m["name"], cons=[m["cons"]],
                             weapons=[f'{m["weapon"]}@{m["refine"]}'], sets=[m["set"]],
                             artifacts=[dict(mains=m["mains"], rolls=m["rolls"])]))
        # Space checks weapon class, four-piece rarity and feasibility on five separate pieces.
        sp = Space(dict(team=team, active="mitya", caps=[4], drops=1,
                        rotations={"check": ["dummy"]}, blocks={"dummy": ["wait(1);"]}))
        assert sp.cost(sp.base) == 4
        expected = sp.render(sp.base, 1, 120, 0).splitlines()[2:18]
        body = text.removeprefix(header(*CASES["standard"], True))
        assert [row for row in body.splitlines() if row][:16] == expected
        scripts[key] = body
    ref = scripts["tuned"]
    for gear, moves in (("tight", "wide-diona"), ("wide-diona", "tight")):
        scripts[gear + "_gear_" + moves + "_moves"] = (
            scripts[gear].split("active ", 1)[0] + "active " + scripts[moves].split("active ", 1)[1]
        )
    scripts["no_pause"] = ref.replace("  delay(42);\n", "")
    scripts["full_first"] = ref.replace("charge[duration=120]", "charge")
    scripts["unlimited"] = scripts["no_pause"].replace("charge[duration=120]", "charge")
    for frames in (30, 36, 39, 45, 48, 54, 60):
        scripts[f"pause_{frames}"] = ref.replace("delay(42)", f"delay({frames})")
    for frames in (100, 110, 114, 126, 130, 135):
        scripts[f"hold_{frames}"] = ref.replace("duration=120", f"duration={frames}")
    scripts["without_c6"] = ref.replace("diona char lvl=90/90 cons=6", "diona char lvl=90/90 cons=5")
    scripts["base_diona"] = ref.replace("diona char lvl", "diona char +params=[revelation=0] lvl")
    scripts["gilded"] = ref.replace("disenchantmentindeepshadow", "gildeddreams")
    assert len(set(scripts.values())) == len(scripts)
    return scripts


def measure(binary, script, mode, trace):
    seconds, n = CASES[mode]
    names = re.findall(r"(?m)^(\w+) char ", script)
    assert len(set(names)) == 4 and names[0] == "mitya"
    bench = Bench(binary)
    try:
        z = bench.run(header(seconds, n, mode == "standard") + script, n, SEED, "", detail=True)
    finally:
        bench.close()
    assert z["trace"]["particleCount"] == (19 * n if mode == "standard" else 0)
    assert math.isclose(z["mean"], statistics.mean(z["values"]))
    assert math.isclose(z["mean"], sum(m["damage"] for m in z["members"]) / n / seconds)
    assert len(z["members"]) == 4

    def rate(field, t=1):
        return {k: round(m[field] / n / t, 4) for k, m in zip(names, z["members"])}

    me = z["members"][0]
    assert math.isclose(me["damage"], sum(me["sources"].values()))
    info = dict(team=round(z["mean"], 3), half95=round(1.96 * z["sd"] / math.sqrt(n), 3),
                dps=rate("damage", seconds), bursts=rate("bursts"), skills=rate("skills"),
                share_pct=round(100 * me["damage"] / (z["mean"] * n * seconds), 3),
                mitya_sources={k: round(v / (n * seconds), 4) for k, v in sorted(me["sources"].items())})
    if trace:
        info["opening"] = [[f, names[i], action] for f, i, action, *_ in z["trace"]["events"]]
    return info


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path, help="compiled cmd/dpsbench")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    scripts = profiles()
    out = {"seed": SEED, "seconds_n": CASES, "results": {}}
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = {k: {mode: pool.submit(measure, args.binary, script, mode,
                                       mode == "standard" and k in ("tuned", "free", "sucrose", "fixed", "diona"))
                    for mode in CASES} for k, script in scripts.items()}
        for name, cases in jobs.items():
            out["results"][name] = {mode: job.result() for mode, job in cases.items()}
            std = out["results"][name]["standard"]
            print(name, std["team"], std["dps"]["mitya"], flush=True)
    data = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(data, encoding="utf-8", newline="\n")
    else:
        print(data, end="")


if __name__ == "__main__":
    main()
