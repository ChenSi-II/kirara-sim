import { avatarIndex, artifactIndex, weaponIndex } from "@/utils/index.js";
import { syncCustomPointDictFromAvatarStorage } from "@/utils/pointDict.js";

const CUSTOM_AVATAR_STORAGE_KEY = "CUSTOM_AVATAR_DEFINITIONS_V1";
const DEFAULT_LEVEL = 90;
const DEFAULT_ASCENSION = 6;
const DEFAULT_WEAPON_LEVEL = 90;
const DEFAULT_WEAPON_ASCENSION = 6;
const DEFAULT_CUSTOM_BASE_ATK = 340;
const DEFAULT_CUSTOM_BASE_HP = 14500;
const DEFAULT_CUSTOM_BASE_DEF = 900;
const DEFAULT_CRIT_RATE = 0.05;
const DEFAULT_CRIT_DMG = 0.5;
const DEFAULT_ELEMENTAL_MASTERY = 0;
const DEFAULT_STAMINA_RECOVERY = 25;
const DEFAULT_ASCENSION_EXTRA_VALUE_BY_BASE_STAT = {
  atk: 0.24,
  hp: 0.24,
  def: 0.3,
  em: 96
};
const DEFAULT_FIGHT_PROP_BY_BASE_STAT = {
  atk: "FIGHT_PROP_ATTACK_PERCENT",
  hp: "FIGHT_PROP_HP_PERCENT",
  def: "FIGHT_PROP_DEFENSE_PERCENT",
  em: "FIGHT_PROP_ELEMENT_MASTERY"
};
const DEFAULT_WEAPON_ID_BY_TYPE = {
  WEAPON_SWORD_ONE_HAND: 11401,
  WEAPON_CLAYMORE: 12401,
  WEAPON_POLE: 13407,
  WEAPON_CATALYST: 14401,
  WEAPON_BOW: 15401
};
const DEFAULT_ARTIFACT_MAIN_VALUES = {
  flower: {
    type: "FIGHT_PROP_HP",
    value: 4780
  },
  plume: {
    type: "FIGHT_PROP_ATTACK",
    value: 311
  },
  sands: {
    FIGHT_PROP_ATTACK_PERCENT: 0.466,
    FIGHT_PROP_HP_PERCENT: 0.466,
    FIGHT_PROP_DEFENSE_PERCENT: 0.583,
    FIGHT_PROP_ELEMENT_MASTERY: 186.5,
    FIGHT_PROP_CHARGE_EFFICIENCY: 0.518
  },
  goblet: {
    FIGHT_PROP_ATTACK_PERCENT: 0.466,
    FIGHT_PROP_HP_PERCENT: 0.466,
    FIGHT_PROP_DEFENSE_PERCENT: 0.583,
    FIGHT_PROP_ELEMENT_MASTERY: 186.5,
    FIGHT_PROP_FIRE_ADD_HURT: 0.466,
    FIGHT_PROP_WATER_ADD_HURT: 0.466,
    FIGHT_PROP_ELEC_ADD_HURT: 0.466,
    FIGHT_PROP_WIND_ADD_HURT: 0.466,
    FIGHT_PROP_ROCK_ADD_HURT: 0.466,
    FIGHT_PROP_ICE_ADD_HURT: 0.466,
    FIGHT_PROP_GRASS_ADD_HURT: 0.466,
    FIGHT_PROP_PHYSICAL_ADD_HURT: 0.583
  },
  circlet: {
    FIGHT_PROP_ATTACK_PERCENT: 0.466,
    FIGHT_PROP_HP_PERCENT: 0.466,
    FIGHT_PROP_DEFENSE_PERCENT: 0.583,
    FIGHT_PROP_ELEMENT_MASTERY: 186.5,
    FIGHT_PROP_CRITICAL: 0.311,
    FIGHT_PROP_CRITICAL_HURT: 0.622,
    FIGHT_PROP_HEAL_ADD: 0.359
  }
};
const DEFAULT_ARTIFACT_DETAIL_SLOTS = [
  {
    key: "flower",
    pos: "EQUIP_BRACER"
  },
  {
    key: "plume",
    pos: "EQUIP_NECKLACE"
  },
  {
    key: "sands",
    pos: "EQUIP_SHOES"
  },
  {
    key: "goblet",
    pos: "EQUIP_RING"
  },
  {
    key: "circlet",
    pos: "EQUIP_DRESS"
  }
];
const ELEMENT_TO_GOBLET_PROP = {
  Pyro: "FIGHT_PROP_FIRE_ADD_HURT",
  Hydro: "FIGHT_PROP_WATER_ADD_HURT",
  Electro: "FIGHT_PROP_ELEC_ADD_HURT",
  Anemo: "FIGHT_PROP_WIND_ADD_HURT",
  Geo: "FIGHT_PROP_ROCK_ADD_HURT",
  Cryo: "FIGHT_PROP_ICE_ADD_HURT",
  Dendro: "FIGHT_PROP_GRASS_ADD_HURT"
};
const DEFAULT_MAIN_STAT_BY_BASE_STAT = {
  atk: {
    sands: "FIGHT_PROP_ATTACK_PERCENT",
    goblet: "FIGHT_PROP_ATTACK_PERCENT",
    circlet: "FIGHT_PROP_CRITICAL_HURT"
  },
  hp: {
    sands: "FIGHT_PROP_HP_PERCENT",
    goblet: "FIGHT_PROP_HP_PERCENT",
    circlet: "FIGHT_PROP_CRITICAL"
  },
  def: {
    sands: "FIGHT_PROP_DEFENSE_PERCENT",
    goblet: "FIGHT_PROP_DEFENSE_PERCENT",
    circlet: "FIGHT_PROP_CRITICAL_HURT"
  },
  em: {
    sands: "FIGHT_PROP_ELEMENT_MASTERY",
    goblet: "FIGHT_PROP_ELEMENT_MASTERY",
    circlet: "FIGHT_PROP_ELEMENT_MASTERY"
  }
};
const BASE_STATS_KEY_LIST = [
  "HP",
  "HP_PERCENT",
  "ATTACK",
  "ATTACK_PERCENT",
  "DEFENSE",
  "DEFENSE_PERCENT",
  "CRITICAL",
  "CRITICAL_HURT",
  "CHARGE_EFFICIENCY",
  "ELEMENT_MASTERY",
  "HEAL_ADD",
  "PHYSICAL_ADD_HURT",
  "FIRE_ADD_HURT",
  "WATER_ADD_HURT",
  "ELEC_ADD_HURT",
  "WIND_ADD_HURT",
  "ROCK_ADD_HURT",
  "ICE_ADD_HURT",
  "GRASS_ADD_HURT",
  "LEVEL",
  "CHARACTER_LEVEL",
  "BASE_HP",
  "BASE_ATTACK",
  "BASE_DEFENSE"
];
const SUB_STATS_KEY_BY_FIGHT_PROP = {
  FIGHT_PROP_HP: "HP",
  FIGHT_PROP_HP_PERCENT: "HP_PERCENT",
  FIGHT_PROP_ATTACK: "ATTACK",
  FIGHT_PROP_ATTACK_PERCENT: "ATTACK_PERCENT",
  FIGHT_PROP_DEFENSE: "DEFENSE",
  FIGHT_PROP_DEFENSE_PERCENT: "DEFENSE_PERCENT",
  FIGHT_PROP_CRITICAL: "CRITICAL",
  FIGHT_PROP_CRITICAL_HURT: "CRITICAL_HURT",
  FIGHT_PROP_CHARGE_EFFICIENCY: "CHARGE_EFFICIENCY",
  FIGHT_PROP_ELEMENT_MASTERY: "ELEMENT_MASTERY",
  FIGHT_PROP_HEAL_ADD: "HEAL_ADD",
  FIGHT_PROP_PHYSICAL_ADD_HURT: "PHYSICAL_ADD_HURT",
  FIGHT_PROP_FIRE_ADD_HURT: "FIRE_ADD_HURT",
  FIGHT_PROP_WATER_ADD_HURT: "WATER_ADD_HURT",
  FIGHT_PROP_ELEC_ADD_HURT: "ELEC_ADD_HURT",
  FIGHT_PROP_WIND_ADD_HURT: "WIND_ADD_HURT",
  FIGHT_PROP_ROCK_ADD_HURT: "ROCK_ADD_HURT",
  FIGHT_PROP_ICE_ADD_HURT: "ICE_ADD_HURT",
  FIGHT_PROP_GRASS_ADD_HURT: "GRASS_ADD_HURT"
};
const runtimeRegisteredCustomAvatarIds = {};
const DEFAULT_CUSTOM_SKILL_COMBINATION_PRESET_ID = "默认";
const DEFAULT_BUILD_CONFIG_KEYS = {
  preferredWeapon: "首选武器",
  recommendedWeapons: "推荐武器",
  sands: "沙漏主词条",
  goblet: "杯子主词条",
  circlet: "头主词条",
  artifactSets: "圣遗物套装",
  teammates: "推荐配队"
};
const DEFAULT_POINT_DICT_STEP_VALUES = {
  FIGHT_PROP_DEFENSE: 2.315,
  FIGHT_PROP_CRITICAL: 0.389,
  FIGHT_PROP_ATTACK: 1.945,
  FIGHT_PROP_CRITICAL_HURT: 0.777,
  FIGHT_PROP_ELEMENT_MASTERY: 2.331,
  FIGHT_PROP_HP_PERCENT: 0.583,
  FIGHT_PROP_DEFENSE_PERCENT: 0.729,
  FIGHT_PROP_ATTACK_PERCENT: 0.583,
  FIGHT_PROP_CHARGE_EFFICIENCY: 0.648,
  FIGHT_PROP_HP: 29.875
};
const MAIN_STAT_TEXT_TO_FIGHT_PROP = {
  "攻击力": "FIGHT_PROP_ATTACK",
  "攻击力%": "FIGHT_PROP_ATTACK_PERCENT",
  "生命值": "FIGHT_PROP_HP",
  "生命值%": "FIGHT_PROP_HP_PERCENT",
  "防御力": "FIGHT_PROP_DEFENSE",
  "防御力%": "FIGHT_PROP_DEFENSE_PERCENT",
  "元素精通": "FIGHT_PROP_ELEMENT_MASTERY",
  "元素充能效率": "FIGHT_PROP_CHARGE_EFFICIENCY",
  "元素充能效率%": "FIGHT_PROP_CHARGE_EFFICIENCY",
  "暴击率": "FIGHT_PROP_CRITICAL",
  "暴击率%": "FIGHT_PROP_CRITICAL",
  "暴击伤害": "FIGHT_PROP_CRITICAL_HURT",
  "暴击伤害%": "FIGHT_PROP_CRITICAL_HURT",
  "治疗加成": "FIGHT_PROP_HEAL_ADD",
  "治疗加成%": "FIGHT_PROP_HEAL_ADD",
  "物理伤害加成": "FIGHT_PROP_PHYSICAL_ADD_HURT",
  "物理伤害加成%": "FIGHT_PROP_PHYSICAL_ADD_HURT",
  "元素伤害加成": "__ELEMENT__",
  "元素伤害加成%": "__ELEMENT__",
  "火元素伤害加成": "FIGHT_PROP_FIRE_ADD_HURT",
  "火元素伤害加成%": "FIGHT_PROP_FIRE_ADD_HURT",
  "水元素伤害加成": "FIGHT_PROP_WATER_ADD_HURT",
  "水元素伤害加成%": "FIGHT_PROP_WATER_ADD_HURT",
  "雷元素伤害加成": "FIGHT_PROP_ELEC_ADD_HURT",
  "雷元素伤害加成%": "FIGHT_PROP_ELEC_ADD_HURT",
  "风元素伤害加成": "FIGHT_PROP_WIND_ADD_HURT",
  "风元素伤害加成%": "FIGHT_PROP_WIND_ADD_HURT",
  "岩元素伤害加成": "FIGHT_PROP_ROCK_ADD_HURT",
  "岩元素伤害加成%": "FIGHT_PROP_ROCK_ADD_HURT",
  "冰元素伤害加成": "FIGHT_PROP_ICE_ADD_HURT",
  "冰元素伤害加成%": "FIGHT_PROP_ICE_ADD_HURT",
  "草元素伤害加成": "FIGHT_PROP_GRASS_ADD_HURT",
  "草元素伤害加成%": "FIGHT_PROP_GRASS_ADD_HURT"
};

