---
title: "Zibai"
---

import ActionsTable from "@site/src/components/Actions/ActionsTable";
import AoETable from "@site/src/components/AoE/AoETable";
import FieldsTable from "@site/src/components/Fields/FieldsTable";
import FramesTable from "@site/src/components/Frames/FramesTable";
import HitlagTable from "@site/src/components/Hitlag/HitlagTable";
import IssuesTable from "@site/src/components/Issues/IssuesTable";
import NamesList from "@site/src/components/Names/NamesList";
import ParamsTable from "@site/src/components/Params/ParamsTable";

## C1 openings

Zibai gains 100 Phase Shift Radiance on entry at C1. The next input determines whether she spends 70 Radiance on Spirit Steed's Stride before her first Normal Attack.

| Opening | Script | First Normal Attack starts | First Normal Attack hits |
| --- | --- | --- | --- |
| Save the first Stride | `zibai skill, attack;` | 28f | 39f |
| Use Stride immediately | `zibai skill, skill, attack;` | 77f | 88f |

These simulator timings count from the first Skill input at frame 0, with default hitlag and one target in range. Without hitlag, the second opening starts the Normal Attack at 73f and hits at 84f. With `community_frames=1`, the estimated start and hit frames are 48f and 66f for the first opening, or 96f and 114f for the second.

To use Stride only when enough Radiance is available, both modes support this condition.

```text
zibai skill;
if .zibai.radiance >= 70 {
    zibai skill;
}
zibai attack;
```

## Known issues

<IssuesTable item_key="zibai" />

## Names

<NamesList item_key="zibai" />

## Frames

<FramesTable item_key="zibai" />

## Hitlag Data

<HitlagTable item_key="zibai" />

## AoE Data

<AoETable item_key="zibai" />

## Legal Actions

<ActionsTable item_key="zibai" />

## Params

<ParamsTable item_key="zibai" />

## Fields

<FieldsTable item_key="zibai" />
