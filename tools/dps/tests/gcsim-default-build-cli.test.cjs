const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { EventEmitter } = require('node:events');
const { test } = require('node:test');
const { createDefaultBuildRuntime } = require('../scripts/lib/default-build-runtime.cjs');
const { generateDefaultTeam, artifactStats, sha256 } = require('../scripts/lib/gcsim-default-build.cjs');
const { submitSimulation, pollSimulation, requestJson, serverRoot, buildSimulationSummary } = require('../scripts/lib/gcsim-remote.cjs');
const { main, compileRotation, parseArgs, loadRun } = require('../scripts/gcsim-default-build.cjs');

const runtime = createDefaultBuildRuntime();
const team = ['万叶', '班尼特', '香菱', '行秋'];
const clone = value => JSON.parse(JSON.stringify(value));
const temporaryDirectories = [];
process.on('exit', () => temporaryDirectories.forEach(directory => fs.rmSync(directory, { recursive: true, force: true })));
function temporary() {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'ysin-gcsim-cli-'));
  temporaryDirectories.push(directory);
  return directory;
}

test('real default rules produce deterministic gear and artifact-only gcsim stats', () => {
  const result = generateDefaultTeam(runtime, { team });
  const again = generateDefaultTeam(runtime, { team: ['10000047', 'bennett', 'Xiangling', '行秋'] });
  assert.equal(result.baseConfig, again.baseConfig);
  assert.equal(result.baseConfigSha256, sha256(result.baseConfig));
  assert.deepEqual(result.characters.map(char => char.weapon.gcsimName), ['xiphosmoonlight', 'thealleyflash', 'wavebreakersfin', 'sacrificialsword']);
  for (const char of result.characters) {
    const original = runtime.buildPresetContentByAvatarId(char.avatarId, { buildPreset: '0+0', artifactScore: 180 });
    assert.deepEqual(char.artifactData, clone(original.artifactData));
    assert.equal(char.weapon.itemId, original.weapon.itemId);
    assert.equal(char.artifactStats.hp, 4780);
    assert.equal(char.artifactStats.atk, 311);
  }
  assert.equal(result.characters[0].artifactStats.em, 718.008);
  assert.equal(result.characters[0].artifactStats.er, undefined, 'no weapon or character ER added as artifact stats');
  assert.match(result.baseConfig, /xingqiu add stats .*er=1\.01372/);
  assert.doesNotMatch(result.baseConfig, /active |while /);
});

test('main ratios stay decimal and even small substat ratios are percentage points', () => {
  const data = clone(generateDefaultTeam(runtime, { team: ['行秋'] }).characters[0].artifactData);
  data.totalSubStats = { FIGHT_PROP_CRITICAL: 0.7, FIGHT_PROP_CHARGE_EFFICIENCY: 49.572 };
  const stats = artifactStats(data);
  assert.ok(Math.abs(stats.cr - 0.318) < 1e-10);
  assert.ok(Math.abs(stats.er - 1.01372) < 1e-10);
  data.mainStats.sands.value = 51.8;
  assert.throws(() => artifactStats(data), /小数比例/);
});

test('explicit presets match the mini-program source rules', () => {
  const lower = generateDefaultTeam(runtime, { team, preset: '0+0' });
  const higher = generateDefaultTeam(runtime, { team, preset: '6+5', artifactScore: 260 });
  for (const [result, preset, artifactScore] of [[lower, '0+0', 180], [higher, '6+5', 260]]) {
    for (const char of result.characters) {
      const source = runtime.buildPresetContentByAvatarId(char.avatarId, { buildPreset: preset, artifactScore });
      assert.equal(char.constellation, source.constellation);
      assert.equal(char.level, source.level);
    }
  }
  assert.ok(higher.characters[2].artifactStats.cr > lower.characters[2].artifactStats.cr);
  assert.ok(Object.keys(runtime.sourceHashes()).includes('src/utils/defaultBuildContent.js'));
});

test('four-star and five-star exports stay aligned with the mini-program across all presets', () => {
  for (const preset of Object.keys(runtime.BUILD_PRESET_MAP)) {
    const output = generateDefaultTeam(runtime, { team: ['砂糖', '叶洛亚', '菲林斯'], preset });
    for (const char of output.characters) {
      const source = runtime.buildPresetContentByAvatarId(char.avatarId, output.preferences);
      assert.equal(char.constellation, source.constellation);
      assert.equal(char.level, source.level);
      assert.equal(char.weapon.itemId, source.weapon.itemId);
      assert.equal(char.constellation, char.gcsimName === 'flins' ? runtime.BUILD_PRESET_MAP[preset].constellation : 6);
      assert.equal(char.weapon.refinement, source.weapon.refinement);
      assert.deepEqual(char.artifactData, clone(source.artifactData));
      const ids = runtime.defaultBuildAvatarMeta[char.avatarId].skillIds.slice(0, 3);
      assert.deepEqual(clone(char.talents), Array.from(ids, id => source.talentLevels[id]));
    }
  }
});

test('unspecified CLI defaults follow mini-program defaults instead of a second hardcoded preset', () => {
  const changed = { ...runtime, getDefaultBuildPreferences: () => ({ buildPreset: '2+0', artifactScore: 220 }) };
  const result = generateDefaultTeam(changed, { team: ['砂糖', '菲林斯'] });
  assert.equal(result.preferences.buildPreset, '2+0');
  assert.equal(result.preferences.artifactScore, 220);
  const explicit = generateDefaultTeam(changed, { team: ['砂糖'], preset: '0+0', artifactScore: 180 });
  assert.equal(explicit.preferences.buildPreset, '0+0');
  assert.equal(explicit.preferences.artifactScore, 180);
});

