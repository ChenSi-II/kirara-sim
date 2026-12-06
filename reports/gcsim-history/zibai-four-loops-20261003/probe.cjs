#!/usr/bin/env node
// One bounded comparison: unchanged 90 s, equivalent 90 s stop mode, four full loops.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { sha256 } = require('../../../tools/dps/scripts/lib/gcsim-default-build.cjs');
const { requestJson, submitSimulation, pollSimulation, writeJson } = require('../../../tools/dps/scripts/lib/gcsim-remote.cjs');
const ROOT = __dirname;
const SOURCE = path.resolve(ROOT, '../damage-recheck-v2-20260929/zibai-b');
const TEAM = ['columbina', 'zibai', 'illuga', 'linnea'];
const NAMES = { columbina: '哥伦比娅', zibai: '兹白', illuga: '叶洛亚', linnea: '莉奈娅' };

function makeConfigs(original) {
  assert.match(original, /^options iteration=1000 duration=90 swap_delay=12;/);
  assert.equal((original.match(/while 1 \{/g) || []).length, 1);
  assert.match(original, /particle_threshold=250000 particle_drop_count=1;/);
  // The old duration-mode result has no hp_drop energy. In this engine snapshot,
  // enabling target HP would activate those drops, so disable them in BOTH HP cases.
  const hp = original.replace('target lvl=100 ', 'target lvl=100 hp=1000000000000 ')
    .replace('particle_drop_count=1;', 'particle_drop_count=0;');
  const deadline = frames => `set_on_tick(fn() {\n  if f() >= ${frames} {\n    kill_target(1);\n  }\n});\n\n`;
  const mode90 = hp.replace('while 1 {', deadline(5400) + 'while 1 {');
  const four = hp.replace('duration=90 ', '')
    .replace('while 1 {', deadline(10800) + 'for let cycle = 0; cycle < 4; cycle = cycle + 1 {');
  return [original, mode90, four];
}

function hpEnergy(raw) {
  return raw.statistics.total_source_energy.map(row => row.sources?.hp_drop?.mean || 0);
}

function prepare(catalogFile) {
  assert.ok(!fs.existsSync(path.join(ROOT, 'manifest.json')), 'Already prepared');
  const original = fs.readFileSync(path.join(SOURCE, 'config.gcsim'), 'utf8');
  const historical = JSON.parse(fs.readFileSync(path.join(SOURCE, 'result.json')));
  assert.equal(historical.config_file.trimEnd(), original.trimEnd());
  assert.ok(hpEnergy(historical).every(x => x === 0), 'Historical enemy drops are not zero');
  const catalog = JSON.parse(fs.readFileSync(catalogFile));
  assert.equal(catalog.simulatorVersion, historical.sim_version, 'Engine differs from reference');
  assert.deepEqual(catalog.characters.map(c => c.character), TEAM);
  assert.ok(catalog.characters.every(c => c.supported));
  const configs = makeConfigs(original);
  const cases = [
    { id: 'original-90s', label: '原模式 90 秒', seconds: 90 },
    { id: 'stopmode-90s', label: '结束模式校验：90 秒', seconds: 90 },
    { id: 'four-loops', label: '完整 4 轮后结束', loops: 4 }
  ].map((item, index) => ({ ...item, configSha256: sha256(configs[index]) }));
  for (let i = 0; i < cases.length; i++) {
    const dir = path.join(ROOT, cases[i].id);
    fs.mkdirSync(dir);
    fs.writeFileSync(path.join(dir, 'config.gcsim'), configs[i]);
  }
  writeJson(path.join(ROOT, 'manifest.json'), {
    schemaVersion: 1, server: 'https://caomao.wiki', iterations: 1000,
    maxJobs: 3, maxSeconds: 300, requiredEngine: catalog.simulatorVersion,
    catalogVersion: catalog.catalogVersion, team: TEAM, createdAt: new Date().toISOString(),
    historicalResultSha256: sha256(fs.readFileSync(path.join(SOURCE, 'result.json'))),
    historicalMedianDps: historical.statistics.dps.q2,
    semantics: 'Same B rotation/build. HP mode stops when finite program ends. HP drops disabled to match observed zero drops in original duration mode. 90 s HP control checks equivalence. Final E has landed at queue boundary; no extra summon-damage tail or cooldown wait. Four-loop safety cutoff 180 s is a failure, not success.',
    cases
  });
  fs.writeFileSync(path.join(ROOT, 'README.md'), [
    '# 兹白队 B：90 秒与完整 4 轮', '',
    '固定原 B 配装和动作：哥伦比娅 E、Q 就绪才放 → 莉奈娅 E → 叶洛亚 EQ → 兹白 E + 4×(4A E)。各 1000 次，中位 DPS 为主。', '',
    '普通模式中脚本结束仍会运行到 duration；设置 target hp 后，有限脚本结束会停止。给目标 10^12 HP 防止提前击杀，不增加防御或抗性。',
    '本地引擎原模式实际没有 hp_drop（历史结果已核对）。HP 模式会启用该掉球，因此两份 HP 模式把 particle_drop_count 设为 0，保持原来的实际能量来源；另跑同样 90 秒的 HP 模式作桥接校验。',
    '四轮结束于末次 E 的可衔接边界及原有 wait(1) 后，最后一击已落地；不额外等召唤物打完或等下一轮 CD。180 秒仅是通过 tick 回调实现的故障截止，触及时报告失败。', '',
    '完整四轮应有：哥伦比娅 E 4 次、莉奈娅 E 4 次、叶洛亚 E/Q 各 4 次、兹白 A 64 次、E 20 次。灵驹飞踏两段的实际命中次数另外核对；同一个 E 指令会按角色状态执行启动或派生，不能预设每批都打满 16 次派生。', '',
    `运行：\`node ${path.join(ROOT, 'probe.cjs')} run\``,
    `看结果：\`node ${path.join(ROOT, 'probe.cjs')} report\``, '',
    '最多 3 个任务，串行，累计本地等待 300 秒；已提交任务用 jobId 续查，不自动重发未知 POST。'
  ].join('\n') + '\n');
  console.log('Prepared 3 cases; no simulations submitted.');
}

function readManifest() {
  const bytes = fs.readFileSync(path.join(ROOT, 'manifest.json'));
  const manifest = JSON.parse(bytes);
  assert.equal(manifest.server, 'https://caomao.wiki');
  assert.equal(manifest.cases.length, 3);
  assert.equal(manifest.iterations, 1000);
  return { manifest, manifestHash: sha256(bytes) };
}

function inspect(raw, item, manifest) {
  const config = fs.readFileSync(path.join(ROOT, item.id, 'config.gcsim'), 'utf8');
  assert.equal(sha256(config), item.configSha256);
  assert.equal(raw.config_file.trimEnd(), config.trimEnd());
  assert.equal(raw.sim_version, manifest.requiredEngine, 'Returned engine mismatch');
  assert.deepEqual(raw.character_details.map(c => c.name), TEAM);
  const s = raw.statistics;
  assert.equal(s.iterations, 1000);
  assert.ok(Number.isFinite(s.dps.q2) && s.dps.q2 > 0);
  assert.ok(s.duration.min > 0 && s.duration.max < 180, 'Safety cutoff reached');
  assert.ok(hpEnergy(raw).every(x => x === 0), 'Unexpected hp_drop energy; comparison invalid');
  if (item.seconds) {
    assert.equal(s.duration.min, 90);
    assert.equal(s.duration.max, 90);
    assert.ok(Math.abs(s.total_damage.mean / 90 - s.dps.mean) < .01);
  }
  if (item.loops) {
    assert.equal(raw.simulator_settings.damage_mode, true);
    const expectations = { columbina: { skill: 4 }, linnea: { skill: 4 },
      illuga: { skill: 4, burst: 4 }, zibai: { skill: 20, attack: 64 } };
    for (const [name, counts] of Object.entries(expectations)) {
      const row = s.character_actions[TEAM.indexOf(name)].sources;
      for (const [action, count] of Object.entries(counts)) {
        assert.equal(row[action].min, count, `${name} ${action} minimum: incomplete loops`);
        assert.equal(row[action].max, count, `${name} ${action} maximum: extra loops`);
      }
    }
    // Four program iterations do not guarantee sixteen strides: skill dispatch
    // also depends on whether the lunar-phase state is still active. Preserve
    // that existing rotation behavior and report shortfalls, rather than silently
    // changing the rotation to enforce a hit count.
    const first = s.source_damage_instances[1].sources["Spirit Steed's Stride 1"];
    const second = s.source_damage_instances[1].sources["Spirit Steed's Stride 2"];
    assert.ok(first.min >= 0 && first.max <= 16);
    assert.equal(first.min, second.min, 'Stride hit segments disagree');
    assert.equal(first.max, second.max, 'Stride hit segments disagree');
    assert.ok(Math.abs(first.mean - second.mean) < 1e-8, 'Stride hit segments disagree');
  }
  return { id: item.id, label: item.label, engine: raw.sim_version,
    buildDate: raw.build_date, modified: raw.modified, medianDps: s.dps.q2,
    meanDps: s.dps.mean, p25: s.dps.q1, p75: s.dps.q3,
    duration: s.duration, meanTotalDamage: s.total_damage.mean,
    hpEnergy: hpEnergy(raw), characters: TEAM.map((name, i) => ({
      name, actions: s.character_actions[i].sources, waits: s.failed_actions[i],
      meanDps: s.character_dps[i].mean
    })), strideHits: s.source_damage_instances[1].sources["Spirit Steed's Stride 2"] };
}

function report() {
  const { manifest, manifestHash } = readManifest();
  const rows = manifest.cases.flatMap(item => {
    const file = path.join(ROOT, item.id, 'result.json');
    return fs.existsSync(file) ? [inspect(JSON.parse(fs.readFileSync(file)), item, manifest)] : [];
  });
  const builds = new Set(rows.map(r => `${r.engine}/${r.buildDate}/${r.modified}`));
  assert.ok(builds.size <= 1, 'Mixed engine builds; do not compare');
  const baseline = rows.find(r => r.id === 'original-90s');
  const bridge = rows.find(r => r.id === 'stopmode-90s');
  const four = rows.find(r => r.id === 'four-loops');
  const change = (a, b) => a && b ? (b.medianDps / a.medianDps - 1) * 100 : null;
  const comparison = { originalToBridgePercent: change(baseline, bridge),
    originalToFourPercent: change(baseline, four), bridgeToFourPercent: change(bridge, four) };
  const lines = ['# 兹白队 B：90 秒与完整 4 轮', '',
    '所有评分均为 1000 次。中位 DPS 直接采用每次模拟伤害/实际时长的 P50；可变时长不使用平均伤害/平均时间替代。', '',
    '| 方案 | 中位 DPS | 相比本轮原 90 秒 | 平均时长(s) | 时长范围(s) | 平均总伤害 |',
    '|---|---:|---:|---:|---:|---:|'];
  for (const r of rows) lines.push(`| ${r.label} | ${r.medianDps.toFixed(2)} | ${change(baseline, r)?.toFixed(3) ?? '—'}% | ${r.duration.mean.toFixed(3)} | ${r.duration.min.toFixed(3)}–${r.duration.max.toFixed(3)} | ${r.meanTotalDamage.toFixed(2)} |`);
  lines.push('', '## 实际动作次数（1000 次模拟均值）', '',
    '| 方案 | 哥伦比娅 E/Q | 莉奈娅 E | 叶洛亚 E/Q | 兹白 A/E | 灵驹飞踏第二段命中 |',
    '|---|---:|---:|---:|---:|---:|');
  for (const r of rows) {
    const count = (name, a) => (r.characters.find(c => c.name === name).actions[a]?.mean || 0).toFixed(3);
    lines.push(`| ${r.label} | ${count('columbina','skill')}/${count('columbina','burst')} | ${count('linnea','skill')} | ${count('illuga','skill')}/${count('illuga','burst')} | ${count('zibai','attack')}/${count('zibai','skill')} | ${r.strideHits.mean.toFixed(3)} |`);
  }
  lines.push('', '## 说明', '',
    '四轮方案通过逐次动作次数校验。灵驹飞踏命中另行统计，不能由 20 次 E 推定每次均打满 16 次派生；结束后不追加召唤物尾伤。',
    'HP 模式的两份脚本关闭敌人掉球，以匹配原模式实际的零掉球；同模式 90 秒对照用于检查切换结束模式是否引入变化。',
    '这是独立随机批次；小幅差异不作显著性结论，P25/P75 不作为中位数置信区间。');
  if (comparison.originalToBridgePercent !== null && Math.abs(comparison.originalToBridgePercent) > 1) {
    lines.push('', '**结束模式 90 秒对照差异超过 1%，需检查模式影响；1% 仅为诊断阈值，不是统计显著性标准。**');
  }
  if (four && four.strideHits.min < 16) {
    lines.push('', `**四轮指令完整，但灵驹飞踏第二段实际为 ${four.strideHits.min}–${four.strideHits.max} 次，平均 ${four.strideHits.mean.toFixed(3)} 次。** 同一个 skill 指令按状态分支，因此指令次数不等于派生命中次数。`);
    if (four.strideHits.min === 15 && four.strideHits.max === 16) {
      lines.push(`本批约 ${((16 - four.strideHits.mean) * 100).toFixed(1)}% 的模拟只有 15 次派生命中；原因需要逐帧日志进一步定位，不据此断言末击被结束条件截断。`);
    }
  }
  if (rows.length) lines.push('', `本轮构建：${[...builds][0]}；历史新版 90 秒中位 DPS：${manifest.historicalMedianDps.toFixed(2)}。`);
  writeJson(path.join(ROOT, 'report.json'), { manifestHash, complete: rows.length === 3, comparison, rows });
  fs.writeFileSync(path.join(ROOT, 'report.md'), lines.join('\n') + '\n');
  console.table(rows.map(r => ({ case: r.id, medianDps: r.medianDps.toFixed(2),
    meanSeconds: r.duration.mean.toFixed(3), changePercent: change(baseline, r)?.toFixed(3) })));
  return { rows, comparison };
}

async function run() {
  const { manifest, manifestHash } = readManifest();
  const stateFile = path.join(ROOT, 'state.json');
  const state = fs.existsSync(stateFile) ? JSON.parse(fs.readFileSync(stateFile)) : { manifestHash, usedMs: 0 };
  assert.equal(state.manifestHash, manifestHash);
  const started = Date.now();
  const deadline = started + manifest.maxSeconds * 1000 - state.usedMs;
  const lock = path.join(ROOT, 'run.lock');
  fs.writeFileSync(lock, JSON.stringify({ pid: process.pid, startedAt: new Date().toISOString() }), { flag: 'wx' });
  const request = (root, route, data) => {
    assert.ok(Date.now() < deadline, 'Cumulative time budget exhausted');
    return requestJson(root, route, data, { timeoutMs: Math.min(20000, deadline - Date.now()) });
  };
  try {
    for (const item of manifest.cases) {
      const dir = path.join(ROOT, item.id);
      if (fs.existsSync(path.join(dir, 'result.json'))) {
        inspect(JSON.parse(fs.readFileSync(path.join(dir, 'result.json'))), item, manifest);
        continue;
      }
      const config = fs.readFileSync(path.join(dir, 'config.gcsim'), 'utf8');
      assert.equal(sha256(config), item.configSha256);
      const live = await request(manifest.server, '/v1/sim/action-catalog?characters=' + TEAM.join(','));
      assert.equal(live.simulatorVersion, manifest.requiredEngine);
      assert.equal(live.catalogVersion, manifest.catalogVersion);
      assert.ok(live.characters.every(c => c.supported));
      writeJson(path.join(dir, 'catalog-at-submit.json'), live);
      const jobFile = path.join(dir, 'job.json');
      if (!fs.existsSync(jobFile)) {
        const job = await submitSimulation(dir, manifest.server, config, request);
        console.log(`${item.id}: submitted ${job.jobId}`);
      } else {
        const job = JSON.parse(fs.readFileSync(jobFile));
        assert.ok(job.jobId, 'Unknown submission; do not resubmit');
        assert.equal(job.server, manifest.server);
        assert.equal(job.configSha256, item.configSha256);
      }
      await pollSimulation(dir, { wait: true, request, timeoutMs: Math.max(1, deadline - Date.now()) });
      report();
    }
    report();
  } finally {
    state.usedMs += Date.now() - started;
    writeJson(stateFile, state);
    fs.unlinkSync(lock);
  }
}

if (require.main === module) {
  const command = process.argv[2];
  Promise.resolve().then(() => {
    if (command === 'prepare') return prepare(process.argv[3]);
    if (command === 'run') return run();
    if (command === 'report') return report();
    throw new Error('Usage: node probe.cjs prepare <catalog.json>|run|report');
  }).catch(error => { console.error(error.stack); process.exitCode = 1; });
}
module.exports = { makeConfigs, inspect };
