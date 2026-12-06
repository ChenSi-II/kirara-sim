# 菲林斯 0 命非专武输出复查

每份配置仅 1 次、90 秒，logs=true。独立随机种子，不能将此次差值解释为中位 DPS 的变化。

原配置 job 051e9a33ba27，DPS 103403.86，总伤害 9306347.54。逐击日志总和与统计一致。
补普攻配置 job 34abf37fdfc0，DPS 101495.09。
原历史 1000 次复测中位 DPS 101164.27；本次单样本不是新的中位估计。

配置：全员 C0、90级、天赋9/9/9，90级R5武器；flins deathmatch/nightoftheskysunveiling，ineffa sacrificersstaff/aubadeofmorningstarandmoon，columbina sacrificialjade/aubadeofmorningstarandmoon，sucrose sacrificialfragments/viridescentvenerer。目标100级10%抗性。

| 角色（反应归属按引擎） | DPS | 占比 |
|---|---:|---:|
| flins | 34725.05 | 33.58% |
| ineffa | 41960.81 | 40.58% |
| columbina | 25947.06 | 25.09% |
| sucrose | 770.95 | 0.75% |

## 伤害来源（原轴单样本）

| 角色/来源 | 命中次数 | 总伤害 | 每次平均伤害 |
|---|---:|---:|---:|
| ineffa/Cleaning Mode: Carrier Frequency | 6 | 27057.98 | 4509.66 |
| ineffa/Birgitta | 47 | 230540.17 | 4905.11 |
| ineffa/Supreme Instruction: Cyclonic Exterminator | 3 | 106780.19 | 35593.40 |
| columbina/Skill | 6 | 74471.15 | 12411.86 |
| columbina/lunarcharged | 15 | 512197.67 | 34146.51 |
| columbina/Skill (DoT) | 44 | 315996.61 | 7181.74 |
| columbina/Burst | 2 | 42522.34 | 21261.17 |
| ineffa/Birgitta (A1) | 45 | 2253996.74 | 50088.82 |
| sucrose/Astable Anemohypostasis Creation-6308 | 6 | 12279.55 | 2046.59 |
| sucrose/swirl-electro | 6 | 42829.45 | 7138.24 |
| sucrose/swirl-hydro | 2 | 14276.48 | 7138.24 |
| flins/Arcane Light (0 dmg) | 5 | 0.00 | 0.00 |
| flins/Northland Spearstorm | 10 | 125702.71 | 12570.27 |
| flins/lunarcharged | 7 | 360928.83 | 51561.26 |
| flins/Thunderous Symphony | 16 | 2568689.68 | 160543.11 |
| flins/Normal 0 (Skill) | 5 | 21453.89 | 4290.78 |
| flins/Normal 1 (Skill) | 5 | 21656.31 | 4331.26 |
| flins/Normal 2 (Skill) | 5 | 26823.10 | 5364.62 |
| columbina/Gravity Interference (Lunar-Charged) | 14 | 1390047.29 | 99289.09 |
| ineffa/lunarcharged | 26 | 1158097.41 | 44542.21 |

## 发现

- 原轴完成5段菲林斯站场，每段启动E、两次派生E；Q只施放8次。第3、5段第二次Q跳过。对应派生Q的ready逻辑只检查30能量，故此处是能量不足。没有阻塞式能量等待不代表没有能量问题。
- 原轴两次派生E之间只打3A。例如第一段A3在548帧开始，下一E在788帧，相隔4秒（包括A3本身的动作时间）；冷却等待期间后台仍输出。
- 原轴failed_actions中的skill_cd为菲林斯22.70秒、伊涅芙4.03秒、哥伦比娅15.53秒。这些是引擎失败动作等待统计，不等于全队停伤时间，也不能直接从分母扣除。
- 补普攻只替换两段EQ之间的3A+阻塞E为3A+while skill.ready==0普攻+E，其余配置不变。普攻15→47，Q8→9，菲林斯skill_cd22.70→5.73秒。本次总DPS没有提高；独立单样本不足以判断策略收益。
- 哥伦比娅character_details.snapshot初始暴击率1.218105，暴伤1.094405。初始面板已暴击溢出；默认词条需要重新分配。
- 四人本次常用动作存在细分取消帧；未发现兹白式普攻统一保守估计表。仅代表源码检查，不代表所有帧数都经过游戏实测。菲林斯普通A4的同一数组元素重复写39/40，是未影响本次原轴A1-A3的另一个待核对项。
