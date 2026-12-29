"""Run the built-in teams containing Anastasya from each team's minimum cost to four."""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.dps.campaign.live.builds import Pool
from tools.dps.campaign.live.catalog import read_catalog
from tools.dps.campaign.live.engine import Bench
from tools.dps.campaign.live.roster import BY_KEY
from tools.dps.campaign.live.search import STAGES, solve


def run(key, root, catalog):
    bench = Bench(root / "dpsbench.exe")
    pool = Pool(BY_KEY[key], catalog)
    latest = {}
    try:
        for stage in STAGES:
            for g in sorted(range(pool.low, 5), reverse=stage.reverse):
                start = monotonic()
                f = root / f"{key}-{g}-{stage.key}.json"
                data = [latest.get(i) for i in (g, g - 1, g + 1)]
                record = solve(pool, g, bench, stage, *data, lambda *args, **kwargs: None)
                f.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
                latest[g] = record
                print(key, g, stage.key, record["detail"]["mean"], round(monotonic() - start, 2), flush=True)
    finally:
        bench.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="New experiment folder containing dpsbench.exe")
    args = parser.parse_args()
    keys = [key for key, team in BY_KEY.items() if "anastasya" in team.names]
    catalog = read_catalog()
    with ThreadPoolExecutor(2) as executor:
        jobs = [executor.submit(run, key, args.root, catalog) for key in keys]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
