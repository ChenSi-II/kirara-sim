// Run with node --test tools/dps/test_dashboard.cjs. Use the production script
// with minimal DOM shims. No connection to the server or browser is required.
const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const script = fs.readFileSync(path.join(__dirname, 'dashboard', 'kirara.js'), 'utf8');

function mount(search) {
  const storage = new Map();
  const document = {
    querySelectorAll: () => [],
    querySelector: () => ({addEventListener() {}, classList: {add() {}}}),
    addEventListener() {},
    hidden: false,
  };
  const page = vm.createContext({
    document, window: document, setInterval() {}, clearTimeout() {},
    ...(search===undefined?{}:{URLSearchParams,location:{search,hash:'',origin:'https://example.org'}}),
    fetch: () => new Promise(() => {}), AbortSignal: {timeout() {}},
    localStorage: {getItem: k => storage.get(k) || null, setItem: (k, v) => storage.set(k, v)},
  });
  const run = code => vm.runInContext(code, page);
  run(script);
  run('index={meta:{seedSpace:"120s"},begin:1000,rev:11,teams:[{id:"ink",points:[]}]};' +
      'pulse={ts:1100}; revision=index.rev; visitReady=true;');
  return {page, run, storage};
}

test('Hu Tao reads the full shadow count and quest roster for each preview', () => {
  const {run, page} = mount();
  for (const [version, cap] of [['7.3.50', 4], ['7.3.52', 3]]) {
    const full = [...Array(cap).fill(0), 1];
    page.data = {n: 1, trace: {hutao: {
      enabled: true, windows: 1, shadows: [full, full, full],
      hits: [1,1,1,0], damage: [1,1,1,0], vaped: [1,1,1,0],
      fullVapes: [1,1,1], offWindow: 0,
    }}};
    page.version = version;
    const html = run('index.meta.version=version; mechanicsView(data)');
    assert.match(html, /100\.0%<\/b>前三发满影/);
    assert.ok(html.includes('至多 ' + cap + ' 层蝶影'));
    assert.ok(html.includes('累计 3 次满影起手'));
    for (const name of ['shenhe', 'chongyun']) {
      assert.equal(run("hasQuest('" + name + "')"), version === '7.3.52');
    }
    assert.equal(run("hasQuest('hutao')"), true);
  }
});

function fieldPage() {
  const panel=mount('?edition=field&scout=value');
  const row=(g,team,lead)=>[g,team,null,null,1,0,128,0,1750000000,null,null,10,'abc',lead,63,1,.95,1];
  panel.page.list=[
    {id:'a',title:'站场一',names:['sandrone','vesna','x','y'],min:1,max:5,
      points:[row(1,50,45),row(4,75,61),row(5,95,58)]},
    {id:'b',title:'站场二',names:['sandrone','c','x','y'],min:2,max:5,
      points:[row(2,95,62),row(4,100,55),row(5,90,64)]},
    {id:'c',title:'站场三',names:['vesna','mitya','x','y'],min:1,max:5,
      points:[row(1,110,91),row(4,200,112),row(5,212,121)]}
  ];
  panel.run("index.teams=list;index.meta.drivers=['sandrone','vesna'];catalog={characters:{}};"+
    "teams=Object.fromEntries(list.map(t=>[t.id,t]));readHash()");
  return panel;
}

test('field edition has its own routes, no scout override, and picks the requested on-field carry',()=>{
  const {run,page}=fieldPage();
  assert.equal(run("dataPrefix"),'kirara-120-field-');
  assert.equal(run("home()"),'https://example.org/?edition=field');
  assert.equal(run("scoutPage"),false);
  assert.equal(run("S.team"),'b');
  assert.equal(run("S.gold"),4);
  page.location.hash='#driver=vesna&g=4';
  assert.equal(run("readHash(); S.team"),'c');
  assert.equal(run("priorityTeams('vesna').map(t=>t.id).join(',')"),'c');
  assert.equal(run("matches(teams.c,'薇丝娜')"),true);
  page.location.hash='#driver=vesna&team=a&g=5';
  assert.equal(run("readHash(); S.team"),'a');
});

test('screen recall uses exact four-gold leaders even in budget mode',()=>{
  const {run,page}=fieldPage();
  page.list[1].points[0][1]=2000;
  page.list[1].screen={score:44,rank:7,qualified:340,passed:true,lists:['全池提名','定向复选']};
  page.list[2].screen={score:30,rank:null,qualified:330,passed:false,lists:[]};
  const html=run("S.mode='cap'; screenReview(index.meta.drivers)");
  assert.match(html,/前十的有 1 支/);
  assert.match(html,/全池提名选中 1 支/);
  assert.match(html,/未达标/);
  assert.match(html,/data-g="4" data-actual="1">100 /);
});

test('one additional gold displays paired differences and keeps the five-gold board unchanged',()=>{
  const {run,page}=fieldPage();
  run("catalog={characters:{sandrone:{name:'桑多涅',rarity:5}},weapons:{zero:{name:'初始武器',rarity:4},limited:{name:'限定武器',rarity:5}}}");
  page.base={team:'b',gold:4,members:[{name:'sandrone',cons:0,weapon:'zero',refine:5}],
    increment:{n:96,team:104,own:54,seed:332,tally:{options:9},checks:[
      {axis:0,cons:1,weapon:'zero',refine:5,valid:true,team:{mean:105,delta:1,half:2},own:{mean:54,delta:0,half:1},script:'a'},
      {axis:1,cons:0,weapon:'limited',refine:1,valid:true,team:{mean:121,delta:17,half:1},own:{mean:65,delta:11,half:1},script:'b'}
    ]}};
  const html=run('purchaseView(base,purchaseRows(base))');
  assert.ok(html.indexOf('限定武器精1')<html.indexOf('0 命 → 1 命'));
  assert.match(html,/差异不明确/);
  assert.equal(run("purchaseCSV(base,purchaseRows(base))[1][5]"),17);
  assert.equal(run("point(teams.b,5,'exact',1)[1]"),90);
  page.base.increment.checks[1].cons=1;
  assert.equal(run('purchaseRows(base).length'),0);
  page.base.increment.checks[1].cons=0;
  page.base.increment.checks[1].own.mean=800;
  assert.equal(run('purchaseRows(base).length'),0);
});

test('field caps honor the selected metric, skip future prices and can spend less for a tie',()=>{
  const {run}=fieldPage();
  assert.equal(run("driverBest('sandrone',3,'exact')"),undefined);
  assert.equal(run("driverBest('sandrone',3,'cap').p[0]"),2);
  assert.equal(run("driverBest('sandrone',4,'cap',13).p[0]"),2);
  assert.equal(run("driverBest('sandrone',4,'exact',13).team.id"),'a');
  assert.equal(run("driverBest('sandrone',5,'exact').team.id"),'a');
  assert.equal(run("driverBest('sandrone',5,'cap').p[0]"),4);
  assert.equal(run("driverBest('sandrone',5,'cap',13).p[0]"),5);
  assert.equal(run("teams.b.points[1][1]=95;driverBest('sandrone',5,'cap').p[0]"),2);
  assert.equal(run("S.view='rank';S.rankBy='personal';point(teams.a,5,'cap',rankMetric())[0]"),4);
  assert.equal(run("S.view='board';point(teams.a,5,'cap',rankMetric())[0]"),5);
  assert.equal(run("location.hash='#view=changes&mode=cap&by=personal';readHash();rankMetric()"),13);
  assert.match(run("leadCells(4,['sandrone'],'cap',13)"),/data-lead="b" data-driver="sandrone" data-g="4" data-cost="2"/);
});

test('fixed-team endpoints distinguish the full investment from the highest damage',()=>{
  const {run}=fieldPage();
  const html=run("S.mode='cap';fieldEndpoints(teams.b)");
  assert.match(html,/本队满配 · 5 金[\s\S]*?<b>90<\/b>/);
  assert.match(html,/本队峰值 · 4 金[\s\S]*?<b>100<\/b>/);
  assert.match(html,/本队起步 · 2 金[\s\S]*?<b>95<\/b>/);
  assert.equal(run('teams.b.points.pop();fieldEndpoints(teams.b)'),"");
});

test('overview exports one leader per price and driver and links to the actual spend',()=>{
  const {run}=fieldPage();
  run("catalog.characters.sandrone={name:'桑多涅'};S.mode='cap';S.leadBy=13");
  assert.equal(run("leaderRows().length"),11);
  assert.ok(run("leaderRows().every(row=>row.length===17)"));
  assert.equal(run("leaderRows()[7].slice(0,5).join('|')"),'桑多涅|个人 DPS|预算内最高|4|2');
  assert.equal(run("leaderRows()[7][8]"),62);
  assert.equal(run("leaderRows()[7].at(-1)"),'https://example.org/?edition=field#view=board&team=b&g=2');
  assert.equal(run("S.leadBy=1;leaderRows()[7][4]"),4);
  assert.equal(run("S.mode='exact';leaderRows().length"),8);
  assert.ok(run('leaderRows().slice(1).every(r=>r[3]===r[4])'));
});

test('the personal objective has its own verified script and spend without changing the main curve',()=>{
  const {run}=fieldPage();
  run("catalog.characters.sandrone={name:'桑多涅'};index.specialists={sandrone:[{team:'a',alt:0,point:list[0].points[0]},"
    +"{team:'b',alt:2,point:list[1].points[0].map((v,i)=>i===13?81:v)},"
    +"{team:'a',alt:1,point:list[0].points[1].map((v,i)=>i===13?80:v)}]};"
    +"location.hash='#view=changes&by=focus&mode=cap';readHash()");
  assert.equal(run("S.leadBy"),'focus');
  assert.equal(run("specialistBest('sandrone',3,'exact')"),undefined);
  assert.equal(run("specialistBest('sandrone',4,'cap').alt"),2);
  assert.equal(run("specialistBest('sandrone',4,'exact').p[13]"),80);
  assert.equal(run("driverBest('sandrone',4,'cap',13).p[13]"),62);
  assert.equal(run("leaderRows()[4][1]"),'个人优先');
  assert.equal(run("leaderRows()[4][8]"),81);
  assert.match(run("leaderRows()[4].at(-1)"),/team=b&g=2&alt=2&at=1750000000$/);
  assert.match(run("leadOverview()"),/data-cost="2" data-plan="2"/);
  assert.match(run("leadOverview()"),/value="focus" selected/);
  assert.equal(run('planTitle({personalPick:true,variant:2})'),'个人优先');
  assert.equal(run("delete index.specialists;readHash();S.leadBy"),1);
});

function expandedPage(){
  const panel=mount('?edition=liyue&scout=value');
  const row=(g,team,lead)=>[g,team,null,null,2,0,320,0,1750000000,null,null,10,'abc',lead,45,1,.4,1];
  panel.page.list=[
    {id:'a',title:'刻晴站场',names:['keqing','qingping','fischl','kirara'],min:0,max:20,rite:true,
      points:[row(0,95,58),row(4,110,62),row(20,225,65)]},
    {id:'b',title:'刻晴双雷',names:['keqing','fischl','furina','nahida'],min:2,max:34,rite:false,
      points:[row(2,120,59),row(4,130,60),row(34,195,77)]},
    {id:'c',title:'魈站场',names:['xiao','shenhe','chongyun','pingmo'],min:3,max:39,rite:true,
      points:[row(3,80,40),row(4,117,43),row(39,350,112)]},
    {id:'d',title:'魈站场',names:['xiao','xianyun','furina','pingmo'],min:4,max:46,rite:true,
      points:[row(4,160,50),row(46,390,110)]},
  ];
  panel.run("index.teams=list;index.meta.drivers=['xiao','keqing'];index.meta.ranges={xiao:[3,46],keqing:[0,34]};"+
    "catalog={characters:{keqing:{name:'刻晴',element:'electro'},xiao:{name:'魈',element:'anemo'},qingping:{name:'青枰'},fischl:{name:'菲谢尔'}}};"+
    "teams=Object.fromEntries(list.map(t=>[t.id,t]));readHash()");
  return panel;
}

test('expanded edition keeps zero-gold links and clamps an unsupported exact budget to its driver range',()=>{
  const {run,page}=expandedPage();
  assert.equal(run("dataPrefix"),'kirara-120-liyue-');
  assert.equal(run("home()"),'https://example.org/?edition=liyue');
  assert.equal(run('scoutPage'),false);
  assert.equal(run('S.team'),'d');
  assert.equal(run('firstGold()'),0);
  page.location.hash='#driver=keqing&g=0';
  assert.equal(run("readHash();S.team+':'+S.gold"),'a:0');
  assert.equal(run("leaderRows().find(r=>r[0]==='刻晴'&&r[3]===0).at(-1)"),
    'https://example.org/?edition=liyue#view=board&team=a&g=0');
  page.location.hash='#driver=keqing&g=46';
  assert.equal(run("readHash();S.team+':'+S.gold"),'b:34');
  page.location.hash='#driver=keqing&g=46&mode=cap';
  assert.equal(run("readHash();S.team+':'+S.gold"),'a:46');
  page.location.hash='#team=a&g=0&alt=4&at=1750000000';
  assert.equal(run("readHash();S.team+':'+S.gold+':'+S.alt"),'a:0:4');
  page.location.hash='#team=a&g=4&alt=12&at=1750000000';
  assert.equal(run("readHash();S.team+':'+S.gold+':'+S.alt"),'a:4:12');
  page.location.hash='#team=a&g=4&alt=012&at=1750000000';
  assert.equal(run("readHash();S.alt"),0);
  assert.match(run("leadCells(0,index.meta.drivers,'exact',1,true)"),/3 金起步/);
  assert.match(run("leadCells(46,index.meta.drivers,'exact',1,true)"),/最高 34 金/);
  assert.match(run('fieldEndpoints(teams.a)'),/本队起步 · 0 金/);
});

test('checkpoint rosters leave gaps blank and exact navigation visits measured points only',()=>{
  const {run,page}=expandedPage();
  run("teams.a.milestones=true;index.meta.milestones=1");
  page.location.hash='#view=board&team=a&g=9';
  assert.equal(run("readHash();S.gold"),4);
  assert.equal(run('point(teams.a,9)'),null);
  assert.equal(run("point(teams.a,9,'cap')[0]"),4);
  assert.equal(run("stepGold(1)"),20);
  assert.equal(run("stepGold(-1)"),0);
  assert.match(run('fieldEndpoints(teams.a)'),/0、4、20 金/);
  assert.match(run('tableTab()'),/data-go="20"/);
  assert.doesNotMatch(run('tableTab()'),/data-go="19"/);
  page.location.hash='#view=rank&coverage=milestones&g=4';
  assert.equal(run("readHash();list.filter(inRanking).map(x=>x.id).join()"),'a');
  assert.equal(run('stepGold(1)'),5);
  assert.equal(run("S.rankExtent='full';list.filter(inRanking).length"),3);
  page.location.hash='#view=board&team=a&g=9&mode=cap';
  assert.equal(run("readHash();S.gold"),9);
  assert.equal(run('stepGold(-1)'),8);
});

test('build directory verifies spend, preserves option order and carries actual budget to CSV',()=>{
  const {run,page}=expandedPage();
  run("catalog.characters.kirara={name:'绮良良',rarity:4};catalog.weapons={fav:{rarity:4,name:'西风'},limited:{rarity:5,name:'限定'},amosbow:{rarity:5,name:'阿莫斯'}};catalog.sets={test:'测试'};index.meta.configurations={0:2}");
  const row=()=>[[6,'fav',5,'test',90],[6,'fav',5,'test',90],[6,'fav',5,'test',90],[6,'fav',5,'test',90]];
  const second=row();second[1]=[6,'amosbow',1,'test',90];
  page.bundle={rev:11,gold:0,teams:{a:[[95,2,320,58,false,row()],[98,1,96,59,false,second]]}};
  assert.equal(run("const options0=costedBuilds(bundle,0);options0.length"),2);
  assert.equal(run("chooseBuilds(options0,'qingping',6,'party')[0].variant"),0);
  assert.equal(run("chooseBuilds(options0,'qingping',6,'party').length"),2);
  assert.equal(run("chooseBuilds(options0,'qingping',6,'four').length"),1);
  assert.equal(run("chooseBuilds(options0,'keqing',2,'').length"),0);
  assert.equal(run("chooseBuilds(options0,'xiao',6,'').length"),0);
  assert.equal(run("chooseBuilds(options0,'',6,'','minimum','team')[0].variant"),1);
  assert.equal(run("chooseBuilds(options0,'',6,'','entry','own')[0].variant"),1);
  assert.equal(run("chooseBuilds(options0,'',6,'','one').length"),0);
  assert.equal(run("buildCSV(options0)[2].at(-1)"),'https://example.org/?edition=liyue#view=board&team=a&g=0&alt=1&at=1750000000');
  assert.ok(run("buildCSV(options0).every(r=>r.length===36)"));
  assert.throws(()=>run("costedBuilds(bundle,4)"),/更新/);
  second[1][1]='limited';
  assert.throws(()=>run("costedBuilds(bundle,0)"),/校验/);
});

