// Generated from src/utils/doubleCritRebalance.js; see scripts/compile-rules.cjs.
"use strict";

Object.defineProperty(exports, "__esModule", {
  value: true
});
exports.DOUBLE_CRIT_GAP_EFFECT_ID = void 0;
exports.applyDoubleCritRebalanceToActiveBuild = applyDoubleCritRebalanceToActiveBuild;
exports.applyDoubleCritRebalanceToBuild = applyDoubleCritRebalanceToBuild;
exports.buildDoubleCritRebalanceMeta = buildDoubleCritRebalanceMeta;
exports.extractDoubleCritRebalanceRow = extractDoubleCritRebalanceRow;
exports.getDoubleCritBudget = getDoubleCritBudget;
exports.hasDoubleCritRebalanceShift = hasDoubleCritRebalanceShift;
exports.optimizeDoubleCritBuild = optimizeDoubleCritBuild;
exports.scoreDoubleCritDamageList = scoreDoubleCritDamageList;
exports.shouldUseFullDoubleCritSearch = shouldUseFullDoubleCritSearch;
var _storage = require("./storage.js");
var _artifactEditor = require("./artifactEditor.js");
var _buildFormat = require("./buildFormat.js");
var DOUBLE_CRIT_GAP_EFFECT_ID = exports.DOUBLE_CRIT_GAP_EFFECT_ID = 'double_crit_gap_to_best';
var CRIT_RATE_STEP_VALUE = 0.389;
var CRIT_DAMAGE_STEP_VALUE = 0.777;
var REBALANCE_EPSILON = 0.000001;
function toNumber(value) {
  var parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}
