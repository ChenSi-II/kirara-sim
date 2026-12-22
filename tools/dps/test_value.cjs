'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const file=name=>path.join(__dirname,'dashboard','kirara-'+name+'.js');
const root={};
const ctx=vm.createContext({window:{}});
for(const f of ['kits','value','transfer','gold-transfer','motion','nominations','direct','swap','floor','paths','inventory','gold'])vm.runInContext(fs.readFileSync(file(f),'utf8'),ctx);
test('The archived four-gold comparison and the live relay coexist on the page',()=>{
  const page=fs.readFileSync(path.join(__dirname,'dashboard','index.html'),'utf8');
  for(const name of ['transfer','gold-transfer']){
    const at=page.indexOf('src="/assets/kirara-'+name+'.js?');
    assert.ok(at>=0&&at<page.indexOf('src="/assets/kirara-scout.js?'));
  }
  const old=ctx.window.kiraraTransfer;
  assert.ok(Array.isArray(old.rows)&&old.rows.length>0);
  assert.ok(old.rows.every(row=>row.stage==='reuse'&&row.plans.length===2));
  assert.equal(typeof ctx.window.kiraraGoldTransfer,'function');
});
const {data}=ctx.window.kiraraKits;
const view=ctx.window.kiraraGoldView({root,data});
const card=ctx.window.kiraraValueCards({root,data});
const key='bennett+nicole+thoma';
const progress={series:'yanfei-open-price-1',latest:key,total:3403,at:1289,done:3403,
  planned:2142092,samples:2142092,targets:[28197,80073,191324],counts:[28197,80073,191324]};