function deepClone(value) {
  if (value === undefined || value === null) {
    return value;
  }
  return JSON.parse(JSON.stringify(value));
}

function buildFlatLevelMap() {
  const result = {};
  for (let level = 1; level <= 100; level += 1) {
    result[String(level)] = 1;
  }
  return result;
}

const DEFAULT_LEVEL_MAP = buildFlatLevelMap();

function toTrimmedString(value) {
  return String(value === undefined || value === null ? "" : value).trim();
}

function toNumberOrFallback(value, fallback = 0) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function buildSlugFromName(name) {
  const safeName = toTrimmedString(name);
  if (!safeName) {
    return "puppet_cat";
  }
  const asciiSlug = safeName
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  if (asciiSlug) {
    return asciiSlug;
  }
  return "puppet_cat";
}

function normalizeEffectType(type) {
  const rawType = String(type || "").trim();
  const upperType = rawType.toUpperCase();
  if (upperType === "CONVERT") {
    return "Convert";
  }
  if (upperType === "STACK" || upperType === "STACKED") {
    return "Stacked";
  }
  if (upperType === "ATTR") {
    return "Direct";
  }
  return rawType || "Direct";
}

function getElementFromDamageStatTag(statTag) {
  const safeTag = toTrimmedString(statTag);
  const matched = safeTag.match(/^(pyro|hydro|electro|cryo|geo|anemo|dendro|physical)_dmg_bonus$/);
  return matched ? matched[1] : "";
}

function normalizeBaseStatValue(rawValue, fallback = "atk") {
  const safeValue = toTrimmedString(rawValue).toLowerCase();
  if (["atk", "hp", "def", "em"].indexOf(safeValue) > -1) {
    return safeValue;
  }
  return fallback;
}

function isEnemyStatTag(statTag) {
  return ["def_reduction", "ignore_def", "all_res_reduction", "ignore_res"].indexOf(statTag) > -1;
}

function parseNumberList(text) {
  return String(text || "")
    .split(",")
    .map((item) => Number(String(item || "").trim()))
    .filter((item) => Number.isFinite(item));
}

function parseNumberMatrix(text) {
  return String(text || "")
    .split(/\n+/)
    .map((line) => parseNumberList(line))
    .filter((row) => row.length > 0);
}

function parseRatioNumberToken(token) {
  const rawToken = String(token || "").trim();
  if (!rawToken) {
    return null;
  }

  const hasPercentMark = rawToken.indexOf("%") > -1;
  const parsed = Number(rawToken.replace(/%/g, ""));
  if (!Number.isFinite(parsed)) {
    return null;
  }

  if (hasPercentMark) {
    return parsed / 100;
  }

  // 兼容旧写法：`0.457253` 这类小数仍按原始倍率处理；
  // 对更符合表单直觉的 `45.7` / `200` 这类输入按百分比换算。
  if (Math.abs(parsed) >= 10) {
    return parsed / 100;
  }

  return parsed;
}

function parseRatioMatrix(text) {
  return String(text || "")
    .split(/\n+/)
    .map((line) => {
      return String(line || "")
        .split(",")
        .map((item) => parseRatioNumberToken(item))
        .filter((item) => Number.isFinite(item));
    })
    .filter((row) => row.length > 0);
}

function parseConditionList(text) {
  return String(text || "")
    .split(",")
    .map((item) => String(item || "").trim())
    .filter(Boolean);
}

function normalizeStringList(value) {
  const source = Array.isArray(value)
    ? value
    : String(value || "")
      .split(/[,\n，、/]+/);
  const result = [];

  source.forEach((item) => {
    const safeItem = toTrimmedString(item);
    if (!safeItem || result.indexOf(safeItem) > -1) {
      return;
    }
    result.push(safeItem);
  });

  return result;
}

function normalizePointDictPayload(rawValue) {
  const source = rawValue && typeof rawValue === "object" && !Array.isArray(rawValue)
    ? rawValue
    : {};
  const result = {};

  Object.keys(source).forEach((key) => {
    const safeKey = toTrimmedString(key);
    const safeValue = Number(source[key]);
    if (!safeKey || !Number.isFinite(safeValue) || safeValue === 0) {
      return;
    }
    result[safeKey] = safeValue;
  });

  return result;
}

function normalizeSkillCombinationCountMap(rawValue) {
  const source = rawValue && typeof rawValue === "object" && !Array.isArray(rawValue)
    ? rawValue
    : {};
  const result = {};

  Object.keys(source).forEach((skillKey) => {
    const safeSkillKey = toTrimmedString(skillKey);
    const safeCount = Number(source[skillKey]);
    if (!safeSkillKey || !Number.isFinite(safeCount) || safeCount <= 0) {
      return;
    }
    result[safeSkillKey] = Math.max(0, safeCount);
  });

  return result;
}

