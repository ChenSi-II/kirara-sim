#!/usr/bin/env node
// Bounded experiment, separate from the production optimizer. No search or deployment.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { sha256 } = require('./lib/gcsim-default-build.cjs');
const { compileCandidate, validateProfile } = require('./lib/gcsim-search.cjs');
const { createDefaultBuildRuntime } = require('./lib/default-build-runtime.cjs');
const { loadRun } = require('./gcsim-default-build.cjs');
const { requestJson, submitSimulation, pollSimulation, writeJson } = require('./lib/gcsim-remote.cjs');
const clone = value => JSON.parse(JSON.stringify(value));
const ROOT = 'https://caomao.wiki';
const MAX_MS = 600000;

function writeExperiment(directory, input, metadata, cases) {
  fs.mkdirSync(directory);
  writeJson(path.join(directory, 'source.json'), input);
  const manifest = { schemaVersion: 1, server: ROOT, createdAt: new Date().toISOString(),
    simulatorVersion: input.catalog.simulatorVersion, catalogVersion: input.catalog.catalogVersion,
    ...(input.run?.characters ? { team: input.run.characters.map(c => c.gcsimName),
      characterNames: Object.fromEntries(input.run.characters.map(c => [c.gcsimName, c.name])) } : {}),
    iterations: 1000, maxJobs: cases.length, maxSeconds: MAX_MS / 1000, ...metadata, cases };
  writeJson(path.join(directory, 'manifest.json'), manifest);
  writeJson(path.join(directory, 'state.json'), { manifestSha256: sha256(fs.readFileSync(path.join(directory, 'manifest.json'))), usedMs: 0, submitted: 0 });
  for (const item of cases) {
    const sub = path.join(directory, item.id);
    fs.mkdirSync(sub);
    fs.writeFileSync(path.join(sub, 'config.gcsim'), item.config);
  }
  console.log(`Prepared ${cases.length} cases, 1000 iterations each; no submissions: ${directory}`);
  return manifest;
}

function prepare(source, directory) {
  const input = JSON.parse(fs.readFileSync(path.join(source, 'input.json')));
  assert.deepEqual(input.profile.team, ['flins', 'ineffa', 'columbina', 'sucrose']);
  assert.equal(input.run.environment.duration, 90);
  assert.equal(input.run.baseConfigSha256, sha256(input.run.baseConfig));
  const specs = [
    { id: 'a-forced', label: '用户两段 EQ 轴，普攻 3 次，E/Q 必放', policy: {}, attacks: 3, bursts: 2 },
    { id: 'b-q-ready', label: '同 A，仅 Q 就绪才放', policy: { burst: 'ready' }, attacks: 3, bursts: 2 },
    { id: 'c-eq-ready', label: '同 A，E/Q 都就绪才放', policy: { skill: 'ready', burst: 'ready' }, attacks: 3, bursts: 2 },
    { id: 'd-third-eq', label: '同 B，增加一段普攻 3 次 + EQ', policy: { burst: 'ready' }, attacks: 3, bursts: 3 },
    { id: 'e-five-attacks', label: '同 B，两段 EQ 间改为普攻 5 次', policy: { burst: 'ready' }, attacks: 5, bursts: 2 }
  ];
  const cases = [];
  for (const build of ['c0', 'flins-c1']) {
    const base = build === 'c0' ? input.run.baseConfig : input.run.baseConfig.replace(
      'flins char lvl=90/90 cons=0 talent=9,9,9;', 'flins char lvl=90/90 cons=1 talent=9,9,9;');
    if (build !== 'c0') assert.notEqual(base, input.run.baseConfig);
    for (const spec of specs) {
      const profile = clone(input.profile);
      profile.actionPolicy = spec.policy;
      // User seed: Ineffa EQ, Columbina EQ, Sucrose E, Flins E + EQ + N + EQ, Sucrose E.
      profile.blocks.ineffa[0].actions = ['skill', 'burst'];
      profile.blocks.columbina[0].actions = ['skill', 'burst'];
      profile.blocks.sucrose[0].actions = ['skill'];
      profile.blocks.flins[0].actions = ['skill', 'skill', 'burst'];
      for (let index = 1; index < spec.bursts; index += 1) {
        profile.blocks.flins[0].actions.push(`attack:${spec.attacks}`, 'skill', 'burst');
      }
      validateProfile(profile, input.run, input.catalog);
      const candidate = { order: ['ineffa', 'columbina', 'sucrose', 'flins'],
        choices: { ineffa: 0, columbina: 0, sucrose: 0, flins: 0 } };
      const compiled = compileCandidate(base, candidate, profile, input.catalog, 1000);
      // This probe can revisit Sucrose; the existing production search cannot yet vary actor visits.
      const tail = spec.policy.skill === 'ready'
        ? '  if .sucrose.skill.ready {\n    sucrose skill;\n  }' : '  sucrose skill;';
      // Equalize the one-frame wait, including the unconditional control.
      const config = compiled.config.replace(/(?:\n  wait\(1\);)?\n\}\n$/, `\n${tail}\n  wait(1);\n}\n`);
      assert.match(config, /^options iteration=1000 duration=90/);
      assert.match(config, /\n  wait\(1\);\n\}\n$/);
      cases.push({ id: build + '-' + spec.id, build, variant: spec.id, label: spec.label,
        attacksPerGap: spec.attacks, flinsBurstAttemptsPerLoop: spec.bursts,
        configSha256: sha256(config), config });
    }
  }
  assert.equal(cases.length, 10);
  return writeExperiment(directory, input, {
    experiment: 'user-seed',
    notes: ['User provided the two/three EQ structures and the final Sucrose revisit.',
      '3/5 normal attacks are experimental placeholders, not a user-confirmed optimal count.',
      'Each script has the same one-frame loop wait.', 'C1 changes Flins constellation only; identical five strategies in both builds.',
      'Limited policy comparison; not a search for a global optimum or evidence of unseen-team generalization.']
  }, cases);
}

