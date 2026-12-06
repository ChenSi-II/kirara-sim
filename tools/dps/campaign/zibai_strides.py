"""Count landed second hits per Zibai stance, including the opening C1 stride."""
import argparse
import gzip
import json
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from model import require


def inspect(trace):
    names = [c["name"] for c in trace["character_details"]]
    slot = names.index("zibai")
    require(len(trace["target_details"]) == 1, "Single-target measurement required")
    stances = []
    for event in trace["logs"]:
        frame, typ, p = event["frame"], event["event"], event["logs"]
        if typ == "action" and p.get("action") == "swap" and event["char_index"] != slot and stances:
            stances[-1]["swap"] = stances[-1]["swap"] or frame
        if typ != "damage" or event["char_index"] != slot or p["target"] != 1:
            continue
        if p["abil"] == "Lunar Phase Shift (0 dmg)":
            stances.append({"entry":frame, "swap":None, "strides":[]})
        if p["abil"] == "Spirit Steed's Stride (Lunar-Crystallize)" and p["damage"] > 0:
            require(stances, "Stride before stance entry")
            stances[-1]["strides"].append(frame)
    return {"seed":trace["seed"],"stances":stances}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path,required=True)
    parser.add_argument("--binary", type=Path,required=True)
    parser.add_argument("--out", type=Path,required=True)
    parser.add_argument("--samples", type=int,default=32)
    args = parser.parse_args()
    require(args.samples > 0, "Sample count must be positive")
    args.out.mkdir(parents=True,exist_ok=False)
    def collect(index):
        with tempfile.TemporaryDirectory() as tmp:
            raw=Path(tmp)/"sample.json"
            subprocess.run([str(args.binary.resolve()),"-nr","-c",str(args.config),"-sample",str(raw)],
                           capture_output=True,check=True,timeout=120)
            sample = json.loads(raw.read_text())
            require(sample["config"].rstrip() == args.config.read_text().rstrip(), "Unexpected engine input")
            if index == 0:
                (args.out/"sample.json.gz").write_bytes(gzip.compress(raw.read_bytes(),mtime=0))
            return inspect(sample)
    with ThreadPoolExecutor(2) as pool:
        runs=list(pool.map(collect,range(args.samples)))
    require(len({x["seed"] for x in runs})==args.samples,"Duplicate sample seed")
    complete = []
    truncated = []
    for r in runs:
        for i, s in enumerate(r["stances"]):
            # The final stance can end at the time limit before the fifth hit.
            (complete if i < len(r["stances"])-1 or s["swap"] is not None else truncated).append(s)
    data={"runs":runs,"config":args.config.read_text(),
          "completed":dict(Counter(len(s["strides"]) for s in complete)),
          "truncatedAtEnd":dict(Counter(len(s["strides"]) for s in truncated)),
          "firstStrideHitDelayFrames":dict(Counter(s["strides"][0]-s["entry"] for s in complete if s["strides"]))}
    (args.out/"counts.json").write_text(json.dumps(data,indent=2)+"\n")
    print(args.out, data["completed"],data["firstStrideHitDelayFrames"])


if __name__ == "__main__":
    main()
