"""Publish verified independent trials, retaining every previous comparison."""
import argparse
import hashlib
from pathlib import Path

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_progress import public_arm
from .duet_search import file_at
from .engine import SEED_SPACE
from .network import NICOLE
from .roster import BY_KEY
from .rotations import label
from .rules import DURATION,Plan,render,validate
from .run import atomic,encode,load_latest
from .sense_joint import key,tag,modes,summarize,VERSION,N,PAIRS
from .sense_report import compare


def extend(old,new):
    """Only new team/budget entries and new methods are permitted."""
    require(all(old[x]==new[x] for x in ('version','seedSpace','engine','model','n','costPerPoint')),
            'changed experimental protocol')
    by={(r['team'],r['gold']):r for r in new['points']}
    for r in old['points']:
        after=by.get((r['team'],r['gold']))
        require(after and r['seed']==after['seed'] and r['samples']<=after['samples'] and
                all(after[name].get(k)==v for name in ('arms','pairs') for k,v in r[name].items()),
                'previously verified outcomes were removed or changed')


def check(a,d):
    info=load_latest(a.models/'summary.json')
    require(d['version']==VERSION and d['seedSpace']==SEED_SPACE and d['n']==N and d['replay']>=4
            and d['engine']==info['engine']==load_latest(a.root/'manifest.json')['engine']
            and d['model']==info['weights']==digest(a.models/'weights.npz') and
            d['part'] in ('guided','polish') and info['mode']=='ready' and not info['inner'],
            'wrong engine, seed space or model')
    catalog=read_catalog()
    pools={k:Pool(BY_KEY[k],catalog) for k in NICOLE}
    all_points={(k,g) for k,p in pools.items() for g in range(p.low,p.high+1)}
    require(len(all_points)==225,'changed scope')
    previous=set()
    for row in d['points']:
        k,g=row['team'],row['gold']
        require((k,g) in all_points-previous,'unknown or duplicate point')
        previous.add((k,g))
        pool=pools[k]
        phase='polish' if 'polish' in row['arms'] else 'guided'
        work=inflate(a.out/k/tag(k,g,phase))
        raw=work['arms']
        require(row['seed']==key(k,g) and row['samples']==N*len(raw) and row['at']==work['at'] and
                set(row['arms'])==set(raw)==set(modes(k,phase)) and (phase=='guided' or d['part']==phase),
                'incomplete or mismatched comparisons')
        for mode,rec in raw.items():
            p=Plan.decode(rec['plan'])
            validate(p,pool.team,catalog,g)
            f=a.root/k/f'{g:02d}-2.json.gz' if mode=='original' else file_at(getattr(a,mode),k,g)
            require(rec['source']==digest(f) and rec['seed']==row['seed'] and len(rec['values'])==N and
                    rec['script']==hashlib.sha256(render(p,pool.team,DURATION,N).encode()).hexdigest(),
                    'published source does not match the locked script')
            x=public_arm(pool,raw['original'],rec)
            x.update({key:rec[key] for key in ('cost','width','extra','script')})
            x.update(equipment=p.members,rotation=p.rotation,order=label(pool.team,p)['order'],
                     success=rec['metrics']['success'],eligible=rec['metrics']['eligible'])
            item=row['arms'][mode]
            require(encode(x['equipment'])==encode(item['equipment']) and list(p.rotation)==item['rotation']
                    and all(item[key]==v for key,v in x.items() if key not in ('equipment','rotation','order'))
                    and encode(x['order'])==encode(item['order']),'incorrect arm')
            for m in p.members:
                require(d['gear'][m.weapon]==catalog['weapons'][m.weapon]['name'] and
                        d['sets'][m.artifact]==catalog['sets'][m.artifact],'equipment label')
        effects={}
        for one,two in PAIRS:
            if one in raw and two in raw:
                test=compare(raw,one,two)
                if raw[one]['script']==raw[two]['script']:
                    require(test[:2]==[0,0],'same script differs')
                    test[3]='same'
                effects[one+'-'+two]=test
        require(effects==row['pairs'],'incorrect difference or uncertainty')
    require(d['points'] and d['summary']==summarize(d['points']) and
            d['samples']==sum(row['samples'] for row in d['points']) and
            d['at']==max(row['at'] for row in d['points']),'wrong summary')
    if a.all:
        require(previous==all_points and all(d['part'] in r['arms'] for r in d['points']),
                'not all budgets verified')


def overview(doc):
    """Small mobile view. Its ID is the verification timestamp and sample count."""
    keys = ('original', 'tune', 'guided', 'polish')
    return dict(version='joint-summary-1', at=doc['at'], seedSpace=doc['seedSpace'], engine=doc['engine'],
                n=doc['n'], samples=doc['samples'], summary=doc['summary'],
                rows=[[r['team'], r['gold'], *[r['arms'][k]['mean'] if k in r['arms'] else None
                                            for k in keys], r['pairs']] for r in doc['points']])


def install_summary(folder, doc, before):
    target = folder/'kirara-120-c1-joint-brief.js'
    body = encode([overview(doc)])
    if target.exists():
        require(before and target.read_bytes() in (body, encode([overview(before)])),
                'unexpected mobile comparison')
    atomic(target, body)
    target.chmod(0o644)
    require(target.read_bytes() == body, 'different overview')
    print('brief', len(body), digest(target), flush=True)


def main(a):
    require(digest(a.file)==a.sha256,'stale file')
    doc,=load_latest(a.file)
    check(a,doc)
    if a.public:
        f=a.public/'kirara-120-c1-joint.js'
        before=None
        if f.is_file():
            require(a.previous and digest(f)==a.previous,'unexpected current file')
            before=load_latest(f)[0]
            extend(before,doc)
        else:
            require(not a.previous,'previous report is missing')
        data=encode([doc])
        require(hashlib.sha256(data).hexdigest()==a.sha256,'serialized data changed')
        atomic(f,data)
        f.chmod(0o644)
        require(digest(f)==a.sha256,'failed install')
        install_summary(a.public,doc,before)
    print('verified',len(doc['points']),doc['samples'],a.sha256,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','out','models','guided','tune','file'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--polish',type=Path)
    p.add_argument('--public',type=Path)
    p.add_argument('--all',action='store_true')
    p.add_argument('--previous')
    p.add_argument('--sha256',required=True)
    main(p.parse_args())
