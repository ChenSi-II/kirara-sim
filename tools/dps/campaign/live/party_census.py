"""Out-of-sample audit of the shortlist. Never read by model fitting."""
import json
from itertools import combinations
from pathlib import Path
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from ..model import require
from .party_kits import eligible, kits
from .party_gear import setup
from .party_pilot import worker, write, init


def run(root):
    data = kits()
    catalog = setup(data)
    old = json.loads((root/'pilot.json').read_bytes())
    seen = {r['key'] for r in old}
    require(len(old)==len(seen)==2560, 'incomplete pilot')
    keys = ['+'.join(t) for t in combinations(eligible(data,'yanfei'),3) if '+'.join(t) not in seen]
    start = time.time()
    d = root/'audit'
    d.mkdir(exist_ok=True)
    count = errors = 0
    with ThreadPoolExecutor(3,initializer=init,initargs=(catalog,Path('../dpsbench120'))) as ex:
        for i in range(0,len(keys),512):
            file = d/f'{i:06d}.json'
            block = keys[i:i+512]
            if not file.exists():
                rows = list(ex.map(worker,((k,'池外核查') for k in block)))
                write(file,rows)
            else:
                rows = json.loads(file.read_bytes())
            require([r['key'] for r in rows]==block,'mismatch')
            count += len(rows)
            errors += sum('error' in r for r in rows)
            pulse = dict(stage='audit',done=count+len(old),total=len(keys)+len(old),errors=errors,
                         seconds=round(time.time()-start,1),timestamp=int(time.time()))
            print(pulse,flush=True)
            write(root/'coverage.json',pulse)


if __name__=='__main__':
    run(Path(sys.argv[1]))
