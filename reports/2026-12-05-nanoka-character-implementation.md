# 米提亚、瓦列里数值更新与安娜丝塔夏接入

依据 Nanoka 当前 7.2.54 完成角色表与可执行机制接入。原审计报告保留为修改前基线；本记录更新其中米提亚、瓦列里和安娜丝塔夏的状态。

## 更新内容

2026-12-12 补充。已按 [Lunaris 7.2.54 附着表](../pipeline/community/LUNARIS.zh-CN.md)更新安娜丝塔夏、米提亚和瓦列里。三人的普通战技均可通过 `particles` 和 `particle_delay` 设置产球，默认数量为零。下文保留 12 月 5 日的原始记录。

- 米提亚：15 级完整数值表，炉心 25 秒/CD 18 秒；C1 暴伤40%、C2精通123/234、C4精通300%、C6返还34%；E后6秒点按切换、1.5秒间隔；切换保留炉心期限/信标和普通E冷却，失效旧周期任务；稳态引爆改为精通缩放。
- 瓦列里：完整表更新，10级指令两列43.776%/131.328%攻击力；保留已实现的其他前台角色触发、C4上限及C6标记。
- 安娜丝塔夏：两种E、苍星圣冕、荣耀枪普攻、两类Q、封存与缩短、解封凯旋、三段裁灭、荣勋分享和C1–C6分支。角色注册、catalog、脚本别名、模拟器导入、UI/DB身份、图标、编辑器别名与本地化已接入。
- 换人：增加可选 SwapController；没有该接口的角色维持原有流程。封存目标在ReadyCheck/强制Exec均被挡住；荣耀解封首次点击对应队友由安娜施放下一段裁灭，不把队友切入；随后正常换人。特别保留原有空中动作限制。
- 安娜A4：初始二级风旋、创建升级1秒间隔、星扩散基础系数+10%、棱晶创建立即结算。兼容已有gadget路径与community路径；即时结算不增加周期循环。沃雅妮莎转换流荡风旋时亦检查升级规则。

## 网页补充资料

新增 `scripts/fetch_nanoka_combat.py`：获取角色正文外，还递归解析链接，保存网页的补充词条和hyperlinkparam。提交的7.2.54快照包含12条递归词条和147条参数记录，完整保留“裁灭”三段及点击不换人的规则。`web-source.json`保留站点角色加载代码及哈希，证明网页同时使用角色、item_all、hyperlink和hyperlinkparam。

两个生成器从提交的快照生成数值和展示身份，避免仅修改运行时浮点常量而下次生成回退。

## 明确尚不等于实测完整的部分

Nanoka未给出安娜的动作帧、每次封存缩短量、解封窗口长度、A4辉域额外增益幅度；角色attack/energy为空。临时参数 `seal_reduction=60`、`seal_icd=6`、`release_window=600` 均明确是未测假设。A4额外辉域冰/雷增伤用 `polestar_bonus` 百分数参数表示，**默认0，不虚构未知幅度**。风旋二级按现有引擎三层档映射。粒子未建模；场地、ICD、取消及部分时序亦未实测。

完整限制及使用方法见 `internal/characters/anastasya/README.md`。因此安娜已从完全缺失变为可执行、覆盖主要描述与命座分支的实现，不能标成已实测校准完成。

## 验证

专项与集成验证覆盖：

- 安娜15级全部天赋参数与保存的来源一致。
- 实际Player.ReadyCheck/Exec禁止封存切入、解封点击不换人、三段次数与标签、冰/星扩散转换、第三段命中恢复计时。
- 慈爱退场封存、合格星伤缩短与同帧限频、回场凯旋、荣勋分享/保留/到期、C2/C4/C6分支。
- 完整GCSL经过解析、求值、队列、冷却检查运行，两种释放方式均产生一段五斩+末次星伤、二段和三段各一次。
- 米提亚切换边界、保留资源和冷却、精通引爆、C4倍率；瓦列里实际指令加值。
- 安娜反应升级间隔、即时结算仍只保留一个周期任务；原有角色、反应与敌人伤害回归。

本机安装Go1.25，仓库要求Go1.27；工具链下载超时。测试使用临时 `/tmp/kirara-verify.mod`（仅将Go声明设为1.25），未修改仓库go.mod。角色、反应、模拟器和伤害相关测试在该配置通过。`pkg/core/event`的全仓库HookArgs检查受嵌套Go调用版本声明及尚未缓存的服务依赖限制，不能报告为通过；其限制与角色专项结果分别记录。

最终通过命令（源码未修改Go声明）：

```sh
GOTOOLCHAIN=local GOPROXY=off \
GOMODCACHE=/tmp/kirara-gomod GOCACHE=/tmp/kirara-gocache \
go test -modfile=/tmp/kirara-verify.mod \
  ./internal/characters/... ./internal/tests/characters \
  ./pkg/simulation ./pkg/reactable ./pkg/enemy ./pkg/core \
  ./pkg/core/combat ./pkg/core/attributes ./pkg/core/glog \
  ./pkg/core/task ./pkg/core/stacks
```

两个生成器重跑后的数值/catalog哈希一致；JSON可解析、补充词条裁灭三段原文保留，`git diff --check`通过。未执行提交。
