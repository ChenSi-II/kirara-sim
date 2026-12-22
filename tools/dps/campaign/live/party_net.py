"""Small set encoder for previously unmeasured teams. Standard library only.

Use the three pilot runs as a noisy training target. Sort frozen predictions
before opening the census. Only the audit stage ever reads pool-wide outcomes.
"""
import json
import math
from pathlib import Path
import random
import statistics
import sys

from ..model import require
from .engine import stable_seed
from .party_kits import eligible, kits, enumerate_parties
from .party_pilot import write, VERSION

ELEMENT = ('pyro','cryo','hydro','electro','geo','dendro','anemo')
BUFF = ('攻','精','伤','双','减抗','减防','平伤','充')
WIDTH = 12


def target(r):
    vals = sorted(r['means'])
    return .65*vals[2]+.35*vals[1]


def encode(r, atoms):
    # Permutation invariant. Inputs include strengths, reaction supply, setup
    # occupancy and three sparse ally indicators shared across compositions.
    feat = [1, r['rite'], r['setup']/8, r['off']/8,r['energy']/6,
            '治疗' in r['sustain'],'护盾' in r['sustain'],r['sustain']=='仅减伤',
            *[r['aura'].get(e,0)/4 for e in ELEMENT],*[e in r['res'] for e in ELEMENT],
            *[r['buff'].get(b,0)/4 for b in BUFF]]
    pairs = [(i,v) for i,v in enumerate(feat) if v]
    return pairs+[(len(feat)+atoms[k],1) for k in r['key'].split('+')]


def forward(x, hidden, head):
    act = [math.tanh(sum(w[j]*v for j,v in x)) for w in hidden]
    return sum(a*b for a,b in zip(act,head)),act


def fit(train, size, rep):
    rng = random.Random(stable_seed(VERSION,'fit',rep))
    uniform = lambda: rng.uniform(-.18,.18)
    hidden = [[uniform() for _ in range(size)] for _ in range(WIDTH)]
    head = [uniform() for _ in range(WIDTH)]
    rows = list(train)
    for epoch in range(14):
        rng.shuffle(rows)
        rate = .012/(1+epoch*.24)
        for x,y in rows:
            z,act = forward(x,hidden,head)
            err = min(2,max(-2,z-y))*rate
            for i,(w,t) in enumerate(zip(hidden,act)):
                delta = err*head[i]*(1-t*t)
                head[i] -= err*t
                for j,v in x:
                    w[j] -= delta*v
    return hidden,head


def recall(a,b,n,cut):
    return len(set(a[:n]).intersection(b[:cut]))


def train(root):
    data = kits()
    atoms = {k:i for i,k in enumerate(eligible(data,'yanfei'))}
    pilot = json.loads((root/'pilot.json').read_bytes())
    scores = {r['key']:target(r) for r in pilot if 'error' not in r and r['arm']!='随机留出'}
    mean = statistics.mean(scores.values())
    sd = statistics.pstdev(scores.values())
    require(len(scores)==2176 and sd>0,'missing training rows')
    rows = list(enumerate_parties(data))
    pairs = [(encode(r,atoms),(scores[r['key']]-mean)/sd) for r in rows if r['key'] in scores]
    models = [fit(pairs,30+len(atoms),i) for i in range(3)]
    estimates = {}
    for r in rows:
        x = encode(r,atoms)
        pred = [forward(x,*m)[0] for m in models]
        estimates[r['key']] = round(mean+sd*sum(pred)/len(pred),3)
    require(len(estimates)==len(rows), 'repeated team')
    net = sorted(estimates,key=estimates.get,reverse=True)
    prior = [x['key'] for x in sorted(rows,key=lambda x:(-x['prior'],x['key']))]
    write(root/'frozen.json',dict(atoms=atoms,models=models,mu=mean,sd=sd,train=sorted(scores)))
    write(root/'ranking.json',dict(net=net,prior=prior))
    test = {x['key']:target(x) for x in pilot if x['arm']=='随机留出'}
    require(not scores.keys() & test.keys() and len(test)==384, 'holdout leakage')
    truth = sorted(test,key=test.get,reverse=True)
    report = dict(train=len(pairs),hold=len(test),top=40,cut=40)
    for mode,order in [('net',net),('prior',prior)]:
        ranked = [k for k in order if k in test]
        report[mode] = recall(truth,ranked,40,40)
    write(root/'holdout.json',report)
    print(report,flush=True)
    print('first untested', [k for k in net if k not in scores][:6],flush=True)


if __name__=='__main__':
    train(Path(sys.argv[1]))
