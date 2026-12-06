const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { test } = require('node:test');
const { createDefaultBuildRuntime } = require('../scripts/lib/default-build-runtime.cjs');
const { generateDefaultTeam } = require('../scripts/lib/gcsim-default-build.cjs');
const { validateProfile, candidateKey, compileCandidate, neighbors, nextCandidate, assessResult, selectValidated } = require('../scripts/lib/gcsim-search.cjs');
const { driveSearch, createRemoteEvaluator } = require('../scripts/lib/gcsim-search-runner.cjs');
const { main, searchSettings, saveReport } = require('../scripts/gcsim-optimize.cjs');
const { main: buildMain } = require('../scripts/gcsim-default-build.cjs');

const clone = value => JSON.parse(JSON.stringify(value));
const runtime = createDefaultBuildRuntime();
const profile = JSON.parse(fs.readFileSync(path.join(__dirname, '../scripts/examples/flins-lunar-search.json')));
const run = generateDefaultTeam(runtime, { team: profile.team });
const catalog = { schemaVersion: 1, catalogVersion: 'fixture-catalog', simulatorVersion: 'fixture-engine', characters: profile.team.map(character => ({
  character, supported: true, actions: ['skill', 'burst', 'attack', 'charge', 'dash', 'jump', 'walk'].map(action => ({ key: action, action, label: action }))
})) };
const directories = [];
process.on('exit', () => directories.forEach(directory => fs.rmSync(directory, { recursive: true, force: true })));
function temporary() { const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'ysin-search-')); directories.push(directory); return directory; }
function summary(meanDps = 10000, iterations = 20) {
  return {
    simulatorVersion: catalog.simulatorVersion, meanDps, iterations, durationSeconds: 90, dpsCrossCheckPassed: true,
    statistics: { mean: meanDps, sd: 100 }, characters: profile.team.map(character => ({ character, meanActionCounts: { skill: 6, burst: 3 }, failedActions: { insufficient_energy: { mean: 1 } } }))
  };
}
function initialState() {
  return { phase: 'screen', screen: [], confirm: [], validation: [], settings: searchSettings({ 'max-candidates': '12', finalists: '2' }) };
}

test('real default team and profile use supported actions without changing gear/environment', () => {
  validateProfile(profile, run, catalog);
  assert.deepEqual(run.characters.map(char => char.name), ['菲林斯', '伊涅芙', '哥伦比娅', '砂糖']);
  const result = compileCandidate(run.baseConfig, profile.baseline, profile, catalog, 20);
  assert.ok(result.config.startsWith(run.baseConfig.replace('iteration=100', 'iteration=20')));
  assert.match(result.config, /active ineffa;/);
  assert.equal(result.tokens.filter(token => token.character === 'flins' && token.action === 'attack').length, 12);
  assert.equal(result.tokens.filter(token => token.character === 'flins' && token.action === 'burst').length, 1);
  assert.ok(result.tokens.filter(token => ['skill', 'burst'].includes(token.action)).every(token => token.when === 'ready'));
  assert.ok(result.tokens.filter(token => token.action === 'attack').every(token => token.when === undefined));
  assert.match(result.config, /if \.flins\.burst\.ready \{\n    flins burst;\n  \}/);
  assert.doesNotMatch(result.config, /else|\.energy|\.cooldown/);
  assert.equal(result.loopWaitFrames, 1);
  assert.match(result.config, /\n  wait\(1\);\n\}\n$/);
  assert.equal(fs.readFileSync(path.join(__dirname, '../scripts/examples/flins-lunar-baseline.rotation.txt'), 'utf8').trim().split('\n').length, 4);
});

