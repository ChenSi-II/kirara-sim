"""Shared actor network for pre-simulation loadout ranking.

The two arms use the same parents, candidates, supervision, parameter
count, initial weights, data order and loss. Only the intervention arm
sees the reference's measured combat features. Neither may read the
verification split or ranks of previously scored alternative builds.
"""
import argparse
import hashlib
import io
from pathlib import Path
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest,inflate
from .duet_search import file_at,stamp
from .engine import SEED_SPACE,stable_seed
from .network import NICOLE
from .ranker import holdout,libraries,pair_indices
from .roster import BY_KEY
from .rules import Plan,validate
from .run import atomic,encode,load_latest
from .sense_corpus import VERSION as CORPUS,WIDTH,N,rng_id,anchor
from .sense_features import Party,vocab
from .sense_sheet import VERSION as PANEL

VERSION='party-rank-1'
ARMS=('sheet','sense')
HIDDEN=48
LATENT=24
POOL=40
EPOCHS=12
REPLICAS=2
BLOCK=384


def net(width,cut):
    import torch
    from torch import nn

    class Model(nn.Module):
        def __init__(self):
            super().__init__()
            self.local=nn.Linear(width,HIDDEN)
            self.emb=nn.Linear(HIDDEN,LATENT)
            self.mix=nn.Linear(2*LATENT,POOL)
            self.score=nn.Linear(POOL,3)
            self.impact=nn.Linear(LATENT,3)

        def forward(self,table,ids,aware):
            f=nn.functional.silu
            data=table[ids]
            changed=data[:,:,cut-1:cut]
            if not aware:
                data=data.clone()
                data[:,:,cut:]=0.
            feat=f(self.emb(f(self.local(data))))
            # Shared per-character effects and a permutation-invariant
            # interaction term for multi-character changes.
            active=changed*feat
            info=torch.cat((active.sum(1),feat.mean(1)),1)
            base=self.score(f(self.mix(info)))
            local=self.impact(active)*changed
            value=base[:,0]+local[:,:,0].sum(1)
            return torch.cat((value[:,None],base[:,1:],local[:,:,1],local[:,:,2]),1)
    return Model()


def manifest(args):
    panels=load_latest(args.panels)
    cfg=load_latest(args.data/'settings.json')
    profiles=load_latest(args.profiles/'settings.json')
    require(panels['version']==PANEL and panels['seedSpace']==cfg['seedSpace']==SEED_SPACE and
            panels['engine']==cfg['engine']==profiles['engine'] and
            cfg['profiles']==profiles and panels['sensor']==profiles['sensor'] and
            (cfg['version'],cfg['width'],cfg['n'])==(CORPUS,WIDTH,N),'training sources differ')
    return panels,dict(version=VERSION,seedSpace=SEED_SPACE,engine=cfg['engine'],source=cfg,
                       panels=digest(args.panels),features=digest(Path(__file__).with_name('sense_features.py')),
                       model=digest(Path(__file__)),vocab=hashlib.sha256(encode(vocab())).hexdigest())


def dataset(args,keys,panels,progress):
    import numpy as np
    catalog=read_catalog()
    spans,matrices,indices,labels,used=[],[],[],[],[]
    size=offset=0
    hashes=hashlib.sha256()
    for k in keys:
        pool=Pool(BY_KEY[k],catalog)
        for g in range(pool.low,pool.high+1):
            if holdout(pool,g) or (args.inner and (g-pool.low)%5==4):
                continue
            p,row=anchor(args.profiles,pool,g)
            file=file_at(args.data,k,g)
            data=inflate(file)
            require((data['version'],data['team'],data['gold'],data['n'],data['seed'],data['profile'])==
                    (CORPUS,k,g,N,rng_id(k,g,'train-values'),row['script']) and
                    Plan.decode(data['plan'])==p and not row['holdout'] and
                    data['width']==len(data['trials'])==WIDTH,'wrong loadout trials')
            trials=data['trials']
            builds=[Plan.decode([r[0],p.rotation]) for r in trials]
            require(len(set(builds))==WIDTH and builds[0]==p,'missing reference or duplicate')
            for b in builds:
                validate(b,pool.team,pool.catalog,g)
            encoder=Party(pool.team,p,row,panels)
            ids=encoder.encode([b.members for b in builds])
            table=encoder.array()
            x=np.asarray([r[1:] for r in trials],dtype=np.float64)
            require(x.shape==(WIDTH,11) and (x[:,0]>0).all() and
                    abs(x[:,7:].sum(1)-x[:,0]).max()<.001,'missing target')
            y=np.empty_like(x,dtype=np.float32)
            # Relative team DPS and several auxiliary contrasts, all on
            # the four training seeds. No observation score enters y.
            y[:,0]=np.log(x[:,0]/x[0,0])*10.
            y[:,1]=(x[:,1]-x[0,1])*3.
            y[:,2]=(x[:,2]-x[0,2])*.5
            y[:,3:7]=(x[:,7:]-x[0,7:])/x[0,0]*10.
            y[:,7:]=(x[:,3:7]-x[0,3:7])*.5
            require(np.isfinite(y).all() and np.allclose(y[0],0),'invalid labels')
            indices.append(ids+offset)
            labels.append(y)
            matrices.append(table)
            offset+=len(table)
            used.append([k,g])
            spans.append(((k,g),size,size+len(ids)))
            size+=len(ids)
            for path in (file_at(args.profiles,k,g),file):
                hashes.update(path.read_bytes())
            if len(used)%8==1:
                progress(k,0,size)
    require(size and len(used)*WIDTH==size,'training size')
    return (np.concatenate(matrices),np.concatenate(indices),np.concatenate(labels),encoder.common,
            spans,used,hashes.hexdigest())


