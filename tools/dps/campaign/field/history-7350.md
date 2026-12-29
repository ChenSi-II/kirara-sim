# 7.3.50 的七位主 C 历史搜索

这是上一版定向搜索的过程记录。[当前 7.3.52 搜索和结果](README.md)只把这些实验中已完成的方案作为复选输入。本文的看板链接现已指向新版本。下文末轮定案与个人优先的命令保留作历史流程说明，不计入本轮场数。

[看板](https://caomao.wiki/?edition=field) · [逐金总览](https://caomao.wiki/?edition=field#view=changes) · [运行记录](https://caomao.wiki/?edition=field#view=runs) · [录帧来源和校准](../../../../PLACEHOLDER_FRAMES.md)

## 比较对象

指定桑多涅、奥黛塔、薇丝纳、米提亚、安娜、赛诺、莱欧斯利分别站场。每位主 C 从其余 124 位可计费角色中选 3 人，有 310,124 种组合。七人合计 2,170,868 个含主 C 标识的组合。不同主 C 可能共用同一组四人。旅行者和埃洛伊没有统一的计费规则，未进入阵容池。

主要目标是四人的团队 DPS。个人 DPS 按模拟器记录在该角色名下的总伤害除以全程 120 秒计算，包括该角色名下的反应和离场伤害。协同增益不会重复分摊。看板将[主案个人 DPS](https://caomao.wiki/?edition=field#view=changes&by=personal)和[个人优先配装](https://caomao.wiki/?edition=field#view=changes&by=focus)分开。前者从各队面向全队输出调优的主案中选择个人最高值。后者另行搜索主 C 本人的伤害，在独立复测前每人每金锁定一套，个人优先方案也可能与团队主案相同。两个目标都使用以下计费口径。

- **恰好花完**只比较实投等于该数字的方案。每一金都可换队友、装备、等级、命座和操作。限定武器可能替换掉更好用的免费武器，实投曲线允许下降。
- **预算内最高**比较实投不超过预算的相应上榜方案，保留真实花费，不插值。队伍满配与统一实投 48 金有区别。

每个合格方案在独立复测中都要同时满足以下条件。主 C 平均站场至少 32.4 秒，且长于任何队友。平均至少打 4 次普攻或重击，个人伤害最高。每位成员平均至少施放 2 次战技或爆发。动作按输入统计，多段命中不多计。站场按实际切人事件累计，包含等待。搜索阶段还用伤害和站场领先幅度筛除容易换位的方案。页面列出逐场伤害第一和站场最长的次数，判定依据是复测均值。

## 计费与场景

沿用[璃月逐金看板的投入规则](../live/README.md#计算口径)。每场 120 秒，单体敌人 100 级，初始全抗 10%，满能量开局，有卡肉，切人延迟 12 帧。每 360 帧掉 1 颗无元素微粒，第 361 到 6841 帧实际收到 19 次。没有额外伤害阈值掉球。遵守角色充能、体力、动作锁、附着和冷却。木桩不主动攻击，数值不含抗打断、生存、移动追敌或对群收益。

- 角色与武器默认 90 级，基础天赋 10/10/10。四星、常驻五星角色免费满命，四星武器免费精五，常驻五星武器免费精一。限定五星角色 0 命计 1 金，每命另计 1 金，限定五星武器每精炼 1 金。
- 闲云、申鹤、神里绫华、甘雨、魈、胡桃 1 命免费。含 N 位限定角色，其中 K 位享受减免的队伍，从 N 金排到 7N + 20 − K 金。比如仅有一位限定主 C 的队伍满配 27 金。四位限定且都没有减免的队伍满配 48 金。满配包含四把限定精五和四人满命。
- 8 金起最多 1 人 100 级，16 金起全队可达 100 级。每人 3、4、5 种有效副词条上限依次为 32、34、36，双暴合计最多 24。12 金起这些上限各增 4。逐一检查子集上限和五件分解，计算规则见 [rules.py](../live/rules.py) 与 [audit.py](../live/audit.py)。
- 萍末和青枰的战技产 4 球，按 100 帧拾取。米提亚开炉、安娜和达妮卡的战技按各自模块产 5 球，瓦列里 3 球。桑多涅与奥黛塔对全队统一使用 `community_frames=1`。阿罗夏采用[上游实测入口](../../../../internal/characters/alyosha/config.yml)。它与[视频的阿罗夏部分](https://www.bilibili.com/video/BV1hUuo6uE3i?t=30)都按 E 产 5 球、六命分两次叠满、增益作用于前台计算。点 E 和 Q 的起手、附着时间窗略有差异。仓库旧版阿罗夏 `community_frames=1` 分支产 3 球并直接叠满，未使用。启玄按角色模块默认开启。角色与武器为预览数据，旧榜保留原有版本。
- 星超导由具备转换被动的成员启用。有米提亚时采用信标领域。薇丝纳单独只转换冰扩散。桑多涅部分长重击射线、过载附着时间窗与 C6 集束、奥黛塔图外的终奏间隔、薇丝纳未武装动作仍包含估算。赛诺避开步行取消，莱欧斯利部分增益快照时点缺少实测。具体时刻、视频和事件回归见[帧数登记](../../../../PLACEHOLDER_FRAMES.md)。

## 搜索过程

1. [catalog.py](catalog.py) 从角色资料、动作块和装备资料构造候选目录。初始顺序、常用主词条、配装池和各角色可用的技能组合属于程序先验。自动初筛与首轮淘汰赛没有输入历史胜出队伍或脚本。随后根据用户要求改为定向优化，补入手选阵容、循环和米提亚、安娜的旧定向配装。旧成绩不参与排名。
2. [scout.py](scout.py) 逐项列举队友。每个组合在 4 金、12 金、各自满配跑初筛，另补最低投入为 1、2、3 金的起步档。每个价格先试一套完整脚本，单场只用于提名。4 金和满配的固定前缀用于[跨队连招比较](training.py)，每轮换一批队伍，用相同随机种子与默认动作对照。只传递主 C 动作下标。
3. [shortlist.py](shortlist.py) 按主 C、最低投入与档位分别提名，兼顾队伍输出、个人输出、主 C 条件和不同队友。每次[复选](race.py)在相同场景和成组种子下比较，围绕优胜者修改投资、装备、充能、双暴、动作和等待。支援顺序覆盖 6 个排列，可尝试分段、提前进场、再入场和技能同步等结构。[动作空间](moves.py)有限，不能穷举所有操作。
4. [neighbors.py](neighbors.py) 在入围队附近逐位更换队友，相同角色可继承配装和动作。程序按实投重新修复花费。替换后的队伍需重新实跑。[qualify.py](qualify.py) 按结果保留不同起步成本、关键价格及可达到 48 金的队伍。
5. [ladder.py](ladder.py) 沿低到高和高到低两个方向逐金重算，跨档尝试相邻投资变化，在相同预算下借用同一主 C 其他队伍的策略。[refine.py](refine.py) 汇集不同轮次及相邻档结果复选。后期 [equipment](neighborhood.py) 在同一套入围方案上更换每人的同价武器、四件套及可分解的主副词条，再继续组合搜索。早期复选保留更多循环探索机会。
6. [freeze.py](freeze.py) 在接触验证种子前确定主案和备选。对照优先选择花费分配不同的候选，其次选择不同武器或操作。备选使用与主案相同的前若干随机种子，可以做配对比较。不会用复测均值调换主案和备选。独立验证未通过的主案不能发布。
7. [validate.py](validate.py) 复核每场每人的伤害和站场帧数、满 7200 帧、19 次掉球、队伍与个人区间、投入和五件圣遗物分解。[totals.py](totals.py) 从每一块的记录核对阵容次序、初筛档位以及每次搜索的种子与样本数。[publish.py](publish.py) 从逐场原始值重算摘要，[release.py](release.py) 重读公开数据核对每队连续金档、七人 1–48 金覆盖以及索引和详情的一致性。早期调试和兼容性检查不计入发布样本。
8. [report.py](report.py) 生成逐金队伍表、逐角色配装、预算内最高、各队满配、关键档脚本及链接。均值 ± 1.96 倍标准误只衡量抽样波动。换队比较还会受候选筛选、模型、动作范围和预览版本影响，结果不代表全局最优。

## 复现与检查

以下命令在仓库根目录的 POSIX shell 运行，输出放在全新的私有目录。正式计算使用 Go 1.27.0 的 Linux amd64 构建、Python 3.12.3、一个 4 核 CPU 的远程节点。每个模拟进程设置 `GOMAXPROCS=1` 和 `GOMEMLIMIT=192MiB`。并发数只影响耗时。每轮的 `--id`、配置目录、`--levels`、角色顺序和输入清单会影响结果。相同 `--id` 用于续跑，跨轮不可复用。

```sh
set -eu
export PYTHONHASHSEED=0 GOGC=600
R="$PWD/.gcsim-runs/field-reproduce"
mkdir -p "$R"
CGO_ENABLED=0 GOARCH=amd64 GOOS=linux go build -trimpath -ldflags '-s -w' -o "$R/bench" ./cmd/dpsbench
export KIRARA_BENCH="$R/bench" FIELD_CATALOG="$R/catalog.json"
field() {
  module=$1
  shift
  python3 -Bum "tools.dps.campaign.field.$module" "$@"
}
simulate() {
  task=$1
  shift
  field "$task" --catalog "$FIELD_CATALOG" --binary "$KIRARA_BENCH" "$@"
}
field catalog "$FIELD_CATALOG"
python3 -Bm unittest tools.dps.campaign.test_field
go test -p 2 ./...
node --test tools/dps/test_dashboard.cjs
```

`test_field` 使用临时数据检查选择、分档、脚本、投入、圣遗物、锁定和公开文件的校验。提供 `KIRARA_BENCH` 后还会在真实模拟器上检查逐场伤害、回放和掉球。测试数据不进入正式结果。若需复算单个脚本，可将报告中的脚本原文放入 `config`，从 `teams.csv` 取对应的 `起始种子` 和 `复测场次`，将下列 JSON 作为一行送入 `dpsbench` 的标准输入。`detail` 提供队伍逐场样本，`perMember` 提供每位成员的逐场 DPS 和站场帧数。

```json
{"config":"<完整脚本，换行按 JSON 转义>","n":1024,"seed":123,"goal":"","detail":true,"perMember":true}
```

### 枚举与跨队动作训练

```sh
simulate scout --out "$R/roster1" --levels 1 --chunk 512 --workers 1
simulate scout --out "$R/roster4" --levels 4,full --chunk 1024 --workers 4
simulate training --source "$R/roster4" --out "$R/learned.json" --chunks 32 --workers 1
simulate scout --out "$R/roster23" --levels low --tiers 2,3 --scheme even --chunk 1024 --workers 1 --openings "$R/learned.json"
simulate scout --out "$R/roster12" --levels 12 --scheme even --chunk 1024 --workers 1 --openings "$R/learned.json"
field totals --catalog "$FIELD_CATALOG" --surveys "$R/roster1" "$R/roster4" "$R/roster23" "$R/roster12" \
  --openings "$R/learned.json" --out "$R/coverage.json"
```

实际运行中并行安排了几项工作。训练只要求每位主 C 的 4 金初筛中前 32 个分块各 1,024 队已写完。开始训练的时点不会改变选样。每人每个开局档按 3、6、10、16 队依次比较，保留 48、12、4、1 个动作，比较时按本队默认动作归一化。队友动作的扩展只追加下标，不改变初筛和训练已经使用的下标。相同的引擎、目录和种子仍可能因模拟中同帧处理顺序或编译环境变化产生小幅波动，报告保留了实际构建与配置的 SHA-256。

- 角色与装备目录 `9a40f66bf74821b04730183ee19c50e853c028b46ef03981f033e16148f464e3`。
- 跨队连招结果 `0d0d7bff8ab6c81d314d62291f3242cf840eb87c3b210cc8185cb1654b07c62c`。
- 模拟器 `3903ef1db8e2b84018837390f70e001935c804d2ce1104f21b41b30f634cab92`。构建包含 Go 记录的版本库状态。

### 分组提名和队伍复选

每个主 C 按入队所需的最低限定角色数分组，分别选出候选。按起步、4 金、12 金、满配去重。同一队的同一实投档在这一阶段只跑一次。`--workers` 只影响用时。以下函数按输入顺序执行提名、生成初始方案和复选。

```sh
filter_group() {
  suffix=$1
  quota=$2
  workers=$3
  shift 3
  field shortlist "$R/roster$suffix" --catalog "$FIELD_CATALOG" --quota "$quota" \
    --out "$R/pickr$suffix.json.gz" --verbose
  field prepare "$R/pickr$suffix.json.gz" --catalog "$FIELD_CATALOG" --openings "$R/learned.json" \
    --levels low,4,12,full --out "$R/startr$suffix.json.gz" --exclude "$@"
  simulate batch --id "filterr$suffix" --source "$R/startr$suffix.json.gz" --budget filter \
    --workers "$workers" --out "$R/fr$suffix"
}
filter_group 1 144 1
filter_group 23 84 1 "$R/startr1.json.gz"
```

```sh
filter_group 4 84 1 "$R/startr1.json.gz" "$R/startr23.json.gz"
filter_group 12 84 1 "$R/startr1.json.gz" "$R/startr23.json.gz" "$R/startr4.json.gz"
qualify() { field qualify --catalog "$FIELD_CATALOG" "$@"; }
run_batch() {
  stage=$1
  source=$2
  budget=$3
  workers=$4
  simulate batch --source "$R/$source.json.gz" --id "$stage" --budget "$budget" \
    --workers "$workers" --out "$R/$stage"
}
qualify "$R/fr1" "$R/fr23" --quota 14 --share 12 --out "$R/picks23.json.gz"
run_batch playoff23 picks23 playoff 2
```

第一轮对 1 至 3 金起步组先行复选，避免全限定组挤掉起步金数较低的阵容。`--share 12` 最多追加 12 个同一主 C 的跨队动作或配装候选。在受方按实投修正、复核、重新模拟。

### 与四限定组汇合后再逐位替换

```sh
qualify "$R/fr1" "$R/fr23" "$R/fr4" "$R/fr12" "$R/playoff23" \
  --quota 14 --share 12 --out "$R/picks01.json.gz"
run_batch playoff01 picks01 playoff 4
field neighbors "$R/playoff01" --catalog "$FIELD_CATALOG" --per-mode 1 --modes 1,4,12,full \
  --out "$R/swapJobs.json.gz"
run_batch swap01 swapJobs swap 4
qualify "$R/playoff01" "$R/swap01" --quota 5 --share 12 \
  --levels low,4,8,12,16,24,full --out "$R/cupJobs.json.gz"
```

同队同金的后轮搜索覆盖前轮记录。前一轮有更高的均值也不挑回。复选的提名名额按最低金数和当前档位分别计算，兼顾主 C 输出与不同队友。换人时重算最低金数与上限，满配换人后依然按新队的满配计算。每队逐位测试替换的候选来自可计费角色池，跳过队内已有角色、超出预算和刚复选过的同队同档。

### 手动补队与调轴

首轮 4 金自动结果在 `playoff01` 固定下来，供单独比较。自动筛选漏掉了安娜、阿罗夏、迪奥娜、奥黛塔，米提亚入围队还存在开炉、接球和瓦列里回场时机的问题。按照后续要求，手选阵容与动作参加第二轮，实投上限、敌人、录帧、计分方式保持不变。

[directed.py](directed.py) 记录 194 队的初始选择和扩展至 282 队的对照。安娜以[之前的配装](../../../../reports/anastasya-4g-2026-12-27/builds.json)和 8A、E、A、E、A、E、7A 为基准，另试不同的间隔与解封。米提亚参考[开炉、114 帧首段、43 帧回场](../../../../reports/mitya-search-2026-12-27/tight.gcsim)，比较开炉位置、重击段数和第二次入场。条件动作与队员声明顺序按新管线重建，旧脚本原文另做复测。[technique.py](technique.py) 扩展了以下操作。

- 桑多涅在重击前后修复功率，比较前后两段射线数、Q 位置和末尾是否补 E。奥黛塔比较终奏前后开 Q、切人和继续普重击。
- 薇丝纳针对飞羽回剑数，分别衔接连 E、两轮 AZ、分段普攻和六命变移。赛诺区分 E 短变身、Q 长变身，逐次检查判眼和 E 就绪状态。莱欧斯利分别比较完整五段、四段闪避接第五段和按生命值触发的强化重击。
- 第一轮中部分瓦列里 Q 后重击发生时蓄势不足，后续改为按一次普攻，按技能状态自动触发炮击。第二轮个别奥黛塔 5A 后重击会被普攻计数重置阻止，之后补入下一套的首击。无法执行的脚本直接淘汰。旧结果只能发起挑战，所有新动作都重新模拟。

```sh
export FIELD_DIRECTED=1
field directed --catalog "$FIELD_CATALOG" --roots "$R/playoff01" --levels 4 --out "$R/hand4.json.gz"
run_batch hand4 hand4 deep 2
export FIELD_DIRECTED=2
field directed --catalog "$FIELD_CATALOG" --roots "$R/playoff01" \
  --levels low,4,12,full --out "$R/handwide.json.gz"
run_batch handwide handwide playoff 1
```

两条线在远端并行，`FIELD_DIRECTED` 只控制 Python 候选动作的版本。未设置时使用原始动作库。后续定向版本均追加下标，避免改变原始自动动作。旧版手调中上述两种失败输入在新版本以更安全的指令替代，计分前重新验证。

### 4 金分支与同队挑战

```sh
unset FIELD_DIRECTED
field isolated "$R/cupJobs.json.gz" --gold 4 --out "$R/auto4.json.gz"
run_batch auto4 auto4 cup 2
export FIELD_DIRECTED=3
challenge() { field challenge --catalog "$FIELD_CATALOG" "$@"; }
challenge "$R/playoff01" "$R/hand4" --levels 4 --top 6 --personal 1 --out "$R/seedsD4.json.gz"
run_batch drill4 seedsD4 drill 2
```

`auto4` 是换人后保留的纯自动对照，308 队每队验证 640 个初始候选，再分轮复选。它不接触定向配装或动作库。`drill4` 从第一轮手选队和自动组中保留每位主 C 的前 6 队及个人伤害第一的队伍，去重后共 45 队。[drill.py](drill.py) 联合微调米提亚首段和末次回场帧，安娜的解封和裁灭间隔，其他角色按连段、充能、圣遗物和换人方式分组调整。新旧候选必须在同一轮跑过一遍才可能入选。

### 首档、48 金和关键档复选

```sh
challenge "$R/playoff01" "$R/swap01" "$R/handwide" --levels 1,48 --top 5 --personal 1 \
  --out "$R/edgejobs.json.gz"
run_batch edge01 edgejobs tune 2
challenge "$R/playoff01" "$R/swap01" "$R/auto4" "$R/handwide" "$R/hand4" \
  "$R/edge01" "$R/drill4" --focus low,4,12,full --quota 4 --share 12 \
  --out "$R/cupJobs2.json.gz"
run_batch cup01 cupJobs2 cup 4
```

`edge01` 比较各主 C 在实投 1、48 金的前五队，另保留个人第一队，去重后共 71 队。实投 48 金只适用于四名限定角色均无命座减免的队。复选时把相同阵容同一金档在不同阶段的优胜者放在首批，提名和复跑分开。每队在起步、4、8、12、16、24、各自满配中挑出能达到的金档，重复金档合并。直至装备复选均使用 `FIELD_DIRECTED=3`。

### 逐金升降与重新配装

231 支队伍完成了 1,566 个关键档位的复选。每位主 C 从 1、2、3、4 金起步组分别留队，另保留每个关键档位的领先者和可到 48 金的阵容。最后每人 9 队，共 63 队，含米提亚、安娜手选对照。各队只有四人阵容固定，允许按金数改变配装和循环。

```sh
challenge "$R/cup01" --quota 5 --limit 9 --share 12 --out "$R/finalteams.json.gz"
run_batch seed01 finalteams seed 4
simulate ladder --source "$R/ascend.json.gz" --prepare "$R/finalteams.json.gz" \
  --parents "$R/cup01" "$R/seed01" --budget ladder --id forward --workers 4 --out "$R/up01"
simulate ladder --source "$R/descend.json.gz" --prepare "$R/finalteams.json.gz" \
  --parents "$R/cup01" "$R/seed01" "$R/up01" --budget refit --id reverse --reverse \
  --workers 4 --out "$R/down01"
refine() { field refine --catalog "$FIELD_CATALOG" --teams "$R/finalteams.json.gz" "$@"; }
refine "$R/up01" "$R/down01" --profile all --out "$R/equipment01Jobs.json.gz"
run_batch equipment01 equipment01Jobs equipment 4
```

`up01` 和 `down01` 各 2,193 个队伍档位。两次都按实投调整，每档重新模拟。`equipment01` 以降序末轮的方案为起点，保留升序和邻档的挑战者。每次替换一件装备，逐人检查同价武器、套装和能通过五件分解的主属性，再合并尝试。这没有穷举全部四人装备的组合。

### 保留旧胜者与手动补轴

抽看两轮逐金轨迹时，米提亚 4 金升序小样本出现回退。复选更新为 `--retain`，把同队同实投每个来源的首选按脚本去重，核对脚本标识。保留这些旧案和下述定向变体，直到最后一轮新种子比较。模拟器拒绝的输入仍会取消资格。早期均值不加分，不拿不同批次的最高值拼表。`totals.json` 记录进入最后一轮的保留方案数 `retained`、执行失败数 `disqualified`、沿用最近方案的点数 `incumbent` 和其他保留方案胜出的点数 `recovered`。

在升降两轮、装备复选之后，`FIELD_DIRECTED=4` 在动作库末尾追加[手动调整的操作](finish.py)。旧动作编号保持不变，首段持续帧只调整第一段重击。以下增量计入不同的参数组合，渲染后的重复输入会再去重。

| 主 C | 增加模板 | 对应操作 |
| --- | ---: | --- |
| 桑多涅 | 200 | 第二段提前停，末段只补一、二道射线，调整 Q 位置及最后是否维修 |
| 奥黛塔 | 108 | QE、EQE、EE、EEQ 后接不同普攻次数，比较末次短重击 |
| 薇丝纳 | 186 | 各段分别安排普攻，改变 E 之间的飞羽来源及 Q 位置，结尾按可用状态连 E |
| 米提亚 | 132 | 独立控制 Q 前与 Q 后重击持续帧，再决定第二次回场的完整重击 |
| 安娜 | 228 | 令两次裁灭之间的普攻数不同，追加奇数次普攻收尾 |
| 赛诺 | 126 | Q 不可用时直接打 E 短变身，判眼内 E 即将转好时尝试等待或闪避 |
| 莱欧斯利 | 136 | 首组五段后按 5、3+2、2+3、4+1 组检查星重击，调整离场和 Q 时机 |

[重点档复选](rehearse.py)先固定上一轮配装和队友操作，试遍该主 C 的连段模板，再固定其余操作，分别检查支援次序与回场方式、单个队友动作、0–120 帧的预留延迟和各角色的局部时间窗。米提亚额外在 8 种首段设置下分别扫 121 个延迟。各维度的试验不会展开为全组合穷举。新增脚本在队内必须重新模拟和复选。时间轴的待机与技能前摇以实际执行记录为准。

从原先的 4 金候选和降配后的 1、12、48 金各取 7 个代表队，先用原配装试一次追加连段。对有潜力的输入另取 768 场做配对复查，据此增加以下三个挑战者。它们只随匹配的旧案进入末轮，无法跳过同一批种子的复选。诊断场次另计。

- 奥黛塔 EQE 后 12A 改为 11A。
- 米提亚六命 150 帧首段接 Q 再重击两次的方案，改为 345 帧首段、Q、145 帧第二段，再完整重击。保留首段微调和切人位置。
- 莱欧斯利一命及以上 5A 后交替 3A、2A 检查星重击的 25A 方案，改为交替 2A、3A 检查，省去收尾 Q。与省 Q 的原方案、尝试 Q 的原方案都可比较。

```sh
export FIELD_DIRECTED=4
python3 -Bm unittest tools.dps.campaign.test_field
set -- "$R/drill4" "$R/edge01" "$R/cup01" "$R/seed01" "$R/up01" "$R/down01" "$R/equipment01"
refine "$@" --profile all --retain --out "$R/tune01Jobs.json.gz"
run_batch tune01 tune01Jobs tune 4
set -- "$@" "$R/tune01"
refine "$@" --profile practice --width .02 --retain --rehearse --out "$R/drill01Jobs.json.gz"
run_batch drill01 drill01Jobs drill 4
set -- "$@" "$R/drill01"
```

`tune01` 对 2,193 个点分别复选 1,260 个可用方案。`drill01` 每个点试 2,640 个可用方案，保留 4 金的全部阵容。其余实投取当前队伍或个人输出在同主 C 同档最高值 98% 以内的队伍，以及主 C 判定不稳的点。此时的阈值只影响深度复选名额，后续所有点仍需参加定案和独立复测。

### 复查淘汰阵容

在 `equipment01` 完成后按主 C 和实投分组，比较留队者与已经出局的 `cup01` 阵容。两边都选出团队搜索分最高的合格者。出局队达到留队者的 95% 就再比一次。搜索分在团队均值上扣除 0.55 倍标准误。9 组对手都保留各自原来的第一方案，并互换操作。相同成员继承配装，新成员在原位置尝试自己的技能组合。两边分别从 1,260 个输入中复选，再用新的一批共同种子各跑 512 场。这组比较只检验阵容筛选，结果单列。

```sh
field rematch --catalog "$FIELD_CATALOG" --out "$R/rematchJobs.json.gz" prepare \
  "$R/equipment01" "$R/cup01" --ratio .95
run_batch rematch01 rematchJobs tune 1
field rematch --catalog "$FIELD_CATALOG" --out "$R/rematchCheck" compare \
  "$R/rematchJobs.json.gz" "$R/rematch01" --binary "$KIRARA_BENCH" --n 512
```

### 首轮操作和固定轴

根据米提亚信标生成的起点，额外试了只改第一轮的操作。固定 `drill4` 四金米奥瓦迪的装备与后续循环，首轮比较 Q 前 8 个持续时间、16 种起手预留、11 种第二次回场延迟以及 Q 后是否提前松手。2,816 个首轮操作先用 2 场初筛，保留 46、12、3 个再分别比较 18、100、768 场，原轴一直保留。原轴第一段每轮均为 113 帧，回场延迟 41 帧。只把首轮改为 90 帧、保持回场延迟可把团队均值从 325,878 提到 326,952，配对差值为 +1,074 ± 100 DPS。安娜同样测试首轮连招，最后 3 个挑战者均比 8A E A E A E 7A 低约 1,500 DPS。诊断只用于提名，不进入看板统计。

从 `FIELD_DIRECTED=5` 开始，米提亚追加 12 个先短后长的连段模板。`firstdrive` 在首轮重击后重置。后续轮首段仍可单独调帧。程序在[定案时](finish.py)将新开局和对应原案送入同一场末轮比较，仅适用于非六命、与瓦列里同队且 Q 后有两次重击的指定连段。回归测试核对带开局变量的脚本和手写展开首轮的脚本，逐动作时间表与伤害一致。

### 末轮定案与个人优先

9 对同档复查的挑战者均未反超。`rematch01` 中 9 个入围方案继续参与末轮，未入围者只在复查表列出。未变更 `drill01` 的提名。全档定案使用以下明确的来源顺序。

```sh
export FIELD_DIRECTED=5
python3 -Bm unittest tools.dps.campaign.test_field
set -- "$R/drill4" "$R/edge01" "$R/cup01" "$R/seed01" "$R/up01" "$R/down01" \
  "$R/equipment01" "$R/rematch01" "$R/tune01" "$R/drill01"
refine "$@" --profile all --retain --out "$R/decide01Jobs.json.gz"
run_batch decide01 decide01Jobs decide 4
set -- "$@" "$R/decide01"
personal() { field personal --catalog "$FIELD_CATALOG" --teams "$R/finalteams.json.gz" "$@"; }
personal "$@" --out "$R/own01Jobs.json.gz"
run_batch own01 own01Jobs own 4
personal "$@" --prior "$R/own01" --out "$R/own02Jobs.json.gz"
run_batch own02 own02Jobs personal 4
```

`decide01` 从所有入围队伍逐档定案，先看主 C 是否稳定达标，再比较全队输出。对同一主 C 同一实投，所有队伍在同一轮、同一次复选中使用相同起始种子。决选保留的队内历史案与新挑战者均重新模拟，原先的随机高分不计入本轮。

[个人优先](personal.py)单独提名。第一轮保留每个主 C 每金的前两名，第三名与第一名差距不超过 4% 也入围。4 金保留每人的 9 队。第二轮保留每组第一名，第二名在 2% 内或恰好是 4 金也入围。队数不足时全保留。允许重新分配命座、武器、支援套装、圣遗物属性与动作。保留同队团队主案作对照。搜索过程中用个人输出及其波动打分，留有逐场个人数据时按个人标准差计算，没有时使用团队波动估算。最终每位主 C 每个实投只提名一个个人优先方案。入围的具体脚本与主案或普通备选完全相同时共用同一份复测，避免重复计数。
