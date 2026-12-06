const { test } = require('node:test');
const assert = require('node:assert/strict');
const { createDefaultBuildRuntime } = require('../scripts/lib/default-build-runtime.cjs');
const { generateDefaultTeam } = require('../scripts/lib/gcsim-default-build.cjs');
const { rebalanceSimulation } = require('../scripts/lib/gcsim-crit-balance.cjs');
const runtime = createDefaultBuildRuntime();

function fixture() {
  const buildRun = generateDefaultTeam(runtime, { team: ['哥伦比娅', '砂糖'] });
  const config = buildRun.baseConfig + '\nactive columbina;\nwhile 1 { columbina skill; sucrose skill; }\n';
  const result = { config_file: config, character_details: buildRun.characters.map(char => {
    const snapshot = Array(26).fill(0);
    snapshot[9] = char.gcsimName === 'columbina' ? 1.218105 : 0.05;
    snapshot[10] = char.gcsimName === 'columbina' ? 1.094405 : 0.5;
    return { name: char.gcsimName, snapshot };
  }) };
  return { buildRun, result };
}

test('reuses app optimizer, fixes overflow within the same budget, preserves other stats and rotation', async () => {
  const input = fixture();
  const original = JSON.stringify(input);
  const output = await rebalanceSimulation(runtime, input);
  assert.equal(JSON.stringify(input), original);
  const c = output.report.characters[0];
  assert.equal(c.status, 'balanced');
  assert.ok(c.rebalanceMeta.bestPanelCritRatePercent <= 100);
  assert.ok(c.after.cd > c.before.cd);
  const budget = stats => stats.cr / 0.00389 + stats.cd / 0.00777;
  assert.ok(Math.abs(budget(c.before) - budget(c.after)) < 0.00001);
  for (const key of Object.keys(c.before).filter(key => !['cr', 'cd'].includes(key))) {
    assert.equal(c.before[key], c.after[key]);
  }
  assert.equal(output.report.characters[1].status, 'no_crit_substats');
  const strip = config => config.replace(/^columbina add stats .*;$/m, 'STATS');
  assert.equal(strip(output.config), strip(input.result.config_file));
  assert.ok(output.report.sourceHashes['src/utils/doubleCritRebalance.js']);
});

test('rejects mismatched budget, malformed stats, and unknown combat bonuses', async () => {
  const input = fixture();
  const bad = JSON.parse(JSON.stringify(input));
  bad.result.config_file = bad.result.config_file.replace('atk=311', 'atk=999');
  await assert.rejects(rebalanceSimulation(runtime, bad), /不匹配/);
  bad.result.config_file = input.result.config_file.replace('atk=311', 'atk=NaN');
  await assert.rejects(rebalanceSimulation(runtime, bad), /不匹配/);
  await assert.rejects(rebalanceSimulation(runtime, { ...input, bonuses: { flins: { critRate: 0.3 } } }), /非本队/);
});

test('explicit combat bonus changes allocation without changing gear', async () => {
  const input = fixture();
  const a = await rebalanceSimulation(runtime, input);
  const b = await rebalanceSimulation(runtime, { ...input, bonuses: { columbina: { critRate: 0.15 } } });
  assert.ok(b.report.characters[0].after.cr <= a.report.characters[0].after.cr);
  assert.equal(b.report.characters[0].assumedBonus.critRate, 0.15);
});
