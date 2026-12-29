"""Local reaction checks and fixed-build alternatives to a DPS winner."""
import math

from model import require
from reactions import PARTNER, passes, team_elements
from rotation_search import interleave, pyronado_setups
from run import digest


def aura_condition(goal, present=False):
    if goal["kind"].startswith("swirl"):
        wanted = [goal["element"]] if goal["element"] != "any" else ["pyro", "cryo", "electro", "hydro"]
    else:
        wanted = [PARTNER[goal["kind"]][goal["element"]]]
    if "pyro" in wanted:
        wanted.append("burning")
    if "cryo" in wanted:
        wanted.append("frozen")
    joiner, test = (" || ", "> 0") if present else (" && ", "== 0")
    return joiner.join(f".element.t0.{e} {test}" for e in wanted)


def proposals(space, c, goals):
    """Yield slot substitutions; no edits to the player's stats or enemy settings."""
    slots = space.spec["slots"]
    policy = space.policies[c[-1]]
    current = {name: slots[name][opts[idx]] for name, opts, idx in zip(space.slots, space.options, policy)}
    names = [ch["name"] for ch in space.team]
    elements = team_elements(names)

    def timings():
        # Wait at a visit boundary only when an action is ready. Never let
        # a skipped visit impose a delay on every frame of a quickswap loop.
        for frames in (6, 12, 3, 24, 1, 18):
            for g in goals:
                actor = g["actor"]
                if actor in current:
                    ready = f"(.{actor}.skill.ready || .{actor}.burst.ready)"
                    wait = f"if {ready} && {aura_condition(g)} {{ wait({frames}); }}"
                    yield f"{actor} wait {frames}f if missing aura", {actor: [wait, *current[actor]]}

    def orders():
        def rank(steps):
            penalty = 0
            for g in goals:
                actor = "@" + g["actor"]
                if actor not in steps:
                    penalty += 5
                    continue
                at = steps.index(actor)
                swirl = g["kind"].startswith("swirl")
                need = g["element"] if swirl else PARTNER[g["kind"]][g["element"]]
                before = elements.get(steps[at - 1].lstrip("@")) if at else None
                right = before in ("pyro", "cryo", "electro", "hydro") if need == "any" else before == need
                penalty += 0 if right else 2
                if not swirl and at != len(steps)-1:
                    penalty += 1
            return penalty
        for key, steps in sorted(slots.get("order", {}).items(), key=lambda pair: rank(pair[1])):
            yield f"order {key}", {"order": steps}

    def actions():
        def choices(g):
            actor = g["actor"]
            drivers = space.spec.get("drivers", {}).get(actor)
            for key in drivers or slots.get(actor, {}):
                yield f"{actor} {key}", {actor: slots[actor][key]}
        yield from interleave(choices(g) for g in goals)

    def setups():
        # These substitutions depend on the automatic team's named member slots.
        if "drivers" not in space.spec:
            return
        waves = {name: lines for name in names for label, lines in slots[name].items()
                 if label.endswith("-wave") and current[name] == lines[:-1]}
        if waves:
            yield "weave support normals", waves
        for g in sorted(goals, key=lambda goal: not goal["kind"].startswith("swirl")):
            actor = g["actor"]
            if actor == "ganyu" and g["kind"] == "melt":
                # Remove competing Cryo applications. Do not change arrow travel time.
                yield "Ganyu charged shots only", {actor: ["ganyu aim:3;"]}
                if "xiangling" in names:
                    for cutoff in (125, 200):
                        shots = [f"if .status.xianglingburst > {cutoff} {{ ganyu aim; }}"] * 5
                        yield f"Ganyu during Pyronado > {cutoff}f", {actor: shots}
                    yield "Ganyu when Pyro is present", {actor: ["if .element.t0.pyro > 0 { ganyu aim; }"]}
            if g["kind"] == "vaporize" and g["element"] == "pyro":
                hydro = [name for name in ("xingqiu", "yelan") if name in names]
                if not hydro:
                    continue
                active = " || ".join(f".{n}.status.{n}burst > 0" for n in hydro)
                def synced(window):
                    left = " || ".join(f".{n}.status.{n}burst > {window}" for n in hydro)
                    return [f"if {left} {{", *current[actor], "}"]
                if actor == "xiangling":
                    for choices in pyronado_setups(space, c):
                        yield "Pyronado " + "/".join(choices[n] for n in space.slots), {
                            n: slots[n][key] for n, key in choices.items()}
                yield f"{actor} during Hydro burst > 420f", {**waves, actor: synced(420)}
                if actor == "xiangling":
                    driver = "sucrose" if "sucrose" in names else actor
                    if driver == "sucrose":
                        # Compare Q before Guoba and stay on the Anemo driver
                        # while both bursts are active. Both statuses expire.
                        for remaining in (540, 780):
                            left = " || ".join(f".{n}.status.{n}burst > {remaining}" for n in hydro)
                            yield f"Hydro > {remaining}f, Q before Guoba, Sucrose during both bursts", {
                                **waves, actor: [
                                    f"if .xiangling.burst.ready && ({left}) {{ xiangling burst; }}",
                                    "if .xiangling.skill.ready { xiangling skill; }",
                                    f"while ({active}) && .status.xianglingburst > 0 {{ sucrose attack; }}"]}
                    for hits in (3, 5, 8):
                        weave = f"if ({active}) && .status.xianglingburst > 0 {{ {driver} attack:{hits}; }}"
                        yield f"{driver} N{hits} during Pyronado", {**waves, driver: [*current[driver], weave]}
                        if hits == 3:
                            changes = {**waves, actor: synced(180)}
                            changes[driver] = [*changes.get(driver, current[driver]), weave]
                            yield f"{driver} N3 with synchronized bursts", changes
                else:
                    # Trigger the coordinated Hydro attack before the main combo.
                    prep = f"if ({active}) && .element.t0.hydro == 0 {{ {actor} attack; }}"
                    yield f"{actor} trigger Hydro first", {**waves, actor: [prep, *current[actor]]}
                yield f"{actor} during Hydro burst > 180f", {**waves, actor: synced(180)}
            if g["kind"].startswith("swirl"):
                present = aura_condition(g, present=True)
                block = [f"if {present} {{", *current[actor], "}"]
                yield f"{actor} only with swirlable aura", {**waves, actor: block}
        for key, steps in orders():
            if waves:
                yield f"weave + {key}", {**waves, **steps}

    yield from interleave((setups(), timings(), orders(), actions()))


