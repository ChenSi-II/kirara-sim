const DETAIL_SLOT_LIST = [
  { key: "flower", pos: "EQUIP_BRACER", defaultType: "FIGHT_PROP_HP" },
  { key: "plume", pos: "EQUIP_NECKLACE", defaultType: "FIGHT_PROP_ATTACK" },
  { key: "sands", pos: "EQUIP_SHOES", defaultType: "" },
  { key: "goblet", pos: "EQUIP_RING", defaultType: "" },
  { key: "circlet", pos: "EQUIP_DRESS", defaultType: "" }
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

function deepClone(value) {
  if (value === undefined || value === null) {
    return value;
  }
  return JSON.parse(JSON.stringify(value));
}

function resolveArtifactMainStatValue(slotKey, propKey) {
  const slotMap = ARTIFACT_MAIN_STAT_VALUE_BY_SLOT[slotKey] || {};
  const value = Number(slotMap[propKey]);
  return Number.isFinite(value) ? value : 0;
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

function addArtifactPanelValue(targetStats, fightPropKey, rawDelta) {
  const statsKey = FIGHT_PROP_TO_STATS_KEY[String(fightPropKey || "").trim()];
  const delta = normalizeRatioPanelValue(fightPropKey, rawDelta);
  if (!statsKey || !Number.isFinite(delta) || delta === 0) {
    return;
  }
  if (!Number.isFinite(Number(targetStats[statsKey]))) {
    targetStats[statsKey] = 0;
  }
  targetStats[statsKey] += delta;
}

function normalizeMainStatEntry(slotKey, rawEntry, fallbackType) {
  const safeFallbackType = String(fallbackType || "").trim();
  let type = "";
  let value = NaN;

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
  const source = rawTotalSubStats && typeof rawTotalSubStats === "object" && !Array.isArray(rawTotalSubStats)
    ? rawTotalSubStats
    : {};
  const result = {};

  Object.keys(source).forEach((key) => {
    const value = Number(source[key]);
    if (!Number.isFinite(value) || value < 0) {
      return;
    }
    result[String(key)] = value;
  });

  return result;
}

export function normalizeActiveSetIds(rawIdList) {
  const result = [];
  const seen = {};

  (Array.isArray(rawIdList) ? rawIdList : []).forEach((rawId) => {
    const id = String(rawId || "").trim();
    if (!/^2\d{5}[01]$/.test(id) || seen[id]) {
      return;
    }
    seen[id] = true;
    result.push(id);
  });

  return result;
}

export function normalizeArtifactMainStats(rawMainStats) {
  const source = rawMainStats && typeof rawMainStats === "object" && !Array.isArray(rawMainStats)
    ? rawMainStats
    : {};

  return {
    flower: normalizeMainStatEntry("flower", source.flower, "FIGHT_PROP_HP"),
    plume: normalizeMainStatEntry("plume", source.plume, "FIGHT_PROP_ATTACK"),
    sands: normalizeMainStatEntry("sands", source.sands, ""),
    goblet: normalizeMainStatEntry("goblet", source.goblet, ""),
    circlet: normalizeMainStatEntry("circlet", source.circlet, "")
  };
}

function parseSetRecords(activeSetIds) {
  const countBySetId = {};

  normalizeActiveSetIds(activeSetIds).forEach((id) => {
    const setId = id.slice(1, 6);
    const piece = id.endsWith("1") ? 4 : 2;
    countBySetId[setId] = Math.max(countBySetId[setId] || 0, piece);
  });

  return Object.keys(countBySetId)
    .map((setId) => ({ setId, piece: countBySetId[setId] }))
    .sort((left, right) => right.piece - left.piece);
}

function buildDetailSetIdList(activeSetIds) {
  const setIds = new Array(DETAIL_SLOT_LIST.length).fill("");
  const records = parseSetRecords(activeSetIds);

  if (!records.length) {
    return setIds;
  }

  const fourPiece = records.find((item) => Number(item.piece) >= 4);
  if (fourPiece) {
    for (let index = 0; index < 4 && index < setIds.length; index += 1) {
      setIds[index] = fourPiece.setId;
    }
    return setIds;
  }

  let cursor = 0;
  records.forEach((item) => {
    const repeatCount = Number(item.piece) >= 2 ? 2 : 0;
    for (let index = 0; index < repeatCount && cursor < setIds.length; index += 1) {
      setIds[cursor] = item.setId;
      cursor += 1;
    }
  });

  return setIds;
}

function buildDetailTemplateList(baseArtifactData) {
  const rawDetails = Array.isArray(baseArtifactData && baseArtifactData.details)
    ? deepClone(baseArtifactData.details)
    : [];
  const detailByPos = {};

  rawDetails.forEach((detail) => {
    const pos = String(detail && detail.pos || "").trim();
    if (!pos || detailByPos[pos]) {
      return;
    }
    detailByPos[pos] = detail;
  });

  return DETAIL_SLOT_LIST.map((slot) => {
    const existing = detailByPos[slot.pos];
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
  const distributedMap = {};

  Object.keys(totalSubStats || {}).forEach((key) => {
    const totalValue = Number(totalSubStats[key]);
    if (!Number.isFinite(totalValue) || totalValue <= 0) {
      return;
    }

    const sourceValues = detailTemplateList.map((detail) => {
      const subStats = detail && detail.subStats && typeof detail.subStats === "object"
        ? detail.subStats
        : {};
      return Number(subStats[key]) || 0;
    });
    const sourceTotal = sourceValues.reduce((sum, value) => sum + value, 0);
    let consumed = 0;

    distributedMap[key] = detailTemplateList.map((_, index) => {
      if (index === detailTemplateList.length - 1) {
        return totalValue - consumed;
      }

      let nextValue = 0;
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
  const detailTemplateList = buildDetailTemplateList(baseArtifactData);
  const detailSetIds = buildDetailSetIdList(activeSetIds);
  const distributedSubStats = buildDistributedSubStats(detailTemplateList, totalSubStats);

  return DETAIL_SLOT_LIST.map((slot, index) => {
    const template = detailTemplateList[index] || {};
    const subStats = {};

    Object.keys(distributedSubStats).forEach((key) => {
      const value = Number(distributedSubStats[key][index]);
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
      appendPropIdList: Array.isArray(template.appendPropIdList)
        ? template.appendPropIdList.slice()
        : []
    };
  });
}

export function buildSavedArtifactData(baseArtifactData, editorArtifactData) {
  const safeBaseArtifactData = baseArtifactData && typeof baseArtifactData === "object" && !Array.isArray(baseArtifactData)
    ? deepClone(baseArtifactData)
    : {};
  const safeEditorArtifactData = editorArtifactData && typeof editorArtifactData === "object" && !Array.isArray(editorArtifactData)
    ? editorArtifactData
    : {};

  const activeSetIds = normalizeActiveSetIds(
    safeEditorArtifactData.activeSetIds
    || safeEditorArtifactData.artifactSetIds
    || safeBaseArtifactData.activeSetIds
  );
  const mainStats = normalizeArtifactMainStats(
    safeEditorArtifactData.mainStats || safeBaseArtifactData.mainStats
  );
  const totalSubStats = normalizeTotalSubStats(
    safeEditorArtifactData.totalSubStats
    || safeBaseArtifactData.totalSubStats
    || safeBaseArtifactData.subStats
  );
  return {
    activeSetIds,
    mainStats,
    totalSubStats
  };
}

function buildArtifactPanelStatMap(artifactData) {
  const result = {};
  const normalizedArtifactData = artifactData && typeof artifactData === "object" && !Array.isArray(artifactData)
    ? artifactData
    : {};
  const mainStats = normalizeArtifactMainStats(normalizedArtifactData.mainStats);
  const totalSubStats = normalizeTotalSubStats(
    normalizedArtifactData.totalSubStats || normalizedArtifactData.subStats
  );

  DETAIL_SLOT_LIST.forEach((slot) => {
    const mainStatEntry = mainStats[slot.key];
    if (!mainStatEntry || !mainStatEntry.type) {
      return;
    }
    const statsKey = FIGHT_PROP_TO_STATS_KEY[String(mainStatEntry.type || "").trim()];
    const delta = normalizeArtifactMainStatPanelValue(mainStatEntry.type, mainStatEntry.value);
    if (!statsKey || !Number.isFinite(delta) || delta === 0) {
      return;
    }
    if (!Number.isFinite(Number(result[statsKey]))) {
      result[statsKey] = 0;
    }
    result[statsKey] += delta;
  });

  Object.keys(totalSubStats).forEach((key) => {
    const statsKey = FIGHT_PROP_TO_STATS_KEY[String(key || "").trim()];
    const delta = normalizeArtifactSubStatPanelValue(key, totalSubStats[key]);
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

export function getArtifactCritRatePercent(artifactData) {
  const panelStatMap = buildArtifactPanelStatMap(artifactData);
  const critRateRatio = Number(panelStatMap.CRITICAL);
  return Number.isFinite(critRateRatio) ? critRateRatio * 100 : 0;
}

export function applyArtifactPanelDeltaToBuild(build, previousArtifactData, nextArtifactData) {
  const safeBuild = build && typeof build === "object" && !Array.isArray(build)
    ? build
    : {};
  const stats = safeBuild.stats && typeof safeBuild.stats === "object" && !Array.isArray(safeBuild.stats)
    ? safeBuild.stats
    : {};
  const previousPanelStats = buildArtifactPanelStatMap(previousArtifactData);
  const nextPanelStats = buildArtifactPanelStatMap(nextArtifactData);
  const mergedKeys = {};

  Object.keys(previousPanelStats).forEach((key) => {
    mergedKeys[key] = true;
  });
  Object.keys(nextPanelStats).forEach((key) => {
    mergedKeys[key] = true;
  });

  Object.keys(mergedKeys).forEach((key) => {
    const previousValue = Number(previousPanelStats[key]) || 0;
    const nextValue = Number(nextPanelStats[key]) || 0;
    const delta = nextValue - previousValue;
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
