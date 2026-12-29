"""Discover teammates from the sim catalog, then run the normal cold-start team optimizer."""
import argparse
import itertools
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from live.bench import Bench, stable_seed
from model import DATA, load, require
from policy_search import SCENARIOS, InvalidRotation, PolicySpace, bench_trial
from run import lock_output, serialize, write


def traveler(name):
    return name.startswith(("aether", "lumine"))


def eligible(driver):
    catalog = load(DATA / "character.dm.json")["data"]
    require(driver in catalog, f"Unknown driver: {driver}")
    # Use one Traveler per element and never field two forms together.
    return sorted(n for n in catalog if n != driver and not n.startswith("lumine")
                  and not (traveler(driver) and traveler(n)))


def initial(pool, passes, rng):
    """Give every ally a turn as the fixed member of a random triple."""
    for _ in range(passes):
        for name in pool:
            others = [n for n in pool if n != name and not (traveler(n) and traveler(name))]
            second = rng.choice(others)
            third = rng.choice([n for n in others if n != second and not (traveler(n) and traveler(second))])
            yield tuple(sorted((name, second, third)))


def neighbors(pool, leaders):
    """Try every legal single replacement around each retained trio."""
    for allies in leaders:
        for pair in itertools.combinations(allies, 2):
            for name in pool:
                if name not in allies and not (traveler(name) and any(map(traveler, pair))):
                    yield tuple(sorted((*pair, name)))


