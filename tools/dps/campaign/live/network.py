"""Merge exclusively checked holdout shards and publish a score-free policy summary."""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

from ..model import require
from .catalog import read_catalog
from .discover import digest
from .engine import SEED_SPACE, stable_seed
from .export import csv_bytes, zip_write
from .guide import SCREEN
from .rank_check import N, VERSION, describe, validate_rows
from .roster import BY_KEY, TEAMS
from .rules import gold_range
from .run import atomic, encode, load_latest

INDEX = 'kirara-120-c1-network.js'
NICOLE = frozenset(t.key for t in TEAMS if t.names[0]=='yanfei' and 'nicole' in t.names)
FOCUS = 'kirara-120-c1-model-nicole.js'


def checked(z, engines, catalog):
    """Derive all public aggregates from the simulation rows in a sealed file."""
    doc, = json.loads(z.read(INDEX))
    require(doc['version']==VERSION and doc['seedSpace']==SEED_SPACE and doc['n']==N
            and doc['screen']==SCREEN and doc['size']==768 and doc['width']==8,'different protocol')
    records, totals, origins = [], Counter(), Counter()
    require(len(z.namelist())==len(set(z.namelist())),'duplicate archive entry')
    streams=iter(z.read('replay.jsonl').splitlines())
    plan_ids=[]
    for k, summary in doc['teams'].items():
        team=BY_KEY[k]
        lo,hi=gold_range(team.names,catalog)
        trained=json.loads(z.read(f'weights/{k}.json'))
        sha=hashlib.sha256(z.read(f'weights/{k}.npz')).hexdigest()
        held=list(range(lo,hi+1,5))
        require(trained['sha256']==sha==summary['sha256'] and trained['trained']==summary['trained']
                and trained['team']==k and trained['engine']==SEED_SPACE and
                summary['held']==trained['heldGold']==held and
                trained['trainGold']==[g for g in range(lo,hi+1) if g not in held],
                'weights or holdout partition mismatch')
        rows, counts = [], Counter()
        for g in held:
            trial=json.loads(z.read(f'trials/{k}/{g:02d}.json'))
            h=trial['meta']
            require((h['team'],h['gold'],h['n'],h['version'],h['seedSpace'],h['model'])==
                    (k,g,N,VERSION,SEED_SPACE,sha) and h['engine'] in engines,'origin mismatch')
            origins[h['engine']]+=1
            counts.update(budgets=1,skipped=h['skipped'])
            used=set()
            for item in trial['rows']:
                job,j=item['job'],item['j']
                seed=stable_seed(SEED_SPACE,VERSION,k,g,j)
                require(0<=j<4 and j not in used and job['seed']==seed and len(job['actions'])==4,
                        'duplicate group or wrong seed')
                used.add(j)
                rows.append(validate_rows(job,item['values']))
                counts.update(groups=1,samples=N*len(item['values']))
                plan_ids.append((team.title,g,j+1,seed))
                for script in job['configs']:
                    require(json.loads(next(streams))==dict(n=N,seed=seed,config=script,
                                                            goal=team.goal,detail=True),
                            'cannot reproduce a policy trial')
        require(counts==summary['counts'] and describe(rows)==summary['pairs'],'team statistics')
        totals.update(counts)
        records.extend(rows)
    # A single-host version of the packer originally recorded the engine in
    # each raw trial but did not repeat it in the pooled metadata.
    if 'origins' not in doc:
        require(len(origins)==1,'missing multi-host metadata')
        doc['origins']=dict(origins)
    require(next(streams,None) is None and doc['counts']==totals and doc['origins']==origins
            and describe(records)==doc['pairs'],'pooled statistics')
    table=list(csv.reader(io.StringIO(z.read('holdout.csv').decode('utf-8-sig'))))
    require([tuple(r[:4]) for r in table[1:]]==[tuple(map(str,r)) for r in plan_ids],'CSV identities')
    return doc, records, table


