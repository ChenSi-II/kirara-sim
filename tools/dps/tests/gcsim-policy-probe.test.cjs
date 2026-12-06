const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { test } = require('node:test');
const { report, guardSucrose, prepareSucrose, prepareZibai, validateBudget, catalogRoute } = require('../scripts/gcsim-policy-probe.cjs');
const { sha256 } = require('../scripts/lib/gcsim-default-build.cjs');

function fixture() {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'ysin-median-probe-'));
  const cases = ['a-forced', 'b-q-ready'].map((variant, index) => ({
    id: 'c0-' + variant, build: 'c0', variant, label: variant, configSha256: 'fixture-' + index
  }));
  const manifest = { simulatorVersion: 'fixture-engine', cases };
  fs.writeFileSync(path.join(directory, 'manifest.json'), JSON.stringify(manifest));
  fs.writeFileSync(path.join(directory, 'state.json'), JSON.stringify({ manifestSha256: sha256(fs.readFileSync(path.join(directory, 'manifest.json'))) }));
  for (const [index, item] of cases.entries()) {
    const sub = path.join(directory, item.id);
    fs.mkdirSync(sub);
    // Mean and median deliberately prefer opposite candidates.
    fs.writeFileSync(path.join(sub, 'summary.json'), JSON.stringify({
      configSha256: item.configSha256, simulatorVersion: manifest.simulatorVersion,
      iterations: 1000, durationSeconds: 90, dpsCrossCheckPassed: true,
      meanDps: index === 0 ? 120 : 100,
      statistics: { sd: 10, q1: 80, q2: index === 0 ? 90 : 105, q3: 130 },
      characters: [{ character: 'sucrose', meanActionCounts: { skill: 5 },
        failedActions: { insufficient_energy: { mean: 0 }, skill_cd: { mean: 1 }, burst_cd: { mean: 0 } } }]
    }));
  }
  return { directory, manifest };
}

test('median ranking and differences stay distinct from mean ranking and mean uncertainty', () => {
  const { directory, manifest } = fixture();
  try {
    const source = path.join(directory, manifest.cases[0].id, 'summary.json');
    const original = fs.readFileSync(source, 'utf8');
    report(directory, manifest, false);
    const result = JSON.parse(fs.readFileSync(path.join(directory, 'report.json')));
    assert.equal(result.primaryMetric, 'statistics.dps.q2');
    assert.equal(result.rankings.c0[0].id, 'c0-b-q-ready');
    const comparison = result.comparisons[0];
    assert.equal(comparison.difference, 15);
    assert.equal(comparison.meanComparison.difference, -20);
    assert.equal(comparison.significance, 'not_assessed');
    assert.equal(comparison.medianConfidenceInterval, null);
    assert.equal(comparison.exceedsTwoSE, undefined);
    assert.equal(fs.readFileSync(source, 'utf8'), original);
    assert.match(fs.readFileSync(path.join(directory, 'report.md'), 'utf8'), /不是中位数的置信区间/);
  } finally { fs.rmSync(directory, { recursive: true }); }
});

test('missing or inconsistent quantiles never silently fall back to a mean', () => {
  for (const mutate of [s => { delete s.statistics.q2; }, s => { s.statistics.q2 = 140; }]) {
    const { directory, manifest } = fixture();
    try {
      const source = path.join(directory, manifest.cases[0].id, 'summary.json');
      const summary = JSON.parse(fs.readFileSync(source));
      mutate(summary);
      fs.writeFileSync(source, JSON.stringify(summary));
      assert.throws(() => report(directory, manifest, false), /quantile/);
      assert.equal(fs.existsSync(path.join(directory, 'report.json')), false);
    } finally { fs.rmSync(directory, { recursive: true }); }
  }
});

function seedScript(bursts) {
  const lines = ['options iteration=1000 duration=90 swap_delay=12;',
    'sucrose add weapon="sacrificialfragments" refine=5 lvl=90/90;',
    'active ineffa;', 'while 1 {', '  ineffa skill;', '  if .ineffa.burst.ready {', '    ineffa burst;', '  }',
    '  columbina skill;', '  if .columbina.burst.ready {', '    columbina burst;', '  }',
    '  sucrose skill;', '  flins skill, skill;'];
  for (let i = 0; i < bursts; i += 1) {
    if (i) lines.push('  flins attack, attack, attack, skill;');
    lines.push('  if .flins.burst.ready {', '    flins burst;', '  }');
  }
  return lines.concat(['  sucrose skill;', '  wait(1);', '}', '']).join('\n');
}