function normalizeSkillCombinationPayload(rawValue) {
  if (!rawValue || typeof rawValue !== "object" || Array.isArray(rawValue)) {
    return {};
  }

  if (rawValue.skillCountMap && typeof rawValue.skillCountMap === "object") {
    const presetId = toTrimmedString(rawValue.presetId) || DEFAULT_CUSTOM_SKILL_COMBINATION_PRESET_ID;
    const skillCountMap = normalizeSkillCombinationCountMap(rawValue.skillCountMap);
    return Object.keys(skillCountMap).length > 0
      ? { [presetId]: skillCountMap }
      : {};
  }

  const result = {};
  Object.keys(rawValue).forEach((presetId) => {
    const safePresetId = toTrimmedString(presetId);
    const skillCountMap = normalizeSkillCombinationCountMap(rawValue[presetId]);
    if (!safePresetId || Object.keys(skillCountMap).length <= 0) {
      return;
    }
    result[safePresetId] = skillCountMap;
  });

  return result;
}

function isRuntimeDefaultBuildPayload(rawValue) {
  return !!(
    rawValue
    && typeof rawValue === "object"
    && !Array.isArray(rawValue)
    && rawValue.weapon
    && rawValue.artifactData
    && rawValue.stats
  );
}

function isDefaultBuildConfigPayload(rawValue) {
  if (!rawValue || typeof rawValue !== "object" || Array.isArray(rawValue)) {
    return false;
  }
  return Boolean(
    rawValue[DEFAULT_BUILD_CONFIG_KEYS.preferredWeapon]
    || rawValue[DEFAULT_BUILD_CONFIG_KEYS.sands]
    || rawValue[DEFAULT_BUILD_CONFIG_KEYS.goblet]
    || rawValue[DEFAULT_BUILD_CONFIG_KEYS.circlet]
    || rawValue[DEFAULT_BUILD_CONFIG_KEYS.artifactSets]
    || rawValue[DEFAULT_BUILD_CONFIG_KEYS.recommendedWeapons]
    || rawValue[DEFAULT_BUILD_CONFIG_KEYS.teammates]
  );
}

function getMainStatTextByFightProp(propKey, avatar, slotKey) {
  const fightProp = toTrimmedString(propKey);
  if (fightProp === "FIGHT_PROP_ATTACK_PERCENT") return "攻击力%";
  if (fightProp === "FIGHT_PROP_HP_PERCENT") return "生命值%";
  if (fightProp === "FIGHT_PROP_DEFENSE_PERCENT") return "防御力%";
  if (fightProp === "FIGHT_PROP_ELEMENT_MASTERY") return "元素精通";
  if (fightProp === "FIGHT_PROP_CHARGE_EFFICIENCY") return "元素充能效率%";
  if (fightProp === "FIGHT_PROP_CRITICAL") return "暴击率%";
  if (fightProp === "FIGHT_PROP_CRITICAL_HURT") return "暴击伤害%";
  if (fightProp === "FIGHT_PROP_HEAL_ADD") return "治疗加成%";
  if (fightProp === "FIGHT_PROP_PHYSICAL_ADD_HURT") return "物理伤害加成%";
  if (slotKey === "goblet" && ELEMENT_TO_GOBLET_PROP[avatar.element] === fightProp) {
    return "元素伤害加成%";
  }

  const elementLabelMap = {
    FIGHT_PROP_FIRE_ADD_HURT: "火元素伤害加成%",
    FIGHT_PROP_WATER_ADD_HURT: "水元素伤害加成%",
    FIGHT_PROP_ELEC_ADD_HURT: "雷元素伤害加成%",
    FIGHT_PROP_WIND_ADD_HURT: "风元素伤害加成%",
    FIGHT_PROP_ROCK_ADD_HURT: "岩元素伤害加成%",
    FIGHT_PROP_ICE_ADD_HURT: "冰元素伤害加成%",
    FIGHT_PROP_GRASS_ADD_HURT: "草元素伤害加成%"
  };
  return elementLabelMap[fightProp] || "攻击力%";
}

function buildDefaultBuildConfigFromAvatar(rawAvatar) {
  const avatar = rawAvatar && typeof rawAvatar === "object" ? rawAvatar : {};
  const safeAvatar = {
    element: toTrimmedString(avatar.element) || "Hydro",
    weapon: toTrimmedString(avatar.weapon) || "WEAPON_CATALYST",
    rarity: Number(toNumberOrFallback(avatar.rarity, 5)) >= 5 ? 5 : 4,
    primaryBaseStat: resolvePrimaryBaseStat(avatar)
  };
  const defaultWeapon = buildDefaultWeapon(safeAvatar);
  const defaultMainStats = buildDefaultMainStats(safeAvatar);
  return {
    [DEFAULT_BUILD_CONFIG_KEYS.preferredWeapon]: toTrimmedString((weaponIndex[defaultWeapon.itemId] || {}).name),
    [DEFAULT_BUILD_CONFIG_KEYS.recommendedWeapons]: [],
    [DEFAULT_BUILD_CONFIG_KEYS.sands]: getMainStatTextByFightProp(defaultMainStats.sands.type, safeAvatar, "sands"),
    [DEFAULT_BUILD_CONFIG_KEYS.goblet]: getMainStatTextByFightProp(defaultMainStats.goblet.type, safeAvatar, "goblet"),
    [DEFAULT_BUILD_CONFIG_KEYS.circlet]: getMainStatTextByFightProp(defaultMainStats.circlet.type, safeAvatar, "circlet"),
    [DEFAULT_BUILD_CONFIG_KEYS.artifactSets]: [],
    [DEFAULT_BUILD_CONFIG_KEYS.teammates]: []
  };
}

function normalizeDefaultBuildConfig(rawValue, rawAvatar) {
  const fallback = buildDefaultBuildConfigFromAvatar(rawAvatar);
  let source = rawValue;

  if (isRuntimeDefaultBuildPayload(rawValue)) {
    source = {};
  }

  if (!source || typeof source !== "object" || Array.isArray(source)) {
    return fallback;
  }

  return {
    [DEFAULT_BUILD_CONFIG_KEYS.preferredWeapon]:
      toTrimmedString(source[DEFAULT_BUILD_CONFIG_KEYS.preferredWeapon]) || fallback[DEFAULT_BUILD_CONFIG_KEYS.preferredWeapon],
    [DEFAULT_BUILD_CONFIG_KEYS.recommendedWeapons]:
      normalizeStringList(source[DEFAULT_BUILD_CONFIG_KEYS.recommendedWeapons]),
    [DEFAULT_BUILD_CONFIG_KEYS.sands]:
      toTrimmedString(source[DEFAULT_BUILD_CONFIG_KEYS.sands]) || fallback[DEFAULT_BUILD_CONFIG_KEYS.sands],
    [DEFAULT_BUILD_CONFIG_KEYS.goblet]:
      toTrimmedString(source[DEFAULT_BUILD_CONFIG_KEYS.goblet]) || fallback[DEFAULT_BUILD_CONFIG_KEYS.goblet],
    [DEFAULT_BUILD_CONFIG_KEYS.circlet]:
      toTrimmedString(source[DEFAULT_BUILD_CONFIG_KEYS.circlet]) || fallback[DEFAULT_BUILD_CONFIG_KEYS.circlet],
    [DEFAULT_BUILD_CONFIG_KEYS.artifactSets]:
      normalizeStringList(source[DEFAULT_BUILD_CONFIG_KEYS.artifactSets]),
    [DEFAULT_BUILD_CONFIG_KEYS.teammates]:
      normalizeStringList(source[DEFAULT_BUILD_CONFIG_KEYS.teammates])
  };
}

function resolveMainStatTypeFromBuildEntry(rawEntry) {
  if (rawEntry && typeof rawEntry === "object" && !Array.isArray(rawEntry)) {
    return toTrimmedString(rawEntry.type);
  }
  return toTrimmedString(rawEntry);
}

function resolveArtifactSetNameListFromBuildContent(rawBuildContent) {
  const buildContent = rawBuildContent && typeof rawBuildContent === "object" ? rawBuildContent : {};
  const artifactData = buildContent.artifactData && typeof buildContent.artifactData === "object"
    ? buildContent.artifactData
    : {};
  const activeSetIds = Array.isArray(artifactData.activeSetIds) ? artifactData.activeSetIds : [];
  const details = Array.isArray(artifactData.details) ? artifactData.details : [];
  const uniqueSetIdMap = {};

  activeSetIds.forEach((item) => {
    const baseId = toTrimmedString(item).slice(1, 6);
    if (baseId) {
      uniqueSetIdMap[baseId] = true;
    }
  });

  details.forEach((detail) => {
    const baseId = toTrimmedString(detail && detail.setId);
    if (baseId) {
      uniqueSetIdMap[baseId] = true;
    }
  });

  return Object.keys(uniqueSetIdMap)
    .map((setId) => toTrimmedString((artifactIndex[setId] || {}).name))
    .filter(Boolean)
    .slice(0, 2);
}

function toQualityByRarity(rarity) {
  return Number(rarity) >= 5 ? "QUALITY_ORANGE" : "QUALITY_PURPLE";
}

function normalizeSkillId(rawId, index) {
  const safeId = toTrimmedString(rawId);
  if (safeId) {
    return safeId;
  }
  return "custom_skill_" + String(index + 1);
}

