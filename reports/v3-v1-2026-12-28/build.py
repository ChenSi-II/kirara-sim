"""Build a matched pair of local simulators without modifying the working tree."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".gcsim-runs/v3-v1-20261228"
VERSION = "df42eb44d"
PARTS = {
    "chongyun": "burst chongyun skill zz_chongyun.dm",
    "ganyu": "aimed burst qixuan",
    "hutao": "asc attack charge cons hutao",
    "keqing": "keqing qixuan",
    "pingmo": "data pingmo",
    "qingping": "qingping",
    "shenhe": "asc cons shenhe skill",
    "xiao": "qixuan skill",
    "yanfei": "charge",
    "zhongli": "burst qixuan stele zhongli",
}
EXTRA = [
    "internal/weapons/spear/jiegui/jiegui.go",
    "pkg/core/player/character/qixuan.go",
    "pkg/core/player/qixuan.go",
    "pkg/core/combat/enemy.go",
    "cmd/dpsbench/trace.go",
    "pkg/shortcut/weapon.dm.go",
]
NEW = ["internal/characters/chongyun/" + name + ".go" for name in ["charge", "charge_data", "qixuan"]]


def build():
    WORK.mkdir(exist_ok=True, parents=True)
    files = EXTRA + [f"internal/characters/{key}/{part}.go" for key, s in PARTS.items() for part in s.split()]
    overlay = {str(ROOT / p): "" for p in NEW}
    snapshot = {}
    for p in files:
        old = subprocess.check_output(["git", "show", f"{VERSION}:{p}"], cwd=ROOT)
        path = WORK / "original" / p
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(old)
        overlay[str(ROOT / p)] = str(path)
        snapshot[p] = [hashlib.sha256(x).hexdigest() for x in (old, (ROOT / p).read_bytes())]
    replace = WORK / "v1.json"
    replace.write_text(json.dumps({"Replace": overlay}), encoding="utf8")
    for v, args in [("v1", ["-overlay", str(replace)]), ("v3", [])]:
        dest = WORK / (v + ".exe")
        subprocess.run(["go", "build", *args, "-o", str(dest), "./cmd/dpsbench"], cwd=ROOT, check=True)
        print(v, hashlib.sha256(dest.read_bytes()).hexdigest(), flush=True)
    (WORK / "sources.json").write_text(json.dumps(snapshot, indent=2), encoding="utf8")


if __name__ == "__main__":
    build()
