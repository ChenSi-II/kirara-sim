const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { sha256 } = require('../../../tools/dps/scripts/lib/gcsim-default-build.cjs');
const { requestJson, submitSimulation, pollSimulation, writeJson } = require('../../../tools/dps/scripts/lib/gcsim-remote.cjs');
const manifestFile = path.join(__dirname, 'manifest.json');
const manifest = JSON.parse(fs.readFileSync(manifestFile));
const manifestHash = sha256(fs.readFileSync(manifestFile));
const change = (before, after) => before === 0 ? null : (after / before - 1) * 100;

function inspect(raw, item) {
  assert.equal(raw.config_file.trimEnd(), fs.readFileSync(path.join(__dirname, item.id, 'config.gcsim'), 'utf8').trimEnd());
  assert.deepEqual(raw.character_details.map(c => c.name), item.team);
  assert.equal(raw.statistics.iterations, 1000);
  assert.equal(raw.statistics.duration.min, 90);
  assert.equal(raw.statistics.duration.max, 90);
  assert.ok(Number.isFinite(raw.statistics.dps.q2));
  const sources = [];
  for (const [i, char] of raw.character_details.entries()) {
    for (const [source, value] of Object.entries(raw.statistics.source_dps[i].sources)) {
      const hitRecord = raw.statistics.source_damage_instances?.[i]?.sources?.[source];
      const hits = hitRecord?.mean ?? null;
      // The engine omits damage-instance records for zero-damage abilities,
      // e.g. Flins' Arcane Light. Missing counts are unknown, not fabricated zeroes.
      assert.ok(hits === null ? value.mean === 0 : Number.isFinite(hits) && hits >= 0,
        'Missing/invalid hit count for nonzero damage: ' + char.name + '/' + source);
      sources.push({ character: char.name, source, meanDps: value.mean, hits,
        damagePerInstance: hits > 0 ? value.mean * 90 / hits : null });
    }
  }
  return { engine: raw.sim_version, modified: raw.modified, buildDate: raw.build_date,
    sampleSeed: raw.sample_seed, median: raw.statistics.dps.q2, mean: raw.statistics.dps.mean,
    p25: raw.statistics.dps.q1, p75: raw.statistics.dps.q3, sources,
    characters: raw.character_details.map((c, i) => ({ name: c.name, meanDps: raw.statistics.character_dps[i].mean,
      actions: raw.statistics.character_actions[i], waits: raw.statistics.failed_actions[i] })) };
}

function report() {
  const rows = [];
  for (const item of manifest.cases) {
    assert.equal(sha256(fs.readFileSync(path.join(item.source, 'result.json'))), item.previousResultSha256);
    const file = path.join(__dirname, item.id, 'result.json');
    if (!fs.existsSync(file)) continue;
    const before = inspect(JSON.parse(fs.readFileSync(path.join(item.source, 'result.json'))), item);
    const after = inspect(JSON.parse(fs.readFileSync(file)), item);
    const sources = [...new Set([...before.sources, ...after.sources].map(s => s.character + '/' + s.source))].map(key => {
      const a = before.sources.find(s => s.character + '/' + s.source === key);
      const b = after.sources.find(s => s.character + '/' + s.source === key);
      return { key, before: a || null, after: b || null,
        meanDpsChangePercent: a && b ? change(a.meanDps, b.meanDps) : null,
        damagePerInstanceChangePercent: a?.damagePerInstance && b?.damagePerInstance ? change(a.damagePerInstance, b.damagePerInstance) : null };
    });
    rows.push({ id: item.id, label: item.label, before, after, sources,
      medianChangePercent: change(before.median, after.median), meanChangePercent: change(before.mean, after.mean),
      newJob: JSON.parse(fs.readFileSync(path.join(__dirname, item.id, 'job.json'))).jobId });
  }
  writeJson(path.join(__dirname, 'comparison.json'), { manifestHash, rows });
  const lines = ['# 原配置伤害复测', '', '各 1000 次、90 秒，脚本与此前逐字一致。中位 DPS 为主；每次命中伤害是均值总伤害 / 均值命中次数。', '',
    '| 队伍 | 原中位 DPS | 新中位 DPS | 变化 | 原平均 DPS | 新平均 DPS |', '|---|---:|---:|---:|---:|---:|'];
  for (const r of rows) lines.push(`| ${r.label} | ${r.before.median.toFixed(2)} | ${r.after.median.toFixed(2)} | ${r.medianChangePercent.toFixed(3)}% | ${r.before.mean.toFixed(2)} | ${r.after.mean.toFixed(2)} |`);
  for (const r of rows) {
    lines.push('', '## ' + r.label, '', `旧引擎 ${r.before.engine} / modified=${r.before.modified} / build=${r.before.buildDate}；新引擎 ${r.after.engine} / modified=${r.after.modified} / build=${r.after.buildDate}。`, '',
      '| 角色 / 伤害来源 | 旧每次伤害均值 | 新每次伤害均值 | 变化 | 旧次数 | 新次数 |', '|---|---:|---:|---:|---:|---:|');
    for (const s of r.sources) lines.push(`| ${s.key} | ${s.before?.damagePerInstance?.toFixed(2) ?? '—'} | ${s.after?.damagePerInstance?.toFixed(2) ?? '—'} | ${s.damagePerInstanceChangePercent == null ? '—' : s.damagePerInstanceChangePercent.toFixed(3) + '%'} | ${s.before?.hits?.toFixed(3) ?? '—'} | ${s.after?.hits?.toFixed(3) ?? '—'} |`);
  }
  if (new Set(rows.map(r => r.after.engine + '/' + r.after.buildDate + '/' + r.after.modified)).size > 1) {
    lines.push('', '**本批结果跨越多个引擎构建，不能视为同一版本的统一复测。请按各组记录的版本解释。**');
  }
  lines.push('', '零伤害条目若没有命中次数，则显示“—”；不把缺失次数当成 0。', '',
    '这是独立随机批次的复测。小幅差异不代表机制修改；P25/P75 不作为中位数置信区间。引擎相同版本号也不能证明服务器二进制无本地补丁。', '');
  fs.writeFileSync(path.join(__dirname, 'comparison.md'), lines.join('\n'));
  console.table(rows.map(r => ({ case: r.id, oldMedian: r.before.median.toFixed(2), newMedian: r.after.median.toFixed(2), change: r.medianChangePercent.toFixed(3) + '%', job: r.newJob })));
  return rows;
}

