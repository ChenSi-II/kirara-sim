'use strict';
// Display-only lookup. Archived scores never enter the search or a ranking.
// Compare the same keys at both stages. Team attrition changes the denominator.
window.kiraraValueBaseline=function(groups,batches){
  const ref=new Map();
  for(const batch of Object.values(batches||{})){
    if(batch?.series!=='yanfei-payment-revisit-2'||!Array.isArray(batch.teams))continue;
    for(const t of batch.teams){
      if(Number.isSafeInteger(t?.dps)&&t.dps>0)ref.set(t.key,t.dps);
    }
  }
  const buckets=[new Map(),new Map(),new Map()];
  for(const batch of groups){
    for(const t of batch?.rows||[]){
      if(!ref.has(t.key)||!Number.isSafeInteger(t.dps?.[1])||t.dps[1]<=0)continue;
      buckets[t.stage]?.set(t.key,t.dps[1]);
    }
  }
  const mean=xs=>xs.length?Math.round(xs.reduce((a,b)=>a+b,0)/xs.length):null;
  const rounds=buckets.map((m,i)=>{
    const list=[...m].map(([key,dps])=>{
      const old=ref.get(key),first=buckets[0].get(key);
      return {key,dps,old,diff:dps-old,growth:first===undefined?null:dps-first};
    }).sort((a,b)=>b.dps-a.dps||a.key.localeCompare(b.key));
    return {list,ahead:list.filter(t=>t.diff>0).length,avg:mean(list.map(t=>t.diff)),
      growth:i&&list.every(t=>t.growth!==null)?mean(list.map(t=>t.growth)):null};
  });
  return {rounds,total:ref.size};
};
// Count only completed measurements that have separate entries in the ledgers.
// For ongoing jobs the feed may expose partial counts or only a team count.
window.kiraraValueWork=function({scan,main,second,third,buy,paths,direct,slates,order,swap,floor}){
  const sum=xs=>(xs||[]).reduce((a,b)=>a+b,0);
  const fixed=v=>v?.source?v.selection+v.verified:sum(v?.rows?.map(x=>x.selection+x.verified));
  const items=[
    ['三至五金初筛',scan,scan?.samples,scan?.done===scan?.total],
    ['首轮寻优',main,main?.source?sum(main.samples):main?.completed+main?.partial],
    ['跨队复筛',second,second?.source?second.screened+sum(second.samples):second?.completed],
    ['手法选队',third,third?.ledger?.total],
    ['法器换序',order,order?.samples],
    ['只试四项',slates,slates?.source?slates.ranked+slates.verified:slates?.tried*128],
    ['直接购买预测',direct,direct?.ledger?.total],
    ['逐项加金',buy,fixed(buy)],
    ['连续购买',paths,fixed(paths)],
    ['保留投入换人',swap,swap?.counts?.total],
    ['一、二金起步',floor,floor?.counts?.total]
  ].filter(([,v])=>v).map(([title,v,n,ready])=>({title,count:Number.isSafeInteger(n)&&n>=0?n:0,
    done:!!(v.source||ready),failed:v.failed||0}));
  const teams=new Set([main,second,third,floor].flatMap(v=>v?.rows?.map(x=>x.key)||[])).size;
  return {items,teams,total:sum(items.map(x=>x.count)),complete:items.every(x=>x.done)};
};
// This series appends immutable stages. Keep the most advanced measurement
// for each party across partial reads, older tabs and the two parallel cohorts.
window.kiraraGoldHistory=function(known){
  const key='kirara.value.1';
  function read(){
    try{
      const row=JSON.parse(localStorage.getItem(key));
      if(!row||typeof row!=='object')return null;
      const scores=Object.fromEntries(Object.entries(row.scores||{}).filter(([k,v])=>
        known(k)&&Array.isArray(v)&&v.length===4&&[0,1,2].includes(v[0])&&
        v.slice(1).every(x=>Number.isSafeInteger(x)&&x>0)));
      const keys=a=>Array.isArray(a)?a.filter(known):[];
      const count=x=>Number.isSafeInteger(x)&&x>0?x:0;
      return {scores,payments:keys(row.payments),journey:keys(row.journey),swaps:keys(row.swaps),floors:keys(row.floors),
        done:count(row.done),vectors:count(row.vectors),at:count(row.at)};
    }catch{return null}
  }
  const prior=read();
  function remember(scan,rows,buy,paths,swap,floor){
    if(!scan||typeof document!=='undefined'&&document.hidden)return;
    const prev=read()||prior;
    const scores={...prev?.scores};
    for(const t of rows){
      if(!scores[t.key]||scores[t.key][0]<t.stage)scores[t.key]=[t.stage,...t.dps];
    }
    const union=(a,b)=>[...new Set([...(a||[]),...(b?.rows||[]).map(r=>r.key)])];
    const payments=union(prev?.payments,buy),journey=union(prev?.journey,paths),swaps=union(prev?.swaps,swap),floors=union(prev?.floors,floor);
    const done=Math.max(prev?.done||0,scan.done);
    const vectors=Math.max(prev?.vectors||0,scan.counts.reduce((a,b)=>a+b));
    try{localStorage.setItem(key,JSON.stringify({journey,swaps,floors,done,vectors,scores,payments,at:Date.now()}))}catch{}
  }
  function changes(rows,buy,paths,swap){
    if(!prior)return [];
    const additions=(v,old)=>new Set((v?.rows||[]).map(t=>t.key).filter(k=>!old.includes(k)));
    const paid=additions(buy,prior.payments),chain=additions(paths,prior.journey),reformed=additions(swap,prior.swaps);
    return rows.flatMap(t=>{
      const old=prior.scores[t.key],newBuy=paid.has(t.key),newPath=chain.has(t.key),newSwap=reformed.has(t.key);
      if(old&&(old[0]>t.stage||old[0]===t.stage&&!newBuy&&!newPath&&!newSwap))return [];
      const diff=old?t.dps.map((x,j)=>x-old[j+1]):null;
      return [{...t,diff,newBuy,newPath,newSwap,old:old?.[0]}];
    });
  }
  return {prior,changes,remember};
};

