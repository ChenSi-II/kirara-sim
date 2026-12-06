const fs = require('node:fs');
const path = require('node:path');
const {requestJson, submitSimulation, pollSimulation, writeJson} = require('../../../tools/dps/scripts/lib/gcsim-remote.cjs');
const request = (root, route, data) => requestJson(root, route,
  data === undefined ? undefined : {...data, logs:true});
async function main() {
  const config=fs.readFileSync(path.join(__dirname,'config.gcsim'),'utf8');
  if (!/iteration=1\b/.test(config)) throw Error('Expected one iteration');
  writeJson(path.join(__dirname,'request.json'),{config,logs:true});
  if (!fs.existsSync(path.join(__dirname,'job.json'))) {
    console.log(await submitSimulation(__dirname,'https://caomao.wiki',config,request));
  }
  if (!fs.existsSync(path.join(__dirname,'result.json'))) {
    await pollSimulation(__dirname,{wait:true,request,timeoutMs:120000});
  }
  const state=JSON.parse(fs.readFileSync(path.join(__dirname,'job-state.json')));
  console.log('Response fields:',Object.keys(state));
  console.log('Result fields:',Object.keys(state.result));
  for (const [key,value] of Object.entries(state)) if(key!=='result') {
    console.log(key,typeof value,JSON.stringify(value).slice(0,900));
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