test('Three tiers share a visit baseline across background tabs and delayed cohorts',()=>{
  let stored=JSON.stringify({scores:{[key]:[0,50,80,120],bad:[3,0]},done:200});
  const tab=vm.createContext({window:{},document:{hidden:false},localStorage:{
    getItem:()=>stored,setItem:(k,v)=>{stored=v}
  }});
  vm.runInContext(fs.readFileSync(file('gold'),'utf8'),tab);
  const a=tab.window.kiraraGoldHistory(k=>k!=='bad');
  const b=tab.window.kiraraGoldHistory(k=>k!=='bad');
  const p={key,stage:1,dps:[60,79,133]},q={key,stage:2,dps:[69,80,143]};
  const newer={key:'alice+nicole+bennett',stage:0,dps:[3,4,5]};
  assert.deepEqual(Array.from(a.changes([p])[0].diff),[10,-1,13]);
  assert.equal(a.changes([newer])[0].diff,null);
  tab.document.hidden=true;
  b.remember(progress,[p]);
  assert.equal(JSON.parse(stored).done,200);
  tab.document.hidden=false;
  a.remember(progress,[q,newer],{rows:[q]},{rows:[q]},{rows:[q,q]},{rows:[newer]});
  b.remember({...progress,done:202,counts:[1,2,3]},[p],{rows:[]});
  const saved=JSON.parse(stored);
  assert.equal(saved.done,3403);
  assert.equal(saved.vectors,299594);
  assert.deepEqual(saved.payments,[key]);
  assert.deepEqual(saved.journey,[key]);
  assert.deepEqual(saved.swaps,[key]);
  assert.deepEqual(saved.floors,[newer.key]);
  assert.deepEqual(saved.scores,{[key]:[2,69,80,143],[newer.key]:[0,3,4,5]});
  assert.deepEqual(Array.from(a.changes([q])[0].diff),[19,0,23]);
  const c=tab.window.kiraraGoldHistory(()=>true);
  assert.equal(c.changes([p,newer],{rows:[q]}).length,0);
  assert.equal(c.changes([q,newer],{rows:[newer]})[0].newBuy,true);
  assert.equal(c.changes([q,newer],null,{rows:[newer]})[0].newPath,true);
  assert.equal(c.changes([q,newer],null,null,{rows:[newer]})[0].newSwap,true);
  assert.equal(c.changes([q,newer],null,null,{rows:[q]}).length,0);
});
test('Compare four-gold results with the old roster only after selection on identical team keys',()=>{
  const manifest={original:{series:'yanfei-payment-revisit-2',teams:[{key:'a',dps:105},{key:'b',dps:40},{key:'c',dps:23}]},
    invalid:{series:'old',teams:[{key:'d',dps:50}]}};
  const rec=(key,stage,n)=>({key,stage,dps:[7,n,432]});
  const first={rows:[rec('a',0,90),rec('d',0,300),rec('a',1,120),rec('b',0,60)]};
  const next={rows:[rec('c',0,20),rec('c',1,30),rec('c',2,29)]};
  const {rounds,total}=ctx.window.kiraraValueBaseline([first,next,null,first],manifest);
  assert.equal(total,3);
  assert.deepEqual(Array.from(rounds,r=>r.list.length),[3,2,1]);
  assert.deepEqual(Array.from(rounds,r=>r.growth),[null,20,9]);
  assert.deepEqual(Array.from(rounds,r=>r.avg),[1,11,6]);
  assert.deepEqual(Array.from(rounds,r=>r.ahead),[1,2,1]);
  assert.equal(rounds[0].list[0].key,'a');
  assert.equal(rounds[0].list[0].diff,-15);
  assert.equal(ctx.window.kiraraValueBaseline([next]).total,0);
  assert.equal(first.rows[0].dps[1],90);
});
test('The three fees must cover every eligible pair and payment',()=>{
  assert.ok(view.valid(progress));
  for(const change of [{done:3404},{latest:'yanfei+nicole+xingqiu'},{latest:'nicole+nicole+xingqiu'},
    {latest:'pingmo+thoma+yelan'},{samples:1},{counts:[28197,80072,191324]},{targets:[1,2,3]}]){
    assert.equal(view.valid({...progress,...change}),false);
  }
});
test('Blind search stages exclude duplicates and unsupported counts',()=>{
  const row={key,dps:[100,200,300],stage:0};
  const msg={series:'open-three-five-1',at:1,sizes:[null,32,12],rows:[row],active:[{key,gen:4,action:'test'}],
    phase:'training',stage:0,completed:16896};
  assert.ok(view.validTeams(msg));
  for(const change of [{series:'v2'},{sizes:[312,32,12]},{rows:[row,row]},{phase:'failed'},
    {active:[{key,gen:5,action:'test'}]},{rows:[{...row,key:'fischl+pingmo+xingqiu'}]},
    {rows:[{...row,dps:[93,-3,7]}]},{rows:[{...row,dps:[1,2]}]}]){
    assert.ok(!view.validTeams({...msg,...change}));
  }
});
test('4-gold estimates must match across adjacent edges',()=>{
  const edge={base:112,open:143,fixed:130,flex:135,before:117,offers:33};
  const row={key,edges:[{...edge,g:4},{...edge,g:5,base:143}]};
  const doc={series:'fixed-increment-1',at:1,total:12,active:[],rows:[row]};
  assert.ok(view.validBuy(doc));
  assert.ok(!view.validBuy({...doc,rows:[row,row]}));
  assert.ok(!view.validBuy({...doc,rows:[{key,edges:[row.edges[0],{...row.edges[1],base:140}]}]}));
});
test('The four-purchase benchmark checks both edge totals and trial counts',()=>{
  const live={series:'blind-one-more-v1',total:80,width:4,done:1,at:10,tried:41,offers:6500,
    observed:64000,active:[{key,g:5,i:2,n:3,phase:'test'}]};
  assert.ok(view.validSlates(live));
  assert.ok(!view.validSlates({...live,done:80}));
  const stats=count=>({count,shortlist:4*count,standalone:2048*count,offers:30*count,
    vs:Object.fromEntries(['random','pilot','average','all'].map(k=>[k,{diff:329,half:500}])),
    results:Object.fromEntries(['random','pilot','average','neural','all'].map(k=>[k,
      {hits:k==='all'?count:count/2,miss:k==='all'?0:50,avg:1500,middle:2000,trials:count*128*(k==='all'?30:4)}]))});
  const doc={...live,source:'d'.repeat(64),train:3323,test:1024,screen:128,verified:603136,ranked:160*30*128,
    pooled:stats(160),levels:[stats(80),stats(80)]};
  assert.ok(view.validSlates(doc));
  for(const item of [{train:3324},{screen:512},{width:3},{ranked:1},{levels:[stats(80)]}]){
    assert.ok(!view.validSlates({...doc,...item}));
  }
  doc.levels[0].results.neural.hits++;
  assert.ok(!view.validSlates(doc));
  if(fs.existsSync(file('slates-data'))){
    assert.ok(view.validSlates(JSON.parse(fs.readFileSync(file('slates-data'),'utf8'))[0]));
  }
});
test('Transferred-team candidates have disjoint counts and a bounded live feed',()=>{
  const doc={series:'open-neighbors-1',sizes:[64,12,4],total:3291,done:245,at:102,rows:[],
    stage:-1,planned:3872400,completed:245*432,active:[{key,action:'duel',gen:0}]};
  assert.ok(view.validTransfer(doc));
  for(const patch of [{total:3403},{done:3300},{completed:3872401},{stage:1},
    {finished:true},{sizes:[32,12,4]},{active:[{key,action:'broken'}]}]){
    assert.ok(!view.validTransfer({...doc,...patch}));
  }
  assert.ok(view.validTransfer({...doc,done:3291,stage:0,active:[],
    rows:[{key,stage:0,dps:[150000,180000,200000]}]}));
});
test('All eligible teams appear exactly once with correct cost totals and no screened scores',()=>{
  const record=JSON.parse(fs.readFileSync(file('inventory-data'),'utf8'))[0];
  assert.ok(view.validInventory(record));
  assert.equal(record.rows.length,3403);
  assert.ok(record.rows.every(v=>v.length===7));
  assert.equal(record.rows.filter(r=>r[1]==='四金前列'&&r[2]).length,40);
  assert.ok(!view.validInventory({...record,rows:record.rows.slice(0,-1)}));
  const old=record.rows[1];
  record.rows[1]=record.rows[0];
  assert.ok(!view.validInventory(record));
  record.rows[1]=old;
  record.rows[1][5][0]++;
  assert.ok(!view.validInventory(record));
});
if(fs.existsSync(file('order-data'))){
  test('The driver order control is a common 12-party study at both lengths',()=>{
    const record=JSON.parse(fs.readFileSync(file('order-data'),'utf8'))[0];
    assert.ok(view.validOrder(record));
    record.rows[0].menu[0][0]=record.rows[0].menu[0][1];
    assert.ok(!view.validOrder(record));
  });
}
test('Published nominations stay sealed and missing measurements never count as misses',()=>{
  const panel=ctx.window.kiraraNominations({known:k=>k.split('+').every(p=>data[p])});
  const doc=JSON.parse(fs.readFileSync(file('nominations-data'),'utf8'))[0];
  assert.ok(panel.valid(doc));
  const earlier=new Set([...doc.held,...Object.values(doc.full).flat()]);
  assert.equal(earlier.size,116);
  const rows=[...earlier].map((key,i)=>({key,stage:0,dps:[1,i+1,i*3+1],steps:[{value:i},{value:i*2}]}));
  assert.equal(panel.compare(doc,rows.slice(0,79)),null);
  assert.ok(!panel.compare(doc,rows.slice(0,80)).complete);
  const full=panel.compare(doc,rows);
  assert.ok(full.complete);
  assert.ok(full.groups.every(g=>g.detail.length===12&&g.stats[1].hits-g.stats[0].hits===g.n-g.lost));
  if(fs.existsSync(file('value-data'))){
    const reference=JSON.parse(fs.readFileSync(file('value-data'),'utf8'))[0];
    const actual=panel.compare(doc,reference.rows);
    assert.ok(actual.complete);
    for(const [j,keys] of [['raw','learn'],['raw4','learn4'],['raw5','learn5']].entries()){
      for(const [i,k] of keys.entries()){
        const a=actual.groups[j].stats[i];
        assert.equal(a.hits,reference.evaluation.audit[k].hits);
        assert.ok(Math.abs(a.full-reference.evaluation.full[k].middle)<=1);
      }
    }
  }
  doc.audit.learn[1]=doc.audit.learn[0];
  assert.equal(panel.valid(doc),false);
});
test('Real direct purchase comparison excludes ambiguous budgets and mixed sample groups',()=>{
  const live={series:'observed-purchases-1',phase:'measure',total:212,done:55,at:1,active:[{key,action:'measure'}]};
  assert.ok(view.validDirect(live));
  assert.ok(!view.validDirect({...live,total:76}));
  assert.ok(!view.validDirect({...live,phase:'verify',total:76}));
  const stats=(teams,count)=>({teams,count,offers:30*count,
    results:Object.fromEntries(['random','average','neural','race','all'].map(m=>[m,{
      avg:10,middle:11,hits:m==='all'?count:count/2,trials:count*(m==='all'?30*128:512),
      miss:m==='all'?0:2,diff:0,half:5}]))});
  const cohort=n=>({pooled:stats(n,n*2),levels:[stats(n,n),stats(n,n)]});
  const ledger={training:(136*2+8300)*24,verified:400*1024,screen:152*30*128,telemetry:152*24,race:152*512};
  ledger.total=Object.values(ledger).reduce((a,b)=>a+b);
  const d={series:live.series,source:'2'.repeat(64),train:136,teachers:8300,width:4,probe:24,screen:128,test:1024,
    evaluation:{relay:cohort(64),final:cohort(12)},ledger};
  assert.ok(view.validDirect(d));
  d.evaluation.final.levels[1].results.race.trials++;
  assert.ok(!view.validDirect(d));
  if(fs.existsSync(file('direct-data')))assert.ok(view.validDirect(JSON.parse(fs.readFileSync(file('direct-data')))[0]));
});
test('Motion comparison has separate counts and two independent search rounds',()=>{
  const d={series:'open-motion-selection-1',phase:'propose',done:115,total:144,at:10,
           rows:[],active:[{key,gen:0,action:'propose'}]};
  assert.ok(view.validMotion(d));
  const e={...d,phase:'first',total:24,done:1,rows:[{stage:0,key,dps:[100,200,300]}]};
  assert.ok(view.validMotion(e));
  assert.ok(!view.validMotion({...d,phase:'learn'}));
  assert.ok(!view.validMotion({...e,phase:'next',total:8}));
  assert.ok(!view.validMotion({...e,done:2}));
  assert.ok(!view.validMotion({...e,rows:[{stage:2,key,dps:[100,200,300]}]}));
  assert.ok(!view.validMotion({...e,source:'a'.repeat(64)}));
});
for(const label of ['value','buy','transfer','motion']){
  const read=k=>JSON.parse(fs.readFileSync(file(k),'utf8'))[0];
  if(!fs.existsSync(file(label+'-data')))continue;
  const doc=read(label+'-data');
  test('All frozen '+label+' assets resolve to the audited prices and tested scripts',()=>{
    assert.ok(({value:view.validTeams,buy:view.validBuy,transfer:view.validTransfer,motion:view.validMotion})[label](doc));
    if(['motion','transfer'].includes(label)&&fs.existsSync(file('value-data'))){
      const first=new Set(read('value-data').rows.map(t=>t.key));
      if(label==='motion'&&fs.existsSync(file('transfer-data')))for(const r of read('transfer-data').rows)first.add(r.key);
      assert.ok(doc.rows.every(row=>!first.has(row.key)));
    }
    const seen=new Map();
    for(const row of doc.rows){
      if(!seen.has(row.bucket))seen.set(row.bucket,read(label+'-'+row.bucket+'-data'));
      const bucket=seen.get(row.bucket);
      assert.equal(bucket.source,doc.source);
      if(label!=='buy'){
        const team=bucket.rows[row.key];
        assert.ok(card.validTeam(team,row));
        if(row.byTier)row.byTier.forEach((p,j)=>{
          const ref=team.levels[j][0];
          assert.deepEqual(p.gear,ref.gear.map(x=>x.slice(0,3)));
          assert.deepEqual(p.slot,ref.slot);
          assert.deepEqual(p.share,ref.share);
          assert.deepEqual(p.burst,ref.burst);
        });
      }
      else assert.ok(card.validEdge(bucket,row));
    }
  });
}


