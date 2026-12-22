'use strict';
// Public assets are loaded on demand. The compact heartbeat is enough
// to distinguish a new verification batch from a change to the main board.
const partyFrontier=(function frontier(){
// Only the original four totals are needed in the heartbeat. The extra
// contrast reuses the two existing locks at their 72 common budgets.
const order=['guided-original','polish-original','polish-guided','guided-tune','polish-tune'];
const methods={guided:'画像搜索',tune:'旧版深搜',original:'第三轮',polish:'跨档复选'};
const labels=['提升','同案','波动内','下降'];
const marks=['up','same','uncertain','down'];
const title=k=>teams[k].title.split(' · ').at(-1);
const times=(n,total)=>Number((n/total).toFixed(2)).toLocaleString('zh-CN');
const ratio=(a,b)=>b?ratioText(a,b):'—';
const integers=(...vs)=>vs.every(v=>Number.isSafeInteger(v)&&v>=0);
const text=s=>stats[s]||({'pyro%':'火伤','hydro%':'水伤','anemo%':'风伤','cryo%':'冰伤'}[s])||s;
const mains=b=>b[4].map(text).join(' / ');
const rolls=b=>b[5].map(([k,n])=>text(k)+' '+n).join(' · ');
const pairName=key=>key.split('-').map(k=>methods[k]).join(' / ');
const validBuild=(d,m)=>m?.length===7&&integers(m[0],m[2])&&m[0]<=6&&m[2]>0&&m[2]<=5&&
  typeof d.gear[m[1]]==='string'&&typeof d.sets[m[3]]==='string'&&m[4].length===3&&
  m[5].length>=1&&m[5].every(([k,n])=>typeof k==='string'&&integers(n)&&n>=1)&&[90,100].includes(m[6]);
function digest(x){
  if(!x||!integers(x.at,x.samples)||!Array.isArray(x.counts)||x.counts.length!==4||
     !x.counts.every(v=>Array.isArray(v)&&v.length===5&&integers(...v)&&v[0]<=225&&v[0]===v[1]+v[2]+v[3]+v[4]))return null;
  const [a,b,c,d]=x.counts.map(t=>t[0]);
  if(!a||a<b||b!==c||d>Math.min(72,a)||x.samples!==384*(2*a+b+d))return null;
  return x;
}
function changes(cur,prev){
  if(!digest(cur)||!digest(prev)||cur.at<=prev.at)return null;
  const values=cur.counts.map((r,i)=>r.map((n,j)=>n-prev.counts[i][j]));
  if(!integers(...values.flat())||!values[0][0]&&!values[1][0])return null;
  return {after:prev.at,through:cur.at,values,n:values[0][0]+values[1][0],up:values[0][1]+values[1][1]};
}
function memory(now,old){
  const a=digest(old?.joint),b=digest(old?.jointPrior);
  if(!digest(now)||a&&a.at>now.at)return {joint:a,jointPrior:b};
  return {joint:now,jointPrior:changes(now,a)?a:changes(now,b)?b:null};
}
function windowFor(current,prior){
  const fresh=changes(current,prior?.joint);
  if(fresh)return {...fresh,fresh:true};
  const prev=changes(current,prior?.jointPrior);
  return prev?{...prev,fresh:false}:null;
}
const counts=(doc)=>order.slice(0,4).map(k=>{
  const s=doc.summary[k];
  return s?[s.count,...marks.map(t=>s[t])]:[0,0,0,0,0];
});
const snapshot=doc=>digest({at:doc.at,samples:doc.samples,counts:counts(doc)});
const filtered=(d,key,period=null,k='')=>d.points.filter(x=>{
  if((k&&x.team!==k)||!x.pairs[key])return false;
  if(!period)return true;
  const at=Math.max(...key.split('-').map(m=>x.arms[m].at));
  return at>period.after&&at<=period.through;
});
function valid(d,meta,roster){
  if(!d||d.version!=='joint-sense-1'||d.n!==384||d.engine!==meta.engine||d.seedSpace!==meta.seedSpace||
    !/^[a-f0-9]{64}$/.test(d.model)||!['guided','polish'].includes(d.part)||!(d.costPerPoint>0)||!(d.replay>=4)||
    !Array.isArray(d.points)||!d.summary||!snapshot(d))return false;
  const seen=new Set();
  let sum=0;
  for(const t of d.points){
    const u=roster[t.team],id=t.team+'-'+t.gold,kinds=Object.keys(t.arms);
    if(!u||u.names[0]!=='yanfei'||!u.names.includes('nicole')||t.gold<u.min||t.gold>u.max||seen.has(id)||
      !integers(t.gold,t.at,t.samples,t.seed)||t.at>d.at||t.samples!==kinds.length*d.n||
      !kinds.includes('guided')||!kinds.includes('original')||
      kinds.includes('tune')!==['oracle','prism'].includes(t.team)||d.part==='guided'&&kinds.includes('polish'))return false;
    seen.add(id);sum+=t.samples;
    for(const name of kinds){
      const q=t.arms[name];
      if(!methods[name]||!(q.mean>0&&q.driver>0&&q.driver<=q.mean)||!integers(q.at,q.completed,q.full,q.charges,q.e,q.q,
        q.double,q.success,q.eligible,q.follow,q.vape,q.cost,q.width,q.extra)||q.at>t.at||q.completed>q.at||
        q.full>q.charges||q.double>q.q||q.vape>q.follow||q.follow>q.double||q.success>q.eligible||q.eligible>q.charges||
        q.extra>q.cost||q.width>q.cost||!q.field||!Array.isArray(q.order)||!q.order.every(i=>integers(i)&&i<4)||
        q.equipment?.length!==4||!q.equipment.every((m,i)=>validBuild(d,m)&&q.members[i].join()===[m[0],m[1],m[2],m[6]].join())||
        !/^[a-f0-9]{64}$/.test(q.script))return false;
    }
    for(const key of order){
      const [a,b]=key.split('-').map(k=>t.arms[k]);
      if(!a||!b){if(t.pairs[key])return false;continue}
      const [delta,h,r,v]=t.pairs[key]||[];
      if(![delta,h,r].every(Number.isFinite)||h<0||Math.abs(a.mean-b.mean-delta)>.003||
        Math.abs(a.mean/b.mean-1-r)>1e-6||
        v!==(a.script===b.script?'same':delta>h?'up':delta<-h?'down':'uncertain'))return false;
    }
  }
  return sum===d.samples&&order.every(key=>{
    const rows=filtered(d,key),s=d.summary[key];
    if(!rows.length)return !s;
    const r=partyStudy.summary(rows,key);
    return s&&s.count===r.count&&marks.every(k=>r[k]===s[k])&&Math.abs(s.median-r.median)<1e-8;
  });
}
// The landing page needs means and intervals, not hundreds of equipment sheets.
const slots=['original','tune','guided','polish'];
let brief=null,waiting=0;
function inspectBrief(d,x,meta,roster){
  if(!digest(x)||d?.version!=='joint-summary-1'||!d.summary||!Array.isArray(d.rows)||
     d.seedSpace!==meta.seedSpace||d.engine!==meta.engine||d.n!==384||d.at!==x.at||d.samples!==x.samples||
     d.rows.length!==x.counts[0][0]||JSON.stringify(counts(d))!==JSON.stringify(x.counts))return null;
  const map=new Map(),groups=Object.fromEntries(order.map(k=>[k,[]]));
  for(const row of d.rows){
    const [team,g,third,old,first,second,pairs]=row,s=roster[team],id=team+'/'+g;
    if(!s||s.names[0]!=='yanfei'||!s.names.includes('nicole')||!integers(g)||g<s.min||g>s.max||
       map.has(id)||row.length!==7||!pairs||!(third>0&&first>0)||(old!=null)!==['oracle','prism'].includes(team)||
       !row.slice(2,6).every(v=>v===null||Number.isFinite(v)&&v>0))return null;
    const means={original:third,tune:old,guided:first,polish:second};
    for(const tag of order){
      const [v,w]=tag.split('-').map(k=>means[k]);
      if(v==null||w==null){if(pairs[tag])return null;continue}
      const [change,half,pct,verdict]=pairs[tag]||[];
      if(![change,half,pct].every(Number.isFinite)||half<0||Math.abs(v-w-change)>.002||
         Math.abs(v/w-1-pct)>.000001||!marks.includes(verdict))return null;
      if(verdict==='same'?change!==0||half!==0:verdict!==(change>half?'up':change< -half?'down':'uncertain'))return null;
      groups[tag].push({pairs});
    }
    map.set(id,{means,pairs});
  }
  for(const tag of order){
    const list=groups[tag],summary=d.summary[tag];
    if(!list.length){if(summary)return null;continue}
    const verified=partyStudy.summary(list,tag);
    if(!summary||summary.count!==list.length||!marks.every(k=>summary[k]===verified[k])||
       !Number.isFinite(summary.median)||Math.abs(verified.median-summary.median)>1e-8)return null;
  }
  return {at:d.at,samples:d.samples,map,summary:d.summary};
}
function briefRatio(value,places=2){
  return sign(value)+(100*value).toFixed(places)+'%';
}
function headline(d){
  const stage=d.summary['polish-original']?'polish':'guided';
  const card=(key,title)=>{
    const s=d.summary[key];
    if(!s)return '';
    const tone=s.median>0?'gain':s.median<0?'loss':'';
    return `<button data-frontier="" data-front-pair="${key}"><span>${title}</span>
      <strong class="${tone}">${briefRatio(s.median,Math.abs(s.median)<.001?3:2)}</strong>
      <small>${s.up} 升 · ${s.down} 降 / ${s.count} 档</small></button>`;
  };
  return `<div class="briefBoth"><button class="briefIntro" data-frontier="" data-front-pair="${stage}-original">
    <b>${methods[stage]} · DPS 变化中位数</b><span>候选复测 ${icon('right',13)}</span></button>
    <div class="briefGains">${card(stage+'-original','比第三轮')}${card(stage+'-tune','比旧版深搜')}</div>
  </div>`;
}
function quick(d,team,g){
  const r=d?.map?.get(team+'/'+g);
  if(!r)return '';
  const {means,pairs}=r,stage=means.polish?'polish':'guided';
  const cells=slots.filter(k=>means[k]).map(k=>{
    const tag=k==='original'?stage+'-original':k==='tune'?stage+'-tune':k+'-original';
    return `<button data-frontier="${team}" data-front-gold="${g}" data-front-pair="${tag}"><span>${methods[k]}</span>
      <b>${fmt(means[k])}</b><small>${k==='original'?'参考':briefRatio(means[k]/means.original-1)}</small></button>`;
  });
  const against=means.tune?'tune':means.polish?'guided':'original',tag=stage+'-'+against;
  const [delta,h,ratio,test]=pairs[tag];
  return `<div class="briefLead"><b>候选复测 · 各 384 场</b><span>百分比相对第三轮</span></div>
    <div class="briefCells">${cells.join('')}</div>
    <button class="briefGap" data-frontier="${team}" data-front-gold="${g}" data-front-pair="${tag}">
       <span>${methods[stage]}比${methods[against]}</span><b class="${test==='up'?'gain':test==='down'?'loss':''}">
        ${test==='same'?'同一方案':signed(delta)+' ± '+fmt(h)} ${icon('right',13)}</b></button>
    <small>这里是同种子对照，与主榜分开计分。点数字看配置。</small>`;
}
function inline(doc){
  if(!enabled('joint')||doc.variant||doc.phase<2||!teams[doc.team]?.names?.includes('nicole'))return '';
  return `<div id="briefHere" data-unit="${doc.team}" data-gold="${doc.gold}">${quick(brief,doc.team,doc.gold)}</div>`;
}
async function refresh(state){
  const x=digest(state?.charge?.joint);
  if(!x||!enabled('joint')||waiting||brief?.at===x.at&&brief?.samples===x.samples)return;
  waiting=x.at;
  try{
    const data=await getJSON('joint-brief',x.at);
    const b=inspectBrief(data,x,index.meta,teams);
    if(!b||x.at!==workload?.charge?.joint?.at)return;
    brief=b;
    const here=$('#briefHere');
    if(here)here.innerHTML=quick(brief,here.dataset.unit,here.dataset.gold);
    refreshWork();
  }catch{/* The primary board and full report remain available on their own. */}
  finally{waiting=0}
}
function link(state,small=false,team='',gold=0){
  if(!enabled('joint'))return '';
  const x=digest(state?.charge?.joint),period=x&&windowFor(x,seqBaseline);
  const cl=small?'studyStrip':'learnLink studyLink';
  if(!x&&!team)return '';
  const result=small&&x&&x.at===brief?.at&&x.samples===brief.samples?headline(brief):'';
  if(!team&&period?.fresh){
    return `<button class="${cl}" data-frontier="recent"><span>${icon('rise',14)}离开后复测 ${period.n} 项</span><b>${period.up} 项提升 ${icon('right',13)}</b></button>`+result;
  }
  if(result)return result;
  const p=x?.counts?.[1]?.[0]?1:0,n=x?.counts[p]?.[0];
  const status=team?'查看对照':(p?'复选 ':'')+n+' / 225 档';
  return `<button class="${cl}" data-frontier="${team}" data-front-gold="${gold}"><span>${icon('chart',14)}第三版 · 候选复测</span><b>${status} ${icon('right',13)}</b></button>`;
}
function equipment(doc,team,before,other=null){
  return before.map((m,i)=>`<details class="gearUser"><summary>
    <span>${safe(nameOf(teams[team].names[i]))} <b>${m[0]} 命</b></span>
    <span>${safe(doc.gear[m[1]])} <b>精 ${m[2]}</b></span>${icon('down',13)}</summary>
    <div>${m[6]} 级 · ${safe(doc.sets[m[3]])}<br>${safe(mains(m))}<br>${safe(rolls(m))}${other&&JSON.stringify(other[i])!==JSON.stringify(m)?'<br>与对照的配置有差异':''}</div></details>`).join('');
}
function play(team,arm){
  return `<p class="playOrder">${arm.order.map(i=>safe(nameOf(teams[team].names[i]))).join(' → ')}</p><p>${safe(arm.field)}</p>`;
}
function armView(d,row,kind,other){
  const q=row.arms[kind],peer=row.arms[other],n=d.n;
  return `<section class="compareGear"><div class="split"><b>${methods[kind]}</b><b>${fmt(q.mean)} DPS</b></div>
    ${equipment(d,row.team,q.equipment,peer.equipment)}
    ${play(row.team,q)}
    <div class="matchFacts"><span>重击出手<b>${times(q.charges,n)} 次</b></span>
    <span>Q 内双 E<b>${ratio(q.double,q.q)}</b></span><span>重击蒸发<b>${ratio(q.success,q.eligible)}</b></span></div>
    <small>场均烟绯 ${fmt(q.driver)} DPS，Q ${times(q.q,n)} 次，E ${times(q.e,n)} 次。满印占出手 ${ratio(q.full,q.charges)}，第二次 E 后接重击的蒸发率 ${ratio(q.vape,q.follow)}。</small>
    ${q.width?`<small>初测 ${fmt(q.width)} 套，本轮搜索 ${fmt(q.cost)} 场${q.extra?'，含动态画像 '+fmt(q.extra)+' 场':''}。</small>`:''}
  </section>`;
}
function listing(d,rows,k,key,sel){
  const [a,b]=key.split('-');
  if(!k){
    const keys=[...new Set(rows.map(t=>t.team))];
    return `<div class="studyTable"><div class="studyItem heading"><span>队伍</span><span>提升 / 已测</span><span>中位数</span></div>
      ${keys.map(q=>{
        const v=partyStudy.summary(rows.filter(r=>r.team===q),key);
        return `<button class="studyItem" data-select-front="${q}"><div><b>${safe(title(q))}</b><small>${teams[q].names.slice(1,3).map(x=>safe(nameOf(x))).join(' · ')}</small></div>
          <span>${v.up} / ${v.count}</span><b class="${v.median>0?'gain':v.median<0?'loss':''}">${deltaPct(v.median)}</b>${icon('right',13)}</button>`;
      }).join('')}</div>`;
  }
  return `<div class="studyTable"><div class="studyItem heading"><span>金数</span><span>${methods[a]}</span><span>${methods[b]}</span><span>变化</span></div>
    ${rows.map(row=>{
      const [delta,h,r,v]=row.pairs[key];
      return `<details class="studyPoint" data-gold="${row.gold}" ${row.gold===sel?'open':''}><summary class="studyItem">
      <b>${row.gold} 金</b><span>${fmt(row.arms[a].mean)}</span><span>${fmt(row.arms[b].mean)}</span>
      <b class="${v==='up'?'gain':v==='down'?'loss':''}">${deltaPct(r)}<small>${labels[marks.indexOf(v)]}</small></b>${icon('down',13)}</summary>
      <div class="gearExpand"><p>${v==='same'?'两个方案脚本相同。':methods[a]+' 相对 '+methods[b]+' 的差值为 '+signed(delta)+' ± '+fmt(h)+' DPS。'}</p>
      ${armView(d,row,a,b)}${v==='same'?'':armView(d,row,b,a)}
      ${row.team==='oracle'&&row.gold===12?clockLink():''}
      <small>${d.n} 场共同种子 · 起始 ${row.seed} · ${stamp(Math.max(row.arms[a].at,row.arms[b].at))}</small>
      <button class="learnLink" data-result="${k}" data-g="${row.gold}"><span>查看该档主榜</span>${icon('right',14)}</button></div></details>`;
    }).join('')}</div>`;
}
function csv(d,rows,key){
  const head=['队伍','金数','对照','差值','95%半宽','变化率','结论','方案','DPS','烟绯DPS','初测套数','本轮场数','画像场数',
    '场均重击出手','场均满印','重击蒸发','可附着重击','双E次数','Q次数','手法','各案验证场次','种子','时间（北京）',
    '角色','命座','武器','精炼','等级','套装','主词条','副词条','链接'];
  const result=[head];
  for(const r of rows){
    const [delta,h,ratio,status]=r.pairs[key];
    for(const name of key.split('-')){
      const q=r.arms[name];
      q.equipment.forEach((m,i)=>result.push([teams[r.team].title,r.gold,pairName(key),delta,h,ratio,labels[marks.indexOf(status)],
        methods[name],q.mean,q.driver,q.width,q.cost,q.extra,q.charges/d.n,q.full/d.n,q.success,q.eligible,q.double,q.q,q.field,d.n,
        r.seed,stamp(q.at),nameOf(teams[r.team].names[i]),m[0],d.gear[m[1]],m[2],m[6],d.sets[m[3]],mains(m),rolls(m),
        home()+'?frontier='+key+'&unit='+r.team+'&budget='+r.gold]));
    }
  }
  return result;
}
function explanation(d,key){
  const earlier=key.includes('tune'),p=key.includes('polish');
  return `<p>${earlier?'旧版仅覆盖星谕、映雨。两版的搜索预算不同。':p?'复选允许借用已完成方案，重新模拟后再排序。':'同金对比第三轮，可同时换配装和手法。'}每案另测 ${d.n} 场。主榜单独终审。</p>
    <details class="armMethod"><summary>如何读这些结果</summary>
    <p>第三版初测每档 8,192 套，32 代。配装网络根据伤害构成与属性收益提名，动作模型排列逐段手法，还保留独立探索。旧版深搜初测每档 16,384 套。</p>
    ${p?'<p>跨档复选再实测 12,288 套，40 代。每档分四次读取实际回场时间、出手和命中情况，联合打分 32,768 套，另外检验先前未分配的有效词条。保留首轮首选和已有的旧版首选。复选与旧版深搜的对照只覆盖两版都有结果的档位。</p>':''}
    <p>搜索场数含每档刷新画像的开销。另有原始画像和配装训练，摊到 225 档约每档 ${fmt(d.costPerPoint)} 场。网络推理不计场数，动作训练与复测单列。</p>
    ${p?'<p>跨档复选以首轮结果为起点。这里显示各轮直接用掉的场数，比较总成本时也要算入首轮。复选使用联合、屏蔽时序和原网络的候选，无法从整轮增幅单独推断某个模型的贡献。</p>':''}
    <p>同队同金采用同一批新种子。第三轮在这里重新测算，均值会与主榜不同。升降按逐场差的 95% 区间判断，未做多重校正。同案表示脚本相同。比例以本次对照均值为准。</p>
    <p>重击出手按动作数统计。蒸发率的分母是命中且可附着的重击，轴末未命中的出手不计入。每档保留提升和退步结果，复测成绩不送回搜索器。</p>
    <p>累计独立验证 ${fmt(d.samples)} 场 · ${stamp(d.at)}。完成复测并通过校验后分批发布。</p>
    <button class="textbtn" data-check-progress>查看第二版原有对照 ${icon('right',13)}</button></details>`;
}
function summaryView(rows,key){
  const v=partyStudy.summary(rows,key);
  return `<section class="gearOverview"><b>${key.split('-').map(n=>methods[n]).join(' 相对 ')}</b>
    <div><strong class="${v.median>0?'gain':v.median<0?'loss':''}">${deltaPct(v.median)}</strong>
    <small>${v.count} 档变化中位数</small></div><div class="gearStack" aria-hidden="true">${marks.map(k=>`<i style="width:${100*v[k]/v.count}%"></i>`).join('')}</div>
    <div class="gearLegend">${marks.map((k,i)=>`<span>${labels[i]} <b>${v[k]}</b></span>`).join('')}</div></section>`;
}
async function open(team='',pair='',budget=0,since=false){
  if(!enabled('joint'))return;
  dialog('第三版 · 候选复测','<div id="frontier" class="loading">正在核对独立复测…</div>',true);
  const mount=$('#frontier');
  try{
    const d=await getJSON('joint',Date.now());
    if(!valid(d,index.meta,teams))throw Error('inconsistent joint comparison');
    if(!mount.isConnected)return;
    mount.className='';
    const range=windowFor(snapshot(d),seqBaseline);
    const available=order.filter(a=>d.summary[a]?.count);
    let recent=Boolean(since&&range),k=netTeams().includes(team)?team:'';
    let key=available.includes(pair)?pair:available.includes(order[1])&&(!recent||range.values[1][0])?order[1]:order[0];
    const current=()=>filtered(d,key,recent?range:null,k);
    let selected=Number(budget);
    function netTeams(){return [...new Set(d.points.map(x=>x.team))]}
    const draw=(focus=null)=>{
      const rows=current();
      const qs=[...new Set(filtered(d,key,recent?range:null).map(t=>t.team))];
      if(k&&!qs.includes(k))qs.unshift(k);
      const num=qs.length;
      mount.innerHTML=`<div class="gearPicker"><label>队伍<select id="frontTeam"><option value="">全部 ${num} 队</option>
        ${qs.map(t=>`<option value="${t}" ${k===t?'selected':''}>${safe(title(t))}</option>`).join('')}</select></label>
        <label>对照<select id="frontPair">${available.map(t=>`<option value="${t}" ${key===t?'selected':''}>${pairName(t)}</option>`).join('')}</select></label></div>
        ${range?`<div class="frontRange"><button aria-pressed="${!recent}" data-front-period="all">全部复测</button>
        <button aria-pressed="${recent}" data-front-period="recent">${range.fresh?'离开后新增':'上一批新增'} ${filtered(d,key,range,k).length} 档</button></div>`:''}
        ${recent?`<p>${stamp(range.after)} 后通过复测的金档</p>`:''}
        ${rows.length?summaryView(rows,key):'<p>这部分暂时没有完成复测的金档。</p>'}
        ${explanation(d,key)}
        ${k?`<button class="textbtn" data-select-front="">${icon('left',13)}全部队伍</button><p>${teams[k].names.map(n=>safe(nameOf(n))).join(' · ')}</p>`:''}
        ${k&&selected&&!rows.some(x=>x.gold===selected)?`<p>${selected} 金暂未收录在本组中。</p>`:''}
        ${rows.length?listing(d,rows,k,key,selected)+`<div class="gearFooter"><button class="textbtn" data-front-copy>${icon('share',14)}分享对照</button>
         <button class="textbtn" data-front-file>${icon('download',14)}导出 CSV</button></div>`:''}
        ${clockLink()}${gearStudyLink(k)}`;
      $('#dialogbody').scrollTop=0;
      if(focus)$(focus,mount)?.focus({preventScroll:true});
      if(selected&&k)$('#frontier .studyPoint[open]')?.scrollIntoView({block:'start'});
    };
    draw();
    mount.addEventListener('change',e=>{
      if(e.target.id==='frontTeam'){k=e.target.value;selected=0;draw('#frontTeam')}
      if(e.target.id==='frontPair'){
        selected=Number($('.studyPoint[open]',mount)?.dataset.gold)||0;
        key=e.target.value;
        if(!filtered(d,key).some(r=>r.team===k)){k='';selected=0}
        draw('#frontPair');
      }
    });
    mount.addEventListener('click',e=>{
      const b=e.target.closest('button')?.dataset;
      if(!b)return;
      if(b.selectFront!=null){k=b.selectFront;selected=0;draw()}
      if(b.frontPeriod!=null){recent=b.frontPeriod==='recent';selected=0;draw()}
      if(b.frontFile!=null)saveWeaponSheet('kirara-joint-'+(k||'all')+'-'+key+'.csv',csv(d,current(),key));
      if(b.frontCopy!=null){
        const g=$('.studyPoint[open]',mount)?.dataset.gold;
        copy(home()+'?frontier='+key+(k?'&unit='+k:'')+(g?'&budget='+g:''));
      }
    });
  }catch{
    if(mount.isConnected)mount.innerHTML='<p>暂时无法核对这些复测结果。</p><button class="textbtn" data-frontier="">重新读取</button>';
  }
}
function clockLink(small=false){
  return enabled('clock')?`<button class="${small?'studyStrip':'learnLink studyLink'}" data-played-clock><span>${icon('clock',14)}星谕 12 金 · 最后一轮</span><b>4 次重击差在哪 ${icon('right',13)}</b></button>`:'';
}
function validClock(d,meta){
  if(!d||d.version!=='played-clock-1'||d.engine!==meta.engine||d.seedSpace!==meta.seedSpace||
    d.n!==1024||d.team!=='oracle'||d.gold!==12||d.samples!==4096||d.first!=='guided'||d.second!=='tune'||
    !integers(d.seed,d.at)||!d.arms||!d.pairs)return false;
  for(const name of ['aa','ab','ba','bb']){
    const q=d.arms[name],m=q?.metrics;
    if(!q||!m||q.members?.length!==4||!q.members.every(b=>validBuild(d,b))||!(q.mean>m.personal&&m.personal>0)||
       JSON.stringify(q.members)!==JSON.stringify(d.arms[name[0]+'a'].members)||
       JSON.stringify(q.rotation)!==JSON.stringify(d.arms['a'+name[1]].rotation)||
       q.visits?.length!==6||!q.visits.every(v=>integers(v.start,v.normals,v.charges,v.hits,v.vape,v.appear,v.frames)&&v.appear===d.n&&v.vape<=v.hits)||
       !q.first?.length||q.first.reduce((s,t)=>s+t[3],0)!==7200||
       Object.values(q.inputs).reduce((s,x)=>s+x.frames,0)!==7200*d.n||
       m.charges!==q.inputs.charge.count||m.charges!==q.visits.reduce((s,v)=>s+v.charges,0)||
       m.hits!==q.visits.reduce((s,v)=>s+v.hits,0)||m.success!==q.visits.reduce((s,v)=>s+v.vape,0)||
       !(m.eligible<=m.hits&&m.success<=m.eligible&&m.doubleHit<=m.q))return false;
  }
  return ['ab-aa','bb-ba','ba-aa','bb-ab','bb-aa'].every(key=>{
    const [a,b]=key.split('-').map(x=>d.arms[x].mean);
    const p=d.pairs[key];
    return p&&p.mean===a&&Number.isFinite(p.delta)&&p.half>=0&&Math.abs(a-b-p.delta)<.003;
  });
}
const clockPairs={'bb-aa':'整套方案','ab-aa':'固定新版配装','bb-ba':'固定旧版配装','ba-aa':'固定新版手法','bb-ab':'固定旧版手法'};
const symbol={attack:'普攻',dash:'闪避',jump:'跳跃',skill:'E',burst:'Q',charge:'重击',allies:'队友',start:'起始',swap:'切人'};
const factors={aa:'新装 · 新手法',ab:'新装 · 旧手法',ba:'旧装 · 新手法',bb:'旧装 · 旧手法'};
function clockSheet(d){
  const out=[['方案','团队DPS','烟绯DPS','重击DPS','第几次站场','平均入场秒','平均动作秒','平均普攻','平均重击出手',
    '平均重击命中','平均重击蒸发','平均Q内重击命中','场均该段重击伤害','场次','起始种子','手法']];
  for(const [name,a] of Object.entries(d.arms)){
    a.visits.forEach((v,i)=>out.push([factors[name],a.mean,a.metrics.personal,a.breakdown.charged,i+1,v.start/d.n/60,
      v.frames/d.n/60,v.normals/d.n,v.charges/d.n,v.hits/d.n,v.vape/d.n,v.during/d.n,v.charged/d.n,d.n,d.seed,a.field]));
  }
  return out;
}
function axis(q,n,idx){
  const time=t=>(t/(n*60)).toFixed(2);
  return `<div class="playedAxis s${idx}" aria-hidden="true">${q.visits.map((v,i)=>`<i style="left:${v.start/n/72}%;width:${v.frames/n/72}%" title="${time(v.start)} 秒回场">${times(v.charges,n)}</i>`).join('')}</div>`;
}
function timeRows(d,q1,q2){
  const n=d.n, sec=v=>(v/(60*n)).toFixed(2);
  const stats=(caption,y,x)=>`<div class="clockTriple"><span>${caption}</span><span>${y}</span><span>${x}</span></div>`;
  return `<div class="clockRows">${stats('每场平均','基准','对照')}
    ${stats('最后入场',sec(q1.visits[5].start)+' 秒',sec(q2.visits[5].start)+' 秒')}
    ${stats('普攻次数',times(q1.inputs.attack.count,n),times(q2.inputs.attack.count,n))}
    ${stats('重击出手',times(q1.metrics.charges,n),times(q2.metrics.charges,n))}
    ${stats('重击命中',times(q1.metrics.hits,n),times(q2.metrics.hits,n))}
    ${stats('重击蒸发率',ratio(q1.metrics.success,q1.metrics.eligible),ratio(q2.metrics.success,q2.metrics.eligible))}
    ${stats('Q 内双 E',ratio(q1.metrics.doubleHit,q1.metrics.q),ratio(q2.metrics.doubleHit,q2.metrics.q))}
    ${stats('普攻 DPS',fmt(q1.breakdown.normal),fmt(q2.breakdown.normal))}
    ${stats('重击 DPS',fmt(q1.breakdown.charged),fmt(q2.breakdown.charged))}
    ${stats('烟绯 DPS',fmt(q1.metrics.personal),fmt(q2.metrics.personal))}</div>
    <details class="armMethod"><summary>时间花在哪些动作上</summary>
      <p>从动作输入到下一动作开始计时，包含等待与取消。队友列不含切人。轴末按 120 秒截断。</p>
      <div class="clockRows">${stats('动作','基准 / 秒','对照 / 秒')}
      ${Object.entries(symbol).map(([k,title])=>stats(title,sec(q1.inputs[k]?.frames||0),sec(q2.inputs[k]?.frames||0))).join('')}
      ${stats('总计','120.00','120.00')}</div>
      <p>每列按 1,024 场平均。各项单独四舍五入，数字之和可能有末位差异。</p>
    </details>`;
}
async function clock(pair='bb-aa'){
  if(!enabled('clock'))return;
  dialog('星谕 12 金 · 重击与回场','<div class="loading" id="playedClock">正在核对逐帧记录…</div>',true);
  const root=$('#playedClock');
  try{
    const d=await getJSON('clock',Date.now());
    if(!validClock(d,index.meta))throw Error('clock');
    if(!root.isConnected)return;
    root.className='';
    let key=Object.hasOwn(clockPairs,pair)?pair:'bb-aa';
    const draw=()=>{
      const [b,a]=key.split('-');
      const x=d.arms[a],y=d.arms[b],p=d.pairs[key],n=d.n;
      const earlier=(x.visits[5].start-y.visits[5].start)/(n*60);
      const shots=(y.metrics.charges-x.metrics.charges)/n,hits=(y.metrics.hits-x.metrics.hits)/n;
      const delta=v=>(v>0?'+':'')+Number(v.toFixed(2));
      root.innerHTML=`<div class="clockControls"><b>${icon('clock',15)} 120 秒单体</b><button class="textbtn" data-clock-copy>${icon('share',15)} 分享</button></div>
        <div class="frontRange clockSwitch">${Object.entries(clockPairs).map(([id,label])=>`<button data-axis-key="${id}" aria-pressed="${key===id}">${label}</button>`).join('')}</div>
        <div class="gearOverview"><b>${factors[b]} 相对 ${factors[a]}</b>
          <div><strong class="${p.delta>0?'gain':'loss'}">${signed(p.delta)} DPS</strong><small>± ${fmt(p.half)}</small></div>
          <span>最后入场${earlier===0?'同时':(earlier>0?'早 ':'晚 ')+Math.abs(earlier).toFixed(2)+' 秒'}，重击出手 ${delta(shots)} 次，命中 ${delta(hits)} 次。</span>
        </div>
        <p>条带标出每次烟绯站场，数字为平均重击出手数。第六次站场受到 120 秒截止时间的影响。</p>
        ${[a,b].map((id,i)=>`<div class="clockLegend"><span>${i?'对照':'基准'} · ${factors[id]}</span><b>${fmt(d.arms[id].mean)} DPS</b></div>${axis(d.arms[id],n,i)}`).join('')}
        <div class="clockTicks"><span>0</span><span>30</span><span>60</span><span>90</span><span>120 秒</span></div>
        ${timeRows(d,x,y)}${effectLink('pingmo')}
        <details class="armMethod"><summary>展开配装与手法</summary>${[a,b].map(id=>`<section class="compareGear"><b>${factors[id]}</b>${equipment(d,d.team,d.arms[id].members)}${play(d.team,d.arms[id])}</section>`).join('')}</details>
        <p>新指第三版画像搜索，旧指第二版深搜。两套配装与两套手法交叉实测，每组 ${fmt(d.n)} 场，均从种子 ${d.seed} 开始。与候选复测使用不同样本，差值附逐场配对 95% 半宽。</p>
        <button class="learnLink" data-clock-download><span>${icon('download',14)} 导出四组站场明细</span><b>CSV</b></button>
        <button class="learnLink" data-frontier="oracle" data-front-pair="guided-tune" data-front-gold="12"><span>查看候选复测</span>${icon('right',14)}</button>`;
    };
    draw();
    root.addEventListener('click',e=>{
      const el=e.target.closest('button')?.dataset;
      if(!el)return;
      if(el.axisKey){key=el.axisKey;draw();$('[data-axis-key="'+key+'"]',root)?.focus({preventScroll:true})}
      if(el.clockCopy!=null)copy(home()+'?clock='+key);
      if(el.clockDownload!=null)saveWeaponSheet('kirara-oracle-12-clock.csv',clockSheet(d));
    });
  }catch{
    if(root.isConnected)root.innerHTML='<p>暂时无法读取时间记录。</p><button class="textbtn" data-played-clock>重新读取</button>';
  }
}
return {inspectBrief,refresh,quick,inline,headline,digest,changes,memory,windowFor,filtered,snapshot,valid,validClock,link,open,clockLink,clock,csv,clockSheet};
})();
