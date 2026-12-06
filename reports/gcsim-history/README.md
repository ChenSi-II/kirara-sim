# 哥伦比娅队伍与远程 DPS 历史实验

2026-12-06 从 Ysin `.gcsim-runs/` 迁入。下列文件记录2026年9–10月的真实服务器计算，保留当时的配装、动作、引擎版本、迭代数与统计。**未用当前 kirara-sim 重新计算**；不同配置/版本/时长不能直接归因为轮转收益。

只读查看报告；新实验另建 `.gcsim-runs/` 目录。不要将历史搜索 input/state 的代码哈希改成新工具后继续训练，也不要覆盖历史报告。

## 常用报告

| 内容 | 报告 |
| --- | --- |
| 菲林斯／伊涅芙／哥伦比娅／砂糖：砂糖 E 条件 | [六组对照](flins-sucrose-probe-20260929/report.md) |
| 哥伦比娅／兹白／叶洛亚／莉奈娅：辅助 Q 与普攻次数 | [六组对照](zibai-user-seed-probe-20260929/report.md) |
| 菲林斯队：双暴配平与补普攻 | [四组对照](flins-balanced-comparison-20261003/report.md) |
| 菲林斯队：交替轴、充能与四大轮 | [结果](flins-double-cycle-er40-20261003/report.md) |

## 全部迁入实验目录

- [damage-recheck-20260929](damage-recheck-20260929/comparison.md)：3 份结果摘要。
- [damage-recheck-v2-20260929](damage-recheck-v2-20260929/comparison.md)：3 份结果摘要。
- [default-national-20260928](default-national-20260928)：1 份结果摘要。
- [default-national-recommend-20260928](default-national-recommend-20260928)：0 份结果摘要。
- [flins-balanced-comparison-20261003](flins-balanced-comparison-20261003/report.md)：4 份结果摘要。
- [flins-double-cycle-aligned-recheck-20261003](flins-double-cycle-aligned-recheck-20261003)：1 份结果摘要。
- [flins-double-cycle-er40-20261003](flins-double-cycle-er40-20261003/report.md)：1 份结果摘要。
- [flins-double-cycle-sucrose-c6-20261003](flins-double-cycle-sucrose-c6-20261003/report.md)：1 份结果摘要。
- [flins-er20-20261003](flins-er20-20261003/report.md)：1 份结果摘要。
- [flins-er20-four-loops-20261003](flins-er20-four-loops-20261003/report.md)：1 份结果摘要。
- [flins-local-baseline-20260929](flins-local-baseline-20260929)：0 份结果摘要。
- [flins-local-search-20260929](flins-local-search-20260929)：21 份结果摘要。
- [flins-local-search-20260929-before-1000](flins-local-search-20260929-before-1000)：0 份结果摘要。
- [flins-output-audit-20261003](flins-output-audit-20261003/report.md)：1 份结果摘要。
- [flins-output-fill-20261003](flins-output-fill-20261003)：1 份结果摘要。
- [flins-policy-probe-20260929](flins-policy-probe-20260929)：0 份结果摘要。
- [flins-ready-search-20260929](flins-ready-search-20260929)：0 份结果摘要。
- [flins-sucrose-probe-20260929](flins-sucrose-probe-20260929/report.md)：6 份结果摘要。
- [flins-user-seed-probe-20260929](flins-user-seed-probe-20260929/report.md)：10 份结果摘要。
- [zibai-default-build-20260929](zibai-default-build-20260929)：0 份结果摘要。
- [zibai-four-loops-20261003](zibai-four-loops-20261003/report.md)：3 份结果摘要。
- [zibai-four-loops-single-log-20261003](zibai-four-loops-single-log-20261003/timing-summary.md)：1 份结果摘要。
- [zibai-four-loops-with-logs-20261003](zibai-four-loops-with-logs-20261003/timing.md)：1 份结果摘要。
- [zibai-user-seed-probe-20260929](zibai-user-seed-probe-20260929/report.md)：6 份结果摘要。

## 工具入口

迁移后的运行、生成、搜索和只读汇总命令见 [tools/dps/README.md](../../tools/dps/README.md)。`config.gcsim` 是原输入，`result.json` 是原结果，`summary.json` 包含均值和分位数；P25–P75 是分布区间，不是置信区间。

运行脚本中的库引用已改到当前仓库；原输入/结果/配置哈希原样保留。未导入无关的 upstream 检出、临时锁或 Ysin 小程序页面。
