'use strict';
// Low-cost coverage and a single shared test for all the way up to five.
window.kiraraFloor=function({known,pair,fmt,esc,sign,query,detail}){
  const id='open-price-floor-1';
  const steps={screen:'全队初筛',short:'第 4 代',extend:'第 16 代',deep:'第 64 代',
    upper:'补三至五金',buy:'逐项加金',verify:'统一复测',done:'复测完成'};
  const int=Number.isSafeInteger,positive=n=>int(n)&&n>0;
  const sharp=(d,v)=>int(d?.value)&&int(d.half)&&d.half>=0&&Math.abs(d.value-v)<=1;
  function valid(v){
    if(v?.series!==id)return false;
    if(!v.source)return Number.isFinite(v.at)&&Object.hasOwn(steps,v.phase)&&positive(v.total)&&
      int(v.done)&&v.done>=0&&v.done<=v.total&&(v.phase!=='screen'||v.total===2842)&&
      (v.phase!=='done'||v.done===v.total)&&Array.isArray(v.active)&&v.active.every(a=>
        known(a?.key)&&int(a.gen)&&a.gen>=0&&a.gen<=5&&typeof a.action==='string');
    const z=v.counts,a=v.rows;
    if(!(/^[0-9a-f]{64}$/.test(v.source)&&v.test===2048&&z?.screen===289296&&
      z.total===z.screen+z.low+z.high+z.purchase+z.test&&z.high===4*3*64384&&
      z.purchase>0&&z.test>0&&z.test%2048===0&&z.low>0&&
      v.screen?.[0]===1176&&v.screen?.[1]===2842&&v.wins?.length===2&&
      v.wins.every((w,i)=>w[0]+w[1]===v.screen[i])&&Array.isArray(a)&&a.length>=4&&a.length<=16&&
      new Set(a.map(t=>t.key)).size===a.length&&new Set(a.map(t=>t.bucket)).size===a.length&&
      [1,2].every(g=>a.filter(t=>t.origin===g).length===2)&&
      [28,8,0].every((d,i)=>v.stages?.[i]===a.length+d)))return false;
    let purchases=0;
    for(const t of a){
      if(!(known(t.key)&&[0,1,2].includes(t.origin)&&int(t.bucket)&&t.bucket>=0&&t.bucket<a.length&&
          [4,5].includes(t.levels?.length)&&Object.keys(t.edges||{}).length===t.levels.length-3))return false;
      if(t.origin===1&&t.levels.length!==5)return false;
      for(const [i,r] of t.levels.entries()){
        if(r.g!==6-t.levels.length+i||!positive(r.dps))return false;
        if(!i){if(r.step!==null)return false;continue}
        const prev=t.levels[i-1].dps;
        if(!sharp(r.step,r.dps-prev))return false;
        if(r.g<=3){
          const e=t.edges[r.g];
          if(!(positive(e?.dps)&&e.buy&&typeof e.buy==='string'&&int(e.index)&&e.index>=0&&
            positive(e.offers)&&sharp(e.change,e.dps-prev)&&sharp(e.vs,r.dps-e.dps)))return false;
          purchases+=e.offers;
        }
      }
    }
    return z.purchase===purchases*128;
  }
  function validPart(d,t,v){
    if(d?.source!==v.source||d.series!==id||d.key!==t.key||!Array.isArray(d.plans)||!detail.allScripts(d,d.plans)||
       d.plans.some(p=>p.n!==2048))return false;
    const sum=p=>p?.slot.reduce((a,b)=>a+b,0);
    for(const row of t.levels){
      const ids=d.levels?.[row.g],e=t.edges[row.g];
      if(ids?.length!==(row.g<3?3:1)||new Set(ids).size!==ids.length||
         ids.some(j=>sum(d.plans[j])!==row.g)||d.plans[ids[0]].dps!==row.dps)return false;
      if(e){
        const q=d.plans[e.index],p=d.plans[d.levels[row.g-1][0]];
        const code=a=>a.code.map(i=>d.lines[i]).join('\n');
        if(q?.dps!==e.dps||sum(q)!==row.g||!q.slot.every((x,i)=>[0,1].includes(x-p.slot[i]))||
           JSON.stringify(q.art)!==JSON.stringify(p.art)||code(q).split('\nactive ')[1]!==code(p).split('\nactive ')[1]||
           code(q).split('\n').filter((x,i)=>x!==code(p).split('\n')[i]).length!==1)return false;
      }
    }
    return true;
  }
  const cache=new Map();
  async function fetchPart(t,v){
    const key=v.source+':'+t.bucket;
    if(!cache.has(key))cache.set(key,(async()=>{
      const r=await fetch('/assets/kirara-floor-'+t.bucket+'-data.js?v='+v.source.slice(0,12));
      if(!r.ok)throw Error('floor');
      const [doc]=await r.json();
      if(!validPart(doc,t,v))throw Error('floor plans');
      return doc;
    })());
    try{return await cache.get(key)}catch(e){cache.delete(key);throw e}
  }
  let first=true,key=query?.get('floor')||'',g=Number(query?.get('fee'))||2;
  let alt=Number(query?.get('version'))||0;
  const change=d=>`<strong class="${d.value<0?'gvNeg':'gvPos'}">${sign(d.value)}</strong> ± ${fmt(d.half)}`;
  function render(el,v,expand=false){
    if(!el||!v)return;
    if(!v.source){
      const a=v.active[0],old=Date.now()/1000-v.at>480;
      el.innerHTML=`<div class="gvActive"><div><b>一、二金起步 · ${steps[v.phase]}</b><small>${fmt(v.done)} / ${fmt(v.total)} 队</small></div>
        <small>${a?(old?'上次计算 ':'正在算 ')+esc(pair(a.key))+(a.gen?' '+a.gen+' 金 · '+esc(a.action)+' 代':'')+'。':''}
        一金 1,176 队，二金 2,842 队。按各自档位成绩选队。</small>
        ${v.failed?'<small>有 '+v.failed+' 队待核对</small>':''}</div>`;
      return;
    }
    if(el._floor===v&&!expand)return;
    el._floor=v;
    const jump=first&&query?.has('floor');
    const open=jump||expand||el.querySelector('details')?.open;
    first=false;
    const byTier=(r,x)=>r.levels.find(t=>t.g===x);
    const order=[...v.rows].sort((a,b)=>(byTier(b,g)?.dps||0)-(byTier(a,g)?.dps||0)||a.key.localeCompare(b.key));
    const t=order.find(x=>x.key===key)||order[0];
    key=t.key;
    const tier=byTier(t,g)||t.levels[0];
    g=tier.g;
    const e=t.edges[g];
    if(![0,1,2,3].includes(alt)||(alt===3?!e:g>=3))alt=0;
    const options=order.map(x=>`<option value="${esc(x.key)}" ${x.key===key?'selected':''}>${esc(pair(x.key))} · ${x.levels[0].g} 金起</option>`).join('');
    const url='?scout=value&floor='+encodeURIComponent(key)+'&fee='+g+'&version='+alt;
    el.innerHTML=`<details class="scAlt" data-gv="floor" ${open?'open':''}><summary>从一、二金起步 · ${v.rows.length} 队逐档到五金</summary>
      <p>一金 1,176 队、二金 2,842 队均已初筛。各从低金选出两支新队，并给首轮能组出的 ${v.rows.length-4} 支队补档。同队各档用相同种子各复测 2,048 场。</p>
      <div class="gvFloorWinners">${[1,2].map(fee=>{
        const leader=v.rows.filter(r=>byTier(r,fee)).sort((a,b)=>byTier(b,fee).dps-byTier(a,fee).dps)[0];
        return `<button data-floor-top="${fee}" data-floor-team="${esc(leader.key)}"><small>${fee} 金首位 ›</small>
          <strong>${fmt(byTier(leader,fee).dps)}</strong><span>${esc(pair(leader.key))}</span></button>`;
      }).join('')}</div>
      <label for="gvFloorOrigin">选队 · 按当前金档 DPS 排列</label>
      <select id="gvFloorOrigin">${options}</select>
      <small>${t.origin?t.origin+' 金入围 · 向上补齐':'首轮入围 · 向下补齐'}。点各金档看配装，颜色深的是当前档。</small>
      <div class="gvFeeGrid" style="--fees:${t.levels.length}">${t.levels.map(r=>`<button data-floor-g="${r.g}" aria-pressed="${r.g===g}"><small>${r.g} 金</small>
        <strong>${fmt(r.dps)}</strong><span>${r.step?sign(r.step.value):'起点'}</span></button>`).join('')}</div>
      ${e?`<div class="gvRecommend"><small>第 ${g} 金 · 直接购买</small><b>${esc(e.buy)}</b>
        <div><b>${change(e.change)} DPS</b><span>共试 ${fmt(e.offers)} 项</span></div>
        <small>允许独立重配后，比直接购买 ${change(e.vs)} DPS。可调整投入，未必能连买。</small></div>`:
        tier.step?`<small>独立重配比前档 ${change(tier.step)} DPS，可能需要更换投入。</small>`:''}
      ${g<3||e?`<div class="gvChoices">${[[0,'独立首选'],...(g<3?[[1,'备选 1'],[2,'备选 2']]:[]),...(e?[[3,'直接买']]:[])].map(([j,s])=>`<button data-floor-alt="${j}" aria-pressed="${j===alt}">${s}</button>`).join('')}</div>`:''}
      <div class="gvTitle"><b>${g} 金 · ${alt===3?'直接购买':alt?'备选 '+alt:'独立首选'}</b><a href="${url}">本方案链接</a></div>
      <div id="gvFloorGear">展开后读取配装与手法</div>
      <small>每个低金组合试 6 套自行生成和 6 套借用动作，装备逐对相同。复选按 ${v.stages.join(' → ')} 队晋级。低金每代试 256 套，共 64 代。低金备选优先保留不同金数分配。直接购买沿用前一档的独立首选，只改一行声明，逐项各 128 场选定。表内 ± 为配对差的约 95% 半宽。</small>
      <small>该实验含 ${fmt(v.counts.total)} 场。同队重测种子与首轮不同，三至五金可能有小幅变化。</small>
      </details>`;
    const area=el.querySelector('#gvFloorGear'),summary=el.querySelector('details');
    async function load(){
      if(!summary.open||area.querySelector('.gvGear'))return;
      const selected=alt===3?e.index:null,which=alt,fee=g;
      area.textContent='正在读取配装与手法…';
      try{
        const d=await fetchPart(t,v);
        area.innerHTML=detail.equipment(t,d,d.plans[selected??d.levels[fee][which]]);
      }catch{area.innerHTML='<button data-floor-retry>重试读取方案</button>'}
    }
    summary.ontoggle=()=>{if(summary.open)load()};
    if(open)load();
    if(jump)el.scrollIntoView({block:'start'});
    el.querySelector('#gvFloorOrigin').onchange=e=>{key=e.target.value;alt=0;render(el,v,true)};
    el.onclick=async event=>{
      const b=event.target.closest('button');
      if(!b)return;
      const a=b.dataset;
      if(a.floorTop){key=a.floorTeam;g=Number(a.floorTop);alt=0}
      else if(a.floorG){g=Number(a.floorG);alt=0}
      else if(a.floorAlt!==undefined)alt=Number(a.floorAlt);
      else if(b.hasAttribute('data-floor-retry')){load();return}
      else if(b.hasAttribute('data-gv-copy')){
        const input=area.querySelector('textarea');
        try{await navigator.clipboard.writeText(input.value);b.nextElementSibling.textContent='已复制'}
        catch{input.focus();input.select();b.nextElementSibling.textContent='已选中，可长按复制'}
        return;
      }else return;
      render(el,v,true);
    };
  }
  return {valid,validPart,render};
};
