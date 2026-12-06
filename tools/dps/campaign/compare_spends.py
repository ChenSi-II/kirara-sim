"""Compare independently tuned spending plans at the same exact limited-copy budget."""
import argparse
import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from model import DATA, STANDARD_WEAPONS, load, require, witness
from policy_search import PolicySpace, SCENARIOS, digest, simulate
from run import write


def restore(space, features, candidate):
    """Decode archived feature values rather than relying on runtime registration order."""
    result = []
    for pos, index in enumerate(candidate[:-1]):
        value = features["gear"][pos][index]
        if pos % 4 == 1:
            value = tuple(value)
        axis = space.axes[pos]
        if value not in axis and pos % 4 == 3:
            space.proofs[pos//4].append(witness(value["mains"], value["rolls"]))
            axis.append(value)
            space.prices[pos].append(0)
        result.append(axis.index(value))
    result.append(space.register(tuple(features["rotationIndices"][candidate[-1]])))
    return tuple(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("spec", "search", "binary", "out"):
        parser.add_argument("--"+key, type=Path, required=True)
    parser.add_argument("--plans", type=int, default=3)
    parser.add_argument("--select", type=int, default=900)
    parser.add_argument("--verify", type=int, default=3000)
    args = parser.parse_args()
    require(min(args.plans,args.select,args.verify) > 0, "Expected positive batch sizes")
    manifest = load(args.search/"manifest.json")
    space = PolicySpace(args.spec, manifest.get("caps"))
    space.include_weapon_catalog()
    require(digest(args.binary.read_bytes()) == manifest["binarySha256"] and
            digest(args.spec.read_bytes()) == manifest["specSha256"], "Inputs differ from the search")
    features = load(args.search/"features.json")
    report = load(args.search/"report.json")
    weapons = load(DATA/"weapon.dm.json")["data"]
    groups = {cap:{} for cap in space.caps}
    purchases = {}
    def plan(candidate):
        paid = []
        copies = {}
        for i, char in enumerate(features["team"]):
            pos = 4*i
            cons = features["gear"][pos][candidate[pos]]
            if space.prices[pos][candidate[pos]]:
                paid.append(f"{char} C{cons}")
                copies[char] = cons+1
            key, refine = features["gear"][pos+1][candidate[pos+1]]
            if weapons[key]["rarity"] == 5 and key not in STANDARD_WEAPONS:
                paid.append(f"{char} {key} R{refine}")
                copies[key] = copies.get(key,0) + refine
        name = ", ".join(paid)
        purchases[name] = copies
        return name
    with gzip.open(args.search/"candidates.jsonl.gz", "rt") as fp:
        for line in fp:
            row = json.loads(line)
            if row["gold"] in groups:
                c = tuple(row["candidate"])
                groups[row["gold"]].setdefault(plan(c), []).append((sum(row["screenMeans"]), c))
    args.out.mkdir(parents=True, exist_ok=False)
    results = {}
    for cap, table in groups.items():
        for candidates in table.values():
            candidates.sort(reverse=True)
        names = sorted(table, key=lambda k: -table[k][0][0])[:args.plans]
        saved = report["caps"][str(cap)]
        for role in ("balanced", "reference"):
            key = plan(saved[role]["replicates"][0]["candidate"])
            if key in table and key not in names:
                names.append(key)
        # Include every screened way to reach the top-tier winner without retiring
        # an earlier purchase. An intermediate budget can have a different winner.
        top = report["caps"][str(max(space.caps))]["balanced"]
        destination = purchases[plan(top["replicates"][0]["candidate"])]
        for key in table:
            if key not in names and all(v <= destination.get(k,0) for k,v in purchases[key].items()):
                names.append(key)
        rows = []
        for key in names:
            seeds = {c for _,c in table[key][:4]}
            for role in ("balanced", "reference"):
                c = tuple(saved[role]["replicates"][0]["candidate"])
                if plan(c) == key:
                    seeds.add(c)
            def evaluate(candidate, n):
                c = restore(space, features, candidate)
                require(space.cost(c) == cap, "Exact budget mismatch")
                configs = [space.render(c,n,sec,drops) for sec,drops in SCENARIOS]
                with ThreadPoolExecutor(2) as pool:
                    futures = [pool.submit(simulate,args.binary.resolve(),args.out,cfg,sec,n,300)
                               for cfg,(sec,_) in zip(configs,SCENARIOS)]
                return configs,[future.result() for future in futures]
            selection = []
            for c in sorted(seeds):
                _, scores = evaluate(c,args.select)
                selection.append((sum(v["mean"] for v in scores),c))
            _, c = max(selection)
            configs, independent = evaluate(c,args.verify)
            rows.append(dict(plan=key, purchases=purchases[key], candidate=c, tested=len(seeds), means=[v["mean"] for v in independent],
                             independent=independent, configs=configs))
        results[cap] = sorted(rows,key=lambda r:-sum(r["means"]))
    write(args.out/"spending-plans.json", dict(exactBudgets=results,selectionIterations=args.select,
          verificationIterations=args.verify,binarySha256=manifest["binarySha256"]))
    for cap, rows in results.items():
        for row in rows:
            print(cap,row["plan"],*[round(x) for x in row["means"]])


if __name__ == "__main__":
    main()
