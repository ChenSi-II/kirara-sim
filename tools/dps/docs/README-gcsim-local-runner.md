> 2026-12-06：从 Ysin 迁入。本目录文档保留历史实验语境；当前仓库命令与路径以 [工具入口](../README.md) 为准。历史 `.gcsim-runs/<name>` 已归档至 `reports/gcsim-history/<name>`；新计算仍写 `.gcsim-runs/`。

# 本机 default-build → 服务端计算

已新增 [本机动作迭代工具](README-gcsim-local-search.md)：复用这里生成的输入，在本机
搜索菲林斯／伊涅芙／哥伦比娅／砂糖的动作循环，并将候选交给远程 gcsim 评分。

当前阶段：在本机确定配装与输入，服务器负责模拟和后台优化。工具直接运行仓库已有
`defaultBuildContent.js`、`buildPreferences.js`、推荐武器/套装和副词条分配规则，
不会另写一套默认配装算法，也不会读取个人小程序存储或在线覆盖数据。

入口为 `tools/dps/scripts/gcsim-default-build.cjs`，需要 Node.js 16+ 及 `ysin` 已安装的
项目依赖。本轮未增加 npm 依赖；模块加载使用项目已有 Babel。

## 最常用的两步

以下命令在仓库根目录运行。输出目录必须是新的目录，不覆盖已有实验。

```sh
npm --prefix tools/dps run gcsim:default -- generate --team 万叶,班尼特,香菱,行秋 --out .gcsim-runs/my-team
npm --prefix tools/dps run gcsim:default -- recommend --run .gcsim-runs/my-team
```

注意：npm 的工作目录是 `ysin/`，上面的相对输出位于 `ysin/.gcsim-runs/`。
`.gcsim-runs/` 已忽略版本控制。可使用绝对路径消除工作目录差异。
第一条完全离线，只生成配装；第二条获取目录版本并提交完整配置查询推荐，服务端
可能去重入队。返回 pending 时保存响应并退出，不在本机训练或不停查询。

获得 ready 推荐后，可独立回放：

```sh
npm --prefix tools/dps run gcsim:default -- simulate --run .gcsim-runs/my-team --source recommendation --wait
```

## 自己指定动作

在 `ysin/` 目录运行：

```sh
node tools/dps/scripts/gcsim-default-build.cjs generate --team 万叶,班尼特,香菱,行秋 --out .gcsim-runs/manual-example --rotation scripts/examples/kazuha-national.rotation.txt
node tools/dps/scripts/gcsim-default-build.cjs simulate --run .gcsim-runs/manual-example --wait
```

示例动作是诊断循环，**已实测出现缺能量卡住，不是已优化的推荐**。它保留了第一次
联调输入，方便复现问题；自行改进循环时写到另一个文件，并生成新的实验目录。
动作文件写 `角色 动作, 动作;`，可多行，支持括号参数与 `attack:3`。
角色用 gcsim 标识；仅支持本队顺序动作，当前不接受独立开场、条件分支和等待语句。
工具自动生成 `active` 与 `while 1`；技能是否合法、前置条件是否满足由引擎进一步验证。

去掉 `--wait` 可在拿到任务编号后立即退出。之后使用保存的编号继续查结果：

```sh
node tools/dps/scripts/gcsim-default-build.cjs status --run .gcsim-runs/manual-example --wait
```

## 输入与属性口径

- 默认 `--preset 0+0 --artifact-score 180 --duration 90 --iterations 100`。
  档位支持 `0+0 / 0+1 / 2+0 / 2+1 / 6+1 / 6+5`，评分支持 `180/200/220/240/260`。
  命座与小程序共用规则：四星默认 6 命，五星按所选档位；等级和基础天赋仍按档位。
- 角色可用中文名、英文名、gcsim 常用标识或 ID；未知、重复、缺默认配装会报错。
  旅行者/自定义角色尚需明确元素映射，本版拒绝导出。其他角色和装备的英文名映射
  尚未全库实测，服务器拒绝时保留原因，不自动换角色或装备。
- 武器、套装、主副词条均来自本地规则。`add stats` **只汇总圣遗物**；主词条比例
  已是小数，副词条比例按 aggregate-v1 的百分数除以 100。角色/突破/武器/套装效果
  由 gcsim 计入。不会将 default-build 的汇总面板直接灌入引擎。
- 天赋使用默认规则生成的基础等级；本工具不额外叠加命座天赋等级。
- 默认单敌人等级 100、抗性 0.1、切人延迟 12 帧、伤害产球阈值 250000、掉球数 1，
  与当前小程序环境默认值一致；可通过 `--target-level`、`--target-resist`、
  `--swap-delay`、`--particle-threshold`、`--particle-drop-count` 显式修改。
- 默认规则不保证某个队伍循环的充能足够。工具不会为追求 DPS 自动补充能、改命座、
  换武器或修改敌人。每次改参数生成新目录，保留原始对照。

