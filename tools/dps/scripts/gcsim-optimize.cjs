#!/usr/bin/env node
const fs = require('node:fs');
const path = require('node:path');
const { createDefaultBuildRuntime } = require('./lib/default-build-runtime.cjs');
const { loadRun } = require('./gcsim-default-build.cjs');
const { sha256 } = require('./lib/gcsim-default-build.cjs');
const { requestJson, serverRoot, writeJson } = require('./lib/gcsim-remote.cjs');
const { ALGORITHM_VERSION, validateProfile, compileCandidate, nextCandidate, candidateKey } = require('./lib/gcsim-search.cjs');
const { driveSearch, createRemoteEvaluator } = require('./lib/gcsim-search-runner.cjs');

const HELP = `本机循环迭代：本地生成候选，服务器仅执行 gcsim 评分。
prepare --run <default-build目录> --profile <搜索JSON> --catalog <真实目录JSON> --out <新目录>
        [--max-candidates 24] [--max-seconds 300] [--beam-width 3] [--finalists 3]
        [--screen-iterations 1000] [--confirm-iterations 1000] [--validation-iterations 1000]
        [--server https://caomao.wiki]
run     --search <搜索目录>
report  --search <搜索目录>

prepare 完全离线；保存固定配装、目录、约束、预算和首批候选。
搜索配置可用 actionPolicy 将 E/Q 设为 ready：就绪才执行，否则跳过，每轮末尾走 1 帧。
run 才提交远程计算，并发固定为 1；先筛选，再复测，最后基线与候选独立验证。
再次 run 使用检查点和已保存任务编号继续，绝不自动重发 POST。
墙钟预算是累计本地运行时间；超时后不再提交，远程在途任务可能继续运行。
`;

function parseArgs(argv) {
  const command = argv[0];
  if (!command || command === '--help') return { command: 'help' };
  const allowed = {
    prepare: ['run', 'profile', 'catalog', 'out', 'max-candidates', 'max-seconds', 'beam-width', 'finalists', 'screen-iterations', 'confirm-iterations', 'validation-iterations', 'server'],
    run: ['search'], report: ['search']
  };
  if (!allowed[command]) throw new Error(`未知命令 ${command}`);
  const result = { command };
  for (let i = 1; i < argv.length; i += 2) {
    const key = argv[i].replace(/^--/, '');
    if (!argv[i].startsWith('--') || !allowed[command].includes(key) || key in result || !argv[i + 1] || argv[i + 1].startsWith('--')) throw new Error(`无效参数 ${argv[i]}`);
    result[key] = argv[i + 1];
  }
  for (const key of command === 'prepare' ? ['run', 'profile', 'catalog', 'out'] : ['search']) if (!result[key]) throw new Error(`缺少 --${key}`);
  return result;
}

function searchSettings(args) {
  const fields = {
    maxCandidates: ['max-candidates', 24, 1, 200], maxSeconds: ['max-seconds', 300, 10, 1800],
    beamWidth: ['beam-width', 3, 1, 10], finalists: ['finalists', 3, 1, 5],
    screenIterations: ['screen-iterations', 1000, 2, 1000], confirmIterations: ['confirm-iterations', 1000, 2, 2000],
    validationIterations: ['validation-iterations', 1000, 2, 10000]
  };
  const settings = {};
  for (const [key, [flag, fallback, min, max]] of Object.entries(fields)) {
    const value = args[flag] === undefined ? fallback : Number(args[flag]);
    if (!Number.isInteger(value) || value < min || value > max) throw new Error(`--${flag} 应为 ${min}–${max} 的整数`);
    settings[key] = value;
  }
  if (settings.confirmIterations < settings.screenIterations || settings.validationIterations < settings.confirmIterations) throw new Error('复测/验证迭代次数不能低于前一阶段');
  settings.maxJobs = settings.maxCandidates + settings.finalists + 2;
  return settings;
}

function codeHashes() {
  return Object.fromEntries(['gcsim-optimize.cjs', 'lib/gcsim-search.cjs', 'lib/gcsim-search-runner.cjs', 'lib/gcsim-remote.cjs'].map(file => [file, sha256(fs.readFileSync(path.join(__dirname, file)))]));
}