test('each repeated E/Q checks readiness independently, preserves parameters and permits a mandatory action override', () => {
  const data = clone(profile);
  data.blocks.flins[0].actions = ['skill[hold=1]', 'attack:3', 'burst', 'skill', 'burst:2', { action: 'skill', when: 'always' }];
  const parameterCatalog = clone(catalog);
  parameterCatalog.characters[0].actions.push({ key: 'skill_hold', action: 'skill[hold=1]', label: 'fixture hold' });
  validateProfile(data, run, parameterCatalog);
  const compiled = compileCandidate(run.baseConfig, data.baseline, data, parameterCatalog, 1000);
  assert.equal((compiled.rotation.match(/if \.flins\.burst\.ready/g) || []).length, 3);
  assert.equal((compiled.rotation.match(/if \.flins\.skill\.ready/g) || []).length, 2);
  assert.match(compiled.rotation, /if \.flins\.skill\.ready \{\n  flins skill\[hold=1\];\n\}\nflins attack, attack, attack;\nif \.flins\.burst\.ready/);
  assert.match(compiled.rotation, /\}\nflins skill;\nwait\(1\);$/);
  assert.equal(compiled.tokens[compiled.tokens.length - 1].when, undefined);
});

test('an all-conditional loop still advances time; legacy unguarded profiles retain their script', () => {
  const conditional = clone(profile);
  for (const name of conditional.team) conditional.blocks[name] = [{ actions: ['skill', 'burst'] }];
  const compiled = compileCandidate(run.baseConfig, conditional.baseline, conditional, catalog, 1000);
  assert.equal(compiled.tokens.length, 8);
  assert.ok(compiled.tokens.every(token => token.when === 'ready'));
  assert.match(compiled.rotation, /\}\nwait\(1\);$/);
  const legacy = clone(profile);
  delete legacy.actionPolicy;
  const old = compileCandidate(run.baseConfig, legacy.baseline, legacy, catalog, 1000);
  assert.equal(old.loopWaitFrames, 0);
  assert.doesNotMatch(old.config, /if |wait\(/);
  assert.equal(old.rotation, fs.readFileSync(path.join(__dirname, '../scripts/examples/flins-lunar-baseline.rotation.txt'), 'utf8').trim().replace(/attack:3/g, 'attack, attack, attack'));
});

test('candidate hashes include conditions and action definitions, independent of property order', () => {
  const key = candidateKey(profile.baseline, profile);
  const unguarded = clone(profile);
  delete unguarded.actionPolicy;
  assert.notEqual(candidateKey(unguarded.baseline, unguarded), key);
  const changed = clone(profile);
  changed.blocks.flins[0].actions.push('burst');
  assert.notEqual(candidateKey(changed.baseline, changed), key);
  const reordered = clone(profile);
  reordered.actionPolicy = { burst: 'ready', skill: 'ready' };
  assert.equal(candidateKey(reordered.baseline, reordered), key);
});

test('reject unsupported, mismatched, injected and unbounded search definitions', () => {
  for (const change of [
    p => { p.team[0] = 'kazuha'; }, p => { p.blocks.flins[0].actions = ['skill[unverified=1]']; },
    p => { p.blocks.flins[0].actions = ['attack:99999']; }, p => { p.blocks.ineffa[0].actions = ['skill; options iteration=1']; },
    p => { p.baseline.order = ['flins', 'flins', 'columbina', 'sucrose']; }, p => { p.quality.maxEnergyWaitRatio = 2; },
    p => { p.actionPolicy = null; }, p => { p.actionPolicy = { skill: 'readey' }; },
    p => { p.actionPolicy = { attack: 'ready' }; },
    p => { p.blocks.flins[0].actions = [{ action: 'attack', when: 'ready' }]; },
    p => { p.blocks.flins[0].actions = [{ action: 'burst', when: '.flins.energy>=30' }]; },
    p => { p.blocks.flins[0].actions = [{ action: 'burst', when: 'ready', condition: 'ignored?' }]; }
  ]) {
    const data = clone(profile); change(data);
    assert.throws(() => validateProfile(data, run, catalog));
  }
  assert.throws(() => searchSettings({ 'max-candidates': '10000' }));
  assert.throws(() => searchSettings({ 'screen-iterations': '200', 'confirm-iterations': '20' }));
});

