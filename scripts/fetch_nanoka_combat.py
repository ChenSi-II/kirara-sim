#!/usr/bin/env python3
"""Fetch combat details AND recursively referenced website tooltips.

Example: python3 scripts/fetch_nanoka_combat.py --version 7.2.54 \
  --character mitya=10000136 --character valeriy=10000137 \
  --character anastasya=10000149
A local --cache-dir can replay previously downloaded raw character/ID.json,
hyperlink.json, hyperlinkparam.json and character.json without network requests.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[1]
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--version',required=True)
 ap.add_argument('--character',action='append',required=True,metavar='SLUG=ID')
 ap.add_argument('--cache-dir',type=Path)
 args=ap.parse_args()
 if not re.fullmatch(r'\d+(?:\.\d+)+',args.version):ap.error('invalid version')
 out=ROOT/'character_imports'/args.version;out.mkdir(parents=True,exist_ok=True)
 def get(relative):
  url=f'https://static.nanoka.cc/gi/{args.version}/{relative}'
  cache_rel=relative.removeprefix('zh/')
  if args.cache_dir:raw=(args.cache_dir/cache_rel).read_bytes()
  else:
   with urlopen(Request(url,headers={'User-Agent':'kirara-sim combat data audit'}),timeout=30) as response:raw=response.read()
  return json.loads(raw),{'url':url,'sha256':hashlib.sha256(raw).hexdigest()}
 links,link_source=get('zh/hyperlink.json');params,param_source=get('zh/hyperlinkparam.json');index,_=get('character.json')
 selected={};selected_params={};seen=set()
 for spec in args.character:
  slug,ident=spec.split('=',1)
  if not re.fullmatch('[a-z][a-z0-9]*',slug) or not re.fullmatch(r'\d+(?:-\d+)?',ident):ap.error('invalid SLUG=ID')
  entity_id=ident
  data,source=get(f'zh/character/{ident}.json')
  data['source']=source
  data['localized_names']={k:index[ident][k] for k in ['en','zh','ja','ko']}
  (out/(slug+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
  pending=re.findall(r'LINK#[A-Z](\d+)',json.dumps(data))
  while pending:
   ident=pending.pop()
   if ident in seen:continue
   seen.add(ident)
   if ident in params:selected_params[ident]=params[ident]
   if ident not in links:continue
   selected[ident]=links[ident]
   pending+=re.findall(r'LINK#[A-Z](\d+)',json.dumps(links[ident]))
  # Preserve full level-by-level expansion parameters for this character too.
  prefix=str(int(entity_id.split('-')[0])%1000)
  selected_params.update({k:v for k,v in params.items() if k.startswith(prefix)})
 for filename,source,entries in [('hyperlinks.json',link_source,selected),('hyperlinkparams.json',param_source,selected_params)]:
  (out/filename).write_text(json.dumps({'source':source,'entries':dict(sorted(entries.items()))},ensure_ascii=False,indent=2)+'\n')
 print(f'{len(args.character)} characters, {len(selected)} recursive tooltips, {len(selected_params)} parameter records -> {out}')
if __name__=='__main__':main()