function guardSucrose(config, mode) {
  assert.ok(['none', 'tail', 'both'].includes(mode), 'Unknown Sucrose guard mode');
  let visits = 0;
  const guarded = config.replace(/^  sucrose skill;$/gm, statement => {
    visits += 1;
    return mode === 'both' || mode === 'tail' && visits === 2
      ? '  if .sucrose.skill.ready {\n    sucrose skill;\n  }' : statement;
  });
  assert.equal(visits, 2, 'Expected exactly two standalone Sucrose E visits');
  return guarded;
}

function prepareSucrose(source, directory) {
  const previousText = fs.readFileSync(path.join(source, 'manifest.json'));
  const previous = JSON.parse(previousText);
  const previousState = JSON.parse(fs.readFileSync(path.join(source, 'state.json')));
  assert.equal(previousState.manifestSha256, sha256(previousText));
  assert.equal(previous.server, ROOT);
  const input = JSON.parse(fs.readFileSync(path.join(source, 'source.json')));
  assert.equal(input.catalog.simulatorVersion, previous.simulatorVersion);
  assert.equal(input.catalog.catalogVersion, previous.catalogVersion);
  const specs = [
    { id: 'a-control', label: '原轴独立复测：砂糖两处 E 必放', mode: 'none' },
    { id: 'b-tail-ready', label: '仅末尾砂糖 E 就绪才放', mode: 'tail' },
    { id: 'c-both-ready', label: '砂糖两处 E 都就绪才放', mode: 'both' }
  ];
  const cases = [];
  for (const [build, sourceId, bursts] of [['c0', 'c0-b-q-ready', 2], ['flins-c1', 'flins-c1-d-third-eq', 3]]) {
    const seed = previous.cases.find(item => item.id === sourceId);
    assert.ok(seed, `Missing completed source candidate ${sourceId}`);
    assert.equal(sha256(seed.config), seed.configSha256);
    assert.equal(fs.readFileSync(path.join(source, sourceId, 'config.gcsim'), 'utf8'), seed.config);
    const summary = JSON.parse(fs.readFileSync(path.join(source, sourceId, 'summary.json')));
    assert.equal(summary.configSha256, seed.configSha256);
    assert.equal(summary.simulatorVersion, previous.simulatorVersion);
    assert.equal(summary.iterations, 1000);
    assert.equal(summary.durationSeconds, 90);
    assert.equal(summary.dpsCrossCheckPassed, true);
    assert.ok(Number.isFinite(summary.statistics.q2));
    assert.match(seed.config, /^options iteration=1000 duration=90\b/);
    assert.match(seed.config, /^sucrose add weapon="sacrificialfragments" refine=5 lvl=90\/90;$/m);
    assert.doesNotMatch(seed.config, /if \.[a-z]+\.skill\.ready/);
    assert.equal((seed.config.match(/if \.flins\.burst\.ready/g) || []).length, bursts);
    for (const spec of specs) {
      const config = guardSucrose(seed.config, spec.mode);
      cases.push({ id: build + '-' + spec.id, build, variant: spec.id, label: spec.label,
        sucroseGuard: spec.mode, attacksPerGap: seed.attacksPerGap, flinsBurstAttemptsPerLoop: bursts,
        sourceId, sourceConfigSha256: seed.configSha256, historicalMedianDps: summary.statistics.q2,
        configSha256: sha256(config), config });
    }
  }
  return writeExperiment(directory, input, {
    experiment: 'sucrose-ready', maxSeconds: 300,
    sourceManifestSha256: sha256(previousText),
    notes: ['C0 uses the two-EQ seed; C1 uses the three-EQ seed; compare guards within each build only.',
      'Only Sucrose E guards vary. All other E actions stay mandatory; all Q actions retain readiness guards.',
      'Sacrificial Fragments R5, three normal attacks per gap and one-frame loop wait are unchanged.',
      'Control scripts are freshly simulated; no reuse of historical scores for current comparisons.',
      'Primary metric is median DPS; quartiles are not confidence intervals.'],
    comparisons: [
      ['a-control', 'b-tail-ready', '只跳过末尾未就绪砂糖 E 是否有益'],
      ['a-control', 'c-both-ready', '跳过两处未就绪砂糖 E 是否有益'],
      ['b-tail-ready', 'c-both-ready', '首轮段砂糖 E 也跳过是否有益']
    ]
  }, cases);
}