test('invalid inputs fail early instead of silently selecting fallback options', () => {
  for (const options of [{ team: ['none'] }, { team: ['万叶', 'kazuha'] }, { team, preset: 'garbage' }, { team, artifactScore: 185 }, { team, iterations: 0 }, { team, duration: -1 }]) {
    assert.throws(() => generateDefaultTeam(runtime, options));
  }
  const zero = generateDefaultTeam(runtime, { team, swapDelay: 0, particleDropCount: 0 });
  assert.match(zero.baseConfig, /swap_delay=0;/);
  assert.match(zero.baseConfig, /particle_drop_count=0;/);
  assert.throws(() => parseArgs(['generate', '--team', '行秋', '--out', 'x', '--typo', '1']), /未知/);
});

test('manual rotations preserve parameters and reject unknown actors or config/control statements', () => {
  const characters = generateDefaultTeam(runtime, { team }).characters;
  const compiled = compileRotation('bennett skill[hold=1, test=2]; xingqiu attack:3;', characters, runtime.rotation);
  assert.equal(compiled.activeCharacter, 'bennett');
  assert.equal(compiled.rotation, 'bennett skill[hold=1, test=2]; xingqiu attack:3;');
  for (const script of ['raiden burst;', 'options iteration=999;', 'bennett add stats atk=999;', 'while 1 { bennett skill; }', 'kazuha attack garbage']) {
    assert.throws(() => compileRotation(script, characters, runtime.rotation));
  }
});

test('offline CLI saves audit inputs, refuses overwrite and catches edited config', async t => {
  const root = temporary(t);
  const directory = path.join(root, 'run');
  const rotation = path.join(root, 'rotation.txt');
  fs.writeFileSync(rotation, 'xingqiu skill, burst;');
  await main(['generate', '--team', '行秋', '--out', directory, '--rotation', rotation]);
  const run = loadRun(directory);
  assert.equal(run.preferences.buildPreset, '0+0');
  assert.equal(run.manualConfigSha256, sha256(fs.readFileSync(path.join(directory, 'manual.gcsim'))));
  assert.match(fs.readFileSync(path.join(directory, 'manual.gcsim'), 'utf8'), /active xingqiu;/);
  assert.ok(run.sourceHashes['src/utils/pointDict.js']);
  await assert.rejects(main(['generate', '--team', '行秋', '--out', directory]), /EEXIST/);
  fs.appendFileSync(path.join(directory, 'base.gcsim'), 'changed');
  assert.throws(() => loadRun(directory), /不一致/);
});

test('failed submission leaves an explicit unknown state and cannot automatically duplicate POST', async t => {
  const directory = temporary(t);
  let calls = 0;
  const request = async () => { calls += 1; throw new Error('timeout'); };
  await assert.rejects(submitSimulation(directory, undefined, 'config', request), /未确认/);
  assert.equal(JSON.parse(fs.readFileSync(path.join(directory, 'job.json'))).status, 'submission_unknown');
  await assert.rejects(submitSimulation(directory, undefined, 'config', request), /EEXIST/);
  assert.equal(calls, 1);
});

test('saved job supports restart and raw DPS is not divided again', async t => {
  const directory = temporary(t);
  await submitSimulation(directory, undefined, 'config', async () => ({ jobId: 'job_1', status: 'queued' }));
  let calls = 0;
  const result = await pollSimulation(directory, {
    wait: true, sleep: async () => {}, request: async (root, route) => {
      assert.equal(route, '/v1/sim/jobs/job_1');
      return ++calls === 1 ? { status: 'running' } : { status: 'done', result: { statistics: { dps: { mean: 34567.89, sd: 10 } } } };
    }
  });
  assert.equal(result.meanDps, 34567.89);
  assert.equal(JSON.parse(fs.readFileSync(path.join(directory, 'result.json'))).statistics.dps.mean, 34567.89);
  assert.equal(JSON.parse(fs.readFileSync(path.join(directory, 'job.json'))).status, 'done');
});

test('HTTP failures keep diagnostics and never retry POST', async () => {
  let calls = 0;
  const transport = { request(url, options, callback) {
    calls += 1;
    assert.equal(options.method, 'POST');
    const request = new EventEmitter();
    request.write = () => {};
    request.end = () => process.nextTick(() => {
      const response = new EventEmitter();
      response.statusCode = 429;
      callback(response);
      response.emit('data', Buffer.from(JSON.stringify({ code: 'rate_limited', message: 'slow down' })));
      response.emit('end');
      request.emit('close');
    });
    return request;
  } };
  await assert.rejects(requestJson('https://caomao.wiki', '/v1/sim/jobs', { config: 'test' }, { transport }), error => error.statusCode === 429 && error.payload.code === 'rate_limited');
  assert.equal(calls, 1);
  assert.throws(() => serverRoot('http://caomao.wiki'), /HTTPS/);
  assert.throws(() => serverRoot('https://user:pass@caomao.wiki'), /HTTPS/);
});

test('low DPS caused by stalled energy is surfaced separately from successful HTTP and simulation', () => {
  const summary = buildSimulationSummary({
    sim_version: 'fixture', character_details: [{ name: 'xiangling' }],
    statistics: {
      dps: { mean: 4000 }, duration: { min: 90, max: 90, mean: 90 }, total_damage: { mean: 360000 },
      warnings: { insufficient_energy: true }, character_dps: [{ mean: 4000 }],
      character_actions: [{ sources: { burst: { mean: 1 } } }]
    }
  }, { jobId: 'fixture', configSha256: 'fixture' });
  assert.equal(summary.dpsCrossCheckPassed, true);
  assert.equal(summary.totalDamageDividedByDuration, 4000);
  assert.equal(summary.qualityStatus, 'needs_review');
  assert.equal(summary.characters[0].meanActionCounts.burst, 1);
});