def bodies(space, c, goals, limit):
    """Deduplicate on the expanded, constellation-folded script used by the simulator."""
    policy = space.policies[c[-1]]

    def body(changes):
        lines = space.expand(policy, changes)
        return space.fold_constellations(c, "".join("  " + x + "\n" for x in lines))

    original = body({})
    variants = {}
    if limit:
        for name, changes in proposals(space, c, goals):
            candidate = body(changes)
            if candidate != original:
                variants.setdefault(candidate, name)
                if len(variants) >= limit:
                    break
    return original, variants


def assess(rows, minimum):
    """Require the simultaneous per-run pass rate in each combat length."""
    fraction = min(r["reactions"]["passFraction"] for r in rows)
    checks = [m for r in rows for m in r["reactions"]["checks"]]
    rates = [min((m["rate"] or 0) / m["goal"]["minimum"], 1) *
             (1 - m["tooFewRuns"] / r["iterations"]) for r in rows for m in r["reactions"]["checks"]]
    return dict(passes=all(passes(r["reactions"], minimum) for r in rows), worstPassFraction=fraction,
                weakestCoverage=min(rates), meanDps=sum(r["mean"] for r in rows)/len(rows),
                meanSE=math.sqrt(sum(r["sd"]**2/r["iterations"] for r in rows))/len(rows),
                rates=[m["rate"] for m in checks])


def priority(record):
    if record["passes"]:
        return (1, record["meanDps"])
    return (0, record["worstPassFraction"], record["weakestCoverage"], record["meanDps"])


