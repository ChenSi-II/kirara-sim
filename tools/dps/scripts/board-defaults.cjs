// Read only the versioned rules. The campaign supplies simulator names from its roster.
const { createDefaultBuildRuntime } = require('./lib/default-build-runtime.cjs');
const { generateDefaultTeam } = require('./lib/gcsim-default-build.cjs');

const runtime = createDefaultBuildRuntime();
const ids = new Map();
for (const [id, meta] of Object.entries(runtime.avatarIndex)) {
  const key = meta.name_en.replace(/[^a-z0-9]/gi, '');
  ids.set(key.toLowerCase(), { key, id });
}

const rows = {};
for (const name of process.argv.slice(2)) {
  const entry = ids.get(name);
  if (!entry) throw new Error(`Missing default character: ${name}`);
  const [c] = generateDefaultTeam(runtime, {
    team: [entry.id], preset: '0+0', artifactScore: 180
  }).characters;
  if (c.sets.length !== 1 || c.sets[0].count !== 4 || c.weapon.refinement !== 5) {
    throw new Error(`Unsupported default equipment: ${name}`);
  }
  rows[name] = {
    key: entry.key, cons: c.constellation, talents: c.talents, level: c.level,
    weapon: c.weapon.gcsimName, weaponLevel: c.weapon.level,
    set: c.sets[0].gcsimName, stats: c.artifactStats
  };
}
process.stdout.write(JSON.stringify(rows));