async function run() {
  assert.equal(manifest.server, 'https://caomao.wiki');
  assert.equal(manifest.cases.length, 3);
  const lock = path.join(__dirname, 'run.lock');
  fs.writeFileSync(lock, String(process.pid), { flag: 'wx' });
  const started = Date.now();
  const stateFile = path.join(__dirname, 'state.json');
  const state = fs.existsSync(stateFile) ? JSON.parse(fs.readFileSync(stateFile)) : { manifestHash, usedMs: 0 };
  assert.equal(state.manifestHash, manifestHash);
  const deadline = started + manifest.maxSeconds * 1000 - state.usedMs;
  const request = (root, route, data) => {
    assert.ok(Date.now() < deadline, 'Cumulative time budget exhausted');
    return requestJson(root, route, data, { timeoutMs: Math.min(20000, deadline - Date.now()) });
  };
  try {
    for (const item of manifest.cases) {
      const directory = path.join(__dirname, item.id);
      if (fs.existsSync(path.join(directory, 'result.json'))) continue;
      const live = await request(manifest.server, '/v1/sim/action-catalog?characters=' + item.team.join(','));
      writeJson(path.join(directory, 'catalog-at-submit.json'), live);
      assert.ok(live.characters.every(c => c.supported));
      if (manifest.requiredEngine) assert.equal(live.simulatorVersion, manifest.requiredEngine, 'Engine changed before submission');
      const config = fs.readFileSync(path.join(directory, 'config.gcsim'), 'utf8');
      assert.equal(sha256(config), item.configSha256);
      const jobFile = path.join(directory, 'job.json');
      if (!fs.existsSync(jobFile)) {
        const job = await submitSimulation(directory, manifest.server, config, request);
        console.log(item.id + ': submitted ' + job.jobId);
      } else {
        const job = JSON.parse(fs.readFileSync(jobFile));
        assert.ok(job.jobId, 'Submission unknown: do not resubmit');
        assert.equal(job.configSha256, item.configSha256);
        assert.equal(job.server, manifest.server);
      }
      await pollSimulation(directory, { wait: true, request, timeoutMs: Math.max(1, deadline - Date.now()) });
      if (manifest.requiredEngine) {
        const result = JSON.parse(fs.readFileSync(path.join(directory, 'result.json')));
        assert.equal(result.sim_version, manifest.requiredEngine, 'Returned result uses a different engine; preserved for inspection');
      }
      report();
    }
    // Resuming a completed batch must still show its results.
    report();
  } finally {
    state.usedMs += Date.now() - started;
    writeJson(stateFile, state);
    fs.unlinkSync(lock);
  }
}

if (require.main === module) {
  const command = process.argv[2];
  if (command === 'run') run().catch(e => { console.error(e.message); process.exitCode = 1; });
  else if (command === 'report') report();
  else throw new Error('Usage: node recheck.cjs run|report');
}