test('Paid roster decisions keep both no-buy comparisons and a recoverable script for every cell',()=>{
  const status={series:'team-without-refunds-1',phase:'screen',done:11,total:256,at:125,
    active:[{key,g:3,action:'screen'}]};
  assert.ok(view.validSwap(status));
  for(const update of [{done:257},{phase:'done'},{phase:'other'},{active:[{key,g:6,action:'screen'}]}]){
    assert.equal(view.validSwap({...status,...update}),false);
  }
  if(!fs.existsSync(file('swap-data')))return;
  const [doc]=JSON.parse(fs.readFileSync(file('swap-data'),'utf8'));
  const [pages]=JSON.parse(fs.readFileSync(file('swap-0-data'),'utf8'));
  assert.ok(view.validSwap(doc));
  assert.ok(view.validSwapPlans(pages,doc));
  for(const mutate of [
    x=>x.rows[0].acts.open.g--,
    x=>x.rows[0].diffs.gain.value+=7,
    x=>x.metrics[1].swaps++,
    x=>x.counts.verification-=2048,
    x=>x.rows[0].acts.paid.kind='',
    x=>x.rows.pop()
  ]){
    const changed=JSON.parse(JSON.stringify(doc));
    mutate(changed);
    assert.equal(view.validSwap(changed),false);
  }
  const i=doc.rows[0].acts.base.index;
  pages.plans[i].p.n=512;
  assert.equal(view.validSwapPlans(pages,doc),false);
});


