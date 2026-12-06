// Generated from src/utils/traveler.js; see scripts/compile-rules.cjs.
"use strict";

Object.defineProperty(exports, "__esModule", {
  value: true
});
exports.isTravelerId = isTravelerId;
exports.normalizeTravelerBuild = normalizeTravelerBuild;
exports.normalizeTravelerId = normalizeTravelerId;
exports.normalizeTravelerIds = normalizeTravelerIds;
var _index = require("./index.js");
var TRAVELER_BASE_IDS = ['10000005', '10000007'];
function isTravelerId(value) {
  return /^(10000005|10000007)(?:-\d+)?$/.test(String(value || ''));
}

// Keep existing source IDs as aliases. The female records currently contain
// the most complete processed data, so both genders use that element's record.
function normalizeTravelerId(value, skillDepotId = null, talentLevels = {}) {
  var id = String(value || '').trim();
  if (!isTravelerId(id)) return id;
  var sourceId = id;
  if (!_index.avatarIndex[sourceId]) {
    var sourceForms = Object.keys(_index.avatarIndex).filter(key => key.startsWith(id + '-'));
    var skillIds = Object.keys(talentLevels || {});
    var scores = sourceForms.map(key => ({
      key,
      score: (_index.avatarIndex[key].traveler_skill_ids || []).filter(skill => skillIds.includes(String(skill))).length
    })).sort((left, right) => right.score - left.score);
    if (scores.length && scores[0].score > 0 && (!scores[1] || scores[0].score > scores[1].score)) {
      sourceId = scores[0].key;
    } else {
      // Enka uses 5xx / 7xx depots for the two base avatars. Reject unknown
      // depots rather than guessing an element from equipment damage bonuses.
      var depot = Number(skillDepotId);
      var base = Number(id.slice(-1));
      var candidate = `${id}-${depot % 100}`;
      if (Number.isInteger(depot) && Math.floor(depot / 100) === base && _index.avatarIndex[candidate]) {
        sourceId = candidate;
      }
    }
  }
  var source = _index.avatarIndex[sourceId];
  if (!source || !source.element) return id;
  return Object.keys(_index.avatarIndex).find(key => key.startsWith('10000007-') && _index.avatarIndex[key].element === source.element) || sourceId;
}
function normalizeTravelerIds(values) {
  return Array.from(new Set((Array.isArray(values) ? values : []).map(value => normalizeTravelerId(value)).filter(Boolean)));
}
function normalizeTravelerBuild(build, fallbackId = '') {
  if (!build || typeof build !== 'object') return build;
  var originalId = build.avatarId || fallbackId;
  if (!isTravelerId(originalId)) return build;
  var id = normalizeTravelerId(originalId, build.skillDepotId, build.talentLevels);
  var target = _index.avatarIndex[id];
  if (!target) return build;
  var talents = {
    ...(build.talentLevels || {})
  };
  var targetNormal = (target.traveler_skill_ids || [])[0];
  // Normal attacks have gender-specific IDs; E/Q are shared. Retain both
  // aliases so older saved links and calculator records still resolve them.
  if (targetNormal) {
    var siblingIds = Object.keys(_index.avatarIndex).filter(key => TRAVELER_BASE_IDS.some(base => key.startsWith(base + '-')) && _index.avatarIndex[key].element === target.element);
    var normals = siblingIds.map(key => (_index.avatarIndex[key].traveler_skill_ids || [])[0]).filter(Boolean);
    var existing = normals.find(key => Object.prototype.hasOwnProperty.call(talents, key));
    if (existing) normals.forEach(key => {
      talents[key] = talents[existing];
    });
  }
  return {
    ...build,
    avatarId: id,
    talentLevels: talents
  };
}
