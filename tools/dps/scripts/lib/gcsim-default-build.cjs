const crypto = require('node:crypto');

// Exceptions to the simulator's usual lowercase English name convention.
const CHARACTER_NAMES = {
  'Arataki Itto': 'itto', 'Kaedehara Kazuha': 'kazuha', 'Kamisato Ayaka': 'ayaka',
  'Kamisato Ayato': 'ayato', 'Kujou Sara': 'sara', 'Kuki Shinobu': 'shinobu',
  'Raiden Shogun': 'raiden', 'Sangonomiya Kokomi': 'kokomi',
  'Shikanoin Heizou': 'heizou', 'Yumemizuki Mizuki': 'mizuki'
};
const WEAPON_NAMES = { 'Lost Prayer to the Sacred Winds': 'lostprayer' };
const STAT_NAMES = {
  FIGHT_PROP_HP: 'hp', FIGHT_PROP_HP_PERCENT: 'hp%',
  FIGHT_PROP_ATTACK: 'atk', FIGHT_PROP_ATTACK_PERCENT: 'atk%',
  FIGHT_PROP_DEFENSE: 'def', FIGHT_PROP_DEFENSE_PERCENT: 'def%',
  FIGHT_PROP_CRITICAL: 'cr', FIGHT_PROP_CRITICAL_HURT: 'cd',
  FIGHT_PROP_CHARGE_EFFICIENCY: 'er', FIGHT_PROP_ELEMENT_MASTERY: 'em',
  FIGHT_PROP_HEAL_ADD: 'heal', FIGHT_PROP_PHYSICAL_ADD_HURT: 'physical%',
  FIGHT_PROP_FIRE_ADD_HURT: 'pyro%', FIGHT_PROP_WATER_ADD_HURT: 'hydro%',
  FIGHT_PROP_ELEC_ADD_HURT: 'electro%', FIGHT_PROP_WIND_ADD_HURT: 'anemo%',
  FIGHT_PROP_ROCK_ADD_HURT: 'geo%', FIGHT_PROP_ICE_ADD_HURT: 'cryo%', FIGHT_PROP_GRASS_ADD_HURT: 'dendro%'
};
const FLAT_STATS = new Set(['hp', 'atk', 'def', 'em']);
const SLOTS = ['flower', 'plume', 'sands', 'goblet', 'circlet'];
const sha256 = value => crypto.createHash('sha256').update(value).digest('hex');
const slug = value => String(value || '').toLowerCase().replace(/[^a-z0-9]/g, '');
const numberText = value => String(Number(value.toFixed(6)));

function characterName(meta) {
  if (!meta || !meta.name_en) throw new Error('角色缺少英文标识');
  if (meta.name_en === 'Traveler' || meta.name_en === 'Manekina') {
    throw new Error('旅行者／自定义角色需要明确元素形态映射，当前工具暂不导出');
  }
  return CHARACTER_NAMES[meta.name_en] || slug(meta.name_en);
}

function resolveTeam(runtime, team) {
  if (!Array.isArray(team) || team.length < 1 || team.length > 4) throw new Error('队伍需要 1–4 个角色');
  const ids = team.map(input => {
    const name = String(input).trim();
    if (runtime.avatarIndex[name]) return name;
    const matches = Object.entries(runtime.avatarIndex).filter(([, meta]) => {
      const aliases = [meta.name, meta.name_en, CHARACTER_NAMES[meta.name_en] || slug(meta.name_en)];
      if (meta.name_en === 'Kaedehara Kazuha') aliases.push('万叶');
      return aliases.some(alias => String(alias).toLowerCase() === name.toLowerCase());
    });
    if (matches.length !== 1) throw new Error(`角色名称不唯一或不存在：${name}；请使用角色 ID`);
    return matches[0][0];
  });
  if (new Set(ids).size !== ids.length) throw new Error('队伍不能包含重复角色');
  return ids;
}

function artifactStats(artifactData) {
  if (!artifactData || !artifactData.mainStats || !artifactData.totalSubStats) throw new Error('缺少圣遗物主副词条');
  const stats = {};
  function add(type, raw, substat) {
    const key = STAT_NAMES[type];
    const value = Number(raw);
    if (!key || !Number.isFinite(value) || value < 0) throw new Error(`无效圣遗物属性：${type}=${raw}`);
    // The existing aggregate-v1 contract: main ratios are decimals; substat ratios are percentage points.
    const normalized = substat && !FLAT_STATS.has(key) ? value / 100 : value;
    stats[key] = (stats[key] || 0) + normalized;
  }
  SLOTS.forEach(slot => {
    const main = artifactData.mainStats[slot];
    if (!main || Number(main.value) <= 0) throw new Error(`缺少有效的 ${slot} 主词条`);
    const key = STAT_NAMES[main.type];
    if (key && !FLAT_STATS.has(key) && Number(main.value) > 1) throw new Error(`${slot} 主词条必须使用小数比例`);
    add(main.type, main.value, false);
  });
  Object.entries(artifactData.totalSubStats).forEach(([type, value]) => add(type, value, true));
  return Object.fromEntries(Object.entries(stats).filter(([, value]) => value > 0).sort(([a], [b]) => a.localeCompare(b)));
}

