"""Seal, verify and optionally publish a held-out gear report."""
import argparse
import hashlib
from pathlib import Path
import zipfile

from ..model import require
from .audit import read_checkpoint
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_search import file_at
from .engine import SEED_SPACE
from .export import zip_write
from .network import NICOLE
from .ranker import holdout
from .roster import BY_KEY
from .rules import DURATION,Plan,render,validate
from .run import atomic,encode,load_latest
from .sense_duel import VERSION,STAGES,COST,WIDTH,BANK,VERIFY,seeds
from .sense_report import CONTRASTS,NAMES,compare,shorten,summary


def check(doc,root,results,models):
    cfg=load_latest(results/'settings.json')
    info=load_latest(models/'summary.json')
    keys=set(doc['teams'])
    require(keys==NICOLE and len(keys)==len(doc['teams']) and doc['inner'] is False and
            doc['engine']==load_latest(root/'manifest.json')['engine']==info['engine'] and
            doc['version']==VERSION and doc['seedSpace']==SEED_SPACE and doc['replayed']>=3 and
            doc['n']==VERIFY and doc['model']==info['weights']==digest(models/'weights.npz') and
            all(doc[k]==v for k,v in cfg.items()) and doc['fit']=={k:info[k] for k in
                 ('params','replicas','common','width','rows','samples','epochs')} and
            (doc['bank'],doc['stages'],doc['cost'],doc['width'])==(BANK,list(STAGES),COST,WIDTH),
            'incomplete or outdated study')
    catalog=read_catalog()
    pools={k:Pool(BY_KEY[k],catalog) for k in keys}
    expected,trained=set(),set()
    for k,pool in pools.items():
        for g in range(pool.low,pool.high+1):
            (expected if holdout(pool,g) else trained).add((k,g))
    require(len(expected)==48 and len(trained)==177 and set(map(tuple,info['training']))==trained,
            'wrong evaluation set')
    archive=[]
    logged=hashlib.sha256()
    for r in doc['points']:
        k,g=r['team'],r['gold']
        require((k,g) in expected,'duplicate or not held out')
        expected.remove((k,g))
        pool=pools[k]
        file=file_at(results,k,g)
        x=inflate(file)
        logged.update(file.read_bytes())
        require(r['seed']==seeds(k,g)['verify']==x['seeds']['verify'] and
                x['weights']==doc['model'] and r['samples']==x['samples'] and x['credit']==r['credit']
                and r['at']==x['at'] and set(r['choices'])==set(NAMES),'case identity')
        base=Plan.decode(read_checkpoint(root,k,g,2)['plan'])
        require(tuple(r['rotation'])==base.rotation and Plan.decode(x['plan'])==base,'changed parent')
        ids=sorted(set(x['choices'].values()))
        require(len(r['outcomes'])==len(ids) and r['choices']=={a:ids.index(x['choices'][a]) for a in NAMES}
                and r['pairs']=={a+'-'+b:compare(x['tests'],x['choices'][a],x['choices'][b])
                                 for a,b in CONTRASTS},'paired effect changed')
        for i,index in enumerate(ids):
            p=Plan.decode([x['records'][index]['plan'],base.rotation])
            validate(p,pool.team,catalog,g)
            test=x['tests'][str(index)]
            require(encode(shorten(p,test))==encode(r['outcomes'][i]),'verification result mismatch')
            if i==r['choices']['parent']:
                require(base==p,'wrong reference')
            for b in p.members:
                require(doc['gear'][b.weapon]==catalog['weapons'][b.weapon]['name'] and
                        doc['sets'][b.artifact]==catalog['sets'][b.artifact],'equipment label')
            archive.append(dict(team=k,gold=g,index=i,config=render(p,pool.team,DURATION,VERIFY),
                                n=VERIFY,seed=r['seed'],detail=True,goal=pool.team.goal,
                                values=test['values']))
    require(not expected and doc['summary']==summary(doc['points']) and logged.hexdigest()==doc['hash']
            and doc['samples']==sum(r['samples'] for r in doc['points']),'summary mismatch')
    return archive


def main(a):
    require(digest(a.file)==a.sha256,'report changed')
    doc,=load_latest(a.file)
    archive=check(doc,a.root,a.results,a.models)
    if a.bundle:
        with zipfile.ZipFile(a.bundle,'x') as z:
            zip_write(z,'study.json',encode(doc))
            zip_write(z,'replay.jsonl',b'\n'.join(encode(r) for r in archive)+b'\n')
            for filename in ('summary.json','weights.npz'):
                zip_write(z,'ranker/'+filename,(a.models/filename).read_bytes())
        print('bundle',a.bundle.name,digest(a.bundle),flush=True)
    if a.public:
        dest=a.public/'kirara-120-c1-ablation.js'
        require(not dest.exists() or digest(dest)==a.sha256,'unexpected existing study')
        raw=encode([doc])
        require(hashlib.sha256(raw).hexdigest()==a.sha256,'report mismatch')
        atomic(dest,raw)
        dest.chmod(0o644)
        require(digest(dest)==a.sha256,'failed install')
        print('installed',dest.name,len(raw),digest(dest),flush=True)
    print('verified',len(doc['points']),len(archive),doc['samples'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','file','results','models'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--sha256',required=True)
    p.add_argument('--public',type=Path)
    p.add_argument('--bundle',type=Path)
    main(p.parse_args())
