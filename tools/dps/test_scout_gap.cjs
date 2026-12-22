// Exercise published measurements directly, without a network connection.
'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const asset=name=>path.join(__dirname,'dashboard',name);
function load(files){
  const ctx=vm.createContext({window:{}});
  for(const f of files)vm.runInContext(fs.readFileSync(asset(f),'utf8'),ctx,{filename:f});
  return ctx.window;
}
const charts=load(['kirara-gap.js','kirara-replication.js','kirara-scale.js','kirara-depth.js']);
const {kiraraGap:gap,kiraraReplication:proof,kiraraScale:depth}=charts;
const fmt=n=>n.toLocaleString('zh-CN');

test('crossover axes and two independent data sets cover all 128 choices',()=>{
  assert.equal(gap.matrix.names.length,7);
  for(const [i,rows] of [gap.matrix.cells,proof.cells].entries()){
    assert.equal(rows.length,128);
    const group=proof.details[i];
    for(const [k,bin] of group.bins.entries()){
      const data=rows.filter((_,idx)=>idx.toString(2).split('1').length-1===k);
      assert.equal(bin.size,data.length);
      assert.equal(bin.above,data.filter(row=>row.dps>rows[0].dps).length);
      assert.equal(Math.max(...data.map(r=>r.dps)),bin.score);
      assert.equal(rows[bin.best].dps,bin.score);
    }
    assert.deepEqual(Array.from(group.high),[124,125,126,127]);
    assert.equal(group.bins[3].best,112);
    assert.equal(group.bins[3].above,1);
    assert.equal(group.bins[1].above+group.bins[2].above,0);
  }
  assert.notEqual(proof.cells[0].dps,gap.matrix.cells[0].dps);
  assert.notEqual(gap.matrix.verify[0],proof.cells[0].dps);
});

test('one-change path is connected at the reported floor, disconnected just above',()=>{
  for(const [i,rows] of [gap.matrix.cells,proof.cells].entries()){
    const {path,floor}=proof.details[i].barrier;
    assert.equal(path[0],0);
    assert.equal(path.at(-1),127);
    assert.equal(Math.min(...path.map(k=>rows[k].dps)),floor);
    for(let j=1;j<path.length;j++)assert.ok(Number.isInteger(Math.log2(path[j]^path[j-1])));
    const visited=new Set([0]);
    for(const mask of visited)for(let k=0;k<7;k++){
      const next=mask^(1<<k);
      if(rows[next].dps>floor)visited.add(next);
    }
    assert.equal(visited.has(127),false);
  }
});

test('previous, joint and extra-compute results stay separate',()=>{
  const pairs=Object.values(gap.paired.byKey).flat();
  assert.equal(pairs.length,30);
  assert.equal(pairs.filter(([a,b])=>b>a).length,gap.paired.wins);
  assert.equal(gap.paired.spend.baseline,gap.paired.spend.joint);
  assert.equal(gap.final.rows.length,10);
  for(const t of gap.final.rows){
    assert.equal(t.plans.polish.n,2048);
    assert.equal(t.plans.polish.slot.reduce((a,b)=>a+b),4);
    assert.equal(t.plans.polish.gear.length,4);
  }
  assert.equal(gap.replay.at(-1),255048);
  assert.equal(proof.precision[126].vsOld.value,359);
});

test('depth cards match the locked labels, spending, and names after reordering',()=>{
  const view=charts.kiraraDepthView({
    labels:gap.labels,teamName:s=>s,fmt,sign:v=>(v>=0?'+':'')+fmt(v),esc:v=>v,lift:()=>'',card:(r,t)=>{
      assert.ok(r.key);
      assert.equal(t.slot.reduce((a,b)=>a+b),4);
      assert.equal(t.n,2048);
      assert.equal(t.gear.length,4);
      assert.equal(t.gear[0][0],6);
      return t.gear.map(a=>a[1]).join('/');
    }
  });
  if(!depth.partial)assert.equal(Object.keys(depth.panels).length,10);
  for(const [k,v] of Object.entries(depth.panels)){
    const html=view.policy(k);
    assert.equal(v.key,gap.labels[k]?.[0]||k);
    assert.ok(html.includes(fmt(v.cold.plans[64].dps)));
    assert.notDeepEqual(v.cold.plans[64].slot,v.cold.plans.second.slot);
    if(v.early)assert.ok(html.includes(fmt(v.early.plans[64].dps)));
  }
  const lily=view.policy('lily');
  assert.match(lily,/249,922/);
  assert.match(lily,/252,252/);
  assert.match(lily,/群王局戏\/天空之卷\/西风长枪\/西风剑/);
  assert.match(lily,/\+2,330/);
});