function normalizeEffectId(rawId, index) {
  const safeId = toTrimmedString(rawId);
  if (safeId) {
    return safeId;
  }
  return "custom_effect_" + String(index + 1);
}

function buildDisplayEnglishName(name) {
  const safeName = toTrimmedString(name);
  if (!safeName) {
    return "Custom Avatar";
  }
  if (/^[\x20-\x7E]+$/.test(safeName)) {
    return safeName;
  }
  return safeName + " Custom";
}

function resolvePrimaryBaseStat(avatar) {
  const safeAvatar = avatar && typeof avatar === "object" ? avatar : {};
  const explicitBaseStat = normalizeBaseStatValue(safeAvatar.primaryBaseStat, "");
  if (explicitBaseStat) {
    return explicitBaseStat;
  }
  const skillList = Array.isArray(safeAvatar.skills) ? safeAvatar.skills : [];
  const firstDamageSkill = skillList.find((item) => {
    const category = toTrimmedString(item && item.category).toUpperCase();
    return category === "DMG" || category === "HEAL" || category === "SHIELD";
  });
  return normalizeBaseStatValue(firstDamageSkill && firstDamageSkill.baseStat, "atk");
}

function resolveAscensionBaseStat(avatar) {
  const safeAvatar = avatar && typeof avatar === "object" ? avatar : {};
  const explicitBaseStat = normalizeBaseStatValue(safeAvatar.ascensionBaseStat, "");
  if (explicitBaseStat) {
    return explicitBaseStat;
  }
  return resolvePrimaryBaseStat(safeAvatar);
}

function getAscensionExtraKeyByBaseStat(baseStat) {
  return DEFAULT_FIGHT_PROP_BY_BASE_STAT[toTrimmedString(baseStat).toLowerCase()] || "FIGHT_PROP_ATTACK_PERCENT";
}

function getAscensionExtraValueByBaseStat(baseStat) {
  const key = toTrimmedString(baseStat).toLowerCase();
  return Number(DEFAULT_ASCENSION_EXTRA_VALUE_BY_BASE_STAT[key]) || 0;
}

function buildAscensionData(baseStat) {
  const ascensionList = [];
  const extraKey = getAscensionExtraKeyByBaseStat(baseStat);
  const extraValue = getAscensionExtraValueByBaseStat(baseStat);
  for (let index = 0; index < DEFAULT_ASCENSION; index += 1) {
    const ratio = (index + 1) / DEFAULT_ASCENSION;
    const current = {
      FIGHT_PROP_BASE_HP: 0,
      FIGHT_PROP_BASE_ATTACK: 0,
      FIGHT_PROP_BASE_DEFENSE: 0
    };
    current[extraKey] = extraValue * ratio;
    ascensionList.push(current);
  }
  return ascensionList;
}

function normalizeSkillValueByLevel(rawValue) {
  if (Array.isArray(rawValue)) {
    return rawValue;
  }
  if (rawValue === undefined || rawValue === null || rawValue === "") {
    return [0];
  }
  return [rawValue];
}

function normalizeEffectValueConfig(rawValue, effectType) {
  const safeType = normalizeEffectType(effectType);
  const value = rawValue && typeof rawValue === "object" && !Array.isArray(rawValue)
    ? deepClone(rawValue)
    : {};

  if (safeType === "Stacked") {
    value.stackMap = Array.isArray(value.stackMap) ? value.stackMap : [[0]];
  } else if (safeType === "Convert") {
    const convertConfig = value.convertConfig && typeof value.convertConfig === "object" && !Array.isArray(value.convertConfig)
      ? value.convertConfig
      : {};
    value.convertConfig = {
      source: toTrimmedString(convertConfig.source),
      ratio: convertConfig.ratio !== undefined ? normalizeSkillValueByLevel(convertConfig.ratio) : [0],
      minValue: convertConfig.minValue !== undefined ? normalizeSkillValueByLevel(convertConfig.minValue) : [0],
      maxValue: convertConfig.maxValue !== undefined ? normalizeSkillValueByLevel(convertConfig.maxValue) : [0],
      threshold: convertConfig.threshold !== undefined ? normalizeSkillValueByLevel(convertConfig.threshold) : [0]
    };
  } else {
    value.linearValue = normalizeSkillValueByLevel(value.linearValue);
  }

  return value;
}

function buildRuntimeSkillLogic(rawSkill, index) {
  const structured = buildStructuredSkill(rawSkill);
  return {
    Id: normalizeSkillId(structured.id, index),
    Name: structured.name,
    Desc: "",
    logic: {
      skills: [
        Object.assign({}, structured, {
          id: normalizeSkillId(structured.id, index),
          ratios: normalizeSkillValueByLevel(structured.ratios),
          flats: normalizeSkillValueByLevel(structured.flats)
        })
      ]
    }
  };
}

function buildRuntimePassiveList(avatar) {
  const safeAvatar = avatar && typeof avatar === "object" ? avatar : {};
  const effectList = Array.isArray(safeAvatar.effects) ? safeAvatar.effects : [];
  const result = [];

  effectList.forEach((rawEffect, index) => {
    const structured = buildStructuredEffect(rawEffect);
    const passiveId = 900000 + index + 1;
    const effectPayload = Object.assign({}, structured, {
      id: normalizeEffectId(structured.id, index),
      value: normalizeEffectValueConfig(structured.value, structured.type)
    });
    const unlock = index === 0 ? 0 : (index === 1 ? 1 : 4);

    result.push({
      Id: passiveId,
      Name: structured.name,
      Unlock: unlock,
      Desc: "",
      logic: {
        effects: [effectPayload]
      }
    });
  });

  return result;
}

function buildRuntimeConstellationList() {
  return [];
}

function buildRuntimeAvatarData(rawAvatar) {
  const avatar = normalizeCustomAvatar(rawAvatar);
  const primaryBaseStat = resolvePrimaryBaseStat(avatar);
  const ascensionBaseStat = resolveAscensionBaseStat(avatar);
  const extraKey = getAscensionExtraKeyByBaseStat(ascensionBaseStat);
  const extraValue = getAscensionExtraValueByBaseStat(ascensionBaseStat);
  const skillList = avatar.skills.map((item, index) => buildRuntimeSkillLogic(item, index));
  const passiveList = buildRuntimePassiveList(avatar);
  return {
    Id: avatar.id,
    Name: avatar.name,
    Desc: "自定义角色",
    Weapon: avatar.weapon,
    Rarity: toQualityByRarity(avatar.rarity),
    Element: avatar.element,
    Icon: "UI_AvatarIcon_Custom",
    StaminaRecovery: DEFAULT_STAMINA_RECOVERY,
    BaseHP: avatar.baseHp,
    BaseATK: avatar.baseAtk,
    BaseDEF: avatar.baseDef,
    CritRate: DEFAULT_CRIT_RATE,
    CritDMG: DEFAULT_CRIT_DMG,
    ElementalMastery: DEFAULT_ELEMENTAL_MASTERY,
    StatsModifier: {
      HP: DEFAULT_LEVEL_MAP,
      ATK: DEFAULT_LEVEL_MAP,
      DEF: DEFAULT_LEVEL_MAP,
      Ascension: buildAscensionData(ascensionBaseStat)
    },
    Skills: skillList,
    Passives: passiveList,
    Constellations: buildRuntimeConstellationList(),
    CustomRuntimeMeta: {
      primaryBaseStat,
      ascensionBaseStat,
      ascensionExtraKey: extraKey,
      ascensionExtraValue: extraValue
    }
  };
}

function resolveDefaultMainStatTypeByAvatar(avatar, slotKey) {
  const primaryBaseStat = resolvePrimaryBaseStat(avatar);
  if (slotKey === "goblet") {
    const gobletByStat = DEFAULT_MAIN_STAT_BY_BASE_STAT[primaryBaseStat] && DEFAULT_MAIN_STAT_BY_BASE_STAT[primaryBaseStat].goblet;
    if (gobletByStat === "FIGHT_PROP_ATTACK_PERCENT" || gobletByStat === "FIGHT_PROP_HP_PERCENT" || gobletByStat === "FIGHT_PROP_DEFENSE_PERCENT" || gobletByStat === "FIGHT_PROP_ELEMENT_MASTERY") {
      return gobletByStat;
    }
    return ELEMENT_TO_GOBLET_PROP[avatar.element] || "FIGHT_PROP_ATTACK_PERCENT";
  }

  const currentSlotMap = DEFAULT_MAIN_STAT_BY_BASE_STAT[primaryBaseStat] || DEFAULT_MAIN_STAT_BY_BASE_STAT.atk;
  return currentSlotMap[slotKey];
}

