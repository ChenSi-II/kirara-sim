"""Build a starting policy for a roster without a hand-written rotation."""
import itertools
from pathlib import Path

from action_blocks import character_blocks
from model import DATA, load, require


PROFILES = Path(__file__).parent / "profiles"
DRIVER_STARTS = 6
CURATED = {("zibai","linnea","columbina","illuga"): "zibai-456.json",
           ("zibai","linnea","columbina","xilonen"): "zibai-xilonen.json"}


def stellar_gear(member, element, intrinsic):
    """Give Stellar hits ATK cups and crit splits that allow for set crit."""
    if element not in ("cryo%", "electro%", "anemo%"):
        return
    sets, sheets = member["sets"], member["artifacts"]
    sets.insert(0 if member["name"] == "valeriy" else len(sets), "heartofthefurnace")
    if element == "cryo%":
        sets.insert(0 if intrinsic else len(sets), "epochaladvent")
    if intrinsic and element == "cryo%":
        # Epochal Advent grants up to 40% crit on Cryo Stellar hits.
        for sands in ("atk%", "er"):
            for cr in (8, 12):
                sheets.append(dict(mains=[sands, "atk%", "cd"],
                                   rolls={"cr": cr, "cd": 24-cr, "atk%": 4, "er": 4}))
        sheets.sort(key=lambda s: s["mains"][1] != "atk%")
    elif member["name"] == "mitya":
        # Direct beacon damage scales with EM. Test the extra crit from
        # passive stacks and the set before choosing a circlet.
        member["weapons"][:0] = ["ningxuechenxin", "dawningfrost"]
        sets.insert(0, "disenchantmentindeepshadow")
        sheets[:0] = [dict(mains=["em", "em", hat],
                           rolls={"cr": cr, "cd": 24-cr, "em": 8})
                      for hat, cr in (("em", 15), ("em", 12), ("em", 18),
                                      ("cd", 15), ("cd", 18), ("cr", 7), ("cr", 10))]
        for em in (10, 12, 14, 16, 18):
            sheets.append(dict(mains=["em", "em", "cd"], rolls={"cr": 14, "cd": 18-em, "em": em}))
    elif member["name"] == "valeriy":
        sheets[:0] = [dict(mains=["atk%", "atk%", hat],
                           rolls={"cr": cr, "cd": 20-cr, "atk%": 12})
                      for hat, cr in (("atk%", 12), ("cr", 8))]
    elif not intrinsic:
        # Test burst supports with ER before evaluating weapon replacements.
        sheets.sort(key=lambda s: s["mains"][0] != "er")


def base_profile(names, characters, flins):
    require(len(names)==4 and len(set(names))==4 and all(n in characters for n in names),
            "--team requires four distinct character keys from the simulator catalog")
    # Preserve existing team-specific equipment libraries for these characters.
    members = {m["name"]:m for profile in (flins, load(PROFILES / "zibai.json"))
               for m in profile["team"]}
    weapons = {"WEAPON_SWORD_ONE_HAND":"favoniussword","WEAPON_CLAYMORE":"favoniusgreatsword",
               "WEAPON_BOW":"favoniuswarbow","WEAPON_CATALYST":"favoniuscodex","WEAPON_POLE":"favoniuslance"}
    elements = dict(Electric="electro",Fire="pyro",Rock="geo",Ice="cryo",Water="hydro",Grass="dendro",Wind="anemo")
    stellar = {n for n in names if characters[n].get("region") == "ASSOC_TYPE_SNEZHNAYA_STAR"}
    stellar.update({"danica", "mitya"} & set(names))
    for name in names:
        meta = characters[name]
        if name not in members:
            element = elements[meta["element"]]+"%"
            sets = ["emblemofseveredfate","noblesseoblige","gildeddreams","gladiatorsfinale"]
            element_sets = {"Wind":"viridescentvenerer","Grass":"deepwoodmemories","Rock":"archaicpetra"}
            if meta["element"] in element_sets:
                sets.append(element_sets[meta["element"]])
            sheets = [dict(mains=[stat,element,"cr"],rolls={"cr":8,"cd":16,stat:8})
                      for stat in ("atk%","hp%","def%")]
            sheets += [dict(mains=["er",element,"cd"],rolls={"cr":16,"cd":8,"er":8}),
                       dict(mains=["em","em","em"],rolls={"em":12,"er":12,"cr":8})]
            members[name] = dict(name=name,cons=[0] if meta["rarity"]=="QUALITY_ORANGE" else [6],
                                 weapons=[weapons[meta["weapon_class"]]],sets=sets,artifacts=sheets)
            if stellar:
                stellar_gear(members[name], element, name in stellar)
            if name == "odette" and "mitya" in names:
                members[name]["weapons"].insert(0, "newbough")
            if name == "diona" and "mitya" in names:
                members[name]["weapons"].insert(0, "breezebornerefrain")
                sheets.insert(0, dict(mains=["er", "cryo%", "cd"], rolls={"cr": 12, "cd": 5, "er": 15}))
            if element == "pyro%" and any(n in names for n in ("xingqiu", "yelan")):
                # Compare EM sands on the tuned team. The ER replacement keeps
                # eight recharge rolls, the ATK replacement uses damage rolls.
                members[name]["masterySands"] = {
                    "er": dict(mains=["em", element, "cd"], rolls={"cr": 16, "cd": 8, "er": 8}),
                    "atk%": dict(mains=["em", element, "cr"], rolls={"cr": 8, "cd": 16, "atk%": 4, "em": 4}),
                }
    return dict(team=[members[n] for n in names],active=names[0],caps=[48],drops=1)


