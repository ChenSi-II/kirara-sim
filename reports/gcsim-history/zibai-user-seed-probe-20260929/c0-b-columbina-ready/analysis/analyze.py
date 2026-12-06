"""Read B's existing result; write a reconciled breakdown and a static chart. No network."""
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASE = HERE.parent
ROOT = CASE.parents[2]
raw_bytes = (CASE / "result.json").read_bytes()
raw = json.loads(raw_bytes)
stats = raw["statistics"]
manifest = json.loads((CASE.parent / "manifest.json").read_text())
case = next(c for c in manifest["cases"] if c["id"] == CASE.name)
assert raw["config_file"].rstrip() == case["config"].rstrip()
assert hashlib.sha256(case["config"].encode()).hexdigest() == case["configSha256"]
assert raw["sim_version"] == manifest["simulatorVersion"]
assert stats["iterations"] == 1000
duration = stats["duration"]["mean"]
assert duration == 90 and stats["duration"]["sd"] == 0
mean = stats["dps"]["mean"]
assert math.isclose(mean * duration, stats["total_damage"]["mean"], rel_tol=1e-10)
names = {"columbina": "哥伦比娅", "zibai": "兹白", "illuga": "叶洛亚", "linnea": "莉奈娅"}
labels = {
    "Burst": "Q 直接伤害", "Skill": "E 施放伤害", "Skill (DoT)": "E 持续伤害",
    "Gravity Interference (Lunar-Crystallize)": "引力干涉·月结晶",
    "Lunar Phase Fourth-Hit Additional DMG": "第四击追加伤害",
    "Spirit Steed's Stride 1": "灵驹飞踏·第一段",
    "Spirit Steed's Stride 2": "灵驹飞踏·第二段",
    "Dawnbearing Songbird": "E 衔莺破晓", "Shadowless Reflection": "Q 鉴照无影直接伤害",
    "Heavy Overdrive Hammer": "露米加力重锤", "Lumi Pound-Pound Pummeler": "露米捶捶乱打",
    "lunarcrystallize": "独立 lunarcrystallize 反应条目",
}
for hit in ["1-1", "2-1", "3-1", "3-2", "4-1"]:
    labels["Lunar Phase Normal " + hit] = "强化普攻 " + hit

# The server groups damage by source names, not reaction tags. These four labels
# are mapped to the local skill definitions, separately from literal reaction entries.
lunar_refs = {
    "Gravity Interference (Lunar-Crystallize)": ("10000125", "11252_9"),
    "Spirit Steed's Stride 2": ("10000126", "11262_9"),
    "Lunar Phase Fourth-Hit Additional DMG": ("10000126", "11262_10"),
    "Heavy Overdrive Hammer": ("10000130", "11302_3"),
}
for source, (avatar_id, skill_id) in lunar_refs.items():
    avatar = json.loads((ROOT / f"modified_data/Avatars/{avatar_id}.json").read_text())
    skill = next(s for s in avatar["Skills"][1]["logic"]["skills"] if s["id"] == skill_id)
    tags = skill["tag"] if isinstance(skill["tag"], list) else [skill["tag"]]
    assert "LunarCrystallize" in tags, source

characters = []
for i, detail in enumerate(raw["character_details"]):
    personal = stats["character_dps"][i]["mean"]
    sources = []
    for source, values in stats["source_dps"][i]["sources"].items():
        assert source in labels
        dps = values["mean"]
        hits = stats["source_damage_instances"][i]["sources"][source]["mean"]
        category = "reaction" if source == "lunarcrystallize" else "lunar_skill" if source in lunar_refs else "other"
        sources.append({"key": source, "label": labels[source], "category": category, "meanDps": dps,
                        "teamPercent": dps / mean * 100, "personalPercent": dps / personal * 100,
                        "meanDamageInstances": hits, "pooledDamagePerInstance": dps * duration / hits})
    assert math.isclose(sum(s["meanDps"] for s in sources), personal, rel_tol=1e-10)
    snap = detail["snapshot"]
    characters.append({"id": detail["name"], "name": names[detail["name"]], "meanDps": personal,
                       "meanDamage": personal * duration, "teamPercent": personal / mean * 100,
                       "fieldSeconds": stats["field_time"][i]["mean"],
                       "actions": stats["character_actions"][i]["sources"],
                       "waits": stats["failed_actions"][i], "energySources": stats["total_source_energy"][i],
                       "endingEnergy": stats["end_stats"][i]["ending_energy"],
                       "snapshot": {"hp": snap[3], "def": snap[2], "em": snap[8], "er": snap[7], "cr": snap[9], "cd": snap[10]},
                       "sources": sorted(sources, key=lambda s: -s["meanDps"])})
