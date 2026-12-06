const fs = require('node:fs');
const path = require('node:path');
const {submitSimulation, pollSimulation} = require('../../../tools/dps/scripts/lib/gcsim-remote.cjs');
async function main() {
  if (!fs.existsSync(path.join(__dirname, 'job.json'))) {
    console.log(await submitSimulation(__dirname, 'https://caomao.wiki', fs.readFileSync(path.join(__dirname, 'config.gcsim'), 'utf8')));
  }
  if (!fs.existsSync(path.join(__dirname, 'result.json'))) {
    await pollSimulation(__dirname, {wait:true, timeoutMs:120000});
  }
  const state=JSON.parse(fs.readFileSync(path.join(__dirname, 'job-state.json')));
  console.log(JSON.stringify(Object.fromEntries(Object.entries(state).filter(([k])=>k!=='result')),null,2));
  console.log('result keys:',Object.keys(state.result));
}
main().catch(e=>{console.error(e);process.exitCode=1;});
