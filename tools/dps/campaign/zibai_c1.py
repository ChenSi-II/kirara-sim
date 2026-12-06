"""Reopen the C1+ branch using the finalist equipment, then ablate only the opening stride."""
import argparse
import itertools
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from compare_spends import restore
from model import load, require
from policy_search import PolicySpace, SCENARIOS, digest, simulate
from run import write


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ("binary","spec","search","out"):
        parser.add_argument("--"+arg,type=Path,required=True)
    args=parser.parse_args()
    args.binary=args.binary.resolve()
    manifest=load(args.search/"manifest.json")
    sp=PolicySpace(args.spec, manifest.get("caps"))
    sp.include_weapon_catalog()
    features=load(args.search/"features.json")
    overview=load(args.search/"report.json")
    require(digest(args.binary.read_bytes())==manifest["binarySha256"] and digest(args.spec.read_bytes())==manifest["specSha256"],
            "Search inputs differ")
    args.out.mkdir(parents=True,exist_ok=False)
    # A C1+ build needs four more strides after the opening one. Vary the number of
    # normals leading into each; the distinct three-stride controls are generated below.
    finish=sp.spec["slots"]["finish"]
    first4 = [(4,4,4,4),(2,4,4,4),(1,4,4,4),(3,4,4,4),(2,3,4,4),
              (4,3,4,3),(3,3,4,4),(4,4,3,3),(4,4,4,2)]
    finish_choices = []
    for pattern in first4:
        lines=[f"zibai attack:{x}, skill;" for x in pattern]
        key=next((k for k,v in finish.items() if v==lines),None)
        if key is None:
            key="N"+"-".join(map(str,pattern))
            finish[key]=lines
            sp.options[sp.slots.index("finish")].append(key)
        finish_choices.append(key)
    finish_choices.append("4x4-recheck")
    def with_policy(candidate, **choices):
        policy=list(sp.policies[candidate[-1]])
        for name,value in choices.items():
            pos=sp.slots.index(name)
            policy[pos]=sp.options[pos].index(value)
        return candidate[:-1]+(sp.register(tuple(policy)),)
    gear_by_cap={cap:restore(sp,features,overview["caps"][str(cap)]["balanced"]["replicates"][0]["candidate"])
                 for cap in sp.caps}
    def with_investment(gear, investor):
        c=list(gear)
        for pos in (0,4,8,12):
            c[pos]=investor[pos]
            w=pos+1
            if sp.prices[w][investor[w]]>0 or sp.prices[w][c[w]]>0:
                c[w]=investor[w]
        return tuple(c)
    known={}
    pool=ThreadPoolExecutor(4)
    def score(candidates,n,stage):
        jobs={}
        result={}
        for c in sorted(set(candidates)):
            keys=[]
            for sec,drops in SCENARIOS:
                cfg=sp.render(c,n,sec,drops)
                key=stage+digest(cfg.encode())
                keys.append(key)
                if key not in known and key not in jobs:
                    jobs[key]=pool.submit(simulate,args.binary,args.out,cfg,sec,n,300)
            result[c]=keys
        for key,future in jobs.items():
            known[key]=future.result()
        return {c:[known[k]["mean"] for k in keys] for c,keys in result.items()}
    def best(scores,cap,k):
        return sorted((c for c in scores if sp.cost(c)==cap),key=lambda c:(-sum(scores[c]),c))[:k]
    caps=sp.caps
    initial=set()
    for paid in sp.allocations:
        if not sp.axes[0][paid[0]] or sp.cost(paid) not in gear_by_cap:
            continue
        cap=sp.cost(paid)
        for template in [sp.base,gear_by_cap[cap]]:
            c=with_investment(template,paid)
            initial.add(with_policy(c,entry="C1-EQ",finish="4x4"))
    scores=score(initial,24,"screen")
    candidates=[]
    for cap in caps:
        for c in best(scores,cap,4):
            for entry,end in itertools.product(("C1-EQ","Q-C1E"),finish_choices):
                candidates.append(with_policy(c,entry=entry,finish=end))
    scores.update(score(candidates,24,"screen"))
    neighbors=[]
    for cap in caps:
        for c in best(scores,cap,2):
            for name in ("L","C","I","order"):
                for option in sp.spec["slots"][name]:
                    neighbors.append(with_policy(c,**{name:option}))
            for i in (1,5,9,13):
                for weapon in range(len(sp.axes[i])):
                    if sp.prices[i][weapon]==sp.prices[i][c[i]]:
                        neighbors.append(c[:i]+(weapon,)+c[i+1:])
    scores.update(score(neighbors,24,"screen"))
    finalists=[c for cap in caps for c in best(scores,cap,5)]
    select=score(finalists,600,"select")
    comparison={}
    for cap in caps:
        winner=best(select,cap,1)[0]
        removed=with_policy(winner,entry="EQ")  # drop only the opening E; preserve Q and every subsequent action
        arms={"five":winner,"four":removed}
        measured=score(arms.values(),3000,"independent")
        directory=args.out/f"cap-{cap}"
        directory.mkdir()
        write(directory/"build.json",sp.build(winner))
        for name,c in arms.items():
            for sec,drops in SCENARIOS:
                (directory/f"{name}-{sec}.gcsim").write_text(sp.render(c,3000,sec,drops))
        comparison[cap]={"gold":sp.cost(winner),"pattern":sp.axes[-1][winner[-1]],"five":measured[winner],
                         "four":measured[removed],"delta":[a-b for a,b in zip(measured[winner],measured[removed])]}
        print(cap,comparison[cap],flush=True)
    pool.shutdown()
    write(args.out/"comparison.json",dict(caps=comparison,screened=len(scores),batches=len(known),
          iterations=sum(s["iterations"] for s in known.values()),scenarios=SCENARIOS,binarySha256=manifest["binarySha256"]))


if __name__=="__main__":
    main()
