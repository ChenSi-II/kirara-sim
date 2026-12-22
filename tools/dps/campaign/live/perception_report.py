"""Produce a checked, public teaching example from immutable paired experiments."""
import argparse
from collections import Counter
import hashlib
import math
from pathlib import Path
from statistics import fmean
import zipfile

from ..model import require
from .controls import contrast
from .discover import digest, inflate
from .engine import Bench,SEED_SPACE
from .export import zip_write
from .perception import arguments,check_profile,compact,profile_run,token
from .perception_confirm import locked
from .perception_features import describe, roles, strong_axes, vector
from .perception_moves import prepare
from .perception_timing import summarize,scripts,VERSION as TIMING
from .rules import DURATION
from .run import atomic,encode,load_latest,script_id

VERSION='party-profile-1'


def verify_row(bench,team,script,fields,row,ncheck):
    n,seed=fields['n'],fields['seed']
    require(len(row['values'])==n and len(row['members'])==len(row['bursts'])==len(row['skills'])==4 and
            all(math.isfinite(v) and v>0 for v in row['values']) and
            abs(sum(row['members'])-fmean(row['values']))<1e-5 and
            0<=row['success']<=row['eligible']<=row['hits'],'inconsistent probe')
    check=bench.run(script,min(n,ncheck),seed,team.goal,True)
    require(check['values']==row['values'][:ncheck],'verification seeds disagree')
    if ncheck>=n:
        require(all(row[k]==v for k,v in compact(check).items()),'full replay totals differ')


def relative(a,b,i):
    pair=contrast(a['values'],b['values'])
    members=[round(y-x,4) for x,y in zip(a['members'],b['members'])]
    require(abs(sum(members)-pair['delta'])<.001,'attribution mismatch')
    return dict(**pair,members=members,own=members[i],others=round(sum(members)-members[i],4),
                q=[round(x,5) for x in b['bursts']],hits=b['hits'],vapes=b['success'])


def collect(args,bench):
    team,rec,cfg,script,prior,moves,info=prepare(args)
    require(args.team=='oracle' and args.phase==2 and args.gold==12 and args.replay and
            args.n==512 and not args.no_transfers and load_latest(args.out/'moves.json')==info,
            'different experiment')
    d=rec['detail']
    diagnostic=inflate(args.out/'baseline.gz')
    original=bench.run(script,args.n,cfg['seed'],team.goal,True)
    check_profile(diagnostic,original,team)
    require(original['values']==rec['values'][0],'published baseline differs')
    reference=compact(original)
    report=describe(diagnostic)
    for node,role,member in zip(report,roles(report),d['members']):
        node.update(role=role,gear={k:member[k] for k in ('cons','level','weapon','refine','set','rolls','mains')},
                    trials=[])
        require(len(vector(node))==51,'incorrect descriptor')
    rows=[]
    evidence={}
    def proof(fields,text,row):
        proofrow=dict(**fields,script=text,values=row['values'])
        key=token(text)+str(fields['seed'])
        if key in evidence:
            require(evidence[key]['values']==row['values'],'repeated probe differs')
        else:
            evidence[key]=proofrow
    proof(dict(seed=cfg['seed'],kind='archive'),script,reference)
    for path,(slot,family,stat,step,text) in prior+moves:
        v=inflate(path)
        require((v['slot'],v['group'],v['stat'],v['step'],v['script'],v['seed'])==
                (slot,family,stat,step,token(text),cfg['seed']),'trial identity mismatch')
        verify_row(bench,team,text,cfg,v,args.prefix)
        r=dict(group=family,stat=stat,step=step,**relative(reference,v,slot))
        rows.append(r)
        report[slot]['trials'].append(r)
        proof(dict(seed=cfg['seed'],kind=family,stat=stat,slot=slot),text,v)
    for m in report:
        m['axes']=strong_axes(m['trials'])
        require(sum(r['group']=='increment' for r in m['trials'])==8,'incomplete stat design')
    timing=[]
    timing_digest=digest(args.clock)
    for label,rolls,text in scripts(script):
        f=inflate(args.timing/f'{label}-{rolls+2}.gz')
        attrs=f['config']
        require(attrs==dict(engine=cfg['engine'],sensor=timing_digest,version=TIMING,
                            n=args.n,seed=cfg['seed'],script=token(text),label=label,rolls=rolls+2),
                'energy provenance')
        data=f['raw']
        verify_row(bench,team,text,cfg,compact(data),args.prefix)
        stats=summarize(data)
        tr=data['trace']['yanfei']
        windows=[v for row in data['windows'] for v in row if v['bursts']]
        pre=sum(1 for v in windows if v['skills'] and v['skills'][0]<v['bursts'][0])
        info=dict(mode=label,rolls=rolls+2,q=tr['bursts'],ee=tr['doubleHit'],pre=pre,
                  times=stats['qtimes'],song=stats['overlap'],during=stats['during'],hits=stats['hits'],
                  vapes=stats['vapes'],**contrast(reference['values'],data['values']))
        timing.append(info)
        proof(dict(seed=cfg['seed'],kind=label,rolls=rolls+2),text,data)
    reference2=None
    confirm=[]
    for file,attrs,text in locked(args):
        row=inflate(file)
        require(row['config']==attrs,'wrong independent confirmation')
        verify_row(bench,team,text,attrs,row,args.prefix)
        if attrs['slot']==-1:
            reference2=row
            base2=round(fmean(row['values']),3)
            n2=attrs['n']
            seed2=attrs['seed']
        else:
            require(attrs['n']==n2 and attrs['seed']==seed2,'not paired')
            i=attrs['slot']
            confirm.append(dict(slot=i,stat=attrs['label'],double=row['double'],
                                **relative(reference2,row,i)))
        proof(dict(seed=attrs['seed'],kind='confirm',stat=attrs['label'],slot=attrs['slot']),text,row)
    body=dict(version=VERSION,engine=cfg['engine'],sensor=cfg['sensor'],timingEngine=timing_digest,
              team=team.key,gold=args.gold,phase=args.phase,seedSpace=SEED_SPACE,n=args.n,
              mean=d['mean'],duration=DURATION,seed=cfg['seed'],at=d['at'],body=script_id(d),
              trials=len(rows),unique=sum(len(t['values']) for t in evidence.values()),
              members=report,timing=timing,prefix=args.prefix,
              confirm=dict(seed=seed2,n=n2,base=base2,rows=confirm))
    return body,list(evidence.values())


