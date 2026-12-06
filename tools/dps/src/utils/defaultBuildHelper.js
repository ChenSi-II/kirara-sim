import { defaultBuild } from "@/utils/defaultBuild.js";
import { artifactIndex, weaponIndex } from "@/utils/index.js";

let cachedArtifactNameIdMap = null;
let cachedWeaponNameIdMap = null;

function getArtifactNameIdMap() {
  if (cachedArtifactNameIdMap) {
    return cachedArtifactNameIdMap;
  }

  const map = {};
  Object.keys(artifactIndex).forEach((id) => {
    const name = artifactIndex[id] && artifactIndex[id].name;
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

  const map = {};
  Object.keys(weaponIndex).forEach((id) => {
    const name = weaponIndex[id] && weaponIndex[id].name;
    if (name && !map[name]) {
      map[name] = id;
    }
  });

  cachedWeaponNameIdMap = map;
  return cachedWeaponNameIdMap;
}

export function getRecommendedArtifactIdsByAvatarId(avatarId) {
  const charId = String(avatarId || "");
  if (!charId || !defaultBuild[charId]) {
    return [];
  }

  const buildInfo = defaultBuild[charId];
  const setNames = Array.isArray(buildInfo["圣遗物套装"]) ? buildInfo["圣遗物套装"] : [];
  const nameIdMap = getArtifactNameIdMap();
  const idSet = new Set();

  setNames.forEach((name) => {
    const id = nameIdMap[name];
    if (id) {
      idSet.add(id);
    }
  });

  return Array.from(idSet);
}

export function getRecommendedWeaponIdsByAvatarId(avatarId) {
  const charId = String(avatarId || "");
  if (!charId || !defaultBuild[charId]) {
    return [];
  }

  const buildInfo = defaultBuild[charId];
  const firstChoice = typeof buildInfo["首选武器"] === "string" ? buildInfo["首选武器"] : "";
  const weaponNames = Array.isArray(buildInfo["推荐武器"]) ? buildInfo["推荐武器"] : [];
  const orderedNames = [firstChoice, ...weaponNames].filter(Boolean);
  const nameIdMap = getWeaponNameIdMap();
  const result = [];
  const seen = new Set();

  orderedNames.forEach((name) => {
    const id = nameIdMap[name];
    if (!id || seen.has(id)) {
      return;
    }
    seen.add(id);
    result.push(id);
  });

  return result;
}