function artifactSets(runtime, ids) {
  if (!Array.isArray(ids) || !ids.length) throw new Error('默认配装没有圣遗物套装');
  const sets = new Map();
  ids.forEach(id => {
    const match = String(id).match(/^2(\d{5})([01])$/);
    if (!match) throw new Error(`无效套装效果 ID：${id}`);
    const meta = runtime.artifactIndex[match[1]];
    if (!meta || !meta.name_en) throw new Error(`套装缺少英文名：${match[1]}`);
    const count = match[2] === '1' ? 4 : 2;
    if (!sets.has(match[1]) || sets.get(match[1]).count < count) {
      sets.set(match[1], { id: match[1], name: meta.name, gcsimName: slug(meta.name_en), count });
    }
  });
  const result = [...sets.values()];
  if (result.reduce((sum, set) => sum + set.count, 0) > 5) throw new Error('套装件数超过 5');
  return result;
}

function generateDefaultTeam(runtime, options) {
  const defaults = runtime.getDefaultBuildPreferences();
  const preset = options.preset || defaults.buildPreset;
  const artifactScore = options.artifactScore == null ? defaults.artifactScore : Number(options.artifactScore);
  if (!Object.prototype.hasOwnProperty.call(runtime.BUILD_PRESET_MAP, preset)) throw new Error(`未知养成档位：${preset}`);
  if (!runtime.ARTIFACT_SCORE_LIST.includes(artifactScore)) throw new Error(`未知圣遗物评分：${artifactScore}`);
  const preferences = { usageMode: 'damage', buildPreset: preset, artifactScore };
  const ids = resolveTeam(runtime, options.team);
  const characters = ids.map(id => {
    const meta = runtime.avatarIndex[id];
    const name = characterName(meta);
    const build = runtime.buildPresetContentByAvatarId(id, preferences);
    if (!build) throw new Error(`角色缺少 default-build：${meta.name}`);
    const weapon = runtime.weaponIndex[String(build.weapon.itemId)];
    if (!weapon || !weapon.name_en || weapon.type !== meta.weapon) throw new Error(`武器缺失或类型不符：${meta.name}`);
    const skillIds = runtime.defaultBuildAvatarMeta[id] && runtime.defaultBuildAvatarMeta[id].skillIds;
    if (!Array.isArray(skillIds) || skillIds.length < 3) throw new Error(`缺少天赋顺序：${meta.name}`);
    const talents = skillIds.slice(0, 3).map(skillId => Number(build.talentLevels[skillId]));
    if (talents.some(level => !Number.isInteger(level) || level < 1 || level > 10)) throw new Error(`无效基础天赋：${meta.name}`);
    const stats = artifactStats(build.artifactData);
    const sets = artifactSets(runtime, build.artifactData.activeSetIds);
    const weaponName = WEAPON_NAMES[weapon.name_en] || slug(weapon.name_en);
    const lines = [
      `${name} char lvl=${build.level}/${build.level} cons=${build.constellation} talent=${talents.join(',')};`,
      `${name} add weapon="${weaponName}" refine=${build.weapon.refinement} lvl=${build.weapon.level}/${build.weapon.level};`,
      ...sets.map(set => `${name} add set="${set.gcsimName}" count=${set.count};`),
      `${name} add stats ${Object.entries(stats).map(([key, value]) => `${key}=${numberText(value)}`).join(' ')};`
    ];
    return {
      avatarId: id, name: meta.name, gcsimName: name,
      level: build.level, constellation: build.constellation, talents,
      weapon: { ...JSON.parse(JSON.stringify(build.weapon)), name: weapon.name, gcsimName: weaponName },
      sets, artifactData: JSON.parse(JSON.stringify(build.artifactData)), artifactStats: stats,
      config: lines.join('\n')
    };
  });
  if (new Set(characters.map(char => char.gcsimName)).size !== characters.length) throw new Error('队伍存在重复引擎角色');
  const environment = {
    duration: options.duration == null ? 90 : Number(options.duration),
    iterations: options.iterations == null ? 100 : Number(options.iterations),
    swapDelay: options.swapDelay == null ? 12 : Number(options.swapDelay),
    targetLevel: options.targetLevel == null ? 100 : Number(options.targetLevel),
    targetResist: options.targetResist == null ? 0.1 : Number(options.targetResist),
    particleThreshold: options.particleThreshold == null ? 250000 : Number(options.particleThreshold),
    particleDropCount: options.particleDropCount == null ? 1 : Number(options.particleDropCount)
  };
  for (const [key, value] of Object.entries(environment)) {
    if (!Number.isFinite(value)) throw new Error(`无效模拟参数：${key}`);
  }
  for (const key of ['iterations', 'swapDelay', 'targetLevel', 'particleThreshold', 'particleDropCount']) {
    if (!Number.isInteger(environment[key]) || environment[key] < 0) throw new Error(`${key} 必须为非负整数`);
  }
  if (environment.duration <= 0 || environment.duration > 600 || environment.iterations < 1 || environment.iterations > 10000
    || environment.targetLevel < 1 || environment.targetLevel > 300) throw new Error('模拟参数超出范围：时长 (0,600] 秒，迭代 1–10000，敌人等级 1–300');
  const e = environment;
  const baseConfig = [
    `options iteration=${e.iterations} duration=${numberText(e.duration)} swap_delay=${e.swapDelay};`,
    `target lvl=${e.targetLevel} resist=${numberText(e.targetResist)} particle_threshold=${e.particleThreshold} particle_drop_count=${e.particleDropCount};`,
    ...characters.map(char => char.config)
  ].join('\n\n') + '\n';
  return { schemaVersion: 1, preferences, environment, characters, baseConfig, baseConfigSha256: sha256(baseConfig) };
}

module.exports = { generateDefaultTeam, artifactStats, artifactSets, resolveTeam, sha256 };
