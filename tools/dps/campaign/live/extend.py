"""Join non-overlapping verified cohorts without relabelling the replay host."""
import argparse
import csv
from collections import Counter
import io
import json
from pathlib import Path
import zipfile

from ..model import require
from .archive import filename
from .catalog import read_catalog
from .engine import SEED_SPACE
from .export import csv_bytes, zip_write
from .recompare import asset
from .roster import TEAMS
from .rules import gold_range
from .run import encode
from .verify_bundle import signature


def join(old, new, output, kind):
    survey = kind == 'survey'
    label = 'kirara-120-c1-p0.js' if survey else 'study.json'
    catalog = read_catalog()
    require(not output.exists(), 'use a new archive name')
    temporary = output.with_name('.'+output.name+'.tmp')
    with zipfile.ZipFile(old) as first, zipfile.ZipFile(new) as second, zipfile.ZipFile(temporary,'w') as out:
        docs = []
        hosts = {}
        counts = Counter()
        table = []
        for z in (first,second):
            raw = json.loads(z.read(label))
            doc = raw[0] if survey else raw
            require(doc['seedSpace'] == SEED_SPACE and doc['origin'] and doc['engine'], 'input header')
            require(survey and doc['phase'] == 0 or not survey and
                    0 <= doc['a'] < doc['b'] <= 3, 'phase mismatch')
            if docs:
                prev = docs[0]
                for key in ('origin','seedSpace','a','b','phase'):
                    require(prev.get(key) == doc.get(key), 'incompatible cohorts')
            for team in doc['teams']:
                require(team not in hosts, 'duplicate team in cohort')
                hosts[team] = (z, doc.get('engines',{}).get(team,doc['engine']))
            if survey:
                counts.update({k:doc[k] for k in ('points','samples','replays','cases')})
            else:
                counts.update(doc['counts'])
                rows = list(csv.reader(io.StringIO(z.read('cross.csv').decode('utf-8-sig'))))
                if table:
                    require(rows[0] == table[0], 'comparison data schema')
                    rows = rows[1:]
                table.extend(rows)
            docs.append(doc)
        teams = [t.key for t in TEAMS]
        require(set(teams) == set(hosts), 'omitted or unexpected team')
        points = 0
        for t in TEAMS:
            z, origin = hosts[t.key]
            lo, hi = gold_range(t.names,catalog)
            points += hi-lo+1
            if survey:
                for g in range(lo,hi+1):
                    name = filename(0,t.key,g)
                    data = z.read(name)
                    row, = json.loads(data)
                    require((row['team'],row['gold'],row['actions']['engine']) ==
                            (t.key,g,origin), 'mismatched survey data')
                    zip_write(out,name,data)
            else:
                name = asset(doc['a'],doc['b'],t.key)
                data = z.read(name)
                row, = json.loads(data)
                require(row['team'] == t.key and row['engine'] == origin and
                        list(row['rows']) == [str(g) for g in range(lo,hi+1)], 'study fields')
                zip_write(out,name,data)
        require(points == counts['points'], 'incorrect point counts')
        head = dict(docs[0],teams=teams,engines={k:hosts[k][1] for k in teams})
        if survey:
            head.update(counts)
            zip_write(out,label,encode([head]))
        else:
            head['counts'] = counts
            require(len(table) == 1 + counts['studies'], 'comparison rows')
            zip_write(out,label,encode(head))
            zip_write(out,'cross.csv',csv_bytes(table))
    temporary.replace(output)
    print(kind,dict(counts),signature(output),flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old', required=True, type=Path)
    p.add_argument('--new', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--kind', required=True, choices=('survey','study'))
    p.add_argument('--old-sha', required=True)
    p.add_argument('--new-sha', required=True)
    args = p.parse_args()
    require(signature(args.old)==args.old_sha and signature(args.new)==args.new_sha,'cohort checksums')
    join(args.old,args.new,args.output,args.kind)


if __name__ == '__main__':
    main()
