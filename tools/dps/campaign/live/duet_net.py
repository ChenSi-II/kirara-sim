"""Contextual pairwise action model. No score is used as an input.

Shared action embeddings and adjacent-phrase transitions encode the ordered
chain. A separate branch encodes the equipment, support ordering, pre-Q
energy strategy, fallback, the placement of E and the early exit rule.
Two independently trained heads predict ranking, reactions and cycle counts.
They are advisory and never supply a published DPS.
"""
import argparse
import hashlib
import io
import math
from pathlib import Path
import time

from ..model import MAIN, ROLL, require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest, inflate
from .duet import PHRASES, chain
from .duet_search import VERSION as DATA, N, file_at
from .engine import SEED_SPACE, stable_seed
from .network import NICOLE
from .ranker import Features, fingerprint, holdout, libraries, measure, pair_indices
from .roster import BY_KEY
from .rules import Plan, validate
from .run import atomic, encode, load_latest

VERSION = 'charge-rank-2'
PAD = len(PHRASES)
LEN = 10
EMBED = 12
PAIR = 12
GEAR = 72
HIDDEN = (128,64)
OUT = 5
REPLICAS = 2
EPOCHS = 9
POSITIONS = (0,2,3,4,6,8,9,10,11,12,13,14,15,16)
GEAR_STATS = (('cr',1),('cd',2),('atk%',1.5),('em',600),('er',1),('hp%',1.5))


def sheet(members):
    """Use legal artifact totals only. No damage or in-combat state."""
    for b in members:
        rolls=dict(b.rolls)
        for stat,scale in GEAR_STATS:
            yield (b.mains.count(stat)*MAIN[stat]+rolls.get(stat,0)*ROLL[stat])/scale


class Encoder:
    def __init__(self,pool):
        import numpy as np
        self.features=Features(pool)
        self.dims=[self.features.dims[i] for i in POSITIONS[:11]]+[11,6,6]
        self.offset=np.cumsum([0]+self.dims[:-1])
        self.gear_start=sum(self.dims)+sum(self.features.gear_dims)
        self.width=self.gear_start+4*len(GEAR_STATS)+4
        self.pool=pool

    def batch(self,members,rotations):
        import numpy as np
        n=len(rotations)
        order=np.full((n,LEN),PAD,dtype=np.int64)
        context=np.zeros((n,self.width),dtype=np.float32)
        indices=np.asarray([r[:17] for r in rotations],dtype=np.int64)
        dims=indices[:,POSITIONS]
        require((dims>=0).all() and (dims<self.dims).all(),'invalid context')
        context[np.arange(n)[:,None],dims+self.offset]=1
        context[:,sum(self.dims):self.gear_start]=self.features.gear(members)
        context[:,self.gear_start:-4]=list(sheet(members))
        for i,r in enumerate(rotations):
            c=chain(r)
            order[i,:len(c)]=c
        require((order>=0).all() and (order<=PAD).all(),'bad action index')
        real=order!=PAD
        context[:,-4]=real.sum(1)/10
        context[:,-3]=np.isin(order,[1,4,8,11,16,21,25,30]).sum(1)/10
        context[:,-2]=np.isin(order,[7,14,16,17,18,20,21,22,23,30]).sum(1)/10
        context[:,-1]=indices[:,14]/10
        return context,order


def architecture(width):
    import torch
    from torch import nn

    class Rank(nn.Module):
        def __init__(self):
            super().__init__()
            self.embedding=nn.Embedding(PAD+1,EMBED,padding_idx=PAD)
            self.context=nn.Linear(width,GEAR)
            self.transition=nn.Linear(EMBED*2,PAIR)
            self.a=nn.Linear(GEAR+LEN*EMBED+(LEN-1)*PAIR,HIDDEN[0])
            self.b=nn.Linear(*HIDDEN)
            self.out=nn.Linear(HIDDEN[-1],OUT)

        def forward(self,context,order):
            f=nn.functional.silu
            c=f(self.context(context))
            e=self.embedding(order)
            pairs=f(self.transition(torch.cat((e[:,:-1],e[:,1:]),2)))
            z=torch.cat((c,e.flatten(1),pairs.flatten(1)),1)
            return self.out(f(self.b(f(self.a(z)))))
    return Rank()


def arrays(pool,root,golds,progress=lambda g:None):
    """Materialize one team only and train from the discovery split."""
    import numpy as np
    encoder=Encoder(pool)
    data,order,truth,aux,spans=[],[],[],[],[]
    first=0
    for g in golds:
        row=inflate(file_at(root,pool.team.key,g))
        require((row['team'],row['gold'],row['hold'],row['version'],row['seed'])==
                (pool.team.key,g,holdout(pool,g),DATA,
                 stable_seed(SEED_SPACE,DATA,pool.team.key,g,'training')), 'corpus mismatch')
        for block in row['groups']:
            parent=Plan.decode(block['parent'])
            validate(parent,pool.team,pool.catalog,g)
            selected=[x for x in block['trials'] if x[-1]>0]
            require(len(selected)>=256,'insufficient coverage')
            x,t=encoder.batch(parent.members,[r[0] for r in selected])
            y=np.asarray([r[1:6] for r in selected],dtype=np.float32)
            require(np.isfinite(y).all() and (y[:,0]>0).all(),'bad target')
            data.append(x)
            order.append(t)
            truth.append(y[:,0])
            aux.append(y[:,1:]/np.array([1,6*N,12*N,8*N],dtype=np.float32))
            spans.append((g,first,first+len(x)))
            first+=len(x)
        progress(g)
    return (np.concatenate(data),np.concatenate(order),np.concatenate(truth),np.concatenate(aux),spans)


