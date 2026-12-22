'use strict';
// Two 4-gold local searches with a common first round, run on the server.
const localStudy=(()=>{
const teams4=['oracle','lily'];
const perRound=1408,perTeam=92;
let batch=[],loading=false,last=0;
const title=k=>teams[k].title.split(' · ').at(-1);
function valid(t,k,m){
  return !!t&&teams4.includes(k)&&t.team===k&&t.id==='local-a'&&t.gold===4&&t.version==='four-local-1'&&
    t.engine===m.engine&&t.seedSpace===m.seedSpace&&t.rounds===12&&t.starts===4&&t.total===perTeam&&
    t.perRound===perRound&&Number.isSafeInteger(t.at)&&t.at>0&&Number.isSafeInteger(t.done)&&
    t.done>=0&&t.done<=t.total&&t.samples===t.done*perRound&&
    ['direct','online','locked'].includes(t.state)&&(t.state==='locked')===(t.done===t.total);
}
function moving(t){
  return t.state!=='locked'&&!offline&&now()-t.at<120&&now()+45>=t.at;
}
function activity(){
  return batch.filter(moving);
}
function total(){
  if(publication)return result().samples+factorCost();
  return batch.reduce((s,r)=>s+r.samples,0);
}
function live(){
  const list=activity();
  if(publication||!list.length)return null;
  return {type:'done',count:batch.reduce((s,r)=>s+r.done,0),total:perTeam*2,background:true,
    workers:list.map(r=>({team:r.team,gold:4,step:'focus4'})),isActive:true,label:'4 金对照'};
}
function caption(t){
  return t.state==='locked'?'已锁定':!moving(t)?'上次记录':t.state==='online'?'网络筛选':'直接筛选';
}
function panel(){
  if(publication)return brief();
  if(!batch.length)return '';
  return `<button class="lTrial" data-local-trial><span class="lTitle"><b>${icon('activity',15)} 4 金 · 同预算对照</b><small>${fmt(total())} 场 ${icon('right',13)}</small></span>
    <span class="lMeter">${batch.map(t=>`<span><span><b>${safe(title(t.team))}</b><small>${caption(t)} · ${t.done}/${t.total}</small></span><i><i style="width:${100*t.done/t.total}%"></i></i></span>`).join('')}</span></button>`;
}
function info(){
  if(!batch.length)return '';
  return `<div class="lTrialDetail">
   <div class="split"><b>星谕与莲灯 · 恰好 4 金</b><small>120 秒单目标</small></div>
   ${batch.map(t=>`<div class="lTrialRow"><div class="split"><b>${safe(title(t.team))} · ${caption(t)}</b><span>${t.done} / ${t.total} 轮</span></div>
     <p>${fmt(t.samples)} 场 · ${stamp(t.at)} 更新</p></div>`).join('')}
   <h3>网络能否更快找到好手法</h3>
   <p>每队以分配复核首选起步，保留金数分配。每轮考察连段、第二次 E 时机、辅助动作、配装和组合改动。</p>
   <p>两组各做 4 次搜索，每次 12 轮。第一轮共用结果，所以每队实际跑 4 × 23 = 92 轮。从第二轮起，两组各生成 1,280 个候选。直接组按动作和配装类型抽取。网络组保留前 96 个，再用本次搜索中先前的实测结果训练小网络，选另 96 个。</p>
   <p>每轮 192 套各试 4 场，16 套各试 16 场，最后 4 套各试 96 场。共 1,408 场，网络打分不算模拟场次。用新种子复测锁定的方案后再公布结论。</p>
   <button class="learnLink" data-four="oracle" data-four-plan="best">星谕 · 对照起点 ${icon('right',14)}</button>
   <button class="learnLink" data-four="lily" data-four-plan="best">莲灯 · 对照起点 ${icon('right',14)}</button></div>`;
}
async function open(team=''){
  if(enabled('localResult')){
    if(publication){review(team||S.team);return}
    dialog('4 金 · 同预算对照','<div id="laneWait">正在核对复测记录…</div>',true);
    const box=$('#laneWait');
    try{
      const parent=await getJSON('four-review',index.meta.seedSpace);
      if(!fourStudy.validate(parent,index.meta,teams))throw Error('unidentified parent');
      await latest(parent);
      if(box.isConnected&&$('#modal').open)review(team||S.team);
    }catch{if(box.isConnected)box.innerHTML='<p>暂时无法核对复测记录。请稍后再试。</p>'}
    return;
  }
  dialog('4 金 · 同预算对照','<div id="lProgress">'+info()+'</div>',true);
}
async function refresh(){
  if(publication||!enabled('local')||loading||!index||offline||document.hidden||Date.now()-last<10000||
     (batch.length===2&&batch.every(v=>v.state==='locked')))return;
  last=Date.now();loading=true;
  try{
    const rows=await Promise.all(teams4.map(k=>getJSON('four-work-'+k,last)));
    if(!rows.every((t,i)=>valid(t,teams4[i],index.meta)&&t.at>=(batch[i]?.at||0)))return;
    batch=rows;
    drawHero();refreshWork();
    const host=$('#lProgress');
    if(host&&!host.matches(':active')&&!host.contains(document.activeElement))host.innerHTML=info();
  }catch{/* The review and main ladder do not depend on telemetry. */}
  finally{loading=false}
}

// A shared URL for an older review still loads the original publication.
// A new comparison must identify its exact parent and every intervention.
let publication=null,loadingReport=null;
const num=n=>Number.isSafeInteger(n)&&n>=0;
const approx=(a,b,e=.003)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=e;
const style=(x,h=0)=>x>h?'gain':x< -h?'loss':'flat';
const signedPercent=x=>sign(x)+(100*x).toFixed(2)+'%';
function verifyCurve(curve){
  if(!curve||curve.n!==1024||!num(curve.seed)||curve.records?.length!==16||
     curve.summary?.length!==4||!Number.isFinite(curve.base)||curve.base<=0)return false;
  const pair=(x,y,row)=>Array.isArray(row)&&row.length===3&&row.every(Number.isFinite)&&row[1]>=0&&
    approx(x-y,row[0])&&approx(x/y-1,row[2],2e-7);
  for(const [i,r] of curve.records.entries()){
    if(r.rep!==(i>>2)||r.round!==[1,3,6,12][i%4]||r.direct<=0||r.online<=0||
      !pair(r.direct,curve.base,r.directGain)||!pair(r.online,curve.base,r.onlineGain)||
      !pair(r.online,r.direct,r.difference)||r.round===1&&(r.onlineId!==r.directId||r.online!==r.direct))return false;
  }
  const middle=xs=>{const a=[...xs].sort((x,y)=>x-y);return (a[1]+a[2])/2};
  for(const [i,s] of curve.summary.entries()){
    const data=curve.records.filter(r=>r.round===s.round);
    if(s.round!==[1,3,6,12][i]||s.budget!==s.round*perRound||data.length!==4||
       !approx(middle(data.map(r=>r.online)),s.online)||!approx(middle(data.map(r=>r.direct)),s.direct)||
       !approx(middle(data.map(r=>r.difference[2])),s.median,1e-8)||
       !approx(data.reduce((a,r)=>a+r.difference[2],0)/4,s.average,1e-8))return false;
  }
  return true;
}
function trialSettings(r,meta){
  const s=r.settings,t=r.training,ids=r.pick?.ids,seconds=t?.seconds;
  if(s?.version!=='four-local-1'||s.engine!==meta.engine||s.seedSpace!==meta.seedSpace||
     s.team!==r.team||s.sizes?.join()!=='192,16,4'||s.race?.join()!=='4,16,96'||
     s.marks?.join()!=='1,3,6,12'||s.styles?.join()!=='direct,online'||s.shared!==96||
     s.hidden!==24||s.replicas!==2||s.epochs!==8||s.payment?.join()!==r.review.arms?.best?.payment?.join()||
     t?.replicas!==2||!num(t.width)||t.params!==(t.width+2)*24+1||
     !seconds||Object.keys(seconds).length!==8||!ids||Object.keys(ids).length!==9||ids.anchor!==s.root)return false;
  for(const row of r.curve.records.filter(q=>q.round===12))for(const method of s.styles){
    const k=method+row.rep;
    if(ids[k]!==row[method+'Id']||seconds[k]?.length!==12||
      !seconds[k].every(x=>Number.isFinite(x)&&x>0))return false;
  }
  return true;
}
function merge(d,parent,meta,roster){
  if(!d||d.version!=='four-speed-1'||d.engine!==meta.engine||d.seedSpace!==meta.seedSpace||d.gold!==4||
     !num(d.replay)||d.replay<4||!num(d.at)||d.at<parent.at||d.points?.length!==2||d.points[0].team===d.points[1].team||
     parent.kind!=='review')return null;
  const next={...parent,local:true,gear:{...parent.gear,...d.gear},sets:{...parent.sets,...d.sets},
      points:[...parent.points],at:d.at};
  let all=0;
  for(const r of d.points){
    const i=next.points.findIndex(t=>t.team===r.team);
    if(i<0||!teams4.includes(r.team)||r.gold!==4||r.review?.team!==r.team||
      r.cross?.team!==r.team||!verifyCurve(r.curve)||!trialSettings(r,meta)||r.training?.spent!==perTeam*perRound||
      r.training.perSearch!==12*perRound||r.settings?.root!==next.points[i].arms.best.script||
      r.settings.rounds!==12||r.settings.starts!==4||r.settings.gold!==4||r.settings.width!==1280||
      r.pick?.n!==512||r.pick.ids?.[r.pick.tag]!==r.review.arms?.best?.script||
      r.review.arms?.incumbent?.script!==r.settings.root||!r.review.local||
      r.cross?.baseline!==r.review.arms.best.script||r.cost?.confirm!==r.review.samples||
      r.cost.controls!==r.cross.samples||!['confirm','pick','curve','controls'].every(k=>num(r.cost[k]))||
      r.samples!==r.training.spent+Object.values(r.cost).reduce((s,n)=>s+n,0)||typeof r.script!=='string'||
      new Set([r.curve.seed,r.pick.seed,r.review.seed,r.cross.seed,next.points[i].seed]).size!==5)return null;
    for(const [tag,a] of Object.entries(next.points[i].arms)){
      if(tag!=='best'&&tag!=='split1'&&r.review.arms[tag]?.script!==a.script)return null;
    }
    if(r.review.arms.best.payment.join()!==next.points[i].arms.best.payment.join())return null;
    next.points[i]=r.review;
    all+=r.samples;
  }
  next.samples=next.points.reduce((s,p)=>s+p.samples,0);
  if(d.samples!==all||!fourStudy.validate(next,meta,roster))return null;
  return next;
}
// Compare all 16 measured means to the frozen endpoints. The producer
// averages over 24 orders; reconstruct the same effect using subset sizes.
const release='647786223e4d97592ff4dc028f65df456ddc71e1cf418c52c8ac6b5518ac330f';
function verifyFactors(doc,experiment){
  if(doc?.version!=='four-explain-1'||doc.source!==release||doc.gold!==4||doc.n!==2048||
    doc.seedSpace!==experiment.seedSpace||doc.engine!==experiment.engine||doc.replay<4||
    doc.samples!==28*2048||doc.points?.length!==2||doc.points[0]?.team===doc.points[1]?.team)return false;
  for(const p of doc.points){
    const fixed=experiment.points.find(q=>q.team===p.team)?.review;
    if(!fixed||!teams4.includes(p.team)||fixed.seed!==p.seed||p.n!==2048||p.gold!==4||
       p.samples!==14*p.n||p.orders!==24||p.axes?.length!==4||p.arms?.length!==16||
       p.average?.length!==4||p.remove?.length!==4)return false;
    const a=fixed.arms.incumbent,b=fixed.arms.best,rows=p.arms;
    const changes=a.members.flatMap((m,i)=>JSON.stringify(m)===JSON.stringify(b.members[i])?[]:[i]);
    if(changes.length!==3||changes.concat(4).join()!==p.axes.join()||a.rotation.join()===b.rotation.join()||
       rows[0].script!==a.script||rows[15].script!==b.script||new Set(rows.map(r=>r.script)).size!==16||
       !approx(a.mean,rows[0].mean)||!approx(b.mean,rows[15].mean))return false;
    const match=(r,x,start)=>Array.isArray(r)&&[3,4].includes(r.length)&&Number.isFinite(r[1])&&r[1]>=0&&
      approx(r[0],x)&&approx(r[2],x/start,1e-7);
    for(const row of rows){
      if(!/^[a-f0-9]{64}$/.test(row.script)||!match(row.delta,row.mean-a.mean,a.mean)||row.mean<=0||
         row.units?.length!==4||!approx(row.units.reduce((s,t)=>s+t,0),row.mean,.004))return false;
    }
    let sum=0;
    for(let j=0;j<4;j++){
      const bit=1<<j;
      let marginal=0;
      for(let mask=0;mask<16;mask++){
        if(mask&bit)continue;
        marginal+=(rows[mask|bit].mean-rows[mask].mean)/(mask===0||mask===(15^bit)?4:12);
      }
      if(!match(p.average[j],marginal,a.mean)||!match(p.remove[j],rows[15^bit].mean-b.mean,b.mean))return false;
      sum+=p.average[j][0];
    }
    if(!approx(sum,fixed.changes.incumbent[0]))return false;
  }
  return true;
}
const factors=team=>publication?.why?.points.find(p=>p.team===team);
const factorCost=()=>publication?.why?.samples||0;
const axisName=(p,i)=>p.axes[i]===4?'全队手法':nameOf(teams[p.team].names[p.axes[i]])+'配装';
function attribution(team){
  const p=factors(team);
  if(!p)return '<p class="lHint">暂时无法核对各项改动对团队的贡献。</p>';
  const cell=([x,h])=>`<b class="${style(x,h)}">${signed(x)} ± ${fmt(h)}</b>`;
  const total=p.arms[15].delta[0];
  const max=Math.max(1,...p.average.map(x=>Math.abs(x[0])));
  const order=p.axes.map((_,i)=>i).sort((a,b)=>p.average[b][0]-p.average[a][0]);
  const ratio=x=>(100*x/total).toFixed(0)+'%';
  const first=order[0];
  const lead=total>0&&p.average[first][0]/total>=.6?
    `${safe(axisName(p,first))}贡献约 ${ratio(p.average[first][0])} 的提升。`:
    `配装合计贡献约 ${ratio(total-p.average[3][0])}，手法约 ${ratio(p.average[3][0])}。`;
  return `<section class="lShare"><h3>这 ${fmt(total)} DPS 从哪来</h3>
    <p>${lead}命座和武器均未改变。</p>
    <div class="lFactors"><div><span>改动</span><span>平均贡献</span><span>单独换回旧版</span></div>
     ${order.map(i=>`<div><span>${safe(axisName(p,i))}</span>${cell(p.average[i])}${cell(p.remove[i])}
        <i style="width:${Math.abs(p.average[i][0])*100/max}%" aria-hidden="true"></i></div>`).join('')}
    </div>
    <details class="fMethod"><summary>如何拆分四项改动</summary>
      <p>两套方案相差三人的配装和整套手法。16 种组合各测 2,048 场，使用同一批种子。沿 24 种改动顺序分别计算每步的全队 DPS 增量，再取平均。四项相加等于整队提升，显示值有四舍五入。</p>
      <p>最右列以新首选为起点，只换回一项。不同改动会互相影响，这一列不能相加。± 表示各项配对 95% 区间半宽。结论只适用于这两套方案。</p>
    </details></section>`;
}
function factorSheet(){
  const out=[['队伍','金数','项目','改动','团队 DPS 或差值','95% 区间半宽','比上次首选','组合编号','每套场数','起始种子','脚本摘要']];
  for(const p of publication.why.points){
    const base=[teams[p.team].title,4];
    for(const [i,[x,h,r]] of p.average.entries()){
      out.push([...base,'平均贡献',axisName(p,i),x,h,r,'',p.n,p.seed,'']);
      out.push([...base,'仅换回旧方案',axisName(p,i),...p.remove[i].slice(0,2),'',15^(1<<i),p.n,p.seed,p.arms[15^(1<<i)].script]);
    }
    for(const [m,row] of p.arms.entries()){
      const changed=p.axes.flatMap((_,i)=>m&(1<<i)?[axisName(p,i)]:[]);
      out.push([...base,'组合',changed.join(' + ')||'上次首选',row.mean,row.half,row.delta[2],m,p.n,p.seed,row.script]);
    }
  }
  return out;
}
async function latest(parent){
  if(!enabled('localResult')||parent.kind!=='review')return parent;
  if(publication?.previous.at===parent.at)return publication.latest;
  if(!loadingReport)loadingReport=Promise.all([
    getJSON('four-local',parent.at),getJSON('four-explain',release).catch(()=>null)
  ]).then(([doc,why])=>{
    const data=merge(doc,parent,index.meta,teams);
    if(!data)throw Error('different benchmark');
    let valid=false;
    try{valid=verifyFactors(why,doc)}catch{/* Keep the confirmed results available on a malformed sidecar. */}
    publication={previous:parent,latest:data,doc,why:valid?why:null};
    return data;
  }).finally(()=>{loadingReport=null});
  return loadingReport;
}
function supplement(doc){
  if(!publication)return doc;
  const rows=doc.points.map(o=>publication.doc.points.find(p=>p.team===o.team)?.cross||o);
  const result={...doc,points:rows,samples:rows.reduce((n,p)=>n+p.samples,0)};
  if(!fourStudy.checkPair(result,publication.latest))throw Error('invalid additional controls');
  return result;
}
const previous=()=>publication?.previous;
const result=()=>publication?.doc;
const completed=()=>result()?.at||0;
function source(team,h){
  const p=result()?.points.find(q=>q.team===team);
  return p&&p.review.arms.best.script===h?p.script:'';
}
function brief(){
  const d=result();
  return `<button class="lTrial lResult" data-local-trial>
   <span class="lTitle"><b>${icon('activity',15)} 比上次首选</b><small>提升来源与同预算对照 ${icon('right',12)}</small></span>
   <span class="lMeter">${d.points.map(p=>{
     const [x,h,q]=p.review.changes.incumbent;
     return `<span><span><b>${safe(title(p.team))}</b><strong class="${style(x,h)}">${signed(x)} · ${signedPercent(q)}</strong></span></span>`;
   }).join('')}</span>
   </button>`;
}
function laneLabel(s){
  return s==='anchor'?'沿用起点':(s.startsWith('online')?'网络':'直接')+'组第 '+(Number(s.slice(-1))+1)+' 次';
}
// Candidate indices refer to the generated pool before ranking. Network
// ranks address only the 1,184 rows left after taking the first 96.
function verifyOrigins(list,doc){
  if(!list||list.version!=='four-origins-1'||list.samples!==0||list.source!==release||
     list.engine!==doc.engine||list.seedSpace!==doc.seedSpace||list.at!==doc.at||list.gold!==4||
     list.points?.length!==2||list.points[0].team===list.points[1].team)return false;
  for(const p of list.points){
    const part=doc.points.find(r=>r.team===p.team);
    if(!part||part.pick.tag!==p.winner||!/^online[0-3]$/.test(p.winner)||p.finalists?.length!==4||
      !p.path?.length||p.path.length>12)return false;
    for(const [i,r] of p.finalists.entries()){
      if(r.rep!==i+1||r.script!==part.pick.ids['online'+i]||typeof r.direct!=='boolean'||
         typeof r.won!=='boolean'||![r.step,r.pool,r.rank].every(num)||r.step<2||r.step>12||
         r.pool<=96||r.pool>1280||r.rank<1||r.rank>96)return false;
    }
    let last=0;
    for(const row of p.path){
      if(![row.step,row.pool,row.rank].every(num)||row.step<=last||row.step>12||
         !row.pool||row.pool>1280||row.rank>96||row.step===1&&(row.rank||row.pool>192)||
         row.step>1&&((row.pool>96)!==!!row.rank)||!row.axes?.length||
         new Set(row.axes).size!==row.axes.length||!row.axes.every(x=>num(x)&&x<=4))return false;
      last=row.step;
    }
    const end=p.path.at(-1),final=p.finalists[Number(p.winner.slice(-1))];
    if(!final.won||final.script!==part.review.arms.best.script||
       ['step','rank','pool'].some(i=>end[i]!==final[i]))return false;
  }
  return true;
}
let traces=null;
function originPanel(k){
  const part=traces?.points.find(p=>p.team===k);
  if(!part)return '';
  const win=part.finalists[Number(part.winner.slice(-1))];
  const labels=row=>row.axes.map(i=>i===4?'手法':nameOf(teams[k].names[i])+'配装').join('、');
  const outside=part.finalists.filter(r=>r.pool>192).length;
  const found=part.finalists.filter(r=>r.direct).length;
  return `<details class="lOrigin"><summary>第 ${win.step} 轮 · 第 ${fmt(win.pool)} 号候选如何入选</summary>
    <p>每轮生成 1,280 套。直接组按生成顺序取前 192 套。网络组保留前 96 套，给剩余 1,184 套排序，再取其中 96 套。首轮共用。</p>
    <div class="lRoute"><span>原序号<b>${fmt(win.pool)}</b></span>${icon('right',14)}<span>网络排名<b>${win.rank}</b></span>${icon('right',14)}<span>进入实测<b>前 96</b></span></div>
    <p>新首选在第 ${win.rep} 次网络搜索的第 ${win.step} 轮首次进入实测。${win.pool>192?'若在同一个候选池里只取前 192 套，这轮会漏掉它。':''}</p>
    <h4>这次搜索中领跑方案的变化</h4>
    <div class="lRows lPath"><div><span>轮数</span><span>本轮变动</span><span>原序号</span><span>网络排名</span></div>
      ${part.path.map(r=>`<div><span>${r.step}</span><span>${safe(labels(r))}</span><span>${fmt(r.pool)}</span><b>${r.rank||'直接取样'}</b></div>`).join('')}</div>
    <p class="lHint">只列更换领跑方案的轮次。原序号表示生成顺序，和 DPS 排名无关。首轮及保留的前 96 套不需要网络打分。</p>
    <h4>4 次网络搜索的末轮代表</h4>
    <div class="lRows"><div><span>次数</span><span>首次实测</span><span>原序号</span><span>网络排名</span></div>
      ${part.finalists.map(r=>`<div class="${r===win?'lChosen':''}"><span>#${r.rep}</span><span>第 ${r.step} 轮</span><span>${fmt(r.pool)}</span><b>${r.rank}</b></div>`).join('')}</div>
    <p>4 套中有 ${outside} 套首次进入实测时排在第 192 号之后。直接组的 4 次搜索测过其中 ${found} 套完全相同的配装和动作编码。两组后续的候选池不同，方法优劣仍要看同预算复测。</p>
  </details>`;
}
async function loadOrigins(d){
  if(traces)return;
  const data=await getJSON('four-origins',release);
  if(!verifyOrigins(data,d))throw Error('inconsistent trial origin');
  traces=data;
}
function halfBudget(curve){
  const rows=curve.records.filter(r=>r.round===12).map(r=>{
    const early=curve.records.find(q=>q.round===6&&q.rep===r.rep);
    return {rep:r.rep,early:early.online,full:r.direct,ratio:early.online/r.direct-1};
  });
  const ordered=rows.map(v=>v.ratio).sort((a,b)=>a-b);
  const median=(ordered[1]+ordered[2])/2;
  return {rows,median};
}
function trials(d,k){
  const p=d.points.find(r=>r.team===k);
  const end=p.curve.summary.at(-1);
  const paired=p.curve.records.filter(x=>x.round===12);
  const interval=(x,h)=>`<b class="${style(x,h)}">${signed(x)} ± ${fmt(h)}</b>`;
  const r=p.review;
  const [gain,h,ratio]=r.changes.incumbent;
  const med=end.median,half=halfBudget(p.curve);
  const count=paired.filter(q=>q.difference[0]>q.difference[1]).length;
  const below=paired.filter(q=>q.difference[0]< -q.difference[1]).length;
  const secs=s=>Object.entries(p.training.seconds).reduce((a,[key,x])=>
    a+(key.startsWith(s)?x.reduce((b,v)=>b+v,0)/4:0),0);
  return `<div class="fBasis lPick">${d.points.map(q=>`<button data-lane="${q.team}" aria-pressed="${q.team===k}">${safe(title(q.team))} · 4 金</button>`).join('')}</div>
   <div class="lWinner"><div class="split"><b>${safe(title(k))} · 新首选</b><small>每套 2,048 场</small></div>
    <div class="lRise"><span>${fmt(r.arms.incumbent.mean)}</span>${icon('arrow',18)}<b>${fmt(r.arms.best.mean)}</b><em class="${style(gain,h)}">${signedPercent(ratio)}</em></div>
    <p>${laneLabel(p.pick.tag)}入选。与上次首选同种子比较，全队提升 ${signed(gain)} ± ${fmt(h)} DPS。</p></div>
   <button class="learnLink fShortcut" data-four="${k}" data-four-plan="best"><span>${icon('layers',15)} 看新首选配装与手法</span>${icon('right',14)}</button>
   <div id="lOriginBox">${originPanel(k)}</div>
   ${attribution(k)}
   <h3>同样的模拟场数，网络能提高多少</h3>
   <p>同一 4 金起点、相同模拟预算下，网络组末轮相对直接组的配对增幅中位数为 <b>${signedPercent(med)}</b>。上方新首选的总涨幅也包含继续搜索本身的收益。</p>
   <div class="lRows"><div><span>轮数</span><span>直接筛选</span><span>网络筛选</span><span>配对增幅</span></div>
   ${p.curve.summary.map(q=>`<div><span>第 ${q.round} 轮</span><b>${fmt(q.direct)}</b><b>${fmt(q.online)}</b><b class="${style(q.median)}">${signedPercent(q.median)}</b></div>`).join('')}</div>
   <p>各观察点用 1,024 组新种子复测，表中取 4 次搜索的中位数。末轮网络组 ${count} 次更高，${below} 次更低，${4-count-below} 次在波动内或相同。</p>
   <div class="lRows lPairs"><div><span>末轮</span><span>直接</span><span>网络</span><span>网络 − 直接</span></div>
    ${paired.map(q=>`<div><span>#${q.rep+1}</span><span>${fmt(q.direct)}</span><span>${fmt(q.online)}</span>${interval(...q.difference)}</div>`).join('')}</div>
   <p class="lHint">配对增幅先算每次的百分比，再取中位数。± 是固定两套方案的配对 95% 区间半宽，不代表多次搜索之间的波动范围。仅比较本队四次搜索。</p>
   <details class="fMethod lEarly"><summary>用一半模拟场数，能追上直接筛选吗</summary>
    <p>用网络组第 6 轮的方案对比直接组第 12 轮，分别消耗 8,448 和 16,896 场。4 次配对增幅中位数为 <b>${signedPercent(half.median)}</b>。</p>
    <div class="lRows lPairs"><div><span>次数</span><span>网络 6 轮</span><span>直接 12 轮</span><span>网络相对直接</span></div>
      ${half.rows.map(q=>`<div><span>#${q.rep+1}</span><span>${fmt(q.early)}</span><span>${fmt(q.full)}</span><b>${signedPercent(q.ratio)}</b></div>`).join('')}</div>
    <p>这是用既有观察点回看的结果。四次中有高有低，尚不能据此把搜索预算固定减半。模拟场数不包含训练和生成候选的耗时。</p>
   </details>
   <details class="fMethod"><summary>网络学了什么，花了多久</summary>
   <p>从已有实测读取四人各自的伤害占比、重击、暴击溢出、蒸发与 Q 内双 E。结合面板和准备改的动作，预测相对领跑方案的提升。两份小网络各有 ${fmt(p.training.params)} 个参数、${fmt(p.training.width)} 个输入、24 个隐藏单元，每次搜索独立训练。</p>
   <p>每轮生成 1,280 个候选，直接组取交错抽样的前 192 个。网络组保留前 96 个，再从其余提案里挑出 96 个。两组都保留上轮领跑者和起点。首轮完全共用，第二轮候选池相同，此后各自围绕本组领跑者生成新提案。</p>
   <p>每轮测 192 × 4、16 × 16、4 × 96 场，每次 12 轮共 ${fmt(p.training.perSearch)} 场。单次搜索平均耗时，直接组 ${fmt(secs('direct'))} 秒、网络组 ${fmt(secs('online'))} 秒，含候选生成、网络拟合、推理与模拟，均计入共用的第一轮。</p>
   <p>8 个末轮代表和起点另测 512 场来锁定新首选。上方学习曲线的结果不参与选拔。入选方案再与历史代表及同金备选用全新种子各测 2,048 场。另做每套 1,024 场的手法与配装对照，共 ${fmt(p.samples)} 场。${factors(k)?`拆分新旧方案时沿用两个端点，补测 14 套，另计 ${fmt(factors(k).samples)} 场。`:''}</p></details>
   <button class="learnLink" data-lane-file><span>${icon('download',14)} 两队逐次复测</span><b>CSV</b></button>
   ${factors(k)?'<button class="learnLink" data-factor-file><span>'+icon('download',14)+' 两队改动贡献与 16 种组合</span><b>CSV</b></button>':''}`;
}
function sheet(d){
  const out=[['队伍','金数','重复','轮数','单组预算','每套复测','起点 DPS','直接 DPS','网络 DPS','网络减直接','差值半宽','网络相对直接','直接比起点','网络比起点','复测种子','直接脚本','网络脚本']];
  for(const p of d.points)for(const r of p.curve.records)out.push([teams[p.team].title,4,r.rep+1,r.round,
    r.round*perRound,p.curve.n,p.curve.base,r.direct,r.online,...r.difference,r.directGain[2],r.onlineGain[2],
    p.curve.seed,r.directId,r.onlineId]);
  return out;
}
function review(k){
  const d=result();
  dialog('4 金 · 网络与直接筛选','<div class="lReport" id="localScore"></div>',true);
  const box=$('#localScore');
  let current='';
  const show=key=>{current=key;box.innerHTML=trials(d,key)+'<button class="learnLink" data-lane-share>分享本队同预算对照 '+icon('share',14)+'</button>';$('#dialogbody').scrollTop=0};
  box.addEventListener('click',event=>{
    const ds=event.target.closest('button')?.dataset;
    if(!ds)return;
    if(teams4.includes(ds.lane))show(ds.lane);
    if(ds.laneShare!=null)copy(home()+'?fourTest='+current+'#view=board&team='+current+'&g=4');
    if(ds.factorFile!=null&&factors(current))saveWeaponSheet('kirara-4-contributions.csv',factorSheet());
    if(ds.laneFile!=null)saveWeaponSheet('kirara-4-local.csv',sheet(d));
  });
  show(teams4.includes(k)?k:'oracle');
  if(!traces)loadOrigins(d).then(()=>{
    if(box.isConnected)$('#lOriginBox',box).innerHTML=originPanel(current);
  }).catch(()=>{/* Traces are optional. Never hide the paired results. */});
}
return {valid,activity,live,total,refresh,panel,open,merge,latest,supplement,previous,result,completed,source,verifyCurve,verifyFactors,verifyOrigins,halfBudget,attribution,factorCost,review};
})();
