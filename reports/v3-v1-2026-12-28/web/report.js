"use strict";
const $=id=>document.getElementById(id);
const D=JSON.parse($("dataset").textContent);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=n=>Math.round(+n).toLocaleString("zh-CN");
const sign=n=>n>0?"+":n<0?"−":"";
const diff=n=>sign(Math.round(n))+fmt(Math.abs(n));
const pct=n=>(Math.abs(n)<.005?"0.00":sign(n)+(Math.round(Math.abs(n)*100+1e-8)/100).toFixed(2))+"%";
const color=(v,state)=>state==="区间含零"||Math.abs(v)<.005?"flat":v>0?"up":"down";
const mark=(v,state)=>`<b class="${color(v,state)}">${pct(v)}${state==="区间含零"?"*":""}</b>`;
const icon=k=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${k==='download'?'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4':k==='code'?'M8 7l-5 5 5 5m8-10 5 5-5 5M14 4l-4 16':'M21 21l-5-5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0'}"/></svg>`;
const face=(k,s=36)=>{
  const i=D.faces.indexOf(k);
  const glyph=i>=0?`<i style="--at:${i%5*25}% ${Math.floor(i/5)*25}%"></i>`:
    k==="kamisatoayaka"?'<i class="ayaka"></i>':D.icons[k]?`<svg viewBox="0 0 56 56">${D.icons[k]}</svg>`:"冰";
  return `<span class="glyph" style="--s:${s}px" aria-hidden="true">${glyph}</span>`;
};
const csv=name=>D.files[name][1];
const people=new Map(), huMap=new Map(), source={}, sortedGroups={};
const key=r=>r[1]+"-"+r[2];
for(const r of csv("members")){
  if(!people.has(key(r)))people.set(key(r),[]);
  people.get(key(r)).push(r);
}
for(const r of csv("extra-members")){
  const id=r[1]+"-"+(r[20]||r[2]);
  if(!people.has(id))people.set(id,[]);
  people.get(id).push(r);
}
for(const h of csv("hutao"))huMap.set(key(h),h);
const teamName=id=>D.teams[id][0].split(" · ");
const clean=v=>+String(v).replaceAll(",","").replace("%","");
function convert(row,type){
  const k=row[1],g=+row[2], [driver,short]=teamName(k), id=key(row), list=people.get(type==="yan"?k+"-"+row[3]:id)||[];
  const h=huMap.get(id), special=type==="yan", seed=special?19:type==="xiao"?21:24;
  return {k,g,driver,short,list,h,type,row,id:special?k+"-"+row[3]:id,
    team:D.teams[k][1],title:D.teams[k][0],names:special?list.map(m=>m[4]+m[5]+"命").join("、"):row[4],
    a:+row[5],b:+row[6],delta:+row[7],pct:+row[8],err:+row[9],state:row[10],n:row[seed-1],seed:row[seed],path:row[seed+1],
    act:special?"":row[type==="xiao"?17:20],best:h?+h[18]:+row[6],rate:h?+h[19]:+row[8],
    gain:h?+h[13]:0,change:h&&h[12]!=="保留原手法",plan:special?row[3].slice(5):"",pick:special&&row[4]==="是"};
}
const primary=csv("points").map(r=>convert(r,huMap.has(key(r))?"hu":"main"));
source.main=primary.filter(r=>!r.h);
source.hu=primary.filter(r=>r.h);
source.xiao=csv("extra-xiao").map(r=>convert(r,"xiao"));
source.yan=csv("extra-yanfei").map(r=>convert(r,"yan"));
source.chong=D.chong.map(([title,ab,rate,error,solo,personal,seed],i)=>{
  const [a,b]=ab.split(" → ").map(clean),[x,y]=solo.split(" → ").map(clean);
  const g=i*6;
  return {type:"chong",k:"chong",id:"chong"+g,g,driver:"重云",title:"重云 · "+title,short:title,
    names:"重云"+g+"命、夜兰0命、行秋6命、班尼特5命",team:["chongyun","yelan","xingqiu","bennett"],list:people.get("chong-c"+g),n:512,seed,a,b,delta:clean(error.split(" ± ")[0]),
    pct:clean(rate),rate:clean(rate),err:clean(error.split(" ± ")[1]),state:"上升",best:b,
    path:"chongyun/c"+g+".txt",solo:[x,y,personal],act:"战技与爆发就绪时施放，接四轮 4A"};
});
for(const [type,rows] of Object.entries(source)){
  for(const r of rows)(sortedGroups[type+"-"+r.k]??=[]).push(r);
}
const med=values=>{
  const v=values.slice().sort((a,b)=>a-b);
  return (v[Math.floor((v.length-1)/2)]+v[Math.floor(v.length/2)])/2;
};
const uniq=arr=>Array.from(new Set(arr));
const numSort=(a,b)=>a-b;
const PAGE=10;
let tab="main",extra="yan",kitGroup="全部",set,filtered=[],selected=null;
const fresh=()=>({budget:"4",driver:"",q:"",status:"",order:"rate",page:0,id:""});
const states={main:fresh(),hu:fresh(),xiao:fresh(),yan:{...fresh(),status:"pick",order:"dps"},chong:fresh()};
const current=()=>tab==="extra"?extra:tab;
const s=()=>states[current()];
const isHu=()=>tab==="hu";
const isBudget=()=>["main","hu","xiao"].includes(current());
const option=(k,v,chosen)=>`<option value="${esc(k)}" ${String(k)===String(chosen)?"selected":""}>${esc(v)}</option>`;
const btn=(id,k,v,active)=>`<button type="button" data-${id}="${esc(k)}" aria-pressed="${!!active}" class="${active?"active":""}">${esc(v)}</button>`;
const stat=(title,val,note,cls="")=>`<div class="metric"><div class="label">${title}</div><strong class="${cls}">${val}</strong><small>${note}</small></div>`;
const summary={
 main:[["主榜覆盖","1,698 档","49 支队伍 · 胡桃单列"],["全档涨幅中位数","+10.94%","4 金中位数 +6.86%","up"],["明确提升","1,365 档","另有 296 档持平","up"],["明确下降","26 档","另有 11 档区间含零","down"]],
 hu:[["主榜覆盖","163 档","4 支队伍 · 均至少一命"],["原手法比 V1","−2.60%","全档队伍涨跌中位数","down"],["筛选后比 V1","−1.22%","独立复测的全档中位数","down"],["建议换手法","81 档","其余 82 档沿用原手法","up"]],
 kit:[["版本跨度","V1 → V3","7.3.50 与 7.3.52"],["角色机制",D.changes.rows.length+" 项","含倍率与触发条件"],["武器","金滕之镗","精炼 1 至 5"],["胡桃满影","4 次 → 3 次","普攻动作数"]],
 extra:[["烟绯与尼可","161 种","7 队 · 4 金分配"],["魈队补测","176 档","5 支队伍 · 默认配装"],["重云固定队","2 组","零命与六命"],["计入口径","独立统计","均不计入主榜中位数"]]
};
function renderPage(){
  document.querySelectorAll("nav button").forEach(b=>b.setAttribute("aria-current",b.dataset.tab===tab?"page":"false"));
  document.querySelector("h1").textContent={main:"启玄 DPS 对比",hu:"胡桃手法对比",kit:"技能与武器数值",extra:"专项测试"}[tab];
  $("deck").textContent={main:"原配装 · 原手法　/　单目标 120 秒",hu:"同一套配装　/　每档独立复核 256 场",kit:"角色倍率 · 合仪机制 · 武器精炼",extra:"独立样本　/　与主榜分开统计"}[tab];
  $("summary").innerHTML=summary[tab].map(v=>stat(...v)).join("");
  $("kit").hidden=tab!=="kit";$("workbench").hidden=tab==="kit";
  if(tab==="kit")return kits();
  set=source[current()];
  filters();refresh();
}
function filters(){
  const v=s(), all=current(), budgets=uniq(set.map(r=>r.g)).sort(numSort);
  const drivers=uniq(set.map(r=>all==="main"?r.driver:r.k));
  const opts=all==="hu"?[["change","建议更换"],["keep","建议保留"]]:
             all==="yan"?[["pick","锁定首选"],["others","其他分配"]]:[["up","明确提升"],["down","明确下降"],["flat","完全持平"],["maybe","区间含零"]];
  const extraTabs=tab==="extra"?`<div class="controls"><div class="seg">${[["yan","烟绯 × 尼可"],["xiao","魈队补测"],["chong","重云固定队"]].map(([k,t])=>btn("extra",k,t,k===extra)).join("")}</div><small>${{yan:"7 支队伍的 4 金专场，可切换到全部分配。",xiao:"未发布脚本的 5 队，按默认配装复算。",chong:"固定阵容与普攻循环，每版 512 场。"}[extra]}</small></div>`:"";
  const budget=isBudget()?`<div class="price"><div class="seg">${[["4","4 金"],["12","12 金"],["24","24 金"],["all","全档"]].map(([g,label])=>btn("budget",g,label,g===v.budget)).join("")}</div>
    <select aria-label="指定金数" data-field="budget">${option("all","全档",v.budget)}${budgets.map(g=>option(g,g+" 金",v.budget)).join("")}</select></div>`:"";
  const selector=all==="chong"?"":`<select aria-label="按站场角色或队伍筛选" data-field="driver">${option("",all==="main"?"全部站场":"全部队伍",v.driver)}${drivers.map(k=>option(k,all==="main"?k:teamName(k)[1],v.driver)).join("")}</select>
   <select aria-label="筛选结果" data-field="status">${option("",all==="hu"?"全部建议":all==="yan"?"全部分配":"全部涨跌",v.status)}${opts.map(p=>option(...p,v.status)).join("")}</select>`;
  $("filters").innerHTML=extraTabs+`<div class="controls">${budget}${selector}
    ${all==="chong"?"":`<label class="search">${icon("search")}<input type="search" aria-label="搜索队名或队员" placeholder="搜索队名或队员" value="${esc(v.q)}"></label>`}
    <div class="tools" ${all==="chong"?"hidden":""}>${all==="chong"?"":'<button class="quiet" data-reset>重置</button>'}
    <button class="outline" data-export ${all==="chong"?"hidden":""}>${icon("download")} 导出筛选</button></div>
    </div>`;
}
function match(r){
  const v=s(), test={up:r.state==="上升",down:r.state==="下降",flat:r.state==="持平",maybe:r.state==="区间含零",pick:r.pick,others:!r.pick,change:r.change,keep:!r.change};
  return (!v.driver||v.driver===(current()==="main"?r.driver:r.k))&&
    (!isBudget()||v.budget==="all"||+v.budget===r.g)&&(!v.status||test[v.status])&&
    v.q.trim().toLowerCase().split(/\s+/).every(term=>(r.title+" "+r.names+" "+r.k+" "+r.team.join(" ")).toLowerCase().includes(term));
}
const orders={rate:"涨幅最高",lowest:"跌幅最大",dps:"V3 最高",delta:"差值最大",gold:"金数升序",gain:"手法收益",plan:"分配编号"};
function sortRows(a,b){
  const delta=r=>r.best-r.a;
  return ({rate:b.rate-a.rate,lowest:a.rate-b.rate,dps:b.best-a.best,delta:delta(b)-delta(a),gold:a.g-b.g,gain:b.best-b.b-a.best+a.b,plan:+a.plan-b.plan})[s().order]||a.g-b.g||b.a-a.a;
}
function refresh(reset=false){
  const v=s();
  filtered=set.filter(match).sort(sortRows);
  if(reset)v.page=0;
  v.page=Math.max(0,Math.min(v.page,Math.ceil(filtered.length/PAGE)-1));
  const ix=filtered.findIndex(r=>r.id===v.id);
  selected=ix>=0&&Math.floor(ix/PAGE)===v.page?filtered[ix]:filtered[v.page*PAGE]||null;
  v.id=selected?.id||"";
  document.querySelector("[data-export]").disabled=!filtered.length;
  ranking();detail();
}
function ranking(){
  const v=s(),all=current(),start=v.page*PAGE,rows=filtered.slice(start,start+PAGE),pages=Math.ceil(filtered.length/PAGE);
  const choices=["rate","lowest","dps","delta",...(isBudget()?["gold"]:[]),...(isHu()?["gain"]:all==="yan"?["plan"]:[])];
  const max=Math.max(.1,...filtered.map(r=>Math.abs(r.rate)));
  const title=all==="yan"?"4 金分配":all==="chong"?"重云对照":isHu()?"胡桃队伍":"队伍涨跌";
  const caption=filtered.length?`${filtered.length} ${all==="yan"?"种分配":all==="chong"?"组":"档"} · 涨跌中位数 ${pct(med(filtered.map(r=>r.rate)))}`:"没有符合条件的档位";
  $("ranking").innerHTML=`<div class="cap"><div><h2>${title}</h2><small aria-live="polite">${caption}</small></div>
   ${tab==="main"?'<button class="link" data-median>角色汇总</button>':""}
   <select data-field="order" aria-label="对比排序">${choices.map(k=>option(k,orders[k],v.order)).join("")}</select></div>`+
   (rows.length?`<div class="rankhead"><span>${all==="yan"?"队伍 / 分配":all==="chong"?"重云":"队伍 / 金数"}</span><span>V1 DPS</span><span>${isHu()?"V3 建议":"V3 DPS"}</span><span>涨跌幅</span></div>
   ${rows.map(r=>{
    let subtitle=all==="yan"?"方案 "+r.plan+(r.pick?" · 首选":""):all==="chong"?"固定阵容":isHu()?r.g+" 金 · "+(r.change?"更换":"保留"):r.driver+" · "+r.g+" 金";
    const state=isHu()?"":r.state;
    return `<button data-id="${r.id}" aria-pressed="${selected===r}" class="item ${selected===r?"active":""}">
    <span class="left">${face(r.team[0],37)}<span><span class="mainname">${r.short}</span><small>${subtitle}</small></span></span>
    <span>${fmt(r.a)}</span><span>${fmt(r.best)}</span>
    <span class="change ${color(r.rate,state)}">${pct(r.rate)}${state==="区间含零"?"*":""}<span class="track"><i style="--value:${Math.abs(r.rate)/max*100}%"></i></span></span></button>`;
   }).join("")}
   <div class="pager"><span>${start+1}–${start+rows.length} / ${filtered.length}</span>
   ${pages>1?`<div class="row"><button data-page="-1" aria-label="上一页" ${v.page?"":"disabled"}>‹</button><select aria-label="页码" data-field="page">${Array.from({length:pages},(_,i)=>option(i,(i+1)+" / "+pages,v.page)).join("")}</select><button data-page="1" aria-label="下一页" ${v.page+1<pages?"":"disabled"}>›</button></div>`:""}</div>`:
   '<div class="empty">换个队名、金数或筛选条件试试。<button class="outline" data-reset>恢复默认</button></div>');
}

