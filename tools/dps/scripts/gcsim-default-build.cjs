#!/usr/bin/env node
const fs = require('node:fs');
const path = require('node:path');
const { createDefaultBuildRuntime } = require('./lib/default-build-runtime.cjs');
const { generateDefaultTeam, sha256 } = require('./lib/gcsim-default-build.cjs');
const { serverRoot, requestJson, writeJson, submitSimulation, pollSimulation } = require('./lib/gcsim-remote.cjs');

const HELP = `本地 default-build → gcsim 命令工具（Node.js 16.20+，使用随工具保存的默认配装规则）

generate --team 万叶,班尼特,香菱,行秋 --out .gcsim-runs/example
         [--preset 0+0] [--artifact-score 180] [--rotation path/to/rotation.txt]
         [--duration 90] [--iterations 100] [--swap-delay 12]
         [--target-level 100] [--target-resist 0.1]
         [--particle-threshold 250000] [--particle-drop-count 1]
recommend --run .gcsim-runs/example [--server https://caomao.wiki]
simulate  --run .gcsim-runs/example [--source manual|recommendation] [--wait]
          [--server https://caomao.wiki]
status    --run .gcsim-runs/example [--wait]
rebalance --run .gcsim-runs/example --result path/to/result.json --out new-directory
          [--crit-bonuses path/to/bonuses.json]

generate 完全离线；输出目录必须不存在。无 rotation 时仅生成配装，不伪造循环。
rebalance 离线复用现有双暴配平，读取原始配装预算及模拟面板；输出 config.gcsim 和配平报告。
crit-bonuses 使用小数比例，例如 {"flins":{"critRate":0.3}}，仅填写面板尚未计入的加成。
recommend 查询现有推荐，服务端可能去重入队；不轮询优化。
simulate 每目录只提交一次。断线后使用 status，切勿重发；--wait 最多等 10 分钟。
档位：0+0 / 0+1 / 2+0 / 2+1 / 6+1 / 6+5；评分：180 / 200 / 220 / 240 / 260。
`;

function parseArgs(argv) {
  const command = argv[0];
  if (!command || command === '--help' || command === 'help') return { command: 'help' };
  const allowed = {
    generate: ['team', 'out', 'preset', 'artifact-score', 'rotation', 'duration', 'iterations', 'swap-delay', 'target-level', 'target-resist', 'particle-threshold', 'particle-drop-count'],
    recommend: ['run', 'server'], simulate: ['run', 'source', 'wait', 'server'], status: ['run', 'wait'],
    rebalance: ['run', 'result', 'out', 'crit-bonuses']
  };
  if (!allowed[command]) throw new Error(`未知命令：${command}`);
  const result = { command };
  for (let i = 1; i < argv.length; i += 1) {
    const name = argv[i].startsWith('--') ? argv[i].slice(2) : '';
    if (!allowed[command].includes(name) || Object.prototype.hasOwnProperty.call(result, name)) throw new Error(`未知或重复参数：${argv[i]}`);
    if (name === 'wait') result[name] = true;
    else {
      const value = argv[++i];
      if (!value || value.startsWith('--')) throw new Error(`参数缺少值：--${name}`);
      result[name] = value;
    }
  }
  if (command === 'generate' ? !result.team || !result.out : !result.run) throw new Error('缺少 --team / --out 或 --run；使用 --help 查看示例');
  return result;
}

function compileRotation(rotation, characters, helpers) {
  const text = String(rotation).trim();
  const names = characters.map(char => char.gcsimName);
  const statements = text.split(';').map(value => value.trim()).filter(Boolean);
  if (!statements.length || text.length > 50000) throw new Error('循环为空或过长');
  const tokens = [];
  for (const statement of statements) {
    const match = statement.match(/^([a-z][a-z0-9_]*)\s+([\s\S]+)$/);
    if (!match || !names.includes(match[1])) throw new Error(`循环只能包含本队角色的动作语句：${statement}`);
    const line = helpers.normalizeRotationLine(statement);
    if (!line.tokens.length || line.tokens.some(token => !/^[a-z][a-z0-9_]*(?::[1-9]\d*)?(?:\s*\[[^\[\];{}\r\n]+\])?$/.test(token.action))) {
      throw new Error(`无效动作：${statement}；当前只支持顺序动作，不能嵌套循环或修改配装`);
    }
    tokens.push(...line.tokens);
  }
  if (tokens.length > 512) throw new Error('循环不能超过 512 个动作');
  return { activeCharacter: tokens[0].character, rotation: helpers.serializeRotationLine({ tokens }) };
}

