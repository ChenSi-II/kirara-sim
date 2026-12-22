"""Build a starting policy for a roster without a hand-written rotation."""
import itertools
from pathlib import Path

from action_blocks import character_blocks
from model import DATA, load, require


PROFILES = Path(__file__).parent / "profiles"
CURATED = {("zibai","linnea","columbina","illuga"): "zibai-456.json",
           ("zibai","linnea","columbina","xilonen"): "zibai-xilonen.json"}


def base_profile(names, characters, flins):
    require(len(names)==4 and len(set(names))==4 and all(n in characters for n in names),
            "--team requires four distinct character keys from the simulator catalog")
    # Preserve existing team-specific equipment libraries for these characters.
    members = {m["name"]:m for profile in (flins, load(PROFILES / "zibai.json"))
               for m in profile["team"]}
    weapons = {"WEAPON_SWORD_ONE_HAND":"favoniussword","WEAPON_CLAYMORE":"favoniusgreatsword",
               "WEAPON_BOW":"favoniuswarbow","WEAPON_CATALYST":"favoniuscodex","WEAPON_POLE":"favoniuslance"}
    elements = dict(Electric="electro",Fire="pyro",Rock="geo",Ice="cryo",Water="hydro",Grass="dendro",Wind="anemo")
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
    return dict(team=[members[n] for n in names],active=names[0],caps=[48],drops=1)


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
    anchors = [with_driver(n, option) for row in itertools.zip_longest(*drivers.values())
               for n, option in zip(drivers, row) if option]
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
    anchors.extend(with_driver(n, "field") for n in names)
    for slot, choice in anchors[0].items():
        slots[slot] = {choice: slots[slot][choice], **slots[slot]}
    spec = dict(add={}, caps=[48], slots=slots, layout=["@order"], anchors=anchors,
                drivers=drivers)
    return spec, profile