function prepareZibai(source, catalogPath, directory) {
  const run = loadRun(source);
  assert.deepEqual(run.characters.map(c => c.gcsimName), ['columbina', 'zibai', 'illuga', 'linnea']);
  assert.equal(run.environment.duration, 90);
  const runtime = createDefaultBuildRuntime();
  const catalog = runtime.rotation.normalizeActionCatalog(JSON.parse(fs.readFileSync(catalogPath)), run.characters);
  const specs = [
    { id: 'a-reference', label: '原轴：哥伦比娅与叶洛亚 Q 必放，4×4AE', columbinaQ: 'always', illugaQ: 'always', attacks: 4 },
    { id: 'b-columbina-ready', label: '只允许跳过未就绪的哥伦比娅 Q', columbinaQ: 'ready', illugaQ: 'always', attacks: 4 },
    { id: 'c-illuga-ready', label: '只允许跳过未就绪的叶洛亚 Q', columbinaQ: 'always', illugaQ: 'ready', attacks: 4 },
    { id: 'd-both-ready', label: '两位辅助 Q 均就绪才放，4×4AE', columbinaQ: 'ready', illugaQ: 'ready', attacks: 4 },
    { id: 'e-three-attacks', label: '同 D，改为 4×3AE', columbinaQ: 'ready', illugaQ: 'ready', attacks: 3 },
    { id: 'f-five-attacks', label: '同 D，改为 4×5AE', columbinaQ: 'ready', illugaQ: 'ready', attacks: 5 }
  ];
  const profile = {
    schemaVersion: 1, name: '哥伦比娅／兹白／叶洛亚／莉奈娅：用户参考轴',
    team: run.characters.map(c => c.gcsimName), fixedLast: 'zibai',
    actionPolicy: { skill: 'always', burst: 'always' },
    baseline: { order: ['columbina', 'linnea', 'illuga', 'zibai'], choices: { columbina: 0, zibai: 0, illuga: 0, linnea: 0 } },
    seeds: [], blocks: { columbina: [{ actions: ['skill', 'burst'] }], linnea: [{ actions: ['skill'] }],
      illuga: [{ actions: ['skill', 'burst'] }], zibai: [{ actions: ['skill', ...Array.from({ length: 4 }, () => ['attack:4', 'skill']).flat()] }] },
    // Required by the shared syntax validator; this probe does not apply Flins' quality thresholds.
    quality: { maxEnergyWaitRatio: 1, minSkillCasts: {}, minBurstCasts: {} }
  };
  const cases = specs.map(spec => {
    const variant = clone(profile);
    variant.blocks.columbina[0].actions = ['skill', { action: 'burst', when: spec.columbinaQ }];
    variant.blocks.illuga[0].actions = ['skill', { action: 'burst', when: spec.illugaQ }];
    variant.blocks.zibai[0].actions = ['skill', ...Array.from({ length: 4 }, () => [`attack:${spec.attacks}`, 'skill']).flat()];
    validateProfile(variant, run, catalog);
    const compiled = compileCandidate(run.baseConfig, variant.baseline, variant, catalog, 1000);
    const config = compiled.loopWaitFrames ? compiled.config : compiled.config.replace(/\n\}\n$/, '\n  wait(1);\n}\n');
    return { id: 'c0-' + spec.id, build: 'c0', variant: spec.id, label: spec.label, attacksPerGroup: spec.attacks,
      groups: 4, columbinaQ: spec.columbinaQ, illugaQ: spec.illugaQ, config, configSha256: sha256(config) };
  });
  return writeExperiment(directory, { run, catalog, profile }, {
    experiment: 'zibai-seed', title: '哥伦比娅／兹白／叶洛亚／莉奈娅：中位 DPS 对照', maxSeconds: 300,
    notes: ['User seed: Columbina EQ, Linnea E, Illuga EQ, Zibai E + 4*(N4 E).',
      'All E actions remain mandatory, including Zibai entry and follow-up skills.',
      'A/B/C/D differ only in Q readiness guards; E/F differ from D only in attack count.',
      'All cases keep the same one-frame loop wait, gear and environment; no Flins-specific quality gate.',
      'Human-seeded experiment on a new team; not a blind generalization benchmark.'],
    comparisons: [
      ['a-reference', 'b-columbina-ready', '仅哥伦比娅 Q 可跳过的影响'],
      ['a-reference', 'c-illuga-ready', '仅叶洛亚 Q 可跳过的影响'],
      ['a-reference', 'd-both-ready', '两位辅助 Q 都可跳过的影响'],
      ['b-columbina-ready', 'd-both-ready', '哥伦比娅 Q 可跳过时，叶洛亚 Q 的处理'],
      ['c-illuga-ready', 'd-both-ready', '叶洛亚 Q 可跳过时，哥伦比娅 Q 的处理'],
      ['d-both-ready', 'e-three-attacks', '每组普攻从 4 次减为 3 次'],
      ['d-both-ready', 'f-five-attacks', '每组普攻从 4 次增为 5 次']
    ]
  }, cases);
}

