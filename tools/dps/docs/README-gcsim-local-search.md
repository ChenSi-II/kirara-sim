> 2026-12-06：从 Ysin 迁入。本目录文档保留历史实验语境；当前仓库命令与路径以 [工具入口](../README.md) 为准。历史 `.gcsim-runs/<name>` 已归档至 `reports/gcsim-history/<name>`；新计算仍写 `.gcsim-runs/`。

# 本机动作迭代：菲林斯／伊涅芙／哥伦比娅／砂糖

本机负责候选生成、去重、选择、复测及检查点；服务器通过既有 `/v1/sim/jobs`
执行 gcsim 评分。本工具不调用服务器的优化 worker，也不上传/部署搜索代码。

当前状态：旧版无条件实验已由用户运行，5 分钟内收回 21 个候选结果，最高约
84624 DPS，但未完成复测和独立验证。新版 E/Q 按引擎 `.ready` 判断，就绪才执行，
否则跳过；条件语法来自服务器回执，完整队伍的条件版尚待真实模拟。
旧版分数不能当作条件版分数。离线测试中的分数为合成 fixture，仅用于验证算法流程。

## 运行

在 `ysin/` 目录执行；每次试验使用新的输出目录：

```sh
node tools/dps/scripts/gcsim-default-build.cjs generate --team 菲林斯,伊涅芙,哥伦比娅,砂糖 --out .gcsim-runs/flins-build
curl -fsS 'https://caomao.wiki/v1/sim/action-catalog?characters=flins,ineffa,columbina,sucrose' -o .gcsim-runs/flins-build/catalog.json
node tools/dps/scripts/gcsim-optimize.cjs prepare --run .gcsim-runs/flins-build --profile scripts/examples/flins-lunar-search.json --catalog .gcsim-runs/flins-build/catalog.json --out .gcsim-runs/flins-search
```

上述只生成本地文件和读取目录，不会创建远程计算。检查 `preview-1.gcsim`、
`input.json` 后，以下命令才开始发送候选评分请求（需要允许外部计算任务提交）：

```sh
node tools/dps/scripts/gcsim-optimize.cjs run --search .gcsim-runs/flins-search
node tools/dps/scripts/gcsim-optimize.cjs report --search .gcsim-runs/flins-search
```

也可以使用 `npm run gcsim:optimize -- ...`。`--help` 列出全部参数。

## 固定条件与搜索范围

配装完全使用现有 default-build，默认全队 90 级、五星 0 命／四星 6 命、基础天赋 9、四星武器精 5、
圣遗物 180 分、单目标 90 秒。固定武器、套装、属性、敌人和产球设置，仅改动作。
砂糖也为 0 命。默认规则为伊涅芙和哥伦比娅都选了「晨星与月的晓歌」，本轮原样保留，
不擅自改成配装优化。完整来源和输入记录在 `input.json.run`。

搜索配置 `tools/dps/scripts/examples/flins-lunar-search.json` 定义了：

- 3 个起点：包含辅助爆发的基线，以及减少能量依赖/调整顺序的两个种子。
- 保留菲林斯在每轮最后站场，枚举三个辅助的顺序变动。
- 伊涅芙/哥伦比娅/砂糖各 4 个连招选项，菲林斯 6 个选项；没有随意搜索目录里的
  内部参数。动作必须在当前目录中，重复普攻展开为多个 token。
- 每次从当前较优的 3 个候选出发，只交换两个辅助或替换一人的连招；交错探索各
  角色，按候选哈希去重。评分优先比较是否通过循环检查，再按 `DPS - 2×标准误`
  排序。搜索空间由人工连招库限定，并非逐帧搜索或全局最优证明。

所有起点和连招都是**待验证假设**。角色的前置状态、冷却、能量是否允许，以及
技能在当前状态下的实际行为，仍以引擎运行统计为准。

## 条件动作

当前示例配置启用了 `"actionPolicy": { "skill": "ready", "burst": "ready" }`。
每个 E/Q 在到达该位置时分别检查，不使用互斥的 `else if`，以保留原连招顺序：

```text
if .flins.skill.ready {
  flins skill;
}
flins attack, attack, attack;
if .flins.burst.ready {
  flins burst;
}
```

Q 的能量/冷却、菲林斯派生 E 和特殊 Q 的可用性全部交给引擎。不会写死 80/30 能量
或普通 E 的 16 秒冷却。条件不满足时只跳过当前 E/Q，后续普攻和其他动作继续执行。
同一连招中可写多个 `burst` 或 `burst:2`，每一次都有自己的检查；这不保证它们都能释放。
当前六个菲林斯模板仍各含一次 Q，新增多 Q 连招需修改 `blocks.flins` 并另建实验。

