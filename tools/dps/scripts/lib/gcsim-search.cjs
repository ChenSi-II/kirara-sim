const { sha256 } = require('./gcsim-default-build.cjs');

const ALGORITHM_VERSION = 'block-beam-v2-ready';
const copy = value => JSON.parse(JSON.stringify(value));

function actionPolicy(profile) {
  const policy = profile.actionPolicy === undefined ? {} : profile.actionPolicy;
  if (!policy || typeof policy !== 'object' || Array.isArray(policy)
    || Object.entries(policy).some(([action, when]) => !['skill', 'burst'].includes(action) || !['always', 'ready'].includes(when))) {
    throw new Error('actionPolicy 只支持 skill/burst 的 always 或 ready 条件');
  }
  return { skill: policy.skill || 'always', burst: policy.burst || 'always' };
}

function actionSpec(raw, policy) {
  let action = raw;
  let when;
  if (raw && typeof raw === 'object' && !Array.isArray(raw)) {
    if (Object.keys(raw).some(key => !['action', 'when'].includes(key)) || !['always', 'ready'].includes(raw.when)) {
      throw new Error('动作对象仅支持 action 与 when（always/ready）');
    }
    action = raw.action;
    when = raw.when;
  }
  if (typeof action !== 'string') throw new Error('动作必须为字符串或带 when 的动作对象');
  const match = action.match(/^([a-z][a-z0-9_]*)(?::([1-9]\d*))?(\s*\[[^\[\];{}\r\n]+\])?$/);
  if (!match) throw new Error(`无效动作：${action}`);
  const count = Number(match[2] || 1);
  if (count > 20) throw new Error('单动作重复次数不能超过 20');
  when = when || (Object.prototype.hasOwnProperty.call(policy, match[1]) ? policy[match[1]] : 'always');
  if (when === 'ready' && !['skill', 'burst'].includes(match[1])) throw new Error('ready 条件目前仅支持战技和爆发');
  return { action: match[1] + (match[3] || '').trim(), count, when };
}

function expandActions(actions, entry, policy) {
  const tokens = [];
  for (const raw of actions) {
    const spec = actionSpec(raw, policy);
    const option = entry.actions.find(item => item.action === spec.action);
    if (!option) throw new Error(`${entry.character} 的目录不支持 ${spec.action}`);
    for (let index = 0; index < spec.count; index += 1) tokens.push({
      character: entry.character, actionKey: option.key, action: option.action,
      ...(spec.when === 'ready' ? { when: 'ready' } : {})
    });
  }
  return tokens;
}

function validateCandidate(candidate, profile) {
  if (!candidate || !Array.isArray(candidate.order) || candidate.order.length !== profile.team.length
    || new Set(candidate.order).size !== profile.team.length || candidate.order.some(name => !profile.team.includes(name))
    || !candidate.choices || Object.keys(candidate.choices).length !== profile.team.length) throw new Error('候选必须包含完整且不重复的队伍');
  if (profile.fixedLast && candidate.order[candidate.order.length - 1] !== profile.fixedLast) throw new Error('候选改变了固定站场角色');
  for (const name of profile.team) {
    const index = candidate.choices[name];
    if (!Number.isInteger(index) || index < 0 || index >= profile.blocks[name].length) throw new Error(`无效连招选项：${name}`);
  }
}