def infer(arrays,table,ids,cut,aware):
    """CPU-only inference, with one embedding per distinct character build."""
    import numpy as np
    def linear(x,key):
        return x@arrays[key+'.weight'].T+arrays[key+'.bias']
    def act(x):
        return x/(1+np.exp(-np.clip(x,-60,60)))
    changed=table[:,cut-1:cut]
    if not aware:
        table=table.copy()
        table[:,cut:]=0
    f=act(linear(act(linear(table,'local')),'emb'))
    a=changed*f
    pair=np.concatenate((a[ids].sum(1),f[ids].mean(1)),1)
    pred=linear(act(linear(pair,'mix')),'score')
    pred[:,0]+=(linear(a,'impact')*changed)[ids,0].sum(1)
    return pred[:,0]


def fit_one(source,seed,aware,progress,epochs):
    import numpy as np
    import torch
    from torch.nn import functional as F
    matrix,ids,labels,cut,spans=source[:5]
    torch.manual_seed(seed)
    model=net(matrix.shape[1],cut)
    rng=np.random.default_rng(seed)
    table,rows,truth=map(torch.from_numpy,(matrix,ids,labels))
    opt=torch.optim.AdamW(model.parameters(),lr=.003,weight_decay=.012)
    for epoch in range(epochs):
        # Pair only within the same budget and parent. The sampling scheme
        # gives extra comparisons against high-scoring neighbors.
        a,b=pair_indices(spans,labels[:,0],rng)
        perm=rng.permutation(len(a))
        for j in range(0,len(a),BLOCK):
            block=perm[j:j+BLOCK]
            idx=np.concatenate((a[block],b[block]))
            d=truth[idx]
            z=model(table,rows[idx],aware)
            def delta(v):
                first,second=v.chunk(2)
                return first-second
            diff=delta(d[:,0])
            pred=delta(z[:,0])
            # Four runs can be noisy. Use soft probabilities and a robust
            # regression loss to avoid forcing an ordering of close ties.
            pair=F.binary_cross_entropy_with_logits(pred/.38,torch.sigmoid(diff/.38))
            one=F.smooth_l1_loss(z[:,0],d[:,0],beta=.35)
            two=F.smooth_l1_loss(pred,diff,beta=.35)
            aux=F.smooth_l1_loss(z[:,1:],d[:,1:],beta=.25)
            loss=one*.45+two*.48+pair*.33+aux*.25
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),4.)
            opt.step()
        if epoch+1==max(1,int(epochs*.72)):
            for group in opt.param_groups:
                group['lr']*=.32
        progress(epoch+1)
        print('epoch',int(time.time()),int(aware),epoch+1,round(float(loss.detach()),5),flush=True)
    model.eval()
    weights={k:v.detach().numpy().copy() for k,v in model.state_dict().items()}
    with torch.inference_mode():
        expected=model(table,rows[:768],aware)[:,0].numpy()
    sample=ids[:768]
    actual=infer(weights,matrix[:int(sample.max())+1],sample,cut,aware)
    require(np.isfinite(actual).all() and np.allclose(expected,actual,atol=1e-5),
            'predictor disagrees with fit')
    return weights,float(abs(expected-actual).max())