function saveReport(directory, input, state) {
  const selected = state.decision && state.decision.selected;
  const report = {
    phase: state.phase, stopReason: state.stopReason || null, submittedJobs: state.submittedJobs,
    usedSeconds: Number((state.usedMs / 1000).toFixed(2)), settings: state.settings,
    baseConfigSha256: input.run.baseConfigSha256, catalogVersion: input.catalog.catalogVersion,
    simulatorVersion: input.catalog.simulatorVersion, profile: input.profile.name,
    actionPolicy: input.profile.actionPolicy || { skill: 'always', burst: 'always' },
    screen: state.screen.map(record => ({ key: record.key, status: record.status, candidate: record.candidate, meanDps: record.summary && record.summary.meanDps, quality: record.quality, error: record.error })),
    validation: state.validation, decision: state.decision || null,
    warning: '仅在定义的连招搜索空间内寻找较优候选，不宣称全局最优；没有真实独立验证不会导出推荐。'
  };
  writeJson(path.join(directory, 'report.json'), report);
  if (state.phase === 'complete' && selected) {
    const compiled = compileCandidate(input.run.baseConfig, selected.candidate, input.profile, input.catalog, state.settings.validationIterations);
    fs.writeFileSync(path.join(directory, 'best.gcsim'), compiled.config);
    writeJson(path.join(directory, 'best-request.json'), { config: compiled.config });
    writeJson(path.join(directory, 'best-rotation.json'), {
      // v1 clients cannot represent guards. They must reject v2 instead of stripping conditions.
      schemaVersion: compiled.loopWaitFrames ? 2 : 1,
      catalogVersion: input.catalog.catalogVersion, simulatorVersion: input.catalog.simulatorVersion,
      status: 'ready', recommendation: {
        id: 'local-' + selected.key.slice(0, 20), source: 'optimized',
        ...(compiled.loopWaitFrames ? { execution: { mode: 'sequence', loopWaitFrames: compiled.loopWaitFrames } } : {}),
        rotation: compiled.tokens.map(token => ({ character: token.character, actionKey: token.actionKey,
          ...(token.when ? { when: token.when } : {}) })),
        score: { meanDps: selected.summary.meanDps, iterations: selected.iterations }
      }
    });
  }
  return report;
}

