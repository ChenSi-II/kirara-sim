"""Public lineup hypotheses and the fixed-budget equipment space for the dashboard."""
import itertools
import json
import subprocess
from pathlib import Path

from live.roster import BY_KEY, ROLES
from model import DATA, ROOT, load, require
from policy_search import PolicySpace

BOARD = ROOT / "cmd/dpsbench"

# One driver, a core and interchangeable teammates. Each row competes separately
# so a high-scoring archetype cannot displace all of the accessible variants.
FAMILIES = (
    "raidenshogun bennett xiangling xingqiu/yelan/chevreuse",
    "raidenshogun kujousara bennett kaedeharakazuha/chevreuse",
    "tartaglia bennett xiangling kaedeharakazuha/sucrose",
    "sucrose xingqiu bennett xiangling/fischl",
    "hutao xingqiu/yelan furina jean/xianyun",
    "hutao xingqiu zhongli yelan/albedo/fischl",
    "yoimiya zhongli xingqiu/yelan yunjin/bennett",
    "arlecchino bennett xingqiu/yelan zhongli/kaedeharakazuha",
    "arlecchino bennett chevreuse fischl/beidou",
    "lyney bennett xiangling zhongli/kaedeharakazuha",
    "gaming bennett furina/xingqiu xianyun/sucrose",
    "neuvillette furina kaedeharakazuha/xilonen baizhu/zhongli/jean",
    "neuvillette fischl kaedeharakazuha/sucrose layla/zhongli",
    "kamisatoayato bennett xiangling sucrose/kaedeharakazuha",
    "kamisatoayaka shenhe/rosaria kaedeharakazuha/venti sangonomiyakokomi/mona",
    "skirk escoffier furina shenhe/yelan",
    "wriothesley bennett xiangling shenhe/zhongli",
    "wanderer faruzan bennett zhongli/layla/thoma",
    "tighnari nahida fischl/yaemiko zhongli/kukishinobu",
    "alhaitham nahida kukishinobu xingqiu/yelan/furina",
    "alhaitham nahida fischl/yaemiko zhongli/baizhu",
    "nahida xingqiu kukishinobu yelan/fischl/beidou",
    "sangonomiyakokomi nilou nahida collei/yaoyao",
    "cyno nahida xingqiu/furina baizhu/zhongli",
    "clorinde fischl nahida/kirara kaedeharakazuha/sucrose",
    "keqing fischl kirara/yaoyao kaedeharakazuha/sucrose",
    "navia bennett xiangling/furina zhongli/xilonen",
    "noelle furina gorou/yelan albedo/chiori",
    "aratakiitto gorou zhongli albedo/chiori",
    "kinich bennett emilie/xiangling dehya/thoma",
    "mualani xilonen xiangling/dehya sucrose/nahida",
    "mavuika xilonen bennett citlali/furina/kaedeharakazuha",
    "varesa fischl chevreuse xiangling/mavuika",
    "chasca bennett furina ororon/citlali",
    "flins ineffa aino/columbina sucrose/jahoda",
    "zibai linnea columbina illuga/xilonen",
    "nefer lauma aino/columbina nahida/kukishinobu",
)
# Use the release-ready hypotheses from the live experiment without its preview
# assumptions, hand-written rotations, equipment budgets or stored winners.
LIVE = ("lotus kiln kindling torch", "ink budget", "yaksha updraft summit peak",
        "quicken tempest", "whiteheron", "prism spell fable")

WEAPONS = {
    "WEAPON_CATALYST": "favoniuscodex sacrificialfragments prototypeamber thewidsith",
    "WEAPON_BOW": "favoniuswarbow sacrificialbow thestringless rust",
    "WEAPON_POLE": "favoniuslance thecatch dragonsbane",
    "WEAPON_CLAYMORE": "favoniusgreatsword sacrificialgreatsword rainslasher",
    "WEAPON_SWORD_ONE_HAND": "favoniussword sacrificialsword ironsting",
}

# Fishing and event weapons have a single copy per roster. Other four-star
# weapons can have separate copies even at the same refinement.
UNIQUE = frozenset("""
    thecatch fleuvecendreferryman cinnabarspindle calamityofeshu oathsworneye
    festeringdesire toukaboushigure dodocotales flameforgedinsight
""".split())
ALTERNATIVES = {"nilou": ("tenacityofthemillelith", "vourukashasglow"),
                "gorou": ("huskofopulentdreams",)}


