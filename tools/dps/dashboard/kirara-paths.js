'use strict';
// Two successive payments from the same three-gold anchor.
window.kiraraPaths=function({known,fmt,sign,esc,pair}){
  const names={front:'四金优先',balanced:'两档兼顾',end:'五金优先',open:'独立重配'};
  const steps={screen:'枚举',refine:'调整',deep:'加深',lock:'选定',verify:'复测'};
  const integer=Number.isSafeInteger;
  const positive=v=>integer(v)&&v>0;
  const paired=x=>Array.isArray(x)&&x.length===2&&x.every(t=>integer(t.value)&&integer(t.half)&&t.half>=0);
  function valid(v){
    if(v?.series!=='nonrefundable-path-1'||v.total!==12||!Array.isArray(v.rows)||v.rows.length>12||
       new Set(v.rows.map(t=>t.key)).size!==v.rows.length)return false;
    if(!v.rows.every(t=>known(t.key)&&positive(t.selection)&&positive(t.verified)&&
       positive(t.tuned)&&t.routes>=t.bills&&t.bills>=t.tuned&&
       Object.keys(names).every(m=>{
         const a=t.methods?.[m];
         return a?.dps?.length===3&&a.dps.every(positive)&&a.dps[0]===t.methods.front?.dps[0]&&
           paired(a.steps)&&paired(a.vs)&&(!v.source||a.names?.length===2);
       })))return false;
    if(!v.source)return Number.isFinite(v.at)&&Array.isArray(v.active)&&v.active.every(t=>known(t.key)&&
       Object.hasOwn(steps,t.phase)&&positive(t.i)&&t.i<=t.n);
    return /^[a-f0-9]{64}$/.test(v.source)&&v.test===2048&&v.rows.length===12&&
       v.rows.every((t,i)=>t.bucket===i)&&['routes','bills','tuned','selection','verified'].every(
         k=>v[k]===v.rows.reduce((sum,t)=>sum+t[k],0));
  }
  function validatePiece(x,row,validPlans){
    if(x?.key!==row.key||!x.plans?.length||x.plans.length*2048!==row.verified||
       !validPlans(x,x.plans)||!x.plans.every(p=>p.n===2048))return false;
    return Object.keys(names).every(method=>{
      const c=x.choices?.[method],open=method==='open';
      if(c?.positions?.length!==3||c.axes?.length!==(open?0:2)||
        c.positions[0]!==x.choices.open.positions[0])return false;
      const policy=c.positions.map(j=>x.plans[j]);
      if(!policy.every((p,i)=>p&&p.dps===row.methods[method].dps[i]&&p.slot.reduce((a,b)=>a+b,0)===3+i))return false;
      return c.axes.every((axis,j)=>{
        const left=policy[j],right=policy[j+1];
        if(!integer(axis)||axis<0||axis>7||!left.slot.every((v,k)=>v+Number(k===axis)===right.slot[k]))return false;
        return left.gear.every(([cons,weapon,rank],i)=>{
          const [now,item,ref]=right.gear[i];
          if(now!==cons+Number(axis===2*i))return false;
          if(left.slot[2*i+1])return item===weapon&&ref===rank+Number(axis===2*i+1);
          return axis!==2*i+1||ref===1;
        });
      });
    });
  }
  function overview(v){
    if(!v)return '';
    const rows=v.rows,net=rows.map(t=>t.methods.end.vs[1].value);
    const n=net.filter(x=>x>0).length;
    return `<details class="scAlt" data-gv="paths"><summary>从三金连续买到五金 · ${rows.length} / 12 队</summary>
      ${v.active?.length?`<div class="gvActive">${v.active.map(t=>`<div><span>${esc(pair(t.key))}</span>
         <b>${steps[t.phase]} ${t.i} / ${t.n}</b></div>`).join('')}</div>`:''}
      <p>固定原有付费角色与武器，每次只加一金。四金优先先选当档增量最大的方案，两档兼顾看两档 DPS 之和，五金优先看最后一档。</p>
      ${v.source?`<small>共 ${fmt(v.routes)} 条购买顺序，合并为 ${fmt(v.bills)} 种五金组合。各方案复测 2,048 场。</small>`:''}
      ${rows.length?`<p>以五金为目标后，${n} 队的五金复测均值高于四金优先。下表为五金优先相对四金优先的变化。</p>
       <div class="gvRounds gvPathIntro"><div><b>队友</b><span>四金差</span><span>五金差</span></div>
       ${[...rows].sort((a,b)=>b.methods.end.vs[1].value-a.methods.end.vs[1].value).map(t=>
          `<button data-gv-key="${esc(t.key)}" data-gv-j="2" data-gv-chain><b>${esc(pair(t.key))}</b>
            ${t.methods.end.vs.map(z=>`<span class="${z.value<0?'gvNeg':'gvPos'}">${sign(z.value)}</span>`).join('')}</button>`).join('')}</div>`:''}
      <small>两种优先顺序可能选中同一路线。调整手法、圣遗物和免费装备后实测，小幅差别可能来自抽样。</small></details>`;
  }
  function chart(row,m,g,ready){
    const x=row.methods[m];
    return `<div class="gvRounds gvPathMatrix"><div><b>路线</b><span>4 金 DPS</span><span>5 金 DPS</span></div>
      ${Object.entries(names).map(([k,title])=>`<button data-gv-goal="${k}" aria-pressed="${k===m}"><b>${title}</b>
         <span>${fmt(row.methods[k].dps[1])}</span><span>${fmt(row.methods[k].dps[2])}</span></button>`).join('')}</div>
      <small>三金起点 ${fmt(x.dps[0])} DPS。点表格换路线，点下方金数看配装。</small>
      <div class="gvChart">${x.dps.map((d,i)=>`<button data-gv-tier="${i+3}" aria-pressed="${g===i+3}">
         <span>${i+3} 金</span><b>${fmt(d)}</b><small>${i?sign(x.steps[i-1].value):'同一起点'}</small></button>`).join('')}</div>
      ${ready?`<div class="gvRecommend"><small>${names[m]}${m==='open'?' · 可能需要更换此前投入':' · 保留已付费项'}</small>
        ${x.names.map((n,i)=>`<div><b>第 ${i+4} 金　${esc(n)}</b><span>${sign(x.steps[i].value)}</span></div>`).join('')}</div>`:''}
      ${g>3?`<p>比上一档 ${sign(x.steps[g-4].value)} ± ${fmt(x.steps[g-4].half)} DPS。${m!=='front'?'与四金优先的同档差 '+sign(x.vs[g-4].value)+' ± '+fmt(x.vs[g-4].half)+' DPS。':''}</p>`:''}
      <small>本队有 ${fmt(row.routes)} 条顺序，${fmt(row.bills)} 种五金组合，${row.tuned} 种进入调整。各方案用同一批新种子复测 2,048 场，± 为配对差约 95% 半宽。数值与其他批次存在抽样差异。</small>`;
  }
  return {valid,validatePiece,overview,chart};
};