def choose(ranked):
    """Prefer the more stable rotation when passing DPS estimates are within one SE."""
    best = max(ranked, key=lambda body: priority(ranked[body]))
    top = ranked[best]
    if not top["passes"]:
        return best
    tied = [body for body, row in ranked.items() if row["passes"] and
            top["meanDps"] - row["meanDps"] <= math.hypot(top["meanSE"], row["meanSE"])]
    return max(tied, key=lambda body: (ranked[body]["worstPassFraction"], ranked[body]["meanDps"]))


def review(task, c, label, n, stage="reaction-verify"):
    """Keep the DPS result and independently verify one alternative on the same build."""
    space, args = task.space, task.args
    original, variants = bodies(space, c, task.goals, args.reaction_trials)
    out = args.out / "reactions" / label
    out.mkdir(parents=True, exist_ok=True)

    def render(body, count, seconds, drops):
        config = space.render(c, count, seconds, drops)
        start = config.index("while 1 {\n") + len("while 1 {\n")
        require(config.startswith(original, start), "Reaction review and policy expansion differ")
        return config[:start] + body + config[start+len(original):]

    def record(body, phase, count, export=None):
        rows = []
        for seconds, drops in task.scenarios:
            cfg = render(body, count, seconds, drops)
            row = task.cache[phase + "-" + digest(cfg.encode())]
            rows.append(row)
            if export:
                (out / f"{export}-{seconds}.gcsim").write_bytes(cfg.encode())
        summary = assess(rows, args.reaction_pass)
        summary["change"] = variants.get(body, "original")
        if export:
            summary["scenarios"] = rows
            summary["scripts"] = [(out/f"{export}-{s}.gcsim").relative_to(args.out).as_posix()
                                  for s, _ in task.scenarios]
        return summary

    if original not in task.measure([original], stage, n, render):
        return dict(status="invalid-original")
    baseline = record(original, stage, n, "original")
    result = dict(rotation=space.axes[-1][c[-1]], original=baseline, minimumPassFraction=args.reaction_pass,
                  status="passed" if baseline["passes"] else "review", screened=[], invalid=[])
    if baseline["passes"] or not variants:
        return result
    scores = task.measure(variants, "reaction-screen", args.screen, render)
    result["invalid"] = [name for body, name in variants.items() if body not in scores]
    ranked = {body: record(body, "reaction-screen", args.screen) for body in scores}
    result["screened"] = list(ranked.values())
    if not ranked:
        return result
    # Recheck promising noisy estimates before committing the verification budget.
    finalists = sorted(ranked, key=lambda body: priority(ranked[body]), reverse=True)[:3]
    select = min(args.select, n // 3)
    if select > args.screen and len(finalists) > 1:
        selected = task.measure(finalists, "reaction-select", select, render)
        result["invalid"].extend(variants[body] for body in finalists if body not in selected)
        ranked = {body: record(body, "reaction-select", select) for body in selected}
        result["selection"] = list(ranked.values())
        if not ranked:
            return result
    best = choose(ranked)
    if best not in task.measure([best], "reaction-verify", n, render):
        result["invalid"].append(variants[best])
        return result
    alternative = record(best, "reaction-verify", n, "alternative")
    result["alternative"] = alternative
    if alternative["passes"]:
        result["status"] = "alternative-passed"
    return result


def print_review(review):
    print(f"Reaction check: {review['status']}")
    for key in ("original", "alternative"):
        if key not in review:
            continue
        record = review[key]
        print(f"{key}  {record['meanDps']:,.0f} DPS  {record['change']}")
        for row in record["scenarios"]:
            sc = row["reactions"]
            print(f"  {sc['seconds']}s  {sc['passFraction']:.1%} of runs met all goals")
            for m in sc["checks"]:
                goal = m["goal"]
                rate = "no applications" if m["rate"] is None else f"{m['rate']:.1%}"
                print(f"    {goal['actor']} {goal['kind']} {goal['element']} {goal['source']}  "
                      f"{rate}  ({m['successes']}/{m['applications']})")
