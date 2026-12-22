"""Recheck every published plan and export a compact, replayable scout report."""
import argparse
import csv
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from ..model import require
from .party_deep import STAGES, read, route, legacy
from .party_gear import setup, pool_for, script, budgets
from .party_kits import kits, eligible, ROLES, HITS, STATS
from .rules import Plan, allocation



def export_kits(path):
    data = kits()
    doc = dict(data=data,roles=ROLES,stats=STATS,hits=HITS,eligible=eligible(data,'yanfei'))
    path.write_text('// Generated from kit_notes.py and party_kits.py\nwindow.kiraraKits='+
                    json.dumps(doc,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf8',newline='\n')


def report(root, output):
    data = kits()
    c = setup(data)
    output.mkdir(exist_ok=True,parents=True)
    prev = {}
    totals = {}
    with (output/'teams.csv').open('w',encoding='utf-8-sig',newline='') as f, ZipFile(
            output/'rotations.zip','w',compression=ZIP_DEFLATED) as z:
        csvfile = csv.writer(f)
        csvfile.writerow(['轮次','队伍','选择','原七队','入选途径','4金分配数','路线','队友生存','DPS','标准误',
                          '金','本轮配置数','复测次数','种子','大合仪%','重击蒸发%','重击融化%','双E命中',
                          '烟绯占比%','烟绯Q','撤一金差','配对误差','分配','脚本'])
        for stage,(count,n,keep,confirm,verify) in STAGES.items():
            rows = read(root/(stage+'.json'))
            ordered = [r['rows'][0]['dps'] for r in rows]
            require(sorted(ordered,reverse=True)==ordered,'ranking')
            keys = {r['key'] for r in rows}
            require(len(keys)==len(rows) and (keys<=prev if prev else legacy().keys()<=keys),stage)
            prev = keys
            totals[stage] = sum(sum(r['samples'].values()) for r in rows)
            for rank,r in enumerate(rows,1):
                key = r['key']
                pool = pool_for(key,c)
                names = pool.team.names
                info = route(data,key)
                require(r['checked']==count and r['allocations']==len(budgets(tuple(pool.chars),4)),key)
                require(len({tuple(a['cost']) for a in r['rows']})==len(r['rows']),key)
                if stage=='deep':
                    a,b = r['rows'][0],r['before']
                    require(a['seed']==b['seed'] and a['plan'][1]==b['plan'][1],key)
                    require(abs(a['dps']-b['dps']-r['delta'])<=1,key)
                    require([x-y for x,y in zip(a['cost'],b['cost'])]==[int(j==r['axis']) for j in range(8)],key)
                    for m,v in zip(a['plan'][0],b['plan'][0]):
                        require(m[3:]==v[3:],'artifacts changed')
                for i,row in enumerate(r['rows']+([r['before']] if stage=='deep' else [])):
                    plan = Plan.decode(row['plan'])
                    g = 3 if row is r.get('before') else 4
                    require(tuple(row['cost'])==allocation(plan,names,c) and row['n']==verify,key)
                    require(abs(sum(row['share'])-100)<.3 and row['vapor']+row['melt']<=100.01,key)
                    cfg = script(pool,plan,g,verify)
                    filename = f'{stage}/{rank:03d}-{i}.txt'
                    z.writestr(filename,cfg)
                    gear = ' / '.join(f"{data[k]['name']}{b.cons}命 {c['weapons'][b.weapon]['name']}精{b.refine}"
                                      for k,b in zip(names,plan.members))
                    csvfile.writerow([stage,'·'.join(data[k]['name'] for k in names),
                                      '撤一金' if g==3 else '首选' if not i else '备选'+str(i),
                                      legacy().get(key,''),r['intake'],r['allocations'],'/'.join(info['paths']),
                                      info['sustain'],row['dps'],row['se'],g,count,verify,row['seed'],row['rite'],
                                      row['vapor'],row['melt'],row['doubleE'],row['share'][0],row['burst'][0],
                                      r.get('delta','') if not i else '',r.get('margin','') if not i else '',
                                      gear,filename])
    for source in ('metric.json','frozen.json'):
        (output/source).write_bytes((root/source).read_bytes())
    print('verified',totals,'including pilot',sum(totals.values())+read(root/'coverage.json')['total']*3)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--kits',type=Path)
    ap.add_argument('--root',type=Path)
    ap.add_argument('--out',type=Path)
    args=ap.parse_args()
    if args.kits:
        export_kits(args.kits)
    if args.root and args.out:
        report(args.root,args.out)
