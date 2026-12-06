import { avatarIndex } from './index.js';

const TRAVELER_BASE_IDS = ['10000005', '10000007'];

export function isTravelerId(value) {
  return /^(10000005|10000007)(?:-\d+)?$/.test(String(value || ''));
}

// Keep existing source IDs as aliases. The female records currently contain
// the most complete processed data, so both genders use that element's record.
export function normalizeTravelerId(value, skillDepotId = null, talentLevels = {}) {
  const id = String(value || '').trim();
  if (!isTravelerId(id)) return id;
  let sourceId = id;
  if (!avatarIndex[sourceId]) {
    const sourceForms = Object.keys(avatarIndex).filter(key => key.startsWith(id + '-'));
    const skillIds = Object.keys(talentLevels || {});
    const scores = sourceForms.map(key => ({
      key,
      score: (avatarIndex[key].traveler_skill_ids || []).filter(skill => skillIds.includes(String(skill))).length
    })).sort((left, right) => right.score - left.score);
    if (scores.length && scores[0].score > 0 && (!scores[1] || scores[0].score > scores[1].score)) {
      sourceId = scores[0].key;
    } else {
      // Enka uses 5xx / 7xx depots for the two base avatars. Reject unknown
      // depots rather than guessing an element from equipment damage bonuses.
      const depot = Number(skillDepotId);
      const base = Number(id.slice(-1));
      const candidate = `${id}-${depot % 100}`;
      if (Number.isInteger(depot) && Math.floor(depot / 100) === base && avatarIndex[candidate]) {
        sourceId = candidate;
      }
    }
  }
  const source = avatarIndex[sourceId];
  if (!source || !source.element) return id;
  return Object.keys(avatarIndex).find(key => key.startsWith('10000007-') && avatarIndex[key].element === source.element) || sourceId;
}

export function normalizeTravelerIds(values) {
  return Array.from(new Set((Array.isArray(values) ? values : []).map(value => normalizeTravelerId(value)).filter(Boolean)));
}

export function normalizeTravelerBuild(build, fallbackId = '') {
  if (!build || typeof build !== 'object') return build;
  const originalId = build.avatarId || fallbackId;
  if (!isTravelerId(originalId)) return build;
  const id = normalizeTravelerId(originalId, build.skillDepotId, build.talentLevels);
  const target = avatarIndex[id];
  if (!target) return build;
  const talents = { ...(build.talentLevels || {}) };
  const targetNormal = (target.traveler_skill_ids || [])[0];
  // Normal attacks have gender-specific IDs; E/Q are shared. Retain both
  // aliases so older saved links and calculator records still resolve them.
  if (targetNormal) {
    const siblingIds = Object.keys(avatarIndex).filter(key => TRAVELER_BASE_IDS.some(base => key.startsWith(base + '-'))
      && avatarIndex[key].element === target.element);
    const normals = siblingIds.map(key => (avatarIndex[key].traveler_skill_ids || [])[0]).filter(Boolean);
    const existing = normals.find(key => Object.prototype.hasOwnProperty.call(talents, key));
    if (existing) normals.forEach(key => { talents[key] = talents[existing]; });
  }
  return { ...build, avatarId: id, talentLevels: talents };
}
