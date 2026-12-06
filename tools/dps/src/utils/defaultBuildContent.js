import { defaultBuild } from "@/utils/defaultBuild.js";
import { pointDict } from "@/utils/pointDict.js";
import { avatarIndex, weaponIndex } from "@/utils/index.js";
import { getRecommendedArtifactIdsByAvatarId, getRecommendedWeaponIdsByAvatarId } from "@/utils/defaultBuildHelper.js";
import { defaultBuildAvatarMeta } from "@/utils/defaultBuildAvatarMeta.js";
import { getCustomAvatarById, buildCustomAvatarDefaultBuild } from "@/utils/customAvatarStore.js";
import {
  getBuildPreferences,
  getBuildPresetDetails,
  getDefaultSubStatHitCount,
  normalizeBuildPreferences
} from "@/utils/buildPreferences.js";

const DEFAULT_LEVEL = 90;
const DEFAULT_ASCENSION = 6;
const DEFAULT_WEAPON_LEVEL = 90;
const DEFAULT_WEAPON_ASCENSION = 6;
const DEFAULT_FALLBACK_WEAPON_ID_BY_TYPE = {
  WEAPON_SWORD_ONE_HAND: 11401, // 西风剑
  WEAPON_CLAYMORE: 12401, // 西风大剑
  WEAPON_POLE: 13407, // 西风长枪
  WEAPON_CATALYST: 14401, // 西风秘典
  WEAPON_BOW: 15401 // 西风猎弓
};