test('Lowest legal fee and the increment receipt share the same held-out panel',()=>{
  const msg={series:'open-price-floor-1',phase:'screen',total:2842,done:501,at:1,active:[{key,gen:0,action:'screen'}]};
  assert.ok(view.validFloor(msg));
  for(const patch of [{done:2900},{total:1176},{phase:'unknown'},{phase:'done'},{active:[{key,gen:6,action:'edit'}]}])
    assert.equal(view.validFloor({...msg,...patch}),false);
  if(!fs.existsSync(file('floor-data')))return;
  const [doc]=JSON.parse(fs.readFileSync(file('floor-data'),'utf8'));
  assert.ok(view.validFloor(doc));
  for(const t of doc.rows){
    const [d]=JSON.parse(fs.readFileSync(file('floor-'+t.bucket+'-data'),'utf8'));
    assert.ok(view.validFloorPart(d,t,doc),t.key);
    const edge=Object.values(t.edges)[0];
    d.plans[edge.index].art[0][0][0]='other';
    assert.equal(view.validFloorPart(d,t,doc),false);
  }
  for(const mutate of [
    x=>x.rows[0].levels.shift(),
    x=>x.counts.purchase+=128,
    x=>x.rows[0].edges['3'].change.value+=3,
    x=>x.wins[0][0]++,
    x=>x.rows.pop()
  ]){
    const changed=structuredClone(doc);
    mutate(changed);
    assert.equal(view.validFloor(changed),false);
  }
});


test('The joined ledger counts complete phases once and deduplicates new parties',()=>{
  const fixed={rows:[{key:'abc',selection:200,verified:80}]};
  const g=k=>({key:k});
  const work=ctx.window.kiraraValueWork;
  const data={scan:progress,main:{source:'v',rows:[g('a'),g('a'),g('b')],samples:[12,123]},
    second:{source:'v',screened:102,samples:[13,7],rows:[g('c')]},
    third:{source:'v',ledger:{total:110},samples:[44],rows:[g('d')]},
    buy:fixed,paths:{...fixed,source:'v',selection:124,verified:61},
    direct:{ledger:{total:202},source:'u'},slates:{tried:3},
    swap:{source:'v',counts:{total:22}},floor:{source:'v',counts:{total:44},rows:[g('a'),g('new')]}};
  const z=work(data);
  assert.equal(z.teams,5);
  assert.equal(z.complete,false);
  assert.equal(z.total,progress.samples+135+122+110+280+185+202+384+22+44);
  assert.equal(work({main:{completed:10,partial:5},third:{phase:'fit'}}).total,15);
  assert.equal(work({scan:progress}).complete,true);
});
