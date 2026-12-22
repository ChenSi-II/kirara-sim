'use strict';
// The recommendation study may reuse historical configurations. Keep its
// choices and tests distinct from the cold controls and the per-gold archive.
window.kiraraPracticalView=function({root,data,card,teamName,fmt,sign,esc,query,open}){
  const $=sel=>root.querySelector(sel);
  const id='yanfei-payment-revisit-2', storage='kirara.scout.practical.1';
  const limits={bench:10,ladder:8,outside:4};
  const groups={bench:'原十队',ladder:'扩展入围',outside:'留出入围'};
  const names={start:'准备',input:'复查起点',search:'逐种分配',polish:'调整手法',choose:'方案选定',
    verify:'独立复测',swap:'法器对照',complete:'已复测'};
  const refs={winner:'实用首选',legacy:'旧专场首选',first:'首次从零',mid:'单次 8,192',midRestart:'三次 8,192',restart:'从零重启择优',
    inherited:'继承重启择优',original:'原程序首轮',hybrid:'交叉 126',input:'输入优选',before:'原案撤一金'};
  const stats={'atk%':'攻击%','hp%':'生命%','def%':'防御%',hp:'生命',atk:'攻击',def:'防御',
    cr:'暴击',cd:'暴伤',em:'精通',er:'充能',heal:'治疗', 'pyro%':'火伤','hydro%':'水伤',
    'cryo%':'冰伤','geo%':'岩伤','anemo%':'风伤','electro%':'雷伤','dendro%':'草伤','phys%':'物伤'};
  const stat=k=>stats[k]||k;
  const manifests=window.kiraraPracticalData||{};
  const running=(root.dataset?.practical||'').split(' ').filter(m=>Object.hasOwn(limits,m)&&!manifests[m]);
  const ready=Object.keys(limits).filter(m=>manifests[m]?.series===id);
  const details={},promises={},live={};
  let key=query?.get('pick')||'',selected=Math.max(0,Number(query?.get('split')||1)-1);
  let term='', filter='', busy=false, prior=null;
  try{prior=JSON.parse(localStorage.getItem(storage))}catch{}
  const known=t=>typeof t==='string'&&new Set(t.split('+')).size===3&&t.split('+').length===3&&
    t.split('+').every(k=>Object.hasOwn(data,k)&&k!=='yanfei');
  function valid(v,batch){
    return Object.hasOwn(limits,batch)&&v?.series===id&&v.batch===batch&&v.count===limits[batch]&&
      Object.hasOwn(names,v.phase)&&Number.isFinite(v.at)&&known(v.team)&&
      Number.isInteger(v.total)&&Number.isInteger(v.n)&&v.n>=0&&v.n<=v.total&&
      Array.isArray(v.rows)&&v.rows.length<=v.count&&new Set(v.rows.map(t=>t.key)).size===v.rows.length&&
      v.rows.every(t=>known(t.key)&&Number.isInteger(t.prices)&&t.prices>0&&
        Number.isInteger(t.values?.winner)&&Number.isInteger(t.values?.first)&&
        Object.values(t.values).every(x=>Number.isInteger(x)&&x>0));
  }
  function rows(){
    const fixed=ready.flatMap(batch=>manifests[batch].teams.map(t=>({...t,batch,ready:true})));
    const fresh=Object.entries(live).flatMap(([batch,m])=>m.rows.map(t=>({
      ...t,batch,dps:t.values.winner,refs:t.values,ready:false
    })));
    return [...fixed,...fresh].sort((a,b)=>b.dps-a.dps||a.key.localeCompare(b.key));
  }
  const party=k=>['yanfei',...k.split('+')].map(x=>data[x].name);
  const find=()=>rows().find(t=>t.key===key||t.id&&t.id===key);
  const metric=d=>`<strong class="${d.value<0?'rnLoss':''}">${sign(d.value)}</strong> ± ${fmt(d.half)}`;
  const title=t=>window.kiraraGap?.labels[t.id]?.[1]||'';
  const tiny=t=>t.key.split('+').filter(k=>k!=='nicole').map(k=>data[k].name).join(' · ');
  const count=()=>ready.concat(running).reduce((s,m)=>s+limits[m],0);
  function changes(){
    const current=rows();
    const result=prior?current.filter(t=>!prior[t.key]||prior[t.key].dps!==t.dps||(!prior[t.key].ready&&t.ready))
      .map(t=>({...t,delta:prior[t.key]?t.dps-prior[t.key].dps:null})):[];
    if(current.length&&running.every(m=>live[m]))try{
      localStorage.setItem(storage,JSON.stringify(Object.fromEntries(current.map(t=>[t.key,{dps:t.dps,ready:t.ready}]))));
    }catch{}
    return result;
  }
  function progress(){
    return Object.values(live).filter(v=>v.rows.length<v.count).map(v=>{
      const flag=Date.now()/1000-v.at>500?'上次进度':'正在计算';
      return `<div class="prRunning"><b>${flag} · ${esc(teamName(v.team))}</b>
        <span>${names[v.phase]} ${v.n} / ${v.total}</span>
        <progress max="${v.total||1}" value="${v.n}" aria-label="${names[v.phase]}"></progress></div>`;
    }).join('');
  }
  function summary(){
    const btn=$('#practicalLine'),list=rows();
    if(!btn||!count())return;
    const now=Object.values(live).find(v=>v.rows.length<v.count),top=list[0];
    const info=now?`${Date.now()/1000-now.at>500?'上次进度':'当前'} · ${tiny({key:now.team})} · ${names[now.phase]} ${now.n}/${now.total}`:
      list.length!==count()?'读取进度中':list.every(t=>t.ready)?
        `${list.reduce((n,t)=>n+t.prices,0)} 种分配 · 命座、武器、手法`:'分配与手法核对中';
    const newer=changes();
    btn.hidden=false;
    btn.innerHTML=`<span><b>四金实用方案</b><span class="prBadge">${list.length} / ${count()} 队</span>
      <small>${esc(info)}${newer.length?' · 新增或更新 '+newer.length+' 队':''}</small></span>
      <span>${top?`<b>${fmt(top.dps)}</b><small>首选最高 DPS ›</small>`:'查看进度 ›'}</span>`;
    attach();
  }
  function history(){
    const list=changes();
    if(!list.length)return '';
    return `<details class="scRevisit"><summary>上次打开后 · ${list.length} 支队伍有更新</summary>
      ${list.map(t=>`<div><span>${esc(teamName(t.key))}</span>
        <strong>${t.delta===null?'新增 '+fmt(t.dps):t.delta?sign(t.delta)+' DPS':'配装已核验'}</strong></div>`).join('')}</details>`;
  }
  function pick(k,index=0){key=k;selected=index;term=filter=''}
  function link(t,idx){
    const u=new URL('/',location.href);
    u.searchParams.set('scout','builds');u.searchParams.set('pick',t.id||t.key);
    if(idx)u.searchParams.set('split',String(idx+1));
    return u.href;
  }
  async function fetchData(t){
    const m=t.batch, manifest=manifests[m];
    if(!promises[m])promises[m]=(async()=>{
      const f=await fetch('/assets/kirara-practical-'+m+'-data.js?v='+manifest.source.slice(0,12));
      if(!f.ok)throw new Error('query');
      const [v]=await f.json();
      if(v.series!==id||v.batch!==m||v.source!==manifest.source||!manifest.teams.every(r=>{
        const d=v.rows?.[r.key];
        return d?.picked.winner===0&&r.dps===d.plans?.[0]?.dps&&d.plans.length>r.prices&&
          d.plans.every((p,i)=>p.n===2048&&p.slot.reduce((a,b)=>a+b,0)===(i===d.picked.before?3:4));
      }))throw new Error('inconsistent data');
      details[m]=v.rows;
    })();
    try{await promises[m]}catch(e){delete promises[m];throw e}
  }
  function price(t,p){
    const n=party(t.key);
    return p.slot.flatMap((v,i)=>{
      if(!v)return [];
      const j=i>>1,[cons,w,rank]=p.gear[j];
      return [n[j]+(i%2?'·'+w+'精'+rank:cons+'命')];
    }).join(' / ');
  }
  function statsTable(t,p){
    const n=party(t.key);
    return `<details class="scAlt"><summary>圣遗物主副词条 · 全队 90 级</summary>
      <div class="prArtifacts">${p.art.map(([m,a],i)=>`<div><b>${esc(n[i])} · ${esc(p.gear[i][3])}</b>
        <small>沙杯冠　${esc(m.map(stat).join(' / '))}</small>
        <span>${esc(Object.entries(a).map(([k,v])=>stat(k)+' '+v).join(' · '))}</span>
        <small>共 ${Object.values(a).reduce((s,v)=>s+v,0)} 条 · 双暴 ${(a.cr||0)+(a.cd||0)} 条 · 暴击溢出 ${p.excess[i]} 个百分点</small></div>`).join('')}</div>
      <small>副词条数字表示有效词条数。使用 4 金上限，计算前检查逐件可行性。</small></details>`;
  }
  function builds(t,d){
    const list=d.plans.slice(0,t.prices),p=d.plans[selected];
    const options=list.map((v,i)=>`<option value="${i}" ${selected===i?'selected':''}>${i===0?'首选':'分配 '+(i+1)} · ${fmt(v.dps)} · ${esc(price(t,v))}</option>`);
    return `<div class="prSelect"><label for="prChoice">4 金分配 · ${t.prices} 种</label>
      <select id="prChoice">${options.join('')}</select>
      <small>${esc(price(t,p))}</small></div>
      ${selected?`<div class="prVs">相对首选 ${metric(p.diff)} DPS <button data-pix="0">回到首选</button></div>`:''}`;
  }
  function support(t,d){
    const ix=d.axis,i=ix>>1,now=d.plans[0].gear[i],before=d.plans[d.picked.before],b=before.gear[i];
    const delta=t.lift.before;
    const change=ix%2?(b[1]===now[1]?b[1]+' 精'+b[2]+' → 精'+now[2]:
      b[1]+' 精'+b[2]+' → '+now[1]+' 精'+now[2]):b[0]+'命 → '+now[0]+'命';
    return `<div class="scGain"><b>首选的第 4 金 · ${esc(party(t.key)[i]+' '+change)}</b>
      <p>${fmt(before.dps)} → ${fmt(t.dps)}　${metric(delta)} DPS</p>
      <small>按原来手法和圣遗物逐项撤回一金，128 场选定其中一套，换 2,048 场复测。未独立优化 3 金。${Math.abs(delta.value)<=delta.half?'差异方向未定。':''}</small>
      <details class="scAlt"><summary>查看这套 3 金配置</summary>${card(t,before)}</details></div>`;
  }
  function swaps(t,d){
    return `<details class="scAlt prSwaps"><summary>逐把换法器 · 冲浪时光排在哪里？</summary>
      <p>免费和限定两档分别取一套已选定的分配。每档只换烟绯法器，保持命座、队友、手法、主副词条与花费。各用新种子测 1,024 场。不同法器重新调配词条后，名次可能改变。</p>
      ${['paid','free'].map(tier=>{
        const group=d.swaps[tier];
        if(!group)return '';
        const p=d.plans[group.index],base=p.gear[0][1];
        return `<div class="prTier"><button data-pix="${group.index}">${tier==='paid'?'限定':'免费'} · 查看${group.index?'分配 '+(group.index+1):'首选'} ›</button>
          <small>${esc(price(t,p))}</small>
          <div class="prTable"><div><span>烟绯法器</span><span>DPS</span><span>比${esc(base)}</span></div>
          ${group.rows.map(r=>`<div class="${r.base?'prBase':''}"><span>${esc(r.name)} 精${r.refine}</span>
            <span>${fmt(r.dps)}</span><span>${r.base?'原搭配':metric(r.diff)}</span></div>`).join('')}</div></div>`;
      }).join('')}
      <small>每种四金分配都在初筛试过该档全部候选法器。上面是固定配装的独立比较，不回写首选。</small></details>`;
  }
  function baselines(t,d){
    const keys=Object.keys(refs).filter(k=>k!=='before'&&k!=='winner'&&d.picked[k]!==undefined&&
      !(k==='restart'&&!t.refs.legacy));
    return `<details class="scAlt"><summary>与从零、旧方案和其他起点比较</summary>
      <p>各方案用相同种子的 2,048 场复测。差值是实用首选减去对照。两份脚本相同，差值会是 0。</p>
      ${keys.map(k=>{
        const z=d.plans[d.picked[k]], s=t.lift[k];
        return `<details class="prCompare"><summary><span>${refs[k]}</span><span>${fmt(z.dps)}</span><span>${metric(s)}</span></summary>
          ${card(t,z)}</details>`;
      }).join('')}
      ${t.budget?`<div class="scGain"><b>三次 8,192 套能追上一次 32,768 套吗？</b><p>${fmt(t.refs.midRestart)} 对 ${fmt(t.refs.first)}　${metric(t.budget.midRestart)} DPS</p><small>每次都从零开始。三次中段提名经新 512 场选定，合计 89,472 场搜索和选定。单次长搜合计 105,408 场。候选可能在不同启动间重复，以上场数不含最终复测。</small></div>`:''}
      <small>“首次从零”取首轮 32,768 套提名。“重启择优”用独立 512 场从三次的提名中选择。旧专场为原纪录的同批重放。输入优选从该队所有起点中产生。</small></details>`;
  }
  function script(t,d,p){
    return `<details class="scAlt"><summary>复现手法 · 已运行的完整脚本</summary>
      <small>种子 ${p.seed} · 120 秒 · ${fmt(p.n)} 场。使用本站 kirara-sim 预览版。</small>
      <textarea readonly rows="10" aria-label="当前分配的脚本">${esc(p.code.map(i=>d.lines[i]).join('\n'))}</textarea>
      <button data-copy-plan>复制脚本</button><span class="prCopied" role="status"></span></details>`;
  }
  function detail(t){
    const d=details[t.batch][t.key],p=d.plans[selected];
    const h=selected===0, changed=t.lift.legacy||t.lift.first;
    const names=party(t.key);
    return `<div class="prFocus">
      ${builds(t,d)}
      <div class="prHero">
        <div><span>${h?'锁定首选':'分配 '+(selected+1)} · DPS</span>
        <b>${fmt(p.dps)}</b></div>
        <div>${h?`比${t.lift.legacy?'旧专场':'首次从零'}<b>${metric(changed)}</b>`:
            `烟绯伤害占比<b>${p.share[0]}%</b>`}</div></div>
      ${card(t,p,true)}
      <div class="prDamage" aria-label="全队伤害构成">${p.share.map((v,i)=>`<span style="flex:${v}" title="${esc(names[i])} ${v}%"></span>`).join('')}</div>
      <small>伤害占比按上方队员顺序排列。手法中的 E 为战技，Q 为爆发，A 为普攻，Z 为重击。</small>
      ${statsTable(t,p)}
      ${script(t,d,p)}
      <div class="prActions"><a href="${esc(link(t,selected))}">当前分配的固定链接 ↗</a><button data-share-plan>复制链接</button><span role="status"></span></div>
      ${h?support(t,d):''}
      ${swaps(t,d)}
      ${baselines(t,d)}
      <details class="scAlt"><summary>全部 ${t.prices} 种分配 · 按复测值查看</summary>
        <small>按独立复测的均值排序。首选由之前的选定样本确定，复测后未重选。</small>
        <div class="prSplits">${d.plans.slice(0,t.prices).map((v,i)=>({v,i})).sort((a,b)=>b.v.dps-a.v.dps).map(({v,i})=>
          `<button data-pix="${i}" aria-pressed="${i===selected}"><span><b>${i===0?'首选':'分配 '+(i+1)}</b> · ${esc(price(t,v))}</span><strong>${fmt(v.dps)}</strong></button>`
        ).join('')}</div></details>
      <small>本队搜索与验证共 ${fmt(t.samples)} 场。± 为配对差约 95% 半宽，不含多次搜索之间的波动，未校正多重比较。</small>
    </div>`;
  }
  function headline(t){
    return `<button class="prReturn" data-pr-list>‹ 四金队伍</button><b>${esc(teamName(t.key))}</b>
      <small>前台烟绯 · ${groups[t.batch]} · ${t.prices} 种分配${t.ready?' · '+esc([t.sustain,...t.paths].filter(Boolean).join(' · ')):''}</small>`;
  }
  async function openTeam(t,scroll){
    const box=$('#prRoot');
    if(!box)return;
    if(!Number.isInteger(selected)||selected<0||selected>=t.prices)selected=0;
    key=t.key;
    box.innerHTML=`<div class="prTeamHead">${headline(t)}</div><div id="prForm" aria-live="polite"></div>`;
    const target=$('#prForm');
    if(scroll)box.scrollIntoView({block:'start'});
    if(!t.ready){
      target.innerHTML=`<p>锁定首选 <strong>${fmt(t.dps)} DPS</strong> · 首次从零 ${fmt(t.refs.first)} DPS。分配与脚本正在复核。</p>`;
      return;
    }
    if(!details[t.batch]){
      target.textContent='正在读取分配与手法…';
      try{await fetchData(t)}catch{
        target.innerHTML='<p>暂时读不到配装。</p><button data-pr-retry>重新读取</button>';
        return;
      }
    }
    if(target.isConnected&&key===t.key)target.innerHTML=detail(t);
  }
  function draw(){
    const list=$('#prRows');
    if(!list)return;
    const all=rows(),terms=term.trim().toLowerCase().split(/\s+/);
    const subset=all.filter(t=>(filter==='with'?t.key.split('+').includes('nicole'):filter==='without'?
      !t.key.split('+').includes('nicole'):!filter||filter===t.batch)&&terms.every(x=>
        [t.key,'烟绯',teamName(t.key),title(t),t.gear?.flat().join(' '),t.paths?.join(' ')].join(' ').includes(x)));
    $('#prCount').textContent=subset.length+' / '+all.length+' 队';
    list.innerHTML=subset.map(t=>{
      const name=title(t),ref=t.refs.legacy||t.refs.first,d=t.dps-ref;
      const route=t.paths?.slice(0,2).join(' · ')||groups[t.batch],m=t.gear?.[0];
      const price=m?'烟绯 '+m[0]+'命 · '+m[1]+'精'+m[2]:'已复测 · 配装待核';
      return `<button data-pr-key="${esc(t.key)}">
        <span class="scNum">${all.indexOf(t)+1}</span>
        <span><b>${esc(teamName(t.key))}</b><small>${esc(price)}</small>
        <small>${esc([name,route].filter(Boolean).join(' · '))} · ${t.prices} 种分配</small></span>
        <span><strong>${fmt(t.dps)}</strong><small>比${t.refs.legacy?'旧专场':'从零'}<br>${sign(d)} ›</small></span></button>`;
    }).join('')||`<p>${all.length?'没有符合条件的队伍。':'等待第一支队伍完成独立复测。'}</p>`;
  }
  function display(){
    const node=$('#prRoot');
    if(!node)return;
    const list=rows();
    node.innerHTML=`<div id="prStatus">${progress()}${history()}</div>
      <div class="prTitle"><div><b>选队 · 四金实用首选</b><small>显示三位队友 · 2,048 场复测 DPS</small></div>
      <span>${fmt(list.reduce((s,t)=>s+t.prices,0))} 种分配</span></div>
      <div class="scFilters"><input id="prFind" type="search" aria-label="搜索四金队伍" placeholder="搜队友、首选武器或反应">
        <select id="prFilter" aria-label="四金队伍筛选">
        <option value="">全部队伍</option><option value="with">含尼可</option><option value="without">无尼可</option>
        ${Object.entries(groups).map(([m,k])=>`<option value="${m}">${k}</option>`).join('')}</select>
        <span id="prCount"></span></div>
      <small>可继承旧方案。优先对比同批重放的旧专场，其他队对比首次从零。点队伍查看命座、武器、手法与其他分配。</small>
      <div id="prRows"></div>
      <details class="scAlt"><summary>如何挑选实用方案</summary>
       <p>从多个搜索阶段读取已锁定的候选，旧七队另含原四金专场的每种分配。用新种子复查输入，每种花费单独试 256 套，保留不同价位的候选武器。再用 14 轮联合调整手法、词条和投入。</p>
       <p>原七队额外对比三次各 8,192 套和一次 32,768 套。前者用各次的中间提名，另测 512 场再选。两者的候选数、总场数和可能重叠的脚本不同。</p>
       <p>全部提名各跑 512 场，前四各追加 1,024 场锁定首选，每种花费再保留一份。锁定后换新种子，用同批 2,048 场验证，不按验证涨跌改选。分配编号并非强度名次。</p>
       <small>120 秒 · 单目标 · 每 6 秒掉 1 颗 2 能量微粒。萍末、青枰战技暂按 4 球。该组允许使用历史方案，单独显示，不覆盖逐金曲线。</small>
      </details>`;
    $('#prFind').value=term;
    $('#prFilter').value=filter;
    $('#prFind').oninput=e=>{term=e.target.value;draw()};
    $('#prFilter').onchange=e=>{filter=e.target.value;draw()};
    draw();
  }
  async function copy(btn,value){
    const label=btn.nextElementSibling;
    try{await navigator.clipboard.writeText(value);label.textContent='已复制'}
    catch{
      const area=$('#prRoot textarea');
      if(btn.hasAttribute('data-copy-plan')&&area){
        area.focus();area.select();label.textContent='已选中，可长按复制';
      }else{label.textContent='长按左侧链接即可复制'}
    }
  }
  function mount(body){
    body.innerHTML='<div id="prRoot"></div>';
    const node=$('#prRoot');
    node.onclick=e=>{
      const b=e.target.closest('button');
      if(!b)return;
      if(b.hasAttribute('data-pr-list')){key='';selected=0;display();node.scrollIntoView({block:'start'})}
      else if(b.dataset.prKey){key=b.dataset.prKey;selected=0;openTeam(find(),true)}
      else if(b.hasAttribute('data-pr-retry'))openTeam(find(),false);
      else if(b.hasAttribute('data-pix')){selected=Number(b.dataset.pix);openTeam(find(),true)}
      else if(b.hasAttribute('data-copy-plan'))copy(b,$('#prRoot textarea').value);
      else if(b.hasAttribute('data-share-plan'))copy(b,link(find(),selected));
    };
    node.onchange=e=>{
      if(e.target.id!=='prChoice')return;
      selected=Number(e.target.value);
      openTeam(find(),false).then(()=>$('#prChoice')?.focus({preventScroll:true}));
    };
    const t=find();
    if(t)openTeam(t,false);else display();
  }
  function attach(){
    const picker=document.querySelector('#pickList[data-for-role="yanfei"]');
    const host=picker?.parentElement.querySelector('.partyControls');
    if(!host||host.querySelector('[data-pr-picker]'))return;
    const jump=document.createElement('button');
    jump.className='prJump';
    jump.dataset.prPicker='';
    jump.textContent='4 金 · 实用方案与新队 '+rows().length+' / '+count()+' ›';
    jump.onclick=()=>{document.querySelector('#modal')?.close();open('')};
    host.querySelector('.partyLabels')?.before(jump);
  }
  if(count()&&typeof document!=='undefined'){
    const modal=document.querySelector('#dialogbody');
    if(modal)new MutationObserver(attach).observe(modal,{childList:true});
  }
  async function load(){
    if(busy||!count())return;
    if(!$('#practicalLine')?.hidden&&running.every(m=>live[m]?.rows.length===limits[m]))return;
    busy=true;
    summary();
    try{
      await Promise.all(running.map(async m=>{
        if(live[m]?.rows.length===limits[m])return;
        try{
          const res=await fetch('/assets/kirara-scout-practical-'+m+'.js?t='+Math.floor(Date.now()/30000),{cache:'no-store'});
          if(!res.ok)return;
          const [v]=await res.json();
          if(valid(v,m)&&(!live[m]||v.at>live[m].at&&v.rows.length>=live[m].rows.length))live[m]=v;
        }catch{}
      }));
      summary();
      if($('#prRows')){
        const t=find();
        if(t){openTeam(t,false);return}
        const opened=$('#prStatus .scRevisit')?.open;
        $('#prStatus').innerHTML=progress()+history();
        if(opened&&$('#prStatus .scRevisit'))$('#prStatus .scRevisit').open=true;
        $('.prTitle>span').textContent=fmt(rows().reduce((s,t)=>s+t.prices,0))+' 种分配';
        draw();
      }
    }finally{busy=false}
  }
  return {mount,load,pick,valid};
};
