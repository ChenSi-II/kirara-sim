'use strict';
// Team selection, independent tier choices and fixed-purchase comparisons.
window.kiraraValueCards=function({root,data,fmt,sign,esc,card,teamName,pair,query}){
  const cache=new Map();
  const labels={'atk%':'攻击%','hp%':'生命%','def%':'防御%',hp:'生命',atk:'攻击',def:'防御',
    cr:'暴击',cd:'暴伤',em:'精通',er:'充能',heal:'治疗','pyro%':'火伤','hydro%':'水伤',
    'cryo%':'冰伤','geo%':'岩伤','anemo%':'风伤','electro%':'雷伤','dendro%':'草伤','phys%':'物伤'};
  const roles={raw:'初筛四金',learn:'预测四金',raw4:'初筛第四金',learn4:'预测第四金',raw5:'初筛第五金',learn5:'预测第五金',explore:'网络分歧'};
  const stat=k=>labels[k]||k;
  const tag=(d,wide=false)=>`<strong class="${d.value<0?'gvNeg':'gvPos'}">${sign(d.value)}</strong>${wide?' ± '+fmt(d.half):''}`;
  const percent=(v,base)=>(v>0?'+':'')+(v*100/base).toFixed(1)+'%';
  const sum=p=>p.slot.reduce((a,b)=>a+b,0);
  const possible=p=>p?.slot?.length===8&&p.gear?.length===4&&p.art?.length===4&&p.code?.length>20&&
    Number.isSafeInteger(p.dps)&&p.dps>0;
  function lines(group,p){
    return p.code.map(i=>group.lines[i]).join('\n');
  }
  function allScripts(d,plans){
    return plans.every(p=>possible(p)&&p.code.every(i=>typeof d.lines[i]==='string')&&
      lines(d,p).includes('duration=120')&&lines(d,p).includes('interval=360,361'));
  }
  function validTeam(d,t){
    const n=[256,512,2048][t.stage];
    return d?.levels?.length===3&&d.levels.every((a,i)=>a[0]?.dps===t.dps[i]&&
      a.length===(t.stage===2?3:1)&&allScripts(d,a)&&a.every(p=>p.n===n&&sum(p)===i+3));
  }
  function validEdge(d,t){
    return d?.key===t.key&&d.edges?.length===2&&allScripts(d,d.plans)&&
      d.plans.every(p=>p.n===2048)&&d.edges.every((e,j)=>{
        const m=t.edges[j];
        const {plans:p}=d;
        return e.g===4+j&&p[e.base]?.dps===m.base&&p[e.open]?.dps===m.open&&sum(p[e.base])===e.g-1&&
          sum(p[e.open])===e.g&&e.options?.length===m.offers&&p[e.options[e.pick]?.flex]?.dps===m.flex&&
          p[e.options[e.frozen]?.fixed]?.dps===m.fixed&&e.options.every(o=>{
            const q=p[o.fixed],x=p[o.flex],base=p[e.base];
            return q&&x&&q.slot.every((v,i)=>v-base.slot[i]===Number(i===o.axis)&&v===x.slot[i])&&
              q.gear.every((m,i)=>m[0]===x.gear[i][0]&&(!q.slot[2*i+1]||m[1]===x.gear[i][1]&&m[2]===x.gear[i][2]))&&
              JSON.stringify(q.art)===JSON.stringify(base.art)&&lines(d,q).split('\nactive ')[1]===lines(d,base).split('\nactive ')[1];
          });
      });
  }
  async function fetchPart(name,doc,t,edge,pathApi){
    const path='/assets/kirara-'+name+'-'+t.bucket+'-data.js?v='+doc.source.slice(0,12);
    if(!cache.has(path))cache.set(path,(async()=>{
      const res=await fetch(path);
      if(!res.ok)throw Error('read');
      const [x]=await res.json();
      if(x?.series!==doc.series||x.source!==doc.source)throw Error('version');
      return x;
    })());
    try{
      const x=await cache.get(path),entry=edge?x:x.rows[t.key];
      if(!(pathApi?pathApi.validatePiece(entry,t,allScripts):edge?validEdge(entry,t):validTeam(entry,t)))throw Error('validation');
      return entry;
    }catch(e){cache.delete(path);throw e}
  }
  function spent(t,p){
    const names=['yanfei',...t.key.split('+')].map(k=>data[k].name);
    return p.slot.flatMap((v,i)=>{
      const [c,w,r]=p.gear[i>>1];
      return v?names[i>>1]+(i%2?'·'+w+'精'+r:c+'命'):[];
    }).join(' / ');
  }
  function equipment(t,d,p){
    const list=['yanfei',...t.key.split('+')].map(k=>data[k].name);
    return `<div class="gvGear">
      <b>${esc(spent(t,p))}</b>
      ${card(t,p)}
      <details class="scAlt"><summary>沙杯冠与有效副词条</summary>
      <div class="prArtifacts">${p.art.map(([m,a],i)=>`<div><b>${esc(list[i])} · ${esc(p.gear[i][3])}</b>
        <small>${esc(m.map(stat).join(' / '))}</small>
        <span>${esc(Object.entries(a).map(([k,v])=>stat(k)+' '+v).join(' · '))}</span>
        <small>共 ${Object.values(a).reduce((s,v)=>s+v,0)} 条 · 双暴 ${(a.cr||0)+(a.cd||0)} 条 · 暴击溢出 ${p.excess[i]} 个百分点</small></div>`).join('')}</div></details>
      <details class="scAlt"><summary>120 秒手法与可复制脚本</summary>
        <small>${esc(p.action)}。A 为普攻，Z 为重击，E 为战技，Q 为元素爆发。</small>
        <textarea class="gvScript" aria-label="120 秒仿真脚本" readonly spellcheck="false">${esc(lines(d,p))}</textarea>
        <div class="prActions"><button data-gv-copy>复制脚本</button><span role="status"></span></div>
      </details></div>`;
  }
  function chart(t,g){
    const max=Math.max(...t.dps);
    return `<div class="gvChart" aria-label="三档独立寻优结果">${t.dps.map((score,i)=>{
      const change=t.steps?.[i-1]?.value??score-t.dps[i-1];
      return `<button data-gv-tier="${i+3}" aria-pressed="${g===i+3}"><span>${i+3} 金</span>
        <b>${fmt(score)}</b><i style="--score:${100*score/max}%"></i>
        <small>${i?sign(change):'起始 DPS'}</small></button>`;
    }).join('')}</div>`;
  }
  function provisional(t,g){
    const p=t.byTier?.[g-3];
    if(!p)return `<p>${g} 金锁定首选 <b>${fmt(t.dps[g-3])} DPS</b>。配装与手法将在核验后开放。</p>`;
    const names=['yanfei',...t.key.split('+')].map(k=>data[k].name);
    return `<div class="gvGear"><b>${esc(spent(t,p))}</b>
      ${g>3?'<p>比 '+(g-1)+' 金独立首选 '+tag(t.steps[g-4],true)+' DPS</p>':''}
      <div class="scPlan"><div class="scUnits">${p.gear.map(([c,w,r],i)=>`<div>
        <b>${esc(names[i])} ${c}命</b><span>${esc(w)} 精${r}</span>
        <small>伤害占 ${p.share[i]}% · Q ${p.burst[i]} 次</small></div>`).join('')}</div></div>
      <small>此档已单独复测。圣遗物与手法在完整核验后开放。± 表示配对差约 95% 半宽。</small></div>`;
  }
  function compactEdge(edge){
    return `<div class="gvMatch"><div><span>第 ${edge.g} 金</span><span>DPS</span><span>增量</span></div>
    ${[['直接购买',edge.fixed],['买后调整',edge.flex],['独立重配',edge.open]].map(([k,v])=>
      `<div><b>${k}</b><span>${fmt(v)}</span><strong>${sign(v-edge.base)}</strong></div>`).join('')}</div>
    <small>同批原档 ${fmt(edge.base)} DPS · ${edge.offers} 种购买项，逐项结果核对中。</small>`;
  }
  function compare(t,d,g,ix,focus){
    const e=d.edges[g-4],base=d.plans[e.base],plans=d.plans;
    const item=e.options[ix],original=e.options[e.frozen],best=e.options[e.pick];
    const before=plans[item.fixed],after=plans[item.flex];
    const delta=focus==='fixed'?item.direct:focus==='flex'?item.adjusted:focus==='open'?e.independent:null;
    const looking=focus==='base'?base:focus==='open'?plans[e.open]:focus==='fixed'?before:after;
    const row=(code,title,p,diff)=>`<button data-gv-focus="${code}" aria-pressed="${focus===code}">
      <span>${title}</span><b>${fmt(p.dps)}</b><span>${diff?tag(diff):'基准'}</span></button>`;
    return `<div class="gvPurchase">
      <div class="gvRecommend">
        <small>第 ${g} 金 · 买后可调整时的首选</small>
        <div><b>${esc(best.title)}</b><strong>${tag(best.adjusted)} DPS</strong></div>
        <small>沿用原手法时首选 ${esc(original.title)}，增量 ${sign(original.direct.value)} DPS。</small>
      </div>
      <label for="gvPurchaseSelect">比较 ${e.options.length} 种购买项</label>
      <select id="gvPurchaseSelect">${e.options.map((o,i)=>({o,i})).sort((a,b)=>b.o.adjusted.value-a.o.adjusted.value)
          .map(({o,i})=>`<option value="${i}" ${i===ix?'selected':''}>${i===e.pick?'调整首选 · ':i===e.frozen?'直接首选 · ':''}${esc(o.title)} · ${sign(o.adjusted.value)}</option>`).join('')}</select>
      <div class="gvChoices"><button data-gv-route="${e.frozen}" data-gv-kind="fixed">看直接首选</button>
       <button data-gv-route="${e.pick}" data-gv-kind="flex">看调整首选</button></div>
      <div class="gvCompare">
        ${row('base',(g-1)+' 金原档',base,null)}
        ${row('fixed','直接加金',before,item.direct)}
        ${row('flex','买后调整',after,item.adjusted)}
        ${row('open','独立重配',plans[e.open],e.independent)}
      </div>
      <p>这次购买　<b>${esc(item.title)}</b><br>
        ${delta?`当前方案比原档 ${tag(delta,true)} DPS（${percent(delta.value,base.dps)}）${Math.abs(delta.value)<=delta.half?'，方向未定':''}。`:'原档是下一级独立寻优后锁定的首选。'}
        ${item.fixed===item.flex?'调整后仍保留原手法。':`同一购买项再调整 ${tag(item.tune,true)} DPS。`}</p>
      <small>购买项按允许调整后的复测增量排列，首选在复测前锁定。${item.refined?'本项入选额外 4 轮搜索。':'本项完成基础调整。'}
        “独立重配”可能需要更换已付费项目。各档从自己的原档出发，不保证两次首选能连续购买。</small>
      ${equipment(t,d,looking)}
      <small>新一批配对验证共用同队种子，与上方三档独立榜有少量抽样差异。± 为配对差约 95% 半宽，未校正多重比较。</small></div>`;
  }
  function independent(t,d,g,pick){
    const a=d.levels[g-3],p=a[pick];
    return `${a.length>1?`<div class="gvAlts">${a.map((plan,i)=>`<button data-gv-alt="${i}" aria-pressed="${pick===i}">
       ${i?'备选 '+i:'锁定首选'}<small>${fmt(plan.dps)}</small></button>`).join('')}</div>`:''}
      ${pick?`<p>与同档首选配对差 ${tag(p.diff,true)} DPS</p>`:g>3?
        `<p>比 ${g-1} 金独立首选 ${tag(t.steps[g-4],true)} DPS（${percent(t.steps[g-4].value,t.dps[g-4])}）。</p>`:''}
      <small>每档都可以重新分配命座和武器。± 为配对差约 95% 半宽。</small>
      ${equipment(t,d,p)}`;
  }
  function show(el,t,source,extra,buy,gold,mode,paths,onward,linked){
    const routeId=Number(query?.get('route')||0)-1;
    const transfer=source.series==='open-neighbors-1',motion=source.series==='open-motion-selection-1';
    const direct=linked&&query?.get('pick')===t.key&&query?.get('scout')==='value';
    const prices=t.stage===2&&extra;
    const route=paths?.rows.find(row=>row.key===t.key);
    let journey=!!(route&&(mode==='path'||direct&&query.has('path')));
    let goal=direct&&['front','balanced','end','open'].includes(query.get('path'))?query.get('path'):'balanced';
    let g=gold,pick=0,focus=mode==='direct'?'fixed':'flex',purchase=!!(prices&&g>3&&
        (['direct','flex'].includes(mode)||direct&&query?.get('more')==='yes'));
    let ix=direct&&routeId>=0?routeId:null;
    if(direct&&['open','fixed','base','flex'].includes(query.get('focus')))focus=query.get('focus');
    if(direct&&t.stage===2&&['1','2'].includes(query.get('alt')))pick=Number(query.get('alt'));
    const trail=source.rows.filter(z=>z.key===t.key).sort((a,b)=>a.stage-b.stage);
    let rev=0;
    const history=trail.length>1?`<details class="scAlt"><summary>每轮提升多少？</summary>
      <div class="gvRounds"><div><span>代数</span><span>3 金</span><span>4 金</span><span>5 金</span></div>
      ${trail.map((x,i)=>`<div><b>${[4,16,64][x.stage]}</b>${x.dps.map((v,j)=>`<span>${fmt(v)}${i?'<small>'+sign(v-trail[i-1].dps[j])+'</small>':''}</span>`).join('')}</div>`).join('')}</div>
      <small>小字为相对前轮的变化。各轮复测样本不同，小幅度差值可能来自抽样。</small></details>`:'';
    const old=window.kiraraValueBaseline?.([source],window.kiraraPracticalData)
      ?.rounds[t.stage].list.find(x=>x.key===t.key);
    const benchmark=old?`<div class="prActions"><a href="/?scout=builds&amp;pick=${encodeURIComponent(t.key)}">旧实用榜四金 ${fmt(old.old)} ↗</a>
      <span>本轮四金首选 ${sign(old.diff)} DPS</span></div>
      <small>旧榜允许沿用方案，本轮四金首选从头搜。差值含抽样波动。</small>`:'';
    const reasons=[t.why,t.audit?'留出验证':'',...(t.ref||[]).map(x=>roles[x]||x),t.rite?'合仪':'',t.sustain,...(t.paths||[])];
    el.innerHTML=`<article id="gvTeam"><div class="gvTitle"><button data-gv-list>‹ 全部队伍</button>
        <b>${esc(pair(t.key))}</b></div>
        <small>烟绯 · 尼可 · ${esc(pair(t.key))}　${[4,16,64][t.stage]} 代</small>
        ${reasons.some(Boolean)?'<small>'+esc([...new Set(reasons.filter(Boolean))].join(' · '))+'</small>':''}
        <div id="gvToolbar"></div><div id="gvPanel"></div>${history}${benchmark}</article>`;
    const article=el.querySelector('#gvTeam');
    const box=el.querySelector('#gvPanel');
    function share(){
      const url=new URL('/',location.href);
      url.searchParams.set('scout','value');
      url.searchParams.set('pick',t.key);
      if(motion||transfer)url.searchParams.set('wave',motion?'3':'2');
      url.searchParams.set('gold',String(g));
      url.searchParams.set('round',String(t.stage));
      if(journey)url.searchParams.set('path',goal);
      else if(purchase){
        url.searchParams.set('more','yes');
        url.searchParams.set('focus',focus);
        if(ix!==null)url.searchParams.set('route',String(ix+1));
      }else if(pick)url.searchParams.set('alt',String(pick));
      return `<div class="prActions"><a href="${esc(url.href)}">这套方案的固定链接 ↗</a><button data-gv-link>复制链接</button><span role="status"></span></div>`;
    }
    async function render(){
      const id=++rev;
      const target=article.querySelector('#gvToolbar');
      const switcher=(prices&&g>3||route)?`<div class="gvChoices gvModes">
        <button data-gv-mode="independent" aria-pressed="${!purchase&&!journey}">${g} 金配装</button>
        ${prices&&g>3?`<button data-gv-mode="increment" aria-pressed="${purchase&&!journey}">第 ${g} 金买什么</button>`:''}
        ${route?`<button data-gv-mode="path" aria-pressed="${journey}">连续加金</button>`:''}</div>`:'';
      target.innerHTML=journey?switcher+onward.chart(route,goal,g,paths.source):
        chart(t,g)+`<small>${fmt([256,512,2048][t.stage])} 场独立复测 · 上方显示各档首选 DPS</small>`+switcher;
      if(journey){
        if(!paths.source){box.innerHTML='<p>各路线实测完成，方案详情核验中。</p>';return}
        try{
          const detail=await fetchPart('paths',paths,route,true,onward);
          if(!article.isConnected||id!==rev)return;
          box.innerHTML=equipment(t,detail,detail.plans[detail.choices[goal].positions[g-3]])+share();
        }catch{
          if(id===rev)box.innerHTML='<p>暂时无法读取连续路线。</p><button data-gv-retry>重新读取</button>';
        }
        return;
      }
      if(purchase&&!buy?.source){box.innerHTML=compactEdge(extra.edges[g-4]);return}
      if(!purchase&&!source.source){
        box.innerHTML=provisional(t,g)+share();
        return;
      }
      try{
        const d=await fetchPart(purchase?'buy':motion?'motion':transfer?'transfer':'value',purchase?buy:source,purchase?extra:t,purchase);
        if(!article.isConnected||id!==rev)return;
        if(purchase){
          const e=d.edges[g-4];
          if(ix===null||!e.options[ix])ix=focus==='fixed'?e.frozen:e.pick;
          box.innerHTML=compare(t,d,g,ix,focus)+share();
          box.querySelector('select').onchange=e=>{ix=Number(e.target.value);focus='flex';render()};
        }else{
          if(!d.levels[g-3][pick])pick=0;
          box.innerHTML=independent(t,d,g,pick)+share();
        }
      }catch{
        if(id===rev)box.innerHTML='<p>这队的详细方案暂时无法读取。</p><button data-gv-retry>重新读取</button>';
      }
    }
    el.onclick=async e=>{
      const b=e.target.closest('button');
      if(!b)return;
      const a=b.dataset;
      if(a.gvTier){g=Number(a.gvTier);pick=0;ix=null;purchase=purchase&&g>3}
      else if(a.gvMode){purchase=a.gvMode==='increment';journey=a.gvMode==='path'}
      else if(a.gvGoal){goal=a.gvGoal}
      else if(a.gvAlt!==undefined)pick=Number(a.gvAlt);
      else if(a.gvFocus)focus=a.gvFocus;
      else if(a.gvRoute!==undefined){ix=Number(a.gvRoute);focus=a.gvKind}
      else if(a.gvCopy!==undefined||a.gvLink!==undefined){
        const copy=a.gvCopy!==undefined,area=box.querySelector('textarea');
        const url=box.querySelector('a');
        try{
          await navigator.clipboard.writeText(copy?area.value:url.href);
          b.nextElementSibling.textContent='已复制';
        }catch{
          if(copy){area.focus();area.select()}
          b.nextElementSibling.textContent=copy?'已选中，可长按复制':'长按左侧链接复制';
        }
        return;
      }else if(a.gvRetry===undefined)return;
      render();
    };
    box.textContent='正在读取配装与手法…';
    render();
  }
  return {show,validTeam,validEdge,allScripts,equipment};
};
