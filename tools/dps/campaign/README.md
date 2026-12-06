# 本地队伍 DPS 优化任务

从仓库根目录运行，需要 macOS 或 Linux、Python 3.9+、Node.js 16.20+ 和支持所选角色的本地 gcsim。Python 只用标准库。可用项目要求的 Go 版本执行 `go build -o /tmp/kirara-gcsim ./cmd/gcsim`，也可把下面的二进制路径换成现有构建。

## 启动与续跑

菲林斯、伊涅芙、哥伦比娅、砂糖的三限定金搜索可以直接运行。

```sh
python3 -B tools/dps/campaign/run.py \
  --profile tools/dps/campaign/profiles/flins.json \
  --binary /tmp/kirara-gcsim --preset experiment \
  --out .gcsim-runs/flins-3
```

下例为兹白、莉奈娅、哥伦比娅、叶洛亚搜索四档预算。后台进程按实际耗时最多运行约八小时，每次完整模拟结束时检查时限，搜索提前完成时自行退出。

```sh
mkdir -p .gcsim-runs
nohup python3 -B tools/dps/campaign/run.py \
  --profile tools/dps/campaign/profiles/zibai.json --caps 3,4,5,6 \
  --binary /tmp/kirara-gcsim --preset overnight --hours 8 \
  --out .gcsim-runs/zibai-overnight > .gcsim-runs/zibai-overnight.log 2>&1 &
```

原命令可继续未完成的工作。日志需要接续时把 `>` 改成 `>>`。也可用 `--max-new-jobs 50` 每次只增加 50 次模拟任务。Ctrl-C 或 SIGTERM 会等待当前批次写入检查点，随后退出。若进程被强制结束，恢复时仅需重算尚未记入数据库的批次。输出目录有进程锁。单次 gcsim 超时默认 600 秒，模拟失败的输入保存在 `failed.gcsim`，可按需加长 `--timeout` 后继续。

配置、预设、程序、数据目录或模拟器二进制内容变化后，请使用新的 `--out`。绝对路径不参与二进制身份校验。SQLite 检查点逐批保存 GCSL 和结果摘要，独立复测与长时测试还保留原始结果。

## 优化方法

1. **固定基线。** 在同一次任务中，用相同引擎和敌人条件计算配置文件各轴的第一个选项。比较天赋、词条或手法时，历史远程分数只用来定位种子配置。
2. **先算投入和实物词条。** 限定五星角色花费等于命座加一，限定五星武器花费等于精炼数。四星和精一常驻五星武器花费为零。角色名、武器类型和稀有度来自仓库目录，常驻名单见 `model.py`。每人最多 32 条有效词条，其中双暴最多 24 条。每组沙杯冠和副词条先生成五件分配，每件有四种副词条、共九次词条记录，单项至多六次，主副词条互斥。模拟按平均档位加入有效词条，凑足实物的其他词条不计入面板。
3. **联合粗筛。** 枚举预算内配置文件列出的命座、限定武器与轮转，先用基线圣遗物和起始免费武器计算。对各预算领先的若干组合，逐轴更换免费武器、套装、沙杯冠及词条方案、命座或轮转。每轮都从已测池里重新选领先方案，较低预算的配置也有资格赢得高预算档。
4. **细调副词条。** 保持套装、主词条和总词条数，一次在一名角色的两种属性之间转移 1、2 或 4 条。可转入的属性取该角色模板的并集。每个新组合都会重新检查实物分配，排名依据固定时长的队伍平均 DPS。技能冷却、换人和能量等待都计入战斗时间。
5. **把选择和验收分开。** 入围者先按较多迭代重新排序并锁定各档胜者，再跑两批独立 90 秒模拟和一批 180 秒无敌方掉球模拟。输出记录单批均值、中位数、充能与体力等待。两批均值合并后的近似 95% 区间只反映模拟抽样误差。
6. **拆开看收益。** 锁定胜者后，每次只把一名角色的一把武器、一个命座档、一套圣遗物、一个主副词条方案或整段轮转恢复到基线，重跑仍在预算内的对照。每项差值都以完整胜者为参照，武器、词条和手法之间的相互作用会进入各自的差值。

