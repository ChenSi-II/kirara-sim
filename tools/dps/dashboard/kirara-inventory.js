'use strict';
// The inventory is lazy-loaded. Nothing here exposes a provisional score.
window.kiraraInventory=function({known,pair,teamName,fmt,esc,root,version,readFile}){
  const id='open-inventory-1',expected=[28197,80073,191324],n=3403;
  let doc=null,wait=false,failed=false,word='',filter='',limit=12;
  const $=s=>root.querySelector(s);
  function valid(v){
    if(v?.series!==id||v.rows?.length!==n||v.available?.length!==83||
      !/^[a-f0-9]{64}$/.test(v.source)||!/^[a-f0-9]{64}$/.test(v.fingerprint)||
      v.groups?.['随机留出']!==80||v.groups?.['']!==3211)return false;
    const names=new Set(v.available),seen=new Set(),counts=[0,0,0],sums={};
    let runs=0;
    if(names.size!==83||names.has('nicole')||names.has('yanfei'))return false;
    for(const [k,label,rite,paths,sustain,fees,samples] of v.rows){
      const allies=k.split('+').filter(x=>x!=='nicole');
      const key=allies.sort().join('+');
      if(!known(k)||!allies.every(t=>names.has(t))||seen.has(key)||typeof rite!=='boolean'||
        !Array.isArray(paths)||!paths.every(t=>typeof t==='string')||typeof sustain!=='string'||
        !Array.isArray(fees)||fees.length!==3||!fees.every(x=>Number.isSafeInteger(x)&&x>0)||
        typeof label!=='string'||!Object.hasOwn(v.groups,label)||!Number.isSafeInteger(samples)||samples<1)return false;
      seen.add(key);
      sums[label]=(sums[label]||0)+1;
      fees.forEach((x,i)=>counts[i]+=x);
      runs+=samples;
    }
    return seen.size===n&&runs===2142092&&counts.every((x,i)=>x===expected[i])&&
      Object.entries(v.groups).every(([k,count])=>sums[k]===count);
  }
  let status=new Map();
  function draw(){
    const box=$('#gvInvList');
    if(!box||!doc)return;
    const tokens=word.trim().toLowerCase().split(/[\s、，,·/+×]+/);
    const list=[];
    for(const a of doc.rows){
      const [k,label,rite,paths,sustain]=a;
      const point=status.get(k);
      const state=point?.active?'live':point?.r?'done':label?'queue':'scan';
      if(filter&&filter!==state&&filter!==(rite?'yes':'no')&&!paths.includes(filter))continue;
      const name=['烟绯',teamName(k),k,label,rite?'合仪':'无合仪',sustain,...paths].join(' ').toLowerCase();
      if(!tokens.every(t=>name.includes(t)))continue;
      list.push({a,point,state});
    }
    const positions={live:0,done:1,queue:2,scan:3};
    list.sort((a,b)=>positions[a.state]-positions[b.state]||
       (b.point?.r?.dps[1]||0)-(a.point?.r?.dps[1]||0)||a.a[0].localeCompare(b.a[0]));
    $('#gvInvCount').textContent=fmt(list.length)+' / '+fmt(doc.rows.length)+' 队';
    box.innerHTML=list.slice(0,limit).map(({a,point})=>{
      const [k,label,rite,paths,sustain,fees,samples]=a;
      const row=point?.r;
      const title=row?fmt(row.dps[1])+' ›':point?.active?'搜索中':label?'待复测':'已初筛';
      const desc=row?'4 金 · '+[4,16,64][row.stage]+' 代'+(point?.active?' · 搜索中':''):fmt(samples)+' 场初筛';
      const extra=[label,point?.wave===2?'手法选队':point?.wave?'跨队复筛':'',rite?'合仪':'无合仪',sustain,...paths].filter(Boolean);
      const inner=`<span><b>${esc(pair(k))}</b><small>${esc(extra.join(' · '))}</small>
        <small>3 / 4 / 5 金各 ${fees.map(fmt).join(' / ')} 种分配</small></span>
        <span><b>${title}</b><small>${desc}</small></span>`;
      return row?`<button data-gv-key="${esc(k)}" data-gv-j="${row.stage}">${inner}</button>`:`<div>${inner}</div>`;
    }).join('')||'<p>没有匹配项。试试只输一位队友的名字。</p>';
    $('#gvInvMore').hidden=limit>=list.length;
  }
  function panel(){
    const host=$('#gvInvBody');
    if(!host)return;
    if(!doc){
      host.innerHTML=failed?'<button id="gvInvRetry">再读取一次</button>':'<p>正在读取全队清单…</p>';
      if(failed)$('#gvInvRetry').onclick=load;
      return;
    }
    const routes=[...new Set(doc.rows.flatMap(x=>x[3]))].sort();
    const options=[['','全部队伍'],['done','已有复测'],['live','正在搜索'],['queue','等待复测'],
      ['scan','仅有初筛'],['yes','可组合仪'],['no','无合仪'],...routes.map(t=>[t,t])];
    host.innerHTML=`<small>固定烟绯和尼可，按另一位或两位队友查询。元素与生存标签来自角色资料。点有四金 DPS 的队伍可切到相应批次。</small>
      <div class="gvInvTools"><input id="gvInvQuery" type="search" aria-label="查询全部初筛队友" placeholder="例如 萍末 夜兰">
      <select id="gvInvFilter" aria-label="按进度或反应筛选">${options.map(([k,label])=>`<option value="${esc(k)}">${esc(label)}</option>`).join('')}</select></div>
      <div class="gvTitle"><b id="gvInvCount"></b><small>独立复测后显示 DPS</small></div>
      <div id="gvInvList"></div><button id="gvInvMore">再看 12 队</button>`;
    const input=$('#gvInvQuery'),menu=$('#gvInvFilter');
    input.value=word;menu.value=filter;
    input.oninput=()=>{word=input.value;limit=12;draw()};
    menu.onchange=()=>{filter=menu.value;limit=12;draw()};
    $('#gvInvMore').onclick=()=>{limit+=12;draw()};
    draw();
  }
  async function load(){
    if(wait)return;
    wait=true;
    failed=false;
    if(!doc){
      try{
        const item=await readFile('inventory-data',version);
        if(!valid(item))throw Error('registry');
        doc=item;
      }catch{failed=true}
    }
    wait=false;
    panel();
  }
  function mount(){
    const area=$('#gvInventory');
    if(!area||!version)return;
    area.innerHTML='<details class="scAlt"><summary>查全部 3,403 队的进度</summary><div id="gvInvBody"></div></details>';
    const toggle=area.querySelector('details');
    toggle.ontoggle=()=>{if(toggle.open)load()};
  }
  function refresh(first,second,third){
    if(!version)return;
    status=new Map();
    for(const [i,doc] of [first,second,third].entries()){
      for(const r of doc?.rows||[]){
        if((status.get(r.key)?.r?.stage??-1)<r.stage)status.set(r.key,{r,wave:i});
      }
      if(i===1&&doc?.stage===-1||i===2&&!['first','next'].includes(doc?.phase))continue;
      for(const t of doc?.active||[]){
        status.set(t.key,{...status.get(t.key),active:true,wave:i});
      }
    }
    if($('#gvInventory details')?.open&&!wait)draw();
  }
  return {valid,mount,refresh};
};