def wave_setups(slots, support, drivers, weave, active):
    """Group support visits that can trigger the same off-field burst."""
    providers = {"xingqiu", "yelan"} & support.keys()
    # Shared variants only apply to simple visits. Never split a plunge,
    # a stance exit or a character-specific support sequence.
    simple = [n for n in support if support[n] == "EQ" and len(slots[n]["EQ"]) == 2]
    for n in simple:
        normal = slots[n][weave[n]][-1]
        # A short E-only visit can leave room for one hit before a legal swap,
        # even when the coordinated attack has expired.
        exit_hit = f"if .{n}.onfield && (({active}) || .{n}.swap.cd > 15) {{ {n} attack; }}"
        e, q = slots[n]["EQ"]
        slots[n]["QA-EA"] = [q, normal, e, exit_hit]
        slots[n]["EA-QA"] = [e, normal, q, exit_hit]
        if n not in providers:
            ready = f"(.{n}.skill.ready || .{n}.burst.ready)"
            entry = f"if {ready} && ({active}) {{ {n} attack; }}"
            slots[n]["A-QA-EA"] = [entry, *slots[n]["QA-EA"]]

    setups = {}
    for driver in drivers:
        # Put the enabler before the other supports regardless of roster order.
        if not providers - {driver}:
            continue
        others = sorted((n for n in support if n != driver), key=lambda n: n not in providers)
        if "bennett" in others and "xiangling" in others:
            # Pyronado snapshots Bennett's field bonus.
            others.remove("xiangling")
            others.append("xiangling")
        order = "-".join([*others, driver])
        early = f"{driver}-E-{order}"
        orders = [order, early] if early in slots["order"] else [order]
        end = {n: weave[n] for n in others}
        split = {n: "QA-EA" if n in simple else end[n] for n in others}
        # Leave the last skill before its burst so its particles can arrive.
        last = others[-1]
        if last in simple and last not in providers:
            split[last] = "EA-QA"
        variants = [end, split]
        # Try an entry normal on one visit at a time. Keep the provider's
        # original E-Q order as an alternative when energy is tight.
        for n in others:
            if "A-QA-EA" in slots[n]:
                variants.append({**split, **{p: end[p] for p in others if p in providers}, n: "A-QA-EA"})
                variants.append({**split, n: "A-QA-EA"})
        setups[driver] = [dict(plan, order=o) for plan in variants for o in orders]
    return setups


def beacon_orders(slots, support, names):
    """Let the core accumulate beacons across visits, with an optional second channel."""
    choices = dict(support)
    if "odette" in names:
        choices["odette"] = "EE"
    if "diona" in names:
        choices["diona"] = "hold-sync-Q"
    revisit = []
    if "valeriy" in names:
        revisit.extend(slots["valeriy"]["Q"])
    if "sucrose" in names:
        revisit.append("if .sucrose.skill.ready { sucrose attack, skill; }")
    if revisit:
        # A short pause before returning can change which beacons are
        # available during the next channel. Leave the default undelayed.
        slots["beacon-return"] = {"direct": []}
        for frames in range(15, 76, 15):
            slots["beacon-return"][f"pause-{frames}"] = [f"delay({frames});"]
        choices["beacon-return"] = "direct"
    starts = []
    others = [n for n in names if n != "mitya"]
    for order in itertools.permutations(others):
        key = "-".join((*order, "mitya"))
        for pos in (0, 1, 2):
            lines = list(slots["order"][key])
            lines[pos:pos] = slots["mitya"]["hold"]
            early = f"core{pos}-{key}"
            slots["order"][early] = lines
            if order == tuple(others):
                starts.append(dict(choices, mitya="ZQ-5Z", order=early))
            if not revisit:
                continue
            for repeat in (False, True) if "valeriy" in names else (False,):
                after = list(revisit)
                if repeat:
                    after[1:1] = slots["valeriy"]["EZ"]
                split = ("refresh-" if repeat else "split-") + early
                slots["order"][split] = [*lines, *after, "@beacon-return", "mitya charge;"]
                if order == tuple(others):
                    starts.append(dict(choices, mitya="ZQ-1Z", order=split))
    return starts


