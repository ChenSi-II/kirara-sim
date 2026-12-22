'use strict';
// Distinguish an independently sampled audit from referrals made over the
// remaining pool. Only the audit has a known denominator for recall.
window.kiraraUnseenView=function({root,data,card,teamName,fmt,sign,esc}){
  const $=s=>root.querySelector(s), area=root.dataset?.unseen;
  const series='unseen-nicole-r1', storage='kirara.scout.unseen.1';
  const labels={prior:'角色标签',net:'原网络',pilot:'三套试跑',adapted:'校准网络'};
  const gens=[3,16,64], sizes=gens.map(g=>g*512);
  let live=null, report=null, busy=false, archiveBusy=false, picked=-1, prior=null;
  let term='', more=12, only='';
  try{prior=JSON.parse(localStorage.getItem(storage))}catch{}
  function valid(v){
    if(v?.series!==series||!Number.isFinite(v.at)||!Array.isArray(v.sizes)||v.sizes.length!==3||
      !v.sizes.every(Number.isInteger)||!Number.isInteger(v.stage)||v.stage<0||v.stage>2||
      !Number.isInteger(v.gen)||v.gen<(gens[v.stage-1]||0)||v.gen>gens[v.stage])return false;
    const [a,b,c]=v.sizes;
    if(a<128||a>128+b||b<16||b>64||c!==4)return false;
    const key=k=>typeof k==='string'&&new Set(k.split('+')).size===3&&k.split('+').length===3&&
      k.split('+').includes('nicole')&&k.split('+').every(t=>t!=='yanfei'&&Object.hasOwn(data,t));
    if(!Array.isArray(v.steps)||v.steps.length!==v.stage+1||v.team&&!key(v.team))return false;
    const seen=new Set();
    for(let i=0;i<v.steps.length;i++){
      const rows=v.steps[i];
      if(!Array.isArray(rows)||rows.length>v.sizes[i]||i<v.stage&&rows.length!==v.sizes[i]||
        new Set(rows.map(t=>t.key)).size!==rows.length||!rows.every(t=>key(t.key)&&
          Number.isInteger(t.dps)&&t.dps>0&&(!i||seen.has(t.key))))return false;
      seen.clear();
      for(const t of rows)seen.add(t.key);
    }
    return v.done===v.steps.flat().length;
  }
  const names=k=>k.split('+').filter(t=>t!=='nicole').map(t=>data[t].name).join(' · ');
  const total=()=>live.sizes.reduce((x,y)=>x+y,0);
  const phase=()=>picked<0?(live?.stage||0):picked;
  const status=()=>!live?'正在读取':live.done===total()?'复测完成':
    Date.now()/1000-live.at>450?'上次进度':'计算中';
  function changes(){
    const latest=Object.fromEntries(live.steps.flatMap((rows,i)=>rows.map(t=>[t.key,{i,dps:t.dps}])));
    try{localStorage.setItem(storage,JSON.stringify(latest))}catch{}
    if(!prior)return [];
    return Object.entries(latest).filter(([k,r])=>!prior[k]||prior[k].i<r.i).map(([k,r])=>({
      ...r,k,delta:Number.isInteger(prior[k]?.dps)?r.dps-prior[k].dps:null
    })).sort((a,b)=>(b.delta??-Infinity)-(a.delta??-Infinity)||b.dps-a.dps);
  }
  function summary(){
    const btn=$('#unseenLine');
    if(!btn||!live)return;
    const rows=changes();
    btn.hidden=false;
    btn.innerHTML=`<span><b>留出验证</b><small>${status()} · ${live.done}/${total()} 组</small></span>
      <span>${rows.length?'新增或更新 '+rows.length+' 队':live.team?esc(names(live.team)):report?'查看命中与分配':'独立抽样 128 队'} ›</span>`;
  }
  function history(){
    const rows=changes();
    if(!rows.length)return '';
    const added=rows.filter(t=>t.delta===null).length;
    return `<details class="scRevisit" data-us-detail="change"><summary>上次打开后 · ${added} 队新增 · ${rows.filter(t=>t.delta>0).length} 队提高</summary>
      <p>按本机上次读取的同队成绩对比。显示最新一轮成绩，跨轮变化含模拟波动。</p>
      ${rows.map(t=>`<div><span>${esc(names(t.k))}<small>${fmt(sizes[t.i])} 套</small></span>
      <strong class="${t.delta<0?'rnLoss':''}">${t.delta===null?'新增 '+fmt(t.dps):sign(t.delta)+' DPS'}</strong></div>`).join('')}</details>`;
  }
  function comparison(){
    if(!report)return '';
    const pane=(part,name)=>{
      const test=part==='audit';
      return `<article class="gapCase"><b>${name}</b>
        <div class="gapRows usMetrics"><div><span>各推 16 队</span><span>${test?'命中':'最高'}</span><span>中位</span><span>${test?'最高':'均值'}</span></div>
        ${Object.entries(labels).map(([key,label])=>{
          const x=report[part][key];
          return `<div><span>${label}</span><span>${test?x.top+' / 16':fmt(x.best)}</span>
            <span>${fmt(x.middle)}</span><span>${fmt(test?x.best:x.mean)}</span></div>`;
        }).join('')}</div>
        <small>${test?'只在 128 支随机样本里选。命中数指推荐名单与实测前 16 的交集。':'每种方法在 2,969 队中提名 16 队，去重后共 '+report.union+' 队。只测提名队，无法计算全池召回率。'}</small></article>`;
    };
    return `<div class="gapCases">${pane('audit','随机 128 队 · 1,536 套')}${pane('full','全池提名 · 8,192 套')}</div>`;
  }
  function intro(){
    if(!live)return '<p>正在读取服务器已复测的留出队伍。</p>';
    const current=live.team?esc(names(live.team))+' · '+live.gen+' / '+gens[live.stage]+' 代':
      (live.done===total()?'各轮均已完成':'等待下一组');
    const st=phase();
    return `<div class="gapIntro"><div><strong>没参加训练的队伍，谁挑得准？</strong>
      <small>${status()} · ${live.done} / ${total()} 组　${current}</small></div>
      <progress max="${total()}" value="${live.done}" aria-label="已完成独立复测的组数"></progress></div>
      ${history()}${comparison()}
      <details class="scAlt" data-us-detail="method"><summary>如何留出队伍 · 烟绯 × 尼可 · 4 金</summary>
        <p>扣除原十队对照、扩展的 96 队和最初网络训练用过的队伍，余下 2,969 支。每队都已有三套试跑成绩，按最高值 65% 加中位值 35% 计分。校准网络只用那 96 队的初选分学习三套试跑与深入搜索的差距。推荐名单在看到留出队的深入成绩前锁定。</p>
        <p>随机抽 128 队，四种方法各从中选 16 队，再给所有 128 队同样的 1,536 套预算。另由每种方法从全池选 16 队，先跑同样的初选，再继续到 8,192 套。两份名单有交集，初选每队只算一次。</p>
        <p>每种方法的最高选定分优先入围，去重后再按选定分补足 4 队，继续到 32,768 套。晋级看 224 场选定分，列表只用另一批 512、512、2,048 场的复测均值。120 秒单目标，每 6 秒掉 1 颗 2 能量无色微粒。</p>
        ${report?`<small>共 ${fmt(report.ledger.reduce((a,b)=>a+b))} 场。初选前 16 只在本次随机样本和预算下定义，不代表长期上限。</small>`:''}
      </details>
      <div class="gapSample rnStage">${live.sizes.map((n,i)=>`<button data-us-stage="${i}" aria-pressed="${st===i}" ${i>live.stage?'disabled':''}>${fmt(sizes[i])} 套<small>${live.steps[i]?.length||0} / ${n} 队</small></button>`).join('')}</div>
      <small>固定烟绯和尼可，下列显示另两名队友。${report?'点开查看命座、装备、手法与备选。':live.done===total()?'详细配置正在核对。':'初选包含随机样本和额外提名，完整命中统计待复核。'}</small>`;
  }
  function draw(){
    if(!live||!$('#usList'))return;
    const i=phase();
    const whole=live.steps[i].slice().sort((a,b)=>b.dps-a.dps||a.key.localeCompare(b.key));
    const terms=term.trim().toLowerCase().split(/\s+/);
    const visible=whole.filter(t=>terms.every(v=>[t.key,'烟绯',teamName(t.key)].join(' ').includes(v))&&
      (!report||!only||(!i&&only==='random'?t.random:(i?t.full:t.audit).includes(only))));
    $('#usCount').textContent=visible.length+' / '+whole.length+' 队';
    $('#usList').innerHTML=visible.slice(0,more).map(t=>{
      const last=live.steps[i-1]?.find(q=>q.key===t.key)?.dps;
      const via=(i?t.full:t.audit)?.map(m=>labels[m]).join('、');
      const line=[report?(!i?(t.random?'随机样本':'额外提名'):'全池提名'):'',via,
                  last?sign(t.dps-last)+' DPS':''].filter(Boolean).join(' · ');
      const title=`<span class="scNum">${whole.indexOf(t)+1}</span><div><b>${esc(names(t.key))}</b><small>${esc(line)}</small></div><strong>${fmt(t.dps)}<small>DPS ${t.plans?'＋':''}</small></strong>`;
      if(!t.plans)return `<div class="rnPlain">${title}</div>`;
      const diff=t.plans[1].diff;
      return `<details class="scTeam" data-us-detail="${t.key}"><summary>${title}</summary><div class="scInside">
        <p>${esc(teamName(t.key))}</p>${card(t,t.plans[0])}
        <details class="scAlt" data-us-detail="alt-${t.key}"><summary>另一分配 · ${fmt(t.plans[1].dps)} DPS</summary>
        <small>相对首选 ${sign(diff.value)} ± ${fmt(diff.half)} DPS</small>${card(t,t.plans[1])}</details></div></details>`;
    }).join('')||'<p>暂无符合条件的复测成绩。</p>';
    $('#usMore').hidden=more>=visible.length;
  }
  function refresh(){
    summary();
    if(!$('#usIntro'))return;
    const opened=new Set([...root.querySelectorAll('[open][data-us-detail]')].map(d=>d.dataset.usDetail));
    $('#usIntro').innerHTML=intro();
    const select=$('#usMethod');
    select.hidden=!report;
    select.innerHTML='<option value="">全部队伍</option>'+(!phase()?'<option value="random">随机 128 队</option>':'')+
      Object.entries(labels).map(([m,t])=>`<option value="${m}">${t}提名</option>`).join('');
    select.value=only;
    draw();
    root.querySelectorAll('[data-us-detail]').forEach(d=>d.open=opened.has(d.dataset.usDetail));
  }
  function mount(body){
    body.innerHTML=`<div class="rnRoot"><div id="usIntro"></div><div class="scFilters">
      <input id="usFind" type="search" aria-label="搜索留出队伍" placeholder="搜索队友，空格组合">
      <select id="usMethod" aria-label="按提名来源筛选" hidden></select><span id="usCount"></span></div>
      <div id="usList"></div><button id="usMore" hidden>再看 12 队</button></div>`;
    $('#usFind').value=term;
    $('#usFind').oninput=e=>{term=e.target.value;more=12;draw()};
    $('#usMethod').onchange=e=>{only=e.target.value;more=12;draw()};
    $('#usMore').onclick=()=>{more+=12;draw()};
    $('#usIntro').onclick=e=>{
      const btn=e.target.closest('button[data-us-stage]');
      if(btn){picked=Number(btn.dataset.usStage);more=12;only='';refresh()}
    };
    refresh();
    archive();
  }
  function archive(){
    if(!area||area==='live'||report||archiveBusy)return;
    function apply(){
      const z=window.kiraraUnseen;
      if(z?.series!==series||z.random!==128||z.universe!==2969||z.cut!==16)return;
      const steps=[z.first,z.selections,z.final].map(rows=>rows.map(t=>({...t,dps:t.plans[0].dps})));
      const v={series,steps,stage:2,done:steps.flat().length,at:0,team:'',gen:64,sizes:steps.map(r=>r.length)};
      if(!valid(v)||steps[0].filter(t=>t.random).length!==128)return;
      report=z;
      live=v;
      refresh();
    }
    if(window.kiraraUnseen){apply();return}
    archiveBusy=true;
    const s=document.createElement('script');
    s.src='/assets/kirara-unseen.js?v='+encodeURIComponent(area);
    s.onload=()=>{archiveBusy=false;apply()};
    s.onerror=()=>{archiveBusy=false;s.remove()};
    document.head.appendChild(s);
  }
  async function load(){
    if($('#usIntro'))archive();
    if(!area||busy||report||live&&live.done===total())return;
    busy=true;
    try{
      const f=await fetch('/assets/kirara-scout-unseen-1.js?t='+Math.floor(Date.now()/30000),{cache:'no-store'});
      if(!f.ok)return;
      const [v]=await f.json();
      if(report||!valid(v)||live&&(v.at<=live.at||v.done<live.done))return;
      live=v;
      refresh();
    }catch{}finally{busy=false}
  }
  return {valid,load,mount};
};