function catalogRoute(manifest) {
  const team = manifest.team === undefined ? ['flins', 'ineffa', 'columbina', 'sucrose'] : manifest.team;
  assert.ok(Array.isArray(team) && team.length > 0 && team.length <= 4);
  assert.equal(new Set(team).size, team.length);
  assert.ok(team.every(name => typeof name === 'string' && /^[a-z][a-z0-9_]*$/.test(name)));
  return '/v1/sim/action-catalog?characters=' + encodeURIComponent(team.join(','));
}

function report(directory, manifest, print = true) {
  const manifestSha256 = sha256(fs.readFileSync(path.join(directory, 'manifest.json')));
  assert.equal(JSON.parse(fs.readFileSync(path.join(directory, 'state.json'))).manifestSha256, manifestSha256);
  const rows = manifest.cases.map(item => {
    const sub = path.join(directory, item.id);
    if (!fs.existsSync(path.join(sub, 'summary.json'))) return { id: item.id, build: item.build, variant: item.variant, label: item.label, status: 'not_collected' };
    const s = JSON.parse(fs.readFileSync(path.join(sub, 'summary.json')));
    assert.equal(s.configSha256, item.configSha256);
    assert.equal(s.simulatorVersion, manifest.simulatorVersion);
    assert.equal(s.iterations, 1000);
    assert.equal(s.durationSeconds, 90);
    assert.equal(s.dpsCrossCheckPassed, true);
    if (manifest.team) assert.deepEqual(s.characters.map(c => c.character).sort(), [...manifest.team].sort(), 'Unexpected result team');
    assert.ok(Number.isFinite(s.statistics.sd));
    const [p25, medianDps, p75] = [s.statistics.q1, s.statistics.q2, s.statistics.q3];
    assert.ok([p25, medianDps, p75].every(value => Number.isFinite(value) && value >= 0), 'Missing DPS quantiles; do not substitute a mean');
    assert.ok(p25 <= medianDps && medianDps <= p75, 'Invalid DPS quantile order');
    for (const c of s.characters) for (const key of ['insufficient_energy', 'skill_cd', 'burst_cd']) {
      assert.ok(Number.isFinite(c.failedActions?.[key]?.mean), 'Missing wait statistics');
    }
    const metricPath = path.join(sub, 'metrics.json');
    const metrics = fs.existsSync(metricPath) ? JSON.parse(fs.readFileSync(metricPath)) : null;
    return { id: item.id, build: item.build, variant: item.variant, label: item.label, status: 'done',
      jobId: s.jobId, medianDps, p25, p75,
      meanDps: s.meanDps, meanStderr: s.statistics.sd / Math.sqrt(s.iterations), warnings: s.warnings,
      energyWaitSeconds: s.characters.reduce((sum, c) => sum + (c.failedActions?.insufficient_energy?.mean || 0), 0),
      cooldownWaitSeconds: s.characters.reduce((sum, c) => sum + (c.failedActions?.skill_cd?.mean || 0) + (c.failedActions?.burst_cd?.mean || 0), 0),
      characters: s.characters.map(c => ({ character: c.character, meanDps: c.meanDps, actions: c.meanActionCounts, waits: c.failedActions })), metrics };
  });
  const comparisons = [];
  const builds = [...new Set(manifest.cases.map(item => item.build))];
  for (const build of builds) {
    for (const [left, right, question] of manifest.comparisons || [
      ['a-forced', 'b-q-ready', '跳过缺能量 Q 是否有益'], ['b-q-ready', 'c-eq-ready', '继续跳过未就绪 E 是否有益'],
      ['b-q-ready', 'd-third-eq', '同次站场第三段 EQ 是否有益'], ['b-q-ready', 'e-five-attacks', '增加普攻次数是否有益']
    ]) {
      const a = rows.find(r => r.build === build && r.variant === left && r.status === 'done');
      const b = rows.find(r => r.build === build && r.variant === right && r.status === 'done');
      if (!a || !b) continue;
      const difference = b.medianDps - a.medianDps;
      comparisons.push({ build, question, from: a.id, to: b.id, metric: 'medianDps', difference,
        percentChange: a.medianDps > 0 ? difference / a.medianDps * 100 : null,
        medianConfidenceInterval: null, significance: 'not_assessed',
        meanComparison: { difference: b.meanDps - a.meanDps, twoCombinedMeanSE: 2 * Math.hypot(a.meanStderr, b.meanStderr) } });
    }
  }
  writeJson(path.join(directory, 'report.json'), {
    manifestSha256, primaryMetric: 'statistics.dps.q2', rows, comparisons,
    rankings: Object.fromEntries(builds.map(build => [build, rows.filter(r => r.build === build && r.status === 'done')
      .sort((a, b) => b.medianDps - a.medianDps).map(r => ({ id: r.id, medianDps: r.medianDps, p25: r.p25, p75: r.p75 }))])),
    caveat: 'Exploratory median comparisons. Quartiles describe simulation spread, not confidence intervals. Mean SE is not median SE. No per-iteration DPS samples were returned; median significance is not assessed. Independently repeat promising results.'
  });
  const lines = ['# ' + (manifest.title || (manifest.experiment === 'sucrose-ready' ? '砂糖 E 条件对照：中位 DPS' : '菲林斯队小规模对照：中位 DPS')), '',
    '每份脚本 1000 次、90 秒。配装和完整动作见 manifest.json 与各方案 config.gcsim。', '',
    '| 方案 | 说明 | 中位 DPS（P50） | P25 | P75 | 平均 DPS | 全队能量等待（平均秒） | 全队 E/Q 冷却等待（平均秒） | 客户端耗时（秒） |',
    '|---|---|---:|---:|---:|---:|---:|---:|---:|'];
  for (const r of rows) {
    lines.push(`| ${r.id} | ${r.label} | ${r.medianDps?.toFixed(2) ?? '未收回'} | ${r.p25?.toFixed(2) ?? '—'} | ${r.p75?.toFixed(2) ?? '—'} | ${r.meanDps?.toFixed(2) ?? '—'} | ${r.energyWaitSeconds?.toFixed(2) ?? '—'} | ${r.cooldownWaitSeconds?.toFixed(2) ?? '—'} | ${r.metrics ? (r.metrics.elapsedMs / 1000).toFixed(2) : '—'} |`);
  }
  lines.push('', '动作次数和等待时间均为模拟均值：', '',
    '| 方案 | 角色 | 普攻次数 | E 次数 | Q 次数 | 能量等待（秒） | E 冷却等待（秒） | Q 冷却等待（秒） |',
    '|---|---|---:|---:|---:|---:|---:|---:|');
  for (const r of rows) for (const c of r.characters || []) lines.push(
    `| ${r.id} | ${manifest.characterNames?.[c.character] || c.character} | ${(c.actions.attack || 0).toFixed(2)} | ${(c.actions.skill || 0).toFixed(2)} | ${(c.actions.burst || 0).toFixed(2)} | ${c.waits.insufficient_energy.mean.toFixed(2)} | ${c.waits.skill_cd.mean.toFixed(2)} | ${c.waits.burst_cd.mean.toFixed(2)} |`);
  if (manifest.experiment === 'sucrose-ready') lines.push('', '0 命用两段 EQ，1 命用三段 EQ；只在相同命座内比较条件策略，不能把两组差值解释为纯命座提升。');
  lines.push('', 'P25–P75 是中间 50% 模拟的 DPS 区间，不是中位数的置信区间。',
    '本轮没有每次迭代的 DPS 原始样本，不能用均值标准误宣称中位数提升显著；小差异需要独立复测。', '');
  fs.writeFileSync(path.join(directory, 'report.md'), lines.join('\n'));
  if (print) console.table(rows.map(r => ({ case: r.id, P50: r.medianDps?.toFixed(2), P25: r.p25?.toFixed(2), P75: r.p75?.toFixed(2), meanDPS: r.meanDps?.toFixed(2),
    energyWait: r.energyWaitSeconds?.toFixed(2), cooldownWait: r.cooldownWaitSeconds?.toFixed(2),
    seconds: r.metrics ? (r.metrics.elapsedMs / 1000).toFixed(2) : undefined, status: r.status })));
  return rows;
}

