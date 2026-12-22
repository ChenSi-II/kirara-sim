"""Atomic public scout snapshot. Never expose raw logs, paths or private state."""
import json
from pathlib import Path
import sys
import time

from ..model import require
from .party_deep import STAGES, legacy, read, route
from .party_gear import setup
from .party_kits import kits
from .rules import Plan, validate
from .party_gear import party

FILE = 'kirara-120-c1-scout.js'


def render_row(r,c,old,data,stage):
    key = r['key']
    team = party(key,c)
    info = route(data,key)
    def show(row,g):
        plan = Plan.decode(row['plan'])
        validate(plan,team,c,g)
        members = [[m.cons,c['weapons'][m.weapon]['name'],m.refine,c['sets'][m.artifact]]
                   for m in plan.members]
        return dict(dps=row['dps'],se=row['se'],gear=members,slot=row['cost'],
                    order=row['field']['order'],action=row['field']['field'],
                    **{k:row[k] for k in ('hits','vapor','melt','rite','share','burst','doubleE','excess','n')})
    record = dict(key=key,legacy=old.get(key),paths=info['paths'],sustain=info['sustain'],
                  res=info['res'],minor=info['rite'],intake=r['intake'],position=r['position'],
                  reason=r['reason'],splits=r['allocations'],checked=r['checked'],stage=stage,
                  plans=[show(x,4) for x in r['rows']])
    if stage=='deep':
        record.update(before=show(r['before'],3),delta=r['delta'],margin=r['margin'],axis=r['axis'])
    return record


def snapshot(root):
    pulse = read(root/'coverage.json')
    if (root/'heartbeat.json').exists():
        p = read(root/'heartbeat.json')
        if p['stage'] in STAGES:
            pulse = p
    out = {k:pulse[k] for k in ('stage','done','total','timestamp')}
    out.update(id='yanfei-pool-v1',hold=read(root/'holdout.json'),coverage=read(root/'coverage.json')['done'],
               full=read(root/'coverage.json')['total'],results={},active=False)
    if (root/'metric.json').exists():
        out['audit'] = read(root/'metric.json')
    if pulse['stage'] in STAGES:
        files = list((root/pulse['stage']).glob('*.json'))
        if files:
            out['done'] = len(files)
            out['timestamp'] = max(out['timestamp'],int(max(f.stat().st_mtime for f in files)))
    data = kits()
    c = setup(data)
    old = legacy()
    for stage in STAGES:
        file = root/(stage+'.json')
        if file.exists():
            rows = read(file)
            require(len(set(r['key'] for r in rows))==len(rows), 'duplicate result')
            out['results'][stage] = [render_row(r,c,old,data,stage) for r in rows]
    out['complete'] = 'deep' in out['results']
    out['active'] = not out['complete'] and time.time()-out['timestamp']<180
    return out


def publish(root,folder):
    dest = folder/FILE
    if dest.exists():
        require(read(dest).get('id')=='yanfei-pool-v1','different series')
    start=time.monotonic()
    last=None
    while time.monotonic()-start<4500:
        data = snapshot(root)
        state = (data['timestamp'],tuple(data['results']),data['active'],'audit' in data)
        if state!=last:
            tmp=root/'scout-static.tmp'
            tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
            tmp.chmod(0o644)
            tmp.replace(dest)
            last=state
            print(state,flush=True)
        if data['complete']:
            break
        time.sleep(12)


if __name__=='__main__':
    publish(*map(Path,sys.argv[1:]))
