"""Team hypotheses and curated equipment pools for the Qixuan preview."""
from typing import NamedTuple


class Team(NamedTuple):
    key: str
    title: str
    names: tuple
    goal: str
    rationale: str
    family: str


def team(key, title, names, goal, reason, family):
    return Team(key, title, tuple(names.split()), goal, reason, family)


# First slot is the on-field driver, other slots give the initial support order.
TEAMS = [
    team('frost', '甘雨 · 霜庭', 'ganyu pingmo qingping escoffier', 'freeze',
         '萍末挂水，青枰触发多冰额外绽发并共享棋盘增益。爱可菲在全冰水编队中减抗，兼顾回复。', '冰水'),
    team('verdict', '烟绯 · 荷池', 'yanfei pingmo yelan bennett', 'vaporize',
         '萍末提供涤尘和双水，夜兰用普攻协同续水。班尼特加攻后，比较满印重击与普攻穿插的蒸发收益。', '蒸发'),
    team('lotus', '甘雨 · 熔莲', 'ganyu zhongli bennett xiangling', 'melt',
         '钟离同时承担启玄、减抗和护盾，班尼特给香菱锁面板。单冰用战技布莲，比较大招与重击争抢火底的代价。', '融化'),
    team('ink', '烟绯 · 雨帘', 'yanfei yelan xingqiu bennett', 'vaporize',
         '保留夜兰和班尼特，以行秋替换萍末。雨帘剑提供额外挂水和抗打断，观察连续重击能否稳定蒸发。', '蒸发'),
    team('yaksha', '魈 · 风翎', 'xiao faruzan furina xianyun', '',
         '珐露珊减风抗，闲云抬血叠芙宁娜气氛值并给下落加成。让闲云和魈相邻施法，争取大合仪返能。', '下落'),
    team('butterfly', '胡桃 · 蝶影', 'hutao zhongli pingmo yelan', 'vaporize',
         '钟离保障低血量输出，夜兰与萍末补水。比较普重比例、跳跃和冲刺取消，以及收尾爆发对下轮血线的影响。', '蒸发'),
    team('quicken', '刻晴 · 雷痕', 'keqing zhongli nahida fischl', 'aggravate',
         '钟离激活合仪并减抗，纳西妲维持激元素，菲谢尔依靠高频雷反应追击。比较二段战技、爆发和重击顺序。', '激化'),
    team('icebow', '甘雨 · 纯冰水', 'ganyu furina qingping escoffier', 'freeze',
         '以芙宁娜替换萍末，爱可菲回复全队并维持冰水减抗。青枰提供洞阴，甘雨仍能打出多冰绽发。', '冰水'),
    team('bamboo', '魈 · 竹影', 'xiao pingmo faruzan xianyun', '',
         '萍末的前场涤尘可由下落消耗，后场技能也可独立消耗。对照芙宁娜版本，保留双风辅助。', '下落'),
    team('funeral', '胡桃 · 夜渡', 'hutao zhongli yelan xingqiu', 'vaporize',
         '传统双水加钟离，行秋减水抗并提供近身挂水。与萍末双水版本对照重击蒸发率和队友伤害。', '蒸发'),
    team('garden', '刻晴 · 莲雷', 'keqing nahida pingmo fischl', 'aggravate',
         '用萍末替换钟离，保留双雷与纳西妲。水底会消耗部分激元素，比较新增绽放伤害能否补回激化损失。', '激绽'),
    team('board', '青枰 · 棋局', 'qingping pingmo shenhe escoffier', 'freeze',
         '以青枰站场打冰伤，萍末与爱可菲后台触发独立落子。申鹤补充冰翎，观察棋盘提子和站场普攻的占比。', '冰水'),
    team('dice', '夜兰 · 破局', 'yelan zhongli pingmo xingqiu', '',
         '夜兰站场以普攻驱动玲珑和雨帘剑，穿插络命丝与破局。三水共享充能，钟离承担护盾和减抗。', '协同'),
    team('jade', '萍末 · 三景', 'pingmo zhongli yelan xingqiu', '',
         '与夜兰站场队使用相同四人，改由萍末前台触发池中荷。高命专门检验六命附魔与普攻追加值。', '协同'),
    team('stone', '钟离 · 岩脊', 'zhongli pingmo chiori albedo', '',
         '钟离持续布置岩脊并使用天星。阿贝多造物参与共鸣，千织借造物追加人偶，萍末触发双特性队友联动。', '共鸣'),
    team('plum', '胡桃 · 云中', 'hutao furina yelan xianyun', 'plunge-vape',
         '闲云提供腾空和下落增益，芙宁娜将治疗转为增伤。普攻触发夜兰，比较重击接下落与连续下落的蒸发。', '下落'),
    team('mist', '甘雨 · 冰翎', 'ganyu pingmo qingping shenhe', 'freeze',
         '申鹤以长按战技强化重击并提供冰翎。与爱可菲版本只换一个位置，保留多冰和合仪，比较单体冰伤。', '冰水'),
    team('shield', '烟绯 · 岩契', 'yanfei zhongli yelan pingmo', 'vaporize',
         '钟离替换班尼特，在护盾下比较减抗、岩脊消耗水底和双水补给。高金也可检验钟离二命前台增伤。', '蒸发'),
    team('cloud', '闲云 · 鹤鸣', 'xianyun furina faruzan zhongli', '',
         '闲云自己站场，风系减抗与芙宁娜增伤叠加，钟离提供显阳。高命尝试多次朝起鹤云与下落冲击。', '下落'),
    team('budget', '烟绯 · 行秋', 'yanfei xingqiu yelan sucrose', 'vaporize',
         '砂糖扩散并分享精通，夜兰激活合仪，行秋补水。与班尼特队对照扩散和精通在双水中的价值。', '蒸发'),
    team('kindling', '甘雨 · 薪火', 'ganyu zhongli nahida dehya', 'melt',
         '纳西妲与迪希雅用草火维持燃烧，钟离负责合仪和减抗。比较冰莲与大招消耗火底后，蓄力绽放能否继续融化。', '燃融'),
    team('kiln', '甘雨 · 炉火', 'ganyu zhongli nahida xiangling', 'melt',
         '保留钟离和纳西妲，换香菱提高持续挂火频率。没有班尼特供能，重点检查长战中的旋火轮次数与霜华矢融化率。', '燃融'),
    team('torch', '甘雨 · 燃枝', 'ganyu bennett nahida xiangling', 'melt',
         '纳西妲接双火，班尼特给香菱供能并提供攻击力。这一组主动舍弃洞阴与护盾，测量火底稳定性是否能补偿失去的合仪。', '燃融'),
    team('omen', '甘雨 · 星霜', 'ganyu qingping mona charlotte', 'freeze',
         '仅甘雨需要限定角色投入。莫娜用星异集中增伤，夏洛蒂负责治疗和后台冰，青枰满足合仪。挂水时间短，需观察冰伤命中时的冻结比例。', '冰水'),
    team('appeal', '烟绯 · 明判', 'yanfei xingqiu qingping bennett', 'vaporize',
         '四名四星从零金起算。青枰与烟绯组成合仪，班尼特加攻，行秋靠普攻补水。冰附着可能触发融化或碎冰，需结合蒸发与总伤害判断。', '蒸发'),
    team('harbor', '烟绯 · 莲雨', 'yanfei pingmo xingqiu bennett', 'vaporize',
         '用行秋替代夜兰，保留双水和班尼特。以一名限定角色启动萍末的涤尘，比较行秋雨帘剑补水后的重击蒸发率。', '蒸发'),
    team('parcel', '刻晴 · 绮匣', 'keqing kirara fischl qingping', 'aggravate',
         '常驻刻晴搭三名四星。绮良良挂草与护盾、菲谢尔追击、青枰提供洞阴。对照冰元素与雷草共存时的超激化比例。', '激化'),
    team('tempest', '刻晴 · 疾风', 'keqing nahida fischl xianyun', 'aggravate',
         '把钟离换成闲云，保留双雷和持续草附着。闲云提供治疗与合仪，比较风套扩雷和自身减抗对雷痕、星斩与奥兹的收益。', '激化'),
    team('updraft', '魈 · 流风', 'xiao faruzan bennett xianyun', '',
         '班尼特取代芙宁娜，珐露珊和闲云保留下落核心。对照固定攻击加成与气氛值，检查双风辅助的爆发循环。', '下落'),
    team('tide', '夜兰 · 潮汐', 'yelan zhongli furina xianyun', '',
         '芙宁娜与夜兰构成双水，闲云群体治疗推进气氛值，钟离护盾减抗。由夜兰站场，用普攻驱动玲珑并穿插络命丝。', '协同'),
    team('stream', '萍末 · 飞泉', 'pingmo furina yelan xianyun', '',
         '三水协同，闲云群体治疗叠加气氛值。萍末站场以普攻驱动夜兰，也测试穿插下落消耗涤尘的收益。', '协同'),
    team('simmer', '萍末 · 锅巴', 'pingmo yelan bennett xiangling', '',
         '萍末和夜兰供水，班尼特为香菱供能并加攻，旋火轮与池中荷在近身范围交错。按全队蒸发次数和各自技能贡献检查双火收益。', '蒸发'),
    team('counter', '青枰 · 对弈', 'qingping pingmo ganyu escoffier', 'freeze',
         '与甘雨霜庭使用同一套四人。让甘雨主要提供大招和后台冰伤，青枰站场消耗前台涤尘，比较前后台落子和霜华矢的机会成本。', '冰水'),
    team('fireboard', '青枰 · 焰局', 'qingping zhongli bennett xiangling', '',
         '钟离保障合仪与近身输出，班尼特和香菱提供双火与持续火附着。观察青枰前台普重和后台提子与全队融化次数的变化。', '融化'),
    team('screen', '钟离 · 璇玑', 'zhongli pingmo albedo ningguang', '',
         '凝光的璇玑屏与阿贝多的阳华提供岩造物，钟离布柱形成共鸣。以凝光替换千织，比较较低投入能否维持岩伤和岩脊贡献。', '共鸣'),
    team('torrent', '胡桃 · 三水', 'hutao pingmo yelan xingqiu', 'vaporize',
         '用行秋替换钟离，三水互相供能，雨帘剑提供减伤和抗打断。低血量重击仍由胡桃主导，比较双水减抗与三水挂水频率。', '蒸发'),
    team('crown', '安娜丝塔夏 · 荣耀', 'anastasya mitya danica valeriy', '',
         '米提亚稳态炉心和达妮卡定锚持续挂雷，瓦列里提供护盾和弹幕。安娜丝塔夏长按战技站场，普攻缩短封存，争取打满三段裁灭。', '星超导'),
    team('snowstar', '安娜丝塔夏 · 飞雪', 'anastasya mitya qingping fischl', '',
         '青枰补冰和棋盘增益，菲谢尔以奥兹补雷，米提亚开启星超导。对照三雷护卫版本，检查荣耀普攻与裁灭的实际伤害。', '星超导'),
    team('beacon', '米提亚 · 信标', 'mitya anastasya danica valeriy', '',
         '与荣耀队同四人，安娜丝塔夏改用慈爱圣冕后台挂冰。米提亚站场开启过载炉心，重击消耗信标，瓦列里用特殊重击下达指令。', '星超导'),
    team('relay', '米提亚 · 接力', 'mitya qingping fischl valeriy', '',
         '仅米提亚需要限定投入。青枰持续落子挂冰、菲谢尔补雷，瓦列里提供护盾与指令。检查信标引爆在单冰三雷下的持续性。', '星超导'),
    team('anchor', '达妮卡 · 定锚', 'danica anastasya mitya valeriy', '',
         '保留信标、慈爱圣冕与指令。达妮卡站场积攒心意并穿插战技触发荡除之志，比较三名核心轮流站场时的总输出。', '星超导'),
    team('sweep', '达妮卡 · 清扫', 'danica mitya qingping fischl', '',
         '用青枰的棋盘补充冰附着，以奥兹增加后台命中。米提亚提供稳态炉心，达妮卡以附魔普攻和荡除之志持续站场。', '星超导'),
    team('snowblade', '神里绫华 · 雪刃', 'kamisatoayaka shenhe pingmo escoffier', 'freeze',
         '绫华冲刺附魔，用普攻和重击触发一命减冷却。申鹤用冰翎强化多段攻击，萍末持续挂水，爱可菲在全冰水队中减抗和治疗。', '冰水'),
    team('whiteheron', '神里绫华 · 白鹭', 'kamisatoayaka shenhe furina escoffier', 'freeze',
         '保留冰翎与减抗，改由芙宁娜提供增伤和后台水。爱可菲治疗联动气氛值，比较同金数下两种水位。', '冰水'),
    team('snowchess', '神里绫华 · 落雪', 'kamisatoayaka qingping pingmo escoffier', 'freeze',
         '青枰的棋盘由冰水命中推进，绫华爆发与重击集中触发。萍末提供后台水，爱可菲兼顾减抗与治疗，对照冰翎队。', '冰水'),
    team('crane', '闲云 · 天风', 'xianyun pingmo faruzan furina', '',
         '闲云给芙宁娜提供全队治疗，珐露珊减风抗并增伤。萍末补充后台伤害，比较用双水替代钟离护盾的单体收益。', '下落'),
]

