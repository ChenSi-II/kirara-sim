'use strict';
// Every comparison has a no-buy counterpart. Never pick a different winner
// from the verification scores in the browser.
window.kiraraSwap=function({known,pair,fmt,esc,sign,query,detail}){
  const id='team-without-refunds-1';
  const phases={screen:'筛可用队友',tune:'调配装和手法',verify:'独立复测',done:'复测完成'};
  const actions={same:'原队 · 不买',paid:'原队 · 加金',free:'自由组队 · 不买',open:'自由组队 · 加金',base:'最初方案'};
  const pairs={adjust:['same','base'],stay:['paid','same'],change:['free','same'],
    extra:['open','paid'],gain:['open','free'],total:['open','base']};
  const int=Number.isSafeInteger,pos=x=>int(x)&&x>0;
  const paid=k=>k==='paid'||k==='open';
  const stage=v=>phases[v.phase];
  function valid(v){
    if(v?.series!==id)return false;
    if(!v.source)return Number.isFinite(v.at)&&pos(v.total)&&int(v.done)&&v.done>=0&&v.done<=v.total&&
      Object.hasOwn(phases,v.phase)&&(v.phase!=='done'||v.done===v.total)&&Array.isArray(v.active)&&
      v.active.every(x=>known(x?.key)&&x.action===v.phase&&[3,4,5].includes(x.g));
    const z=v.counts;
    if(!(/^[0-9a-f]{64}$/.test(v.source)&&v.test===2048&&pos(v.groups)&&v.groups<=24&&
         pos(v.reachable)&&v.reachable>=v.selected&&v.selected>=48&&v.placements>=v.selected&&
         pos(v.count)&&z?.audition===40*v.reachable&&pos(z.selection)&&z.verification===v.count*v.test&&
         z.total===z.audition+z.selection+z.verification&&v.rows?.length===24&&v.metrics?.length===2))return false;
    const index=new Map();
    for(const t of v.rows){
      if(!(known(t?.key)&&[4,5].includes(t.g)&&int(t.group)&&t.group>=0&&t.group<v.groups&&
           t.counts?.length===2&&t.selected?.length===2&&t.counts.every((n,i)=>pos(n)&&n<=3403&&
             pos(t.selected[i])&&n>=t.selected[i])))return false;
      for(const name of Object.keys(actions)){
        const a=t.acts?.[name];
        if(!a||!known(a.key)||!pos(a.dps)||a.g!==t.g-Number(!paid(name))||!int(a.index)||a.index<0||
           a.index>=v.count||typeof a.buy!=='string'||!a.buy||
           (paid(name)?!['join','cons','refine','weapon'].includes(a.kind):a.kind!=='')||
           (name!=='free'&&name!=='open'&&a.key!==t.key))return false;
        const stamp=[a.key,a.g,a.dps,a.buy].join('|');
        if(index.has(a.index)&&index.get(a.index)!==stamp)return false;
        index.set(a.index,stamp);
      }
      if(!Object.entries(pairs).every(([m,[a,b]])=>{
        const d=t.diffs?.[m];
        return d&&int(d.value)&&int(d.half)&&d.half>=0&&Math.abs(t.acts[a].dps-t.acts[b].dps-d.value)<=1;
      }))return false;
    }
    if(new Set(v.rows.map(t=>t.key)).size!==12||new Set(v.rows.map(t=>t.group)).size!==v.groups)return false;
    return [4,5].every((g,i)=>{
      const a=v.rows.filter(t=>t.g===g),m=v.metrics[i],b=a.filter(t=>t.counts[1]>1);
      return m.g===g&&m.n===12&&a.length===12&&new Set(a.map(t=>t.key)).size===12&&
        m.eligible===b.length&&m.swaps===b.filter(t=>t.acts.open.key!==t.key).length&&
        m.joined===b.filter(t=>t.acts.open.kind==='join').length&&
        m.clear===b.filter(t=>t.acts.open.key!==t.key&&t.diffs.extra.value>t.diffs.extra.half).length;
    });
  }
  function validPlans(file,v){
    if(file?.source!==v.source||file.series!==id||file.plans?.length!==v.count||!Array.isArray(file.lines))return false;
    if(!file.plans.every(t=>known(t.key)&&[3,4,5].includes(t.g)&&t.p?.n===2048&&
      t.p.slot?.reduce((s,n)=>s+n,0)===t.g&&detail.allScripts(file,[t.p])))return false;
    return v.rows.every(r=>Object.values(r.acts).every(a=>{
      const t=file.plans[a.index];
      return t?.key===a.key&&t.g===a.g&&t.p.dps===a.dps;
    }));
  }
  let loaded=null;
  async function read(v){
    if(!loaded)loaded=(async()=>{
      const r=await fetch('/assets/kirara-swap-0-data.js?v='+v.source.slice(0,12));
      if(!r.ok)throw Error('swap');
      const [data]=await r.json();
      if(!validPlans(data,v))throw Error('plans');
      return data;
    })();
    try{return await loaded}catch(e){loaded=null;throw e}
  }
  let gold=query?.get('coin')==='5'?5:4,key=query?.get('roster');
  let aim=Object.hasOwn(actions,query?.get('case'))?query.get('case'):'open';
  let first=true;
  const change=d=>`<strong class="${d.value<0?'gvNeg':'gvPos'}">${sign(d.value)}</strong> ± ${fmt(d.half)}`;
  function show(el,v,expand=false){
    if(!el||!v)return;
    if(!v.source){
      const a=v.active[0],stale=Date.now()/1000-v.at>600;
      el.innerHTML=`<div class="gvActive"><div><b>换队与加金 · ${stage(v)}</b>
        <small>${fmt(v.done)} / ${fmt(v.total)} 组</small></div>
        <small>${a?(stale?'上次计算 ':'正在算 ')+esc(pair(a.key))+' '+a.g+' 金。':''}保留所有已购角色与武器，另测不花钱换人。</small>
        ${v.failed?'<small>有 '+v.failed+' 组等待核对。</small>':''}</div>`;
      return;
    }
    if(el._swap===v&&!expand)return;
    el._swap=v;
    const jump=first&&key&&v.rows.some(x=>x.key===key);
    first=false;
    const open=jump||expand||el.querySelector('details')?.open;
    const list=v.rows.filter(t=>t.g===gold).sort((a,b)=>b.diffs.extra.value-a.diffs.extra.value||b.acts.open.dps-a.acts.open.dps);
    const row=list.find(t=>t.key===key)||list[0],m=v.metrics[gold-4];
    key=row.key;
    const a=row.acts,d=row.diffs,selected=a[aim];
    const option=t=>`<option value="${esc(t.key)}" ${t.key===key?'selected':''}>${esc(pair(t.key))} · ${t.acts.open.key===t.key?'保留原队':sign(t.diffs.extra.value)}</option>`;
    const block=k=>`<button aria-pressed="${aim===k}" data-swap-view="${k}">
      <small>${actions[k]} · ${a[k].g} 金</small><strong>${fmt(a[k].dps)}</strong>
      <span>${esc(pair(a[k].key))}</span><small>${paid(k)?esc(a[k].buy):'保留原投入'}</small></button>`;
    const url='?scout=value&roster='+encodeURIComponent(key)+'&coin='+gold+'&case='+aim;
    el.innerHTML=`<details class="scAlt" data-gv="swap" ${open?'open':''}><summary>保留已买的角色和武器，换队能多打多少？</summary>
      <div class="gvChoices">${[4,5].map(g=>`<button data-swap-price="${g}" aria-pressed="${gold===g}">第 ${g} 金</button>`).join('')}</div>
      <p>12 支起点队中，${m.eligible} 支可以换人，搜索器为 ${m.swaps} 支换了队友，其中 ${m.joined} 支买了新角色。${m.clear} 支换队后的提升超过复测区间半宽。</p>
      <label for="gvSwapOrigin">选原队 · 按加金后换队的增幅排列</label>
      <select id="gvSwapOrigin">${list.map(option).join('')}</select>
      <div class="gvRecommend"><small>允许换人时 · 第 ${gold} 金收益</small>
        <div><b>${change(d.gain)} DPS</b></div>
        <small>同为 ${gold} 金，比留在原队 ${change(d.extra)} DPS</small>
        <small>只换人不加金，比调整后的原队 ${change(d.change)} DPS</small>
      </div>
      <div class="gvSwapPick">${['same','paid','free','open'].map(block).join('')}</div>
      <button data-swap-view="base" aria-pressed="${aim==='base'}">原始 ${gold-1} 金 · ${fmt(a.base.dps)} DPS</button>
      <small>${row.counts[1]===1?'这份持有清单下只有原队符合条件。':'允许换人时也可选回原队。'}原队调整 ${change(d.adjust)}，原队调整后再加金 ${change(d.stay)} DPS。</small>
      <div class="gvTitle"><b>${actions[aim]} · ${selected.g} 金</b><a href="${url}">本方案链接</a></div>
      <b>${esc(pair(selected.key))} · ${esc(selected.buy)}</b>
      <div id="gvSwapGear" aria-live="polite">展开后读取脚本与配装</div>
      <p>不加金与加金分别可组 ${fmt(row.counts[0])} 和 ${fmt(row.counts[1])} 队，复选 ${row.selected[0]} 和 ${row.selected[1]} 队。保留已付费角色及命座，限定武器可移动，精炼逐把保留。两档各自调整手法和装备，选定后同种子复测 2,048 场，± 只反映模拟抽样误差。</p>
      <small>共 ${v.groups} 组不同持有清单。核对 ${fmt(v.placements)} 种可行装备分配，合计 ${fmt(v.counts.total)} 场。入选按选定分锁定，复测有波动，不按结果改选。</small>
      </details>`;
    const outer=el.querySelector('details'),slot=el.querySelector('#gvSwapGear');
    async function load(){
      if(!outer.open||slot.querySelector('.gvGear'))return;
      slot.textContent='正在读取配装与手法…';
      try{
        const doc=await read(v);
        slot.innerHTML=detail.equipment({key:selected.key},doc,doc.plans[selected.index].p);
      }catch{slot.innerHTML='<button data-swap-retry>重试读取方案</button>'}
    }
    outer.ontoggle=()=>{if(outer.open)load()};
    if(open)load();
    if(jump)el.scrollIntoView({block:'start'});
    el.querySelector('#gvSwapOrigin').onchange=e=>{key=e.target.value;aim='open';show(el,v,true)};
    el.onclick=async e=>{
      const b=e.target.closest('button');
      if(!b)return;
      if(b.dataset.swapPrice){gold=Number(b.dataset.swapPrice);aim='open'}
      else if(b.dataset.swapView)aim=b.dataset.swapView;
      else if(b.hasAttribute('data-swap-retry')){load();return}
      else if(b.hasAttribute('data-gv-copy')){
        const area=slot.querySelector('textarea');
        try{await navigator.clipboard.writeText(area.value);b.nextElementSibling.textContent='已复制'}
        catch{area.focus();area.select();b.nextElementSibling.textContent='已选中，可长按复制'}
        return;
      }else return;
      show(el,v,true);
      if(b.dataset.swapView)el.querySelector('.gvTitle').scrollIntoView({block:'nearest'});
    };
  }
  function visit(el,v,team,g){
    if(!v?.source)return;
    key=team;gold=g===5?5:4;aim=g===3?'free':'open';
    show(el,v,true);
    el.scrollIntoView({block:'start'});
  }
  return {valid,validPlans,show,visit,stage};
};
