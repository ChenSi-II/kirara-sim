// Automatic roster search has its own cohorts, seeds and progress.
(() => {
  'use strict';
  const root = document.querySelector('#scout');
  if (!root || !window.kiraraKits || !new URLSearchParams(location.search).has('scout')) return;
  const {data,roles,stats,hits,eligible} = window.kiraraKits;
  const element = {pyro:'火',hydro:'水',cryo:'冰',electro:'雷',anemo:'风',dendro:'草',geo:'岩'};
  const weapon = {SWORD_ONE_HAND:'单手剑',CATALYST:'法器',CLAYMORE:'双手剑',BOW:'弓',POLE:'长柄武器'};
  const modes = {audit:'全量试跑',short:'分配初选',wide:'手法复选',deep:'深搜复测',reuse:'跨队复用'};
  const tone = {pyro:'#bc4b35',hydro:'#1869a5',cryo:'#267889',anemo:'#168369',geo:'#a16207',electro:'#8757af',dendro:'#53801a'};
  const fmt = x=>Number(x).toLocaleString('zh-CN');
  const sign = x=>(x>0?'+':'')+fmt(x);
  const esc = x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const $ = sel=>root.querySelector(sel);
  const el = e=>`<i class="scEl" style="--tone:${tone[e]}">${element[e]}</i>`;
  const list = (s,l)=>[...s].map(k=>l[k]).join(' · ');
  const query = new URLSearchParams(location.search);
  const initial = query.get('scout');
  let tab = ['teams','kits','method','reuse','gap','ladder','unseen','builds','value'].includes(initial)?initial:'';
  if(tab==='reuse')tab='teams';
  let current = null, cohort = initial==='reuse'?'reuse':'', max = 12, word = '', filter = '', role = '';
  let previous = null;
  try {previous=JSON.parse(localStorage.getItem('kirara.scout.1'))} catch {}
  root.innerHTML = `
    <div class="scHead">
      <div class="scHeading"><span class="avatar pyro" style="--size:44px" aria-hidden="true"><i class="portrait" style="background-position:50% 100%"></i></span><div><b>烟绯 <em>4 金</em> 自动组队</b><span id="scPulse" role="status">正在读取进度</span><button id="gapPulse" data-gap-tab="depth" hidden></button><button id="restartPulse" data-gap-tab="restart" hidden></button></div></div>
      <div class="scNav" aria-label="自动组队视图">
        <button data-sc="teams">选队结果</button><button data-sc="gap">搜索对照</button><button data-sc="kits">角色标签</button><button data-sc="method">筛选验证</button>
      </div>
    </div><div id="scTrack"><span></span></div>
    <button id="goldLine" data-sc="value" hidden></button>
    <button id="practicalLine" data-sc="builds" hidden></button>
    <div class="scStudies">
      <button id="rosterLine" data-sc="ladder" hidden></button>
      <button id="unseenLine" data-sc="unseen" hidden></button>
    </div>
    <div id="scBody" hidden></div>`;
  root.hidden=false;
  function describe(key) {
    const r=data[key];
    const pol=['','显阳','洞阴','显阳与洞阴'][r.polarity];
    const grade=['无','低','中','高'];
    return `<article class="scKit">
      <div class="scName">${el(r.element)}<b>${esc(r.name)}</b><span>${weapon[r.type.slice(7)]} · ${r.cost? r.cost+' 能量':'特殊资源'}</span></div>
      <strong>${list(r.roles,roles)}${pol?' · '+pol:''}</strong>
      <p>${list(r.stats,stats).replace('元素伤害',element[r.element]+'伤')}<br>${list(r.hits,hits)}</p>
      <div class="scTimes">${[r.field?'站场约 '+r.field+' 秒':'',r.setup?'启动约 '+r.setup+' 秒':'',r.window?'窗口 '+r.window+' 秒':''].filter(Boolean).join(' ・ ')}</div>
      <p class="scNote">${esc(r.note)}</p>
      ${r.gifts.length?'<small>可提供　'+esc(r.gifts.join(' / '))+'</small>':''}
      <small>后台附着 ${grade[r.app]}　后台伤害 ${grade[r.off]}　供能 ${grade[r.supply]}</small>
      <small>${key==='yanfei'?'本轮前台':eligible.includes(key)?'已参与组队':'本轮未入池'}${r.assumedParticles?' · 战技暂按 4 球':''}</small>
    </article>`;
  }
  const teamName = key=>key.split('+').map(k=>data[k].name).join(' · ');
  function comparison(r,names,p) {
    if(!r.before || p!==r.plans[0]) return '';
    const i=Math.floor(r.axis/2), now=p.gear[i], old=r.before.gear[i];
    const change = r.axis%2 ? (old[1]===now[1]?now[1]+' 精'+old[2]+' → 精'+now[2]:old[1]+' → '+now[1]) : old[0]+'命 → '+now[0]+'命';
    return `<div class="scGain"><b>第 4 金　${esc(names[i])} · ${esc(change)}</b>
      <div>${fmt(r.before.dps)} → ${fmt(p.dps)}　<strong>${sign(r.delta)} DPS</strong>（${r.delta>=0?'+':''}${(100*r.delta/r.before.dps).toFixed(1)}%）</div>
      <small>配对差值 95% 误差约 ±${fmt(r.margin)}。撤回一金后沿用原手法及圣遗物，3 金未独立寻优。${Math.abs(r.delta)<=r.margin?'方向尚不明确。':''}</small></div>`;
  }
  function card(r,p,brief=false) {
    const keys=['yanfei',...r.key.split('+')], names=keys.map(k=>data[k].name);
    const spending = p.slot.map((v,i)=>v? names[i>>1]+(i%2?'武器':'角色')+v:'').filter(Boolean);
    return `<div class="scPlan">${brief?'':`<strong>${fmt(p.dps)} DPS</strong>　`}<small>标准误 ${fmt(Math.round(p.se))} · ${p.n} 轮</small>
      <div class="scUnits">${p.gear.map(([con,w,ref,set],i)=>`<div>${el(data[keys[i]].element)}
       <b>${esc(names[i])} ${con}命</b><span>${esc(w.replace('长柄13518','Carpio 13518').replace('长柄13519','金滕之镗'))} 精${ref}</span>
       <small>${esc(set)} · 伤害占 ${p.share[i]}% · Q ${p.burst[i]} 次</small></div>`).join('')}</div>
      <p>投入　${esc(spending.join(' / '))}</p>
      ${comparison(r,names,p)}
      <p>大合仪覆盖 ${p.rite}%　重击 ${p.hits} 次　蒸发 ${p.vapor}%　融化 ${p.melt}%</p>
      <p>${Number.isFinite(p.inside)?`Q 内重击 ${p.inside} 次　`:''}烟绯 Q 内双 E 命中 ${p.doubleE} 次　暴击溢出 ${p.excess[0]} 个百分点</p>
      <small>${esc(p.order.map(i=>names[i]).join(' → '))}<br>${esc(p.action)}</small></div>`;
  }
  function team(r,idx) {
    const p=r.plans[0];
    const depthKey=Object.entries(window.kiraraScale?.panels||{}).find(([,q])=>q.key===r.key)?.[0];
    const intro=[r.legacy?r.legacy.split(' · ').pop():'',r.minor?'合仪':'无合仪',r.sustain,...r.paths].filter(Boolean);
    return `<details class="scTeam"><summary><span class="scNum">${idx}</span>
      <div><b>${esc(teamName(r.key))}</b><small>${esc(intro.join(' · '))}</small></div>
      <strong>${fmt(p.dps)}<small>DPS ＋</small></strong></summary>
      <div class="scInside"><p>入选途径　${esc(r.intake)} · ${r.splits} 种金数分配 · 本轮试过 ${fmt(r.checked)} 套</p>
      <small>初筛名次　试跑 ${fmt(r.position.pilot)}　网络 ${fmt(r.position.net)}　标签 ${fmt(r.position.prior)}${r.res.length?'　共鸣 '+r.res.map(e=>element[e]).join(' / '):''}</small>
      ${depthKey?`<button class="gapPick" data-gap-pick="${esc(depthKey)}">查看 32,768 套加深搜索 · 从零 ${fmt(window.kiraraScale.panels[depthKey].cold.plans['64'].dps)} ›</button>`:''}
      ${card(r,p)}
      ${r.plans.slice(1).map((other,i)=>`<details class="scAlt"><summary>备选 ${i+1}　${fmt(other.dps)} DPS　${sign(other.dps-p.dps)}</summary>${card(r,other)}</details>`).join('')}</div></details>`;
  }
  function transferTeam(r,idx){
    const [after,before]=r.plans;
    const state=Math.abs(r.diff)<=r.margin?'差异不明':r.diff>0?'提高':'下降';
    return `<details class="scTeam"><summary><span class="scNum">${idx}</span>
      <div><b>${esc(teamName(r.key))}</b><small>${state} · ${sign(r.diff)} DPS · ${esc(r.sustain)}</small></div>
      <strong>${fmt(after.dps)}<small>DPS ＋</small></strong></summary>
      <div class="scInside"><p>手法来源　${esc(r.src)} · 试过 384 套</p>
      <div class="scGain"><b>${fmt(before.dps)} → ${fmt(after.dps)}　${sign(r.diff)} DPS</b>
        <small>配对差值 95% 误差约 ±${fmt(r.margin)}　烟绯 Q ${before.burst[0]} → ${after.burst[0]} 次</small></div>
      ${card(r,after)}
      <details class="scAlt"><summary>查看原方案 · ${fmt(before.dps)} DPS</summary>${card(r,before)}</details>
      </div></details>`;
  }
  // A single fixed matrix of 128 simulator measurements. Controls only look
  // up cells. Never estimate combinations by adding effects of single edits.
  const roster=window.kiraraRosterView?.({root,data,card,teamName,fmt,sign,esc});
  const gold=window.kiraraGoldView?.({root,data,card,teamName,fmt,sign,esc,query,
    open:()=>{tab='value';render();root.scrollIntoView({block:'start'})}});
  const unseen=window.kiraraUnseenView?.({root,data,card,teamName,fmt,sign,esc});
  const practical=window.kiraraPracticalView?.({root,data,card,teamName,fmt,sign,esc,query,
    open:(key)=>{tab='builds';practical.pick(key);render();root.scrollIntoView({block:'start'})}});
  const experiment=window.kiraraGap;
  const expNames={matrix:'莲灯复盘',partners:'十队对照',depth:'加深搜索',restart:'重复验证'};
  let exp=Object.hasOwn(expNames,query.get('exp'))?query.get('exp'):['original','network','cap'].includes(query.get('exp'))?query.get('exp'):'matrix';
  let mask=/^\d{1,3}$/.test(query.get('mix')||'')&&Number(query.get('mix'))<128?Number(query.get('mix')):124;
  const labels=experiment?.labels||{};
  const alias=key=>Object.values(labels).find(v=>v[0]===key)?.[1]||'';
  const med=arr=>arr.slice().sort((a,b)=>a-b)[1];
  const asPct=x=>(x>0?'+':'')+x.toFixed(1)+'%';
  const lift=x=>x>0?'gapUp':x<0?'gapDown':'';
  const detail=window.kiraraDepthView?.({card,teamName,fmt,sign,esc,lift,labels});
  let picked=query.get('pick')||'';
  const savedDepth='kirara.scout.scale.1';
  const statusData={};
  const verified=window.kiraraScale;
  if(verified&&!verified.partial){
    for(const mode of ['cold','early']){
      const teams=Object.entries(verified.panels).filter(([,p])=>p[mode]).map(([key,p])=>({
        key,gen:64,done:true,samples:105408+(mode==='cold'?4:5)*2048,
        dps:['3','16','64'].map(j=>p[mode].plans[j].dps)
      }));
      statusData[mode]={at:0,teams};
    }
  }
  let lastDepth={},busyDepth=false;
  try{lastDepth=JSON.parse(localStorage.getItem(savedDepth))||{}}catch{}
  // This panel compares a fresh replication with the exploratory matrix.
  // Only the selected matrix changes. The endpoint clock is always from
  // the original instrumented sample.
  const replica=window.kiraraReplication;
  let resampled=!!replica&&query.get('batch')==='2048';
  function proofPanel(){
    if(!replica)return '';
    const [first,again]=replica.details;
    const row=(x,j)=>`<div>
      <span>${j} 项</span>
      <span>${x.above} / ${x.size}</span>
      <span>${again.bins[j].above} / ${x.size}</span>
      <button data-proof-key="${again.bins[j].best}" aria-label="载入改 ${j} 项的复测最高方案">${fmt(again.bins[j].score)}</button>
    </div>`;
    const g=again.barrier;
    const tie=replica.precision[1].vsFirst;
    const best=replica.precision[126].vsOld;
    const m=again.bins[3];
    return `<details class="scAlt gapProof"><summary>一次改几项，才可能超过起点？</summary>
      <p>从广筛出发，每项都只有两种选法。下表统计 128 个组合中，有几种方案的实测均值高于广筛。点数字可在上方载入复测分数最高的那一种。</p>
      <div class="gapRows"><div><span>改动</span><span>首批 512</span><span>复测 2,048</span><span>复测最高</span></div>
        ${first.bins.map(row).join('')}</div>
      <p>改 3 项的 ${m.size} 种组合里，复测有 ${m.above} 种高于起点。只换烟绯词条再独立跑 8,192 场，配对差 ${sign(tie.value)} ± ${fmt(tie.half)} DPS。表中只比均值，小差距可能受抽样影响。</p>
      <p>如果每步只换 1 项，即使允许回退和绕路，从全广筛到全专场也至少要先承受 ${fmt(g.loss)} DPS 的下降。下方是一条途中最低分最高的路线。仅限这 128 个组合的 2,048 场均值。</p>
      <div class="gapRoute">${g.path.map((t,i)=>`<button data-proof-key="${t}" aria-label="载入路径第 ${i+1} 步"><small>${i?'第 '+i+' 步':'起点'}</small>${fmt(replica.cells[t].dps)}</button>`).join('')}</div>
      <small>上方 8,192 场和这里的 2,048 场分别使用独立种子。误差为单项配对差约 95% 区间半宽，未校正多重比较。</small>
    </details>
    <details class="scAlt gapProof"><summary>高分组合再跑 8,192 场</summary>
      <p>按首轮结果预先选定四个高分组合。它们的手法和双西风相同，只交叉替换烟绯和辅助的圣遗物词条。</p>
      <div class="gapRows"><div><span>烟绯</span><span>辅助</span><span>8,192 场</span><span>较专场</span></div>
      ${[124,125,126,127].map(k=>`<div><span>${k&1?'专场':'广筛'}</span><span>${k&2?'专场':'广筛'}</span><span>${fmt(replica.precision[k].dps)}</span><span>${sign(replica.precision[k].vsOld.value)}</span></div>`).join('')}</div>
      <p>烟绯均为 6 命、群王局戏精 5、魔女四件套，精通沙与火伤杯。副词条顺序为攻击%、精通、暴击、暴伤、充能。</p>
      <small>专场　暴伤头 · 4 / 6 / 14 / 10 / 2<br>广筛　暴击头 · 3 / 7 / 5 / 19 / 2</small>
      <p>保留专场的辅助词条，换成广筛烟绯词条，配对差 ${sign(best.value)} ± ${fmt(best.half)} DPS。这是用旧答案交叉得到的改法，单列对照，旧榜未改动。</p>
      <small>这组复测不参与 2,048 场矩阵排名和从零搜索。</small></details>`;
  }
  function gapOverview(){
    const {matrix:m,replay,paired}=experiment;
    const start=paired.byKey[labels.lily[0]][0][0];
    const presets=[[0,'全广筛'],[15,'只换配装'],[64,'只换烟绯动作'],[112,'只换手法'],[124,'手法＋双西风'],[127,'全专场']];
    const names=['烟绯词条','三位辅助词条','萍末武器','行秋武器','出场顺序','辅助动作','烟绯动作'];
    const actions=[['广筛','专场'],['广筛','专场'],['和璞鸢','西风长枪'],['祭礼剑','西风剑'],['萍末先手','行秋先手'],['尼可 EQ','尼可仅 E'],['预设 AZ×6','逐段重击']];
    const a=m.observed[0],b=m.observed[127];
    return `<div class="gapIntro"><div><strong>同一支莲灯，差了近五万 DPS</strong>
      <small>烟绯 6 命 · 尼可 2 命 · 萍末 0 命 · 行秋 6 命</small></div>
      <div class="gapEnds"><div>广筛首选<b>${fmt(start)}</b></div><span>→</span><div>旧专场<b>${fmt(replay[3])}</b></div></div></div>
      <p>两边都用搜索器。旧专场继承早期方案，主搜索试 32,768 套，再细调分配和手法。广筛要从 95,284 队里挑队，单队三轮各试 48、384、1,536 套，只用预设和两段手法。</p>
      ${verified?.panels?.lily?`<button class="gapResult" data-gap-pick="lily"><span>联合搜索从零试 32,768 套<small>双西风 · 烟绯 ${verified.panels.lily.cold.plans['64'].burst[0]} 次 Q · 独立复测</small></span><b>${fmt(verified.panels.lily.cold.plans['64'].dps)} ›</b></button>`:''}
      ${detail?.bridge?.("lily")||""}
      <div class="gapLayout"><article class="gapBox">
        <b>把两套方案交叉试一遍</b>
        <small>点选一组，或逐项切换。下方打勾的项目取自专场。</small>
        <div class="gapPresets">${presets.map(([v,l])=>`<button data-gap-preset="${v}">${l}</button>`).join('')}</div>
        ${replica?'<div class="gapSample"><button data-matrix-sample="first">首批 · 512 场</button><button data-matrix-sample="new">复测 · 2,048 场</button></div>':''}
        <div class="gapScore" aria-live="polite" aria-atomic="true" tabindex="-1" id="gapScore"></div>
        <div class="gapSwitches">${names.map((name,i)=>`<button data-gap-bit="${i}"><span>${name}</span><strong data-left="${actions[i][0]}" data-right="${actions[i][1]}"></strong></button>`).join('')}</div>
        <small>128 种组合在每批都共用同一组种子。每项误差为均值约 95% 区间半宽。辅助动作同时切换三人的技能和接球策略。</small>
      </article>
      <article class="gapExplain">
        <b>第二次 Q 提前了 ${(a.q[1]-b.q[1]).toFixed(1)} 秒</b>
        <p>在这两份原方案中，双西风和出场顺序等改动让烟绯第二次进场时的能量从 ${a.energy.toFixed(2)} 变为 ${b.energy.toFixed(2)}。她全程站场 ${a.seconds.toFixed(1)} → ${b.seconds.toFixed(1)} 秒，Q 内重击从 ${m.cells[0].inside} 次增到 ${m.cells[127].inside} 次。</p>
        <div class="gapTimeline">${[a,b].map((v,i)=>`<div><span>${i?'专场':'广筛'}</span><div>${v.q.map(x=>`<i style="left:${100*x/120}%">${x.toFixed(1)}</i>`).join('')}</div></div>`).join('')}</div>
        <small>首批 512 场 · Q 释放时刻 · 0 至 120 秒</small>
        <p>首批只换旧烟绯动作会掉到 ${fmt(m.cells[64].dps)}，手法和双西风一起换才回到 ${fmt(m.cells[124].dps)}。逐项试、只留涨分方案，很容易错过这样的组合。</p>
        <p>另一条路线也打出了 4 次 Q。联合搜索再细调后，用「渔获」和灰河渡手跑出 ${fmt(experiment.final.rows[0].plans.polish.dps)} DPS。可在「十队对照」展开莲灯查看。</p>
        <div class="scGain"><b>独立配对复测 · 每边 2,048 场</b><p>${m.verify.map(fmt).join(' → ')} DPS</p>
          <strong>差 ${fmt(m.paired.value)} ± ${fmt(m.paired.half)} DPS</strong><small>同批新种子 · 约 95% 区间。与原榜和 512 场交叉实验使用不同样本。</small></div>
        ${proofPanel()}
        <details class="scAlt"><summary>原种子重放 · 四次结果均吻合</summary>
          <p>${replay.map(fmt).join(' → ')} DPS</p>
          <p>最早方案、引导搜索、深搜和在线网络参与的局部优化各用原始 2,048 场复测。旧脚本摘要和均值逐一匹配，重放未参与从零搜索。</p>
          <a href="/?four=lily&amp;plan=split1&amp;round=local#view=board&amp;team=lily&amp;g=4">查看旧专场的命座、武器和手法 ↗</a></details>
      </article></div>`;
  }
  function updateMask(){
    const box=$('#gapScore');
    if(!box)return;
    root.querySelectorAll('[data-gap-preset]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.gapPreset)===mask)));
    root.querySelectorAll('[data-gap-bit]').forEach(b=>{
      const on=!!(mask&(1<<Number(b.dataset.gapBit)));
      const tag=b.querySelector('strong');
      b.setAttribute('aria-pressed',String(on));
      tag.textContent=on?tag.dataset.right:tag.dataset.left;
    });
    root.querySelectorAll('[data-matrix-sample]').forEach(b=>b.setAttribute('aria-pressed',String((b.dataset.matrixSample==='new')===resampled)));
    root.querySelectorAll('[data-proof-key]').forEach(b=>b.setAttribute('aria-pressed',String(resampled&&Number(b.dataset.proofKey)===mask)));
    const cells=resampled?replica.cells:experiment.matrix.cells,r=cells[mask],d=r.dps-cells[0].dps;
    box.innerHTML=`<div><strong>${fmt(r.dps)} <span>DPS</span></strong><span class="${lift(d)}">${sign(d)} · ${asPct(100*d/cells[0].dps)}</span></div>
      <small>约 ±${fmt(r.half)} DPS　变化相对全广筛</small>
      <div class="gapKPIs">${[['烟绯 Q',r.q],['重击',r.hits],['Q 内重击',r.inside],['重击蒸发',r.vape+'%']].map(([name,x])=>`<span>${name}<b>${x}</b></span>`).join('')}</div>`;
  }
  function gapPartners(){
    const {paired:p,final:f}=experiment;
    return `<div class="gapIntro"><div><strong>同样的预算，${p.count} 次里有 ${p.wins} 次提高</strong>
      <small>10 队各重启 3 次 · 每对相对变化的中位数 ${asPct(p.median)}</small></div></div>
      <p>末轮各试 1,536 套，共享前两轮起点和随机种子。联合搜索能一起更换供能装备、辅助动作和逐段重击。未读旧方案，设计参考了莲灯复盘。这十队包含原七队与三支广筛强队。</p>
      <p>下列先列三次重启的中位数，最右为额外 12 轮细搜。点开可看每次胜负和同批复测配装。</p>
      ${f.rows.map((r,i)=>{
        const v=p.byKey[r.key],a=med(v.map(t=>t[0])),b=med(v.map(t=>t[1])),best=r.plans.polish;
        const m=alias(r.key);
        return `<details class="scTeam gapTeam"><summary><span class="scNum">${i+1}</span><div>
          <b>${esc(teamName(r.key))}</b><small>${m?m+' · ':''}${fmt(a)} → ${fmt(b)} <span class="${lift(b-a)}">${asPct(100*(b/a-1))}</span></small></div>
          <strong>${fmt(best.dps)}<small>细搜 DPS ＋</small></strong></summary>
          <div class="scInside"><div class="gapRows"><div><span>重启</span><span>原广筛</span><span>联合搜索</span><span>增减</span></div>
            ${v.map(([x,y],j)=>`<div><span>第 ${j+1} 次</span><span>${fmt(x)}</span><span>${fmt(y)}</span><span class="${lift(y-x)}">${sign(y-x)}</span></div>`).join('')}</div>
            <small>每套首选用 256 个新种子验证。下方合并两组共 18 个提名，另用 96 场挑起点，12 轮各试 192 套，192 场选定后再验证。</small>
            <div class="scGain"><b>另算 2,048 场 · 同批种子</b>
            <p>原广筛 ${fmt(r.plans.baseline.dps)}　联合 ${fmt(r.plans.joint.dps)}<br>细搜相对原广筛 ${sign(best.diff.value)} ± ${fmt(best.diff.half)} DPS</p><small>约 95% 区间 · 每种方法取各自重新选定的起点，不等同于上方三次中位数。</small></div>
            ${card(r,best)}
            ${[['baseline','原广筛起点'],['joint','联合搜索起点']].map(([k,l])=>`<details class="scAlt"><summary>${l} · ${fmt(r.plans[k].dps)} DPS</summary>${card(r,r.plans[k])}</details>`).join('')}
          </div></details>`;
      }).join('')}`;
  }
  const depthArms=['cold','early'];
  const depthName=k=>k==='cold'?'从零':'继承早期';
  const getTeams=k=>statusData[k]?.teams||[];
  const keyName=k=>labels[k]?.[1]||teamName(k);
  const depthMap=()=>Object.fromEntries(depthArms.flatMap(m=>getTeams(m).map(t=>[m+'|'+t.key,t])));
  const depthDone=()=>depthArms.every(m=>getTeams(m).length&&getTeams(m).every(t=>t.done));
  function gapDepth(){
    const seen=depthMap();
    const keys=Array.from(new Set(depthArms.flatMap(m=>getTeams(m).map(t=>t.key))));
    if(!keys.length)return '<p>尚未取得加深搜索的服务器进度，可切换查看已核实的复盘和对照。</p>';
    const since=Object.keys(lastDepth).length>0;
    const fresh=[],growth=[];
    for(const [k,r] of Object.entries(seen)){
      if(!r.done)continue;
      if(!(since?lastDepth[k]?.done:true))fresh.push(depthName(k.split('|')[0])+' · '+keyName(r.key));
      if(r.dps[2]>r.dps[0])growth.push([depthName(k.split('|')[0])+' · '+keyName(r.key),r.dps[2]-r.dps[0]]);
    }
    const stages=depthArms.map(m=>{
      const rows=getTeams(m);
      const step=rows.reduce((n,t)=>n+t.gen,0);
      const finished=rows.filter(t=>t.done).length;
      const flag=rows.length===0?'暂无进度':finished===rows.length?'已完成':Date.now()/1000-statusData[m].at>330?'上次进度':'计算中';
      return `<div class="gapArm"><span>${depthName(m)} · ${flag}</span><b>${finished} / ${rows.length} 队</b>
        <progress max="${64*(rows.length||1)}" value="${step}" aria-label="${depthName(m)}已搜代数"></progress>
        <small>${fmt(step)} 代 · ${fmt(rows.reduce((n,t)=>n+t.samples,0))} 场</small></div>`;
    }).join('');
    if(picked&&keys.includes(picked))keys.unshift(...keys.splice(keys.indexOf(picked),1));
    const table=keys.map(k=>{
      const title=labels[k],kk=title?title[0]:k;
      const row=m=>{
        const t=seen[m+'|'+k];
        if(!t)return '';
        const note=t.gen===64?'正在复测':t.gen?`${t.gen} / 64 代 · ${fmt(t.gen*512)} 套`:'等待计算';
        return `<div><span>${depthName(m)}</span>${t.done?t.dps.map((v,i)=>`<span class="${i===2?lift(v-t.dps[0]):''}">${fmt(v)}</span>`).join(''):`<small>${note}</small>`}</div>`;
      };
      const a=seen['cold|'+k],b=seen['early|'+k];
      const diff=a?.done&&b?.done?b.dps[2]-a.dps[2]:null;
      return `<article class="gapCase" data-depth-team="${esc(k)}"><b>${title?esc(title[1])+'　':''}${esc(teamName(kk))}</b>
         <div class="gapRows"><div><span>起点</span><span>1,536 套</span><span>8,192 套</span><span>32,768 套</span></div>
           ${row('cold')}${row('early')}</div>
         ${diff===null?'':`<small>最后一档 · 继承相对从零 <b class="${lift(diff)}">${sign(diff)} DPS</b></small>`}${detail?.policy(k)||''}</article>`;
    }).join('');
    return `<b>同一个搜索器，起点有多重要？</b><div class="gapArms">${stages}</div>
      ${verified?.middle?`<div class="scGain"><b>首次 7 对 · 继承的优势中位数</b><div class="gapKPIs gapMedians">${verified.middle.map((v,i)=>`<div>${['1,536','8,192','32,768'][i]} 套<b>${sign(v)}</b></div>`).join('')}</div></div>`:''}
      ${fresh.length?`<div class="scGain"><b>上次查看后又完成 ${fresh.length} 组</b><small>${esc(fresh.join('、'))}</small></div>`:''}
      <p>7 支尼可队分别从零和继承早期方案。第一代 512 套只换最后 1 套，其余配置、搜索规则与种子相同。另 3 队只有从零组。每组独立跑 64 代，三个阶段都锁定后，各用同一批 2,048 场验证。</p>
      ${growth.length?`<details class="scRevisit"><summary>从 1,536 到 32,768 套 · ${growth.length} 组提高</summary>${growth.sort((a,b)=>b[1]-a[1]).map(([k,d])=>`<div><span>${esc(k)}</span><strong>${sign(d)}</strong></div>`).join('')}</details>`:''}
      <details class="scAlt" data-gap-id="budget"><summary>每代如何选手法、保留备选</summary>
        <p>每代新增 512 份不同脚本。先各试 2 场，保留不同的金数分配、Q 频率、出场顺序和供能组合。连同前代保留方案，40 套各跑 8 场，8 套各跑 24 场，再生成下一代。</p>
        <p>第 3、16、64 代各取 16 套跑 64 场，其中 6 套再跑 224 场，锁定首选和一套分配不同的备选。最终复测不回流搜索，允许后期分数低于早期。</p>
        <small>这三档采用同一条独立搜索轨迹，起点和筛选流程与「十队对照」不同。「重复验证」另列七支尼可队的三次重启。</small></details>
      <small>进度条只统计已搜索的代数。最后复测结束后才会显示首选分数。</small>
      <div class="gapCases">${table}</div>`;
  }
  function refreshDepth(){
    const btn=$('#gapPulse');
    if(!btn)return;
    const rows=Object.values(depthMap()),done=rows.filter(t=>t.done).length;
    if(rows.length){
      const latest=Math.max(...Object.values(statusData).map(x=>x.at));
      const state=depthDone()?'加深搜索完成':Date.now()/1000-latest>330?'上次进度':'加深搜索';
      btn.hidden=false;
      const news=Object.keys(lastDepth).length&&Object.entries(depthMap()).filter(([k,t])=>t.done&&!lastDepth[k]?.done).length;
      btn.textContent=`${state} · 已复测 ${done} / 17 组${news?' · 新增 '+news+' 组':''} ›`;
    }
    const pulse=$('#restartPulse');
    if(detail&&pulse){
      pulse.textContent=detail.pulse()+' ›';
      pulse.hidden=false;
    }
    if(tab!=='gap'||!['depth','restart','original','network','cap'].includes(exp)||!$('#gapIsland'))return;
    const oldButton=$('[data-gap-group="original"]');
    if(oldButton&&detail){oldButton.textContent=detail.oldPulse();}
    const island=$('#gapIsland');
    const arriving=exp==='depth'&&!island.querySelector('[data-depth-team]')&&picked;
    const signature=exp+':'+(exp==='cap'?detail?.capStamp()+'|'+detail?.stamp():exp==='network'?detail?.netStamp():exp==='original'?detail?.oldStamp():Object.values(statusData).map(x=>x.at).join('|')+(exp==='restart'?detail?.stamp():''));
    if(island.dataset.rendered===signature)return;
    island.dataset.rendered=signature;
    const opened=$('.gapDepth .scRevisit')?.open;
    const visible=new Set(Array.from(root.querySelectorAll('details[open][data-gap-id]'),d=>d.dataset.gapId));
    $('#gapIsland').innerHTML=exp==='depth'?gapDepth():exp==='cap'?detail?.capView()||'<p>未能读取手法对照</p>':exp==='network'?detail?.network()||'<p>未能读取网络对照</p>':exp==='original'?detail?.oldSearch()||'<p>未能读取原广筛</p>':detail?.repeat(depthMap())||'<p>未能读取重复验证</p>';
    root.querySelectorAll('details[data-gap-id]').forEach(d=>{if(visible.has(d.dataset.gapId))d.open=true});
    if(arriving){
      const article=Array.from(root.querySelectorAll('[data-depth-team]')).find(el=>el.dataset.depthTeam===picked);
      const gear=article?.querySelector('.depthGear');
      if(gear)gear.open=true;
    }
    if(opened&&$('.gapDepth .scRevisit'))$('.gapDepth .scRevisit').open=true;
    if(exp==='depth'&&rows.length===17)try{localStorage.setItem(savedDepth,JSON.stringify(depthMap()))}catch{}
  }
  async function loadDepth(){
    if(!experiment||busyDepth||depthDone())return;
    busyDepth=true;
    await Promise.all(depthArms.map(async m=>{
      try{
        const res=await fetch('/assets/kirara-scale-v1-'+m+'.js?t='+Math.floor(Date.now()/30000),{cache:'no-store'});
        if(!res.ok)return;
        const [s]=await res.json();
        if(s.series!=='scale-four-yanfei-v1'||s.arm!==m||!Number.isFinite(s.at)||s.teams.length!==(m==='cold'?10:7))return;
        if(!s.teams.every(t=>(labels[t.key]||experiment.final.rows.some(r=>r.key===t.key))&&
          Number.isInteger(t.gen)&&t.gen>=0&&t.gen<=64&&Number.isInteger(t.samples)&&
          (!t.done||t.dps?.length===3&&t.dps.every(Number.isFinite))))return;
        if(!statusData[m]||s.at>=statusData[m].at)statusData[m]=s;
      }catch{}
    }));
    busyDepth=false;
    refreshDepth();
  }
  function showGap(body){
    if(!experiment){body.innerHTML='<p>搜索对照数据尚未载入，请刷新页面。</p>';return}
    body.innerHTML=`<div class="gapNav">${Object.entries(expNames).map(([k,v])=>`<button data-gap-tab="${k}" aria-pressed="${k===exp||k==='depth'&&['original','network','cap'].includes(exp)}">${v}</button>`).join('')}</div>
      ${['depth','original','network','cap'].includes(exp)?`<div class="gapSample gapCohort">
        <button data-gap-group="depth" aria-pressed="${exp==='depth'}">两种起点</button>
        <button data-gap-group="original" aria-pressed="${exp==='original'}">原广筛延长</button>
        <button data-gap-group="cap" aria-pressed="${exp==='cap'}">手法限制</button>
        <button data-gap-group="network" aria-pressed="${exp==='network'}">小网络对照</button></div>`:''}
      <div id="gapIsland" class="${exp==='depth'?'gapDepth':''}">${exp==='matrix'?gapOverview():exp==='partners'?gapPartners():''}</div>`;
    updateMask();
    if(['depth','restart','original','network','cap'].includes(exp)){
      refreshDepth();
      if(exp==='cap')detail?.loadCap(refreshDepth);
      else if(exp==='network')detail?.loadNetwork(refreshDepth);
      else if(exp!=='restart')detail?.loadOriginal(refreshDepth);
    }
  }
  function method() {
    const h=current?.hold, a=current?.audit;
    return `<div class="scMethod"><article><b>01　先选队友，再算配装</b>
      <p>烟绯主打火重击，普攻穿插触发协同。84 名队友任取 3 人，共 95,284 队。仅站场型、旅行者和埃洛伊未作队友。合仪、辅助属性和窗口、后台附着、续航、共鸣、启动耗时参与初排。烟绯四命盾与队友提供的生存手段分开标注。</p>
      <p>西风、风套、烬城等通过实际配装与动作进入仿真。萍末、青枰等预览角色战技暂按 4 球。每队 3 套各跑 1 次，按最高值的 65% 加中位值的 35% 排初筛名次。每次 120 秒，单目标，每 6 秒掉 1 颗无色微粒。路线是配队意图，实际附着看重击反应率。</p></article>
      <article><b>02　小网络能找回多少强队</b>
      <p>三组 12 隐藏单元的网络共用 2,176 支训练队。输入为队友、覆盖与属性匹配等信息，未使用旧榜 DPS。留出整队，队内单人可以在训练集中出现。</p>
      ${h?`<p>随机留出 ${h.hold} 队，选 ${h.cut} 队找试跑前 ${h.top}。<br><strong>网络 ${h.net} 队　标签 ${h.prior} 队</strong></p>`:''}
      ${a?`<p>全部未训练的 ${fmt(a.size)} 队，选 ${a.cut} 队找试跑前 ${a.top}。<br><strong>网络 ${a.net} 队　标签 ${a.prior} 队</strong></p>`:''}
      <small>仅检验对三套试跑的排序能力，深搜排名和其他前台角色仍需单独验证。</small></article>
      <article><b>03　按实测结果晋级</b><p>混合试跑、网络、标签、分路线与随机名额。原七支尼可队未自然入选时补作对照。初选覆盖每支队全部 4 金分配向量，后续进化手法、套装、主副词条、武器和命座。</p>
      <p>同轮同预算。每队依次试 48、384、1,536 套，另用 12、48、256 轮新种子复测。复测不交换首选与备选，偶有备选反超。初选不会覆盖每种武器搭配。成绩单列，未并入原榜。</p></article></div>`;
  }
  function recap(){
    if(cohort==='reuse'){
      const a=window.kiraraTransfer;
      return `<div class="scRevisit"><strong>提高 ${a.positive} 队　下降 ${a.negative} 队　差异不明 ${a.rows.length-a.positive-a.negative} 队</strong><p>全组增量中位数 ${sign(a.median)} DPS。排除本队历史答案，从其他烟绯队移植手法和部分配装。按移植后的均值排序，下降也保留。两方案共用 256 个新种子，按配对差值的 95% 区间区分方向。</p></div>`;
    }
    const order=Object.keys(current.results), n=order.indexOf(cohort);
    const rows=current.results[cohort];
    const recent=previous?.scores||{};
    const prev=Object.fromEntries((current.results[order[n-1]]||[]).map(r=>[r.key,r.plans[0].dps]));
    const shared=rows.filter(r=>Number.isFinite(recent[r.key]));
    const before=shared.some(r=>recent[r.key]!==r.plans[0].dps)?recent:prev;
    const gains=rows.filter(r=>r.plans[0].dps>before[r.key])
      .map(r=>[r.key,r.plans[0].dps-before[r.key]]).sort((a,b)=>b[1]-a[1]);
    return gains.length?`<details class="scRevisit"><summary>${before===prev?'较上一轮':'较上次查看'}有 ${gains.length} 队提高 · 最大 +${fmt(gains[0][1])} DPS</summary>
       <p>同队两次首选复测均值的差，包含不同抽样误差。第 4 金的收益另列。</p>
       ${gains.map(([k,d])=>`<div><span>${esc(teamName(k))}</span> <strong>+${fmt(d)}</strong></div>`).join('')}</details>`:'';
  }
  function drawRows(){
    const kit=tab==='kits';
    const match=t=>word.toLowerCase().trim().split(/\s+/).every(s=>t.toLowerCase().includes(s));
    const all=kit? Object.keys(data):current?.results[cohort]||[];
    const rows=all.filter(k=>{
      if(kit){
        const r=data[k];
        return (!filter||filter===r.element)&&(!role||r.roles.includes(role))&&
          match([k,r.name,list(r.roles,roles),list(r.stats,stats),list(r.hits,hits),r.gifts.join(' '),r.polarity?'启玄 合仪':'',r.note].join(' '));
      }
      return (!filter||k.paths.includes(filter)||(filter==='合仪'&&k.minor)||(filter==='无合仪'&&!k.minor)||
        (filter==='有盾奶'&&/治疗|护盾/.test(k.sustain))||(filter==='旧七队'&&k.legacy))&&
        match([k.key,'烟绯',teamName(k.key),k.legacy,k.intake,k.plans[0].gear.flat().join(' ')].join(' '));
    });
    $('#scCount').textContent=rows.length+' / '+all.length+(kit?' 个角色条目':' 队');
    $('#scList').innerHTML=rows.slice(0,max).map(k=>kit?describe(k):(cohort==='reuse'?transferTeam:team)(k,all.indexOf(k)+1)).join('')||
        '<p>没有符合条件的条目，试试清除筛选。</p>';
    $('#scMore').hidden=rows.length<=max;
  }
  function render(){
    const body=$('#scBody');
    body.hidden=!tab;
    root.querySelectorAll('[data-sc]').forEach(btn=>btn.setAttribute('aria-expanded',String(btn.dataset.sc===tab)));
    if(!tab) return;
    if(tab==='value'&&gold){gold.mount(body);return}
    if(tab==='ladder'&&roster){roster.mount(body);return}
    if(tab==='unseen'&&unseen&&root.dataset.unseen){unseen.mount(body);return}
    if(tab==='builds'&&practical){practical.mount(body);return}
    if(tab==='gap'){showGap(body);return}
    if(tab==='method'){body.innerHTML=method();return}
    const kit=tab==='kits', avail=Object.keys(current?.results||{}).reverse();
    if(!kit&&!avail.length){
      body.innerHTML='<p>每支队试跑三套配置。整轮结束后才会展示已复测的首选，初筛分数不用于报告 DPS。</p>'+method();
      return;
    }
    if(!avail.includes(cohort)) cohort=avail.includes('deep')?'deep':avail[0];
    const option=(v,t)=>`<option value="${esc(v)}">${esc(t)}</option>`;
    const filters=kit?Object.entries(element).map(([k,v])=>option(k,v+'元素')).join(''):
      ['有盾奶','合仪','无合仪','蒸发','融化','水冰混合','超载','纯火','火扩散','燃烧','旧七队'].map(x=>option(x,x)).join('');
    body.innerHTML=`
    ${kit?`<p>元素、武器和爆发能量来自图鉴，极性取自引擎。站场时间、启动时间、窗口和高低档为选队参考，具体看命座与触发条件。空、荧按元素分别计数。</p>`:
        `<div class="scRounds">${avail.map(k=>`<button data-round="${k}" aria-pressed="${cohort===k}">${modes[k]} · ${current.results[k].length}</button>`).join('')}</div>
        ${recap()}<p>前台均为烟绯，下列是三名队友。各轮独立排行。点开查看命座、装备、手法及${cohort==='deep'?'第 4 金收益':'反应表现'}。未合入原榜。</p>`}
    <div class="scFilters">
      <input id="scFind" type="search" aria-label="搜索${kit?'角色标签':'选队结果'}" placeholder="${kit?'搜索角色、属性、机制':'搜队友、武器，空格组合'}">
      <select id="scFilter" aria-label="筛选${kit?'元素':'路线'}"><option value="">${kit?'全元素':'全部路线'}</option>${filters}</select>
      ${kit?`<select id="scRole" aria-label="筛选定位"><option value="">全定位</option>${Object.entries(roles).map(([k,v])=>option(k,v)).join('')}</select>`:''}
      <span id="scCount"></span>
    </div><div id="scList" class="${kit?'scGrid':''}"></div><button id="scMore">再看 12 条</button>`;
    $('#scFind').value=word;
    $('#scFilter').value=filter;
    $('#scFind').oninput=e=>{word=e.target.value;max=12;drawRows()};
    $('#scFilter').onchange=e=>{filter=e.target.value;max=12;drawRows()};
    if(kit){
      $('#scRole').value=role;
      $('#scRole').onchange=e=>{role=e.target.value;max=12;drawRows()};
    }
    $('#scMore').onclick=()=>{max+=12;drawRows()};
    drawRows();
  }
  root.addEventListener('click',e=>{
    const btn=e.target.closest('button');
    if(!btn) return;
    // Independent results are usable before the legacy dashboard index arrives.
    if(!btn.hasAttribute('data-act')&&!btn.hasAttribute('data-view'))e.stopPropagation();
    if(btn.dataset.rnStage!==undefined){
      roster?.setStage(Number(btn.dataset.rnStage));
    }else if(btn.dataset.gapGroup){
      exp=btn.dataset.gapGroup;
      render();
    }else if(btn.dataset.matrixSample){
      resampled=btn.dataset.matrixSample==='new';updateMask();
    }else if(btn.dataset.proofKey!==undefined){
      resampled=true;
      mask=Number(btn.dataset.proofKey);updateMask();
      $('#gapScore').scrollIntoView({block:'center'});
      $('#gapScore').focus({preventScroll:true});
    }else if(btn.dataset.gapPick){
      picked=btn.dataset.gapPick;tab='gap';exp='depth';render();
      root.scrollIntoView({block:'start'});
    }else if(btn.dataset.gapTab){
      tab='gap';exp=btn.dataset.gapTab;
      render();
    }else if(btn.dataset.gapBit!==undefined){
      mask^=1<<Number(btn.dataset.gapBit);
      updateMask();
    }else if(btn.dataset.gapPreset!==undefined){
      mask=Number(btn.dataset.gapPreset);
      updateMask();
    }else if(btn.dataset.sc){
      tab=tab===btn.dataset.sc?'':btn.dataset.sc;
      word=filter=role='';max=12;
      render();
      if(tab==='value'&&root.getBoundingClientRect().top<60)root.scrollIntoView({block:'start'});
    }else if(btn.dataset.round){
      cohort=btn.dataset.round;
      max=12;render();
    }
  });
  let busy=false;
  async function update(){
    if(busy||current?.complete)return;
    busy=true;
    try{
      const res=await fetch('/assets/kirara-120-c1-scout.js?t='+Math.floor(Date.now()/12000),{cache:'no-store'});
      if(!res.ok) throw Error('read');
      const v=await res.json();
      if(v.id!=='yanfei-pool-v1')throw Error('series');
      const changed=!current||Object.keys(v.results).length!==Object.keys(current.results).length||!!v.audit!==!!current.audit;
      if(v.complete&&Array.isArray(window.kiraraTransfer?.rows)) v.results.reuse=window.kiraraTransfer.rows;
      current=v;
      const recent=v.timestamp*1000>Date.now()-180000;
      const totalMsg=v.complete?'广筛完成 · '+fmt(v.coverage)+' 队试跑 · '+v.results.deep.length+' 队深搜':
         (recent&&v.active?'':'上次进度 · ')+modes[v.stage]+' '+fmt(v.done)+' / '+fmt(v.total)+' 队';
      const delta=previous&&v.coverage>previous.coverage?' · 本次新增 '+fmt(v.coverage-previous.coverage)+' 队试跑':'';
      $('#scPulse').textContent=totalMsg+delta;
      $('#scTrack span').style.width=(v.complete?100:Math.min(100,100*v.done/v.total))+'%';
      try{localStorage.setItem('kirara.scout.1',JSON.stringify({coverage:v.coverage,stage:v.stage,
        scores:Object.fromEntries(Object.values(v.results).flat().filter(r=>r.stage!=='reuse').map(r=>[r.key,r.plans[0].dps]))}))}catch{}
      if(changed&&!['kits','gap','ladder','unseen','builds','value'].includes(tab))render();
    }catch{
      $('#scPulse').textContent='未能刷新选队进度 · 可查看角色标签';
    }finally{busy=false}
  }
  render();
  update();
  roster?.refresh();
  roster?.remember();
  roster?.load();
  unseen?.load();
  practical?.load();
  gold?.load();
  refreshDepth();
  loadDepth();
  detail?.load(refreshDepth);
  setInterval(()=>{if(!document.hidden){roster?.load();unseen?.load();practical?.load();gold?.load();loadDepth();detail?.load(refreshDepth);if(tab==='gap'&&exp==='cap')detail?.loadCap(refreshDepth);else if(tab==='gap'&&exp==='network')detail?.loadNetwork(refreshDepth);else if(tab==='gap'&&['depth','original'].includes(exp))detail?.loadOriginal(refreshDepth)}},30000);
  setInterval(()=>{if(!document.hidden)update()},20000);
})();
