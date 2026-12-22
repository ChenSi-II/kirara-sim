"""A small joint ranker with shared actor features and a measured clock.

All labels are two-run pilots collected by a previous, closed search.
All training pairs compare alternatives proposed *after* the same parent
observation within the same budget. A second model masks out the 31 timing
channels. The underlying gear and action networks are fixed for both.
"""
import argparse
import hashlib
import io
import math
from pathlib import Path
from statistics import median
import time

from ..model import require
from .builds import Pool
from .catalog import read_catalog
from .discover import digest
from .duet_search import file_at
from .engine import SEED_SPACE,stable_seed
from .network import NICOLE
from .ranker import holdout,libraries
from .roster import BY_KEY
from .run import atomic,encode,load_latest
from .tempo_data import STEPS,WINDOW,path,records,folder_info,arguments
from .tempo_features import matrix

VERSION='tempo-1'
WIDTH=328
CLOCK=31
ACTOR=33
SEQUENCE=WIDTH-CLOCK-4*ACTOR
OUTPUT=6
BLOCK=768
MODES=('timed','untimed')


def architecture():
    from torch import nn
    import torch
    class Scorer(nn.Module):
        def __init__(self):
            super().__init__()
            self.actors=nn.Linear(ACTOR,16)
            self.effect=nn.Linear(16,8)
            self.first=nn.Linear(SEQUENCE+32+CLOCK,80)
            self.second=nn.Linear(80,40)
            self.score=nn.Linear(40,OUTPUT)

        def forward(self,x,timed):
            f=nn.functional.silu
            activations=x[:,SEQUENCE:-CLOCK].reshape(-1,4,ACTOR)
            actors=f(self.effect(f(self.actors(activations)))).flatten(1)
            inputs=torch.cat((x[:,:SEQUENCE],actors,x[:,-CLOCK:]*int(timed)),dim=1)
            return self.score(f(self.second(f(self.first(inputs)))))
    return Scorer()


def forward(z,x,timed):
    import numpy as np
    def layer(y,k,activate=True):
        v=y@z[k+'.weight'].T+z[k+'.bias']
        return v/(1+np.exp(-np.clip(v,-60,60))) if activate else v
    actors=layer(layer(x[:,SEQUENCE:-CLOCK].reshape(-1,ACTOR),'actors'),'effect').reshape(-1,32)
    raw=np.concatenate([x[:,:SEQUENCE],actors,x[:,-CLOCK:]*int(timed)],1)
    return layer(layer(layer(raw,'first'),'second'),'score',False)


def select(a):
    catalog=read_catalog()
    pools={k:Pool(BY_KEY[k],catalog) for k in NICOLE}
    jobs=records(argparse.Namespace(out=a.source))
    fit=[]
    check=[]
    for k,g in jobs:
        f=path(a.source,k,g)
        if a.pilot and not f.exists():
            continue
        require(f.is_file() and not holdout(pools[k],g),'missing or reserved example')
        split=a.pilot and (g-pools[k].low)%10==6
        (check if split else fit).append((k,g))
    require(len(fit)>=8 and (a.pilot and len(check)>=3 or not a.pilot and len(fit)==177 and not check),
            'incomplete split')
    return fit,check


def arrays(a,keys):
    import numpy as np
    batch=WINDOW*STEPS
    n=len(keys)*batch
    inputs=np.empty((n,WIDTH),dtype=np.float32)
    truth=np.empty((n,OUTPUT),dtype=np.float32)
    prior=np.empty(n,dtype=np.float32)
    origin=hashlib.sha256()
    for j,(k,g) in enumerate(keys):
        f=path(a.source,k,g)
        with np.load(f,allow_pickle=False) as z:
            require((z['key'].item(),z['budget'].item(),z['origin'].item())==
                    (k,g,digest(file_at(a.guided,k,g))) and
                    len(set(z['ids'].tolist()))==batch,'training point provenance')
            offset=slice(j*batch,(j+1)*batch)
            inputs[offset]=z['x']
            truth[offset]=z['y']
            prior[offset]=z['prior']
        origin.update(bytes.fromhex(digest(f)))
    for i in range(0,n,batch):
        require(np.isfinite(inputs[i:i+batch]).all(),'invalid input')
    require(np.isfinite(truth).all() and np.isfinite(prior).all(),'invalid labels')
    return inputs,truth,prior,origin.hexdigest()


def normalize(x,reference=None):
    import numpy as np
    if reference is None:
        mean=x.mean(0,dtype=np.float64).astype(np.float32)
        sq=np.zeros(len(mean),dtype=np.float64)
        for i in range(0,len(x),8192):
            sq+=((x[i:i+8192]-mean)**2).sum(0,dtype=np.float64)
        std=np.maximum(.16,np.sqrt(sq/len(x))).astype(np.float32)
    else:
        mean,std=reference
    x-=mean
    x/=std
    np.clip(x,-5,5,out=x)
    return mean,std


