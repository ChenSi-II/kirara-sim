---
title: "Qingping"
---

import ActionsTable from "@site/src/components/Actions/ActionsTable";
import AoETable from "@site/src/components/AoE/AoETable";
import FieldsTable from "@site/src/components/Fields/FieldsTable";
import FramesTable from "@site/src/components/Frames/FramesTable";
import HitlagTable from "@site/src/components/Hitlag/HitlagTable";
import IssuesTable from "@site/src/components/Issues/IssuesTable";
import NamesList from "@site/src/components/Names/NamesList";
import ParamsTable from "@site/src/components/Params/ParamsTable";

Qingping (青枰) is a Cryo catalyst user in the 7.3.52 preview. During her Skill, hits on enemies inside the board place white stones. The active character and off-field characters use separate cooldowns of 1.5s and 1s. Every four stones trigger an area attack. Each enemy can take the black stone bonus once per board.

At Burst level 10, `qingping skill, burst;` places four additional stones if she is near the board. With her fourth ascension passive and Skill level 10, the first capture after her Burst deals 216% ATK plus 600% ATK. Each enemy with a black stone takes an additional 403.2% ATK. Capture counts as Skill damage.

Her first ascension passive randomly grants 5% DMG Bonus, CRIT Rate or Energy Recharge per stack. The Minor Rite raises each cap from four stacks to six. The Major Rite shares 60% of these effects with other Qixuan characters.

## Known issues

<IssuesTable item_key="qingping" />

## Names

<NamesList item_key="qingping" />

## Frames

Estimated at 60 FPS using the median of Yanfei, Citlali and Yae Miko's normal attacks. The three projectiles launch at frames 14, 16 and 36 of their respective attacks. Each travels for 10 frames by default. Set `qingping attack[travel=0];` for immediate contact on release. Attack speed affects release and recovery, leaving travel time unchanged.

| Action | Hit frames | Time to selected follow-up |
| --- | --- | --- |
| N1 to N3 | 24, 26, 46 with default travel | Next normal at 26, 36, 73 |
| Charged | 54 from idle, 39 after a normal or charged attack | Dash on hit |
| Low / high plunge | 44 / 46 | Normal at 57 / 59 |
| Skill | 31 | Burst at 42 |
| Burst | 53, including stone placement | Swap at 68 |

A full normal chain takes 135 frames. Charged timing follows Sucrose. Plunges, Skill and Burst use Charlotte's plunges, tap Skill and initial Burst hit.

<FramesTable item_key="qingping" />

## Hitlag Data

<HitlagTable item_key="qingping" />

## AoE Data

<AoETable item_key="qingping" />

## Legal Actions

<ActionsTable item_key="qingping" />

## Params

<ParamsTable item_key="qingping" />

## Fields

<FieldsTable item_key="qingping" />
