# Kirara Sim 实时逐金看板

[线上看板](https://caomao.wiki/) · [更新速览](https://caomao.wiki/#view=changes) · [逐金排行](https://caomao.wiki/#view=rank) · [运行记录](https://caomao.wiki/#view=runs)

新建任务使用 [7.3.52 启玄规则](../../../../character_imports/7.3.52/README.md)。已归档的 7.3.50 实测仍保留原版本与结果。看板按记录中的蝶影层数上限计算满影率，分别兼容新版三层和旧版四层。

本目录用于 120 秒单体实测。阵容和入队理由见 [roster.py](roster.py)，58 支队伍、14 位站场角色，共 2,037 个逐金档。每个金档可单独换队内投资、武器、圣遗物与手法。前端在 [dashboard](../../dashboard/)，Go 观测器在 [cmd/dpsbench](../../../../cmd/dpsbench/)。

## 快速验证

从仓库根目录运行。需要 go.mod 指定的 Go 版本、Python 3.10 或更高版本。模拟与导出只使用 Python 标准库。下文使用 POSIX shell 的路径，Windows 可使用对应的 .exe 文件和 PowerShell 路径。

```sh
base=.gcsim-runs/live-example
mkdir -p "$base"
go build -o "$base/dpsbench" ./cmd/dpsbench
export KIRARA_BENCH="$PWD/$base/dpsbench"
python3 -B -m tools.dps.campaign.live.catalog
python3 -B -m tools.dps.campaign.live.run \
  --binary "$KIRARA_BENCH" --out "$base/results" --public "$base/assets" \
  --teams ink,frost --through survey --workers 2 --hours 1 --limit 2
```

该例完成两个档位后暂停。去掉 `--limit` 和 `--teams` 再运行可补全所有队伍。每条通道持有一个独立模拟进程。数据从标准输入输出按行传输，不需要启动 Web 服务。也可用 `go test ./cmd/dpsbench`、`python3 -B -m unittest discover -s tools/dps/campaign -p 'test_live*.py'` 和 `node --test tools/dps/test_dashboard.cjs` 做回归检查。设置 `KIRARA_BENCH` 后会实际复跑相应的集成测试。

## 计算口径

- 每场 120 秒，单个 100 级敌人，初始全抗 10%，卡肉开启，切人延迟 12 帧。伤害和动作时间由引擎结算。保留正常充能、技能冷却、体力、元素附着和反应限制。
- `energy every interval=360,361 amount=1;` 的随机区间右端不含 361，每 360 帧掉一颗基础 2 能量的无元素微粒。第 361 帧首次入账，第 6841 帧最后一次，7201 帧超出时间窗。每场实收 19 颗，前后台和充能效率按角色分别结算。
- 米提亚开炉和瓦列里的战技命中分别产 5 球、3 球，采用角色默认收球延迟。萍末、青枰、安娜丝塔夏和达妮卡的看板配置仍按首次命中 4 球、延迟 100 帧处理。终审另跑 5 球对照，保持配装、动作、敌方掉球和种子不变。特殊技能是否产球由角色模块处理。
- 限定五星角色入队计 1 金，每命另计 1 金。闲云、申鹤、神里绫华、甘雨、魈、胡桃的一命免费，零命至六命分别计 1、1、2、3、4、5、6 金。限定五星武器每阶精炼 1 金。四星和常驻五星角色免费满命，四星武器免费精五，常驻五星武器免费精一。武器 90 级，基础天赋 10/10/10。含 N 位限定角色、其中 K 位享受一命减免的队伍从 N 金排到 7N + 20 − K 金。
- 默认 90 级，从 8 金起最多一位 100 级，16 金起全队均可 100 级。以下上限按每个角色实际投入的正数副词条种类计算。3 至 5 种还需同时满足双暴上限、任意三种和任意四种的子集上限。每个方案都拆成五件，检查主副互斥、重复词条及强化次数。

| 有效副词条种类 | 0 至 11 金 | 12 金起 |
| --- | --- | --- |
| 1 | 与沙杯冠任一主词条冲突时 8，否则 14 | 同左 |
| 2 | 总计 20，单项 10 | 同左 |
| 3 | 总计 32，双暴 24 | 总计 36，双暴 28 |
| 4 | 总计 34，任三 32 | 总计 38，任三 36 |
| 5 | 总计 36，任四 34、任三 32 | 总计 40，任四 38、任三 36 |

在看板按角色、队伍、金数逐步选择。角色列表也包括只担任辅助的队员。各档显示四人命座、武器、精炼和实际金数。用 `#view=board&team=butterfly&g=5&alt=1` 可查看同档第一备选。带 `at` 参数的分享链接会核对该档时间，避免数据更新后误选另一套配装。

[同金方案](options.py) 先按复选结果锁定主案与最多两个备选，终审最多三个备选。优先改变四人的角色和武器八项花费，无法再找到新分配时比较同分配下的其他装备。首轮、分段组合、多轮进化、交叉复核分别取主案独立验证种子的前 48、96、128、256 场，重跑每个备选。百分比直接比较画面上的均值，同种子对照只比较场数一致的配对样本。备选即使领先也不会用验证分数改变选拔结果。

[规则和脚本](rules.py) 与 [独立审计](audit.py) 分开校验。榜单的「恰好花完」保留真实的非单调点，「预算内最高」可以少花，均显示实际金数。更高金数有时会迫使队员更换武器，也可能受到有限搜索或抽样误差影响。

## 从建档到交叉复核

| 阶段 | 扫描顺序 | 每案初筛 | 每案复选 | 锁定后独立复测 |
| --- | --- | ---: | ---: | ---: |
| survey 建档 | 低到高 | 2 | 12 | 128 |
| refine 分段组合 | 高到低 | 4 | 48 | 256 |
| deep 多轮进化 | 低到高 | 8 | 96 | 512 |
| review 交叉复核 | 高到低 | 10 | 160 | 1,024 |

```sh
python3 -B -m tools.dps.campaign.live.run \
  --binary "$KIRARA_BENCH" --out "$base/results" --public "$base/assets" \
  --through refine --hours 12 --workers 2
```

`--through` 会补齐指定队伍从首轮到目标轮的所有缺档。直接指定 `review` 可在一台机器跑完四轮。需要扩展动作搜索时，先完成 `refine`，按下节增加候选后再跑 `deep` 和 `review`。每轮沿扫描方向从相邻金档转移合法配置和手法，并在新预算下重算。不同通道可以并行计算不同队伍。

[动作组合器](composer.py) 组合起手、两段独立动作及长度、收尾、辅助顺序、二次进场和穿插普攻。辅助变体见 [support_moves.py](support_moves.py)。[反馈搜索](feedback.py) 根据关键攻击反应、前后半场开大次数及实际命中时的暴击溢出调整后续提案。

- AZ 表示普攻一次接重击，2AZ 表示普攻两次接重击。烟绯把 Q 内外的动作分开，比较 AZ、2AZ、混合动作、等待命中、缺水补普攻和第二次 E。统计 Q 内第二次 E 的释放、命中以及后续重击的蒸发，三者分开计数。
- 七支烟绯尼可队分别配萍末夜兰、夜兰行秋、萍末行秋、行秋青枰、夜兰砂糖、萍末砂糖、行秋砂糖。前四支可以固定另外三人，与班尼特队比较。后三支启用双魔导，检查单水循环能否覆盖两次 E 和后续重击。元素投影的伤害已经记在触发者名下，队伍总伤害只统计一次。
- 魈的八支队伍共 281 档。六命的常规触发需要至少两个目标。启玄另有一条路径，至少小合仪、处于爆发状态、风伤下落命中并消耗奋羽时，单体也能回一层战技并开启 60 帧自由施放窗口。前两次 E 检查窗口，第三次检查战技实际可用次数。真实引擎的 [单体与双体对照](../../../../cmd/dpsbench/xiao_test.go) 先耗尽战技再测试连续四次下落。只检查窗口最多接两次，允许使用返还的一层后，单体小合仪能连续四次接三 E。看板上首场 35 秒的事件用来核对动作，全程场均次数取自全部 120 秒复测。
- 胡桃一命优先尝试三次 3AZ，同时比较三次 4AZ、三组 2A 闪 2AZ 和一次 2A 闪后连续三组 2AZ。7.3.52 起蝶影上限与满层门槛均为三层。前三次重击逐个记录出手前影数，后续重击、体力取消和下落段单独处理。
- 甘雨冻结队记录冰伤命中前是否已有冻结，融化队按霜华矢和绽发的有效附着机会计数。对需要指定反应的阵容，缺少关键攻击机会的候选会被剔除。达成率、符合条件的伤害占比和全队各反应次数是不同指标。

[分级筛选](race.py) 对扩容后的第三轮和全队终审先用两场提名。保留前一轮主案，再从高均值、低波动、不同金数分配、反应稳定性和不同动作组合中选择候选，用上表的完整初筛场次重新测试。终审对四位队员分别试调副词条，再测试合并后的方案。早期第三轮的完整初筛直接使用 8 场。开启 `--transfer` 时，先备齐上一轮全部队伍的原始档。只转移能在本队验证的动作、辅助顺序和圣遗物，所有成绩重新模拟。

初筛、复选和正式复测使用不同种子段。确定方案后才使用验证样本，保留实际复测均值，不能在验证样本上择高回填。上一轮方案发生变化时最多取 192 个新种子重跑旧案，后两轮还会分别只换配装、只换动作，计算二者同时改变产生的额外差值。终审另以 128 个相同种子比较固定配装下的多种手法。约 95% 半宽使用 1.96 倍均值标准误，配对差值使用逐样本差的标准误。这些区间仅反映模拟抽样误差，无法保证全局最优。

## 将更多时间交给模拟器

以下命令以已完成的第二轮结果为输入。跑候选搜索期间请保留输入快照。额外搜索按队伍并行，逐金进行七代变异、重组和竞争，重点队每档最多初筛 3,200 种实际脚本，其余队 1,600 种。另用 9 场复赛保留不同打法。新批次请换用新的版本名与输出目录，使种子与检查点保持一致。

```sh
python3 -B -m tools.dps.campaign.live.discover \
  --binary "$KIRARA_BENCH" --prior "$base/results" --out "$base/seek1" \
  --version seek1 --depth 1600 --focus 3200 --workers 4
python3 -B -m tools.dps.campaign.live.audit_discovery "$base/seek1" \
  --binary "$KIRARA_BENCH" --offers "$base/seek1/offers.json.gz" --report "$base/seek1-check.json"
python3 -B -m tools.dps.campaign.live.run \
  --binary "$KIRARA_BENCH" --out "$base/results" --public "$base/assets" \
  --through deep --hours 12 --workers 2 --offers "$base/seek1/offers.json.gz"
```

还可用 `exchange` 从其他队伍借用相同站场角色的动作、同名辅助的相对顺序和兼容的圣遗物。跨队转换会保留本队命座、武器、等级和金数，重新校验所有动作和词条。第二批从高金向低金探索，改用 `seek2` 种子。下面的 `--phase` 指借用哪一轮的完整快照。

```sh
python3 -B -m tools.dps.campaign.live.exchange \
  --baseline "$base/results" --phase deep --previous "$base/seek1" --out "$base/partners"
python3 -B -m tools.dps.campaign.live.discover \
  --binary "$KIRARA_BENCH" --prior "$base/results" --chain "$base/partners" \
  --out "$base/seek2" --reverse --version seek2 --depth 1200 --focus 2400 --workers 4
python3 -B -m tools.dps.campaign.live.run \
  --binary "$KIRARA_BENCH" --out "$base/results" --public "$base/assets" \
  --through review --hours 12 --workers 2 --offers "$base/seek2/offers.json.gz"
```

若在两台机器上拆分工作，可在每个阶段开始前把完整上一轮检查点、同一份候选与模拟器对应版本交给另一台机器，用以下命令预筛整支队伍。接收方解压后将目录传给同一阶段 `run` 的 `--prescreen`，同时使用相同的 `--offers`。未提供预筛结果的队伍会在接收方执行完整搜索。

```sh
python3 -B -m tools.dps.campaign.live.prescreen \
  --binary "$KIRARA_BENCH" --baseline "$base/results" --out "$base/pre" \
  --stage review --teams ink,frost --workers 2 \
  --offers "$base/seek2/offers.json.gz" --bundle "$base/pre.zip"
```

预筛包只可包含初筛、复选和入选方案。接收方核对策略指纹、相邻档位来源、候选输入、预算、动作、样本计数和复选分数，再用本机引擎计算正式成绩与全部对照。不要将两个来源在同队同档的提案重复传入。分批交接时整队切分，先完成的队伍不会因续跑再次计数。

## 断点和静态发布

- 运行目录下的 `manifest.json` 固定引擎摘要和测量条件。`队伍/金数-阶段.json.gz` 是一档的完整检查点，包含具体构筑、评估摘要、验证样本和对照。进程锁阻止并发写同一结果目录。SIGINT 或 SIGTERM 会等待当前档写完。相同命令可续跑。停止后核对 `progress.json` 的 `status` 和各轮 `counts`，限定队伍的批次完成时全站也可能仍有待算档位。
- `discover`、`prescreen`、`archive` 每档落盘，输出目录下存在名为 `pause` 的文件时不领取下一档。移除该标记后用同一输入继续即可。不要混用不同条件的成绩，历史构筑可用 `run --seed-from` 作为候选再测。
- 模拟端只需部署 `dpsbench`、`tools/dps/campaign/model.py` 和本包的 .py 文件。需要在完整仓库执行 `python3 -B -m tools.dps.campaign.live.catalog --out <打包目录>/tools/dps/campaign/live/catalog.json`，将角色、武器和圣遗物目录随包带到计算节点。修改策略或模拟器前应保留可重现的源码快照和二进制摘要。
- 将 `dashboard/index.html` 映射为首页，脚本、样式和站标放在 URL `/assets/` 下，三张 WebP 放在 `/imgs/` 下。`--public` 只指向提供静态资源的目录。一命免费榜使用 `kirara-120-c1-*.js`，原计费榜保留 `kirara-120-*.js` 和 `?edition=classic` 入口。两榜各自保存回访基线。所有数据文件都是单元素 JSON 数组，浏览器用 fetch 读取。私有的运行目录和日志留在站点目录外。
- 运行心跳约每 4 秒更新，页面在前台时轮询。新结果按版本号增量合入，缺少中间版本会重取索引。浏览器只在本地保存用户实际看过的最新成绩快照。回访显示新增、复测与提升。换设备可按 1、6、24 小时或建档以来回看。换方案且均值上升、差值约 95% 区间高于零，才标记提升。相同脚本的复测单列。
- [服务器进度](workload.py) 独立汇总队伍、逐金搜索、模型、留出档和三个终审实验，不读取或公开原始日志。新队伍在首档发布前先出现在计划表里。看板以已发布结果为主榜进度，表中各轮计数相加代表完成的复测档次，不能按此推算剩余时间。手法搜索每约 16 秒采样，过期时只保留历史数字。已发布结果和进度数据分开请求，后者暂时缺失时仍可查看主榜。
- 如需补齐建档轮的固定配装手法对照，可运行 `archive --phase survey --root <检查点> --out <额外结果> --binary <引擎> --bundle <p0.zip>`。该模块复跑原始种子并核对每场 DPS，随后才进行控制试验。使用 `install_archive --root <检查点> --public <静态目录> --bundle <p0.zip> --sha256 <摘要>` 发布，保留首轮分数。后续历史阶段由 `run` 在写入每一档时同步留存。

## 验收与复跑

```sh
python3 -B -m tools.dps.campaign.live.audit "$base/results" \
  --phase review --public "$base/assets" --binary "$KIRARA_BENCH" --check-trials --replay 2
python3 -B -m tools.dps.campaign.live.export \
  --root "$base/results" --through review --out "$base/report" \
  --bundle "$base/report.zip" --check-trials
python3 -B -m tools.dps.campaign.live.verify_bundle "$base/report.zip" \
  --binary "$KIRARA_BENCH" --workers 4 --prefix 0 \
  --cache "$base/verified" --report "$base/verified.json"
```

`export` 支持多个 `--root` 分别提供完整阶段，要求每轮恰有一份来源。可加 `--survey <p0.zip>` 同步首轮对照。报告包括 Markdown、逐金成绩、两种预算榜、角色配装、阵容理由、历次变化、反应与手法对照。完整 ZIP 还包含每档 GCSL、详情、逐场 DPS、重放请求和 SHA-256 清单。

`verify_bundle` 省略二进制时只检查文件摘要、配置、种子、档位完整性和统计值。给出二进制后，`--prefix 2` 每档重放首两场，`--prefix 0` 重放全部场次并核对诊断指标。重放缓存绑定离线包、二进制和重放长度。不同版本要分目录保存。

## 手机上的同组对照

当一档包含固定配装的手法实验时，点「固定配装手法对照」可直接定位到伤害与反应页。切换「对比基准」后，每行显示相对该输入的 DPS 差、配对半宽及百分比。各档手机端和 CSV 使用相同的逐场配对值。若最新阶段处于两轮手法实验之间，可以点「首轮手法对照」回看历史配置。动作名称描述输入计划，烟绯的两次 E 命中和胡桃的前三发满影按实际事件显示。

[recompare.py](recompare.py) 可以在同一队伍、同一金档间补做任意两个发布阶段的交叉实验。它从较新阶段保留的验证种子里取前 192 场，单独替换配装、手法，再比较两者都换时的效果。较早方案已有同组复测时直接核对原值。以下命令读取同一结果目录里的首轮和第二轮，生成独立文件与 `cross.csv`，不会改变已发布档位。分目录保存的阶段可以加 `--baseline <较早阶段目录>`。

```sh
python3 -B -m tools.dps.campaign.live.recompare \
  --binary "$KIRARA_BENCH" --target "$base/results" \
  --from-phase survey --to-phase refine --workers 2 --replay 2 \
  --out "$base/comparisons" --bundle "$base/compare01.zip"
```

使用 `recompare --target <完整运行目录> --public <静态目录> --bundle <对照包> --sha256 <摘要>` 可发布已核对的额外实验。安装前逐个比对两个阶段的脚本标识、时间、均值和种子。手法对照不参与选拔。单换配装包括命座、武器、等级和圣遗物，实际可执行的动作会根据当前命座变化。两项单独收益与合并收益之差见交互项。

## 分批计算与跨金档查询

若在较新一轮仍运行时拿到部分只读快照，可先用 `recompare --available-only` 计算已经落盘的金档。此时省略打包、重放和发布选项。较新一轮齐全后，改用该轮完整快照，保留原输出目录并运行正常命令。程序会逐个复核已有记录，重复的实验只计算一次。只有整批通过校验才能打包发布。

[handoff.py](handoff.py) 支持拆成整队的候选和预筛包。以下示例假设两份候选分别覆盖不同队伍，预筛目录来自相同引擎和搜索版本。按阶段扫描方向重建相邻档的输入，检查选拔记录，任何重复或缺档会阻止打包。预筛包只包含初筛和复选数据。服务器仍然需要同一份候选，以及完整的上一轮检查点。

```sh
python3 -B -m tools.dps.campaign.live.handoff \
  --binary "$KIRARA_BENCH" --teams ink,frost \
  --offers "$base/first/offers.json.gz" --offers "$base/second/offers.json.gz" \
  --merged "$base/both.json.gz" --stage deep --baseline "$base/results" \
  --selection "$base/pre-ink" --selection "$base/pre-frost" --bundle "$base/prechecked.zip"
```

[research.py](research.py) 将已经核对的离线报告转成手机的跨金档手法查询。使用带完整固定配装对照的首轮离线包，之后按时间顺序追加已完成轮次的 `--report`。可通过 `--study` 加入已单独发布的配装与动作实验。更换阶段时，原有报告、原有手法文件和原有交叉实验必须保持一致。先安装分项文件，再原子替换索引。

```sh
python3 -B -m tools.dps.campaign.live.research \
  --root "$base/results" --report "$base/survey.zip" --report "$base/refine.zip" \
  --study "$base/compare01.zip" --bundle "$base/research.zip"
python3 -B -m tools.dps.campaign.live.research \
  --public "$base/assets" --bundle "$base/research.zip" --sha256 "$checksum"
```

在「运行记录」或单个金档的「伤害与反应」打开「跨金档手法对照」。每一档内固定装备、命座与辅助动作，用同一组 128 个种子更换站场角色输入。变化幅度对各档等权取中位数。只有两种手法都有结果的档位参与汇总，胡桃默认筛选一命叠影已生效的档位。点某个金档后会自动选择相应基准并展开目标手法。历史对照还可以用 `#view=board&team=ink&g=8&from=0&to=1` 指定两轮，0 是首轮、1 是分段组合、2 是多轮进化、3 是交叉复核。省略 `to` 会比较到当前最新成绩。

## 相邻金档与启玄开关

[marginal.py](marginal.py) 从本档独立验证种子取前 256 个，在低一金的原方案上重跑，直接计算差值与约 95% 半宽。此外对每支队伍的 8、12、16 金方案分别沿用上档的等级或副词条限制，隔离开放新额度的影响。保留本档的投资、套装、主词条、队员顺序和手法。

- 8 金对照将唯一升级的角色降回 90 级。16 金对照在全员 90 级和各角色单独 100 级之间用独立的 64 个样本挑选。
- 12 金对照保持每一类有效副词条，减去符合原上限所需的最少词条。按两个方向轮流调整四人的分配，单次初筛 8 场，最多 8 个候选再用 64 个独立样本复选。它是给定主属性和投入下找到的可行对照。
- 分水岭收益为本档成绩减去对照成绩。其他变化合计是对照减去上档原案，包含其他所有金数、配装和手法变化。两项差值可加，各自区间从逐场样本差值单独计算。完整的 1,636 档对应 1,590 个相邻差值，含 138 个分水岭。

[quest.py](quest.py) 使用仓库已有的 `+params=[qixuan=0]`，逐档关闭站场角色或全队的启玄开关。7.3.52 新增申鹤和重云，适用范围为 55 队共 1,920 档。7.3.50 的历史对照覆盖 54 队共 1,877 档。采用前 128 个验证种子，开始前核对原始样本。这个对照同时包含队伍合仪、回能、状态分支和实际打出动作的变化。仅代表该配装和操作脚本下开关的差别，关闭后没有另行配装和优化动作。新角色在关闭后仍有基础技能，结果不等同于历史版本实战。

```sh
python3 -B -m tools.dps.campaign.live.marginal \
  --binary "$KIRARA_BENCH" --root "$base/results" --out "$base/increment" \
  --bundle "$base/budget.zip" --samples 256 --workers 3 --replay 2
python3 -B -m tools.dps.campaign.live.quest \
  --binary "$KIRARA_BENCH" --root "$base/results" --out "$base/quest" \
  --bundle "$base/quest.zip" --samples 128 --workers 3 --replay 2
```

两者分别输出 `budget.csv` 与 `quest.csv`，原始控制样本保留在各自的工作目录。分批时可用只读快照和 `--available-only`，先省略 `--bundle` 和 `--replay`，最后在完整快照上核对并打包。

## 一眼看出哪几队变了

首页按浏览器保存的上次成绩计算变化。后台标签页不会把新结果标成已看。更新速览还提供每两个已发布阶段的固定比较。例如[首轮到分段组合](https://caomao.wiki/#view=changes&range=r01)和[分段组合到多轮进化](https://caomao.wiki/#view=changes&range=r12)。在固定轮次下，新结果不会替换这两列，可以按提升或下降、角色、队伍、金数筛选，再导出 CSV。每档的详情链接会选中原来两轮，避免把历史配装和最新成绩混在一起。

在曲线下点「换队友看差距」，可以比较同一站场角色的两组阵容，例如[甘雨的冰水与融化](https://caomao.wiki/#view=board&team=frost&g=12&swap=reaction)和[烟绯的有无萍末](https://caomao.wiki/#view=board&team=ink&g=1&swap=pingmo)。所有存在多支可比阵容的站场角色都能切换分组。选「恰好花完」时，两组都必须有这个金档。选「预算内最高」则取各组不超过当前金数的最高值，注明实际花费。组间差值以较低均值为分母，误差按各自半宽的平方和开方估计。分组赢家可能在不同金数更换，阵容、投入、装备与手法可以同时改变。组间差距不能单独归因于某位队友。

## 再调一次副词条

[refit.py](refit.py) 在已有手法搜索之外，从上一轮保留的方案开始。锁住手法、队友、命座、等级、武器、套装、主词条、正数副词条种类和总条数。四人分别尝试双暴平衡、溢出转移、充能与伤害属性互换，再组合不同队员的变化。每档至多 117 组初筛，每组 4 场。前列与各队员单改的最佳分配另跑 24 场，最多 6 个新方案交给正常复审。所有试验使用独立的种子，输入只取旧方案。最后的成绩仍取独立验证均值。

```sh
python3 -B -m tools.dps.campaign.live.refit \
  --binary "$KIRARA_BENCH" --baseline "$base/results" --out "$base/tuned" \
  --phase 2 --workers 4 --offers "$base/seek2/offers.json.gz" --merged "$base/review-inputs.json.gz"
```

检查点未齐可只加 `--available-only`，省略 `--offers` 和 `--merged`。再次启动沿用同一输出目录，收齐后再打包。打包复查每个变体、整队重组来源和复选名单，重跑原方案及复选最高分的整段 24 场。原手法搜索数据保留，合并后的 `meta.samples` 已含 `refit.samples`，不能再加一次。最终选拔仍使用 `run --through review`，传入合并后的候选包。异机预筛也要使用这份相同的合并包。

## 按金档提前重放

服务器尚在运行时，可以从只读快照重放已发布的部分金档。以下两步使用同一引擎文件和同一个 `--scenes` 目录。完整离线包生成后才进行最终检查。

```sh
python3 -B -m tools.dps.campaign.live.replay_ready \
  --root "$base/results" --phase review --binary "$KIRARA_BENCH" \
  --scenes "$base/reproduced" --workers 3 --report "$base/partial-replay.json"
python3 -B -m tools.dps.campaign.live.verify_bundle "$base/report.zip" \
  --binary "$KIRARA_BENCH" --scenes "$base/reproduced" --workers 3 --prefix 0 \
  --report "$base/all-replayed.json"
```

`--scenes` 保存完整的第二份模拟输出。最终验证先核对引擎、脚本、种子、重复次数、队伍、金数和重放文件摘要，再将逐场 DPS、所有角色与反应统计、首场动作及印数、叠影和掉球记录逐一与离线包核对。遇到缺档会现场重跑。与仅保存整包验证通过标记的 `--cache` 二选一。`savedSamples` 是复用了已计算重放文件的样本数，包含在 `samples` 内。

## 在手机上选定起止时间

「更新速览」下方的「选时段」按北京时间筛选实际发布时间。开始前最后发布的成绩作基准，选中范围内最后发布的成绩作终点。手工选择的分钟包含整分钟，结束时间留空即可继续看后续发布。同档在时间窗内首次出分又被复测时，可同时计入新档和提升。点进某档、打开分享链接和导出的 CSV 都保留对应发布轮次。链接中的 `range=t<开始秒>-<结束秒>` 使用 Unix 时间戳，两个端点都计入。

手机端仍按上次访问时每个金档的成绩与方案标识判断变化，并在本浏览器附带保存最近四段有更新的时间范围。误刷新后，如果首页显示暂无新结果，可以点「回看上个时段」。标签页切到后台时不记录新访问，跨设备可输入时间或固定轮次查询。访问记录不上传服务器。

## 一命与起手、第二次 E 与普攻次数

[technique.py](technique.py) 覆盖十三支烟绯队和四支胡桃队。以终审方案为起点，每个对照使用相同的 128 个种子。对任意手法 A、B，先在每个种子内计算 (乙 B − 乙 A) − (甲 B − 甲 A)，再求均值和约 95% 半宽。这个量衡量更换条件后手法收益改变多少。

- 烟绯共 399 档，其中 225 档有尼可。条件甲在 Q 内只安排第一次 EAZ，条件乙在剩余时间和冷却允许时尝试第二次 EAZ。两行都分别跑 AZ ×6 和 2AZ ×5。四格来自已核对的固定配装手法实验，保留第二次 E 两发命中率和紧接重击的蒸发率。
- 胡桃共 163 个来源档。先扣除原方案中胡桃的付费命座，再用同一金数比较 0 命和 1 命。两侧的副词条和等级都满足更低花费下的限制。若跨越分水岭，两边同时回退超额词条并按队员顺序保留能用的 100 级名额。其余队员、投入、武器、套装与主词条完全相同。不同来源档可能得到相同的对照金数。体力保护分支随命座变化，满层按实际重击起手计数。

```sh
python3 -B -m tools.dps.campaign.live.technique \
  --binary "$KIRARA_BENCH" --root "$base/results" --out "$base/technique" \
  --bundle "$base/technique.zip" --workers 2 --replay 2
```

部分终审快照可改用 `--available-only` 并暂时省略 `--bundle`。完整包保存可复跑的脚本、逐场样本和 CSV。使用 `--root <完整检查点> --public <站点静态目录> --bundle <对照包> --sha256 <摘要>` 核对后安装。手机「伤害与反应」页可展开此项，切换 A、B 两套手法，复制对应链接。实际金数和来源金数分别展示。

## 可选的 CPU 神经网络手法排序

[ranker.py](ranker.py) 用 NumPy 与 CPU 版 PyTorch 为每个队伍独立训练一份小型网络。输入包括四人命座、等级、武器、套装、充能特征和分段动作。胡桃前三段分别编码。网络只看七代探索里 2 场初筛的结果，在同一金数和完全相同的四人配装内比较动作。每队从最低金开始每五档留出一档，整个档位不用于拟合。保存权重、训练输入摘要、种子、训练损失、留出档结果和运行库版本。服务器复赛不需要加载权重。

[guide.py](guide.py) 对每档最多四套配装分别生成 768 条新动作。模型挑出前八条，随机组从同一池均匀无放回取八条，重叠项只模拟一次。初筛各跑 3 场后，每组锁定一条手法，换 24 个种子，比较两组各自的优胜者和原有手法。随机对照胜率、相对原手法的变化和最终上榜幅度回答不同问题。相对原手法超过 1% 是描述性统计，未作显著性判断。控制实验的胜负不直接决定榜单，双方通过资格检查的入围者都进入正式选拔。

以下命令以完成七代搜索的两队为例。先核验搜索记录并逐档抽取初筛和复赛重放，再训练、实测、核对结果，最后打包同金候选。

```sh
python3 -B -m tools.dps.campaign.live.guided_batch \
  --binary "$KIRARA_BENCH" --root "$base/seek1" --out "$base/guided" \
  --teams frost,lotus --workers 2
```

输出的 `offers.json.gz` 可用于 `run --offers` 或 `prescreen --offers`。一个队伍的一次交接只传一份合并后的文件。报告里的 `holdout` 只用训练未见档，`overall` 含所有档。预测动作数不计作模拟场数，榜单场次也排除审核重放。独立模型的权重文件使用无 pickle 的 NPZ 格式。批次中的 `runs/pause` 可暂停模拟，沿用相同参数继续。

## 离线包中的备选

`alternatives.csv` 每行对应一个同金备选，列出四人命座、角色金数、武器与精炼等级、武器金数、角色等级、动作、均值变化、同种子差值与区间半宽。完整 ZIP 中 `options` 包含主案计划与备选原始计划、备选 GCSL、逐场结果。每档的 `details` 含备选的诊断和五件圣遗物。独立重放使用 `replay-alternatives.jsonl`，`verify_bundle` 会同时重放主案和对应备选并逐场核对。

## 用没参与训练的金档检查神经网络

[rank_check.py](rank_check.py) 用每队已训练的权重重新生成留出档的动作池，逐条核对推荐顺序和随机抽样。四组使用七代搜索留下的同一套四人配装。原案直接用原手法，网络首选直接用预测第一名，另外两组分别从同一个 768 条动作池挑网络前八和随机八条，各用原来的 3 场初筛锁定胜者。此时还没有使用 24 场复赛分数。最后在每组配装上用 128 个全新的相同种子实测四个方案。若两个方案生成完全相同的脚本，复用同一份结果。

```sh
python3 -B -m tools.dps.campaign.live.rank_check \
  --binary "$KIRARA_BENCH" --root "$base/seek1" --batch "$base/guided" \
  --out "$base/ranking/trials" --workers 3 --bundle "$base/ranking/controls.zip"
```

多个已完成的队伍批次可以重复指定 `--batch`。对同一组的现有数据加 `--replay 2` 可重放每份脚本的前两场。归档里含模型、元数据、逐场结果、可提交给 dpsbench 的 JSONL、配对 CSV 和供手机按队伍查看的汇总。比较时先按种子相减，计算同一配装内的均值和近似 95% 半宽，再按配装统计正负、变化中位数和波动区间内的组数。不同组不一定独立，未作多重比较校正。留出档仅指本档分数未参与拟合，七代搜索仍可在邻档之间传递动作。这项实验的 128 场完全独立于正式排名。

## 反向逐金搜索和副词条复调

[challenge.py](challenge.py) 一次接收整批已完成第三轮的队伍，先在已完整收齐的参考轮中为每队借用其他阵容可用的动作、共同辅助的动作次序和符合条件的圣遗物。再取各受测队第三轮的配装为起点，从最高投入往最低投入独立进化七代。逐档审核候选后，另做固定手法的副词条试验。两个阶段共用的只有候选方案。对照和公开验证仍由服务器完成。

```sh
python3 -B -m tools.dps.campaign.live.challenge \
  --binary "$KIRARA_BENCH" --out "$base/return" --workers 6 \
  --baseline "$base/deep-results" --donors "$base/refine-results" \
  --previous "$base/seek1" --teams frost,lotus --version c1reverse \
  --depth 1000 --focus 2000 --prescreen
```

不带 `--prescreen` 时交付 `merged.json.gz`，服务器从初筛开始。带此选项时，交付同一目录的 `selected.zip` 和 `merged.json.gz`，解压后把包含 review 子目录的目录传给 `run --prescreen`。每队初筛和复选在一个进程里按顺序完成，交接前重建与相邻金档的依赖并核对每条记录。给 `runs`、`tuned`、`staged` 创建空的 `pause` 文件可在对应步骤逐档暂停，删掉暂停标记后相同参数重启即可继续。初次运行记录检查点摘要、来源引擎、搜索指纹、参数、供体和候选来源，再次启动时复核。

## 烟绯与尼可的逐段手法

[duet.py](duet.py) 保留原有六字段预设和十四字段组合，给这七队增加独立动作序列。Q 内起手之后放 2 到 10 段，每一段可单独指定。初代覆盖六种辅助顺序与尼可的八种动作块，随后用插入、删除、翻转、变长交叉和逐段替换搜索。AZ、2AZ、等水、看印补普、闪避或跳跃取消可混用。第二次 E 可放在指定段之后，也可从第三段起等冷却和 Q 剩余时间合适时穿插。没有能量时可以用 E 接球再尝试开 Q。所有这些都是模拟器输入条件。事件统计会分别记录 Q 内两次施放、两次命中、后续重击和后续蒸发，未打完的 Q 仍计在分母。

以下命令用同一个正常编译的 120 秒 dpsbench，当前轮的输入为已经完成第三轮的主榜和七队既有的动作搜索目录。先在项目根目录指定 `base` 和 `KIRARA_BENCH`。构建训练集时每档最多三套配装，每套实际生成 2,048 条去重后的脚本，每条用相同的两个训练种子模拟。逐队训练前，要先收齐该队各档的采样。

```sh
teams=oracle,prism,lily,spell,scroll,bloom,fable
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3 -B -m tools.dps.campaign.live.duet_search \
  --binary "$KIRARA_BENCH" --root "$base/new120" --discover "$base/moreseek" \
  --out "$base/duetCorpus" --teams "$teams" --parents 3 --depth 2048 --rounds 16 --workers 3
python3 -B -m tools.dps.campaign.live.duet_net \
  --root "$base/duetCorpus" --out "$base/duetModels" --teams "$teams" --epochs 9
```

每队从最低投入起每五档留出完整一档。训练组与留出组不共享评分标签。相邻档可以借用动作，因此留出成绩只代表同类队伍的未拟合金档。训练语料使用生成时的配装。联合搜索可以加入更多法器，训练时没出现的上下文特征权重归零。模型无权根据预估分数比较不同装备。

每队训练两份独立权重，使用 PyTorch CPU 和 AdamW。网络输入含队友与配装、动作位置、12 维动作嵌入和相邻动作的 12 维交互特征。128 与 64 单元的两个隐层学习相同配装内的相对 DPS 排名，以及反应、烟绯 Q 和 E、尼可 Q 的辅助目标。按配装归一化，使用同组样本对的平滑 L1 损失。训练轮数固定，留出结果不参与提前停止。写出无 pickle 的 NPZ 后用同组样本核对 PyTorch 和 NumPy 前向传播，后续搜索只需要 NumPy。

### 单独看模型与进化搜索的差别

[duet_duel.py](duet_duel.py) 使用第三轮留存的最多三套配装，每套保持四人装备不变。原手法、网络、随机、进化四者在最终测试时共用 256 个新种子。网络按预测、两份权重的分歧和动作多样性从 4,096 条中提名 96 条，随机组从相同池子里抽取 96 条。进化组另行产生 8 代、每代 12 条，每种选招方式都先用每条 2 场选出前三，再每条 32 场选出一条。等量指引擎候选数，网络推理与进化本身的开销各异。完全相同的筛选输入可复用结果。

```sh
python3 -B -m tools.dps.campaign.live.duet_duel \
  --binary "$KIRARA_BENCH" --root "$base/new120" --discover "$base/moreseek" \
  --models "$base/duetModels" --out "$base/duetDuel" --teams "$teams" --workers 3
python3 -B -m tools.dps.campaign.live.duet_duel \
  --binary "$KIRARA_BENCH" --root "$base/new120" --discover "$base/moreseek" \
  --models "$base/duetModels" --out "$base/duetDuel" --teams "$teams" \
  --report "$base/duetReport.js" --replay 3
```

看板中的提升或下降按单组配对差的近似 95% 区间计数，未校正多重比较。中位数按每组两个均值的比率变化计算。训练报告里的排序正确率仅计入两场初测相差超过 1% 的样本对，需要与上述独立测试分开解读。

### 联合搜索与跨队复选

[duet_tune.py](duet_tune.py) 在每档同时改变烟绯手法、辅助顺序、金数分配、武器、等级、圣遗物套装及词条。每轮从可用的法器中按同样数量的圣遗物方案起步。零金和限定两类各十把，最低金档无法多买限定武器，最高五档无法把退下来的武器金数全部花到其他位置。跨类别的起始配装可能不同。同类内部的每把武器起步条件一致。此后允许按成绩获得不同数量的后续尝试，保留反应、循环、动作类型和投入分配不同的分支。

逐段模型只在同一配装里提名部分手法。另有不经过模型的变异、重组和随机起点。每代可针对候选做六场事件采样，根据暴击溢出、充能、前后半场开大次数和反应调整。两场初测按渲染出的脚本去重，首遍 32 代 16,384 案。至少让每把有有效反应机会的法器带一案进入 12 场复赛。复赛选取 24 案，再补原案等作为参照，每案 48 场。跨队复选前必须收齐七队所有档位的首遍结果，才可从相邻档和共同队员那里借用候选。两遍脚本分别去重，两遍之间允许同样的计划用另一组种子再试。

```sh
# 沿用前述 teams、base、KIRARA_BENCH 和线程设置。以下函数在同一 shell 内调用。
kirara_joint_search() {
  python3 -B -m tools.dps.campaign.live.duet_tune \
    --binary "$KIRARA_BENCH" --root "$base/new120" --discover "$base/moreseek" \
    --corpus "$base/duetCorpus" --models "$base/duetModels" \
    --teams "$teams" --workers 3 --select 24 "$@"
}
kirara_joint_search --mode tune --out "$base/duetTune" --depth 16384 --rounds 32 --race 128
kirara_cross_check() {
  kirara_joint_search --mode final --earlier "$base/duetTune" --out "$base/duetFinal" \
    --depth 6144 --rounds 16 --race 112 "$@"
}
kirara_cross_check
kirara_cross_check --offers "$base/duetOffers.json.gz"
python3 -B -m tools.dps.campaign.live.run --binary "$KIRARA_BENCH" \
  --out "$base/new120" --public "$base/assets" --teams "$teams" \
  --transfer --peer-teams "$teams" --ordered "$base/duetOffers.json.gz" \
  --workers 3 --through review --hours 6
```

交接时校验两遍模型摘要、每档的等量起步、筛选次数、种子、阶段冠军重放和逐金合法性。跨档复选及首遍的候选合并后，主榜再从独立的两场提名开始选拔。模型预测、联合搜索分数和下述对照数据都不能代替终审。第四轮主案每档 1,024 场，最多三案同金备选各 256 场。

### 怎样判断搜索深度的收益

[逐档观察](duet_progress.py) 以每一遍 48 场决选的第一案为候选，与第三轮原案共用 192 个新种子。每批只读已落盘的候选，可以追加新金档或补第二遍，保留已发布结果。两遍都完成后用下列命令核验。过程中只看第一遍时，去掉 `--final` 并加上 `--available`。候选胜负与正式终审结果分开。

[深度对照](duet_curve.py) 只取每队从最低投入起每五档留出的金档。取首遍搜索记录的前 10%、25%、50%、75% 和 100%，分别重新选拔。每组都保留第三轮原案，40 案各跑 12 场，前六各跑 48 场，再锁定一案。五份锁定手法加同档第三轮原案，各用相同的 256 个新种子复测。初测复用了逐段搜索时的记录，前缀之间存在包含关系。收益反映这条搜索路径上增加预算的效果，不能推断遍历了所有可能，也不能视作多次随机重启。

```sh
python3 -B -m tools.dps.campaign.live.duet_progress \
  --binary "$KIRARA_BENCH" --root "$base/new120" --tune "$base/duetTune" \
  --final "$base/duetFinal" --out "$base/duetMatched" --replay 3
kirara_depth_study() {
  python3 -B -m tools.dps.campaign.live.duet_curve \
    --binary "$KIRARA_BENCH" --root "$base/new120" --discover "$base/moreseek" \
    --tune "$base/duetTune" --out "$base/duetCurve" --teams "$teams" --workers 3 "$@"
}
kirara_depth_study
kirara_depth_study --report "$base/duetCurve.js" --replay 3
python3 -B -m tools.dps.campaign.live.duet_archive \
  --binary "$KIRARA_BENCH" --root "$base/new120" --models "$base/duetModels" \
  --corpus "$base/duetCorpus" --duel "$base/duetDuel" --curve "$base/duetCurve" \
  --network-report "$base/duetReport.js" --depth-report "$base/duetCurve.js" \
  --bundle "$base/modelBook.zip" --teams "$teams"
python3 -B -m tools.dps.campaign.live.duet_archive --verify \
  --bundle "$base/modelBook.zip" --binary "$KIRARA_BENCH"
```

实验包含两个网络的数值权重、输入词表、训练与留出金档、两组实验的 CSV、配装、逐场结果和可直接发给 dpsbench 的 JSONL。按同组内各方案的种子逐场对齐。加 `--prefix 3` 可先快速核对每条脚本的前三场，去掉该参数即可全部重放。

### 冲浪时光为何入选

[法器筛选记录](catalyst_path.py) 读取实际运行的提名、筛选、终选和验证记录。前三轮烟绯从四把零金法器和三把限定法器中选，限定起点为冲浪时光，后续尝试还受邻档和上轮方案影响。以[莲灯 25 金第二轮](https://caomao.wiki/?weapons=lily&budget=25&round=2)为例，冲浪时光被调用 267 次，其中终选 9 次，万世流涌大典和金流监督分别只调用 2 次和 3 次。调用次数包括复测，同一武器可以搭配不同的命座、圣遗物和动作。入选不能证明它在同等条件下更强。

[同价法器对照](catalyst.py) 固定原队伍、四人命座、角色等级和轮转。限定组比较十把相同精炼的武器。零金组比较十把四星精五或常驻五星精一的武器。每把固定原圣遗物测一次，另从包括原套在内的 80 套相同合法候选里独立选配。每套先测两场，前五名再测 24 场，所有选择锁定后用同组 256 个新种子复测两种条件。每档 7,920 场。重配组衡量有限候选池内换装的实测结果，不能解释为每把武器都已获得最佳圣遗物。

在[第二轮专项试验](https://caomao.wiki/?catalyst=lily&budget=25&sample=pilot)里，冲浪时光和秘星典谕都是精一。固定原圣遗物时两者队伍 DPS 分别为 915,071 与 984,886。各自重配后为 922,653 与 988,268，配对差值约为 65,615 ± 129 DPS。冲浪时光的叠层加成只提高普攻，不增加重击和法兽灼眼。秘星典谕能提供暴击伤害和元素精通。上述数值只适用于本队本档的这一轮。主榜与对照使用不同样本，直接比较时请在同一张对照表里选基准。

```sh
python3 -B -m tools.dps.campaign.live.catalyst_path --root "$base/new120" \
  --through 3 --tune "$base/duetTune" --final "$base/duetFinal" --out "$base/pathComplete.js"
python3 -B -m tools.dps.campaign.live.catalyst --binary "$KIRARA_BENCH" \
  --root "$base/new120" --discover "$base/moreseek" --out "$base/weaponTable" \
  --phase 3 --teams "$teams" --width 80 --verify 256 --workers 3
python3 -B -m tools.dps.campaign.live.catalyst_report --binary "$KIRARA_BENCH" \
  --root "$base/new120" --data "$base/weaponTable" --out "$base/weaponC2" --replay 8
python3 -B -m tools.dps.campaign.live.catalyst_archive --binary "$KIRARA_BENCH" \
  --root "$base/new120" --data "$base/weaponTable" --report "$base/weaponC2" \
  --history "$base/pathComplete.js" --bundle "$base/weapons.zip"
python3 -B -m tools.dps.campaign.live.catalyst_archive --binary "$KIRARA_BENCH" \
  --bundle "$base/weapons.zip" --verify
```

[离线包](catalyst_archive.py) 内的 selection.csv 记录主榜各轮的真实调用，联合搜索另列。weapons.csv 每档 20 行，pairs.csv 每档 90 行，分别对应两种条件下的十把武器及 45 个武器对。trials 目录保留候选圣遗物、初筛和复测记录、逐场队伍 DPS。重放支持 `--teams` 选择队伍和 `--prefix` 指定每条脚本复核的场数。看板可另按当前金档和所选比较基准直接导出两张表。

### 逐段手法里的第二次战技

[duet_follow.py](duet_follow.py) 对有独立动作序列的方案只改第二次 E 那一段。比较不插入、EZ、EAZ、E2AZ、AEZ、EAZ 缺水补普、EAZ 等水和 EAZ 闪。原接法也包含在内。所有段沿用同样的检查策略，根据各招所需的时间检查 Q 剩余时间和战技冷却。删去第二段 E 时连同该段的等待和补招一起移除。其他字段固定，后续循环、角色状态和实际出手次数会自然变化。没有第二次 E 字段的旧手法不作改写。

[映雨 8 金专项](https://caomao.wiki/?second=prism&budget=8&sample=pilot) 的来源为联合搜索锁定的第一案。512 场中 AEZ 的 Q 内两次 E 均命中 1,536 次，紧接的重击有 1,529 次在 Q 内命中，47 次蒸发。另有重击命中在 Q 窗口以外，不进这一分母。全轴主动重击按可附着机会统计的蒸发率为 90.84%。对照采用独立的共同种子，不能将单个案例外推到其他金档或其他队伍。

```sh
python3 -B -m tools.dps.campaign.live.duet_follow --binary "$KIRARA_BENCH" \
  --root "$base/new120" --source review --teams "$teams" \
  --out "$base/checksfollow" --workers 3 --n 192
python3 -B -m tools.dps.campaign.live.duet_follow_report --binary "$KIRARA_BENCH" \
  --root "$base/new120" --source review --teams "$teams" --out "$base/checksfollow" \
  --bundle "$base/followRecord.zip" --replay 5
```

要还原映雨专项，两条命令都改为 `--source tune --teams prism --gold 8 --tune "$base/duetTune"`，另选输出目录和归档文件。模拟改用 `--n 512`，报告改用 `--replay 512`。每条原始脚本的首场再重放一次，保留前 35 秒内第一个双 E 片段。出手和命中分别按事件记录，蒸发附在相应的命中上。片段用于核对机制，不能替代全程统计。

### 手机回访

主榜回访以实际发布的每档版本为准，访问时间与最后出分时间分开记录。独立候选比较另记成功发布的批次边界。打开新一批对照时可选「离开后更新」，刷新后可回看「上批更新」。同一档在联合搜索和跨档复选各完成一组配对时分别计一项。批内按队伍汇总，再按金数、完成时间、提升或降幅排序。导出沿用所选时段、队伍和阶段，分享链接保留完成时间的左开右闭区间。每一项的变化均相对同一批重放的第三轮方案。

## 角色画像和配装搜索

[星谕 12 金](https://caomao.wiki/?profile=yanfei#view=board&team=oracle&g=12&phase=2) 使用第三轮的烟绯、萍末、夜兰、尼可。主榜的 120 秒脚本、掉球、单体和等级口径不变。[被动观察器](../../../../cmd/dpsbench/profile.go) 在伤害事件结束后读取快照。[出手时间记录](../../../../cmd/dpsbench/visits.go) 记录充能与动作顺序。二者按请求单独开启。普通请求没有新增输出，画像要求原始的每场结果、技能和角色合计与基准引擎一致。

显示分工根据站场时间、个人占比、后台伤害比例计算。模型不读分工文字。它对四人共用一个角色编码器，汇总时对角色换位保持不变。一次观察只描述给定轴和配装。伤害归属、倍率依赖与增益来源分别处理。辅助自身伤害少仍可能影响全队。按来源、印数统计命中前暴击率和实际超过上限的部分，灼眼与主动重击分开。来源内部有多种状态时，估计暴击变化会用到命中次数和伤害占比两种权重，最终收益由模拟器决定。

- [属性试验](perception.py) 对每人单加攻击、精通、双暴、生命、防御、充能和自身元素增伤，同时记录各队员的伤害与爆发次数变化。元素增伤按一个攻击词条对应的杯子比例取步长，仅供诊断。整项移除可以揭示边际收益接近零的已饱和增益。
- [合法互换](perception_moves.py) 先校验每件圣遗物，再渲染脚本。[独立确认](perception_confirm.py) 使用每案 4,096 场新种子。[充能曲线](perception_timing.py) 单独诊断缺能导致的提前 E、Q 内双 E 和时序变化。额外增加充能的试探点不会直接作为配装。
- [换装实验](https://caomao.wiki/?profile=yanfei&panel=kit&kit=23#view=board&team=oracle&g=12&phase=2) 在同一金档固定手法和队友，五个选项做全组合。法器、套装、双暴头与一条双暴、两条攻击与精通、攻击与充能各一条。32 案每案 2,048 场。原案也在独立种子上重新计算。点击切换的差值以当下其余四个选项为条件。显示的半宽是逐场差的样本标准差乘 1.96 再除以场次平方根，未校正多重比较。最高值只描述该组样本。
- 手工报告使用回放种子。训练缓存使用独立观察种子，每档 16 场，包含逐角色增量和移除，不读取回放结果。验证档只允许测原案特征，所有候选的验证值在训练、提名和筛选时不可用。

### 复现画像

在与主榜相同的仓库版本编译带观察器的可执行文件。归档回放须使用对应引擎散列。重新计算应把同一版本的输出写入独立工作目录。`KIRARA_BENCH` 对应主榜 manifest 指定的执行文件，`sensor` 指向带观察器的版本。

```bash
go build -buildvcs=false -o "$base/benchProfile" ./cmd/dpsbench
sensor="$base/benchProfile"
ref=(--root "$base/new120" --binary "$KIRARA_BENCH" --sensor "$sensor")
portrait=("${ref[@]}" --team oracle --gold 12 --phase 2 --n 512 --replay --out "$base/profile12" --workers 3)
python3 -B -m tools.dps.campaign.live.perception "${portrait[@]}"
python3 -B -m tools.dps.campaign.live.perception_moves "${portrait[@]}"
python3 -B -m tools.dps.campaign.live.perception_confirm "${portrait[@]}"
python3 -B -m tools.dps.campaign.live.perception_timing "${ref[@]}" --out "$base/erTime12" --workers 3
python3 -B -m tools.dps.campaign.live.perception_report "${portrait[@]}" \
  --timing "$base/erTime12" --clock "$sensor" --prefix 5 \
  --file "$base/profile.js" --archive "$base/profile.zip"
```

### 训练与对照

[配装样本](sense_corpus.py) 每档固定第三轮手法和金数。金数从每队最低档起每五档留一档。七队共 177 个训练档，48 个留出档。每个训练档 768 套候选，每套 4 场，共 135,936 套、543,744 场。起始格子在可行的免费、限定两类法器中按类给每把相同数量的配装。其余候选允许改动配装、等级和金数分配。训练档的首行是同种子重测的起点。

[基础面板](sense_sheet.py) 从引擎读取 90 与 100 级角色和武器的无圣遗物数据，再加回圣遗物，与全部 900 个角色位置核对。[输入特征](sense_features.py) 前 224 维是队员、候选配装与面板变化，后 209 维来自原案战斗观察和敏感度计算。[配装网络](sense_net.py) 两组同结构、同初始权重、同数据顺序。对照组把后 209 维清零。网络每个副本 24,166 个参数，训练 12 轮，每组两份独立初始化。训练目标包括相对原案的对数伤害变化、同档方案的成对排序和角色伤害、蒸发与循环的辅助目标。常规推理只需 NumPy。权重发布前比对 PyTorch 和 NumPy。训练时只启一个进程，以免占满内存。

[留出实验](sense_duel.py) 让随机选择、静态面板网络和战斗画像网络处理相同的 4,096 套。每种方法先选 128 套各测 4 场，12 套各测 16 场，3 套各测 64 场。三次都保留原案，最后按 64 场结果选出一套。一共 896 场筛选。进化搜索以同一个池子为起点，允许生成新方案，先给相同预算，再额外给它相当于每档画像和训练采样摊销的场次。重复配装复用相同种子结果，名义预算与实际消耗分别记录。成本口径按引擎场次计算，另有模型拟合和预测开销。五个复选案、两个网络的直接首选及原案锁定后共用未见过的 512 场。对照和调试结果均不作为主榜候选。

```bash
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
teams=oracle,prism,lily,spell,scroll,bloom,fable
for k in ${teams//,/ }; do
  python3 -B -m tools.dps.campaign.live.perception_pool "${ref[@]}" --team "$k" \
    --out "$base/perceptionPool" --n 16 --workers 3
done
python3 -B -m tools.dps.campaign.live.sense_sheet --sensor "$sensor" \
  --profiles "$base/perceptionPool" --out "$base/basePanel.json"
python3 -B -m tools.dps.campaign.live.sense_corpus --binary "$KIRARA_BENCH" \
  --root "$base/new120" --profiles "$base/perceptionPool" --out "$base/senseCandidates" --teams "$teams" --workers 3
inputs=(--profiles "$base/perceptionPool" --data "$base/senseCandidates" --panels "$base/basePanel.json")
python3 -B -m tools.dps.campaign.live.sense_net "${inputs[@]}" --teams "$teams" --out "$base/senseModels"
compare=("${inputs[@]}" --teams "$teams" --models "$base/senseModels" --root "$base/new120" \
  --binary "$KIRARA_BENCH" --out "$base/senseDuel")
python3 -B -m tools.dps.campaign.live.sense_duel "${compare[@]}" --workers 3
python3 -B -m tools.dps.campaign.live.sense_report "${compare[@]}" --replay 4 --report "$base/ablation.js"
```

另选目录并传 `--inner` 可在训练集内保留每组第五档调试。此时星谕 12 金只供调试，禁止把调试模型当作正式模型。已发布的换装案例取自早期的单队调试版本，32 套脚本和逐场结果见单独复核包。新增角色或武器时应重新生成面板、特征词表和语料，修改特征代码后也应重新训练。

## 从角色画像到整队的联合搜索

### 先确定比较对象

四星角色可免费满命，常驻五星角色的六命也免费。这里的「金」只算限定角色与限定武器，六个指定角色的一命豁免在 [rules.py](rules.py) 处理。七队共 225 个队伍和金数的组合。每个同金比较都以 120 秒、单目标、19 次敌方掉球为准。不把不同金数的最高 DPS、不同轮次筛选时看到的最高值或不同种子跑出的均值当成配对结果。

- 原案是第三轮深搜已经锁定的主案。
- 旧版深搜指动作网络与进化搜索合用的 16,384 套实验。只覆盖星谕、映雨的 72 档。
- 画像搜索把单独训练的配装网络加入首轮搜索。动作候选 8,192 套，32 代，另有三次各 1,024 套的联合试探。
- 4 金专场继续按同一队伍、同一预算复选。逐金主榜保留原有成绩，专场额外给出独立复测和每种分配的代表方案。
- 每轮先锁定候选，随后用独立种子比较。数据归档的逐场验证结果和为说明机制做的交叉实验不参与提案。

`sense_tune`、`tempo_tune`、`tempo_arena` 使用 NumPy 读权重。`tempo_net` 的训练过程需要 PyTorch。保持各库内部线程数为 1，按可用内存选择进程数。下面沿用前节的目录和变量，`clockbench` 是启用出手时间记录的 dpsbench 版本。历史实验的普通模拟、逐击观察、出手时间与增益开关使用不同的二进制文件，校验时须分别匹配。重做实验请用新目录，不要复用不匹配的检查点。

```bash
search=(--binary "$KIRARA_BENCH" --root "$base/new120" --discover "$base/moreseek"
        --corpus "$base/duetCorpus" --models "$base/duetModels"
        --advisor "$base/senseModels" --sensor "$sensor" --teams "$teams" --workers 3)
python3 -B -m tools.dps.campaign.live.sense_tune "${inputs[@]}" "${search[@]}" \
  --out "$base/senseTune" --mode guided --depth 8192 --rounds 32 --race 128 --select 24 --gear-width 3072
joint=("${inputs[@]}" --guided "$base/senseTune" --models "$base/senseModels"
       --policies "$base/duetModels" --sensor "$clockbench")
python3 -B -m tools.dps.campaign.live.tempo_data "${joint[@]}" --teams "$teams" --out "$base/tempoSet"
python3 -B -m tools.dps.campaign.live.tempo_net "${joint[@]}" --source "$base/tempoSet" \
  --out "$base/tempoModels" --epochs 12 --replicas 2
```

### 怎么验证网络有没有提高搜索效率

从每支队伍的最低金档开始，每五档留一档，得到 48 档。联合训练复用其余 177 档首轮留下的 177 × 3 × 1,024 = 543,744 份同档初测记录。每条记录包含父案的观测、准备尝试的改动和实际跑出的标签。网络的输入只能使用改动前已知的数据。两组各有两个副本，输入 328 维，每个副本有 22,486 个参数。屏蔽组把显式的 31 个时间和命中特征置零。两组仍能利用手法编码中隐含的时间信息。训练指标描述排序能力，只有留出档模拟可以评估实际 DPS。

留出实验的所有方法从首轮同档首选出发。联合网络、屏蔽时间、动作与配装两网合分、随机抽取在相同的 2,048 个脚本中挑出 63 个挑战者，加上原案。常规进化独立生成候选。每一组依次跑 64 × 4、10 × 16、3 × 64，共 608 场。加量进化还得到与采集画像相当的额外场次。这里的开销单位是引擎模拟场次，模型训练、推理和脚本生成时间另计。相同脚本和相同种子可以复用，实际消耗与名义预算分别记录。最终锁定后，每档用 512 个未参与筛选的共同种子复测，另测网络直接排第一的提案。

```bash
arena=("${joint[@]}" --binary "$KIRARA_BENCH" --teams "$teams"
       --tempo "$base/tempoModels" --out "$base/tempoArena")
python3 -B -m tools.dps.campaign.live.tempo_arena "${arena[@]}" --workers 3
python3 -B -m tools.dps.campaign.live.tempo_report "${arena[@]}" --workers 1 --replay 512 \
  --report "$base/arenaConfirmed.js" --bundle "$base/arenaConfirmed.zip"
python3 -B -m tools.dps.campaign.live.tempo_tune "${inputs[@]}" "${search[@]}" \
  --out "$base/goldFour" --gold 4 --mode polish --earlier "$base/senseTune" --legacy "$base/duetTune" \
  --clock "$clockbench" --tempo "$base/tempoModels" --depth 32768 --rounds 64 --race 384 \
  --select 64 --gear-width 8192 --joint-width 16384
```

### 只计算烟绯 × 尼可恰好 4 金

以上的画像训练和 48 档留出验证是已有权重的来源。若已具备固定模型和原始检查点，从上面的 `tempo_tune --gold 4` 命令开始即可。新实验把所有角色固定在 90 级。七队的首次筛选各有 32,768 份不同的实际脚本，分 64 代产生，每份模拟 2 次。4 个窗口中联合网络各为 16,384 个提案评分。网络预测、算法提案、不同的脚本数、模拟场次是不同的单位。部分领跑者会追加 6 场观察，后续两轮为每套 12 场和 48 场。384 和 64 是目标保留数，保底方案仍可能增大实际数量。

- [four_gold.py](four_gold.py) 用独立的 2,048 场测试深搜首选、第三轮、画像首选和已有的旧版深搜。相同脚本只跑一次。
- [four_cover.py](four_cover.py) 按队伍顺序枚举四个角色金与四个武器金。每队先满足限定角色零命所需的最低投入，余下的金分配给任意合法槽位。星谕 7 种，莲灯、映雨、双咏、莲咏各 21 种，丹书、风笺各 35 种。共有 161 种金数分配。每种先覆盖该分配下各角色武器池中的每一把武器，再迭代 8 轮。逐一检查 512 个独立脚本，依次筛选 512 × 4、24 × 16、6 × 64 场。枚举的是分配，配装与手法仍然只取样搜索。
- [four_review.py](four_review.py) 以分配为单位合并候选，按最终渲染脚本去重。前两轮分别测 96 和 384 场，保留原案和旧搜索代表，再将分配代表和保底案测 1,024 场。先锁定每种分配的首选和它们的次序，再用 2,048 组新种子复测。不会用复测分数重新排序。每个阶段都检查设定、种子、分配、晋级、实际场数和版本。生成归档时会回放前两轮每种分配的赢家、末轮最高分、以及每个独立验证方案的前 8 场。可加 `--full` 回放所有符合条件的末轮候选。
- [four_controls.py](four_controls.py) 以另外 1,024 组种子同时测旧配装旧手法、旧配装新手法、新配装旧手法和全新方案。再固定全新方案，只改第二次 E，或把同段数的普重序列全部换成 AZ 或 2AZ。只有队伍含萍末、青枰时才测试改为 5 球。莲灯另做武器和收手条件的对照。这批不提供候选。

```bash
common=(--root "$base/new120" --tune "$base/duetTune" --guided "$base/senseTune"
        --polish "$base/goldFour" --models "$base/senseModels" --binary "$KIRARA_BENCH" --teams "$teams")
python3 -B -m tools.dps.campaign.live.four_gold "${common[@]}" --out "$base/deepConfirm" \
  --replay 8
python3 -B -m tools.dps.campaign.live.four_gold "${common[@]}" --out "$base/deepConfirm" \
  --report "$base/deepFour.js" --bundle "$base/deepFour.zip" --replay 8
python3 -B -m tools.dps.campaign.live.four_cover "${common[@]}" --out "$base/fourCover" --workers 3
review=("${common[@]}" --cover "$base/fourCover" --out "$base/fourReview")
python3 -B -m tools.dps.campaign.live.four_review "${review[@]}" --workers 2
python3 -B -m tools.dps.campaign.live.four_review "${review[@]}" --workers 1 \
  --report "$base/reviewFour.js" --bundle "$base/reviewFour.zip" --replay 8
control=(--guided "$base/senseTune" --review "$base/fourReview" --binary "$KIRARA_BENCH"
         --out "$base/fourControls" --teams "$teams")
python3 -B -m tools.dps.campaign.live.four_controls "${control[@]}"
python3 -B -m tools.dps.campaign.live.four_controls "${control[@]}" \
  --report "$base/fourCross.js" --bundle "$base/fourCross.zip" --replay 8
```

### 4 金局部搜索的同预算实验

星谕和莲灯使用各自的 4 金分配复核首选。每次从头开始，四人的角色金和武器金始终不变。允许更换同价武器，调整套装、主副词条，改变辅助动作、缺能时的接法、普重连段、第二次 E 和退出条件。把多个改动组成同一方案，可以越过单独改变配装或动作时会降分的中间状态。

每队 4 次不同的搜索起点种子。每次两种方法同时考察 12 轮。共用首轮。每轮生成 1,280 个独立脚本，直接组按交错顺序取前 192 个，网络组取前 96 个，再让两份 24 隐层单元的小网络从后面的 1,184 个中选 96 个。首轮相同，第二轮候选池相同。此后各组使用自己筛得的领跑方案，所以后续候选池可能不同。网络初始权重、候选生成和引擎筛选使用各自的固定种子。[four_online.py](four_online.py) 用 NumPy 从此前轮次的初测结果拟合相对提升，输入有队员面板、改动、前一轮领跑方案伤害占比、重击、暴击溢出、蒸发和双 E 等。每个候选自身的未见结果不能用作特征。

每轮 192 × 4、16 × 16、4 × 96 场，初始方案和上一轮领跑者始终保底。单方法单次 16,896 场。两队共实际运行 2 × 4 × 23 × 1,408 = 259,072 场，未计后续复测。两组引擎调用预算相同。拟合和推理耗时保留在日志里。

[four_local_report.py](four_local_report.py) 重新生成每轮候选与网络顺序，回放赢家，随后将 8 个末轮首选与起点用新种子各测 512 场。若最好方案的配对增量不超过 95% 区间半宽，继续用起点。锁定后，在另一批 1,024 组种子上复测第 1、3、6、12 轮代表，第三批 2,048 组种子复测同金方案和历史代表，第四批 1,024 组种子做机制对照。只有前述 512 场决定选谁。统计差值时始终配对同一队伍、同一金数和同一组种子。学习速度比较只用前述四个固定观察点，每个队各有四个搜索重复，不能按数千场独立战斗的精度外推到其他队伍。

```bash
local_args=(--review "$base/fourReview" --panels "$base/basePanel.json" --binary "$KIRARA_BENCH"
            --out "$base/duelFour")
check_args=("${local_args[@]}" --check "$base/duelCheck" --previous "$base/reviewFour.js"
            --expected "$(sha256sum "$base/reviewFour.js" | cut -d' ' -f1)")
for k in oracle lily; do
  python3 -B -m tools.dps.campaign.live.four_local "${local_args[@]}" --team "$k"
  python3 -B -m tools.dps.campaign.live.four_local_report "${check_args[@]}" --team "$k"
done
python3 -B -m tools.dps.campaign.live.four_local_report "${check_args[@]}" \
  --report "$base/localFour.js" --bundle "$base/localFour.zip" --replay 8
```

### 把四项改动拆开验证

[four_explain.py](four_explain.py) 从两队各自的旧首选和新首选中找出实际差异。星谕改了烟绯、夜兰、尼可三人的副词条和全队手法。莲灯改了萍末、行秋、尼可三人的副词条和全队手法。命座、武器、主词条和四人的投入分别保持一致。

每队把四项改变的 16 种子集放在相同的 2,048 个种子上测量。两端复用已锁定的同批结果，中间 14 套另测，共新增 57,344 场。对每个种子，分别按 24 种顺序加入每项改动，先计算加入该项时整队 DPS 的变化，再对顺序取平均。这给出四项改动的 Shapley 值。对每场逐一核对四项相加等于从旧到新的增量。报告中的另一组差值只把一项换回旧版，其余保留新版，便于判断在当前配装下改回去的影响。有相互作用时这组差值不相加。

```bash
factor_args=(--source "$base/localFour.js" --expected "$(sha256sum "$base/localFour.js" | cut -d' ' -f1)"
             --binary "$KIRARA_BENCH" --trials "$base/duelCheck" --out "$base/duelExplain")
for k in oracle lily; do
  python3 -B -m tools.dps.campaign.live.four_explain "${factor_args[@]}" --team "$k"
done
python3 -B -m tools.dps.campaign.live.four_explain "${factor_args[@]}" \
  --report "$base/explainFour.js" --bundle "$base/explainFour.zip" --replay 8
```

[实测报告](../../../../reports/live-120-2026-12-14/README.md) 附数值、离线复核包和回放方法。独立复核脚本按子集大小加权，从原始样本重算贡献和区间。看板默认指向星谕 4 金。带 `round=deep` 和 `round=review` 的旧链接仍可打开对应历史发布。最新方案使用 `round=local`，同预算对照使用 `?fourTest=oracle` 或 `?fourTest=lily`。
