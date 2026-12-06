export const AGGREGATE_BUILD_FORMAT = "aggregate-v1";

export const ARTIFACT_VALUE_UNITS = Object.freeze({
  mainStatRatio: "ratio",
  totalSubStatRatio: "percent-point"
});

const ARTIFACT_SLOT_LIST = [
  { key: "flower", pos: "EQUIP_BRACER", fallbackType: "FIGHT_PROP_HP", fallbackValue: 4780 },
  { key: "plume", pos: "EQUIP_NECKLACE", fallbackType: "FIGHT_PROP_ATTACK", fallbackValue: 311 },
  { key: "sands", pos: "EQUIP_SHOES", fallbackType: "", fallbackValue: 0 },
  { key: "goblet", pos: "EQUIP_RING", fallbackType: "", fallbackValue: 0 },
  { key: "circlet", pos: "EQUIP_DRESS", fallbackType: "", fallbackValue: 0 }
];

const FIGHT_PROP_BY_STATS_KEY = {
  HP: "FIGHT_PROP_HP",
  HP_PERCENT: "FIGHT_PROP_HP_PERCENT",
  ATTACK: "FIGHT_PROP_ATTACK",
  ATTACK_PERCENT: "FIGHT_PROP_ATTACK_PERCENT",
  DEFENSE: "FIGHT_PROP_DEFENSE",
  DEFENSE_PERCENT: "FIGHT_PROP_DEFENSE_PERCENT",
  CRITICAL: "FIGHT_PROP_CRITICAL",
  CRITICAL_HURT: "FIGHT_PROP_CRITICAL_HURT",
  CHARGE_EFFICIENCY: "FIGHT_PROP_CHARGE_EFFICIENCY",
  ELEMENT_MASTERY: "FIGHT_PROP_ELEMENT_MASTERY",
  HEAL_ADD: "FIGHT_PROP_HEAL_ADD",
  PHYSICAL_ADD_HURT: "FIGHT_PROP_PHYSICAL_ADD_HURT",
  FIRE_ADD_HURT: "FIGHT_PROP_FIRE_ADD_HURT",
  WATER_ADD_HURT: "FIGHT_PROP_WATER_ADD_HURT",
  ELEC_ADD_HURT: "FIGHT_PROP_ELEC_ADD_HURT",
  WIND_ADD_HURT: "FIGHT_PROP_WIND_ADD_HURT",
  ROCK_ADD_HURT: "FIGHT_PROP_ROCK_ADD_HURT",
  ICE_ADD_HURT: "FIGHT_PROP_ICE_ADD_HURT",
  GRASS_ADD_HURT: "FIGHT_PROP_GRASS_ADD_HURT"
};