async function main(argv) {
  const args = parseArgs(argv);
  if (args.command === 'help') { console.log(HELP); return; }
  if (args.command === 'prepare') {
    const runtime = createDefaultBuildRuntime();
    const run = loadRun(path.resolve(args.run));
    const profile = JSON.parse(fs.readFileSync(path.resolve(args.profile), 'utf8'));
    const rawCatalog = JSON.parse(fs.readFileSync(path.resolve(args.catalog), 'utf8'));
    const catalog = runtime.rotation.normalizeActionCatalog(rawCatalog, run.characters);
    validateProfile(profile, run, catalog);
    const settings = searchSettings(args);
    const server = serverRoot(args.server);
    const input = { schemaVersion: 1, algorithmVersion: ALGORITHM_VERSION, codeHashes: codeHashes(), run, profile, catalog, settings, server };
    const inputText = JSON.stringify(input, null, 2) + '\n';
    const directory = path.resolve(args.out);
    fs.mkdirSync(path.dirname(directory), { recursive: true });
    fs.mkdirSync(directory);
    fs.writeFileSync(path.join(directory, 'input.json'), inputText);
    const state = {
      schemaVersion: 1, inputSha256: sha256(inputText), server, settings,
      phase: 'screen', screen: [], confirm: [], validation: [], submittedJobs: 0, usedMs: 0,
      createdAt: new Date().toISOString()
    };
    writeJson(path.join(directory, 'state.json'), state);
    const initial = [];
    for (let i = 0; i < Math.min(settings.maxCandidates, 3); i += 1) {
      const candidate = nextCandidate(initial, profile, settings.beamWidth);
      if (!candidate) break;
      const key = candidateKey(candidate, profile);
      initial.push({ key, candidate, status: 'pending' });
      const compiled = compileCandidate(run.baseConfig, candidate, profile, catalog, settings.screenIterations);
      fs.writeFileSync(path.join(directory, `preview-${i + 1}.gcsim`), compiled.config);
    }
    saveReport(directory, input, state);
    console.log(`已准备 ${directory}：筛选/复测/验证每套动作分别模拟 ${settings.screenIterations}/${settings.confirmIterations}/${settings.validationIterations} 次；最多 ${settings.maxCandidates} 个筛选候选、${settings.maxJobs} 次远程任务、${settings.maxSeconds} 秒本地运行预算；尚未提交。`);
    return;
  }
  const directory = path.resolve(args.search);
  const inputText = fs.readFileSync(path.join(directory, 'input.json'), 'utf8');
  const input = JSON.parse(inputText);
  const state = JSON.parse(fs.readFileSync(path.join(directory, 'state.json'), 'utf8'));
  if (sha256(inputText) !== state.inputSha256 || input.run.baseConfigSha256 !== sha256(input.run.baseConfig)) throw new Error('搜索输入已改变，请另建实验');
  if (JSON.stringify(state.settings) !== JSON.stringify(input.settings) || state.server !== input.server) throw new Error('预算或服务器与准备时不同，请另建实验');
  if (args.command === 'report') { console.log(JSON.stringify(saveReport(directory, input, state), null, 2)); return; }
  if (input.algorithmVersion !== ALGORITHM_VERSION || JSON.stringify(input.codeHashes) !== JSON.stringify(codeHashes())) throw new Error('搜索代码已改变，请保留旧记录并重新 prepare');
  if (state.phase === 'complete') { console.log('本轮已完成，使用 report 查看结果。'); return; }
  if (state.usedMs >= state.settings.maxSeconds * 1000) throw new Error('本轮累计时间预算已耗尽，使用 report 查看已有结果');
  const lock = path.join(directory, 'run.lock');
  fs.writeFileSync(lock, JSON.stringify({ pid: process.pid, startedAt: new Date().toISOString() }), { flag: 'wx' });
  let interrupted = false;
  const stop = () => { interrupted = true; };
  process.on('SIGINT', stop);
  process.on('SIGTERM', stop);
  const started = Date.now();
  const deadline = started + state.settings.maxSeconds * 1000 - state.usedMs;
  const checkpoint = next => writeJson(path.join(directory, 'state.json'), next);
  try {
    const remaining = () => Math.max(1, Math.min(20000, deadline - Date.now()));
    const live = await requestJson(state.server, '/v1/sim/action-catalog?characters=' + encodeURIComponent(input.profile.team.join(',')), undefined, { timeoutMs: remaining() });
    if (live.catalogVersion !== input.catalog.catalogVersion || live.simulatorVersion !== input.catalog.simulatorVersion) throw new Error('服务器目录/引擎已更新，请重新 prepare，禁止复用旧评分');
    let lastProgress = 0;
    const evaluate = createRemoteEvaluator(directory, input, state, { deadline, onProgress: message => {
      if (message.includes('DPS=') || Date.now() - lastProgress > 10000) { console.log(message); lastProgress = Date.now(); }
    } });
    state.stopReason = null;
    await driveSearch(state, input.profile, evaluate, checkpoint, () => interrupted || Date.now() >= deadline);
    if (state.phase !== 'complete') state.stopReason = interrupted ? '用户中断，可在预算内继续' : '墙钟预算耗尽，未完成独立验证';
  } catch (error) {
    state.stopReason = error.message;
    throw error;
  } finally {
    state.usedMs += Date.now() - started;
    checkpoint(state);
    saveReport(directory, input, state);
    process.removeListener('SIGINT', stop);
    process.removeListener('SIGTERM', stop);
    fs.unlinkSync(lock);
  }
  console.log(`阶段：${state.phase}；远程任务 ${state.submittedJobs}；${state.decision ? state.decision.reason : state.stopReason}`);
}

if (require.main === module) main(process.argv.slice(2)).catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = { main, parseArgs, searchSettings, saveReport };
