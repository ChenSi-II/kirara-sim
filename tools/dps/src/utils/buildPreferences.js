export const BUILD_PREFERENCES_STORAGE_KEY = 'BUILD_PREFERENCES_V1';
export const BUILD_PREFERENCES_UPDATED_EVENT = 'BUILD_PREFERENCES_UPDATED';

export const USAGE_MODE = Object.freeze({
  DAMAGE: 'damage',
  ARTIFACT: 'artifact'
});

export const BUILD_PRESET_MAP = Object.freeze({
  '0+0': { constellation: 0, talentLevel: 9, characterLevel: 90, weaponTier: 0, refinement: 5 },
  '0+1': { constellation: 0, talentLevel: 9, characterLevel: 90, weaponTier: 1, refinement: 1 },
  '2+0': { constellation: 2, talentLevel: 10, characterLevel: 90, weaponTier: 0, refinement: 5 },
  '2+1': { constellation: 2, talentLevel: 10, characterLevel: 90, weaponTier: 1, refinement: 1 },
  '6+1': { constellation: 6, talentLevel: 10, characterLevel: 100, weaponTier: 1, refinement: 1 },
  '6+5': { constellation: 6, talentLevel: 10, characterLevel: 100, weaponTier: 1, refinement: 5 }
});

export const ARTIFACT_SCORE_LIST = Object.freeze([180, 200, 220, 240, 260]);

const ARTIFACT_PRIMARY_HITS_BY_SCORE = Object.freeze({
  180: 18,
  200: 21,
  220: 24,
  240: 27,
  260: 30
});

const DEFAULT_PREFERENCES = Object.freeze({
  version: 1,
  usageMode: USAGE_MODE.DAMAGE,
  buildPreset: '0+0',
  artifactScore: 180
});

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

export function normalizeBuildPreferences(value) {
  const source = value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  const usageMode = source.usageMode === USAGE_MODE.ARTIFACT
    ? USAGE_MODE.ARTIFACT
    : USAGE_MODE.DAMAGE;
  const buildPreset = BUILD_PRESET_MAP[source.buildPreset] ? source.buildPreset : DEFAULT_PREFERENCES.buildPreset;
  const rawArtifactScore = Number(source.artifactScore);
  const artifactScore = ARTIFACT_SCORE_LIST.indexOf(rawArtifactScore) > -1
    ? rawArtifactScore
    : DEFAULT_PREFERENCES.artifactScore;

  return {
    version: DEFAULT_PREFERENCES.version,
    usageMode,
    buildPreset,
    artifactScore
  };
}

export function getDefaultBuildPreferences() {
  return clone(DEFAULT_PREFERENCES);
}

export function getBuildPreferences() {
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

export function saveBuildPreferences(value) {
  const normalized = normalizeBuildPreferences(value);
  if (typeof uni !== 'undefined' && typeof uni.setStorageSync === 'function') {
    uni.setStorageSync(BUILD_PREFERENCES_STORAGE_KEY, normalized);
    if (typeof uni.$emit === 'function') {
      uni.$emit(BUILD_PREFERENCES_UPDATED_EVENT, clone(normalized));
    }
  }
  return clone(normalized);
}

export function getBuildPresetDetails(buildPreset) {
  const normalizedKey = BUILD_PRESET_MAP[buildPreset] ? buildPreset : DEFAULT_PREFERENCES.buildPreset;
  return clone(BUILD_PRESET_MAP[normalizedKey]);
}

export function getDefaultSubStatHitCount(index, totalCount, artifactScore) {
  if (totalCount <= 0 || index < 0 || index >= totalCount) {
    return 0;
  }
  if (totalCount === 1) {
    return index === 0 ? 8 : 0;
  }
  if (totalCount === 2) {
    return index <= 1 ? 10 : 0;
  }

  const normalizedScore = ARTIFACT_SCORE_LIST.indexOf(Number(artifactScore)) > -1
    ? Number(artifactScore)
    : DEFAULT_PREFERENCES.artifactScore;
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
