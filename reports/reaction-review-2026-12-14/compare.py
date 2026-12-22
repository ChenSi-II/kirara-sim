"""Review earlier winners, then cross the fourth member and support order for Ganyu."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAMPAIGN = ROOT / "tools/dps/campaign"
sys.path.insert(0, str(CAMPAIGN))

from policy_search import PolicySpace
from run import digest, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = {}
    data = dict(binarySha256=digest(args.binary.read_bytes()), screen=32, select=120,
                verify=600, trials=20, runs=rows)

    def check(label, team, rotation, goals=(), trials=20, expected=None):
        out = args.out / label
        seed = args.out / (label + ".seed.json")
        write(seed, [dict(members={}, rotation=rotation, dps=1)])
        cmd = [sys.executable, "-B", CAMPAIGN/"policy_search.py", "--team", ",".join(team),
               "--binary", args.binary, "--out", out, "--reaction-only", "--seed-plans", seed,
               "--screen", "32", "--select", "120", "--verify", "600", "--reaction-trials", str(trials)]
        for g in goals:
            cmd.extend(["--reaction", g])
        print(label, flush=True)
        subprocess.run(cmd, check=True)
        report = json.loads((out/"report.json").read_bytes())
        review = report["reactionReview"]
        assert review["rotation"] == rotation
        cfg = (out/review["original"]["scripts"][0]).read_text()
        fingerprint = digest(cfg.replace("iteration=600 ", "iteration=1 ", 1).encode())
        if expected and fingerprint != expected:
            raise ValueError(f"Original build changed for {label}")
        for role in ("original", "alternative"):
            if role in review:
                record = review[role]
                record["scripts"] = [label + "/" + s for s in record["scripts"]]
                record["scriptSha256"] = [digest((args.out/s).read_bytes()) for s in record["scripts"]]
        rows[label] = dict(team=team, configSha256=fingerprint, review=review)
        write(args.out/"measurements.json", data)
        return report["build"]["members"][:3]

    results = ROOT / "reports/rotation-search-2026-12-13/measurements.json"
    for row in json.loads(results.read_bytes())["runs"]:
        name = row["team"][0]
        if row["seed"] != 20261206 or name in ("zibai", "xiao"):
            continue
        previous = row["adaptive"]
        goals = {
            "flins": ["swirl-onfield:sucrose:electro"],
            "neuvillette": ["swirl-onfield:jean:hydro"],
            "arlecchino": ["vaporize:arlecchino:pyro:Normal *", "swirl-onfield:kaedeharakazuha:pyro"],
        }.get(name, ())
        check(name, row["team"], previous["rotation"], goals, expected=previous["configSha256"])
        if name == "arlecchino":
            check(name + "-all", row["team"], previous["rotation"],
                  ["swirl:kaedeharakazuha:pyro"], 0, previous["configSha256"])

    reference = None
    for fourth in ("zhongli", "nahida"):
        team = ["ganyu", "xiangling", "bennett", fourth]
        space = PolicySpace(None, [4], True, team)
        base = space.axes[-1][0]
        for label, rotation, trials in (
            ("first", base, 20),
            ("late", f"bennett-{fourth}-xiangling-ganyu/" + base.split("/", 1)[1], 0),
        ):
            members = check(f"ganyu-{fourth}-{label}", team, rotation, trials=trials)
            if reference is not None and reference != members:
                raise ValueError("Ganyu, Xiangling or Bennett build changed")
            reference = members


if __name__ == "__main__":
    main()
