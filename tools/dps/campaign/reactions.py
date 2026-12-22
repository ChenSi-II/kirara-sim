"""Check application opportunities, damage and aura direction in the same simulations."""
import fnmatch
import json
import math
import subprocess
import sys
from collections import Counter, defaultdict

from model import DATA, load, require


PARTNER = {"vaporize": {"pyro": "hydro", "hydro": "pyro"},
           "melt": {"pyro": "cryo", "cryo": "pyro"}}
SWIRL = {"hydro", "pyro", "cryo", "electro", "any"}
ELEMENTS = {"Electric": "electro", "Fire": "pyro", "Water": "hydro", "Ice": "cryo",
            "Wind": "anemo", "Grass": "dendro", "Rock": "geo"}


def team_elements(names):
    chars = load(DATA / "character.dm.json")["data"]
    return {name: ELEMENTS[chars[name]["element"]] for name in names}


def automatic(names):
    """Only infer a damage source for known attack patterns, never by roster index."""
    elements = team_elements(names)
    available = set(elements.values())
    goals = []
    if "ganyu" in names and "pyro" in available and "hydro" not in available:
        goals.append("melt:ganyu:cryo:Frostflake Arrow*")
    elif "mualani" in names and "pyro" in available:
        goals.append("vaporize:mualani:hydro:Sharky's Surging Bite")
    elif ("hydro" in available) != ("cryo" in available):
        kind = "vaporize" if "hydro" in available else "melt"
        for name, source in (("hutao", "Charge Attack"), ("arlecchino", "Normal *"),
                             ("yoimiya", "Normal *"), ("mavuika", "Sunfell Slice"),
                             ("xiangling", "Pyronado")):
            if name in names:
                goals.append(f"{kind}:{name}:pyro:{source}")
                break
    if available & SWIRL:
        for name, element in elements.items():
            if element == "anemo" and name in ("sucrose", "kaedeharakazuha", "jean", "venti", "lanyan", "sayu"):
                goals.append(f"swirl:{name}:any")
    return goals


def parse_goals(values, names, count=3):
    goals = []
    for text in values:
        rule, _, threshold = text.partition("@")
        parts = rule.split(":", 3)
        require(len(parts) >= 3, "Use REACTION:ACTOR:ELEMENT[:SOURCE][@RATE]")
        kind, actor, element = parts[:3]
        source = parts[3] if len(parts) > 3 else "*"
        minimum = float(threshold) if threshold else 0.8
        require(actor in names and source and 0 < minimum <= 1 and not text.endswith("@"),
                f"Invalid reaction goal: {text}")
        valid = SWIRL if kind in ("swirl", "swirl-onfield") else PARTNER.get(kind, {})
        require(element in valid, f"Invalid reaction or trigger element: {text}")
        goal = dict(kind=kind, actor=actor, element=element, source=source, minimum=minimum, minCount90=count)
        require(goal not in goals, f"Duplicate reaction goal: {text}")
        goals.append(goal)
    return goals


def configure(args, space):
    names = [ch["name"] for ch in space.team]
    values = args.reaction
    if values == ["off"]:
        return []
    goals = parse_goals(values or automatic(names), names, args.reaction_min_count)
    if goals:
        help_text = subprocess.run([args.binary, "-h"], capture_output=True, timeout=10)
        if b"-reaction-trace " not in help_text.stdout + help_text.stderr:
            msg = "Rebuild ./cmd/gcsim to enable -reaction-trace"
            require(not values and not args.reaction_only, msg)
            print(msg + ". Skipping automatic reaction checks.", file=sys.stderr)
            return []
    return goals


def classify(goal, hit):
    """Exactly one outcome per opportunity. Multi-element swirls may meet several goals."""
    element = goal["element"]
    if goal["kind"].startswith("swirl"):
        swirls = hit.get("swirls", ())
        if not swirls:
            return "noSwirl"
        return "success" if element == "any" or element in swirls else "otherSwirl"
    if hit.get("amp") == goal["kind"]:
        return "success"
    before = hit.get("before", ())
    if not before:
        return "noAura"
    if element in before or (element == "pyro" and "burning" in before) or (element == "cryo" and "frozen" in before):
        return "ownAura"
    return "otherAura"


def example(hit):
    return {k: hit[k] for k in ("frame", "target", "actor", "source", "element", "before",
                                "amp", "swirls", "onField") if k in hit}


