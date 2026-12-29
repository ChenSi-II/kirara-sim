# 自动 DPS 计算与 caomao.wiki 远程实验

2026-12-06 从 Ysin 迁入，当前仓库为这些命令行工具和历史实验的维护入口。包含默认配装生成、双暴配平、远程提交/恢复、动作候选搜索和有预算的策略对照。无需安装 Ysin 或运行小程序。

## 运行要求

Node.js 16.20+。日常运行无需 npm install：15 个默认配装/属性规则模块的源码及预编译文件均随工具保存，使用与 Ysin 原加载器一致的 Babel 转换。加载时核对源码和编译文件哈希，防止修改规则后忘记重新编译。配装采用迁移当日的 Ysin 规则快照，不因 kirara-sim 角色资料更新自动刷新。

只在修改 `src/utils/` 规则源码后需要于本目录安装开发依赖并执行 `npm run compile:rules`。不要手工维护 `compiled/`；如要与 Ysin 后续规则同步，应重新导入相关源模块、编译并比较生成配置。

以下命令均在 **kirara-sim 仓库根目录**执行，使用明确的根目录相对路径。CLI 参数中的路径相对当前工作目录；使用 `npm --prefix tools/dps` 时工作目录会变成 tools/dps，建议直接使用下列 node 命令。

## 生成配装、指定轮转、远程计算

```sh
node tools/dps/scripts/gcsim-default-build.cjs generate \
  --team 菲林斯,伊涅芙,哥伦比娅,砂糖 \
  --out .gcsim-runs/flins-new \
  --duration 90 --iterations 1000 \
  --rotation tools/dps/scripts/examples/flins-lunar-baseline.rotation.txt

node tools/dps/scripts/gcsim-default-build.cjs simulate \
  --run .gcsim-runs/flins-new --wait

# 断线后恢复查询已知任务，不重复提交
node tools/dps/scripts/gcsim-default-build.cjs status \
  --run .gcsim-runs/flins-new --wait
```

generate 完全离线，输出目录必须不存在。示例轮转是待验证起点，不是保证最优或能量充足的推荐。默认 `0+0`、圣遗物180分，默认规则会为四星选命座；请检查生成的 `run.json` 和脚本。历史实验可能另行指定全员0命、调整充能或时长，不应把默认值套到所有历史结果上。

默认服务 `https://caomao.wiki`，可用 `--server` 指定其他兼容服务；异步协议为 `POST /v1/sim/jobs` 和 `GET /v1/sim/jobs/:jobId`。工具不携带部署密钥。提交失败可能已创建任务，会记录 submission_unknown 并拒绝盲目重发。服务器重启可能令旧内存任务不可查询，已落盘结果仍可读取。

## 自动搜索

先离线生成不带轮转的配装，再读取实时动作目录，固定搜索输入与预算：

```sh
node tools/dps/scripts/gcsim-default-build.cjs generate \
  --team 菲林斯,伊涅芙,哥伦比娅,砂糖 --out .gcsim-runs/flins-build
curl -fsS 'https://caomao.wiki/v1/sim/action-catalog?characters=flins,ineffa,columbina,sucrose' \
  -o .gcsim-runs/flins-build/catalog.json
node tools/dps/scripts/gcsim-optimize.cjs prepare \
  --run .gcsim-runs/flins-build \
  --profile tools/dps/scripts/examples/flins-lunar-search.json \
  --catalog .gcsim-runs/flins-build/catalog.json \
  --out .gcsim-runs/flins-search
node tools/dps/scripts/gcsim-optimize.cjs run --search .gcsim-runs/flins-search
node tools/dps/scripts/gcsim-optimize.cjs report --search .gcsim-runs/flins-search
```

prepare 不提交；run 会真实提交服务器任务。本机生成、去重、选择与复测，服务器执行模拟。默认有候选数、任务数、时间和并发预算；未完成独立验证时不应将中间最高分当成已验证推荐。策略对照命令为 `node tools/dps/scripts/gcsim-policy-probe.cjs`，详见 [策略对照说明](docs/README-gcsim-policy-probe.md) 和 [兹白队说明](docs/README-gcsim-zibai-probe.md)。历史文档里的旧路径须按归档位置解释。

## 读取之前的结果