test('multi-character equipment caps combine exclusions, optional and required allies before grouping by team',()=>{
  const {run}=expandedPage();
  run(`catalog.weapons={limited:{rarity:5},skywardharp:{rarity:5},free:{rarity:4}};
    const yes={unit:'keqing',mode:'require',cons:6,weapon:0},no={unit:'furina',mode:'exclude'};
    const limit={unit:'fischl',mode:'optional',cons:6,weapon:1};
    function makeTest(id,variant,mean,own,refine) {
      return {t:teams[id],party:teams[id].names.map(name=>({name,cons:6,
        weapon:name==='fischl'?'limited':'skywardharp',refine})),gold:4,variant,primary:120,mean,own};
    }
    const trialPlans=[makeTest('a',0,120,88,2),makeTest('a',1,122,80,1),
      makeTest('a',2,117,95,1),makeTest('b',0,125,94,1),makeTest('d',0,150,99,1)];`);
  assert.equal(run("chooseBuilds(trialPlans,'',6,'','','team',[yes,no,limit]).length"),2);
  assert.equal(run("chooseBuilds(trialPlans,'',6,'','','team',[yes,no,limit],true)[0].variant"),1);
  assert.equal(run("chooseBuilds(trialPlans,'',6,'','','own',[yes,no,limit],true)[0].variant"),2);
  assert.equal(run("chooseBuilds(trialPlans,'',6,'','','team',[limit],true).length"),3);
  assert.equal(run("chooseBuilds(trialPlans,'',6,'','','team',[{...limit,mode:'require'}],true).length"),2);
  assert.equal(run("chooseBuilds(trialPlans,'',6,'','','team',[{...yes,cons:5}]).length"),0);
});

test('budget filters distinguish paid copies from free constellations and standard weapons',()=>{
  const {run}=expandedPage();
  run("index.meta.freeC1=['xiao'];catalog.characters.xiao.rarity=5;catalog.characters.keqing.rarity=5;"+
      "catalog.weapons={limited:{rarity:5},skywardharp:{rarity:5},free:{rarity:4}};"+
      "const party=[{name:'xiao',weapon:'limited',refine:1,cons:1},{name:'keqing',weapon:'skywardharp',refine:1,cons:6},"+
      "{name:'fischl',weapon:'free',refine:5,cons:6},{name:'qingping',weapon:'free',refine:5,cons:6}]");
  assert.ok(run("spendingFits(party,'minimum')&&spendingFits(party,'one')&&spendingFits(party,'carry')"));
  assert.equal(run("spendingFits(party,'entry')"),false);
  assert.equal(run("party[0].cons=2;spendingFits(party,'one')||spendingFits(party,'minimum')"),false);
  assert.equal(run("party[0].cons=1;party[0].weapon='free';party[1].weapon='limited';spendingFits(party,'carry')"),false);
  assert.ok(run("spendingFits(party,'entry')"));
});

test('Rite and driver filters are independent of multi-ally search and support personal ranking',()=>{
  const {run,page}=expandedPage();
  page.location.hash='#view=rank&driver=keqing&rite=yes&sort=personal';
  assert.equal(run("readHash();S.rankQuery='菲谢尔 青枰';list.filter(inRanking).map(t=>t.id).join()"),'a');
  assert.equal(run("rankMetric()"),13);
  assert.match(run("fieldFilters()"),/刻晴站场/);
  assert.equal(run("S.rankQuery='';S.rankRite='no';list.filter(inRanking).map(t=>t.id).join()"),'b');
  assert.equal(run("S.rankRite='';list.filter(inRanking).length"),2);
  assert.equal(run("S.rankDriver='';S.rankRite='yes';list.filter(inRanking).length"),3);
  assert.match(run("weaveLegend({rotation:{wave:true,weaveSlots:[1]},members:[{}, {name:'qingping'}]})"),/青枰/);
  assert.match(run('fieldCoverage({coverage:{teams:402,acceptedFour:390}})'),/390 种/);
  assert.match(run('fieldCoverage({coverage:{four:1000,possible:500,acceptedFour:992,exhaustive:true}})'),/992 队/);
});

test('four-gold version comparison matches the plan, seed and sample count',()=>{
  const {run,page}=expandedPage();
  page.task={team:'a',gold:4,scenes:[{seed:751}],n:192,members:[{name:'keqing'}]};
  page.effect={team:'a',gold:4,n:96,seed:751,old:100,mean:110,change:10,earlier:60,personal:54,
    ownChange:-10,qualified:false,own:{delta:-6,half:2},delta:{delta:10,half:3}};
  run('teams.a.revision=effect;index.meta.revisions={n:96}');
  const summary=run('versionSummary(task)');
  for(const s of ['+10.00%','刻晴个人','旧版未满足','96 场'])assert.ok(summary.includes(s),s);
  for(const d of [{gold:5},{variant:1},{n:95},{scenes:[]},{scenes:[{seed:750}]}]){
    page.invalid={...page.task,...d};
    assert.equal(run('versionSummary(invalid)'),'');
  }
  assert.equal(run('effect.n=32;versionSummary(task)'),'');
  assert.match(run('effect.n=96;effect.unavailable=true;versionSummary(task)'),/未能执行/);
});

test('single changes share the exact four-gold parent, remain separate and have no fabricated missing values',()=>{
  const {run}=expandedPage();
  run(`index.meta.ablation={n:96};
      const fourParent={team:'a',gold:4,n:96,seed:5,id:'frame',mean:123,personal:100};
      const mDoc={members:[{name:'keqing'}],ablation:[
        {...fourParent,label:'刻晴',qualified:true,delta:{delta:42,half:5},own:{delta:-25,half:6}},
        {...fourParent,label:'启玄归属与组队条件',unavailable:true}]}`);
  const html=run('moduleEffects(mDoc,fourParent)');
  assert.match(html,/刻晴个人差值/);
  assert.match(html,/原动作未能执行/);
  assert.match(html,/不能直接相加/);
  assert.doesNotMatch(html,/undefined|NaN/);
  for(const part of ['seed','id','n','team','mean','personal']){
    assert.equal(run(`moduleEffects(mDoc,{...fourParent,${part}:null})`),'');
  }
});

