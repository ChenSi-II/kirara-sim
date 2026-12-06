// Generated from src/utils/buildPreferences.js; see scripts/compile-rules.cjs.
"use strict";

Object.defineProperty(exports, "__esModule", {
  value: true
});
exports.USAGE_MODE = exports.BUILD_PRESET_MAP = exports.BUILD_PREFERENCES_UPDATED_EVENT = exports.BUILD_PREFERENCES_STORAGE_KEY = exports.ARTIFACT_SCORE_LIST = void 0;
exports.getBuildPreferences = getBuildPreferences;
exports.getBuildPresetDetails = getBuildPresetDetails;
exports.getDefaultBuildPreferences = getDefaultBuildPreferences;
exports.getDefaultSubStatHitCount = getDefaultSubStatHitCount;
exports.normalizeBuildPreferences = normalizeBuildPreferences;
exports.saveBuildPreferences = saveBuildPreferences;
var BUILD_PREFERENCES_STORAGE_KEY = exports.BUILD_PREFERENCES_STORAGE_KEY = 'BUILD_PREFERENCES_V1';
var BUILD_PREFERENCES_UPDATED_EVENT = exports.BUILD_PREFERENCES_UPDATED_EVENT = 'BUILD_PREFERENCES_UPDATED';
var USAGE_MODE = exports.USAGE_MODE = Object.freeze({
  DAMAGE: 'damage',
  ARTIFACT: 'artifact'
});
var BUILD_PRESET_MAP = exports.BUILD_PRESET_MAP = Object.freeze({
  '0+0': {
    constellation: 0,
    talentLevel: 9,
    characterLevel: 90,
    weaponTier: 0,
    refinement: 5
  },
  '0+1': {
    constellation: 0,
    talentLevel: 9,
    characterLevel: 90,
    weaponTier: 1,
    refinement: 1
  },
  '2+0': {
    constellation: 2,
    talentLevel: 10,
    characterLevel: 90,
    weaponTier: 0,
    refinement: 5
  },
  '2+1': {
    constellation: 2,
    talentLevel: 10,
    characterLevel: 90,
    weaponTier: 1,
    refinement: 1
  },
  '6+1': {
    constellation: 6,
    talentLevel: 10,
    characterLevel: 100,
    weaponTier: 1,
    refinement: 1
  },
  '6+5': {
    constellation: 6,
    talentLevel: 10,
    characterLevel: 100,
    weaponTier: 1,
    refinement: 5
  }
});
var ARTIFACT_SCORE_LIST = exports.ARTIFACT_SCORE_LIST = Object.freeze([180, 200, 220, 240, 260]);
var ARTIFACT_PRIMARY_HITS_BY_SCORE = Object.freeze({
  180: 18,
  200: 21,
  220: 24,
  240: 27,
  260: 30
});
var DEFAULT_PREFERENCES = Object.freeze({
  version: 1,
  usageMode: USAGE_MODE.DAMAGE,
  buildPreset: '0+0',
  artifactScore: 180
});
function clone(value) {
  return JSON.parse(JSON.stringify(value));
}
function normalizeBuildPreferences(value) {
  var source = value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  var usageMode = source.usageMode === USAGE_MODE.ARTIFACT ? USAGE_MODE.ARTIFACT : USAGE_MODE.DAMAGE;
  var buildPreset = BUILD_PRESET_MAP[source.buildPreset] ? source.buildPreset : DEFAULT_PREFERENCES.buildPreset;
  var rawArtifactScore = Number(source.artifactScore);
  var artifactScore = ARTIFACT_SCORE_LIST.indexOf(rawArtifactScore) > -1 ? rawArtifactScore : DEFAULT_PREFERENCES.artifactScore;
  return {
    version: DEFAULT_PREFERENCES.version,
    usageMode,
    buildPreset,
    artifactScore
  };
}
function getDefaultBuildPreferences() {
  return clone(DEFAULT_PREFERENCES);
}
function getBuildPreferences() {
  if (typeof uni === 'undefined' || typeof uni.getStorageSync !== 'function') {
    return getDefaultBuildPreferences();
  }
  try {
    return normalizeBuildPreferences(uni.getStorageSync(BUILD_PREFERENCES_STORAGE_KEY));
  } catch (error) {
    console.warn('[buildPreferences] 读取使用偏好失败:', error);
    return getDefaultBuildPreferences();
  }
}
function saveBuildPreferences(value) {
  var normalized = normalizeBuildPreferences(value);
  if (typeof uni !== 'undefined' && typeof uni.setStorageSync === 'function') {
    uni.setStorageSync(BUILD_PREFERENCES_STORAGE_KEY, normalized);
    if (typeof uni.$emit === 'function') {
      uni.$emit(BUILD_PREFERENCES_UPDATED_EVENT, clone(normalized));
    }
  }
  return clone(normalized);
}
function getBuildPresetDetails(buildPreset) {
  var normalizedKey = BUILD_PRESET_MAP[buildPreset] ? buildPreset : DEFAULT_PREFERENCES.buildPreset;
  return clone(BUILD_PRESET_MAP[normalizedKey]);
}
function getDefaultSubStatHitCount(index, totalCount, artifactScore) {
  if (totalCount <= 0 || index < 0 || index >= totalCount) {
    return 0;
  }
  if (totalCount === 1) {
    return index === 0 ? 8 : 0;
  }
  if (totalCount === 2) {
    return index <= 1 ? 10 : 0;
  }
  var normalizedScore = ARTIFACT_SCORE_LIST.indexOf(Number(artifactScore)) > -1 ? Number(artifactScore) : DEFAULT_PREFERENCES.artifactScore;
  if (index <= 1) {
    return ARTIFACT_PRIMARY_HITS_BY_SCORE[normalizedScore] / 2;
  }
  if (index === 2) {
    return 6;
  }
  if (totalCount === 4) {
    return index === 3 ? 4 : 0;
  }
  if (totalCount === 5) {
    return index === 3 || index === 4 ? 3 : 0;
  }
  return 0;
}
