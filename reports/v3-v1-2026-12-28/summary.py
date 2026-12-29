"""Generate the readable summaries from the validated point data."""

from collections import Counter
from itertools import groupby
from statistics import median


def percent(n):
    return f"{n:+.2f}%" if abs(n) >= 0.005 else "0.00%"


def med(rows, g=None):
    vals = [r.z.pct for r in rows if g is None or r.g == g]
    return median(vals) if vals else None


def group(items, key):
    return {k: list(m) for k, m in groupby(sorted(items, key=key), key=key)}


def table(header, rows):
    return "\n".join(
        [
            "| " + header + " |",
            "| :--- |" + " ---: |" * header.count("|"),
            *["| " + " | ".join(map(str, cells)) + " |" for cells in rows],
        ]
    )


def markdown(rows, special, chong, target):
    base = [r for r in rows if not r.extra and not r.hu]
    hus = [r for r in rows if r.hu]
    supplement = [r for r in rows if r.extra]
    counts = Counter(r.z.state for r in base)
    by_team = group(base, lambda r: r.k)
    drivers = group(base, lambda r: r.names[0])
    teams = group(hus, lambda r: r.k)
    four = sorted([r for r in base if r.g == 4], key=lambda r: -r.z.pct)
    recs = sum(r.swap for r in hus)
    three = Counter(r.third.state for r in hus)
    below = sorted([r for r in base if r.z.state == "下降"], key=lambda r: r.z.pct)
    assert all("钟离" in r.names for r in below)
    worst = below[0]
    best = max(base, key=lambda r: r.z.pct)
    lines = []
    add = lines.append
    add("# 7.3.52 对 7.3.50 · 启玄队伍 DPS")
    add(
        "[打开离线对比看板](index.html) · 2026 年 12 月 28 日 · 公开 120 秒首命优惠主榜 · [技能与武器倍率逐项变化](changes.md) · "
        "[主榜逐档](points.csv) · [逐人明细](members.csv) · [胡桃手法](hutao.csv) · [复跑脚本](scripts.zip)"
    )
    add(f"## 除胡桃外，{len(by_team)} 队 {len(base):,} 档")
    add(
        f"**原配装、原手法下，队伍 DPS 涨幅中位数为 {percent(med(base))}。** "
        f"按逐档配对差值的 95% 区间，{counts['上升']:,} 档上升，{counts['下降']} 档下降，"
        f"{counts['持平']} 档两版相同，{counts['区间含零']} 档有微小或不确定的差异。"
        f"只看 4 金的 49 队，中位数为 {percent(med(base, 4))}。"
    )
    add(
        f"极值来自 {best.g} 金{best.title}（{percent(best.z.pct)}）与 {worst.g} 金{worst.title}（{percent(worst.z.pct)}）。"
        "主榜只保留各队各档的当前方案。每档独立计算 (V3 − V1) / V1，然后对涨跌幅取中位数。"
        "全档每个“队伍 × 金数”权重相同，单一金数只纳入该档存在的队伍。"
    )
    add("### 按站场角色看全队涨跌")
    add("按全档中位数降序排列。横向比较时应选相同金数。魈在 4 金和高命档的差距尤其大。")
    add(
        table(
            "站场角色 | 队数 | 档数 | 4 金 | 12 金 | 24 金 | 全档 | 最低至最高",
            [
                [
                    name,
                    len({r.k for r in rr}),
                    len(rr),
                    *[percent(med(rr, n)) for n in (4, 12, 24, None)],
                    f"{percent(min(r.z.pct for r in rr))} 至 {percent(max(r.z.pct for r in rr))}",
                ]
                for name, rr in sorted(drivers.items(), key=lambda p: -med(p[1]))
            ],
        )
    )
    add("### 按角色看个人 DPS")
    add(
        "这一表同时统计站场和后台，仍排除胡桃队。仅计算该角色自己打出的伤害，队友提供的增益也会影响它。"
        "申鹤的冰翎会计入触发者的伤害，个人涨幅无法代表她给队伍的全部收益。"
    )

    def personal(name, g=None):
        return [
            r.people[r.names.index(name)].pct for r in base if name in r.names and (g is None or r.g == g)
        ]

    names = ["魈", "刻晴", "甘雨", "申鹤", "钟离", "萍末", "青枰", "烟绯", "闲云", "夜兰", "神里绫华"]
    add(
        table(
            "角色 | 出场档数 | 4 金中位 | 12 金中位 | 24 金中位 | 全档中位",
            [
                [name, len(personal(name)), *[percent(median(personal(name, g))) for g in (4, 12, 24, None)]]
                for name in sorted(names, key=lambda x: -median(personal(x)))
            ],
        )
    )
    add("### 49 支队伍的 4 金实测与全档概览")
    add(
        "按 4 金全队涨幅降序排列。DPS 四舍五入至个位，差值和涨跌幅用未舍入的数计算。"
        "服务器历史 DPS 与本次同核心复测的 V1 值分别保存在 [points.csv](points.csv)。"
    )
    add(
        table(
            "队伍 | 4 金 V1 | 4 金 V3 | 差值 ± 95% 半宽 | 4 金涨跌 | 12 金 | 24 金 | 全档中位",
            [
                [
                    r.title,
                    f"{r.z.x:,.0f}",
                    f"{r.z.y:,.0f}",
                    f"{r.z.diff:+,.0f} ± {r.z.half:,.0f}",
                    percent(r.z.pct),
                    *[percent(x) if (x := med(by_team[r.k], g)) is not None else "—" for g in (12, 24, None)],
                ]
                for r in four
            ],
        )
    )
    add("### 哪些旧循环值得复查")
    add(
        "下表只列差值 95% 区间整体小于零的档位。它们都带钟离。"
        "一命钟离从双战技改回单战技，天星能生成岩脊。脚本里的就绪判断可能改变循环。"
    )
    add(
        table(
            "队伍 | 下降档数 | 金数 | 降幅最大档 | 全队变化",
            [
                [
                    rr[0].title,
                    len(rr),
                    "、".join(map(str, sorted(r.g for r in rr))),
                    f"{rr[0].g} 金",
                    percent(rr[0].z.pct),
                ]
                for rr in group(below, lambda r: r.k).values()
            ],
        )
    )
    add(
        "7 金岩脊的钟离场均战技由 18.0 次变为 13.1 次，天星 DPS 从 7,310 升至 11,491，"
        "岩脊持续伤害和天极共鸣合计从 46,803 降至 41,524。萍末个人 DPS 从 22,096 降至 13,226。"
        "相反，37 金雪刃新增申鹤的合仪配合，场均大合仪由 0 次增至 6 次，绫华个人 DPS 由 439,844 升至 756,009。"
        "这些数据描述旧脚本在两版下的实际表现，没有单独拆出每项改动的因果贡献。"
    )
    add("## 胡桃的 163 档手法复核")
    add(
        f"原手法下全队相对 V1 的中位数为 **{percent(med(hus))}**。按训练阶段选出的手法独立复核，"
        f"相对 V1 的中位数为 **{percent(median(r.after.pct for r in hus))}**。"
        f"{recs} 档更换后的增益超过差值 95% 半宽，其余 {len(hus) - recs} 档建议保留。"
        "每档的推荐动作、场均重击命中、前三次满影率和蒸发率见 [hutao.csv](hutao.csv)。"
    )
    add(
        "一命及以上，V3 满影只需三次普攻动作。A 为普攻，Z 为重击，3AZ 指三次普攻接重击。"
        "“闪/跳”优先冲刺取消，条件不足时跳跃。简写只替换开 E 后前三次重击前的普攻，"
        "除列明的改动外保留原取消、后续手法及队友动作。带 E 的整段描述替换胡桃站场段。"
    )
    add(
        table(
            "队伍 | 档数 | V3 原手法比 V1 中位 | 入选手法比 V1 中位 | 建议换手法 | 固定 3AZ×3 明确下降",
            [
                [
                    rr[0].title,
                    len(rr),
                    percent(med(rr)),
                    percent(median(r.after.pct for r in rr)),
                    sum(r.swap for r in rr),
                    sum(r.third.state == "下降" for r in rr),
                ]
                for rr in teams.values()
            ],
        )
    )
    add("### 4 金建议")
    show = [r for r in hus if r.g == 4]
    add(
        table(
            "队伍与推荐脚本 | V1 原 | V3 原 | V3 建议 | 换手法收益 | 建议比 V1 | 建议",
            [
                [
                    f"[{r.title}](hutao/{r.k}-04.txt)",
                    f"{r.z.x:,.0f}",
                    f"{r.z.y:,.0f}",
                    f"{r.after.y if r.swap else r.z.y:,.0f}",
                    f"{r.gain.diff:+,.0f} ± {r.gain.half:,.0f}" if r.swap else "—",
                    percent(r.after.pct if r.swap else r.z.pct),
                    r.label if r.swap else "保留原手法",
                ]
                for r in show
            ],
        )
    )
    add(
        "蝶影按建议可把场均重击命中从 42.0 增至 54.0，胡桃个人 DPS 从 173,794 升至 175,823，仍低于 V1 的 183,052。"
        "夜渡可挽回部分损失。云中候选 3AZ → 4AZ → 3AZ 的收益为 +1,043 ± 1,174 DPS，区间跨零。三水筛选保留原手法。"
    )
    add("### 只把起手换成三轮 3AZ 会怎样")
    add(
        f"后续动作不变时，相对 V3 原手法有 {three['下降']} 档明确下降、{three['上升']} 档明确上升、"
        f"{len(hus) - three['下降'] - three['上升']} 档相同或不确定。重击更早打出会改变蒸发和后续动作时机。"
        "例如夜渡的重击次数增加，蒸发率却明显下降。以下均为 4 金 V3。"
    )
    add(
        table(
            "队伍 | 原手法 | 3AZ×3 | 相对原手法 | 4AZ×3 | 重击蒸发率 原 → 3AZ×3",
            [
                [
                    r.title,
                    f"{r.z.y:,.0f}",
                    f"{r.third.y:,.0f}",
                    percent(r.third.pct),
                    f"{r.fourth.y:,.0f}",
                    f"{r.traces[1][1]:.1f}% → {r.traces[2][1]:.1f}%",
                ]
                for r in show
            ],
        )
    )
    add("## 单列的补充结果")
    add("[专项逐人明细](extra-members.csv) · 所有专项与主榜分开计分。")
    add("### 烟绯与尼可的 4 金专场")
    add(
        "服务器另外发布了 7 队共 161 种 4 金分配。表内采用各队锁定首选，"
        "[全部分配](extra-yanfei.csv)与[上次专场](../live-120-2026-12-14/four-results.csv)按队伍编号和分配编号对应。"
        "专场的首选可能与逐金榜不同。"
    )
    add(
        table(
            "队伍 | V1 | V3 | 队伍涨跌 | 烟绯个人涨跌",
            [
                [title, f"{z.x:,.0f}", f"{z.y:,.0f}", percent(z.pct), percent(solo.pct)]
                for title, z, solo in special
            ],
        )
    )
    add("### 未发布逐档脚本的 5 支魈队")
    add(
        "项目默认生成每档配置并校验金数，未做寻优。仅供观察机制变化。"
        "[176 档独立测试](extra-xiao.csv)不计入主榜。"
    )
    add(
        table(
            "队伍 | 档数 | 4 金 | 12 金 | 24 金 | 全档中位",
            [
                [rr[0].title, len(rr), *[percent(med(rr, n)) for n in (4, 12, 24, None)]]
                for rr in group(supplement, lambda r: r.k).values()
            ],
        )
    )
    add("### 重云固定阵容")
    add(
        "主榜无重云站场队。另用[重云、零命夜兰、六命行秋、五命班尼特](chongyun.txt)每版各跑 512 场，"
        "沿用两版都可执行的普攻循环，未优化配装或手法。"
    )
    add(
        table(
            "重云 | V1 → V3 队伍 | 队伍涨跌 | 队伍差值 ± 95% 半宽 | V1 → V3 个人 | 个人涨跌 | 起始种子",
            [
                [
                    f"{c} 命",
                    f"{z.x:,.0f} → {z.y:,.0f}",
                    percent(z.pct),
                    f"{z.diff:+,.0f} ± {z.half:,.0f}",
                    f"{solo.x:,.0f} → {solo.y:,.0f}",
                    percent(solo.pct),
                    seed,
                ]
                for c, z, solo, seed in chong
            ],
        )
    )
    add("## 数据来源与复核")
    add(
        "- [服务器公开主榜](https://caomao.wiki/assets/kirara-120-c1-index.js)版本 7.3.50，修订号 1797256925479。"
        "53 队 1,861 档，其中阶段 1 有 778 档、阶段 2 有 1,083 档。"
        "1,321 份脚本复用同版本存档，540 份从公开详情补齐。"
        "全部核对队伍、金数、阶段、时间、历史均值与索引中脚本正文的 SHA-256 前 16 位。"
        "另外对照 [4 金复核](https://caomao.wiki/assets/kirara-120-c1-four-review.js)和"
        "[局部优化](https://caomao.wiki/assets/kirara-120-c1-four-local.js)。"
        "范围限于这些公开方案，不含后台试算和各阶段被替换的旧解。此次未写入服务器。\n"
        "- 两版共用当前模拟器核心。V1 以 Go overlay 回放 df42eb44d 的启玄相关文件，"
        "V3 使用当前 7.3.52 实现。其他角色的模拟修正同时应用于两版。"
        "主表以复测 V1 为基线，历史分数单列。配置、武器、命座、圣遗物和脚本条件固定，实际动作次数可变。\n"
        "- 120 秒单目标，100 级、10% 抗性，每 6 秒回 1 点能量。沿用原榜首命优惠。每档两版使用同一批种子。"
        "主榜每版共 265,344 场，4 金和胡桃各档每版 256 场，其他档 128 场。烟绯专场每档每版 256 场。"
        "95% 半宽按场次配对差的样本标准差 × 1.96 / √场数计算。小于 0.000001 的 DPS 差按零处理。\n"
        "- 胡桃各档均至少一命。先试 20 组起手与原手法（12 场筛选、48 场复核），再改后续普重、取消、下落和收尾"
        "（10 场筛选、48 场复核）。两个阶段使用各自种子，入选后再用独立 256 场与原手法配对。"
        "“建议”只在这轮复核差值大于半宽时更换。逐档区间未做多重比较校正，按建议筛选后的改善可能偏乐观。"
        "结果仅覆盖已测试的循环。"
    )
    add("### 本地复跑")
    add(
        "在仓库根目录用 Python 3、requests、Go 与上述 Git 版本运行下列命令。"
        "脚本缓存目录为 .gcsim-runs/v3-v1-20261228。改动模拟器或脚本后，请另用空目录进行复测。"
        "默认从 [scripts.zip](scripts.zip) 中读取索引和配置，无需重新下载线上详情。也可按 CSV 所列种子、场数和路径单独复跑。"
        "其中 main 保留原始脚本，hutao 提供各档建议脚本。dpsbench 运行前会把首行 iteration 设为该档复测场数。"
    )
    add(
        '~~~powershell\n$report = "reports/v3-v1-2026-12-28"\n'
        + "\n".join(
            'python -B -X utf8 "$report/' + file + '.py"'
            for file in ("build", "collect", "measure", "hutao", "rotation", "extra", "report", "verify")
        )
        + "\n~~~"
    )
    target.write_bytes(("\n\n".join(lines) + "\n").encode())