function roundToDigits(value, digits = 6) {
  var factor = Math.pow(10, digits);
  return Math.round(toNumber(value) * factor) / factor;
}
function extractDoubleCritRebalanceRow(rows) {
  var list = Array.isArray(rows) ? rows : [];
  return list.find(item => {
    return item && typeof item === 'object' && String(item.effectId || '') === DOUBLE_CRIT_GAP_EFFECT_ID && item.rebalanceMeta && typeof item.rebalanceMeta === 'object';
  }) || null;
}
function hasDoubleCritRebalanceShift(rebalanceMeta) {
  var meta = rebalanceMeta && typeof rebalanceMeta === 'object' ? rebalanceMeta : {};
  var rateShift = toNumber(meta.critRateStepShift);
  var critDamageShift = toNumber(meta.critDamageStepShift);
  return Math.abs(rateShift) > REBALANCE_EPSILON || Math.abs(critDamageShift) > REBALANCE_EPSILON;
}
function replaceObjectContent(target, source) {
  Object.keys(target).forEach(key => {
    delete target[key];
  });
  Object.keys(source).forEach(key => {
    target[key] = source[key];
  });
  return target;
}
function getDoubleCritBudget(build) {
  var aggregateBuild = (0, _buildFormat.projectAggregateBuild)(build || {}, {
    source: build && build.__buildSource
  });
  var artifactData = aggregateBuild.artifactData || {};
  var totalSubStats = artifactData.totalSubStats || {};
  var critRateRaw = toNumber(totalSubStats.FIGHT_PROP_CRITICAL || totalSubStats.CRITICAL);
  var critDamageRaw = toNumber(totalSubStats.FIGHT_PROP_CRITICAL_HURT || totalSubStats.CRITICAL_HURT);
  var critRateSteps = critRateRaw / CRIT_RATE_STEP_VALUE;
  var critDamageSteps = critDamageRaw / CRIT_DAMAGE_STEP_VALUE;
  return {
    critRateRaw,
    critDamageRaw,
    critRateSteps,
    critDamageSteps,
    totalSteps: critRateSteps + critDamageSteps
  };
}
function applyDoubleCritRebalanceToBuild(build, rebalanceMeta) {
  var targetBuild = build && typeof build === 'object' ? build : null;
  if (!targetBuild) {
    return {
      ok: false,
      reason: 'missing_build'
    };
  }
  var normalizedBuild = (0, _buildFormat.projectAggregateBuild)(targetBuild, {
    source: targetBuild.__buildSource
  });
  replaceObjectContent(targetBuild, normalizedBuild);
  var meta = rebalanceMeta && typeof rebalanceMeta === 'object' ? rebalanceMeta : {};
  var bestCritRateSteps = Number(meta.bestCritRateSteps);
  var bestCritDamageSteps = Number(meta.bestCritDamageSteps);
  if (!Number.isFinite(bestCritRateSteps) || !Number.isFinite(bestCritDamageSteps)) {
    return {
      ok: false,
      reason: 'invalid_rebalance_meta'
    };
  }
  var previousArtifactData = targetBuild.artifactData && typeof targetBuild.artifactData === 'object' ? targetBuild.artifactData : {};
  var baseTotalSubStats = previousArtifactData.totalSubStats && typeof previousArtifactData.totalSubStats === 'object' ? previousArtifactData.totalSubStats : {};
  var nextTotalSubStats = {
    ...baseTotalSubStats,
    FIGHT_PROP_CRITICAL: Math.max(0, roundToDigits(bestCritRateSteps * CRIT_RATE_STEP_VALUE)),
    FIGHT_PROP_CRITICAL_HURT: Math.max(0, roundToDigits(bestCritDamageSteps * CRIT_DAMAGE_STEP_VALUE))
  };
  var editorArtifactData = {
    activeSetIds: Array.isArray(previousArtifactData.activeSetIds) ? previousArtifactData.activeSetIds.slice() : Array.isArray(previousArtifactData.artifactSetIds) ? previousArtifactData.artifactSetIds.slice() : [],
    mainStats: previousArtifactData.mainStats && typeof previousArtifactData.mainStats === 'object' ? {
      ...previousArtifactData.mainStats
    } : {},
    totalSubStats: nextTotalSubStats
  };
  targetBuild.artifactData = (0, _artifactEditor.buildSavedArtifactData)(previousArtifactData, editorArtifactData);
  (0, _artifactEditor.applyArtifactPanelDeltaToBuild)(targetBuild, previousArtifactData, targetBuild.artifactData);
  return {
    ok: true,
    build: targetBuild,
    totalSubStats: nextTotalSubStats
  };
}
function getExpectedScore(value) {
  if (Number.isFinite(Number(value))) return Number(value);
  if (!value || typeof value !== 'object') return NaN;
  var candidateList = [value.expectedTotal, value.totalExpectedDamage, value.score];
  var matched = candidateList.find(item => Number.isFinite(Number(item)));
  return matched === undefined ? NaN : Number(matched);
}
function buildIncreasePercentInfo(bestScore, baselineScore) {
  var best = Number(bestScore);
  var baseline = Number(baselineScore);
  if (!Number.isFinite(best) || !Number.isFinite(baseline) || baseline <= 0) {
    return {
      value: null,
      text: 'N/A'
    };
  }
  var value = (best / baseline - 1) * 100;
  var rounded = roundToDigits(value, 2);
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
  var safeItem = item && typeof item === 'object' ? item : {};
  var totalExpectedDamage = Number(safeItem.totalExpectedDamage);
  if (Number.isFinite(totalExpectedDamage) && totalExpectedDamage > 0) {
    return totalExpectedDamage;
  }
  var expectedDamage = Number(safeItem.expectedDamage);
  if (!Number.isFinite(expectedDamage)) return NaN;
  var rawCount = Number(safeItem.skillCount);
  var skillCount = Number.isFinite(rawCount) && rawCount > 0 ? rawCount : 1;
  return expectedDamage * skillCount;
}
function analyzeDoubleCritDamageList(damageList) {
  var rowList = [];
  var profileList = [];
  var reliable = true;
  var positiveContributionCount = 0;
  (Array.isArray(damageList) ? damageList : []).forEach(item => {
    var contribution = getDamageContribution(item);
    if (!Number.isFinite(contribution) || contribution <= 0) return;
    positiveContributionCount += 1;
    var breakdown = item && item.damageBreakdown && typeof item.damageBreakdown === 'object' ? item.damageBreakdown : null;
    var zones = breakdown && breakdown.zones && typeof breakdown.zones === 'object' ? breakdown.zones : null;
    var crit = zones && zones.crit && typeof zones.crit === 'object' ? zones.crit : null;
    if (zones && zones.useReactionCritZone === true) {
      rowList.push({
        contribution,
        affectedByCrit: false
      });
      return;
    }
    if (!crit) {
      var category = String(item && item.skillCategory || '').trim().toUpperCase();
      if (category && category !== 'DMG') {
        rowList.push({
          contribution,
          affectedByCrit: false
        });
      } else {
        reliable = false;
      }
      return;
    }
    var critRate = Number(crit.critRate);
    var critDamage = Number(crit.critDamage);
    if (!Number.isFinite(critRate) || !Number.isFinite(critDamage)) {
      reliable = false;
      return;
    }
    var baselineCritZone = buildCritZone(critRate, critDamage);
    if (!Number.isFinite(baselineCritZone) || baselineCritZone <= 0) {
      reliable = false;
      return;
    }
    var profile = {
      critRate,
      critDamage
    };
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
  return (Array.isArray(effectList) ? effectList : []).some(effect => {
    if (!effect || typeof effect !== 'object') return false;
    var type = String(effect.type || '').trim().toUpperCase();
    var timing = String(effect.timing || '').trim().toUpperCase();
    if (type !== 'CONVERT' && timing !== 'CONVERT') return false;
    var statTag = String(effect.statTag || '').trim().toLowerCase();
    var config = effect.value && effect.value.convertConfig && typeof effect.value.convertConfig === 'object' ? effect.value.convertConfig : effect.convertConfig && typeof effect.convertConfig === 'object' ? effect.convertConfig : {};
    var source = String(config.source || '').trim().toLowerCase();
    return statTag.indexOf('crit') >= 0 || source.indexOf('crit') >= 0;
  });
}
function shouldUseFullDoubleCritSearch(damageList, effectList = []) {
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
  var shift = toNumber(shiftSteps);
  var critRateDelta = shift * CRIT_RATE_STEP_VALUE / 100;
  var critDamageDelta = -shift * CRIT_DAMAGE_STEP_VALUE / 100;
  var score = analysis.rowList.reduce((sum, row) => {
    if (!row.affectedByCrit) return sum + row.contribution;
    var nextCritZone = buildCritZone(row.critRate + critRateDelta, row.critDamage + critDamageDelta);
    return sum + row.contribution * nextCritZone / row.baselineCritZone;
  }, 0);
  return {
    ok: Number.isFinite(score),
    score,
    profileCount: analysis.profileList.length
  };
}
function scoreDoubleCritDamageList(damageList, shiftSteps = 0) {
  return scoreDoubleCritAnalysis(analyzeDoubleCritDamageList(damageList), shiftSteps);
}
function findLightweightShift(budget, analysis, stepUnit) {
  var range = getFeasibleShiftRange(budget, stepUnit);
  var bestShift = 0;
  var bestScore = scoreDoubleCritAnalysis(analysis, 0).score;
  for (var shift = range.min; shift <= range.max + REBALANCE_EPSILON; shift += stepUnit) {
    var score = scoreDoubleCritAnalysis(analysis, shift).score;
    if (score > bestScore + REBALANCE_EPSILON || Math.abs(score - bestScore) <= REBALANCE_EPSILON && Math.abs(shift) < Math.abs(bestShift)) {
      bestShift = shift;
      bestScore = score;
    }
  }
  return {
    bestShift,
    bestScore
  };
}
function buildDoubleCritRebalanceMeta({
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
  var safeBuild = build && typeof build === 'object' ? build : {};
  var safeBudget = budget || getDoubleCritBudget(safeBuild);
  var shift = toNumber(bestShiftSteps);
  var panelCritRate = Number.isFinite(Number(currentPanelCritRate)) ? Number(currentPanelCritRate) : toNumber(safeBuild.stats && safeBuild.stats.CRITICAL);
  var panelCritDamage = Number.isFinite(Number(currentPanelCritDamage)) ? Number(currentPanelCritDamage) : toNumber(safeBuild.stats && safeBuild.stats.CRITICAL_HURT);
  var baseline = getExpectedScore(baselineScore);
  var best = getExpectedScore(bestScore);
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
async function optimizeDoubleCritBuild({
  build,
  baselineScore,
  baselineDamageList = [],
  effectList = [],
  evaluateBuild,
  forceFullSearch = false,
  verifyBestShift = true,
  stepUnit = 1
} = {}) {
  var baseBuild = (0, _buildFormat.projectAggregateBuild)(build || {}, {
    source: build && build.__buildSource
  });
  var budget = getDoubleCritBudget(baseBuild);
  if (!Number.isFinite(budget.totalSteps) || budget.totalSteps <= 0) {
    return {
      ok: false,
      reason: 'missing_double_crit_budget',
      build: baseBuild
    };
  }
  var analysis = analyzeDoubleCritDamageList(baselineDamageList);
  var profiles = analysis.profileList;
  var useFullSearch = forceFullSearch || shouldUseFullDoubleCritSearch(baselineDamageList, effectList);
  if ((useFullSearch || verifyBestShift !== false) && typeof evaluateBuild !== 'function') {
    return {
      ok: false,
      reason: 'missing_evaluator',
      build: baseBuild
    };
  }
  var range = getFeasibleShiftRange(budget, stepUnit);
  var baseline = getExpectedScore(baselineScore);
  var bestShift = 0;
  var bestScore = baseline;
  var bestEvaluation = baselineScore;
  var evaluatedCount = 0;
  var evaluateShift = async shift => {
    if (Math.abs(shift) <= REBALANCE_EPSILON) return baselineScore;
    var candidateBuild = (0, _buildFormat.projectAggregateBuild)(baseBuild, {
      source: baseBuild.__buildSource
    });
    var candidateMeta = buildDoubleCritRebalanceMeta({
      build: baseBuild,
      budget,
      bestShiftSteps: shift,
      baselineScore,
      bestScore: baselineScore,
      stepUnit
    });
    var applyResult = applyDoubleCritRebalanceToBuild(candidateBuild, candidateMeta);
    if (!applyResult || applyResult.ok !== true) return null;
    evaluatedCount += 1;
    return evaluateBuild(candidateBuild, shift);
  };
  var updateBest = (shift, evaluation) => {
    var score = getExpectedScore(evaluation);
    if (!Number.isFinite(score)) return;
    if (!Number.isFinite(bestScore) || score > bestScore + REBALANCE_EPSILON || Math.abs(score - bestScore) <= REBALANCE_EPSILON && Math.abs(shift) < Math.abs(bestShift)) {
      bestShift = shift;
      bestScore = score;
      bestEvaluation = evaluation;
    }
  };
  if (useFullSearch) {
    for (var shift = range.min; shift <= range.max + REBALANCE_EPSILON; shift += stepUnit) {
      if (Math.abs(shift) <= REBALANCE_EPSILON) continue;
      updateBest(shift, await evaluateShift(shift));
    }
  } else {
    var lightweightResult = findLightweightShift(budget, analysis, stepUnit);
    var lightweightShift = lightweightResult.bestShift;
    if (Math.abs(lightweightShift) > REBALANCE_EPSILON) {
      if (verifyBestShift === false) {
        updateBest(lightweightShift, {
          expectedTotal: lightweightResult.bestScore
        });
      } else {
        updateBest(lightweightShift, await evaluateShift(lightweightShift));
      }
    }
  }
  var firstProfile = profiles[0] || {};
  var meta = buildDoubleCritRebalanceMeta({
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
  var optimizedBuild = (0, _buildFormat.projectAggregateBuild)(baseBuild, {
    source: baseBuild.__buildSource
  });
  var applyResult = applyDoubleCritRebalanceToBuild(optimizedBuild, meta);
  return {
    ok: !!(applyResult && applyResult.ok),
    changed: hasDoubleCritRebalanceShift(meta),
    build: optimizedBuild,
    rebalanceMeta: meta,
    bestEvaluation
  };
}
function applyDoubleCritRebalanceToActiveBuild(avatarId, rebalanceMeta, defaultBuildName = '自定义方案') {
  var safeAvatarId = String(avatarId || '').trim();
  if (!safeAvatarId) {
    return {
      ok: false,
      reason: 'missing_avatar_id'
    };
  }
  var activeBuild = _storage.StorageManager.getActiveBuildContent(safeAvatarId);
  if (!activeBuild || typeof activeBuild !== 'object') {
    return {
      ok: false,
      reason: 'missing_active_build'
    };
  }
  var applyResult = applyDoubleCritRebalanceToBuild(activeBuild, rebalanceMeta);
  if (!applyResult || applyResult.ok !== true) {
    return applyResult || {
      ok: false,
      reason: 'apply_failed'
    };
  }
  var result = _storage.StorageManager.updateActiveBuild(safeAvatarId, activeBuild, defaultBuildName);
  if (!result) {
    return {
      ok: false,
      reason: 'save_failed'
    };
  }
  uni.$emit('ARTIFACT_BUILD_UPDATED', {
    avatarId: safeAvatarId
  });
  uni.$emit('ENKA_DATA_UPDATED');
  return {
    ok: true,
    result,
    avatarId: safeAvatarId,
    totalSubStats: applyResult.totalSubStats
  };
}
