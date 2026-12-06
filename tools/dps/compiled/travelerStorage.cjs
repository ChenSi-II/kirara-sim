// Generated from src/utils/travelerStorage.js; see scripts/compile-rules.cjs.
"use strict";

Object.defineProperty(exports, "__esModule", {
  value: true
});
exports.normalizeTravelerStorage = normalizeTravelerStorage;
var _traveler = require("./traveler.js");
// Consolidate stored aliases without discarding custom/default build conflicts.
function normalizeTravelerStorage(data) {
  var contexts = data.activeBuildByContext;
  var moveActiveId = (oldId, id, buildIds = {}, onlyContext = null) => {
    Object.keys(contexts).forEach(key => {
      if (onlyContext !== null && key !== onlyContext) return;
      var context = contexts[key];
      if (!context || !Object.prototype.hasOwnProperty.call(context, oldId)) return;
      if (onlyContext === null && context[oldId] === 'enka') return;
      if (!context[id]) context[id] = buildIds[context[oldId]] || context[oldId];
      delete context[oldId];
    });
  };
  Object.keys(data.globalCharacters).forEach(oldId => {
    if (!(0, _traveler.isTravelerId)(oldId)) return;
    var source = data.globalCharacters[oldId];
    if (!source || typeof source !== 'object') return;
    var builds = source.builds || {};
    var sample = Object.values(builds).find(record => record && record.content);
    var normalized = (0, _traveler.normalizeTravelerBuild)(sample && sample.content || {}, oldId);
    var id = (0, _traveler.normalizeTravelerId)(normalized.avatarId || oldId);
    Object.values(builds).forEach(record => {
      if (record && record.content) record.content = (0, _traveler.normalizeTravelerBuild)(record.content, oldId);
    });
    if (id === oldId) return;
    var target = data.globalCharacters[id] || {
      avatarId: id,
      builds: {}
    };
    target.builds = target.builds || {};
    // Normalize both sides before comparing a collision.
    Object.values(target.builds).forEach(record => {
      if (record && record.content) record.content = (0, _traveler.normalizeTravelerBuild)(record.content, id);
    });
    var renamed = {};
    Object.keys(builds).forEach(buildId => {
      var newId = buildId;
      if (target.builds[newId] && JSON.stringify(target.builds[newId]) !== JSON.stringify(builds[buildId])) {
        var base = `legacy_${oldId}_${buildId}`;
        newId = base;
        var number = 2;
        while (target.builds[newId]) newId = `${base}_${number++}`;
        builds[buildId] = {
          ...builds[buildId],
          type: 'custom'
        };
      }
      renamed[buildId] = newId;
      target.builds[newId] = builds[buildId];
    });
    data.globalCharacters[id] = target;
    delete data.globalCharacters[oldId];
    moveActiveId(oldId, id, renamed);
  });
  Object.keys(data.enkaUsers).forEach(uid => {
    var user = data.enkaUsers[uid];
    if (!user || !user.characters) return;
    Object.keys(user.characters).forEach(oldId => {
      if (!(0, _traveler.isTravelerId)(oldId)) return;
      var record = user.characters[oldId];
      if (!record || typeof record !== 'object') return;
      var original = record.enkaBuild || record.rawBuild || record.content || {};
      var normalized = (0, _traveler.normalizeTravelerBuild)(original, oldId);
      var id = (0, _traveler.normalizeTravelerId)(normalized.avatarId || oldId);
      record.enkaBuild = {
        ...normalized,
        sourceAvatarId: original.sourceAvatarId || original.avatarId || oldId
      };
      record.aggregateBuild = (0, _traveler.normalizeTravelerBuild)(record.aggregateBuild || record.content || normalized, oldId);
      record.avatarId = id;
      if (id === oldId) return;
      var existing = user.characters[id];
      if (existing) {
        // Enka has one current snapshot per element. Archive the older alias.
        var useIncoming = Number(record.updateTime || 0) > Number(existing.updateTime || 0);
        user.travelerHistory = user.travelerHistory || {};
        user.travelerHistory[oldId] = useIncoming ? existing : record;
        if (useIncoming) user.characters[id] = record;
      } else {
        user.characters[id] = record;
      }
      delete user.characters[oldId];
      moveActiveId(oldId, id, {}, uid);
    });
  });
  data.travelerIdentityVersion = 1;
}
