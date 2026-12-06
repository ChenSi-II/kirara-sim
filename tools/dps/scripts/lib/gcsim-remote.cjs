const http = require('node:http');
const https = require('node:https');
const fs = require('node:fs');
const path = require('node:path');
const { sha256 } = require('./gcsim-default-build.cjs');

function serverRoot(value = 'https://caomao.wiki') {
  const url = new URL(value);
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
  if (url.username || url.password || url.search || url.hash || url.pathname !== '/'
    || (url.protocol !== 'https:' && !(local && url.protocol === 'http:'))) {
    throw new Error('服务地址需要无凭据的 HTTPS 根地址（本地测试可用 HTTP）');
  }
  return url.origin;
}

function requestJson(root, route, data, { timeoutMs = 20000, transport } = {}) {
  const url = new URL(serverRoot(root) + route);
  return new Promise((resolve, reject) => {
    const body = data === undefined ? null : JSON.stringify(data);
    const request = (transport || (url.protocol === 'https:' ? https : http)).request(url, {
      method: body === null ? 'GET' : 'POST',
      headers: { 'Content-Type': 'application/json', ...(body === null ? {} : { 'Content-Length': Buffer.byteLength(body) }) }
    }, response => {
      const chunks = [];
      let size = 0;
      response.on('data', chunk => {
        size += chunk.length;
        if (size > 16 * 1024 * 1024) response.destroy(new Error('响应超过 16 MiB'));
        else chunks.push(chunk);
      });
      response.on('error', reject);
      response.on('end', () => {
        let payload;
        try { payload = JSON.parse(Buffer.concat(chunks).toString('utf8')); }
        catch (error) { reject(new Error(`HTTP ${response.statusCode}: 服务端未返回 JSON`)); return; }
        if (response.statusCode < 200 || response.statusCode >= 300 || !payload || typeof payload !== 'object' || payload.ok === false) {
          reject(Object.assign(new Error(`HTTP ${response.statusCode}: ${payload && (payload.message || payload.code) || '请求失败'}`), {
            statusCode: response.statusCode, payload
          }));
          return;
        }
        resolve(payload);
      });
    });
    // One attempt only: a timed out POST may already have been accepted by the server.
    const timer = setTimeout(() => request.destroy(new Error('请求超时；未自动重试')), timeoutMs);
    request.on('close', () => clearTimeout(timer));
    request.on('error', reject);
    if (body !== null) request.write(body);
    request.end();
  });
}

function writeJson(filename, value) {
  const temporary = `${filename}.${process.pid}.tmp`;
  fs.writeFileSync(temporary, JSON.stringify(value, null, 2) + '\n', { flag: 'wx' });
  fs.renameSync(temporary, filename);
}

async function submitSimulation(directory, root, config, request = requestJson) {
  const jobFile = path.join(directory, 'job.json');
  const job = { schemaVersion: 1, server: serverRoot(root), submittedAt: new Date().toISOString(), configSha256: sha256(config), status: 'submitting' };
  // Exclusive creation also prevents duplicate submissions from concurrent CLI invocations.
  fs.writeFileSync(jobFile, JSON.stringify(job, null, 2) + '\n', { flag: 'wx' });
  try {
    const response = await request(job.server, '/v1/sim/jobs', { config });
    if (!response.jobId || !/^[A-Za-z0-9_-]+$/.test(response.jobId)) throw new Error('服务器未返回有效任务编号');
    Object.assign(job, { jobId: response.jobId, status: response.status || 'queued', pollAfterMs: response.pollAfterMs });
    writeJson(jobFile, job);
    return job;
  } catch (error) {
    writeJson(jobFile, { ...job, status: 'submission_unknown', error: error.message });
    throw new Error(`提交未确认，已保留 job.json，禁止自动重发。请凭提交时间向服务端核实任务编号。原因：${error.message}`);
  }
}

