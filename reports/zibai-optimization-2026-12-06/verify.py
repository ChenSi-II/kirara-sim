"""Verify the build budget, concrete artifacts, engine input and saved DPS results."""
import json,re,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent
build=json.loads((ROOT/'build.json').read_text())['build']
allocation=json.loads((ROOT/'artifact-allocation.json').read_text())
roll_values={'cr':.03305,'cd':.0661,'def%':.06199,'hp%':.04959,'atk%':.04959,'er':.05508,'em':19.8135,'def':19.675,'hp':253.94,'atk':16.535}
main_values={'def':('def%',.583),'hp':('hp%',.466),'em':('em',186.5),'er':('er',.518),'cr':('cr',.311),'cd':('cd',.622),'geo':('geo%',.466)}
weapons={'fluteofezpitzal':4,'covenantoffrostandsnow':4,'sacrificialjade':4,'dragonsbane':4}
for key,c in build.items():
 assert sum(c['rolls'].values())<=32
 assert c['rolls'].get('cr',0)+c['rolls'].get('cd',0)<=24
 assert weapons[c['weapon']]==4 and c.get('refine',5)<=5
 counted={k:0 for k in c['rolls']}
 pieces=allocation[key]['artifacts']
 assert len(pieces)==5
 for piece in pieces:
  subs=piece['substatRolls'];assert len(subs)==4 and sum(subs.values())==9
  assert all(isinstance(n,int) and 1<=n<=6 for n in subs.values())
  assert piece['main'] not in subs
  for k,n in piece['countedRolls'].items():assert subs[k]==n;counted[k]+=n
 assert counted==c['rolls'],(key,counted,c['rolls'])
 expected={'hp':4780,'atk':311}
 for main in c['mains']:
  k,v=main_values[main];expected[k]=expected.get(k,0)+v
 for k,n in c['rolls'].items():expected[k]=expected.get(k,0)+n*roll_values[k]
 for run in ['V-final-A','V-final-B','V-final-180-nodrops','V-final-240']:
  text=(ROOT/run/'config.gcsim').read_text()
  found={k:float(v) for k,v in re.findall(r'(\S+)=([\d.]+)',re.search(rf"{c['name']} add stats ([^;]+);",text)[1])}
  assert found.keys()==expected.keys() and all(math.isclose(found[k],v,abs_tol=1e-6) for k,v in expected.items())
  assert f"{c['name']} char lvl=90/90 cons={6 if c['name']=='illuga' else 0} talent=10,10,10;" in text
  assert f"{c['name']} add weapon=\"{c['weapon']}\" refine=5 lvl=90/90;" in text
for run in ['V-final-A','V-final-B','V-final-180-nodrops','V-final-240']:
 s=json.loads((ROOT/run/'summary.json').read_text());r=json.loads((ROOT/run/'result.json').read_text())
 assert r['config_file'].rstrip('\n')==(ROOT/run/'config.gcsim').read_text().rstrip('\n')
 assert math.isclose(s['meanDps'],s['totalDamage']/s['durationSeconds'],rel_tol=1e-9)
 assert math.isclose(sum(c['meanDps'] for c in s['characters']),s['meanDps'],rel_tol=1e-9)
 assert s['iterations']==r['statistics']['iterations']
 assert not s['warnings'].get('insufficient_energy')
 assert s['meanDps']>180000
print('Verified: 32 effective rolls/character, <=24 crit rolls, legal artifact placements, 4-star R5 weapons, C0/C6 talents, exact engine inputs, DPS and damage totals; independent runs exceed 180k.')