# Append new parties so published table order and all original team keys survive.
ADDITIONS = [
    team('oracle', '烟绯 · 星谕', 'yanfei pingmo yelan nicole', 'vaporize',
         '萍末与夜兰持续补水，尼可替换荷池的班尼特。比较护盾和长效加攻对双 E 以及蒸发重击的收益。', '蒸发'),
    team('prism', '烟绯 · 映雨', 'yanfei yelan xingqiu nicole', 'vaporize',
         '行秋和夜兰双水，尼可提供双火、护盾和攻击力。与雨帘对照相同水位下普重、投影和补 E 的表现。', '蒸发'),
    team('lily', '烟绯 · 莲灯', 'yanfei pingmo xingqiu nicole', 'vaporize',
         '行秋补充近身水附着与减伤，萍末提供合仪和涤尘。对照莲雨中以班尼特为加攻位的循环。', '蒸发'),
    team('scroll', '烟绯 · 丹书', 'yanfei xingqiu qingping nicole', 'vaporize',
         '仅尼可需要限定投入。沿用明判的行秋和青枰，检查换掉班尼特后元素投影与冰附着对重击的影响。', '蒸发'),
    team('spell', '烟绯 · 双咏', 'yanfei yelan sucrose nicole', 'vaporize',
         '尼可与砂糖组成双魔导，夜兰激活合仪。比较先扩火与水协同启动的时机，实测单水能否支撑双 E。', '蒸发'),
    team('bloom', '烟绯 · 莲咏', 'yanfei pingmo sucrose nicole', 'vaporize',
         '萍末提供涤尘与合仪，砂糖和尼可激活魔导秘仪。与双咏对照，观察单水附着、充能和满印率。', '蒸发'),
    team('fable', '烟绯 · 风笺', 'yanfei xingqiu sucrose nicole', 'vaporize',
         '行秋供水，尼可和砂糖组成低投入双魔导。舍弃合仪，测量普重连段中蒸发和减抗的实际收益。', '蒸发'),
    team('summit', '魈 · 岩风', 'xiao faruzan zhongli bennett', '',
         '以钟离而非闲云补足合仪并减抗，珐露珊强化风伤，班尼特加攻。检验六命落地连 E 能否补足失去的下落加成。', '穿梭'),
    team('gale', '魈 · 莲风', 'xiao faruzan pingmo bennett', '',
         '萍末激活合仪并协同输出，班尼特和珐露珊覆盖爆发前段。比较连续下落和 E 密集的短轴。', '穿梭'),
    team('cloudbell', '魈 · 云谕', 'xiao faruzan nicole xianyun', '',
         '保留闲云和珐露珊，尼可长效加攻并供盾。测试投影、战技和奋羽能否利用完整的风伤增益。', '下落'),
    team('peak', '魈 · 岩鹤', 'xiao faruzan zhongli xianyun', '',
         '钟离提供减抗和护盾，闲云供能、治疗并强化下落，珐露珊减风抗。与芙宁娜及班尼特队对照。', '下落'),
    team('vow', '魈 · 逐羽', 'xiao faruzan pingmo nicole', '',
         '舍弃闲云，以萍末补足合仪。尼可提供护盾和长效加攻，珐露珊强化风伤，检查奋羽与连 E 的覆盖。', '穿梭'),
]
TEAMS.extend(ADDITIONS)
BY_KEY = {t.key: t for t in TEAMS}

