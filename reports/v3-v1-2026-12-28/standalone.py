"""Build the offline website from the exported tables. No simulator, server or package installs needed."""

import base64
import csv
import json
import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / "tools/dps/dashboard"
WEB = HERE / "web"


def asset(name):
    return base64.b64encode((ASSETS / ("kirara-" + name)).read_bytes()).decode("ascii")


def tables():
    files = {}
    for key, count in [
        ("points", 1861),
        ("members", 7444),
        ("hutao", 163),
        ("extra-yanfei", 161),
        ("extra-xiao", 176),
        ("extra-members", 1356),
    ]:
        with (HERE / (key + ".csv")).open(encoding="utf-8-sig", newline="") as f:
            header, *rows = csv.reader(f)
        assert len(rows) == count and all(len(row) == len(header) for row in rows)
        files[key] = [header, rows]
    return files


def scripts():
    # Long scripts share most of their lines. Store every distinct line once.
    lines, configs = {}, {}
    with zipfile.ZipFile(HERE / "scripts.zip") as archive:
        for path in archive.namelist():
            if path.endswith(".txt"):
                configs[path] = [
                    lines.setdefault(line, len(lines)) for line in archive.read(path).decode().split("\n")
                ]
        teams = json.loads(archive.read("snapshot.json"))["index"]["teams"]
    assert len(configs) == 2363
    return list(lines), configs, {t["id"]: [t["title"], t["names"]] for t in teams}


def changes():
    doc = (HERE / "changes.md").read_text(encoding="utf8")
    rows = [
        [c.strip() for c in line.strip("|").split("|")]
        for line in doc.splitlines()
        if line.startswith("| ") and not line.startswith(("| ---", "| 角色", "| 精炼"))
    ]
    hu = [s[2:].replace("`", "").split("不同阵容")[0] for s in doc.splitlines() if s.startswith("- ")]
    assert rows and all(len(row) == 5 for row in rows) and len(hu) == 4
    return {
        "rows": rows[:-5],
        "weapon": rows[-5:],
        "hu": hu,
        "rite": next(s for s in doc.splitlines() if s.startswith("小合仪的")),
        "note": next(s for s in doc.splitlines() if s.startswith("装备者的")),
    }


def portraits():
    js = (ASSETS / "kirara.js").read_text(encoding="utf8")
    icons = dict(re.findall(r"^  (\w+):'(<[^']+)'", js, re.MULTILINE))
    icons["pingmo"] = re.search(r"const lotus='([^']+)'", js)[1]
    icons["qingping"] = re.search(r"const go='([^']+)'", js)[1]
    return {
        "faces": re.search(r"const faces='([^']+)'", js)[1].split(),
        "icons": {
            k: icons[k] for k in ["pingmo", "qingping", "nicole", "anastasya", "danica", "valeriy", "mitya"]
        },
    }


def build():
    lines, configs, teams = scripts()
    files = tables()
    for name, (header, rows) in files.items():
        if not name.endswith("members"):
            assert all(row[header.index("脚本路径")] in configs for row in rows)
    cy = [
        [v.strip() for v in row.strip("|").split("|")]
        for row in (HERE / "README.md").read_text(encoding="utf8").splitlines()
        if re.match(r"^\| [06] 命 \|", row)
    ]
    assert len(cy) == 2
    # Keep the special 4-gold allocations separate from main-board builds of the same team.
    by_plan = {}
    for name in ("members", "extra-members"):
        for row in files[name][1]:
            plan = row[20] if name == "extra-members" else ""
            by_plan.setdefault((row[1], row[2], plan), []).append(row)
    assert len(by_plan) == 2200
    for name in ("points", "extra-xiao", "extra-yanfei"):
        for row in files[name][1]:
            plan = row[3] if name == "extra-yanfei" else ""
            members = by_plan[row[1], row[2], plan]
            assert [m[3] for m in members] == ["1", "2", "3", "4"]
            for i in (5, 6, 7):
                assert abs(sum(float(m[i + 4]) for m in members) - float(row[i])) < 0.001
    for row in cy:
        members = by_plan["chong", "", "c" + row[0][0]]
        for i, value in enumerate(row[1].split(" → ")):
            assert round(sum(float(m[9 + i]) for m in members)) == int(value.replace(",", ""))
    data = {
        "files": files,
        "lines": lines,
        "scripts": configs,
        "teams": teams,
        "changes": changes(),
        "chong": cy,
        **portraits(),
    }
    doc = (WEB / "shell.html.in").read_text(encoding="utf8")
    doc = doc.replace("@STYLE@", (WEB / "report.css").read_text(encoding="utf8"))
    doc = doc.replace("@CLIENT@", (WEB / "report.js").read_text(encoding="utf8"))
    for key, file in [
        ("ART", "harbor.webp"),
        ("FACES", "faces.webp"),
        ("AYAKA", "ayaka.webp"),
        ("MARK", "mark.svg"),
    ]:
        doc = doc.replace("@" + key + "@", asset(file))
    doc = doc.replace(
        "@DATA@", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    )
    assert not re.search(r"@[A-Z]{3,}@", doc)
    path = HERE / "index.html"
    path.write_bytes(doc.encode())
    print(path, path.stat().st_size)


if __name__ == "__main__":
    build()
