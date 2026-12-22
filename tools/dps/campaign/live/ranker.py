"""Optional CPU-only neural rotation ranking. No validation score is an input.

Fit one small pairwise network per team. Pairs share both budget and exact
loadout, so the network cannot win simply by learning who has more copies.
Models use only two-run discovery scores. Every fifth budget is held out
as a whole, including its discovery races. All output remains advisory.
"""
import argparse
from collections import defaultdict
import hashlib
import io
import json
from pathlib import Path
import statistics
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .composer import limits, mixed_digits
from .discover import inflate
from .engine import SEED_SPACE, stable_seed
from .roster import BY_KEY
from .rules import Plan
from .run import atomic, encode

VERSION = 'rank-1'
HIDDEN = (96, 48)
MIN_GROUP = 5


def libraries():
    # A server running only the simulator does not have to install PyTorch.
    import numpy as np
    import torch
    torch.set_num_threads(1)
    return np, torch


def holdout(pool, gold):
    return (gold-pool.low) % 5 == 0


class Features:
    def __init__(self, pool):
        import numpy as np
        self.pool = pool
        self.hu = pool.team.names[0] == 'hutao'
        dims = (*pool.dims, *limits(pool.team))
        if self.hu:
            dims = (*dims[:6], 7, 7, 7, *dims[7:])
        self.dims = dims
        self.offset = np.cumsum((0, *dims[:-1]))
        self.gear_dims = [7+len(r.weapons)+len(r.sets)+4 for r in pool.roles]
        self.width = sum(dims)+sum(self.gear_dims)

    def gear(self, members):
        import numpy as np
        out = np.zeros(sum(self.gear_dims), dtype=np.float32)
        offset = 0
        for i, (role,m) in enumerate(zip(self.pool.roles,members)):
            out[offset+m.cons] = 1
            j = offset+7
            out[j+role.weapons.index(m.weapon)] = 1
            j += len(role.weapons)
            out[j+role.sets.index(m.artifact)] = 1
            j += len(role.sets)
            out[j:j+4] = [m.refine/5, m.level==100, 'er' in m.mains, dict(m.rolls).get('er',0)/12]
            offset += self.gear_dims[i]
        return out

    def rotation(self, r):
        require(len(r)==14, 'expected a composed rotation')
        return (*r[:6],*mixed_digits(r[6]),*r[7:]) if self.hu else tuple(r)

    def batch(self, members, rotations):
        import numpy as np
        rows = np.array([self.rotation(r) for r in rotations],dtype=np.int32)
        require((rows>=0).all() and (rows<self.dims).all(),'input outside action vocabulary')
        out = np.zeros((len(rows),self.width),dtype=np.float32)
        out[np.arange(len(rows))[:,None],self.offset+rows] = 1
        out[:,sum(self.dims):] = self.gear(members)
        return out


def groups(row):
    by = defaultdict(list)
    for stage, n, means, _, _, (a,b) in row['trials']:
        if stage!='weave' or n!=2:
            continue
        rot = row['rotations'][b]
        if len(rot)!=14:
            continue
        by[a].append((rot,means[0]))
    for i, values in by.items():
        if len(values) >= MIN_GROUP:
            yield Plan.decode([row['members'][i],[0]*6]).members, values


def batches(pool, root, golds):
    import numpy as np
    features = Features(pool)
    data, scores, spans = [], [], []
    first = 0
    for g in golds:
        row = inflate(root/pool.team.key/f'{g:02d}.json.gz')
        require((row['team'],row['gold'])==(pool.team.key,g),'wrong ranking source')
        for members,values in groups(row):
            rotations,means = zip(*values)
            last=first+len(means)
            spans.append((g,first,last))
            data.append(features.batch(members,rotations))
            scores.extend(means)
            first=last
    require(data,'insufficient matched training examples')
    return np.concatenate(data),np.asarray(scores,dtype=np.float32),spans


def architecture(width):
    from torch import nn
    a,b = HIDDEN
    return nn.Sequential(nn.Linear(width,a),nn.SiLU(),nn.Linear(a,b),nn.SiLU(),nn.Linear(b,1))