test('only the requested Sucrose visits receive guards, with other actions and timing preserved', () => {
  const config = seedScript(2);
  assert.equal(guardSucrose(config, 'none'), config);
  for (const [mode, expectedCount] of [['tail', 1], ['both', 2]]) {
    const result = guardSucrose(config, mode);
    assert.equal((result.match(/if \.sucrose\.skill\.ready/g) || []).length, expectedCount);
    const restored = result.replace(/  if \.sucrose\.skill\.ready \{\n    sucrose skill;\n  \}/g, '  sucrose skill;');
    assert.equal(restored, config);
    assert.doesNotMatch(result, /if \.(flins|ineffa|columbina)\.skill\.ready/);
    if (mode === 'tail') assert.match(result, /\n  sucrose skill;\n  flins skill, skill;/);
  }
  assert.throws(() => guardSucrose(config, 'all'), /Unknown/);
  assert.throws(() => guardSucrose(config.replace('  sucrose skill;\n', ''), 'tail'), /exactly two/);
});

test('prepare creates six new jobs from completed seeds and reports the correct fresh-control comparisons', () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'ysin-sucrose-probe-'));
  const output = path.join(directory, 'next');
  try {
    const sourceCases = [
      { id: 'c0-b-q-ready', config: seedScript(2), attacksPerGap: 3 },
      { id: 'flins-c1-d-third-eq', config: seedScript(3), attacksPerGap: 3 }
    ].map(item => ({ ...item, configSha256: sha256(item.config) }));
    const sourceManifest = { server: 'https://caomao.wiki', simulatorVersion: 'fixture-engine', catalogVersion: 'fixture-catalog', cases: sourceCases };
    fs.writeFileSync(path.join(directory, 'manifest.json'), JSON.stringify(sourceManifest));
    fs.writeFileSync(path.join(directory, 'state.json'), JSON.stringify({ submitted: 10,
      manifestSha256: sha256(fs.readFileSync(path.join(directory, 'manifest.json'))) }));
    fs.writeFileSync(path.join(directory, 'source.json'), JSON.stringify({ catalog: { simulatorVersion: 'fixture-engine', catalogVersion: 'fixture-catalog' } }));
    for (const item of sourceCases) {
      const sub = path.join(directory, item.id);
      fs.mkdirSync(sub);
      fs.writeFileSync(path.join(sub, 'config.gcsim'), item.config);
      fs.writeFileSync(path.join(sub, 'summary.json'), JSON.stringify({ configSha256: item.configSha256,
        simulatorVersion: 'fixture-engine', iterations: 1000, durationSeconds: 90, dpsCrossCheckPassed: true,
        statistics: { q2: 123456 } }));
    }
    const previousState = fs.readFileSync(path.join(directory, 'state.json'), 'utf8');
    const manifest = prepareSucrose(directory, output);
    assert.equal(manifest.cases.length, 6);
    assert.equal(manifest.maxJobs, 6);
    assert.equal(manifest.maxSeconds, 300);
    assert.equal(manifest.iterations, 1000);
    assert.equal(validateBudget(manifest), 300000);
    assert.equal(JSON.parse(fs.readFileSync(path.join(output, 'state.json'))).submitted, 0);
    assert.equal(fs.readFileSync(path.join(directory, 'state.json'), 'utf8'), previousState);
    assert.throws(() => prepareSucrose(directory, output), /EEXIST/);
    for (const item of manifest.cases) {
      assert.equal(fs.existsSync(path.join(output, item.id, 'job.json')), false);
      assert.equal(fs.existsSync(path.join(output, item.id, 'summary.json')), false);
      const original = sourceCases.find(seed => seed.id === item.sourceId);
      assert.equal(item.sourceConfigSha256, original.configSha256);
      if (item.variant === 'a-control') assert.equal(item.config, original.config);
      assert.equal(item.flinsBurstAttemptsPerLoop, item.build === 'c0' ? 2 : 3);
    }
    assert.ok(report(output, manifest, false).every(row => row.status === 'not_collected'));
    for (const [index, item] of manifest.cases.entries()) {
      fs.writeFileSync(path.join(output, item.id, 'summary.json'), JSON.stringify({
        configSha256: item.configSha256, simulatorVersion: 'fixture-engine', iterations: 1000,
        durationSeconds: 90, dpsCrossCheckPassed: true, meanDps: 100, statistics: { sd: 10, q1: 80, q2: 100 + index, q3: 130 },
        characters: [{ character: 'sucrose', meanActionCounts: { skill: 5 },
          failedActions: { insufficient_energy: { mean: 0 }, skill_cd: { mean: 1 }, burst_cd: { mean: 0 } } }]
      }));
    }
    report(output, manifest, false);
    const result = JSON.parse(fs.readFileSync(path.join(output, 'report.json')));
    assert.equal(result.comparisons.length, 6);
    assert.deepEqual(result.comparisons.map(c => c.difference), [1, 2, 1, 1, 2, 1]);
    assert.ok(result.comparisons.every(c => c.from.startsWith(c.build + '-') && c.to.startsWith(c.build + '-')));
    assert.equal(result.rankings.c0[0].id, 'c0-c-both-ready');
  } finally { fs.rmSync(directory, { recursive: true }); }
});

