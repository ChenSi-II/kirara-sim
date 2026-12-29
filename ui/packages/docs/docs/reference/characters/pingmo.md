---
title: "Pingmo"
---

import ActionsTable from "@site/src/components/Actions/ActionsTable";
import AoETable from "@site/src/components/AoE/AoETable";
import FieldsTable from "@site/src/components/Fields/FieldsTable";
import FramesTable from "@site/src/components/Frames/FramesTable";
import HitlagTable from "@site/src/components/Hitlag/HitlagTable";
import IssuesTable from "@site/src/components/Issues/IssuesTable";
import NamesList from "@site/src/components/Names/NamesList";
import ParamsTable from "@site/src/components/Params/ParamsTable";

Pingmo (萍末) is a Hydro polearm user in the 7.3.52 preview. Her 20s field follows the active character. An on-field Normal, Charged or Plunging Attack hit can create a Lotus. A Skill or Burst hit from any teammate can create a Pavilion. Each uses one available seed. Her Burst upgrades the field, adds periodic Zithers and grants three stacks of Dust.

Dust lasts 20s and stacks up to five times per recipient. Each enemy hit costs one stack. On-field characters spend Dust on Normal, Charged or Plunging Attacks. Off-field characters spend it on Skills or Bursts. At Skill level 10 the bonuses use 131.328% and 87.552% of Pingmo’s current ATK respectively, capped at 2,500 ATK before C1 and 3,000 ATK from C1. C2 multiplies both bonuses by 1.6.

Pingmo supplies both polarities. She needs at least one other Qixuan character to activate the Minor Rite. At C2, the shared Dust and the Major Rite’s 30% ATK bonus also apply to non-Qixuan teammates. Try `pingmo skill, burst; qingping skill, burst;` to activate the Major Rite and share the ATK buff. To specify a particle assumption, use `pingmo skill[particles=3,particle_delay=100];`.

## Known issues

<IssuesTable item_key="pingmo" />

## Names

<NamesList item_key="pingmo" />

## Frames

Estimated at 60 FPS using Xiangling, Shenhe, Rosaria, Yun Jin and Raiden's polearm attacks. Each normal uses the median time to the next attack. N3 has three strikes spaced evenly between the estimated first and last hits.

| Action | Hit frames | Time to selected follow-up |
| --- | --- | --- |
| N1 to N5 | 14, 13, 11/17/23, 27, 26 | Next normal at 20, 17, 31, 41, 66 |
| Charged | 25 | Dash at 29 |
| Low / high plunge | 45 / 46 | Normal at 59 / 58 |
| Skill | 18 | Burst at 54 |
| Burst | 78 | Swap at 98 |

A full normal chain takes 175 frames before hitlag. With default hitlag and defense halt, all seven strikes landing on one enemy take the cycle to 207 frames. Charged and plunge timings follow Yun Jin and Xiangling respectively. Skill timing follows Furina's Ousia Skill and Burst timing follows Shenhe.

<FramesTable item_key="pingmo" />

## Hitlag Data

<HitlagTable item_key="pingmo" />

## AoE Data

<AoETable item_key="pingmo" />

## Legal Actions

<ActionsTable item_key="pingmo" />

## Params

<ParamsTable item_key="pingmo" />

## Fields

<FieldsTable item_key="pingmo" />
