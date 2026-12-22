'use strict';
// Predictions are immutable. All scores and hit counts are calculated
// against the independently measured first checkpoint in the live feed.
window.kiraraNominations=function({known,pair,fmt,sign,esc}){
  const goals=[['四金 DPS','raw','learn'],['第四金增量','raw4','learn4'],['第五金增量','raw5','learn5']];
  const keys=[...goals.flatMap(x=>x.slice(1)),'explore'];
  function valid(v){
    const unique=(a,n)=>Array.isArray(a)&&a.length===n&&a.every(known)&&new Set(a).size===n;
    if(v?.series!=='open-nominations-1'||v.quota!==12||!/^[a-f0-9]{64}$/.test(v.model)||
       !unique(v.held,80)||!v.audit||!v.full)return false;
    const all=new Set(v.held);
    for(const key of keys){
      if(!unique(v.full[key],12))return false;
      for(const t of v.full[key])all.add(t);
    }
    return all.size===116&&
      [...keys,'prior'].every(key=>unique(v.audit[key],12)&&v.audit[key].every(t=>v.held.includes(t)));
  }
  const value=(t,j)=>j?t.steps[j-1].value:t.dps[1];
  const middle=nums=>{const s=nums.slice().sort((a,b)=>a-b);return Math.round((s[5]+s[6])/2)};
  function compare(v,rows){
    if(!valid(v))return null;
    const current=new Map(rows.filter(t=>t.stage===0&&t.steps?.length===2).map(t=>[t.key,t]));
    if(!v.held.every(k=>current.has(k)))return null;
    const complete=keys.every(k=>v.full[k].every(name=>current.has(name)));
    const groups=goals.map(([goal,a,b],j)=>{
      const score=k=>value(current.get(k),j);
      const top=v.held.slice().sort((x,y)=>score(y)-score(x)||(x<y?-1:x>y?1:0)).slice(0,12);
      const classify=k=>[v.audit[a].includes(k),v.audit[b].includes(k)];
      const stats=[a,b].map(m=>({hits:top.filter(k=>v.audit[m].includes(k)).length,
        avg:Math.round(v.audit[m].reduce((s,k)=>s+score(k),0)/12),
        full:complete?middle(v.full[m].map(score)):null}));
      const detail=top.map(k=>({k,value:score(k),picked:classify(k)}));
      const n=detail.filter(x=>x.picked[1]&&!x.picked[0]).length;
      const lost=detail.filter(x=>x.picked[0]&&!x.picked[1]).length;
      const overlap=v.audit[a].filter(k=>v.audit[b].includes(k)).length;
      const prior=!j?top.filter(k=>v.audit.prior.includes(k)).length:null;
      return {goal,stats,detail,n,lost,overlap,prior};
    });
    return {groups,complete};
  }
  function panel(v,rows){
    const result=compare(v,rows);
    if(!result)return '';
    const {groups,complete}=result;
    const text=flags=>flags[1]?(flags[0]?'都选中':'仅网络'):(flags[0]?'仅初筛':'都漏掉');
    return `<details class="scAlt" data-gv="metrics"><summary>80 队留出 · 小网络找回了哪些队伍？</summary>
      <p>只用 112 支训练队学习，之后锁定提名。各方法在随机 80 队中选 12 支，再将 80 支全部搜到第 4 代，每种首选用 256 场新种子复测。</p>
      <div class="gvMatch"><div><span>前 12 命中数</span><span>初筛</span><span>小网络</span></div>
      ${groups.map(g=>`<div><b>${g.goal}</b><span>${g.stats[0].hits}</span><strong>${g.stats[1].hits}</strong></div>`).join('')}</div>
      <small>单看角色标签命中四金前 12 的 ${groups[0].prior} 支。下方可核对两种方法各自多找了谁、漏了谁。</small>
      ${groups.map((g,j)=>`<details class="scAlt" data-gv-goal-audit="${j}">
       <summary>${g.goal} · 实测前 12</summary>
       <p>两份提名有 ${g.overlap} 队重合。实测前 12 里，网络单独命中 ${g.n} 支，初筛单独命中 ${g.lost} 支。</p>
       <small>各自推荐的 12 队平均${j?'增量':' DPS'}为初筛 ${(j?sign:fmt)(g.stats[0].avg)}，小网络 ${(j?sign:fmt)(g.stats[1].avg)}。</small>
       <div class="gvCompare">${g.detail.map(x=>`<button data-gv-key="${esc(x.k)}" data-gv-j="0" data-gv-at="${j===2?5:4}" data-gv-sort="${j?'step':'dps'}">
         <b>${esc(pair(x.k))}</b><span>${text(x.picked)}</span><strong>${(j?sign:fmt)(x.value)} ›</strong></button>`).join('')}</div>
       <small>按复测均值排。点队伍查看第 4 代配装。两项增量均允许重新分配投入。</small></details>`).join('')}
      ${complete?`<p>再从全部 3,291 支非训练队里各提名 12 支。以下是第 4 代复测中位数，单位为 DPS。</p>
       <div class="gvMatch"><div><span>全池提名</span><span>初筛</span><span>小网络</span></div>
        ${groups.map((g,j)=>`<div><b>${g.goal}</b><span>${(j?sign:fmt)(g.stats[0].full)}</span><strong>${(j?sign:fmt)(g.stats[1].full)}</strong></div>`).join('')}</div>
       <small>各名单允许重合。只有随机组做了全组复测，全池命中数未知。</small>`:
       '<small>等待 3,291 支非训练队中的提名队全部完成复测。</small>'}
    </details>`;
  }
  return {valid,compare,panel};
};