# Stat templates specify scaling, legal main stats and paid/free alternatives.
# p = %HP, a = %ATK, d = %DEF, e = ER, m = EM, x = elemental DMG.
class Role(NamedTuple):
    weapons: tuple
    sets: tuple
    mains: tuple
    stats: str


def role(weapons, sets, mains, stats):
    return Role(tuple(weapons.split()), tuple(sets.split()), tuple(mains.split()), stats)


ROLES = {
    'nicole': role('oathsworneye favoniuscodex skywardatlas wanderingevenstar lostprayertothesacredwinds angelosheptades memoryofdust cranesechoingcall',
                   'celestialgift noblesseoblige emblemofseveredfate', 'aaa eaa aar aad axd exr', 'ae'),
    'kamisatoayaka': role('amenomakageuchi finaleofthedeep skywardblade favoniussword mistsplitterreforged harangeppakufutsu absolution primordialjadecutter',
                          'blizzardstrayer emblemofseveredfate marechausseehunter gladiatorsfinale', 'axd axr aad aar exd exr', 'ae'),
    'dehya': role('favoniusgreatsword sacrificialgreatsword wolfsgravestone earthshaker beaconofthereedsea athousandblazingsuns redhornstonethresher',
                  'tenacityofthemillelith goldentroupe vourukashasglow unfinishedreverie', 'pxr pxd axr axd', 'pa'),
    'mona': role('favoniuscodex prototypeamber thewidsith skywardatlas kagurasverity tomeoftheeternalflow starcallerswatch',
                 'noblesseoblige emblemofseveredfate tenacityofthemillelith', 'exr exd axr axd', 'ae'),
    'charlotte': role('favoniuscodex oathsworneye skywardatlas prototypeamber memoryofdust starcallerswatch cashflowsupervision',
                      'noblesseoblige songofdayspast tenacityofthemillelith', 'eaa eah aaa exr', 'ae'),
    'kirara': role('favoniussword thedockhandsassistant sacrificialsword skywardblade keyofkhajnisut freedomsworn primordialjadecutter',
                   'deepwoodmemories noblesseoblige tenacityofthemillelith', 'ppp ppr pxr exr', 'pae'),
    'ningguang': role('thewidsith skywardatlas prototypeamber lostprayertothesacredwinds kagurasverity cashflowsupervision memoryofdust',
                      'nighttimewhispersintheechoingwoods noblesseoblige emblemofseveredfate', 'axr axd aad exd', 'ae'),
    'anastasya': role('skywardharp favoniuswarbow thestringless sacrificialbow silverdawn aquasimulacra polarstar',
                      'epochaladvent noblesseoblige emblemofseveredfate', 'aar aad axr axd ear', 'ame'),
    'mitya': role('thewidsith skywardatlas sacrificialfragments wanderingevenstar starsealededict athousandfloatingdreams kagurasverity ningxuechenxin dawningfrost',
                  'epochaladvent gildeddreams goldentroupe disenchantmentindeepshadow', 'mmr mmd mxd mxr axd emr mmm', 'mae'),
    'danica': role('blazinglionfang wolfsgravestone serpentspine favoniusgreatsword torrentsofspring athousandblazingsuns beaconofthereedsea',
                   'epochaladvent thunderingfury gildeddreams', 'aar aad axd axr mxd exr', 'ame'),
    'valeriy': role('favoniussword skywardblade thealleyflash lionsroar freedomsworn mistsplitterreforged primordialjadecutter',
                    'noblesseoblige emblemofseveredfate epochaladvent heartofthefurnace', 'aar aad aaa axd exr', 'ae'),
    'ganyu': role('amosbow skywardharp hamayumi scionoftheblazingsun thefirstgreatmagic aquasimulacra hunterspath polarstar',
                  'blizzardstrayer wandererstroupe empyreansojourn marechausseehunter shimenawasreminiscence', 'axd axr aad exd', 'a'),
    'yanfei': role('thewidsith lostprayertothesacredwinds skywardatlas dodocotales surfsup tomeoftheeternalflow cashflowsupervision',
                   'wandererstroupe crimsonwitchofflames gildeddreams shimenawasreminiscence', 'axd axr mxd mxr', 'ame'),
    'hutao': role('dragonsbane deathmatch balladofthefjords primordialjadewingedspear staffofhoma staffofthescarletsands carpio',
                  'crimsonwitchofflames shimenawasreminiscence gildeddreams marechausseehunter', 'pxr pxd mxr mxd', 'pm'),
    'xiao': role('primordialjadewingedspear deathmatch lithicspear staffofhoma carpio calamityqueller',
                 'longnightsoath vermillionhereafter desertpavilionchronicle marechausseehunter', 'axd axr aad aar', 'ae'),
    'keqing': role('lionsroar wolffang theblacksword calamityofeshu mistsplitterreforged primordialjadecutter lightoffoliarincision',
                   'thunderingfury gildeddreams thundersoother', 'axr axd mxr mxd', 'am'),
    'pingmo': role('favoniuslance skywardspine thecatch primordialjadewingedspear carpio calamityqueller engulfinglightning',
                   'empyreansojourn emblemofseveredfate noblesseoblige', 'axr axd aar exr aad', 'ae'),
    'qingping': role('thewidsith skywardatlas favoniuscodex lostprayertothesacredwinds kagurasverity cashflowsupervision tomeoftheeternalflow',
                     'goldentroupe blizzardstrayer empyreansojourn noblesseoblige', 'axd axr aad exd', 'ae'),
    'zhongli': role('favoniuslance deathmatch primordialjadewingedspear thecatch jiegui staffofhoma carpio',
                    'empyreansojourn tenacityofthemillelith goldentroupe noblesseoblige', 'pxr pxd ppr ppd ppp', 'pae'),
    'yelan': role('favoniuswarbow sacrificialbow thestringless skywardharp aquasimulacra elegyfortheend polarstar',
                  'emblemofseveredfate empyreansojourn noblesseoblige', 'pxd pxr exr exd ppr', 'pe'),
    'xianyun': role('oathsworneye skywardatlas favoniuscodex thewidsith cranesechoingcall memoryofdust cashflowsupervision',
                    'noblesseoblige songofdayspast viridescentvenerer empyreansojourn', 'aaa eaa aar axd axr', 'ae'),
    'xingqiu': role('sacrificialsword favoniussword skywardblade fleuvecendreferryman primordialjadecutter mistsplitterreforged freedomsworn',
                    'emblemofseveredfate noblesseoblige', 'axr axd exr exd', 'ae'),
    'bennett': role('aquilafavonia skywardblade favoniussword thealleyflash mistsplitterreforged freedomsworn absolution',
                    'noblesseoblige emblemofseveredfate', 'exr axr exd eph', 'ae'),
    'xiangling': role('thecatch favoniuslance dragonsbane wavebreakersfin engulfinglightning staffofthescarletsands staffofhoma',
                      'emblemofseveredfate crimsonwitchofflames', 'exr exd axr axd', 'aem'),
    'fischl': role('thestringless skywardharp alleyhunter polarstar elegyfortheend aquasimulacra',
                   'goldentroupe gildeddreams thunderingfury', 'axr axd mxr mxd', 'am'),
    'nahida': role('sacrificialfragments thewidsith wanderingevenstar athousandfloatingdreams kagurasverity starcallerswatch',
                   'deepwoodmemories gildeddreams goldentroupe', 'mmr mxd mmd mxr mmm', 'mae'),
    'sucrose': role('sacrificialfragments wanderingevenstar favoniuscodex athousandfloatingdreams starcallerswatch hakushinring',
                    'viridescentvenerer', 'mmm emm', 'me!'),
    'faruzan': role('favoniuswarbow sacrificialbow skywardharp elegyfortheend polarstar aquasimulacra',
                    'tenacityofthemillelith noblesseoblige goldentroupe', 'exr axr axd exd', 'ae'),
    'furina': role('fleuvecendreferryman favoniussword festeringdesire splendoroftranquilwaters keyofkhajnisut primordialjadecutter',
                   'goldentroupe tenacityofthemillelith', 'ppr pxr epr pxd epd', 'pe'),
    'escoffier': role('favoniuslance deathmatch primordialjadewingedspear skywardspine symphonistofscents calamityqueller staffofhoma',
                      'goldentroupe blizzardstrayer noblesseoblige', 'axd axr aad exd', 'ae'),
    'shenhe': role('favoniuslance skywardspine wavebreakersfin calamityqueller engulfinglightning carpio',
                   'noblesseoblige blizzardstrayer', 'aaa eaa aar axd', 'ae'),
    'albedo': role('cinnabarspindle fluteofezpitzal wolffang urakumisugiri peakpatrolsong primordialjadecutter',
                   'huskofopulentdreams goldentroupe', 'dxr dxd ddr', 'd'),
    'chiori': role('fluteofezpitzal wolffang cinnabarspindle urakumisugiri primordialjadecutter peakpatrolsong',
                   'huskofopulentdreams goldentroupe', 'dxd dxr ddr', 'da'),
}