test('task and time limits accept the old ten-job and new six-job probes without allowing budget expansion', () => {
  const manifest = { server: 'https://caomao.wiki', iterations: 1000, maxJobs: 6, maxSeconds: 300,
    cases: Array.from({ length: 6 }, (_, i) => ({ id: 'case-' + i })) };
  assert.equal(validateBudget(manifest), 300000);
  assert.equal(validateBudget({ ...manifest, maxJobs: 10, maxSeconds: 600,
    cases: Array.from({ length: 10 }, (_, i) => ({ id: 'case-' + i })) }), 600000);
  for (const mutate of [m => { m.maxJobs = 11; }, m => { m.maxJobs = 5; }, m => { m.maxSeconds = 601; },
    m => { m.maxSeconds = 0; }, m => { m.iterations = 20; }, m => { m.cases[0].id = m.cases[1].id; }]) {
    const changed = JSON.parse(JSON.stringify(manifest));
    mutate(changed);
    assert.throws(() => validateBudget(changed));
  }
});

test('catalog requests use the prepared team and reject malformed or duplicate names', () => {
  assert.equal(catalogRoute({ team: ['columbina', 'zibai', 'illuga', 'linnea'] }),
    '/v1/sim/action-catalog?characters=columbina%2Czibai%2Cilluga%2Clinnea');
  assert.match(catalogRoute({}), /flins%2Cineffa/);
  for (const team of [[], ['zibai', 'zibai'], ['zibai&characters=flins'], [''], null]) {
    assert.throws(() => catalogRoute({ team }));
  }
});