def main(a):
    require(a.prefix>=3,'verification prefix required')
    bench=Bench(a.binary)
    try:
        data,replay=collect(a,bench)
    finally:
        bench.close()
    encoded=encode([data])
    sha=hashlib.sha256(encoded).hexdigest()
    for m in data['members']:
        print(m['name'],m['role'],m['share'],m['axes'],
              Counter(t['group'] for t in m['trials']),flush=True)
    print('confirmation',data['confirm'],flush=True)
    if a.file.exists():
        require(a.file.read_bytes()==encoded,'report changed')
    else:
        atomic(a.file,encoded)
    if a.archive:
        with zipfile.ZipFile(a.archive,'x') as z:
            zip_write(z,'profile.json',encode(data))
            zip_write(z,'replay.jsonl',b''.join(encode(v)+b'\n' for v in replay))
            zip_write(z,'profile-raw.json',encode(inflate(a.out/'baseline.gz')['profile']))
            for lab,r,_ in scripts(replay[0]['script']):
                file=a.timing/f'{lab}-{r+2}.gz'
                zip_write(z,'timing/'+file.name,file.read_bytes())
        print('archive',len(replay),digest(a.archive))
    if a.public:
        require(sha==a.sha256,'different public report')
        dest=a.public/'kirara-120-c1-profile.js'
        if dest.exists():
            require(digest(dest) in (sha,a.previous),'unexpected published profile')
        atomic(dest,encoded)
        dest.chmod(0o644)
        require(digest(dest)==sha,'wrong published bytes')
    print('profile',data['trials'],data['unique'],len(encoded),sha)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--timing',type=Path,required=True)
    p.add_argument('--clock',type=Path,required=True)
    p.add_argument('--prefix',type=int,default=5)
    p.add_argument('--archive',type=Path)
    p.add_argument('--file',type=Path,required=True)
    p.add_argument('--sha256')
    p.add_argument('--previous')
    p.add_argument('--public',type=Path)
    main(p.parse_args())
