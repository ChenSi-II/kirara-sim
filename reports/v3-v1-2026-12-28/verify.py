"""Read the public files back, then replay all 163 recommended rotations."""

import csv
import hashlib
from collections import defaultdict
from zipfile import ZipFile

from measure import parallel, run
from report import HERE


def table(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def replay(item):
    r, script = item
    n, seed = int(r["场数/版"]), int(r["起始种子"])
    avg = run({"team": r["编号"]}, "v3", script, n, seed, False)
    assert abs(avg - float(r["建议手法 V3 DPS"])) < 0.001, (r["编号"], r["金数"], avg)


def verify():
    by_point = defaultdict(list)
    for r in table("members.csv"):
        by_point[r["编号"], r["金数"]].append(r)
    assert len(by_point) == 1861
    with ZipFile(HERE / "scripts.zip") as archive:
        assert archive.testzip() is None
        assert len(set(archive.namelist())) == len(archive.namelist()) == 2365
        for f, count in [("points.csv", 1861), ("extra-xiao.csv", 176), ("extra-yanfei.csv", 161)]:
            data = table(f)
            assert len(data) == count
            for r in data:
                assert abs(float(r["V3 DPS"]) - float(r["V1 DPS"]) - float(r["DPS 差值"])) < 0.001
                script = archive.read(r["脚本路径"])
                if f != "extra-yanfei.csv":
                    assert hashlib.sha256(script).hexdigest() == r["脚本 SHA-256"]
                if f == "points.csv":
                    people = by_point[r["编号"], r["金数"]]
                    assert len(people) == 4
                    for k in ("V1 DPS", "V3 DPS", "DPS 差值"):
                        assert abs(sum(float(x["个人 " + k]) for x in people) - float(r[k])) < 0.001
        tasks = []
        for r in table("hutao.csv"):
            code = archive.read(r["脚本路径"])
            if r["金数"] == "4":
                assert code == (HERE / r["脚本路径"]).read_bytes()
            tasks.append((r, code.decode()))
        assert len(tasks) == 163
    parallel(replay, tasks, 8)


if __name__ == "__main__":
    verify()
