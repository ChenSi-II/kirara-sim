# Nanoka 7.2.54 战斗资料

2026-12-12 补充核对。模拟器已采用 Lunaris 同版提供的米提亚、瓦列里、安娜丝塔夏及达妮卡的逐段附着量和专用冷却规则，详见[附着核对表与模拟结果](../../pipeline/community/LUNARIS.zh-CN.md)和[攻击记录快照](../../reports/2026-12-12-lunaris-7.2.54-attacks.json)。下文的空字段仅指 Nanoka 来源。

获取日期：2026-12-05。保存米提亚（10000136）、瓦列里（10000137）、安娜丝塔夏（10000149）的角色数据、网页补充词条、数值展开参数及网页加载源码证据。每份角色/补充数据都有原始 URL 和下载字节 SHA-256；不是仅从技能 JSON 推测网页内容。

`web-source.json` 记录角色页的前端加载逻辑：并行请求角色、item_all、hyperlink 和 hyperlinkparam。战斗描述中的 `LINK#N...` 等引用需要继续读取 hyperlink；`hyperlinks.json` 递归保存这三名角色引用的 12 条词条，包括**加护、封存、苍星圣敕·凯旋、苍星圣敕·裁灭、辉映·星烁、擢升**。裁灭三段的完整原文、首次点击队友不换人的规则均在其中。`hyperlinkparams.json` 保存引用参数及对应角色各等级的参数展开数据。

刷新：

```sh
python3 scripts/fetch_nanoka_combat.py --version 7.2.54 \
  --character mitya=10000136 --character valeriy=10000137 \
  --character anastasya=10000149
python3 scripts/generate_mitya_valeriy_data.py
python3 scripts/generate_anastasya_data.py
```

获取脚本支持 `--cache-dir` 回放原始缓存，包含 `character/ID.json`、`character.json`、`hyperlink.json` 和 `hyperlinkparam.json`。刷新会覆盖该版本的这组来源快照，应先检查源站变化并审阅生成结果。旧版 7.1.51 快照保留用于追溯，米提亚/瓦列里生成器现读取本目录。

这三名角色的 `attack`、`energy` 资料为空。网页也没有给出安娜每次缩短封存的数值、解封窗口长度、A4 辉域额外提升幅度。网页源码是资料展示程序，不是游戏运行时代码，不能从加载逻辑获得未公布的游戏数值。实现与未测假设见 [安娜丝塔夏说明](../../internal/characters/anastasya/README.md)。
