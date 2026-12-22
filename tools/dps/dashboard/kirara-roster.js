'use strict';
// One scoreboard for the three *separate* rounds of the held-out race.
// Only locked, independent measurements reach the public feed.
window.kiraraRosterView=function({root,data,card,teamName,fmt,sign,esc}){
  let archived=window.kiraraLadder, archiveBusy=false;
  const localKey='kirara.ladder.history.1';
  const limits=[96,24,8], sizes=[1536,8192,32768],gens=[3,16,64],reps=[512,512,2048];
  let prior=null,live=null,loading=false,selected=-1,query='',count=12;
  const $=s=>root.querySelector(s);
  try{prior=JSON.parse(localStorage.getItem(localKey))}catch{}
  const keyOK=k=>typeof k==='string'&&k.split('+').length===3&&k.split('+').includes('nicole')&&
    new Set(k.split('+')).size===3&&k.split('+').every(t=>Object.hasOwn(data,t)&&t!=='yanfei');
  function valid(r){
    if(r?.series!=='independent-yanfei-nicole-roster-1'||!Number.isFinite(r.at)||r.total!==128||
      !Number.isInteger(r.stage)||r.stage<0||r.stage>2||!Number.isInteger(r.gen)||r.gen<0||
      r.gen>gens[r.stage]||r.team&&!keyOK(r.team)||!Array.isArray(r.steps)||r.steps.length!==r.stage+1)return false;
    if(!r.steps.every((phase,i)=>Array.isArray(phase)&&phase.length<=limits[i]&&
        (i===r.stage||phase.length===limits[i])&&new Set(phase.map(t=>t.key)).size===phase.length&&
        phase.every(t=>keyOK(t.key)&&Number.isInteger(t.dps)&&t.dps>0&&
          (!i||r.steps[i-1].some(p=>p.key===t.key)))))return false;
    return r.done===r.steps.flat().length;
  }
  function finalSnapshot(){
    if(!archived?.complete)return;
    live={at:0,total:128,done:128,stage:2,team:'',gen:64,steps:archived.phases.map(r=>r.map(t=>({
      key:t.key,dps:t.plans[0].dps,why:t.reason
    })))};
  }
  finalSnapshot();
  function fetchArchive(){
    const revision=root.dataset?.ladder;
    if(!revision||archived||archiveBusy)return;
    archiveBusy=true;
    const s=document.createElement('script');
    s.src='/assets/kirara-ladder.js?v='+encodeURIComponent(revision);
    s.onload=()=>{
      archiveBusy=false;
      const v=window.kiraraLadder;
      if(v?.series!=='independent-yanfei-nicole-roster-1'||!Array.isArray(v.phases)||
        !v.phases.length||v.phases.length>3||!v.phases.every((rows,i)=>rows.length===limits[i]&&
          rows.every(t=>keyOK(t.key)&&t.plans?.length===2&&t.plans.every(p=>p.n===reps[i])))||
        !!v.complete!==(v.phases.length===3))return;
      archived=v;
      finalSnapshot();
      refresh();
      remember();
    };
    s.onerror=()=>{archiveBusy=false;s.remove()};
    document.head.appendChild(s);
  }
  const stage=()=>selected<0?(live?.stage||0):selected;
  const plan=(i,k)=>archived?.phases[i]?.find(t=>t.key===k);
  const status=()=>!live?'正在读取进度':live.done===128?'已完成':Date.now()/1000-live.at>450?'上次进度':'计算中';
  const names=k=>k.split('+').filter(n=>n!=='nicole').map(t=>data[t].name).join(' · ');
  const from=(i,k)=>live.steps[i-1]?.find(t=>t.key===k)?.dps;
  const latest=()=>Object.fromEntries(live.steps.flatMap((phase,i)=>phase.map(t=>[t.key,{i,dps:t.dps}])));
  function changes(){
    if(!prior||!live)return [];
    const updates=[];
    for(const [k,t] of Object.entries(latest())){
      const earlier=prior[k];
      if(!earlier||Number.isInteger(earlier.i)&&earlier.i<t.i&&Number.isFinite(earlier.dps))
        updates.push({k,...t,before:earlier?.dps,delta:earlier?t.dps-earlier.dps:null});
    }
    return updates.sort((a,b)=>(b.delta??-Infinity)-(a.delta??-Infinity)||b.dps-a.dps);
  }
  function summary(){
    const box=$('#rosterLine');
    if(!box||!live)return;
    const rec=changes(),gain=rec.filter(t=>t.delta>0);
    const now=live.team?esc(names(live.team)):'';
    const badge=rec.length?'新增或更新 '+rec.length+' 队'+(gain.length?' · '+gain.length+' 队提高':''):'';
    box.hidden=false;
    box.innerHTML=`<span><b>尼可 · 扩展选队</b><small>${status()} · ${live.done}/128 组</small></span>
      <span>${badge||now||(live.done===128?'96 队选出 8 队':fmt(sizes[live.stage])+' 套')} ›</span>`;
  }
  function history(){
    const updates=changes();
    if(!updates.length)return '';
    const plus=updates.filter(t=>t.delta>0),first=updates.filter(t=>t.delta===null);
    const text=t=>t.delta===null?'新增 '+fmt(t.dps):sign(t.delta)+' DPS';
    return `<details class="scRevisit" data-rn-details="changes">
      <summary>上次打开后 · ${first.length} 队新增 · ${plus.length} 队提高${plus.length?' · 最大 '+sign(plus[0].delta):''}</summary>
      <p>只在当前浏览器比较同队两次可见的复测均值。新队只展示本次成绩。</p>
      ${updates.map(t=>`<div><span>${esc(names(t.k))}<small>${fmt(sizes[t.i])} 套</small></span><strong class="${t.delta<0?'rnLoss':''}">${text(t)}</strong></div>`).join('')}</details>`;
  }
  function overview(){
    if(!live)return '<p>正在读取 96 支队伍的进度，稍后自动刷新。</p>';
    const done=live.done===128;
    const current=done?'全部三轮已复测':live.team?
      '当前 '+esc(names(live.team))+' · '+(live.gen===gens[live.stage]?'复测中':live.gen+' / '+gens[live.stage]+' 代'):'正在切换队伍';
    const work=live.steps.reduce((s,rows,i)=>s+rows.length*(gens[i]-(gens[i-1]||0)),0)+
      (live.team?live.gen-(gens[live.stage-1]||0):0);
    const max=limits.reduce((s,n,i)=>s+n*(gens[i]-(gens[i-1]||0)),0);
    const screen=archived?.screen;
    return `<div class="gapIntro"><div><strong>固定烟绯、尼可，另两人怎么选？</strong>
       <small>${status()} · ${fmt(work*512)} / ${fmt(max*512)} 套 · ${current}</small></div>
       <progress aria-label="新增搜索候选数" max="${max}" value="${work}"></progress></div>
       ${history()}
       <details data-rn-details="method" class="scAlt"><summary>96 队如何晋级 · 120 秒 · 4 金</summary>
         <p>排除最先研究的十队，取原初选里其余 82 支烟绯、尼可队，再按网络、试跑、标签和随机抽样分别补 5、5、2、2 队。只把队友名单给联合搜索器。从零生成装备、分配与手法，不继承旧队的成品。</p>
         <p>初选前 16 队晋级，另按无合仪、冰队、纯火雷、治疗和随机名额补足 24 队。复选前 6 队晋级，再优先加入未在前列出现的队友，补足 8 队。后续从上一轮继续，手法和配装都可变化。</p>
         <p>每轮用 224 场选定首选与备选。另用 512、512、2,048 场复测。晋级只读选定分数，下面按复测均值展示，可能与实际晋级顺序不同。每 6 秒掉 1 颗 2 能量的无色微粒。</p>
         ${screen?`<p>在这 96 队内各取前 24，原网络命中本轮初选前 24 中的 ${screen.top.net} 队，三套试跑命中 ${screen.top.pilot} 队，角色标签命中 ${screen.top.prior} 队。</p>`:''}
         <small>86 队参加过最初的选队网络训练，不能把本次排名当作对未见队伍的测试。</small>
       </details>
       <div class="gapSample rnStage">${limits.map((n,i)=>`<button data-rn-stage="${i}" aria-pressed="${i===stage()}" ${i>live.stage?'disabled':''}>
         <span>${fmt(sizes[i])} 套</span><small>${live.steps[i]?.length||0} / ${n} 队</small></button>`).join('')}</div>
       <small>下列只写另两位队友。每个数字都是锁定后的 ${fmt(reps[stage()])} 场复测均值。${plan(stage(),live.steps[stage()]?.[0]?.key)?'点开看命座、装备与另一分配。':'本轮核对后补充配装。'}</small>`;
  }
  function row(t,i,rank){
    const p=plan(i,t.key);
    const old=from(i,t.key);
    const gain=old!==undefined?sign(t.dps-old)+' DPS':'';
    const note=[i===0?p?.intake:t.why,p?.sustain,gain].filter(Boolean).join(' · ');
    const title=`<span class="scNum">${rank}</span><div><b>${esc(names(t.key))}</b><small>${esc(note)}</small></div><strong>${fmt(t.dps)}<small>DPS ${p?'＋':''}</small></strong>`;
    if(!p)return `<div class="rnPlain">${title}</div>`;
    return `<details class="scTeam" data-rn-details="${t.key}"><summary>${title}</summary><div class="scInside">
      <p>${esc(teamName(t.key))} · 选定时第 ${p.pick} 名 · ${p.splits} 种投入分配</p>
      ${old!==undefined?`<div class="scGain">上一轮 ${fmt(old)} → 本轮 ${fmt(t.dps)}　${gain}<small>两批均值之差，含抽样波动。</small></div>`:''}
      ${card(p,p.plans[0])}
      <details class="scAlt" data-rn-details="other-${t.key}"><summary>另一分配 · ${fmt(p.plans[1].dps)} DPS</summary>
        <small>相对首选 ${sign(p.plans[1].diff.value)} ± ${fmt(p.plans[1].diff.half)} DPS</small>
        ${card(p,p.plans[1])}</details></div></details>`;
  }
  function draw(){
    if(!live||!$('#rnList'))return;
    const terms=query.trim().toLowerCase().split(/\s+/);
    const i=stage();
    const measured=live.steps[i].slice().sort((a,b)=>b.dps-a.dps);
    const visible=measured.filter(t=>{
      const match=[t.key,'烟绯',teamName(t.key),t.why,plan(i,t.key)?.sustain,plan(i,t.key)?.intake].join(' ');
      return terms.every(s=>match.includes(s));
    });
    $('#rnCount').textContent=visible.length+' / '+measured.length+' 队';
    $('#rnList').innerHTML=visible.slice(0,count).map(t=>row(t,i,measured.indexOf(t)+1)).join('')||
        '<p>'+(measured.length?'没有符合条件的队伍。':'本轮尚无已复测结果。')+'</p>';
    $('#rnMore').hidden=visible.length<=count;
  }
  function mount(body){
    body.innerHTML=`<div class="rnRoot"><div id="rnIntro">${overview()}</div>
      <div class="scFilters"><input type="search" id="rnFind" aria-label="搜索另外两位队友" placeholder="搜索队友，空格组合"><span id="rnCount"></span></div>
      <div id="rnList"></div><button id="rnMore" hidden>再看 12 队</button></div>`;
    $('#rnFind').value=query;
    $('#rnFind').oninput=e=>{query=e.target.value;count=12;draw()};
    $('#rnMore').onclick=()=>{count+=12;draw()};
    draw();
    fetchArchive();
  }
  function refresh(){
    summary();
    if(!$('#rnIntro'))return;
    const opened=new Set([...root.querySelectorAll('[data-rn-details][open]')].map(d=>d.dataset.rnDetails));
    $('#rnIntro').innerHTML=overview();
    draw();
    root.querySelectorAll('[data-rn-details]').forEach(d=>{if(opened.has(d.dataset.rnDetails))d.open=true});
  }
  function setStage(i){
    selected=i;count=12;refresh();
  }
  function remember(){
    if(live)try{localStorage.setItem(localKey,JSON.stringify(latest()))}catch{}
  }
  async function load(){
    if($('#rnIntro'))fetchArchive();
    if(loading||live?.done===128)return;
    loading=true;
    try{
      const f=await fetch('/assets/kirara-scout-ladder-1.js?t='+Math.floor(Date.now()/30000),{cache:'no-store'});
      if(!f.ok)return;
      const [r]=await f.json();
      if(archived?.complete||!valid(r)||live&&(r.at<=live.at||r.done<live.done))return;
      live=r;
      refresh();
      remember();
    }catch{}finally{loading=false}
  }
  return {mount,setStage,load,refresh,remember,valid};
};