const RATIO_FIGHT_PROP_SET = new Set([
  "FIGHT_PROP_HP_PERCENT",
  "FIGHT_PROP_ATTACK_PERCENT",
  "FIGHT_PROP_DEFENSE_PERCENT",
  "FIGHT_PROP_CRITICAL",
  "FIGHT_PROP_CRITICAL_HURT",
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

function isObject(value) {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function deepClone(value) {
  if (value === undefined || value === null) return value;
  return JSON.parse(JSON.stringify(value));
}

function toFiniteNumber(value, fallback = 0) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

export function normalizeArtifactFightPropKey(rawKey) {
  const key = String(rawKey || "").trim().toUpperCase();
  if (!key) return "";
  if (key.indexOf("FIGHT_PROP_") === 0) return key;
  return FIGHT_PROP_BY_STATS_KEY[key] || key;
}

function normalizeMainStatRatioValue(type, rawValue) {
  const value = toFiniteNumber(rawValue, 0);
  if (!RATIO_FIGHT_PROP_SET.has(type)) return value;
  return Math.abs(value) > 1 ? value / 100 : value;
}

function findDetailByPosition(details, position) {
  return (Array.isArray(details) ? details : []).find((detail) => {
    return String(detail && detail.pos || "") === position;
  }) || null;
}

function normalizeMainStatEntry(slot, rawEntry, details) {
  const detail = findDetailByPosition(details, slot.pos);
  const detailEntry = isObject(detail && detail.mainStat) ? detail.mainStat : {};
  const source = isObject(rawEntry) ? rawEntry : {};
  const rawType = typeof rawEntry === "string"
    ? rawEntry
    : (source.type || source.mainPropId || detailEntry.type || detailEntry.mainPropId || slot.fallbackType);
  const type = normalizeArtifactFightPropKey(rawType);
  const sourceValue = Object.prototype.hasOwnProperty.call(source, "value")
    ? source.value
    : (Object.prototype.hasOwnProperty.call(source, "statValue")
      ? source.statValue
      : (Object.prototype.hasOwnProperty.call(detailEntry, "value")
        ? detailEntry.value
        : (Object.prototype.hasOwnProperty.call(detailEntry, "statValue")
          ? detailEntry.statValue
          : slot.fallbackValue)));

  return {
    type,
    value: normalizeMainStatRatioValue(type, sourceValue)
  };
}

export function normalizeAggregateMainStats(rawMainStats, legacyDetails = []) {
  const source = isObject(rawMainStats) ? rawMainStats : {};
  return ARTIFACT_SLOT_LIST.reduce((result, slot) => {
    result[slot.key] = normalizeMainStatEntry(slot, source[slot.key], legacyDetails);
    return result;
  }, {});
}

function buildTotalSubStatsFromDetails(details) {
  return (Array.isArray(details) ? details : []).reduce((result, detail) => {
    const subStats = isObject(detail && detail.subStats) ? detail.subStats : {};
    Object.keys(subStats).forEach((rawKey) => {
      const key = normalizeArtifactFightPropKey(rawKey);
      const value = Number(subStats[rawKey]);
      if (!key || !Number.isFinite(value)) return;
      result[key] = (Number(result[key]) || 0) + value;
    });
    return result;
  }, {});
}

export function normalizeAggregateTotalSubStats(rawTotalSubStats, legacyDetails = []) {
  const source = isObject(rawTotalSubStats)
    ? rawTotalSubStats
    : buildTotalSubStatsFromDetails(legacyDetails);
  return Object.keys(source).reduce((result, rawKey) => {
    const key = normalizeArtifactFightPropKey(rawKey);
    const value = Number(source[rawKey]);
    if (!key || !Number.isFinite(value) || value < 0) return result;
    result[key] = (Number(result[key]) || 0) + value;
    return result;
  }, {});
}

function normalizeActiveSetIds(rawIds, legacyDetails) {
  const sourceIds = Array.isArray(rawIds) ? rawIds : [];
  const normalized = [];
  const seen = {};
  sourceIds.forEach((rawId) => {
    const id = String(rawId || "").trim();
    if (!/^2\d{5}[01]$/.test(id) || seen[id]) return;
    seen[id] = true;
    normalized.push(id);
  });
  if (normalized.length > 0) return normalized;

  const setCounts = (Array.isArray(legacyDetails) ? legacyDetails : []).reduce((result, detail) => {
    const setId = String(detail && detail.setId || "").trim();
    if (setId) result[setId] = (result[setId] || 0) + 1;
    return result;
  }, {});
  Object.keys(setCounts).forEach((setId) => {
    if (setCounts[setId] >= 2) normalized.push(`2${setId}0`);
    if (setCounts[setId] >= 4) normalized.push(`2${setId}1`);
  });
  return normalized;
}

export function projectAggregateBuild(rawBuild, options = {}) {
  const source = isObject(rawBuild) ? rawBuild : {};
  const artifactData = isObject(source.artifactData) ? source.artifactData : {};
  const legacyDetails = Array.isArray(artifactData.details) ? artifactData.details : [];
  const rawTotalSubStats = isObject(artifactData.totalSubStats)
    ? artifactData.totalSubStats
    : (isObject(artifactData.subStats) ? artifactData.subStats : null);
  const sourceName = String(options.source || source.__buildSource || "").trim();

  return {
    avatarId: source.avatarId,
    __buildSource: sourceName,
    __buildFormat: AGGREGATE_BUILD_FORMAT,
    __artifactValueUnits: { ...ARTIFACT_VALUE_UNITS },
    __panelStatsPreApplied: source.__panelStatsPreApplied === true,
    __passiveEffectsPreApplied: source.__passiveEffectsPreApplied === true,
    level: toFiniteNumber(source.level, 0),
    ascension: toFiniteNumber(source.ascension, 0),
    constellation: toFiniteNumber(source.constellation, 0),
    talentLevels: deepClone(isObject(source.talentLevels) ? source.talentLevels : {}),
    inherentProudSkillList: deepClone(Array.isArray(source.inherentProudSkillList) ? source.inherentProudSkillList : []),
    stats: deepClone(isObject(source.stats) ? source.stats : {}),
    weapon: deepClone(isObject(source.weapon) ? source.weapon : {}),
    artifactData: {
      activeSetIds: normalizeActiveSetIds(
        artifactData.activeSetIds || artifactData.artifactSetIds,
        legacyDetails
      ),
      mainStats: normalizeAggregateMainStats(artifactData.mainStats, legacyDetails),
      totalSubStats: normalizeAggregateTotalSubStats(rawTotalSubStats, legacyDetails)
    }
  };
}

export function isAggregateBuild(build) {
  return isObject(build) && String(build.__buildFormat || "") === AGGREGATE_BUILD_FORMAT;
}