// Live snapshots contain only coverage and separately tested drafts.
// Detailed cards are fetched after the corresponding manifest is audited.
window.kiraraGoldView=function({root,data,fmt,sign,esc,teamName,card,query,open}){
  const $=sel=>root.querySelector(sel);
  const series='yanfei-open-price-1',teamId='open-three-five-1',edgeId='fixed-increment-1';
  const caps=[28197,80073,191324],total=caps.reduce((a,b)=>a+b);
  const participants=3403,steps=[4,16,64],tests=[256,512,2048];
  const tags=['四代初选','十六代复选','六十四代深搜'];
  const phases={training:'探索训练队',network:'训练小网络',audit:'验证推荐',expand:'十六代复选',deep:'六十四代深搜',done:'独立复测完成'};
  const tasks={evolve:'搜索',lock:'选定',test:'复测',screen:'逐项加金',tune:'重新调整',nominate:'选定'};
  const prefs=root.dataset||{},frozen=x=>/^\d+$/.test(x||'');
  let scan=null,teams=null,buy=null,busy=false,error='',price=4,slice=null,mode='dps',term='',limit=16;
  let slates=null,focus=0,main=null,second=null;
  let third=null,wave=prefs.motion&&query?.get('wave')==='3'?2:prefs.transfer&&query?.get('wave')==='2'?1:0;
  const motion=window.kiraraMotion?.({known,fmt,esc,pair:k=>pair(k),sign});
  let names=null,direct=null;
  const instant=window.kiraraDirect?.({known,fmt,esc,pair:k=>pair(k),sign});
  const nominations=window.kiraraNominations?.({known,fmt,esc,pair:k=>pair(k),sign});
  const relay=window.kiraraGoldTransfer?.({known,fmt,esc,pair:k=>pair(k),sign});
  const onward=window.kiraraPaths?.({known,fmt,esc,pair:k=>pair(k),sign});
  const inventory=window.kiraraInventory?.({known,fmt,esc,pair:k=>pair(k),teamName,root,version:prefs.inventory,readFile});
  let paths=null,order=null,swap=null,floor=null;
  function validOrder(v){
    const natural=x=>Number.isSafeInteger(x)&&x>0;
    if(v?.series!=='driver-menu-order-1'||v.teams!==12||v.samples!==781056||
       !/^[0-9a-f]{64}$/.test(v.source)||v.stages?.length!==2||v.rows?.length!==24)return false;
    const seen=new Set();
    for(const t of v.stages){
      const rows=v.rows.filter(x=>x.stage===t.stage);
      if(![4,16].includes(t.stage)||seen.has(t.stage)||new Set(rows.map(x=>x.key)).size!==12||
         rows.length!==12||!rows.every(x=>known(x.key)&&x.gold===4&&x.tests===(t.stage===4?256:512)&&
         natural(x.original?.dps)&&natural(x.rotated?.dps)&&x.menu?.length===2&&
         x.menu.every(pair=>pair.length===2&&pair[0]!==pair[1])&&
         Number.isSafeInteger(x.diff?.value)&&Number.isSafeInteger(x.diff.half)&&x.diff.half>=0&&
         Math.abs(x.rotated.dps-x.original.dps-x.diff.value)<=1))return false;
      seen.add(t.stage);
      if(!['original','rotated'].every(m=>rows.filter(x=>x[m].default).length===t[m]?.default&&
        rows.reduce((sum,x)=>sum+x[m].first,0)===t[m].tried))return false;
    }
    return true;
  }
  function orderPanel(v){
    if(!v)return '';
    const ref=v.rows[0].menu[1][0];
    const last=v.stages.find(a=>a.stage===16);
    const list=v.rows.filter(x=>x.stage===16);
    return `<details class="scAlt" data-gv="order"><summary>法器顺序影响了多少结果？</summary>
      <p>烟绯初代会试遍可用法器，补齐每种费用分配时优先用目录第一把。把免费和限定菜单都轮换，每队换一个不同的首位。初筛方案、队友、预算与随机种子保持相同。</p>
      <div class="gvMatch"><div><span>${esc(ref)}</span><span>原顺序</span><span>换顺序</span></div>
        <div><b>初代出现</b><span>${fmt(last.original.tried)}</span><span>${fmt(last.rotated.tried)}</span></div>
        ${v.stages.map(t=>`<div><b>${t.stage} 代选中</b><span>${t.original.default} 队</span><strong>${t.rotated.default} 队</strong></div>`).join('')}</div>
      <p>同一批 12 队，四金第 16 代有 ${last.same} 队最后选中同一把法器。换序相对原顺序的 DPS 差中位数为 ${sign(last.middle)}。</p>
      <div class="gvRounds gvPathIntro"><div><b>原 → 新法器</b><span>四金差</span><span>半宽</span></div>
        ${list.map(t=>`<button data-gv-key="${esc(t.key)}" data-gv-j="1"><b>${esc(pair(t.key))}<small>${esc(t.original.name)} → ${esc(t.rotated.name)}</small></b><span>${sign(t.diff.value)}</span><span>± ${fmt(t.diff.half)}</span></button>`).join('')}</div>
      <small>初代计入 12 × 512 套。换序同时改变后续抽样映射，按整轮搜索比较。每队 512 场独立复测，约 95% 半宽只反映仿真抽样。队伍取自首轮最终名单，点队伍查看原顺序方案。</small></details>`;
  }

  const validPaths=v=>!!onward&&onward.valid(v);
  let current=query?.get('pick')||'',picked=Number(query?.get('gold'));
  if([3,4,5].includes(picked))price=picked;
  if(current&&['0','1','2'].includes(query?.get('round')))slice=Number(query.get('round'));
  const visit=window.kiraraGoldHistory(known),prior=visit.prior;
  let sincePrice=4,sinceLimit=10;
  const pair=k=>k.split('+').filter(t=>t!=='nicole').map(t=>data[t].name).join(' · ');
  const money=n=>fmt(n)+' 金';
  const plus=n=>'<span class="'+(n<0?'gvNeg':'gvPos')+'">'+sign(n)+'</span>';
  const natural=n=>Number.isSafeInteger(n)&&n>0;
  function known(k){
    return typeof k==='string'&&new Set(k.split('+')).size===3&&k.split('+').length===3&&
      k.split('+').includes('nicole')&&k.split('+').every(t=>Object.hasOwn(data,t)&&t!=='yanfei');
  }
  function valid(v){
    return v?.series===series&&known(v.latest)&&v.total===participants&&Number.isFinite(v.at)&&
      Number.isInteger(v.done)&&v.done>0&&v.done<=v.total&&v.planned===2142092&&
      Number.isInteger(v.samples)&&v.samples>0&&v.samples<=v.planned&&
      Array.isArray(v.counts)&&v.counts.length===3&&v.targets?.length===3&&
      v.counts.every((x,i)=>Number.isInteger(x)&&x>=v.done&&x<=caps[i]&&
        v.targets[i]===caps[i]&&(v.done<v.total||x===caps[i]))&&
      (v.done<v.total||v.samples===v.planned);
  }
  function validTeams(v){
    const ready=!!v?.source;
    if(v?.series!==teamId||v.sizes?.length!==3||v.sizes[1]!==32||v.sizes[2]!==12||
      (v.sizes[0]!==null&&(!natural(v.sizes[0])||v.sizes[0]<192||v.sizes[0]>276))||!validRows(v))return false;
    if(ready)return /^[0-9a-f]{64}$/.test(v.source)&&v.sizes.every((n,i)=>v.rows.filter(t=>t.stage===i).length===n)&&
      v.rows.every(t=>/^[012]-\d+$/.test(t.bucket)&&t.steps?.length===2&&t.gear?.length===4&&t.slot?.length===8);
    return Number.isSafeInteger(v.completed)&&v.completed>=0&&Object.hasOwn(phases,v.phase)&&
      Number.isFinite(v.at)&&steps[v.stage]&&Array.isArray(v.active)&&v.active.every(a=>known(a?.key)&&
        Object.hasOwn(tasks,a.action)&&a.gen>=0&&a.gen<=steps[v.stage]);
  }
  function validRows(v){
    if(!Array.isArray(v.rows)||new Set(v.rows.map(t=>t?.key+'-'+t?.stage)).size!==v.rows.length)return false;
    if(!v.rows.every(t=>known(t?.key)&&steps[t.stage]&&Array.isArray(t.dps)&&t.dps.length===3&&t.dps.every(natural)))return false;
    if(!v.rows.every(t=>!t.byTier||t.steps?.length===2&&t.steps.every(d=>Number.isInteger(d.value)&&Number.isInteger(d.half))&&
      t.byTier.length===3&&t.byTier.every((p,j)=>
      p.slot?.length===8&&p.slot.every(n=>Number.isInteger(n)&&n>=0)&&p.slot.reduce((a,b)=>a+b)===j+3&&
      p.share?.length===4&&p.burst?.length===4&&p.share.every(Number.isFinite)&&p.burst.every(Number.isFinite)&&
      p.gear?.length===4&&p.gear.every(([c,w,r])=>Number.isInteger(c)&&c>=0&&c<=6&&
      typeof w==='string'&&w&&natural(r)&&r<=5))))return false;
    return v.sizes.every((n,i)=>v.rows.filter(t=>t.stage===i).length<=(n||112));
  }
  const validTransfer=v=>!!relay&&relay.valid(v,validRows);
  const validMotion=v=>!!motion&&motion.valid(v,validRows);
  function validBuy(v){
    return v?.series===edgeId&&v.total===12&&Array.isArray(v.rows)&&v.rows.length<=12&&
      new Set(v.rows.map(t=>t.key)).size===v.rows.length&&v.rows.every(t=>known(t.key)&&
        t.edges?.length===2&&t.edges[0].open===t.edges[1].base&&t.edges.every((e,j)=>e.g===4+j&&
        [e.base,e.open,e.fixed,e.flex,e.before,e.offers].every(natural)))&&
      (v.source?/^[0-9a-f]{64}$/.test(v.source)&&v.rows.length===12&&v.rows.every(t=>Number.isSafeInteger(t.bucket)):
       Number.isFinite(v.at)&&Array.isArray(v.active)&&v.active.every(a=>known(a.key)&&[4,5].includes(a.g)&&
         Object.hasOwn(tasks,a.phase)&&a.i>=0&&a.i<=a.n));
  }
  const methods={random:'随机',pilot:'按费用',average:'按均值',neural:'小网络',all:'全试'};
  function validSlates(v){
    if(v?.series!=='blind-one-more-v1'||v.total!==80||v.width!==4||!natural(v.observed))return false;
    if(!v.source)return natural(v.offers)&&Number.isFinite(v.at)&&Number.isInteger(v.done)&&
      v.done>=0&&v.done<=80&&Number.isSafeInteger(v.tried)&&v.tried>=0&&v.tried<=v.offers&&
      (v.done<80||v.tried===v.offers)&&Array.isArray(v.active)&&v.active.every(a=>known(a.key)&&
      [4,5].includes(a.g)&&['rank','test'].includes(a.phase)&&natural(a.i)&&a.i<=a.n);
    const integer=Number.isSafeInteger;
    function validStats(s,n){
      return s?.count===n&&s.shortlist===v.width*n&&s.standalone===n*2*v.test&&natural(s.offers)&&
        s.offers>=s.shortlist&&s.results?.all?.hits===n&&s.results.all.miss===0&&
        Object.keys(methods).every(m=>{
          const a=s.results[m],z=s.vs?.[m];
          return a&&integer(a.hits)&&a.hits>=0&&a.hits<=n&&[a.avg,a.middle,a.miss].every(integer)&&
            a.trials===(m==='all'?s.offers:s.shortlist)*v.screen&&
            (m==='neural'||z&&integer(z.diff)&&integer(z.half)&&z.half>=0);
        });
    }
    return /^[a-f0-9]{64}$/.test(v.source)&&v.train===participants-80&&v.test===1024&&v.screen===128&&
      natural(v.verified)&&validStats(v.pooled,160)&&v.ranked===v.pooled.results.all.trials&&
      v.levels?.length===2&&v.levels.every(s=>validStats(s,80))&&
      v.levels[0].offers+v.levels[1].offers===v.pooled.offers&&
      Object.keys(methods).every(m=>v.levels[0].results[m].hits+v.levels[1].results[m].hits===v.pooled.results[m].hits);
  }
  function recommendations(){
    if(!slates)return '';
    const d=slates;
    if(!d.source){
      const last=d.active[0];
      return `<div class="gvActive"><div><b>只试 4 项 · 留出验证</b><small>${d.done} / ${d.total} 队</small></div>
        <small>已核对 ${fmt(d.tried)} / ${fmt(d.offers)} 个购买项。${last?(stale(d)?'上次计算 ':'正在算 ')+esc(pair(last.key))+' 第 '+last.g+' 金。':''}</small>
        ${d.failed?'<small>有 '+d.failed+' 队待核对</small>':''}</div>`;
    }
    const stats=[d.pooled,...d.levels][focus],a=stats.results;
    const saved=(old,now)=>Math.round(1000*(1-now/old))/10+'%';
    const delta=stats.vs.all,prior=stats.vs.average;
    const both=stats.standalone;
    return `<details class="scAlt" data-gv="shortlist"><summary>加一金只试 4 项，会漏掉多少收益？</summary>
      <p>80 队按第 4 代的原档手法直接购买。各方法先推荐 4 项，每项试 128 场，选出一项后换种子与原档配对复测 1,024 场。</p>
      <div class="gvSlices">${['两档合计','第 4 金','第 5 金'].map((x,i)=>`<button data-gv-stat="${i}" aria-pressed="${focus===i}">${x}</button>`).join('')}</div>
      <div class="gvRecommend"><small>小网络与全试相比 · 平均每次加金</small>
        <div><b>${sign(delta.diff)} ± ${fmt(delta.half)} DPS</b><strong>少试 ${saved(stats.offers,stats.shortlist)}</strong></div>
        <small>从 ${fmt(stats.offers)} 个候选减到 ${fmt(stats.shortlist)} 个。计入复测后节省 ${saved(a.all.trials+both,a.neural.trials+both)} 的场次。</small>
      </div>
      <div class="gvMatch"><div><span>推荐方法</span><span>命中 / ${fmt(stats.count)}</span><span>平均增量</span></div>
      ${Object.entries(methods).map(([k,t])=>`<div><b>${t}</b><span>${a[k].hits}</span><strong>${sign(a[k].avg)}</strong></div>`).join('')}</div>
      <p>小网络比按均值推荐平均 ${sign(prior.diff)} ± ${fmt(prior.half)} DPS。命中指选中与全试相同的购买项。全试也受选定时抽样误差影响。</p>
      <small>按费用比较初筛中加给哪一位角色或武器更有利，同价随机取一项。按均值使用各项在其他队里的平滑平均收益。网络从 ${fmt(d.train)} 支队伍的 ${fmt(d.observed)} 条相邻投入记录学习偏差。</small>
      <small>± 是按队伍计算的约 95% 半宽，两档合计时先在同队内取均值。节省按单独运行一种方法估算，未计共用初筛与模型训练。实际对照已逐项选试 ${fmt(d.ranked)} 场，去重后复测 ${fmt(d.verified)} 场。此处不含买后调整。</small>
      </details>`;
  }
  function renderSlates(){
    const el=$('#gvSlates');
    if(!el)return;
    const open=el.querySelector('details')?.open;
    el.innerHTML=recommendations();
    const detail=el.querySelector('details');
    if(detail&&open)detail.open=true;
  }
  function latest(){
    const result=new Map();
    for(const t of [...(main?.rows||[]),...(second?.rows||[]),...(third?.rows||[])])if((result.get(t.key)?.stage??-1)<t.stage)result.set(t.key,t);
    return [...result.values()];
  }
  function remember(){
    visit.remember(scan,latest(),buy,paths,swap,floor);
  }
  function changes(){
    return visit.changes(latest(),buy,paths,swap);
  }
  function lowUpdates(){
    return prior?(floor?.rows||[]).filter(t=>!prior.floors.includes(t.key)):[];
  }
  function history(){
    const list=changes(),low=lowUpdates(),j=sincePrice-3;
    if(!list.length&&!low.length)return '';
    const union=new Set([...list,...low].map(x=>x.key)).size;
    const lowReport=low.length?`<button data-gv-floor-log><span>新增低金结果<small>一、二金起步，延伸到五金</small></span><b>${low.length} 队 ›</b></button>`:'';

    const gain=g=>list.filter(t=>t.diff?.[g-3]>0).length;
    const added=list.filter(t=>!t.diff).length;
    const bought=list.filter(t=>t.newBuy||t.newPath||t.newSwap).length;
    const more=list.length>sinceLimit;
    const label=t=>t.newSwap?'新增换队对照':t.newPath?'新增连续购买':t.newBuy?'新增购买对照':tags[t.stage];
    const describe=t=>t.diff?fmt(t.dps[j]-t.diff[j])+' → '+fmt(t.dps[j]):'新增 · '+tags[t.stage];
    list.sort((a,b)=>(b.diff?.[j]||0)-(a.diff?.[j]||0)||b.dps[j]-a.dps[j]);
    const stamp=prior.at?new Date(prior.at).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}):'';
    return `<details class="scRevisit gvSince"><summary>上次打开后 · ${union} 队有更新 · ${gain(4)} 队四金提高</summary>
      <small>${stamp?'本机 '+stamp+' 后':'本机上次查看后'}新增 ${added} 队${bought?'，另有 '+bought+' 队更新购买对照':''}。跨轮对比包含抽样波动。</small>${lowReport}
      <div class="gvTiers">${[3,4,5].map(g=>`<button data-gv-since="${g}" aria-pressed="${sincePrice===g}">${money(g)}<small>${gain(g)} 队提高</small></button>`).join('')}</div>
      ${list.slice(0,sinceLimit).map(t=>`<button data-gv-key="${esc(t.key)}" data-gv-j="${t.stage}" data-gv-at="${sincePrice}" ${t.newSwap?'data-gv-reform':t.newPath?'data-gv-chain':''}>
        <span>${esc(pair(t.key))}<small>${describe(t)}</small></span>
        <span><strong class="${t.diff?.[j]<0?'gvNeg':''}">${t.diff?sign(t.diff[j]):fmt(t.dps[j])} DPS ›</strong>
          <small>${t.diff||t.newBuy||t.newPath||t.newSwap?label(t):money(sincePrice)}</small></span></button>`).join('')}
      ${more?`<button data-gv-longer>再看 ${Math.min(20,list.length-sinceLimit)} 队</button>`:''}</details>`;
  }
  let compareAt=null;
  function renderBenchmark(){
    const el=$('#gvBenchmark');
    const {rounds,total}=window.kiraraValueBaseline([main,second,third],window.kiraraPracticalData);
    let j=compareAt??(rounds[2].list.length?2:rounds[1].list.length?1:0);
    const stats=rounds[j];
    if(!stats.list.length)return;
    const expanded=el.querySelector('details')?.open;
    const html=`<details class="scAlt"><summary>同一支队从头搜，四金追上实用榜了吗？</summary>
      <small>每档只比较两边都有结果的队伍。实用榜共 ${total} 队，允许沿用旧方案。本轮从头生成，未用旧榜选队或选配装。</small>
      <div class="gvSlices">${rounds.map((v,i)=>`<button data-gv-compare="${i}" aria-pressed="${j===i}" ${v.list.length?'':'disabled'}>${steps[i]} 代<small>${v.list.length} 队</small></button>`).join('')}</div>
      <p>${stats.ahead} / ${stats.list.length} 队超过实用榜，平均差 <b>${sign(stats.avg)} DPS</b>。${stats.growth===null?'':'这批队与自身第 4 代比，平均 '+sign(stats.growth)+' DPS。'}</p>
      <div class="gvMatch"><div><span>另两名队友</span><span>实用榜</span><span>${steps[j]} 代</span></div></div>
      <div class="gvCompare">${stats.list.map(t=>`<button data-gv-key="${esc(t.key)}" data-gv-j="${j}" data-gv-at="4">
        <b>${esc(pair(t.key))}</b><span>${fmt(t.old)}</span>
        <span>${fmt(t.dps)}<small class="${t.diff<0?'gvNeg':'gvPos'}">${sign(t.diff)} ›</small></span></button>`).join('')}</div>
      <small>点队名看本轮四金配装。小字为本轮减实用榜。入围越晚，样本越少。两边的算力、起点与复测种子不同，小差距可能来自抽样。</small>
      </details>`;
    if(el._view===html)return;
    el._view=html;
    el.innerHTML=html;
    if(expanded)el.querySelector('details').open=true;
  }
  function renderHistory(){
    const mark=$('#gvChanges'),expanded=mark.querySelector('details')?.open;
    const html=history();
    if(mark._lastHtml===html)return;
    mark._lastHtml=html;
    mark.innerHTML=html;
    if(expanded&&mark.querySelector('details'))mark.querySelector('details').open=true;
  }
  const focused=()=>{
    if(wave===2&&third)return 2;
    if(wave===1&&second)return 1;
    if(main&&!main.source&&main.phase!=='done'||buy&&buy.total>buy.rows.length||paths&&paths.total>paths.rows.length)return 0;
    if(second&&!relay.ready(second))return 1;
    if(third&&!motion.ready(third))return 2;
    return 0;
  };
  function auxiliary(){
    if(focused()||!main?.source&&main?.phase!=='done'||buy&&buy.total>buy.rows.length||paths&&paths.total>paths.rows.length)return null;
    if(floor&&!floor.source&&floor.phase!=='done')return [floor,'低金选队','队'];
    if(swap&&!swap.source&&swap.phase!=='done')return [swap,'换队与加金','组'];
    if(direct&&!direct.source&&direct.phase!=='done')return [direct,'直接购买验证',direct.phase==='fit'?'个网络':'队'];
    if(slates&&!slates.source&&slates.done<slates.total)return [slates,'四项推荐验证','队'];
    return null;
  }
  function badge(){
    if(error)return '上次数据';
    const aux=auxiliary();if(aux)return stale(aux[0])?'上次进度':aux[1];
    if(focused()===2)return !motion.ready(third)&&stale(third)?'上次进度':motion.label(third);
    if(focused()===1)return relay.ready(second)?'复筛完成':stale(second)?'上次进度':second.stage<0?'跨队复筛':'新队寻优';
    if(paths)return paths.rows.length===paths.total?'连续加金完成':stale(paths)?'上次进度':'连续加金';
    if(buy)return buy.rows.length===buy.total?'加金复测完成':stale(buy)?'上次进度':'逐项加金';
    if(teams)return (teams.phase==='done'||teams.source)?'独立复测完成':stale(teams)?'上次进度':phases[teams.phase];
    return !scan?'读取进度':scan.done===participants?'初筛完成':stale(scan)?'上次进度':'初筛中';
  }
  const stale=v=>!v.source&&Date.now()/1000-v.at>420;
  function counts(){
    const aux=auxiliary();if(aux)return [aux[0].done,aux[0].total,aux[2]];
    if(focused()===2)return motion.count(third);
    if(focused()===1)return relay.count(second);
    if(paths)return [paths.rows.length,paths.total,'队'];
    if(buy)return [buy.rows.length,buy.total,'队'];
    if(teams){
      const j=teams.source?2:teams.stage;
      return [teams.rows.filter(t=>t.stage===j).length,teams.sizes[j]||112,'队'];
    }
    return [scan?.done||0,participants,'队'];
  }
  function heartbeat(){
    if(!open||typeof document==='undefined')return;
    const anchor=document.querySelector('#heartbeat');
    if(!anchor)return;
    const source=focused()===2?third:focused()===1?second:auxiliary()?.[0]||paths||buy||main||scan;
    if(!source)return;
    let button=document.querySelector('#gvPulse');
    if(!button){
      button=document.createElement('button');
      button.id='gvPulse';button.className='heartbeat';
      button.type='button';
      button.onclick=e=>{e.stopPropagation();current='';const target=focused();
        if(target!==wave){wave=target;slice=null;mode='dps';term='';limit=16}
        open()};
      anchor.after(button);
    }
    const when=source.at,old=when&&stale(source);
    const [n,cap,unit]=counts();
    const order=source.active?.[0];
    const latestKey=order?.key||source.rows?.at(-1)?.key||scan?.latest;
    const name=source.source?'查看加金与配队结果':latestKey?(order?(old?'上次计算 ':'正在算 '):'最近完成 ')+pair(latestKey):'正在分配计算任务';
    const now=Date.now();
    const elapsed=when?Math.max(0,Math.round(now/1000-when)):0;
    const age=when?(elapsed<60?elapsed+' 秒前':elapsed<3600?Math.floor(elapsed/60)+' 分前':Math.floor(elapsed/3600)+' 小时前'):'已完成';
    const active=!error&&n<cap&&!old;
    button.innerHTML=`<span class="livehead"><span class="status ${active?'ok':old?'wait':''}"><i class="light"></i>${badge()}</span>
      <small>${age}</small></span><span class="livework">烟绯 × 尼可<span><b>${fmt(n)}</b> / ${fmt(cap)} ${unit}</span></span>
      <span class="liveline"><i style="width:${100*n/cap}%"></i></span>
      <span class="livefoot hasJobs"><span>${esc(name)}</span><span>详情 ›</span></span>`;
  }
  function mini(){
    const btn=$('#goldLine');
    if(!btn)return;
    const diff=new Set([...changes(),...lowUpdates()].map(x=>x.key)).size,added=Number.isInteger(prior?.done)&&scan&&prior.done<scan.done?scan.done-prior.done:0;
    const [n,cap,unit]=counts();
    btn.hidden=false;
    btn.innerHTML=`<span class="gvMark"><b>${floor?1:3}</b>→<b>${floor?3:4}</b>→<b>5</b> 金</span>
      <span class="gvLabel"><b>烟绯 × 尼可 · 加金收益</b>
      <small>${badge()} · ${fmt(n)} / ${fmt(cap)} ${unit}${diff?' · 更新 '+diff:added?' · 新增 '+fmt(added):''}</small></span>
      <span class="gvOpen"></span><progress aria-label="${badge()}" value="${n}" max="${cap}"></progress>`;
  }
  function workReport(){
    const result=window.kiraraValueWork({scan,main,second,third,buy,paths,direct,slates,order,swap,floor});
    if(!result.total||!result.teams)return '';
    const expanded=$('#gvWork')?.open;
    return `<details class="scAlt" id="gvWork" ${expanded?'open':''}>
      <summary>复测 ${fmt(result.teams)} 队 · 已计 ${fmt(result.total)} 场</summary>
      <div class="gvMatch"><div><span>任务</span><span>状态</span><span>计分场次</span></div>
      ${result.items.map(t=>`<div><b>${t.title}</b><span>${t.failed?'待复核':t.done?'已核对':'进行中'}</span><strong>${t.count?fmt(t.count):'待汇总'}</strong></div>`).join('')}</div>
      <small>队数为各批逐档寻优后复测过的不同队伍，跨档去重。不含旧四金实用榜。每场 120 秒。进行中任务只计已上报的场次，部分复测要等完成后汇总。</small></details>`;
  }
  function overview(){
    if(!scan)return '<p>正在读取三至五金全队筛选进度。</p>';
    const n=scan.counts.reduce((a,b)=>a+b),done=scan.done===participants;
    const elapsed=Number.isInteger(prior?.vectors)&&prior.vectors<n?n-prior.vectors:0;
    if(teams&&done)return `<small>初筛已覆盖 3,403 队 · 299,594 种分配 · ${fmt(scan.samples)} 场</small>${workReport()}`;
    return `<div class="gvSummary"><div class="prTitle"><div><b>另两位队友自由组合</b>
      <small>${done?'全部 3,403 队已覆盖':'最近完成 '+esc(pair(scan.latest))} · ${fmt(scan.samples)} / ${fmt(scan.planned)} 场</small></div>
      <span>${(100*scan.samples/scan.planned).toFixed(1)}%</span></div>
      <div class="gvBands">${caps.map((limit,i)=>`<div><b>${3+i} 金</b><strong>${fmt(scan.counts[i])}</strong>
        <small>共 ${fmt(limit)} 种</small>
        <progress value="${scan.counts[i]}" max="${limit}" aria-label="${3+i}金已试分配"></progress></div>`).join('')}</div>
      <p>已试 ${fmt(n)} / ${fmt(total)} 种角色与武器投入分配。${elapsed?'上次打开后新增 '+fmt(elapsed)+' 种。':''}</p>
      <small>一个分配记录四人的命座花费和武器花费。同价仍有不同武器、词条与手法。初筛分只用于挑选候选。</small>
      <ol class="gvTrail"><li>全队初筛</li><li>112 队训练</li><li>随机留出</li><li>32 → 12 队</li></ol></div>`;
  }
  function method(){
    return `<details class="scAlt" data-gv="how"><summary>怎样避免指定队友和加金位置？</summary>
      <p>固定烟绯、尼可，在有短时上场能力的 83 位候选中任选两人。不读取历史优胜配置，不锁定元素、合仪、输出命座或专武。</p>
      <p>每队先生成 12 套四金起手，六种队友出场顺序各两次。每套跑两场，把优胜动作和配装移到三至五金所有分配。每档留 6 套各测 6 场，再留 2 套各测 24 场。</p>
      <p>先随机留出整队 80 支。从其余队伍按各档输出、加金增幅、队友覆盖和随机抽样选 112 支训练。小网络分别预测四金及两档增量。每种推荐法各取 12 支，在真实仿真前封存名单。</p>
      <p>各档单独寻优。四金每代 512 套，三金、五金各 256 套。可借用相邻档上一代的手法，分数重新跑。第 4、16、64 代先选定，再分别用 256、512、2,048 场新样本验证。晋级和网络训练不使用验证分。</p>
      <p>“独立重配”允许退换已有投入。“直接加金”只改一行角色或武器声明。“买后调整”保留已有付费项及这次购买，允许改手法、免费装备和词条。两档都从各自独立首选出发。</p>
      <small>120 秒单目标。每 6 秒 1 颗 2 能量的无色微粒。常驻五星与四星角色免费满命。萍末、青枰等预览角色的战技暂按 4 球。星扩散与闲云的腾空按实际状态落地。</small></details>`;
  }
  function activity(){
    if(wave===2)return motion?.activity(third)||'';
    if(wave===1)return relay.activity(second);
    const v=buy||teams;
    if(!v||v.source||v.phase==='done'||v.rows.length===v.total)return '';
    const intro=buy?'每条路线单独买一金并复测':`已跑 ${fmt(v.completed+v.partial)}${v.planned?' / '+fmt(v.planned):''} 场`;
    return `<div class="gvActive"><div><b>${badge()}</b><small>${intro}</small></div>
      ${v.active.map(a=>`<div><span>${esc(pair(a.key))}</span><b>${buy?a.g+' 金 · ':''}${tasks[buy?a.phase:a.action]} ${buy?a.i+'/'+a.n:a.gen+'/'+steps[v.stage]+' 代'}</b></div>`).join('')}
      ${v.failed?'<small>有 '+v.failed+' 队待重新核对，暂不计入结果。</small>':''}</div>`;
  }
  function metrics(){
    if(wave===2)return motion?.metrics(third)||'';
    if(wave===1)return relay.metrics(second);
    const v=teams;
    if(names&&v){
      const summary=nominations.panel(names,v.rows);
      if(summary)return summary;
    }
    if(!v?.source)return '';
    const sets=[['四金输出','raw','learn'],['第四金增量','raw4','learn4'],['第五金增量','raw5','learn5']];
    return `<details class="scAlt" data-gv="metrics"><summary>小网络找回了多少支强队？</summary>
      <p>${v.held} 支随机留出，各方法先提名 ${v.quota} 支，再对全部留出队做同等深度的第 4 代复测。</p>
      <div class="gvMatch"><div><span>前 ${v.quota} 命中数</span><span>初筛</span><span>小网络</span></div>
      ${sets.map(([t,a,b])=>`<div><b>${t}</b><span>${v.evaluation.audit[a].hits}</span><strong>${v.evaluation.audit[b].hits}</strong></div>`).join('')}</div>
      <p>在训练集以外，每种方法推荐 ${v.quota} 支。下表为各自提名的实测中位数，单位为 DPS。</p>
      <div class="gvMatch"><div><span>推荐结果</span><span>初筛</span><span>小网络</span></div>
      ${sets.map(([t,a,b])=>`<div><b>${t}</b><span>${fmt(v.evaluation.full[a].middle)}</span><strong>${fmt(v.evaluation.full[b].middle)}</strong></div>`).join('')}</div>
      <small>四金用首选 DPS，增量用两档独立寻优之差。只有随机留出组全部复测。未对全池做同等深搜，无法推断全池命中率。</small></details>`;
  }
  // Compare only like checkpoints. Row identity determines the correct
  // archive and URL even when a row comes from another nomination wave.
  let joined=query?.get('scope')==='all';
  const combined=()=>!wave&&joined&&!!(second?.rows.length||third?.rows.length);
  const cohorts=()=>combined()?[main,second,third].filter(Boolean):teams?[teams]:[];
  const results=()=>cohorts().flatMap(v=>v.rows);
  function stage(){
    const newest=results().reduce((n,t)=>Math.max(n,t.stage),0);
    return slice===null?newest:slice;
  }
  const buyRow=k=>buy?.rows.find(t=>t.key===k);
  const offer=t=>buyRow(t.key)?.edges[price-4];
  const rowScore=t=>{
    const j=price-3,r=offer(t);
    if(mode==='direct'&&r)return r.instant?.value??r.fixed-r.base;
    if(mode==='flex'&&r)return r.plus?.value??r.flex-r.base;
    if(mode==='step')return t.steps?.[j-1].value??t.dps[j]-t.dps[j-1];
    return t.dps[j];
  };
  const region=()=>results().filter(t=>t.stage===stage());
  function sourceLabel(t){
    if(!combined())return '';
    return third?.rows.includes(t)?'手法选队':second?.rows.includes(t)?'跨队复筛':'首轮';
  }
  function podium(){
    const host=$('#gvLeaders');
    if(!host)return;
    const rows=region(),j=stage();
    const label=combined()?'合并':wave===2?'手法选队':wave===1?'跨队复筛':'首轮';
    const cap=cohorts().reduce((s,d)=>s+(d.sizes[j]??(d===main?112:0)),0);
    const html=rows.length?`<div class="gvTitle"><b>${label} · ${steps[j]} 代各档首位</b>
      <button data-gv-rank>看排名 ↓</button></div>
      <div class="gvLeaders">${[3,4,5].map((g,i)=>{
        const r=rows.reduce((a,b)=>a.dps[i]>b.dps[i]||a.dps[i]===b.dps[i]&&a.key.localeCompare(b.key)<0?a:b);
        return `<button data-gv-key="${esc(r.key)}" data-gv-j="${j}" data-gv-at="${g}"><small>${money(g)} ›</small>
          <strong>${fmt(r.dps[i])}</strong>${pair(r.key).split(' · ').map(name=>'<span>'+esc(name)+'</span>').join('')}</button>`;
      }).join('')}</div>
      <small>已复测 ${rows.length} / ${cap} 队 · 各档独立重配，数值为 DPS</small>`:'';
    if(host._view===html)return;
    host._view=html;
    host.innerHTML=html;
  }
  function priceInfo(t){
    const build=t.byTier?.[price-3]||(price===4?t:null);
    if(!build?.gear)return '';
    const people=['yanfei',...t.key.split('+')].map(k=>data[k].name);
    return build.slot.flatMap((n,i)=>{
      if(!n)return [];
      const [c,w,r]=build.gear[i>>1];
      return people[i>>1]+(i%2?'·'+w+'精'+r:c+'命');
    }).join(' / ');
  }
  function table(){
    const list=$('#gvRows');
    if(!list)return;
    const match=term.trim().toLowerCase().split(/\s+/);
    const payment=['direct','flex'].includes(mode);
    const candidates=region().filter(t=>!payment||offer(t)).filter(t=>{
      const text=[teamName(t.key),sourceLabel(t),t.byTier?.[price-3]?.gear.map(o=>o[1]).join(' '),t.why,...(t.paths||[]),t.sustain,priceInfo(t),offer(t)?.name,offer(t)?.pre].join(' ').toLowerCase();
      return match.every(q=>text.includes(q));
    }).sort((a,b)=>rowScore(b)-rowScore(a)||a.key.localeCompare(b.key));
    $('#gvCount').textContent=candidates.length+' 队 · '+(payment?'购买复测':fmt(tests[stage()])+' 场 / 方案');
    list.innerHTML=candidates.slice(0,limit).map((t,i)=>{
      const target=offer(t),p=mode==='direct'?target.pre:target?.name;
      const value=rowScore(t);
      const info=payment?(p||'已复测，购买项待核验'):
        priceInfo(t)||[t.why,...(t.paths||[]),t.sustain].filter(Boolean).join(' · ');
      const detail=[sourceLabel(t),info].filter(Boolean).join(' · ');
      return `<button data-gv-key="${esc(t.key)}" data-gv-j="${t.stage}"><span class="gvNum">${i+1}</span>
        <span><b>${esc(pair(t.key))}</b>${detail?'<small>'+esc(detail)+'</small>':''}</span>
        <span><strong>${mode==='dps'?fmt(value):plus(value)}</strong><small>${mode==='dps'?money(price)+' DPS':'第 '+price+' 金'} ›</small></span></button>`;
    }).join('')||'<p>暂无相符的队伍。</p>';
    $('#gvMore').hidden=candidates.length<=limit;
  }
  function controls(){
    const el=$('#gvControls');
    if(!el||!teams)return;
    podium();
    const choices=[['dps','该档 DPS']];
    if(price>3)choices.push(['step','独立重配增幅']);
    if(!wave&&price>3&&stage()===2&&buy?.rows.length)choices.push(['direct','直接加金增幅'],['flex','买后调整增幅']);
    if(!choices.some(([k])=>k===mode))mode='dps';
    const canJoin=!wave&&(second?.rows.length||third?.rows.length);
    const toggle=canJoin?`<div class="gvJoin"><button data-gv-join aria-pressed="${combined()}">${combined()?'✓ 已合并各批同代结果':'合并各批同代结果'}</button>
      <small>${combined()?'每队每代只计一次。购买对照限首轮。':'可将复筛新队放在一起比较。'}</small></div>`:'';
    el.innerHTML=toggle+`<div class="gvSlices ${wave===2?'gvTwo':''}">${tags.slice(0,teams.sizes.length).map((t,j)=>{
      const n=results().filter(x=>x.stage===j).length;
      const total=cohorts().reduce((n,v)=>n+(v.sizes[j]??(v===main?112:0)),0);
      return `<button data-gv-stage="${j}" aria-pressed="${stage()===j}" ${n?'':'disabled'}>${steps[j]} 代<small>${n} / ${total} 队</small></button>`;
      }).join('')}</div>
      <div class="gvControls"><div class="gvTiers">${[3,4,5].map(g=>`<button data-gv-price="${g}" aria-pressed="${price===g}">${money(g)}</button>`).join('')}</div>
       <select id="gvMode" aria-label="结果排序">${choices.map(([k,t])=>`<option value="${k}" ${mode===k?'selected':''}>${t}</option>`).join('')}</select></div>
       <small>${mode==='dps'?'每档分别搜索，按复测均值排列。':mode==='step'?'相邻金档各自寻优之差，可能需要更换投入。':
       mode==='flex'?'保留付费项，购买后可以调整动作、词条和免费装备。':'保留原配装和完整手法。每支队按事先选定的购买项比较。'}</small>`;
    $('#gvMode').onchange=e=>{mode=e.target.value;limit=16;controls();table()};
  }
  const detail=window.kiraraValueCards?.({root,data,fmt,sign,esc,card,teamName,pair,query});
  const floorView=window.kiraraFloor?.({known,fmt,pair,sign,esc,query,detail});
  const swapView=window.kiraraSwap?.({known,fmt,pair,sign,esc,query,detail});
  function find(k){
    const seq=results().filter(t=>t.key===k);
    return seq.find(t=>t.stage===stage())||seq.at(-1);
  }
  function show(t,scroll=false,path=false){
    current=t.key;
    const el=$('#gvBrowser');
    if(!el||!detail)return;
    podium();
    const b=t.stage===2?buyRow(t.key):null;
    const archive=cohorts().find(group=>group.rows.includes(t));
    detail.show(el,t,archive,b,buy,price,path?'path':mode,t.stage===2?paths:null,onward,!scroll);
    if(scroll)el.scrollIntoView({block:'start'});
  }
  function browse(scroll=false){
    const el=$('#gvBrowser');
    if(!el)return;
    current='';
    el.onclick=null;
    el.innerHTML=`<div class="gvTitle"><b>选队 · 另两位队友</b><span id="gvCount"></span></div>
      <div id="gvControls"></div>
      <input id="gvFind" type="search" placeholder="输入队友或武器名" aria-label="搜索自动组合的队友">
      <div id="gvRows"></div><button id="gvMore" hidden>再看 16 队</button>`;
    $('#gvFind').value=term;
    $('#gvFind').oninput=e=>{term=e.target.value;limit=16;table()};
    controls();table();
    if(scroll)el.scrollIntoView({block:'start'});
  }
  function changeWave(value){
    wave=value;current='';slice=null;mode='dps';term='';limit=16;
    $('#gvData').innerHTML='';
    $('#gvIntro').innerHTML='';
    refresh();
  }
  function refresh(){
    teams=[main,second,third][wave];
    mini();
    heartbeat();
    const visible=$('#gvSummary');
    if(visible){
      visible.innerHTML=overview();
      podium();
      $('#gvError').innerHTML=error?'<p>有部分数据暂未更新，保留上次可用记录。<button data-gv-reload>重新读取</button></p>':'';
      $('#gvWaves').innerHTML=second?relay.switcher(second,main,wave,motion?.tab(third,wave)):'';
      if(wave&&teams&&!$('#gvIntro').children.length)$('#gvIntro').innerHTML=wave===2?motion.overview(third):relay.overview(second);
      $('#gvActivity').innerHTML=activity();
      renderSlates();
      instant?.render($('#gvDirect'),direct);
      swapView?.show($('#gvSwap'),swap);
      floorView?.render($('#gvFloor'),floor);
      inventory?.refresh(main,second,third);
      if(order&&!$('#gvWeapon').children.length)$('#gvWeapon').innerHTML=orderPanel(order);
      const area=$('#gvPaths'),wasOpen=area.querySelector('details')?.open;
      area.innerHTML=paths?onward.overview(paths):'';
      if(wasOpen&&paths)area.querySelector('details').open=true;
      renderHistory();
      renderBenchmark();
      if(teams&&(!wave||teams.rows.length)&&!$('#gvBrowser')){
        $('#gvData').innerHTML='<div id="gvMethods">'+metrics()+'</div><div id="gvBrowser"></div>';
        const row=find(current);
        if(row)show(row);else browse();
      }else if($('#gvRows')){
        controls();table();
      }
      if(!wave&&names&&$('#gvMethods')){
        const el=$('#gvMethods'),next=metrics();
        if(el._view!==next){
          const expanded=[...el.querySelectorAll('details[open]')].map(x=>x.dataset.gvGoalAudit??'all');
          el.innerHTML=next;
          el.querySelectorAll('details').forEach(x=>x.open=expanded.includes(x.dataset.gvGoalAudit??'all'));
          el._view=next;
        }
      }
    }
    remember();
  }
  function mount(body){
    body.innerHTML=`<section id="gvRoot"><div id="gvError" role="status"></div>
     <div id="gvSummary"></div><div id="gvChanges"></div><div id="gvLeaders"></div><div id="gvFloor"></div><div id="gvPaths"></div><div id="gvSwap"></div><div id="gvSlates"></div><div id="gvDirect"></div>
     <div id="gvWeapon"></div><div id="gvInventory"></div><div id="gvBenchmark"></div><div id="gvWaves"></div><div id="gvActivity"></div><div id="gvIntro"></div><div id="gvData"></div>${method()}</section>`;
    inventory?.mount();
    $('#gvRoot').onclick=e=>{
      const b=e.target.closest('button');
      if(!b)return;
      if(b.hasAttribute('data-gv-floor-log')){
        floorView?.render($('#gvFloor'),floor,true);
        $('#gvFloor')?.scrollIntoView({block:'start'});
      }else if(b.hasAttribute('data-gv-rank')){
        term='';mode='dps';limit=16;browse(true);
      }else if(b.dataset.gvCompare!==undefined){
        compareAt=Number(b.dataset.gvCompare);renderBenchmark();
        $('#gvBenchmark [data-gv-compare="'+compareAt+'"]')?.focus({preventScroll:true});
      }else if(b.dataset.gvSince){
        sincePrice=Number(b.dataset.gvSince);sinceLimit=10;
        renderHistory();
        $('#gvChanges [data-gv-since="'+sincePrice+'"]')?.focus({preventScroll:true});
      }else if(b.hasAttribute('data-gv-longer')){
        sinceLimit+=20;renderHistory();
      }else if(b.dataset.gvKey){
        if(b.hasAttribute('data-gv-reform')&&swap?.source){swapView.visit($('#gvSwap'),swap,b.dataset.gvKey,Number(b.dataset.gvAt));return}
        if(b.dataset.gvAt){price=Number(b.dataset.gvAt);mode=b.dataset.gvSort||'dps'}
        if(b.closest('#gvInventory')){
          $('#gvInventory details').open=false;price=4;mode='dps';
        }
        const target=third?.rows.some(r=>r.key===b.dataset.gvKey)?2:second?.rows.some(r=>r.key===b.dataset.gvKey)?1:0;
        if(wave!==target&&!(combined()&&b.closest('#gvRows,#gvLeaders')))changeWave(target);
        slice=Number(b.dataset.gvJ);const t=find(b.dataset.gvKey);if(t)show(t,true,b.hasAttribute('data-gv-chain'));
      }
      else if(b.dataset.gvWave!==undefined)changeWave(Number(b.dataset.gvWave));
      else if(b.hasAttribute('data-gv-join')){
        joined=!joined;limit=16;controls();table();
        $('#gvControls [data-gv-join]')?.focus({preventScroll:true});
      }
      else if(b.dataset.gvStage!==undefined){slice=Number(b.dataset.gvStage);limit=16;controls();table()}
      else if(b.dataset.gvPrice){price=Number(b.dataset.gvPrice);limit=16;controls();table()}
      else if(b.dataset.gvStat!==undefined){
        focus=Number(b.dataset.gvStat);renderSlates();
        $('#gvSlates [data-gv-stat="'+focus+'"]')?.focus({preventScroll:true});
      }
      else if(b.id==='gvMore'){limit+=16;table()}
      else if(b.hasAttribute('data-gv-list'))browse(true);
      else if(b.hasAttribute('data-gv-reload'))load(true);
    };
    refresh();
  }
  async function readFile(name,param){
    const path='/assets/kirara-'+name+'.js';
    const url=path+(frozen(param)?'?v='+param:'?t='+Math.floor(Date.now()/30000));
    const res=await fetch(url,frozen(param)?{}:{cache:'no-store'});
    if(!res.ok)throw Error(name);
    const [value]=await res.json();
    return value;
  }
  async function load(retry=false){
    if(busy)return;
    const jobs=[];
    if(!scan||scan.done<participants||retry)jobs.push((async()=>{
      const v=await readFile('autogold-scan-1');
      if(!valid(v))throw Error('scan');
      if(!scan||v.done>=scan.done&&v.samples>=scan.samples)scan=v;
    })());
    if(prefs.value&&!main?.source&&main?.phase!=='done')jobs.push((async()=>{
      const v=await readFile(frozen(prefs.value)?'value-data':'autogold-search-1',prefs.value);
      if(!validTeams(v))throw Error('teams');
      if(!main||v.source||v.at>=main.at&&v.rows.length>=main.rows.length)main=v;
    })());
    if(nominations&&frozen(prefs.nominations)&&!names)jobs.push((async()=>{
      const v=await readFile('nominations-data',prefs.nominations);
      if(!nominations.valid(v))throw Error('nominations');
      names=v;
    })());
    if(prefs.purchase&&!buy?.source&&buy?.rows.length!==12)jobs.push((async()=>{
      const v=await readFile(frozen(prefs.purchase)?'buy-data':'autogold-edges-1',prefs.purchase);
      if(!validBuy(v))throw Error('purchases');
      if(!buy||v.source||v.at>=buy.at&&v.rows.length>=buy.rows.length)buy=v;
    })());
    if(prefs.slates&&!slates?.source&&slates?.done!==80)jobs.push((async()=>{
      const v=await readFile(frozen(prefs.slates)?'slates-data':'autogold-slates-1',prefs.slates);
      if(!validSlates(v))throw Error('slates');
      if(!slates||v.source||v.at>=slates.at&&v.done>=slates.done)slates=v;
    })());
    if(prefs.transfer&&!second?.source&&!second?.finished)jobs.push((async()=>{
      const v=await readFile(frozen(prefs.transfer)?'transfer-data':'autogold-transfer-1',prefs.transfer);
      if(!validTransfer(v))throw Error('transfer');
      if(!second||v.source||v.at>=second.at&&v.done>=second.done&&v.rows.length>=second.rows.length)second=v;
    })());
    if(instant&&prefs.direct&&!direct?.source&&direct?.phase!=='done')jobs.push((async()=>{
      const v=await readFile(frozen(prefs.direct)?'direct-data':'autogold-direct-1',prefs.direct);
      if(!instant.valid(v))throw Error('direct');
      if(!direct||v.source||v.at>=direct.at)direct=v;
    })());
    if(floorView&&prefs.floor&&!floor?.source&&floor?.phase!=='done')jobs.push((async()=>{
      const v=await readFile(frozen(prefs.floor)?'floor-data':'autogold-floor-1',prefs.floor);
      if(!floorView.valid(v))throw Error('floor');
      if(!floor||v.source||v.at>=floor.at)floor=v;
    })());
    if(swapView&&prefs.swap&&!swap?.source&&swap?.phase!=='done')jobs.push((async()=>{
      const v=await readFile(frozen(prefs.swap)?'swap-data':'autogold-swap-1',prefs.swap);
      if(!swapView.valid(v))throw Error('swap');
      if(!swap||v.source||v.at>=swap.at)swap=v;
    })());
    if(prefs.motion&&!third?.source&&third?.phase!=='done')jobs.push((async()=>{
      const v=await readFile(frozen(prefs.motion)?'motion-data':'autogold-motion-1',prefs.motion);
      if(!validMotion(v))throw Error('motion');
      if(!third||v.source||v.at>=third.at&&v.rows.length>=third.rows.length)third={...v,sizes:[24,8]};
    })());
    if(prefs.paths&&!paths?.source&&paths?.rows.length!==12)jobs.push((async()=>{
      const v=await readFile(frozen(prefs.paths)?'paths-data':'autogold-paths-1',prefs.paths);
      if(!validPaths(v))throw Error('paths');
      if(!paths||v.source||v.at>=paths.at&&v.rows.length>=paths.rows.length)paths=v;
    })());
    if(frozen(prefs.order)&&!order)jobs.push((async()=>{
      const v=await readFile('order-data',prefs.order);
      if(!validOrder(v))throw Error('order');
      order=v;
    })());
    if(!jobs.length){heartbeat();return}
    busy=true;
    try{error=(await Promise.allSettled(jobs)).some(x=>x.status==='rejected')?'load':'';refresh()}
    finally{busy=false}
  }
  function shortcut(){
    const host=document.querySelector('#pickList[data-for-role="yanfei"]')?.parentElement.querySelector('.partyControls');
    if(!host||host.querySelector('[data-gv-picker]'))return;
    const b=document.createElement('button');
    b.className='prJump gvJump';
    b.dataset.gvPicker='';
    b.textContent='烟绯 × 尼可 · '+(prefs.floor?'一':'三')+'至五金自主选队 ›';
    b.onclick=e=>{e.stopPropagation();document.querySelector('#modal')?.close();current='';open()};
    host.querySelector('.partyLabels')?.before(b);
  }
  if(open&&typeof document!=='undefined'){
    document.addEventListener('visibilitychange',()=>{
      if(!document.hidden){remember();load()}
    });
    const m=document.querySelector('#dialogbody');
    if(m)new MutationObserver(shortcut).observe(m,{childList:true});
  }
  return {load,mount,valid,validTeams,validBuy,validSlates,validTransfer,validMotion,validPaths,validDirect:instant?.valid,validSwap:swapView?.valid,validSwapPlans:swapView?.validPlans,validFloor:floorView?.valid,validFloorPart:floorView?.validPart,validOrder,validInventory:inventory?.valid};
};