function getArtifactMainStatValue(slotKey, propType) {
  if (slotKey === "flower" || slotKey === "plume") {
    return DEFAULT_ARTIFACT_MAIN_VALUES[slotKey].value;
  }
  const slotMap = DEFAULT_ARTIFACT_MAIN_VALUES[slotKey] || {};
  const value = Number(slotMap[propType]);
  return Number.isFinite(value) ? value : 0;
}

function buildDefaultMainStats(avatar) {
  const sandsType = resolveDefaultMainStatTypeByAvatar(avatar, "sands");
  const gobletType = resolveDefaultMainStatTypeByAvatar(avatar, "goblet");
  const circletType = resolveDefaultMainStatTypeByAvatar(avatar, "circlet");
  return {
    flower: {
      type: DEFAULT_ARTIFACT_MAIN_VALUES.flower.type,
      value: DEFAULT_ARTIFACT_MAIN_VALUES.flower.value
    },
    plume: {
      type: DEFAULT_ARTIFACT_MAIN_VALUES.plume.type,
      value: DEFAULT_ARTIFACT_MAIN_VALUES.plume.value
    },
    sands: {
      type: sandsType,
      value: getArtifactMainStatValue("sands", sandsType)
    },
    goblet: {
      type: gobletType,
      value: getArtifactMainStatValue("goblet", gobletType)
    },
    circlet: {
      type: circletType,
      value: getArtifactMainStatValue("circlet", circletType)
    }
  };
}

function buildDefaultArtifactDetails(mainStats) {
  return DEFAULT_ARTIFACT_DETAIL_SLOTS.map((slot) => {
    const entry = mainStats[slot.key] || {};
    return {
      pos: slot.pos,
      setId: "",
      level: 20,
      mainStat: {
        type: entry.type || "",
        value: Number(entry.value) || 0
      },
      subStats: {},
      appendPropIdList: []
    };
  });
}

function buildDefaultStatsPanel(avatar, mainStats) {
  const stats = {};
  BASE_STATS_KEY_LIST.forEach((key) => {
    stats[key] = 0;
  });
  stats.LEVEL = DEFAULT_LEVEL;
  stats.CHARACTER_LEVEL = DEFAULT_LEVEL;
  stats.BASE_HP = avatar.baseHp;
  stats.BASE_ATTACK = avatar.baseAtk;
  stats.BASE_DEFENSE = avatar.baseDef;
  stats.CRITICAL = DEFAULT_CRIT_RATE;
  stats.CRITICAL_HURT = DEFAULT_CRIT_DMG;
  stats.ELEMENT_MASTERY = DEFAULT_ELEMENTAL_MASTERY;

  Object.keys(mainStats || {}).forEach((slotKey) => {
    const entry = mainStats[slotKey];
    const statsKey = entry ? SUB_STATS_KEY_BY_FIGHT_PROP[entry.type] : "";
    if (!statsKey) {
      return;
    }
    const current = Number(stats[statsKey]) || 0;
    stats[statsKey] = current + (Number(entry.value) || 0);
  });

  const extraKey = getAscensionExtraKeyByBaseStat(resolveAscensionBaseStat(avatar));
  const extraStatsKey = SUB_STATS_KEY_BY_FIGHT_PROP[extraKey];
  if (extraStatsKey) {
    stats[extraStatsKey] = (Number(stats[extraStatsKey]) || 0) + getAscensionExtraValueByBaseStat(resolveAscensionBaseStat(avatar));
  }

  return stats;
}

function buildDefaultTalentLevels(avatar) {
  const result = {};
  const skillList = Array.isArray(avatar.skills) ? avatar.skills : [];
  skillList.slice(0, 3).forEach((skill, index) => {
    const skillId = normalizeSkillId(skill && skill.id, index);
    result[skillId] = 9;
  });
  return result;
}

function buildDefaultWeapon(avatar) {
  return {
    itemId: Number(DEFAULT_WEAPON_ID_BY_TYPE[avatar.weapon]) || DEFAULT_WEAPON_ID_BY_TYPE.WEAPON_CATALYST,
    level: DEFAULT_WEAPON_LEVEL,
    ascension: DEFAULT_WEAPON_ASCENSION,
    refinement: avatar.rarity >= 5 ? 1 : 5
  };
}

function buildDefaultArtifactData(avatar) {
  const mainStats = buildDefaultMainStats(avatar);
  return {
    activeSetIds: [],
    mainStats,
    totalSubStats: {},
    subStats: {},
    details: buildDefaultArtifactDetails(mainStats)
  };
}

function getDefaultPointDictStepCount(index, totalCount) {
  if (totalCount <= 0 || index < 0) {
    return 0;
  }
  if (totalCount === 1) {
    return index === 0 ? 119 : 0;
  }
  if (index <= 1) {
    return 76.5;
  }
  if (index === 2) {
    return 51;
  }
  return 34;
}

function buildTotalSubStatsByPointDict(pointDict) {
  const safePointDict = normalizePointDictPayload(pointDict);
  const totalSubStats = {};
  Object.keys(DEFAULT_POINT_DICT_STEP_VALUES).forEach((key) => {
    totalSubStats[key] = 0;
  });

  Object.keys(safePointDict)
    .sort((left, right) => {
      const diff = Number(safePointDict[right]) - Number(safePointDict[left]);
      return diff !== 0 ? diff : left.localeCompare(right);
    })
    .forEach((key, index, keyList) => {
      if (!Object.prototype.hasOwnProperty.call(DEFAULT_POINT_DICT_STEP_VALUES, key)) {
        return;
      }
      totalSubStats[key] = getDefaultPointDictStepCount(index, keyList.length) * DEFAULT_POINT_DICT_STEP_VALUES[key];
    });

  return totalSubStats;
}

function resolveMainStatTypeFromConfig(avatar, slotKey, rawText) {
  const safeText = toTrimmedString(rawText);
  const normalizedText = safeText === "攻击力" ? "攻击力%" : safeText === "生命值" ? "生命值%" : safeText === "防御力" ? "防御力%" : safeText;
  const mappedProp = MAIN_STAT_TEXT_TO_FIGHT_PROP[normalizedText];

  if (mappedProp && mappedProp !== "__ELEMENT__") {
    return mappedProp;
  }
  if (mappedProp === "__ELEMENT__") {
    return ELEMENT_TO_GOBLET_PROP[avatar.element] || "FIGHT_PROP_ATTACK_PERCENT";
  }
  if (normalizedText === "任意") {
    return resolveDefaultMainStatTypeByAvatar(avatar, slotKey);
  }
  return resolveDefaultMainStatTypeByAvatar(avatar, slotKey);
}

function resolvePreferredWeaponId(avatar, config) {
  const candidateNames = []
    .concat(toTrimmedString(config[DEFAULT_BUILD_CONFIG_KEYS.preferredWeapon]) || [])
    .concat(normalizeStringList(config[DEFAULT_BUILD_CONFIG_KEYS.recommendedWeapons]));

  for (let index = 0; index < candidateNames.length; index += 1) {
    const candidate = candidateNames[index];
    const matchedById = weaponIndex[candidate];
    if (matchedById) {
      return Number(candidate) || Number((matchedById || {}).id) || 0;
    }
    const matchedId = Object.keys(weaponIndex).find((weaponId) => {
      const weaponInfo = weaponIndex[weaponId] || {};
      return toTrimmedString(weaponInfo.name) === candidate;
    });
    if (matchedId) {
      return Number(matchedId) || 0;
    }
  }

  return Number(DEFAULT_WEAPON_ID_BY_TYPE[avatar.weapon]) || DEFAULT_WEAPON_ID_BY_TYPE.WEAPON_CATALYST;
}

function buildActiveSetIdsByConfig(config) {
  const setNames = normalizeStringList(config[DEFAULT_BUILD_CONFIG_KEYS.artifactSets]);
  const matchedIds = setNames
    .map((setName) => {
      const matchedId = Object.keys(artifactIndex).find((artifactId) => {
        return toTrimmedString((artifactIndex[artifactId] || {}).name) === setName;
      });
      return matchedId ? String(matchedId).slice(0, 5) : "";
    })
    .filter(Boolean);

  if (matchedIds.length <= 0) {
    return [];
  }
  if (matchedIds.length === 1) {
    return ["2" + matchedIds[0] + "0", "2" + matchedIds[0] + "1"];
  }
  return ["2" + matchedIds[0] + "0", "2" + matchedIds[1] + "0"];
}

