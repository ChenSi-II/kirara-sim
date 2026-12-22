"""Verify a complete price split and the paired archives before publication."""
import argparse
import hashlib
from pathlib import Path
import zipfile

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_search import file_at
from .engine import SEED_SPACE
from .network import NICOLE
from .ranker import holdout
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import atomic,encode,load_latest
from .tempo_arena import ARMS,BANK,COST,STAGES,VERSION,WIDTH,seeds
from .tempo_report import SCREEN,VERIFY,account,check_replay,fit_info,point,summary


def check(a,d,z):
    cfg=load_latest(a.out/'settings.json')
    info=load_latest(a.tempo/'summary.json')
    require(d['version']==VERSION and d['seedSpace']==SEED_SPACE and
            d['engine']==info['engine']==load_latest(a.root/'manifest.json')['engine'] and
            d['model']==info['weights']==digest(a.tempo/'weights.npz') and
            d['policy']==info['origin']['model']==digest(a.models/'weights.npz') and
            d['sensor']==info['origin']['sensor'] and d['fit']==fit_info(info) and
            not d['pilot'] and not info['pilot'] and d['replayed']>=4 and d['n']==VERIFY and
            (d['bank'],d['stages'],d['cost'],d['width'])==(BANK,list(STAGES),COST,WIDTH) and
            all(d[k]==v for k,v in cfg.items()),'unexpected model or protocol')
    require(z.read('study.json')==encode(d) and z.read('settings.json')==encode(cfg)
            and z.read('model/summary.json')==encode(info) and
            hashlib.sha256(z.read('model/weights.npz')).hexdigest()==d['model'] and
            hashlib.sha256(z.read('party/weights.npz')).hexdigest()==d['policy'],'archive mismatch')
    catalog=read_catalog()
    keys=d['teams']
    require(set(keys)==NICOLE and len(keys)==len(NICOLE),'incomplete teams')
    pools={k:Pool(BY_KEY[k],catalog) for k in keys}
    unseen=set()
    training=set()
    for k,pool in pools.items():
        require(hashlib.sha256(z.read('policies/'+k+'.npz')).hexdigest()==info['origin']['policies'][k],
                'different action policy')
        for g in range(pool.low,pool.high+1):
            (unseen if holdout(pool,g) else training).add((k,g))
    require(len(unseen)==48 and len(training)==177 and set(map(tuple,info['fit']))==training and
            len(info['fit'])==177 and not info['check'] and
            set(map(tuple,load_latest(a.models/'summary.json')['training']))==training,
            'wrong split')
    log=hashlib.sha256()
    examples=[]
    for row in d['points']:
        k,g=row['team'],row['gold']
        require((k,g) in unseen,'unexpected or duplicated test point')
        unseen.remove((k,g))
        pool=pools[k]
        f=file_at(a.out,k,g)
        raw=f.read_bytes()
        require(z.read(f'trials/{k}/{g:02d}.gz')==raw,'trial archive changed')
        log.update(raw)
        r=inflate(f)
        require(r['source']==digest(file_at(a.guided,k,g)) and r['weights']==info['weights']
                and not r['pilot'] and r['seed']==seeds(k,g) and r['version']==VERSION and
                all(len(r['screens'][key][0])==WIDTH+int(key=='extra')*r['extra'] for key in ARMS),
                'inconsistent result')
        plans=[Plan.decode(x) for x in r['plans']]
        require(plans[0]==Plan.decode(inflate(file_at(a.guided,k,g))['options'][0]),'different parent')
        screens=[r[tag] for tag in SCREEN]
        account(r,screens)
        check_replay(r,pool,plans,screens,r['picks'],None,0)
        require(encode(row)==encode(point(pool,r,plans,r['picks'])),'wrong endpoint')
        for idx,j in enumerate(row['tested']):
            p=plans[j]
            validate(p,pool.team,catalog,g)
            for b in p.members:
                require(d['gear'][b.weapon]==catalog['weapons'][b.weapon]['name'] and
                        d['sets'][b.artifact]==catalog['sets'][b.artifact],'wrong label')
            examples.append(encode(dict(team=k,gold=g,index=idx,config=render(p,pool.team,DURATION,VERIFY),
                    seed=row['seed'],goal=pool.team.goal,n=VERIFY,detail=True,values=r['tests'][str(j)]['values'])))
    require(not unseen and log.hexdigest()==d['hash'] and d['summary']==summary(d['points'])
            and d['samples']==sum(r['samples'] for r in d['points'])
            and d['at']==max(r['at'] for r in d['points'])
            and z.read('replay.jsonl').splitlines()==examples,'missing example or incorrect totals')
    return len(examples)


def main(a):
    require(digest(a.file)==a.sha256 and digest(a.bundle)==a.archive,'unrecognized release files')
    d,=load_latest(a.file)
    with zipfile.ZipFile(a.bundle) as z:
        require(z.testzip() is None,'invalid archive')
        n=check(a,d,z)
    if a.public:
        dest=a.public/'kirara-120-c1-tempo.js'
        require(not dest.exists() or digest(dest)==a.sha256,'would replace another study')
        atomic(dest,a.file.read_bytes())
        dest.chmod(0o644)
        require(digest(dest)==a.sha256,'installation error')
    print('verified',len(d['points']),n,d['samples'],a.sha256,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('out','root','models','tempo','guided','bundle','file'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--sha256',required=True)
    p.add_argument('--archive',required=True)
    p.add_argument('--public',type=Path)
    main(p.parse_args())
