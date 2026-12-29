"""Build legal, state-aware action blocks for the local automatic team search."""

from functools import lru_cache

if __package__:
    from .model import ROOT, load, require
else:
    from model import ROOT, load, require


@lru_cache(maxsize=1)
def action_tables():
    docs = ROOT / "ui/packages/docs/src/components"
    return tuple(load(docs / kind / "character.dm.json") for kind in ("Actions", "Params", "Fields"))


# Only player inputs with known meanings. The parameter table also contains hit counts,
# particle generation, collision and other assumptions that must never be optimized.
HOLD_SKILLS = set("""
    aetheranemo aetherhydro aetherpyro alyosha beidou bennett candace charlotte chevreuse
    diona eula illuga jean kirara lanyan lisa lumineanemo luminehydro luminepyro
    lynette mika mona nahida navia razor shenhe shikanoinheizou sigewinne skirk
    venti yunjin zhongli
""".split())


def character_blocks(name, weapon, flins_field):
    actions, params, fields = action_tables()
    legal = {a["ability"]: a.get("note", "") for a in actions.get(name, []) if not a["invalid"]}
    arguments = {(p["ability"], p["param"]) for p in params.get(name, [])}
    queries = {f["field"] for f in fields.get(name, [])}
    require({"attack", "skill", "burst"} <= legal.keys(), f"Missing basic action data for {name}")

    def cast(sequence, condition=None):
        # A conditional guards the entire combo, so a skipped E never leaves a stray plunge.
        for token in sequence.split(", "):
            action, _, param = token.partition("[")
            action = action.partition(":")[0]
            if action not in legal or (param and (action, param.partition("=")[0]) not in arguments):
                return None
        line = f"{name} {sequence};"
        return f"if {condition} {{ {line} }}" if condition else line

    def skill(sequence="skill"):
        guard = f".{name}.skill.ready"
        if name == "kinich":
            # E is reported ready throughout Nightsoul, but the cannon needs all 20 points.
            guard += " && .kinich.nightsoul.state == 0"
        return cast(sequence, guard)

    e = skill("skill, skill" if name == "jahoda" else "skill")
    q = cast("burst", f".{name}.burst.ready")
    options = {"EQ": [e, q], "QE": [q, e], "E": [e],
               "field": [e, q, cast("attack:4")], "extended": [q, e, cast("attack:4, attack:4")]}
    support, drivers = "EQ", []

    def add(label, *lines, role=None):
        nonlocal support
        if not all(lines):
            return
        options[label] = list(lines)
        if role == "support":
            support = label
        elif role == "driver":
            drivers.append(label)

    def during(condition, sequence, ready=None, finisher=None):
        # Every path advances the simulation while a time-limited stance is active.
        action = cast(sequence)
        if ready:
            finish = cast(finisher)
            if not finish or not action:
                return None
            action = f"if {ready} {{ {finish} }} else {{ {action} }}"
        return f"while {condition} {{ {action} }}" if action else None

    def from_constellation(level, lines):
        # PolicySpace folds these guards before comparing rendered configurations.
        return [f"if .{name}.cons > {level - 1} {{ {line} }}" if line else None for line in lines]

    if name in HOLD_SKILLS:
        hold = skill("skill[hold=1]")
        add("hold-Q", hold, q, role="support" if name in ("diona", "zhongli", "chevreuse") else None)
        add("hold", hold)
        if name == "diona":
            # A missed Q costs the entire field. Wait at most two seconds
            # for the cooldown, then check actual energy before casting.
            add("hold-sync-Q", hold, "if .diona.burst.cd > 0 && .diona.burst.cd <= 120 { wait(.diona.burst.cd); }", q)
    if name == "kaedeharakazuha":
        add("E-plunge", skill("skill, high_plunge"), q, role="support")
        add("hold-plunge", skill("skill[hold=1], high_plunge"), q)
    elif name == "xianyun":
        add("E-plunge", skill("skill, high_plunge"), q, role="support")
        add("EEE-plunge", skill("skill:3, high_plunge"), q)
    elif name == "chiori":
        add("hold-plunge", skill("skill[hold=1], low_plunge"), q)
        add("EE", skill("skill, skill"), role="support")
    elif name == "durin":
        add("white", skill("skill, skill"), q, role="support")
        add("black", skill("skill, attack"), q)
    elif name == "odette":
        add("duet", skill("skill, skill"), q, role="support")
        add("late-duet", e, q, e)
        add("EE", skill("skill, skill"))
    elif name == "valeriy":
        # E always supplies enough Potential for the immediate mortar.
        ez = skill("skill, charge")
        add("EZ", ez, role="support")
        add("EZ-Q", ez, q)
        add("Q-EZ", q, ez)
        add("Q", q)
    elif name == "alyosha":
        # A quick EQ can leave before the tap particles arrive. Keep the
        # normals in the same guard so a missed burst doesn't extend the visit.
        for count in range(1, 4):
            add(f"EQ-N{count}", e, cast(f"burst, attack:{count}", ".alyosha.burst.ready"))
    elif name == "sayu":
        add("roll", skill("skill[short_hold=1]"), q)
    elif name == "furina" and ".furina.c6-count" in queries:
        center = during(".furina.status.center-of-attention > 0 && .furina.c6-count < 6", "attack")
        add("center", q, e, *from_constellation(6, [center]))
    elif name == "xilonen":
        add("E-N2", skill("skill, attack:2"), role="support")
        add("Q-E-N2", q, skill("skill, attack:2"))
    elif name == "linnea":
        add("five", skill("skill[taps=5]"))
    elif name == "lauma":
        add("dew", cast("skill[hold=1]", ".dew > 0 && .lauma.skill.ready"), e, q)
    elif name == "sucrose":
        support = "E"
        add("swirl-N1", e, cast("attack"))
    elif name == "iansan":
        add("swift", skill("skill, attack"), q, role="support")
    elif name == "yaemiko":
        add("turrets", *([e] * 3), q, *([e] * 3), role="support")
    elif name == "fischl" and ".fischl.oz" in queries:
        add("refresh-oz", e, cast("burst", ".fischl.oz == 0 && .fischl.burst.ready"), role="support")
    elif name == "nilou":
        add("aura", skill("skill:4"), q, role="support")
        add("sword", skill("skill, attack:3"), q, cast("attack:6"))
    elif name == "kachina":
        add("mount", q, skill("skill[mount=1], attack:4"))

    # Charge, aim and plunge require different input sequences even for similar weapons.
    # Only include a state-specific option when the relevant character field exists.
    if name == "neuvillette" and ".neuvillette.droplets" in queries:
        beam = cast("charge", ".neuvillette.droplets >= 3")
        add("EQ-charge", e, q, beam, role="driver")
        add("QE-charge", q, e, beam, beam, role="driver")
        add("E-charge-Q", e, beam, q, beam, role="driver")
    elif name == "flins":
        add("spearstorm", *flins_field, role="driver")
        add("spearstorm-C1", *flins_field, *from_constellation(1, flins_field[2:]), role="driver")
    elif name == "zibai" and ".zibai.radiance" in queries:
        stride = cast("skill", ".zibai.radiance >= 70")
        add("strides", e, stride, q, *([cast("attack:4"), stride] * 4), role="driver")
        add("fast-strides", e, q, stride, *([cast("attack:3"), stride] * 4), role="driver")
        add("radiance", e, q, during(".zibai.status.zibai-skill > 0", "attack",
                                    ".zibai.radiance >= 70", "skill"), role="driver")
    elif name == "sandrone":
        # E repairs the decoder before each beam sequence. Default length follows C1.
        repair = cast("skill, charge")
        add("rays", repair, repair, q, repair, role="driver")
        add("short-rays", repair, q, repair, role="driver")
    elif name == "hutao":
        for hits in (2, 1):
            for cancel in ("jump", "dash"):
                # Leave enough stamina for the next charged attack at C0.
                combo = cast(f"attack:{hits}, charge, {cancel}")
                if cancel == "dash" and combo:
                    jump = cast(f"attack:{hits}, charge, jump")
                    combo = jump and f"if .hutao.cons > 0 || .stam >= 210 {{ {combo} }} else {{ {jump} }}"
                add(f"N{hits}C-{cancel}", "if .hutao.skill.ready {", cast("skill"), *([combo] * 7), "}", q,
                    role="driver")
    elif name == "xiao":
        plunge = ", ".join(["jump, high_plunge"] * 9)
        add("plunges", e, e, cast("burst, " + plunge, ".xiao.burst.ready"), role="driver")
        # A fixed count ignores attack speed, hitlag and the remaining infusion.
        # Only start the next jump with enough burst time for the landing.
        add("plunge-window", e, e, q, during(".xiao.status.xiaoburst > 60", "jump, high_plunge"),
            role="driver")
    elif name == "gaming":
        plunge = skill("skill, high_plunge")
        add("pounce", q, plunge, *([cast("attack:3"), plunge] * 4), role="driver")
    elif name == "varesa":
        dive = skill("skill, charge, high_plunge")
        add("dive", dive, q, dive, q, role="driver")
    elif name == "alhaitham":
        add("mirrors", q, cast("attack:4"), skill("skill[hold=1], low_plunge"),
            cast("attack:3, charge, attack:4"), role="driver")
    elif name == "tartaglia":
        melee = ", ".join(["attack:2, charge"] * 5)
        add("melee", q, cast("skill, " + melee, ".tartaglia.skill.ready && .tartaglia.status.tartagliamelee == 0"),
            role="driver")
    elif name == "kinich":
        add("cannon", q, e, during(".kinich.nightsoul.state > 0", "attack",
                                   ".kinich.nightsoul.points >= 20", "skill"), role="driver")
    elif name == "mualani" and ".mualani.momentum" in queries:
        add("surf", e, during(".mualani.nightsoul.state > 0", "walk",
                              ".mualani.momentum >= 3", "attack"), q, role="driver")
    elif name == "clorinde":
        add("lunge", q, skill("skill, " + ", ".join(["attack:3, skill"] * 5)), role="driver")
    elif name == "dehya":
        add("fists", e, e, q, during(".dehya.status.dehya-burst > 0 || .dehya.status.dehya-burst-kick > 0",
                                    "attack"), role="driver")
    elif name == "freminet":
        add("pressure", e, q, *([cast("attack:2"), e] * 5), role="driver")
        add("shatter", q, skill("skill, skill"), cast("attack:3"), skill("skill, skill"))
    elif name in ("noelle", "kaveh"):
        add("sweep", e, cast("burst, attack:3, dash, attack:3, dash, attack:3, dash, attack:3",
                             f".{name}.burst.ready"), role="driver")
        if name == "noelle":
            add("spin", e, cast("burst, charge:8, charge[final=1]", ".noelle.burst.ready"), role="driver")
    elif name in ("raidenshogun", "cyno"):
        combo = "attack:3, charge" if name == "raidenshogun" else "attack:4, skill"
        add("burst-combo", e, cast("burst, " + ", ".join([combo] * 3), f".{name}.burst.ready"),
            role="driver")
        if name == "raidenshogun":
            stance = ".raidenshogun.status.raidenburst"
            finish = during(f"{stance} > 0", "attack")
            add("burst-window", e, q, finish, role="driver")
            # Give incoming particles a chance to land before giving up this visit.
            # Recheck after each normal, even if the burst never becomes affordable.
            receive = cast("attack", ".raidenshogun.onfield && .raidenshogun.burst.cd < 90 "
                           "&& .raidenshogun.burst.ready == 0")
            # Leave room for N4 and its dash. Finish with singles on low stamina
            # or a short remaining infusion instead of starting another full string.
            dash = during(f"{stance} > 113 && .raidenshogun.dash.ready", "attack:4, dash")
            before_swap = cast("attack", ".raidenshogun.onfield && .raidenshogun.swap.cd > 15")
            add("burst-N4D", e, *([receive] * 4), q, dash, finish, before_swap, role="driver")
    elif name == "kamisatoayaka":
        add("infuse", cast("dash"), e, q, cast("attack:2, charge, attack:2, charge"), role="driver")
    elif name == "arlecchino":
        add("harvest", e, cast("charge, attack:5, dash, attack:5"), role="driver")
        # Build both short and long strings from complete attack groups.
        # No unbounded loop if attacks miss and Bond of Life never decreases.
        for hits in (3, 5):
            combo = cast(f"attack:{hits}", ".arlecchino.bolratio >= 0.3")
            add(f"harvest-N{hits}", e, cast("charge, attack:" + str(hits)), *([combo] * 2),
                role="driver")
    elif name == "mavuika":
        add("bike", skill("skill[hold=1]"), q, cast("charge"), role="driver")
    elif name == "navia":
        add("cannon", q, e, cast("attack:4"), e, cast("attack:4"), role="driver")
    elif name == "mitya":
        # Each charge channels the current supply, not one beacon per input.
        # A hold cast is not a stance toggle even when the tap is ready.
        hold = cast("skill[hold=1]", ".mitya.skill.cd == 0")
        add("hold", cast("skill[hold=1]"))
        for n in (5, 1, 3, 4, 6, 2):
            add(f"ZQ-{n}Z", hold, cast("charge"), q, cast(f"charge:{n}"), role="driver")
        # Releasing before the last beacon keeps the field through the
        # burst. These are hold lengths in frames, not forced hit counts.
        for duration in (80, 100, 120):
            short = cast(f"charge[duration={duration}]")
            add(f"Z{duration}QZ", hold, short, q, cast("charge"), role="driver")
            add(f"Z{duration}QZ-exit", hold, short, q, cast("charge, dash, attack"), role="driver")
            add(f"ZQZ{duration}", hold, cast("charge"), q, short, role="driver")
        add("ZQZ-exit", hold, cast("charge"), q, cast("charge, dash, attack"), role="driver")
        add("charged", hold, q, cast("attack:2, charge, attack:2, charge, attack:2, charge"), role="driver")
    elif name == "nefer":
        add("charged", e, q, cast("attack:2, charge, attack:2, charge, attack:2, charge"), role="driver")
    elif name in ("danica", "varka", "vesna", "lohen", "valeriy", "diluc"):
        add("recast", e, q, *([cast("attack:3"), e] * 3), role="driver")
    elif name == "anastasya":
        add("glory", skill("skill[hold=1]"), q, cast("attack:10"), e, e, e, role="driver")
        # Normal inputs shorten the seal. Explore how much of the string
        # to play before, between and after the three releases independently.
        # Wait for the real held E instead of substituting the tap stance.
        start = cast("skill[hold=1]")
        receive = cast("attack", ".anastasya.burst.ready == 0 && .anastasya.burst.cd < 90")
        # Cap the total string as well as the individual segments to avoid
        # delaying the final release beyond the burst window.
        for opening in range(7, 11):
            for gap in range(5):
                for tail in range(8):
                    if not 10 <= opening + 2 * gap + tail <= 18:
                        continue
                    release = ["skill"] + ([f"attack:{gap}"] if gap else [])
                    chain = cast(", ".join(release * 2 + ["skill"]), ".anastasya.skill.ready")
                    combo = ["if .anastasya.burst.ready {", cast(f"burst, attack:{opening}"),
                             chain, "} else {", cast("attack:5"), "}"]
                    if tail:
                        combo.append(cast(f"attack:{tail}"))
                    add(f"glory-{opening}-{gap}-{tail}", start, receive, receive, *combo, role="driver")
    elif name == "wanderer" and ".wanderer.skydweller-points" in queries:
        add("infused", e, during(".wanderer.skydweller-points > 12", "attack"), q, role="driver")
        add("charge", e, during(".wanderer.skydweller-points > 12", "charge"), q, role="driver")
    elif name == "skirk":
        add("infused", e, q, cast("attack:5, dash, attack:5, dash, attack:5"), role="driver")
    elif name in ("kamisatoayato", "yoimiya", "ifa"):
        add("infused", q, skill("skill, attack:12"), role="driver")
    elif name == "sethos":
        add("aimed", e, cast("aim:3", ".sethos.status.sethos-burst == 0"), role="driver")
        add("burst-shots", e, cast("burst, attack:9", ".sethos.burst.ready"), role="driver")
    elif name in ("ganyu", "lyney", "tighnari", "chasca"):
        add("aimed", e, cast("aim:3"), q, role="driver")
        add("aimed-QE", q, e, cast("aim:4"), role="driver")
    elif name in ("yanfei", "klee", "wriothesley", "ningguang", "keqing"):
        add("N2C", e, q, cast("attack:2, charge, attack:2, charge, attack:2, charge"), role="driver")
    elif name == "aratakiitto":
        add("kesagiri", q, e, cast("attack:4, charge, attack:4, charge"), role="driver")
    elif legal.get("aim") == "":
        add("aim", e, cast("aim"), q)

    # Never assume a listed plunge is freely available, or that charge can follow E.
    if (legal.get("charge") == "Need to use attack right before charge." and
            name not in ("clorinde", "durin", "iansan", "nilou")) or (
            legal.get("charge") == "" and weapon == "WEAPON_CATALYST" and name not in
            ("neuvillette", "varesa", "lauma", "mualani")):
        add("N1C", e, q, cast("attack, charge"))
    # These stances block swaps. Recast E before leaving, including for legacy options.
    if name in ("wanderer", "chasca", "ifa"):
        state = ".wanderer.skydweller-points" if name == "wanderer" else f".{name}.nightsoul.state"
        for lines in options.values():
            lines.append(cast("skill", f"{state} > 0"))
    return options, support, drivers
