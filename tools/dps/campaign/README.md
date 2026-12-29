# 本地队伍 DPS 优化任务

启玄预览的 120 秒逐金实测、双向动作搜索、手机看板与离线复跑见 [实时逐金看板指南](live/README.md)。

[7.3.52 队伍搜索](field/README.md)使用独立的角色与装备目录、模拟器和验证数据。可查阅[七位主 C](https://caomao.wiki/?edition=field#view=changes)、[璃月与联动队](https://caomao.wiki/?edition=liyue#view=changes)的团队和个人 DPS、实投与预算内结果及逐场复现方法。

从仓库根目录运行，需要 Python 3.9+、Node.js 16.20+ 和支持所选角色的本地 gcsim。Python 只用标准库。可用项目要求的 Go 版本执行 `go build -o /tmp/kirara-gcsim ./cmd/gcsim`，也可把下面的二进制路径换成现有构建。Windows 示例和八队固定配装对照见[自动轮转搜索实测](../../../reports/rotation-search-2026-12-13/README.md)。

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

配置的 `profile` 指向基础队伍，`add` 在每个配装选项后追加候选。`layout` 中以 @ 开头的名称引用 `slots` 中的一个决策，各选项可以引用其他决策或直接写 GCSL。`slots.order` 能组合辅助顺序，同一套战技、爆发或普攻决策也能用于不同命座。每个决策的第一个选项组合成基线。有 `references` 时，程序会用这组决策重建各档上一轮的 GCSL 并核对正文。路径均相对 spec 文件。

### 加速粗筛和复选

给 `policy_search.py` 传入可选的 `--bench`，每个并发通道就能复用一个本地 `dpsbench` 进程。请在同一工作区编译两个程序。下面的示例搜索一金雷电将军、行秋、班尼特、香菱，实测和对照见[雷国队迭代报告](../../../reports/rotation-search-2026-12-26/README.md)。

```powershell
New-Item -ItemType Directory -Force -Path .gcsim-runs/bin | Out-Null
go build -o .gcsim-runs/bin/gcsim.exe ./cmd/gcsim
go build -o .gcsim-runs/bin/dpsbench.exe ./cmd/dpsbench
python -B tools/dps/campaign/policy_search.py --binary .gcsim-runs/bin/gcsim.exe --bench .gcsim-runs/bin/dpsbench.exe `
  --team raidenshogun,xingqiu,bennett,xiangling --gold-range 1,1 --out .gcsim-runs/raiden-1 `
  --workers 7 --screen 12 --select 192 --verify 1200 --investment-limit 96 --rounds 4 --width 3 --seed 96421 --reaction-trials 0
```

- 同一阶段、同一时长的候选共用一组模拟种子，粗筛与复选分别采样。两阶段每批最多 10,000 场。独立验收、逐击反应检查和对照仍使用 `--binary` 指定的 gcsim。省略 `--bench` 时全程用 gcsim。
- 示例用 `--reaction-trials 0` 只检查胜者的蒸发表现。去掉此参数后，检查未通过时会自动尝试替代手法。
- 常驻模式的粗筛缓存还会核对 `dpsbench`、客户端和 `--seed`。两种模式的缓存不能混用。更改引擎、搜索程序或种子后请用新目录。续跑时可以改变 `--workers` 和 `--max-new-jobs`。
- 每个候选的两种时长各算一个任务。调度器先按候选顺序截取预算内的任务，在批内优先启动长战，空闲通道随时接下一场。完成的摘要按原顺序一起写入 SQLite。暂停、超时或模拟器报错时，保留同批其他已完成的场景。续跑补齐两种时长才计分。

上例的两份独立验收脚本保存在 `.gcsim-runs/raiden-1/reactions/gold-1/`，逐场景 DPS、蒸发率和配装见 `.gcsim-runs/raiden-1/report.json`。可把该文件作为 `--seed-plans` 的输入，在新目录里继续搜索。

### 从低金方案搜索高金

下面的命令从兹白队历史报告读取投资、配装、循环和 DPS，搜索八金与十二金预算。新搜索会用当前引擎重新给种子评分。输入报告按角色名、装备名和动作选项解码。新报告的 `investmentSeeds` 按每个实际金数保留多条不同投资路线，可以直接作为下一次搜索的输入。旧版报告读取 `selection` 中的入围方案。

```sh
python3 -B tools/dps/campaign/policy_search.py \
  --spec tools/dps/campaign/profiles/zibai-456.json \
  --binary /tmp/kirara-gcsim --caps 8,12 \
  --seed-plans reports/zibai-456-search-2026-12-06/report.json \
  --investment-limit 96 --width 3 --out .gcsim-runs/zibai-8-12
```

也可把手头的低金方案写成 JSON 数组交给 `--seed-plans`。未填写的角色、配装和动作使用当前队伍基线。两种场景的均值可写成 `"means": [短战DPS, 长战DPS]`，只有综合 DPS 时可填 `dps`。历史分数用于选取同金数的种子，每条入选种子在本轮重新粗筛。

从旧队伍报告迁移时，程序按角色名取交集，保留共有角色在目标配置中可用的命座、武器、圣遗物选项和合法词条。新队员使用目标队伍起点，轮转也使用目标队伍的动作库。预算按目标配队重新计费，源队分数只用来安排试验顺序。可重复传入 `--seed-plans`，分别从多份报告或手工方案中选择种子，再在目标队伍中统一复测。

### 只给一名角色和预算，自动挑选队友

在根目录编译上文的两个本地程序。下面以安娜 4 金为例，不需要预设另外三人、配装或循环。

```powershell
python -B tools/dps/campaign/roster_search.py --driver anastasya --gold 4 `
  --bench .gcsim-runs/bin/dpsbench.exe --binary .gcsim-runs/bin/gcsim.exe `
  --workers 7 --out .gcsim-runs/anna-4
```

1. [组队粗筛](roster_search.py)从模拟器角色目录取候选，每种元素的旅行者只取一位，队伍中至多有一位旅行者。每名候选先与另外两人随机搭配 5 次，去重后用队伍起始装备试两种开场。超预算的阵容跳过，剩余预算轮流集中在不同角色命座上。每个方案短战和长战各跑 1 场。
2. 保留分数靠前的两队，逐个替换三位队友，每个位置试遍仍可用的角色。重复两轮。前 12 队再用六种辅助顺序和不同站场动作复选，每个场景 4 场。这里的分数只用来筛队。通常指定角色在辅助之后出场。米提亚可先开过载炉心，在其他角色行动时积累信标。
3. 前三队各跑一次小规模的 `policy_search.py --team`，重新比较武器、圣遗物、命座和动作。胜出的四人再从头执行完整默认搜索，允许其他队员站场。只传入四个名字、预算和运行参数，不传粗筛配装或分数。

米提亚的队内搜索可以在开场、第一名或第二名辅助行动后长按 E，比较首段重击的松手时间、Q 前后重击次数、瓦列里直接接特殊重击和砂糖二次扩散。支援后回场可再等 15 至 75 帧。搜索只调整按键和等待时间。信标发数由模拟器决定，米提亚与瓦列里的战技产球沿用角色默认值。[四金复测](../../../reports/mitya-search-2026-12-27/README.md)区分了自动选队、指定队友和定向调轴。

看 `scout.json` 中的 `stages`、`finalists` 和 `previews` 了解筛选过程。正式成绩取 `winner`，实际花费见 `spentGold`，完整报告和检查点默认在 `team/`。最终判断采用预算内双场景均值。相同命令会重建粗筛排名，再续跑各队的检查点。更改角色、预算、种子或搜索设置时请换目录。

默认只对短搜第一名做完整搜索。使用 `--promote 3 --full-teams 3` 可为前三队分别执行完整搜索，比较复测后的均值。短搜排序对应 `team/`、`team-2/`、`team-3/`，最终排名见 `scout.json` 的 `fullTeams`，胜出目录见 `winner.folder`。保持其余输入不变可以增加 `--full-teams`，沿用已完成的检查点。该值最小为 1，最大为 `--promote`。

`--scout-only` 仅运行前两步，可省去 `--binary`。`--passes` 调整最初搭配次数，`--width` 和 `--rounds` 控制换人范围，`--shortlist`、`--promote` 控制复选和队内试搜的队伍数。设 `--promote 1` 可以直接对复选第一名做完整搜索。粗筛用初始配装、少量动作和有限样本，可能漏掉依赖特定装备或站场手法的队伍。实测见[安娜 4 金搜索对照](../../../reports/anastasya-search-2026-12-27/README.md)。

### 指定队伍，比较每一金

```sh
python3 -B tools/dps/campaign/policy_search.py \
  --team zibai,linnea,columbina,xilonen --gold-range 4,48 \
  --seed-plans reports/zibai-456-search-2026-12-06/report.json \
  --binary /tmp/kirara-gcsim --hours 24 --near 5 --out .gcsim-runs/xilonen-range
```

`--team` 接受四个模拟器英文角色键，默认范围为 0 至 48。范围模式开放限定角色零至六命和目录中适用的四、五星武器，遵守 `owned` 约束。也可以用 `--spec 队伍配置 --gold-range 最低,最高` 指定自己的轮转和圣遗物起点。

#### 自动轮转如何起步

- 安娜的 `glory-前段-间隔-收尾` 按普攻输入次数命名。例如 `glory-9-3-3` 表示开大后打 9 次普攻，每两次裁灭间打 3 次，第三次后补 3 次。长按战技后，大招未就绪且冷却不足 90 帧时可以先用至多两次普攻等球。原 `glory` 仍可用。奥黛塔可单独打两次战技，阿罗夏的 `EQ-N1` 到 `EQ-N3` 仅在爆发可用时补普攻。
- 星反应队的通用模板增加炉火融炼之心和冰系肇史之遗。冰系星反应输出可比较攻攻暴伤、充攻暴伤等主属性。沿用每人最多 32 条、双暴最多 24 条和五件分配校验。大量站场连招只取至多 6 个代表开场。换装后每轮最多用已有微调预算的三分之一，分别复测辅助手法、站场动作及两者的组合。
- 上例及叶洛亚版本沿用各自的专用配置。菲林斯、伊涅芙、哥伦比娅、砂糖齐队时会优先试用 [flins.json](profiles/flins.json) 的四条轮转，包括交替开大和一轮内多次切回砂糖。调整输入顺序仍能匹配这些队伍。
- [team_inputs.py](team_inputs.py) 为其他队伍保留 24 种出场顺序，先试辅助铺场、主输出收尾。如果多名角色适合站场，会轮流尝试。那维莱特、阿蕾奇诺和雷电将军还可提前放战技，按六种顺序切换三位队友后再回场。原来的 `EQ`、`QE`、`E`、`field` 和 `extended` 仍可用在种子中。
- 队里有行秋或夜兰时，`-wave` 选项会在辅助动作结束后检查角色仍在场且协同爆发仍有效，再补一次普攻。常规辅助还可比较 `QA-EA`、`EA-QA` 和 `A-QA-EA`，其中 E 是战技，Q 是爆发，A 是有条件的普攻。入场普攻要求技能可用且协同爆发仍在，离场前也可利用切人冷却补一次普攻。带下落、退出特殊状态等专用动作的辅助保留完整动作块。
- 雷电将军、魈可试按爆发剩余时间决定站场时长。雷电将军的 `burst-N4D` 还会在爆发临近可用时用至多四次普攻接球，爆发期间尝试四段普攻接冲刺，剩余时间不足或无法冲刺时用普攻收尾。阿蕾奇诺可试按生命之契比例决定是否继续普攻。原有定长连招仍参与搜索。
- [action_blocks.py](action_blocks.py) 读取仓库生成的 [动作](../../../ui/packages/docs/src/components/Actions/character.dm.json)、[参数](../../../ui/packages/docs/src/components/Params/character.dm.json) 和 [状态字段](../../../ui/packages/docs/src/components/Fields/character.dm.json)。连招及其前置条件由角色规则补充。例如那维莱特在至少有三滴源水之滴时才重击，玛拉妮移动到三层后撕咬，流浪者在切人前退出浮空。搜索只调整选定的玩家输入，不把碰撞、命中数或产球数当成可调收益。
- 这些候选不能穷举所有队伍和命座的最优循环。没有专用规则的角色沿用通用动作。报告中的 `rotation` 是选项名，完整动作以 `checkpoint.sqlite3` 的 `jobs.config` 为准。可以设置环境变量 `GCSIM_BINARY` 指向本地模拟器并运行 `python3 -B -m unittest discover -s tools/dps/campaign -p 'test_*.py'`，检查代表队伍是否打出关键伤害并能多次切人。

#### 检查反应与元素底

重新编译 `go build -o .gcsim-runs/bin/gcsim-reaction.exe ./cmd/gcsim` 后，`policy_search.py` 可复核蒸发、融化和扩散。只检查一套固定配装时使用 `--reaction-only`。示例在 Windows PowerShell 下运行。

```powershell
$binary = ".gcsim-runs/bin/gcsim-reaction.exe"
python -B tools/dps/campaign/policy_search.py --binary $binary --out .gcsim-runs/arlecchino-reactions --team arlecchino,bennett,kaedeharakazuha,yelan --reaction-only --reaction "vaporize:arlecchino:pyro:Normal *@0.8" --reaction "swirl-onfield:kaedeharakazuha:pyro@0.8" --screen 32 --select 120 --verify 600
```

- `--reaction` 采用 `类型:角色:元素[:伤害来源][@最低反应率]`，可重复指定，需要同时满足。蒸发和融化填触发攻击的元素，扩散填希望扩到的元素。来源用引擎中的技能名称，区分大小写，支持通配符。省略时匹配所有来源。例如 `vaporize:hutao:pyro:Charge Attack`、`melt:ganyu:cryo:Frostflake Arrow*`、`swirl:sucrose:any`、`swirl-onfield:jean:hydro`。最后一种只统计角色在场时的风附着。
- 未指定目标时，[自动规则](reactions.py)识别部分常见手法，包括胡桃重击、甘雨霜华矢、香菱旋火轮、玛拉妮三层撕咬和部分风辅助。风辅助默认检查是否扩到任意可扩散元素。混合反应、指定双扩、指定主输出等情况请显式指定，显式目标覆盖自动规则。生效目标见 `manifest.json` 的 `reactionReview.goals`。`--reaction off` 关闭复核。旧模拟器缺少 `-reaction-trace` 时自动模式提示并跳过，显式要求复核则报错。
- 默认每项目标的反应率至少 80%。`--reaction-min-count 3` 要求每 90 秒至少 3 次符合条件的附着。`--reaction-pass 0.8` 要求两个场景分别至少 80% 的场次同时达到所有目标和最低次数，各目标汇总率也要达标。这些是可调的筛选口径。缺少附着机会时 `rate` 为 `null`，该项未通过。
- [逐击记录](../../../cmd/gcsim/reaction_trace.go)来自同一次 DPS 模拟。蒸发、融化的 `rate` 以指定角色、元素、来源中实际通过附着冷却并造成伤害的命中为分母。`hitRate` 包括未附着的伤害命中，`amplifiedDamageShare` 是已增幅命中的实际伤害占比。扩散按风附着统计，包含零伤害附着。同击双扩只算一次成功，`swirlElements` 分元素列出。空扩与只扩到别的元素分别计入 `noSwirl` 和 `otherSwirl`。
- `outcomes` 区分空底、同元素底和其他底。`oppositeBetweenByActor` 只统计同一敌人两次关键附着之间触发反方向蒸发或融化的角色。`nextAfterOpposite` 记录这些区间内下一次关键附着是否已经恢复，`successToOwnAura` 统计上一击增幅、下一击打在同元素底上的次数。`example` 保留一场的随机种子、帧号和元素底。各计数汇总整个场景的所有迭代，`longestMisses` 是单场、单目标最长连续漏反应次数。频繁反向触发值得复核，单次反向触发未必损失关键伤害。
- 检查未通过时，[手法搜索](reaction_search.py)固定配装，默认最多试 `--reaction-trials 16` 条新脚本，设为 0 只检查。候选会改变顺序、切人前的普攻、爆发衔接或在缺底时等待 1～24 帧。初筛沿用 `--screen`，最多三条按 `--select` 和复测次数的三分之一取较小值复选，复选次数不高于初筛就跳过复选。达标方案优先比较 DPS，分差在一个合并标准误内时优先场次达标率。全部未达标时也复测最接近的一条供诊断。候选占用额外模拟任务，计入 `--max-new-jobs` 和 `--hours`，支持断点续跑。逐击文件按场景临时落盘，长战大样本需预留磁盘空间。
- 自动配队中，香菱、班尼特搭配行秋或夜兰，且有其他站场角色时，旋火轮蒸发复核也会比较水系辅助与班尼特的出场顺序、穿插普攻的时机和香菱先爆发再放锅巴的组合。每个候选沿用原配装和动作的可用性检查。
- `--reaction-only` 默认使用起始方案，也可用 `--seed-plans` 传入一条兼容方案。结果见 `report.json` 的 `reactionReview` 和 `reactions/fixed/` 的完整脚本。正常逐金搜索会检查每档独立复测的全部方案，另对该档第一名做固定配装的手法复核。`exactGold` 的方案含 `reactionChecks` 和 `passesReactions`，`reactionReview` 按实际花费记录原脚本与替代脚本。`budgetGold` 中的 `reactionLeader` 单列预算内复测达标的最高综合 DPS，未找到时省略。`source=alternative` 时按 `scripts` 读取替代脚本，`rankAtSpend` 指向原配装。原 DPS 排名和 CSV 保留。非逐金 `--spec` 在 `caps` 下复核各预算的均衡胜者。

参见[上一轮胜者与甘雨换人对照](../../../reports/reaction-review-2026-12-14/README.md)。如果需要检查完整时序，可单独运行 `gcsim -c input.gcsim -out result.json -reaction-trace new-trace.jsonl`，指定不存在的跟踪文件。每行对应一场，`frame` 是命中时的模拟帧，`before` 是反应消耗前的元素底，未附着的伤害命中没有 `applied` 标记。

#### 金数与搜索预算

每个金数表示**预算上限**。例如限额 32 金时，花费 31 金的配置仍可入选。搜索从队伍的最低可行花费开始，分别优化每个实际花费档的手法、套装、武器和主副词条。初筛与复测按剩余时间和档数分配。排名时比较预算内所有已测方案，同分优先较省金的配置。默认展示前五条投资路线，同时保留恰好花完该预算的入围方案，方便比较五金叶洛亚队三位限定角色各自二命的收益。

`report.json` 的 `budgetGold` 按预算上限给出可用方案，引用 `exactGold` 中的实际花费和名次。后者保存完整配装、动作和分数。预算高于队伍可花费的最大值时，继续沿用已有最优方案。低于成队成本的档位标为 `unreachable`。初筛与独立复测分别标记为 `screened` 和 `verified`，待测为 `pending`，已尝试的轮转均无效为 `no-valid-rotation`。

`budget-dps.csv` 每个预算一行，分别列出最高双场景均值、最高 90 秒有掉球 DPS、最高 180 秒无掉球 DPS，以及对应方案的实际花费。这三项分别取预算内最高值，均值始终取同一方案的两场景得分。`ranking.csv` 按均值排名，列出预算上限、实际花费、每套配置的两场景 DPS 和距预算第一的差值。`gap95HalfWidth` 是均值差的近似 95% 抽样误差半宽。

默认单次限时 24 小时，初筛按档先行落盘。范围模式中 `--investment-limit` 是每档新增投资以及每轮联合调优各自的候选上限，默认 512，调度器按剩余时间下调。到时保留报告与 SQLite 检查点，重复原命令可续跑；`--max-new-jobs` 可用于短时测试。实际覆盖与精度取决于动作库、圣遗物选项、机器吞吐和模拟预算。

范围搜索用每档约四分之一的模拟额度比较手法和同价武器。投资初筛后先固定配装，在领先投资路线间轮流试跑。试跑上限取本档投资候选上限、该对照额度的三分之一和 `16 × --width` 三者中的最小值。实际安排的试跑从武器额度扣除。投资候选上限降至 1 时跳过这一步。

[轮转生成器](rotation_search.py) 按批次使用实测分数。单条起始配置通常每批试 8 个新方案。更换免费装备后，最多先重试同投资下两条高分手法，重新模拟计分。已有多份实测分数时，符合条件的队伍还会优先比较至多两条旋火轮蒸发手法，即使装备尚未改变。接着取前四个起点，再交替尝试剩余起点、单项改动、双项改动和交叉组合。行秋或夜兰队还会把一整套辅助顺序、穿插普攻和站场连招放在一起试。每批结束后重新选择各条投资路线的领先者。交叉时只在完全相同的配装上，从综合分靠前或短战、长战表现好的其他循环中交换完整的动作块。候选按展开动作、折叠命座条件后的模拟输入去重，脚本里的动作前置检查随块保留。

`report.json` 的 `rotationScreen` 按实际花费和批次记录计划试跑数 `scheduled`、完成双场景的有效数 `measured`、无效数 `invalid`、该档粗筛最高综合分 `before` 和 `after` 以及当时领先的 `rotation`。如果暂停时两种场景只完成一种，该方案暂不计入有效数。粗筛分数只用于安排后续搜索。升级代码后请为新搜索指定新目录，可用 `--reuse-screen` 读取同引擎、同输入的粗筛缓存。

接着固定优胜方案的命座、圣遗物和轮转，在同一套配置上为每个角色实测同价武器。每个位置保留双场景均值最高的两件，组合试验最多 16 套。如果按单项得分推算的首选组合换掉了至少两把西风武器，且相应角色有充能沙可换，先实测首选组合和相近的整队组合。再选出实测第一名和剩余西风最少的组合中得分最高者。对其中换掉至少两把西风的组合，轮流为一人或两人试充能沙，至多占一半组合名额，剩余名额继续试武器。

若还有额度，通常在获胜组合上重新比较各位置。若该组合仍有西风，而充能沙试验中有组合用更少的西风、并为上述持有者都配了充能沙，第二轮会从这些组合中得分最高者出发，给依赖队友供能的武器一次实测机会。原领先方案仍保留在排名中。

联合调优轮流比较套装、主副词条模板、武器、手法和词条转移。对于同一投资路线中测过的武器，还会尝试同时换用充能沙或换回其他沙漏，交替比较单人变化和队友一起调整的方案。这些组合都占用原有候选名额，使用队伍配置里已有的合法词条模板。

从第二轮起，若当轮至少有 24 个名额，最多留出八分之一给刚胜出的配装微调充能。常规微调固定套装和主词条，依次尝试将一名角色的 4、2 或 1 条充能副词条转为攻击力百分比、精通、暴击率或暴击伤害。每个方案都要通过逐件分配检查，再用短战和长战实测判断是否值得换。可行方案不足时，余下名额继续做常规联合调优。

自动配队中有行秋或夜兰时，最后一轮会先从这部分名额中试精通沙。使用攻击沙或充能沙的火系角色保留火伤杯，比较带充能副词条的暴伤冠方案和偏伤害的暴击冠方案。若多人符合条件，还会一起试换。原充能沙的角色优先保留充能副词条，有绝缘之旗印可选时会再试绝缘套。换装后再试同投资下至多两条其他高分手法。此项不改变限定金预算和有效副词条总数。

最后一轮从本轮候选上限中留出至多八分之一的名额，每条领先投资路线最多预留四个，优先在调优后的配装上重试轮转起点。每次比较都沿用两个战斗场景，只有两边都跑完的候选才能参与排名。

`report.json` 的 `weaponScreen` 按实际花费和对照起点记录各位置的同价候选数（`eligible`，含原武器）、双场景有效实测数（`measured`）、无效轮转数和武器排名。`combined` 记录多位置组合的实测数量。短跑按角色轮流取样，实测数可小于候选数。单位置覆盖完整仅描述该起点下的武器对照。

新档位会优先尝试延续低花费档中复测均值最高的方案，保留其轮转、圣遗物和已购武器，尝试提高精炼或给其他队员换上队伍配置中列出的限定武器。其余名额继续探索跨路线组合。在已有完整报告的目录上运行 `python -B tools/dps/campaign/gold_range.py 运行目录`，可用归档实测方案重新生成预算排名和曲线数据。

```json
[
  {"members":{"zibai":{"weapon":"lightbearingmoonshard","refine":1}}, "dps":239000},
  {"members":{"columbina":{"cons":2}}, "means":[278903,284172]}
]
```

程序从最低可行花费逐金向上搜索。每档保留 `--width` 条不同的实测投资路线，从这些起点合并相容的购买、直跳允许的命座与精炼档、尝试适配开局，或挪出一至两金重新分配。另从恰好花完该档预算的合法组合中抽样。共享的角色本体、命座和同一持有者的同名武器只按较高档计费。`--investment-limit` 控制每个实际金数在投资阶段最多提出多少个新配置，默认 96。已有种子、后续装备和动作搜索、选拔及复测另计。需要控制整次运行量时使用 `--max-new-jobs` 或 `--hours`。`--gold-range 0,48` 会输出 0 至 48 金的逐金结果，默认运行时限为 24 小时。

默认允许重新分配。规划已有账号时，可在 spec 中填写例如 `"owned": {"zibai": {"cons": 1, "weapon": "lightbearingmoonshard", "refine": 1}}`。这会锁定兹白的命座下限及该角色携带的武器和最低精炼，约束同样适用于目录扫描与后续微调。高命动作与可选命座仍由队伍 profile 和 spec 定义。

武器按同一把武器每级精炼的 DPS 收益近似相等来剪枝。保持角色、其余装备和整套循环完全相同，批量扫描时实测区间两端，再分别为短战和长战线性插值。逐金搜索时，如果已实测两个较低精炼，也可以按最近两档的斜率推算中间档。扫描到该配装预算允许的最高精炼时仍会实测。预算内有望取得短战、长战或均衡第一的估算方案会再交给 gcsim 评分。首次获得武器、换武器或同时改变其他条件均需独立评价。报告的 `refinementPruning` 记录每阶段估算数、复测数及复测结果。最终排名使用模拟实测值。

不使用范围模式时，投资搜索之后，程序逐项改变辅助顺序、站场动作、装备和主词条。每轮每个起点的 12 个额外轮转名额中，最多 8 个用于交叉和双项改动，其余随机抽取。它在领先配装与最低金数配装上筛选对应类型的四、五星武器，再调整配套词条和手法。词条移动需通过逐件实物检查。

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
