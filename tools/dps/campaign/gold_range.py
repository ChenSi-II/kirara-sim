"""Search by exact spend and report the best affordable plans at each budget."""
import itertools
import csv
import json
import math
import random
import time

import investments
import reaction_search
import reactions
from model import load, require
from rotation_search import distinct_trials, interleave, proposals, ranked_rotations, retime_trials, rotation_trials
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


def rotation_batches(space, group, width, limit, rng):
    """Re-rank after each batch. The caller adds completed pairs to group between yields."""
    attempted = set()
    batch_size = max(8, 3 * min(width, len(group)))
    while len(attempted) < limit:
        count = min(batch_size, limit - len(attempted))
        trials = rotation_trials(space, group, width, count, rng, excluded=attempted - group.keys())
        if not trials:
            break
        attempted.update(trials)
        yield trials


def measure_comparisons(task, group, candidates, record=None):
    """Keep completed scenario pairs available even when a comparison is interrupted."""
    sp = task.space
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
        if record:
            record(valid, invalid)


def recharge_swaps(space, parent):
    """Toggle ER sands using real templates, without scanning dynamic roll edits."""
    for slot, member in enumerate(space.team):
        p = 4 * slot + 3
        sheets = space.axes[p]
        if len(sheets) == 1:
            continue
        current = sheets[parent[p]]["mains"][0] == "er"
        for i, sheet in enumerate(member["artifacts"]):
            if (sheet["mains"][0] == "er") != current:
                yield p, i
                break


def cover_lost_particles(space, anchor, combined):
    """A team can lose several Favonius procs when all four winners equip at once."""
    lost = [p for p in investments.POSITIONS[1::2] if anchor[p] != combined[p]
            and space.axes[p][anchor[p]][0].startswith("favonius")]
    if len(lost) < 2:
        return
    upgrades = [(p, i) for p, i in recharge_swaps(space, combined) if p - 2 in lost
                and space.axes[p][i]["mains"][0] == "er"]
    for size in (2, 1):
        for changes in itertools.combinations(upgrades, size):
            trial = list(combined)
            for p, i in changes:
                trial[p] = i
            yield tuple(trial)


def screen_weapons(task, group, limit, rng, records):
    """Compare same-cost weapons on common builds and measure shortlisted combinations."""
    sp = task.space
    positions = investments.POSITIONS[1::2]

    def favonius_slots(c):
        return [p for p in positions if sp.axes[p][c[p]][0].startswith("favonius")]

    # A second route can spend its gold on completely different slots.
    routes = {}
    for c in sorted(group, key=lambda c: (-sum(group[c]), c)):
        allocation = tuple(sp.prices[p][c[p]] if p in positions else c[p]
                           for p in investments.POSITIONS)
        routes.setdefault(allocation, c)
        if len(routes) == task.args.width:
            break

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
        measure_comparisons(task, group, [anchor, *singles], record_singles)
        # Single-slot gains only order proposals. Team buffs can stack or overlap.
        combos = {}
        for variants in itertools.product(*shortlists):
            c = list(anchor)
            for p, v in zip(positions, variants):
                c[p] = v[p]
            if sum(c[p] != anchor[p] for p in positions) >= 2:
                combos[tuple(c)] = sum(sum(group[v]) for v in variants)
        ordered = sorted(combos, key=lambda c: (-combos[c], c))
        budget = min(len(ordered), remaining - len(singles))
        combined = report["combined"]
        combined["scheduled"] = budget
        def record_combos(valid, invalid):
            combined["measured"] += len(valid)
            combined["invalid"] += len(invalid)

        # Individual gains can invert after replacing several Favonius weapons.
        # Compare the team and its runners-up before choosing where to add ER.
        reserve = 0
        if ordered and next(cover_lost_particles(sp, anchor, ordered[0]), None):
            reserve = budget // 2
            top = ordered[0]
            ordered.sort(key=lambda c: sum(c[p] != top[p] for p in positions) > 1)
        first = ordered[:budget-reserve]
        measure_comparisons(task, group, first, record_combos)
        ranked = sorted((c for c in first if c in group), key=lambda c: (-sum(group[c]), c))
        energy = []
        if ranked and reserve:
            # A team that still has a Favonius proc can win the first pass.
            # Give the strongest team with fewer procs a chance to catch up
            # on ER sands before deciding which build gets the next sweep.
            donors = dict.fromkeys((ranked[0], min(ranked, key=lambda c: len(favonius_slots(c)))))
            energy = list(interleave(cover_lost_particles(sp, anchor, c) for c in donors))
        rest = (energy + ordered[len(first):])[:reserve]
        combined["recharge"] = min(len(energy), reserve)
        if rest:
            measure_comparisons(task, group, rest, record_combos)
        tested = [c for c in [anchor, *singles, *first, *rest] if c in group]
        used = len(singles) + budget
        next_anchor = min(tested, key=lambda c: (-sum(group[c]), c))
        # A remaining Favonius proc can make every replacement look bad.
        # Keep the leader in the pool, but sweep weapons on a measured build
        # that already covers the lost energy on those slots.
        if energy and remaining > used:
            slots_left = favonius_slots(next_anchor)
            covered = [c for c in energy[:reserve] if c in group and len(favonius_slots(c)) < len(slots_left)
                       and all(sp.axes[p+2][c[p+2]]["mains"][0] == "er" for p in slots_left)]
            if covered:
                next_anchor = min(covered, key=lambda c: (-sum(group[c]), c))
        return next_anchor, used

    for anchor in routes.values():
        if limit <= 0 and records:
            break
        next_anchor, used = sweep(anchor, limit)
        limit -= used
        if limit > 0 and next_anchor != anchor:
            _, used = sweep(next_anchor, limit)
            limit -= used