def check_scope(keys, focus, interim):
    if interim:
        require(focus and keys and keys <= NICOLE, 'interim results limited to Yanfei with Nicole')
    else:
        require(keys == (NICOLE if focus else set(BY_KEY)), 'missing teams')


def merge(parts, bundle, engines, focus=False, interim=False):
    catalog=read_catalog()
    require(not bundle.exists(),'output exists')
    records, teams, table, streams = [], {}, [], []
    totals, origins = Counter(), Counter()
    temp=bundle.with_name('.'+bundle.name+'.tmp')
    with zipfile.ZipFile(temp,'w') as out:
        for f in parts:
            with zipfile.ZipFile(f) as z:
                doc, rows, csv_rows = checked(z,engines,catalog)
                require(not teams.keys() & doc['teams'].keys(),'duplicate team')
                if table:
                    require(table[0]==csv_rows[0],'different columns')
                    csv_rows=csv_rows[1:]
                table.extend(csv_rows)
                streams.append(z.read('replay.jsonl').rstrip(b'\n'))
                totals.update(doc['counts'])
                origins.update(doc['origins'])
                records.extend(rows)
                teams.update(doc['teams'])
                for k,s in doc['teams'].items():
                    for name in [f'weights/{k}.npz',f'weights/{k}.json',
                                 *(f'trials/{k}/{g:02d}.json' for g in s['held'])]:
                        zip_write(out,name,z.read(name))
        check_scope(set(teams),focus,interim)
        joined=dict(doc,counts=totals,origins=origins,teams=teams,pairs=describe(records))
        zip_write(out,INDEX,encode([joined]))
        zip_write(out,'holdout.csv',csv_bytes(table))
        zip_write(out,'replay.jsonl',b'\n'.join(streams)+b'\n')
        zip_write(out,'sources.json',encode([digest(p) for p in parts]))
    with zipfile.ZipFile(temp) as z:
        checked(z,engines,catalog)
    temp.replace(bundle)
    print('merged',len(teams),dict(totals),digest(bundle),flush=True)


def install(bundle,checksum,public,engines,focus=False,interim=False):
    require(digest(bundle)==checksum,'bundle digest')
    index,=load_latest(public/'kirara-120-c1-index.js')
    require(index['meta']['seedSpace']==SEED_SPACE and index['meta']['engine'] in engines,'other campaign')
    with zipfile.ZipFile(bundle) as z:
        doc,_,_=checked(z,engines,read_catalog())
        check_scope(set(doc['teams']),focus,interim)
        require(set(BY_KEY)=={r['id'] for r in index['teams']},'different roster')
        dest=public/(FOCUS if focus else INDEX)
        payload=z.read(INDEX)
        if dest.exists() and dest.read_bytes()!=payload:
            old,=load_latest(dest)
            require(focus and set(old['teams']) < set(doc['teams'])
                    and all(doc['teams'][k]==v for k,v in old['teams'].items())
                    and all(old[k]==doc[k] for k in ('version','seedSpace','n','screen','width','size')),
                    'another report is installed')
        atomic(dest,payload)
    print('published',len(doc['teams']),doc['counts'],doc['pairs'],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary',type=Path,required=True)
    p.add_argument('--origin',required=True)
    p.add_argument('--part',action='append',type=Path)
    p.add_argument('--nicole',action='store_true')
    p.add_argument('--interim',action='store_true',help='allow completed Nicole team shards only')
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--public',type=Path)
    p.add_argument('--sha256')
    args=p.parse_args()
    engines={digest(args.binary),args.origin}
    if args.public and args.sha256 and not args.part:
        install(args.bundle,args.sha256,args.public,engines,args.nicole,args.interim)
    elif args.part and not args.public:
        merge(args.part,args.bundle,engines,args.nicole,args.interim)
    else:
        p.error('use --part to merge or --public and --sha256 to install')


if __name__=='__main__':
    main()
