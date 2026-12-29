"""Validate matched runs, write per-point tables, and export replayable configurations."""

import csv
import hashlib
import json
import math
import re
import statistics as stats
import zipfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from collect import matched
from extra import splits
from hutao import FOUR, ORIG, THREE
from measure import WORK, read, script_n, stable_seed
from rotation import variants

HERE = Path(__file__).resolve().parent
INDEX = json.loads((WORK / "index.js").read_bytes())[0]
CHARS = INDEX["catalog"]["characters"]
WEAPONS = INDEX["catalog"]["weapons"]
TEAM = {t["id"]: t for t in INDEX["teams"]}


def write_csv(name, records):
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as target:
        data = csv.DictWriter(target, fieldnames=list(records[0]))
        data.writeheader()
        data.writerows(records)


def check(x, n):
    assert x["n"] == n == len(x["values"])
    assert abs(stats.fmean(x["values"]) - x["mean"]) < 0.0001
    assert len(x["members"]) == 4
    for m in x["members"]:
        assert len(m["dpsValues"]) == n
        assert abs(stats.fmean(m["dpsValues"]) - m["damage"] / (n * 120)) < 0.001
    assert abs(sum(m["damage"] for m in x["members"]) / (n * 120) - x["mean"]) < 0.001


def delta(a, b):
    assert len(a) == len(b)
    x, y = stats.fmean(a), stats.fmean(b)
    diff = 0 if abs(y - x) < 1e-6 else y - x
    half = 1.96 * stats.stdev([j - i for i, j in zip(a, b)]) / math.sqrt(len(a))
    state = "上升" if diff > half else "下降" if diff < -half else "持平" if not diff else "区间含零"
    return SimpleNamespace(x=x, y=y, diff=diff, pct=diff / x * 100 if x else None, half=half, state=state)


def fields(z, label=""):
    return {
        label + k: round(v, 4) if isinstance(v, float) else v
        for k, v in {
            "V1 DPS": z.x,
            "V3 DPS": z.y,
            "DPS 差值": z.diff,
            "涨跌 %": z.pct,
            "差值 95% 半宽": z.half,
            "判读": z.state,
        }.items()
    }


def versus(a, b):
    return delta(a["values"], b["values"])


def trace(x):
    h = x["hutao"]
    hits = sum(h["hits"])
    return [
        round(hits / x["n"], 2),
        round(100 * sum(h["vaped"]) / hits, 2),
        round(100 * sum(row[-1] for row in h["shadows"]) / sum(map(sum, h["shadows"])), 2),
    ]


def hu(row, p, d, bundle):
    tag = f"{row.k}-{row.g}.gz"
    op = read(WORK / "opener" / tag)
    rot = read(WORK / "rotation" / tag)
    assert p["seed"] == op["seeds"][-1] == rot["seeds"][-1]
    assert p["n"] == 256 and len(set(op["seeds"] + rot["seeds"])) == 5
    for stage in (op, rot):
        assert stage["choice"] == max(stage["refine"], key=stage["refine"].get)
        assert stage["team"] == row.k and stage["gold"] == row.g

    def resolve(x):
        while isinstance(x, str):
            x = p["v3"] if x == ORIG else op["confirm"][x]
        check(x, p["n"])
        return x

    a, b = p["v1"], p["v3"]
    third, fourth, candidate = resolve(THREE), resolve(FOUR), resolve(rot["confirm"])
    label = rot["choice"]
    gain = versus(b, candidate)
    swap = gain.state == "上升"
    code = variants(d, op)[label]
    if label == ORIG:
        assert gain.diff == 0 and code == d["script"]
    use = code if swap else d["script"]
    name = f"{row.k}-{row.g:02}.txt"
    bundle.writestr("hutao/" + name, script_n(use, row.n))
    if row.g == 4:
        (HERE / "hutao" / name).write_bytes(script_n(use, row.n).encode())
    row.label, row.gain, row.swap = label, gain, swap
    row.third, row.fourth = versus(b, third), versus(b, fourth)
    row.after = versus(a, candidate)
    row.traces = [trace(x) for x in [a, b, third, fourth, candidate]]
    out = {
        "队伍": row.title,
        "编号": row.k,
        "金数": row.g,
        "胡桃命座": d["members"][0]["cons"],
        "原手法": row.actions,
        **fields(row.z, "原手法 "),
        "入选手法": label,
        "建议": label if swap else "保留原手法",
        "入选比 V3 原手法 DPS": round(gain.diff, 3),
        "入选比 V3 原手法 %": round(gain.pct, 4),
        "换手法差值 95% 半宽": round(gain.half, 3),
        "换手法判读": gain.state,
        "入选比 V1 原手法 %": round(row.after.pct, 4),
        "建议手法 V3 DPS": round(row.after.y if swap else row.z.y, 3),
        "建议比 V1 原手法 %": round(row.after.pct if swap else row.z.pct, 4),
    }
    for title, result, metrics in zip(
        ["V1 原", "V3 原", "V3 3AZ×3", "V3 4AZ×3", "V3 入选"], [a, b, third, fourth, candidate], row.traces
    ):
        out.update(
            {
                title + " 队伍 DPS": round(result["mean"], 3),
                title + " 胡桃 DPS": round(stats.fmean(result["members"][0]["dpsValues"]), 3),
                title + " 场均重击命中": metrics[0],
                title + " 重击蒸发率 %": metrics[1],
                title + " 前三重击满影率 %": metrics[2],
            }
        )
    for title, z in [(THREE, row.third), (FOUR, row.fourth)]:
        out[title + " 比 V3 原 %"] = round(z.pct, 4)
        out[title + " 差值 95% 半宽"] = round(z.half, 3)
    out.update({"场数/版": row.n, "起始种子": p["seed"], "脚本路径": "hutao/" + name})
    return out


