"""Create a serialized manifest of exact plans, with no access to holdout values."""
import argparse
from pathlib import Path

from ..model import require
from .batch import digest
from .personal import attach,check_inputs
from .pool import Library, VERSION, read, save
from .validate import lock_all


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('roots',type=Path,nargs='+')
    ap.add_argument('--catalog',type=Path,default=Path('catalog.json'))
    ap.add_argument('--teams',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--personal',type=Path,help='add one personal-DPS recommendation for each driver and price')
    ap.add_argument('--controls',type=Path,nargs='+',help='four-gold grid comparisons selected on search seeds')
    ap.add_argument('--four-n',type=int,help='additional verification depth for four gold')
    ap.add_argument('--four-alt-n',type=int,help='verification depth for four-gold alternatives')
    ap.add_argument('--checkpoint-n',type=int,help='sample size for checkpoint-only teams outside four gold')
    ap.add_argument('--partial',action='store_true')
    ap.add_argument('--samples',type=int,default=1024)
    ap.add_argument('--bonus',type=int,default=2048)
    ap.add_argument('--alt-n',type=int,default=256)
    ap.add_argument('--alts',type=int,default=1)
    args=ap.parse_args()
    if not (2<=args.alt_n<=args.samples<=10000 and 0<=args.bonus<=10000 and args.alts>=0):
        ap.error('sample count or alternative count')
    players=read(args.teams)['teams']
    jobs,bad=lock_all(Library(args.catalog),args.roots,players,args.samples,args.alt_n,
                      args.alts,args.bonus,args.partial)
    extra={}
    bonus=0
    if args.controls and not bad:
        from .cases import attach as add_cases
        roots=list(dict.fromkeys([*args.roots,*args.controls]))
        check_inputs(roots,args.catalog)
        info=add_cases(Library(args.catalog),jobs,args.controls)
        extra.update(controls=dict(counts=info,sources=[digest(r/'manifest.json') for r in args.controls]))
        print('four-gold comparisons',dict(info),flush=True)
    for j in jobs:
        if args.checkpoint_n and players[j['key']].get('milestones'):
            j['n']=args.checkpoint_n
            require(j['alt_n']<=j['n']<=10000,'bad checkpoint sample size')
        if j['gold']==4:
            j['n']=args.four_n or j['n']
            j['alt_n']=args.four_alt_n or j['alt_n']
            require(2<=j['alt_n']<=j['n']<=10000,'bad four-gold sample size')
    if args.personal and not bad:
        require(not args.partial,'need full team results before adding driver-first policies')
        source=check_inputs([*args.roots,args.personal],args.catalog)[-1]
        counts=attach(Library(args.catalog),players,jobs,args.personal)
        extra.update(personal=dict(source=source,counts=counts))
        boost=[j for j in jobs if 'special' in j and not j['special']['primary']]
        bonus=sum(j['n']-j['alt_n'] for j in boost)
        print('personal',counts,'full checks',len(boost),flush=True)
    print('locked',len(jobs),'alts',sum(len(j['plans'])-1 for j in jobs),
          'failures',len(bad),'samples',sum(j['n']+(len(j['plans'])-1)*j['alt_n'] for j in jobs)+bonus)
    if bad:
        print(bad[:12])
    save(args.out,dict(jobs=jobs,bad=bad,version=VERSION,teams=players,
                       partial=args.partial,catalog=digest(args.catalog),**extra))
    print(digest(args.out))
    if bad and not args.partial:
        raise SystemExit(2)


if __name__=='__main__':
    main()