test('live expansion rejects unknown characters, unqualified teams and early scores',()=>{
  const ctx=load(['kirara-roster.js']);
  const data=Object.fromEntries(['yanfei','nicole','a','x','b','c','d','e','f','g','h','i','j','k','l','m','n','o','p'].map(k=>[k,{name:k}]));
  const status=ctx.kiraraRosterView({root:{},data});
  const row={key:'a+nicole+x',why:'新队',dps:100000};
  const phase={series:'independent-yanfei-nicole-roster-1',at:1,done:1,total:128,stage:0,
    team:'b+nicole+x',gen:2,steps:[[row]]};
  assert.ok(status.valid(phase));
  for(const change of [{done:99},{team:'a+d+x'},{team:'a+nicole+nicole'},{gen:5},{stage:1},
      {steps:[[{...row,key:'nicole+x+external'}]]},{steps:[[row,row]],done:2},
      {steps:[[{...row,dps:null}]]}]){
    assert.equal(status.valid({...phase,...change}),false);
  }
  const all=Object.keys(data).filter(k=>k!=='yanfei'&&k!=='nicole');
  const teams=all.flatMap((k,i)=>all.slice(i+1).map(n=>({key:k+'+nicole+'+n,dps:1})));
  const r={...phase,stage:1,done:97,steps:[teams.slice(0,96),teams.slice(95,96)]};
  assert.ok(status.valid(r));
  assert.equal(status.valid({...r,steps:[teams.slice(0,96),teams.slice(96,97)]}),false);
});


test('network decisions are independent of the 2,048-run verification order',()=>{
  const w=load(['kirara-online.js','kirara-scale.js','kirara-depth.js']);
  const online=w.kiraraOnline;
  const rows=Object.values(online.rows);
  assert.equal(rows.length,10);
  assert.equal(online.samples.online,online.samples.direct);
  assert.equal(online.samples.online+online.samples.shared,16896*10);
  assert.equal(online.samples.verify,10*3*2048);
  assert.deepEqual(Object.values(online.votes).reduce((a,b)=>a+b),10);
  const states={};
  for(const [k,r] of Object.entries(online.rows)){
    assert.equal(r.key,depth.panels[k].key);
    assert.ok(Object.hasOwn(r.plans,r.chosen));
    states[r.chosen]=(states[r.chosen]||0)+1;
    const {online:net,direct:x,base:b}=r.plans;
    assert.ok(Math.abs(net.dps-x.dps-r.vsDirect.value)<=1);
    const base=depth.panels[k].cold.plans['64'];
    assert.deepEqual(JSON.parse(JSON.stringify(b.gear)),JSON.parse(JSON.stringify(base.gear)));
    assert.equal(b.action,base.action);
    for(const p of Object.values(r.plans)){
      assert.equal(p.n,2048);
      assert.equal(p.slot.reduce((a,v)=>a+v,0),4);
      assert.equal(p.gear.length,4);
    }
  }
  assert.deepEqual(states,JSON.parse(JSON.stringify(online.votes)));
  assert.equal(online.rows['alyosha+pingmo+xingqiu'].chosen,'base');
  assert.ok(online.rows['alyosha+pingmo+xingqiu'].plans.direct.dps>online.rows['alyosha+pingmo+xingqiu'].plans.base.dps);
  assert.equal(online.median,0);
  assert.equal(online.wins,2);
  assert.equal(online.rows.lily.vsDirect.value,0);
  assert.equal(online.rows.oracle.vsDirect.value,-122);
});

test('public study snapshots enforce scope, stage sizes and legal counts',()=>{
  const q=load(['kirara-practical.js','kirara-unseen-view.js']);
  const data=Object.fromEntries(['yanfei','nicole','fischl','pingmo','xingqiu','yelan','sucrose'].map(k=>[k,{name:k}]));
  const practical=q.kiraraPracticalView({data,root:{}});
  const sample={series:'yanfei-payment-revisit-2',batch:'bench',at:23,count:10,n:1,total:21,phase:'search',
    team:'nicole+pingmo+xingqiu',rows:[{key:'nicole+pingmo+yelan',prices:7,values:{first:3,winner:7}}]};
  assert.ok(practical.valid(sample,'bench'));
  for(const change of [{phase:'unlocked'},{count:9},{at:null},{team:'pingmo+pingmo+yelan'},
    {team:'yanfei+nicole+yelan'},{rows:[sample.rows[0],sample.rows[0]]},{rows:[{...sample.rows[0],prices:0}]},
    {rows:[{...sample.rows[0],values:{first:8,winner:0}}]},{n:22},{series:'wrong'}]){
    assert.equal(practical.valid({...sample,...change},'bench'),false);
  }
  const unseen=q.kiraraUnseenView({data,root:{}});
  const state={series:'unseen-nicole-r1',at:4,stage:0,gen:2,sizes:[145,19,4],team:'fischl+nicole+pingmo',
    done:1,steps:[[{key:'nicole+pingmo+xingqiu',dps:5}]]};
  assert.ok(unseen.valid(state));
  for(const change of [{stage:1},{gen:4},{team:'fischl+yelan+pingmo'},{done:0},{sizes:[148,19,4]},
    {steps:[[{key:'nicole+pingmo+yelan',dps:0}]]},{steps:[[{key:'nicole+nicole+yelan',dps:21}]]}]){
    assert.equal(unseen.valid({...state,...change}),false);
  }
});
