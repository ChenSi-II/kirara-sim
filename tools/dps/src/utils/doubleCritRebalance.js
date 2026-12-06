import { StorageManager } from './storage.js';
import {
  applyArtifactPanelDeltaToBuild,
  buildSavedArtifactData
} from './artifactEditor.js';
import { projectAggregateBuild } from './buildFormat.js';

export const DOUBLE_CRIT_GAP_EFFECT_ID = 'double_crit_gap_to_best';

const CRIT_RATE_STEP_VALUE = 0.389;
const CRIT_DAMAGE_STEP_VALUE = 0.777;
const REBALANCE_EPSILON = 0.000001;

function toNumber(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function roundToDigits(value, digits = 6) {
  const factor = Math.pow(10, digits);
  return Math.round(toNumber(value) * factor) / factor;
}

export function extractDoubleCritRebalanceRow(rows) {
  const list = Array.isArray(rows) ? rows : [];
  return list.find((item) => {
    return item
      && typeof item === 'object'
      && String(item.effectId || '') === DOUBLE_CRIT_GAP_EFFECT_ID
      && item.rebalanceMeta
      && typeof item.rebalanceMeta === 'object';
  }) || null;
}

export function hasDoubleCritRebalanceShift(rebalanceMeta) {
  const meta = rebalanceMeta && typeof rebalanceMeta === 'object' ? rebalanceMeta : {};
  const rateShift = toNumber(meta.critRateStepShift);
  const critDamageShift = toNumber(meta.critDamageStepShift);
  return Math.abs(rateShift) > REBALANCE_EPSILON || Math.abs(critDamageShift) > REBALANCE_EPSILON;
}

function replaceObjectContent(target, source) {
  Object.keys(target).forEach((key) => {
    delete target[key];
  });
  Object.keys(source).forEach((key) => {
    target[key] = source[key];
  });
  return target;
}

export function getDoubleCritBudget(build) {
  const aggregateBuild = projectAggregateBuild(build || {}, {
    source: build && build.__buildSource
  });
  const artifactData = aggregateBuild.artifactData || {};
  const totalSubStats = artifactData.totalSubStats || {};
  const critRateRaw = toNumber(totalSubStats.FIGHT_PROP_CRITICAL || totalSubStats.CRITICAL);
  const critDamageRaw = toNumber(totalSubStats.FIGHT_PROP_CRITICAL_HURT || totalSubStats.CRITICAL_HURT);
  const critRateSteps = critRateRaw / CRIT_RATE_STEP_VALUE;
  const critDamageSteps = critDamageRaw / CRIT_DAMAGE_STEP_VALUE;
  return {
    critRateRaw,
    critDamageRaw,
    critRateSteps,
    critDamageSteps,
    totalSteps: critRateSteps + critDamageSteps
  };
}

export function applyDoubleCritRebalanceToBuild(build, rebalanceMeta) {
  const targetBuild = build && typeof build === 'object' ? build : null;
  if (!targetBuild) {
    return {
      ok: false,
      reason: 'missing_build'
    };
  }

  const normalizedBuild = projectAggregateBuild(targetBuild, {
    source: targetBuild.__buildSource
  });
  replaceObjectContent(targetBuild, normalizedBuild);

  const meta = rebalanceMeta && typeof rebalanceMeta === 'object' ? rebalanceMeta : {};
  const bestCritRateSteps = Number(meta.bestCritRateSteps);
  const bestCritDamageSteps = Number(meta.bestCritDamageSteps);
  if (!Number.isFinite(bestCritRateSteps) || !Number.isFinite(bestCritDamageSteps)) {
    return {
      ok: false,
      reason: 'invalid_rebalance_meta'
    };
  }

  const previousArtifactData = targetBuild.artifactData && typeof targetBuild.artifactData === 'object'
    ? targetBuild.artifactData
    : {};
  const baseTotalSubStats = previousArtifactData.totalSubStats && typeof previousArtifactData.totalSubStats === 'object'
    ? previousArtifactData.totalSubStats
    : {};
  const nextTotalSubStats = {
    ...baseTotalSubStats,
    FIGHT_PROP_CRITICAL: Math.max(0, roundToDigits(bestCritRateSteps * CRIT_RATE_STEP_VALUE)),
    FIGHT_PROP_CRITICAL_HURT: Math.max(0, roundToDigits(bestCritDamageSteps * CRIT_DAMAGE_STEP_VALUE))
  };

  const editorArtifactData = {
    activeSetIds: Array.isArray(previousArtifactData.activeSetIds)
      ? previousArtifactData.activeSetIds.slice()
      : (
        Array.isArray(previousArtifactData.artifactSetIds)
          ? previousArtifactData.artifactSetIds.slice()
          : []
      ),
    mainStats: previousArtifactData.mainStats && typeof previousArtifactData.mainStats === 'object'
      ? { ...previousArtifactData.mainStats }
      : {},
    totalSubStats: nextTotalSubStats
  };

  targetBuild.artifactData = buildSavedArtifactData(previousArtifactData, editorArtifactData);
  applyArtifactPanelDeltaToBuild(
    targetBuild,
    previousArtifactData,
    targetBuild.artifactData
  );

  return {
    ok: true,
    build: targetBuild,
    totalSubStats: nextTotalSubStats
  };
}

function getExpectedScore(value) {
  if (Number.isFinite(Number(value))) return Number(value);
  if (!value || typeof value !== 'object') return NaN;
  const candidateList = [
    value.expectedTotal,
    value.totalExpectedDamage,
    value.score
  ];
  const matched = candidateList.find((item) => Number.isFinite(Number(item)));
  return matched === undefined ? NaN : Number(matched);
}

function buildIncreasePercentInfo(bestScore, baselineScore) {
  const best = Number(bestScore);
  const baseline = Number(baselineScore);
  if (!Number.isFinite(best) || !Number.isFinite(baseline) || baseline <= 0) {
    return { value: null, text: 'N/A' };
  }
  const value = (best / baseline - 1) * 100;
  const rounded = roundToDigits(value, 2);
  return {
    value: rounded,
    text: `${rounded >= 0 ? '+' : ''}${rounded}%`
  };
}

function clampCritRate(value) {
  return Math.min(Math.max(toNumber(value), 0), 1);
}

function buildCritZone(critRate, critDamage) {
  return 1 + clampCritRate(critRate) * Math.max(toNumber(critDamage), 0);
}

function getDamageContribution(item) {
  const safeItem = item && typeof item === 'object' ? item : {};
  const totalExpectedDamage = Number(safeItem.totalExpectedDamage);
  if (Number.isFinite(totalExpectedDamage) && totalExpectedDamage > 0) {
    return totalExpectedDamage;
  }
  const expectedDamage = Number(safeItem.expectedDamage);
  if (!Number.isFinite(expectedDamage)) return NaN;
  const rawCount = Number(safeItem.skillCount);
  const skillCount = Number.isFinite(rawCount) && rawCount > 0 ? rawCount : 1;
  return expectedDamage * skillCount;
}

function analyzeDoubleCritDamageList(damageList) {
  const rowList = [];
  const profileList = [];
  let reliable = true;
  let positiveContributionCount = 0;

  (Array.isArray(damageList) ? damageList : []).forEach((item) => {
    const contribution = getDamageContribution(item);
    if (!Number.isFinite(contribution) || contribution <= 0) return;
    positiveContributionCount += 1;
    const breakdown = item && item.damageBreakdown && typeof item.damageBreakdown === 'object'
      ? item.damageBreakdown
      : null;
    const zones = breakdown && breakdown.zones && typeof breakdown.zones === 'object'
      ? breakdown.zones
      : null;
    const crit = zones && zones.crit && typeof zones.crit === 'object' ? zones.crit : null;

    if (zones && zones.useReactionCritZone === true) {
      rowList.push({ contribution, affectedByCrit: false });
      return;
    }
    if (!crit) {
      const category = String(item && item.skillCategory || '').trim().toUpperCase();
      if (category && category !== 'DMG') {
        rowList.push({ contribution, affectedByCrit: false });
      } else {
        reliable = false;
      }
      return;
    }

    const critRate = Number(crit.critRate);
    const critDamage = Number(crit.critDamage);
    if (!Number.isFinite(critRate) || !Number.isFinite(critDamage)) {
      reliable = false;
      return;
    }
    const baselineCritZone = buildCritZone(critRate, critDamage);
    if (!Number.isFinite(baselineCritZone) || baselineCritZone <= 0) {
      reliable = false;
      return;
    }
    const profile = { critRate, critDamage };
    profileList.push(profile);
    rowList.push({
      contribution,
      affectedByCrit: true,
      baselineCritZone,
      ...profile
    });
  });

  return {
    rowList,
    profileList,
    reliable: reliable && (rowList.length > 0 || positiveContributionCount === 0)
  };
}

function hasCritRelatedConversion(effectList) {
  return (Array.isArray(effectList) ? effectList : []).some((effect) => {
    if (!effect || typeof effect !== 'object') return false;
    const type = String(effect.type || '').trim().toUpperCase();
    const timing = String(effect.timing || '').trim().toUpperCase();
    if (type !== 'CONVERT' && timing !== 'CONVERT') return false;
    const statTag = String(effect.statTag || '').trim().toLowerCase();
    const config = effect.value && effect.value.convertConfig && typeof effect.value.convertConfig === 'object'
      ? effect.value.convertConfig
      : (effect.convertConfig && typeof effect.convertConfig === 'object' ? effect.convertConfig : {});
    const source = String(config.source || '').trim().toLowerCase();
    return statTag.indexOf('crit') >= 0 || source.indexOf('crit') >= 0;
  });
}

export function shouldUseFullDoubleCritSearch(damageList, effectList = []) {
  if (hasCritRelatedConversion(effectList)) return true;
  return analyzeDoubleCritDamageList(damageList).reliable !== true;
}

function getFeasibleShiftRange(budget, stepUnit) {
  return {
    min: Math.ceil((-budget.critRateSteps - REBALANCE_EPSILON) / stepUnit) * stepUnit,
    max: Math.floor((budget.critDamageSteps + REBALANCE_EPSILON) / stepUnit) * stepUnit
  };
}

function scoreDoubleCritAnalysis(analysis, shiftSteps = 0) {
  if (!analysis.reliable) {
    return {
      ok: false,
      score: NaN,
      profileCount: analysis.profileList.length
    };
  }
  const shift = toNumber(shiftSteps);
  const critRateDelta = shift * CRIT_RATE_STEP_VALUE / 100;
  const critDamageDelta = -shift * CRIT_DAMAGE_STEP_VALUE / 100;
  const score = analysis.rowList.reduce((sum, row) => {
    if (!row.affectedByCrit) return sum + row.contribution;
    const nextCritZone = buildCritZone(
      row.critRate + critRateDelta,
      row.critDamage + critDamageDelta
    );
    return sum + row.contribution * nextCritZone / row.baselineCritZone;
  }, 0);
  return {
    ok: Number.isFinite(score),
    score,
    profileCount: analysis.profileList.length
  };
}

export function scoreDoubleCritDamageList(damageList, shiftSteps = 0) {
  return scoreDoubleCritAnalysis(analyzeDoubleCritDamageList(damageList), shiftSteps);
}

function findLightweightShift(budget, analysis, stepUnit) {
  const range = getFeasibleShiftRange(budget, stepUnit);
  let bestShift = 0;
  let bestScore = scoreDoubleCritAnalysis(analysis, 0).score;
  for (let shift = range.min; shift <= range.max + REBALANCE_EPSILON; shift += stepUnit) {
    const score = scoreDoubleCritAnalysis(analysis, shift).score;
    if (
      score > bestScore + REBALANCE_EPSILON
      || (Math.abs(score - bestScore) <= REBALANCE_EPSILON && Math.abs(shift) < Math.abs(bestShift))
    ) {
      bestShift = shift;
      bestScore = score;
    }
  }
  return { bestShift, bestScore };
}

export function buildDoubleCritRebalanceMeta({
  build,
  budget,
  bestShiftSteps = 0,
  baselineScore,
  bestScore,
  currentPanelCritRate,
  currentPanelCritDamage,
  searchMode = 'lightweight',
  evaluatedCount = 0,
  stepUnit = 1
} = {}) {
  const safeBuild = build && typeof build === 'object' ? build : {};
  const safeBudget = budget || getDoubleCritBudget(safeBuild);
  const shift = toNumber(bestShiftSteps);
  const panelCritRate = Number.isFinite(Number(currentPanelCritRate))
    ? Number(currentPanelCritRate)
    : toNumber(safeBuild.stats && safeBuild.stats.CRITICAL);
  const panelCritDamage = Number.isFinite(Number(currentPanelCritDamage))
    ? Number(currentPanelCritDamage)
    : toNumber(safeBuild.stats && safeBuild.stats.CRITICAL_HURT);
  const baseline = getExpectedScore(baselineScore);
  const best = getExpectedScore(bestScore);
  return {
    stepUnit,
    searchMode,
    evaluatedCount,
    totalDoubleCritSteps: roundToDigits(safeBudget.totalSteps, 2),
    currentCritRateSteps: roundToDigits(safeBudget.critRateSteps, 2),
    currentCritDamageSteps: roundToDigits(safeBudget.critDamageSteps, 2),
    bestCritRateSteps: roundToDigits(safeBudget.critRateSteps + shift, 6),
    bestCritDamageSteps: roundToDigits(safeBudget.critDamageSteps - shift, 6),
    critRateStepShift: roundToDigits(shift, 6),
    critDamageStepShift: roundToDigits(-shift, 6),
    currentPanelCritRatePercent: roundToDigits(panelCritRate * 100, 2),
    currentPanelCritDamagePercent: roundToDigits(panelCritDamage * 100, 2),
    bestPanelCritRatePercent: roundToDigits(panelCritRate * 100 + shift * CRIT_RATE_STEP_VALUE, 2),
    bestPanelCritDamagePercent: roundToDigits(panelCritDamage * 100 - shift * CRIT_DAMAGE_STEP_VALUE, 2),
    expectedDeltaToBest: Number.isFinite(best) && Number.isFinite(baseline) ? best - baseline : 0,
    expectedIncreasePercentToBest: buildIncreasePercentInfo(best, baseline)
  };
}

export async function optimizeDoubleCritBuild({
  build,
  baselineScore,
  baselineDamageList = [],
  effectList = [],
  evaluateBuild,
  forceFullSearch = false,
  verifyBestShift = true,
  stepUnit = 1
} = {}) {
  const baseBuild = projectAggregateBuild(build || {}, {
    source: build && build.__buildSource
  });
  const budget = getDoubleCritBudget(baseBuild);
  if (!Number.isFinite(budget.totalSteps) || budget.totalSteps <= 0) {
    return { ok: false, reason: 'missing_double_crit_budget', build: baseBuild };
  }
  const analysis = analyzeDoubleCritDamageList(baselineDamageList);
  const profiles = analysis.profileList;
  const useFullSearch = forceFullSearch || shouldUseFullDoubleCritSearch(baselineDamageList, effectList);
  if ((useFullSearch || verifyBestShift !== false) && typeof evaluateBuild !== 'function') {
    return { ok: false, reason: 'missing_evaluator', build: baseBuild };
  }
  const range = getFeasibleShiftRange(budget, stepUnit);
  const baseline = getExpectedScore(baselineScore);
  let bestShift = 0;
  let bestScore = baseline;
  let bestEvaluation = baselineScore;
  let evaluatedCount = 0;

  const evaluateShift = async (shift) => {
    if (Math.abs(shift) <= REBALANCE_EPSILON) return baselineScore;
    const candidateBuild = projectAggregateBuild(baseBuild, { source: baseBuild.__buildSource });
    const candidateMeta = buildDoubleCritRebalanceMeta({
      build: baseBuild,
      budget,
      bestShiftSteps: shift,
      baselineScore,
      bestScore: baselineScore,
      stepUnit
    });
    const applyResult = applyDoubleCritRebalanceToBuild(candidateBuild, candidateMeta);
    if (!applyResult || applyResult.ok !== true) return null;
    evaluatedCount += 1;
    return evaluateBuild(candidateBuild, shift);
  };

  const updateBest = (shift, evaluation) => {
    const score = getExpectedScore(evaluation);
    if (!Number.isFinite(score)) return;
    if (
      !Number.isFinite(bestScore)
      || score > bestScore + REBALANCE_EPSILON
      || (Math.abs(score - bestScore) <= REBALANCE_EPSILON && Math.abs(shift) < Math.abs(bestShift))
    ) {
      bestShift = shift;
      bestScore = score;
      bestEvaluation = evaluation;
    }
  };

  if (useFullSearch) {
    for (let shift = range.min; shift <= range.max + REBALANCE_EPSILON; shift += stepUnit) {
      if (Math.abs(shift) <= REBALANCE_EPSILON) continue;
      updateBest(shift, await evaluateShift(shift));
    }
  } else {
    const lightweightResult = findLightweightShift(budget, analysis, stepUnit);
    const lightweightShift = lightweightResult.bestShift;
    if (Math.abs(lightweightShift) > REBALANCE_EPSILON) {
      if (verifyBestShift === false) {
        updateBest(lightweightShift, { expectedTotal: lightweightResult.bestScore });
      } else {
        updateBest(lightweightShift, await evaluateShift(lightweightShift));
      }
    }
  }

  const firstProfile = profiles[0] || {};
  const meta = buildDoubleCritRebalanceMeta({
    build: baseBuild,
    budget,
    bestShiftSteps: bestShift,
    baselineScore,
    bestScore: bestEvaluation,
    currentPanelCritRate: firstProfile.critRate,
    currentPanelCritDamage: firstProfile.critDamage,
    searchMode: useFullSearch ? 'full' : 'lightweight',
    evaluatedCount,
    stepUnit
  });
  const optimizedBuild = projectAggregateBuild(baseBuild, { source: baseBuild.__buildSource });
  const applyResult = applyDoubleCritRebalanceToBuild(optimizedBuild, meta);
  return {
    ok: !!(applyResult && applyResult.ok),
    changed: hasDoubleCritRebalanceShift(meta),
    build: optimizedBuild,
    rebalanceMeta: meta,
    bestEvaluation
  };
}

export function applyDoubleCritRebalanceToActiveBuild(avatarId, rebalanceMeta, defaultBuildName = '自定义方案') {
  const safeAvatarId = String(avatarId || '').trim();
  if (!safeAvatarId) {
    return {
      ok: false,
      reason: 'missing_avatar_id'
    };
  }

  const activeBuild = StorageManager.getActiveBuildContent(safeAvatarId);
  if (!activeBuild || typeof activeBuild !== 'object') {
    return {
      ok: false,
      reason: 'missing_active_build'
    };
  }

  const applyResult = applyDoubleCritRebalanceToBuild(activeBuild, rebalanceMeta);
  if (!applyResult || applyResult.ok !== true) {
    return applyResult || {
      ok: false,
      reason: 'apply_failed'
    };
  }

  const result = StorageManager.updateActiveBuild(
    safeAvatarId,
    activeBuild,
    defaultBuildName
  );

  if (!result) {
    return {
      ok: false,
      reason: 'save_failed'
    };
  }

  uni.$emit('ARTIFACT_BUILD_UPDATED', { avatarId: safeAvatarId });
  uni.$emit('ENKA_DATA_UPDATED');

  return {
    ok: true,
    result,
    avatarId: safeAvatarId,
    totalSubStats: applyResult.totalSubStats
  };
}
