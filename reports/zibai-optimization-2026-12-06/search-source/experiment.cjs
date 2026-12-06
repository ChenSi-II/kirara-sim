const fs=require('fs'),path=require('path');
const {submitSimulation,pollSimulation}=require('../../tools/dps/scripts/lib/gcsim-remote.cjs');
const ROOT=__dirname;
const ROLLS={cr:.03305,cd:.0661,'def%':.06199,'hp%':.04959,'atk%':.04959,er:.05508,em:19.8135,def:19.675,hp:253.94,atk:16.535};
const MAINS={def:.583,'hp':.466,em:186.5,er:.518,cr:.311,cd:.622,geo:.466};
function stats(mains,rolls){
 let s={hp:4780,atk:311};
 for(const main of mains){const key={def:'def%',hp:'hp%',geo:'geo%'}[main]||main;s[key]=(s[key]||0)+MAINS[main]}
 let total=0;for(const[k,n]of Object.entries(rolls)){if(n<0)throw Error('negative roll');total+=n;s[k]=(s[k]||0)+n*ROLLS[k]}
 if(total>32.00001 || (rolls.cr||0)+(rolls.cd||0)>24.00001)throw Error('illegal budget');
 return Object.entries(s).map(([k,v])=>`${k}=${v.toFixed(6)}`).join(' ')
}
function base(){return {
 z:{name:'zibai',weapon:'fluteofezpitzal',set:'nightoftheskysunveiling',mains:['def','def','cd'],rolls:{cr:13,cd:11,'def%':8}},
 l:{name:'linnea',weapon:'covenantoffrostandsnow',set:'aubadeofmorningstarandmoon',mains:['def','def','cd'],rolls:{cr:18,cd:6,'def%':8}},
 c:{name:'columbina',weapon:'sacrificialjade',set:'aubadeofmorningstarandmoon',mains:['hp','hp','cd'],rolls:{cr:10,cd:14,er:6,'hp%':2}},
 i:{name:'illuga',weapon:'kitaincrossspear',set:'silkenmoonsserenade',mains:['em','em','em'],rolls:{em:22,er:10}}
}}
function rotation(o={}){
 const optional=(name,what)=>o[`${name}Q`]==='never'?'':o[`${name}Q`]==='always'?`${name} burst;`:`if .${name}.burst.ready { ${name} burst; }`;
 let a=[];for(const k of o.order||['c','l','i']){
  if(k==='c')a.push('columbina skill;',optional('columbina','burst'));
  if(k==='l')a.push(`linnea skill${o.taps?'[taps='+o.taps+']':''};`,o.linneaQ?optional('linnea','burst'):'');
  if(k==='i')a.push(o.illugaQE?'illuga burst, skill;':'illuga skill;',o.illugaQE?'':optional('illuga','burst'));
 }
 a.push('zibai skill;');if(o.zibaiQ)a.push(optional('zibai','burst'));
 if(o.axis==='aqae'){a.push('zibai attack;');a.push(optional('zibai','burst'));a.push('zibai attack, skill;');for(let n=0;n<3;n++)a.push('zibai attack:4, skill;')}
 else {for(let n=0;n<(o.strides||4);n++)a.push(`zibai attack:${o.normals||4}, skill;`)}
 if(o.tail)a.push(o.tail);
 return `active columbina;\nwhile 1 {\n${a.filter(Boolean).join('\n')}\nwait(1);\n}`
}
function config(build,o={},iterations=160){return `options iteration=${iterations} duration=${o.duration||90} swap_delay=12;\ntarget lvl=100 resist=0.1 particle_threshold=250000 particle_drop_count=1;\n`+Object.values(build).map(b=>`${b.name} char lvl=90/90 cons=${b.name==='illuga'?6:0} talent=10,10,10;\n${b.name} add weapon="${b.weapon}" refine=${b.refine||5} lvl=90/90;\n${b.name} add set="${b.set}" count=4;\n${b.name} add stats ${stats(b.mains,b.rolls)};`).join('\n')+'\n'+rotation(o)+'\n'}
async function run(id,build,o={},iterations=160,raw){
 const dir=path.join(ROOT,id);fs.mkdirSync(dir,{recursive:true});const cfg=raw||config(build,o,iterations);const file=path.join(dir,'config.gcsim');
 if(fs.existsSync(file)&&fs.readFileSync(file,'utf8')!==cfg)throw Error('input mismatch '+id);fs.writeFileSync(file,cfg);
 fs.writeFileSync(path.join(dir,'build.json'),JSON.stringify({build,rotation:o,iterations,rollValues:ROLLS},null,2));
 if(!fs.existsSync(path.join(dir,'summary.json'))){if(!fs.existsSync(path.join(dir,'job.json')))await submitSimulation(dir,'https://caomao.wiki',cfg);await pollSimulation(dir,{wait:true,timeoutMs:300000})}
 const s=JSON.parse(fs.readFileSync(path.join(dir,'summary.json')));console.log(JSON.stringify({id,mean:s.meanDps,p50:s.statistics.q2,version:s.simulatorVersion,chars:s.characters.map(c=>({name:c.character,dps:c.meanDps,acts:c.meanActionCounts,fail:c.failedActions}))}));return s;
}
module.exports={base,rotation,config,run,stats,ROLLS};
if(require.main===module)(async()=>{
 await run('00-old-baseline-network' ,base(),{},200,fs.readFileSync(path.join(__dirname,'../../reports/gcsim-history/zibai-user-seed-probe-20260929/c0-b-columbina-ready/config.gcsim'),'utf8').replace('iteration=1000','iteration=200'));
 await run('01-new-budget',base(),{illugaQ:'always',columbinaQ:'always'},200);
})().catch(e=>{console.error(e);process.exitCode=1});
async function local(id,build,o={},iterations=200,raw){
 const {spawnSync}=require('child_process');const dir=path.join(ROOT,id);fs.mkdirSync(dir,{recursive:true});
 const cfg=raw||config(build,o,iterations),file=path.join(dir,'config.gcsim');
 if(fs.existsSync(file)&&fs.readFileSync(file,'utf8')!==cfg)throw Error('input mismatch '+id);
 fs.writeFileSync(file,cfg);fs.writeFileSync(path.join(dir,'build.json'),JSON.stringify({build,rotation:o,iterations,rollValues:ROLLS},null,2));
 const output=path.join(dir,'result.json');
 if(!fs.existsSync(output)){
  const p=spawnSync('/tmp/kirara-zibai-gcsim',['-c',file,'-out',output],{encoding:'utf8',timeout:120000});fs.writeFileSync(path.join(dir,'run.log'),(p.stdout||'')+(p.stderr||''));
  if(p.status!==0)throw Error(id+': '+(p.stderr||p.stdout||p.error));
 }
 const result=JSON.parse(fs.readFileSync(output));const {buildSimulationSummary}=require('../../tools/dps/scripts/lib/gcsim-remote.cjs');
 const s=buildSimulationSummary(result,{jobId:'local-'+id,configSha256:require('crypto').createHash('sha256').update(cfg).digest('hex')});
 fs.writeFileSync(path.join(dir,'summary.json'),JSON.stringify(s,null,2));
 console.log(JSON.stringify({id,mean:Math.round(s.meanDps),p50:Math.round(s.statistics.q2),energy:s.characters.reduce((v,c)=>v+(c.failedActions?.insufficient_energy?.mean||0),0),chars:s.characters.map(c=>({name:c.character,dps:Math.round(c.meanDps),acts:c.meanActionCounts}))}));return s;
}
module.exports.local=local;