def openings(space, thorough):
    # Use the same player-input library as --team. Some drivers can also
    # pre-cast a skill. The full search reopens every order.
    driver, *others = [m["name"] for m in space.team]
    drivers = space.spec["drivers"].get(driver, ["field"])
    orders = list(itertools.permutations(others)) if thorough else [others, others[::-1]]
    anchor = next(a for a in space.spec["anchors"] if a.get(driver) == "field")
    for i, order in enumerate(orders):
        option = drivers[i * len(drivers) // len(orders)]
        key = "-".join((*order, driver))
        choices = {**anchor, "order": key, driver: option}
        if driver == "mitya" and "core0-" + key in space.spec["slots"]["order"]:
            # A fresh core needs time to collect beacons, including on the
            # first scouting pass. Evaluate orders without naming any team.
            options = space.spec["slots"]["order"]
            prefix = ("core0-", "split-core1-", "refresh-core0-")[i % 3]
            if prefix + key not in options:
                prefix = f"core{i % 2}-"
            # Use the same basic support visits as a core-first policy.
            opening = next(a for a in space.spec["anchors"] if a["order"].startswith("core0-"))
            combo = "ZQ-1Z" if prefix.startswith(("split", "refresh")) else "ZQ-5Z"
            choices = dict(opening, order=prefix + key, mitya=combo)
        # Optional timing slots use the same default as PolicySpace anchors.
        yield space.register(tuple(axis.index(choices.get(k, axis[0])) for k, axis in zip(space.slots, space.options)))


def audition(space, budget, thorough):
    """Use only free weapons and compare concentrated constellation paths within budget."""
    base = list(space.base)
    for p in range(16):
        base[p] = min(range(len(space.prices[p])), key=space.prices[p].__getitem__)
    extra = budget - space.cost(base)
    if extra < 0:
        return
    routes = {}
    for start in range(4):
        build = base.copy()
        left = extra
        for i in range(4):
            p = 4 * ((start + i) % 4)
            prices = space.prices[p]
            old = prices[build[p]]
            build[p] = max((v for v, price in enumerate(prices) if price <= old + left),
                           key=prices.__getitem__)
            left -= prices[build[p]] - old
        routes[tuple(build)] = None
    for rotation in openings(space, thorough):
        for c in routes:
            yield c[:-1] + (rotation,)


def score(bench, names, gold, seed, thorough):
    space = PolicySpace(None, [gold], ranged=True, team=names)
    n = 4 if thorough else 1
    best = None
    tried = invalid = 0
    for c in audition(space, gold, thorough):
        tried += 1
        try:
            means = [bench_trial(bench, space.render(c, n, seconds, drops), seconds, n,
                                 stable_seed(seed, "scout", thorough, seconds))["mean"]
                     for seconds, drops in SCENARIOS]
        except InvalidRotation:
            invalid += 1
            continue
        if best is None or sum(means) > sum(best["means"]):
            best = dict(means=means, mean=sum(means)/len(means), gold=space.cost(c),
                        cons=[space.axes[i][c[i]] for i in range(0, 16, 4)],
                        rotation=space.axes[-1][c[-1]])
    return dict(team=names, tried=tried, invalid=invalid, best=best)


def discover(args):
    allies = eligible(args.driver)
    rng = random.Random(args.seed)
    rankings = {}
    stages = []
    benches = [Bench(args.bench) for _ in range(args.workers)]

    def run_lane(bench, teams, thorough):
        return [score(bench, (args.driver, *t), args.gold, args.seed, thorough) for t in teams]

    def run_stage(pool, teams, thorough=False):
        fresh = sorted(set(teams) - (set() if thorough else rankings.keys()))
        jobs = [pool.submit(run_lane, b, fresh[i::len(benches)], thorough) for i, b in enumerate(benches)]
        rows = sorted((row for job in jobs for row in job.result()), key=lambda r: r["team"])
        if thorough:
            rankings.clear()
        rankings.update((r["team"][1:], r["best"]) for r in rows)
        ranked = sorted((k for k in rankings if rankings[k]), key=lambda k: (-rankings[k]["mean"], k))
        require(ranked, "No feasible team found. Check the budget or increase --passes.")
        stages.append(dict(triples=len(rows), valid=sum(bool(r["best"]) for r in rows),
                           trials=sum(r["tried"] for r in rows), invalid=sum(r["invalid"] for r in rows),
                           leader=ranked[0], mean=rankings[ranked[0]]["mean"]))
        print(stages[-1], flush=True)
        return ranked

    try:
        with ThreadPoolExecutor(args.workers) as pool:
            ranked = run_stage(pool, initial(allies, args.passes, rng))
            for _ in range(args.rounds):
                ranked = run_stage(pool, neighbors(allies, ranked[:args.width]))
            finalists = run_stage(pool, ranked[:args.shortlist], thorough=True)
    finally:
        for b in benches:
            b.close()
    return dict(driver=args.driver, budget=args.gold, seed=args.seed, allies=len(allies),
                passes=args.passes, rounds=args.rounds, width=args.width, shortlist=args.shortlist,
                stages=stages, finalists=[dict(team=(args.driver, *k), **rankings[k]) for k in finalists])


def optimize(args, team, folder, preview):
    command = [sys.executable, "-B", Path(__file__).with_name("policy_search.py"),
               "--team", ",".join(team), "--gold-range", f"{args.gold},{args.gold}",
               "--workers", str(args.workers), "--seed", str(args.seed),
               "--bench", args.bench, "--binary", args.binary, "--out", folder]
    if preview:
        command += ["--screen", "3", "--select", "48", "--verify", "192", "--investment-limit", "80",
                    "--width", "2", "--rounds", "3", "--reaction-trials", "0"]
    subprocess.run(command, check=True)
    report = load(folder / "report.json")
    require(report["complete"], f"Search paused in {folder}. Resume before ranking this team.")
    tier = report["budgetGold"][str(args.gold)]
    require(tier["status"] == "verified", f"No verified plan in {folder}: {tier['status']}")
    return tier["leaders"]["balanced"]


def run(args):
    path = args.out / "scout.json"
    result = discover(args)
    # Recreate the preliminary ranking before resuming any team search.
    # A different team must never inherit the old occupant's preview folder.
    if path.exists():
        old = load(path)
        require(serialize(result) == serialize({key: old.get(key) for key in result}),
                "Scouting inputs or results changed. Use a new --out directory.")
        if not args.scout_only:
            require(old.get("promote", args.promote) == args.promote,
                    "Promotion count changed. Use a new --out directory.")
    else:
        write(path, result)
    if args.scout_only:
        return
    result["promote"] = args.promote
    # A free starting weapon can hide a team's potential. Compare the top
    # teams on small joint searches before committing the full budget.
    teams = [entry["team"] for entry in result["finalists"][:args.promote]]
    if len(teams) > 1:
        previews = [dict(team=t, **optimize(args, t, args.out / f"preview-{i}", True))
                    for i, t in enumerate(teams, 1)]
        result["previews"] = sorted(previews, key=lambda r: -r["dps"])
        write(path, result)
        teams = [entry["team"] for entry in result["previews"]]
    # Only names cross this boundary. No plans or historical scores.
    # Keep the default checkpoint path for the top preview so increasing
    # --full-teams can resume it and evaluate the runners-up independently.
    completed = []
    for i, team in enumerate(teams[:args.full_teams], 1):
        folder = "team" if i == 1 else f"team-{i}"
        best = optimize(args, team, args.out / folder, False)
        completed.append(dict(team=team, folder=folder, **best))
    result["fullTeams"] = sorted(completed, key=lambda r: -r["dps"])
    result["winner"] = result["fullTeams"][0]
    write(path, result)
    print("Verified", result["winner"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", required=True)
    parser.add_argument("--gold", type=int, required=True)
    parser.add_argument("--bench", type=Path, required=True)
    parser.add_argument("--binary", type=Path, help="gcsim for the full --team search")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scout-only", action="store_true", help="only rank teams on preliminary builds")
    parser.add_argument("--full-teams", type=int, default=1,
                        help="give this many top previews the complete policy search (default 1)")
    for key, default in (("workers", 4), ("passes", 5), ("rounds", 2), ("width", 2),
                         ("shortlist", 12), ("promote", 3), ("seed", 20261206)):
        parser.add_argument("--" + key, type=int, default=default)
    args = parser.parse_args()
    require(0 <= args.gold <= 48 and args.rounds >= 0 and 1 <= args.full_teams <= args.promote and
            min(args.workers, args.passes, args.width, args.shortlist, args.promote) >= 1,
            "Invalid scouting budget")
    require(args.bench.is_file() and (args.scout_only or args.binary and args.binary.is_file()),
            "Provide dpsbench and gcsim, or use --scout-only with dpsbench")
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / ".lock").open("a") as lock:
        lock_output(lock)
        run(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
