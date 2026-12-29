"""Build single-module Qixuan controls without changing working files.

Example from the repository root:
    python -B -m tools.dps.campaign.field.build_ablation .gcsim-runs/modules --linux
"""
import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import json
import os
import runpy
import subprocess

ROOT=Path(__file__).resolve().parents[4]
RECIPE=ROOT/'reports/v3-v1-2026-12-28/build.py'


def groups():
    # Use exactly the set of files documented for the version comparison.
    spec=runpy.run_path(str(RECIPE))
    parts={key:[f'internal/characters/{key}/{stem}.go' for stem in files.split()]
           for key,files in spec['PARTS'].items()}
    parts['chongyun'].extend(spec['NEW'])
    # Only Xiao subscribes to the added-target event. Only Hu Tao's
    # diagnostic trace table has a different width in the previous build.
    parts['xiao'].append('pkg/core/combat/enemy.go')
    parts['hutao'].append('cmd/dpsbench/trace.go')
    parts['jiegui']=['internal/weapons/spear/jiegui/jiegui.go','pkg/shortcut/weapon.dm.go']
    parts['rite']=['pkg/core/player/character/qixuan.go','pkg/core/player/qixuan.go']
    if not all(sum(name in files for files in parts.values())==1 for name in spec['EXTRA']):
        raise ValueError('each source must belong to exactly one control')
    return parts,spec


def build(out,linux):
    sets,spec=groups()
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    suffix='' if linux or os.name!='nt' else '.exe'
    command=['go','build','-p','2','-trimpath','-ldflags','-s -w']
    env=os.environ.copy()
    if linux:
        env.update(GOOS='linux',GOARCH='amd64',CGO_ENABLED='0')
    def make(label,replace):
        path=out/(label+suffix)
        args=[]
        if replace:
            overlay=out/(label+'.json')
            overlay.write_text(json.dumps(dict(Replace=replace)),encoding='utf8')
            args=['-overlay',str(overlay)]
        subprocess.run([*command,*args,'-o',str(path),'./cmd/dpsbench'],cwd=ROOT,env=env,check=True)
        h=sha256(path.read_bytes()).hexdigest()
        print(label,h,flush=True)
        return h
    base=make('bench',{})
    revision=spec['VERSION']
    commit=subprocess.check_output(['git','rev-parse',revision],cwd=ROOT).decode().strip()
    records={}
    source={}
    all_files={}
    for key,files in sets.items():
        replace={}
        for name in files:
            live=ROOT/name
            previous=''
            if name not in spec['NEW']:
                value=subprocess.check_output(['git','show',commit+':'+name],cwd=ROOT)
                history=out/'prior'/name
                history.parent.mkdir(parents=True,exist_ok=True)
                history.write_bytes(value)
                previous=str(history)
            replace[str(live)]=previous
            source[name]=[sha256(value).hexdigest() if previous else None,sha256(live.read_bytes()).hexdigest()]
            if str(live) in all_files:
                raise ValueError('overlapping module '+name)
        all_files.update(replace)
        records[key]=dict(files=files,sha256=make(key,replace),binary=key+suffix)
    matched=make('matched',all_files)
    if len({matched,base,*(r['sha256'] for r in records.values())})!=len(records)+2:
        raise ValueError('indistinguishable builds')
    info=dict(revision=commit,engine=base,overlay=matched,controls=records,sources=source,
              go=subprocess.check_output(['go','version']).decode().strip())
    manifest=out/'ablation.json'
    manifest.write_text(json.dumps(info,indent=2,sort_keys=True),encoding='utf8')
    with ZipFile(out/'controls.zip','w',compression=ZIP_DEFLATED,compresslevel=3) as z:
        for f in [manifest,*(out/r['binary'] for r in records.values())]:
            z.write(f,f.name)
    print('manifest',sha256(manifest.read_bytes()).hexdigest(),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--linux',action='store_true')
    a=p.parse_args()
    build(a.out,a.linux)