def member_record(ref, idx, name, cons, weapon_key, refine, x, y, n, z):
    solo = delta(x["dpsValues"], y["dpsValues"])
    weapons = {"jiegui": "金滕之镗", "clashofkings": "群王局戏", "sapwoodblade": "原木刀"}
    weapon = weapons.get(weapon_key, WEAPONS.get(weapon_key, {}).get("name", weapon_key))
    return solo, {
        **ref,
        "位置": idx + 1,
        "角色": name,
        "命座": cons,
        "武器": weapon,
        "武器编号": weapon_key,
        "精炼": refine,
        **fields(solo, "个人 "),
        "全队涨跌 %": round(z.pct, 4),
        "V1 场均战技": round(x["skills"] / n, 3),
        "V3 场均战技": round(y["skills"] / n, 3),
        "V1 场均爆发": round(x["bursts"] / n, 3),
        "V3 场均爆发": round(y["bursts"] / n, 3),
    }


def add_special(records, code, ref, p, z, plan):
    names = re.findall(r"(?m)^(\w+) char .*?cons=(\d)", code)
    arms = re.findall(r'(?m)^(\w+) add weapon="([^"]+)" refine=(\d)', code)
    assert len(names) == len(arms) == 4
    for idx, ((k, c), (who, weapon, rank)) in enumerate(zip(names, arms)):
        assert k == who
        title = "重云" if k == "chongyun" else CHARS[k]["name"]
        _, record = member_record(
            ref,
            idx,
            title,
            int(c),
            weapon,
            int(rank),
            p["v1"]["members"][idx],
            p["v3"]["members"][idx],
            p["n"],
            z,
        )
        records.append({**record, "分配编号": plan})


def archive(bundle, snapshot, specials):
    public, extra, personal, hu_rows, data = [], [], [], [], []
    for t in INDEX["teams"]:
        k = t["id"]
        names = [CHARS[key]["name"] for key in t["names"]]
        points = {p[0]: p for p in t["points"]}
        if points:
            assert set(points) == set(range(t["min"], t["max"] + 1))
        for g in range(t["min"], t["max"] + 1):
            d = json.loads((WORK / "inputs" / f"{k}-{g}.json").read_bytes())
            p = read(WORK / "pairs" / f"{k}-{g}.gz")
            n = p["n"]
            assert p["seed"] == stable_seed("qixuan-v1-v3", k, g, "holdout")
            assert n == (256 if g == 4 or t["names"][0] == "hutao" else 128)
            assert d["team"] == p["team"] == k and d["gold"] == p["gold"] == g
            assert p["digest"] == hashlib.sha256(d["script"].encode()).hexdigest()
            assert d["phase"] == p["source"]
            assert matched(d, t, points[g]) if points else d["phase"] == -1
            assert [m["name"] for m in d["members"]] == t["names"]
            assert d["script"].splitlines()[1:3] == [
                "target lvl=100 resist=0.1;",
                "energy every interval=360,361 amount=1;",
            ]
            a, b = p["v1"], p["v3"]
            check(a, n)
            check(b, n)
            z = versus(a, b)
            r = SimpleNamespace(
                k=k,
                g=g,
                title=t["title"],
                names=names,
                actions=d["rotation"]["field"],
                n=n,
                z=z,
                extra=not points,
                hist=d.get("mean"),
                people=[],
                phase=d["phase"],
                cons=[m["cons"] for m in d["members"]],
                hu=t["names"][0] == "hutao",
            )
            ref = {"队伍": r.title, "编号": k, "金数": g}
            for idx, (m, x, y) in enumerate(zip(d["members"], a["members"], b["members"])):
                solo, record = member_record(
                    ref, idx, names[idx], m["cons"], m["weapon"], m["refine"], x, y, n, z
                )
                r.people.append(solo)
                if points:
                    personal.append(record)
                else:
                    specials.append({**record, "分配编号": ""})
            path = ("main" if points else "xiao") + f"/{k}/{g:02}.txt"
            bundle.writestr(path, d["script"])
            meta = {k: d[k] for k in ("team", "gold", "phase", "duration", "at", "mean") if k in d}
            meta["members"] = [{k: m[k] for k in ("name", "cons", "weapon", "refine")} for m in d["members"]]
            meta["rotation"] = {"field": r.actions}
            meta["sha256"] = p["digest"]
            snapshot["points"][path] = meta
            published = (
                {
                    "服务器原 DPS": round(r.hist, 3),
                    "榜单阶段": d["phase"],
                    "V3 相对服务器原值 %": round((z.y / r.hist - 1) * 100, 4),
                }
                if points
                else {}
            )
            (public if points else extra).append(
                {
                    **ref,
                    "站场": names[0],
                    "队员及命座": "、".join(f"{s}{c}命" for s, c in zip(names, r.cons)),
                    **fields(z),
                    **fields(r.people[0], "站场个人 "),
                    **published,
                    "原手法": r.actions,
                    "V1 场均大合仪": round(a["rites"] / n, 3),
                    "V3 场均大合仪": round(b["rites"] / n, 3),
                    "场数/版": n,
                    "起始种子": p["seed"],
                    "脚本路径": path,
                    "脚本 SHA-256": p["digest"],
                }
            )
            if r.hu:
                hu_rows.append(hu(r, p, d, bundle))
            data.append(r)
    assert (len(public), len(extra), len(personal), len(hu_rows)) == (1861, 176, 7444, 163)
    write_csv("points.csv", public)
    write_csv("members.csv", personal)
    write_csv("hutao.csv", hu_rows)
    write_csv("extra-xiao.csv", extra)
    return data