function buildArtifactDataByConfig(avatar, config, pointDict) {
  const sandsType = resolveMainStatTypeFromConfig(avatar, "sands", config[DEFAULT_BUILD_CONFIG_KEYS.sands]);
  const gobletType = resolveMainStatTypeFromConfig(avatar, "goblet", config[DEFAULT_BUILD_CONFIG_KEYS.goblet]);
  const circletType = resolveMainStatTypeFromConfig(avatar, "circlet", config[DEFAULT_BUILD_CONFIG_KEYS.circlet]);
  const mainStats = {
    flower: {
      type: DEFAULT_ARTIFACT_MAIN_VALUES.flower.type,
      value: DEFAULT_ARTIFACT_MAIN_VALUES.flower.value
    },
    plume: {
      type: DEFAULT_ARTIFACT_MAIN_VALUES.plume.type,
      value: DEFAULT_ARTIFACT_MAIN_VALUES.plume.value
    },
    sands: {
      type: sandsType,
      value: getArtifactMainStatValue("sands", sandsType)
    },
    goblet: {
      type: gobletType,
      value: getArtifactMainStatValue("goblet", gobletType)
    },
    circlet: {
      type: circletType,
      value: getArtifactMainStatValue("circlet", circletType)
    }
  };
  const totalSubStats = buildTotalSubStatsByPointDict(pointDict);
  const details = buildDefaultArtifactDetails(mainStats);
  const activeSetIds = buildActiveSetIdsByConfig(config);
  const pieceCount = details.length || 1;
  const setIdList = activeSetIds.map((item) => String(item || "").slice(1, 6)).filter(Boolean);

  details.forEach((detail, index) => {
    const subStats = {};
    Object.keys(totalSubStats).forEach((fightPropKey) => {
      const safeValue = Number(totalSubStats[fightPropKey]);
      if (!Number.isFinite(safeValue) || safeValue <= 0) {
        return;
      }
      subStats[fightPropKey] = safeValue / pieceCount;
    });
    detail.subStats = subStats;
    detail.setId = setIdList.length === 1
      ? setIdList[0]
      : (setIdList.length > 1 ? setIdList[index % setIdList.length] : "");
  });

  return {
    activeSetIds,
    mainStats,
    totalSubStats,
    subStats: Object.assign({}, totalSubStats),
    details
  };
}

function addArtifactValueToStats(stats, fightPropKey, rawValue) {
  const statsKey = SUB_STATS_KEY_BY_FIGHT_PROP[fightPropKey];
  const safeValue = Number(rawValue);
  if (!statsKey || !Number.isFinite(safeValue) || safeValue === 0) {
    return;
  }
  stats[statsKey] = (Number(stats[statsKey]) || 0) + safeValue;
}

function applyArtifactDataToStats(stats, artifactData) {
  const details = Array.isArray(artifactData && artifactData.details) ? artifactData.details : [];
  details.forEach((detail) => {
    const subStats = detail && detail.subStats && typeof detail.subStats === "object"
      ? detail.subStats
      : {};
    Object.keys(subStats).forEach((fightPropKey) => {
      addArtifactValueToStats(stats, fightPropKey, subStats[fightPropKey]);
    });
  });
}

function buildDefaultBuildStats(avatar, artifactData) {
  return buildDefaultStatsPanel(avatar, artifactData.mainStats || {});
}

function buildRuntimeDefaultBuild(rawAvatar) {
  const avatar = normalizeCustomAvatar(rawAvatar);
  const artifactData = avatar.defaultBuildConfig
    ? buildArtifactDataByConfig(avatar, avatar.defaultBuildConfig, avatar.pointDict)
    : buildDefaultArtifactData(avatar);
  const stats = buildDefaultBuildStats(avatar, artifactData);
  applyArtifactDataToStats(stats, artifactData);
  const legacyRuntimeDefaultBuild = isRuntimeDefaultBuildPayload(rawAvatar && rawAvatar.defaultBuild)
    ? deepClone(rawAvatar.defaultBuild)
    : null;

  if (legacyRuntimeDefaultBuild && !isDefaultBuildConfigPayload(rawAvatar && rawAvatar.defaultBuild) && !(rawAvatar && rawAvatar.defaultBuildConfig)) {
    return legacyRuntimeDefaultBuild;
  }

  return {
    avatarId: avatar.id,
    __buildSource: "default",
    __panelStatsPreApplied: false,
    __passiveEffectsPreApplied: false,
    level: DEFAULT_LEVEL,
    ascension: DEFAULT_ASCENSION,
    constellation: avatar.rarity >= 5 ? 0 : 6,
    talentLevels: buildDefaultTalentLevels(avatar),
    inherentProudSkillList: [],
    stats,
    weapon: Object.assign({}, buildDefaultWeapon(avatar), {
      itemId: resolvePreferredWeaponId(avatar, avatar.defaultBuildConfig || {})
    }),
    artifactData
  };
}

function buildAvatarIndexEntry(rawAvatar) {
  const avatar = normalizeCustomAvatar(rawAvatar);
  return {
    name: avatar.name,
    name_en: buildDisplayEnglishName(avatar.name),
    element: avatar.element,
    weapon: avatar.weapon,
    rarity: toQualityByRarity(avatar.rarity),
    team: "自定义"
  };
}

function normalizeSkillCombinationSkillName(name) {
  return String(name || "")
    .replace(/\s*暴击伤害$/, "")
    .trim();
}

function resolveDefaultSkillCombinationCount(rawSkill, index, skillList) {
  const skill = normalizeSkill(rawSkill, index);
  const skillCategory = toTrimmedString(skill.category).toUpperCase();
  if (skillCategory !== "DMG" && skillCategory !== "HEAL" && skillCategory !== "SHIELD") {
    return 0;
  }
  const sameTagSkillCount = (Array.isArray(skillList) ? skillList : []).filter((item) => {
    return toTrimmedString(item && item.tag) === toTrimmedString(skill.tag);
  }).length;
  if (toTrimmedString(skill.tag) === "normal" && sameTagSkillCount > 1) {
    return 1;
  }
  return 1;
}

function buildRuntimeSkillCombination(rawAvatar) {
  const avatar = normalizeCustomAvatar(rawAvatar);
  const explicitSkillCombination = normalizeSkillCombinationPayload(avatar.skillCombination);
  if (Object.keys(explicitSkillCombination).length > 0) {
    return explicitSkillCombination;
  }
  const skillCountMap = {};
  avatar.skills.forEach((skill, index) => {
    const skillName = normalizeSkillCombinationSkillName(skill && skill.name);
    const skillCount = resolveDefaultSkillCombinationCount(skill, index, avatar.skills);
    if (!skillName || skillCount <= 0) {
      return;
    }
    skillCountMap[skillName] = (Number(skillCountMap[skillName]) || 0) + skillCount;
  });
  return {
    [DEFAULT_CUSTOM_SKILL_COMBINATION_PRESET_ID]: skillCountMap
  };
}

function resolveRuntimeDefaultBuffEffectName(rawAvatar) {
  const avatar = normalizeCustomAvatar(rawAvatar);
  const explicitEffectName = toTrimmedString(avatar.defaultBuffEffectName);
  if (explicitEffectName) {
    return explicitEffectName;
  }
  const effectList = Array.isArray(avatar.effects) ? avatar.effects : [];
  const convertEffect = effectList.find((effect) => {
    return normalizeEffectType(effect && effect.type) === "Convert";
  });
  if (!convertEffect) {
    return "";
  }
  return toTrimmedString(convertEffect.name);
}

function syncRuntimeAvatarIndex(avatarMap) {
  const safeMap = avatarMap && typeof avatarMap === "object" ? avatarMap : {};
  Object.keys(runtimeRegisteredCustomAvatarIds).forEach((id) => {
    if (safeMap[id]) {
      return;
    }
    delete runtimeRegisteredCustomAvatarIds[id];
    if (avatarIndex[id]) {
      delete avatarIndex[id];
    }
  });

  Object.keys(safeMap).forEach((id) => {
    const entry = buildAvatarIndexEntry(safeMap[id]);
    avatarIndex[id] = entry;
    runtimeRegisteredCustomAvatarIds[id] = true;
  });
}

function buildDefaultSkill(index = 0) {
  const order = index + 1;
  return {
    id: "10001_" + order,
    name: index === 0 ? "A 一段伤害" : ("技能 " + order),
    tag: index === 0 ? "normal" : "skill",
    category: "DMG",
    element: "",
    baseStat: "atk",
    ratiosText: "",
    flatsText: "0"
  };
}

function buildDefaultEffect(index = 0) {
  const order = index + 1;
  return {
    id: "effect_" + order,
    name: index === 0 ? "攻击力提升" : ("效果 " + order),
    type: "Direct",
    timing: "TRIGGER",
    statTag: "atk_ratio",
    scope: "SELF",
    conditionText: "",
    elementConditionText: "",
    reactionConditionText: "",
    linearValueText: "",
    stackMapText: "",
    maxStackText: "",
    convertSourceText: "",
    convertMinValueText: "",
    convertMaxValueText: "",
    convertThresholdText: ""
  };
}

function normalizeEffectTimingByType(type) {
  return normalizeEffectType(type) === "Convert" ? "CONVERT" : "TRIGGER";
}