assert math.isclose(sum(c["meanDps"] for c in characters), mean, rel_tol=1e-10)
assert math.isclose(sum(c["fieldSeconds"] for c in characters), duration, abs_tol=0.1)

# Independently reconstruct Columbina's static CR from local character/weapon data
# and the immutable artifact export; do not treat a combat snapshot as buff uptime.
avatar = json.loads((ROOT / "modified_data/Avatars/10000125.json").read_text())
weapon = json.loads((ROOT / "modified_data/Weapons/14424.json").read_text())
weapon_cr = weapon["StatsModifier"]["FIGHT_PROP_CRITICAL"]
cr_parts = {"base": avatar["CritRate"], "ascension": avatar["StatsModifier"]["Ascension"][-1]["FIGHT_PROP_CRITICAL"],
            "weapon": weapon_cr["Base"] * weapon_cr["Levels"]["90"], "artifacts": raw["character_details"][0]["stats"][9]}
assert math.isclose(sum(cr_parts.values()), characters[0]["snapshot"]["cr"], abs_tol=1e-8)

buckets = stats["damage_buckets"]["buckets"]
bucket_seconds = duration / len(buckets)
assert bucket_seconds == 0.5 and stats["damage_buckets"]["bucket_size"] == 30
assert math.isclose(sum(b["mean"] for b in buckets), mean * duration, rel_tol=1e-10)
intervals = []
for start in range(0, len(buckets), 20):
    damage = sum(b["mean"] for b in buckets[start:start + 20])
    intervals.append({"start": start * bucket_seconds, "end": (start + 20) * bucket_seconds, "meanDps": damage / 10})
group_dps = {key: sum(s["meanDps"] for c in characters for s in c["sources"] if s["category"] == key)
             for key in ["reaction", "lunar_skill", "other"]}
result = {"sourceSha256": hashlib.sha256(raw_bytes).hexdigest(), "configSha256": case["configSha256"],
          "engine": raw["sim_version"], "iterations": 1000, "duration": duration, "dps": stats["dps"],
          "meanTotalDamage": stats["total_damage"]["mean"], "characters": characters, "groupMeanDps": group_dps,
          "lunarSkillClassification": lunar_refs, "columbinaStaticCritRateParts": cr_parts,
          "elements": stats["element_dps"], "reactionCounts": stats["source_reactions"],
          "targetAuraUptime": stats["target_aura_uptime"], "tenSecondIntervals": intervals,
          "notes": ["Shares are ratios of mean damage, not a decomposition of median DPS or marginal support value.",
                    "Lunar skill classification uses local skill tags; server source labels are retained.",
                    "Per-instance damage is pooled damage / pooled instances, including crit and buff variation.",
                    "Time curves use mean damage buckets; snapshots do not describe dynamic buff uptime."]}
(HERE / "breakdown.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")

lines = ["# B：伤害与动作明细", "", "数据只取本地已完成的 B，未修改配装、动作或发起新计算。", "",
         f"1000 次 × 90 秒；中位 DPS **{stats['dps']['q2']:,.2f}**，平均 DPS **{mean:,.2f}**，平均总伤害 **{mean * duration:,.2f}**。",
         f"P25–P75 为 {stats['dps']['q1']:,.2f}–{stats['dps']['q3']:,.2f}，描述模拟分布，不是中位数置信区间。", "",
         "占比统一用平均伤害相除；不把各角色均值与全队中位数混用，也不把账面归属理解为辅助的边际贡献。", "",
         "![伤害构成与时间分布](damage-breakdown.png)", "", "## 角色归属", "",
         "| 角色 | 平均 DPS | 平均总伤害 | 全队占比 | 平均站场秒 | 站场占比 |", "|---|---:|---:|---:|---:|---:|"]