def pairs(y,rng):
    """Keep close, high-utility pairs without ranking across loadouts or seeds."""
    import numpy as np
    ids=np.arange(len(y)).reshape(-1,WINDOW)
    local=y[:,0].reshape(ids.shape)
    top=ids.reshape(-1)[np.argsort(-local,axis=1)[:,:WINDOW//8]+ids[:,:1]]
    draws=rng.integers(0,top.shape[1],size=ids.shape)
    high=top[np.arange(len(ids))[:,None],draws]
    right=rng.integers(0,WINDOW,size=ids.shape)+ids[:,:1]
    right[:,::2]=high[:,::2]
    left=ids.copy()
    left[:,::4]=high[:,1::4]
    order=rng.permutation(left.size)
    a,b=left.ravel()[order],right.ravel()[order]
    mask=a!=b
    return a[mask],b[mask]


def single(data,seed,mode,epochs,progress):
    import numpy as np
    import torch
    from torch.nn import functional as F
    x,y,_,_=data
    timed=mode=='timed'
    torch.manual_seed(seed)
    rng=np.random.default_rng(seed)
    model=architecture()
    opt=torch.optim.AdamW(model.parameters(),lr=.0025,weight_decay=.016)
    inputs,labels=map(torch.from_numpy,(x,y))
    curve=[]
    for epoch in range(epochs):
        a,b=pairs(y,rng)
        opt.param_groups[0]['lr']=.00028+.0023*(1+math.cos(math.pi*epoch/epochs))/2
        total=0.
        for j in range(0,len(a),BLOCK):
            idx=np.concatenate((a[j:j+BLOCK],b[j:j+BLOCK]))
            truth=labels[idx]
            pred=model(inputs[idx],timed)
            def subtract(v):
                first,second=v[:,0].chunk(2)
                return first-second
            d,u=subtract(truth),subtract(pred)
            # Robust loss for noisy two-run estimates. No sign constraints
            # on actions: more casts can lower damage by stealing Hydro.
            loss=.50*F.smooth_l1_loss(u,d,beta=.28)+.27*F.smooth_l1_loss(pred[:,0],truth[:,0],beta=.4)
            loss+=.22*F.binary_cross_entropy_with_logits(u/.38,torch.sigmoid(d/.38))
            loss+=.50*F.smooth_l1_loss(pred[:,1:],truth[:,1:],beta=.12)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),4.)
            opt.step()
            total+=float(loss.detach())*(len(idx)//2)
        curve.append(round(total/len(a),6))
        progress(epoch+1,curve[-1])
    model.eval()
    params={k:v.detach().numpy().copy() for k,v in model.state_dict().items()}
    with torch.inference_mode():
        reference=model(inputs[:768],timed).numpy()
    err=float(np.max(np.abs(reference-forward(params,x[:768],timed))))
    require(err<.00003 and np.isfinite(curve).all(),'different CPU inference or non-finite loss')
    return params,dict(epochs=curve,seed=seed,error=err)


def inspect(data,weights):
    """Development only. The pilot split excludes all 48 primary test points."""
    import numpy as np
    x,y,prior,_=data
    truth=y[:,0].reshape(-1,WINDOW)
    report={}
    rng=np.random.default_rng(190)
    forecasts={'prior':prior,'random':rng.standard_normal(len(y))}
    for name,nets in weights.items():
        forecasts[name]=np.stack([forward(net,x,name=='timed')[:,0] for net in nets]).mean(0)
    a,b=pairs(y,rng)
    mask=np.abs(y[a,0]-y[b,0])>.4
    for name,scores in forecasts.items():
        order=np.argsort(-scores.reshape(-1,WINDOW),axis=1)
        grouped=np.take_along_axis(truth,order,axis=1)
        delta=(scores[a]-scores[b])*(y[a,0]-y[b,0])
        report[name]=dict(correct=round(float(((delta[mask]>0)+.5*(delta[mask]==0)).mean()),5),
                          top=[round(float(np.median(grouped[:,:n].max(1)-truth.max(1))),5)
                               for n in (1,8,32,128)])
    return report


def train(a):
    np,torch=libraries()
    ts=time.monotonic()
    origin=load_latest(a.source/'settings.json')
    require(origin==folder_info(a),'different search, model, observer or features')
    fit,check=select(a)
    a.out.mkdir(parents=True,exist_ok=True,mode=0o700)
    status=a.out/'status.json'
    require(not (a.out/'summary.json').exists(),'preserve trained model')
    goal=a.epochs*a.replicas*len(MODES)
    def note(f,mode,loss):
        atomic(status,encode(dict(at=int(time.time()),epoch=f,total=goal,loss=loss,
                mode=mode,rows=len(fit)*WINDOW*STEPS,points=len(fit))))
        print(int(time.time()),f,mode,loss,round(time.monotonic()-ts,1),flush=True)
    note(0,'reading',0.)
    data=arrays(a,fit)
    mean,std=normalize(data[0])
    test=arrays(a,check) if check else None
    if check:
        normalize(test[0],(mean,std))
    meta=dict(version=VERSION,seedSpace=SEED_SPACE,origin=origin,pilot=a.pilot,fit=fit,check=check,engine=origin['engine'],
              source=data[3],rows=len(data[0]),width=WIDTH,actors=ACTOR,clock=CLOCK,
              epochs=a.epochs,replicas=a.replicas,trainer=digest(Path(__file__)),torch=torch.__version__)
    archive=dict(mean=mean,std=std)
    saved={m:[] for m in MODES}
    weights={m:[] for m in MODES}
    for j in range(a.replicas):
        seed=stable_seed(SEED_SPACE,VERSION,'pilot' if a.pilot else 'fit',j)
        for b,mode in enumerate(MODES):
            start=(j*len(MODES)+b)*a.epochs
            learned,stats=single(data,seed,mode,a.epochs,lambda t,l:note(start+t,mode,l))
            saved[mode].append(stats)
            weights[mode].append(learned)
            archive.update({f'{mode}-{j}-{k}':v for k,v in learned.items()})
    error=max(v['error'] for traces in saved.values() for v in traces)
    params=sum(x.size for x in weights[MODES[0]][0].values())
    checks=inspect(test,weights) if test else None
    stream=io.BytesIO()
    np.savez_compressed(stream,**archive)
    raw=stream.getvalue()
    h=hashlib.sha256(raw).hexdigest()
    atomic(a.out/'weights.npz',raw)
    require(digest(a.out/'weights.npz')==h,'model save')
    meta.update(weights=h,params=params,runs=saved,development=checks,maxError=error,
                seconds=round(time.monotonic()-ts,2),at=int(time.time()),mode='ready')
    atomic(a.out/'summary.json',encode(meta))
    print('finished',len(fit),len(check),meta['rows'],params,h,error,checks,flush=True)


class Tempo:
    def __init__(self,root,advisor,sensor):
        import numpy as np
        meta=self.info=load_latest(root/'summary.json')
        require(meta['version']==VERSION and meta['seedSpace']==SEED_SPACE and meta['mode']=='ready' and
                meta['trainer']==digest(Path(__file__)) and meta['width']==WIDTH and not meta['pilot'] and
                meta['origin']['model']==advisor.info['weights'] and meta['origin']['sensor']==digest(sensor) and
                all(digest(Path(__file__).with_name(k+'.py'))==d for k,d in meta['origin']['code'].items()) and
                meta['rows']==177*WINDOW*STEPS and meta['maxError']<.00003 and
                not meta['check'] and meta['replicas']>=2 and meta['weights']==digest(root/'weights.npz'),
                'unverified timing network')
        catalog=read_catalog()
        expected=set()
        for k in NICOLE:
            p=Pool(BY_KEY[k],catalog)
            expected.update((k,g) for g in range(p.low,p.high+1) if not holdout(p,g))
        require(set(map(tuple,meta['fit']))==expected and len(meta['fit'])==len(expected),'wrong split')
        self.weights={m:[] for m in MODES}
        with np.load(root/'weights.npz',allow_pickle=False) as z:
            self.center=(z['mean'],z['std'])
            for m in MODES:
                for j in range(meta['replicas']):
                    prefix=f'{m}-{j}-'
                    self.weights[m].append({k[len(prefix):]:z[k] for k in z.files if k.startswith(prefix)})

    def score(self,context,clock,plans,advisor,policy,modes=MODES):
        import numpy as np
        require(self.info['origin']['policies'][policy.meta['team']]==policy.meta['sha256'] and
                advisor.info['weights']==self.info['origin']['model'],'wrong component weights')
        x,prior=matrix(context,clock,plans,advisor,policy,True)
        normalize(x,self.center)
        out={'prior':prior[None,:]}
        for name in modes:
            z=np.stack([forward(arm,x,name=='timed') for arm in self.weights[name]])
            require(np.isfinite(z).all(),'bad prediction')
            out[name]=z[:,:,0]
            out[name+'Aux']=z[:,:,1:].mean(0)
        return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    arguments(p)
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--pilot',action='store_true')
    p.add_argument('--epochs',type=int,choices=range(1,25),default=12)
    p.add_argument('--replicas',type=int,choices=(1,2,3),default=2)
    train(p.parse_args())