def train(args):
    np,torch=libraries()
    keys=args.teams.split(',')
    require(1<=len(set(keys))==len(keys) and set(keys)<=NICOLE,'restrict training to focus')
    panels,meta=manifest(args)
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    require(not (out/'summary.json').exists(),'already trained')
    total=2*args.replicas*args.epochs
    start=time.monotonic()
    def status(k,done,size):
        stamp(out/'status.json',k,None,'learn',done,total,0,0,size)
    status(keys[0],0,0)
    source=dataset(args,keys,panels['panels'],status)
    table,idx,y,cut,spans,groups,checksum=source
    print('training',table.shape,idx.shape,cut,'parents',len(groups),'start',int(time.time()),flush=True)
    saved={}
    diffs=[]
    for n in range(args.replicas):
        seed=stable_seed(SEED_SPACE,VERSION,'shared',n)
        for j,arm in enumerate(ARMS):
            offset=(n*2+j)*args.epochs
            def progress(epoch):
                status(keys[0],offset+epoch,len(idx))
            weights,err=fit_one(source,seed,j==1,progress,args.epochs)
            diffs.append(err)
            saved.update({f'{arm}-{n}-{name}':v for name,v in weights.items()})
            count=sum(v.size for v in weights.values())
    contents=io.BytesIO()
    np.savez(contents,**saved)
    atomic(out/'weights.npz',contents.getvalue())
    info=dict(**meta,teams=keys,training=groups,inputs=checksum,rows=len(idx),unique=len(table),
              common=cut,width=table.shape[1],replicas=args.replicas,params=count,epochs=args.epochs,
              weights=digest(out/'weights.npz'),samples=len(idx)*N,parity=max(diffs),mode='ready',
              inner=args.inner,seconds=round(time.monotonic()-start,3),at=int(time.time()))
    atomic(out/'summary.json',encode(info))
    print('ready',len(idx),count,info['seconds'],info['parity'],info['weights'],flush=True)


class Ranker:
    def __init__(self,args,inner=False):
        import numpy as np
        self.root=args.profiles
        panels,meta=manifest(args)
        self.panels=panels['panels']
        self.info=info=load_latest(args.models/'summary.json')
        path=args.models/'weights.npz'
        require(info['weights']==digest(path) and all(info.get(k)==v for k,v in meta.items())
                and info['mode']=='ready' and info['inner']==inner,'different sensory model')
        groups=set()
        for k in info['teams']:
            pool=Pool(BY_KEY[k],read_catalog())
            groups.update((k,g) for g in range(pool.low,pool.high+1) if not holdout(pool,g)
                          and not (inner and (g-pool.low)%5==4))
        require(groups==set(map(tuple,info['training'])) and info['rows']==len(groups)*WIDTH,
                'training split leaked')
        self.arms={}
        with np.load(path,allow_pickle=False) as z:
            for arm in ARMS:
                heads=[]
                for n in range(info['replicas']):
                    prefix=f'{arm}-{n}-'
                    heads.append({k[len(prefix):]:z[k] for k in z.files if k.startswith(prefix)})
                self.arms[arm]=heads

    def context(self,pool,g):
        require(pool.team.key in self.info['teams'],'untrained party')
        p,obs=anchor(self.root,pool,g)
        env=Party(pool.team,p,obs,self.panels)
        require((env.width,env.common)==(self.info['width'],self.info['common']),'model shape changed')
        return env

    def predict(self,ctx,candidates,arms=ARMS):
        import numpy as np
        ids=ctx.encode([c.members for c in candidates])
        table=ctx.array()
        scores={}
        for arm in arms:
            pred=np.stack([infer(w,table,ids,ctx.common,arm=='sense') for w in self.arms[arm]])
            require(np.isfinite(pred).all(),'nonfinite prediction')
            scores[arm]=pred
        return scores


def arguments(p):
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--profiles',type=Path,required=True)
    p.add_argument('--panels',type=Path,required=True)
    p.add_argument('--teams',required=True)
    p.add_argument('--out',type=Path,required=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--inner',action='store_true',help='development split, never for final use')
    p.add_argument('--epochs',type=int,default=EPOCHS,choices=range(1,25))
    p.add_argument('--replicas',type=int,default=REPLICAS,choices=(1,2,3))
    train(p.parse_args())