for c in sorted(characters, key=lambda c: -c["meanDps"]):
    lines.append(f"| {c['name']} | {c['meanDps']:,.2f} | {c['meanDamage']:,.0f} | {c['teamPercent']:.2f}% | {c['fieldSeconds']:.2f} | {c['fieldSeconds']/duration*100:.2f}% |")
lines += ["", "## 伤害来源", "", "每次伤害均值是总伤害除以伤害实例数，含暴击与增益变化，不是固定的一次技能伤害。"]
for c in characters:
    lines += ["", "### " + c["name"], "", "| 来源 | 平均 DPS | 全队占比 | 本人占比 | 平均伤害实例数 | 每次伤害均值 |",
              "|---|---:|---:|---:|---:|---:|"]
    for s in c["sources"]:
        lines.append(f"| {s['label']} | {s['meanDps']:,.2f} | {s['teamPercent']:.2f}% | {s['personalPercent']:.2f}% | {s['meanDamageInstances']:.3f} | {s['pooledDamagePerInstance']:,.2f} |")
lines += ["", "## 月结晶与元素", "",
          f"独立 `lunarcrystallize` 条目合计 {group_dps['reaction']:,.2f} DPS，占 {group_dps['reaction']/mean*100:.2f}%。",
          f"再按本地技能标签加入引力干涉、灵驹飞踏第二段、第四击追加伤害和露米加力重锤，合计占 {(group_dps['reaction']+group_dps['lunar_skill'])/mean*100:.2f}%。",
          "分类映射保存在 breakdown.json，灵驹飞踏第一段未计为月结晶。", "",
          f"引擎元素统计：岩伤 {stats['element_dps']['geo']['mean']/mean*100:.2f}%，水伤 {stats['element_dps']['hydro']['mean']/mean*100:.2f}%。月结晶相关伤害归在岩元素，因此不能按角色元素推断伤害元素。", "",
          "## 动作与等待", "", "| 角色 | A | E | Q | 能量等待秒 | E 冷却等待秒 | 换人冷却等待秒 | 结束能量均值 |",
          "|---|---:|---:|---:|---:|---:|---:|---:|"]
for c in characters:
    counts = [c["actions"].get(a, {}).get("mean", 0) for a in ["attack", "skill", "burst"]]
    waits = [c["waits"][k]["mean"] for k in ["insufficient_energy", "skill_cd", "swap_cd"]]
    lines.append("| " + c["name"] + " | " + " | ".join(f"{v:.3f}" for v in counts + waits + [c["endingEnergy"]["mean"]]) + " |")
lines += ["", "E/Q 动作计数与造成伤害的次数不完全相同；施放后伤害可能尚未在 90 秒窗口内发生，单次动作也可能产生多段伤害。",
          "兹白 64 次普攻、20 次 E，匹配四组完整的参考站场结构；四段普攻各 16 次、第四击追加伤害 16 次，派生 E 两段各平均 15.9 次。",
          "缺少逐帧事件日志，不能仅凭聚合统计定位每次增益覆盖或断档。", "", "## 每 10 秒平均 DPS", "",
          "这些是同一批模拟按时间窗聚合的均值，不是每段中位数，也不是单次模拟录像。", "", "| 时间秒 | 平均 DPS |", "|---|---:|"]
for segment in intervals:
    lines.append(f"| {segment['start']:.0f}–{segment['end']:.0f} | {segment['meanDps']:,.2f} |")
lines += ["", "## 配装快照与限制", "", "snapshot 是引擎返回的一个属性快照，不是全程属性或增益覆盖率。", "",
          "| 角色 | 生命 | 防御 | 精通 | 充能 | 暴击 | 暴伤 |", "|---|---:|---:|---:|---:|---:|---:|"]
for c in characters:
    v = c["snapshot"]
    lines.append(f"| {c['name']} | {v['hp']:.0f} | {v['def']:.0f} | {v['em']:.2f} | {v['er']*100:.2f}% | {v['cr']*100:.2f}% | {v['cd']*100:.2f}% |")