| 预设 | 每候选粗筛 | 每档保留 / 最多扩展轮数 | 词条转移步长 | 每档入围 / 选拔迭代 | 锁定后 90 秒复测 | 180 秒无掉球 |
|---|---:|---:|---|---:|---:|---:|
| `experiment` | 60 | 2 / 3 | 2 | 3 / 400 | 2 × 1,000 | 500 |
| `overnight` | 250 | 6 / 8 | 4 → 2 → 1 | 8 / 1,500 | 2 × 5,000 | 2,000 |

## 添加配队或改变预算

复制一个 `profiles/*.json`。四名角色在 `team` 里的顺序就是建队顺序。每人填写角色键、允许命座、武器、套装和若干合法的圣遗物起点。武器默认四星精五、五星精一，`lightbearingmoonshard@2` 表示精二朏魄含光，按两把限定武器计费。每个圣遗物起点用 `mains` 给出沙、杯、冠，`rolls` 给出各副词条的有效条数。`sets` 接受有五星部件的四件套。快捷名请使用仓库 UI 数据的英文键。

`active` 指定开场角色。`blocks` 保存可信的 GCSL 动作块，`rotations` 把块组合成循环，重复块名即可重复一段手法。两个示例都固定全员 90 级、基础天赋 10/10/10、四星角色六命。模拟为单个 100 级、10% 全抗目标，命中停顿开启，换人延迟 12 帧。`drops` 控制 90 秒场景中的敌方掉球，180 秒场景固定为零。

`caps` 是各档的限定金上限，可用命令行覆盖。若把菲林斯示例扩展到四金，同时需要在 JSON 的 `cons` 或 `weapons` 加入可以花掉这一金的选项。兹白示例已列出三名五星的零至三命，以及朏魄含光、岩峰巡歌、霜结的誓金枝和帷间夜曲。覆盖范围由这些选项、动作块、词条模板与搜索宽度决定。

## 查看结果

- `report.json` 包含基线、各档胜者、选拔分数、独立复测和长时结果。90 秒 DPS 为两批独立复测的合并均值。每档的 `controls` 列出逐项恢复基线后的均值和差值，对照的迭代数与选拔阶段相同。
- `cap-数字/best.gcsim` 可直接交给本地模拟器。旁边的 `build.json` 含命座、武器、套装、主副词条、逐件分配和轮转名称，另有三个压缩的引擎原始结果。`baseline/` 保存对应对照。
- `manifest.json` 保存实际任务配置、搜索参数、工具及二进制 SHA-256。`checkpoint.sqlite3` 中每行是一批完成的计算，可查询某个候选的完整输入。
- 运行 `python3 -B tools/dps/campaign/test_campaign.py` 检查预算、实物分配、词条转移、低预算继承、批次失败与恢复。两套实测结果见[本轮实验报告](../../../reports/dps-campaign-2026-12-06/README.md)。

## 同时搜索循环、命座与两种战斗时长

`policy_search.py` 用同一候选分别运行 90 秒有敌方掉球、180 秒无敌方掉球的单目标模拟。均衡方案按两个 DPS 的算术平均值排序，同时保留分别在短战和长战领先的方案。两种条件各占一半权重，可直接查看两列原始分数。输入包括上一轮各预算的胜者，输出包含相同条件下的基线复测。

```sh
python3 -B tools/dps/campaign/policy_search.py \
  --spec tools/dps/campaign/profiles/zibai-456.json \
  --binary /tmp/kirara-zibai-456-gcsim \
  --out .gcsim-runs/zibai-policy-new --workers 3
```

中断后重复原命令。用 `--hours 8` 或 `--max-new-jobs 100` 控制本次工作量，`--workers` 控制同时运行的模拟进程数。`--screen`、`--select`、`--verify` 设置每批迭代数，默认分别为 32、600、3,000；90 秒验收独立跑两批。`--rounds`、`--width`、`--finalists` 分别控制组合扩展轮数、每档搜索宽度和各排名进入选拔的数量。使用 `--reuse-screen 旧任务目录` 时，只读取同一引擎下配置全文、迭代数、时长均一致的粗筛结果。正式选拔和验收使用新任务自己的批次。