test('version rankings keep team and driver effects separate, including unavailable and identical controls',()=>{
  const {run}=expandedPage();
  run(`teams.a.revision={team:'a',old:100,mean:110,earlier:80,personal:60,change:10,ownChange:-25,
    delta:{delta:10,half:2},own:{delta:-20,half:4},n:48,seed:1};
    teams.b.revision={team:'b',old:120,mean:120,earlier:60,personal:66,change:0,ownChange:10,
    identical:true,delta:{delta:0,half:0},own:{delta:6,half:6},n:48,seed:4};
    teams.c.revision={team:'c',unavailable:true,mean:180,personal:84,n:48,seed:8};
    function orderRev(...args){return revisionTeams(...args).map(t=>t.id).join('')}`);
  assert.equal(run('orderRev()'),'abc');
  assert.equal(run("orderRev('gain',true)"),'bac');
  assert.equal(run("orderRev('loss',true)"),'abc');
  assert.equal(run("orderRev('old')"),'bac');
  assert.equal(run("orderRev('new')"),'cba');
  const [header,a,b,c]=run('revisionCSV(revisionTeams())');
  assert.equal(a[header.indexOf('团队判定')],'提高');
  assert.equal(a[header.indexOf('个人判定')],'降低');
  assert.equal(b[header.indexOf('团队判定')],'逐场相同');
  assert.equal(b[header.indexOf('个人判定')],'区间含零');
  assert.equal(c[header.indexOf('个人判定')],'旧版未能执行');
  assert.equal(c[header.indexOf('旧版团队DPS')],'');
  assert.equal(c.length,header.length);
  assert.match(a.at(-1),/liyue#view=board&team=a&g=4$/);
  assert.equal(run("S.rankDriver='keqing';S.rankRite='yes';orderRev()"),'a');
  assert.equal(run("teams.a.revision.ownIdentical=true;revisionStatus(teams.a.revision,true)"),'逐场相同');
});

test('the default historical board and the classic board retain their published data prefixes',()=>{
  assert.equal(mount('').run("dataPrefix"),'kirara-120-c1-');
  assert.equal(mount('?edition=classic').run("dataPrefix"),'kirara-120-');
  assert.equal(mount('?scout=value').run("scoutPage"),true);
  assert.equal(mount('').run("scoutPage"),false);
});

test('field timeline joins a verified first-sample replay and distinguishes blocked inputs',()=>{
  const {run,page}=fieldPage();
  run("catalog.characters={sandrone:{name:'桑多涅',element:'cryo'},vesna:{name:'薇丝纳',element:'anemo'}}");
  page.doc={members:[{name:'sandrone'},{name:'vesna'}],
    trace:{events:[[1,0,'hold',-1,false],[54,0,'attack',-1,false],[90,0,'attack',-1,false]]}};
  const short=run('timeline(doc)');
  assert.match(short,/35 秒/);
  assert.doesNotMatch(short,/120 秒/);
  page.doc.trace.replay={actions:[[2100,1,'attack'],[5500,0,'charge']],blocked:[[5220,0,'skill_cd',5244]]};
  const html=run('timeline(doc)');
  for(const word of ['120 秒','长E','2A','5500','等战技冷却','24 帧','5 次动作'])
    assert.ok(html.includes(word),word);
  assert.ok(html.indexOf('5220')<html.indexOf('5500'));
  assert.doesNotMatch(html,/烟绯|胡桃|undefined/);
});

const at0 = (g, mean=100000) => [g, mean, null, null, 120, 0, 128, .99, 1100, null, null, 72, 'plan0'];
const at1 = (g, mean, delta, err, same=false) =>
  [g, mean, 100000, delta, 115, 1, 256, .98, 1400, err, same, 188, same?'plan0':'plan1'];

test('reopening compares each gold only once, separates same scripts, gains and noise', () => {
  const {page, run} = mount();
  page.initial = [1,2,3,4,5,6].map(g => at0(g));
  page.next = [at0(1), at1(2, 101000, null, null, true), at1(3, 101000, 300, 400),
               at1(4, 102000, 2300, 350), at1(5, 95000, -4000, 300),
               at1(6, 99999, 12, 500), at0(7)];
  run('index.teams[0].points=initial; remember(); previousVisit=readVisit();');
  assert.equal(run('changes().total'), 0);
  run('index.teams[0].points=next; index.rev=12; pulse.ts=1400; remember();');
  assert.equal(run('changes().total'), 6);
  assert.equal(run('changes().news'), 1);
  assert.equal(run('changes().gains'), 1);
  assert.equal(run('changes().updated'), 5);
  assert.equal(run('changes().group[0].rows.map(r=>r.kind).join()'), 'repeat,flat,gain,down,flat,new');
  assert.equal(run('changes().group[0].top.diff'), 2000);
  assert.equal(run('changes().group[0].top.percent'), .02);
  run('previousVisit=readVisit()');
  assert.equal(run('changes().total'), 0);
});

test('legacy data needs a paired result before announcing a gain', () => {
  const {page,run} = mount();
  page.next=[at1(1,200000,99000,200).slice(0,9)];
  run('index.teams[0].points=next');
  assert.equal(run('changes().gains'), 0);
  assert.equal(run('changes().group[0].leader.kind'), 'pending');
  assert.equal(run('needsHistory()'), true);
  run('changeLog={rev:11,byKey:new Map([["ink-1",[[1100,100000,120,0],[1400,200000,115,1,false,99000,200,202]]]])}');
  assert.equal(run('changes().gains'), 1);
  assert.equal(run('needsHistory()'), false);
});

test('a return to the original build across multiple phases is a retest', () => {
  const {page,run} = mount();
  page.initial=[at0(8),at0(9)];
  run('index.teams[0].points=initial; remember(); previousVisit=readVisit()');
  page.next=[8,9].map(g=>[g,110000,120000,-11000,50,2,512,1,1600,200,false,500,g===8?'plan0':'plan2']);
  run('index.teams[0].points=next');
  assert.equal(run('changes().gains'), 1);
  assert.equal(run('changes().group[0].rows[0].kind'), 'repeat');
  assert.equal(run('changes().group[0].top.diff'), 10000);
  assert.equal(run('changes().group[0].top.test'), null);
});

test('hidden pages do not acknowledge new results or overwrite newer visits', () => {
  const {page,run,storage} = mount();
  page.initial=[at0(8)];
  run('index.teams[0].points=initial; document.hidden=true; remember()');
  assert.equal(storage.size,0);
  run('document.hidden=false; remember(); index.rev=10; pulse.ts=2000; remember()');
  assert.equal(run('readVisit().rev'),11);
  run('index.begin=7000');
  assert.equal(run('readVisit()'),null);
});

test('the small heartbeat merges with history without fetching a full snapshot', () => {
  const {page,run} = mount();
  const p = at1(0,123456,20100,1024);
  page.next=[p];
  page.rows=[[...p.slice(0,9),'ink',...p.slice(9)]];
  run('changeLog={rev:11,byKey:new Map([["ink-0",[[1100,100000,120,0]]]])};' +
      'index.teams[0].points=next; addHistory(rows,12)');
  assert.equal(run('changeLog.rev'),12);
  assert.equal(run('changes("all").group[0].top.p[0]'),0);
  assert.equal(run('changes("all").group[0].top.test.join()'),'20100,1024');
});

test('a tier first measured and later improved during a visit window keeps both facts', () => {
  const {page,run}=mount();
  page.next=[at1(8,125000,26000,400)];
  run('previousVisit={at:1050,points:{}}; index.teams[0].points=next');
  assert.equal(run('needsHistory()'),true);
  run('changeLog={rev:11,byKey:new Map([["ink-8",[[1100,100000,120,0,null,null,null,72,"plan0"],[1400,125000,115,1,false,26000,400,202,"plan1"]]]])}');
  assert.equal(run('changes().total'),1);
  assert.equal(run('changes().news'),1);
  assert.equal(run('changes().gains'),1);
  assert.equal(run('changes().group[0].leader.percent'),.25);
  assert.equal(run('changeLine(changes().group[0].leader).includes(\'data-from="0"\')'),true);
  run('now=()=>3500');
  assert.equal(run('changes("1").gains'),1);
  assert.equal(run('changes("1").news'),1);
  run('now=()=>4800');
  assert.equal(run('changes("1").gains'),1);
  assert.equal(run('changes("1").news'),0);
  run('now=()=>5555');
  assert.equal(run('changes("1").total'),0);
});

test('percentage sort can surface a lower-budget gain with smaller absolute DPS', () => {
  const {page,run}=mount();
  page.large=[at1(30,120000,21000,200)];
  page.small=[at1(2,40000,11000,200)];
  page.small[0][2]=30000;
  run('index.teams[0].points=large; index.teams.push({id:"lotus",points:small}); matches=()=>true');
  assert.equal(run('changes("visit",true).group[0].t.id'),'ink');
  run('changeSort="percent"');
  assert.equal(run('changes("visit",true).group[0].t.id'),'lotus');
  assert.equal(run('changes().group[0].t.id'),'ink');
});

test('the historical comparison uses the phase linked from the chosen window', () => {
  const {run}=mount();
  run('index.archives=[0,1,2]; S.fromPhase=0; previousVisit={points:{"ink-8":[1100,0,0,1]}}');
  const summary=run('phaseSelector({team:"ink",gold:8,phase:3},{phase:3})');
  assert.match(summary,/data-compare-phase="0"/);
  run('S.fromPhase=null');
  assert.match(run('phaseSelector({team:"ink",gold:8,phase:3},{phase:3})'),/data-compare-phase="1"/);
});

test('pairwise input deltas keep the matched uncertainty when changing direction', () => {
  const {page,run}=mount();
  page.lab={reference:100,cases:[{mean:120,delta:20,half:8},{mean:116,delta:16,half:7}],
            pairs:[[[20,8]],[[16,7],[-4,1]]]};
  assert.equal(run('inputDifference(lab,0,2).join()'),'16,7');
  assert.equal(run('inputDifference(lab,1,0).join()'),'-20,8');
  assert.equal(run('inputDifference(lab,1,2).join()'),'-4,1');
  assert.equal(run('inputDifference(lab,2,1).join()'),'4,1');
  assert.equal(run('inputDifference(lab,1,1).join()'),'0,0');
  assert.match(run('labDelta(lab,1,2,120)'),/loss.*-4 ± 1/);
  assert.match(run('labDelta(lab,1,2,120)'),/-3.33%/);
  assert.match(run('labDelta(lab,1,1,120)'),/当前基准/);
  run('delete lab.pairs');
  assert.equal(run('inputDifference(lab,0,2).join()'),'16,7');
  assert.throws(()=>run('inputDifference(lab,2,1)'),/缺少配对数据/);
});

test('actual charged attacks stay distinct from a conditional double skill branch', () => {
  const {page,run}=mount();
  page.d={trace:{yanfei:{bursts:768,doubleHit:0,followUp:0,followVape:0}},rate:.88};
  assert.match(run('actualInputs(d)'),/768 次 Q .*未打出双 E 命中/);
  run('Object.assign(d.trace.yanfei,{doubleHit:700,followUp:500,followVape:250})');
  assert.match(run('actualInputs(d)'),/700 \/ 768/);
  assert.match(run('actualInputs(d)'),/50(\.0)?%/);
  run('d.trace.yanfei.bursts=0');
  assert.match(run('actualInputs(d)'),/未开 Q/);
});

test('when selecting historical end points, both must be published and in order', () => {
  const {run}=mount();
  assert.equal(run("choosePair([0,1,2,3],2,1,'from').join()"),'2,3');
  assert.equal(run("choosePair([0,1,2,3],2,1,'to').join()"),'0,1');
  assert.equal(run("choosePair([0,2,3],0,2).join()"),'0,2');
  assert.equal(run("choosePair([0,2,3],0,null).join()"),'0,3');
  assert.equal(run("choosePair([0],0,1)"),null);
  run('index.archives=[0,1,2]; S.fromPhase=0; S.toPhase=1');
  const summary=run('phaseSelector({team:"ink",gold:8,phase:3},{phase:3})');
  assert.match(summary,/data-compare-phase="0" data-to-phase="1"/);
  assert.match(summary,/从首轮到分段组合/);
});

test('cross-budget input analysis uses equal gold weights and matched errors', () => {
  const {run,page}=mount();
  page.sample={labels:['AZ','2AZ','EAZ'],rows:[
    ['ink',1,1,[0,1],[98,100,120],[[[2,1]],[[22,3],[20,5]]],true],
    ['ink',2,2,[0,1],[995,1000,990],[[[5,6]],[[-5,8],[-10,12]]],true],
    ['ink',3,0,[0,1],[120,140,110],[[[20,6]],[[-10,3],[-30,5]]],false],
    ['lotus',7,4,[0,2],[120,110,90],[[[-10,1]],[[-30,2],[-20,1]]],true],
  ]};
  run("let rows=evaluateInputs(sample,{team:'all',a:0,b:1,enabled:true})");
  assert.equal(run('rows.length'),2);
  assert.equal(run('inputSummary(rows).up'),1);
  assert.equal(run('inputSummary(rows).flat'),1);
  assert.equal(run('inputSummary(rows).down'),0);
  assert.equal(run('inputSummary(rows).median'),.095);
  assert.equal(run("inputSummary(evaluateInputs(sample,{team:'ink',a:1,b:0})).up"),1);
  assert.equal(run("evaluateInputs(sample,{team:'lotus',a:0,b:1}).length"),0);
  assert.throws(()=>run("sample.rows[0][4][1]=110;evaluateInputs(sample,{team:'all',a:0,b:1})"),/实验数值不符/);
});

test('published phase contrasts verify both scripts, timestamps, seed and the factorial identity', async () => {
  const {page,run}=mount();
  const {webcrypto,createHash}=require('node:crypto');
  page.crypto=webcrypto;
  page.TextEncoder=TextEncoder;
  const detail=(phase,body)=>({team:'ink', gold:8, at:1000+phase, phase, mean:100+phase,
    script:'options iteration=128;\n'+body, n:256, scenes:[{seed:701}]});
  const tag=d=>[d.phase,d.at,createHash('sha256').update(d.script.split('\n')[1]).digest('hex').slice(0,16),d.mean];
  const old=detail(0,'原方案'), cur=detail(2,'新方案');
  const cmp=delta=>({delta,half:0.5});
  const switches={origin:100,n:192,gear:cmp(1),inputs:cmp(2),both:cmp(2),interaction:cmp(-1)};
  page.before=old;
  page.after=cur;
  const row={team:'ink',gold:8,old:tag(old),new:tag(cur),seed:701,switches};
  page.bundle={team:'ink',seedSpace:'120s',rows:{8:row}};
  const check=()=>run('verifyStudy(bundle,before,after)');
  assert.equal(await check(),switches);
  row.seed++;
  await assert.rejects(check);
  row.seed--;
  old.at++;
  await assert.rejects(check);
  old.at--;
  cur.script+=' different';
  await assert.rejects(check);
  cur.script=detail(2,'新方案').script;
  row.switches.interaction.delta=0;
  await assert.rejects(check);
  row.switches.interaction.delta=-1;
  cur.phase=1;row.new=tag(cur);
  await assert.rejects(check);
  cur.prior={delta:2,halfDelta:0.5};
  assert.equal(await check(),switches);
  assert.equal(run('changes().gains'),0);
});

test('compact heartbeat uses distinct team names with a full accessible label', () => {
  const {run}=mount();
  run('teams={ink:{title:"烟绯 · 雨帘"},budget:{title:"烟绯 · 行秋"}}');
  const html=run("liveTasks([{team:'ink',gold:8,step:'verify'},{team:'budget',gold:11,step:'screen'}])");
  assert.match(html,/雨帘 8金/);
  assert.match(html,/行秋 11金/);
  assert.match(html,/aria-label="烟绯 · 雨帘 8 金 · 独立复测"/);
});

test('a fixed phase window keeps the original gains and timestamps as later stages arrive',()=>{
  const {page,run}=mount();
  const origin=at0(8), second=at1(8,120000,19900,250);
  const current=[8,109800,120000,-11000,90,2,512,.98,2300,200,false,500,'plan2'];
  page.series=[origin,second,current];
  run('index.meta.phases=[128,256,512,1024].map(verify=>({verify})); index.teams[0].points=[series[2]];'+
    'changeLog={rev:11,byKey:new Map([["ink-8",series.map(historyRow)]])};pulse.counts=[1,1,1,0]');
  assert.equal(run('changes("r01").gains'),1);
  const x=run('changes("r01").group[0].leader');
  assert.equal(x.diff,20000);
  assert.equal(x.p[6],256);
  assert.equal(x.p[8],1400);
  assert.equal(x.test.join(),'19900,250');
  assert.equal(run('changes("r12").group[0].leader.kind'),'down');
  assert.equal(run('changes("r02").group[0].leader.test'),null);
  assert.equal(run('changes("r03").total'),0);
  assert.equal(run('phaseWindow("r21")'),null);
  assert.equal(run('phaseWindow("r00")'),null);
  assert.equal(run('changeMedian(changes("r01").group[0].rows)'),.2);
  assert.match(run('changeLine(changes("r01").group[0].leader)'),/data-from="0" data-to="1"/);
  assert.match(run('windowChoices()'),/value="r02"/);
  assert.doesNotMatch(run('windowChoices()'),/value="r23"/);
  page.location={origin:'https://example.org'};
  const csv=run('changeFile(changes("r01").group)');
  assert.match(csv,/120000/);
  assert.doesNotMatch(csv,/109800/);
  assert.match(csv,/team=ink&g=8&phase=1&from=0&to=1/);
  assert.equal(run('index.teams[0].points[0][1]'),109800);
});
test('phase drill-down and filter links apply only on the updates page',()=>{
  const {page,run}=mount();
  page.URLSearchParams=URLSearchParams;
  page.location={hash:'#view=changes&range=r12&gold=0&result=gain&order=count'};
  page.history={replaceState:(_a,_b,v)=>page.location.hash=v};
  run('index.teams[0].min=0;index.teams[0].max=32;teams.ink=index.teams[0];readHash();storeHash()');
  assert.match(page.location.hash,/range=r12&gold=0&result=gain&order=count/);
  page.location.hash='#view=changes&range=r33&gold=51&result=maybe&order=no';
  run('readHash();storeHash()');
  assert.doesNotMatch(page.location.hash,/range|gold|result|order/);
  assert.equal(run('changeMedian([{percent:.11},{percent:null},{percent:-.05}])'),.03);
  assert.equal(run('changeMedian([{percent:null}])'),null);
});

test('same-driver groups compare equal budgets and exclude unavailable prices',()=>{
  const {page,run}=mount();
  const entry=(id,goal,partner,min,scores)=>({id,goal,min,max:min+scores.length-1,
    names:['ganyu',partner,'a','b'],points:scores.map((v,i)=>at0(min+i,v))});
  page.data=[entry('ice','freeze','pingmo',1,[1500,1300]),entry('cold','freeze','mona',0,[500,650,1400]),
             entry('fire','melt','xiangling',1,[750,1100,2100])];
  run('index.teams=data; catalog={characters:{}}');
  assert.equal(run('drivers()[0].join()'),'ganyu,3');
  assert.equal(run('squadChoices("ganyu").map(x=>x.id).join()'),'reaction,pingmo,mona,xiangling');
  run('const exact=squadLine("ganyu","reaction","exact"),cap=squadLine("ganyu","reaction","cap")');
  assert.equal(run('exact.values[0].diff'),null);
  assert.equal(run('exact.values[1].diff'),750);
  assert.equal(run('exact.values[2].a.t.id'),'cold');
  assert.equal(run('exact.values[3].a'),undefined);
  assert.equal(run('cap.values[3].a.p[0]'),1);
  assert.equal(run('cap.values[3].diff'),-600);
  assert.equal(run('cap.values[2].error'),Math.hypot(120,120));
  assert.equal(run('S.mode'),'exact');
  run('data[0].names[0]=data[1].names[0]=data[2].names[0]="yanfei"');
  assert.equal(run('squadChoices("yanfei")[0].id'),'pingmo');
  assert.equal(run('squadLine("yanfei","pingmo","exact").values[2].b.t.id'),'cold');
});
test('the comparison panel does not invent an alternative for a single roster',()=>{
  const {page,run}=mount();
  page.row={id:'cloud',names:['xianyun','zhongli','faruzan','furina']};
  run('index.teams=[row];catalog={characters:{}}');
  assert.equal(run('squadEntry(row)'),'');
  assert.equal(run('drivers().length'),0);
});

test('fixed Beijing publication times keep the old point, confidence and link across later rounds',()=>{
  const {page,run}=mount();
  const a=at0(1),b=at1(1,120000,19800,350);
  const c=[1,100000,120000,-19200,90,2,512,.9,1797220200,350,false,444,'plan2'];
  a[8]=1797219600;b[8]=1797219900;
  page.current=[c];
  page.series=[a,b,c];
  page.location={origin:'https://caomao.wiki'};
  run('index.teams[0].points=current; index.meta.phases=[128,256,512].map(verify=>({verify}));'+
      'changeLog={rev:11,byKey:new Map([["ink-1",series.map(historyRow)]])}');
  assert.equal(run('changes("t1797219601-1797219900").gains'),1);
  assert.equal(run('changes("t1797219601-1797219899").total'),0);
  assert.equal(run('changes("t1797219900-1797219900").group[0].leader.test[0]'),19800);
  assert.equal(run('changes("t1797219600-1797219899").group[0].leader.kind'),'new');
  assert.equal(run('changes("t1797219600-1797219899").group[0].leader.base'),null);
  assert.equal(run('changes("t1797219600-1797219900").news'),1);
  assert.equal(run('changes("t1797219901").group[0].leader.kind'),'down');
  assert.equal(run('changes("t1797220201").total'),0);
  const row=run('changeLine(changes("t1797219900-1797219900").group[0].leader)');
  assert.match(row,/data-from="0".*data-to="1"/);
  assert.match(run('changeLine(changes("t1797219600-1797219899").group[0].leader)'),/data-to="0"/);
  const out=run('changeFile(changes("t1797219900-1797219900").group)');
  assert.match(out,/&phase=1&from=0&to=1/);
  assert.match(out,/120000/);
});

test('Beijing time fields use the same minute in any OS zone, rejecting impossible dates and invalid URL bounds',()=>{
  const {run}=mount();
  assert.equal(run('inputMoment(1797219900)'),'2026-12-14T11:45');
  assert.equal(run('readMoment("2026-12-14T11:45")'),1797219900);
  assert.equal(run('readMoment("2026-02-30T12:00")'),null);
  assert.equal(run('readMoment("")'),null);
  assert.equal(run('timeSpan("t1797219900-1797219899")'),null);
  assert.equal(run('timeSpan("t1797219900-0000000000")'),null);
  assert.equal(run('timeSpan("t1797219900-")'),null);
  assert.equal(run('timeSpan("t1797219900-1797219980").join()'),'1797219900,1797219980');
});

test('local return times retain distinct visible sessions without storing extra result copies',()=>{
  const {page,run}=mount();
  page.old=at0(1);page.old[8]=1797219100;
  page.update=at1(1,130000,29000,100);page.update[8]=1797219900;
  run('index.teams[0].points=[old]; pulse.ts=1797219400; remember(); previousVisit=readVisit()');
  run('index.teams[0].points=[update]; pulse.ts=1797219930; index.rev++; document.hidden=true; remember()');
  assert.equal(run('recentSpans(readVisit()).length'),0);
  run('document.hidden=false;remember();pulse.ts+=60;remember()');
  assert.equal(run('recentSpans(readVisit()).join()'),'t1797219401-1797219990');
  run('previousVisit=readVisit();pulse.ts+=60;remember()');
  assert.equal(run('recentSpans(readVisit()).join()'),'t1797219401-1797219990');
  run('index.begin=1797223000');
  assert.equal(run('recentSpans(previousVisit).length'),0);
  assert.equal(run('recentSpans({ranges:["<invalid>",null,"t1797223010-1797223020"],at:1797223019}).length'),0);
});

test('a quota comparison needs both adjacent prices and consistent matched terms',()=>{
  const {page,run}=mount();
  page.before=[11,200000,1,null,240,3,1024,.95,1700,null,true,540,'aa'];
  page.after=[12,300000,1,null,200,3,1024,.97,1800,null,true,550,'bb'];
  page.budget={origin:'sim',seedSpace:'120s',begin:1000,team:'ink',n:256,rows:{
    12:{team:'ink',gold:12,old:[3,1700,'aa',200000],new:[3,1800,'bb',300000],n:256,
      total:{from:201000,mean:299000,delta:98000,half:500},
      other:{from:201000,mean:250000,delta:49000,half:300},
      unlocked:{from:250000,mean:299000,delta:49000,half:400}}}};
  run('teams.ink={id:"ink",points:[before,after]};index.meta.engine="sim"');
  assert.match(run('budgetFold({team:"ink",gold:12,phase:3})'),/11 → 12 金/);
  assert.equal(run('budgetFold({team:"ink",gold:12,phase:2})'),'');
  assert.equal(run('budgetFold({team:"ink",gold:11,phase:3})'),'');
  const check='matchesBudget(budget,teams.ink,after,before)';
  assert.equal(run(check).total.delta,98000);
  run('budget.rows[12].other.delta+=1000');
  assert.throws(()=>run(check),/实验/);
  run('budget.rows[12].other.delta-=1000;budget.rows[12].old[2]="cc"');
  assert.throws(()=>run(check),/实验/);
});
test('only eligible characters receive a quest override and fixed duration remains intact',()=>{
  const {page,run}=mount();
  page.sample={members:[{name:'yanfei'},{name:'yelan'},{name:'bennett'}],phase:3,
    script:'options iteration=1024 duration=120;\nenergy every interval=360,361 amount=1;\nyanfei char lvl=90/90;\nyelan char lvl=90/90;\nbennett char lvl=90/90;\n'};
  const script=run('questScript(sample,{off:["yanfei","yelan"],n:128})');
  assert.match(script,/iteration=128 duration=120/);
  assert.equal(script.match(/qixuan=0/g).length,2);
  assert.match(script,/bennett char lvl=90\/90;/);
  assert.match(run('questFold(sample)'),/启玄开关/);
  run('sample.phase=2');
  assert.equal(run('questFold(sample)'),'');
});
test('preview badges and plunge labels are distinct',()=>{
  const {run}=mount();
  assert.equal(run('new Set(["pingmo","qingping","mitya","anastasya","danica","valeriy"].map(initials)).size'),6);
  run('teams.plum={goal:"plunge-vape"}');
  const s=run('actualInputs({team:"plum",rate:.991,scenes:[{members:[{plunge:27.63}]}]})');
  assert.match(s,/27.63/);
  assert.match(s,/99.1%/);
});

test('the hand comparison keeps paired uncertainty when reversing the inputs',()=>{
  const {run,page}=mount();
  page.row={
    cells:[[[100,8,10,0,0,1,2,90],[120,8,10,0,0,2,2,105]],
           [[130,8,10,2,3,1,2,110],[175,9,10,3,4,1,1,165]]],
    arms:[[30,3],[55,5]],pairs:[[0,1,20,4,45,6,25,1]]
  };
  assert.equal(run('validateHands(row,false).cells.length'),2);
  assert.equal(run('handDiff(row,0,1).flat().join()'),'20,4,45,6,25,1');
  assert.equal(run('handDiff(row,1,0).flat().join()'),'-20,4,-45,6,-25,1');
  assert.equal(run('handColumns("1-4",true).join()'),'1,4');
  assert.equal(run('handColumns("1-4",false).join()'),'1,0');
  assert.equal(run('handColumns("1-1",true).join()'),'3,1');
  page.row.pairs[0][6]=24;
  assert.throws(()=>run('validateHands(row,false)'));
  page.row.pairs[0][6]=25;
  page.row.cells[1][0][3]=9;
  assert.throws(()=>run('validateHands(row,false)'));
});
test('Yanfei and Hu Tao interaction summaries link to the correct locked record',async()=>{
  const {page,run}=mount();
  page.match={gold:1,mean:120,team:'ink',n:128,at:100,origin:'1234',cons:6,
    price:[1,1],seed:1222,phase:3,cells:[[[100,0,9,0,0,1,1,70],[120,0,9,0,0,1,1,100]],
    [[130,9,9,4,9,1,1,110],[175,9,9,7,8,1,1,148]]],arms:[[30,2],[55,5]],pairs:[[0,1,20,3,45,6,25,2]]};
  page.doc={points:[page.match],schema:1,team:'ink',seedSpace:'120s',phase:3,labels:['A','B']};
  page.input={gold:1,phase:3,mean:120,at:100,team:'ink',scenes:[{seed:1222}],members:[{name:'yanfei',cons:6}]};
  run('digestBody=async()=>"1234"');
  assert.equal((await run('checkHands(doc,input)')).mean,120);
  assert.match(run('techniqueFold(input)'),/第二次 E/);
  page.match.price=[0,1];
  await assert.rejects(run('checkHands(doc,input)'));
  page.match.price=[1,1];page.match.origin='bad';
  await assert.rejects(run('checkHands(doc,input)'));
  page.input.phase=2;
  assert.equal(run('techniqueFold(input)'),'');
});

test('role menu includes supports, orders on-field teams first and survives links',()=>{
  const {page,run}=mount();
  page.URLSearchParams=URLSearchParams;
  page.location={hash:'#view=board&team=crane&role=shenhe&g=0&alt=2&at=1797228000'};
  page.history={replaceState:(_a,_b,v)=>page.location.hash=v};
  page.rows=[{id:'crane',names:['xianyun','shenhe']},{id:'ice',names:['shenhe','ganyu']},
    {id:'lotus',names:['ganyu','zhongli']}].map(t=>({...t,min:0,max:34,points:[]}));
  run('index.teams=rows;teams=Object.fromEntries(rows.map(t=>[t.id,t]));readHash()');
  assert.equal(run('S.role'),'shenhe');
  assert.equal(run('roleTeams(S.role).map(t=>t.id).join()'),'ice,crane');
  run('storeHash()');
  assert.match(page.location.hash,/g=0&role=shenhe&alt=2&at=1797228000/);
  run('nextTeam("lotus");storeHash()');
  assert.equal(run('S.role'),'ganyu');
  assert.doesNotMatch(page.location.hash,/role|alt|at=/);
  page.location.hash='#view=board&team=lotus&role=shenhe&alt=44';
  run('readHash()');
  assert.equal(run('S.role'),'ganyu');
  assert.equal(run('S.alt'),0);
});
test('the six C1 waivers and weapon refinements are accounted for independently',()=>{
  const {page,run}=mount();
  page.free=['hutao','xianyun','ganyu','xiao','shenhe','kamisatoayaka'];
  run('index.meta.freeC1=free; catalog={characters:Object.fromEntries([...free,"mona","yelan"].map(k=>[k,{rarity:5}])),weapons:{staffofhoma:{rarity:5},skywardblade:{rarity:5},thecatch:{rarity:4}}}');
  for(const name of page.free){
    page.unit=name;
    assert.equal(run('[0,1,2,6].map(cons=>characterCost({name:unit,cons})).join()'),'1,1,2,6');
  }
  assert.equal(run('memberCost({name:"hutao",cons:1,weapon:"staffofhoma",refine:4})'),5);
  assert.equal(run('memberCost({name:"mona",cons:6,weapon:"skywardblade",refine:1})'),0);
  assert.equal(run('memberCost({name:"yelan",cons:6,weapon:"thecatch",refine:5})'),7);
  run('delete index.meta.freeC1');
  assert.equal(run('characterCost({name:"hutao",cons:1})'),2);
});
test('variant data remains separate from the main score, with matching seeds and cost',()=>{
  const {page,run}=mount();
  const members=['hutao','xianyun','shenhe','ganyu'].map(name=>({name,cons:1,weapon:'thecatch',refine:5}));
  const alt={members,script:'alternate',mean:90,ref:88,n:48,paired:{delta:2,half:1},scenes:[{seed:33,n:48}]};
  page.base={members,mean:100,duration:120,gold:4,at:1797234567,n:128,phase:0,script:'original',team:'demo',
    scenes:[{seed:33,n:128}],alternatives:[alt],actions:{cases:[1]}};
  run('index.meta.freeC1=base.members.map(m=>m.name);catalog={characters:Object.fromEntries(index.meta.freeC1.map(k=>[k,{rarity:5}])),weapons:{thecatch:{rarity:4}}}');
  assert.equal(run('optionDoc(base,1).mean'),90);
  assert.equal(run('optionDoc(base,1).script'),'alternate');
  assert.equal(run('optionDoc(base,1).actions'),undefined);
  assert.match(run('planSelector(base,1)'),/-10.00%/);
  assert.match(run('allocationNote(base,optionDoc(base,1))'),/\+2.27%/);
  assert.equal(run('base.mean'),100);
  alt.scenes[0].seed=34;
  assert.equal(run('optionDoc(base,1)'),null);
  alt.scenes[0].seed=33;
  page.base.gold=5;
  assert.equal(run('optionDoc(base,1)'),null);
});
test('four-gold choices keep all cost splits, free copies, selection and stable IDs',()=>{
  const {page,run}=mount('?edition=liyue');
  const members=['hutao','xianyun','mona','ganyu'].map(name=>({name,cons:1,weapon:'thecatch',refine:5}));
  const seed={members,mean:110,n:64,ref:100,paired:{delta:10,half:1},supplement:true};
  const alternatives=Array.from({length:35},(_,i)=>({...seed,mean:80+i}));
  alternatives[25]={...seed,members:[{...members[0],cons:2},...members.slice(1)]};
  page.base={...seed,supplement:false,n:1024,alternatives,allocations:{published:35,possible:35}};
  run('index.meta.freeC1=base.members.map(m=>m.name);catalog={characters:Object.fromEntries(index.meta.freeC1.map(k=>[k,{rarity:5,name:k}])),weapons:{thecatch:{rarity:4},staffofhoma:{rarity:5}}}');
  assert.equal(run('extraSpend({...base.members[0],cons:1})'),'—');
  assert.equal(run('extraSpend({...base.members[0],cons:3,weapon:"staffofhoma",refine:1})'),'命+2 武+1');
  const html=run('planSelector(base,26)');
  assert.match(html,/起步 3 金 · 追加 1 金/);
  assert.match(html,/合格 35 \/ 35 种/);
  assert.match(html,/data-option="26" aria-pressed="true"/);
  assert.equal((html.match(/data-option=/g)||[]).length,36);
  assert.ok(html.indexOf('data-option="0"')<html.indexOf('data-option="35"'));
  const dialog=run('goldChoices(base,26,true)');
  assert.doesNotMatch(dialog,/data-ledger="0"/);
  assert.equal((dialog.match(/data-ledger=/g)||[]).length,35);
  assert.match(dialog,/data-ledger="26" aria-pressed="true"/);
  assert.equal(run('base.alternatives[0].mean'),80);
});
test('Hu Tao C0 and C1 trials at the same legal price, even for a C6 input',async()=>{
  const {page,run}=mount();
  const cells=[0,1].map(a=>Array.from({length:6},(_,i)=>[100+20*a+i,0,1,0,0,0,1,1]));
  const pairs=[];
  for(let i=0;i<6;i++)for(let j=i+1;j<6;j++)pairs.push([i,j,j-i,0,j-i,0,0,0]);
  const x={gold:15,mean:200,team:'butterfly',n:128,at:2020,origin:'tag',cons:6,
    price:[10,10],seed:6789,phase:3,cells,arms:Array(6).fill([20,0]),pairs};
  page.doc={points:[x],schema:1,team:x.team,seedSpace:'120s',phase:3,labels:Array(6).fill('')};
  page.input={gold:15,phase:3,mean:200,at:2020,team:x.team,scenes:[{seed:6789}],members:[{name:'hutao',cons:6}]};
  run('index.meta.freeC1=["hutao"];digestBody=async()=>"tag"');
  assert.equal((await run('checkHands(doc,input)')).price[1],10);
  x.price=[9,10];
  await assert.rejects(run('checkHands(doc,input)'));
  x.price=[15,15];x.cons=0;page.input.members[0].cons=0;
  assert.equal((await run('checkHands(doc,input)')).price[0],15);
});

test('network controls read only matching campaigns and report five distinct contrasts', () => {
  const {page,run}=mount();
  run("teams={ink:{title:'烟绯 · 雨帘'}}");
  page.pair={n:4, up:1, down:2, uncertain:1, median:-.012, aboveOne:1};
  const counts={groups:4,samples:1536,budgets:1,skipped:0};
  const pairs=Object.fromEntries(['guided_base','top_base','uniform_base','guided_uniform','guided_top'].map(k=>[k,page.pair]));
  page.study={version:'rank-check-1',seedSpace:'120s',size:768,screen:3,width:8,n:128,
    counts,pairs,teams:{ink:{counts,pairs,held:[1]}}};
  assert.equal(run('policyValid(study,index.meta)'),true);
  assert.equal(run('policyValid(study,{seedSpace:"old"})'),false);
  const html=run("policyBreakdown(study,'ink')");
  assert.match(html,/本队留出 1 金/);
  assert.match(html,/网络首选/);
  assert.equal((html.match(/-1\.20%/g)||[]).length,5);
  page.pair.up=2;
  assert.equal(run('policyValid(study,index.meta)'),false);
});

test('Xiao counts real chains inside the sample and ignores hits, other characters and a clipped ending', () => {
  const {page,run}=mount();
  page.trace=[
    [1,0,'skill'],[25,0,'skill'],[49,0,'skill'],[73,0,'burst'],
    [139,0,'high_plunge'],[205,0,'skill'],[229,0,'skill'],[253,0,'skill'],
    [290,0,'jump'],[296,0,'low_plunge'],[337,0,'skill'],[361,0,'skill'],
    [398,0,'jump'],[404,0,'high_plunge'],[470,2,'skill'],[494,0,'skill'],
    [701,3,'burst'],[800,3,'high_plunge'],[900,0,'high_plunge'],
    [1090,0,'burst'],[2015,0,'high_plunge'],[2081,0,'skill']
  ];
  assert.equal(run('xiaoChains(trace).map(x=>x.es.length).join()'),'3,2,0');
  assert.equal(run('xiaoChains(trace)[1].low'),true);
  assert.equal(run('xiaoChains(trace)[0].es.join()'),'205,229,253');
});

test('Xiao labels distinguish strict C6 attempts and single- or double-E scripts below C6',()=>{
  const {page,run}=mount();
  page.d={members:[{name:'xiao',cons:1}],rotation:{field:'EEEQ → E落×3 → 落EEE×4'},script:'xiao attack;'};
  assert.equal(run('driverLegend(d)'),'EEEQ → E落×3 → 落×4');
  page.d.members[0].cons=6;
  assert.match(run('driverLegend(d)'),/仅窗内/);
  page.d.script='if .xiao.status.xiao-c6 > 0 && .xiao.skill.ready {\n  xiao skill;\n  if .xiao.status.xiao-c6 > 0';
  assert.equal(run('driverLegend(d)'),page.d.rotation.field);
});

test('Nicole projection damage includes Unity even when credited to the active character',()=>{
  const {page,run}=mount();
  run("catalog={characters:{yanfei:{name:'烟绯'},nicole:{name:'尼可'}}}");
  page.d={members:[{name:'yanfei'},{name:'nicole'}],scenes:[{members:[
    {sources:{'Arcane Projection':3000,'Arcane Projection: Unity':2000,'Normal':9999}},
    {skill:6,burst:4,sources:{'Arcane Projection':1200}}
  ]}]};
  const view=run('projectionView(d)');
  assert.match(view,/6,200/);
  assert.match(view,/5,000/);
  page.d.members[1].name='bennett';
  assert.equal(run('projectionView(d)'),'');
});

test('switching Nicole and Bennett fixes the other three slots and never borrows another team at a missing price',()=>{
  const {run,page}=mount();
  page.rows=[
    {id:'oracle',names:['yanfei','pingmo','yelan','nicole'],min:3,max:41,points:[at0(3,165000)]},
    {id:'verdict',names:['yanfei','pingmo','yelan','bennett'],min:2,max:34,points:[at0(2),at0(3,148000)]},
    {id:'prism',names:['yanfei','yelan','xingqiu','nicole'],min:2,max:34,points:[at0(2,199999)]},
    {id:'non',names:['hutao','pingmo','yelan','nicole'],min:3,max:40,points:[at0(3,222000)]}
  ];
  run('index.teams=rows;catalog={characters:Object.fromEntries(rows.flatMap(t=>t.names).map(k=>[k,{name:k}]))}');
  assert.equal(run('squadChoices("yanfei")[0].id'),'nicole');
  assert.equal(run('singleSwaps("yanfei","verdict")[0].id'),'pair-oracle-verdict');
  assert.equal(run('singleSwaps("yanfei","verdict")[0].shared.join()'),'yanfei,pingmo,yelan');
  run('let direct=squadLine("yanfei","pair-oracle-verdict","exact")');
  assert.equal(run('direct.values[0].diff'),null);
  assert.equal(run('direct.values[1].diff'),17000);
  assert.equal(run('direct.max'),41);
});

test('progress shows new teams before scoring without fabricating a gold or ranking', () => {
  const {page,run}=mount();
  page.a=at0(3);page.b=at1(4,105000,5000,200);
  run(`teams={ink:{points:[a,b]}};
      pulse={status:'running',ts:now(),workers:[{team:'ink',gold:5,step:'race',updated:now()}]};
      workload={v:1,ts:now(),roster:[['ink','烟绯 · 雨帘','yanfei',3,5,0],
          ['oracle','烟绯 · 星谕','yanfei',3,7,1],['bamboo','魈 · 竹影','xiao',3,4,0]],
          rows:[['ink',3,3,1,0,1],['oracle',1,0,0,0,0],['bamboo',2,0,0,0,0]],
          total:10,active:[['oracle',4,'weave',now(),1216,608,0]],
          models:1,holdout:3,checks:[0,0,0]}`);
  assert.equal(run('workState().found'),6);
  assert.equal(run('workState().counts.join()'),'2,1,0,0');
  assert.equal(run('workState().current.length'),2);
  assert.match(run("queueTable(workState(),'nicole')"),/4 金 · 手法组合/);
  assert.doesNotMatch(run("queueTable(workState(),'nicole')"),/data-result=|雨帘/);
  assert.match(run("queueTable(workState(),'active')"),/data-result="ink" data-g="4"/);
  assert.equal(run("teams.oracle===undefined"),true);
  assert.match(run("queueTable(workState(),'xiao')"),/1 队 · 2 档/);
  run('workload.ts-=85');
  assert.equal(run('workState().current.length'),1);
  assert.doesNotMatch(run("workOverview(workState())"),/搜索中/);
  run('pulse.ts-=50');
  assert.equal(run('workState().current.length'),0);
  assert.equal(run('workState().counts[1]'),1);
});

test('focused budget list fixes team members and uses the latest common pass at the exact gold', () => {
  const {page,run}=mount();
  page.v0=at0(5,89000);
  page.v1=at1(5,121000,19000,50);
  page.u0=at0(5,100000);
  page.u1=at1(5,200000,100000,50);
  page.low=at0(4,999999);
  run(`index.teams=[{id:'oracle',names:['yanfei','pingmo','yelan','nicole'],points:[u1]},
       {id:'verdict',names:['yanfei','yelan','pingmo','bennett'],points:[v1]},
       {id:'lily',names:['yanfei','pingmo','xingqiu','nicole'],points:[v0]},
       {id:'spell',names:['yanfei','yelan','sucrose','nicole'],points:[low]}];
     teams=Object.fromEntries(index.teams.map(t=>[t.id,{...t,min:2,max:34}]));
     list=Object.values(teams).filter(t=>t.names.includes('nicole')).map(t=>({id:t.id,lo:2,hi:34}));
     changeLog={byKey:new Map([['oracle-5',[historyRow(u0),historyRow(u1)]],
       ['verdict-5',[historyRow(v0),historyRow(v1)]]])};`);
  const a=run('queueRank(list,5)');
  assert.equal(a.phase,0);
  assert.equal(a.loaded,2);
  assert.equal(a.result[0].t.id,'oracle');
  assert.equal(a.result[0].pair.delta,11000);
  assert.equal(a.result[1].pair,null);
  assert.equal(a.result[2].missing,'待建档');
  assert.equal(run('queueRank(list,1).loaded'),0);
  assert.equal(run("changeLog=null;queueRank(list,5).loading"),true);
});

test('focus scopes only the first visit, never hides a new result outside the team list',()=>{
  const {page,run}=mount();
  page.samp=at1(4,115000,12000,100);
  run(`index.teams=[{id:'ink',names:['yanfei','yelan','xingqiu','bennett'],points:[samp]},
                    {id:'oracle',names:['yanfei','pingmo','yelan','nicole'],points:[samp]}];
      teams=Object.fromEntries(index.teams.map(t=>[t.id,t]));
      catalog={characters:{}};
      index.meta.phases=[{label:'开档'},{label:'组合'}];
      pulse={status:'running',workers:[{team:'oracle',gold:5,updated:now()}],counts:[2,2,0,0],phase:1,ts:now(),total:4,batch:['oracle']};
      workload={v:1,ts:now(),focus:'nicole',roster:[['ink','烟绯 · 雨帘','yanfei',4,5,0],
        ['oracle','烟绯 · 星谕','yanfei',4,5,1]],rows:[['ink',1,0,0,0,0],['oracle',2,2,1,0,1]],
        total:4,models:1,checks:[0,0,0],holdout:2,active:[]}`);
  assert.equal(run('currentFocus(workState()).slots'),2);
  assert.equal(run('changes("visit",false,currentFocus(workState()).ids).total'),1);
  assert.equal(run('changes().total'),2);
  assert.equal(run('bannerProgress().total'),2);
  assert.equal(run('bannerProgress().count'),1);
  assert.equal(run('queueSummary(workState(),"nicole")'),'2 / 8 次主榜复测');
  assert.equal(run("networkAvailable('oracle')"),true);
  assert.equal(run("networkAvailable('ink')"),false);
  run("pulse.workers[0].team='ink'");
  assert.equal(run('currentFocus(workState())'),null);
  assert.equal(run('bannerProgress().total'),4);
  run("pulse.batch=['ink'];pulse.workers=[]");
  assert.equal(run('currentFocus(workState())'),null);
  run("pulse.status='complete';workload.active=[['oracle',5,'race',now(),10,15,0]]");
  assert.equal(run("bannerProgress().label"),'手法搜索');
  assert.equal(run("bannerProgress().workers[0].team"),'oracle');
  run('workload.ts-=200');
  assert.equal(run('bannerProgress().background'),false);
  assert.equal(run('bannerProgress().isActive'),false);
});

test('independent action search appears only on live telemetry and preserves completed counts',()=>{
  const {run}=mount();
  run(`teams={oracle:{title:'烟绯 · 星谕',names:['yanfei','a','b','nicole'],points:[]}};
       catalog={characters:{}};
       index.meta.phases=[{label:'开档'}];
       workload={v:1,ts:now(),focus:'nicole',roster:[['oracle','烟绯 · 星谕','yanfei',3,41,1]],
        rows:[['oracle',39,39,8,0,1]],total:39,checks:[0,0,0],holdout:8,models:1,active:[],
        charge:{rows:[['oracle',39,1,0,0,0]],depth:2048,rounds:16,parents:3,n:2,
          active:[['oracle',8,'duel',now(),1000,1,3,0,0]]}};
       pulse={status:'complete',workers:[],counts:[39,39,39,0],phase:2,total:39};`);
  assert.equal(run('workState().charge.totals.join()'),'39,1,8,39,39');
  assert.equal(run('bannerProgress().total'),8);
  assert.equal(run("bannerProgress().label"),'留出对照');
  assert.match(run("queueMode='depth';queueTable(workState(),'nicole')"),/8 金 · 留出对照/);
  assert.match(run("queueTable(workState(),'active')"),/8金 · 留出对照/);
  run('workload.ts-=90');
  assert.equal(run('workState().current.length'),0);
  assert.equal(run('workState().charge.counts.join()'),'39,1,0,0,0');
  run('workload.charge.rows[0][3]=9');
  assert.equal(run('workState().charge'),null);
});

test('scored search samples are counted only once and controls stay separate',()=>{
  const {run}=mount();
  const total=run(`liveSampleCount({samples:1100,prescreenSamples:50,discoverySamples:990,orderedSamples:800},
      {samples:{corpus:500,tune:620,final:100,duel:60,weapons:75,curve:130}})`);
  assert.equal(total,1100+50+990+(1220-800)+60+75+130);
  assert.equal(run('liveSampleCount({samples:5,discoverySamples:15},{samples:{tune:-120}})'),20);
});

test('the device visit preserves completed training work even without a new score',()=>{
  const {run}=mount();
  run(`teams={lily:{title:'烟绯 · 莲灯',names:['yanfei','pingmo','xingqiu','nicole'],points:[]}};
    index.meta.phases=[{label:'建档'}];catalog={characters:{}};
    workload={v:1,ts:now(),focus:'nicole',roster:[['lily','烟绯 · 莲灯','yanfei',2,34,1]],
      rows:[['lily',33,33,7,0,1]],total:33,checks:[0,0,0],holdout:7,models:1,active:[],
      charge:{rows:[['lily',33,1,7,33,33]],depth:2048,rounds:16,parents:3,n:2,
        samples:{corpus:12,tune:20,final:4,duel:1,weapons:3,curve:2},
        auxiliary:[['lily',8,7,0,0,0]],active:[['lily',25,'weapons',now(),200,16,20,6,10]]}};
    pulse={status:'complete',workers:[],counts:[33,33,33,33],phase:3,total:33};
    seqBaseline={at:now()-7200,rows:{lily:[31,1,7,1,0,0,0,0,0,0]}};`);
  assert.equal(run('bannerProgress().label'),'法器实测');
  assert.equal(run('bannerProgress().count'),8);
  assert.equal(run('bannerProgress().total'),33);
  const body=run('samplingBook(workState())');
  assert.match(body,/莲灯/);
  assert.match(body,/动作采样 \+2/);
  assert.match(body,/方案复选 \+33/);
  assert.match(body,/联合搜索 \+32/);
  assert.match(body,/法器实测 \+8/);
  assert.match(body,/深度复测 \+7/);
  assert.match(body,/42 场/);
  run("workload.charge.auxiliary[0].push(11);workload.charge.post={follow:1728};workload.charge.active=[['lily',25,'follow',now(),192,1,8,1,8]]");
  assert.equal(run('bannerProgress().label'),'二 E 接法');
  assert.equal(run('bannerProgress().count'),11);
  assert.equal(run('bannerProgress().total'),33);
  assert.match(run('samplingBook(workState())'),/1,770 场/);
  run('workload.charge.auxiliary[0][1]=82');
  assert.equal(run('workState().charge.aux'),null);
  run('workload.ts-=80');
  assert.equal(run('workState().charge.active.length'),0);
});

test('matched weapon reports must contain one valid record for every arm',()=>{
  const {run}=mount();
  run(`teams={lily:{names:['yanfei','pingmo','xingqiu','nicole']}};
       const trial={dps:1000,half:1,vs:[0,0,0]};
       const pointA={team:'lily',phase:3,gold:25,verify:256,width:80,weapon:'v1',ref:'v2',
          rows:Array.from({length:10},(_,j)=>({id:'v'+j,rank:1,raw:trial,fit:trial}))};
       const metaA={phase:3,teams:{lily:{golds:[25]}},verify:256,width:80};`);
  assert.ok(run('validArms(pointA,metaA)'));
  assert.equal(run('validArms({...pointA,phase:1},metaA)'),false);
  assert.equal(run('validArms({...pointA,ref:"absent"},metaA)'),false);
  assert.equal(run('validArms({...pointA,rows:pointA.rows.slice(1)},metaA)'),false);
  assert.equal(run('validArms({...pointA,rows:pointA.rows.map(r=>({...r,rank:6}))},metaA)'),false);
});

test('the first expanded catalog pulse reloads weapon names and costs',()=>{
  const {run}=mount();
  assert.equal(run('catalogTransition({},{orderedSamples:0})'),false);
  assert.equal(run('catalogTransition({},{orderedSamples:50123})'),true);
  assert.equal(run('catalogTransition({orderedSamples:50123},{orderedSamples:98765})'),false);
  run("catalog={weapons:{}};const cItem={weapon:'starsealededict',refine:3}");
  assert.equal(run("weaponName(cItem)"),'starsealededict');
  assert.equal(run("weaponCost(cItem)"),0);
  run("catalog.weapons.starsealededict={rarity:5,name:'秘星典谕'}");
  assert.equal(run("weaponName(cItem)"),'秘星典谕');
  assert.equal(run("weaponCost(cItem)"),3);
});

test('versioned network trials require a fixed holdout set and signed paired changes',()=>{
  const {run}=mount();
  run(`teams={prism:{names:['yanfei','yelan','xingqiu','nicole'],min:2,max:7}};
    const metaX={engine:'a',seedSpace:'s'}, total={up:1,down:0,uncertain:1,n:2,median:.01,mean:.01};
    const agg=Object.fromEntries(duelOrder.map(([k])=>[k,total]));
    const scoresX=[1000,1020,950,1010];
    function single(i,j){return {delta:scoresX[i]-scoresX[j],ratio:scoresX[i]/scoresX[j]-1,half:5}}
    const pX=Object.fromEntries(duelOrder.map(([k,i,j])=>[k,single(i,j)]));
    const trialX={...metaX,version:'charge-test-1',n:256,pilot:2,select:32,keep:3,replay:3,width:96,gens:8,
      candidates:4096,counts:{budgets:2,groups:2,samples:3800},pairs:agg,
      teams:{prism:{held:[2,7],trained:1000,samples:3800,pairs:agg,
        groups:[2,7].map(g=>({gold:g,j:0,scores:scoresX,pairs:pX}))}}};`);
  assert.equal(run("experimentValid('duet',trialX,metaX)"),true);
  assert.match(run("duelBody(trialX,'prism')"),/网络与进化/);
  assert.equal(run("experimentValid('duet',{...trialX,engine:'b'},metaX)"),false);
  assert.equal(run("experimentValid('duet',{...trialX,width:95},metaX)"),false);
  assert.equal(run("teams.prism.max=13;experimentValid('duet',trialX,metaX)"),false);
  assert.equal(run("teams.prism.max=7;pX.network_old.delta=-20;experimentValid('duet',trialX,metaX)"),false);
});
test('depth view pairs each cut with its own third-pass score and the full search',()=>{
  const {run}=mount();
  run(`teams={prism:{names:['yanfei','yelan','xingqiu','nicole'],min:2,max:7}};
    const info={engine:'b',seedSpace:'s'}, scoresD=[1000,1002,1004,1001,1006,1005];
    function deltaD(a,b){return {delta:a-b,ratio:a/b-1,half:2}}
    const pointsD=[2,7].map(gold=>({team:'prism',gold,samples:1600,scores:scoresD,
      pairs:scoresD.slice(1).map(v=>deltaD(v,1000)),deeper:scoresD.slice(1,-1).map(v=>deltaD(1005,v))}));
    const statD={n:2,up:2,down:0,uncertain:0,median:.005,mean:.005};
    const depthD={...info,version:'charge-curve-1',counts:[1638,4096,8192,12288,16384],
      replay:3,verify:256,select:48,race:12,keep:6,promote:40,points:pointsD,
      samples:3200,pairs:Array(5).fill(statD),deeper:Array(4).fill(statD)};`);
  assert.equal(run("experimentValid('curve',depthD,info)"),true);
  assert.match(run("curveBody(depthD,'prism')"),/16,384/);
  assert.equal(run("cohortSummary(pointsD.map(p=>p.deeper[3])).uncertain"),2);
  assert.equal(run("cohortSummary(pointsD.map(p=>p.deeper[2])).up"),2);
  assert.equal(run("experimentValid('curve',{...depthD,points:pointsD.slice(1)},info)"),false);
  assert.equal(run("pointsD[1].deeper[2].ratio=4;experimentValid('curve',depthD,info)"),false);
});

test('the weapon screening log requires an actual finalist and matching round totals',()=>{
  const {run}=mount();
  run(`teams={prism:{names:['yanfei','yelan','xingqiu','nicole'],min:2,max:226}};
    const metaPath={engine:'a',seedSpace:'q'};
    const track=[128,256,512].map(n=>({n,dps:605,rank:1,weapon:'surfsup',calls:{surfsup:[20,800,3,15,1,620]},joint:{}}));
    const rowsPath=Object.fromEntries(Array.from({length:225},(_,i)=>[i+2,track]));
    const pDoc={...metaPath,version:'weapon-history-1',total:225,through:2,gear:{surfsup:['冲浪时光',1]},
      teams:{prism:rowsPath},wins:[{surfsup:225},{surfsup:225},{surfsup:225}]};`);
  assert.equal(run("validPath(pDoc,metaPath)"),true);
  assert.equal(run("pDoc.wins[1].surfsup--;validPath(pDoc,metaPath)"),false);
  assert.equal(run("pDoc.wins[1].surfsup++;track[2].calls.surfsup[4]=0;validPath(pDoc,metaPath)"),false);
});

test('switching catalysts uses paired errors and a new denominator, also in reverse order',()=>{
  const {run}=mount();
  run(`const vsA={ref:'surf',rows:[1000,1200,1100].map((dps,i)=>({id:['surf','other','jade'][i],
    raw:{dps,vs:[dps-1000,5,dps/1000-1]},fit:{dps,vs:[dps-1000,7,dps/1000-1]}})),
    pairs:{raw:[[[200,5]],[[100,5],[-100,9]]],fit:[[[200,7]],[[100,7],[-100,4]]]}};`);
  assert.equal(run('weaponMatrixValid(vsA)'),true);
  assert.equal(run("armReference(vsA,'raw','other').rows[2].raw.vs.join()"),[-100,9,-100/1200].join());
  assert.equal(run("armReference(vsA,'fit','jade').rows[1].fit.vs.join()"),[100,4,100/1100].join());
  assert.equal(run("armReference(vsA,'fit','other').rows[1].fit.vs.join()"),'0,0,0');
  assert.equal(run("vsA.ref"),'surf');
  assert.equal(run("vsA.pairs.raw[0][0][0]=-200;weaponMatrixValid(vsA)"),false);
});

test('server journal validates clock, team bounds and sample deltas separately from scored DPS',()=>{
  const {run}=mount();
  run(`const known=new Map([['spell',{lo:2,hi:34}]]);
    const fakeH={history:[[100,500],[116,820],[132,980]],recent:[
      [131,'spell',8,3,35620],[132,'spell',null,1,0],[128,'spell',8,8,120],
      [120,'spell',99,3,210],[135,'spell',5,3,35000],[132,'spell',7,10,0],[131,'spell',9,17,100],
      [131,'unknown',3,3,50],[125,'spell',5,3,-1]]};
    const sampleH=laneJournal(fakeH,known,132);`);
  assert.equal(run("sampleH.recent.length"),4);
  assert.equal(run("sampleH.recent.at(-1)[3]"),10);
  assert.equal(run("sampleH.rate"),15);
  assert.equal(run("sampleH.seconds"),32);
  assert.equal(run("laneJournal({...fakeH,history:[[100,600],[132,350]]},known,132).history.length"),0);
  assert.equal(run("laneJournal({...fakeH,history:[[10,600],[132,950]]},known,132).history.length"),0);
  assert.equal(run("stageLimit({totals:[225,7,48,225,225]},7)"),218);
  assert.equal(run("stageLimit({totals:[225,7,48,225,225]},6)"),48);
  assert.equal(run("stageLimit({totals:[225,7,48,225,225]},8)"),225);
  assert.equal(run("liveSampleCount({samples:150},{samples:{corpus:100,duel:20,tune:0,final:0,weapons:0,curve:0},post:{marginal:70,quest:40,technique:30}})"),410);
});

test('candidate gains compare the first locked plan to the third round, including losses and repeats',()=>{
  const {run}=mount();
  run(`teams={prism:{names:['yanfei','yelan','xingqiu','nicole'],title:'烟绯 · 映雨',min:2,max:34}};
    const mIndex={matched:{at:11,counts:[[4,1,1,1,1],[0,0,0,0,0]],samples:1536}};
    const pMeta={engine:'g',seedSpace:'7'};
    const baseM={mean:1000,delta:0,half:0,ratio:0,members:Array(4).fill([1,'w',1,90]),
     at:9,q:500,double:490,follow:340,vape:200,full:20,charges:50,field:'AZ'};
    const openM={...pMeta,at:11,version:'charge-matched-1',n:192,samples:1536,gear:{w:'冲浪时光'},
     summary:[{count:4,up:1,same:1,uncertain:1,down:1},{count:0,up:0,same:0,uncertain:0,down:0}],
     points:[20,-50,1,0].map((delta,i)=>({team:'prism',gold:2+i,seed:111,old:baseM,
       tests:[{...baseM,mean:1000+delta,delta,half:delta?2:0,ratio:delta/1000,same:delta===0}]}))};`);
  assert.equal(run("matchIndex(mIndex).samples"),1536);
  assert.equal(run("validMatches(openM,pMeta)"),true);
  assert.equal(run("countLedger({...mIndex,samples:{corpus:100,duel:0,tune:0,final:0,curve:0,weapons:0}}).total"),1636);
  assert.equal(run("matchCount(openM.points,0).join()"),'4,1,1,1,1');
  assert.equal(run("mIndex.matched.samples+=192;matchIndex(mIndex)"),null);
  assert.equal(run("openM.points[1].tests[0].delta=99;validMatches(openM,pMeta)"),false);
});

test('catalyst download uses the chosen reference for both conditions without changing the source',()=>{
  const {run}=mount();
  run(`teams={lily:{title:'莲灯',names:['yanfei','nicole']}};
    catalog={sets:{wand:'乐团'},characters:{yanfei:{name:'烟绯'},nicole:{name:'尼可'}}};
    const build=['wand',['em','pyro','cd'],{cr:8,cd:12}];
    const tableA={team:'lily',gold:25,phase:1,weapon:'surf',ref:'surf',source:build,seed:55,width:80,verify:256,
      rows:[1000,1200,1100].map((dps,i)=>({id:['surf','other','jade'][i],rank:1,weapon:['甲','乙','丙'][i],build,
      raw:{dps,vs:[dps-1000,5,dps/1000-1]},fit:{dps:dps+100,vs:[dps-1000,7,dps/1100-1]}})),
      pairs:{raw:[[[200,5]],[[100,5],[-100,9]]],fit:[[[200,7]],[[100,7],[-100,4]]]}};
    const ledgerA=weaponRows(tableA,'other');`);
  assert.ok(run('ledgerA.every(row=>row.length===ledgerA[0].length)&&ledgerA.length===7'));
  assert.equal(run("ledgerA[1].slice(4,12).join()"),'烟绯/尼可,甲,乙,1,1,乙,1,1200');
  assert.equal(run("ledgerA[2].slice(13,16).join()"),[-100,9,-100/1200].join());
  assert.equal(run("ledgerA[5].slice(13,16).join()"),[-100,4,-100/1300].join());
  assert.equal(run("tableA.ref"),'surf');
  assert.equal(run("ledgerA[1][26]"),'');
  assert.equal(run("ledgerA[5][26]"),80);
});

test('weapon calls and joint proposals are separate columns in the screening log',()=>{
  const {run}=mount();
  run(`teams={lily:{title:'莲灯'}};
    const traceA=pathRows({teams:{lily:{25:[{weapon:'other',rank:2,dps:977,
      calls:{other:[6,40,2,2,1,999]},joint:{surf:[45,3,1,22]}}]}},
      gear:{surf:['冲浪',1],other:['秘星',1]}},'lily',25);`);
  assert.equal(run("traceA[1].slice(5,14).join()"),'是,2,977,6,40,2,2,1,999');
  assert.equal(run("traceA[2].slice(8).join()"),'0,0,0,0,0,0,22,45,3,1');
  assert.ok(run('traceA.every(row=>row.length===traceA[0].length)'));
});

test('second skill panels require a matched branch, valid denominators and reversible pairs',()=>{
  const {run}=mount();
  run(`teams={prism:{title:'映雨'}};
    const seqDoc={version:'charge-follow-1',engine:'a',seedSpace:'120s',stage:'tune',team:'prism',n:512,
      labels:['不插第二次 E','EZ','EAZ','E2AZ','AEZ','EAZ缺水补普','EAZ等水','EAZ闪'],points:{8:{
        gold:8,start:4,seed:123,source:1,tag:'abcdabcdabcdabcd',members:[[],[],[],[]],field:'A',
        rows:Array.from({length:8},(_,i)=>({mean:100+i,half:i===4?0:1,delta:i-4,q:12,e:24,personal:90,
          doubleCast:11,doubleHit:10,follow:9,vaped:5,full:50,charges:100,success:78,eligible:90,
          example:[[1218,0,'skill',-1,true],[1250,0,'hitE',231277,'vape']]})),
        pairs:Array.from({length:7},(_,i)=>Array.from({length:i+1},(_,j)=>[i+1-j,1]))}}};
    const seqCheck=()=>validFollow(seqDoc,{engine:'a',seedSpace:'120s'},'prism',8,true);
    const seqItem=seqDoc.points[8];`);
  assert.equal(run('seqCheck()'),true);
  assert.equal(run('followGap(seqItem,4,2).join()'),'2,1');
  assert.equal(run('followGap(seqItem,2,4).join()'),'-2,1');
  assert.equal(run('followGap(seqItem,0,0).join()'),'0,0');
  assert.ok(run("followSheet(seqDoc,seqItem,3).every(r=>r.length===24)"));
  assert.match(run('followTimeline(seqItem.rows[4].example)'),/蒸发 231,277/);
  assert.equal(run('seqItem.rows[3].vaped=10;seqCheck()'),false);
  assert.equal(run('seqItem.rows[3].vaped=5;seqItem.pairs[4][2][0]=0;seqCheck()'),false);
  assert.equal(run("seqItem.pairs[4][2][0]=3;seqDoc.stage='review';seqCheck()"),false);
});

test('new controls open only on a reviewed main result with both Yanfei and Nicole',()=>{
  const {run}=mount();
  run(`teams={lily:{names:['yanfei','pingmo','xingqiu','nicole']},
    harbor:{names:['yanfei','pingmo','xingqiu','bennett']},other:{names:['xiao','nicole']}};
    published.technique=true;published.budget=true;`);
  assert.ok(run("nicoleStudy({team:'lily',phase:3},'technique')"));
  assert.ok(run("nicoleStudy({team:'lily',phase:3},'budget')"));
  for(const team of ['other','harbor','out']){
    assert.ok(!run("nicoleStudy({team:'"+team+"',phase:3},'technique')"));
  }
  assert.ok(!run("nicoleStudy({team:'lily',phase:2},'technique')"));
  assert.ok(!run("nicoleStudy({team:'lily',phase:3,variant:1},'technique')"));
});

test('the previous candidate release survives refresh and includes no earlier or future records',()=>{
  const {run}=mount();
  run(`const oldMC={at:100,counts:[[3,1,1,1,0],[0,0,0,0,0]],samples:1152};
    const firstMC={at:120,counts:[[5,2,1,1,1],[1,1,0,0,0]],samples:2112};
    const secondMC={at:127,counts:[[5,2,1,1,1],[2,2,0,0,0]],samples:2304};
    const initialMC=matchMemory(oldMC,null);
    seqBaseline=initialMC;
    const laterMC=matchMemory(firstMC,initialMC);
    const viewMC=matchPeriod(firstMC);`);
  assert.equal(run('viewMC.fresh'),true);
  assert.equal(run('viewMC.n'),3);
  assert.equal(run('viewMC.up'),2);
  assert.equal(run('viewMC.change[0].join()'),'2,1,0,0,1');
  assert.equal(run("seqBaseline=matchMemory(firstMC,laterMC);matchPeriod(firstMC).fresh"),false);
  assert.equal(run("matchPeriod(firstMC).since"),100);
  assert.equal(run("matchPeriod(secondMC).since"),120);
  assert.equal(run("matchPeriod(secondMC).n"),1);
  assert.equal(run("matchPeriod(oldMC)"),null);
  assert.equal(run("matchWindow({points:[100,111,120,125].map(at=>({tests:[{at}]}))},0,100,120).points.map(r=>r.tests[0].at).join()"),'111,120');
  assert.equal(run("matchDiff({...firstMC,counts:[[5,5,0,0,0],[1,1,0,0,0]]},oldMC)"),null);
  assert.equal(run("matchMemory(null,laterMC).matched.at"),120);
});

test('the visit clock advances while the published revision is idle',()=>{
  const {run}=mount();
  run('clockOffset=1200000-Date.now();remember();previousVisit=readVisit()');
  assert.equal(run('previousVisit.at'),1100);
  assert.ok(run('previousVisit.viewed>=1200'));
  run('clockOffset+=3600000;remember()');
  assert.equal(run('readVisit().at'),1100);
  assert.ok(run('readVisit().viewed-previousVisit.viewed>=3600'));
  assert.equal(run('readVisit().rev'),11);
});

function mountProfile() {
  const app=mount();
  app.run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-profile.js'),'utf8'));
  return app;
}
test('profile links are scoped to the published campaign and never enter classic',()=>{
  const {run}=mountProfile();
  assert.match(run('portraitLink()'),/data-portrait="yanfei"/);
  assert.match(run('portraitLink(true)'),/studyStrip/);
  assert.equal(run("published.profile=false;portraitLink()"),'');
});
test('a profile from another engine or a changed script cannot attach to a historical build',()=>{
  const {run,page}=mountProfile();
  const gear={weapon:'testweapon',level:90,cons:0,refine:1,set:'testset'};
  const delta={stat:'cr>cd',group:'transfer',step:1,slot:0,own:10,others:0,members:[10,0,0,0],q:[1,1,1,1],mean:410,half:2,delta:10};
  const inc=['atk%','hp%','cr','cd','em','def%','er','pyro%'].map(stat=>({...delta,stat,group:'increment',step:.05}));
  const actors=['yanfei','pingmo','yelan','nicole'].map((name,i)=>({name,role:'support',axes:[],gear,
    total:{dps:100},share:.25,groups:{charged:{dps:100}},sources:[{dps:100}],seconds:30,
    trials:[...inc,delta].map(x=>({...x,own:i?0:10,others:i?10:0}))}));
  page.meta={engine:'a',seedSpace:'one'};
  page.doc={version:'party-profile-1',...page.meta,team:'oracle',gold:12,phase:2,seed:100,mean:400,at:1000,body:'abcdef',
    n:512,duration:120,members:actors,prefix:5,unique:99999,trials:36,
    confirm:{n:4096,base:400,seed:9000,rows:Array.from({length:5},()=>delta)},
    timing:Array.from({length:9},(_,rolls)=>({mode:'original',rolls,q:20,ee:10,pre:3,mean:400,half:0,delta:0}))};
  page.data={...page.doc,members:actors.map(m=>({name:m.name,...gear})),trace:{yanfei:{doubleHit:10}},
    scenes:[{seed:100,members:actors.map(m=>m.total)}]};
  const ok=(what='doc')=>run('partyProfile.verified('+what+',data,meta,"abcdef")');
  assert.equal(ok(),true);
  for(const arg of ['{...doc,engine:"x"}','{...doc,body:"1234"}','{...doc,seed:1}',
    '{...doc,confirm:{...doc.confirm,seed:doc.seed}}','{...doc,trials:99}','{...doc,timing:doc.timing.slice(1)}']){
    assert.equal(ok(arg),false);
  }
  page.doc.members[0].trials[0].delta=30;
  assert.equal(ok(),false);
});

test('party feature progress splits training and held out budgets, never counts model predictions',()=>{
  const {run}=mount();
  run(`const sMeter={totals:[225,7,48,225,225],aux:[0,0,0,0,0,0,225,177,7,48,10,0]};
       const corpusRows={samples:{corpus:100,duel:20,tune:0,final:0,weapons:0,curve:0},
         sense:{profile:100,gear:55,ablate:75,guided:50,polish:5,learn:80000}};`);
  assert.equal(run('Array.from({length:6},(_,j)=>stageLimit(sMeter,11+j)).join()'),'225,177,7,48,225,225');
  assert.equal(run('countLedger(corpusRows).control'),195);
  assert.equal(run('countLedger(corpusRows).search'),210);
  assert.equal(run('liveSampleCount({samples:900,orderedSamples:60},corpusRows)'),1245);
  assert.equal(run('senseCounts(sMeter).join()'),'225,177,7,48,10,0');
  assert.equal(run('senseCounts({aux:[1,2,3,4,5,6]})'),null);
  assert.equal(run("laneJournal({recent:[[50,'oracle',null,13,0],[51,'oracle',null,14,0]]},new Map([['oracle',{lo:3,hi:41}]]),52).recent.length"),1);
});

test('loadout toggles share a reference, reprice exactly one decision and preserve inverse contrasts',()=>{
  const {page,run}=mountProfile();
  const rows=Array.from({length:32},(_,j)=>({index:j,mean:500+j,driver:400+j,delta:j,half:0,over:.01,rate:.98,
    double:50,q:60,vape:48,total:51,member:[6,j&1?'clashofkings':'thewidsith',5,j&2?'crimsonwitchofflames':'gildeddreams',
      ['em','pyro%',j&4?'cd':'cr'],[['cr',j&4?15:14],['cd',j&4?13:14],['em',j&8?4:6],['er',j&16?3:2],
      ['atk%',(j&8?6:4)-(j&16?1:0)]],100],edges:Array.from({length:5},(_,i)=>[j-(j^(1<<i)),.02])}));
  page.aGrid={version:'party-cross-1',team:'oracle',gold:12,phase:2,seedSpace:'s',engine:'e',source:'a',
    example:15,n:2048,samples:65536,seed:120,rows};
  page.aDoc={seedSpace:'s',engine:'e',seed:119};
  assert.equal(run("partyProfile.crossValid(aGrid,aDoc,'a')"),true);
  assert.equal(run("partyProfile.crossValid(aGrid,aDoc,'b')"),false);
  assert.equal(run("partyProfile.crossCSV(aGrid)[1].length"),31);
  assert.equal(run("partyProfile.crossCSV(aGrid)[1][21]"),1);
  assert.equal(run("partyProfile.crossCSV(aGrid)[2][21]"),-1);
  assert.match(run('partyProfile.crossPanel(aGrid,15)'),/网络复选案/);
  page.aGrid.rows[5].edges[0][1]=2;
  assert.equal(run("partyProfile.crossValid(aGrid,aDoc,'a')"),false);
  page.aGrid.rows[5].edges[0][1]=.02;
  page.aGrid.rows[5].member[1]='thewidsith';
  assert.equal(run("partyProfile.crossValid(aGrid,aDoc,'a')"),false);
});

test('ablation view rejects mixed versions, missing holdouts and inverted effects',()=>{
  const {page,run}=mountProfile();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-study.js'),'utf8'));
  const methods=['parent','sense','sheet','random','evolution','extended','senseFirst','sheetFirst'];
  const doc={version:'party-cost-1',seedSpace:'s',engine:'e',model:'a'.repeat(64),inner:false,n:512,cost:896,
    width:128,bank:4096,stages:[4,16,64,512],replayed:4,fit:{params:24166,replicas:2,rows:135936,samples:543744},
    samples:48*8000,summary:{},teams:['oracle','prism','lily','spell','scroll','bloom','fable'],
    gear:{w:'Weapon'},sets:{s:'Set'},points:[]};
  const roster={};
  const pairs=run('partyStudy.choices');
  for(const key of doc.teams){
    const max=key==='fable'?26:31;
    roster[key]={title:key,min:1,max,names:['yanfei','support','hydro','nicole']};
    for(let g=1;g<=max;g+=5){
      const row={team:key,gold:g,seed:3000+g,samples:8000,
        credit:{profile:656,training:2416.64,extra:769},pairs:{},
        choices:Object.fromEntries(methods.map(k=>[k,0])),
        outcomes:[{mean:200,driver:100,vape:20,charges:30,double:5,q:6,
          members:Array(4).fill([6,'w',5,'s',['em','pyro%','cd'],[['cd',8]],90])}]};
      for(const name of pairs)row.pairs[name]=[0,0,0,'same'];
      doc.points.push(row);
    }
  }
  for(const name of pairs)doc.summary[name]={count:48,median:0,up:0,down:0,uncertain:0,same:48};
  Object.assign(page,{studyDoc:doc,studyRoster:roster,studyMeta:{seedSpace:'s',engine:'e'}});
  const valid=()=>run('partyStudy.valid(studyDoc,studyMeta,studyRoster)');
  assert.equal(valid(),true);
  doc.inner=true;
  assert.equal(valid(),false);
  doc.inner=false;
  doc.points[0].gold=2;
  assert.equal(valid(),false);
  doc.points[0].gold=1;
  doc.points[0].pairs['sense-sheet']=[30,1,.3,'up'];
  assert.equal(valid(),false);
  doc.points[0].pairs['sense-sheet']=[0,0,0,'same'];
  assert.equal(valid(),true);
  doc.summary['sense-sheet'].same=47;
  assert.equal(valid(),false);
});

function mountJoint(){
  const env=mountProfile();
  for(const f of ['study','frontier'])env.run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-'+f+'.js'),'utf8'));
  return env;
}
test('third pass candidate memory retains the last publication across reloads, not heartbeat time',()=>{
  const {run,page}=mountJoint();
  const a={at:100,samples:384*3,counts:[[1,1,0,0,0],[0,0,0,0,0],[0,0,0,0,0],[1,0,0,0,1]]};
  const b={at:110,samples:384*6,counts:[[2,1,0,1,0],[1,1,0,0,0],[1,0,1,0,0],[1,0,0,0,1]]};
  Object.assign(page,{a,b});
  assert.equal(run('partyFrontier.digest(a).samples'),1152);
  assert.equal(run('partyFrontier.changes(b,a).n'),2);
  assert.equal(run('partyFrontier.changes(b,a).up'),1);
  assert.equal(run('partyFrontier.changes(a,b)'),null);
  assert.equal(run('partyFrontier.windowFor(b,{joint:a}).after'),100);
  assert.equal(run('partyFrontier.windowFor(b,partyFrontier.memory(b,{joint:a})).fresh'),false);
  assert.equal(run('partyFrontier.memory(b,{joint:b,jointPrior:a}).jointPrior.at'),100);
  assert.equal(run('partyFrontier.memory(null,{joint:b,jointPrior:a}).joint.at'),110);
  assert.equal(run('partyFrontier.memory(a,{joint:b}).joint.at'),110);
  assert.equal(run('partyFrontier.digest({...b,samples:b.samples+384})'),null);
  assert.equal(run("jointLink({charge:{joint:b}},true).includes('1 / 225')"),true);
  assert.equal(run('seqBaseline={joint:a};jointLink({charge:{joint:b}},true).includes("离开后复测 2 项")'),true);
  assert.equal(run('countLedger({joint:b,samples:{corpus:0,duel:0,tune:0,final:0,weapons:0,curve:0}}).control'),2304);
});
test('a later refinement cannot replace the earlier comparison date',()=>{
  const {run,page}=mountJoint();
  page.latest={points:[{team:'oracle',gold:12,at:112,arms:{original:{at:80},guided:{at:90},polish:{at:112}},
    pairs:{'guided-original':[10,1,.1,'up'],'polish-original':[15,1,.15,'up']}}]};
  assert.equal(run("partyFrontier.filtered(latest,'guided-original',{after:100,through:120}).length"),0);
  assert.equal(run("partyFrontier.filtered(latest,'polish-original',{after:100,through:120}).length"),1);
  assert.equal(run("partyFrontier.filtered(latest,'guided-original',{after:70,through:90},'prism').length"),0);
  assert.equal(run("partyFrontier.filtered(latest,'guided-original',{after:70,through:90},'oracle').length"),1);
});

test('timing model examples reuse the pilot count and only new tests increase the ledger',()=>{
  const {page,run}=mountJoint();
  const timing={points:'abcdefg'.split('').map(k=>[k,4,2]),rows:28*3072,stage:'reading',done:0,epochs:48,trained:false,samples:5600};
  page.senseRun={timing,samples:{corpus:30,duel:0,tune:0,final:0,weapons:0,curve:0},sense:{guided:12000}};
  assert.equal(run('timingStatus(senseRun).test'),14);
  assert.equal(run('countLedger(senseRun).total'),17630);
  timing.trained=true;
  assert.equal(run('timingStatus(senseRun)'),null);
  timing.trained=false;
  timing.done=49;
  assert.equal(run('timingStatus(senseRun)'),null);
});
test('ally charge sweep validates all marginal differences in both directions',()=>{
  const {page,run}=mountJoint();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-effects.js'),'utf8'));
  const ally={clock:'e5fbbbf394b197002789f709528a85978e9d2a2197b5ea4105f5c5defe6648e1',version:'ally-burst-1',engine:'abc',seedSpace:'y',team:'oracle',gold:12,
    n:1024,samples:28*1024,step:.05508,levels:[2,3,4,5,6,7,8],seed:4,points:[]};
  for(let i=0;i<28;i++){
    const contrast=j=>({mean:300+i,delta:i-j,half:i===j?0:2}),crit=Math.floor(i/7)%2,rotation=Math.floor(i/14);
    ally.points.push({mean:i+300,rotation,crit,er:i%7+2,yanfei:200,pingmo:65,support:{paired:10,q:10,delay:10,bridge:10,one:10,
      many:0,noNormal:0},hits:3500,casts:3600,vapes:3200,lastHits:500,arrival:5700000,q:10,double:9,
      against:Array.from({length:7},(_,j)=>contrast(i-i%7+j)),reference:contrast(rotation*14),critSwap:contrast(i+(crit?-7:7))});
  }
  page.ally=ally;
  const valid=()=>run("partyEffects.validCurve(ally,{engine:'abc',seedSpace:'y'})");
  assert.equal(valid(),true);
  assert.equal(run("partyEffects.energySheet(ally).length"),29);
  ally.points[15].against[3].delta++;
  assert.equal(valid(),false);
  ally.points[15].against[3].delta--;
  ally.points[6].support.bridge=5;
  assert.equal(valid(),false);
});

function mountAtlas(){
  const app=mount(),{page,run}=app;
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-roles.js'),'utf8'));
  const names=['yanfei','pingmo','yelan','nicole'],team={id:'oracle',names,min:11,max:12,
    points:[11,12].map(g=>[g,1000,null,null,100,2,512,null,100])};
  const actors=names.map((name,i)=>{
    const role=['driver','offfield','offfield','support'][i],dps=[700,180,100,20][i];
    const probes=['atk%','em','cr','cd','hp%','def%','er','pyro%'].map((key,j)=>{
      const value=[.05,.007,.03,.01,0,0,.3,.02][j];
      return ['increment',key,.05,value,.002,value/2,value/2,0];
    });
    return {name,role,dps,share:dps/1000,field:[80,15,15,10][i],back:0,main:'charged',
       groups:{charged:[dps,100,1,.01,5,.85]},crit:.5,overflow:.01,cd:2,atk:3200,hp:13000,
       em:13,bonus:.4,app:3,q:4,e:5,probes,flow:probes.map(p=>[...Array.from({length:4},(_,j)=>
         i===j||j===(i+1)%4?p[3]/2:0),0,0,0,0]),axes:['atk%','em','cr','cd','pyro%']};
  });
  const atlasData={version:'party-atlas-1',team:'oracle',engine:'abc',seedSpace:'s',phase:2,n:512,pairs:16,
    replayed:4,reused:true,samples:1024,points:[11,12].map(g=>({actors,gold:g,team:'oracle',seed:4,probeSeed:2,
          charges:[[4,500,60,4,.96,0,2],[-1,200,40,1,.8,0,2]],script:'a'.repeat(64),n:512,phase:2,locked:1000,at:100,base:995,samples:512,
          equipment:actors.map(()=>[4,'x',5,'a',[],[],90])})),gear:{x:'武器'},sets:{a:'套装'},
    summary:actors.map(m=>({name:m.name,roles:{[m.role]:2},primary:{charged:2},share:m.share,
          axes:Object.fromEntries(m.axes.map(k=>[k,2])),charged:1}))};
  page.atlasParty=team;
  page.atlasData=atlasData;
  run("teams={oracle:atlasParty};catalog={characters:{}};");
  return app;
}
test('role profile is bound to the hand, seed space, price, profile and slot statistics',()=>{
  const {page,run}=mountAtlas();
  const ok=()=>run("roleAtlas.valid(atlasData,atlasParty,{engine:'abc',seedSpace:'s'},2)");
  assert.equal(ok(),true);
  assert.equal(run('roleAtlas.sheet(atlasData).length'),65);
  assert.equal(run('roleAtlas.sheet(atlasData).every(row=>row.length===40)'),true);
  assert.equal(run("roleAtlas.valid(atlasData,atlasParty,{engine:'abc',seedSpace:'s'},3)"),false);
  page.atlasParty.points[0][1]+=100;
  assert.equal(ok(),false);
  page.atlasParty.points[0][1]-=100;
  const p=page.atlasData.points[0];
  p.actors[3].probes[1][6]+=.02;
  assert.equal(ok(),false);
  p.actors[3].probes[1][6]-=.02;
  assert.equal(ok(),true);
  page.atlasData.summary[1].roles.offfield=7;
  assert.equal(ok(),false);
});
test('charge details count a crit follow-up separately and retain all four recipients',()=>{
  const {page,run}=mountAtlas();
  const ok=()=>run("roleAtlas.valid(atlasData,atlasParty,{engine:'abc',seedSpace:'s'},2)");
  assert.equal(ok(),true);
  const row=page.atlasData.points[0];
  assert.equal(run("roleAtlas.charges(atlasData.points[0]).hits"),60/512);
  assert.equal(run("roleAtlas.pointValue(atlasData.points[0],0,'vape')"),4/60);
  assert.equal(run("roleAtlas.pointValue(atlasData.points[0],0,'eye')"),200/700);
  assert.equal(run("roleAtlas.pointValue(atlasData.points[0],0,'fullSeals')"),1);
  assert.equal(run("roleAtlas.chargeSheet(atlasData).every(r=>r.length===14)"),true);
  row.charges[0][2]++;
  assert.equal(ok(),false);
  row.charges[0][2]--;
  row.actors[1].flow[0][0]+=.1;
  assert.equal(ok(),false);
  row.actors[1].flow[0][0]-=.1;
  assert.equal(ok(),true);
  row.actors[2].flow[0][6]=1;
  assert.equal(ok(),false);
});
test('a capped crit probe, ER and normalized offsets stay distinct from charged damage',()=>{
  const {run}=mountAtlas();
  run('var unit=atlasData.points[0].actors[0];unit.probes[2][3]=0;');
  assert.equal(run("roleAtlas.axes(unit.probes).join()"),'atk%,em,cd,pyro%');
  assert.equal(run("roleAtlas.reading(unit,'charged')"),1);
  assert.equal(run("roleAtlas.reading(unit,'er')"),.3);
  assert.equal(run("roleAtlas.reading(unit,'share')"),.7);
  assert.match(run("roleAtlas.chartArea(atlasData,atlasData.points[0],0,'em')"),/0.7%/);
  assert.match(run("atlasLink({team:'oracle',gold:11,phase:2})"),/data-atlas="oracle"/);
  assert.equal(run("atlasLink({team:'oracle',gold:11,phase:2,variant:1})"),'');
  assert.equal(run("atlasLink({team:'oracle',gold:11,phase:1})"),'');
  assert.equal(run("published.roles2=false;atlasLink({team:'oracle',gold:11,phase:2})"),'');
});

test('passive hit replays reuse the original count and only new interventions are charged',()=>{
  const {page,run}=mount();
  const actors='abcdefg'.split('').map(k=>[k,10]);
  page.atlasLog={atlas:[{phase:2,actors,samples:0}],samples:{corpus:30,duel:0,tune:0,final:0,weapons:0,curve:0}};
  assert.equal(run('atlasStatus(atlasLog).n'),70);
  assert.equal(run('countLedger(atlasLog).control'),0);
  page.atlasLog.atlas.push({phase:3,actors,samples:70*40*128});
  assert.equal(run('countLedger(atlasLog).control'),70*40*128);
  page.atlasLog.atlas[1].samples++;
  assert.equal(run('atlasStatus(atlasLog)'),null);
});

function mountTempo(){
  const ctx=mountJoint(),{page,run}=ctx;
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-tempo.js'),'utf8'));
  const doc={version:'joint-compare-1',pilot:false,engine:'e',seedSpace:'s',n:512,bank:2048,cost:608,width:64,
    next:10,last:3,stages:[4,16,64,512],replayed:4,fit:{rows:543744,params:22486,clock:31,width:328,epochs:12,replicas:2},
    teams:['oracle','prism','lily','spell','scroll','bloom','fable'],points:[],gear:{w:'武器'},sets:{g:'套装'},
    samples:48*4800,summary:{}};
  const roster={},names=['yanfei','pingmo','yelan','nicole'];
  const methods=run('tempoStudy.methods'),keys=run('tempoStudy.pairs');
  for(const k of doc.teams){
    const max=k==='fable'?26:31;
    roster[k]={id:k,min:1,max,names,title:'烟绯 · '+k};
    for(let g=1;g<=max;g+=5){
      const o={members:names.map(()=>[6,'w',1,'g',['em','pyro%','cr'],[['em',3],['cd',8]],90]),
        q:3,e:5,double:2,driver:200,mean:300,rotation:[2,0,1,3,2,0],order:[2,3,1,0],field:'AZ → E',
        script:'a'.repeat(32),vape:7,charges:10,hits:12};
      const a={team:k,gold:g,samples:4800,nominal:9408,observation:320,extra:80,seed:7100+doc.points.length,
        choices:Object.fromEntries(methods.map(t=>[t,0])),screens:{},overlap:{},pairs:{},outcomes:[o]};
      for(const t of methods.slice(1,7)){
        a.screens[t]=[t==='extra'?144:64,10,3];
        a.overlap[t]=t==='timed'?63:0;
      }
      for(const v of keys)a.pairs[v]=[0,0,0,'same'];
      doc.points.push(a);
    }
  }
  for(const v of keys)doc.summary[v]={median:0,average:0,up:0,down:0,uncertain:0,same:48,count:48};
  Object.assign(page,{cohort:doc,teamTable:roster});
  run("teams=teamTable;catalog={characters:{yanfei:{name:'烟绯'},pingmo:{name:'萍末'},yelan:{name:'夜兰'},nicole:{name:'尼可'}}};");
  ctx.ok=()=>run("tempoStudy.valid(cohort,{engine:'e',seedSpace:'s'},teamTable)");
  return ctx;
}
test('joint policy rejects pilots, incomplete comparisons, changes to the credited budget or time channels',()=>{
  const {page,ok}=mountTempo();
  const d=page.cohort,row=d.points[0],base=row.outcomes[0];
  assert.equal(ok(),true);
  for(const [o,k,v] of [[d,'pilot',true],[d.fit,'rows',543743],[d.fit,'clock',30],[row,'nominal',9400],
        [row,'gold',2],[row,'extra',82],[row.screens.extra,0,64],[row.overlap,'timed',64],
        [d.summary['timed-extra'],'same',47],[base,'script','x'],[base,'order',[0,1,2,0]],[base,'field',''],
        [base,'vape',11],[base,'charges',0],[base,'double',4],[row.pairs,'timed-extra',[1,0,0,'up']]]){
    const old=o[k];o[k]=v;assert.equal(ok(),false,k);o[k]=old;
  }
  assert.equal(ok(),true);
});
test('joint comparisons use personal and team DPS separately and localize the changed build',()=>{
  const {run,page}=mountTempo();
  const p=page.cohort.points[0],a=p.outcomes[0],b=JSON.parse(JSON.stringify(a));
  b.members[1][5][0][1]+=1;
  b.script='b'.repeat(32);b.mean=310;p.outcomes.push(b);p.choices.timed=1;
  p.pairs['timed-extra']=[10,1,.033333333,'up'];
  const key="'timed-extra'";
  const html=run("tempoStudy.detail(cohort,cohort.points[0],"+key+")");
  assert.match(html,/萍末的副词条/);
  assert.match(html,/元素精通4/);
  const data=run("tempoStudy.sheet(cohort,cohort.points,"+key+")");
  assert.equal(data.length,385);
  assert.ok(data.every(line=>line.length===29));
  assert.equal(data[1][5],200);
  assert.equal(data[1][4],310);
  assert.equal(data[1][15],608);
  assert.equal(data[5][15],928);
  assert.equal(data[5][14],0);
  assert.match(data[1][25],/暴击伤害8/);
  const summary=run("tempoStudy.summarize(cohort.points,"+key+")");
  assert.equal(summary.up,1);
  assert.equal(summary.same,47);
  assert.equal(summary.median,0);
});

test('return visits include replayed builds, joint training and holdouts without charging them twice',()=>{
  const {run}=mount();
  run(`const mapX=new Map([['oracle',{lo:3,hi:41}]]);
      const xJournal=laneJournal({recent:[[97,'oracle',3,20,0],[98,'oracle',13,20,0],[98,'oracle',13,20,0],
         [98,'oracle',3,17,0],[98,'oracle',4,17,0],[99,'oracle',null,18,0],[99,'oracle',3,19,5120],
         [100,'oracle',8,21,4864],[100,'oracle',9,21,3]]},mapX,100);
      seqBaseline={at:97,rows:{oracle:[31,1,7,0,0]}};
      const memStudy={ts:100,rows:[{id:'oracle',title:'烟绯 · 星谕',sequence:[31,1,7,0,0]}],
        charge:{totals:[225,7,48,225,225],recent:xJournal.recent,
          timing:{n:177,epochs:48,done:48,trained:true,test:1},atlas:{phase:3,n:1}}};`);
  assert.equal(run('xJournal.recent.length'),7);
  assert.equal(run('samplingChanges(memStudy).length'),5);
  assert.equal(run('samplingChanges(memStudy).reduce((s,v)=>s+v.n,0)'),5);
  const html=run('samplingBook(memStudy)');
  assert.match(html,/七队共享/);
  assert.match(html,/联合采样 \+1/);
  assert.match(html,/逐击复核 \+1/);
  assert.match(html,/终审画像 \+1/);
  assert.equal(run('extraStageTotals(memStudy.charge,18).join()'),'48,48');
  assert.equal(run('extraStageTotals(memStudy.charge,19).join()'),'1,48');
  assert.equal(run('extraStageTotals(memStudy.charge,20).join()'),'225,225');
  assert.equal(run('extraStageTotals(memStudy.charge,21).join()'),'1,225');
  assert.equal(run('seqBaseline.at=100;samplingChanges(memStudy).length'),0);
});

function rollFixture(){
  const setup=mount();
  const {run,page}=setup;
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-rolls.js'),'utf8'));
  const names=['yanfei','pingmo','yelan','nicole'];
  page.party={id:'oracle',title:'烟绯 · 星谕',names,min:3,max:41};
  run("teams={oracle:party};catalog={characters:{}};");
  return setup;
}
test('paired roll views keep alternative shares separate and slot indices stable',()=>{
  const {run,page}=rollFixture();
  page.fake={team:'oracle',gold:12,edits:[{slot:1,stat:'em',donor:'atk%',amount:2,add:1,swap:2},
    {slot:2,stat:'em',donor:'cr',amount:2,add:3,swap:4}],combined:{add:5,swap:6}};
  assert.equal(run('rollStudy.variants(fake).length'),6);
  assert.equal(run('rollStudy.variants(fake)[3].ally'),2);
  assert.equal(run('rollStudy.variants(fake)[4].edits.length'),2);
  page.fake.edits=page.fake.edits.slice(0,1);
  page.fake.combined={add:1,swap:2};
  assert.equal(run('rollStudy.variants(fake).length'),2);
  assert.match(run('rollStudy.link("supply")'),/1,024 对/);
  assert.equal(run('rollStudy.link("bad")'),'');
  assert.equal(run('published.supply=false;rollStudy.link("supply")'),'');
});
test('critical evidence refuses a swapped anchor, fabricated hit count and repeated tier',()=>{
  const {run,page}=rollFixture();
  const ref={mean:100,delta:0,half:0,personal:80,damage:50,bonus:10,hits:100,vapes:99,crits:88,full:30,
    over:.05,eye:88,q:4,script:'1'.repeat(64),bySeal:[[4,30,30,30,30,20,1.125,.125],[3,70,58,69,0,30,.83,0],[-1,88,78,61,0,10,.8,0]]};
  page.critStudy={version:'critical-diagnosis-1',n:2048,seedSpace:'120s',phase:2,samples:2048*2*8,
    points:Array.from({length:8},(_,i)=>({team:'oracle',gold:i+3,seed:i+7,locked:String(i).repeat(64),prior:[.01,.02],
      pairs:{base:ref,extra:{...ref,mean:101,delta:1,script:'2'.repeat(64)}}}))};
  const valid=()=>run('rollStudy.critValid(critStudy,index.meta,teams)');
  assert.equal(valid(),true);
  assert.equal(run('rollStudy.critSheet(critStudy).every(row=>row.length===19)'),true);
  page.critStudy.points[0].pairs.extra.vapes=102;
  assert.equal(valid(),false);
  page.critStudy.points[0].pairs.extra.vapes=99;
  assert.equal(valid(),true);
  ref.bySeal[2][1]=87;
  assert.equal(valid(),false);
  ref.bySeal[2][1]=88;
  assert.equal(valid(),true);
  page.critStudy.points[0].prior=[.05,.02];
  assert.equal(valid(),false);
  page.critStudy.points[0].prior=[.01,.02];
  page.critStudy.points[0].locked=page.critStudy.points[1].locked;
  assert.equal(valid(),false);
});
test('legal intervention counts do not include partial or invalid progress',()=>{
  const {run,page}=rollFixture();
  page.statsData={samples:{corpus:0,duel:0,tune:0,final:0,weapons:0,curve:0},axes:{points:Array.from({length:7},(_,j)=>['u'+j,1]),samples:7*256*5}};
  assert.equal(run('axisStatus(statsData).n'),7);
  assert.equal(run('countLedger(statsData).control'),7*256*5);
  page.statsData.axes.samples++;
  assert.equal(run('axisStatus(statsData)'),null);
});

test('split crit changes into charged, A4, other personal, and teammate contributions',()=>{
  const {run,page}=rollFixture();
  page.beforeCrit={damage:500,bonus:150,personal:760,delta:0};
  page.afterCrit={damage:462,bonus:192,personal:766,delta:5};
  assert.equal(run('JSON.stringify(rollStudy.critParts(afterCrit,beforeCrit))'),'[-38,42,2,-1]');
  assert.equal(run('rollStudy.critParts(afterCrit,beforeCrit).reduce((a,b)=>a+b,0)'),5);
});

test('direct buffs compare all eight conditions against the same priced script',()=>{
  const {run,page}=rollFixture();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-buffs.js'),'utf8'));
  const cells=Array.from({length:8},(_,omit)=>{
    const delta=(omit&1?10:0)+(omit&2?20:0)+(omit&4?5:0);
    return {omit,mean:100-delta,members:[70-delta,10,12,8],direct:24,eye:5,lift:{mean:100,delta,half:0}};
  });
  page.actorMap={team:'oracle',n:512,phase:2,points:Array.from({length:39},(_,i)=>({gold:i+3,locked:100,seed:30+i,script:'a'.repeat(64),actors:cells[0].members.map(dps=>({dps}))}))};
  page.sourceStudy={team:'oracle',version:'direct-support-1',phase:2,engine:run('index.meta.engine'),seedSpace:'120s',sensor:'diagnostic',replay:4,
    samples:8*39*512,comparisons:7*39*512,
    labels:[['pingmo-major','pingmo-a4','pingmo-c6','pingmo-dust'],['yelan-a4'],['grace-of-kenosis','guidance-of-theosis','nicole-c2']],
    points:page.actorMap.points.map(x=>({team:'oracle',gold:x.gold,n:512,script:x.script,seed:x.seed,sequence:'d'.repeat(64),hits:80,vapes:76,
        cells,effects:[[10,0],[20,0],[5,0]],total:{mean:100,delta:35,half:0}}))};
  const valid=()=>run('buffStudy.studyValid(sourceStudy,actorMap,index.meta)');
  assert.equal(valid(),true);
  assert.equal(run('buffStudy.link("oracle",12,3)'),'');
  assert.equal(run('buffStudy.link("lily",12,2)'),'');
  assert.equal(run('buffStudy.rows(sourceStudy).every(r=>r.length===22)'),true);
  assert.equal(run('buffStudy.rows(sourceStudy).length'),313);
  cells[4].members=[66,9,12,8];
  assert.equal(valid(),false);
  cells[4].members=[65,10,12,8];
  assert.equal(valid(),true);
  page.sourceStudy.points[4].effects=[[10,0],[15,0],[10,0]];
  assert.equal(valid(),false);
  page.sourceStudy.points[4].effects=page.sourceStudy.points[0].effects;
  page.actorMap.points[10].seed++;
  assert.equal(valid(),false);
});

test('mobile gains show a losing head-to-head beside an improving third-round comparison',()=>{
  const {page,run}=mountJoint();
  const a={at:100,samples:384*3,counts:[[1,1,0,0,0],[0,0,0,0,0],[0,0,0,0,0],[1,0,0,0,1]]};
  const report={at:100,version:'joint-summary-1',seedSpace:'s',engine:'e',n:384,samples:384*3,
    rows:[['oracle',12,100,125,110,null,{'guided-original':[10,2,.10,'up'],'guided-tune':[-15,2,-.12,'down']}]],
    summary:{'guided-original':{count:1,up:1,down:0,same:0,uncertain:0,median:.1},
             'guided-tune':{count:1,up:0,down:1,same:0,uncertain:0,median:-.12}}};
  Object.assign(page,{pulseView:a,mini:report,subject:{oracle:{names:['yanfei','pingmo','yelan','nicole'],min:3,max:41}}});
  const check=()=>run("partyFrontier.inspectBrief(mini,pulseView,{engine:'e',seedSpace:'s'},subject)");
  page.head=check();
  assert.ok(page.head);
  const html=run('partyFrontier.headline(head)');
  assert.match(html,/\+10.00%/);
  assert.match(html,/-12.00%/);
  const local=run('partyFrontier.quick(head,"oracle",12)');
  assert.match(local,/旧版深搜/);
  assert.match(local,/guided-tune/);
  assert.match(local,/125/);
  assert.equal(run('partyFrontier.quick(head,"oracle",13)'),'');
  report.summary['guided-tune'].median=.1;
  assert.equal(check(),null);
  report.summary['guided-tune'].median=-.12;
  a.at++;
  assert.equal(check(),null);
  a.at--;
  report.rows[0][3]=101;
  assert.equal(check(),null);
});

test('four-gold progress keeps completed allocations separate from deep scripts',()=>{
  const {page,run}=mount();
  run(fs.readFileSync(path.join(__dirname, 'dashboard','kirara-four.js'),'utf8'));
  const rows=Array.from(run('fourStudy.ids'),k=>[k,null,null,null]);
  page.data4={rows,published:[0,0],gold:4};
  const get=()=>run('fourStudy.progress(data4,1000)');
  rows[0][1]=[32768,32768,64,64,76000,992,1];
  rows[0][2]=[3,7,3,7,8448,999,0];
  rows[1][1]=[500,32768,0,64,1000,995,0];
  assert.deepEqual(Array.from(get().tally),[1,0,0]);
  assert.equal(get().active.length,2);
  assert.equal(get().samples,85448);
  assert.equal(get().splits,3);
  assert.equal(run('fourStudy.counts.reduce((a,b)=>a+b,0)'),161);
  rows[0][2][1]=21;
  assert.equal(get(),null);
  rows[0][2][1]=7;
  rows[0][1][6]=0;
  assert.equal(get(),null);
  rows[0][1][6]=1;
  rows[0][1][5]=1100;
  assert.equal(get(),null);
  rows[0][1][5]=900;
  page.data4.gold=12;
  assert.equal(get(),null);
});

test('four-gold revisit uses the prior script ID in the current 2,048 paired samples',()=>{
  const {run,page,storage}=mount();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-four.js'),'utf8'));
  const ids=Array.from(run('fourStudy.ids'));
  const doc={kind:'deep',at:1200,points:ids.map(team=>({team,
    arms:{deep:{script:'a'.repeat(64),mean:210000}},changes:{}}))};
  page.focused=doc;
  run('offline=false;fourStudy.remember(focused);prior4=fourStudy.recalled()');
  assert.ok(storage.has('kirara.four.visit.1'));
  assert.equal(run('prior4.ids.oracle'), 'a'.repeat(64));
  doc.kind='review';
  doc.at=1500;
  for(const [i,p] of doc.points.entries()){
    p.arms.deep.mean=209500;
    p.arms.best={script:(i<=3?'b':'a').repeat(64),mean:209500+[150,-120,3,20,0,0,0][i]};
    p.changes.deep=[p.arms.best.mean-209500,5,(p.arms.best.mean-209500)/209500];
    if(i===3)p.arms.deep.script='d'.repeat(64);
  }
  run('visitDiff=fourStudy.diff(focused,prior4)');
  assert.equal(run('[visitDiff.gains,visitDiff.losses,visitDiff.noise,visitDiff.same,visitDiff.unknown].join()'),'1,1,1,3,1');
  assert.equal(run('visitDiff.rows[0][2]'),150);
  run('document.hidden=true;fourStudy.remember(focused)');
  assert.equal(run('fourStudy.recalled().at'),1200);
  run('document.hidden=false;fourStudy.remember(focused)');
  assert.equal(run('fourStudy.diff(focused,fourStudy.recalled()).changed'),false);
  run('index.begin++');
  assert.equal(run('fourStudy.recalled()'),null);
});

test('independent validation and controls are counted once in the four-gold manifest',()=>{
  const {run,page}=mount();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-four.js'),'utf8'));
  const ids=Array.from(run('fourStudy.ids')),counts=Array.from(run('fourStudy.counts'));
  const rows=ids.map((team,i)=>({team,search:20,cover:counts[i]*2816,race:10,verify:counts[i]*2048,
    cross:1024,deep:2048,count:counts[i]}));
  page.record={engine:'v',seedSpace:'120s',gold:4,version:'four-public-1',at:1894,deepAt:1500,
               review:161*2048,deep:7*2048,cross:7*1024,rows,
               samples:161*(2816+2048)+7*(20+10+2048+1024),assets:Object.fromEntries(ids.map(k=>[k,'d'.repeat(64)]))};
  const check=()=>run('fourStudy.checkOverview(record,{engine:"v",seedSpace:"120s"},{published:[1500,1894]})');
  assert.equal(check(),true);
  page.record.samples+=page.record.review;
  assert.equal(check(),false);
  page.record.samples-=page.record.review;
  page.record.rows[0].count=6;
  assert.equal(check(),false);
  page.record.rows[0].count=7;
  page.record.assets.oracle='x';
  assert.equal(check(),false);
});

test('local four-gold comparison waits for real telemetry and rejects duplicate budget counts',()=>{
  const {page,run}=mount();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-local.js'),'utf8'));
  page.rec={version:'four-local-1',id:'local-a',team:'oracle',gold:4,rounds:12,starts:4,
            perRound:1408,at:1200,done:12,total:92,samples:12*1408,state:'online',
            engine:'v',seedSpace:'120s'};
  const valid=()=>run('localStudy.valid(rec,"oracle",{engine:"v",seedSpace:"120s"})');
  assert.equal(valid(),true);
  assert.equal(run('localStudy.live()'),null);
  for(const [k,val] of [['done',-1],['state','locked'],['team','lily'],['samples',12*1408*2],
                         ['total',96],['gold',5],['engine','old'],['rounds',16]]){
    const old=page.rec[k];page.rec[k]=val;
    assert.equal(valid(),false);page.rec[k]=old;
  }
  Object.assign(page.rec,{state:'locked',done:92,samples:92*1408});
  assert.equal(valid(),true);
});

function comparisonCurve(){
  const steps=[1,3,6,12];
  const pair=(x,y)=>[x-y,x===y?0:1,x/y-1];
  const base=980;
  const records=Array.from({length:16},(_,i)=>{
    const rep=i>>2, round=steps[i%4];
    const direct=1000+round+rep,online=direct+(round===1?0:rep*3);
    return {rep,round,direct,online,directId:'a'.repeat(64),onlineId:(direct===online?'a':'b').repeat(64),
            directGain:pair(direct,base),onlineGain:pair(online,base),difference:pair(online,direct)};
  });
  const summary=steps.map(round=>{
    const rows=records.filter(r=>r.round===round);
    const ratios=rows.map(r=>r.difference[2]);
    return {round,budget:round*1408,online:(rows[1].online+rows[2].online)/2,direct:(rows[1].direct+rows[2].direct)/2,
      median:(ratios[1]+ratios[2])/2,average:ratios.reduce((a,b)=>a+b,0)/4};
  });
  return {seed:7514,n:1024,records,summary,base};
}

test('paired search learning curve checks shared start, checkpoints, budgets and medians',()=>{
  const {run,page}=mount();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-local.js'),'utf8'));
  const check=()=>run('localStudy.verifyCurve(cv)');
  page.cv=comparisonCurve();
  assert.equal(check(),true);
  for(const corrupt of [d=>d.records[4].onlineId='c'.repeat(64),d=>d.records[5].round=2,
    d=>d.records[6].difference[1]=-1,d=>d.summary[2].median=.12,d=>d.records[11].online+=10,
    d=>d.summary[3].budget++,d=>d.records.pop()]){
    page.cv=comparisonCurve();corrupt(page.cv);
    assert.equal(check(),false);
  }
});

test('fixed four-gold decomposition checks cross terms, labels, endpoints, seeds and reuse',()=>{
  const {run,page}=mount();
  const src=fs.readFileSync(path.join(__dirname,'dashboard','kirara-local.js'),'utf8');
  run(src);
  const experiment={engine:'v1',seedSpace:'120',points:[]};
  const explanation={version:'four-explain-1',source:src.match(/const release='([a-f0-9]+)'/)[1],
    engine:'v1',seedSpace:'120',replay:8,gold:4,n:2048,samples:28*2048,points:[]};
  for(const team of ['oracle','lily']){
    const axes=team==='oracle'?[0,2,3,4]:[1,2,3,4];
    // Positive 12 DPS interaction between the first two axes; split it equally.
    const value=m=>1000+12*((m&3)===3)+[21,34,-7,110].reduce((s,x,i)=>s+((m&(1<<i))?x:0),0);
    const row=x=>[x,1,x/1000];
    const arms=Array.from({length:16},(_,m)=>({mean:value(m),script:m.toString(16).repeat(64),
      delta:row(value(m)-1000),units:[value(m)-60,10,20,30]}));
    const average=[27,40,-7,110].map(row);
    const remove=average.map((_,i)=>[value(15^(1<<i))-value(15),1,value(15^(1<<i))/value(15)-1]);
    const incumbent={...arms[0],members:[[0],[0],[0],[0]],rotation:[1,2]};
    const best={...arms[15],members:[0,1,2,3].map(i=>[Number(axes.includes(i))]),rotation:[1,3]};
    experiment.points.push({team,review:{seed:1200,arms:{incumbent,best},changes:{incumbent:row(170)}}});
    explanation.points.push({team,axes,seed:1200,orders:24,n:2048,gold:4,samples:14*2048,arms,average,remove});
  }
  page.experimentFour=experiment;
  const ok=()=>run('localStudy.verifyFactors(decomposition,experimentFour)');
  page.decomposition=explanation;
  assert.equal(ok(),true);
  for(const change of [p=>p.average[0][0]+=6,p=>p.remove[2][1]=-3,p=>p.arms[2].mean+=1,p=>p.axes.reverse(),
    p=>p.seed++,p=>p.samples+=4096,p=>p.arms[15].script='a'.repeat(64),p=>p.orders=23,p=>p.gold=5]){
    const doc=JSON.parse(JSON.stringify(explanation));change(doc.points[1]);page.decomposition=doc;
    assert.equal(ok(),false);
  }
});

test('local publication keeps the prior review intact and rejects swapped training results',()=>{
  const {run,page}=mount();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-local.js'),'utf8'));
  const meta={seedSpace:'120',engine:'v'};
  const teams=['oracle','lily','prism','spell','scroll','bloom','fable'];
  const root='c'.repeat(64),h='b'.repeat(64),payment=[0,0,1,1,1,0,1,0];
  const anchor={script:root,payment,mean:999};
  const previous={kind:'review',at:1200,points:teams.map(team=>({team,seed:501,samples:2048,
    arms:{best:anchor,split1:anchor,guided:anchor}}))};
  const points=teams.slice(0,2).map(team=>{
    const best={...anchor,mean:1050,script:h},curve=comparisonCurve(),ids={anchor:root},seconds={};
    for(const record of curve.records.filter(x=>x.round===12))for(const style of ['direct','online']){
      const name=style+record.rep;
      if(style==='direct')record.directId=root;
      ids[name]=record[style+'Id'];seconds[name]=Array(12).fill(1);
    }
    const settings={version:'four-local-1',...meta,team,gold:4,payment,rounds:12,starts:4,width:1280,root,
      marks:[1,3,6,12],styles:['direct','online'],sizes:[192,16,4],race:[4,16,96],shared:96,hidden:24,replicas:2,epochs:8};
    return {team,gold:4,curve,settings,
      training:{width:431,params:10393,replicas:2,spent:92*1408,perSearch:12*1408,seconds},
      pick:{n:512,seed:440,ids,tag:'online2'},script:'locked',
      review:{team,local:true,seed:441,samples:4096,arms:{best,split1:best,incumbent:anchor,guided:anchor}},
      cross:{team,seed:442,samples:1024,baseline:h},
      cost:{confirm:4096,pick:1024,curve:2048,controls:1024},samples:92*1408+8192};
  });
  const doc={...meta,version:'four-speed-1',gold:4,at:1300,replay:8,points,samples:2*points[0].samples};
  // The full 7-team schema is validated separately. Exercise the merge boundary.
  page.fourStudy={validate:d=>d.points.length===7&&d.samples===9*2048};
  page.prior=previous;page.studyMeta=meta;page.docLocal=doc;
  const merge=()=>run('localStudy.merge(docLocal,prior,studyMeta,{})');
  const latest=merge();
  assert.equal(latest.local,true);
  assert.equal(latest.points[0].arms.best.script,h);
  assert.equal(latest.points[3],previous.points[3]);
  assert.equal(previous.points[0].arms.best.script,root);
  for(const corrupt of [r=>r.pick.seed=r.review.seed,r=>r.settings.root=h,r=>r.review.arms.guided.script=h,
    r=>r.training.spent+=1408,r=>r.pick.ids.online2=root,r=>r.settings.shared--,r=>r.cost.confirm+=2048,
    r=>r.review.arms.best.payment[1]=1,r=>r.curve.records[7].onlineId=root,r=>r.training.seconds.direct1.pop()]){
    const trial=JSON.parse(JSON.stringify(doc));corrupt(trial.points[0]);page.docLocal=trial;
    assert.equal(merge(),null);
  }
});

test('half-budget comparison pairs by replicate before taking its median',()=>{
  const {run,page}=mount();
  run(fs.readFileSync(path.join(__dirname,'dashboard','kirara-local.js'),'utf8'));
  const records=[1,2,3,4].flatMap(rep=>[
    {rep,round:6,online:[110,70,150,99][rep-1]},
    {rep,round:12,direct:[100,100,100,90][rep-1]}]);
  page.curveSample={records};
  const v=run('localStudy.halfBudget(curveSample)');
  assert.ok(Math.abs(v.median-.1)<1e-9);
  assert.equal(v.rows.length,4);
  assert.equal(v.rows[3].full,90);
});

test('search origin keeps generated position, neural rank and first measured round distinct',()=>{
  const {run,page}=mount();
  const code=fs.readFileSync(path.join(__dirname,'dashboard','kirara-local.js'),'utf8');
  run(code);
  const meta={engine:'engine',seedSpace:'four',at:1512};
  const doc={...meta,points:[]};
  const origins={...meta,source:code.match(/const release='([a-f0-9]+)'/)[1],version:'four-origins-1',
    samples:0,gold:4,points:[]};
  for(const team of ['oracle','lily']){
    const ids={};
    const finalists=Array.from({length:4},(_,i)=>{
      const script=i.toString(16).repeat(64);
      ids['online'+i]=script;
      return {step:6+i,rep:i+1,rank:30+i,pool:923+i,script,won:true,direct:false};
    });
    const path=[{step:1,pool:7,rank:0,axes:[2]},{step:2,pool:89,rank:0,axes:[0,4]},
                {step:6,pool:923,rank:30,axes:[3,4]}];
    origins.points.push({team,finalists,path,winner:'online0'});
    doc.points.push({team,pick:{tag:'online0',ids},review:{arms:{best:{script:ids.online0}}}});
  }
  page.originDoc=doc;page.traceDoc=origins;
  const valid=()=>run('localStudy.verifyOrigins(traceDoc,originDoc)');
  assert.equal(valid(),true);
  for(const corrupt of [p=>p.finalists[0].script='different',p=>p.path[0].rank=1,
       p=>p.path[1].pool=1000,p=>p.path[2].step++,p=>p.path[2].rank++,p=>p.path[2].axes=[3,3],
       p=>p.finalists[2].rank=97,p=>p.finalists[0].pool=30,p=>p.winner='online1']){
    const v=JSON.parse(JSON.stringify(origins));
    corrupt(v.points[1]);page.traceDoc=v;
    assert.equal(valid(),false);
  }
  page.traceDoc={...origins,samples:1};
  assert.equal(valid(),false);
});
