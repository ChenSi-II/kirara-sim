"""Verify and hand off a closed, all-team two-pass search for official review.

Scores, intervention outcomes and development examples never cross the
handoff. Re-measure the first-ranked trial at each stage of both passes
before allowing any point to reach the leaderboard.
"""
import argparse
from collections import Counter
from pathlib import Path
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_search import file_at,store,work_at
from .duet_tune import checked,unique
from .engine import Bench,SEED_SPACE
from .network import NICOLE
from .ranker import holdout
from .roster import BY_KEY
from .rules import validate
from .run import load_latest,ordered_offers
from .sense_corpus import VERSION as DATA,WIDTH,N
from .sense_frontier import VERSION as METHOD
from .sense_tune import validated
from .tempo_tune import VERSION2,LEGACY,verified,protected
from .search import search_version

VERSION='party-offers-1'


def pack_one(a,pool,g,bench,first,second,model):
    k=pool.team.key
    one=inflate(file_at(a.guided,k,g))
    two=inflate(file_at(a.polish,k,g))
    steps=(one,two)
    policy=load_latest(a.policies/(k+'.json'))
    require(first['mode']=='guided' and second['mode']=='polish' and
            first['party']==second['party']==model['weights'] and
            one['model']==two['model']==policy['sha256'],'mismatched models')
    early=validated(pool,g,one,first,bench)
    late=verified(pool,g,two,second,bench)
    legacy=[]
    if k in LEGACY:
        cfg=load_latest(a.legacy/'settings.json')
        x=inflate(file_at(a.legacy,k,g))
        require(cfg['engine']==first['engine'] and x['model']==policy['sha256'] and
                cfg['mode']=='tune' and cfg['depth']==16384,'legacy policy')
        legacy=checked(pool,g,x,'tune',cfg['depth'],cfg['rounds'],bench)[:6]
    required=unique([early[0],*legacy[:1]])
    require(protected(two,pool)==required,'previous leader not protected')
    # The review policy advances the first eight plans past its noisy pilot.
    # All completed first choices get one of these guaranteed positions.
    options=unique([late[0],*required,*late[1:],*early[1:12],*legacy[1:]])
    require(set(required)<=set(options[:8]),'earlier winner not promoted')
    for p in options:
        validate(p,pool.team,pool.catalog,g)
    for directory,stage in zip((a.guided,a.polish),steps):
        d=load_latest(work_at(directory,k,g))
        require(d['mode']=='done' and d['samples']==stage['samples']+stage['probes'],
                'different trial accounting')
    corpus=inflate(file_at(a.corpus,k,g))
    require((corpus['team'],corpus['gold'])==(k,g),'corpus mixed')
    # One paid training bank per non-held point, no training at held points.
    fit_samples=0
    if not holdout(pool,g):
        data=inflate(file_at(a.data,k,g))
        require((data['version'],data['team'],data['gold'],data['samples'])==
                (DATA,k,g,WIDTH*N),'training trial identity')
        fit_samples=data['samples']
    stats=dict(method=METHOD,route=VERSION2,tempo=two['tempo'],protected=len(required),
               legacy=bool(legacy),jointPredicted=two['scored'],jointScreened=two['acquired']['joint'],
               clockScreened=two['acquired']['clock'],clockWindows=len(two['snapshots']),
               axisTested=two['acquired'].get('axis',0),
               axes=[sorted({q['stat'] for s in two['snapshots'] for q in s['statHints']
                             if q['slot']==i}) for i in range(4)],
               reused=0 if holdout(pool,g) else 3072,groups=len(corpus['groups']),warm=corpus['measured'],
               warmRounds=len(corpus['groups'][0]['rounds'])-1,trainingSamples=fit_samples,
               predicted=sum(x['predicted'] for x in steps),gearPredicted=sum(x['proposed'] for x in steps),
               measured=sum(len(x['stages'][0]) for x in steps),rounds=[len(x['curve']) for x in steps],
               probes=sum(x['probes'] for x in steps),refresh=sum(len(x['refresh']) for x in steps),
               screened=sum(x['acquired']['gear'] for x in steps),
               weapons=two['arms'],grids=[x['grid'] for x in steps],
               sampled=corpus['samples']+fit_samples+sum(x['samples']+x['probes'] for x in steps),
               nominees=len(options),model=policy['sha256'],party=model['weights'])
    return dict(team=k,gold=g,options=options,stats=stats)


def pack(a):
    require(not a.offers.exists(),'never replace a handoff')
    cfgs=[load_latest(p/'settings.json') for p in (a.guided,a.polish)]
    model=load_latest(a.models/'summary.json')
    require(not model['inner'] and set(model['teams'])==NICOLE and
            digest(a.models/'weights.npz')==model['weights'],'uncertified party model')
    engine=digest(a.binary)
    require(all(x['algorithm']==METHOD and x['engine']==engine and
                x['search']==search_version() and x['seedSpace']==SEED_SPACE for x in cfgs),
            'mixed runs or stale scoring')
    timing=load_latest(a.tempo/'summary.json')
    require(timing['weights']==cfgs[1]['tempo']==digest(a.tempo/'weights.npz') and
            cfgs[1]['route']==VERSION2 and not cfgs[1]['pilot'] and not timing['pilot'] and
            cfgs[1]['earlier']==digest(a.guided/'settings.json')==timing['origin']['source'] and
            cfgs[1]['old']==digest(a.legacy/'settings.json') and timing['rows']==177*3072 and
            timing['origin']['model']==cfgs[0]['party'] and timing['engine']==engine and
            all(digest(Path(__file__).with_name(k+'.py'))==v for k,v in cfgs[1]['code'].items()),
            'unverified timing model or search code')
    catalog=read_catalog()
    pools={k:Pool(BY_KEY[k],catalog) for k in sorted(NICOLE)}
    jobs=[(p,g) for p in pools.values() for g in range(p.low,p.high+1)]
    for p,g in jobs:
        require(all(file_at(x,p.team.key,g).exists() for x in (a.guided,a.polish)),'incomplete search')
    totals=Counter()
    entries=[]
    bench=Bench(a.binary)
    try:
        for p,g in jobs:
            item=pack_one(a,p,g,bench,*cfgs,model)
            entries.append(item)
            totals.update({k:v for k,v in item['stats'].items() if type(v) is int})
            if len(entries)%12==0:
                print(int(time.time()),p.team.key,g,len(entries),'validated',flush=True)
    finally:
        bench.close()
    require(len(entries)==225 and totals['trainingSamples']==model['samples'] and
            totals['reused']==timing['rows'],'coverage or cost')
    store(a.offers,dict(version=VERSION,engine=engine,seedSpace=SEED_SPACE,phase=3,
                        model=model['weights'],tempo=timing['weights'],route=VERSION2,items=entries,totals=totals))
    require(len(ordered_offers(a.offers,pools,NICOLE,engine))==len(entries),'handoff does not round-trip')
    print('verified',len(entries),digest(a.offers),totals,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('corpus','data','policies','models','guided','polish','legacy','tempo','binary','offers'):
        p.add_argument('--'+field,type=Path,required=True)
    pack(p.parse_args())