function validateBudget(manifest) {
  assert.equal(manifest.server, ROOT);
  catalogRoute(manifest);
  assert.ok(Number.isInteger(manifest.maxJobs) && manifest.maxJobs >= 1 && manifest.maxJobs <= 10);
  assert.equal(manifest.cases.length, manifest.maxJobs);
  assert.equal(new Set(manifest.cases.map(item => item.id)).size, manifest.cases.length);
  assert.equal(manifest.iterations, 1000);
  assert.ok(Number.isInteger(manifest.maxSeconds) && manifest.maxSeconds > 0 && manifest.maxSeconds <= MAX_MS / 1000);
  return manifest.maxSeconds * 1000;
}

async function run(directory, manifest) {
  const maxMs = validateBudget(manifest);
  const stateFile = path.join(directory, 'state.json');
  const state = JSON.parse(fs.readFileSync(stateFile));
  assert.equal(state.manifestSha256, sha256(fs.readFileSync(path.join(directory, 'manifest.json'))));
  if (state.usedMs >= maxMs) throw new Error('Experiment time budget exhausted');
  const lock = path.join(directory, 'run.lock');
  fs.writeFileSync(lock, JSON.stringify({ pid: process.pid }), { flag: 'wx' });
  const started = Date.now();
  const deadline = started + maxMs - state.usedMs;
  let currentMetrics;
  const request = async (root, route, data) => {
    const remaining = deadline - Date.now();
    if (remaining <= 0) throw new Error('Experiment time budget exhausted; saved jobs may still be running');
    const before = Date.now();
    const response = await requestJson(root, route, data, { timeoutMs: Math.min(20000, remaining) });
    if (currentMetrics) currentMetrics.requests.push({ method: data ? 'POST' : 'GET', elapsedMs: Date.now() - before, status: response.status });
    return response;
  };
  try {
    const live = await request(ROOT, catalogRoute(manifest));
    assert.equal(live.simulatorVersion, manifest.simulatorVersion, 'Engine changed; do not mix scores');
    assert.equal(live.catalogVersion, manifest.catalogVersion, 'Catalog changed; prepare a new probe');
    for (const item of manifest.cases) {
      assert.match(item.id, /^[a-z0-9-]+$/);
      const sub = path.join(directory, item.id);
      assert.equal(item.configSha256, sha256(item.config));
      assert.equal(fs.readFileSync(path.join(sub, 'config.gcsim'), 'utf8'), item.config);
      if (fs.existsSync(path.join(sub, 'summary.json'))) continue;
      const caseStarted = Date.now();
      currentMetrics = { startedAt: new Date().toISOString(), requests: [] };
      const jobPath = path.join(sub, 'job.json');
      if (!fs.existsSync(jobPath)) {
        if (state.submitted >= manifest.maxJobs || Date.now() >= deadline) throw new Error('Experiment budget exhausted');
        state.submitted += 1;
        writeJson(stateFile, state);
        const job = await submitSimulation(sub, ROOT, item.config, request);
        console.log(`${item.id} submitted ${job.jobId}`);
      } else {
        const job = JSON.parse(fs.readFileSync(jobPath));
        assert.equal(job.server, ROOT);
        assert.equal(job.configSha256, item.configSha256);
        if (!job.jobId || job.status === 'error') throw new Error('Existing submission must be checked; no automatic resubmission');
      }
      const summary = await pollSimulation(sub, { wait: true, request, timeoutMs: Math.max(1, deadline - Date.now()) });
      currentMetrics.elapsedMs = Date.now() - caseStarted;
      writeJson(path.join(sub, 'metrics.json'), currentMetrics);
      currentMetrics = null;
      console.log(`${item.id}: P50=${summary.statistics.q2?.toFixed(2)}, meanDPS=${summary.meanDps.toFixed(2)}, iterations=${summary.iterations}, elapsed=${Date.now() - caseStarted}ms`);
      report(directory, manifest, false); // Check metadata immediately, not only at the end of the batch.
    }
  } finally {
    state.usedMs += Date.now() - started;
    writeJson(stateFile, state);
    fs.unlinkSync(lock);
  }
}

async function main() {
  const [command, directory, source, catalogPath] = process.argv.slice(2);
  if (!directory || !['prepare', 'prepare-sucrose', 'prepare-zibai', 'run', 'report'].includes(command)) throw new Error('Usage: prepare <new-dir> <old-search-dir> | prepare-sucrose <new-dir> <completed-probe-dir> | prepare-zibai <new-dir> <build-dir> <catalog.json> | run <probe-dir> | report <probe-dir>');
  if (command === 'prepare') return prepare(source, directory);
  if (command === 'prepare-sucrose') return prepareSucrose(source, directory);
  if (command === 'prepare-zibai') return prepareZibai(source, catalogPath, directory);
  const manifest = JSON.parse(fs.readFileSync(path.join(directory, 'manifest.json')));
  if (command === 'run') await run(directory, manifest);
  report(directory, manifest);
}
if (require.main === module) main().catch(e => { console.error(e); process.exitCode = 1; });
module.exports = { report, guardSucrose, prepareSucrose, prepareZibai, validateBudget, catalogRoute };
