'use strict';
// Mobile detail view for the paired 12-gold teaching example. Loaded before kirara.js.
const partyProfile=(function defineProfile(){
const roleName={driver:'站场主力',lead:'主力输出',support:'辅助',offfield:'后台副 C',second:'副 C'};
const kindName={normal:'普通攻击',charged:'重击',plunge:'下落攻击',skill:'元素战技',burst:'元素爆发',weapon:'武器',artifact:'圣遗物',reaction:'反应',other:'其他'};
const pills={portrait:'输出画像',gain:'词条收益',cycle:'充能循环',kit:'换装实验'};
const shortStat=k=>({'atk%':'攻击力','hp%':'生命值','def%':'防御力',cd:'暴伤',cr:'暴击率',em:'精通',er:'充能'}[k]||stats[k]||k);
const moveText=k=>k.split('>').map(shortStat).join(' → ');
const validNumber=x=>Number.isFinite(x)&&x>=0;
const fixed=(v,n=2)=>Number.isFinite(v)?v.toFixed(n):'—';
const percent=(v,n=2)=>fixed(v*100,n)+'%';
const tones=['#12866f','#ec9c44','#548dc1','#8670b4','#cbd9d7','#868d99','#ac867b','#e27377','#43747c'];
const shade=r=>r.delta>r.half?'gain':r.delta<-r.half?'loss':'flat';
const merge=r=>`<b class="${shade(r)}">${signed(r.delta)}</b><small> ± ${fmt(r.half)}</small>`;
const dateLabel='星谕 · 12 金';
function link(mini=false){
  if(!enabled('profile'))return '';
  return `<button data-portrait="yanfei" class="${mini?'studyStrip':'learnLink studyLink'} senseLink"><span>${icon('target',15)}角色画像与词条收益</span><b>${dateLabel} ${icon('right',14)}</b></button>`;
}
function verified(doc,d,meta,body){
  const near=(x,y,eps=.004)=>Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<eps;
  if(!d||doc?.version!=='party-profile-1'||doc.engine!==meta.engine||doc.seedSpace!==meta.seedSpace||
      doc.team!=='oracle'||doc.gold!==12||doc.phase!==2||doc.n!==512||doc.duration!==120||
      !['team','gold','phase','mean','at','n'].every(k=>d[k]===doc[k])||doc.body!==body||
      d.scenes?.[0]?.seed!==doc.seed||doc.members?.length!==4||doc.prefix<3||
      doc.confirm?.n!==4096||doc.confirm.seed===doc.seed||doc.confirm.rows?.length!==5||
      !Number.isSafeInteger(doc.unique)||doc.unique<doc.trials*doc.n)return false;
  const verifyPair=(r,base,i)=>near(r.delta+base,r.mean)&&validNumber(r.half)&&r.members?.length===4&&
      near(r.members.reduce((x,y)=>x+y,0),r.delta)&&near(r.own,r.members[i])&&near(r.own+r.others,r.delta)&&
      r.q?.length===4&&r.q.every(validNumber);
  const seen=new Set();
  let count=0;
  for(let i=0;i<4;i++){
    const m=doc.members[i],b=d.members?.[i];
    if(!b||b.name!==m.name||!Object.hasOwn(roleName,m.role)||!m.total||!m.groups||
        !Array.isArray(m.trials)||!Array.isArray(m.axes)||!Array.isArray(m.sources)||
        !['weapon','cons','refine','level','set'].every(k=>m.gear?.[k]===b[k])||
        !near(d.scenes[0].members?.[i]?.dps,m.total.dps,.01)||!near(m.share,m.total.dps/doc.mean,.00001)||
        !near(Object.values(m.groups).reduce((s,x)=>s+x.dps,0),m.total.dps)||
        !near(m.sources.reduce((s,x)=>s+x.dps,0),m.total.dps)||
        m.trials.filter(r=>r.group==='increment').length!==8)return false;
    for(const r of m.trials){
      const key=[i,r.group,r.stat].join('/');
      if(seen.has(key)||!verifyPair(r,doc.mean,i)||!['increment','remove','transfer'].includes(r.group)||
         !Number.isFinite(r.step)||r.step===0||!r.stat.split('>').every(k=>Object.hasOwn(stats,k)))return false;
      count++;seen.add(key);
    }
  }
  if(count!==doc.trials||!near(doc.members.reduce((s,x)=>s+x.seconds,0),120)||
     !doc.confirm.rows.every(r=>seen.has([r.slot,'transfer',r.stat].join('/'))&&verifyPair(r,doc.confirm.base,r.slot)))return false;
  const series=doc.timing?.filter(x=>x.mode==='original');
  return series?.length===9&&series.every((r,i)=>r.rolls===i&&r.q>=r.ee&&r.q>=r.pre&&
      r.ee>=0&&r.pre>=0&&near(r.mean,doc.mean+r.delta)&&validNumber(r.half))&&
      series[2].delta===0&&series[2].ee===d.trace?.yanfei?.doubleHit;
}
function actorHead(doc,i,hideGear=false){
  const m=doc.members[i],g=m.gear;
  return `<div class="senseHead split"><div><b>${dateLabel}</b><small>${hideGear?'下方头像为第三轮原案占比':'第三轮主案 · '+fmt(doc.mean)+' DPS'}</small></div>
    <button type="button" data-portrait-share aria-label="分享当前画像">${icon('share',18)}</button></div>
    <div class="senseParty" role="group" aria-label="选择队员">${doc.members.map((member,j)=>`<button data-actor="${j}" aria-pressed="${i===j}">
      ${avatar(member.name,33)}<b>${safe(nameOf(member.name))}</b><span>${pct(member.share)}</span>
      <small>${roleName[member.role]}</small></button>`).join('')}</div>
    <div class="senseGear" ${hideGear?'hidden':''}>${safe(nameOf(m.name))} ${g.cons} 命 · ${g.level} 级<span>${safe(weaponName(g))} <strong>精${g.refine}</strong></span></div>`;
}
function skillView(m){
  const entries=Object.entries(m.groups).sort((a,b)=>b[1].dps-a[1].dps);
  const part=d=>d/m.total.dps;
  return `<div class="senseSplitBar" aria-hidden="true">${entries.map(([k,v],j)=>`<i style="width:${percent(part(v.dps),4)};background:${tones[j]}"></i>`).join('')}</div>
  ${entries.map(([k,v],j)=>`<div class="senseLine">
    <span><i style="background:${tones[j]}"></i>${kindName[k]||'其他'}</span><b>${fmt(v.dps)}</b><span>${pct(part(v.dps))}</span></div>`).join('')}`;
}
function primary(m){
  const hits=m.sources.filter(x=>x.source==='Charge Attack').sort((a,b)=>a.seals-b.seals);
  const eye=m.sources.find(x=>x.source==='Blazing Eye (A4)');
  const charged=m.groups.charged;
  if(!hits.length||!eye||!charged)return '';
  const skills=m.groups;
  return `<div class="senseInset"><b>主动重击 ${fmt(charged.dps-eye.dps)} ＋ 法兽灼眼 ${fmt(eye.dps)}</b>
    <p>两段都吃重击加成。主动重击暴击后才能触发灼眼，灼眼单独判定暴击。</p>
    <div class="senseMini"><div><span>命中类型</span><span>命中次数</span><span>判定前暴击率</span></div>
      ${[...hits,eye].map(v=>`<div><span>${v===eye?'灼眼':v.seals+' 印'}</span><span>${fmt(v.hits)}</span>
        <b class="${v.cr>1?'senseWarm':''}">${percent(v.cr)}</b></div>`).join('')}</div>
    <p>只把超出 100% 的部分算作溢出。上表是全部场次的命中数，灼眼不继承主动重击的印数暴击加成。</p>
    <details><summary>比较两类增伤</summary><p>保持本次所有命中不变，同时假设各自加 4.959 个百分点。只加重击伤害约 +${fmt(charged.bonusStep)} DPS，只加普攻伤害约 +${fmt(skills.normal?.bonusStep)}。这是按逐击增伤区间推算的局部差值，实际换武器还会改变其他属性。</p></details></div>`;
}
function explanation(m){
  const up=m.trials.find(t=>t.stat==='atk%'&&t.group==='increment');
  const lower=m.trials.find(t=>t.stat==='atk%'&&t.group==='remove');
  const lost=m.trials.find(t=>t.stat==='er'&&t.group==='remove');
  const app=m.applications[m.element]||0;
  if(m.role==='support'&&lower)return `<div class="senseInset"><b>本人直伤低，队友仍依赖她的攻击力</b>
    <p>单加 4.959 个百分点攻击力，全队 ${merge(up)}。若去掉圣遗物上的全部百分比攻击，队友合计 ${signed(lower.others)}，本人 ${signed(lower.own)} DPS。</p>
    <p>这是大幅减属性的对照，只能说明这部分攻击的重要性。尼可的一命投影记在触发者名下。</p></div>`;
  if(m.role==='offfield'&&lost)return `<div class="senseInset"><b>每场约 ${fixed(app,1)} 次${elements[m.element]}元素附着事件</b>
    <p>从圣遗物移除全部充能后，队伍 ${merge(lost)} DPS。其中另外三人合计 ${signed(lost.others)}。这是专门检查循环依赖的对照。</p></div>`;
  return '';
}
function overview(m){
  const total=m.total;
  const [k,main]=Object.entries(m.groups).sort((a,b)=>b[1].dps-a[1].dps)[0];
  const axes=m.axes.map(s=>s.endsWith('%')&&Object.hasOwn(elements,s.slice(0,-1))?stats[s]+'加成':({cd:'暴击伤害',em:'元素精通'}[s]||shortStat(s)));
  return `<div class="senseStats"><span>个人 DPS<b>${fmt(total.dps)}</b></span><span>平均站场<b>${fixed(m.seconds,1)} 秒</b></span><span>后台伤害占比<b>${pct(total.off)}</b></span></div>
    <h3>${kindName[k]}占个人伤害 ${pct(main.dps/total.dps)}</h3>
    ${skillView(m)}
    <h3>${m.role==='support'?'继续堆属性的局部收益':'哪些属性有明显收益'}</h3>
    <div class="senseAxes">${axes.map(a=>`<span>${safe(a)}</span>`).join('')}</div>
    <p>${m.role==='support'?'单加攻击只让本人多打少量伤害，减少攻击却可能影响全队。详见下方对照。':''}按本档对团队 DPS 的影响筛选。每项增量超过波动范围，且达到最大增量的一成。充能单独检查。</p>
    <button class="senseMore" data-sense-tab="gain">查看每项收益和合法互换 ${icon('right',15)}</button>
    ${primary(m)}${explanation(m)}
    <details class="armMethod"><summary>命中时的平均属性</summary>
    <p>以下是按伤害加权的命中记录。攻击 ${fmt(total.atk)}，生命 ${fmt(total.hp)}，精通 ${fmt(total.em)}，元素伤害加成 ${pct(total.elementBonus)}。可暴击伤害的未截断暴击率 ${percent(total.cr)}，溢出 ${fixed(total.over*100,3)} 个百分点，暴击伤害 ${pct(total.cd)}。</p>
    <p>面板、增益时段和具体招式共同决定这些值。技能分组按伤害标签，投影等外部效果按引擎归属计一次。</p></details>`;
}
function tableRow(r,base,doc,caption,amount=''){
  return `<details class="senseRow"><summary>
    <span>${safe(caption)}${amount?`<small>${safe(amount)}</small>`:''}</span><span>${merge(r)}</span>${icon('down',14)}</summary>
    <div class="senseDetail"><div class="split"><span>团队 ${fmt(base)} → ${fmt(r.mean)}</span><b>${deltaPct(r.delta/base)}</b></div>
    <div class="senseMini"><div><span>归属</span><span>平均 Q 次数</span><span>DPS 变化</span></div>
      ${r.members.map((v,i)=>`<div><span>${safe(nameOf(doc.members[i].name))}</span><span>${fixed(r.q[i],3)}</span><b>${signed(v)}</b></div>`).join('')}</div>
    <small>本人 ${signed(r.own)}，其余三人合计 ${signed(r.others)} DPS。分项四舍五入。</small></div></details>`;
}
function byGain(doc,m,slot){
  const sorted=kind=>m.trials.filter(r=>r.group===kind).sort((a,b)=>b.delta-a.delta);
  const rows=sorted('increment');
  const ref=doc.confirm, confirmations=ref.rows.filter(t=>t.slot===slot);
  const magnitude=Math.max(1,...rows.map(t=>Math.abs(t.delta)));
  return `${confirmations.length?`<section class="senseConfirm"><h3>换一条副词条 · 独立复测</h3>
      <p>锁定改法后更换种子，每组 ${fmt(ref.n)} 对。基准 ${fmt(ref.base)} DPS。</p>
      ${confirmations.map(r=>tableRow(r,ref.base,doc,moveText(r.stat))).join('')}</section>`:''}
    <h3>只增加一项属性</h3>
    <p>每项 ${doc.n} 对，保留原手法。数值是全队 DPS 的变化，点开可看每个人。± 为配对差值约 95% 的区间半宽。</p>
    <div class="senseRates">${rows.map(r=>{
      const amount=r.stat==='em'?'+'+fixed(r.step,4):'+'+Number((r.step*100).toFixed(3))+'%';
      return `<div style="--extent:${percent(Math.abs(r.delta)/magnitude,3)}" class="${shade(r)}">${tableRow(r,doc.mean,doc,stats[r.stat],amount)}</div>`;
    }).join('')}</div>
    <p>副词条每次增加一条平均值。元素伤害沿用百分比攻击力的增量，只做假设测试。未扣除已有词条。</p>
    <details class="armMethod"><summary>全部合法互换 · ${sorted('transfer').length} 组</summary>
      <p>从左侧减一条，给右侧加一条。逐项核对五件圣遗物和预算上限。这里使用原案同批 ${doc.n} 场。</p>
      ${sorted('transfer').map(r=>tableRow(r,doc.mean,doc,moveText(r.stat))).join('')}</details>
    <details class="armMethod"><summary>去掉一类圣遗物属性</summary>
      <p>保留装备和动作，移除圣遗物贡献的整项数值，观察已经生效的增益和循环依赖。此组只用于诊断。</p>
      ${sorted('remove').map(r=>tableRow(r,doc.mean,doc,stats[r.stat],percent(r.step,3))).join('')}</details>`;
}
function cyclePanel(doc,rolls){
  const points=doc.timing.filter(t=>t.mode==='original'),r=points[rolls],base=points[2];
  const alt=doc.timing.find(t=>t.mode==='noFallback'&&t.rolls===rolls);
  const min=Math.min(...points.map(v=>v.mean))*.985,max=Math.max(...points.map(v=>v.mean));
  const prefix=points[3];
  return `<section class="senseCycle">
    <h3>多一条充能，能多打几次双 E</h3>
    <p>从 2 条到 3 条，Q 总数都是 ${fmt(base.q)}。需要先 E 再 Q 的上场次数从 ${base.pre} 降到 ${prefix.pre}，Q 期间双 E 命中从 ${fmt(base.ee)} 增至 ${fmt(prefix.ee)} 次。</p>
    <div class="senseInspect split"><b>${rolls} 条 · ${percent(1+rolls*.05508,3)}</b><span>${fmt(r.mean)} DPS</span></div>
    <div class="senseBars" role="group" aria-label="烟绯充能词条数，从零到八条">${points.map(t=>
      `<button data-charge-roll="${t.rolls}" aria-label="${t.rolls} 条充能，${fmt(t.mean)} DPS" aria-pressed="${rolls===t.rolls}">
       <span><i style="height:${percent((t.mean-min)/(max-min),4)}"></i></span><b>${t.rolls}</b></button>`).join('')}</div>
    <small>点选充能条数 · 纵轴从 ${fmt(min)} DPS 起</small>
    <div class="senseStats"><span>平均 Q<b>${fixed(r.q/doc.n,2)}</b></span><span>Q 内双 E<b>${percent(r.ee/r.q,2)}</b></span><span>相对原案<b class="${shade(r)}">${signed(r.delta)}</b></span></div>
    <div class="senseInset"><b>每次开 Q 的平均时刻</b><div class="senseTimeline">${r.times.map(([n,t],i)=>`<span><small>第 ${i+1} 次</small><b>${fixed(t)} 秒</b><small>${fmt(n)} 场</small></span>`).join('')}</div>
      <p>平均每场有 ${fixed(r.during,2)} 次主动重击命中处于 Q 期间，其中 ${fixed(r.song)} 次同时处于流浪乐章增益期。</p>
      ${alt?`<p>同为 ${rolls} 条，停用缺能时提前 E 的分支后，团队 DPS 为 ${fmt(alt.mean)}。</p>`:''}</div>
    <p>每档 ${doc.n} 场。只改烟绯充能数值，不扣除其他属性。检查可用配装，请看「词条收益」里的合法互换。</p>
    <div class="senseMini"><div><span>充能词条</span><span>Q 内双 E</span><span>相对 2 条</span></div>
      ${points.map(t=>`<div class="${t===r?'senseSelected':''}"><span>${t.rolls} 条${t===base?' · 原案':''}</span><span>${fmt(t.ee)} / ${fmt(t.q)}</span><span>${merge(t)}</span></div>`).join('')}</div>
    </section>`;
}
function profileCSV(doc){
  const rows=[['角色','实验','属性','增量','场次','基准DPS','实验DPS','差值','95%半宽','本人差值','队友差值',...doc.members.map(m=>nameOf(m.name)+'差值'),'种子起点']];
  for(const [slot,m] of doc.members.entries()){
    const add=(r,type,amount,n,mean,seed)=>rows.push([nameOf(m.name),type,moveText(r.stat),amount,n,mean,r.mean,r.delta,r.half,r.own,r.others,...r.members,seed]);
    for(const r of m.trials)add(r,({increment:'单增',remove:'整项移除',transfer:'合法互换'})[r.group],r.step,doc.n,doc.mean,doc.seed);
    for(const r of doc.confirm.rows.filter(r=>r.slot===slot))add(r,'独立确认',1,doc.confirm.n,doc.confirm.base,doc.confirm.seed);
  }
  return rows;
}
const crossLabels=[
  ['法器','流浪乐章','群王局戏'],
  ['套装','饰金四件','魔女四件'],
  ['双暴','暴击头','暴伤头'],
  ['攻精','偏精通','偏攻击'],
  ['充能','2 条','3 条']
];
function crossValid(x,doc,script){
  if(x?.version!=='party-cross-1'||x.engine!==doc.engine||x.seedSpace!==doc.seedSpace||
     x.team!=='oracle'||x.gold!==12||x.phase!==2||x.source!==script||x.example!==15||
     !Number.isSafeInteger(x.seed)||x.seed===doc.seed||x.n!==2048||x.samples!==32*x.n||
     !Array.isArray(x.rows)||x.rows.length!==32)return false;
  const near=(a,b)=>Math.abs(a-b)<.004;
  return x.rows.every((r,j)=>{
    const [c,w,ref,s,main,rolls,level]=r.member||[];
    if(!Array.isArray(rolls)||rolls.length!==5)return false;
    const v=Object.fromEntries(rolls);
    if(r.index!==j||c!==6||ref!==5||level!==100||w!==(j&1?'clashofkings':'thewidsith')||
       s!==(j&2?'crimsonwitchofflames':'gildeddreams')||main?.join()!==(j&4?'em,pyro%,cd':'em,pyro%,cr')||
       v.cr!==(j&4?15:14)||v.cd!==(j&4?13:14)||v.em!==(j&8?4:6)||v.er!==(j&16?3:2)||
       v['atk%']!==(j&8?6:4)-(j&16?1:0))return false;
    return [r.mean,r.half,r.driver,r.rate,r.over].every(validNumber)&&r.mean>0&&r.over<=r.rate&&r.mean>=r.driver&&
      [r.vape,r.total,r.double,r.q].every(n=>Number.isSafeInteger(n)&&n>=0)&&r.vape<=r.total&&
      r.double<=r.q&&near(x.rows[0].mean+r.delta,r.mean)&&r.edges?.length===5&&r.edges.every(([d,h],i)=>{
        const prev=x.rows[j^(1<<i)];
        return validNumber(h)&&near(prev.mean+d,r.mean)&&near(prev.edges?.[i]?.[0],-d)&&near(prev.edges?.[i]?.[1],h);
      });
  });
}
function crossCSV(x){
  const header=['组合','法器','精炼','套装','头冠','攻击%条数','精通条数','暴击率条数','暴伤条数','充能条数',
    '团队DPS','烟绯DPS','相对原案','95%半宽','暴击溢出率','Q内双E','Q次数','蒸发','可附着重击','场次','起始种子'];
  for(const [title] of crossLabels)header.push('仅切换'+title+'的DPS变化','95%半宽');
  return [header,...x.rows.map((r,j)=>{
    const v=Object.fromEntries(r.member[5]);
    const pick=i=>crossLabels[i][j&(1<<i)?2:1];
    return [j,pick(0),5,pick(1),pick(2),v['atk%'],v.em,v.cr,v.cd,v.er,r.mean,r.driver,r.delta,r.half,
      r.over,r.double,r.q,r.vape,r.total,x.n,x.seed,...r.edges.flatMap(([d,h])=>[-d,h])];
  })];
}
function crossPanel(x,mask){
  if(!x)return '<div class="loading">正在核对 32 套配装…</div>';
  if(x.error)return '<p>配装数据暂时无法核对。</p><button class="textbtn" data-sense-tab="kit">重新读取</button>';
  const r=x.rows[mask],v=Object.fromEntries(r.member[5]),base=x.rows[0];
  const lead=x.rows.reduce((a,b)=>a.mean>=b.mean?a:b);
  const name=mask===0?'第三轮原案':mask===15?'网络复选案':'自选组合';
  return `<section class="kitView">
    <div class="kitKpi"><div class="split"><b>${name} · 12 金</b><span>各测 ${fmt(x.n)} 场</span></div>
      <div class="kitNumber"><strong>${fmt(r.mean)}</strong> DPS
      <b class="${shade(r)}">${deltaPct(r.delta/base.mean)}</b></div>
      <div>同种子原案 ${fmt(base.mean)}　${merge(r)}</div>
      <div class="kitSplit"><span>暴击溢出<b>${percent(r.over)}</b></span>
        <span>重击蒸发<b>${percent(r.vape/r.total,1)}</b></span>
        <span>Q 内双 E<b>${percent(r.double/r.q,1)}</b></span></div></div>
    <div class="kitChoices">${[...new Set([0,15,lead.index])].map(i=>`<button data-kit="${i}" aria-pressed="${i===mask}">${i===0?'原案':i===15?'网络复选案':'组内最高'}</button>`).join('')}</div>
    <div class="kitLead"><b>烟绯 6 命 · 100 级 · 精五</b><small>切换后的 DPS 变化</small></div>
    ${crossLabels.map(([label,a,b],i)=>{
      const next=mask^(1<<i),on=mask&(1<<i);
      const [d,half]=r.edges[i];
      return `<div class="kitLine"><span>${label}</span><div role="group" aria-label="${label}">${[a,b].map((title,j)=>`<button data-kit="${(mask&~(1<<i))|(j<<i)}" aria-pressed="${!!on===!!j}">${title}</button>`).join('')}</div>
        <button class="kitDelta" data-kit="${next}" aria-label="切换${label}">${merge({delta:-d,half})}</button></div>`;
    }).join('')}
    <div class="kitRolls">精通沙 · 火伤杯 · ${mask&4?'暴伤头':'暴击头'}<br>攻击 ${v['atk%']}　精通 ${v.em}　暴率 ${v.cr}　暴伤 ${v.cd}　充能 ${v.er} 条</div>
    <p>点选任一项，其余四项保持不变。右边是切换到另一项的团队 DPS 差和配对 95% 区间半宽。各项有联动，不能把差值直接相加。</p>
    <details class="armMethod"><summary>为什么换武器也要试换头</summary>
      <p>群王局戏提供暴击率。只换武器时，暴击溢出从 ${percent(base.over)} 变为 ${percent(x.rows[1].over)}。同时改暴伤头和双暴分配，溢出为 ${percent(x.rows[5].over)}。溢出按可暴击伤害加权，重击蒸发只统计可附着的主动重击。</p>
      <p>「双暴」同时调头冠和一条双暴。「攻精」互换两条攻击与精通。「充能」用一条攻击换充能。其余三人的配装和全队手法固定。</p>
      <p>此处复测的是配装网络调试时在 4,096 案中提名、再经模拟筛选的一案。原案也用新种子重测，和画像页的 512 场均值略有不同。最高值仅限这 32 套，未校正多重比较。全部 65,536 场都用于分析，不参与主榜和训练。</p>
      <small>种子起点 ${x.seed} · 120 秒单体</small></details>
    ${gearStudyLink()}
    <button class="learnLink studyLink" data-kit-file><span>${icon('download',15)}32 套配装与逐项差值</span><b>CSV</b></button>
  </section>`;
}
function openActor(doc,i,tab,rolls,cross=null,mask=15){
  const m=doc.members[i];
  return `${actorHead(doc,i,tab==='kit')}
    <div class="senseNav" role="group" aria-label="分析项目">${Object.entries(pills).filter(([k])=>i===0||!['cycle','kit'].includes(k)).map(([k,label])=>`<button data-sense-tab="${k}" aria-pressed="${tab===k}">${label}</button>`).join('')}</div>
    ${tab==='gain'?byGain(doc,m,i):tab==='cycle'?cyclePanel(doc,rolls):tab==='kit'?crossPanel(cross,mask):overview(m)}
    ${typeof roleAtlas!=='undefined'&&enabled('roles2')?`<button class="learnLink studyLink" data-atlas="oracle" data-atlas-view="line" data-tier="12" data-proof="2" data-atlas-member="${i}"><span>${icon('chart',15)}${safe(nameOf(m.name))}的逐金变化</span><b>七队画像 ${icon('right',14)}</b></button>`:''}
    ${typeof effectLink==='undefined'?'':effectLink(m.name)}
    <details class="armMethod"><summary>计算口径与角色分工</summary>
      <p>长柄 13518 是预览版武器编号，脚本名为 carpio。</p>
    <p>固定 120 秒单体。每 6 秒掉一颗 2 能量的无色微粒。萍末 E 暂按 4 颗水微粒，延迟 100 帧。角色画像取自第三轮 12 金主案，每项只改变注明的变量。</p>
      <p>按伤害归属，最高者标为主力，站场达到四分之一显示站场主力。其他成员的个人占比低于 5% 标为辅助，其余若一半以上伤害在后台打出则标为后台副 C。该标签只描述本档，模型可读取实际占比。</p>
      <p>各组逐场配对，未校正多重比较。单项增量和整项移除只做诊断，全部对照均不参与主榜选优。不含换装实验，共 ${fmt(doc.unique)} 个不重复的脚本与种子组合。</p>
      <p>原案种子 ${doc.seed}<br>独立复测种子 ${doc.confirm.seed}</p>
    </details>
    <button class="learnLink studyLink" data-sense-file><span>${icon('download',15)}四人属性与互换记录</span><b>CSV</b></button>
    <button class="learnLink studyLink" data-result="oracle" data-g="12" data-work-phase="2"><span>回到第三轮主案</span><b>查看配装 ${icon('right',14)}</b></button>`;
}
async function open(name='yanfei',view='portrait',initial=3,choice=15){
  if(!enabled('profile'))return;
  dialog('角色画像 · 烟绯与尼可','<div id="profileBox" class="loading">正在核对 12 金原案…</div>');
  const box=$('#profileBox');
  try{
    const p=point(teams.oracle,12,'exact');
    const [doc,d]=await Promise.all([getJSON('profile',Date.now()),p?.[5]===2?getJSON('oracle-12',p[8]):archived(teams.oracle,12,2)]);
    if(!verified(doc,d,index.meta,await digestBody(d)))throw Error('profile archive');
    if(!box.isConnected)return;
    let i=Math.max(0,doc.members.findIndex(m=>m.name===name));
    let tab=Object.hasOwn(pills,view)?view:'portrait',rolls=Number.isInteger(initial)&&initial>=0&&initial<=8?initial:3;
    let mask=Number.isInteger(choice)&&choice>=0&&choice<32?choice:15;
    let cross=null,pending=false;
    const readGrid=async()=>{
      if(pending||cross&&!cross.error)return;
      pending=true;cross=null;
      try{
        const data=await getJSON('cross',Date.now());
        const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(d.script));
        const source=Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
        if(!crossValid(data,doc,source))throw Error('different comparison');
        cross=data;
      }catch{cross={error:true}}
      pending=false;
      if(box.isConnected&&tab==='kit')draw(null,true);
    };
    const draw=(focus,keep=false)=>{
      if(i>0&&['cycle','kit'].includes(tab))tab='portrait';
      if(tab==='kit'&&!cross)readGrid();
      const scroll=$('#dialogbody').scrollTop;
      box.className='';
      box.innerHTML=openActor(doc,i,tab,rolls,cross,mask);
      $('#dialogbody').scrollTop=keep?scroll:0;
      if(focus)$(focus,box)?.focus({preventScroll:true});
    };
    draw();
    box.addEventListener('click',e=>{
      const b=e.target.closest('button')?.dataset;
      if(!b)return;
      if(b.actor!=null){i=+b.actor;draw('[data-actor="'+i+'"]')}
      if(b.kit!=null){mask=+b.kit;draw(null,true)}
      if(b.kitFile!=null&&cross?.rows)saveWeaponSheet('kirara-oracle-12-loadouts.csv',crossCSV(cross));
      if(b.senseTab){tab=b.senseTab;if(cross?.error)cross=null;draw('.senseNav [data-sense-tab="'+tab+'"]')}
      if(b.chargeRoll!=null){rolls=+b.chargeRoll;draw('[data-charge-roll="'+rolls+'"]',true)}
      if(b.portraitShare!=null)copy(home()+'?profile='+doc.members[i].name+'&panel='+tab+(tab==='cycle'?'&rolls='+rolls:tab==='kit'?'&kit='+mask:'')+'#view=board&team=oracle&g=12&phase=2');
      if(b.senseFile!=null)saveWeaponSheet('kirara-oracle-12-profile.csv',profileCSV(doc));
    });
  }catch{
    if(box.isConnected)box.innerHTML='<p>暂时无法核对原案和画像数据。</p><button class="textbtn" data-portrait="yanfei">重新读取</button>';
  }
}
return {link,open,verified,profileCSV,cyclePanel,openActor,crossValid,crossCSV,crossPanel};
})();