配置的 `profile` 指向基础队伍，`add` 在每个配装选项后追加候选。`layout` 中以 @ 开头的名称引用 `slots` 中的一个决策，各选项可以引用其他决策或直接写 GCSL。`slots.order` 能组合辅助顺序；同一套战技、爆发或普攻决策也能用于不同命座。每个决策的第一个选项组合成基线。有 `references` 时，程序会用这组决策重建各档上一轮的 GCSL 并核对正文。路径均相对 spec 文件。

程序先测试预算内的初始投资与数套有机制依据的开局，再逐项改变辅助顺序、站场动作、装备和主词条；另外抽取整套随机轮转，以便跨过单项不占优的组合。它会在领先配装与最低金数配装上逐把筛选仓库武器目录中对应类型的四、五星武器，再调整配套词条和手法。词条移动仍需通过逐件实物检查。

最后的局部加法模型使用同一起点的两条单项对照。若装备 A 在该起点提高 5,000 DPS，轮转 B 提高 2,000 DPS，就为同时更换 A、B 的候选预测 +7,000 DPS。它分别预测 90 秒与 180 秒，然后交给模拟器验证新组合的实际收益。排名只用实测值。

- `report.json` 的各档结果包含均衡、短战、长战胜者、同档基线和“只改装备／只改循环”的对照。多个排名选中同一配置时共用一份结果。每个输出目录都有 `best.gcsim`、`long.gcsim`、`build.json` 和原始复测结果。
- `features.json` 列出四人各自的命座、武器、套装和词条选项，以及生成轮转的决策。`candidates.jsonl.gz` 每行的前 16 个索引按角色顺序对应上述四个配装维度，最后一个索引选取 `rotationIndices`；其中每项再索引对应的 `choices`。两项 `screenMeans` 分别为 90 秒、180 秒的模拟均值。这些标签可以直接用来训练小模型。选拔、验收和局部模型对新组合的预测单独保存在报告中。
- 运行 `python3 -B tools/dps/campaign/test_policy_search.py` 检查组合轮转、限定武器计费、组合提案及检查点复用。


要比较同一金数下的不同投资，可以在完整搜索后运行下列命令。程序按限定角色命座与限定武器分组，从每组已测试的配置和循环里选拔，随后独立重跑。它还会验证通往最高预算胜者的中间方案，便于沿用已获得的武器和命座。

```sh
python3 -B tools/dps/campaign/compare_spends.py \
  --spec tools/dps/campaign/profiles/zibai-456.json \
  --search .gcsim-runs/zibai-policy-new \
  --binary /tmp/kirara-zibai-456-gcsim --out .gcsim-runs/zibai-spending-plans
```

[兹白四至六金实测报告](../../../reports/zibai-456-search-2026-12-06/README.md) 收录逐档配置、循环和可用于训练的小模型数据。

兹白一命及以上另有专门的五次强化战技搜索。它将各档优选装备移植到一命、二命或三命的合法花费组合上，比较开场直接强化 E 或先 Q 再强化 E、不同普攻段数、辅助行动和武器。选拔结束后固定整套装备和后续循环，仅移除开场额外 E 再复测，分别输出 `five-180.gcsim` 和 `four-180.gcsim`。下例可复现实验与逐帧命中核对。

```sh
python3 -B tools/dps/campaign/zibai_c1.py \
  --spec tools/dps/campaign/profiles/zibai-456.json \
  --search .gcsim-runs/zibai-policy-new --binary /tmp/kirara-zibai-456-gcsim \
  --out .gcsim-runs/zibai-c1-new

python3 -B tools/dps/campaign/zibai_strides.py \
  --config .gcsim-runs/zibai-c1-new/cap-4/five-180.gcsim \
  --binary /tmp/kirara-zibai-456-gcsim --samples 32 --out .gcsim-runs/zibai-c1-frames
```