lines += ["", f"哥伦比娅静态暴击率可独立重建：基础 {cr_parts['base']*100:.2f}% + 突破 {cr_parts['ascension']*100:.2f}% + 遗祀玉珑 {cr_parts['weapon']*100:.2f}% + 圣遗物 {cr_parts['artifacts']*100:.2f}% = {sum(cr_parts.values())*100:.2f}%。",
          "未计额外临时增益就已超过 100%；当前 default-build 有暴击预算溢出。这是配装改进线索，不能由此直接算出换装后的 DPS。",
          "也不能把兹白快照的 34.76% 暴击当作全程暴击率；有条件的套装/技能增益需要动态日志确认。", "",
          "哥伦比娅 Q 的直接伤害仅占全队约 0.62%，不代表 Q 的全部价值；领域等增益会反映在受益角色的伤害里。",
          "叶洛亚的账面占比约 5.39%，也不等于移除他的团队损失；增益、减抗和反应协同的边际收益需要另做对照，不能从本文件相减得到。", "",
          "原始输入：../result.json；可复算数据：breakdown.json；分析脚本：analyze.py。", ""]
(HERE / "analysis.md").write_text("\n".join(lines))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
font_path = Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
if font_path.exists():
    font_manager.fontManager.addfont(str(font_path))
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=str(font_path)).get_name()
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["font.size"] = 11
fig, axes = plt.subplots(2, 1, figsize=(11, 8.4), gridspec_kw={"height_ratios": [1, 1.15]}, layout="constrained")
fig.suptitle("B：伤害归属与输出节奏", fontsize=20, fontweight="bold")
ordered = sorted(characters, key=lambda c: -c["meanDps"])
colors = {"reaction": "#287B9C", "lunar_skill": "#D5842F", "other": "#B8C9D3"}
category_names = {"reaction": "独立月结晶反应条目", "lunar_skill": "月结晶技能（本地标签）", "other": "其他伤害"}
left = [0.0] * 4
for category in colors:
    widths = [sum(s["teamPercent"] for s in c["sources"] if s["category"] == category) for c in ordered]
    axes[0].barh([c["name"] for c in ordered], widths, left=left, height=0.55, label=category_names[category], color=colors[category])
    left = [a + b for a, b in zip(left, widths)]
for i, c in enumerate(ordered):
    axes[0].text(c["teamPercent"] + 0.7, i, f"{c['teamPercent']:.2f}%", va="center", fontsize=11)
axes[0].invert_yaxis()
axes[0].set_xlim(0, 53)
axes[0].set_xlabel("占全队平均伤害（%）")
axes[0].set_title("伤害记在谁名下，不等于其全部辅助价值", fontsize=12, loc="left", pad=15)
axes[0].legend(loc="upper center", bbox_to_anchor=(0.48, -0.22), ncol=3, frameon=False, fontsize=10)
axes[0].spines[["top", "right"]].set_visible(False)
window_dps = [sum(b["mean"] for b in buckets[j:j + 10]) / 5 for j in range(0, 180, 10)]
axes[1].stairs([v / 10000 for v in window_dps], list(range(0, 91, 5)), fill=True, alpha=0.2, color="#287B9C")
axes[1].stairs([v / 10000 for v in window_dps], list(range(0, 91, 5)), color="#287B9C", linewidth=2)
axes[1].axhline(mean / 10000, color="#B26021", linestyle="--", label=f"全程平均：{mean:,.0f} DPS")
axes[1].set(xlim=(0, 90), ylim=(0, max(window_dps) / 10000 * 1.2), xlabel="模拟时间（秒）", ylabel="平均 DPS（万）")
axes[1].set_title("每 5 秒的平均 DPS：1000 次模拟聚合，非单次录像", fontsize=12, loc="left", pad=13)
axes[1].legend(frameon=False, loc="upper left")
axes[1].spines[["top", "right"]].set_visible(False)
axes[1].grid(axis="y", alpha=0.15)
fig.savefig(HERE / "damage-breakdown.png", dpi=180)
fig.savefig(HERE / "damage-breakdown.svg")
plt.close(fig)
print(json.dumps({"meanDps": mean, "medianDps": stats["dps"]["q2"], "reactionShare": group_dps["reaction"] / mean * 100,
                  "lunarRelatedShare": (group_dps["reaction"] + group_dps["lunar_skill"]) / mean * 100,
                  "columbinaStaticCR": sum(cr_parts.values()), "report": str(HERE / "analysis.md")}, ensure_ascii=False, indent=2))
