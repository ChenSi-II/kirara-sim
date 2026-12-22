'use strict';
// One immutable table per team and review stage. This panel never substitutes
// an exploratory score for the selected point or its locked combat profile.
const roleAtlas=(function atlas(){
const names={driver:'站场主力',lead:'主力输出',support:'辅助',offfield:'后台副 C',second:'副 C'};
const kinds={normal:'普通攻击',charged:'重击',plunge:'下落攻击',skill:'元素战技',burst:'元素爆发',weapon:'武器',artifact:'圣遗物',reaction:'反应',other:'其他'};
const colors=['#14836d','#eca34e','#639bd0','#8f79bc','#b7cec4','#a3a5ae','#a57563','#d37b95','#557687'];
const tabs={main:'伤害构成',stat:'属性影响',line:'逐金变化'};
const cache=new Map();
const livePhase=()=>enabled('roles3')?3:2;
const inScope=t=>t&&/^[a-z]+$/.test(t.id)&&t.names?.[0]==='yanfei'&&t.names.includes('nicole');
const roster=()=>Object.values(teams).filter(inScope);
const ready=(t,j)=>enabled('roles'+j)&&inScope(t)&&[2,3].includes(j);
const part=(u,d)=>d>0?u/d:0;
const number=(v,d=1)=>Number(v.toFixed(d)).toLocaleString('zh-CN');
const rate=(v,d=2)=>number(v*100,d)+'%';
const shift=v=>(v>0?'+':'')+rate(v,3);
const statName=k=>({er:'元素充能效率',em:'元素精通','atk%':'攻击力','def%':'防御力','hp%':'生命值'}[k]||
    (stats[k]?stats[k]+(k.endsWith('%')?'加成':''):k));
const near=(x,y,t=.001)=>Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<t;
const median=xs=>{const r=[...xs].sort((a,b)=>a-b),n=r.length;return (r[(n-1)>>1]+r[n>>1])/2};
const count=(items,k)=>items.filter(x=>x===k).length;
function groupCount(labels,obj){
  const keys=new Set(labels);
  return !!obj&&keys.size===Object.keys(obj).length&&[...keys].every(k=>obj[k]===count(labels,k));
}
function axes(probes){
  const increments=probes.filter(([t,k])=>t==='increment'&&k!=='er');
  const max=Math.max(0,...increments.map(p=>p[3]));
  return increments.filter(p=>p[3]>p[4]&&p[3]>=max*.1).map(p=>p[1]);
}
function hitRows(p){
  const rows=p.charges,total=p.actors[0].groups?.charged||[0,0,0,0,0];
  return Array.isArray(rows)&&rows.every(r=>r.length===7&&r.every(Number.isFinite)&&
    Number.isInteger(r[0])&&r[0]>=-2&&r[0]<=4&&r[1]>0&&Number.isInteger(r[2])&&
    r[2]>0&&Number.isInteger(r[3])&&r[3]>=0&&r[3]<=r[2]&&r[5]>=0)&&
    [1,2,3].every((j,i)=>near(rows.reduce((a,v)=>a+v[j],0),total[[0,1,4][i]],.002));
}
function flows(m,j){
  return m.flow?.length===m.probes?.length&&m.flow.every((v,i)=>
    v.length===8&&v.every(Number.isFinite)&&near(v.slice(0,4).reduce((a,x)=>a+x,0),m.probes[i][3],3e-9)&&
    v[j]===m.probes[i][5]&&v[j+4]===m.probes[i][7]);
}
function valid(doc,t,meta,phase){
  if(!doc||!inScope(t)||doc.version!=='party-atlas-1'||doc.engine!==meta.engine||doc.seedSpace!==meta.seedSpace||
     doc.team!==t.id||doc.phase!==phase||doc.n!==(phase===3?1024:512)||doc.reused!==(phase===2)||
     doc.pairs!==(phase===3?128:16)||doc.replayed<4||doc.points?.length!==t.max-t.min+1||doc.summary?.length!==4)return false;
  let total=0;
  for(const [i,p] of doc.points.entries()){
    if(p.team!==doc.team||p.phase!==phase||p.gold!==t.min+i||p.n!==doc.n||!(p.locked>0&&p.base>0)||
       !/^[a-f0-9]{64}$/.test(p.script)||!Number.isSafeInteger(p.seed)||!Number.isSafeInteger(p.probeSeed)||
       p.actors?.length!==4||p.equipment?.length!==4||!near(p.actors.reduce((a,m)=>a+m.field,0),120)||
       !near(p.actors.reduce((a,m)=>a+m.dps,0),p.locked))return false;
    const current=t.points?.find(x=>x[0]===p.gold);
    if(current?.[5]===phase&&(!near(current[1],p.locked)||current[8]!==p.at))return false;
    if(!hitRows(p)||(phase===3&&p.seed!==p.probeSeed))return false;
    let probes=0;
    for(const [j,m] of p.actors.entries()){
      const b=p.equipment[j],inc=m.probes?.filter(r=>r[0]==='increment')||[];
      if(m.name!==t.names[j]||!flows(m,j)||!Object.hasOwn(names,m.role)||!doc.gear[b[1]]||!doc.sets[b[3]]||
         !near(m.share,m.dps/p.locked,.000001)||!m.groups||inc.length!==8||new Set(inc.map(x=>x[1])).size!==8||
         !Object.entries(m.groups).every(([k,v])=>Object.hasOwn(kinds,k)&&v.length===6&&v.every(Number.isFinite)&&
             v[0]>0&&Number.isInteger(v[1])&&v[1]>0&&v[3]>=0&&v[4]<=v[1])||
         !near(Object.values(m.groups).reduce((s,v)=>s+v[0],0),m.dps,.002)||
         m.main!==(Object.keys(m.groups).sort((a,b)=>m.groups[b][0]-m.groups[a][0])[0]??null)||
         !m.probes.every(r=>r.length===8&&Object.hasOwn(stats,r[1])&&r.slice(2).every(Number.isFinite)&&
           r[4]>=0&&near(r[5]+r[6],r[3],.000000005)&&(r[0]==='increment'?r[2]>0:r[0]==='remove'&&r[2]<0))||
         !m.axes.every(k=>inc.some(t=>t[1]===k))||
         ![m.crit,m.overflow,m.cd,m.atk,m.hp,m.em,m.bonus,m.app,m.q,m.e,m.field,m.dps].every(Number.isFinite))return false;
      // The source stores a rounded contrast. Tolerate a one-unit change
      // in its last decimal when a perturbation is exactly at the threshold.
      const expected=axes(m.probes);
      const cap=Math.max(0,...inc.filter(v=>v[1]!=='er').map(v=>v[3]))*.1;
      if(inc.some(v=>m.axes.includes(v[1])!==expected.includes(v[1])&&
         (v[1]==='er'||Math.min(Math.abs(v[3]-v[4]),Math.abs(v[3]-cap))>2e-9)))return false;
      probes+=m.probes.length;
    }
    if(p.samples!==probes*doc.pairs)return false;
    total+=p.samples;
  }
  return doc.samples===total&&doc.summary.every((s,i)=>{
    const rows=doc.points.map(r=>r.actors[i]);
    return s.name===t.names[i]&&groupCount(rows.map(m=>m.role),s.roles)&&groupCount(rows.map(m=>m.main||'none'),s.primary)&&
        groupCount(rows.flatMap(m=>m.axes),s.axes)&&near(median(rows.map(m=>m.share)),s.share,1e-7)&&
        near(median(rows.map(m=>part(m.groups.charged?.[0]||0,m.dps))),s.charged,1e-7);
  });
}
function link(d,small=false){
  if(!d||d.variant||!ready(teams[d.team],d.phase))return '';
  return `<button class="${small?'studyStrip':'learnLink studyLink'}" data-atlas="${d.team}" data-tier="${d.gold}" data-proof="${d.phase}">
    <span>${icon('target',15)}队员分工与属性</span><b>${small?safe(teams[d.team].title.split(' · ').at(-1))+' · ':''}${d.gold} 金画像 ${icon('right',14)}</b></button>`;
}
function gear(p,i,doc){
  const g=p.equipment[i],name=nameOf(p.actors[i].name);
  return `<div class="senseGear"><b>${safe(name)} ${g[0]} 命 · ${g[6]} 级</b>
      <span>${safe(doc.gear[g[1]])} <strong>精${g[2]}</strong></span></div>`;
}
function highlighter(m,doc,i){
  const common=Object.entries(doc.summary[i].axes).filter(([,v])=>v*2>=doc.points.length).map(([k])=>k);
  const rows=common.length?common:m.axes;
  const remaining=rows.filter(k=>!m.axes.includes(k));
  const more=m.axes.filter(k=>!rows.includes(k));
  const message=remaining.length?'本档继续加'+remaining.map(statName).join('、')+'的收益较小或尚不明确。':'';
  const extra=more.length?'本档另有'+more.map(statName).join('、')+'呈现明显收益。':'';
  return `<div class="atlasScale"><h3>${common.length?'本队多档都有收益的属性':'本档有明显收益的属性'}</h3>
    <div class="senseAxes">${rows.map(k=>`<button class="${m.axes.includes(k)?'':'minor'}" data-show-probe="${k}">${safe(statName(k))} ${icon('right',11)}</button>`).join('')||'<small>没有属性稳定达到本次筛选标准。</small>'}</div>
    <p>${message}${extra}${common.length?'所列属性在本队至少一半金档达到筛选标准。':''}${doc.reused?'增量取自搜索时的 16 场初测。':'每档按 128 对测量。'}充能单独检查。</p></div>`;
}
function charges(p){
  const basic=p.charges.filter(t=>t[0]>=0);
  const follow=p.charges.filter(t=>t[0]===-1);
  const sum=(rows,j)=>rows.reduce((a,v)=>a+v[j],0);
  const n=sum(basic,2),k=sum(follow,2);
  return {hits:n/p.n,follow:k/p.n,fullSeals:part(sum(basic.filter(t=>t[0]===4),2),n),
      vape:part(sum(basic,3),n),extra:part(sum(follow,3),k),
      direct:sum(basic,1),eye:sum(follow,1)};
}
const sealLabel=x=>x===-2?'其他':x===-1?'灼眼':x+' 印';
function chargeDetail(p){
  if(!p.charges.length)return '';
  const c=charges(p),y=p.actors[0];
  return `<section class="atlasCharges">
    <h3>场均命中 ${number(c.hits,2)} 次重击本体</h3>
    <div class="atlasDirect">
      <div><span>重击本体</span><b>${pct(c.direct/y.dps)} <small>占个人</small></b>
        <span>${rate(c.vape,1)} 蒸发</span></div>
      <div><span>法兽灼眼</span><b>${pct(c.eye/y.dps)} <small>占个人</small></b>
        <span>${c.follow?rate(c.extra,1)+' 蒸发':'未命中'}</span></div>
    </div>
    <details class="armMethod" data-atlas-seals>
      <summary>丹火印与暴击溢出</summary>
      <div class="atlasSealGrid"><span>来源</span><span>命中</span><span>蒸发率</span><span>暴击率</span><span>溢出</span></div>
      ${p.charges.map(([s,d,h,v,r,o])=>`<div class="atlasSealGrid"><span>${sealLabel(s)}</span><span>${number(h/p.n,2)}</span><span>${rate(v/h,1)}</span><span>${rate(r,1)}</span><b class="${o?'senseWarm':''}">${rate(o,1)}</b></div>`).join('')}
      <p>本体按出手时的丹火印分组。四印占本体命中的 ${rate(c.fullSeals,1)}。法兽灼眼场均命中 ${number(c.follow,2)} 次，算重击伤害，单独统计命中次数。暴击率和溢出按可暴击伤害加权。</p>
    </details></section>`;
}
function flowTable(p,i,values){
  return `<div class="atlasFlow" aria-label="四人伤害和爆发次数变化">
    <div><span>角色</span><span>DPS 变化</span><span>场均 Q 变化</span></div>
    ${p.actors.map((a,j)=>`<div class="${i===j?'altered':''}"><span>${safe(nameOf(a.name))}</span>
      <b>${signed(values[j]*p.base)}</b><span>${sign(values[j+4])+number(values[j+4],3)}</span></div>`).join('')}
    </div><small>每人的变化包含反应和出手时机的影响。区间只针对全队。</small>`;
}
function structure(doc,p,i){
  const m=p.actors[i],s=doc.summary[i];
  const entries=Object.entries(m.groups).sort((a,b)=>b[1][0]-a[1][0]);
  const primary=m.main&&m.groups[m.main];
  const desc=m.main?s.primary[m.main]+' / '+doc.points.length+' 档以'+kinds[m.main]+'为主。':'';
  return `<div class="senseStats"><span>个人 DPS<b>${fmt(m.dps)}</b></span><span>站场时间<b>${number(m.field)} 秒</b></span><span>后台伤害<b>${pct(m.back)}</b></span></div>
    ${primary?`<h3>${kinds[m.main]}占个人伤害 ${pct(primary[0]/m.dps)}</h3>`:'<h3>未记录到直接伤害</h3>'}
    <div class="senseSplitBar">${entries.map(([k,v],j)=>`<i style="width:${v[0]*100/m.dps}%;background:${colors[j]}"></i>`).join('')}</div>
    ${entries.map(([k,v],j)=>`<div class="senseLine"><span><i style="background:${colors[j]}"></i>${kinds[k]}</span><b>${fmt(v[0])}</b><span>${pct(v[0]/m.dps)}</span></div>`).join('')}
    <p>${desc}${m.role==='support'?'个人伤害不包含施加在队友身上的增益。':''}${m.name==='yanfei'?'重击含法兽灼眼。':''}</p>
    ${highlighter(m,doc,i)}
    ${i===0?chargeDetail(p):''}
    <details class="armMethod"><summary>按伤害加权的命中属性</summary>
      <p>攻击力 ${fmt(m.atk)}，生命值 ${fmt(m.hp)}，精通 ${fmt(m.em)}，元素伤害加成 ${rate(m.bonus)}，可暴击部分的暴击率 ${rate(m.crit)}，暴击伤害 ${rate(m.cd)}。平均溢出 ${number(100*m.overflow,3)} 个百分点。</p>
      <div class="atlasHit"><span>伤害类型</span><span>场均命中</span><span>暴击率</span><span>溢出</span></div>
      ${entries.map(([k,v])=>`<div class="atlasHit"><span>${kinds[k]}</span><span>${number(v[1]/p.n,2)}</span><span>${v[5]?rate(v[2],1):'—'}</span><b class="${v[3]>0?'senseWarm':''}">${v[5]?rate(v[3],2):'—'}</b></div>`).join('')}
      <p>逐击检查，先记录未截断的暴击率，只有高于 100% 的部分才计溢出。总平均低于 100% 也可能有单独招式溢出。</p></details>
    <div class="senseInset"><b>120 秒内的动作和附着</b><p>平均释放 ${number(m.q,2)} 次爆发、${number(m.e,2)} 次战技，产生 ${number(m.app)} 次${safe(elements[m.element])}元素附着事件。</p></div>`;
}

function changes(doc,p,i,focus){
  const m=p.actors[i],rows=m.probes;
  const regular=rows.filter(x=>x[0]==='increment').sort((a,b)=>b[3]-a[3]);
  const removed=rows.filter(x=>x[0]==='remove');
  const row=data=>{
    const [t,k,step,delta,half,own,others]=data;
    const shade=delta>half?'gain':delta< -half?'loss':'flat';
    const disp=k==='em'?number(step,3):rate(step,4);
    return `<details class="senseRow" data-atlas-stat="${k}" ${t==='increment'&&focus===k?'open':''}>
      <summary><span>${safe(statName(k))}<small>${sign(step)+disp}</small></span>
        <span><b class="${shade}">${signed(delta*p.base)}</b><small> ± ${fmt(half*p.base)}</small></span>${icon('down',14)}</summary>
      <div class="senseDetail"><div class="split"><b>团队变化 ${shift(delta)}</b><small>${delta>half?'增加':delta< -half?'减少':'波动内'}</small></div>
      <div class="atlasImpact"><span>本人 <b>${signed(own*p.base)}</b></span><span>队友合计 <b>${signed(others*p.base)}</b></span></div>
      ${flowTable(p,i,m.flow[rows.indexOf(data)])}</div>
    </details>`;
  };
  return `<h3>只给${safe(nameOf(m.name))}增加一项属性</h3>
    <p>比较全队 DPS。每项 ${doc.pairs} 对，基准 ${fmt(p.base)}，± 为配对差值的约 95% 区间半宽。点开可看队友变化。</p>
    <div class="atlasProbes">${regular.map(row).join('')}</div>
    <p>加一条平均副词条，未扣除其他属性。元素伤害加成用相同幅度的假设增量，只用于诊断。${doc.reused?'每项只有 16 对，微小差异仍需复测。':''}</p>
    ${removed.length?`<h3>移除一类圣遗物属性</h3><p>用于观察已有增益和循环依赖。继续加一条收益很低时，去掉这一类仍可能大幅掉伤害。</p>
    <div class="atlasProbes">${removed.map(row).join('')}</div>`:''}`;
}
const chartNames={share:'个人占团队伤害',charged:'重击占个人伤害',field:'站场秒数',overflow:'平均暴击率溢出',q:'爆发次数'};
function reading(m,metric){
  if(metric==='charged')return part(m.groups.charged?.[0]||0,m.dps);
  if(Object.hasOwn(chartNames,metric))return m[metric];
  return m.probes.find(v=>v[0]==='increment'&&v[1]===metric)?.[3]||0;
}
const chargeNames={manual:'重击本体命中',vape:'本体蒸发率',fullSeals:'四印重击命中占比',eye:'法兽灼眼占个人伤害'};
function pointValue(p,i,metric){
  if(i!==0||!Object.hasOwn(chargeNames,metric))return reading(p.actors[i],metric);
  const c=charges(p);
  if(metric==='manual')return c.hits;
  return metric==='eye'?part(c.eye,p.actors[i].dps):c[metric];
}
const measurable=k=>['field','q','manual'].includes(k);
const chartValue=(k,v)=>measurable(k)?number(v,2)+(k==='field'?' 秒':' 次'):
  !(Object.hasOwn(chartNames,k)||Object.hasOwn(chargeNames,k))?shift(v):rate(v,2);
function chartArea(doc,p,i,metric){
  const rows=doc.points,ys=rows.map(x=>pointValue(x,i,metric));
  const h=Math.max(1e-10,...ys),lo=Math.min(0,...ys);
  const byTier=j=>12+286*j/(rows.length-1);
  const y=v=>128-(v-lo)/(h-lo)*107;
  const coords=ys.map((v,j)=>byTier(j)+','+y(v));
  let x=rows.indexOf(p);
  const marks=[0,rows.length-1,...[8,12,16,24,32].map(g=>g-rows[0].gold).filter(k=>k>=3&&k<=rows.length-4)];
  const progression=ys[x]-(x>0?ys[x-1]:ys[x]);
  const difference=measurable(metric)?sign(progression)+number(progression,2)+(metric==='field'?' 秒':' 次'):sign(progression)+number(progression*100,3)+' 个百分点';
  return `<div class="atlasGraphTop"><span>${p.gold} 金<b>${chartValue(metric,ys[x])}</b></span><span>${x?'较上一金':'本队起点'}<b>${x?difference:'—'}</b></span></div>
    <svg viewBox="0 0 310 154" role="img" aria-label="逐金趋势，${p.gold} 金 ${chartValue(metric,ys[x])}" data-mapplot>
      <defs><linearGradient x1="0" y1="0" x2="0" y2="1" id="atlasPaint"><stop stop-color="#129983" stop-opacity=".28"/><stop offset="1" stop-color="#129983" stop-opacity=".02"/></linearGradient></defs>
      ${[22,57,92,128].map(v=>`<path d="M12 ${v}h286" stroke="#dce9e6" stroke-dasharray="3 3"/>`).join('')}
      ${marks.map(j=>`<text x="${byTier(j)}" y="147" font-size="11" fill="#546d69" text-anchor="middle">${rows[j].gold}</text>`).join('')}
      <path d="M12 ${y(0)} L${coords.join(' ')} L298 ${y(0)}Z" fill="url(#atlasPaint)"/>
      <path d="M12 ${y(0)}h286" fill="none" stroke="#aec1be"/>
      <polyline points="${coords.join(' ')}" stroke="#118474" stroke-width="2" fill="none" stroke-linejoin="round"/>
      <path d="M${byTier(x)} 10V132" stroke="#176962" stroke-dasharray="3 2"/>
      ${ys.map((v,j)=>`<circle cx="${byTier(j)}" cy="${y(v)}" r="${j===x?4.8:2}" fill="${j===x?'#055951':'#fff'}" stroke="${j===x?'#fff':'#118474'}" stroke-width="1.3"/>`).join('')}
    </svg>
    <div class="atlasAxis"><span>最低 ${chartValue(metric,Math.min(...ys))}</span><span>中位 ${chartValue(metric,median(ys))}</span><span>最高 ${chartValue(metric,Math.max(...ys))}</span></div>`;
}
function trend(doc,p,i,metric){
  const axes=Object.fromEntries(p.actors[i].probes.filter(r=>r[0]==='increment').map(r=>[r[1],statName(r[1])+'收益']));
  const select=items=>Object.entries(items).map(([k,name])=>`<option value="${k}" ${metric===k?'selected':''}>${safe(name)}</option>`).join('');
  const desc=Object.hasOwn(chartNames,metric)||Object.hasOwn(chargeNames,metric)?'按每档锁定方案分别统计，金数变化可能同时换手法和装备。':'纵轴是单项假设增量引起的全队 DPS 变化率。每金 '+doc.pairs+' 对，接近零的差别请结合「属性影响」的区间。';
  return `<section class="atlasTrend"><label>对比指标<select id="atlasMetric"><optgroup label="角色表现">${select(chartNames)}</optgroup>
    ${i===0?`<optgroup label="烟绯重击">${select(chargeNames)}</optgroup>`:''}
    <optgroup label="继续加一项属性">${select(axes)}</optgroup></select></label>
    <div id="atlasGraph">${chartArea(doc,p,i,metric)}</div>
    <input id="atlasPrice" aria-label="沿金数查看变化" type="range" min="${doc.points[0].gold}" max="${doc.points.at(-1).gold}" value="${p.gold}">
    <p>点曲线或拖动滑杆切换金数。${desc}</p></section>`;
}
function chargeSheet(doc){
  const lines=[['金数','主案DPS','烟绯DPS','来源','DPS','个人伤害占比','场均命中','场均蒸发','蒸发率','暴击率','平均溢出','暴击伤害','主榜种子','复测场次']];
  for(const p of doc.points)for(const [s,d,n,v,c,o,b] of p.charges){
    lines.push([p.gold,p.locked,p.actors[0].dps,sealLabel(s),d,part(d,p.actors[0].dps),n/p.n,v/p.n,v/n,c,o,b,p.seed,p.n]);
  }
  return lines;
}
function sheet(doc){
  const people=doc.points[0].actors.map(m=>nameOf(m.name));
  const lines=[['金数','主案DPS','角色','分工','命座','武器','精炼','套装','等级','个人DPS','团队占比','站场秒数','后台占比',
    '首要伤害类型','重击占比','平均暴击率','平均溢出','平均暴击伤害','场均Q','场均E','测量','属性','增量',
    '本人DPS变化','队友DPS变化','团队DPS变化','配对半宽','场均Q次数变化','属性对照种子','配对数','主榜种子','复测场次',
    ...people.map(k=>k+' DPS变化'),...people.map(k=>k+' 场均Q变化')]];
  for(const p of doc.points)for(const [i,m] of p.actors.entries()){
    const b=p.equipment[i];
    for(const [j,[kind,k,v,g,h,a,o,q]] of m.probes.entries())lines.push([p.gold,p.locked,nameOf(m.name),names[m.role],b[0],doc.gear[b[1]],
      b[2],doc.sets[b[3]],b[6],m.dps,m.share,m.field,m.back,kinds[m.main]||'',reading(m,'charged'),m.crit,m.overflow,m.cd,m.q,m.e,
      kind==='increment'?'增加':'移除',statName(k),v,a*p.base,o*p.base,g*p.base,h*p.base,q,p.probeSeed,doc.pairs,p.seed,p.n,
      ...m.flow[j].slice(0,4).map(t=>t*p.base),...m.flow[j].slice(4)]);
  }
  return lines;
}

async function table(team,phase){
  const key='roles'+phase+'-'+team;
  if(cache.has(key))return cache.get(key);
  const doc=await getJSON(key,index.meta.seedSpace);
  if(!valid(doc,teams[team],index.meta,phase))throw Error('incomplete role table');
  cache.set(key,doc);
  return doc;
}
async function open(key='oracle',tier=12,slot=0,view='main',series='share',pick=livePhase()){
  const phase=+pick===3&&enabled('roles3')?3:2;
  if(!ready(teams[key],phase))return;
  let indexSlot=Number.isInteger(+slot)&&+slot>=0&&+slot<4?+slot:0;
  let tab=Object.hasOwn(tabs,view)?view:'main',metric=series,focus='';
  dialog('队员分工与属性','<div id="atlasBody" class="loading">正在核对本队逐金数据…</div>');
  const box=$('#atlasBody');
  try{
    const doc=await table(key,phase);
    if(!box.isConnected)return;
    const team=teams[key],points=doc.points;
    let p=points.find(x=>x.gold===+tier)||points.find(x=>x.gold===12)||points[0];
    const ref=activeDoc;
    if(ref&&!ref.variant&&ref.team===key&&ref.phase===phase&&ref.gold===p.gold&&ref.script){
      const data=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(ref.script));
      const hash=Array.from(new Uint8Array(data),b=>b.toString(16).padStart(2,'0')).join('');
      if(hash!==p.script||p.locked!==ref.mean)throw Error('active script mismatch');
    }
    if(!box.isConnected)return;
    const filters=()=>`<div class="atlasTop"><select aria-label="画像队伍" id="atlasTeam">${roster().map(t=>
        `<option value="${t.id}" ${key===t.id?'selected':''}>${safe(t.title.split(' · ').at(-1))}</option>`).join('')}</select>
        <div class="atlasTier"><button data-atlas-step="-1" aria-label="上一金" ${p===points[0]?'disabled':''}>${icon('left',15)}</button>
        <select aria-label="画像金数" id="atlasGold">${points.map(v=>`<option value="${v.gold}" ${v===p?'selected':''}>${v.gold} 金</option>`).join('')}</select>
        <button data-atlas-step="1" aria-label="下一金" ${p===points.at(-1)?'disabled':''}>${icon('right',15)}</button></div>
        <button data-atlas-share aria-label="分享当前队员画像">${icon('share',16)}</button></div>`;
    const heading=()=>`<div class="atlasMeta"><span>${phaseTitle[phase]} · 主案 ${fmt(p.locked)} DPS</span><small>${fmt(p.n)} 场</small></div>
        <div class="senseParty" role="group" aria-label="查看队员">${p.actors.map((m,j)=>`<button data-atlas-slot="${j}" aria-pressed="${j===indexSlot}">
          ${avatar(m.name,31)}<b>${safe(nameOf(m.name))}</b><span>${pct(m.share)}</span><small>${names[m.role]}</small></button>`).join('')}</div>
        ${gear(p,indexSlot,doc)}`;
    const foot=()=>`<div class="atlasFoot">${typeof buffStudy==='undefined'?'':buffStudy.link(key,p.gold,phase)}${typeof rollStudy==='undefined'?'':rollStudy.links(p,indexSlot)}${p.team==='oracle'&&p.gold===12&&phase===2?portraitLink():''}
      <button class="learnLink" data-result="${key}" data-work-phase="${phase}" data-g="${p.gold}"><span>查看${safe(team.title.split(' · ').at(-1))} ${p.gold} 金主案</span>${icon('right',14)}</button>
      <details class="armMethod"><summary>如何识别分工与属性</summary>
        <p>分工是根据这套轴给出的提示。伤害占比最高者记为主力，站场至少 30 秒标为站场主力。其余人直伤占比低于 5% 时标为辅助，后台伤害至少占本人一半时标为后台副 C。伤害按引擎归属，尼可投影等可能记在触发者名下。</p>
        <p>构成和站场时间逐场核对主榜。属性对照每次只改一项，保留原动作，${doc.reused?'复用搜索初期的 16 对样本':'每项复测主案前 128 个种子'}。当全队收益超过区间半宽，且至少达到非充能属性中最高增量的一成，记为该档有明显收益。此规则只用于显示。</p>
        <p>同队跨档统计只覆盖本次 ${points.length} 档。不同档位的属性上限、武器和命座都能变，箭头切换不改变主榜。长柄 13518 是预览版编号。</p>
      </details><button data-atlas-file class="textbtn">${icon('download',15)} 下载本队逐金数据</button>
      <button data-seal-file class="textbtn">${icon('download',15)} 下载烟绯重击明细</button></div>`;
    function draw(selector){
      const i=indexSlot;
      if(!Object.hasOwn(chartNames,metric)&&!(indexSlot===0&&Object.hasOwn(chargeNames,metric))&&!p.actors[i].probes.some(v=>v[0]==='increment'&&v[1]===metric))metric='share';
      box.className='atlasPane';
      box.innerHTML=filters()+'<div id="atlasActor">'+heading()+'</div>'+`<div class="senseNav">${Object.entries(tabs).map(([s,x])=>
        `<button data-atlas-tab="${s}" aria-pressed="${s===tab}">${x}</button>`).join('')}</div>`+
        (tab==='stat'?changes(doc,p,i,focus):tab==='line'?trend(doc,p,i,metric):structure(doc,p,i))+'<div id="atlasLinks">'+foot()+'</div>';
      $('#dialogbody').scrollTop=0;
      if(selector)$(selector,box)?.focus({preventScroll:true});
    }
    draw();
    function price(gold){
      const next=points.find(v=>v.gold===+gold);
      if(!next||next===p)return;
      p=next;
      if(tab==='line'){
        $('#atlasGold').value=p.gold;
        $('#atlasPrice').value=p.gold;
        $('#atlasActor').innerHTML=heading();
        $('#atlasGraph').innerHTML=chartArea(doc,p,indexSlot,metric);
        $('#atlasLinks').innerHTML=foot();
        $('[data-atlas-step="-1"]',box).disabled=p===points[0];
        $('[data-atlas-step="1"]',box).disabled=p===points.at(-1);
      }else draw();
    }
    box.addEventListener('input',e=>{if(e.target.id==='atlasPrice')price(e.target.value)});
    box.addEventListener('change',e=>{
      const v=e.target.value;
      if(e.target.id==='atlasMetric'){metric=v;draw('#atlasMetric')}
      if(e.target.id==='atlasGold')price(v);
      if(e.target.id==='atlasTeam'&&ready(teams[v],phase)){
        const j=teams[v].names.indexOf(p.actors[indexSlot].name);
        open(v,Math.max(teams[v].min,Math.min(teams[v].max,p.gold)),Math.max(0,j),tab,metric,phase);
      }
    });
    box.addEventListener('click',e=>{
      const plot=e.target.closest('[data-mapplot]');
      if(plot){
        const rect=plot.getBoundingClientRect();
        const v=((e.clientX-rect.left)/rect.width*310-12)/286;
        price(points[Math.round(Math.min(1,Math.max(0,v))*(points.length-1))].gold);
      }
      const attr=e.target.closest('button')?.dataset;
      if(!attr)return;
      if(attr.atlasStep!=null)price(p.gold+Number(attr.atlasStep));
      if(attr.atlasSlot!=null){indexSlot=+attr.atlasSlot;focus='';draw('[data-atlas-slot="'+indexSlot+'"]')}
      if(attr.atlasTab){tab=attr.atlasTab;focus='';draw('[data-atlas-tab="'+tab+'"]')}
      if(attr.showProbe){
        focus=attr.showProbe;tab='stat';draw();
        const target=$('[data-atlas-stat][open]',box);
        if(target)target.scrollIntoView({block:'center'});
      }
      if(attr.atlasFile!=null)saveWeaponSheet('kirara-'+key+'-roles-'+phase+'.csv',sheet(doc));
      if(attr.sealFile!=null)saveWeaponSheet('kirara-'+key+'-charges-'+phase+'.csv',chargeSheet(doc));
      if(attr.atlasShare!=null){
        const q=new URLSearchParams({members:key,budget:p.gold,slot:indexSlot,panel:tab,trend:metric,round:phase});
        copy(home()+'?'+q+'#view=board&team='+key+'&g='+p.gold+(phase===2?'&phase=2':''));
      }
    });
  }catch{
    if(box.isConnected)box.innerHTML=`<p>暂时无法核对该队的逐金画像。</p><button class="textbtn" data-atlas="${key}" data-tier="${+tier||12}" data-proof="${phase}">重新读取</button>`;
  }
}
return {link,open,table,valid,sheet,reading,axes,chartArea,roster,charges,chargeSheet,pointValue};
})();