function fullConfig(baseConfig, compiled) {
  return `${baseConfig}\nactive ${compiled.activeCharacter};\n\nwhile 1 {\n  ${compiled.rotation}\n}\n`;
}

function loadRun(directory) {
  const run = JSON.parse(fs.readFileSync(path.join(directory, 'run.json'), 'utf8'));
  const baseConfig = fs.readFileSync(path.join(directory, 'base.gcsim'), 'utf8');
  if (run.schemaVersion !== 1 || sha256(baseConfig) !== run.baseConfigSha256) throw new Error('输入快照与 base.gcsim 不一致，请生成新目录');
  return { ...run, baseConfig };
}

async function main(argv) {
  const args = parseArgs(argv);
  if (args.command === 'help') { console.log(HELP); return; }
  if (args.command === 'generate') {
    const runtime = createDefaultBuildRuntime();
    const generated = generateDefaultTeam(runtime, {
      team: args.team.split(/[,，]/).map(value => value.trim()), preset: args.preset,
      artifactScore: args['artifact-score'], duration: args.duration, iterations: args.iterations,
      swapDelay: args['swap-delay'], targetLevel: args['target-level'], targetResist: args['target-resist'],
      particleThreshold: args['particle-threshold'], particleDropCount: args['particle-drop-count']
    });
    const compiled = args.rotation ? compileRotation(fs.readFileSync(path.resolve(args.rotation), 'utf8'), generated.characters, runtime.rotation) : null;
    const sourceHashes = runtime.sourceHashes();
    for (const file of ['gcsim-default-build.cjs', 'lib/default-build-runtime.cjs', 'lib/gcsim-default-build.cjs', 'lib/gcsim-remote.cjs']) {
      sourceHashes['scripts/' + file] = sha256(fs.readFileSync(path.join(__dirname, file)));
    }
    const { baseConfig, ...run } = generated;
    const output = path.resolve(args.out);
    fs.mkdirSync(path.dirname(output), { recursive: true });
    fs.mkdirSync(output); // Refuse overwriting an experiment, its inputs or submitted job.
    const config = compiled ? fullConfig(baseConfig, compiled) : null;
    writeJson(path.join(output, 'run.json'), {
      ...run, generatedAt: new Date().toISOString(), sourceHashes,
      rulesSha256: sha256(JSON.stringify(sourceHashes)),
      manualConfigSha256: config ? sha256(config) : null,
      notes: ['仅导出圣遗物主副词条；引擎自行计算角色、武器、套装属性。',
        '四星默认6命，五星命座跟随小程序养成档位；不自动补额外充能。',
        '默认配装是确定性起点，不保证本队循环充能足够；生成文件不表示引擎已支持该角色或装备。']
    });
    fs.writeFileSync(path.join(output, 'base.gcsim'), baseConfig);
    if (compiled) {
      fs.writeFileSync(path.join(output, 'rotation.txt'), compiled.rotation + '\n');
      fs.writeFileSync(path.join(output, 'manual.gcsim'), config);
      writeJson(path.join(output, 'manual-request.json'), { config });
    }
    console.log(`已生成：${output}`);
    console.table(run.characters.map(char => ({ 角色: char.name, 等级: char.level, 命座: char.constellation, 武器: char.weapon.name, 精炼: char.weapon.refinement, 套装: char.sets.map(set => set.name + set.count).join(' / ') })));
    console.log(`规则档位 ${run.preferences.buildPreset}，圣遗物评分 ${run.preferences.artifactScore}；${compiled ? '已生成模拟请求，尚未提交。' : '仅生成配装，尚无动作循环。'}`);
    return;
  }
  const directory = path.resolve(args.run);
  const run = loadRun(directory);
  if (args.command === 'rebalance') {
    if (!args.result || !args.out) throw new Error('rebalance 需要 --result 和 --out');
    const { rebalanceSimulation } = require('./lib/gcsim-crit-balance.cjs');
    const balanced = await rebalanceSimulation(createDefaultBuildRuntime(), {
      result: JSON.parse(fs.readFileSync(path.resolve(args.result), 'utf8')),
      buildRun: run,
      bonuses: args['crit-bonuses'] ? JSON.parse(fs.readFileSync(path.resolve(args['crit-bonuses']), 'utf8')) : {}
    });
    const output = path.resolve(args.out);
    fs.mkdirSync(path.dirname(output), { recursive: true });
    fs.mkdirSync(output);
    fs.writeFileSync(path.join(output, 'config.gcsim'), balanced.config);
    writeJson(path.join(output, 'crit-balance.json'), balanced.report);
    writeJson(path.join(output, 'request.json'), { config: balanced.config });
    console.log(`已配平：${output}（离线生成，未提交模拟）`);
    return;
  }
  if (args.command === 'recommend') {
    if (fs.existsSync(path.join(directory, 'job.json'))) throw new Error('该目录已有提交记录；请保留原输入，另建实验目录获取推荐');
    const runtime = createDefaultBuildRuntime();
    const root = serverRoot(args.server);
    const characters = run.characters.map(char => ({ ...char, avatarName: char.name }));
    const catalogPayload = await requestJson(root, '/v1/sim/action-catalog?characters=' + encodeURIComponent(characters.map(char => char.gcsimName).join(',')));
    const catalog = runtime.rotation.normalizeActionCatalog(catalogPayload, characters);
    writeJson(path.join(directory, 'catalog.json'), catalogPayload);
    if (catalog.characters.some(char => !char.supported)) throw new Error('服务端不支持部分角色，详见 catalog.json');
    const request = { schemaVersion: 1, catalogVersion: catalog.catalogVersion, simulatorVersion: catalog.simulatorVersion, characters: characters.map(char => char.gcsimName), baseConfig: run.baseConfig };
    writeJson(path.join(directory, 'recommend-request.json'), request);
    const response = await requestJson(root, '/v1/rotations/recommend', request);
    writeJson(path.join(directory, 'recommend-response.json'), response);
    const recommendation = runtime.rotation.normalizeRotationRecommendation(response, catalog, characters);
    if (recommendation.status !== 'ready') {
      writeJson(path.join(directory, 'recommendation.json'), { status: recommendation.status, server: root });
      console.log(`推荐状态：${recommendation.status}；本次不等待训练，可稍后再次查询。`);
      return;
    }
    const compiled = compileRotation(runtime.rotation.serializeRotationLine({ tokens: recommendation.tokens }), characters, runtime.rotation);
    const config = fullConfig(run.baseConfig, compiled);
    fs.writeFileSync(path.join(directory, 'recommendation.gcsim'), config);
    writeJson(path.join(directory, 'recommendation-request.json'), { config });
    writeJson(path.join(directory, 'recommendation.json'), { ...recommendation, configSha256: sha256(config), server: root, catalogVersion: catalog.catalogVersion, simulatorVersion: catalog.simulatorVersion });
    console.log(`已保存推荐动作；服务端参考 DPS：${recommendation.meanDps == null ? '未提供' : recommendation.meanDps}。执行 simulate --source recommendation 可独立回放。`);
    return;
  }
  if (args.command === 'simulate') {
    const source = args.source || 'manual';
    if (!['manual', 'recommendation'].includes(source)) throw new Error('--source 只能是 manual 或 recommendation');
    const config = fs.readFileSync(path.join(directory, `${source}.gcsim`), 'utf8');
    const recommendation = source === 'recommendation' ? JSON.parse(fs.readFileSync(path.join(directory, 'recommendation.json'), 'utf8')) : null;
    if (recommendation && recommendation.status !== 'ready') throw new Error('最近一次查询没有可用推荐，不能回放旧推荐');
    const expectedHash = source === 'manual' ? run.manualConfigSha256 : recommendation.configSha256;
    if (!expectedHash || sha256(config) !== expectedHash || !config.startsWith(run.baseConfig)) throw new Error('模拟配置与生成快照不一致，请生成新目录');
    const job = await submitSimulation(directory, args.server || (recommendation && recommendation.server) || undefined, config);
    console.log(`已提交 ${job.jobId}；编号保存于 job.json。`);
    if (!args.wait) return;
  }
  let lastLog = 0;
  const result = await pollSimulation(directory, { wait: args.wait, onProgress: status => {
    if (Date.now() - lastLog >= 10000) { console.log(`任务状态：${status}`); lastLog = Date.now(); }
  } });
  console.log(result.status === 'done' ? `计算完成，全队 DPS：${result.meanDps}；原始结果保存于 result.json。` : `任务状态：${result.status}`);
  if (result.status === 'done') {
    if (result.warnings.insufficient_energy) console.log('引擎报告缺能量：请检查循环，不将当前结果视为已通过推荐质量验收。');
    if (result.dpsCrossCheckPassed === false) console.log('DPS 与总伤害／固定时长不一致，请检查统计口径。');
    if (result.characters.length) console.table(result.characters.map(char => ({ 角色: char.character, DPS: char.meanDps, 战技次数: char.meanActionCounts.skill || 0, 爆发次数: char.meanActionCounts.burst || 0 })));
  }
}

if (require.main === module) main(process.argv.slice(2)).catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = { main, parseArgs, compileRotation, fullConfig, loadRun };