def indicators(pool,out,done,total,samples,mode='train'):
    atomic(out/'status.json',encode(dict(team=pool.team.key,at=int(time.time()),
                                        done=done,total=total,samples=samples,mode=mode)))


def fit(pool,root,out,epochs):
    np,torch=libraries()
    key=pool.team.key
    golds=list(range(pool.low,pool.high+1))
    train=[g for g in golds if not holdout(pool,g)]
    held=[g for g in golds if holdout(pool,g)]
    start=time.monotonic()
    expected=epochs*REPLICAS
    origin=fingerprint(root,key,golds)
    indicators(pool,out,0,expected,0)
    x,t,y,stats,spans=arrays(pool,root,train)
    width=x.shape[1]
    count=len(y)
    # No random, untrained weight may rate a newly added weapon, an unseen
    # support preset or a constellation not observed in the fitting split.
    inactive=np.flatnonzero(np.max(x,axis=0)==0)
    scaled=np.zeros_like(y)
    weight=np.ones_like(y)
    for g,a,b in spans:
        require(g in train,'holdout leakage')
        # Each training contest uses an exact team, budget, gear and trial seed.
        scaled[a:b]=np.log(y[a:b]/np.median(y[a:b])).clip(-.5,.5)*8
        weight[a:b]+=1.4*(y[a:b]>=np.quantile(y[a:b],.9))
    inputs,seq,labels,metrics,weights=(torch.from_numpy(z) for z in (x,t,scaled,stats,weight))
    losslog,models,seeds,parameters=[],[],[],{}
    for replica in range(REPLICAS):
        seed=stable_seed(SEED_SPACE,VERSION,key,replica)
        seeds.append(seed)
        torch.manual_seed(seed)
        rng=np.random.default_rng(seed)
        net=architecture(width)
        with torch.no_grad():
            net.context.weight[:,inactive]=0.
        opt=torch.optim.AdamW(net.parameters(),lr=.0028,weight_decay=.009)
        loss_curve=[]
        for step in range(epochs):
            net.train()
            opt.param_groups[0]['lr']=.0004+.0024*(1+math.cos(math.pi*step/epochs))/2
            i,j=pair_indices(spans,y,rng)
            rows=rng.permutation(len(i))
            value=0.
            for offset in range(0,len(i),512):
                block=rows[offset:offset+512]
                a,b=torch.from_numpy(i[block]),torch.from_numpy(j[block])
                both=torch.cat((a,b))
                target=labels[a]-labels[b]
                pred=net(inputs[both],seq[both])
                left,right=pred[:,0].chunk(2)
                err=torch.nn.functional.smooth_l1_loss(left-right,target,beta=.18,reduction='none')
                regression=torch.nn.functional.smooth_l1_loss(pred[:,0],labels[both],beta=.35)
                aux=(pred[:,1:]-metrics[both]).square().mean()
                loss=(err*(weights[a]+weights[b])*.5).mean()+.05*regression+.65*aux
                opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(),3.)
                opt.step()
                value+=loss.item()*len(block)
            loss_curve.append(round(value/len(i),7))
            indicators(pool,out,replica*epochs+step+1,expected,count)
            print(int(time.time()),key,replica+1,step+1,loss_curve[-1],round(time.monotonic()-start,1),flush=True)
        net.eval()
        models.append(net)
        losslog.append(loss_curve)
        for name,v in net.state_dict().items():
            parameters[str(replica)+'.'+name]=v.detach().numpy()
    del x,t,y,stats,spans,inputs,seq,labels,metrics,weights,opt
    data=io.BytesIO()
    np.savez_compressed(data,**parameters)
    raw=data.getvalue()
    # Evaluate strictly after the final epoch, never early-stop on held budgets.
    X,T,Y,_,groups=arrays(pool,root,held)
    with torch.inference_mode():
        yhat=np.mean([np.concatenate([
            m(torch.from_numpy(X[k:k+512]),torch.from_numpy(T[k:k+512]))[:,0].numpy()
            for k in range(0,len(X),512)]) for m in models],axis=0)
    report=measure(groups,Y,yhat,stable_seed(VERSION,key,'held'))
    require(np.isfinite(losslog).all() and np.isfinite(yhat).all(),'invalid output')
    require(fingerprint(root,key,golds)==origin,'corpus changed during training')
    meta=dict(version=VERSION,seedSpace=SEED_SPACE,team=key,trainGold=train,heldGold=held,seed=seeds,
              trained=count,held=len(Y),metrics=report,loss=losslog,input=origin,width=width,
              inactive=inactive.tolist(),weapons=[list(r.weapons) for r in pool.roles],
              network=HIDDEN,embedding=EMBED,transition=PAIR,replicas=REPLICAS,epochs=epochs,
              sha256=hashlib.sha256(raw).hexdigest(),torch=torch.__version__,
              at=int(time.time()),seconds=round(time.monotonic()-start,2))
    atomic(out/(key+'.npz'),raw)
    atomic(out/(key+'.json'),encode(meta))
    indicators(pool,out,expected,expected,count,'done')
    return meta


