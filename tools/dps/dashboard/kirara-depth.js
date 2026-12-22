'use strict';
// Public replay details for locked 4-gold runs. Names map to the original
// team while all gear and contribution arrays use the canonical roster order.
window.kiraraDepthView=function({card,teamName,fmt,sign,esc,lift,labels}){
  const modes=['cold','early'];
  const names={cold:'从零',early:'继承早期'};
  const marks=['3','16','64'], sizes=['1,536','8,192','32,768'];
  const report=window.kiraraScale, series=window.kiraraRestarts;
  const cacheKey='kirara.scout.restarts.1';
  const live={};
  if(series){
    for(const mode of modes){
      const teams=Object.keys(labels).flatMap(key=>series.teams[key].runs.slice(1).map(r=>({
        key,run:r.rep,gen:64,done:true,dps:r[mode].scores
      })));
      live[mode]={teams};
    }
  }
  let busy=false,prior={};
  try{prior=JSON.parse(localStorage.getItem(cacheKey))||{}}catch{}
  const metric=x=>`<span class="${lift(x.value)}">${sign(x.value)}</span> ± ${fmt(x.half)}`;
  const listFor=k=>live[k]?.teams||[];
  const nameKey=k=>labels[k]?.[0]||k;
  const nickname=k=>labels[k]?.[1]||teamName(k);
  const title=k=>`${labels[k]?esc(nickname(k))+'　':''}${esc(teamName(nameKey(k)))}`;
  const each=(rows,fn)=>rows.map(fn).join('');
  const header=`<div><span>起点</span>${each(sizes,n=>`<span>${n} 套</span>`)}</div>`;
  function packageView(key,id,label,r,present=''){
    return `<details class="scAlt" data-gap-id="${key}-${id}"><summary>${label} · ${fmt(r.dps)} DPS</summary>
      ${present}${card({key:nameKey(key)},r)}</details>`;
  }
  function stage(key,obj,mode){
    const p=obj.plans;
    const main=packageView(key,mode,names[mode]+' · 32,768 套',p['64'],`<small>比 1,536 套 ${metric(obj.changes['64'])} DPS，比 8,192 套 ${metric(obj.finalVsMid)} DPS。</small>`);
    return main+`<details class="scAlt" data-gap-id="${key}-${mode}-earlier"><summary>${names[mode]} · 早期阶段及另一种分配</summary>
      ${packageView(key,mode+'-other','32,768 套 · 另一分配',p.second,`<small>较同轮首选 ${metric(obj.other)} DPS</small>`)}
      ${packageView(key,mode+'-16','8,192 套',p['16'])}
      ${packageView(key,mode+'-3','1,536 套',p['3'])}
      ${p.reference?packageView(key,mode+'-input','仅重放输入方案',p.reference):''}</details>`;
  }
  const screens=window.kiraraScreen;
  function drift(k){
    if(!screens?.rows?.[k])return '';
    const a=screens.rows[k].original[2],b=screens.rows[k].joint[2];
    const info=screens.summary[2];
    return `<details class="scAlt" data-gap-id="screen-${k}">
      <summary>短测和复测相差多少 · 32,768 套</summary>
      <div class="gapRows"><div><span>同一首选</span><span>短测</span><span>选定</span><span>复测</span></div>
        <div><span>原广筛</span><span>${fmt(Math.round(a.early))}</span><span>${fmt(Math.round(a.estimate))}</span><span>${fmt(a.dps)}</span></div>
        <div><span>联合</span><span>—</span><span>${fmt(Math.round(b.estimate))}</span><span>${fmt(b.dps)}</span></div>
      </div>
      <p>原程序留下的 18 份脚本中，两场短测出现 ${a.earlyUnique} 个不同分数。${a.topN>1?
        `有 ${a.topN} 份并列第一，涉及 ${a.topBuilds} 套配装。各测 32 场后，这些脚本得到 ${fmt(a.topMin)} 至 ${fmt(a.topMax)} DPS。`:
        `短测最高的方案另跑 32 场，均值从 ${fmt(Math.round(a.leader))} 变成 ${fmt(Math.round(a.leader32))}。`}</p>
      <small>两行各自跟踪同一份入选脚本。原广筛用两场初筛、32 场选定，联合组用多轮筛选、224 场选定，未记录每份首选最初的两场成绩。最后都换种子跑 2,048 场。首批十队有 ${info.ties} 队在 18 份中出现两场并列第一。相同成绩不代表所有场景都执行了相同动作。</small>
      </details>`;
  }
  function bridge(k){
    const key=nameKey(k),ref=report?.panels[k];
    const wide=longReport?.results[key],cross=pairedReport?.teams[key];
    if(!ref||!wide||!cross)return '';
    const cap=capReport?.rows.find(t=>t.key===k&&t.run===1);
    const first=wide.plans[0],large=wide.plans[2],full=ref.cold.plans[64];
    const lines=[['原广筛 · 1,536',first],['原广筛 · 32,768',large],
      ...(cap?[['联合 · 限两段',cap.plan]]:[]),['联合 · 逐次',full]];
    return `<div class="prBridge"><b>首次从零 · 同一批 2,048 场复测</b>
      <div class="gapRows"><div><span>程序与候选</span><span>DPS</span><span>烟绯 Q</span><span>Q 内重击</span></div>
        ${each(lines,([name,t])=>`<div><span>${name}</span><span>${fmt(t.dps)}</span><span>${t.burst[0]}</span><span>${fmt(t.inside)}</span></div>`)}</div>
      <small>原广筛从 1,536 套增加到 32,768 套，变化 ${metric(large.diff)} DPS。</small>
      <small>在 32,768 套时，联合逐次组比原广筛 ${metric(cross.delta[2])} DPS。${cap?`其中，联合逐次组比联合限两段组 ${metric(cap.delta[2])} DPS。`:''}</small>
      <small>原广筛与联合组只对齐末轮候选数，两者的保留和复测开销不同。${cap?'联合两组的模拟场数相同，动作库改变后，候选与父本也会变化。':''}误差是逐场差约 95% 区间半宽。</small>
      </div>${drift(k)}`;
  }
  function policy(key){
    const p=report?.panels?.[key];
    if(!p)return '';
    const rows=p.early?modes:['cold'];
    return `<details class="depthGear" data-gap-id="${key}-gear"><summary>查看三档配装与手法</summary>
      ${bridge(key)}
      ${p.paired?`<div class="depthDiff">${each(marks,(m,i)=>`<span>${sizes[i]} 套</span><b>${metric(p.paired[m])}</b>`)}</div>
        <small>继承减从零，单位为 DPS。误差为同批复测差值的约 95% 区间半宽。</small>`:''}
      ${each(rows,m=>stage(key,p[m],m))}
    </details>`;
  }
  function medianSummary(){
    if(!series)return '';
    const pairs=series.summary;
    const a=series.growth.cold,b=series.growth.early;
    return `<div class="gapIntro"><div><strong>起点优势会随搜索加深而变化</strong>
        <small>7 队 × 3 次独立重启 · 21 对 · 每档 2,048 场复测</small></div></div>
      <div class="gapRows"><div><span>候选数</span><span>继承更高</span><span>差值中位</span><span>相对差</span></div>
        ${each(pairs,(p,i)=>`<div><span>${sizes[i]}</span><span>${p.up} / ${p.reported}</span><span class="${lift(p.dps)}">${sign(p.dps)}</span><span>${sign(p.pct)}%</span></div>`)}</div>
      <p>继承组减从零组，每次先在同队同种子下相减，再取 21 对的中位数。单看从 1,536 到 32,768 套，从零组提升中位数 ${sign(a.pct)}%，继承组 ${sign(b.pct)}%。</p>`;
  }
  function medianCards(key,obj){
    const base=obj.median.cold,seed=obj.median.early,delta=obj.net;
    return `<article class="gapCase"><b>${title(key)}</b>
      <div class="gapRows">${header}
        <div><span>从零</span>${each(base,t=>`<span>${fmt(t)}</span>`)}</div>
        <div><span>继承早期</span>${each(seed,t=>`<span>${fmt(t)}</span>`)}</div>
        <div><span>配对差</span>${each(delta,t=>`<span class="${lift(t)}">${sign(t)}</span>`)}</div>
      </div><small>三次各取中位数。配对差单独取中位数。</small>
      ${each(obj.runs,r=>`<details class="depthGear" data-gap-id="more-${key}-${r.rep}"><summary>第 ${r.rep} 次 · 末档继承 ${metric(r.delta[2])}</summary>
        <div class="gapRows">${header}${each(modes,m=>`<div><span>${names[m]}</span>${each(r[m].scores,v=>`<span>${fmt(v)}</span>`)}</div>`)}</div>
        ${each(modes,m=>packageView(key,m+r.rep+'-last',names[m]+' · 末档首选',r[m].final)+packageView(key,m+r.rep+'-alt',names[m]+' · 另一分配',r[m].alt))}
      </details>`)}
    </article>`;
  }
  function progressCards(){
    return `<div class="gapArms">${each(modes,m=>{
      const rows=listFor(m),done=rows.filter(t=>t.done).length;
      const flag=!rows.length?'暂无进度':done===14?'已完成':Date.now()/1000-live[m].at>330?'上次进度':'计算中';
      return `<div class="gapArm"><span>${names[m]} · ${flag}</span><b>${done} / 14 组</b>
          <progress max="896" value="${rows.reduce((a,b)=>a+b.gen,0)}" aria-label="${names[m]}重启搜索进度"></progress>
          <small>${fmt(rows.reduce((a,b)=>a+b.samples,0))} 场</small></div>`;
    })}</div>`;
  }
  function interimRows(k,first){
    return `<article class="gapCase"><b>${title(k)}</b>${each([1,2,3],j=>{
      const entry=m=>j===1?first[m+'|'+k]:listFor(m).find(r=>r.key===k&&r.run===j);
      const a=entry('cold'),b=entry('early');
      return `<div class="depthRep">第 ${j} 次${a?.done&&b?.done?`<span>末档继承 ${sign(b.dps[2]-a.dps[2])}</span>`:''}</div>
      <div class="gapRows">${header}${each(modes,m=>{
        const t=entry(m), txt=!t?'未取得进度':t.gen===64?'正在复测':t.gen?t.gen+' / 64 代':'等待计算';
        return `<div><span>${names[m]}</span>${t?.done?each(t.dps,d=>`<span>${fmt(d)}</span>`):`<small>${txt}</small>`}</div>`;
      })}</div>`;
    })}</article>`;
  }
  function complete(){
    return !!series||modes.every(m=>listFor(m).length===14&&listFor(m).every(t=>t.done));
  }
  function pulse(){
    if(series)return '已复测 21 对';
    const n=modes.reduce((a,m)=>a+listFor(m).filter(t=>t.done).length,0);
    return '追加复测 '+n+' / 28 组';
  }
  function repeat(first){
    const batch=Object.fromEntries(modes.flatMap(m=>listFor(m).map(r=>[m+'|'+r.key+'|'+r.run,r])));
    const fresh=Object.keys(prior).length?Object.entries(batch).filter(([k,r])=>r.done&&!prior[k]?.done):[];
    if(Object.keys(batch).length===28)try{localStorage.setItem(cacheKey,JSON.stringify(batch))}catch{}
    const note=fresh.length?`<div class="scGain"><b>距上次查看新增 ${fresh.length} 组</b><small>${fresh.map(([tag,r])=>esc(nickname(r.key))+' 第 '+r.run+' 次 '+names[tag.split('|')[0]]).join('、')}</small></div>`:'';
    return `${series?medianSummary():`<b>重复搜索，看看起点优势是否稳定</b>${progressCards()}`}${note}
      <p>${series?'':'进度条只统计追加的第 2、3 次。'}每次使用不同的搜索种子，两组只在首代替换一份早期方案。相同档位用同一批种子复测。继承组用的是首次专场的早期记录，未给末期最优解。</p>
      <small>三次重启保留所有结果，包含降分。区间只反映锁定配装后的抽样误差，未计入搜索本身的波动。这七队无法代表其他角色或金档。</small>
      <div class="gapCases">${each(Object.keys(labels),k=>series?medianCards(k,series.teams[k]):interimRows(k,first))}</div>`;
  }
  async function load(update){
    if(busy||complete())return;
    busy=true;
    await Promise.all(modes.map(async m=>{
      try{
        const response=await fetch('/assets/kirara-scale-repeats-'+m+'.js?t='+Math.floor(Date.now()/30000),{cache:'no-store'});
        if(!response.ok)return;
        const [v]=await response.json();
        if(v.series!=='replicated-four-yanfei-v1'||v.arm!==m||!Number.isFinite(v.at)||v.teams.length!==14)return;
        if(!v.teams.every(t=>Object.hasOwn(labels,t.key)&&[2,3].includes(t.run)&&Number.isInteger(t.gen)&&
          t.gen>=0&&t.gen<=64&&Number.isInteger(t.samples)&&(!t.done||t.dps?.length===3&&t.dps.every(Number.isFinite))))return;
        if(!live[m]||v.at>=live[m].at)live[m]=v;
      }catch{}
    }));
    busy=false;
    update();
  }
  const longReport=window.kiraraOriginal;
  const pairedReport=window.kiraraMatched;
  const originalScores='kirara.scout.original.1';
  const widths=[1536,8192,32768,49152];
  let longStatus=null,oldHistory={},busyOriginal=false;
  try{oldHistory=JSON.parse(localStorage.getItem(originalScores))||{}}catch{}
  if(longReport){
    longStatus={at:0,teams:Object.entries(longReport.results).map(([key,r])=>({
      key,done:true,checked:49152,dps:r.plans.map(t=>t.dps)
    }))};
  }
  function oldPulse(){
    return longStatus?'广筛 '+longStatus.teams.filter(t=>t.done).length+'/10':'广筛延长';
  }
  async function loadOriginal(update){
    if(busyOriginal||longStatus?.teams.every(r=>r.done))return;
    busyOriginal=true;
    try{
      const res=await fetch('/assets/kirara-scale-original-1.js?t='+Math.floor(Date.now()/30000),{cache:'no-store'});
      if(!res.ok)return;
      const [v]=await res.json();
      if(v.series!=='original-long-1'||!Number.isFinite(v.at)||v.teams.length!==10||
          new Set(v.teams.map(r=>r.key)).size!==10)return;
      if(!v.teams.every(t=>window.kiraraGap.final.rows.some(r=>t.key===r.key)&&
          Number.isInteger(t.checked)&&t.checked>=0&&t.checked<=49152&&
          (!t.done||t.dps?.length===4&&t.dps.every(Number.isFinite))))return;
      if(!longStatus||v.at>longStatus.at){longStatus=v;update()}
    }catch{}finally{busyOriginal=false}
  }
  function oldSearch(){
    if(!longStatus)return '<p>尚未读到原广筛延长记录。稍后会自动刷新。</p>';
    const rows=longStatus.teams, finished=rows.filter(t=>t.done);
    const phase=finished.length===rows.length?'全部已复测':Date.now()/1000-longStatus.at>390?'上次进度':'计算中';
    const name=k=>Object.values(labels).find(x=>x[0]===k)?.[1]||'';
    const count=rows.reduce((a,t)=>a+t.checked,0);
    const since=Object.keys(oldHistory).length?finished.filter(r=>!oldHistory[r.key]?.done):[];
    try{localStorage.setItem(originalScores,JSON.stringify(Object.fromEntries(rows.map(t=>[t.key,t]))))}catch{}
    const oldCard=t=>{
      const full=longReport?.results[t.key],team=t.key,alias=name(team);
      const pair=pairedReport?.teams[team]?.delta[2];
      const coldKey=Object.keys(report?.panels||{}).find(k=>report.panels[k].key===t.key);
      const cold=report?.panels[coldKey]?.cold.plans;
      const over=window.kiraraGap.paired.byKey[team][0][0];
      const side=full?`<details class="depthGear" data-gap-id="old-${team}"><summary>查看原程序四档手法与配装</summary>
        ${each(full.plans,(p,j)=>packageView(team,'base'+j,fmt(widths[j])+' 套',p,
          j?`<small>较本轮 1,536 套 ${metric(p.diff)} DPS</small>`:''))}
        </details>`:'';
      return `<article class="gapCase"><b>${alias?esc(alias)+'　':''}${esc(teamName(team))}</b>
        ${t.done?`<div class="gapRows"><div><span>候选数</span>${each(sizes,v=>`<span>${v}</span>`)}</div>
          <div><span>原广筛</span>${each(t.dps.slice(0,3),v=>`<span>${fmt(v)}</span>`)}</div>
          ${cold?`<div><span>联合</span>${each(marks,m=>`<span>${fmt(cold[m].dps)}</span>`)}</div>`:''}</div>
          ${pair?`<small>32,768 套 · 联合减原广筛 ${metric(pair)} DPS</small>`:''}
          <small>原广筛再到 49,152 套为 ${fmt(t.dps[3])}，较首档 ${sign(t.dps[3]-t.dps[0])} DPS。十队对照首轮 ${fmt(over)}。</small>${side}${drift(coldKey)}`:
        `<small>${t.checked===49152?'正在复测':t.checked?fmt(t.checked)+' / 49,152 套':'等待计算'}</small>`}
        </article>`;
    };
    return `<b>保留原来的动作库，只增加候选数</b>
      <div class="gapArm gapLong"><span>${phase} · ${finished.length} / 10 队</span><b>${fmt(count)} / 491,520 套</b>
        <progress max="491520" value="${count}" aria-label="原版加深搜索候选数"></progress>
        ${longReport?`<small>10 队原首选和备选共 30 份均复现。末档 ${longReport.up[3]} 队提高，变化中位数 ${sign(longReport.median[3])}%。</small>`:''}</div>
      ${since.length?`<div class="scGain">上次查看后完成 ${each(since,r=>`<small>${esc(teamName(r.key))}</small>`)}</div>`:''}
      <p>沿用原广筛的 384 套复选结果、预设和两段动作。每套先跑 2 场，保留 18 套各跑 32 场。每档锁定后共用一批 2,048 场复测。十队对照首轮使用 256 场，因此首档均值会有变化。</p>
      ${pairedReport?`<p>同为 32,768 套时，联合搜索有 ${pairedReport.summary[2].higher} 队更高，相对差中位数 ${sign(pairedReport.summary[2].pct)}%。</p>`:''}
      <small>联合组取首次从零的首选，同队同档使用相同的验证种子。只对齐候选数。两种程序的初始候选、动作库、保留规则和复测开销均有差异。原广筛 49,152 套的初筛共 98,304 场，等于联合 32,768 套的进化场数。</small>
      <div class="gapCases">${each(rows,oldCard)}</div>`;
  }
  const trained=window.kiraraOnline;
  const netLabels={base:'原起点',direct:'直接筛',online:'小网络'};
  let modelRun=null,modelBusy=false;
  if(trained){
    modelRun={at:0,teams:Object.entries(trained.rows).map(([key,v])=>({
      key,done:true,steps:23,chosen:v.chosen,dps:Object.keys(netLabels).map(m=>v.plans[m].dps)
    }))};
  }
  async function loadNetwork(update){
    if(modelBusy||modelRun?.teams.every(r=>r.done))return;
    modelBusy=true;
    try{
      const res=await fetch('/assets/kirara-scale-polish-1.js?t='+Math.floor(Date.now()/30000),{cache:'no-store'});
      if(!res.ok)return;
      const [v]=await res.json();
      if(v.series!=='automatic-four-online-1'||!Number.isFinite(v.at)||v.teams.length!==10||
        new Set(v.teams.map(r=>r.key)).size!==10)return;
      if(!v.teams.every(t=>window.kiraraGap.final.rows.some(r=>nameKey(t.key)===r.key)&&
          Number.isInteger(t.steps)&&t.steps>=0&&t.steps<=23&&
          (!t.done||Object.hasOwn(netLabels,t.chosen)&&t.dps?.length===3&&t.dps.every(Number.isFinite))))return;
      if(!modelRun||v.at>modelRun.at){modelRun=v;update()}
    }catch{}finally{modelBusy=false}
  }
  const probe=window.kiraraProbe;
  function screening(){
    if(!probe)return '';
    const {direct:a,online:b}=probe.overall;
    const rows=[['相对父本中位',sign(a.median)+'%',sign(b.median)+'%'],
      ['低于父本 10% 以上',a.down,b.down],['高于父本',a.higher,b.higher],
      ['高于父本 1% 以上',a.over,b.over],['配对差下界高于 0',a.clear,b.clear]];
    return `<details class="scAlt netProbe" data-gap-id="probe">
      <summary>第 2 轮单独复查 · 每组 ${fmt(a.n)} 个名额</summary>
      <p>网络第一次参与选择时，两边还共用同一套父本、同一批 1,024 个候选。去掉固定共用的前 96 个名额，比较剩下的 96 个名额。</p>
      <div class="gapRows"><div><span>另测 128 场</span><span>直接筛</span><span>小网络</span></div>
      ${each(rows,r=>`<div>${each(r,x=>`<span>${x}</span>`)}</div>`)}</div>
      <p>按原来 4 场短测，在各自的 96 个名额里选出一套，再用新种子跑 2,048 场。十队中两份提名的差值中位数为 ${sign(probe.delta)} DPS（网络减直接筛）。</p>
      <small>两个名单可以有交集。上表每队各占 96 个名额，均值受抽样波动影响。下界取配对差减 1.96 倍标准误，未校正多重比较。候选整体表现和最终能否选出强方案分开看。复查共 ${fmt(probe.tests)} 场，不回流训练。</small>
      </details>`;
  }
  function secondRound(key){
    const p=probe?.rows[key];
    if(!p)return '';
    const a=p.direct,b=p.online;
    return `<details class="scAlt netProbe" data-gap-id="probe-${key}">
      <summary>第 2 轮 · 96 席中有 ${p.overlap} 席重合</summary>
      <div class="gapRows"><div><span>128 场</span><span>直接筛</span><span>小网络</span></div>
      <div><span>高于父本</span><span>${a.higher} / 96</span><span>${b.higher} / 96</span></div>
      <div><span>变化中位数</span><span>${sign(a.median)}%</span><span>${sign(b.median)}%</span></div>
      <div><span>提名复测</span><span>${fmt(a.best)}</span><span>${fmt(b.best)}</span></div></div>
      <small>最后一行是 4 场选定、2,048 场复测的 DPS。同批父本 ${fmt(a.parent)}，网络减直接筛 ${metric(p.delta)}。本项仅复查第 2 轮的两个子集。</small>
      </details>`;
  }
  function network(){
    if(!modelRun)return '<p>正在获取同等预算下的网络对照。</p>';
    const rows=modelRun.teams,done=rows.filter(r=>r.done);
    const stale=Date.now()/1000-modelRun.at>400;
    const phase=done.length===10?'已完成':stale?'上次进度':'计算中';
    const wins=done.filter(r=>r.dps[2]>r.dps[1]).length;
    const even=done.filter(r=>r.dps[2]===r.dps[1]).length;
    const full=trained?`<p>小网络相对直接筛，10 队相对差的中位数为 ${sign(trained.median)}%。保留原起点一起选，最终选出的策略比起点提高 ${trained.up} 队，相对差中位数 ${sign(trained.gain)}%。</p>`:'';
    return `<b>让小网络分配半数试跑名额，能提高多少？</b>
      <div class="gapArm gapLong"><span>${phase} · ${done.length} / 10 队</span><b>网络 ${wins} 胜 · ${even} 平 · ${done.length-wins-even} 负</b>
        <progress max="230" value="${rows.reduce((s,r)=>s+r.steps,0)}" aria-label="细搜进度"></progress>
        <small>每队两边各 12 轮，首轮共用。胜负只按复测 DPS 的整数值，与显著性检验分开。</small></div>
      ${full}
      ${screening()}
      <p>以首次从零搜到 32,768 套时的首选为起点。直接筛和小网络使用相同的模拟预算。最后在原起点、直接筛和小网络三份方案中，用 512 场选定首选，再换 2,048 场验证。复测后不改选。</p>
      <details class="scAlt" data-gap-id="online-method"><summary>网络能看到什么</summary>
        <p>每队从头训练，输入包括伤害占比、重击贡献、暴击溢出、蒸发、融化、技能次数、充能和配装变化，以及每段动作。未读旧专场成绩或其他队网络参数。</p>
        <p>每轮先生成 1,024 个候选，两边各模拟 192 套。网络从第 2 轮起分配其中 96 个名额，另外 96 个按直接筛的方法取。两边先各测 4 场，再保留 16 套各测 16 场，最后 4 套各测 96 场，始终保留起点。</p>
        <small>每边共 16,896 场。共用第 1 轮的 1,408 场，32 场初始观察和基础面板核对另计。数值是本组的新种子复测，同一配置在不同批次的均值可能略有变化。每队只做一次配对，两边的群体可随搜索分叉。</small></details>
      <div class="gapCases">${each(rows,t=>{
        const r=trained?.rows[t.key];
        const label=t.steps===23?'正在复测':t.steps?`${t.steps} / 23 轮`:'等待计算';
        const config=r?`<details class="depthGear" data-gap-id="net-${t.key}"><summary>查看三组手法与配装</summary>
          <small>网络减直接筛 ${metric(r.vsDirect)} DPS · 约 95% 区间</small>
          ${each(Object.keys(netLabels),k=>packageView(t.key,'net-'+k,netLabels[k]+(k===t.chosen?' · 首选':''),r.plans[k],
            k==='base'?'':`<small>较起点 ${metric(r.plans[k].diff)} DPS</small>`))}</details>`:'';
        const result=t.done?`<div class="gapRows"><div><span>原起点</span><span>直接筛</span><span>小网络</span><span>网络差</span></div>
          <div>${each(t.dps,n=>`<span>${fmt(n)}</span>`)}<span class="${lift(t.dps[2]-t.dps[1])}">${sign(t.dps[2]-t.dps[1])}</span></div></div>
          <small>首选 · ${netLabels[t.chosen]}　网络差为小网络减直接筛</small>${config}`:`<small>${label}</small>`;
        return `<article class="gapCase"><b>${title(t.key)}</b>${result}${secondRound(t.key)}</article>`;
      })}</div>`;
  }
  const capReport=window.kiraraCap;
  const capStore='kirara.scout.cap.1';
  let capBusy=false,capPrevious={},capData=null;
  try{capPrevious=JSON.parse(localStorage.getItem(capStore))||{}}catch{}
  if(capReport){
    capData={at:0,teams:capReport.rows.map(r=>({...r,done:true,gen:64}))};
  }
  const capStamp=()=>capData?.at??-1;
  const capCount=()=>capData?.teams.filter(t=>t.done).length||0;
  async function loadCap(update){
    if(capBusy||capCount()===24)return;
    capBusy=true;
    try{
      const res=await fetch('/assets/kirara-scale-cap-1.js?t='+Math.floor(Date.now()/30000),{cache:'no-store'});
      if(!res.ok)return;
      const [r]=await res.json();
      if(r.series!=='yanfei-two-motifs-1'||!Number.isFinite(r.at)||r.teams.length!==24||
        new Set(r.teams.map(t=>t.key+'#'+t.run)).size!==24)return;
      if(!r.teams.every(t=>Object.hasOwn(report.panels,t.key)&&[1,2,3].includes(t.run)&&
          (t.run===1||Object.hasOwn(labels,t.key))&&Number.isInteger(t.gen)&&t.gen>=0&&t.gen<=64&&
          Number.isInteger(t.samples)&&(!t.done||t.gen===64&&t.dps?.length===3&&t.dps.every(Number.isFinite))))return;
      if(!capData||r.at>capData.at){
        capData=r;
        update();
      }
    }catch{}finally{capBusy=false}
  }
  function capView(){
    if(!capData)return '<p>正在读取两段手法对照，稍后会自动刷新。</p>';
    const rows=capData.teams;
    const n=capCount(),counts=rows.reduce((a,r)=>a+r.gen,0);
    const liveFlag=n===24?'已复测':Date.now()/1000-capData.at>480?'上次进度':'计算中';
    const previous=Object.keys(capPrevious).length>0;
    const fresh=rows.filter(t=>previous&&t.done&&!capPrevious[t.key+'#'+t.run]);
    const now=rows.filter(t=>t.done).map(t=>[t.key+'#'+t.run,true]);
    if(now.length)try{localStorage.setItem(capStore,JSON.stringify(Object.fromEntries(now)))}catch{}
    const intro=capReport?`<div class="gapRows"><div><span>末档对照</span><span>逐段更高</span><span>差值中位</span><span>相对差</span></div>
      ${each([['首次十队',capReport.first[2]],['七队三次',capReport.repeated[2]]],([k,v])=>`<div>
        <span>${k}</span><span>${v.higher}/${v.n}</span><span>${sign(v.dps)}</span><span>${sign(v.pct)}%</span></div>`)}
      </div><small>两行有七组重叠，分开统计。按每对先相减再取中位数。</small>`:'';
    const pairRows=t=>{
      const k=t.key,rep=t.run;
      const other=rep===1?marks.map(m=>report.panels[k].cold.plans[m].dps):
        listFor('cold').find(r=>r.key===k&&r.run===rep)?.dps;
      const full=t.full||other;
      const display=(tag,v,status)=>`<div><span>${tag}</span>${v?each(v,n=>`<span>${fmt(n)}</span>`):`<small>${status}</small>`}</div>`;
      const label=t.gen===64?'复测中':t.gen?t.gen+' / 64 代':'等待计算';
      const delta=t.delta?.[2];
      const comparison=delta?metric(delta):t.done&&full?sign(full[2]-t.dps[2]):'';
      const cards=t.plan?`<details class="depthGear" data-gap-id="limits-${k}-${rep}"><summary>查看两种动作库的首选</summary>
        ${packageView(k,'cap'+rep,'限两段',t.plan)}
        ${packageView(k,'free'+rep,'开放逐段',rep===1?report.panels[k].cold.plans['64']:series.teams[k].runs[rep-1].cold.final)}
        ${packageView(k,'capAlt'+rep,'限两段 · 另一分配',t.alt)}
        <small>首代共用 ${t.shared} / 512 份脚本。其余因压缩动作和去重而不同。</small></details>`:'';
      return `<div class="depthRep">第 ${rep} 次${comparison?`<span>末档逐段 ${comparison}</span>`:''}</div>
        <div class="gapRows"><div><span>动作库</span>${each(sizes,x=>`<span>${x} 套</span>`)}</div>
        ${display('限两段',t.done&&t.dps,label)}${display('开放逐段',full,'等待复测')}</div>${cards}`;
    };
    return `<b>同一套搜索规则，开放逐次重击有用吗？</b>
      <div class="gapArm gapLong"><span>${liveFlag} · ${n} / 24 组</span><b>限两段 · ${fmt(counts*512)} / 786,432 套</b>
        <progress max="1536" value="${counts}" aria-label="两段手法搜索进度"></progress>
        <small>每组 64 代，双方各试 32,768 套，分别用 113,600 场。</small></div>
      ${intro}
      ${fresh.length?`<div class="scGain">上次查看后新增 ${fresh.length} 组<small>${each(fresh,r=>esc(nickname(r.key))+' 第 '+r.run+' 次　')}</small></div>`:''}
      <p>两组都从零起步。限两段组把长动作压回原预设或两段组合。开放逐段组能分别安排每次重击、第二次 E、缺能时的动作和收手时机。表中差值为开放逐段减限两段。</p>
      <details class="scAlt" data-gap-id="cap-method"><summary>两组哪些条件相同</summary>
      <p>双方的角色顺序、命座和武器池、候选生成规则、随机种子、筛选名额与复测场数一致。限两段组在去重前压缩输入，尽量保留每段普攻次数和第二次战技的位置。仍可在缺能时先 EAZ，也可以在大招中安排第二次 E。</p>
      <p>压缩会改变首代脚本和后续入选方案。这项对照衡量限定动作库时整套搜索的表现，不能归因于某个特定招式。每个阶段各用独立于搜索的同一批 2,048 场，区间反映逐场差值的抽样误差。</p></details>
      <div class="gapCases">${each(Object.keys(report.panels),k=>`<article class="gapCase"><b>${title(k)}</b>
        ${each(rows.filter(r=>r.key===k),pairRows)}</article>`)}</div>`;
  }
  const stamp=()=>modes.map(m=>live[m]?.at||0).join('|');
  return {bridge,loadCap,capView,capStamp,capCount,load,pulse,policy,repeat,complete,stamp,network,loadNetwork,netStamp:()=>modelRun?.at??-1,oldStamp:()=>longStatus?.at??-1,oldPulse,oldSearch,loadOriginal};
};
