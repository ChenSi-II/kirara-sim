"""Legal GCSL builds, limited-copy accounting and the discrete search space."""
import itertools
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "ui/packages/ui/src/data"
ROLL = {"hp": 253.94, "atk": 16.535, "def": 19.675, "cr": .03305, "cd": .0661,
        "hp%": .04959, "atk%": .04959, "def%": .06199, "er": .05508, "em": 19.8135}
MAIN = {"hp%": .466, "atk%": .466, "def%": .583, "em": 186.5, "er": .518,
        "cr": .311, "cd": .622, "heal": .359, "phys%": .583}
ELEMENTS = {"pyro%", "hydro%", "electro%", "geo%", "anemo%", "cryo%", "dendro%"}
MAIN.update(dict.fromkeys(ELEMENTS, .466))
COMMON = {"hp%", "atk%", "def%", "em"}
SLOTS = ("flower", "plume", "sands", "goblet", "circlet")
STANDARD_WEAPONS = set("aquilafavonia skywardblade wolfsgravestone skywardpride "
                       "primordialjadewingedspear skywardspine lostprayertothesacredwinds "
                       "skywardatlas amosbow skywardharp".split())
STANDARD_CHARACTERS = set("diluc jean keqing mona qiqi tighnari dehya yumemizukimizuki".split())


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def require(test, message):
    if not test:
        raise ValueError(message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


class InfeasibleArtifact(ValueError):
    pass


def witness(mains, rolls):
    """Find five four-line +20 pieces. Only the requested rolls enter GCSL."""
    require(all(k in ROLL and integer(v, 0, 32) for k, v in rolls.items())
            and sum(rolls.values()) <= 32 and rolls.get("cr", 0) + rolls.get("cd", 0) <= 24,
            f"Illegal roll budget: {rolls}")
    return allocate_pieces(mains, rolls)


def allocate_pieces(mains, rolls):
    """Check physical constraints only. Callers supply their own roll-budget rules."""
    require(len(mains) == 3 and all(s in allowed for s, allowed in zip(mains, (
        COMMON | {"er"}, COMMON | ELEMENTS | {"phys%"}, COMMON | {"cr", "cd", "heal"}))),
        f"Illegal sands/goblet/circlet: {mains}")
    require(all(k in ROLL and integer(v, 0, 30) for k, v in rolls.items()),
            f"Invalid substat counts: {rolls}")
    useful = tuple(rolls)
    slots = ["hp", "atk", *mains]
    # Enumerate only useful lines present (at most four); fill each piece with real off-stats.
    @lru_cache(None)
    def solve(slot, remaining):
        if slot == 5:
            return () if not any(remaining) else None
        future = slots[slot + 1:]
        upper = [min(r, 0 if stat == slots[slot] else 6) for stat, r in zip(useful, remaining)]
        lower = [max(0, r - 6 * sum(main != stat for main in future))
                 for stat, r in zip(useful, remaining)]
        if any(lo > hi for lo, hi in zip(lower, upper)) or sum(remaining) > 9 * (5 - slot):
            return None
        filler = [s for s in ROLL if s != slots[slot] and s not in useful]
        available = [i for i, limit in enumerate(upper) if limit]
        for count in range(min(4, len(available)), -1, -1):
            missing = 4 - count
            if len(filler) < missing:
                continue
            for indices in itertools.combinations(available, count):
                if any(lo and i not in indices for i, lo in enumerate(lower)):
                    continue
                sizes = [range(upper[i], max(1, lower[i]) - 1, -1) for i in indices]
                for counts in itertools.product(*sizes):
                    extra = 9 - sum(counts)
                    if not missing <= extra <= 6 * missing:
                        continue
                    rest = list(remaining)
                    lines = {}
                    for i, n in zip(indices, counts):
                        rest[i] -= n
                        lines[useful[i]] = n
                    tail = solve(slot + 1, tuple(rest))
                    if tail is None:
                        continue
                    for j, stat in enumerate(filler[:missing]):
                        n = min(6, extra - (missing - j - 1))
                        lines[stat] = n
                        extra -= n
                    return (lines,) + tail
        return None

    pieces = solve(0, tuple(rolls.values()))
    if pieces is None:
        raise InfeasibleArtifact(f"No five-piece allocation for {mains}, {rolls}")
    return [dict(slot=slot, main=main, substats=lines)
            for slot, main, lines in zip(SLOTS, slots, pieces)]


def artifact_stats(sheet):
    totals = {"hp": 4780, "atk": 311}
    for main in sheet["mains"]:
        totals[main] = totals.get(main, 0) + MAIN[main]
    for stat, count in sheet["rolls"].items():
        totals[stat] = totals.get(stat, 0) + count * ROLL[stat]
    return " ".join(f"{key}={value:.6f}" for key, value in sorted(totals.items()))


class Space:
    """Each candidate is a tuple of indices: cons, weapon, set, sheet per slot, then rotation."""
    def __init__(self, profile):
        self.profile = profile
        characters, weapons, sets = [load(DATA / f"{name}.dm.json")["data"]
                                     for name in ("character", "weapon", "artifact")]
        self.team = profile["team"]
        require(len(self.team) == len({c["name"] for c in self.team}) == 4, "Need four distinct characters")
        self.caps = sorted(set(profile["caps"]))
        require(self.caps and all(integer(c, 0, 48) for c in self.caps), "Invalid gold caps")
        self.axes, self.prices, self.proofs = [], [], []
        for char in self.team:
            name = char["name"]
            data = characters[name]
            limited = (data["rarity"] == "QUALITY_ORANGE" and name not in STANDARD_CHARACTERS
                       and name != "aloy" and not name.startswith(("aether", "lumine")))
            cons = char["cons"]
            require(all(integer(v, 0, 6) for v in cons), f"Invalid constellation for {name}")
            weapon_names, refinements, costs = [], [], []
            for entry in char["weapons"]:
                key, _, override = entry.partition("@")
                weapon = weapons[key]
                rarity = weapon["rarity"]
                refine = int(override) if override else (1 if rarity == 5 else 5)
                require(weapon["weapon_class"] == data["weapon_class"] and rarity in (4, 5)
                        and integer(refine, 1, 5) and (key not in STANDARD_WEAPONS or refine == 1),
                        f"Illegal weapon for {name}: {entry}")
                weapon_names.append(key)
                refinements.append(refine)
                costs.append(refine if rarity == 5 and key not in STANDARD_WEAPONS else 0)
            char_sets = char["sets"]
            require(all(sets[s]["id"] >= 14001 for s in char_sets),
                    f"Four-piece set must have five-star drops: {char_sets}")
            sheets = list(char["artifacts"])
            self.proofs.append([witness(s["mains"], s["rolls"]) for s in sheets])
            self.axes.extend([cons, list(zip(weapon_names, refinements)), char_sets, sheets])
            self.prices.extend([[1 + c if limited else 0 for c in cons], costs,
                                [0] * len(char_sets), [0] * len(sheets)])
        rotations = profile["rotations"]
        self.axes.append(list(rotations))
        self.prices.append([0] * len(rotations))
        for axis in self.axes:
            require(axis and len(set(json.dumps(v, sort_keys=True) for v in axis)) == len(axis),
                    "Empty axis or duplicate choices")
        self.base = (0,) * len(self.axes)
        require(self.cost(self.base) <= min(self.caps), "Baseline exceeds first cap")
        for blocks in rotations.values():
            require(blocks and all(b in profile["blocks"] for b in blocks), f"Unknown rotation block: {blocks}")
        require(profile["active"] in {c["name"] for c in self.team}, "Invalid active character")
        require(integer(profile["drops"], 0, 1), "drops must be zero or one")

    def cost(self, candidate):
        return sum(prices[i] for prices, i in zip(self.prices, candidate))

    def investments(self, rotations=None):
        # Include all listed constellations and paid weapons; free gear is tuned in the beam.
        choices = []
        for pos, axis in enumerate(self.axes):
            if pos < 16 and pos % 4 == 0:
                choices.append(range(len(axis)))
            elif pos < 16 and pos % 4 == 1:
                choices.append([i for i, cost in enumerate(self.prices[pos]) if i == 0 or cost > 0
                                or i == min(range(len(axis)), key=self.prices[pos].__getitem__)])
            elif pos == 16:
                choices.append(range(len(axis)) if rotations is None else rotations)
            else:
                choices.append((0,))

        def walk(prefix, spent):
            if len(prefix) == len(choices):
                yield prefix
                return
            for index in choices[len(prefix)]:
                total = spent + self.prices[len(prefix)][index]
                if total <= max(self.caps):
                    yield from walk(prefix + (index,), total)
        return walk((), 0)

    def neighbors(self, candidate):
        for pos, axis in enumerate(self.axes):
            for index in range(len(axis)):
                if index != candidate[pos]:
                    other = candidate[:pos] + (index,) + candidate[pos+1:]
                    if self.cost(other) <= max(self.caps):
                        yield other

    def register_sheet(self, slot, sheet):
        """Append a legal build and its five-piece allocation together, at most once."""
        pos = 4 * slot + 3
        sheets = self.axes[pos]
        try:
            return sheets.index(sheet)
        except ValueError:
            pass
        pieces = witness(sheet["mains"], sheet["rolls"])
        sheets.append(sheet)
        self.proofs[slot].append(pieces)
        self.prices[pos].append(0)
        return len(sheets) - 1

    def redistribute(self, candidate, step):
        """Move real rolls between relevant stats on one character, keeping their mains and set."""
        for slot, char in enumerate(self.team):
            pos = 4 * slot + 3
            sheets = self.axes[pos]
            current = sheets[candidate[pos]]
            targets = sorted({stat for s in char["artifacts"] for stat in s["rolls"]})
            for donor, count in sorted(current["rolls"].items()):
                if count < step:
                    continue
                for target in targets:
                    if target == donor:
                        continue
                    rolls = current["rolls"].copy()
                    rolls[donor] -= step
                    rolls[target] = rolls.get(target, 0) + step
                    if rolls.get("cr", 0) + rolls.get("cd", 0) > 24:
                        continue
                    sheet = {"mains": current["mains"], "rolls": {s: n for s, n in rolls.items() if n}}
                    try:
                        index = self.register_sheet(slot, sheet)
                    except InfeasibleArtifact:
                        continue
                    yield candidate[:pos] + (index,) + candidate[pos+1:]

    def build(self, candidate):
        members = []
        for i, char in enumerate(self.team):
            start = i * 4
            cons, (weapon, refine), aset, sheet = [
                self.axes[pos][candidate[pos]] for pos in range(start, start + 4)]
            members.append(dict(name=char["name"], cons=cons, weapon=weapon, refine=refine,
                                set=aset, **sheet, pieces=self.proofs[i][candidate[start+3]]))
        return {"gold": self.cost(candidate), "members": members, "rotation": self.axes[-1][candidate[-1]]}

    def render(self, candidate, iterations, duration, drops):
        build = self.build(candidate)
        lines = [f"options iteration={iterations} duration={duration} swap_delay=12 hitlag=true;",
                 f"target lvl=100 resist=0.1 particle_threshold=250000 particle_drop_count={drops};"]
        for char in build["members"]:
            name = char["name"]
            lines += [f'{name} char lvl=90/90 cons={char["cons"]} talent=10,10,10;',
                      f'{name} add weapon="{char["weapon"]}" refine={char["refine"]} lvl=90/90;',
                      f'{name} add set="{char["set"]}" count=4;',
                      f'{name} add stats {artifact_stats(char)};']
        lines.extend([f'active {self.profile["active"]};', "while 1 {"])
        for block in self.profile["rotations"][build["rotation"]]:
            lines.extend("  " + s for s in self.profile["blocks"][block])
        return "\n".join(lines + ["  wait(1);", "}", ""])