class Network:
    """Lightweight NumPy forward pass, so parallel simulation uses no PyTorch."""
    def __init__(self,pool,root):
        import numpy as np
        key=pool.team.key
        meta=load_latest(root/(key+'.json'))
        self.encoder=Encoder(pool)
        path=root/(key+'.npz')
        train=[g for g in range(pool.low,pool.high+1) if not holdout(pool,g)]
        held=[g for g in range(pool.low,pool.high+1) if holdout(pool,g)]
        require(meta and meta['version']==VERSION and meta['seedSpace']==SEED_SPACE and meta['team']==key
                and meta['sha256']==digest(path) and meta['trainGold']==train and meta['heldGold']==held
                and meta['width']==self.encoder.width and meta['replicas']==REPLICAS
                and meta['weapons']==[list(r.weapons) for r in pool.roles],'model mismatch')
        self.meta=meta
        with np.load(path,allow_pickle=False) as f:
            self.nets=[{k.split('.',1)[1]:f[k] for k in f.files if k.startswith(str(j)+'.')}
                       for j in range(REPLICAS)]

    def forward(self,net,x,t):
        import numpy as np
        def linear(name,v,activate=True):
            u=v@net[name+'.weight'].T+net[name+'.bias']
            return u/(1+np.exp(np.clip(-u,-80.,80.))) if activate else u
        e=net['embedding.weight'][t]
        z=np.concatenate((e[:,:-1],e[:,1:]),axis=2)
        pair=linear('transition',z.reshape(-1,EMBED*2)).reshape(len(x),-1)
        a=linear('context',x)
        b=linear('a',np.concatenate((a,e.reshape(len(x),-1),pair),axis=1))
        return linear('out',linear('b',b),False)

    def __call__(self,members,rotations):
        import numpy as np
        x,t=self.encoder.batch(members,rotations)
        rows=np.stack([self.forward(net,x,t) for net in self.nets])
        require(np.isfinite(rows).all(),'nonfinite predictions')
        return rows.mean(0),rows[:,:,0].std(axis=0)


def validate_forward(pool,root,out):
    np,torch=libraries()
    check=Network(pool,out)
    g=check.meta['heldGold'][0]
    row=inflate(file_at(root,pool.team.key,g))['groups'][0]
    p=Plan.decode(row['parent'])
    r=[v[0] for v in row['trials'][:512]]
    x,t=check.encoder.batch(p.members,r)
    with torch.inference_mode():
        for weights in check.nets:
            require(not np.any(weights['context.weight'][:,check.meta['inactive']]),'inactive features')
            net=architecture(x.shape[1])
            net.load_state_dict({k:torch.from_numpy(v) for k,v in weights.items()})
            net.eval()
            exact=net(torch.from_numpy(x),torch.from_numpy(t)).numpy()
            actual=check.forward(weights,x,t)
            require(np.max(np.abs(exact-actual))<2e-5,'NumPy prediction mismatch')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--teams',required=True)
    p.add_argument('--epochs',type=int,default=EPOCHS,choices=range(1,33))
    args=p.parse_args()
    keys=args.teams.split(',')
    require(keys and len(set(keys))==len(keys) and set(keys)<=NICOLE,'requires Yanfei and Nicole')
    cfg=load_latest(args.root/'settings.json')
    require(cfg and cfg['seedSpace']==SEED_SPACE and cfg['version']==DATA and cfg['n']==N,'training corpus')
    args.out.mkdir(exist_ok=True,parents=True)
    header=args.out/'settings.json'
    expected=dict(seedSpace=SEED_SPACE,version=VERSION,corpus=cfg,trainer=digest(Path(__file__)),
                  replicas=REPLICAS,epochs=args.epochs)
    if header.is_file():
        require(load_latest(header)==expected,'changed model input policy')
    else:
        atomic(header,encode(expected))
    for k in keys:
        if (args.out/'pause').exists():
            break
        pool=Pool(BY_KEY[k],read_catalog())
        if (args.out/(k+'.json')).is_file():
            meta=Network(pool,args.out).meta
            require(meta['input']==fingerprint(args.root,k,range(pool.low,pool.high+1)),'corpus changed')
        else:
            meta=fit(pool,args.root,args.out,args.epochs)
        validate_forward(pool,args.root,args.out)
        print('verified',k,meta['trained'],meta['held'],meta['metrics']['accuracy'],
              meta['metrics']['medianLift'],meta['sha256'],flush=True)


if __name__=='__main__':
    main()