function buildSimulationSummary(result, job) {
  const stats = result && result.statistics;
  const meanDps = stats && stats.dps && stats.dps.mean;
  if (typeof meanDps !== 'number' || !Number.isFinite(meanDps) || meanDps < 0) throw new Error('模拟结果缺少有效 statistics.dps.mean');
  const mean = value => value && typeof value.mean === 'number' && Number.isFinite(value.mean) ? value.mean : null;
  const duration = mean(stats.duration);
  const damage = mean(stats.total_damage);
  const fixedDuration = stats.duration && stats.duration.min === stats.duration.max && duration > 0;
  const crossCheckDps = fixedDuration && damage !== null ? damage / duration : null;
  const warnings = stats.warnings || {};
  return {
    jobId: job.jobId, configSha256: job.configSha256, simulatorVersion: result.sim_version,
    meanDps, statistics: stats.dps, iterations: stats.iterations,
    durationSeconds: duration, totalDamage: damage, totalDamageDividedByDuration: crossCheckDps,
    dpsCrossCheckPassed: crossCheckDps === null ? null : Math.abs(crossCheckDps - meanDps) <= Math.max(0.01, meanDps * 0.000001),
    warnings,
    qualityStatus: warnings.insufficient_energy || (crossCheckDps !== null && Math.abs(crossCheckDps - meanDps) > Math.max(0.01, meanDps * 0.000001)) ? 'needs_review' : 'not_assessed',
    characters: (result.character_details || []).map((character, index) => {
      const actions = stats.character_actions && stats.character_actions[index];
      return {
        character: character.name,
        meanDps: mean(stats.character_dps && stats.character_dps[index]),
        meanActionCounts: Object.fromEntries(Object.entries(actions && actions.sources || {}).map(([key, value]) => [key, mean(value)])),
        failedActions: stats.failed_actions && stats.failed_actions[index] || null
      };
    })
  };
}

async function pollSimulation(directory, { wait = false, request = requestJson, sleep = ms => new Promise(resolve => setTimeout(resolve, ms)), timeoutMs = 600000, onProgress = () => {} } = {}) {
  const jobFile = path.join(directory, 'job.json');
  const job = JSON.parse(fs.readFileSync(jobFile, 'utf8'));
  if (!job.jobId || !/^[A-Za-z0-9_-]+$/.test(job.jobId)) throw new Error('没有已确认的任务编号；请先核实提交状态，不能直接重发');
  const start = Date.now();
  while (true) {
    let state;
    try {
      state = await request(job.server, '/v1/sim/jobs/' + encodeURIComponent(job.jobId));
    } catch (error) {
      if (error.payload && error.payload.status === 'error') {
        writeJson(path.join(directory, 'job-state.json'), error.payload);
        writeJson(jobFile, { ...job, status: 'error', error: error.payload.message || error.message });
      }
      throw error;
    }
    writeJson(path.join(directory, 'job-state.json'), state);
    if (state.status === 'done') {
      const summary = buildSimulationSummary(state.result, job);
      writeJson(path.join(directory, 'result.json'), state.result);
      writeJson(path.join(directory, 'summary.json'), summary);
      writeJson(jobFile, { ...job, status: 'done', completedAt: new Date().toISOString() });
      return { status: 'done', ...summary };
    }
    if (state.status === 'error') {
      writeJson(jobFile, { ...job, status: 'error', error: state.message || state.error || state.code });
      throw new Error(`服务端模拟失败：${state.message || state.error || state.code || '见 job-state.json'}`);
    }
    if (!['queued', 'running'].includes(state.status)) throw new Error(`未知任务状态：${state.status}`);
    onProgress(state.status);
    if (!wait) return state;
    if (Date.now() - start >= timeoutMs) throw new Error('等待超时；任务编号已保存，可用 status --wait 继续查询');
    await sleep(Math.min(5000, Math.max(1000, Number(state.pollAfterMs || job.pollAfterMs) || 1000)));
  }
}

module.exports = { serverRoot, requestJson, writeJson, submitSimulation, pollSimulation, buildSimulationSummary };