function validateProfile(profile, run, catalog) {
  if (!profile || profile.schemaVersion !== 1 || !Array.isArray(profile.team) || profile.team.length !== run.characters.length
    || new Set(profile.team).size !== profile.team.length || profile.team.some(name => !run.characters.some(char => char.gcsimName === name))) throw new Error('搜索配置与队伍不一致');
  if (!profile.blocks || Object.keys(profile.blocks).length !== profile.team.length || profile.fixedLast && !profile.team.includes(profile.fixedLast)) throw new Error('无效连招定义');
  const policy = actionPolicy(profile);
  const characters = catalog.characters;
  for (const name of profile.team) {
    const entry = characters.find(char => char.character === name);
    if (!entry || !entry.supported) throw new Error(`模拟器不支持 ${name}`);
    const blocks = profile.blocks[name];
    if (!Array.isArray(blocks) || !blocks.length || blocks.length > 32) throw new Error(`无效连招数量：${name}`);
    for (const block of blocks) {
      if (!block || !Array.isArray(block.actions) || !block.actions.length) throw new Error(`空连招：${name}`);
      const expanded = expandActions(block.actions, entry, policy);
      if (expanded.length > 128) throw new Error(`连招过长：${name}`);
    }
  }
  if (!profile.quality || !Number.isFinite(profile.quality.maxEnergyWaitRatio)
    || profile.quality.maxEnergyWaitRatio < 0 || profile.quality.maxEnergyWaitRatio > 1) throw new Error('必须指定能量等待比例上限');
  for (const group of ['minSkillCasts', 'minBurstCasts']) {
    for (const [name, value] of Object.entries(profile.quality[group] || {})) {
      if (!profile.team.includes(name) || !Number.isInteger(value) || value < 0) throw new Error(`无效动作次数约束：${name}`);
    }
  }
  validateCandidate(profile.baseline, profile);
  if (!Array.isArray(profile.seeds) || profile.seeds.length > 32) throw new Error('无效种子列表');
  profile.seeds.forEach(candidate => validateCandidate(candidate, profile));
  return profile;
}

function candidateKey(candidate, profile) {
  validateCandidate(candidate, profile);
  const policy = actionPolicy(profile);
  // Include executed actions and guards: changing a template or its policy invalidates its scores.
  return sha256(JSON.stringify({ order: candidate.order, actions: profile.team.map(name => [name,
    profile.blocks[name][candidate.choices[name]].actions.map(raw => actionSpec(raw, policy))
  ]) }));
}

function candidateTokens(candidate, profile, catalog) {
  validateCandidate(candidate, profile);
  const policy = actionPolicy(profile);
  return candidate.order.flatMap(name => expandActions(profile.blocks[name][candidate.choices[name]].actions, catalog.characters.find(char => char.character === name), policy));
}

function compileCandidate(baseConfig, candidate, profile, catalog, iterations) {
  if (!Number.isInteger(iterations) || iterations < 2 || iterations > 10000) throw new Error('评分迭代次数必须为 2–10000');
  if (!/^options iteration=\d+ duration=[\d.]+ swap_delay=\d+;/.test(baseConfig)) throw new Error('仅支持本机生成的基础配置');
  const base = baseConfig.replace(/^(options iteration=)\d+/, (match, prefix) => prefix + iterations);
  const tokens = candidateTokens(candidate, profile, catalog);
  const lines = [];
  let last;
  for (const token of tokens) {
    if (token.when === 'ready') {
      // Each occurrence checks live engine state, including Flins' derived E / reduced-cost Q.
      const action = token.action.match(/^[a-z][a-z0-9_]*/)[0];
      lines.push(`if .${token.character}.${action}.ready {\n  ${token.character} ${token.action};\n}`);
      last = null;
    } else if (last && last.character === token.character) {
      last.actions.push(token.action);
    } else {
      last = { character: token.character, actions: [token.action] };
      lines.push(last);
    }
  }
  // Always advance one frame at the end of a guarded pass, including an all-skipped pass.
  // No fixed energy costs, cooldown durations or unverified frame-query syntax are needed.
  const loopWaitFrames = tokens.some(token => token.when === 'ready') ? 1 : 0;
  if (loopWaitFrames) lines.push('wait(1);');
  const rotation = lines.map(line => typeof line === 'string' ? line : `${line.character} ${line.actions.join(', ')};`).join('\n');
  return { config: `${base}\nactive ${tokens[0].character};\n\nwhile 1 {\n${rotation.split('\n').map(line => '  ' + line).join('\n')}\n}\n`, rotation, tokens, loopWaitFrames };
}

function neighbors(candidate, profile) {
  const groups = [];
  for (const name of profile.team) {
    groups.push(profile.blocks[name].map((block, index) => {
      const next = copy(candidate);
      next.choices[name] = index;
      return next;
    }).filter(next => next.choices[name] !== candidate.choices[name]));
  }
  const orderNeighbors = [];
  const count = candidate.order.length - (profile.fixedLast ? 1 : 0);
  for (let a = 0; a < count; a += 1) for (let b = a + 1; b < count; b += 1) {
    const next = copy(candidate);
    [next.order[a], next.order[b]] = [next.order[b], next.order[a]];
    orderNeighbors.push(next);
  }
  groups.push(orderNeighbors);
  const result = [];
  // Interleave genes so a small budget explores more than the first character's variants.
  for (let index = 0; index < Math.max(...groups.map(group => group.length)); index += 1) {
    for (const group of groups) if (group[index]) result.push(group[index]);
  }
  return result;
}

