#!/usr/bin/env node
// Run a complete GCSL config with a local binary and preserve the input/result.
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { sha256 } = require('./lib/gcsim-default-build.cjs');
const { buildSimulationSummary, writeJson } = require('./lib/gcsim-remote.cjs');

function main(argv) {
  if (!argv.length || argv.includes('--help')) {
    console.log('node tools/dps/scripts/gcsim-local.cjs --binary /path/to/gcsim --config team.gcsim --out new-directory [--timeout 300]');
    return;
  }
  const args = {};
  for (let i = 0; i < argv.length; i += 2) {
    const key = argv[i].replace(/^--/, '');
    if (!['binary', 'config', 'out', 'timeout'].includes(key) || key in args || !argv[i+1]) throw new Error('Invalid argument: ' + argv[i]);
    args[key] = argv[i+1];
  }
  if (!args.binary || !args.config || !args.out) throw new Error('--binary, --config and --out are required');
  const timeout = args.timeout === undefined ? 300 : Number(args.timeout);
  if (!Number.isFinite(timeout) || timeout <= 0) throw new Error('--timeout must be positive seconds');
  const binary = path.resolve(args.binary), input = path.resolve(args.config), directory = path.resolve(args.out);
  fs.accessSync(binary, fs.constants.X_OK);
  const config = fs.readFileSync(input, 'utf8');
  fs.mkdirSync(directory); // Never overwrite an existing experiment or a historical result.
  const configPath = path.join(directory, 'config.gcsim');
  const resultPath = path.join(directory, 'result.json');
  fs.writeFileSync(configPath, config);
  const startedAt = new Date().toISOString();
  const processResult = spawnSync(binary, ['-c', configPath, '-out', resultPath], { encoding: 'utf8', timeout: timeout*1000, maxBuffer: 16*1024*1024 });
  fs.writeFileSync(path.join(directory, 'run.log'), (processResult.stdout || '') + (processResult.stderr || ''));
  writeJson(path.join(directory, 'execution.json'), { mode: 'local', binary, binarySha256: sha256(fs.readFileSync(binary)), configSha256: sha256(config), startedAt, completedAt: new Date().toISOString(), exitStatus: processResult.status, error: processResult.error?.message || null });
  if (processResult.error || processResult.status !== 0) throw new Error('Local simulation failed; see ' + path.join(directory, 'run.log'));
  const result = JSON.parse(fs.readFileSync(resultPath, 'utf8'));
  if (result.config_file.replace(/\n+$/, '') !== config.replace(/\n+$/, '')) throw new Error('Engine returned a different configuration');
  const summary = buildSimulationSummary(result, { jobId: 'local', configSha256: sha256(config) });
  writeJson(path.join(directory, 'summary.json'), summary);
  console.log(JSON.stringify({ directory, meanDps: summary.meanDps, medianDps: summary.statistics.q2, iterations: summary.iterations, durationSeconds: summary.durationSeconds, warnings: summary.warnings }, null, 2));
  return summary;
}
if (require.main === module) { try { main(process.argv.slice(2)); } catch (error) { console.error(error.message); process.exitCode=1; } }
module.exports = { main };
