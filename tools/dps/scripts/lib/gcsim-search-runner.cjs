const fs = require('node:fs');
const path = require('node:path');
const { sha256 } = require('./gcsim-default-build.cjs');
const { requestJson, submitSimulation, pollSimulation, writeJson } = require('./gcsim-remote.cjs');
const { candidateKey, compileCandidate, nextCandidate, assessResult, selectValidated, ranking } = require('./gcsim-search.cjs');

function makeRecord(candidate, profile, stage, iterations) {
  return { key: candidateKey(candidate, profile), candidate, stage, iterations, status: 'pending' };
}

// The scheduler contains no HTTP or filesystem logic, so search/resume behavior can be verified offline.
async function driveSearch(state, profile, evaluate, checkpoint, shouldStop = () => false) {
  async function finish(record) {
    if (record.status !== 'pending') return true;
    if (shouldStop()) return false;
    checkpoint(state);
    const result = await evaluate(record);
    Object.assign(record, result);
    checkpoint(state);
    return record.status !== 'pending';
  }
  if (state.phase === 'screen') {
    while (!shouldStop()) {
      let record = state.screen.find(item => item.status === 'pending');
      if (!record) {
        if (state.screen.length >= state.settings.maxCandidates) break;
        const candidate = nextCandidate(state.screen, profile, state.settings.beamWidth);
        if (!candidate) break;
        record = makeRecord(candidate, profile, 'screen', state.settings.screenIterations);
        state.screen.push(record);
      }
      if (!await finish(record)) return state;
    }
    if (shouldStop()) return state;
    const shortlist = state.screen.filter(record => record.status === 'done' && record.quality.eligible).sort(ranking).slice(0, state.settings.finalists);
    state.confirm = shortlist.map(record => makeRecord(record.candidate, profile, 'confirm', state.settings.confirmIterations));
    state.phase = 'confirm';
    checkpoint(state);
  }
  if (state.phase === 'confirm') {
    for (const record of state.confirm) if (!await finish(record)) return state;
    if (shouldStop()) return state;
    const challenger = state.confirm.filter(record => record.status === 'done' && record.quality.eligible).sort(ranking)[0];
    state.validation = [makeRecord(profile.baseline, profile, 'validation', state.settings.validationIterations)];
    if (challenger && challenger.key !== candidateKey(profile.baseline, profile)) state.validation.push(makeRecord(challenger.candidate, profile, 'validation', state.settings.validationIterations));
    state.phase = 'validation';
    checkpoint(state);
  }
  if (state.phase === 'validation') {
    for (const record of state.validation) if (!await finish(record)) return state;
    if (shouldStop()) return state;
    const baseline = state.validation[0];
    const challenger = state.validation[1];
    state.decision = baseline.status !== 'done'
      ? { selected: null, reason: '基线独立验证失败，不能报告提升', significantImprovement: false }
      : selectValidated(baseline, challenger && challenger.status === 'done' ? challenger : null);
    state.phase = 'complete';
    checkpoint(state);
  }
  return state;
}

function createRemoteEvaluator(directory, input, state, { request = requestJson, now = Date.now, onProgress = () => {}, deadline } = {}) {
  const { run, catalog, profile } = input;
  const freshRequest = (root, route, data) => {
    const remaining = deadline - now();
    if (remaining <= 0) throw new Error('本地墙钟预算耗尽；已提交任务仍由服务器执行');
    return request(root, route, data, { timeoutMs: Math.min(20000, remaining) });
  };
  return async record => {
    const evaluationDir = path.join(directory, 'evaluations', record.stage + '-' + record.key.slice(0, 20));
    fs.mkdirSync(evaluationDir, { recursive: true });
    const compiled = compileCandidate(run.baseConfig, record.candidate, profile, catalog, record.iterations);
    const configPath = path.join(evaluationDir, 'config.gcsim');
    if (fs.existsSync(configPath) && fs.readFileSync(configPath, 'utf8') !== compiled.config) throw new Error('已有候选配置不一致，拒绝覆盖');
    fs.writeFileSync(configPath, compiled.config);
    writeJson(path.join(evaluationDir, 'candidate.json'), { ...record, configSha256: sha256(compiled.config), tokens: compiled.tokens });
    const jobPath = path.join(evaluationDir, 'job.json');
    const resultPath = path.join(evaluationDir, 'summary.json');
    let summary;
    if (fs.existsSync(resultPath)) {
      summary = JSON.parse(fs.readFileSync(resultPath, 'utf8'));
      if (summary.configSha256 !== sha256(compiled.config)) throw new Error('候选结果哈希不一致');
    } else {
      if (fs.existsSync(jobPath)) {
        const job = JSON.parse(fs.readFileSync(jobPath, 'utf8'));
        if (job.configSha256 !== sha256(compiled.config) || job.server !== state.server) throw new Error('已提交任务与候选/服务器不一致');
        if (job.status === 'error') return { status: 'invalid', error: job.error, evaluationDir: path.relative(directory, evaluationDir) };
        if (!job.jobId) throw new Error('候选存在未确认的提交，先向服务器核实 jobId；禁止自动重发');
      } else {
        if (state.submittedJobs >= state.settings.maxJobs) throw new Error('远程任务预算耗尽');
        if (now() >= deadline) throw new Error('本地墙钟预算耗尽');
        // Count before POST; crashes/unknown submissions still consume budget.
        state.submittedJobs += 1;
        writeJson(path.join(directory, 'state.json'), state);
        await submitSimulation(evaluationDir, state.server, compiled.config, freshRequest);
      }
      try {
        summary = await pollSimulation(evaluationDir, {
          wait: true, request: freshRequest, timeoutMs: Math.max(1, deadline - now()),
          onProgress: status => onProgress(`${record.stage} ${record.key.slice(0, 8)} ${status}`)
        });
      } catch (error) {
        const job = JSON.parse(fs.readFileSync(jobPath, 'utf8'));
        if (job.status === 'error') return { status: 'invalid', error: error.message, evaluationDir: path.relative(directory, evaluationDir) };
        throw error; // Interrupted GETs retain pending record and confirmed job ID for resumption.
      }
    }
    const quality = assessResult(summary, profile, catalog, record.iterations, run.environment.duration);
    onProgress(`${record.stage} ${record.key.slice(0, 8)} DPS=${summary.meanDps.toFixed(2)} ${quality.eligible ? '循环检查通过' : quality.reasons.join('；')}`);
    return { status: 'done', summary, quality, evaluationDir: path.relative(directory, evaluationDir) };
  };
}

module.exports = { driveSearch, createRemoteEvaluator };