test('neighbors vary order and actions, retain fixed on-field character and deduplicate keys', () => {
  const all = neighbors(profile.baseline, profile);
  const keys = all.map(candidate => candidateKey(candidate, profile));
  assert.equal(new Set(keys).size, keys.length);
  assert.ok(all.every(candidate => candidate.order[3] === 'flins'));
  assert.ok(all.some(candidate => candidate.order[0] === 'columbina'));
  const rekeyed = { ...profile.baseline, choices: Object.fromEntries(Object.entries(profile.baseline.choices).reverse()) };
  assert.equal(candidateKey(rekeyed, profile), candidateKey(profile.baseline, profile));
});

test('high DPS from stalled or missing core actions fails the quality gate', () => {
  const good = summary();
  assert.equal(assessResult(good, profile, catalog, 20, 90).eligible, true);
  const bad = summary(200000);
  bad.characters[0].failedActions.insufficient_energy.mean = 60;
  bad.characters[0].meanActionCounts.burst = 1;
  const quality = assessResult(bad, profile, catalog, 20, 90);
  assert.equal(quality.eligible, false);
  assert.equal(quality.reasons.length, 2);
});

test('version/iterations/duration/statistics mismatch aborts rather than mixing scores', () => {
  for (const change of [s => { s.simulatorVersion = 'other'; }, s => { s.iterations = 100; }, s => { s.durationSeconds = 120; }, s => { s.dpsCrossCheckPassed = false; }, s => { s.statistics.sd = undefined; }, s => { s.characters[0].failedActions = {}; }]) {
    const data = summary(); change(data);
    assert.throws(() => assessResult(data, profile, catalog, 20, 90));
  }
});

test('independent validation retains baseline within noise, rejects invalid challenger and permits significant gain', () => {
  const baseline = { summary: summary(10000, 1000), quality: { eligible: true, stderr: 10 } };
  const noisy = { summary: summary(10010, 1000), quality: { eligible: true, stderr: 10 } };
  assert.equal(selectValidated(baseline, noisy).selected, baseline);
  const improved = { summary: summary(11000, 1000), quality: { eligible: true, stderr: 10 } };
  assert.equal(selectValidated(baseline, improved).significantImprovement, true);
  improved.quality.eligible = false;
  assert.equal(selectValidated(baseline, improved).selected, baseline);
});

test('scheduler performs unique screening, finalist retests and fresh baseline/challenger validation', async () => {
  const state = initialState();
  const calls = [];
  const evaluate = async record => {
    calls.push(record.stage + ':' + record.key);
    const mean = 10000 + Object.values(record.candidate.choices).reduce((sum, value) => sum + value * 1000, 0);
    const result = summary(mean, record.iterations);
    return { status: 'done', summary: result, quality: assessResult(result, profile, catalog, record.iterations, 90) };
  };
  await driveSearch(state, profile, evaluate, () => {});
  assert.equal(state.phase, 'complete');
  assert.equal(state.screen.length, 12);
  assert.equal(new Set(state.screen.map(record => record.key)).size, 12);
  assert.equal(state.confirm.length, 2);
  assert.equal(state.validation.length, 2);
  assert.ok(calls.length <= state.settings.maxJobs);
  assert.equal(state.validation[0].key, candidateKey(profile.baseline, profile));
  assert.ok([...state.screen, ...state.confirm, ...state.validation].every(record => record.iterations === 1000));
  assert.equal(state.decision.significantImprovement, true);
});

test('interrupted record survives and resumption does not re-evaluate completed candidates', async () => {
  const state = initialState();
  let calls = 0;
  const evaluate = async record => {
    if (++calls === 3) throw new Error('network interrupted');
    const result = summary(10000, record.iterations);
    return { status: 'done', summary: result, quality: assessResult(result, profile, catalog, record.iterations, 90) };
  };
  await assert.rejects(driveSearch(state, profile, evaluate, () => {}), /interrupted/);
  assert.equal(state.screen[2].status, 'pending');
  const doneKeys = state.screen.filter(record => record.status === 'done').map(record => record.key);
  const resumed = [];
  await driveSearch(state, profile, async record => { resumed.push(record.stage + ':' + record.key); return evaluate(record); }, () => {});
  assert.ok(doneKeys.every(key => !resumed.includes('screen:' + key)));
  assert.equal(state.phase, 'complete');
});