function ranking(a, b) {
  const eligible = Number(!!b.quality.eligible) - Number(!!a.quality.eligible);
  return eligible || b.quality.lowerBound - a.quality.lowerBound || a.key.localeCompare(b.key);
}

function nextCandidate(records, profile, beamWidth) {
  const seen = new Set(records.map(record => record.key));
  for (const seed of [profile.baseline, ...profile.seeds]) if (!seen.has(candidateKey(seed, profile))) return copy(seed);
  const parents = records.filter(record => record.status === 'done').sort(ranking).slice(0, beamWidth);
  const groups = parents.map(record => neighbors(record.candidate, profile));
  for (let i = 0; i < Math.max(0, ...groups.map(group => group.length)); i += 1) {
    for (const group of groups) if (group[i] && !seen.has(candidateKey(group[i], profile))) return group[i];
  }
  return null;
}

function assessResult(summary, profile, catalog, iterations, duration) {
  if (summary.simulatorVersion !== catalog.simulatorVersion) throw new Error('模拟器版本变化，停止混合评分');
  if (summary.iterations !== iterations || summary.durationSeconds !== duration || summary.dpsCrossCheckPassed !== true) throw new Error('模拟结果的次数、时长或 DPS 交叉检查不符');
  const sd = summary.statistics && summary.statistics.sd;
  if (!Number.isFinite(sd) || sd < 0) throw new Error('结果缺少有效标准差，不能比较噪声');
  let energyWait = 0;
  const reasons = [];
  for (const name of profile.team) {
    // This profile uses canonical IDs; do not silently guess array positions for other teams.
    const character = summary.characters.find(char => char.character === name);
    if (!character) throw new Error(`结果缺少角色 ${name}（需核对引擎规范名称）`);
    const wait = character.failedActions && character.failedActions.insufficient_energy;
    if (!wait || !Number.isFinite(wait.mean) || wait.mean < 0) throw new Error('缺少能量等待统计，不能判定循环质量');
    energyWait += wait.mean;
    for (const [action, constraints] of [['skill', profile.quality.minSkillCasts], ['burst', profile.quality.minBurstCasts]]) {
      const minimum = constraints && constraints[name] || 0;
      const actual = character.meanActionCounts[action] || 0;
      if (actual < minimum) reasons.push(`${name} ${action} 平均 ${actual.toFixed(2)} 次，少于 ${minimum}`);
    }
  }
  const energyWaitRatio = energyWait / duration;
  if (energyWaitRatio > profile.quality.maxEnergyWaitRatio) reasons.push(`能量等待占比 ${(energyWaitRatio * 100).toFixed(1)}% 超限`);
  const stderr = sd / Math.sqrt(iterations);
  return { eligible: reasons.length === 0, reasons, energyWait, energyWaitRatio, stderr, lowerBound: summary.meanDps - 2 * stderr };
}

function selectValidated(baseline, challenger) {
  if (!challenger || !challenger.quality.eligible) return { selected: baseline.quality.eligible ? baseline : null, reason: '没有通过循环检查的挑战者', significantImprovement: false };
  const difference = challenger.summary.meanDps - baseline.summary.meanDps;
  const margin = 2 * Math.hypot(baseline.quality.stderr, challenger.quality.stderr);
  if (!baseline.quality.eligible) return { selected: challenger, reason: '基线未通过循环检查，选择通过检查的候选', significantImprovement: difference > margin, difference, margin };
  return { selected: difference > margin ? challenger : baseline, reason: difference > margin ? '独立验证提升超过两倍合并标准误' : '差异未超过噪声，保留基线', significantImprovement: difference > margin, difference, margin };
}

module.exports = { ALGORITHM_VERSION, validateProfile, candidateKey, candidateTokens, compileCandidate, neighbors, nextCandidate, assessResult, selectValidated, ranking };