## 产物与恢复

| 文件 | 用途 |
| --- | --- |
| `run.json` | 队伍配装、环境、规则源文件哈希及配置哈希 |
| `base.gcsim` | 不含动作的完整配装和环境 |
| `manual.gcsim` / `manual-request.json` | 指定动作时的完整模拟脚本和 POST 请求体 |
| `catalog.json`、`recommend-request.json`、`recommend-response.json` | 真实动作目录及推荐请求/回执 |
| `recommendation.gcsim` / `recommendation-request.json` | ready 推荐还原出的脚本及独立回放请求 |
| `job.json`、`job-state.json` | 任务编号、服务器、提交时间、最新状态 |
| `result.json`、`summary.json` | 引擎原始结果和统计摘要 |

每目录最多提交一次模拟。POST 超时可能已在服务端创建任务，因此记录为
`submission_unknown`，禁止自动重发；需要凭提交时间向服务端核实 jobId。
普通查询失败或等待超时可以用 `status` 恢复。旧模拟接口的任务表在服务器内存中，
服务器重启后查询可能失效；本机已落盘的原始结果仍可用。

摘要直接读取 `statistics.dps.mean`，同时保存版本、迭代数、时长、总伤害、各角色
动作次数、失败动作和引擎警告。固定时长时交叉检查总伤害÷时长。缺能量时标记
`needs_review`；没有警告也仅是 `not_assessed`，不冒充“推荐质量已验收”。

## 本轮实测（2026-09-28）

万叶／班尼特／香菱／行秋，默认 `0+0、180分、90秒、100次`，上述手动诊断循环：

- 服务端任务 `59529c4d83f4` 完成，真实 DPS 为 **4361.10668196821**。
- 总伤害 **392499.6013771389**，除以 90 秒与 DPS 一致。
- 引擎警告 `insufficient_energy:true`；香菱爆发平均 1 次，行秋 2 次，万叶 1 次。
  这是循环卡住的可复现证据，不是有效持续循环基线，也不能据此反推上一轮服务器
  3700 DPS 使用了相同配装或有完全相同原因。
- 引擎确实收到指定武器、套装、天赋和圣遗物属性，原始面板快照保存在 `result.json`。
- 用同一默认配置查询推荐得到 `pending`，请求和响应已保存；本轮未等待训练结果。
- 新增 CLI 测试覆盖真实规则复用、属性单位、档位、输入拒绝、循环解析、输入快照、
  POST 防重复、任务恢复、错误诊断及能量警告。未修改现有小程序的配装导出逻辑。

## 稳定后迁移

现在可以直接把 `base.gcsim` 或 `*-request.json` 交给服务器执行；计算输入已经
确定，无需服务器 agent 重新猜配装。待角色映射、循环和验收稳定后，将同版本的
CLI、`run.json.sourceHashes` 对应规则源文件和 Node 项目依赖迁到服务器即可。
部署前用同一输入比较 `baseConfigSha256`，应与本机逐字节一致，再接入后台调度。
本轮没有部署规则生成器到服务器，也没有改动优化 worker。
# 双暴自动配平（已有模拟结果）

模拟导出工具现在可复用小程序的 `optimizeDoubleCritBuild`，在固定圣遗物主词条、装备和双暴副词条预算下调整分配：

```bash
node tools/dps/scripts/gcsim-default-build.cjs rebalance \
  --run .gcsim-runs/flins-local-baseline-20260929 \
  --result .gcsim-runs/flins-output-audit-20261003/result.json \
  --crit-bonuses .gcsim-runs/flins-balanced-comparison-20261003/crit-bonuses.json \
  --out .gcsim-runs/new-balanced-build
```

`--run` 提供原始 `run.json`/`base.gcsim` 的主副词条预算，必须与模拟脚本中的圣遗物属性一致。`--result` 提供服务器实际面板和完整配置。输出独立的 `config.gcsim`、`request.json` 和 `crit-balance.json`，不覆盖旧实验，也不自动提交服务器。该输出目录不是 `simulate --run` 所需的原始生成目录；可使用通用提交/轮询工具发送 `request.json`。

可选 `--crit-bonuses` 是角色名到额外暴击率/暴伤小数的映射，例如 `{"flins":{"critRate":0.30},"columbina":{"critRate":0.15}}`。只填写服务器初始面板尚未计入的战斗加成。这些加成按持续生效处理，覆盖率未参与优化；未提供则仅优化初始面板。报告保留假设、前后属性和复用源码哈希。

配平是离线的暴击期望优化，不是经过服务器验证的全队最优配装。它不改变头部主词条，因此副词条暴击减到零后仍可能溢出；也不优化充能、反应贡献排序或双暴转化。普通 `generate` 仍保持离线确定性，需在获得服务器面板后调用 `rebalance`。
