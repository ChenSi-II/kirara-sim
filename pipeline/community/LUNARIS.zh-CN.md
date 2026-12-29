# 用 Lunaris 核对元素附着

[Lunaris](https://lunaris.moe/) 的角色数据提供**单次附着量和附着冷却规则**。本次查到的攻击表没有每秒附着次数或每秒元素量（U/s）字段。比较两套轮转的挂元素能力时，还需要知道每段攻击何时命中、哪些攻击共用冷却、命中了哪个目标。

在角色页选择对应版本，进入 **Skills（技能）** 页签，查看攻击表中的元素、附着量、ICD 规则和来源列。[网页脚本](https://lunaris.moe/assets/index-B_B5cqAc.js)会合并 `name`、`element`、`gauge`、`icd_rule`、`icd_source` 都相同的行，合并时不比较 `damageParam`。要判断五段爆发中具体哪几段有附着，应查看原始数组。

## 7.2.54 核对结果

2026-12-12 读取了六份中文角色资料，共 133 条攻击记录，含重复行和不同元素变体。[本次快照](../../reports/2026-12-12-lunaris-7.2.54-attacks.json)保留各角色的完整 `attacks` 数组、来源地址和原始响应哈希。下表摘录与本轮角色更新有关的记录。数值来自预览资料，尚待实机核对。

| 角色与来源 | 攻击段 | 单次元素量 | Lunaris 标注的附着规则 |
| --- | --- | --- | --- |
| [达妮卡](#达妮卡) | 爆发五段 | 雷 1U、0U、1U、0U、1U | 第 1、3、5 段有附着量，两条星超导追加伤害均为 0U |
| [安娜丝塔夏](#安娜丝塔夏) | 圣冕冰伤、荣耀形态普攻冰伤 | 均为冰 1U | 圣冕为 2 命中或约 1.6 秒，荣耀普攻为 2 命中或 2.5 秒 |
| [米提亚](https://api.lunaris.moe/data/7.2.54/chs/char/10000136.json) | 战技点按与长按、爆发 `ElementalBurstGadget` | 战技雷 1U，爆发雷 2U | 均标 `Independent`。稳态炉心的雷伤另标常规 3 命中或 2.5 秒 |
| [瓦列里](https://api.lunaris.moe/data/7.2.54/chs/char/10000137.json) | 爆发起手、弹幕 `SkillObj_Funnel` | 均为雷 1U | 起手标 `Independent`，弹幕 `Avatar_Valeriy_Burst` 为 2 命中或 2 秒 |
| [伊法](https://api.lunaris.moe/data/7.2.54/chs/char/10000113.json) | 援护射击、爆发追加伤害 | 风 1U、对应转化元素 1U | 援护射击为 2 命中或 12 秒，爆发追加伤害为 2 命中或 2 秒 |
| [卡齐娜](https://api.lunaris.moe/data/7.2.54/chs/char/10000100.json) | 战技、钻头攻击、爆发、六命追加攻击 | 均为岩 1U | 均标 `Independent`，来源标签有别 |

### 达妮卡

[角色页](https://lunaris.moe/character/10000147) · [7.2.54 攻击来源](https://api.lunaris.moe/data/7.2.54/chs/char/10000147.json) · [技能与词条](../../reports/2026-12-05-nanoka-7.2.54-evidence.json)

原始数组有 19 条记录，按网页合并规则得到 9 行。以下雷伤记录的 `icd_rule` 都是 `Independent`，来源标签带 `(!)`。先按伤害段保留元素量，另行验证共享冷却。

| 动作 | 原始记录 | 雷元素量及核对要点 |
| --- | --- | --- |
| 普通战技起手 | `ElementalArt_Insert` | 1U，来源为 `Elemental_Art` |
| 前台定锚普攻 | `Anchor_NA_01_Dmg` 至 `Anchor_NA_04_Dmg` | 各记录均为 1U，第三段有两条，来源均为 `NormalAttack`。心意每段只获得一次的限制不能套用到附着 |
| 后台协同攻击 | `GuardMaid_CoordAtk_Dmg` | 1U，来源为 `Elemental_Art`。1.5 秒是协同攻击的触发间隔，视频中与战技起手分组独立 |
| 护持之志、荡除之志 | `ElementalArt_E2` 的两条星超导记录 | 均为 0U。两条记录的 `damageParam` 都是 `-`，无法仅凭行序区分形态 |
| 净世卫仪 | `Burst_Dmg_01` 至 `Burst_Dmg_05` | 依次为 **1U、0U、1U、0U、1U**。辉映下首末段的额外星超导伤害各为 0U |

[模拟器](../../internal/characters/danica/actions.go)在非辉映时按爆发的段号设置元素量。五段全中同一目标时，第 1、3、5 段共施加 3U 雷。目标从第 2 段才进入范围时，第 3、5 段共施加 2U 雷。第 2、4 段仍有伤害。定锚普攻沿用普攻组，战技起手与协同攻击分别独立附着。下落碰撞为 0U，低空与高空落地在受到附魔时可施加 1U 对应元素。

2026-12-26 补充的[视频](https://www.bilibili.com/video/BV1q9C4zAEY4?t=115)给出辉映 Q 的另一组数据。首末段按 0U 星伤处理，中间三段共用两击附着，逐目标计数。此分支优先采用视频的五次伤害记录，保留上表作为旧版本来源。

### 安娜丝塔夏

[角色页](https://lunaris.moe/character/10000149) · [7.2.54 攻击来源](https://api.lunaris.moe/data/7.2.54/chs/char/10000149.json) · [技能正文](../../character_imports/7.2.54/anastasya.json) · [解封词条](../../character_imports/7.2.54/hyperlinks.json)

原始数组有 53 条记录，按网页合并规则得到 25 行。以下把普通冰伤与星超导、星扩散伤害分开。辉映会把部分普通冰伤替换为星伤，替换后的命中要使用对应的 0U 记录。

| 形态或动作 | 冰元素量 | 附着规则与来源 |
| --- | --- | --- |
| 点按、长按极星圣裁的起手 | 各 1U | `Art_Damage`、`Art_Hold_Damage` 均标 `Independent`，来源为 `Elemental_Art (!)` |
| 慈爱 · 苍星圣冕 | 普通冰伤每击 1U，星伤 0U | `Anastasya_Crown` 为 **2 命中或约 1.6 秒**。每 2 秒攻击两次，辉映时第二击转为星伤。慈爱爆发期间的额外星伤也是 0U |
| 荣耀 · 圣佑之枪普攻 | 普通冰伤每击 1U，星伤 0U | 五段共用来源名 `Anastasya_Descender_NormalAttack`，为 **2 命中或 2.5 秒**。五段各有 1、2、1、3、3 击，辉映时每段最后一击转为星伤 |
| 慈爱 · 致新世界与凯旋 | 爆发起手 1U，凯旋 0U | `Mercy_Burst_Damage` 标 `Independent`，`Breaking_Mercy` 的两种星伤均为 0U |
| 荣耀 · 永夜将明与裁灭 | 爆发星伤 0U，裁灭第一段的普通冰斩为 1U，所有星伤为 0U | `Breaking_Descender01_IceAttack` 标 `Independent`。天赋表写明五斩，攻击表只有一条普通冰斩记录，需要逐击核对。六命的星伤记录也是 0U |
| 瞄准与下落 | `WithIce` 为 1U，`Metatron` 为 2U。冰下落碰撞 0U，冰落地 1U | `WithOutIce` 虽标 4U，元素栏却是 `-`。在确认触发条件前，不把它计作 4U 冰，也不把 `Metatron` 套到所有满蓄力箭上 |

[模拟器](../../internal/characters/anastasya/actions.go)为圣冕和荣耀普攻分别设置了 96 帧和 150 帧的冷却组。战技起手、瞄准射击和裁灭冰斩各自计数。裁灭五斩共用视频中的常规三击或 2.5 秒冷却。冰下落与 `Metatron` 的触发条件仍待核实，当前保留物理下落和满蓄力箭 1U 冰。

### 指定时间窗的模拟结果

[逐击测试](../../internal/tests/characters/lunaris_7254_test.go)记录同一目标上冷却判定前的命中量与判定通过后的 `OnElementApplied` 事件。以下均按每秒 60 帧、零命、单目标全中计算。每行只统计列出的动作，不计队友、起手战技和其他技能。[时刻表与推导边界](../../PLACEHOLDER_FRAMES.md)按动作分开记录。爆发统计窗口截至最后一次命中。

| 动作 | 统计时长 | 相对窗口起点的附着帧 | 施加总量 | 窗口平均 |
| --- | --- | --- | --- | --- |
| 达妮卡净世卫仪，无辉映 | 178 帧 | 108、124、178 | 雷 3U | 约 1.01U/s |
| 达妮卡净世卫仪，辉映 | 178 帧 | 115、130 | 雷 2U | 约 0.67U/s |
| 安娜丝塔夏圣冕一个周期，从第一击开始 | 120 帧 | 0 | 冰 1U | 0.5U/s |
| 安娜丝塔夏荣耀五段普攻，无辉映 | 205 帧 | 12、45、100、128、169、188 | 冰 6U | 约 1.76U/s |
| 安娜丝塔夏荣耀五段普攻，全程辉映 | 205 帧 | 29、119、176 | 冰 3U | 约 0.88U/s |

荣耀五段共十击，整套 205 帧。无辉映时，从第 12 帧首次附冰开始计时，第五段开始命中时 2.5 秒的计时已重置，因此第七击和第八击都能附冰。辉映期间五次末击转为星伤，只有其余五次冰伤参与计数。

### 其他角色的模拟设置

- [米提亚](../../internal/characters/mitya/actions.go)爆发施加 2U 雷。稳态炉心与战技起手分开计数。点 E 首次施放后，稳态炉心第 116、293 帧附雷，第 205 帧仅造成伤害。
- [瓦列里](../../internal/characters/valeriy/actions.go)爆发起手和弹幕分开计数。按[实测弹幕时刻表](../../PLACEHOLDER_FRAMES.md)，起手第 51 帧独立附雷。单目标每 66 帧最多锁定一次，第一、三发分别在第 133、277 帧附雷。双目标靠近时还会吃到溅射，按各自命中计数。
- 卡齐娜的[钻头攻击](../../internal/characters/kachina/skill.go)、[爆发](../../internal/characters/kachina/burst.go)和[六命追加攻击](../../internal/characters/kachina/cons.go)各带 1U 岩。[重击](../../internal/characters/kachina/charge.go)采用长柄重击组，标签参考 [Nanoka 历史快照](data/6.7.54/characters/10000100.json)。
- [伊法援护射击](../../internal/characters/ifa/attack.go)和[爆发追加伤害](../../internal/characters/ifa/burst.go)沿用现有专用组。连续四次援护射击中第 1、3 次附风。两个火元素标记同时命中同一目标时，两次伤害合计施加 1U 火。

在仓库根目录运行 `go test ./internal/tests/characters -run '^Test(Lunaris|DanicaGuardBurstAndSwap)' -count=1` 可复核这些场景。资料更新后，应先核对原始攻击段和动作帧，再调整测试期望。

## 版本更新时查什么

1. 从[版本索引](https://api.lunaris.moe/data/version.json)确认要比较的版本。按版本、语言和角色 ID 读取角色 JSON，例如[米提亚 7.2.54 中文资料](https://api.lunaris.moe/data/7.2.54/chs/char/10000136.json)。更新记录中保留 URL、版本和响应原文的 SHA-256。
2. 查看 `attacks[]`。用 `name`、`damageParam`、`element` 定位动作和伤害段，区分起手、后续攻击、协同攻击和命座追加段。保留重名记录，不能按记录条数推算实际命中次数。
3. 与同版本 Nanoka 的 `attack[]` 和角色实现交叉核对。缺字段、空数组、请求失败都要单独记录，不能按 `0U` 处理。两站标注不同或无法确定共享规则时，保留原值并列为待验证项。

| Lunaris 字段 | 读取方法 |
| --- | --- |
| `element` | 攻击元素。例如 `Electric` 为雷、`Ice` 为冰。遇到 `-` 时，先核对物理攻击、附魔或元素转换条件。 |
| `gauge` | 单次攻击通过附着判定时的元素量。模拟器的 `Durability` 按 1U = 25 换算，2U = 50。明确的 0U 表示该段不施加元素，即使它造成元素伤害。 |
| `icd_rule` | 附着的命中计数和时间规则。`Standard (3h/2.5s)` 为常规 3 命中或 2.5 秒规则。还会出现 `2 hits / 2s` 等专用规则。 |
| `icd_source` | 保存来源标签或分组提示，核对哪些伤害段共享计数。对 `Independent`、`(!)`、`Tag Miss` 等标记应结合原始分组和实测判断，避免直接设为无冷却。 |

例如伊法的援护射击和六命追加射击均标为 `1U`、`2 hits / 12s`，来源均为 `Ifa_Eart_Bullet`。在[两站历史快照](data/6.7.54/characters/10000113.json)中，Lunaris 把这个名称写在 `icd_source` 的 `Tag:` 后，Nanoka 把它写在 `icd.group`，另有 `icd.tag = NormalAttack_01`。映射时应核对[角色配置](../../internal/characters/ifa/config.yml)和[引擎的 ICD 规则表](../../pkg/core/attacks/icd_groups.dm.go)。

## 如何计算实际附着效率

指定同一角色、目标、元素和统计时间窗。按照[附着冷却判定](../../pkg/target/icd.go)逐次处理命中，分别追踪每个目标上同一角色的 `ICDTag` 和 `ICDGroup`。通过判定后，在[反应处理入口](../../pkg/reactable/reactable.go)的 `OnElementApplied` 事件中记录当次元素量。

在网页模拟器的样本日志中，可筛选 `event = element` 且 `msg = application` 的记录，核对 `frame`、`logs.abil`、`logs.target`、`logs.applied_ele` 和 `logs.dur`。例如让达妮卡在第 1 帧施放爆发，当前样本在第 31、51、71 帧各记录一次 `dur = 25` 的雷附着。上表使用相对施放帧，所以对应 30、50、70。调试日志中的 `ele icd check` 只跟踪需要冷却判定的命中，达妮卡爆发使用 `ICDTagNone`，仅统计这一类日志会漏掉三次附着。

- **附着频率**为有效附着次数除以统计秒数。
- **每秒施加元素量**为这些事件中 `Durability` 之和除以 25，再除以统计秒数。反应消耗、衰减和已有元素会改变敌人身上的剩余量，需另行统计。

假设 2 秒内有 4 次同组的 1U 元素攻击命中同一目标，开始时没有冷却，遵循常规 3 命中或 2.5 秒规则。第 1、4 次命中施加元素，合计 2 次、2U，平均 1 次/秒、1U/s。这个算例只演示计数，角色的实际频率取决于轮转和命中时刻。

## 仓库中的数据入口

[社区更新脚本](update.py)保留 `sources.lunaris.en.payload.attacks` 和 `sources.lunaris.zh.payload.attacks`。其中 `implementation_inputs.confirmed.combat_tables.attacks` 取自 Nanoka，`energy` 才默认取自 Lunaris。只看合并后的攻击表可能漏掉 Lunaris 独有的记录。当前 [targets.json](targets.json) 固定的是旧版，运行 `update.py --check` 只会核对配置中的版本。