test('budget stop retains partial results and never invents a validated recommendation', async () => {
  const state = initialState();
  let calls = 0;
  await driveSearch(state, profile, async record => {
    calls += 1;
    const result = summary(10000, record.iterations);
    return { status: 'done', summary: result, quality: assessResult(result, profile, catalog, record.iterations, 90) };
  }, () => {}, () => calls >= 2);
  assert.equal(state.phase, 'screen');
  assert.equal(state.screen.length, 2);
  assert.equal(state.decision, undefined);
});

test('remote evaluator caches same-stage results and blocks duplicate or unknown submissions', async () => {
  const directory = temporary();
  const state = { server: 'https://caomao.wiki', settings: { maxJobs: 2 }, submittedJobs: 0 };
  const record = { candidate: profile.baseline, key: candidateKey(profile.baseline, profile), stage: 'screen', iterations: 20 };
  let posts = 0;
  const request = async (root, route, data) => {
    if (data) {
      assert.match(data.config, /if \.flins\.burst\.ready/);
      assert.match(data.config, /\n  wait\(1\);\n\}\n$/);
      posts += 1;
      return { jobId: 'fixture-job', status: 'queued' };
    }
    return { status: 'done', result: {
      sim_version: catalog.simulatorVersion, character_details: profile.team.map(name => ({ name })),
      statistics: { iterations: 20, dps: { mean: 10000, sd: 100 }, duration: { min: 90, max: 90, mean: 90 }, total_damage: { mean: 900000 },
        character_actions: profile.team.map(() => ({ sources: { skill: { mean: 6 }, burst: { mean: 3 } } })),
        failed_actions: profile.team.map(() => ({ insufficient_energy: { mean: 0 } })) }
    } };
  };
  const evaluate = createRemoteEvaluator(directory, { run, catalog, profile }, state, { request, deadline: Date.now() + 10000 });
  assert.equal((await evaluate(record)).status, 'done');
  assert.equal((await evaluate(record)).status, 'done');
  assert.equal(posts, 1);
  const otherDir = temporary();
  let failedCalls = 0;
  const failure = createRemoteEvaluator(otherDir, { run, catalog, profile }, { ...state, submittedJobs: 0 }, { deadline: Date.now() + 10000, request: async () => { failedCalls += 1; throw new Error('timeout'); } });
  await assert.rejects(failure(record), /未确认/);
  await assert.rejects(failure(record), /未确认/);
  assert.equal(failedCalls, 1);
});

test('offline prepare snapshots real team, catalog and budget without publishing a best result', async () => {
  const directory = temporary();
  await buildMain(['generate', '--team', profile.team.join(','), '--out', path.join(directory, 'build')]);
  const catalogPath = path.join(directory, 'catalog.json');
  fs.writeFileSync(catalogPath, JSON.stringify(catalog));
  const output = path.join(directory, 'search');
  await main(['prepare', '--run', path.join(directory, 'build'), '--profile', path.join(__dirname, '../scripts/examples/flins-lunar-search.json'), '--catalog', catalogPath, '--out', output, '--max-candidates', '8']);
  const input = JSON.parse(fs.readFileSync(path.join(output, 'input.json')));
  assert.equal(input.settings.maxJobs, 13);
  assert.deepEqual([input.settings.screenIterations, input.settings.confirmIterations, input.settings.validationIterations], [1000, 1000, 1000]);
  assert.equal(input.run.characters.length, 4);
  assert.equal(fs.existsSync(path.join(output, 'best.gcsim')), false);
  assert.equal(fs.existsSync(path.join(output, 'preview-1.gcsim')), true);
  for (let index = 1; index <= 3; index += 1) {
    const preview = fs.readFileSync(path.join(output, `preview-${index}.gcsim`), 'utf8');
    assert.match(preview, /^options iteration=1000\b/);
    assert.match(preview, /if \.flins\.burst\.ready/);
    assert.match(preview, /\n  wait\(1\);\n\}\n$/);
  }
  assert.deepEqual(nextCandidate([], profile, 3), profile.baseline);
});

