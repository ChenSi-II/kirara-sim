import json,sys
from pathlib import Path
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
STATS=['hp','atk','def','hp%','atk%','def%','er','em','cr','cd']
SLOTS=['flower','plume','sands','goblet','circlet']
def allocate(char):
 mains=['hp','atk']+[{'hp':'hp%','def':'def%','geo':'geo%'}.get(x,x) for x in char['mains']]
 desired=char['rolls']; N=50;rows=[];lo=[];hi=[]
 def add(coef,a,b):rows.append(coef);lo.append(a);hi.append(b)
 for p in range(5):
  r=np.zeros(100);r[p*10:p*10+10]=1;add(r,9,9)
  r=np.zeros(100);r[N+p*10:N+p*10+10]=1;add(r,4,4)
  for j in range(10):
   k=p*10+j;r=np.zeros(100);r[k]=1;r[N+k]=-1;add(r,0,np.inf)
   r=np.zeros(100);r[k]=1;r[N+k]=-6;add(r,-np.inf,0)
 for name,total in desired.items():
  r=np.zeros(100)
  for p in range(5):r[p*10+STATS.index(name)]=1
  add(r,total,total)
 # Other subs are actual junk, and never silently increase a listed useful stat.
 ub=np.concatenate([np.full(50,6),np.ones(50)])
 for p,main in enumerate(mains):
  if main in STATS:ub[p*10+STATS.index(main)]=0;ub[N+p*10+STATS.index(main)]=0
 r=milp(np.zeros(100),integrality=np.ones(100),bounds=Bounds(np.zeros(100),ub),constraints=LinearConstraint(np.array(rows),np.array(lo),np.array(hi)),options={'time_limit':15})
 if not r.success:raise ValueError('No legal allocation '+char['name']+': '+r.message)
 return [{'slot':slot,'main':mains[p],'substatRolls':{s:int(round(r.x[p*10+j])) for j,s in enumerate(STATS) if round(r.x[p*10+j])},'countedRolls':{s:int(round(r.x[p*10+j])) for j,s in enumerate(STATS) if s in desired and round(r.x[p*10+j])},'unusedSubstats':'All subs absent from countedRolls are not added to simulator stats; this understates the legal artifact.'} for p,slot in enumerate(SLOTS)]
if __name__=='__main__':
 src=Path(sys.argv[1]);d=json.loads(src.read_text());build=d.get('build',d)
 out={k:{'name':c['name'],'effectiveRolls':sum(c['rolls'].values()),'critRolls':c['rolls'].get('cr',0)+c['rolls'].get('cd',0),'artifacts':allocate(c)} for k,c in build.items()}
 print(json.dumps(out,ensure_ascii=False,indent=2))
