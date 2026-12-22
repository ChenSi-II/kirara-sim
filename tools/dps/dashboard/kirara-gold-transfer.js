'use strict';
// A separate cohort. Both nomination methods spend the same number of
// simulations. Neither can seed the subsequent cold recipient search.
window.kiraraGoldTransfer=function({known,fmt,esc,pair,sign}){
  const series='open-neighbors-1',sizes=[64,12,4],stages=[4,16,64],trials=[16896,48192,197760];
  const methods={pilot:'原始初筛',learned:'小网络',native:'队内重试',transfer:'跨队借用'};
  const goals={four:'四金 DPS',step4:'第四金增量',step5:'第五金增量'};
  const phases={duel:'对照',evolve:'搜索',lock:'选定',test:'复测'};
  const ready=v=>v?.source||v?.finished;
  function valid(v,rows){
    if(v?.series!==series||v.total!==3291||v.sizes?.length!==3||!v.sizes.every((x,i)=>x===sizes[i])||
       !rows(v))return false;
    if(v.source){
      if(!/^[0-9a-f]{64}$/.test(v.source)||v.rows.length!==80||v.quota!==12||v.held!==80||
        !v.samples?.every((x,i)=>x===trials[i]*sizes[i])||v.samples.length!==3||
        v.screened!==v.total*432||!v.rows.every(x=>/^[012]-\d+$/.test(x.bucket)))return false;
      return ['audit','full'].every(part=>Object.keys(goals).every(g=>Object.keys(methods).every(m=>{
        const t=v.evaluation?.[part]?.[g]?.[m];
        return t&&known(t.key)&&Number.isSafeInteger(t.middle)&&Number.isSafeInteger(t.avg)&&
          (part==='full'?t.n===(g==='four'?8:4):
            t.n===12&&Number.isInteger(t.hits)&&t.hits>=0&&t.hits<=12);
      })));
    }
    return Number.isFinite(v.at)&&Number.isInteger(v.stage)&&v.stage>=-1&&v.stage<=2&&
      Number.isInteger(v.done)&&v.done>=0&&v.done<=v.total&&(v.stage===-1?v.rows.length===0:v.done===v.total)&&
      v.planned===3872400&&Number.isInteger(v.completed)&&v.completed>=0&&v.completed<=v.planned&&
      Array.isArray(v.active)&&v.active.every(a=>known(a.key)&&Object.hasOwn(phases,a.action))&&
      (!v.finished||v.completed===v.planned&&v.rows.length===80&&v.stage===2);
  }
  function count(v){
    const j=v.source?2:v.stage;
    return j<0?[v.done,v.total,'队']:[v.rows.filter(t=>t.stage===j).length,v.sizes[j],'队'];
  }
  function switcher(v,main,wave,extra=''){
    const [n,max]=count(v);
    const label=ready(v)?'新增 64 队':v.stage<0?'初筛':stages[v.stage]+' 代';
    const first=main?.sizes[0]||112;
    return `<div class="gvChoices gvCohorts ${extra?'gvThree':''}">
      <button data-gv-wave="0" aria-pressed="${!wave}">首轮搜索<small>${first} 队 · 3 至 5 金</small></button>
      <button data-gv-wave="1" aria-pressed="${wave===1}">跨队复筛<small>${label}${ready(v)?' · 已完成':' · '+fmt(n)+' / '+fmt(max)}</small></button>
      ${extra}
    </div>`;
  }
  function activity(v){
    if(!v||ready(v))return '';
    const stale=Date.now()/1000-v.at>420;
    return `<div class="gvActive"><div><b>${stale?'上次进度':v.stage<0?'队内与跨队对照':'新队独立寻优'}</b><small>${fmt(v.completed)} / ${fmt(v.planned)} 场</small></div>
     ${v.active.map(a=>`<div><span>${esc(pair(a.key))}</span><b>${phases[a.action]}${v.stage<0?' · 三档同价':' '+a.gen+'/'+stages[v.stage]+' 代'}</b></div>`).join('')}
     ${v.failed?'<small>有 '+v.failed+' 队待重新核对</small>':''}</div>`;
  }
  function overview(v){
    if(!v)return '';
    const waiting=!v.rows.length;
    return `<details class="scAlt" data-gv="transferHow" ${waiting?'open':''}><summary>跨队复筛怎样找之前漏掉的队伍？</summary>
      <p>从首轮 112 支训练队里自动寻找打法相近、有共同队友、伤害高或进步大的参考队。在其余 3,291 队中，对照两种起手。</p>
      <p>每队三档各试 12 对方案。双方在四个人身上的命座、武器花费逐项相同。一边本队重组，另一边借用参考队的动作和共用角色的装备，重新匹配上场顺序与费用。每边各跑 216 场。</p>
      <p>原始初筛、小网络、队内重试、跨队借用各自推荐队伍，排除首轮已入选的组合。去重后补足 64 支。实际深搜都从原始初筛开始，候选数和复测次数与首轮相同。</p>
      <small>64 队跑到第 4 代，12 队到第 16 代，4 队到第 64 代。此处的增量允许重新分配命座与武器。</small></details>`;
  }
  function metrics(v){
    if(!v?.source)return '';
    const names=Object.keys(methods);
    const table=g=>`<div class="gvMatch"><div><span>${goals[g]}</span><span>命中 / 12</span><span>新队中位</span></div>
     ${names.map(m=>{
       const a=v.evaluation.audit[g][m],b=v.evaluation.full[g][m];
       return `<div><b>${methods[m]}</b><span>${a.hits}</span><strong>${g==='four'?fmt(b.middle):sign(b.middle)}</strong></div>`;
     }).join('')}</div>`;
    return `<details class="scAlt" data-gv="transferMetrics"><summary>借来的起手更会选队吗？</summary>
      <p>命中数对照首轮 80 支完整留出队，各方法都提名 12 支，统计找回真实前 12 的数量。</p>
      <p>右列看剩余 ${fmt(v.available)} 队的提名表现。每种方法提名四金 8 支、两档增量各 4 支。统一做 4 代搜索，列出 256 场独立复测的中位数。</p>
      ${Object.keys(goals).map(table).join('')}
      <small>只有留出组全部跑过 4 代。初筛两法复用首轮资料。队内重试和跨队借用额外花费相同，各 ${fmt(v.screened/2)} 场。入选名单有重合。</small></details>`;
  }
  return {valid,ready,count,switcher,activity,overview,metrics};
};
