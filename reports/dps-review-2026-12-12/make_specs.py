"""Generate two offline --spec inputs for the DPS review. Use a fresh output directory."""

import argparse
import itertools
import json
import sys
from pathlib import Path

CAMPAIGN = Path(__file__).resolve().parents[2] / "tools" / "dps" / "campaign"
sys.path.insert(0, str(CAMPAIGN))

from model import DATA, load  # noqa: E402
from team_inputs import PROFILES, base_profile  # noqa: E402


def for_team(names):
    """Reconstruct the five original action choices for the historical experiment."""
    profile = base_profile(names, load(DATA / "character.dm.json")["data"], load(PROFILES / "flins.json"))
    slots = {"order": {"-".join(order): ["@" + n for n in order] for order in itertools.permutations(names)}}
    for name in names:
        e = f"if .{name}.skill.ready {{ {name} skill; }}"
        q = f"if .{name}.burst.ready {{ {name} burst; }}"
        slots[name] = {"EQ": [e, q], "QE": [q, e], "E": [e], "field": [e, q, f"{name} attack:4;"],
                       "extended": [q, e, f"{name} attack:4, attack:4;"]}
    return dict(add={}, caps=[48], slots=slots, layout=["@order"],
                anchors=[{}, *[{n: "field"} for n in names]]), profile


def flins():
    spec, profile = for_team(("flins", "ineffa", "columbina", "sucrose"))
    source = json.loads((PROFILES / "flins.json").read_text(encoding="utf-8"))
    rotation = [line for block in source["rotations"]["alternating"] for line in source["blocks"][block]]
    # Include the full two-cycle sequence alongside the original generic orders.
    orders = spec["slots"]["order"]
    spec["slots"]["order"] = {"alternating": rotation, **orders}
    spec["anchors"] = [{}, *[dict(choices, order=next(iter(orders))) for choices in spec["anchors"]]]
    return spec, profile


def neuvillette():
    spec, profile = for_team(("neuvillette", "furina", "fischl", "jean"))
    options = spec["slots"]["neuvillette"]
    spec["slots"]["neuvillette"] = {
        "EQ-charge": [*options["EQ"], "if .neuvillette.droplets >= 3 { neuvillette charge; }"],
        **options,
    }
    member = profile["team"][0]
    member["sets"].insert(0, "marechausseehunter")
    member["artifacts"].sort(key=lambda sheet: sheet["mains"][0] != "hp%")
    return spec, profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=False)
    for name, gold, builder in (("flins", 3, flins), ("neuvillette", 2, neuvillette)):
        spec, profile = builder()
        spec["profile"] = f"{name}.profile.json"
        spec["caps"] = profile["caps"] = [gold]
        for filename, data in ((spec["profile"], profile), (f"{name}.spec.json", spec)):
            (out / filename).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
