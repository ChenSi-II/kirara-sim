import { isTravelerId, normalizeTravelerId, normalizeTravelerBuild } from './traveler.js';

// Consolidate stored aliases without discarding custom/default build conflicts.
export function normalizeTravelerStorage(data) {
  const contexts = data.activeBuildByContext;
  const moveActiveId = (oldId, id, buildIds = {}, onlyContext = null) => {
    Object.keys(contexts).forEach(key => {
      if (onlyContext !== null && key !== onlyContext) return;
      const context = contexts[key];
      if (!context || !Object.prototype.hasOwnProperty.call(context, oldId)) return;
      if (onlyContext === null && context[oldId] === 'enka') return;
      if (!context[id]) context[id] = buildIds[context[oldId]] || context[oldId];
      delete context[oldId];
    });
  };
  Object.keys(data.globalCharacters).forEach(oldId => {
    if (!isTravelerId(oldId)) return;
    const source = data.globalCharacters[oldId];
    if (!source || typeof source !== 'object') return;
    const builds = source.builds || {};
    const sample = Object.values(builds).find(record => record && record.content);
    const normalized = normalizeTravelerBuild(sample && sample.content || {}, oldId);
    const id = normalizeTravelerId(normalized.avatarId || oldId);
    Object.values(builds).forEach(record => {
      if (record && record.content) record.content = normalizeTravelerBuild(record.content, oldId);
    });
    if (id === oldId) return;
    const target = data.globalCharacters[id] || { avatarId: id, builds: {} };
    target.builds = target.builds || {};
    // Normalize both sides before comparing a collision.
    Object.values(target.builds).forEach(record => {
      if (record && record.content) record.content = normalizeTravelerBuild(record.content, id);
    });
    const renamed = {};
    Object.keys(builds).forEach(buildId => {
      let newId = buildId;
      if (target.builds[newId] && JSON.stringify(target.builds[newId]) !== JSON.stringify(builds[buildId])) {
        const base = `legacy_${oldId}_${buildId}`;
        newId = base;
        let number = 2;
        while (target.builds[newId]) newId = `${base}_${number++}`;
        builds[buildId] = { ...builds[buildId], type: 'custom' };
      }
      renamed[buildId] = newId;
      target.builds[newId] = builds[buildId];
    });
    data.globalCharacters[id] = target;
    delete data.globalCharacters[oldId];
    moveActiveId(oldId, id, renamed);
  });
  Object.keys(data.enkaUsers).forEach(uid => {
    const user = data.enkaUsers[uid];
    if (!user || !user.characters) return;
    Object.keys(user.characters).forEach(oldId => {
      if (!isTravelerId(oldId)) return;
      const record = user.characters[oldId];
      if (!record || typeof record !== 'object') return;
      const original = record.enkaBuild || record.rawBuild || record.content || {};
      const normalized = normalizeTravelerBuild(original, oldId);
      const id = normalizeTravelerId(normalized.avatarId || oldId);
      record.enkaBuild = { ...normalized, sourceAvatarId: original.sourceAvatarId || original.avatarId || oldId };
      record.aggregateBuild = normalizeTravelerBuild(record.aggregateBuild || record.content || normalized, oldId);
      record.avatarId = id;
      if (id === oldId) return;
      const existing = user.characters[id];
      if (existing) {
        // Enka has one current snapshot per element. Archive the older alias.
        const useIncoming = Number(record.updateTime || 0) > Number(existing.updateTime || 0);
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
