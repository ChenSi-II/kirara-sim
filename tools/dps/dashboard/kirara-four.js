'use strict';
// Four gold has its own independent measurements, separate from the ladder.
const fourStudy=(()=>{
const ids=['oracle','lily','prism','spell','scroll','bloom','fable'];
const counts=[7,21,21,21,35,21,35];
const stages=['4 金深搜','逐种分配','4 金复核'];
const title=k=>teams[k].title.split(' · ').at(-1);
const validN=n=>Number.isSafeInteger(n)&&n>=0;
const attr=s=>stats[s]||({'pyro%':'火伤','hydro%':'水伤','anemo%':'风伤','cryo%':'冰伤'}[s])||s;
const decimal=(x,n=2)=>Number(x.toFixed(n)).toLocaleString('zh-CN');
const relative=x=>sign(x)+(x*100).toFixed(2)+'%';
const tone=(x,h=0)=>x>h?'gain':x< -h?'loss':'flat';
function progress(d,ts){
  if(!d||d.gold!==4||!Array.isArray(d.rows)||d.rows.length!==ids.length||
     !Array.isArray(d.published)||d.published.length!==2||!d.published.every(validN))return null;
  const rows=[],byTeam=new Map(),active=[],tally=[0,0,0];
  let samples=0,splits=0;
  for(const [i,item] of d.rows.entries()){
    if(item?.length!==4||item[0]!==ids[i])return null;
    const [team,...data]=item;
    const row={team,step:-1,at:0,samples:0};
    for(const [j,o] of data.entries()){
      if(o==null)continue;
      if(!Array.isArray(o)||o.length!==7||!o.every(validN))return null;
      const [done,total,epoch,limit,runs,at,finished]=o;
      if(!total||!limit||done>total||epoch>limit||finished>1||at>ts+2||
         finished&&done!==total||j>0&&!data[j-1]?.[6]||
         !j&&(total!==32768||limit!==64)||j===1&&total!==counts[i])return null;
      Object.assign(row,{step:j,done,total,epoch,limit,at,finished});
      samples+=runs;row.samples+=runs;
      if(j===1)splits+=done;
      tally[j]+=finished;
    }
    if(row.step>=0&&!row.finished&&ts-row.at<140)active.push(row);
    rows.push(row);byTeam.set(team,row);
  }
  return {rows,byTeam,active,tally,splits,samples,published:d.published};
}
function current(){
  return !enabled('four')||typeof workload==='undefined'||!workload?null:progress(workload.four,workload.ts);
}
function live(){
  const trial=typeof localStudy!=='undefined'&&localStudy.live();
  if(trial)return trial;
  const v=current();
  if(!v||offline||now()-workload.ts>65)return null;
  const active=v.active.filter(r=>now()-r.at<140);
  if(!active.length)return null;
  const phase=Math.min(...active.map(r=>r.step));
  const workers=active.slice(0,3).map(r=>({team:r.team,gold:4,step:'focus4'}));
  return {type:'done',count:v.tally[phase],total:7,workers,background:true,isActive:true,label:stages[phase]};
}
function ribbon(v){
  if(!v)return '';
  const active=v.active.filter(r=>!offline&&now()-r.at<140);
  const lead=active[0],ready=v.published[1]||v.published[0];
  const desc=lead?(title(lead.team)+' · '+(lead.step===0?(lead.epoch===lead.limit?'复筛中':lead.epoch+' / 64 代'):lead.step===1?lead.done+' / '+lead.total+' 种':'同金复核')):
    v.tally[2]===7?'逐种分配已复核':v.tally[0]===7?'七队深搜完成':'查看进度';
  return `<button class="fourBand" data-four="">
    <span><b>4 金专场</b><span>${desc}</span></span><strong>${ready?'看成绩':'看进度'} ${icon('right',13)}</strong></button>`;
}
function pills(v){
  return [['深搜',v.tally[0],7],['分配实测',v.splits,161],['复核',v.tally[2],7]].map(x=>workMeter(...x)).join('');
}
function queue(v){
  const desc=r=>r.step<0?'待计算':r.finished?['深搜完成','分配完成','复核完成'][r.step]:
    r.step===0?(r.epoch===64?'复筛中':r.epoch+' / 64 代'):r.step===1?r.done+' / '+r.total+' 种':'复核 '+r.done+'/'+r.total;
  return `<div class="fourQueue"><div class="split"><b>4 金 · 七队实测</b><small>${fmt(v.samples)} 场</small></div>
   <div class="fourMeters">${pills(v)}</div>
   ${v.rows.map(r=>`<button data-result="${r.team}" data-g="4">
    <span><b>${safe(title(r.team))}</b><small>${teams[r.team].names.slice(1,3).map(nameOf).map(safe).join(' · ')}</small></span>
    <span><b>${desc(r)}</b><small>${r.samples?fmt(r.samples)+' 场':'—'}</small></span>${icon('right',13)}</button>`).join('')}
   <p>每队初筛 32,768 套，继续复筛候选。按角色命座和限定武器精炼拆成 161 种分配，每种另测 512 套。只统计此处显示的三个步骤。</p></div>`;
}
const baseline={original:'第三轮',guided:'画像搜索',tune:'旧深搜',deep:'64 代深搜',best:'分配复核',incumbent:'上次首选'};
const version='four-focus-1';
function validate(d,meta,roster){
  if(!d||d.version!==version||d.gold!==4||d.n!==2048||d.replay<4||
     d.engine!==meta.engine||d.seedSpace!==meta.seedSpace||!['deep','review'].includes(d.kind)||
     d.points?.length!==7||!validN(d.at)||!validN(d.samples))return false;
  let total=0;
  const seen=new Set();
  for(const p of d.points){
    const k=p.team,t=roster[k],a=p.arms;
    if(!ids.includes(k)||seen.has(k)||!t||t.names[0]!=='yanfei'||!t.names.includes('nicole')||
      !validN(p.seed)||!validN(p.at)||p.at>d.at||p.gold!==4||p.work?.rounds!==64||
      p.work.stages?.[0]?.[0]!==32768||p.work.stages?.[0]?.[2]!==20||p.work.scored!==65536||
      p.work.stages?.length!==4||p.work.stages.some(([n,c,w])=>!validN(n)||!validN(c)||!validN(w)||c>n||w>n)||
      !a?.original||!a.guided||!a.deep||!!a.tune!==['oracle','prism'].includes(k))return false;
    seen.add(k);
    const costs=new Set();
    const unique=new Set();
    for(const [choice,r] of Object.entries(a)){
      if(r.n!==2048||!Number.isFinite(r.mean)||r.mean<=0||!(r.half>=0)||r.units?.length!==4||
         Math.abs(r.mean-r.units.reduce((a,b)=>a+b,0))>.005||r.units.some(v=>!Number.isFinite(v)||v<0)||
         !/^[a-f0-9]{64}$/.test(r.script)||!r.field||!r.order||r.order.length<4||
         new Set(r.order).size!==4||!r.order.every(i=>validN(i)&&i<4)||
         ![r.q,r.e,r.double,r.hits,r.full,r.eligible,r.vapes,r.follow,r.followVape,r.charges].every(validN)||
         r.double>r.q||r.vapes>r.eligible||r.eligible>r.hits||r.follow>r.double||r.full>r.charges||
         !(r.charge>0&&r.eye>=0&&r.charge+r.eye<=r.units[0]+.003)||r.members?.length!==4||
         r.payment?.length!==8||!r.payment.every(validN)||r.payment.reduce((a,b)=>a+b,0)!==4)return false;
      for(const [i,b] of r.members.entries()){
        const [c,w,ref,set,mains,rolls,l]=b;
        if(!validN(c)||c>6||!d.gear[w]||!d.sets[set]||!validN(ref)||ref<1||ref>5||l!==90||
           mains.length!==3||!rolls.length||!rolls.every(([id,n])=>id&&validN(n)&&n>0)||
           (r.payment[2*i]===0?c!==6:r.payment[2*i]!==c+1)||r.payment[2*i+1]&&r.payment[2*i+1]!==ref)return false;
      }
      unique.add(r.script);
      if(choice.startsWith('split'))costs.add(r.payment.join(','));
    }
    const main=d.kind==='review'?'best':'deep';
    if(!a[main]||d.kind==='review'&&(costs.size!==counts[ids.indexOf(k)]||p.splits?.length!==costs.size||
        !p.splits.every(tag=>a[tag]&&tag.startsWith('split'))||p.splits[0]!==p.pick||a[p.pick]?.script!==a.best.script))return false;
    for(const [tag,v] of Object.entries(a)){
      if(tag===main)continue;
      const pair=p.changes[tag];
      if(!pair||pair.length!==3||!pair.every(Number.isFinite)||pair[1]<0||
         Math.abs(a[main].mean-v.mean-pair[0])>.003||Math.abs(a[main].mean/v.mean-1-pair[2])>1e-7)return false;
    }
    if(p.samples!==unique.size*d.n)return false;
    total+=p.samples;
  }
  return d.samples===total;
}
// Only validated publications are remembered. A revisit compares exact
// script IDs inside *one* paired report, never historic rounded means.
const visitKey='kirara.four.visit.1';
const cache=new Map();
let recent,featured;
const anchor=d=>d.kind==='review'?'best':'deep';
const inFocus=()=>enabled('four')&&S.view==='board'&&S.gold===4&&ids.includes(S.team)&&
  S.phase==null&&!S.alt&&S.mode==='exact'&&!S.compare.length;
function recalled(){
  try{
    const v=JSON.parse(localStorage.getItem(visitKey));
    if(v&&v.start===index.begin&&v.space===index.meta.seedSpace&&v.engine===index.meta.engine&&
       validN(v.at)&&['review','deep','local'].includes(v.kind)&&ids.every(k=>/^[a-f0-9]{64}$/.test(v.ids?.[k])))
      return v;
  }catch{}
  return null;
}
function snapshot(d){
  return {start:index.begin,space:index.meta.seedSpace,engine:index.meta.engine,at:d.at,kind:d.local?'local':d.kind,
    ids:Object.fromEntries(d.points.map(p=>[p.team,p.arms[anchor(d)].script]))};
}
function diff(d,prior){
  if(!prior||prior.at>d.at)return null;
  let gains=0,losses=0,same=0,noise=0,unknown=0;
  const rows=d.points.map(p=>{
    const ref=prior.ids[p.team],v=p.arms[anchor(d)];
    if(v.script===ref){same++;return [p.team,'same',0,0,0]}
    const tag=Object.keys(p.arms).find(k=>p.arms[k].script===ref);
    if(!tag||!p.changes[tag]){unknown++;return [p.team,'unknown',0,0,0]}
    const [x,h,r]=p.changes[tag];
    if(x>h)gains++;else if(x< -h)losses++;else noise++;
    return [p.team,tone(x,h),x,h,r];
  });
  return {rows,gains,losses,same,noise,unknown,changed:same<7||prior.kind!==(d.local?'local':d.kind)};
}
function remember(d){
  if(!d||offline||document.hidden||!enabled('four'))return;
  if(recent===undefined)recent=recalled();
  const last=recalled();
  if(last&&last.at>=d.at)return;
  try{localStorage.setItem(visitKey,JSON.stringify(snapshot(d)))}catch{}
}
function revisit(){
  recent=recalled()??recent;
  if(featured)remember(featured);
}
function differences(d){
  // A shared URL can finish validating before the heartbeat preload.
  // Capture the prior script IDs before the preload can advance storage.
  if(recent===undefined)recent=recalled();
  const info=diff(d,recent);
  if(!info?.changed)return '';
  return `<details class="fMethod fSince" open><summary>自上次查看 4 金以来 · ${info.gains} 队提升</summary>
    <div class="fDelta">${info.rows.map(([k,t,x,h,r])=>`<div>
    <span>${safe(title(k))}</span>
    ${t==='same'||t==='unknown'?`<small>${t==='same'?'同一方案':'缺少同批对照'}</small><b>—</b>`:
     `<b class="${t}">${signed(x)} ± ${fmt(h)}</b><b class="${t}">${relative(r)}</b>`}</div>`).join('')}</div>
    <p>上次查看的是${recent.kind==='deep'?'64 代深搜':recent.kind==='local'?'局部优化':'分配复核'}。旧方案在这次的同一批种子上重测，灰色差值在波动内。</p></details>`;
}
function cached(name,at,accept){
  const id=name+'@'+at;
  if(!cache.has(id))cache.set(id,getJSON(name,at).then(doc=>{
    if(!accept(doc))throw Error('verification failed');
    return doc;
  }).catch(err=>{cache.delete(id);throw err}));
  return cache.get(id);
}
async function loadReport(kind,v,latest=true){
  const review=kind==='review',at=v?.published[+review]||0;
  const found=await cached(review?'four-review':'four',at||index.meta.seedSpace,d=>
    validate(d,index.meta,teams)&&d.kind===kind&&(!at||d.at===at));
  if(review&&latest&&enabled('localResult')&&typeof localStudy!=='undefined'){
    try{return await localStudy.latest(found)}catch{return found}
  }
  return found;
}
function checkPair(d,review){
  if(!d||d.version!=='four-cross-1'||d.n!==1024||d.gold!==4||d.engine!==review.engine||
     d.seedSpace!==review.seedSpace||d.replay<4||d.points?.length!==7||
     new Set(d.points.map(p=>p.team)).size!==7)return false;
  let n=0;
  for(const p of d.points){
    const q=review.points.find(v=>v.team===p.team);
    const a=p.arms;
    if(!q||p.n!==d.n||p.gold!==4||!validN(p.seed)||p.seed===q.seed||q.arms.best.script!==p.baseline||
       q.arms.guided.script!==p.old||!validN(p.active)||p.active>7||p.labels?.length!==8||
       !a?.base||a['e'+p.active]?.id!==a.base.id||!a.guided||!a.newGear||!a.newMoves||
       !a.az||!a.two||!p.labels.every((s,i)=>typeof s==='string'&&a['e'+i])||
       p.samples!==new Set(Object.values(a).map(r=>r.id)).size*p.n)return false;
    for(const r of Object.values(a)){
      if(r.n!==d.n||!Number.isFinite(r.mean)||r.mean<=0||!Array.isArray(r.delta)||r.delta.length!==3||
         !r.delta.every(Number.isFinite)||r.delta[1]<0||Math.abs(r.mean-a.base.mean-r.delta[0])>.003||
         Math.abs(r.mean/a.base.mean-1-r.delta[2])>1e-7||!validN(r.q)||!validN(r.double)||r.double>r.q||
         !/^[0-9a-f]{64}$/.test(r.id))return false;
    }
    const expect={total:a.base.mean-a.guided.mean,gearOnly:a.newGear.mean-a.guided.mean,
      movesOnly:a.newMoves.mean-a.guided.mean,interaction:a.base.mean-a.newGear.mean-a.newMoves.mean+a.guided.mean};
    expect.gear=expect.gearOnly+expect.interaction/2;
    expect.moves=expect.movesOnly+expect.interaction/2;
    for(const [name,x] of Object.entries(expect)){
      const r=p.factors?.[name];
      if(!r||!Number.isFinite(r[0])||!Number.isFinite(r[1])||r[1]<0||Math.abs(x-r[0])>.004)return false;
    }
    n+=p.samples;
  }
  return n===d.samples;
}
async function controlsFor(d){
  if(!enabled('fourCross')||d.kind!=='review')return;
  const previous=d.local?localStudy.previous():d;
  const base=await cached('four-cross',previous.at,x=>checkPair(x,previous));
  return d.local?localStudy.supplement(base):base;
}
function recordLine(value,title,extra=''){
  const [x,h]=value;
  return `<div><span>${safe(title)}</span><b class="${tone(x,h)}">${signed(x)} ± ${fmt(h)}</b>${extra}</div>`;
}
function compareBox(d,k,data){
  const p=data?.points.find(q=>q.team===k);
  if(!p||d.kind!=='review')return '';
  const a=p.arms,f=p.factors;
  const pair=([tag,name])=>recordLine(a[tag].delta,name,`<small>${decimal(a[tag].double/p.n)}</small>`);
  const count=decimal(a.base.double/p.n);
  const detail=Object.entries({noStop:'取消收手条件',spear:'萍末换回旧枪',sword:'行秋换回旧剑',both:'两把西风都换回',five:'战技改为 5 球'}).filter(([tag])=>a[tag]);
  const follow=p.labels.map((s,i)=>['e'+i,(i===p.active?'✓ ':'')+s]);
  return `<section class="fChecks"><div class="split"><b>提升来自哪里</b><small>4 金首选 · 1,024 对</small></div>
    <p>固定${safe(title(k))}的画像搜索方案，每次只改一项，再把两项一起改。</p>
    <div class="fAttribution">${[['gearOnly','只换配装'],['movesOnly','只换手法'],['total','两项一起换']].map(([tag,name])=>recordLine(f[tag],name)).join('')}</div>
    <details><summary>配装与手法的配合 <b>${signed(f.interaction[0])} DPS</b></summary>
      <p>配合效果 = 两项一起换的增量 − 单换配装的增量 − 单换手法的增量。将它平分给两项，可得配装 ${signed(f.gear[0])}、手法 ${signed(f.moves[0])}。配装包括四人命座、武器和圣遗物。</p></details>
    <h4>改动首选手法后</h4>
    <div class="fControl"><div><span>条件</span><span>较首选 DPS</span><span>双 E / 场</span></div>
    <div><span>首选</span><b>${fmt(a.base.mean)} DPS</b><small>${count}</small></div>
    ${[['e0','不插第二次 E'],['az','同段数全 AZ'],['two','同段数全 2AZ']].map(pair).join('')}
    </div>
    <details><summary>展开 8 种第二次 E 策略</summary>
      <div class="fControl">${follow.map(pair).join('')}</div>
      <p>✓ 标记首选。双 E 统计一次 Q 内两次 E 都命中的次数。程序先检查冷却与大招余时，设置了动作也可能没有打出来。</p></details>
    ${detail.length?`<details><summary>${a.spear?'西风武器、收手和产球':'4 球与 5 球'}对照</summary><div class="fControl">${detail.map(pair).join('')}</div>
       <p>只改指定条件。${a.spear?'换回画像案的萍末、行秋武器时保留首选圣遗物。':''}战技的假设只涉及队中的萍末或青枰。</p></details>`:''}
    <small>AZ 是普攻一次接重击，2AZ 是两次普攻接重击。保持开场、段数和收尾条件，实际用时会变。以上另用 1,024 组种子复测，± 表示差值的 95% 区间半宽。结果只对应这套首选。</small>
    <button class="learnLink" data-cross-file><span>${icon('download',14)} 七队对照实验</span><b>CSV</b></button></section>`;
}
function controlsSheet(d){
  const out=[['队伍','金数','实验','说明','均值','DPS 差','差值半宽','相对变化','场均 Q','场均 Q 内双 E','每组场数','起始种子','脚本摘要']];
  const names={base:'首选',guided:'画像搜索',newGear:'只换配装',newMoves:'只换手法',az:'同段数全 AZ',two:'同段数全 2AZ',
    noStop:'取消收手条件',spear:'萍末换回旧枪',sword:'行秋换回旧剑',both:'两把西风都换回',five:'战技 5 球'};
  for(const p of d.points){
    for(const [k,r] of Object.entries(p.arms))out.push([teams[p.team].title,4,'较首选',
      names[k]||p.labels[+k.slice(1)],r.mean,...r.delta,r.q/r.n,r.double/r.n,r.n,p.seed,r.id]);
    for(const [k,v] of Object.entries(p.factors))out.push([teams[p.team].title,4,'较画像搜索',
      ({total:'总变化',gearOnly:'只换配装',movesOnly:'只换手法',gearLast:'先换手法再换配装的后一步',movesLast:'先换配装再换手法的后一步',
        interaction:'配合效果',gear:'配装分摊',moves:'手法分摊'})[k],'',...v.slice(0,3),'','',p.n,p.seed,'']);
  }
  return out;
}
// Navigation can show the dedicated result. The historic main curve, budgets
// under a cap and all cross-team comparisons keep their original data.
function score(team,gold){
  if(!featured||featured.kind!=='review'||gold!==4||!enabled('four')||S.view!=='board'||
     S.mode!=='exact'||S.alt||S.phase!=null||S.compare.length)return null;
  return featured.points.find(p=>p.team===team)?.arms.best.mean??null;
}
function feed(page){
  if(!featured?.local||!enabled('localResult')||!['runs','changes','rank'].includes(page))return '';
  if(page==='rank'){
    if(S.gold!==4||S.mode!=='exact')return '';
    return `<button class="learnLink fRankLink" data-four="${ids.includes(S.team)?S.team:'oracle'}"><span>${icon('chart',15)} 烟绯 × 尼可 · 4 金专场</span><b>七队复测 ${icon('right',14)}</b></button>`;
  }
  const fresh=page==='changes'?diff(featured,recent):null;
  const changed=!!fresh?.changed;
  const items=changed?fresh.rows.filter(q=>q[1]!=='same'):featured.points.filter(p=>p.local).map(p=>{
    const [x,h,r]=p.changes.incumbent;
    return [p.team,tone(x,h),x,h,r];
  });
  const rowOf=k=>featured.points.find(p=>p.team===k);
  const stampAt=stamp(featured.at).slice(0,-3);
  const headline=changed?'上次查看后 · '+fresh.gains+' 队提升':'最新复测 · 烟绯 × 尼可';
  const note=changed?'同种子重测，另有 '+fresh.same+' 队沿用上次方案。':
      (fresh?'上次查看后暂无新结果。':'')+'本轮只重搜星谕和莲灯，增幅相对上一套 4 金首选。';
  return `<section class="fFeed">
    <div class="split"><strong><em>4 金</em> ${headline}</strong><small>${stampAt}</small></div>
    <div class="fFeedRows">${items.sort((a,b)=>rowOf(b[0]).at-rowOf(a[0]).at).map(([k,t,x,h,r])=>{
      const p=rowOf(k),team=teams[k];
      return `<button data-four="${k}" data-four-plan="best">
       <span><b>${safe(title(k))}</b><small>${team.names.slice(1,3).map(nameOf).map(safe).join(' · ')}</small></span>
       <span><b>${fmt(p.arms.best.mean)}</b><small>${stamp(p.at).slice(-8,-3)} 复测</small></span>
       <span class="${t}">${t==='unknown'?'<small>缺少对照</small>':`<b>${relative(r)}</b><small>${signed(x)} ± ${fmt(h)}</small>`}</span>
       ${icon('right',13)}</button>`;
    }).join('')}</div>
    <p>${note}</p>
    <div class="fActions"><button data-four="">七队对比 ${icon('right',13)}</button>
    <button data-local-trial>网络与直接筛选 ${icon('right',13)}</button>
    ${page==='runs'?'<button data-queue="nicole">训练记录 '+icon('right',13)+'</button>':''}</div></section>`;
}
function syncFeed(){
  const el=$('#fourUpdates');
  if(!el||el.matches(':active')||el.contains(document.activeElement))return;
  const text=feed(S.view);
  if(el.renderedValue!==text){
    el.innerHTML=text;
    el.hidden=!text;
    el.renderedValue=text;
  }
}
function overview(v){
  const d=featured;
  if(!d||!v||S.view!=='board'||d.kind!=='review')return '';
  const change=diff(d,recent);
  const leader=d.points.reduce((a,b)=>a.arms.best.mean>b.arms.best.mean?a:b);
  const score=leader.arms.best.mean;
  const since=change?.changed;
  const header=since?'上次查看 4 金后': '烟绯 × 尼可';
  const line=since?`${change.gains} 队提高 · ${change.same} 队沿用`:
    `7 队 · ${v.splits} 种分配`;
  const extra=since?`查看变化`:'七队对比';
  return `<div class="fNow"><button class="fourBand" data-four="${ids.includes(S.team)?S.team:'oracle'}">
    <span><b>4 金</b><span><strong>${header}</strong><small>${line}</small></span></span>
    <span class="fLead"><span><strong>${safe(title(leader.team))} ${fmt(score)}</strong><small>${extra} ${icon('right',12)}</small></span></span>
    </button>
    <div class="fLinks"><button data-act="weaponTest">法器实测</button>
    <button data-frontier="">画像搜索</button>
    <button data-tempo="">网络评测</button><button data-queue="nicole">训练记录</button></div>
    ${typeof localStudy!=='undefined'?localStudy.panel():''}</div>`;
}
function highlight(d,k){
  const p=d.points.find(q=>q.team===k);
  if(!p)return '';
  const main=anchor(d),r=p.arms[main],t=teams[k],review=main==='best';
  const [x,h,y]=p.changes.guided;
  const alternatives=review?p.splits.length:0;
  return `<div class="fHero">
    <div class="split fTitle"><strong>${safe(t.title)} <em>4 金${p.local?'新首选':review?'复核':'深搜'}</em></strong>
    <button data-four="${k}" class="textbtn">七队对比 ${icon('right',13)}</button></div>
    <div class="fScore"><div><small>120 秒 DPS · ${fmt(r.n)} 场</small><b>${fmt(r.mean)} <em>± ${fmt(r.half)}</em></b></div>
    <div><small>比画像搜索</small><b class="${tone(x,h)}">${relative(y)}</b><span>${signed(x)} ± ${fmt(h)}</span></div></div>
    <button class="fPeople" data-four="${k}" data-four-plan="${main}" aria-label="查看本队四人配装和手法">
    ${r.members.map(([c,w,ref],i)=>`<span><span>${avatar(t.names[i],23)}<b>${safe(nameOf(t.names[i]))}</b>
      <i>${c}命</i></span><span>${safe(d.gear[w])} <em class="${r.payment[2*i+1]?'paid':''}">精${ref}</em></span></span>`).join('')}
    </button>
    <button class="fExplore fInline" data-four="${k}" data-four-plan="${main}"><span>${icon('layers',15)} 配装与手法</span><b>${alternatives?alternatives+' 种同金分配':'方案对照'} ${icon('right',13)}</b></button>
    </div><div class="fLine"><span>逐金主榜</span><small>沿用第三轮数据，与 4 金复核分列</small></div>`;
}
function syncPanel(){
  const node=$('#focusFour');
  if(!node)return;
  const key=featured&&inFocus()?S.team+'@'+featured.at:'';
  if(key===(node.dataset.key||''))return;
  node.dataset.key=key;
  node.innerHTML=key?highlight(featured,S.team):'';
  node.hidden=!key;
}
function addCount(v){
  // The server's review ledger already includes both its race and validation.
  // Add only the 64-generation holdout and the independent interventions.
  if(!v)return 0;
  return (details4&&v.published[1]===details4.at?details4.samples:v.samples)+
    (typeof localStudy==='undefined'?0:localStudy.total());
}
async function preload(v){
  if(!v||!v.published.some(Boolean))return;
  try {
    if(typeof localStudy!=='undefined')localStudy.refresh();
    loadOverview(v).catch(()=>{});
    const kind=v.published[1]?'review':'deep';
    const d=await loadReport(kind,v);
    if(featured&&featured.at>d.at)return;
    const fresh=d!==featured;
    featured=d;
    remember(d);
    syncPanel();
    if(fresh){
      drawHero();refreshWork();drawDigest();
      if(S.view==='board'&&$('#teamList')){teamList(true);updatePicker()}
    }
  }catch{/* The ladder is independent and remains usable. */}
}
let details4;
function checkOverview(o,meta,v){
  if(!o||o.version!=='four-public-1'||o.gold!==4||o.engine!==meta.engine||o.seedSpace!==meta.seedSpace||
     ![o.samples,o.deepAt,o.at,o.deep,o.review,o.cross].every(validN)||o.at<o.deepAt||
     o.at!==v.published[1]||o.deepAt!==v.published[0]||o.rows?.length!==7||!o.assets||
     new Set(o.rows.map(r=>r.team)).size!==7)return false;
  let rolling=0,review=0,deep=0,cross=0;
  for(const r of o.rows){
    const code=r.team;
    if(!ids.includes(code)||!(/^[0-9a-f]{64}$/).test(o.assets[code])||
       ![r.search,r.cover,r.race,r.verify,r.deep,r.cross,r.count].every(validN)||
       r.count!==counts[ids.indexOf(code)]||r.cover!==r.count*2816||
       r.verify%2048||r.cross%1024||r.deep%2048)return false;
    rolling+=r.search+r.cover+r.race+r.verify;
    review+=r.verify;deep+=r.deep;cross+=r.cross;
  }
  return review===o.review&&deep===o.deep&&cross===o.cross&&rolling+deep+cross===o.samples;
}
function accounting(d){
  if(!details4)return '';
  const o=details4;
  const stages=[['64 代深搜','search'],['深搜复测','deep'],['分配实测','cover'],['分配筛选','race'],['独立复测','verify'],['手法与配装对照','cross']];
  const extra=d?.local?localStudy.total():0;
  const breakdown=d?.local?localStudy.factorCost():0;
  return `<details class="fMethod"><summary>4 金共 ${fmt(o.samples+extra)} 场 · 查看明细</summary>
     <div class="fAttribution">${stages.map(([name,key])=>`<div><span>${name}</span><b>${fmt(o.rows.reduce((s,r)=>s+r[key],0))} 场</b></div>`).join('')}${extra?`<div><span>局部优化与复测</span><b>${fmt(extra-breakdown)} 场</b></div>`:''}${breakdown?`<div><span>四项改动拆分</span><b>${fmt(breakdown)} 场</b></div>`:''}</div>
     <p>相同脚本在同批复测中只计一次。复现核对与模型预测不计入场次。</p></details>`;
}
async function loadOverview(v){
  if(!v||!v.published[1]||!enabled('fourCodes'))return;
  const o=await cached('four-overview',v.published[1],d=>checkOverview(d,index.meta,v));
  if(o!==details4){details4=o;drawHero()}
}
function codeLinks(){
  if(!enabled('fourCodes'))return '';
  return `<div class="fSave"><button data-four-code="view">${icon('code',15)} 实测脚本</button>
    <button data-four-code="copy">${icon('copy',15)} 复制</button>
    <button data-four-code="save">${icon('download',15)} 下载</button></div>
    <div id="fourScript" hidden></div>`;
}
async function readCode(team,fp){
  const id=details4?.assets?.[team]||index.meta.seedSpace;
  const inline=enabled('localResult')&&typeof localStudy!=='undefined'&&localStudy.source(team,fp);
  const scripts=inline?null:await cached('four-scripts-'+team,id,d=>d.team===team&&d.engine===index.meta.engine&&
    d.gold===4&&d.n===2048&&validN(d.seed)&&d.codes&&(!details4||d.at===details4.at));
  const body=inline||scripts.codes[fp];
  if(typeof body!=='string'||!body.startsWith('options iteration=2048 duration=120 swap_delay=12 hitlag=true;\n')||
     !body.includes('energy every interval=360,361 amount=1;')||body.length>80000||!crypto.subtle)
    throw Error('source unavailable');
  const key=body.replace('iteration=2048 ','iteration=1 ');
  const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(key)));
  if([...bytes].map(v=>v.toString(16).padStart(2,'0')).join('')!==fp)throw Error('different trial');
  return body;
}
async function scriptAction(p,tag,action){
  const host=$('#fourScript');
  if(!host||!Object.hasOwn(p.arms,tag))return;
  if(action==='view'&&host.childElementCount){host.hidden=!host.hidden;return}
  try{
    const text=await readCode(p.team,p.arms[tag].script);
    if(!host.isConnected)return;
    if(action==='copy'){copy(text);return}
    if(action==='save'){saveFile(`yanfei-${p.team}-4-${tag}-120s.gcsim`,text);return}
    const pre=document.createElement('pre');
    pre.textContent=text;pre.tabIndex=0;
    const note=document.createElement('p');
    note.textContent='战斗脚本沿用 2,048 场设置。复现统计时还要在 dpsbench 中传入起始种子 '+p.seed+'。';
    host.replaceChildren(note,pre);
    host.hidden=false;
  }catch{msg('脚本校验未通过，请刷新后再试。')}
}
const opts=(r,t)=>r.payment.map((coins,i)=>{
  const pos=i>>1;
  if(!coins)return '';
  const [c,,ref]=r.members[pos];
  return i%2?nameOf(t.names[pos])+'精'+ref:nameOf(t.names[pos])+c+'命';
}).filter(Boolean).join(' · ');
function card(doc,p,r,key){
  const t=teams[p.team],interval=p.changes[key],delta=interval?-interval[0]:0;
  return `<section class="fPlan">
    <div class="split"><b>${p.local&&key==='best'?'局部优化':baseline[key]||'同金分配'}</b><b>${fmt(r.mean)} DPS</b></div>
    <small>均值 ± ${fmt(r.half)}${!interval?'':r.script===(p.arms.best||p.arms.deep).script?' · 与首选相同':' · 比首选 '+signed(delta)+' ± '+fmt(interval[1])+' DPS'}</small>
    ${r.members.map(([c,w,ref,set,mains,rolls],i)=>`<details class="fMember"><summary>
     <span>${avatar(t.names[i],24)}<b>${safe(nameOf(t.names[i]))}</b><b class="fCons">${c}命</b></span>
     <span>${safe(doc.gear[w])} <b>精${ref}</b>${icon('down',13)}</span></summary>
     <div><b>${r.payment[2*i]+r.payment[2*i+1]} 金 · 90 级</b>　${fmt(r.units[i])} DPS</div>
     ${['carpio','jiegui'].includes(w)?'<div>7.3.50 预览长柄 · '+safe(w)+'</div>':''}
     <div>${safe(doc.sets[set])} · ${mains.map(x=>safe(attr(x))).join(' / ')}</div>
     <div>${rolls.map(([x,n])=>safe(attr(x))+' '+n).join(' · ')}</div></details>`).join('')}
     <p class="fOrder">${r.order.map(i=>safe(nameOf(t.names[i]))).join(' → ')}</p><p>${safe(r.field)}</p>
     <div class="fMeasures">
       ${[['烟绯 DPS',fmt(r.units[0])],['重击本体',fmt(r.charge)],['灼眼',fmt(r.eye)],
       ['烟绯占比',pct(r.units[0]/r.mean)],['重击占个人',pct(r.charge/r.units[0])],['含灼眼占个人',pct((r.charge+r.eye)/r.units[0])],
       ['场均 Q',decimal(r.q/r.n)],['重击命中',decimal(r.hits/r.n)],['重击蒸发',r.eligible?pct(r.vapes/r.eligible):'—'],
       ['场均 E',decimal(r.e/r.n)],['Q 内双 E',decimal(r.double/r.n)],['暴击溢出',(100*r.overflow).toFixed(2)+'%']].map(([a,b])=>`<span>${a}<b>${b}</b></span>`).join('')}
     </div><details class="fCode"><summary>动作编码与脚本摘要</summary><p>${r.rotation.join(' · ')}</p><code>${r.script}</code></details>${codeLinks()}
    </section>`;
}
function changesSince(p,d){
  if(!p.local)return '';
  const a=p.arms.incumbent,b=p.arms.best;
  const shifts=b.members.map((build,i)=>{
    const [c,w,ref,set,mains,rolls]=build;
    const old=a.members[i];
    const after=new Map(rolls),before=new Map(old[5]);
    const diff=[...new Set([...after.keys(),...before.keys()])].map(key=>{
      const x=(after.get(key)||0)-(before.get(key)||0);
      return x?safe(attr(key))+' '+sign(x)+x:'';
    }).filter(Boolean);
    if(old[0]!==c)diff.push(c+'命');
    if(old[1]!==w||old[2]!==ref)diff.push(safe(d.gear[w])+' 精'+ref);
    if(old[3]!==set)diff.push(safe(d.sets[set]));
    if(mains.join()!==old[4].join())diff.push(mains.map(attr).map(safe).join('/'));
    return `<div><b>${safe(nameOf(teams[p.team].names[i]))}</b><span>${diff.join(' · ')||'配装相同'}</span><b>${signed(b.units[i]-a.units[i])}</b></div>`;
  }).join('');
  const metrics=[['烟绯占比',q=>pct(q.units[0]/q.mean)],['重击与灼眼占个人',q=>pct((q.charge+q.eye)/q.units[0])],
    ['场均 Q',q=>decimal(q.q/q.n)],['Q 内双 E / 场',q=>decimal(q.double/q.n)],['场均重击命中',q=>decimal(q.hits/q.n)],
    ['重击蒸发率',q=>q.eligible?(100*q.vapes/q.eligible).toFixed(2)+'%':'—'],
    ['平均暴击溢出',q=>(100*q.overflow).toFixed(2)+'%']];
  return `<details class="fMethod fReplace"><summary>配装、手法改了什么，各提升多少</summary>
    <div class="fDifference"><div><span>队员</span><span>配装与词条增减</span><span>个人 DPS 差</span></div>${shifts}</div>
    <div class="fControl"><div><span>烟绯</span><span>上次首选</span><span>新首选</span></div>
    ${metrics.map(([label,op])=>`<div><span>${label}</span><b>${op(a)}</b><b>${op(b)}</b></div>`).join('')}</div>
    <p>个人 DPS 差包含队友增益、手法和反应的共同影响。暴击溢出按可暴击伤害加权，列出超过 100% 的平均部分。</p>
    ${localStudy.attribution(p.team)}
    <p><b>原手法</b>　${safe(a.field)}</p><p><b>新手法</b>　${safe(b.field)}</p></details>`;
}
function report(d,k,choice,compare='guided'){
  const p=d.points.find(q=>q.team===k),t=teams[k],review=d.kind==='review';
  const main=review?'best':'deep',base=p.changes[compare]&&baseline[compare]?compare:'guided',v=p.arms[main],w=p.work;
  const cases=[main,...Object.keys(p.arms).filter(b=>b!==main&&baseline[b]),...(p.splits||[])];
  const tag=cases.includes(choice)?choice:main;
  const table=[...d.points].sort((x,y)=>y.arms[main].mean-x.arms[main].mean);
  return `<div class="split"><b>${d.local?'4 金首选':review?'逐种分配复核':'64 代深搜'} · 每套 2,048 场</b><button class="textbtn" data-four-copy>${icon('share',14)} 分享</button></div>
   ${review&&(d.local||!enabled('localResult'))?differences(d):''}
    <div class="fBasis" aria-label="选择提升基准">${(review?['original','guided','deep']:['original','guided']).map(tag=>`<button data-four-base="${tag}" aria-pressed="${base===tag}">比${baseline[tag]}</button>`).join('')}</div>
    <div class="fRanks"><div><span>烟绯 × 尼可</span><span>4 金 DPS</span><span>比${baseline[base]}</span></div>
    ${table.map((row,i)=>{
      const q=row.arms[main],[change,h,ratio]=row.changes[base];
      return `<button data-four-team="${row.team}" aria-pressed="${row.team===k}">
       <span><b>${i+1}　${safe(title(row.team))}</b><small>${teams[row.team].names.slice(1,3).map(nameOf).map(safe).join(' · ')}</small></span>
       <b>${fmt(q.mean)}</b><b class="${tone(change,h)}">${Math.abs(change)<=h&&change?'≈ ':''}${relative(ratio)}</b></button>`;
    }).join('')}</div>
    <div id="fourSelected"><div class="split"><b>${safe(title(k))} · ${fmt(v.mean)} DPS</b><small>全员 90 级</small></div>
    <div class="fDelta">${['original','tune','guided',...(review?['deep']:[]),...(p.local?['incumbent']:[])].filter(key=>p.changes[key]).map(key=>{
      const [change,h,ratio]=p.changes[key];
      return `<div><span>比${baseline[key]}</span><b class="${tone(change,h)}">${signed(change)} ± ${fmt(h)}</b><b class="${tone(change,h)}">${relative(ratio)}</b></div>`;
    }).join('')}</div>
    ${changesSince(p,d)}
    <label class="fPick"><span>查看方案</span><select id="fourPick">${cases.map(key=>`<option value="${key}" ${key===tag?'selected':''}>${safe(p.local&&key==='best'?'局部优化':baseline[key]||opts(p.arms[key],t))} · ${fmt(p.arms[key].mean)}</option>`).join('')}</select></label>
    <div id="fourArm">${card(d,p,p.arms[tag],tag)}</div></div>
    ${p.local?'<button class="learnLink" data-local-trial data-which="'+k+'"><span>同预算对照 · '+safe(title(k))+'</span><b>查看 4 次搜索 '+icon('right',13)+'</b></button>':''}
    ${review?'<div id="fourCross"></div><div id="fourAccounting"></div>':''}
    <details class="fMethod"><summary>搜索深度与复测口径</summary>
    <p>每队都把 4 金花完。深搜第一轮覆盖 ${w.stages[0][1]} 种金数分配、20 把烟绯法器。实际测量 32,768 套不同脚本，64 代。另用网络给 ${fmt(w.scored)} 套联合提案打分，预测分不算实测。</p>
    <p>初测每套 2 场，部分方案做 6 场观察。随后 ${w.stages[2][0]} 套各测 12 场，${w.stages[3][0]} 套各测 48 场。含画像共 ${fmt(w.samples)} 场。</p>
    ${review?'<p>额外按四人的角色金和武器金枚举分配，每种各测 512 套，取 24 套再筛，最后 6 套复选。也保留前几轮的候选。每种分配锁定 1 套，再用全新种子验证。分配选单按锁定时的先后排列，独立复测可能改变顺序。</p>':''}
    ${d.local?'<p>星谕、莲灯的首选已在相同分配下继续局部搜索。锁定后，两队的所有分配和历史对照均用同批新种子重测。另五队沿用逐种分配复核数据。</p>':''}
    <p>每套按 120 秒单目标复测 2,048 场。每 6 秒掉一颗 2 能量无色球，萍末和青枰普通战技暂按 4 球。差值后 ± 为配对 95% 区间半宽，≈ 表示落在波动内，未校正多重比较。蒸发率只计能附着的重击命中。</p>
    <p>同一支队使用同批种子。对照方案也会重测，所以数值与主榜及 384 场对照略有不同。本次首选独立于主榜。起始种子 ${p.seed}。</p></details>
    <button class="learnLink" data-four-file><span>${icon('download',14)} 下载七队成绩和配装</span><b>CSV</b></button>
    <button class="learnLink" data-result="${k}" data-g="4"><span>主榜 · ${safe(title(k))} 4 金</span>${icon('right',14)}</button>`;
}
function sheet(d){
  const out=[['队伍','金数','阶段','方案','编号','团队 DPS','均值半宽','首选减该案','差值半宽','首选提升比','队员','个人 DPS','等级','命座','角色金','武器','精炼','武器金','套装','主词条','副词条','烟绯重击 DPS','灼眼 DPS','场均 Q','场均 E','场均 Q 内双 E','重击蒸发率','每套验证场数','起始种子','手法','动作','脚本摘要']];
  for(const p of d.points)for(const [tag,r] of Object.entries(p.arms)){
    const [x,h,y]=p.changes[tag]||[0,0,0];
    const t=teams[p.team];
    r.members.forEach(([c,w,ref,set,mains,rolls,l],i)=>out.push([t.title,4,p.local?'local':d.kind,p.local&&tag==='best'?'局部优化':baseline[tag]||'分配',tag,r.mean,r.half,x,h,y,
       nameOf(t.names[i]),r.units[i],l,c,r.payment[i*2],d.gear[w],ref,r.payment[i*2+1],d.sets[set],mains.map(attr).join(' / '),
       rolls.map(([id,n])=>attr(id)+n).join(' · '),r.charge,r.eye,r.q/r.n,r.e/r.n,r.double/r.n,r.eligible?r.vapes/r.eligible:'',
       r.n,p.seed,r.field,r.rotation.join(' '),r.script]));
  }
  return out;
}
function activeLink(d){
  if(!enabled('four')||d.gold!==4||d.variant||!ids.includes(d.team))return '';
  return `<button class="learnLink fInline fFallback" data-four="${d.team}"><span>${icon('chart',15)}4 金专场 · ${safe(title(d.team))}</span><b>七队对比 ${icon('right',13)}</b></button>`;
}
function refresh(){
  const el=$('#fourLive'),v=current();
  if(!el||!v||!el.isConnected||el.matches(':active')||el.contains(document.activeElement))return;
  el.innerHTML=queue(v)+(v.published.some(Boolean)?'<button class="learnLink" data-four="">查看已出分的 4 金成绩</button>':'');
}
async function open(key='',selection='',which=''){
  if(!enabled('four'))return;
  const v=current(),review=which!=='deep'&&!!(enabled('fourReview')||v?.published[1]||which==='review');
  dialog('烟绯 × 尼可 · 4 金','<div id="fourBox" class="fPanel"></div>',true);
  const box=$('#fourBox');
  if(v&&!v.published.some(Boolean)&&!which&&!review){
    box.innerHTML='<div id="fourLive"></div>';
    refresh();return;
  }
  box.innerHTML='<p>正在核对每档实测…</p>';
  try{
    const d=await loadReport(review?'review':'deep',v,which!=='review');
    if(which==='local'&&!d.local)throw Error('local study unavailable');
    if(!validate(d,index.meta,teams)||d.kind!==(review?'review':'deep'))throw Error('unexpected data');
    if(!box.isConnected)return;
    if(d.local)remember(d);
    let team=ids.includes(key)?key:'oracle';
    let tag=selection,basis='guided',comparison=null;
    const extras=()=>{
      if(!box.isConnected||!review)return;
      const place=$('#fourCross',box);
      if(place&&!place.childElementCount&&comparison)place.innerHTML=compareBox(d,team,comparison);
      const list=$('#fourAccounting',box);
      if(list&&!list.childElementCount)list.innerHTML=accounting(d);
    };
    const draw=()=>{
      box.innerHTML=report(d,team,tag,basis)+(enabled('localResult')&&review?`<button class="learnLink" data-four="${team}" data-four-kind="${d.local?'review':'local'}">${d.local?'查看局部优化前的复核':'查看最新 4 金首选'}</button>`:'')+(review?'<button class="learnLink" data-four="'+team+'" data-four-kind="deep">查看 64 代深搜时的复测</button>':'')+
        (v?'<details class="fMethod"><summary>查看服务器进度</summary><div id="fourLive"></div></details>':'');
      extras();
      if(v)refresh();
      $('#dialogbody').scrollTop=0;
    };
    box.addEventListener('change',e=>{
      if(e.target.id!=='fourPick')return;
      tag=e.target.value;
      const p=d.points.find(q=>q.team===team);
      if(Object.hasOwn(p.arms,tag))$('#fourArm').innerHTML=card(d,p,p.arms[tag],tag);
    });
    box.addEventListener('click',e=>{
      const b=e.target.closest('button')?.dataset;
      if(!b)return;
      if(b.fourCode)scriptAction(d.points.find(q=>q.team===team),$('#fourPick').value,b.fourCode);
      if(b.fourBase&&['original','guided','deep'].includes(b.fourBase)){basis=b.fourBase;draw()}
      if(b.crossFile!=null&&comparison)saveWeaponSheet('kirara-4-gold-controls.csv',controlsSheet(comparison));
      if(b.fourTeam){team=b.fourTeam;tag='';draw();$('#fourSelected').scrollIntoView({block:'start'})}
      if(b.fourFile!=null)saveWeaponSheet('kirara-4-gold-'+(d.local?'local':d.kind)+'.csv',sheet(d));
      if(b.fourCopy!=null)copy(home()+'?'+new URLSearchParams({four:team,plan:$('#fourPick').value,round:d.local?'local':d.kind})+'#view=board&team='+team+'&g=4');
    });
    draw();
    if(review){
      loadOverview(v).then(extras).catch(()=>{});
      controlsFor(d).then(result=>{comparison=result;extras()}).catch(()=>{
        if(box.isConnected&&$('#fourCross',box))$('#fourCross',box).innerHTML='<p>暂时无法核对手法对照数据。</p>';
      });
    }
    if(selection&&$('#fourPick').value===selection)$('#fourSelected').scrollIntoView({block:'start'});
  }catch{
    if(box.isConnected)box.innerHTML='<p>暂时无法核对 4 金成绩。</p><button class="textbtn" data-four>重新读取</button>';
  }
}
return {progress,current,live,ribbon,pills,open,validate,refresh,activeLink,report,sheet,ids,counts,
        overview,preload,score,feed,syncFeed,revisit,syncPanel,addCount,diff,snapshot,recalled,remember,checkPair,checkOverview};
})();