export function buildEmptyCustomAvatar() {
  const defaultElement = "Hydro";
  const baseAvatar = {
    id: "custom_puppet_cat_001",
    name: "木偶猫",
    element: defaultElement,
    primaryBaseStat: "atk",
    ascensionBaseStat: "atk",
    weapon: "WEAPON_CATALYST",
    rarity: 5,
    baseAtk: DEFAULT_CUSTOM_BASE_ATK,
    baseHp: DEFAULT_CUSTOM_BASE_HP,
    baseDef: DEFAULT_CUSTOM_BASE_DEF,
    skills: [],
    effects: [],
    pointDict: {},
    skillCombination: {},
    defaultBuffEffectName: "",
    updateTime: 0
  };
  baseAvatar.defaultBuildConfig = buildDefaultBuildConfigFromAvatar(baseAvatar);
  return baseAvatar;
}

function normalizeSkill(rawSkill, index = 0, defaultBaseStat = "atk") {
  const skill = rawSkill && typeof rawSkill === "object" ? rawSkill : {};
  const legacyMultiplier = toNumberOrFallback(skill.multiplier, NaN);
  const nextRatiosText = toTrimmedString(skill.ratiosText || skill.ratiosRawText);
  const fallbackRatiosText = Number.isFinite(legacyMultiplier) ? String(legacyMultiplier) : "";
  const safeTag = toTrimmedString(skill.tag);
  return {
    id: toTrimmedString(skill.id),
    name: toTrimmedString(skill.name) || ("新技能" + (index + 1)),
    tag: safeTag || "skill",
    category: toTrimmedString(skill.category).toUpperCase() || "DMG",
    element: toTrimmedString(skill.element),
    baseStat: normalizeBaseStatValue(skill.baseStat, defaultBaseStat),
    ratiosText: nextRatiosText || fallbackRatiosText,
    flatsText: toTrimmedString(skill.flatsText || skill.flatsRawText) || "0"
  };
}

function normalizeEffect(rawEffect, index = 0) {
  const effect = rawEffect && typeof rawEffect === "object" ? rawEffect : {};
  const legacyValue = effect.value;
  const rawStatTag = toTrimmedString(effect.statTag) || "atk_ratio";
  const elementFromStatTag = getElementFromDamageStatTag(rawStatTag);
  let legacyLinearValueText = "";
  let legacyStackMapText = "";
  const legacyConvertConfig = legacyValue && typeof legacyValue === "object" && !Array.isArray(legacyValue)
    && legacyValue.convertConfig && typeof legacyValue.convertConfig === "object"
    && !Array.isArray(legacyValue.convertConfig)
    ? legacyValue.convertConfig
    : {};
  if (legacyValue !== undefined && legacyValue !== null && typeof legacyValue !== "object") {
    legacyLinearValueText = String(legacyValue);
  }
  return {
    id: toTrimmedString(effect.id),
    name: toTrimmedString(effect.name) || ("新效果" + (index + 1)),
    type: normalizeEffectType(effect.type),
    timing: normalizeEffectTimingByType(effect.type),
    statTag: elementFromStatTag ? "element_dmg_bonus" : rawStatTag,
    scope: toTrimmedString(effect.scope).toUpperCase() || "SELF",
    conditionText: toTrimmedString(effect.conditionText),
    elementConditionText: toTrimmedString(effect.elementConditionText) || elementFromStatTag,
    reactionConditionText: toTrimmedString(effect.reactionConditionText),
    linearValueText: toTrimmedString(effect.linearValueText) || legacyLinearValueText,
    stackMapText: toTrimmedString(effect.stackMapText) || legacyStackMapText,
    maxStackText: toTrimmedString(effect.maxStackText),
    convertSourceText: toTrimmedString(effect.convertSourceText || legacyConvertConfig.source),
    convertMinValueText: toTrimmedString(effect.convertMinValueText || legacyConvertConfig.minValue),
    convertMaxValueText: toTrimmedString(effect.convertMaxValueText || legacyConvertConfig.maxValue),
    convertThresholdText: toTrimmedString(effect.convertThresholdText || legacyConvertConfig.threshold)
  };
}

export function normalizeCustomAvatar(rawAvatar) {
  const avatar = rawAvatar && typeof rawAvatar === "object" ? rawAvatar : {};
  const normalizedName = toTrimmedString(avatar.name) || "木偶猫";
  const normalizedId = toTrimmedString(avatar.id) || ("custom_" + buildSlugFromName(normalizedName) + "_001");
  const normalizedPrimaryBaseStat = resolvePrimaryBaseStat(avatar);
  const normalizedAscensionBaseStat = resolveAscensionBaseStat(avatar);
  const normalizedSkills = Array.isArray(avatar.skills)
    ? avatar.skills.map((item, index) => normalizeSkill(item, index, normalizedPrimaryBaseStat))
    : [];
  const normalizedEffects = Array.isArray(avatar.effects)
    ? avatar.effects.map((item, index) => normalizeEffect(item, index))
    : [];
  const rawDefaultBuildConfig = avatar.defaultBuildConfig && typeof avatar.defaultBuildConfig === "object"
    ? avatar.defaultBuildConfig
    : (isDefaultBuildConfigPayload(avatar.defaultBuild) ? avatar.defaultBuild : null);
  const normalizedDefaultBuildConfig = normalizeDefaultBuildConfig(rawDefaultBuildConfig, {
    element: toTrimmedString(avatar.element) || "Hydro",
    weapon: toTrimmedString(avatar.weapon) || "WEAPON_CATALYST",
    rarity: Number(toNumberOrFallback(avatar.rarity, 5)) >= 5 ? 5 : 4,
    primaryBaseStat: normalizedPrimaryBaseStat,
    ascensionBaseStat: normalizedAscensionBaseStat
  });

  return {
    id: normalizedId,
    name: normalizedName,
    element: toTrimmedString(avatar.element) || "Hydro",
    primaryBaseStat: normalizedPrimaryBaseStat,
    ascensionBaseStat: normalizedAscensionBaseStat,
    weapon: toTrimmedString(avatar.weapon) || "WEAPON_CATALYST",
    rarity: Number(toNumberOrFallback(avatar.rarity, 5)) >= 5 ? 5 : 4,
    baseAtk: Math.max(0, toNumberOrFallback(avatar.baseAtk, DEFAULT_CUSTOM_BASE_ATK)),
    baseHp: Math.max(0, toNumberOrFallback(avatar.baseHp, DEFAULT_CUSTOM_BASE_HP)),
    baseDef: Math.max(0, toNumberOrFallback(avatar.baseDef, DEFAULT_CUSTOM_BASE_DEF)),
    skills: normalizedSkills,
    effects: normalizedEffects,
    pointDict: normalizePointDictPayload(avatar.pointDict),
    skillCombination: normalizeSkillCombinationPayload(avatar.skillCombination),
    defaultBuildConfig: normalizedDefaultBuildConfig,
    defaultBuffEffectName: toTrimmedString(avatar.defaultBuffEffectName),
    updateTime: toNumberOrFallback(avatar.updateTime, 0)
  };
}

export function buildStructuredSkill(rawSkill) {
  const skill = normalizeSkill(rawSkill);
  const ratios = parseRatioMatrix(skill.ratiosText);
  const flats = parseNumberList(skill.flatsText);
  const payload = {
    name: skill.name,
    tag: skill.tag,
    category: skill.category,
    baseStat: skill.baseStat,
    ratios: ratios.length > 0 ? ratios : [[0]],
    flats: flats.length > 0 ? flats : [0],
    id: skill.id
  };
  if (skill.element) {
    payload.element = skill.element;
  }
  return payload;
}

export function buildStructuredEffect(rawEffect) {
  const effect = normalizeEffect(rawEffect);
  const isElementDamage = effect.statTag === "element_dmg_bonus";
  const isReactionDamage = effect.statTag === "react_dmg_bonus";
  const conditionList = isElementDamage
    ? parseConditionList(effect.elementConditionText)
    : (isReactionDamage ? parseConditionList(effect.reactionConditionText) : parseConditionList(effect.conditionText));
  const linearValueList = parseNumberList(effect.linearValueText);
  const stackMap = parseNumberMatrix(effect.stackMapText);
  const maxStack = Number(effect.maxStackText);
  const minValueList = parseNumberList(effect.convertMinValueText);
  const maxValueList = parseNumberList(effect.convertMaxValueText);
  const thresholdValueList = parseNumberList(effect.convertThresholdText);
  const value = {};
  let statTag = effect.statTag;

  if (isElementDamage && conditionList.length === 1) {
    statTag = conditionList[0] + "_dmg_bonus";
    conditionList.splice(0, conditionList.length);
  }

  if (effect.type === "Convert") {
    value.convertConfig = {
      source: toTrimmedString(effect.convertSourceText),
      ratio: linearValueList.length > 0 ? linearValueList : [0],
      minValue: minValueList.length > 0 ? minValueList : [0],
      maxValue: maxValueList.length > 0 ? maxValueList : [0]
    };
    if (thresholdValueList.length > 0) {
      value.convertConfig.threshold = thresholdValueList;
    }
  } else if (effect.type !== "Stacked" && linearValueList.length > 0) {
    value.linearValue = linearValueList;
  }
  if (effect.type === "Stacked" && stackMap.length > 0) {
    value.stackMap = stackMap;
  }

  const payload = {
    name: effect.name,
    timing: normalizeEffectTimingByType(effect.type),
    type: effect.type,
    statTag,
    scope: isEnemyStatTag(statTag) ? "ENEMY" : effect.scope,
    condition: conditionList,
    value: Object.keys(value).length > 0
      ? value
      : (effect.type === "Stacked" ? { stackMap: [[0]] } : { linearValue: [0] }),
    id: effect.id
  };
  if (Number.isFinite(maxStack) && maxStack > 0) {
    payload.maxStack = maxStack;
  }
  return payload;
}