const STEP_VALUES = {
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

const BASE_STAT_KEYS = [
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
  "CHARACTER_LEVEL"
];

const ASCENSION_EXTRA_KEY_MAP = {
  FIGHT_PROP_CRITICAL: "CRITICAL",
  FIGHT_PROP_CRITICAL_HURT: "CRITICAL_HURT",
  FIGHT_PROP_ELEMENT_MASTERY: "ELEMENT_MASTERY",
  FIGHT_PROP_ATTACK_PERCENT: "ATTACK_PERCENT",
  FIGHT_PROP_HP_PERCENT: "HP_PERCENT",
  FIGHT_PROP_DEFENSE_PERCENT: "DEFENSE_PERCENT",
  FIGHT_PROP_CHARGE_EFFICIENCY: "CHARGE_EFFICIENCY",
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

const ELEMENT_TO_GOBLET_PROP = {
  Pyro: "FIGHT_PROP_FIRE_ADD_HURT",
  Hydro: "FIGHT_PROP_WATER_ADD_HURT",
  Electro: "FIGHT_PROP_ELEC_ADD_HURT",
  Anemo: "FIGHT_PROP_WIND_ADD_HURT",
  Geo: "FIGHT_PROP_ROCK_ADD_HURT",
  Cryo: "FIGHT_PROP_ICE_ADD_HURT",
  Dendro: "FIGHT_PROP_GRASS_ADD_HURT"
};

const MAIN_STAT_TEXT_TO_PROP = {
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

const DETAIL_SLOT_LIST = [
  { key: "flower", pos: "EQUIP_BRACER", mainType: "FIGHT_PROP_HP" },
  { key: "plume", pos: "EQUIP_NECKLACE", mainType: "FIGHT_PROP_ATTACK" },
  { key: "sands", pos: "EQUIP_SHOES", mainType: "" },
  { key: "goblet", pos: "EQUIP_RING", mainType: "" },
  { key: "circlet", pos: "EQUIP_DRESS", mainType: "" }
];

const ARTIFACT_MAIN_STAT_VALUE_BY_SLOT = {
  flower: {
    FIGHT_PROP_HP: 4780
  },
  plume: {
    FIGHT_PROP_ATTACK: 311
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
    FIGHT_PROP_PHYSICAL_ADD_HURT: 0.583,
    FIGHT_PROP_FIRE_ADD_HURT: 0.466,
    FIGHT_PROP_WATER_ADD_HURT: 0.466,
    FIGHT_PROP_ELEC_ADD_HURT: 0.466,
    FIGHT_PROP_WIND_ADD_HURT: 0.466,
    FIGHT_PROP_ICE_ADD_HURT: 0.466,
    FIGHT_PROP_ROCK_ADD_HURT: 0.466,
    FIGHT_PROP_GRASS_ADD_HURT: 0.466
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

const FIGHT_PROP_TO_STATS_KEY = {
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

const RATIO_FIGHT_PROP_KEY_SET = new Set([
  "FIGHT_PROP_CRITICAL",
  "FIGHT_PROP_CRITICAL_HURT",
  "FIGHT_PROP_ATTACK_PERCENT",
  "FIGHT_PROP_HP_PERCENT",
  "FIGHT_PROP_DEFENSE_PERCENT",
  "FIGHT_PROP_CHARGE_EFFICIENCY",
  "FIGHT_PROP_HEAL_ADD",
  "FIGHT_PROP_PHYSICAL_ADD_HURT",
  "FIGHT_PROP_FIRE_ADD_HURT",
  "FIGHT_PROP_WATER_ADD_HURT",
  "FIGHT_PROP_ELEC_ADD_HURT",
  "FIGHT_PROP_WIND_ADD_HURT",
  "FIGHT_PROP_ROCK_ADD_HURT",
  "FIGHT_PROP_ICE_ADD_HURT",
  "FIGHT_PROP_GRASS_ADD_HURT"
]);

const NORMALIZED_FIGHT_PROP_TO_STATS_KEY = Object.keys(FIGHT_PROP_TO_STATS_KEY).reduce((acc, key) => {
  const statsKey = FIGHT_PROP_TO_STATS_KEY[key];
  const normalizedKeepUnderscore = String(key).toUpperCase().replace(/[^A-Z_]/g, "");
  const normalizedDropUnderscore = String(key).toUpperCase().replace(/[^A-Z]/g, "");
  acc[normalizedKeepUnderscore] = statsKey;
  acc[normalizedDropUnderscore] = statsKey;
  return acc;
}, {});

const cachedDefaultBuildContent = {};

function deepClone(value) {
  return value ? JSON.parse(JSON.stringify(value)) : value;
}

function resolveFallbackWeaponIdByAvatarId(avatarId) {
  const avatarInfo = avatarIndex[String(avatarId)] || {};
  const weaponType = String(avatarInfo.weapon || "").trim();
  const fallbackWeaponId = DEFAULT_FALLBACK_WEAPON_ID_BY_TYPE[weaponType];
  return Number(fallbackWeaponId) || 0;
}

function getDefaultStepCount(index, totalCount, artifactScore) {
  return getDefaultSubStatHitCount(index, totalCount, artifactScore) * 8.5;
}

function buildTotalSubStatsByPointDict(avatarId, artifactScore) {
  const id = String(avatarId || "");
  const weightMap = pointDict && pointDict[id] ? pointDict[id] : {};
  const sortedKeys = Object.keys(weightMap).sort((a, b) => {
    const diff = Number(weightMap[b]) - Number(weightMap[a]);
    return diff !== 0 ? diff : a.localeCompare(b);
  });

  const totalSubStats = {};
  Object.keys(STEP_VALUES).forEach((key) => {
    totalSubStats[key] = 0;
  });

  sortedKeys.forEach((key, index) => {
    if (!Object.prototype.hasOwnProperty.call(STEP_VALUES, key)) {
      return;
    }
    const steps = getDefaultStepCount(index, sortedKeys.length, artifactScore);
    totalSubStats[key] = steps * STEP_VALUES[key];
  });

  return totalSubStats;
}

function normalizeMainStatCandidates(rawText) {
  const source = String(rawText || "").trim();
  if (!source) {
    return [];
  }
  return source
    .split(/[\\/、,，]/)
    .map((item) => String(item || "").trim())
    .filter(Boolean);
}

function resolveElementGobletProp(avatarId) {
  const avatarInfo = avatarIndex[String(avatarId)] || {};
  const element = String(avatarInfo.element || "").trim();
  return ELEMENT_TO_GOBLET_PROP[element] || "FIGHT_PROP_ATTACK_PERCENT";
}

function normalizeMainStatCandidateBySlot(slotKey, candidate) {
  const text = String(candidate || "").trim();
  if (!text) {
    return "";
  }

  // 兼容表格里常见的省略写法：沙/杯/头的主词条写成“攻击力/生命值/防御力”时，按百分比处理。
  if (slotKey === "sands" || slotKey === "goblet" || slotKey === "circlet") {
    if (text === "攻击力") return "攻击力%";
    if (text === "生命值") return "生命值%";
    if (text === "防御力") return "防御力%";
  }

  return text;
}

function resolveMainStatType(avatarId, slotKey, rawText) {
  const candidateList = normalizeMainStatCandidates(rawText);

  for (let i = 0; i < candidateList.length; i += 1) {
    const candidate = normalizeMainStatCandidateBySlot(slotKey, candidateList[i]);
    if (candidate === "任意") {
      if (slotKey === "goblet") {
        return resolveElementGobletProp(avatarId);
      }
      if (slotKey === "circlet") {
        return "FIGHT_PROP_CRITICAL";
      }
      if (slotKey === "sands") {
        return "FIGHT_PROP_ATTACK_PERCENT";
      }
      continue;
    }

    if (MAIN_STAT_TEXT_TO_PROP[candidate]) {
      return MAIN_STAT_TEXT_TO_PROP[candidate];
    }

    if (candidate.indexOf("元素伤害加成") > -1) {
      return resolveElementGobletProp(avatarId);
    }
  }

  if (slotKey === "sands") {
    return "FIGHT_PROP_ATTACK_PERCENT";
  }
  if (slotKey === "goblet") {
    return resolveElementGobletProp(avatarId);
  }
  return "FIGHT_PROP_CRITICAL";
}

function resolveArtifactMainStatValue(slotKey, propKey) {
  const slotMap = ARTIFACT_MAIN_STAT_VALUE_BY_SLOT[slotKey] || {};
  const value = Number(slotMap[propKey]);
  return Number.isFinite(value) ? value : 0;
}

function buildMainStats(avatarId, buildInfo) {
  const sandsType = resolveMainStatType(avatarId, "sands", buildInfo["沙漏主词条"]);
  const gobletType = resolveMainStatType(avatarId, "goblet", buildInfo["杯子主词条"]);
  const circletType = resolveMainStatType(avatarId, "circlet", buildInfo["头主词条"]);

  return {
    flower: { type: "FIGHT_PROP_HP", value: resolveArtifactMainStatValue("flower", "FIGHT_PROP_HP") },
    plume: { type: "FIGHT_PROP_ATTACK", value: resolveArtifactMainStatValue("plume", "FIGHT_PROP_ATTACK") },
    sands: { type: sandsType, value: resolveArtifactMainStatValue("sands", sandsType) },
    goblet: { type: gobletType, value: resolveArtifactMainStatValue("goblet", gobletType) },
    circlet: { type: circletType, value: resolveArtifactMainStatValue("circlet", circletType) }
  };
}

function buildActiveSetIds(avatarId) {
  const idList = getRecommendedArtifactIdsByAvatarId(avatarId);
  if (!Array.isArray(idList) || idList.length === 0) {
    return [];
  }
  const firstSetId = String(idList[0] || "").trim();
  if (!firstSetId) {
    return [];
  }
  return [`2${firstSetId}0`, `2${firstSetId}1`];
}

function buildDetails(mainStats, totalSubStats, activeSetIds) {
  const positiveSubStatKeys = Object.keys(totalSubStats || {}).filter((key) => Number(totalSubStats[key]) > 0);
  const pieceCount = DETAIL_SLOT_LIST.length;
  const setIdRaw = Array.isArray(activeSetIds) && activeSetIds.length > 0
    ? String(activeSetIds[0]).slice(1, 6)
    : "";
  const setId = /^\d+$/.test(setIdRaw) ? Number(setIdRaw) : setIdRaw;

  return DETAIL_SLOT_LIST.map((slot) => {
    const subStats = {};
    positiveSubStatKeys.forEach((key) => {
      subStats[key] = Number(totalSubStats[key]) / pieceCount;
    });

    const mainStatEntry = mainStats && mainStats[slot.key] && typeof mainStats[slot.key] === "object"
      ? mainStats[slot.key]
      : {};
    const resolvedMainStat = slot.mainType || mainStatEntry.type || "";
    const resolvedMainValue = Number(mainStatEntry.value);

    return {
      pos: slot.pos,
      setId,
      level: 20,
      mainStat: {
        type: resolvedMainStat,
        value: Number.isFinite(resolvedMainValue) ? resolvedMainValue : resolveArtifactMainStatValue(slot.key, resolvedMainStat)
      },
      subStats,
      appendPropIdList: []
    };
  });
}

function mapFightPropToStatsKey(rawKey) {
  const key = String(rawKey || "").trim();
  if (!key) {
    return "";
  }
  if (FIGHT_PROP_TO_STATS_KEY[key]) {
    return FIGHT_PROP_TO_STATS_KEY[key];
  }
  if (ASCENSION_EXTRA_KEY_MAP[key]) {
    return ASCENSION_EXTRA_KEY_MAP[key];
  }

  const normalized = key.toUpperCase().replace(/[^A-Z_]/g, "");
  const fallbackMap = {
    FIGHT_PROP_CRITICAL: "CRITICAL",
    FIGHT_PROP_CRITICAL_HURT: "CRITICAL_HURT",
    FIGHT_PROP_ELEMENT_MASTERY: "ELEMENT_MASTERY",
    FIGHT_PROP_ATTACK_PERCENT: "ATTACK_PERCENT",
    FIGHT_PROP_HP_PERCENT: "HP_PERCENT",
    FIGHT_PROP_DEFENSE_PERCENT: "DEFENSE_PERCENT",
    FIGHT_PROP_CHARGE_EFFICIENCY: "CHARGE_EFFICIENCY"
  };

  return fallbackMap[normalized] || NORMALIZED_FIGHT_PROP_TO_STATS_KEY[normalized] || "";
}

function addPanelStatValue(stats, statsKey, rawDelta) {
  if (!statsKey) {
    return;
  }
  const delta = Number(rawDelta);
  if (!Number.isFinite(delta) || delta === 0) {
    return;
  }
  if (!Number.isFinite(Number(stats[statsKey]))) {
    stats[statsKey] = 0;
  }
  stats[statsKey] += delta;
}

function normalizeRatioPanelValue(fightPropKey, rawValue) {
  const value = Number(rawValue);
  if (!Number.isFinite(value)) {
    return 0;
  }

  const normalizedFightPropKey = String(fightPropKey || "").trim().toUpperCase();
  if (RATIO_FIGHT_PROP_KEY_SET.has(normalizedFightPropKey) && Math.abs(value) > 1) {
    return value / 100;
  }

  return value;
}

function normalizeArtifactMainStatPanelValue(fightPropKey, rawValue) {
  return normalizeRatioPanelValue(fightPropKey, rawValue);
}

function normalizeArtifactSubStatPanelValue(fightPropKey, rawValue) {
  const value = Number(rawValue);
  if (!Number.isFinite(value)) {
    return 0;
  }

  const normalizedFightPropKey = String(fightPropKey || "").trim().toUpperCase();
  if (RATIO_FIGHT_PROP_KEY_SET.has(normalizedFightPropKey)) {
    return value / 100;
  }

  return value;
}

function applyArtifactStatsToPanel(stats, artifactData) {
  const mainStats = artifactData && artifactData.mainStats && typeof artifactData.mainStats === "object"
    ? artifactData.mainStats
    : {};
  Object.keys(mainStats).forEach((slotKey) => {
    const mainStat = mainStats[slotKey];
    if (!mainStat || typeof mainStat !== "object") return;
    const mainStatsKey = mapFightPropToStatsKey(mainStat.type);
    addPanelStatValue(stats, mainStatsKey, normalizeArtifactMainStatPanelValue(mainStat.type, mainStat.value));
  });

  const totalSubStats = artifactData && artifactData.totalSubStats && typeof artifactData.totalSubStats === "object"
    ? artifactData.totalSubStats
    : {};
  Object.keys(totalSubStats).forEach((fightPropKey) => {
    const subStatsKey = mapFightPropToStatsKey(fightPropKey);
    addPanelStatValue(stats, subStatsKey, normalizeArtifactSubStatPanelValue(fightPropKey, totalSubStats[fightPropKey]));
  });
}

function buildBaseStats(avatarId, characterLevel) {
  const id = String(avatarId || "");
  const meta = defaultBuildAvatarMeta && defaultBuildAvatarMeta[id] ? defaultBuildAvatarMeta[id] : null;

  const stats = {};
  BASE_STAT_KEYS.forEach((key) => {
    stats[key] = 0;
  });

  const level = Number(characterLevel) || DEFAULT_LEVEL;
  stats.LEVEL = level;
  stats.CHARACTER_LEVEL = level;

  if (meta) {
    const levelStats = meta.baseStatsByLevel && meta.baseStatsByLevel[String(level)]
      ? meta.baseStatsByLevel[String(level)]
      : meta;
    stats.BASE_HP = Number(levelStats.baseHP) || 0;
    stats.BASE_ATTACK = Number(levelStats.baseATK) || 0;
    stats.BASE_DEFENSE = Number(levelStats.baseDEF) || 0;
    stats.BASE_ATTACK += Number(meta.weaponMainAttack) || 0;
    const weaponSubStatKey = mapFightPropToStatsKey(meta.weaponSubStatKey);
    if (weaponSubStatKey) {
      const normalizedWeaponSubStat = normalizeRatioPanelValue(meta.weaponSubStatKey, meta.weaponSubStatValue);
      stats[weaponSubStatKey] = (Number(stats[weaponSubStatKey]) || 0) + normalizedWeaponSubStat;
    }
    stats.CRITICAL = (Number(stats.CRITICAL) || 0) + (Number(meta.critRate) || 0);
    stats.CRITICAL_HURT = (Number(stats.CRITICAL_HURT) || 0) + (Number(meta.critDMG) || 0);
    stats.ELEMENT_MASTERY = (Number(stats.ELEMENT_MASTERY) || 0) + (Number(meta.elementalMastery) || 0);

    const mappedKey = mapFightPropToStatsKey(meta.ascensionExtraKey);
    if (mappedKey) {
      stats[mappedKey] = (Number(stats[mappedKey]) || 0) + (Number(meta.ascensionExtraValue) || 0);
    }
  } else {
    stats.BASE_HP = 0;
    stats.BASE_ATTACK = 0;
    stats.BASE_DEFENSE = 0;
  }

  return stats;
}

function buildTalentLevels(avatarId, talentLevel) {
  const id = String(avatarId || "");
  const meta = defaultBuildAvatarMeta && defaultBuildAvatarMeta[id] ? defaultBuildAvatarMeta[id] : null;
  const output = {};

  if (!meta || !Array.isArray(meta.skillIds)) {
    return output;
  }

  meta.skillIds.slice(0, 3).forEach((skillId) => {
    const key = String(skillId || "").trim();
    if (!key) {
      return;
    }
    output[key] = Number(talentLevel) || 9;
  });

  return output;
}

function resolveWeaponRarity(weaponId) {
  const weaponInfo = weaponIndex[String(weaponId)] || {};
  return Number(weaponInfo.rarity) || 0;
}

function buildWeapon(avatarId, presetDetails) {
  const id = String(avatarId || "");
  const weaponIdList = getRecommendedWeaponIdsByAvatarId(avatarId)
    .map((weaponId) => Number(weaponId) || 0)
    .filter((weaponId) => weaponId > 0);
  const weaponTier = Number(presetDetails && presetDetails.weaponTier) || 0;
  let firstWeaponId = weaponTier > 0
    ? weaponIdList.find((weaponId) => resolveWeaponRarity(weaponId) >= 5)
    : weaponIdList.find((weaponId) => {
      const weaponRarity = resolveWeaponRarity(weaponId);
      return weaponRarity > 0 && weaponRarity <= 4;
    });

  if (!firstWeaponId && weaponTier > 0 && weaponIdList.length > 0) {
    firstWeaponId = weaponIdList[0];
  }

  if (!firstWeaponId && weaponTier > 0) {
    const meta = defaultBuildAvatarMeta && defaultBuildAvatarMeta[id] ? defaultBuildAvatarMeta[id] : null;
    firstWeaponId = meta && meta.preferredWeaponId ? Number(meta.preferredWeaponId) || 0 : 0;
  }

  if (!firstWeaponId) {
    firstWeaponId = resolveFallbackWeaponIdByAvatarId(avatarId);
  }

  return {
    itemId: firstWeaponId,
    level: DEFAULT_WEAPON_LEVEL,
    ascension: DEFAULT_WEAPON_ASCENSION,
    refinement: Number(presetDetails && presetDetails.refinement) || 1
  };
}

function buildArtifactData(avatarId, buildInfo, artifactScore) {
  const totalSubStats = buildTotalSubStatsByPointDict(avatarId, artifactScore);
  const mainStats = buildMainStats(avatarId, buildInfo);
  const activeSetIds = buildActiveSetIds(avatarId);
  return {
    activeSetIds,
    mainStats,
    totalSubStats
  };
}

function buildDefaultContentInternal(avatarId, preferenceOverride = null) {
  const id = String(avatarId || "").trim();
  const shouldTrace = id === "10000140" || id === "10000143";
  const startedAt = Date.now();
  const trace = (stage, details = {}) => {
    if (!shouldTrace) return;
    console.info("[default-build][diagnostic]", {
      avatarId: id,
      stage,
      elapsedMs: Date.now() - startedAt,
      ...details
    });
  };
  trace("content:start", {
    hasDefaultBuild: !!defaultBuild[id],
    hasAvatarMeta: !!(defaultBuildAvatarMeta && defaultBuildAvatarMeta[id])
  });
  if (!id || !defaultBuild[id]) {
    trace("content:missing-default-build");
    return null;
  }

  const buildInfo = defaultBuild[id] || {};
  const preferences = preferenceOverride
    ? normalizeBuildPreferences(preferenceOverride)
    : getBuildPreferences();
  const presetDetails = getBuildPresetDetails(preferences.buildPreset);
  trace("content:preferences-ready", {
    buildPreset: preferences.buildPreset,
    artifactScore: preferences.artifactScore,
    presetDetails
  });
  const artifactData = buildArtifactData(id, buildInfo, preferences.artifactScore);
  trace("content:artifact-ready", {
    activeSetIds: artifactData.activeSetIds,
    mainStatSlots: Object.keys(artifactData.mainStats || {}),
    subStatKeys: Object.keys(artifactData.totalSubStats || {})
  });
  const stats = buildBaseStats(id, presetDetails.characterLevel);
  applyArtifactStatsToPanel(stats, artifactData);
  const weapon = buildWeapon(id, presetDetails);
  trace("content:complete", {
    weaponId: weapon.itemId,
    skillIds: Object.keys(buildTalentLevels(id, presetDetails.talentLevel)),
    baseHP: stats.BASE_HP,
    baseAttack: stats.BASE_ATTACK,
    baseDefense: stats.BASE_DEFENSE
  });

  return {
    avatarId: Number(id) || id,
    __buildSource: "default",
    __panelStatsPreApplied: false,
    __passiveEffectsPreApplied: false,
    level: presetDetails.characterLevel,
    ascension: DEFAULT_ASCENSION,
    // Default four-star builds are C6; five-stars follow the selected preset.
    constellation: (avatarIndex[id] || {}).rarity === "QUALITY_PURPLE" ? 6 : presetDetails.constellation,
    talentLevels: buildTalentLevels(id, presetDetails.talentLevel),
    inherentProudSkillList: [],
    stats,
    weapon,
    artifactData
  };
}

export function buildPresetContentByAvatarId(avatarId, preferences) {
  const id = String(avatarId || "").trim();
  if (!id) {
    return null;
  }

  const customAvatar = getCustomAvatarById(id);
  if (customAvatar) {
    return deepClone(customAvatar.defaultBuild && typeof customAvatar.defaultBuild === "object"
      ? customAvatar.defaultBuild
      : buildCustomAvatarDefaultBuild(customAvatar));
  }

  const content = buildDefaultContentInternal(id, preferences);
  if (content) {
    content.__buildSource = "preset";
  }
  return deepClone(content);
}

export function hasDefaultBuildContent(avatarId) {
  const id = String(avatarId || "").trim();
  if (!id) {
    return false;
  }
  if (defaultBuild[id]) {
    return true;
  }
  return !!getCustomAvatarById(id);
}

export function getDefaultBuildContentByAvatarId(avatarId) {
  const id = String(avatarId || "").trim();
  if (!id) {
    return null;
  }

  if (!cachedDefaultBuildContent[id]) {
    const customAvatar = getCustomAvatarById(id);
    if (customAvatar) {
      cachedDefaultBuildContent[id] = customAvatar.defaultBuild && typeof customAvatar.defaultBuild === "object"
        ? customAvatar.defaultBuild
        : buildCustomAvatarDefaultBuild(customAvatar);
    } else {
      cachedDefaultBuildContent[id] = buildDefaultContentInternal(id);
    }
  }

  return deepClone(cachedDefaultBuildContent[id]);
}

export function clearDefaultBuildContentCacheByAvatarId(avatarId) {
  const id = String(avatarId || "").trim();
  if (!id) {
    return;
  }
  delete cachedDefaultBuildContent[id];
}

export function clearDefaultBuildContentCache() {
  Object.keys(cachedDefaultBuildContent).forEach((id) => {
    delete cachedDefaultBuildContent[id];
  });
}
