const { artifactStats, sha256 } = require('./gcsim-default-build.cjs');

// Reuse the application's substat-budget optimizer. The simulator remains the
// authority for weapon/ascension stats; a saved default-build supplies main/sub splits.
async function rebalanceSimulation(runtime, { result, buildRun, bonuses = {} }) {
  if (!result || typeof result.config_file !== 'string' || !Array.isArray(result.character_details)) {
    throw new Error('需要完整模拟 result.json（含 config_file 和 character_details）');
  }
  const optimizer = runtime.critOptimizer();
  let config = result.config_file;
  const characters = [];
  const names = result.character_details.map(char => char.name);
  for (const name of Object.keys(bonuses)) {
    if (!names.includes(name)) throw new Error(`暴击加成包含非本队角色：${name}`);
  }
  for (const detail of result.character_details) {
    const name = detail.name;
    if (!/^[a-z][a-z0-9]*$/.test(name)) throw new Error('无效角色名');
    const source = buildRun.characters.find(char => char.gcsimName === name);
    if (!source) throw new Error(`缺少 ${name} 的圣遗物主副词条快照`);
    const before = artifactStats(source.artifactData);
    const pattern = new RegExp(`^${name} add stats ([^;]+);`, 'gm');
    const matches = [...config.matchAll(pattern)];
    if (matches.length !== 1) throw new Error(`${name} 必须恰有一条圣遗物属性声明`);
    const actual = Object.fromEntries(matches[0][1].trim().split(/\s+/).map(pair => {
      const [key, value] = pair.split('=');
      return [key, Number(value)];
    }));
    for (const key of new Set([...Object.keys(before), ...Object.keys(actual)])) {
      const value = Object.prototype.hasOwnProperty.call(actual, key) ? actual[key] : 0;
      if (!Number.isFinite(value) || Math.abs((before[key] || 0) - value) > 0.000002) {
        throw new Error(`${name} 的 ${key} 与默认配装快照不匹配，拒绝使用过期词条预算`);
      }
    }
    const bonus = bonuses[name] || {};
    for (const [key, value] of Object.entries(bonus)) {
      if (!['critRate', 'critDamage'].includes(key) || !Number.isFinite(value) || value < 0) {
        throw new Error(`${name} 的战斗暴击加成无效`);
      }
    }
    const cr = detail.snapshot && detail.snapshot[9];
    const cd = detail.snapshot && detail.snapshot[10];
    if (!Number.isFinite(cr) || !Number.isFinite(cd)) throw new Error(`${name} 缺少服务器双暴面板`);
    const critRate = cr + (bonus.critRate || 0);
    const critDamage = cd + (bonus.critDamage || 0);
    const baselineScore = 1 + Math.min(1, Math.max(0, critRate)) * critDamage;
    const build = { artifactData: JSON.parse(JSON.stringify(source.artifactData)) };
    const budget = optimizer.getDoubleCritBudget(build);
    if (budget.totalSteps <= 0) {
      characters.push({ name, status: 'no_crit_substats', before });
      continue;
    }
    const optimized = await optimizer.optimizeDoubleCritBuild({
      build, baselineScore, verifyBestShift: false, stepUnit: 0.1,
      baselineDamageList: [{
        expectedDamage: baselineScore,
        damageBreakdown: { zones: { crit: { critRate, critDamage } } }
      }]
    });
    if (!optimized.ok) throw new Error(`${name} 双暴配平失败：${optimized.reason}`);
    const after = artifactStats(optimized.build.artifactData);
    const replacement = `${name} add stats ${Object.entries(after).map(([key, value]) => `${key}=${Number(value.toFixed(6))}`).join(' ')};`;
    config = config.replace(pattern, replacement);
    characters.push({
      name, status: optimized.changed ? 'balanced' : 'unchanged',
      before, after, artifactData: optimized.build.artifactData,
      initialPanel: { critRate: cr, critDamage: cd }, assumedBonus: bonus,
      rebalanceMeta: optimized.rebalanceMeta
    });
  }
  return {
    config,
    report: {
      schemaVersion: 1, sourceConfigSha256: sha256(result.config_file), configSha256: sha256(config),
      simulatorVersion: result.sim_version, characters,
      method: 'Ysin optimizeDoubleCritBuild; fixed main stats and substat budget; initial simulator panel plus explicit bonuses',
      limitations: ['仅优化双暴副词条，不换主词条或装备。', '指定战斗加成按持续生效建模；未做覆盖率、反应贡献排序或双暴转化的全队优化。'],
      sourceHashes: runtime.sourceHashes()
    }
  };
}

module.exports = { rebalanceSimulation };
