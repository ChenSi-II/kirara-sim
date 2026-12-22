'use strict';
// A recommendation learned on the exact constrained action, with a
// simulation-only control that has the same 512-run selection budget.
window.kiraraDirect=function({known,fmt,pair,sign,esc}){
  const id='observed-purchases-1',steps={measure:'原档与训练购买',fit:'拟合直接收益',choose:'比较购买项',verify:'配对复测',done:'对照完成'};
  const methods={random:'随机选四项',average:'平滑均值',neural:'小网络',race:'每项先试四场',all:'全试'};
  const labels={relay:'跨队 64 支',final:'首轮 12 支'};
  const integer=Number.isSafeInteger,positive=n=>integer(n)&&n>0;
  function valid(v){
    if(v?.series!==id)return false;
    if(!v.source)return Number.isFinite(v.at)&&positive(v.total)&&integer(v.done)&&
      v.done>=0&&v.done<=v.total&&Object.hasOwn(steps,v.phase)&&
      (v.phase==='measure'?v.total>=212&&v.total<=224:v.total===(v.phase==='fit'?3:76))&&
      (v.phase!=='done'||v.done===76)&&Array.isArray(v.active)&&v.active.every(a=>known(a?.key)&&a.action===v.phase);
    const stats=(r,n,z)=>r?.count===z&&r.teams===n&&positive(r.offers)&&r.offers>=4*z&&
      Object.keys(methods).every(m=>{
        const s=r.results?.[m];
        return s&&[s.hits,s.avg,s.middle,s.diff,s.half,s.miss].every(integer)&&s.half>=0&&s.hits>=0&&s.hits<=z&&
          (m==='all'?s.trials===r.offers*128&&s.miss===0&&s.hits===z:s.trials===z*512);
      });
    const combined=(label,n)=>{
      const p=v.evaluation?.[label];
      return stats(p?.pooled,n,n*2)&&p.levels?.length===2&&p.levels.every(x=>stats(x,n,n))&&
        p.levels[0].offers+p.levels[1].offers===p.pooled.offers&&Object.keys(methods).every(m=>
          p.pooled.results[m].hits===p.levels[0].results[m].hits+p.levels[1].results[m].hits);
    };
    const z=v.ledger;
    return /^[a-f0-9]{64}$/.test(v.source)&&v.width===4&&v.probe===24&&v.test===1024&&v.screen===128&&
      integer(v.train)&&v.train>=136&&v.train<=148&&positive(v.teachers)&&combined('relay',64)&&combined('final',12)&&
      z?.training===(v.train*2+v.teachers)*24&&z.race===152*512&&z.telemetry===152*24&&
      z.screen===(v.evaluation.relay.pooled.offers+v.evaluation.final.pooled.offers)*128&&positive(z.verified)&&
      z.total===z.training+z.telemetry+z.race+z.screen+z.verified;
  }
  let group='relay',focus=0;
  function render(el,v){
    if(!el||!v)return;
    if(!v.source){
      const last=v.active[0],stale=Date.now()/1000-v.at>600;
      el.innerHTML=`<div class="gvActive"><div><b>直接加金模拟 · ${steps[v.phase]}</b>
        <small>${v.done} / ${v.total} ${v.phase==='fit'?'个网络':'队'}</small></div>
        <small>${last?(stale?'上次计算 ':'正在算 ')+esc(pair(last.key))+'。':''}同配装原手法，只多买一金。每次选试 512 场。</small>
        ${v.failed?'<small>有 '+v.failed+' 队等待核对。</small>':''}</div>`;
      return;
    }
    const open=el.querySelector('details')?.open;
    const sample=v.evaluation[group],row=[sample.pooled,...sample.levels][focus];
    const x=row.results;
    const diff=(m)=>m.diff>m.half?'小网络较高':m.diff< -m.half?'逐项试跑较高':'方向尚不明确';
    const cost=x.all.trials,save=(s)=>((1-(x.race.trials+s)/(cost+s))*100).toFixed(1)+'%';
    const both=row.count*(v.probe+v.test*2);
    el.innerHTML=`<details class="scAlt" data-gv="direct" ${open?'open':''}><summary>同样 512 场，预测四项还是每项先试四场？</summary>
      <p>原配装和手法不变。除全试外，每次加金都用 512 场选购买项。选择完成后，原档和获选项再各测 1,024 场。</p>
      <div class="gvChoices">${Object.entries(labels).map(([key,t])=>`<button data-gv-corpus="${key}" aria-pressed="${group===key}">${t}</button>`).join('')}</div>
      <small>${group==='relay'?'跨队复筛中所有 64 支的第 4 代起点':'首轮入围 12 支的第 64 代起点'}，均未参与本实验的购买训练。</small>
      <div class="gvSlices">${['两档合计','第 4 金','第 5 金'].map((t,i)=>`<button data-gv-window="${i}" aria-pressed="${focus===i}">${t}</button>`).join('')}</div>
      <div class="gvRecommend"><small>网络减去逐项试跑 · 平均每次加金</small>
        <div><strong>${sign(x.race.diff)} ± ${fmt(x.race.half)} DPS</strong><small>${diff(x.race)}</small></div>
        <small>与全试相比，选试少用 ${save(0)}，计入原档观察和双方复测后少用 ${save(both)}。未计首次训练成本。</small></div>
      <div class="gvMatch"><div><span>方案</span><span>命中 / ${row.count}</span><span>平均增量</span></div>
        ${Object.entries(methods).map(([m,t])=>`<div><b>${t}</b><span>${x[m].hits}</span><strong>${sign(x[m].avg)}</strong></div>`).join('')}</div>
      <small>命中指选出和全试一样的购买项。± 为按队伍配对的约 95% 半宽。两档合计先在同一队里取均值。</small>
      <p>小网络从 ${v.train} 支队的 ${fmt(v.teachers)} 次实际加金学习，输入包括技能、反应、伤害份额、溢暴和装备。网络、平滑均值和随机各提名 4 项，每项跑 128 场。</p>
      <p>逐项试跑先将全部选择各测 4 场，余下场次均分给前四项并重选。全试将每项各测 128 场。本实验训练与两组验证合计 ${fmt(v.ledger.total)} 场。</p>
      </details>`;
    el.onclick=e=>{
      const b=e.target.closest('button');
      if(!b)return;
      const corpus=b.dataset.gvCorpus;
      if(corpus)group=corpus;
      else if(b.dataset.gvWindow!==undefined)focus=Number(b.dataset.gvWindow);
      else return;
      render(el,v);
      el.querySelector(corpus?'[data-gv-corpus="'+group+'"]':'[data-gv-window="'+focus+'"]')?.focus({preventScroll:true});
    };
  }
  return {valid,render};
};
