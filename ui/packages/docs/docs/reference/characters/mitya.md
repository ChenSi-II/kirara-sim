---
title: "Mitya"
---

import ActionsTable from "@site/src/components/Actions/ActionsTable";
import IssuesTable from "@site/src/components/Issues/IssuesTable";
import NamesList from "@site/src/components/Names/NamesList";
import ParamsTable from "@site/src/components/Params/ParamsTable";

Tap the Skill to start a steady core or use `mitya skill[hold=1]` to start an overloaded core. A tap during the first 6s toggles the active core after a 1.5s switch cooldown. Switching preserves its beacons and its original 25s expiry. The steady core's detonation scales with Elemental Mastery per beacon.

## Electro application

The Skill's initial hit applies 1U Electro. Steady Core hits use a separate standard three-hit counter with a 2.5s reset. The Burst applies 2U Electro. Stellar hits apply no Electro.

## Beacon field

A carried beacon creates a moving Polestar Field without a prism. The simulator assumes all party members and targets are nearby. Every 240 frames, the field releases up to 12 stored Cryo and Electro applications. Multiple targets count only once per actor per 6 frames. A beacon refresh preserves the clock. Stellar hits with zero gauge cannot charge the field.

The last beacon removes the nearby elemental bonus and physical resistance reduction. The simulator lets an already released reaction coefficient last its full 4s. This boundary is inferred from [tutorial 1048](https://api.lunaris.moe/data/7.2.54/chs/tutorial/1048.json).

## Frames

[Frame table at 00:50](https://www.bilibili.com/video/BV1hJx167Ehe?t=50)

Steady Core hits 17 times from frame 116 to frame 1537. The Burst hits 124 frames after its own input. During a charged attack, new beacons can extend the channel. Swapping becomes available 15 frames after the last laser hits.

## Known issues

<IssuesTable item_key="mitya" />

## Names

<NamesList item_key="mitya" />

## Legal Actions

<ActionsTable item_key="mitya" />

## Params

<ParamsTable item_key="mitya" />
