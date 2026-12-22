"""Build public JSON from the verified 4-gold archives, without simulator access.

python four_assets.py DEST
The output directory must be fresh. File names omit the site prefix
(e.g. four-local.js). Scripts inside these documents are served as JSON,
never evaluated.
"""
import argparse
import json
import hashlib
from pathlib import Path
from zipfile import ZipFile

from verify import ROOT, TEAMS, index, read, require, samples, table, verify, sha


def origins(z, local, source):
    """Derive the origin of the eight online finalists from logged, reviewed trials.

    Positions and ranks exposed to the UI start at 1. 'same' below means the
    exact encoded plan, not necessarily every equivalent rendered script.
    """
    points = []
    for part in local["points"]:
        team, pick = part["team"], part["pick"]
        winner = pick["tag"]
        require(winner in {f"online{i}" for i in range(4)}, "unexpected winner")
        best = part["review"]["arms"]["best"]
        def step(rep, lane, number):
            side = lane if number > 1 else "shared"
            return read(z, f"rounds/{team}/{rep}-{side}-{number:02}.gz")["row"]

        direct = {json.dumps(p, separators=(",",":")) for i in range(4) for j in range(1,13)
                  for p in step(i,"direct",j)["plans"]}
        finalists = []
        path = []
        for rep in range(4):
            key = f"online{rep}"
            rows = [step(rep,"online",j) for j in range(1,13)]
            end = rows[-1]
            target = end["plans"][end["order"][0]]
            j = next(j for j,row in enumerate(rows) if target in row["plans"])
            first = rows[j]
            idx = first["plans"].index(target)
            pos = first["selection"]["indices"][idx]
            require(j > 0 and 96 <= idx < 192 and 96 <= pos < 1280 and
                    first["selection"]["train"] == j*192, "not proposed by the online selector")
            finalists.append(dict(rep=rep+1, step=j+1, pool=pos+1, rank=idx-95,
                                   won=first["order"][0]==idx, script=pick["ids"][key],
                                   direct=json.dumps(target, separators=(",",":")) in direct))
            if key != winner:
                continue
            require(target==[best["members"],best["rotation"]] and best["script"]==pick["ids"][key],
                    "different locked finalist")
            before = rows[0]["plans"][0]
            for i,row in enumerate(rows):
                require(row["plans"][0]==before, "discontinuous search path")
                loc = row["order"][0]
                after = row["plans"][loc]
                if not loc:
                    continue
                fields = [k for k in range(4) if before[0][k]!=after[0][k]]
                if before[1]!=after[1]:
                    fields.append(4)
                require(fields, "leader did not change")
                origin = row["selection"]["indices"][loc]
                rank = loc-95 if i>0 and loc>=96 else 0
                path.append(dict(step=i+1, pool=origin+1, rank=rank, axes=fields))
                before = after
            require(before==target and path[-1]["step"]==j+1 and path[-1]["rank"]==idx-95 and
                    path[-1]["pool"]==pos+1, "last change differs from first discovery")
        points.append(dict(team=team, winner=winner, finalists=finalists, path=path))
    return dict(version="four-origins-1", gold=4, engine=local["engine"], seedSpace=local["seedSpace"],
                source=source, at=local["at"], samples=0, points=points)


def emit(base):
    entries = dict((path, code) for code,path in
                   (line.split("  ", 1) for line in (ROOT/"SHA256SUMS").read_text().splitlines()))
    def load(name, doc):
        filename = "evidence/"+name+".zip"
        path = ROOT/filename
        require(entries[filename] == index(path), "archive digest mismatch")
        verify(path)
        with ZipFile(path) as z:
            return table(z,doc)
    full = load("reviewFour","four.json")
    deep = load("deepFour","four.json")
    ab = load("fourCross","four-cross.json")
    local = load("localFour","four-speed.json")
    why = load("explainFour","four-explain.json")
    require(deep["kind"] == "deep" and full["kind"] == "review" and
            full["at"] >= deep["at"] and full["seedSpace"] == deep["seedSpace"] == ab["seedSpace"],
            "mix of different studies")
    codes = {key:{} for key in TEAMS}
    with ZipFile(ROOT/"evidence"/"reviewFour.zip") as z:
        for row in samples(z):
            content = row["config"]
            digest = sha(content.replace("iteration=2048 ","iteration=1 ",1).encode())
            require(row["id"] == digest, "script hash mismatch")
            codes[row["team"]][digest] = content
    base.mkdir(parents=True,exist_ok=False)
    info = dict(version="four-public-1", engine=full["engine"], seedSpace=full["seedSpace"],
                gold=4, at=full["at"], deepAt=deep["at"], review=full["samples"],
                deep=deep["samples"], cross=ab["samples"], rows=[], assets={})
    def output(tag, value):
        text = json.dumps([value], ensure_ascii=False, separators=(",",":"), allow_nan=False)
        data = text.encode("utf8")
        require(all(k not in text.lower() for k in ("password","/home/","private key","winscp",
                "c:/users/","\\users\\","<script","</script")), "non-public content")
        (base/(tag+".js")).write_bytes(data)
        return hashlib.sha256(data).hexdigest()
    by_team = {p["team"]:p for p in deep["points"]}
    for p in full["points"]:
        k = p["team"]
        q = by_team[k]
        require({r["script"] for r in p["arms"].values()} == set(codes[k]) and
                all(r["script"] == p["arms"][key]["script"] for key,r in q["arms"].items()),
                "unaccounted finalist")
        info["assets"][k] = output("four-scripts-"+k, dict(team=k,at=full["at"],gold=4,
               seed=p["seed"],engine=full["engine"],n=full["n"],codes=codes[k]))
        info["rows"].append(dict(team=k,search=p["work"]["samples"],cover=p["covered"],
                                 race=p["select"],verify=p["samples"],count=len(p["splits"]),
                                 deep=q["samples"],cross=next(v["samples"] for v in ab["points"] if v["team"]==k)))
    info["samples"] = sum(r[k] for r in info["rows"] for k in ("search","cover","race","verify","cross","deep"))
    require(sum(r["count"] for r in info["rows"]) == 161 and
            sum(r["verify"] for r in info["rows"]) == info["review"],"incomplete plan coverage")
    output("four-overview",info)
    output("four",deep)
    require(output("four-review",full)==local["previous"],"version of the prior review")
    require(output("four-local",local)==why["source"],"wrong local search")
    output("four-cross",ab)
    output("four-explain",why)
    with ZipFile(ROOT/"evidence"/"localFour.zip") as z:
        output("four-origins", origins(z,local,why["source"]))
    print(json.dumps({f.stem:index(f) for f in sorted(base.glob('*.js'))}, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dest",type=Path)
    emit(cli.parse_args().dest)