MELT = role('amosbow skywardharp scionoftheblazingsun thefirstgreatmagic hunterspath aquasimulacra astralvulturescrimsonplumage',
            'wandererstroupe shimenawasreminiscence gildeddreams empyreansojourn', 'mxd axd mxr axr', 'ame')


# Keep the seven original candidates first: an old plan or training corpus
# must keep its original meaning. The widened search is scoped to this pair.
NICOLE_CATALYSTS = (
    'starsealededict', 'reliquaryoftruth', 'athousandfloatingdreams',
    'kagurasverity', 'memoryofdust', 'vividnotions', 'tulaytullahsremembrance',
    'clashofkings', 'dawningfrost', 'balladoftheboundlessblue',
    'sacrificialfragments', 'sacrificialjade', 'mappamare',
)


def get_role(team, slot):
    name = team.names[slot]
    base = ROLES[name]
    if name == 'yanfei' and slot == 0 and 'nicole' in team.names:
        return base._replace(weapons=(*base.weapons, *NICOLE_CATALYSTS))
    if name == 'ganyu' and slot != 0:
        return base._replace(sets=('blizzardstrayer', 'emblemofseveredfate', 'noblesseoblige'),
                             mains=('axd', 'axr', 'exd', 'exr'), stats='ae')
    if name == 'danica' and slot != 0:
        return base._replace(sets=('goldentroupe', 'epochaladvent', 'noblesseoblige'))
    if name == 'xianyun' and 'keqing' in team.names:
        return base._replace(sets=('viridescentvenerer', 'noblesseoblige', 'empyreansojourn'))
    if name == 'ganyu':
        return MELT if team.goal == 'melt' else base._replace(stats='ae')
    if name == 'xianyun' and slot == 0:
        return base._replace(sets=('longnightsoath', 'marechausseehunter', 'desertpavilionchronicle'),
                             mains=('axr', 'axd', 'aar', 'aad'))
    if name == 'xianyun' and 'hutao' in team.names:
        return base._replace(sets=('viridescentvenerer', 'songofdayspast', 'noblesseoblige'))
    if name == 'qingping' and slot == 0:
        return base._replace(sets=('blizzardstrayer', 'empyreansojourn', 'goldentroupe'))
    if name == 'zhongli' and 'pingmo' in team.names:
        return base._replace(sets=('tenacityofthemillelith', 'empyreansojourn', 'goldentroupe', 'noblesseoblige'))
    if name == 'yelan' and 'pingmo' in team.names and 'xingqiu' in team.names:
        return base._replace(weapons=('thestringless', *[w for w in base.weapons if w != 'thestringless']))
    if 'furina' not in team.names and 'marechausseehunter' in base.sets:
        return base._replace(sets=tuple(s for s in base.sets if s != 'marechausseehunter'))
    return base
