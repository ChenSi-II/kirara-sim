'use strict';
// All selectors lock on 4 / 16 / 64 pilot seeds. Only 512 fresh outcomes
// are displayed. A comparison is never a source of proposals for the board.
const tempoStudy=(function tempoPanel(){
const arms=['timed','untimed','prior','random','evolution','extra'];
const raw=['timedFirst','untimedFirst','priorFirst'];
const methods=['parent',...arms,...raw];
const tags={parent:'首轮方案',timed:'联合网络',untimed:'屏蔽时间',prior:'两网合分',random:'随机抽取',
  evolution:'常规进化',extra:'加量进化',timedFirst:'联合网络首选',untimedFirst:'屏蔽时间首选',priorFirst:'合分首选'};
const pairs=['timed-untimed','timed-prior','timed-random','timed-evolution','timed-extra','timedFirst-untimedFirst',
  'timedFirst-priorFirst','timed-timedFirst','untimed-prior','untimed-evolution','prior-evolution',...[...arms,...raw].map(k=>k+'-parent')];
const mainPair='timed-extra';
const names={same:'同一方案',uncertain:'波动内',up:'提高',down:'降低'};
const fixed=(x,n=2)=>Number(x.toFixed(n)).toLocaleString('zh-CN');
const direction=([delta,half])=>delta>half?'up':delta< -half?'down':'uncertain';
const signedRatio=x=>sign(x)+(x*100).toFixed(3)+'%';
const title=name=>name.split('-').map(k=>tags[k]).join(' 比 ');
const verdict=x=>x==='up'?'gain':x==='down'?'loss':'flat';
function summarize(rows,key){
  const items=rows.map(p=>p.pairs[key]);
  const arr=items.map(v=>v[2]).sort((a,b)=>a-b),n=arr.length;
  if(!n)return null;
  return {count:n,median:(arr[(n-1)>>1]+arr[n>>1])*.5,average:arr.reduce((x,y)=>x+y,0)/n,
    ...Object.fromEntries(Object.keys(names).map(k=>[k,items.filter(v=>v[3]===k).length]))};
}
function valid(d,meta,roster){
  if(!d||d.version!=='joint-compare-1'||d.engine!==meta.engine||d.seedSpace!==meta.seedSpace||d.pilot!==false||
     d.n!==512||d.bank!==2048||d.cost!==608||d.stages?.join()!=='4,16,64,512'||d.width!==64||d.next!==10||d.last!==3||
     d.replayed<4||d.fit?.rows!==543744||d.fit.params!==22486||d.fit.clock!==31||d.fit.width!==328||d.fit.epochs!==12||d.fit.replicas!==2||
     d.points?.length!==48||d.teams?.length!==7||new Set(d.teams).size!==7||
     !d.teams.every(k=>roster[k]?.names?.[0]==='yanfei'&&roster[k].names.includes('nicole')))return false;
  const left=new Set();
  for(const k of d.teams)for(let j=roster[k].min;j<=roster[k].max;j+=5)left.add(k+'/'+j);
  if(left.size!==48)return false;
  for(const p of d.points){
    if(!left.delete(p.team+'/'+p.gold)||!Number.isSafeInteger(p.seed)||!Number.isSafeInteger(p.samples)||p.samples<1||p.samples>p.nominal||
       p.nominal!==p.observation+d.cost*arms.length+p.extra*4+d.n*methods.length||
       !Number.isInteger(p.observation)||p.observation<264||p.observation>360||p.extra!==Math.ceil(p.observation/4)||
       !arms.every(k=>p.screens[k]?.join()===[d.width+(k==='extra'?p.extra:0),10,3].join()&&Number.isInteger(p.overlap[k])&&
         p.overlap[k]>=0&&p.overlap[k]<=63)||p.overlap.timed!==63||
       !methods.every(k=>Number.isInteger(p.choices[k])&&p.outcomes[p.choices[k]])||
       new Set(methods.map(k=>p.choices[k])).size!==p.outcomes.length||p.choices.parent!==0||
       new Set(p.outcomes.map(v=>v.script)).size!==p.outcomes.length)return false;
    for(const r of p.outcomes)if(!(r.mean>0&&r.driver>0&&r.driver<=r.mean&&r.vape>=0&&r.charges>0&&r.vape<=r.charges&&r.charges<=r.hits&&
          r.double>=0&&r.double<=r.q&&r.members?.length===4&&r.members.every(b=>d.gear[b[1]]&&d.sets[b[3]])&&
          r.rotation?.length>=6&&r.order?.length>=4&&new Set(r.order).size===4&&r.order.every(i=>Number.isInteger(i)&&i>=0&&i<4)&&typeof r.field==='string'&&r.field.length>0&&/^[a-f0-9]{32}$/.test(r.script)))return false;
    for(const key of pairs){
      const [a,b]=key.split('-').map(k=>p.outcomes[p.choices[k]]);
      const v=p.pairs[key];
      if(!v||v.length!==4||!v.slice(0,3).every(Number.isFinite)||v[1]<0||
         Math.abs(a.mean-b.mean-v[0])>.003||Math.abs(a.mean/b.mean-1-v[2])>1e-7||
         (a===b?v.slice(0,3).some(x=>x!==0)||v[3]!=='same':direction(v)!==v[3]))return false;
    }
  }
  return !left.size&&d.samples===d.points.reduce((s,v)=>s+v.samples,0)&&pairs.every(key=>{
    const r=summarize(d.points,key);
    return Object.keys(r).every(k=>Number.isFinite(d.summary[key]?.[k])&&Math.abs(d.summary[key][k]-r[k])<1e-8);
  });
}
function link(key=''){
  return enabled('tempo')?`<button class="learnLink studyLink" data-tempo="${key}"><span>${icon('chart',15)}联合网络 · 留出对照</span><b>48 档 ${icon('right',14)}</b></button>`:'';
}
function selected(d,key,pick){
  const rows=d.points.filter(p=>!pick||p.team===pick);
  return [...rows].sort((a,b)=>a.team===b.team?a.gold-b.gold:d.teams.indexOf(a.team)-d.teams.indexOf(b.team));
}

function overview(d,list,key){
  const q=summarize(list,key),[a,b]=key.split('-');
  const wins=Object.keys(names);
  const avgCandidates=list.reduce((s,p)=>s+p.extra,0)/list.length;
  const spent=b==='extra'?'常规进化额外获得平均 '+fixed(avgCandidates,1)+' 套初测，补回读取队伍属性的模拟开销。':
      a.endsWith('First')||b.endsWith('First')?'标为「首选」时，直接取模型排第一的改动，其余策略含模拟器复筛。':
      b==='parent'?'基线为首轮搜索结束时的首选。此次重新用相同的 512 个种子测量。':
      b==='untimed'?'同一批配装和手法，训练数据、模型大小和初始权重相同。屏蔽时间的版本去掉了 31 项时间和命中信息。':
      b==='random'?'同一批候选中，随机组保留原案，其他 63 套随机选取。':
      b==='prior'?'合分组把旧的动作与配装网络分数相加，两组在相同的候选中选择。':
      '两组各用 608 场筛选，常规进化分代生成候选。另可对比加量进化。';
  return `<section class="gearOverview"><b>${title(key)} · ${q.count} 档</b>
    <div><strong class="${q.median>0?'gain':q.median<0?'loss':''}">${signedRatio(q.median)}</strong><small>中位变化</small></div>
    <span>平均 ${signedRatio(q.average)} · 每个金档权重相同</span>
    <div class="tStatTrack" aria-hidden="true">${wins.map(k=>`<i class="${k}" style="width:${q[k]*100/q.count}%"></i>`).join('')}</div>
    <div class="tNumbers">${wins.map(k=>`<span>${names[k]} <b class="${verdict(k)}">${q[k]}</b></span>`).join('')}</div></section>
    <p>${spent}</p>`;
}
function readable(x,t){
  return x.order.map(k=>nameOf(t.names[k])).join(' → ');
}
function arm(d,p,k){
  const v=p.outcomes[p.choices[k]],t=teams[p.team];
  return `<div class="tArm"><div class="split"><b>${tags[k]}</b><strong>${fmt(v.mean)} DPS</strong></div>
    ${v.members.map(([cons,w,r,set,mains,rolls,lvl],i)=>`<div class="tUnit"><b>${safe(nameOf(t.names[i]))} ${cons} 命</b>
      <span>${safe(d.gear[w])} <b>精 ${r}</b></span>
      <small>${lvl} 级 · ${safe(d.sets[set])} · ${mains.map(id=>safe(stats[id]||id)).join(' / ')}</small>
      <small>${rolls.map(([id,n])=>safe(stats[id]||id)+n).join(' · ')}</small></div>`).join('')}
    <p>${safe(readable(v,t))}</p><p>${safe(v.field)}</p>
    <details class="armMethod"><summary>动作编码与脚本摘要</summary>
      <p>${v.rotation.join(' · ')}</p><code>${v.script}</code></details></div>`;
}
function changeList(a,b,t){
  const same=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
  const lines=[];
  if(!same(a.rotation,b.rotation))lines.push('出招或切人顺序');
  for(const [i,unit] of a.members.entries()){
    const desc=[];
    const labels=['命座','武器','精炼','套装','主词条','副词条','等级'];
    for(const [j,k] of labels.entries())if(!same(unit[j],b.members[i][j]))desc.push(k);
    if(desc.length)lines.push(nameOf(t.names[i])+'的'+desc.join('、'));
  }
  return lines.join('，');
}
function detail(d,p,key){
  const [a,b]=key.split('-'),[delta,half,change,status]=p.pairs[key];
  const t=teams[p.team],x=p.outcomes[p.choices[a]],y=p.outcomes[p.choices[b]];
  const line=(s,fn)=>`<div class="clockTriple"><span>${s}</span><b>${fn(y)}</b><b>${fn(x)}</b></div>`;
  const same=!!(x===y);
  return `<div class="tDetail">
    <div class="split"><b>${safe(t.title.split(' · ').at(-1))} · ${p.gold} 金</b><b class="${verdict(status)}">${names[status]} ${signedRatio(change)}</b></div>
    <p>${tags[b]} → ${tags[a]}，相差 ${signed(delta)} ± ${fmt(half)} DPS。</p>
    <div class="clockRows">${line('每场平均',v=>v===x&&v===y?'相同':v===x?tags[a]:tags[b])}
      ${line('团队 DPS',v=>fmt(v.mean))}${line('烟绯 DPS',v=>fmt(v.driver))}
      ${line('重击命中',v=>fixed(v.hits/d.n))}${line('重击蒸发率',v=>pct(v.vape/v.charges))}
      ${line('Q 次数',v=>fixed(v.q/d.n))}${line('Q 内双 E',v=>fixed(v.double/d.n))}</div>
    ${same?'<p>两组最终选中相同脚本，复测只运行一遍。</p>':`<p class="tDiff"><b>改动项</b>　${safe(changeList(x,y,t))}</p>`}
    ${arm(d,p,a)}${same?'':arm(d,p,b)}
    <p>${fmt(p.samples)} 个不同的脚本与种子组合。复测种子从 ${p.seed} 起。${p.overlap[b]!=null&&a==='timed'?'联合网络首轮挑出的 63 个挑战者中，有 '+p.overlap[b]+' 个也被对照组选中。':''}</p>
    <button class="learnLink" data-result="${p.team}" data-g="${p.gold}"><span>查看本档主榜</span>${icon('right',14)}</button></div>`;
}
function sheet(d,rows,key){
  const lines=[['队伍','金数','对照','策略','均值','烟绯DPS','场均重击命中','重击蒸发率','场均Q','Q内双E次数','相差DPS','配对半宽','变化率','判定',
    '画像场数','本组筛选场数','验证场数','起始种子','队员','等级','命座','武器','精炼','圣遗物','主属性','副词条','手法','动作','脚本摘要']];
  for(const p of rows){
    const [x,h,r,s]=p.pairs[key];
    for(const m of key.split('-')){
      const v=p.outcomes[p.choices[m]];
      const cost=arms.includes(m)?d.cost+(m==='extra'?p.extra*4:0):0;
      const observations=['parent','evolution','extra'].includes(m)?0:p.observation;
      v.members.forEach(([cons,w,ref,set,mains,rolls,lvl],i)=>lines.push([teams[p.team].title,p.gold,title(key),tags[m],
         v.mean,v.driver,v.hits/d.n,v.vape/v.charges,v.q/d.n,v.double/d.n,x,h,r,names[s],observations,cost,d.n,
         p.seed,nameOf(teams[p.team].names[i]),lvl,cons,d.gear[w],ref,d.sets[set],mains.map(k=>stats[k]||k).join(' / '),
         rolls.map(([k,n])=>(stats[k]||k)+n).join(' / '),v.field,v.rotation.join(' '),v.script]));
    }
  }
  return lines;
}

function about(d){
 return `<details class="armMethod"><summary>怎样比较搜索效率</summary>
   <p>七队每五档留一档，共 48 档。这些档位没有参与手法、配装或联合网络的拟合。每项实验都从同档已锁定的第一轮首选出发，父案参与后续筛选。</p>
   <p>两个版本各用 ${d.fit.replicas} 个副本。每个网络 ${fmt(d.fit.params)} 个参数、${d.fit.width} 个输入，训练 ${d.fit.epochs} 轮。复用首轮 177 档的 ${fmt(d.fit.rows)} 套初测，按同档、同父案进行排序训练。预测只看改动前能观察到的情况。</p>
   <p>联合、屏蔽时间、两网合分、随机共用 ${fmt(d.bank)} 个去重脚本，每组保留原案并挑 63 个挑战者。时间对照屏蔽显式的 31 项输入，但两组都可从动作和其他特征推断节奏。常规进化从同一原案出发，分八代产生 64 套。</p>
   <p>各组先测 64 × 4 场，再测 10 × 16 场，最后 3 × 64 场，合计 608 场。加量进化还在初测中获得相当于采集画像的场次。这里按模拟场数衡量开销，未折算训练、推理、脚本生成和重复读取同一批结果的时间。</p>
   <p>筛选结束后锁定，再换 512 个相同种子配对复测。另评估网络未经复筛的第一名。± 是配对差值约 95% 区间半宽，未做多重比较校正。同一脚本按种子复用，重击蒸发率只计满足附着条件的命中。总计 ${fmt(d.samples)} 场。所有对照结果独立于主榜。</p>
 </details>`;
}
async function open(initial='',compare=mainPair,budget=0){
 if(!enabled('tempo'))return;
 dialog('联合网络 · 留出对照','<div id="tempoBox" class="loading">正在核对 48 档复测…</div>');
 const box=$('#tempoBox');
 try{
   const d=await getJSON('tempo',index.meta.seedSpace);
   if(!valid(d,index.meta,teams))throw Error('incorrect comparison');
   if(!box.isConnected)return;
   let team=d.teams.includes(initial)?initial:'';
   let key=pairs.includes(compare)?compare:mainPair;
   let goods=Number(budget)||0,rows=[],focus=0,selectedTeam=team;
   const render=()=>{
     rows=selected(d,key,team);
     focus=goods?Math.max(0,rows.findIndex(p=>p.gold===goods&&(team||p.team===selectedTeam))):0;
     const current=rows[focus];
     box.className='tStudy';
     box.innerHTML=`<div class="split"><small>七队 · 每档配对 512 场</small>
      <button class="textbtn" data-tempo-share>${icon('share',15)} 分享</button></div>
      <div class="tempoFilters"><select id="tempoParty" aria-label="对照队伍"><option value="">全七队</option>
      ${d.teams.map(k=>`<option value="${k}" ${team===k?'selected':''}>${safe(teams[k].title.split(' · ').at(-1))}</option>`).join('')}</select>
      <select id="tempoPair" aria-label="比较策略">${pairs.map(k=>`<option value="${k}" ${key===k?'selected':''}>${title(k)}</option>`).join('')}</select></div>
      ${overview(d,rows,key)}
      <div class="tHeaders"><b>逐档复测</b><button class="textbtn" data-tempo-file>${icon('download',14)} 表格</button></div>
      <div class="tAll" role="group" aria-label="各金档的变化">${rows.map((p,j)=>{
        const pair=p.pairs[key];
        return `<button data-tempo-cell="${j}" aria-pressed="${j===focus}" class="${pair[3]}">
          <span>${team?'':safe(teams[p.team].title.split(' · ').at(-1))+' '}${p.gold} 金</span>
          <b>${pair[3]==='same'?'相同':sign(pair[2])+(pair[2]*100).toFixed(2)+'%'}</b></button>`;
      }).join('')}</div>
      <p>点金档查看两套方案。灰色表示同脚本，浅米色表示差异在抽样波动内。</p>
      <div id="tempoFocus">${detail(d,current,key)}</div>${about(d)}`;
     $('#dialogbody').scrollTop=0;
     if(goods&&current.gold===goods)$('#tempoFocus').scrollIntoView({block:'start'});
   };
   box.addEventListener('change',e=>{
     if(e.target.id==='tempoParty'){team=e.target.value;goods=0;render()}
     if(e.target.id==='tempoPair'){key=e.target.value;render()}
   });
   box.addEventListener('click',e=>{
     const el=e.target.closest('button')?.dataset;
     if(!el)return;
     if(el.tempoFile!=null)saveWeaponSheet('kirara-joint-network-'+(team||'seven')+'-'+key+'.csv',sheet(d,rows,key));
     if(el.tempoCell!=null){
       focus=+el.tempoCell;goods=rows[focus].gold;selectedTeam=rows[focus].team;
       for(const b of $$('[data-tempo-cell]',box))b.setAttribute('aria-pressed',String(+b.dataset.tempoCell===focus));
       $('#tempoFocus').innerHTML=detail(d,rows[focus],key);
       $('#tempoFocus').scrollIntoView({block:'start'});
     }
     if(el.tempoShare!=null){
       const at=rows[focus],url=new URLSearchParams({jointModel:key});
       if(team||goods)url.set('unit',at.team);
       if(goods)url.set('budget',at.gold);
       copy(home()+'?'+url);
     }
   });
   render();
 }catch{
   if(box.isConnected)box.innerHTML='<p>暂时无法核对 48 档对照。</p><button class="textbtn" data-tempo>重新读取</button>';
 }
}
return {link,open,valid,summarize,sheet,selected,pairs,methods,changeList,detail};
})();
