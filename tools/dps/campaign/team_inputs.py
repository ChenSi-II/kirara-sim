"""Build a starting policy for a roster without a hand-written rotation."""
import itertools
from pathlib import Path

from model import DATA, load, require


PROFILES = Path(__file__).parent / "profiles"
CURATED = {("zibai","linnea","columbina","illuga"): "zibai-456.json",
           ("zibai","linnea","columbina","xilonen"): "zibai-xilonen.json"}


def for_team(names):
    characters = load(DATA/"character.dm.json")["data"]
    require(len(names)==4 and len(set(names))==4 and all(n in characters for n in names),
            "--team requires four distinct character keys from the simulator catalog")
    # Preserve existing team-specific equipment libraries for these characters.
    members = {m["name"]:m for file in ("flins.json","zibai.json")
               for m in load(PROFILES/file)["team"]}
    slots = {"order":{"-".join(order):["@"+n for n in order] for order in itertools.permutations(names)}}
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
        e = f"if .{name}.skill.ready {{ {name} skill; }}"
        q = f"if .{name}.burst.ready {{ {name} burst; }}"
        slots[name] = {"EQ":[e,q],"QE":[q,e],"E":[e],"field":[e,q,f"{name} attack:4;"],
                       "extended":[q,e,f"{name} attack:4, attack:4;"]}
    profile = dict(team=[members[n] for n in names],active=names[0],caps=[48],drops=1)
    spec = dict(add={},caps=[48],slots=slots,layout=["@order"],
                anchors=[{},*[{n:"field"} for n in names]])
    return spec,profile