[历史实验索引](../../reports/gcsim-history/README.md) 保存迁入的完整配置、请求、任务、原始结果、摘要、图表和报告。它是历史档案，不是当前引擎的新计算，也不是可自动恢复的新搜索检查点。旧 input/state 内的源码哈希、绝对路径和原版本标识原样保留。

```sh
# 完全离线，不重写归档、不提交任务；每行一个结果摘要
node tools/dps/scripts/history-report.cjs
```

新实验写入根目录 `.gcsim-runs/`（已加入忽略规则），独立复测使用新目录，不覆盖历史档案。不要对归档目录运行会写回文件的 run/report 命令；读取原 report.md 或使用上面的只读索引。

## 测试与溯源

```sh
npm --prefix tools/dps test
```

四份原有 CLI 测试覆盖默认配装、比例单位、双暴配平、搜索、策略矩阵、远程协议、提交去重、恢复和结果统计；不调用真实服务器。Ysin 页面及其页面测试仍在原应用维护，不将 Vue 小程序搬入 Go 项目。

[migration-manifest.json](migration-manifest.json) 记录来源提交、每个迁入文件的路径与原始 SHA-256，以及迁移适配后的 SHA-256。Ysin 小程序仍依赖其默认配装模块，故原应用文件和源历史备份保留，没有从源仓库删除。未导入 `.gcsim-runs/kirara-def-audit-20260929/` 的旧 upstream 检出及临时锁。

迁移验证：39 个原有 CLI 用例通过；离线生成菲林斯/伊涅芙/哥伦比娅/砂糖的1000次、90秒请求成功；未提交新服务器任务。历史迁入24个目录、66份结果摘要；全部原始JSON及.gcsim逐字节一致。

## 本地模拟

已有本地gcsim二进制时，可以直接运行完整配置并保存输入、结果和摘要：

```sh
node tools/dps/scripts/gcsim-local.cjs --binary /path/to/gcsim \
  --config reports/zibai-optimization-2026-12-06/best.gcsim \
  --out .gcsim-runs/zibai-recheck
```

输出目录必须不存在。该入口不访问服务器。最新的 [兹白队32词条优化报告](../../reports/zibai-optimization-2026-12-06/README.md) 包含两批各5000次的本地复测、完整配装和实物词条分配校验。

## 可续跑的本地配队优化

只有一名指定角色和金数上限时，可用 [`roster_search.py --driver`](campaign/README.md#只给一名角色和预算自动挑选队友) 搜队友。程序比较不同三人组合，给入围队伍试配装和轮转，再对排名第一的四人做完整搜索。[安娜 4 金实测](../../reports/anastasya-search-2026-12-27/README.md) 包含自动选人和指定四人的对照。

已知四名队员时，可直接用 [`policy_search.py --team`](campaign/README.md#指定队伍比较每一金) 生成本地轮转。程序会根据角色尝试重击、瞄准、下落、战技再施放等动作，在大批量换武器前分批比较手法，再组合实测领先的开场与连招。[八队固定配装实测](../../reports/rotation-search-2026-12-13/README.md) 分开比较了扩充动作库和改进候选生成的收益。

[一金雷国队对照](../../reports/rotation-search-2026-12-26/README.md) 比较相同预算下的配装与轮转联合搜索，并附可直接复测的脚本。传入可选的 [`--bench`](campaign/README.md#加速粗筛和复选) 可复用本地模拟进程，独立验收仍交给 gcsim。

依赖稳定蒸发、融化或扩散的队伍可以[指定角色、伤害来源和目标元素](campaign/README.md#检查反应与元素底)，逐击复核附着机会，检查反向触发并试不同的切人顺序和等待帧数。[六队胜者复核与甘雨换人对照](../../reports/reaction-review-2026-12-14/README.md) 同时报告了反应稳定性与 DPS。

[长时任务与配置说明](campaign/README.md) 提供限定金计费、五件圣遗物校验、武器与轮转搜索、词条微调和独立复测。随附菲林斯三金、兹白三至六金两个可执行配置，以及[本地实验结果](../../reports/dps-campaign-2026-12-06/README.md)。

[兹白四至六金的双场景搜索](campaign/README.md#同时搜索循环命座与两种战斗时长) 将可组合循环、目录武器扫描及局部模型提案交给本地模拟器筛选。[本轮结果与训练样本](../../reports/zibai-456-search-2026-12-06/README.md)
