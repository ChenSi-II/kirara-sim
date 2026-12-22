"""Lock a few single-roll contrasts on a fresh seed range, outside search."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..model import require
from .controls import contrast
from .discover import digest,inflate
from .duet_search import store
from .engine import Bench,SEED_SPACE,stable_seed
from .perception import arguments,compact,token
from .perception_moves import prepare

CONFIRM='profile-confirm-1'
N=4096
CASES=((0,'atk%>er'),(0,'atk%>em'),(0,'cr>cd'),(0,'cd>cr'),(2,'cr>cd'))


def locked(args):
    team,rec,config,script,prior,jobs,info=prepare(args)
    require((team.key,args.gold,args.phase)==('oracle',12,2),'different example')
    scripts={(i,stat):body for file,(i,family,stat,step,body) in prior+jobs if family=='transfer'}
    seed=stable_seed(SEED_SPACE,CONFIRM,team.key,args.gold,args.phase)
    require(abs(seed-config['seed'])>N+args.n,'seed collision')
    for j,(slot,name) in enumerate(((-1,'original'),*CASES)):
        text=script if j==0 else scripts[slot,name]
        head,body=text.split('\n',1)
        text=head.replace('iteration='+str(args.n),'iteration='+str(N))+'\n'+body
        fields=dict(label=name,slot=slot,engine=config['engine'],source=token(text),n=N,
                    seed=seed,version=CONFIRM)
        yield args.out/f'confirm-{j}.gz',fields,text


def main(args):
    rows=list(locked(args))
    def run(task):
        file,fields,script=task
        if not file.exists():
            bench=Bench(args.binary)
            try:
                data=bench.run(script,N,fields['seed'],'vaporize',True)
                require(data['trace']['particleCount']==19*N,'wrong energy')
                tr=data['trace']['yanfei']
                store(file,dict(config=fields,**compact(data),double=tr['doubleHit']))
            finally:
                bench.close()
        result=inflate(file)
        require(fields==result['config'] and len(result['values'])==N,'incorrect confirmation')
        print('locked',fields['slot'],fields['label'],flush=True)
        return result
    with ThreadPoolExecutor(max_workers=args.workers) as w:
        results=list(w.map(run,rows))
    for item in results:
        print(item['config']['slot'],item['config']['label'],contrast(results[0]['values'],item['values']),
              item['double'],item['bursts'],flush=True)
    print('verified',len(rows)*N)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    main(p.parse_args())
