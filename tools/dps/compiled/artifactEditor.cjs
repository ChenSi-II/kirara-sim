// Generated from src/utils/artifactEditor.js; see scripts/compile-rules.cjs.
"use strict";

Object.defineProperty(exports, "__esModule", {
  value: true
});
exports.applyArtifactPanelDeltaToBuild = applyArtifactPanelDeltaToBuild;
exports.buildSavedArtifactData = buildSavedArtifactData;
exports.getArtifactCritRatePercent = getArtifactCritRatePercent;
exports.normalizeActiveSetIds = normalizeActiveSetIds;
exports.normalizeArtifactMainStats = normalizeArtifactMainStats;
var DETAIL_SLOT_LIST = [{
  key: "flower",
  pos: "EQUIP_BRACER",
  defaultType: "FIGHT_PROP_HP"
}, {
  key: "plume",
  pos: "EQUIP_NECKLACE",
  defaultType: "FIGHT_PROP_ATTACK"
}, {
  key: "sands",
  pos: "EQUIP_SHOES",
  defaultType: ""
}, {
  key: "goblet",
  pos: "EQUIP_RING",
  defaultType: ""
}, {
  key: "circlet",
  pos: "EQUIP_DRESS",
  defaultType: ""
}];
var ARTIFACT_MAIN_STAT_VALUE_BY_SLOT = {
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
var FIGHT_PROP_TO_STATS_KEY = {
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
var RATIO_FIGHT_PROP_KEY_SET = new Set(["FIGHT_PROP_CRITICAL", "FIGHT_PROP_CRITICAL_HURT", "FIGHT_PROP_ATTACK_PERCENT", "FIGHT_PROP_HP_PERCENT", "FIGHT_PROP_DEFENSE_PERCENT", "FIGHT_PROP_CHARGE_EFFICIENCY", "FIGHT_PROP_HEAL_ADD", "FIGHT_PROP_PHYSICAL_ADD_HURT", "FIGHT_PROP_FIRE_ADD_HURT", "FIGHT_PROP_WATER_ADD_HURT", "FIGHT_PROP_ELEC_ADD_HURT", "FIGHT_PROP_WIND_ADD_HURT", "FIGHT_PROP_ROCK_ADD_HURT", "FIGHT_PROP_ICE_ADD_HURT", "FIGHT_PROP_GRASS_ADD_HURT"]);
function deepClone(value) {
  if (value === undefined || value === null) {
    return value;
  }
  return JSON.parse(JSON.stringify(value));
}
function resolveArtifactMainStatValue(slotKey, propKey) {
  var slotMap = ARTIFACT_MAIN_STAT_VALUE_BY_SLOT[slotKey] || {};
  var value = Number(slotMap[propKey]);
  return Number.isFinite(value) ? value : 0;
}
function normalizeRatioPanelValue(fightPropKey, rawValue) {
  var value = Number(rawValue);
  if (!Number.isFinite(value)) {
    return 0;
  }
  var normalizedFightPropKey = String(fightPropKey || "").trim().toUpperCase();
  if (RATIO_FIGHT_PROP_KEY_SET.has(normalizedFightPropKey) && Math.abs(value) > 1) {
    return value / 100;
  }
  return value;
}
function normalizeArtifactMainStatPanelValue(fightPropKey, rawValue) {
  return normalizeRatioPanelValue(fightPropKey, rawValue);
}
function normalizeArtifactSubStatPanelValue(fightPropKey, rawValue) {
  var value = Number(rawValue);
  if (!Number.isFinite(value)) {
    return 0;
  }
  var normalizedFightPropKey = String(fightPropKey || "").trim().toUpperCase();
  if (RATIO_FIGHT_PROP_KEY_SET.has(normalizedFightPropKey)) {
    return value / 100;
  }
  return value;
}
function addArtifactPanelValue(targetStats, fightPropKey, rawDelta) {
  var statsKey = FIGHT_PROP_TO_STATS_KEY[String(fightPropKey || "").trim()];
  var delta = normalizeRatioPanelValue(fightPropKey, rawDelta);
  if (!statsKey || !Number.isFinite(delta) || delta === 0) {
    return;
  }
  if (!Number.isFinite(Number(targetStats[statsKey]))) {
    targetStats[statsKey] = 0;
  }
  targetStats[statsKey] += delta;
}
function normalizeMainStatEntry(slotKey, rawEntry, fallbackType) {
  var safeFallbackType = String(fallbackType || "").trim();
  var type = "";
  var value = NaN;
  if (rawEntry && typeof rawEntry === "object" && !Array.isArray(rawEntry)) {
    type = String(rawEntry.type || "").trim();
    value = Number(rawEntry.value);
  } else if (typeof rawEntry === "string") {
    type = String(rawEntry).trim();
  }
  if (!type) {
    type = safeFallbackType;
  }
  if (!Number.isFinite(value)) {
    value = resolveArtifactMainStatValue(slotKey, type);
  }
  return {
    type,
    value
  };
}
function normalizeTotalSubStats(rawTotalSubStats) {
  var source = rawTotalSubStats && typeof rawTotalSubStats === "object" && !Array.isArray(rawTotalSubStats) ? rawTotalSubStats : {};
  var result = {};
  Object.keys(source).forEach(key => {
    var value = Number(source[key]);
    if (!Number.isFinite(value) || value < 0) {
      return;
    }
    result[String(key)] = value;
  });
  return result;
}
function normalizeActiveSetIds(rawIdList) {
  var result = [];
  var seen = {};
  (Array.isArray(rawIdList) ? rawIdList : []).forEach(rawId => {
    var id = String(rawId || "").trim();
    if (!/^2\d{5}[01]$/.test(id) || seen[id]) {
      return;
    }
    seen[id] = true;
    result.push(id);
  });
  return result;
}
function normalizeArtifactMainStats(rawMainStats) {
  var source = rawMainStats && typeof rawMainStats === "object" && !Array.isArray(rawMainStats) ? rawMainStats : {};
  return {
    flower: normalizeMainStatEntry("flower", source.flower, "FIGHT_PROP_HP"),
    plume: normalizeMainStatEntry("plume", source.plume, "FIGHT_PROP_ATTACK"),
    sands: normalizeMainStatEntry("sands", source.sands, ""),
    goblet: normalizeMainStatEntry("goblet", source.goblet, ""),
    circlet: normalizeMainStatEntry("circlet", source.circlet, "")
  };
}
function parseSetRecords(activeSetIds) {
  var countBySetId = {};
  normalizeActiveSetIds(activeSetIds).forEach(id => {
    var setId = id.slice(1, 6);
    var piece = id.endsWith("1") ? 4 : 2;
    countBySetId[setId] = Math.max(countBySetId[setId] || 0, piece);
  });
  return Object.keys(countBySetId).map(setId => ({
    setId,
    piece: countBySetId[setId]
  })).sort((left, right) => right.piece - left.piece);
}
function buildDetailSetIdList(activeSetIds) {
  var setIds = new Array(DETAIL_SLOT_LIST.length).fill("");
  var records = parseSetRecords(activeSetIds);
  if (!records.length) {
    return setIds;
  }
  var fourPiece = records.find(item => Number(item.piece) >= 4);
  if (fourPiece) {
    for (var index = 0; index < 4 && index < setIds.length; index += 1) {
      setIds[index] = fourPiece.setId;
    }
    return setIds;
  }
  var cursor = 0;
  records.forEach(item => {
    var repeatCount = Number(item.piece) >= 2 ? 2 : 0;
    for (var _index = 0; _index < repeatCount && cursor < setIds.length; _index += 1) {
      setIds[cursor] = item.setId;
      cursor += 1;
    }
  });
  return setIds;
}
function buildDetailTemplateList(baseArtifactData) {
  var rawDetails = Array.isArray(baseArtifactData && baseArtifactData.details) ? deepClone(baseArtifactData.details) : [];
  var detailByPos = {};
  rawDetails.forEach(detail => {
    var pos = String(detail && detail.pos || "").trim();
    if (!pos || detailByPos[pos]) {
      return;
    }
    detailByPos[pos] = detail;
  });
  return DETAIL_SLOT_LIST.map(slot => {
    var existing = detailByPos[slot.pos];
    if (existing) {
      return existing;
    }
    return {
      pos: slot.pos,
      setId: "",
      mainStat: {},
      subStats: {},
      appendPropIdList: []
    };
  });
}
function buildDistributedSubStats(detailTemplateList, totalSubStats) {
  var distributedMap = {};
  Object.keys(totalSubStats || {}).forEach(key => {
    var totalValue = Number(totalSubStats[key]);
    if (!Number.isFinite(totalValue) || totalValue <= 0) {
      return;
    }
    var sourceValues = detailTemplateList.map(detail => {
      var subStats = detail && detail.subStats && typeof detail.subStats === "object" ? detail.subStats : {};
      return Number(subStats[key]) || 0;
    });
    var sourceTotal = sourceValues.reduce((sum, value) => sum + value, 0);
    var consumed = 0;
    distributedMap[key] = detailTemplateList.map((_, index) => {
      if (index === detailTemplateList.length - 1) {
        return totalValue - consumed;
      }
      var nextValue = 0;
      if (sourceTotal > 0) {
        nextValue = totalValue * sourceValues[index] / sourceTotal;
      } else {
        nextValue = totalValue / detailTemplateList.length;
      }
      consumed += nextValue;
      return nextValue;
    });
  });
  return distributedMap;
}
function buildArtifactDetails(baseArtifactData, mainStats, totalSubStats, activeSetIds) {
  var detailTemplateList = buildDetailTemplateList(baseArtifactData);
  var detailSetIds = buildDetailSetIdList(activeSetIds);
  var distributedSubStats = buildDistributedSubStats(detailTemplateList, totalSubStats);
  return DETAIL_SLOT_LIST.map((slot, index) => {
    var template = detailTemplateList[index] || {};
    var subStats = {};
    Object.keys(distributedSubStats).forEach(key => {
      var value = Number(distributedSubStats[key][index]);
      if (!Number.isFinite(value) || value <= 0) {
        return;
      }
      subStats[key] = value;
    });
    return {
      ...template,
      pos: slot.pos,
      setId: detailSetIds[index] || "",
      mainStat: deepClone(mainStats[slot.key]),
      subStats,
      appendPropIdList: Array.isArray(template.appendPropIdList) ? template.appendPropIdList.slice() : []
    };
  });
}
function buildSavedArtifactData(baseArtifactData, editorArtifactData) {
  var safeBaseArtifactData = baseArtifactData && typeof baseArtifactData === "object" && !Array.isArray(baseArtifactData) ? deepClone(baseArtifactData) : {};
  var safeEditorArtifactData = editorArtifactData && typeof editorArtifactData === "object" && !Array.isArray(editorArtifactData) ? editorArtifactData : {};
  var activeSetIds = normalizeActiveSetIds(safeEditorArtifactData.activeSetIds || safeEditorArtifactData.artifactSetIds || safeBaseArtifactData.activeSetIds);
  var mainStats = normalizeArtifactMainStats(safeEditorArtifactData.mainStats || safeBaseArtifactData.mainStats);
  var totalSubStats = normalizeTotalSubStats(safeEditorArtifactData.totalSubStats || safeBaseArtifactData.totalSubStats || safeBaseArtifactData.subStats);
  return {
    activeSetIds,
    mainStats,
    totalSubStats
  };
}
function buildArtifactPanelStatMap(artifactData) {
  var result = {};
  var normalizedArtifactData = artifactData && typeof artifactData === "object" && !Array.isArray(artifactData) ? artifactData : {};
  var mainStats = normalizeArtifactMainStats(normalizedArtifactData.mainStats);
  var totalSubStats = normalizeTotalSubStats(normalizedArtifactData.totalSubStats || normalizedArtifactData.subStats);
  DETAIL_SLOT_LIST.forEach(slot => {
    var mainStatEntry = mainStats[slot.key];
    if (!mainStatEntry || !mainStatEntry.type) {
      return;
    }
    var statsKey = FIGHT_PROP_TO_STATS_KEY[String(mainStatEntry.type || "").trim()];
    var delta = normalizeArtifactMainStatPanelValue(mainStatEntry.type, mainStatEntry.value);
    if (!statsKey || !Number.isFinite(delta) || delta === 0) {
      return;
    }
    if (!Number.isFinite(Number(result[statsKey]))) {
      result[statsKey] = 0;
    }
    result[statsKey] += delta;
  });
  Object.keys(totalSubStats).forEach(key => {
    var statsKey = FIGHT_PROP_TO_STATS_KEY[String(key || "").trim()];
    var delta = normalizeArtifactSubStatPanelValue(key, totalSubStats[key]);
    if (!statsKey || !Number.isFinite(delta) || delta === 0) {
      return;
    }
    if (!Number.isFinite(Number(result[statsKey]))) {
      result[statsKey] = 0;
    }
    result[statsKey] += delta;
  });
  return result;
}
function getArtifactCritRatePercent(artifactData) {
  var panelStatMap = buildArtifactPanelStatMap(artifactData);
  var critRateRatio = Number(panelStatMap.CRITICAL);
  return Number.isFinite(critRateRatio) ? critRateRatio * 100 : 0;
}
function applyArtifactPanelDeltaToBuild(build, previousArtifactData, nextArtifactData) {
  var safeBuild = build && typeof build === "object" && !Array.isArray(build) ? build : {};
  var stats = safeBuild.stats && typeof safeBuild.stats === "object" && !Array.isArray(safeBuild.stats) ? safeBuild.stats : {};
  var previousPanelStats = buildArtifactPanelStatMap(previousArtifactData);
  var nextPanelStats = buildArtifactPanelStatMap(nextArtifactData);
  var mergedKeys = {};
  Object.keys(previousPanelStats).forEach(key => {
    mergedKeys[key] = true;
  });
  Object.keys(nextPanelStats).forEach(key => {
    mergedKeys[key] = true;
  });
  Object.keys(mergedKeys).forEach(key => {
    var previousValue = Number(previousPanelStats[key]) || 0;
    var nextValue = Number(nextPanelStats[key]) || 0;
    var delta = nextValue - previousValue;
    if (!Number.isFinite(delta) || delta === 0) {
      return;
    }
    if (!Number.isFinite(Number(stats[key]))) {
      stats[key] = 0;
    }
    stats[key] += delta;
  });
  safeBuild.stats = stats;
  return safeBuild;
}