test('validated exports preserve conditions and loop waits under v2, rejected by the v1 client', () => {
  for (const conditional of [true, false]) {
    const data = clone(profile);
    if (!conditional) delete data.actionPolicy;
    const directory = temporary();
    const selected = { key: candidateKey(data.baseline, data), candidate: data.baseline, summary: summary(10000, 1000), iterations: 1000 };
    const state = { ...initialState(), phase: 'complete', usedMs: 0, submittedJobs: 0, decision: { selected } };
    saveReport(directory, { run, profile: data, catalog }, state);
    const exported = JSON.parse(fs.readFileSync(path.join(directory, 'best-rotation.json')));
    const config = fs.readFileSync(path.join(directory, 'best.gcsim'), 'utf8');
    assert.equal(JSON.parse(fs.readFileSync(path.join(directory, 'best-request.json'))).config, config);
    if (conditional) {
      assert.equal(exported.schemaVersion, 2);
      assert.deepEqual(exported.recommendation.execution, { mode: 'sequence', loopWaitFrames: 1 });
      assert.ok(exported.recommendation.rotation.filter(token => token.actionKey === 'burst').every(token => token.when === 'ready'));
      assert.match(config, /if \.flins\.burst\.ready/);
      assert.throws(() => runtime.rotation.normalizeRotationRecommendation(exported, catalog, run.characters), error => error.code === 'INVALID_ROTATION_RESPONSE');
    } else {
      assert.equal(exported.schemaVersion, 1);
      assert.equal(exported.recommendation.execution, undefined);
      assert.doesNotMatch(config, /if |wait\(/);
      assert.equal(runtime.rotation.normalizeRotationRecommendation(exported, catalog, run.characters).status, 'ready');
    }
  }
});

test('remote task and wall-clock budgets stop before issuing a POST', async () => {
  const record = { candidate: profile.baseline, key: candidateKey(profile.baseline, profile), stage: 'screen', iterations: 20 };
  let calls = 0;
  const request = async () => { calls += 1; throw new Error('unexpected request'); };
  const state = { server: 'https://caomao.wiki', settings: { maxJobs: 1 }, submittedJobs: 1 };
  const evaluate = createRemoteEvaluator(temporary(), { run, catalog, profile }, state, { request, deadline: Date.now() + 10000 });
  await assert.rejects(evaluate(record), /任务预算/);
  const expired = createRemoteEvaluator(temporary(), { run, catalog, profile }, { ...state, submittedJobs: 0 }, { request, deadline: 0 });
  await assert.rejects(expired(record), /墙钟预算/);
  assert.equal(calls, 0);
});

test('interrupted GET resumes the saved job without resubmitting its candidate', async () => {
  const directory = temporary();
  const record = { candidate: profile.baseline, key: candidateKey(profile.baseline, profile), stage: 'screen', iterations: 20 };
  const state = { server: 'https://caomao.wiki', settings: { maxJobs: 1 }, submittedJobs: 0 };
  let posts = 0;
  let gets = 0;
  const request = async (root, route, data) => {
    if (data) { posts += 1; return { jobId: 'resume-job', status: 'queued' }; }
    gets += 1;
    throw new Error('GET network failure');
  };
  const evaluate = createRemoteEvaluator(directory, { run, catalog, profile }, state, { request, deadline: Date.now() + 10000 });
  await assert.rejects(evaluate(record), /GET network/);
  await assert.rejects(evaluate(record), /GET network/);
  assert.equal(posts, 1);
  assert.equal(gets, 2);
});
