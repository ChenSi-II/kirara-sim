'use strict';
// Same equipment on every trial arm. The roster below the comparison uses
// a separate search without importing any of the trial rotations.
window.kiraraMotion=function({known,fmt,esc,pair,sign}){
  const id='open-motion-selection-1',sizes=[24,8],counts=[405504,385536];
  const phases={learn:'生成训练样本',fit:'拟合手法网络',propose:'锁定候选',race:'同预算选定',
    verify:'同配装复测',first:'新队初选',next:'新队复选',done:'手法对照完成'};
  const limits={learn:512,fit:3,propose:144,race:144,verify:144,first:24,next:8,done:8};
  const methods={native:'本队生成',random:'随机借用',strong:'按来源分数',neural:'网络挑选'};
  const goals={four:'四金 DPS',step4:'第四金增量',step5:'第五金增量'};
  const integer=Number.isSafeInteger,positive=x=>integer(x)&&x>0;
  const ready=v=>!!v?.source||v?.phase==='done';
  function valid(v,rows){
    if(v?.series!==id||!Array.isArray(v.rows)||!v.rows.every(x=>[0,1].includes(x.stage))||
      !rows({...v,sizes}))return false;
    const n=sizes.map((s,j)=>v.rows.filter(x=>x.stage===j).length);
    if(v.source){
      const spent=v.ledger;
      if(!/^[a-f0-9]{64}$/.test(v.source)||v.nominal!==2189568||v.training!==512||v.verification!==512||
           v.quota!==12||v.sizes?.length!==2||v.samples?.length!==2||
           !sizes.every((s,j)=>n[j]===s&&v.sizes[j]===s&&v.samples[j]===counts[j])||
           !v.rows.every(x=>/^[01]-0$/.test(x.bucket))||
           spent?.training!==147456||spent.expanded!==791040||!positive(spent.rank)||!positive(spent.test)||
           spent.training+spent.expanded+spent.rank+spent.test!==spent.total||spent.total>v.nominal)return false;
      return ['random','new'].every((group,j)=>{
        const info=v.evaluation?.[group];
        if(info?.n!==[80,64][j])return false;
        return Object.keys(methods).every(m=>Object.keys(goals).every(g=>{
          const r=info.referral?.[g]?.[m];
          return r&&known(r.key)&&integer(r.middle)&&integer(r.avg)&&(j||integer(r.hits)&&r.hits>=0&&r.hits<=12);
        })&&[3,4,5].every(g=>{
          const p=info.performance?.[g],d=p?.vs?.[m];
          return positive(p?.avg?.[m])&&positive(p?.middle?.[m])&&(m==='neural'||
            integer(d?.diff)&&integer(d.half)&&d.half>=0&&integer(d.wins)&&integer(d.losses)&&d.wins>=0&&d.losses>=0&&
            d.wins+d.losses<=info.n&&Math.abs(p.avg.neural-p.avg[m]-d.diff)<=1);
        }));
      });
    }
    return Object.hasOwn(phases,v.phase)&&Number.isFinite(v.at)&&integer(v.done)&&v.done>=0&&
      v.total===limits[v.phase]&&v.done<=v.total&&Array.isArray(v.active)&&v.active.every(a=>known(a.key)&&
       (Object.hasOwn(phases,a.action)||['evolve','lock','test'].includes(a.action))&&integer(a.gen)&&a.gen>=0&&a.gen<=16)&&
       (v.phase==='first'?n[0]===v.done&&!n[1]:v.phase==='next'||v.phase==='done'?
         n[0]===24&&n[1]===v.done&&(v.phase!=='done'||n[1]===8):v.rows.length===0);
  }
  const count=v=>v.source?[8,8,'队']:[v.done,v.total,v.phase==='fit'?'个网络':'队'];
  function label(v){
    return v.source?phases.done:phases[v.phase];
  }
  function tab(v,index){
    if(!v)return '';
    const [n,s]=count(v);
    return `<button data-gv-wave="2" aria-pressed="${index===2}">手法选队<small>${ready(v)?'新增 24 队':label(v)+' '+n+' / '+s}</small></button>`;
  }
  function activity(v){
    if(!v||ready(v))return '';
    const [n,s,unit]=count(v);
    const stale=Date.now()/1000-v.at>600;
    return `<div class="gvActive"><div><b>${stale?'上次进度 · ':''}${label(v)}</b><small>${n} / ${s} ${unit}</small></div>
       ${v.active.map(a=>`<div><span>${esc(pair(a.key))}</span><b>${a.gen?a.gen+' / '+(v.phase==='next'?16:4)+' 代':'三至五金'}</b></div>`).join('')}
       ${v.failed?'<small>有 '+v.failed+' 支队伍待复查</small>':''}</div>`;
  }
  function overview(v){
    return `<details class="scAlt" data-gv="motionHow" ${v.rows.length?'':'open'}>
      <summary>同一套配装，谁能挑出更强的手法？</summary>
      <p>从首轮 112 队提取三档各自的动作。用另外 512 队学习哪些起手适合借用。只换动作，四人配装和命座逐项相同。</p>
      <p>随机留出的 80 队与前两批都没入围的 64 队分开比较。本队生成、随机借用、按来源分数借用、小网络挑选各试 26 套，其中 2 套共用起手。先锁定再复测 512 场。</p>
      <p>只在新增 64 队里提名，按四金与两档增量补齐 24 支。再独立搜到第 4 代，8 队继续到第 16 代。列表分数来自独立寻优，不沿用借来的手法。</p>
      </details>`;
  }
  function metrics(v){
    if(!v?.source)return '';
    const parts=[v.evaluation.random,v.evaluation.new];
    const table=(g,p)=>`<div class="gvMatch"><div><span>${g} 金 · 均值</span><span>随机 80 队</span><span>新增 64 队</span></div>
        ${Object.entries(methods).map(([m,label])=>`<div><b>${label}</b>${p.map(x=>`<span>${fmt(x.avg[m])}</span>`).join('')}</div>`).join('')}</div>
      <div class="gvMatch gvMotionDiff"><div><span>网络减去</span><span>平均差</span><span>平均差</span></div>
        ${Object.entries(methods).slice(0,-1).map(([m,label])=>`<div><b>${label}</b>${p.map(x=>{
          const d=x.vs[m];
          return `<span>${sign(d.diff)}<small>± ${fmt(d.half)} · 胜 ${d.wins}</small></span>`;
        }).join('')}</div>`).join('')}</div>`;
    return `<details class="scAlt" data-gv="motionDps"><summary>同配装实测 · 四种手法来源的差距</summary>
      <p>两组候选基础不同。每列内是同队、同配装、同种子对照。正值表示小网络挑选的手法平均更高。</p>
      ${[4,3,5].map(g=>table(g,parts.map(x=>x.performance[g]))).join('')}
      <small>± 为按队伍配对的约 95% 半宽。每队每种方法三档各计 2,172 场。共用脚本去重，含训练与独立深搜实际合计 ${fmt(v.ledger.total)} 场。</small></details>
      <details class="scAlt" data-gv="motionRecall"><summary>换个起手，能多找回几支队伍？</summary>
      <p>左列为在 80 队中推荐 12 支，实测进入第 4 代前 12 的数量。右列为在 64 支新队里各推两支，经独立搜到第 4 代后的平均分。</p>
      ${Object.entries(goals).map(([g,t])=>`<div class="gvMatch"><div><span>${t}</span><span>命中 / 12</span><span>新队均值</span></div>
       ${Object.entries(methods).map(([m,label])=>`<div><b>${label}</b><span>${parts[0].referral[g][m].hits}</span>
        <strong>${(g==='four'?fmt:sign)(parts[1].referral[g][m].avg)}</strong></div>`).join('')}</div>`).join('')}
       <small>只有随机组逐队复测。增量允许更换投入。新队均值每格只有两队，不能据此推断全池命中率。</small></details>`;
  }
  return {valid,ready,count,label,tab,activity,overview,metrics};
};