class Coverage:
    def __init__(self, goal, minimum_count):
        self.goal = goal
        self.minimum_count = minimum_count
        self.swirl = goal["kind"].startswith("swirl")
        self.trigger = "anemo" if self.swirl else goal["element"]
        self.matched = Counter()
        self.elements = Counter()
        self.opposite = Counter()
        self.reverse_intervals = Counter()
        self.outcomes = Counter()
        self.total_damage = self.amped_damage = 0.0
        self.worst = None
        self.longest = 0

    def add(self, seed, hits):
        g = self.goal
        attempts = successes = 0
        streaks = Counter()
        pending = defaultdict(list)
        previous = {}
        first_miss = first_reverse = first_flip = None
        for h in hits:
            target = h["target"]
            # Count opposite-direction multipliers only between two key applications
            # on that enemy. Ignore initial setup, post-window hits and unrelated targets.
            if (not self.swirl and h.get("amp") == g["kind"] and
                    h["element"] == PARTNER[g["kind"]][self.trigger] and target in previous):
                pending[target].append(h)
            if (h["actor"] != g["actor"] or h["element"] != self.trigger or
                    not fnmatch.fnmatchcase(h["source"], g["source"]) or
                    (g["kind"] == "swirl-onfield" and not h.get("onField"))):
                continue
            damage = h.get("damage", 0)
            if damage > 0:
                self.matched["hits"] += 1
                self.total_damage += damage
            if not h.get("applied") or (not self.swirl and damage <= 0):
                continue
            attempts += 1
            result = classify(g, h)
            self.outcomes[result] += 1
            if self.swirl:
                self.elements.update(set(h.get("swirls", ())))
            if result == "success":
                successes += 1
                self.amped_damage += damage
                self.matched["onField"] += int(h.get("onField", False))
                streaks[target] = 0
            else:
                streaks[target] += 1
                self.longest = max(self.longest, streaks[target])
                if first_miss is None:
                    first_miss = example(h)
                if (result == "ownAura" and target in previous and
                        previous[target].get("amp") == g["kind"]):
                    self.matched["flips"] += 1
                    if first_flip is None:
                        first_flip = [example(previous[target]), example(h)]
            reverse = pending.pop(target, ())
            if reverse:
                self.opposite.update(x["actor"] for x in reverse)
                self.reverse_intervals[result] += 1
                if first_reverse is None:
                    first_reverse = [example(previous[target]), example(reverse[0]), example(h)]
            previous[target] = h

        passed = attempts >= self.minimum_count and successes / attempts >= g["minimum"]
        self.matched["passed"] += int(passed)
        self.matched["tooFew"] += int(attempts < self.minimum_count)
        if first_miss or first_reverse:
            key = (not first_flip, not first_reverse, successes / attempts, int(seed))
            if self.worst is None or key < self.worst[0]:
                self.worst = key, dict(seed=seed, firstMiss=first_miss, oppositeBetween=first_reverse,
                                       successToOwnAura=first_flip)
        return passed

    def summary(self, n):
        attempts, successes = sum(self.outcomes.values()), self.outcomes["success"]
        hits = self.matched["hits"]
        result = dict(goal=self.goal, applications=attempts, successes=successes,
                      rate=successes / attempts if attempts else None,
                      minimumApplicationsPerRun=self.minimum_count,
                      tooFewRuns=self.matched["tooFew"], passFraction=self.matched["passed"]/n,
                      outcomes=dict(self.outcomes), longestMisses=self.longest,
                      example=self.worst[1] if self.worst else None)
        if self.swirl:
            result.update(swirlElements=dict(self.elements), onFieldSuccesses=self.matched["onField"])
        else:
            result.update(hits=hits, hitRate=successes/hits if hits else None,
                          amplifiedDamageShare=self.amped_damage/self.total_damage if self.total_damage else None,
                          oppositeBetweenByActor=dict(self.opposite),
                          nextAfterOpposite=dict(self.reverse_intervals), successToOwnAura=self.matched["flips"])
        return result


def summarize(iterations, n, seconds, goals):
    """A run must meet all goals together. An absent ability never passes."""
    metrics = [Coverage(g, math.ceil(seconds * g["minCount90"] / 90)) for g in goals]
    count = passed = 0
    for row in iterations:
        count += 1
        checks = [m.add(row["seed"], row["hits"]) for m in metrics]
        passed += int(all(checks))
    require(n > 0 and n == count, "Incomplete reaction trace")
    return dict(seconds=seconds, iterations=n, passFraction=passed/n, checks=[m.summary(n) for m in metrics])


def read_trace(path, n, seconds, goals):
    with path.open("rb") as f:
        return summarize(map(json.loads, f), n, seconds, goals)


def passes(scenario, minimum):
    # A few very long failed rotations can depress pooled coverage even if
    # most iterations pass. Neither statistic should conceal the other.
    return scenario["passFraction"] >= minimum and all(
        check["rate"] is not None and check["rate"] >= check["goal"]["minimum"]
        for check in scenario["checks"])