test('Zibai probe preserves the user rotation, isolates Q policies, and reports only the new team', () => {
  const { createDefaultBuildRuntime } = require('../scripts/lib/default-build-runtime.cjs');
  const { generateDefaultTeam } = require('../scripts/lib/gcsim-default-build.cjs');
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'ysin-zibai-probe-'));
  try {
    const generated = generateDefaultTeam(createDefaultBuildRuntime(), {
      team: ['哥伦比娅', '兹白', '叶洛亚', '莉奈娅'], iterations: 1000
    });
    const build = path.join(directory, 'build');
    fs.mkdirSync(build);
    fs.writeFileSync(path.join(build, 'run.json'), JSON.stringify(generated));
    fs.writeFileSync(path.join(build, 'base.gcsim'), generated.baseConfig);
    const team = generated.characters.map(c => c.gcsimName);
    const catalog = { schemaVersion: 1, catalogVersion: 'fixture-catalog', simulatorVersion: 'fixture-engine',
      characters: team.map(character => ({ character, supported: true,
        actions: ['attack', 'skill', 'burst'].map(action => ({ key: action, action, label: action })) })) };
    const catalogPath = path.join(directory, 'catalog.json');
    fs.writeFileSync(catalogPath, JSON.stringify(catalog));
    const output = path.join(directory, 'probe');
    const manifest = prepareZibai(build, catalogPath, output);
    assert.deepEqual(manifest.team, team);
    assert.equal(manifest.cases.length, 6);
    assert.equal(validateBudget(manifest), 300000);
    const actions = config => config.split('while 1 {')[1].split('\n').flatMap(line => {
      const match = line.trim().match(/^(columbina|linnea|illuga|zibai) (.+);$/);
      return match ? match[2].split(',').map(action => [match[1], action.trim()]) : [];
    });
    const reference = actions(manifest.cases[0].config);
    assert.deepEqual(reference.slice(0, 5), [['columbina', 'skill'], ['columbina', 'burst'],
      ['linnea', 'skill'], ['illuga', 'skill'], ['illuga', 'burst']]);
    assert.deepEqual(reference.slice(5), [['zibai', 'skill'], ...Array.from({ length: 4 }, () => [
      ...Array.from({ length: 4 }, () => ['zibai', 'attack']), ['zibai', 'skill']
    ]).flat()]);
    for (const [index, item] of manifest.cases.entries()) {
      const tokens = actions(item.config);
      assert.ok(item.config.startsWith(generated.baseConfig));
      assert.doesNotMatch(item.config, /if \.[a-z]+\.skill\.ready/);
      assert.match(item.config, /active columbina;/);
      assert.equal((item.config.match(/wait\(1\);/g) || []).length, 1);
      assert.equal(tokens.filter(([c, a]) => c === 'zibai' && a === 'skill').length, 5);
      assert.equal(tokens.filter(([c, a]) => c === 'zibai' && a === 'burst').length, 0);
      assert.equal(tokens.filter(([c, a]) => c === 'zibai' && a === 'attack').length, 4 * item.attacksPerGroup);
      assert.equal(item.config.includes('if .columbina.burst.ready'), item.columbinaQ === 'ready');
      assert.equal(item.config.includes('if .illuga.burst.ready'), item.illugaQ === 'ready');
      if (index < 4) assert.deepEqual(tokens, reference);
      assert.equal(fs.existsSync(path.join(output, item.id, 'job.json')), false);
      fs.writeFileSync(path.join(output, item.id, 'summary.json'), JSON.stringify({
        configSha256: item.configSha256, simulatorVersion: catalog.simulatorVersion, iterations: 1000,
        durationSeconds: 90, dpsCrossCheckPassed: true, meanDps: 100, statistics: { sd: 10, q1: 80, q2: 100 + index, q3: 130 },
        characters: team.map(character => ({ character, meanActionCounts: { skill: 5, attack: character === 'zibai' ? 16 : 0, burst: 1 },
          failedActions: { insufficient_energy: { mean: 0 }, skill_cd: { mean: 1 }, burst_cd: { mean: 0 } } }))
      }));
    }
    report(output, manifest, false);
    const markdown = fs.readFileSync(path.join(output, 'report.md'), 'utf8');
    assert.match(markdown, /叶洛亚/);
    assert.match(markdown, /兹白/);
    assert.doesNotMatch(markdown, /砂糖|菲林斯|祭礼残章/);
    assert.equal(JSON.parse(fs.readFileSync(path.join(output, 'report.json'))).comparisons.length, 7);
    const badSummaryPath = path.join(output, manifest.cases[0].id, 'summary.json');
    const bad = JSON.parse(fs.readFileSync(badSummaryPath));
    bad.characters[0].character = 'flins';
    fs.writeFileSync(badSummaryPath, JSON.stringify(bad));
    assert.throws(() => report(output, manifest, false), /Unexpected result team/);
    catalog.characters[3].supported = false;
    fs.writeFileSync(catalogPath, JSON.stringify(catalog));
    assert.throws(() => prepareZibai(build, catalogPath, path.join(directory, 'unsupported')), /不支持/);
    assert.equal(fs.existsSync(path.join(directory, 'unsupported')), false);
  } finally { fs.rmSync(directory, { recursive: true }); }
});
