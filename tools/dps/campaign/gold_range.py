"""Search by exact spend and report the best affordable plans at each budget."""
import itertools
import csv
import json
import math
import random
import time

import investments
from model import load, require
from run import Paused, digest, write


def parse_range(value):
    try:
        low,high = map(int,value.split(","))
    except ValueError:
        raise ValueError("--gold-range must be MIN,MAX") from None
    require(0 <= low <= high <= 48, "--gold-range must be within 0..48")
    return list(range(low,high+1))


def comparison_plans(space, scores, count, pure):
    """Preserve concentrated constellation paths alongside distinct top investments."""
    first = investments.leaders(space,scores,count)
    present = {investments.investment(space,c) for c in first}
    for c in sorted(scores,key=lambda c:(-sum(scores[c]),c)):
        key = investments.investment(space,c)
        if key in pure and key not in present:
            first.append(c)
            present.add(key)
    return first


def screen_weapons(task, group, limit, rng, records):
    """Compare same-cost weapons on common builds and measure shortlisted combinations."""
    sp = task.space
    positions = investments.POSITIONS[1::2]
    # A second route can spend its gold on completely different slots.
    routes = {}
    for c in sorted(group, key=lambda c: (-sum(group[c]), c)):
        allocation = tuple(sp.prices[p][c[p]] if p in positions else c[p]
                           for p in investments.POSITIONS)
        routes.setdefault(allocation, c)
        if len(routes) == task.args.width:
            break

    def measure(candidates, record):
        candidates = list(dict.fromkeys(candidates))
        pending = [c for c in candidates if c not in task.scores]
        invalid = set()
        try:
            results = task.measure(pending, "screen", task.args.screen)
            task.scores.update(results)
            invalid.update(set(pending) - results.keys())
        except Paused:
            # measure() commits individual scenarios. Count a trial only after both finish.
            for c in pending:
                rows = [task.cache.get("screen-" + digest(sp.render(c, task.args.screen, secs, drops).encode()))
                        for secs, drops in task.scenarios]
                if all(rows):
                    if any("invalidAction" in row for row in rows):
                        invalid.add(c)
                    else:
                        task.scores[c] = tuple(row["mean"] for row in rows)
            raise
        finally:
            valid = {c: task.scores[c] for c in candidates if c in task.scores}
            group.update(valid)
            record(valid, invalid)

    def sweep(anchor, remaining):
        slots, alternatives = [], []
        for p in positions:
            price = sp.prices[p][anchor[p]]
            options = [anchor[:p] + (i,) + anchor[p+1:] for i, cost in enumerate(sp.prices[p])
                       if cost == price and i != anchor[p]]
            rng.shuffle(options)
            alternatives.append(options)
            slots.append(dict(name=sp.team[p//4]["name"], gold=price, eligible=1+len(options)))
        report = dict(anchor=task.named_plan(anchor, group[anchor]), slots=slots,
                      combined=dict(scheduled=0, measured=0, invalid=0))
        report["anchor"].pop("candidate")
        records.append(report)
        # Alternate slots under a tight cap and keep room to test the combined winner.
        reserve = min(16, max(1, remaining//5)) if remaining >= 3 else 0
        single_count = sum(map(len, alternatives))
        if remaining > single_count:
            reserve = min(reserve, remaining - single_count)
        ordered = (v for row in itertools.zip_longest(*alternatives) for v in row if v is not None)
        singles = list(itertools.islice(ordered, remaining-reserve))
        shortlists = []
        def record_singles(valid, invalid):
            for p, slot, options in zip(positions, slots, alternatives):
                variants = [c for c in [anchor, *options] if c in valid]
                variants.sort(key=lambda c: (-sum(valid[c]), c))
                slot.update(measured=len(variants), invalid=sum(c in invalid for c in options),
                            ranked=[dict(weapon=sp.axes[p][c[p]][0], refine=sp.axes[p][c[p]][1],
                                         means=valid[c]) for c in variants])
                shortlists.append(variants[:2])
        measure([anchor, *singles], record_singles)
        # Single-slot gains only order proposals. Team buffs can stack or overlap.
        combos = {}
        for variants in itertools.product(*shortlists):
            c = list(anchor)
            for p, v in zip(positions, variants):
                c[p] = v[p]
            if sum(c[p] != anchor[p] for p in positions) >= 2:
                combos[tuple(c)] = sum(sum(group[v]) for v in variants)
        ordered = sorted(combos, key=lambda c: (-combos[c], c))
        combined = ordered[:remaining-len(singles)]
        report["combined"]["scheduled"] = len(combined)
        def record_combos(valid, invalid):
            report["combined"].update(measured=len(valid), invalid=len(invalid))
        measure(combined, record_combos)
        tested = [c for c in [anchor, *singles, *combined] if c in group]
        best = min(tested, key=lambda c: (-sum(group[c]), c))
        return best, len(singles) + len(combined)

    for anchor in routes.values():
        if limit <= 0 and records:
            break
        winner, used = sweep(anchor, limit)
        limit -= used
        # Recheck in the winning team context, e.g. once a buff has moved to another holder.
        if limit > 0 and winner != anchor:
            _, used = sweep(winner, limit)
            limit -= used


def joint_neighbors(space, parents, limit, step, rng):
    """Give every investment a turn. Couple equipment and policy moves within its exact spend."""
    def variants(c):
        policies = list(space.policy_neighbors(c))
        for rotation in space.anchors:
            if rotation != c[-1]:
                policies.append(c[:-1]+(rotation,))
        rng.shuffle(policies)
        gear = []
        for p in range(16):
            if p%4 == 0:
                continue
            options = [i for i,price in enumerate(space.prices[p])
                       if price==space.prices[p][c[p]] and i!=c[p]]
            rng.shuffle(options)
            if options:
                gear.append([c[:p]+(i,)+c[p+1:] for i in options[:limit]])
        rng.shuffle(gear)
        gear = [v for group in itertools.zip_longest(*gear) for v in group if v is not None]
        rolls = list(space.redistribute(c,step))
        rng.shuffle(rolls)
        def coupled():
            for entry in itertools.chain(gear,rolls):
                if policies:
                    rot = rng.choice(policies)[-1]
                    yield entry[:-1]+(rot,)
                    # Switch a set, its main/substat template and several action slots together.
                    member = rng.randrange(4)
                    combo = list(entry)
                    for p in (4*member+2,4*member+3):
                        combo[p] = rng.randrange(len(space.axes[p]))
                    combo[-1] = space.register(tuple(rng.randrange(len(a)) for a in space.options))
                    yield tuple(combo)
        for batch in itertools.zip_longest(policies,rolls,gear,coupled()):
            yield from (v for v in batch if v is not None)

    streams = [variants(c) for c in parents]
    picked = {}
    for batch in itertools.zip_longest(*streams):
        for c in batch:
            if c is not None:
                picked[c] = None
                if len(picked) >= limit:
                    return list(picked)
    return list(picked)


def budget_rankings(exact, caps, near):
    """Rank recorded plans for each ceiling. Ties keep the cheaper plan."""
    result, eligible = {}, []
    tiers = iter(sorted((int(g),tier) for g,tier in exact.items()))
    current = next(tiers,None)
    for cap in sorted(caps):
        while current and current[0] <= cap:
            spent,tier = current
            eligible.extend((spent,i,plan) for i,plan in enumerate(tier["plans"],1))
            current = next(tiers,None)
        if not eligible:
            statuses = [tier["status"] for g,tier in exact.items() if int(g)<=cap]
            status = "pending"
            if statuses and "pending" not in statuses:
                status = "no-valid-rotation" if "no-valid-rotation" in statuses else "unreachable"
            result[str(cap)] = dict(status=status, leaders={}, plans=[])
            continue
        ranked = sorted(eligible,key=lambda row:(-row[2]["mean"],row[0],row[1]))
        winner = ranked[0][2]
        leaders = {}
        for name,metric in (("balanced",None),("short",0),("long",1)):
            def value(row):
                return row[2]["mean"] if metric is None else row[2]["means"][metric]
            best = min(eligible,key=lambda row:(-value(row),row[0],row[1]))
            leaders[name] = dict(spentGold=best[0],rankAtSpend=best[1],dps=value(best))
        plans = []
        for rank,(spent,i,plan) in enumerate(ranked,1):
            # Include this cap's distinct investment comparisons even if a cheaper plan wins.
            if rank>near and spent!=cap:
                continue
            gap = winner["mean"]-plan["mean"]
            half_width = None
            if "meanSE" in winner and "meanSE" in plan:
                half_width = 0 if rank==1 else 1.96*math.hypot(winner["meanSE"],plan["meanSE"])
            plans.append(dict(spentGold=spent,rankAtSpend=i,budgetRank=rank,gapDps=gap,gapPct=100*gap/winner["mean"],
                              scenarioGaps=[a-b for a,b in zip(winner["means"],plan["means"])],
                              gap95HalfWidth=half_width))
        result[str(cap)] = dict(status=exact[str(ranked[0][0])]["status"],leaders=leaders,plans=plans)
    return result


def export_rankings(out,state):
    exact = state["exactGold"]
    ranking = out/"ranking.csv"
    summary = out/"budget-dps.csv"
    with ranking.with_suffix(".csv.tmp").open("w",encoding="utf-8-sig",newline="") as f, \
            summary.with_suffix(".csv.tmp").open("w",encoding="utf-8-sig",newline="") as s:
        writer,curve = csv.writer(f),csv.writer(s)
        writer.writerow(["budgetGold","spentGold","status","rank","members","rotation","dps90","dps180",
                         "mean","gap90","gap180","gapMean","gapPct","gap95HalfWidth","iterationsPerScenario"])
        curve.writerow(["budgetGold","bestMean","spentForMean","best90","spentFor90","best180","spentFor180"])
        for cap,tier in state["budgetGold"].items():
            if not tier["plans"]:
                writer.writerow([cap,"",tier["status"]])
                curve.writerow([cap])
                continue
            leaders = tier["leaders"]
            curve.writerow([cap,*(leaders[k][v] for k in ("balanced","short","long") for v in ("dps","spentGold"))])
            for ref in tier["plans"]:
                source = exact[str(ref["spentGold"])]
                plan = source["plans"][ref["rankAtSpend"]-1]
                members = ", ".join(f'{m["name"]} C{m["cons"]} {m["weapon"]} R{m["refine"]}' for m in plan["members"])
                writer.writerow([cap,ref["spentGold"],source["status"],ref["budgetRank"],members,plan["rotation"],
                                 *plan["means"],plan["mean"],*ref["scenarioGaps"],ref["gapDps"],ref["gapPct"],
                                 ref["gap95HalfWidth"],source["iterationsPerScenario"]])
    ranking.with_suffix(".csv.tmp").replace(ranking)
    summary.with_suffix(".csv.tmp").replace(summary)


def refresh_report(out):
    """Rebuild derived budget tables from an archived run, without scoring new plans."""
    from run import lock_output
    with (out/".lock").open("a") as lock:
        lock_output(lock)
        manifest = load(out/"manifest.json")
        state = load(out/"report.json")
        require(state.get("complete") and "exactGold" in state, "Expected a completed range report")
        caps = manifest["caps"]
        require(all(str(cap) in state["exactGold"] for cap in caps), "Missing exact-spend results")
        state["budgetGold"] = budget_rankings(state["exactGold"],caps,manifest["search"]["near"])
        export_rankings(out,state)
        write(out/"report.json",state)


def run(task,seeds):
    sp,args = task.space,task.args
    path = args.out/"report.json"
    state = load(path) if path.exists() else dict(
        team=[ch["name"] for ch in sp.team],
        exactGold={str(g):dict(status="pending",plans=[]) for g in sp.caps},
        investmentSeeds=[], complete=False)
    if state["complete"]:
        return
    cheapest = tuple(min(range(len(a)),key=a.__getitem__) for a in sp.prices)
    spends = sorted(set(sp.caps) | set(range(sp.cost(cheapest),max(sp.caps)+1)))
    for spent in spends:
        state["exactGold"].setdefault(str(spent),dict(status="pending",plans=[]))
    state["budgetGold"] = budget_rankings(state["exactGold"],sp.caps,args.near)
    write(path,state)
    task.db.execute("CREATE TABLE IF NOT EXISTS range_schedule (key TEXT PRIMARY KEY, value TEXT)")
    def setting(key, decide):
        row = task.db.execute("SELECT value FROM range_schedule WHERE key=?",(key,)).fetchone()
        if row:
            return json.loads(row[0])
        value = decide()
        with task.db:
            task.db.execute("INSERT INTO range_schedule VALUES (?,?)",(key,json.dumps(value)))
        return value

    def publish(gold,status,cs=(),scores=None,n=None):
        old = state["exactGold"].get(str(gold),{})
        if old.get("status")=="verified" and status=="screened":
            return
        plans = []
        for c in cs:
            plan = task.named_plan(c,scores[c])
            # Names and values make this report independent of dynamic axis registration order.
            plan.pop("candidate")
            plan["mean"] = sum(scores[c])/2
            plan["gapDps"] = (plans[0]["mean"] if plans else plan["mean"])-plan["mean"]
            plan["gapPct"] = 100*plan["gapDps"]/(plans[0]["mean"] if plans else plan["mean"])
            plan["scenarioGaps"] = ([a-b for a,b in zip(plans[0]["means"],plan["means"])]
                                    if plans else [0,0])
            if status=="verified":
                variances = []
                for seconds,drop in ((90,1),(180,0)):
                    cfg = sp.render(c,n,seconds,drop)
                    stats = task.cache["range-verify-"+digest(cfg.encode())]
                    variances.append(stats["sd"]**2/n)
                plan["meanSE"] = math.sqrt(sum(variances))/2
                plan["gap95HalfWidth"] = (1.96*math.hypot(plans[0]["meanSE"],plan["meanSE"])
                                          if plans else 0)
            plans.append(plan)
        state["exactGold"][str(gold)] = dict(status=status, iterationsPerScenario=n, plans=plans)
        state["budgetGold"] = budget_rankings(state["exactGold"],sp.caps,args.near)
        state["investmentSeeds"] = [plan for tier in state["exactGold"].values() for plan in tier["plans"]]
        state["invalidActionBatches"] = sum("invalidAction" in row for row in task.cache.values())
        write(path,state)

    choices = investments.paid_options(sp)
    basic = [cheapest,sp.base,*seeds,*sp.references.values()]
    pure = set()
    for p in (0,4,8,12):
        for i in choices[p]:
            c = cheapest[:p]+(i,)+cheapest[p+1:]
            basic.append(c)
            pure.add(investments.investment(sp,c))
    strata = {}
    pilots = []
    for gold in spends:
        rng = random.Random(args.seed+gold)
        random_builds = list(investments.exact_samples(sp,choices,gold,max(3,args.near),rng))
        if not random_builds:
            publish(gold,"unreachable")
            continue
        strata[gold] = {}
        pilots.append((gold,[c for c in basic if sp.cost(c)==gold]+random_builds))
    for gold,initial in pilots:
        # Persist wall time for sizing the later stages, including across restarts.
        before = time.monotonic()
        task.screen(initial,f"initial exact spend {gold}")
        elapsed = time.monotonic()-before
        strata[gold] = {c:task.scores[c] for c in initial if c in task.scores}
        if not strata[gold]:
            alternatives = [c[:-1]+(r,) for c in initial for r in sp.anchors]
            task.screen(alternatives,f"alternate openings at {gold} gold")
            strata[gold] = {c:task.scores[c] for c in alternatives if c in task.scores}
        if not strata[gold]:
            publish(gold,"no-valid-rotation")
            del strata[gold]
            continue
        setting(f"pilot-{gold}",lambda:elapsed/len(strata[gold]))
        cs = comparison_plans(sp,strata[gold],args.near,pure)
        publish(gold,"screened",cs,strata[gold],args.screen)

    # Budget using observed target-team throughput. Freeze the schedule for deterministic replay.
    # Reserve one third for variance in simulation cost, process startup and report I/O.
    rate = max([setting(f"pilot-{g}",lambda:0) for g in strata] or [0.01])
    parents = []
    incumbent, incumbent_score = None, -math.inf
    for pos,(gold,group) in enumerate(strata.items()):
        def allocate():
            remaining = args.hours*3600-(time.monotonic()-task.start)
            seconds = max(0,remaining)*0.67/(len(strata)-pos)
            units = seconds/max(rate,0.001) if math.isfinite(seconds) else 1e12
            # Upper bound on the number of independently verified investments (including single C paths).
            comparisons = max(args.near,args.finalists)+4
            weapons = int(units*.25)
            work = max(1,min(args.investment_limit,int(units*.25/(args.rounds+1))))
            select = max(1,min(args.select,int(units*.20*args.screen/(2*comparisons))))
            verify = max(1,min(args.verify,int(units*.30*args.screen/comparisons)))
            return work,weapons,select,verify
        work,weapons,select,verify = setting(f"work-{gold}",allocate)
        start_jobs,start_time = task.new_jobs,time.monotonic()
        rng = random.Random(args.seed+gold)
        initial = investments.tier_proposals(sp,task.scores,parents,gold,work,args.seed,incumbent)
        def screen(cs,label):
            task.screen_refinements(cs,label,exact_gold=gold)
            for c in cs:
                if c in task.scores:
                    group[c] = task.scores[c]
        screen(initial,f"routes at {gold} gold")
        coverage = []
        state.setdefault("weaponScreen", {})[str(gold)] = coverage
        try:
            screen_weapons(task, group, weapons, rng, coverage)
        finally:
            publish(gold,"screened",comparison_plans(sp,group,args.near,pure),group,args.screen)
        for round_id in range(args.rounds):
            leads = comparison_plans(sp,group,max(args.width,args.near),pure)
            cs = joint_neighbors(sp,leads,work,(4,2,1)[min(round_id,2)],rng)
            screen(cs,f"joint tuning {round_id+1} at {gold} gold")
        new_jobs = task.new_jobs-start_jobs
        observed = 2*(time.monotonic()-start_time)/new_jobs if new_jobs else rate
        rate = max(rate,setting(f"throughput-{gold}",lambda:observed))
        leads = comparison_plans(sp,group,max(args.finalists,args.near),pure)
        by_route = {investments.investment(sp,c):[] for c in leads}
        for c in sorted(group,key=lambda c:(-sum(group[c]),c)):
            bucket = by_route.get(investments.investment(sp,c))
            if bucket is not None and len(bucket)<2:
                bucket.append(c)
        selected = task.measure(itertools.chain.from_iterable(by_route.values()),"range-select",select)
        finalists = comparison_plans(sp,selected,args.near,pure)
        verified = task.measure(finalists,"range-verify",verify)
        if len(verified)<len(finalists):
            missing = {investments.investment(sp,c) for c in finalists if c not in verified}
            backups = {c:v for c,v in selected.items() if c not in finalists and investments.investment(sp,c) in missing}
            verified.update(task.measure(investments.leaders(sp,backups,len(missing)),"range-verify",verify))
        ranked = sorted(verified,key=lambda c:(-sum(verified[c]),c))
        if ranked:
            publish(gold,"verified",ranked,verified,verify)
            if sum(verified[ranked[0]])>incumbent_score:
                incumbent = ranked[0]
                incumbent_score = sum(verified[incumbent])
        else:
            publish(gold,"screened",comparison_plans(sp,group,args.near,pure),group,args.screen)
        parents = ranked[:args.width]+parents
    export_rankings(args.out,state)
    state["complete"] = all(t["status"] in ("verified","unreachable") for t in state["exactGold"].values())
    write(path,state)


if __name__=="__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=refresh_report.__doc__)
    parser.add_argument("directory",type=Path)
    refresh_report(parser.parse_args().directory)