export function buildStructuredCustomAvatar(rawAvatar) {
  const avatar = normalizeCustomAvatar(rawAvatar);
  return {
    id: avatar.id,
    name: avatar.name,
    element: avatar.element,
    primaryBaseStat: avatar.primaryBaseStat,
    ascensionBaseStat: avatar.ascensionBaseStat,
    weapon: avatar.weapon,
    rarity: avatar.rarity,
    baseAtk: avatar.baseAtk,
    baseHp: avatar.baseHp,
    baseDef: avatar.baseDef,
    skills: avatar.skills.map((item) => buildStructuredSkill(item)),
    effects: avatar.effects.map((item) => buildStructuredEffect(item)),
    pointDict: deepClone(avatar.pointDict),
    skillCombination: deepClone(buildRuntimeSkillCombination(avatar)),
    defaultBuildConfig: deepClone(avatar.defaultBuildConfig),
    defaultBuffEffectName: resolveRuntimeDefaultBuffEffectName(avatar)
  };
}

export function buildCustomAvatarRuntimeData(rawAvatar) {
  return buildRuntimeAvatarData(rawAvatar);
}

export function buildCustomAvatarDefaultBuild(rawAvatar) {
  return buildRuntimeDefaultBuild(rawAvatar);
}

export function buildCustomAvatarDefaultBuildConfig(rawAvatar) {
  const avatar = normalizeCustomAvatar(rawAvatar);
  return deepClone(avatar.defaultBuildConfig);
}

export function buildCustomAvatarDefaultBuildConfigFromBuildContent(rawBuildContent, rawAvatar, rawCurrentConfig) {
  const avatar = normalizeCustomAvatar(rawAvatar);
  const buildContent = rawBuildContent && typeof rawBuildContent === "object" ? rawBuildContent : {};
  const currentConfig = normalizeDefaultBuildConfig(rawCurrentConfig, avatar);
  const artifactData = buildContent.artifactData && typeof buildContent.artifactData === "object"
    ? buildContent.artifactData
    : {};
  const mainStats = artifactData.mainStats && typeof artifactData.mainStats === "object"
    ? artifactData.mainStats
    : {};
  const weaponInfo = weaponIndex[toTrimmedString(buildContent.weapon && buildContent.weapon.itemId)] || {};
  const preferredWeaponName = toTrimmedString(weaponInfo.name) || currentConfig[DEFAULT_BUILD_CONFIG_KEYS.preferredWeapon];
  const sandsType = resolveMainStatTypeFromBuildEntry(mainStats.sands);
  const gobletType = resolveMainStatTypeFromBuildEntry(mainStats.goblet);
  const circletType = resolveMainStatTypeFromBuildEntry(mainStats.circlet);

  return {
    [DEFAULT_BUILD_CONFIG_KEYS.preferredWeapon]: preferredWeaponName,
    [DEFAULT_BUILD_CONFIG_KEYS.recommendedWeapons]: normalizeStringList(currentConfig[DEFAULT_BUILD_CONFIG_KEYS.recommendedWeapons]),
    [DEFAULT_BUILD_CONFIG_KEYS.sands]: getMainStatTextByFightProp(sandsType, avatar, "sands"),
    [DEFAULT_BUILD_CONFIG_KEYS.goblet]: getMainStatTextByFightProp(gobletType, avatar, "goblet"),
    [DEFAULT_BUILD_CONFIG_KEYS.circlet]: getMainStatTextByFightProp(circletType, avatar, "circlet"),
    [DEFAULT_BUILD_CONFIG_KEYS.artifactSets]: resolveArtifactSetNameListFromBuildContent(buildContent),
    [DEFAULT_BUILD_CONFIG_KEYS.teammates]: normalizeStringList(currentConfig[DEFAULT_BUILD_CONFIG_KEYS.teammates])
  };
}

export function buildCustomAvatarIndexEntry(rawAvatar) {
  return buildAvatarIndexEntry(rawAvatar);
}

export function buildCustomAvatarSkillCombination(rawAvatar) {
  return buildRuntimeSkillCombination(rawAvatar);
}

export function buildCustomAvatarDefaultBuffEffectName(rawAvatar) {
  return resolveRuntimeDefaultBuffEffectName(rawAvatar);
}

function readRawCustomAvatarMap() {
  const rawValue = uni.getStorageSync(CUSTOM_AVATAR_STORAGE_KEY);
  if (!rawValue || typeof rawValue !== "object" || Array.isArray(rawValue)) {
    return {};
  }
  return rawValue;
}

export function getCustomAvatarMap() {
  const rawMap = readRawCustomAvatarMap();
  const normalizedMap = {};
  Object.keys(rawMap).forEach((key) => {
    const safeKey = toTrimmedString(key);
    if (!safeKey) {
      return;
    }
    const normalized = normalizeCustomAvatar(rawMap[key]);
    if (!normalized.id) {
      normalized.id = safeKey;
    }
    normalized.structured = buildStructuredCustomAvatar(normalized);
    normalized.runtime = buildRuntimeAvatarData(normalized);
    normalized.defaultBuild = buildRuntimeDefaultBuild(normalized);
    normalized.indexEntry = buildAvatarIndexEntry(normalized);
    normalized.skillCombination = buildRuntimeSkillCombination(normalized);
    normalized.defaultBuffEffectName = resolveRuntimeDefaultBuffEffectName(normalized);
    normalizedMap[safeKey] = normalized;
  });
  syncRuntimeAvatarIndex(normalizedMap);
  syncCustomPointDictFromAvatarStorage();
  return normalizedMap;
}

export function getCustomAvatarList() {
  const avatarMap = getCustomAvatarMap();
  return Object.keys(avatarMap)
    .map((key) => avatarMap[key])
    .sort((left, right) => {
      const updateDiff = Number(right.updateTime || 0) - Number(left.updateTime || 0);
      if (updateDiff !== 0) {
        return updateDiff;
      }
      return String(left.id || "").localeCompare(String(right.id || ""));
    })
    .map((item) => deepClone(item));
}

export function getCustomAvatarById(avatarId) {
  const safeId = toTrimmedString(avatarId);
  if (!safeId) {
    return null;
  }
  const avatarMap = getCustomAvatarMap();
  const target = avatarMap[safeId];
  return target ? deepClone(target) : null;
}

export function saveCustomAvatar(rawAvatar) {
  const normalized = normalizeCustomAvatar(rawAvatar);
  if (!normalized.id) {
    return {
      ok: false,
      reason: "missing_id"
    };
  }
  if (!normalized.name) {
    return {
      ok: false,
      reason: "missing_name"
    };
  }

  normalized.updateTime = Date.now();
  normalized.structured = buildStructuredCustomAvatar(normalized);
  normalized.runtime = buildRuntimeAvatarData(normalized);
  normalized.defaultBuild = buildRuntimeDefaultBuild(normalized);
  normalized.indexEntry = buildAvatarIndexEntry(normalized);
  normalized.skillCombination = buildRuntimeSkillCombination(normalized);
  normalized.defaultBuffEffectName = resolveRuntimeDefaultBuffEffectName(normalized);
  const avatarMap = getCustomAvatarMap();
  avatarMap[normalized.id] = normalized;
  uni.setStorageSync(CUSTOM_AVATAR_STORAGE_KEY, avatarMap);
  syncCustomPointDictFromAvatarStorage();
  return {
    ok: true,
    data: deepClone(normalized)
  };
}

export function deleteCustomAvatar(avatarId) {
  const safeId = toTrimmedString(avatarId);
  if (!safeId) {
    return false;
  }
  const avatarMap = getCustomAvatarMap();
  if (!avatarMap[safeId]) {
    return false;
  }
  delete avatarMap[safeId];
  uni.setStorageSync(CUSTOM_AVATAR_STORAGE_KEY, avatarMap);
  syncCustomPointDictFromAvatarStorage();
  return true;
}

export function createDefaultSkill() {
  return buildDefaultSkill(0);
}

export function createDefaultEffect() {
  return buildDefaultEffect(0);
}