def recharge_pairs(space, parent, ranked):
    """Revisit measured weapons alongside one or two recharge changes."""
    swaps = dict(recharge_swaps(space, parent))

    def variants(p):
        weapon = p - 2
        alternatives = dict.fromkeys(v[weapon] for v in ranked if v[weapon] != parent[weapon])
        tested = {v[weapon] for v in ranked if v[p] == swaps[p]}
        # Give untested weapon/sands combinations priority over reruns on
        # slightly different team gear, preserving the score order within each.
        choices = sorted(alternatives, key=lambda w: w in tested)[:3]
        paired = []
        for w in choices:
            child = list(parent)
            child[weapon], child[p] = w, swaps[p]
            paired.append(tuple(child))
        # Losing a particle-generating weapon can also change another
        # member's recharge needs. Leave room for both types of comparison.
        together = (child[:other] + (i,) + child[other+1:]
                    for child in paired for other, i in swaps.items() if other != p)
        yield from interleave((paired, together))

    yield from interleave(variants(p) for p in swaps)


def joint_neighbors(space, parents, limit, step, rng, scores=None, *, excluded=()):
    """Give every investment a turn. Couple equipment and policy moves within its exact spend."""
    if limit <= 0:
        return []
    known = scores if scores is not None else {}

    def variants(c):
        def edits():
            for policy in proposals(space, c, known, rng):
                yield c[:-1] + (space.register(policy),)

        # The weapon catalog is much larger than the set and main-stat libraries.
        # Rotate both by type and by member so each can get a single-slot trial.
        gear = {1: [], 2: [], 3: []}
        for p in range(16):
            if p%4 == 0:
                continue
            options = [i for i,price in enumerate(space.prices[p])
                       if price==space.prices[p][c[p]] and i!=c[p]]
            rng.shuffle(options)
            if options:
                gear[p % 4].append([c[:p]+(i,)+c[p+1:] for i in options[:limit]])
        for groups in gear.values():
            rng.shuffle(groups)
        weapons, sets, sheets = (list(interleave(groups)) for groups in gear.values())
        rolls = list(space.redistribute(c,step))
        rng.shuffle(rolls)

        route = investments.investment(space, c)
        ranked = sorted((v for v in known if investments.investment(space, v) == route),
                        key=lambda v: (-sum(known[v]), v))

        def coupled():
            # Pair a gear change with an alternative rotation that actually
            # scored well on this investment, even if its free gear differs.
            rotations = list(dict.fromkeys(v[-1] for v in ranked if v[-1] != c[-1]))[:3]
            if not rotations:
                rotations = [r for r in space.anchors if r != c[-1]]
            for i, entry in enumerate(itertools.chain(interleave((sets, sheets, weapons)), rolls)):
                if rotations:
                    yield entry[:-1] + (rotations[i % len(rotations)],)
                # Keep the winning loop for a paired set/sheet trial on the
                # same member. Also retain an independent multi-slot restart.
                member = next(p // 4 for p in range(16) if entry[p] != c[p])
                combo = list(entry)
                for p in (4*member+2, 4*member+3):
                    if combo[p] == c[p] and len(space.axes[p]) > 1:
                        combo[p] = (c[p] + rng.randrange(1, len(space.axes[p]))) % len(space.axes[p])
                yield tuple(combo)
                combo[-1] = space.register(tuple(rng.randrange(len(a)) for a in space.options))
                yield tuple(combo)

        yield from interleave((edits(), sets, sheets, recharge_pairs(space, c, ranked), coupled(), rolls, weapons))

    return distinct_trials(space, (variants(c) for c in parents), limit, itertools.chain(known, parents, excluded))


def mastery_sands(space, parent, scores=None):
    """Test EM sands individually and together, then revisit recharge and timing."""
    combined = list(parent)
    changed = []
    for slot, member in enumerate(space.team):
        templates = member.get("masterySands")
        if not templates:
            continue
        p = 4 * slot + 3
        current = space.axes[p][parent[p]]
        sand, cup, crown = current["mains"]
        if sand not in templates or crown not in ("cr", "cd"):
            continue
        for source, sheet in templates.items():
            if sheet["mains"][1] != cup or sum(sheet["rolls"].values()) != sum(current["rolls"].values()):
                continue
            index = space.register_sheet(slot, sheet)
            if source == sand:
                combined[p] = index
                changed.append(p)
            yield parent[:p] + (index,) + parent[p+1:]
    if not changed:
        return
    if len(changed) > 1:
        yield tuple(combined)
    # When replacing an ER main stat, Emblem can recover some of the cost.
    # Retest whole loops here: changing both the sands and the setup may be
    # profitable even if the incumbent rotation loses on the new gear.
    for p in changed:
        sets = space.axes[p-1]
        if space.axes[p][parent[p]]["mains"][0] == "er" and "emblemofseveredfate" in sets:
            combined[p-1] = sets.index("emblemofseveredfate")
    if any(combined[p-1] != parent[p-1] for p in changed):
        yield tuple(combined)
    if scores:
        for rotation in itertools.islice(ranked_rotations(space, parent, scores), 2):
            yield (*combined[:-1], rotation)


def tune_recharge(space, parents, scores, limit, rng, *, final=False):
    """Test how much ER a newly equipped team can trade for damage."""
    def variants(c):
        if final:
            yield from mastery_sands(space, c, scores)
        if not any(space.axes[p][c[p]]["rolls"].get("er") for p in range(3, 16, 4)):
            return
        # A weapon or sands may have changed late in the search. Try steps
        # larger than one roll again, retaining all the usual piece checks.
        for step in (4, 2, 1):
            for child in space.redistribute(c, step):
                p = next(p for p in range(3, 16, 4) if child[p] != c[p])
                old, new = (space.axes[p][v[p]]["rolls"] for v in (c, child))
                if new.get("er", 0) < old.get("er", 0) and any(
                        new.get(stat, 0) > old.get(stat, 0) for stat in ("atk%", "em", "cr", "cd")):
                    yield child

    trials = distinct_trials(space, (variants(c) for c in parents), limit, scores)
    if len(trials) < limit:
        trials += joint_neighbors(space, parents, limit - len(trials), 1, rng, scores, excluded=trials)
    return trials


def budget_rankings(exact, caps, near, reviews=None):
    """Rank recorded plans for each ceiling. Ties keep the cheaper plan."""
    result, eligible, passing = {}, [], []
    reviews = reviews or {}
    tiers = iter(sorted((int(g),tier) for g,tier in exact.items()))
    current = next(tiers,None)
    for cap in sorted(caps):
        while current and current[0] <= cap:
            spent,tier = current
            eligible.extend((spent,i,plan) for i,plan in enumerate(tier["plans"],1))
            if tier["status"] == "verified":
                for i, plan in enumerate(tier["plans"], 1):
                    if plan.get("passesReactions"):
                        passing.append(dict(spentGold=spent, rankAtSpend=i, mean=plan["mean"],
                                            means=plan["means"], source="plan"))
                alt = reviews.get(str(spent), {}).get("alternative")
                if alt and alt["passes"]:
                    passing.append(dict(spentGold=spent, rankAtSpend=1, mean=alt["meanDps"],
                                        means=[r["mean"] for r in alt["scenarios"]],
                                        source="alternative", change=alt["change"], scripts=alt["scripts"]))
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
        if passing:
            result[str(cap)]["reactionLeader"] = min(passing, key=lambda p: (-p["mean"], p["spentGold"]))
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
        state["budgetGold"] = budget_rankings(state["exactGold"], caps, manifest["search"]["near"],
                                              state.get("reactionReview"))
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
    def save():
        state["budgetGold"] = budget_rankings(state["exactGold"], sp.caps, args.near, state.get("reactionReview"))
        write(path, state)
    save()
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
                    if "reactions" in stats:
                        plan.setdefault("reactionChecks", []).append(stats["reactions"])
                plan["meanSE"] = math.sqrt(sum(variances))/2
                if "reactionChecks" in plan:
                    plan["passesReactions"] = len(plan["reactionChecks"]) == 2 and all(
                        reactions.passes(row, args.reaction_pass) for row in plan["reactionChecks"])
                plan["gap95HalfWidth"] = (1.96*math.hypot(plans[0]["meanSE"],plan["meanSE"])
                                          if plans else 0)
            plans.append(plan)
        state["exactGold"][str(gold)] = dict(status=status, iterationsPerScenario=n, plans=plans)
        state["investmentSeeds"] = [plan for tier in state["exactGold"].values() for plan in tier["plans"]]
        state["invalidActionBatches"] = sum("invalidAction" in row for row in task.cache.values())
        save()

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
        batches = []
        state.setdefault("rotationScreen", {})[str(gold)] = batches
        def compare_rotations(limit, when):
            used = 0
            for trials in rotation_batches(sp, group, args.width, limit, rng):
                print(f"comparing {len(trials)} rotations {when} at {gold} gold", flush=True)
                record = dict(stage=when, scheduled=len(trials), before=max(map(sum, group.values()))/2)
                batches.append(record)
                def measured(valid, invalid):
                    best = min(group, key=lambda c: (-sum(group[c]), c))
                    record.update(measured=len(valid), invalid=len(invalid),
                                  after=sum(group[best])/2, rotation=sp.axes[-1][best[-1]])
                try:
                    measure_comparisons(task, group, trials, measured)
                finally:
                    publish(gold, "screened", comparison_plans(sp, group, args.near, pure), group, args.screen)
                used += len(trials)
            return used
        screen(initial,f"routes at {gold} gold")
        # Transfer part of the existing allowance, never add extra jobs to it.
        # Preserve the one-proposal mode for very short/resumable runs.
        trial_limit = min(work, weapons // 3, 16 * args.width) if work > 1 else 0
        weapons -= compare_rotations(trial_limit, "before weapon swaps")
        coverage = []
        state.setdefault("weaponScreen", {})[str(gold)] = coverage
        try:
            screen_weapons(task, group, weapons, rng, coverage)
        finally:
            publish(gold,"screened",comparison_plans(sp,group,args.near,pure),group,args.screen)
        for round_id in range(args.rounds):
            leads = comparison_plans(sp,group,max(args.width,args.near),pure)
            # A newly winning build can otherwise reach selection with only one loop tested.
            final = round_id + 1 == args.rounds
            revisit = min(work // 8, 4 * min(args.width, len(leads))) if final else 0
            refine = min(12 * len(leads), work // 8) if round_id and work >= 24 else 0
            # Use the existing allowance. New gear can change burst access
            # and the best number of normals between skill casts.
            timed = retime_trials(sp, group, work // 3, rng)
            if timed:
                screen(timed, f"retiming {round_id+1} at {gold} gold")
                leads = comparison_plans(sp, group, max(args.width, args.near), pure)
            cs = joint_neighbors(sp,leads,work-revisit-refine-len(timed),(4,2,1)[min(round_id,2)],rng,group)
            screen(cs,f"joint tuning {round_id+1} at {gold} gold")
            if refine:
                winners = comparison_plans(sp, group, max(args.width, args.near), pure)
                trials = tune_recharge(sp, winners, group, refine, rng, final=final)
                screen(trials, f"recharge tuning {round_id+1} at {gold} gold")
            if revisit:
                compare_rotations(revisit, "on tuned builds")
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
            if task.goals:
                review = reaction_search.review(task, ranked[0], f"gold-{gold}", verify, "range-verify")
                state.setdefault("reactionReview", {})[str(gold)] = review
                save()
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
