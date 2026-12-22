"""Export one row per locked four-gold allocation or select an exact replay.

Only reads the local archives. For the full statistical audit run verify.py.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

from verify import ROOT, ROSTERS, TEAMS, index, require, samples, sha, table


TEAMS_CN = {"oracle": "星谕", "prism": "映雨", "lily": "莲灯", "bloom": "莲咏",
            "fable": "风笺", "spell": "双咏", "scroll": "丹书"}
NAMES = {"yanfei": "烟绯", "nicole": "尼可", "pingmo": "萍末", "yelan": "夜兰",
         "qingping": "青枰", "xingqiu": "行秋", "sucrose": "砂糖"}
STATS = {"cr": "暴击", "cd": "暴伤", "atk%": "攻击%", "hp%": "生命%", "em": "精通",
         "er": "充能", "pyro%": "火伤", "hydro%": "水伤", "anemo%": "风伤", "cryo%": "冰伤"}


def locked():
    hashes = {name: code for code, name in
              (v.split("  ", 1) for v in (ROOT/"SHA256SUMS").read_text().splitlines())}
    for key in ("reviewFour", "localFour"):
        name = "evidence/" + key + ".zip"
        require(index(ROOT/name) == hashes[name], "changed archive " + name)
    with ZipFile(ROOT/"evidence"/"reviewFour.zip") as z:
        base = table(z, "four.json")
        predecessor = sha(b"[" + z.read("four.json") + b"]")
    with ZipFile(ROOT/"evidence"/"localFour.zip") as z:
        later = table(z, "four-speed.json")
    require(later["previous"] == predecessor and later["seedSpace"] == base["seedSpace"] and
            later["gold"] == base["gold"] == 4 and base["kind"] == "review", "wrong prior review")
    rows = {p["team"]: p for p in base["points"]}
    require(rows.keys() == TEAMS and {p["team"] for p in later["points"]} == {"oracle", "lily"},
            "unexpected team list")
    for part in later["points"]:
        k, p = part["team"], part["review"]
        require(p["team"] == k and p["arms"]["incumbent"]["script"] == rows[k]["arms"]["best"]["script"]
                and rows[k]["splits"] == p["splits"], "local study does not match the original")
        rows[k] = p
    return rows, {**base["gear"], **later["gear"]}, {**base["sets"], **later["sets"]}


def request(p, tag):
    archive = "localFour" if p.get("local") else "reviewFour"
    arm = p["arms"][tag]
    with ZipFile(ROOT/"evidence"/(archive+".zip")) as z:
        hits = [r for r in samples(z) if r["team"] == p["team"] and
                r.get("test", "confirm") == "confirm" and r["id"] == arm["script"]]
    require(len(hits) == 1, "ambiguous replay")
    row = hits[0]
    require(row["seed"] == p["seed"] and row["n"] == arm["n"] == 2048 and
            sha(row["config"].replace("iteration=2048 ", "iteration=1 ", 1).encode()) == arm["script"],
            "different script, seed or budget")
    return {k: row[k] for k in ("config", "n", "seed", "goal", "detail")}


def export(rows, gear, sets):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    header = ["队伍", "编号", "金数", "分配编号", "锁定首选", "全队 DPS", "均值 95% 半宽", "与首选之差",
              "差值 95% 半宽", "相对首选变化 %", "烟绯占比 %", "重击与灼眼占个人 %", "可附着重击蒸发率 %",
              "场均 Q", "场均 Q 内双 E", "伤害加权暴击溢出 %"]
    for i in range(1, 5):
        header.extend(f"{i}号位{title}" for title in ["角色", "命座", "角色金", "武器", "精炼", "武器金",
                                                       "套装", "主词条", "副词条", "个人 DPS"])
    header.extend(["出场顺序", "烟绯动作与条件", "种子", "场数", "脚本 SHA-256", "看板"])
    writer.writerow(header)
    count = 0
    for k, p in sorted(rows.items(), key=lambda kv: -kv[1]["arms"]["best"]["mean"]):
        actors = ["yanfei", *ROSTERS[k], "nicole"]
        payments = set()
        best = p["arms"]["best"]
        require(p["gold"] == 4 and p["arms"][p["splits"][0]] == best, "not the locked winner")
        for tag in p["splits"]:
            a = p["arms"][tag]
            cost = tuple(a["payment"])
            require(sum(cost) == 4 and cost not in payments and a["n"] == 2048, "duplicate or wrong cost")
            payments.add(cost)
            change, half, _ = p["changes"][tag]  # Archive reports best minus alternative.
            n = a["n"]
            values = [TEAMS_CN[k], k, 4, tag, "是" if tag == p["pick"] else "否", a["mean"], a["half"],
                      -change if change else 0, half, round(-100*change/best["mean"], 6) if change else 0,
                      round(100*a["units"][0]/a["mean"], 4),
                      round(100*(a["charge"]+a["eye"])/a["units"][0], 4),
                      round(100*a["vapes"]/a["eligible"], 4) if a["eligible"] else "",
                      round(a["q"]/n, 4), round(a["double"]/n, 4), round(100*a["overflow"], 5)]
            for i, (c, w, ref, art, mains, rolls, level) in enumerate(a["members"]):
                require(level == 90, "level above four-gold cap")
                values.extend([NAMES[actors[i]], c, cost[2*i], gear[w], ref, cost[2*i+1], sets[art],
                               " / ".join(STATS.get(m, m) for m in mains),
                               " · ".join(f"{STATS.get(t,t)} {v}" for t,v in rolls), a["units"][i]])
            values.extend([" → ".join(NAMES[actors[i]] for i in a["order"]), a["field"], p["seed"], n, a["script"],
                           f"https://caomao.wiki/?four={k}&plan={tag}&round=local#view=board&team={k}&g=4"])
            require(len(header) == len(values), "missing column")
            writer.writerow(values)
            count += 1
    require(count == 161, "missing allocation")
    return out.getvalue().encode("utf-8-sig")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--csv", type=Path, help="Export a new UTF-8 CSV without overwriting existing files.")
    mode.add_argument("--check", type=Path, help="Rebuild and compare a previously exported CSV.")
    mode.add_argument("--team", choices=sorted(TEAMS), help="Print one request for dpsbench to stdout.")
    parser.add_argument("--plan", default="best", help="best, split2, original, guided, deep, etc.")
    parser.add_argument("--script", action="store_true", help="Print only the script instead of the request.")
    args = parser.parse_args()
    rows, gear, sets = locked()
    if args.team:
        p = rows[args.team]
        if args.plan not in p["arms"]:
            parser.error("available plans: " + ", ".join(p["arms"]))
        command = request(p, args.plan)
        text = command["config"] if args.script else json.dumps(command, separators=(",", ":")) + "\n"
        sys.stdout.buffer.write(text.encode("utf8"))
    else:
        payload = export(rows, gear, sets)
        if args.check:
            require(args.check.read_bytes().replace(b"\r\n", b"\n") == payload, "mismatched CSV")
        else:
            with args.csv.open("xb") as file:
                file.write(payload)
        print(f"{len(rows)} teams, 161 four-gold allocations, SHA-256 {sha(payload)}")


if __name__ == "__main__":
    main()