def pair_indices(spans, scores, rng):
    import numpy as np
    # Include random pairs and pairs against a top-quarter competitor.
    first, second = [], []
    for _,a,b in spans:
        current=np.arange(a,b)
        candidates=current[np.argsort(-scores[a:b])[:max(2,(b-a)//4)]]
        opposing=rng.permutation(current)
        opposing[::2]=rng.choice(candidates, size=(b-a+1)//2)
        other=opposing!=current
        first.append(current[other])
        second.append(opposing[other])
    return np.concatenate(first),np.concatenate(second)


def measure(spans,truth,predict,seed):
    import numpy as np
    rng=np.random.default_rng(seed)
    i,j=pair_indices(spans,truth,rng)
    # Avoid giving credit for ties, duplicate actions or tiny numerical changes.
    mask=np.abs(truth[i]/truth[j]-1)>.01
    i,j=i[mask],j[mask]
    correct=int(np.sum((truth[i]>truth[j])==(predict[i]>predict[j])))
    pick=[]
    for g,a,b in spans:
        if b-a<32:
            continue
        indices=np.argsort(-predict[a:b])[:8]+a
        random=np.argpartition(rng.random((64,b-a)),7,axis=1)[:,:8]+a
        general=float(np.mean(np.max(truth[random],axis=1)))
        pick.append(dict(gold=g,count=b-a,model=float(np.max(truth[indices])),
                         random=general,best=float(np.max(truth[a:b]))))
    return dict(comparisons=len(i),correct=correct,
                accuracy=round(correct/len(i),5) if len(i) else None,
                medianLift=round(statistics.median(v['model']/v['random']-1 for v in pick),6)
                           if pick else None,groups=pick)


def fingerprint(root,key,golds):
    h=hashlib.sha256()
    for g in golds:
        h.update((root/key/f'{g:02d}.json.gz').read_bytes())
    return h.hexdigest()


def train(root,dest,key,golds,epochs=10):
    np,torch=libraries()
    pool=Pool(BY_KEY[key],read_catalog())
    training=[g for g in golds if not holdout(pool,g)]
    testing=[g for g in golds if holdout(pool,g)]
    require(len(training)>=6 and len(testing)>=2,'need at least two holdout budgets and six training budgets')
    seed=stable_seed(SEED_SPACE,VERSION,key)
    start=time.monotonic()
    torch.manual_seed(seed)
    rng=np.random.default_rng(seed)
    x,y,spans=batches(pool,root,training)
    X=torch.from_numpy(x)
    log_y=torch.from_numpy(np.log(y))
    net=architecture(X.shape[1])
    opt=torch.optim.AdamW(net.parameters(),lr=.003,weight_decay=.008)
    losses=[]
    for epoch in range(epochs):
        net.train()
        if epoch==int(epochs*.75):
            opt.param_groups[0]['lr']=.001
        i,j=pair_indices(spans,y,rng)
        block=rng.permutation(len(i))
        loss_sum=0.
        for a in range(0,len(i),768):
            pos=block[a:a+768]
            left,right=torch.from_numpy(i[pos]),torch.from_numpy(j[pos])
            delta=(log_y[left]-log_y[right]).clamp(-.5,.5)*10
            z=net(X[torch.cat([left,right])]).flatten()
            l,r=z.chunk(2)
            loss=torch.nn.functional.smooth_l1_loss(l-r,delta,beta=.25)+.001*z.square().mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            loss_sum+=loss.item()*len(pos)
        losses.append(round(loss_sum/len(i),6))
    net.eval()
    test_x,test_y,blocks=batches(pool,root,testing)
    with torch.no_grad():
        prediction=net(torch.from_numpy(test_x)).numpy().ravel()
    summary=measure(blocks,test_y,prediction,seed)
    require(all(np.isfinite(losses)) and np.isfinite(prediction).all(),'invalid ranking model')
    data=io.BytesIO()
    np.savez_compressed(data,**{name:t.detach().numpy() for name,t in net.state_dict().items()})
    raw=data.getvalue()
    dest.mkdir(exist_ok=True,parents=True)
    atomic(dest/(key+'.npz'),raw)
    result=dict(version=VERSION,engine=SEED_SPACE,team=key,trainGold=training,heldGold=testing,
                trained=len(x),held=len(test_x),trainGroups=len(spans),testGroups=len(blocks),
                loss=losses,seed=seed,torch=torch.__version__,width=X.shape[1],
                network=HIDDEN,metrics=summary,sha256=hashlib.sha256(raw).hexdigest(),
                input=fingerprint(root,key,sorted(golds)),seconds=round(time.monotonic()-start,2))
    atomic(dest/(key+'.json'),encode(result))
    return result


def load_model(pool,root):
    np,torch=libraries()
    key=pool.team.key
    meta=json.loads((root/(key+'.json')).read_bytes())
    raw=(root/(key+'.npz')).read_bytes()
    require((meta['version'],meta['engine'],meta['team'])==(VERSION,SEED_SPACE,key) and
            hashlib.sha256(raw).hexdigest()==meta['sha256'],'ranking model version or hash')
    require(all(not holdout(pool,g) for g in meta['trainGold']) and
            all(holdout(pool,g) for g in meta['heldGold']),'holdout contamination')
    f=Features(pool)
    net=architecture(f.width)
    with np.load(io.BytesIO(raw),allow_pickle=False) as state:
        net.load_state_dict({k:torch.from_numpy(state[k]) for k in state.files})
    net.eval()
    def scores(members,rotations):
        with torch.no_grad():
            return net(torch.from_numpy(f.batch(members,rotations))).numpy().ravel().tolist()
    return scores,meta


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True,help='completed discovery files')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--teams')
    p.add_argument('--epochs',type=int,default=10)
    p.add_argument('--available-only',action='store_true')
    args=p.parse_args()
    settings=json.loads((args.root/'settings.json').read_bytes())
    require(settings['seedSpace']==SEED_SPACE and args.epochs>=1,'incompatible input')
    keys=args.teams.split(',') if args.teams else list(BY_KEY)
    require(len(keys)==len(set(keys)) and set(keys)<=set(BY_KEY),'unrecognized team list')
    for k in keys:
        if (args.out/'pause').exists():
            break
        pool=Pool(BY_KEY[k],read_catalog())
        golds=list(range(pool.low,pool.high+1))
        if args.available_only:
            golds=[g for g in golds if (args.root/k/f'{g:02d}.json.gz').is_file()]
            if len(golds)<8:
                continue
        if (args.out/(k+'.json')).is_file():
            _,existing=load_model(pool,args.out)
            require(existing['input']==fingerprint(args.root,k,golds) and len(existing['loss'])==args.epochs,
                    'ranking input changed, start a fresh destination')
            continue
        result=train(args.root,args.out,k,golds,args.epochs)
        m=result['metrics']
        print(k,result['trained'],result['held'],m['comparisons'],m['accuracy'],m['medianLift'],
              result['seconds'],flush=True)


if __name__=='__main__':
    main()
