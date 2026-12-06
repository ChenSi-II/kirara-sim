// Generated from src/utils/defaultBuildHelper.js; see scripts/compile-rules.cjs.
"use strict";

Object.defineProperty(exports, "__esModule", {
  value: true
});
exports.getRecommendedArtifactIdsByAvatarId = getRecommendedArtifactIdsByAvatarId;
exports.getRecommendedWeaponIdsByAvatarId = getRecommendedWeaponIdsByAvatarId;
var _defaultBuild = require("@/utils/defaultBuild.js");
var _index = require("@/utils/index.js");
var cachedArtifactNameIdMap = null;
var cachedWeaponNameIdMap = null;
function getArtifactNameIdMap() {
  if (cachedArtifactNameIdMap) {
    return cachedArtifactNameIdMap;
  }
  var map = {};
  Object.keys(_index.artifactIndex).forEach(id => {
    var name = _index.artifactIndex[id] && _index.artifactIndex[id].name;
    if (name && !map[name]) {
      map[name] = id;
    }
  });
  cachedArtifactNameIdMap = map;
  return cachedArtifactNameIdMap;
}
function getWeaponNameIdMap() {
  if (cachedWeaponNameIdMap) {
    return cachedWeaponNameIdMap;
  }
  var map = {};
  Object.keys(_index.weaponIndex).forEach(id => {
    var name = _index.weaponIndex[id] && _index.weaponIndex[id].name;
    if (name && !map[name]) {
      map[name] = id;
    }
  });
  cachedWeaponNameIdMap = map;
  return cachedWeaponNameIdMap;
}
function getRecommendedArtifactIdsByAvatarId(avatarId) {
  var charId = String(avatarId || "");
  if (!charId || !_defaultBuild.defaultBuild[charId]) {
    return [];
  }
  var buildInfo = _defaultBuild.defaultBuild[charId];
  var setNames = Array.isArray(buildInfo["圣遗物套装"]) ? buildInfo["圣遗物套装"] : [];
  var nameIdMap = getArtifactNameIdMap();
  var idSet = new Set();
  setNames.forEach(name => {
    var id = nameIdMap[name];
    if (id) {
      idSet.add(id);
    }
  });
  return Array.from(idSet);
}
function getRecommendedWeaponIdsByAvatarId(avatarId) {
  var charId = String(avatarId || "");
  if (!charId || !_defaultBuild.defaultBuild[charId]) {
    return [];
  }
  var buildInfo = _defaultBuild.defaultBuild[charId];
  var firstChoice = typeof buildInfo["首选武器"] === "string" ? buildInfo["首选武器"] : "";
  var weaponNames = Array.isArray(buildInfo["推荐武器"]) ? buildInfo["推荐武器"] : [];
  var orderedNames = [firstChoice, ...weaponNames].filter(Boolean);
  var nameIdMap = getWeaponNameIdMap();
  var result = [];
  var seen = new Set();
  orderedNames.forEach(name => {
    var id = nameIdMap[name];
    if (!id || seen.has(id)) {
      return;
    }
    seen.add(id);
    result.push(id);
  });
  return result;
}