def more(bundle, snapshot, specials):
    four, best, chong = [], [], []
    for row, code in splits():
        key, plan = row["编号"], row["分配编号"]
        p = read(WORK / "four" / (key + "-" + plan + ".gz"))
        assert p["digest"] == row["脚本 SHA-256"]
        for v in ("v1", "v3"):
            check(p[v], p["n"])
        z = versus(p["v1"], p["v3"])
        solo = delta(*(p[v]["members"][0]["dpsValues"] for v in ("v1", "v3")))
        add_special(specials, code, {"队伍": TEAM[key]["title"], "编号": key, "金数": 4}, p, z, plan)
        path = f"yanfei/{key}/{plan}.txt"
        bundle.writestr(path, script_n(code, p["n"]))
        snapshot["special"][path] = {
            k: row[k] for k in ["队伍", "编号", "金数", "分配编号", "锁定首选", "全队 DPS", "脚本 SHA-256"]
        }
        four.append(
            {k: row[k] for k in ["队伍", "编号", "金数", "分配编号", "锁定首选"]}
            | fields(z)
            | fields(solo, "烟绯 ")
            | {
                "专场原 DPS": row["全队 DPS"],
                "场数/版": p["n"],
                "起始种子": p["seed"],
                "脚本路径": path,
                "专场脚本标识": p["digest"],
            }
        )
        if row["锁定首选"] == "是":
            best.append((TEAM[key]["title"], z, solo))
    assert len(best) == 7
    write_csv("extra-yanfei.csv", four)
    for c in (0, 6):
        p = read(WORK / f"chongyun-{c}.gz")
        for v in ("v1", "v3"):
            check(p[v], p["n"])
        z = versus(p["v1"], p["v3"])
        solo = delta(*(p[v]["members"][0]["dpsValues"] for v in ("v1", "v3")))
        add_special(
            specials, p["script"], {"队伍": "重云固定队", "编号": "chong", "金数": ""}, p, z, "c" + str(c)
        )
        chong.append((c, z, solo, p["seed"]))
        bundle.writestr(f"chongyun/c{c}.txt", p["script"])
    return best, chong


def summarize():
    (HERE / "hutao").mkdir(exist_ok=True)
    temp = HERE / "scripts.zip.tmp"
    snapshot = {"index": INDEX, "points": {}, "special": {}}
    with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=8) as bundle:
        specials = []
        rows = archive(bundle, snapshot, specials)
        special, chong = more(bundle, snapshot, specials)
        assert len(specials) == 4 * (161 + 176 + 2)
        write_csv("extra-members.csv", specials)
        bundle.write(WORK / "sources.json", "sources.json")
        bundle.writestr("snapshot.json", json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")))
    temp.replace(HERE / "scripts.zip")
    return rows, special, chong


if __name__ == "__main__":
    from inline_data import embed
    from standalone import build
    from summary import markdown

    rows, special, chong = summarize()
    markdown(rows, special, chong, HERE / "README.md")
    embed(rows, HERE / "qixuan-dps.html")
    build()
    print(len(rows), Counter(r.z.state for r in rows if not (r.hu or r.extra)))