普攻、重击、冲刺等保留无条件执行。可用 `{ "action": "skill", "when": "always" }`
将个别动作设为必须执行（可能等待冷却）；也可用 `when: "ready"` 单独启用 E/Q 条件。
没有 `actionPolicy` 的旧配置保持无条件语义，不会自动把历史脚本改成条件脚本。

只要候选包含条件动作，就在**每轮末尾无条件添加 `wait(1);`**，保证所有技能都被
跳过时仍能推进时间。正常执行动作的一轮也会多走 1 帧；这一等待同时保存在评分脚本
和推荐导出中。它不是在每个跳过的技能后额外等待。

条件及连招文本参与候选哈希，代码版本也已升级。新实验使用新目录；保留原有实验
作为历史结果，不修改旧检查点、不复用旧评分。

## 预算与验收

筛选、复测和最终验证默认每套动作都模拟 1000 次。最多筛选 24 个候选，前 3 个通过
循环检查的候选各复测 1000 次，再选出一个挑战者，与原始基线分别做新的 1000 次
独立模拟。最多 29 个远程任务，合计最多 29000 次模拟；固定并发 1，累计本地运行
时间上限 300 秒。每个候选计算量增加，时间预算内实际完成的候选可能减少。
可在 prepare 时降低候选数或时间预算，例如：

```sh
node tools/dps/scripts/gcsim-optimize.cjs prepare --run .gcsim-runs/flins-build --profile scripts/examples/flins-lunar-search.json --catalog .gcsim-runs/flins-build/catalog.json --out .gcsim-runs/flins-small --max-candidates 8 --finalists 2 --max-seconds 120
```

墙钟耗尽或手动中断后不再提交新任务；已提交的服务器任务可能继续运行，预算不等同
于服务器强制终止时限。没有完成独立验证时，只保留中间报告，不输出推荐。
预算和服务器随输入冻结，不能修改 state.json 增加预算或混用评分。

本轮循环检查阈值为：90 秒内四人战技平均至少 3/2/2/2 次（按队伍顺序），菲林斯
爆发平均至少 2 次，全队缺能量等待时间之和不超过总时长 20%。这些是这份测试配置
明确写出的诊断阈值，不是所有队伍的通用游戏规则。改时长或队伍时应另建匹配的配置。
少量能量等待不等于循环失败；不要求每个辅助必放爆发。

每次评分都核对引擎版本、模拟次数、完整时长、总伤害/DPS 一致性和标准差；没有
动作/等待统计时停止判定，不假装质量合格。若基线本身未通过检查，会明确报告；
否则只有候选提升超过 `2×sqrt(SE基线² + SE候选²)` 才替换，未超过则保留基线。
该近似噪声判据和有限样本不能证明全局最优。

## 输出与续跑

- `input.json`：不可变输入快照，含配装、动作目录、搜索定义、代码哈希与预算。
- `state.json` / `report.json`：阶段、已经提交的任务数、候选、质量原因、验证结论。
- `evaluations/<阶段>-<候选哈希>/`：每次实际配置、任务编号、原始结果和统计摘要。
- `best.gcsim` / `best-request.json`：仅在完成独立验证且存在合格候选时写出，
  含完整条件，可通过 `/v1/sim/jobs` 回放。保留基线时同样明确记录决策原因。
- `best-rotation.json`：无条件结果保持 `schemaVersion: 1`；条件结果使用
  `schemaVersion: 2`，逐动作保存 `when: "ready"`（省略表示无条件），并保存
  `recommendation.execution: { "mode": "sequence", "loopWaitFrames": 1 }`。
  当前小程序只接收 v1，因此会明确拒绝 v2。客户端支持 v2 前用完整脚本回放，
  不得删除条件或改版本号后把分数展示成无条件连招的分数。

正常中断或网络失败后再次 `run` 会读取已完成结果，并用已保存 jobId 继续 GET 查询，
不会自动重发 POST。POST 状态不明时停止，向服务器核实任务编号后再继续。
代码/目录/引擎版本变化需要重新 prepare。运行锁防止两个进程同时提交；强制 kill
留下的 `run.lock` 需先核实其中 PID 已不存在，再手动移除，不能在进程运行时移除。
强制 kill 无法完成最后的耗时记账；不要用删锁重启绕过累计预算。

验证命令：`node tests/gcsim-search.test.cjs`。评分 mock 只存在于测试中，生产 CLI
没有用本地公式或随机数伪造 gcsim 评分的分支。