def legal_weapons(gear):
    return all(gear.count(w) == 1 for w in UNIQUE.intersection(gear))


def lineups():
    manual = load(BOARD / "manual.json")
    seen = {frozenset(k.lower() for k in p["keys"]) for p in manual}
    groups = [itertools.product(*(s.split("/") for s in row.split())) for row in FAMILIES]
    groups.extend([BY_KEY[key].names for key in row.split()] for row in LIVE)
    result = []
    for group in groups:
        rosters = []
        for names in group:
            key = frozenset(names)
            require(len(names) == len(key) == 4, "Invalid dashboard lineup")
            if key not in seen:
                rosters.append(names)
                seen.add(key)
        if rosters:
            result.append(rosters)
    return result


def defaults(groups):
    names = sorted({n for group in groups for team in group for n in team})
    script = Path(__file__).resolve().parents[1] / "scripts/board-defaults.cjs"
    data = json.loads(subprocess.check_output(["node", str(script), *names], stdin=subprocess.DEVNULL))
    chars, weapons, sets = (load(DATA / f"{k}.dm.json")["data"] for k in ("character", "weapon", "artifact"))
    for name in names:
        row = data[name]
        kind = chars[name]["weapon_class"]
        role = ROLES.get(name)
        pool = (row["weapon"], *(role.weapons if role else ()), *WEAPONS[kind].split())
        row["weapons"] = [w for w in dict.fromkeys(pool)
                          if weapons[w]["weapon_class"] == kind and weapons[w]["rarity"] in (3, 4)]
        require(row["weapons"][0] == row["weapon"], "Unsupported default weapon")
        pool = (row["set"], *(role.sets if role else ALTERNATIVES.get(name, ())),
                "emblemofseveredfate", "noblesseoblige")
        # A four-star-only set cannot carry the five-star default main stats.
        row["sets"] = [s for s in dict.fromkeys(pool) if sets[s]["id"] >= 14001]
        require(row["sets"], "Missing four-piece option")
    return data


class BoardSpace(PolicySpace):
    """Use campaign policies and joint_neighbors with Ysin's fixed 180-point stat sheets."""

    def __init__(self, names, defaults):
        super().__init__(None, team=names)
        self.names = names
        self.rows = [defaults[n] for n in names]
        for i, row in enumerate(self.rows):
            pos = i * 4
            axes = [[row["cons"]], row["weapons"], row["sets"], [row["stats"]]]
            self.axes[pos:pos+4] = axes
            self.prices[pos:pos+4] = [[0] * len(a) for a in axes]

    def redistribute(self, candidate, step):
        # The editor's aggregate defaults are not the campaign's discrete roll template.
        return ()

    def rotation(self, candidate):
        return "\n".join([*self.expand(self.policies[candidate[-1]]), "wait(1);"])

    def gear(self, candidate, offset):
        return [self.axes[p][candidate[p]] for p in range(offset, 16, 4)]

    def render(self, candidate, iterations, duration, drops, c0=False):
        target = "target lvl=100 resist=0.1"
        if drops:
            target += " particle_threshold=250000 particle_drop_count=1"
        lines = [f"options duration={duration} swap_delay=12 hitlag=true;", target + ";"]
        for name, row, weapon, aset in zip(self.names, self.rows, self.gear(candidate, 1), self.gear(candidate, 2)):
            level, wl = row["level"], row["weaponLevel"]
            talents = ",".join(map(str, row["talents"]))
            cons = 0 if c0 else row["cons"]
            stats = " ".join(f"{k}={v:.6f}" for k, v in sorted(row["stats"].items()))
            lines.extend([f"{name} char lvl={level}/{level} cons={cons} talent={talents};",
                          f'{name} add weapon="{weapon}" refine=5 lvl={wl}/{wl};',
                          f'{name} add set="{aset}" count=4;',
                          f"{name} add stats {stats};"])
        lines.extend([f"active {self.names[0]};", "while 1 {", self.rotation(candidate), "}"])
        return "\n".join(lines)