def for_team(names):
    """Start with a plausible driver and keep other drivers and support orders searchable."""
    characters = load(DATA / "character.dm.json")["data"]
    flins = load(PROFILES / "flins.json")
    profile = base_profile(names, characters, flins)
    slots = {"order": {"-".join(order): ["@" + n for n in order] for order in itertools.permutations(names)}}
    support, drivers = {}, {}
    for member in profile["team"]:
        name = member["name"]
        slots[name], support[name], choices = character_blocks(
            name, characters[name]["weapon_class"], flins["blocks"]["field"])
        if choices:
            drivers[name] = choices
        # Preserve the other starting sheets. A beam rotation needs a viable HP build.
        if name == "neuvillette":
            member["sets"].insert(0, "marechausseehunter")
            member["artifacts"].sort(key=lambda sheet: sheet["mains"][0] != "hp%")

    def with_driver(name, option):
        order = [n for n in names if n != name] + [name]
        return {**support, name: option, "order": "-".join(order)}

    # Try each driver before allocating more starts to any one member.
    # Long families of normal strings are searchable without crowding out
    # support orders and alternative drivers in the initial investment pass.
    starts = [v[::(len(v)+DRIVER_STARTS-1)//DRIVER_STARTS] for v in drivers.values()]
    anchors = [with_driver(n, option) for row in itertools.zip_longest(*starts)
               for n, option in zip(drivers, row) if option]
    if "mitya" in drivers and "hold" in slots["mitya"]:
        starts = beacon_orders(slots, support, names)
        if names[0] == "mitya":
            anchors[:0] = starts
        else:
            anchors.extend(starts)
    for name in ("neuvillette", "arlecchino", "raidenshogun"):
        if name in drivers:
            # Droplets, a mark or Raiden's burst buff can be set up before the
            # other three characters act. Keep their order independently tunable.
            start = with_driver(name, drivers[name][0])
            for others in itertools.permutations(n for n in names if n != name):
                order = "-".join((*others, name))
                slots["order"][f"{name}-E-{order}"] = [*slots[name]["E"], *slots["order"][order]]
            anchors.append({**start, "order": f"{name}-E-{start['order']}"})
    if set(names) == {m["name"] for m in flins["team"]}:
        # Reuse the tested two-cycle timing, including the second Sucrose visit.
        # Keep the field segment variable so that C1+ can also try a third burst.
        for key, blocks in flins["rotations"].items():
            slots["order"][key] = [line for b in blocks for line in
                                   (["@flins"] if b == "field" else flins["blocks"][b])]
        anchors = [{**support, "order": key, "flins": option}
                   for key in flins["rotations"] for option in drivers["flins"]] + anchors

    # Try a no-driver pass and a normal-attack driver for each member, even when
    # nobody has a hand-written combo. Explicit choices keep old seed names valid.
    quickswap = {**support, "order": "-".join(names)}
    anchors.append(quickswap)
    # Xingqiu and Yelan trigger waves on normal attacks. Test one normal at
    # the end of each support visit only if a burst is live. A skipped visit
    # must not cause a swap just to weave a normal.
    waves = [f".{n}.status.{n}burst > 0" for n in ("xingqiu", "yelan") if n in names]
    setups = {}
    if waves:
        weave = {}
        for n, choice in support.items():
            weave[n] = f"{choice}-wave"
            slots[n][weave[n]] = [*slots[n][choice],
                                  f"if .{n}.onfield && ({' || '.join(waves)}) {{ {n} attack; }}"]
        for n, choices in drivers.items():
            anchors.append({**with_driver(n, choices[0]), **weave, n: choices[0]})
        if not drivers:
            anchors.append({**quickswap, **weave})
        setups = wave_setups(slots, support, drivers, weave, " || ".join(waves))
    anchors.extend(with_driver(n, "field") for n in names)
    for slot, choice in anchors[0].items():
        slots[slot] = {choice: slots[slot][choice], **slots[slot]}
    spec = dict(add={}, caps=[48], slots=slots, layout=["@order"], anchors=anchors,
                drivers=drivers)
    # Keep alternative short visits separate from field or charge combos.
    # A support can skip Q on a recast, or catch particles after Q.
    timed = [n for n, choices in drivers.items() if len(choices) > DRIVER_STARTS]
    if timed:
        spec["timingDrivers"] = timed
        spec["shortVisits"] = {}
        for n in names:
            alternatives = [v for v in slots[n] if v in ("EE", "EZ-Q", "Q-EZ", "hold-sync-Q") or v.startswith("EQ-N")]
            spec["shortVisits"][n] = list(dict.fromkeys([support[n], *alternatives]))
    if setups:
        spec["supportSetups"] = setups
    return spec, profile
