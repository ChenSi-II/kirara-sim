'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const file=name=>path.join(__dirname,'dashboard','kirara-'+name+'.js');
const ctx=vm.createContext({window:{}});
for(const f of ['kits','value','paths'])vm.runInContext(fs.readFileSync(file(f),'utf8'),ctx);
const {data}=ctx.window.kiraraKits;
const known=k=>k.split('+').every(n=>Object.hasOwn(data,n))&&k.split('+').includes('nicole');
const paths=ctx.window.kiraraPaths({known});
const card=ctx.window.kiraraValueCards({root:{},data});
const key='bennett+nicole+thoma';
const goals=['front','balanced','end','open'];
test('Continuous purchases require an enumerated, paired sequence',()=>{
  const progress={series:'nonrefundable-path-1',total:12,rows:[],at:1,active:[{key,i:9,n:20,phase:'refine'}]};
  assert.ok(paths.valid(progress));
  assert.ok(!paths.valid({...progress,total:8}));
  const pair=[{value:21,half:12},{value:19,half:7}];
  const row={key,routes:844,bills:441,tuned:96,selection:120512,verified:10240,
             methods:Object.fromEntries(goals.map(k=>[k,{dps:[100,121,140],steps:pair,vs:pair}]))};
  assert.ok(paths.valid({...progress,rows:[row]}));
  assert.ok(!paths.valid({...progress,rows:[row,row]}));
  row.methods.balanced.dps[0]=109;
  assert.ok(!paths.valid({...progress,rows:[row]}));
});
test('The paid weapon stays equipped and only the designated axis increments',()=>{
  const choices=Object.fromEntries(goals.map(k=>[k,{positions:[0,1,2],axes:k==='open'?[]:[1,4]}]));
  const plans=[0,1,2].map(i=>({n:2048,dps:100+i,slot:[0,1+Number(i>0),0,0,2+Number(i===2),0,0,0],
     gear:[[6,'paid',i?2:1],[6,'other',5],[i===2?2:1,'other',5],[6,'other',5]]}));
  const row={key,verified:6144,methods:Object.fromEntries(goals.map(k=>[k,{dps:[100,101,102]}]))};
  const check=()=>paths.validatePiece({key,plans,choices},row,()=>true);
  assert.ok(check());
  choices.end.axes[1]=5;
  assert.ok(!check());
  choices.end.axes[1]=4;
  plans[2].gear[0][1]='another';
  assert.ok(!check());
  plans[2].gear[0][1]='paid';
  assert.ok(check());
  plans[1].gear[0][2]=1;
  assert.ok(!check());
});
if(fs.existsSync(file('paths-data'))){
  const get=k=>JSON.parse(fs.readFileSync(file(k),'utf8'))[0];
  const doc=get('paths-data');
  test('Each route resolves, all invoices match the first step and scripts use 120 seconds',()=>{
    assert.ok(paths.valid(doc));
    const base=get('buy-data');
    for(const r of doc.rows){
      const part=get('paths-'+r.bucket+'-data');
      assert.equal(doc.source,part.source);
      assert.ok(paths.validatePiece(part,r,card.allScripts));
      assert.equal(r.methods.front.names[0],base.rows.find(p=>p.key===r.key).edges[0].name);
    }
  });
}
