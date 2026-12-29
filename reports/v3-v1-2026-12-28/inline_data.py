"""Embed a compact snapshot from the same unrounded records as the report."""

import json
from statistics import median

from summary import group, med


def embed(rows, path):
    main = [r for r in rows if not r.extra]
    base = [r for r in main if not r.hu]
    budgets = [4, 12, 24, None]
    drivers = group(base, lambda r: r.names[0])
    team = [[name, *[round(med(rr, n), 2) for n in budgets]] for name, rr in drivers.items()]
    team.sort(key=lambda t: -t[-1])
    people = []
    for name in ["魈", "刻晴", "甘雨", "申鹤", "钟离", "萍末", "青枰", "烟绯", "闲云", "夜兰", "神里绫华"]:
        people.append(
            [
                name,
                *[
                    round(
                        median(
                            r.people[r.names.index(name)].pct
                            for r in base
                            if name in r.names and (g is None or r.g == g)
                        ),
                        2,
                    )
                    for g in budgets
                ],
            ]
        )
    people.sort(key=lambda t: -t[-1])

    def values(z):
        return [
            round(z.x),
            round(z.y),
            round(z.diff),
            round(z.pct, 2),
            round(z.half),
            int(z.state == "区间含零"),
        ]

    teams = []
    for k, rr in group(main, lambda r: r.k).items():
        t = rr[0]
        obj = {"id": k, "name": t.title, "names": t.names, "points": {}}
        for r in rr:
            point = [values(r.z), [values(j) for j in r.people], r.cons, r.n]
            if r.hu:
                point.append(
                    [
                        r.actions,
                        r.label,
                        r.swap,
                        values(r.gain),
                        values(r.third),
                        values(r.fourth),
                        round(r.after.pct, 2),
                        [tr[1] for tr in r.traces[1:]],
                    ]
                )
            obj["points"][r.g] = point
        teams.append(obj)
    by_gold = {}
    for metric, groups in [("team", team), ("people", people)]:
        by_gold[metric] = {}
        for g in sorted({r.g for r in base}):
            per_gold = []
            candidates = [r for r in base if r.g == g]
            for name, *_ in groups:
                if metric == "team":
                    vals = [r.z.pct for r in candidates if name == r.names[0]]
                else:
                    vals = [r.people[r.names.index(name)].pct for r in candidates if name in r.names]
                if vals:
                    per_gold.append([name, len(vals), *[round(fn(vals), 2) for fn in (min, median, max)]])
            by_gold[metric][g] = sorted(per_gold, key=lambda a: -a[3])
    data = {"team": team, "people": people, "teams": teams, "byGold": by_gold}
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    doc = path.read_text(encoding="utf8")
    left = doc.index(">", doc.index('<script id="qx-data"')) + 1
    right = doc.index("</script>", left)
    updated = (doc[:left] + payload + doc[right:]).encode()
    assert len(updated) < 1_000_000
    path.write_bytes(updated)