function links(r){
  const group=sortedGroups[r.type+"-"+r.k], pos=group.indexOf(r);
  if(group.length===1||current()==="chong")return "";
  const label=x=>r.plan?"方案 "+x.plan:x.g+" 金";
  return `<div class="navGold"><button aria-label="上一档" data-step="-1" ${pos===0?"disabled":""}>‹</button><select aria-label="本队档位" data-jump>${group.map(x=>option(x.id,label(x),r.id)).join("")}</select><button aria-label="下一档" data-step="1" ${pos===group.length-1?"disabled":""}>›</button></div>`;
}
function score(r){
  const title=isHu()?"V3 原手法":"V3 复测 DPS";
  return `<dl class="score"><div><dt>V1 复测 DPS</dt><dd>${fmt(r.a)}</dd></div><div><dt>${title}</dt><dd>${fmt(r.b)}</dd></div>
    <div><dt>原手法涨跌</dt><dd>${mark(r.pct,r.state)}</dd></div></dl>
    <div class="context"><span>差值 ${diff(r.delta)} ± ${fmt(r.err)} DPS</span><span>95% 区间 · 每版 ${r.n} 场</span>
    <span class="${color(r.delta,r.state)}">${r.state==="区间含零"?"* 区间含零":r.state}</span></div>`;
}
const table=(heads,rows,cls="")=>`<table class="${cls}"><thead><tr>${heads.map(h=>`<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>
 ${rows.map(row=>`<tr>${row.map((v,i)=>`<td data-h="${esc(heads[i])}">${v}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
function members(r){
  const rows=r.list.map((m,i)=>[`<div class="left">${face(r.team[i],28)}<span><b>${m[4]}</b> <small style="display:inline">${m[5]}命</small></span></div>`,
    fmt(m[9]),fmt(m[10]),diff(m[11]),mark(+m[12],m[14])]);
  const equip=r.list.map(m=>[m[4],esc(m[6])+" · 精"+m[8],(+m[16]).toFixed(1)+" → "+(+m[17]).toFixed(1),(+m[18]).toFixed(1)+" → "+(+m[19]).toFixed(1)]);
  return `<div class="block"><div class="split"><h3>个人 DPS</h3><small>原手法 · V1 → V3</small></div>
   ${table(["角色","V1","V3","差值","涨跌"],rows,"people")}
   ${r.list.some(m=>m[14]==="区间含零")?"<small>* 个人差值区间含零</small>":""}</div>
   <details><summary>武器与场均施放次数</summary>${table(["角色","武器","战技","爆发"],equip,"equipment")}
   ${isBudget()?`<p class="footnote">全队场均大合仪　${(+r.row[r.type==="xiao"?18:21]).toFixed(2)} → ${(+r.row[r.type==="xiao"?19:22]).toFixed(2)} 次</p>`:""}</details>`;
}
function huAdvice(r){
  const h=r.h;
  const result=r.change?`<strong>${esc(h[12])}</strong><p>比 V3 原手法 ${diff(h[13])} ± ${fmt(h[15])} DPS（${pct(+h[14])}）</p>`:
    `<strong>保留原手法</strong><p>${h[11]==="原手法"?"本档筛选仍以原手法领先。":"备选 "+esc(h[11])+"，收益 "+diff(h[13])+" ± "+fmt(h[15])+" DPS，未超过 95% 半宽。"}</p>`;
  const rows=["V1 原手法","V3 原手法","3AZ ×3","4AZ ×3",r.change?"V3 建议":"V3 备选"].map((name,i)=>{
    const j=20+i*5;
    return [name,fmt(h[j]),fmt(h[j+1]),(+h[j+2]).toFixed(1),(+h[j+3]).toFixed(1)+"%"];
  });
  if(h[11]==="原手法")rows.pop();
  return `<div class="advice"><div class="small">${r.g} 金建议</div>${result}<p>建议手法全队 <b>${fmt(r.best)}</b> DPS，较 V1 ${mark(r.rate)}</p></div>
   <p class="footnote"><b>原手法</b>　${esc(r.act)}</p>
   <div class="block"><div class="split"><h3>起手对比</h3><small>同队同配装</small></div>
    ${table(["手法","全队","胡桃","重击次数","蒸发率"],rows,"huTable")}
    <small>重击次数为场均命中，蒸发率仅统计重击。3AZ 指三次普攻接重击，简写只替换开 E 后前三组，未列出的动作沿用原脚本。</small></div>`;
}
function trend(){
  const slice=sortedGroups[selected.type+"-"+selected.k];
  const holder=$("plot");
  if(!holder||!isBudget())return;
  const w=Math.max(260,Math.floor(holder.getBoundingClientRect().width)), height=177;
  const left=53,right=w-17,base=146,top=15;
  const low=slice[0].g,high=slice.at(-1).g;
  const x=g=>left+(g-low)/(high-low)*(right-left);
  const all=slice.flatMap(r=>[r.a,r.best]);
  const ymax=Math.ceil(Math.max(...all)/100000)*100000;
  const y=n=>base-(base-top)*n/ymax;
  const line=key=>slice.map((r,i)=>(i?"L":"M")+x(r.g).toFixed(2)+","+y(r[key]).toFixed(2)).join(" ");
  const ticks=uniq([low, ...[4,8,12,16,20,24,28,32,36,40,44].filter(g=>g>low&&g<high),high])
    .filter((g,i,gs)=>g===low||g===high||((w>=500||g%8===0)&&x(g)-left>26&&right-x(g)>26));
  const now=x(selected.g);
  holder.innerHTML=`<svg class="trend" viewBox="0 0 ${w} ${height}" role="img" aria-label="${selected.title}各金数的 V1 和 V3 全队 DPS">
  <defs><linearGradient id="shade" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="#0a937c" stop-opacity=".13"/><stop offset="100%" stop-color="#0a937c" stop-opacity="0"/></linearGradient></defs>
  ${[0,.25,.5,.75,1].map(frac=>`<path d="M${left} ${y(ymax*frac)} H${right}" stroke="#e4ece8"/><text text-anchor="end" x="${left-8}" y="${y(ymax*frac)+4}">${frac?(ymax*frac/10000)+"万":0}</text>`).join("")}
  ${ticks.map(g=>`<text text-anchor="middle" x="${x(g)}" y="166">${g}</text>`).join("")}
  <path d="${line("best")} V${base} H${left}Z" fill="url(#shade)"/>
  <path d="${line("best")}" fill="none" stroke="#07826e" stroke-width="2.6" stroke-linejoin="round"/>
  <path d="${line("a")}" fill="none" stroke="#b77724" stroke-width="2.2" stroke-dasharray="5 3" stroke-linejoin="round"/>
  <path id="cursor" d="M${now} ${top}V${base}" stroke="#849b95" stroke-dasharray="3 3"/>
  <circle id="old" cx="${now}" cy="${y(selected.a)}" r="4" fill="#b77724" stroke="white" stroke-width="1.5"/>
  <circle id="new" cx="${now}" cy="${y(selected.best)}" r="4" fill="#07826e" stroke="white" stroke-width="1.5"/>
  </svg>`;
  const svg=holder.firstElementChild;
  const inspect=r=>{
    const xx=x(r.g);
    $("cursor").setAttribute("d",`M${xx} ${top}V${base}`);
    for(const [id,n] of [["old",r.a],["new",r.best]]){
      $(id).setAttribute("cx",xx);$(id).setAttribute("cy",y(n));
    }
    $("hoverNote").textContent=`${r.g} 金　V1 ${fmt(r.a)}　V3 ${fmt(r.best)}　${pct(r.rate)}`;
  };
  const at=e=>{
    const box=svg.getBoundingClientRect();
    const i=Math.round(((e.clientX-box.left)*w/box.width-left)/(right-left)*(slice.length-1));
    return slice[Math.max(0,Math.min(i,slice.length-1))];
  };
  inspect(selected);
  svg.onpointermove=e=>inspect(at(e));
  svg.onpointerleave=()=>inspect(selected);
  svg.onclick=e=>jump(at(e).id);
}
function detail(){
  const r=selected, el=$("detail");
  el.hidden=!r;
  if(!r)return;
  const only=current()==="chong";
  const show=only?`<p class="footnote">${r.names}</p>`:"";
  el.innerHTML=`<div class="split"><div class="left">${face(r.team[0],40)}<div><h2>${r.title}</h2><small>${r.plan?"专场 4 金"+(r.pick?" · 锁定首选":""):only?"固定配装":r.type==="xiao"?"默认配装":"主榜复测"}${r.h?" · "+(r.change?"建议更换":"保留原手法"):""}</small></div></div>
    ${links(r)}</div>${show}${score(r)}
    ${isHu()?huAdvice(r):""}
    ${isBudget()?`<div class="block"><div class="split"><h3>逐金 DPS</h3><div class="legend"><span style="--color:#b77724">V1</span><span style="--color:#07826e">V3${r.h?" 建议":""}</span></div></div><div id="plot"></div><div id="hoverNote"></div></div>`:""}
    ${members(r)}
    ${r.act&&!r.h?`<p class="subcopy"><b>原手法</b>　${esc(r.act)}</p>`:""}
    <p class="subcopy">${r.plan||r.type==="main"||r.h?(r.plan?"专场":"服务器")+"原值 "+fmt(r.row[17])+" DPS · ":""}起始种子 ${r.seed}</p>
    <div class="filebar">${r.h?`<button class="primary" data-script="advice">${icon("code")} 建议脚本</button>`:""}
    <button class="${r.h?"outline":"primary"}" data-script="original">${icon("code")} 原始脚本</button>
    ${r.list.length?`<button class="outline" data-export="people">${icon("download")} 导出个人明细</button>`:""}
    <button class="link" id="mobileJump" data-back>返回列表 ↑</button></div>`;
  trend();
}
function kits(){
  const {rows,weapon,hu,rite,note}=D.changes;
  const names=uniq(rows.map(r=>r[0]));
  const matches=kitGroup==="全部"?rows:rows.filter(r=>r[0]===kitGroup);
  $("kit").innerHTML=`<div class="panel"><h2>角色与合仪</h2><p class="kittext">${esc(rite)}</p>
    <div class="pills">${["全部",...names,"胡桃","金滕之镗"].map(name=>btn("kit",name,name,name===kitGroup)).join("")}</div>
    ${matches.length?table(["角色","效果","V1","V3","变化"],matches.map(r=>r.map(esc))):""}</div>
    ${["全部","胡桃"].includes(kitGroup)?`<div class="panel prose"><div class="split"><h2>胡桃</h2><button class="link" data-tab="hu">看手法实测 →</button></div><ul>${hu.map(x=>`<li>${esc(x)}</li>`).join("")}</ul></div>`:""}
    ${["全部","金滕之镗"].includes(kitGroup)?`<div class="panel"><h2>金滕之镗</h2><p class="kittext">${esc(note)}</p>${table(["精炼","每千点生命增伤","通用上限","璃月上限","璃月回能"],weapon)}</div>`:""}`;
}

function dialog(title,body){
  $("dialog-title").textContent=title;$("content").innerHTML=body;$("dialog").showModal();$("content").scrollTop=0;
}
function overview(mode="driver"){
  const personal=mode==="personal", groups=new Map();
  function add(name,g,v){
    if(!groups.has(name))groups.set(name,new Map([["all",[]],[4,[]],[12,[]],[24,[]]]));
    const row=groups.get(name);
    row.get("all").push(v);
    row.get(g)?.push(v);
  }
  for(const r of source.main){
    if(personal)for(const m of r.list)add(m[4],r.g,+m[12]);
    else add(r.driver,r.g,r.pct);
  }
  const values=Array.from(groups,([name,group])=>[name,...[4,12,24,"all"].map(k=>group.get(k).length?med(group.get(k)):null)]);
  const rows=values.sort((a,b)=>b[4]-a[4]).map(([name,...nums])=>
    [name,...nums.map(n=>n===null?"—":mark(n))]);
  const out=`<div class="seg">${btn("overview","driver","站场队伍",!personal)}${btn("overview","personal","个人输出",personal)}</div>
   <p class="footnote">主榜除胡桃共 1,698 档。${personal?"按角色统计个人 DPS 涨跌中位数，含后台。":"按站场角色统计全队 DPS 涨跌中位数。"}</p>
   ${table(["角色","4 金","12 金","24 金","全档"],rows,"summaryTable")}`;
  if($("dialog").open){$("content").innerHTML=out;$("content").scrollTop=0;}
  else dialog("角色汇总",out);
}
function help(){
  dialog("数据说明",`<div class="prose">
  <h3>这份对比覆盖哪些数据</h3><p>2026 年 12 月 28 日复测。公开 120 秒首命优惠主榜共 53 队 1,861 档，采用 7.3.50 公开索引中的最新配置。队伍对比包含 49 队 1,698 档，胡桃 4 队 163 档单独展示。榜单修订号 1797256925479。</p>
  <h3>怎样计算涨跌</h3><p>V1 和 V3 分别采用 7.3.50 与 7.3.52 的启玄相关实现，其他机制共用同一套模拟器。每档保持配装和动作条件相同，实际触发次数可能变化。历史分数仅供核对。涨跌幅为（V3 复测 − V1 复测）÷ V1 复测。全档中位数按每个队伍和金数的组合等权计算。</p>
  <p>单目标 120 秒，100 级、10% 抗性，每 6 秒回 1 点能量。4 金及胡桃各档每版 256 场，主榜其他档每版 128 场。两版使用相同的一批随机种子。个人伤害包含队友增益。</p>
  <h3>怎样看误差</h3><p>± 表示两版每场 DPS 差值的 95% 区间半宽，按配对差样本标准差 × 1.96 ÷ √场数估计。区间完全位于零上方或下方，标为明确提升或下降。* 表示区间含零。显示数字有舍入，各项差值由原始数值计算。</p>
  <h3>怎样看胡桃的建议</h3><p>所有配置均至少一命。先测试 20 组起手及原手法，再试后续普重、取消、下落和收尾。各阶段独立筛选后，用另外 256 场复核，超过 95% 半宽才建议换手法。逐档结果未做多重比较校正，无法保证全局最优。</p>
  <p>胡桃列表与趋势图均对比 V3 建议手法与 V1 原手法，详情另列同手法对比。A 为普攻，Z 为重击，闪/跳优先冲刺取消，条件不足时跳跃。4 金云中备选收益的区间包含零，建议保留原手法。</p>
  <h3>本地数据</h3><p>导出筛选会保存当前筛选的全部页。个人明细会保存当前筛选范围的四人数据。原始脚本保留发布时的迭代数，复跑时请按页面的复测场数和起始种子设置。专项测试独立统计。</p></div>`);
}
function download(text,filename,type="text/plain"){
  const blob=new Blob([text],{type:type+";charset=utf-8"});
  const a=document.createElement("a");
  a.href=URL.createObjectURL(blob);a.download=filename;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),10000);
}
function exportCsv(mode){
  let name=({main:"points",hu:"hutao",xiao:"extra-xiao",yan:"extra-yanfei"})[current()];
  if(mode==="people")name=tab==="extra"?"extra-members":"members";
  const data=mode==="people"?filtered.flatMap(r=>r.list):filtered.map(r=>isHu()?r.h:r.row);
  const encode=x=>'"'+String(x).replaceAll('"','""')+'"';
  const doc=[D.files[name][0],...data].map(r=>r.map(encode).join(",")).join("\r\n");
  download("\ufeff"+doc+"\r\n","kirara-"+name+"-"+data.length+".csv","text/csv");
}
let file;
function scriptView(kind){
  const r=selected, use=kind==="advice",path=use?r.h[51]:r.path;
  file={text:D.scripts[path].map(i=>D.lines[i]).join("\n"),name:path.replaceAll("/","-")};
  dialog(r.title+" · "+(use?"建议脚本":"原始脚本"),`<div class="context">${r.plan?"4 金 · 方案 "+r.plan:r.type==="chong"?"固定队":r.g+" 金"}　复测 ${r.n} 场　起始种子 ${r.seed}</div>
    <div class="filebar"><button data-dl class="primary">${icon("download")} 下载 TXT</button><button data-copy class="outline">复制脚本</button></div>
    <pre tabindex="0" id="config">${esc(file.text)}</pre>`);
}
async function copy(btn){
  try{await navigator.clipboard.writeText(file.text);btn.textContent="已复制";}
  catch{
    const sel=window.getSelection();const range=document.createRange();range.selectNodeContents($("config"));
    sel.removeAllRanges();sel.addRange(range);
    btn.textContent=document.execCommand("copy")?"已复制":"已选中，请手动复制";
  }
}
function jump(id){
  const row=set.find(x=>x.id===id);
  if(!row)return;
  const v=s();
  if(isBudget()&&v.budget!=="all")v.budget=String(row.g);
  if(!match(row))v.status="";
  if(!match(row))v.q="";
  v.id=row.id;
  v.page=Math.floor(set.filter(match).sort(sortRows).indexOf(row)/PAGE);
  filters();refresh();
}
function view(which){
  tab=which;renderPage();
  window.scrollTo({top:0});
}
function action(e){
  const button=e.target.closest("button");if(!button||button.disabled)return;
  const d=button.dataset;
  if("tab" in d)return view(d.tab);
  if("median" in d)return overview();
  if("overview" in d)return overview(d.overview);
  if("help" in d)return help();
  if("close" in d)return $("dialog").close();
  if("kit" in d){kitGroup=d.kit;kits();return;}
  if("extra" in d){extra=d.extra;renderPage();return;}
  if("export" in d)return exportCsv(d.export);
  if("script" in d)return scriptView(d.script);
  if("copy" in d)return copy(button);
  if("dl" in d)return download(file.text,file.name);
  if("reset" in d){states[current()]={...fresh(),...(current()==="yan"?{status:"pick",order:"dps"}:{})};renderPage();return;}
  if("back" in d){$("ranking").scrollIntoView();return;}
  if("budget" in d){s().budget=d.budget;s().id="";filters();refresh(true);return;}
  if("page" in d){s().page+=+d.page;refresh();$("ranking").scrollIntoView();return;}
  if("id" in d){
    s().id=d.id;selected=filtered.find(r=>r.id===d.id);
    document.querySelectorAll(".item").forEach(x=>{const on=x.dataset.id===d.id;x.classList.toggle("active",on);x.setAttribute("aria-pressed",on);});
    detail();
    if(matchMedia("(max-width:920px)").matches){$("detail").scrollIntoView();$("detail").focus({preventScroll:true});}
    return;
  }
  if("step" in d){
    const rows=sortedGroups[current()+"-"+selected.k];
    return jump(rows[rows.indexOf(selected)+Number(d.step)].id);
  }
}
document.addEventListener("click",action);
document.addEventListener("input",e=>{
  if(e.target.type==="search"){s().q=e.target.value;s().id="";refresh(true);}
});
document.addEventListener("change",e=>{
  const el=e.target,d=el.dataset;
  if("jump" in d)return jump(el.value);
  if(!d.field)return;
  const v=s();
  if(d.field==="page"){v.page=Number(el.value);refresh();$("ranking").scrollIntoView();return;}
  v[d.field]=el.value;v.id="";
  if(d.field==="budget")filters();
  refresh(true);
});
let raf;
window.addEventListener("resize",()=>{
  if(!selected||!isBudget()||$("detail").hidden)return;
  cancelAnimationFrame(raf);raf=requestAnimationFrame(trend);
});
$("dialog").addEventListener("click",e=>{if(e.target===$("dialog"))$("dialog").close();});
renderPage();
