---
title: "Valeriy"
---

import ActionsTable from "@site/src/components/Actions/ActionsTable";
import IssuesTable from "@site/src/components/Issues/IssuesTable";
import NamesList from "@site/src/components/Names/NamesList";
import ParamsTable from "@site/src/components/Params/ParamsTable";

The Skill creates a shield and grants Potential. At 40 or more Potential, `valeriy charge` spends all accumulated Potential on Point-Blank Mortar and grants orders after the hit. Below 40 Potential, the same action performs an ordinary Charged Attack.

## Frames

[Frame table at 00:15](https://www.bilibili.com/video/BV1hJx167Ehe?t=15)

The Skill hits at frame 32, generates three particles and permits swapping at frame 38. The Burst hits at frame 51 and permits swapping at frame 61. Use `valeriy skill, charge;` to hit with the mortar at frame 79 and swap at frame 106. With sufficient Potential, `valeriy burst, charge;` hits at frame 102 and ends at frame 133. A single normal input can replace the charge during the chain window.

The 21 observed shrapnel impacts span frames 133 to 912. Each enemy can be targeted once per 66 frames. A single enemy is hit 11 times in this model. Other targets can be hit by splash damage during their lockout. Potential generation uses the separate 12s talent window.

## Electro application

The Skill, mortar and initial Burst hit each apply 1U Electro independently. Thunder Shrapnel has a separate two-hit counter that resets after 2s. Each successful application from the barrage is 1U Electro.

## Known issues

<IssuesTable item_key="valeriy" />

## Names

<NamesList item_key="valeriy" />

## Legal Actions

<ActionsTable item_key="valeriy" />

## Params

<ParamsTable item_key="valeriy" />
