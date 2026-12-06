const fs = require('node:fs');
const path = require('node:path');
const {submitSimulation, pollSimulation} = require('../../../tools/dps/scripts/lib/gcsim-remote.cjs');
async function main() {
  for (const name of ['original-control', 'original-fill', 'balanced-control', 'balanced-fill']) {
    const directory = path.join(__dirname, name);
    const config = fs.readFileSync(path.join(directory, 'config.gcsim'), 'utf8');
    if (!/iteration=1000\b/.test(config)) throw Error('Expected 1000 iterations');
    if (!fs.existsSync(path.join(directory, 'job.json'))) {
      console.log(name, await submitSimulation(directory, 'https://caomao.wiki', config));
    }
    if (!fs.existsSync(path.join(directory, 'result.json'))) {
      await pollSimulation(directory, {wait: true, timeoutMs: 600000});
    }
    const result = JSON.parse(fs.readFileSync(path.join(directory, 'result.json')));
    if (result.statistics.iterations !== 1000) throw Error('Iteration mismatch');
    console.log(name, JSON.stringify(result.statistics.dps));
  }
}
main().catch(error => { console.error(error); process.exitCode=1; });
