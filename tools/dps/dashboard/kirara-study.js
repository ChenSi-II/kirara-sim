'use strict';
// On-demand, paired equipment study. The dashboard never receives model
// predictions or substitutes a four-run pilot for an independently tested score.
const partyStudy=(function study(){
const methods={parent:'第三轮原案',sense:'画像网络',sheet:'面板网络',random:'随机抽取',
  evolution:'进化搜索',extended:'加量进化',senseFirst:'画像首选',sheetFirst:'面板首选'};
const choices=['sense-sheet','sense-evolution','sense-extended','sense-random','sense-parent',
  'senseFirst-sheetFirst','senseFirst-parent','sheetFirst-parent','sheet-parent','random-parent','evolution-parent','extended-parent'];
const headings=['法器','精炼','等级','套装','主词条','副词条'];
const names=['up','same','uncertain','down'];
const captions=['提升','同案','波动内','下降'];
const title=k=>teams[k].title.split(' · ').at(-1);
const cn=s=>stats[s]||({'pyro%':'火伤','hydro%':'水伤','cryo%':'冰伤','anemo%':'风伤'}[s])||s;
const subs=m=>m[5].map(([x,n])=>cn(x)+' '+n).join(' · ');
const main=m=>m[4].map(cn).join(' / ');
const summary=(rows,key)=>{
  const pairs=rows.map(x=>x.pairs[key]);
  const ratios=pairs.map(x=>x[2]).sort((a,b)=>a-b),n=pairs.length;
  return {count:n,median:(ratios[(n-1)>>1]+ratios[n>>1])/2,
    ...Object.fromEntries(names.map(k=>[k,pairs.filter(x=>x[3]===k).length]))};
};
function valid(d,meta,roster){
  if(!d||d.version!=='party-cost-1'||d.seedSpace!==meta.seedSpace||d.engine!==meta.engine||
    d.inner!==false||d.n!==512||d.cost!==896||d.width!==128||d.bank!==4096||d.stages?.join()!=='4,16,64,512'||
    d.fit?.params!==24166||d.fit.rows!==135936||d.fit.replicas!==2||d.fit.samples!==543744||
    d.replayed<3||!Array.isArray(d.teams)||d.teams.length!==7||new Set(d.teams).size!==7||
    !Array.isArray(d.points)||d.points.length!==48||!/^[a-f0-9]{64}$/.test(d.model))return false;
  let sum=0;
  const available=new Set();
  for(const k of d.teams){
    const t=roster[k];
    if(!t||t.names?.[0]!=='yanfei'||!t.names.includes('nicole'))return false;
    for(let g=t.min;g<=t.max;g+=5)available.add(k+'-'+g);
  }
  for(const row of d.points){
    if(!available.delete(row.team+'-'+row.gold)||!Number.isSafeInteger(row.seed)||
      !Number.isSafeInteger(row.samples)||row.samples<=0||!Array.isArray(row.outcomes)||!row.outcomes.length||
      !Number.isSafeInteger(row.credit?.extra)||row.credit.extra<1||!(row.credit.training>0&&row.credit.profile>0)||
      row.credit.extra!==Math.ceil((row.credit.training+row.credit.profile)/4)||
      !Object.keys(methods).every(k=>Number.isInteger(row.choices?.[k])&&row.outcomes[row.choices[k]])||
      !row.outcomes.every(r=>r.mean>0&&r.driver>0&&r.driver<=r.mean&&r.vape<=r.charges&&r.double<=r.q&&
        r.members?.length===4&&r.members.every(m=>m.length===7&&m[0]>=0&&m[0]<=6&&d.gear[m[1]]&&
          m[2]>=1&&m[2]<=5&&d.sets[m[3]]&&m[4].length===3&&m[5].length>=1&&[90,100].includes(m[6]))))return false;
    sum+=row.samples;
    for(const key of choices){
      const values=row.pairs?.[key];
      if(!Array.isArray(values)||values.length!==4||!values.slice(0,3).every(Number.isFinite))return false;
      const [delta,half,ratio,state]=values;
      const [a,b]=key.split('-').map(k=>row.choices[k]);
      const x=row.outcomes[a].mean,y=row.outcomes[b].mean;
      if(half<0||Math.abs(x-y-delta)>.004||Math.abs(x/y-1-ratio)>1e-6||
        state!==(a===b?'same':delta>half?'up':delta<-half?'down':'uncertain'))return false;
    }
  }
  return !available.size&&sum===d.samples&&choices.every(k=>{
    const total=summary(d.points,k);
    return names.every(v=>d.summary?.[k]?.[v]===total[v])&&d.summary[k].count===total.count&&
      Math.abs(total.median-d.summary[k].median)<1e-8;
  });
}
function link(k='',small=false){
  return enabled('ablation')?`<button data-gear-study="${safe(k)}" class="${small?'studyStrip':'learnLink studyLink'}">
    <span>${icon('chart',14)}角色画像有用吗</span><b>48 档对照 ${icon('right',14)}</b></button>`:'';
}
function label(k){
  return k.split('-').map(a=>methods[a]).join('  /  ');
}
function cost(doc,r,k){
  if(k==='parent')return '原案';
  if(k.endsWith('First'))return '直接提名';
  return fmt(doc.cost+(k==='extended'?4*r.credit.extra:0))+' 场';
}
function box(doc,row,k,other){
  const r=row.outcomes[row.choices[k]];
  const peer=row.outcomes[row.choices[other]];
  const diff=(b,i)=>JSON.stringify(b)!==JSON.stringify(peer.members[i]);
  return `<div class="compareGear"><div class="split"><b>${methods[k]} · ${fmt(r.mean)}</b><small>${cost(doc,row,k)}</small></div>
    ${r.members.map((m,i)=>`<details class="gearUser" ${diff(m,i)?'open':''}><summary>
      <span>${safe(nameOf(teams[row.team].names[i]))} <b>${m[0]} 命</b></span>
      <span>${safe(doc.gear[m[1]])} <b>精 ${m[2]}</b></span>${icon('down',13)}</summary>
      <div>${m[6]} 级 · ${safe(doc.sets[m[3]])}<br>${safe(main(m))}<br>${safe(subs(m))}</div></details>`).join('')}
    <small>烟绯个人 ${fmt(r.driver)} DPS · Q 内双 E ${ratioText(r.double,r.q)} · 重击蒸发 ${ratioText(r.vape,r.charges)}</small>
  </div>`;
}
function summaryView(doc,rows,key){
  const report=summary(rows,key),[a,b]=key.split('-');
  return `<section class="gearOverview">
    <b>${methods[a]} 相对 ${methods[b]}</b>
    <div><strong class="${report.median>0?'gain':report.median<0?'loss':''}">${deltaPct(report.median)}</strong>
      <small>${report.count} 档 DPS 变化中位数</small></div>
    <div class="gearStack" aria-hidden="true">${names.map(n=>`<i style="width:${100*report[n]/report.count}%"></i>`).join('')}</div>
    <div class="gearLegend">${names.map((n,i)=>`<span>${captions[i]} <b>${report[n]}</b></span>`).join('')}</div></section>`;
}
function csv(doc,rows,key){
  const header=['队伍','金数','比较','差值','95%半宽','变化率','结论','方法','筛选','DPS','烟绯DPS',
    'Q 内双 E','Q 次数','蒸发','可附着重击','验证场次','起始种子','角色','命座',...headings];
  const out=[header];
  for(const row of rows){
    const [delta,h,ratio,state]=row.pairs[key];
    for(const k of key.split('-')){
      const r=row.outcomes[row.choices[k]];
      r.members.forEach((m,i)=>out.push([title(row.team),row.gold,label(key),delta,h,ratio,captions[names.indexOf(state)],
        methods[k],cost(doc,row,k),r.mean,r.driver,r.double,r.q,r.vape,r.charges,doc.n,row.seed,
        nameOf(teams[row.team].names[i]),m[0],doc.gear[m[1]],m[2],m[6],doc.sets[m[3]],main(m),subs(m)]));
    }
  }
  return out;
}
function explain(doc,key){
  const direct=key.includes('First'),extra=key.includes('extended');
  return `<p>${direct?'直接采用网络第一名，不经过模拟筛选。原案不参加这项提名。':
    extra?'加量进化把采集画像和训练样本的成本也折算成筛选场次，按 225 档分摊。':
    '每组按 896 场筛选，可保留第三轮原案。'}锁定方案后再用 ${doc.n} 场共同种子验证，手法和金数固定。</p>
    <details class="armMethod" id="gearMethod"><summary>输入与场次怎么算</summary>
      <p>两组网络都能看到四人的基础面板、武器、命座、套装和词条。画像网络还能看到实战伤害构成、增益、暴击溢出和每人 8 项属性的增量效果。两组参数数量、初始化、训练顺序和目标一致。每组 ${doc.fit.replicas} 个副本，每个 ${fmt(doc.fit.params)} 个参数。</p>
      <p>7 队 177 个训练档，共 ${fmt(doc.fit.rows)} 套、${fmt(doc.fit.samples)} 场。另留出 48 档，每队从最低金起每五档留一档。测试档只读取原案画像。</p>
      <p>面板网络、画像网络和随机抽取各从同一批 4,096 套中取 128 套。进化搜索用同样的池子起步，允许自行生成新配装。每组 128 套各测 4 场，12 套各测 16 场，3 套各测 64 场。三轮都保留原案。</p>
      <p>加量进化继续搜索，额外拿到等价于原案画像与摊销训练样本的场次。此处按模拟场次比较，未折算模型拟合和预测用时。各组可复用同脚本、同种子的模拟结果，整项对照实际跑了 ${fmt(doc.samples)} 场。</p>
      <p>提升或下降要求逐场差的 95% 区间不跨零。同案表示方案完全相同。结果未校正多重比较，短测名次与独立验证分开，全部验证结果不参与主榜选优。</p>
    </details>`;
}
function detail(doc,row,key){
  const [a,b]=key.split('-'),[delta,half,,status]=row.pairs[key];
  return `<div class="gearExpand">
    <p>${status==='same'?'两种方法选中了完全相同的配装。':methods[a]+' 相对 '+methods[b]+' 的团队 DPS 差为 '+signed(delta)+' ± '+fmt(half)+'。先展开了有变化的角色。'}</p>
    ${box(doc,row,a,b)}${status==='same'?'':box(doc,row,b,a)}
    <small>本档独立验证种子 ${row.seed} · 实际 ${fmt(row.samples)} 场</small>
    <button class="learnLink" data-result="${row.team}" data-g="${row.gold}" data-work-phase="2"><span>查看固定的第三轮手法</span><b>${row.gold} 金 ${icon('right',14)}</b></button></div>`;
}
function table(doc,rows,key,k){
  const list=k?rows:doc.teams;
  const title=key.split('-').map(x=>methods[x]);
  return `<div class="studyTable">
    <div class="studyItem heading">${(k?['金数',...title,'变化']:['队伍','提升 / 复测','中位数']).map(t=>`<span>${t}</span>`).join('')}<span></span></div>
    ${list.map(r=>{
      if(!k){
        const x=summary(rows.filter(t=>t.team===r),key);
        return `<button class="studyItem" data-look="${r}"><b>${safe(teams[r].title.split(' · ').at(-1))}</b><span>${x.up} / ${x.count}</span>
          <b class="${x.median>0?'gain':x.median<0?'loss':''}">${deltaPct(x.median)}</b>${icon('right',13)}</button>`;
      }
      const [a,b]=key.split('-').map(v=>r.outcomes[r.choices[v]]),[,,ratio,state]=r.pairs[key];
      return `<details class="studyPoint" data-budget="${r.gold}"><summary class="studyItem"><b>${r.gold} 金</b>
        <span>${fmt(a.mean)}</span><span>${fmt(b.mean)}</span><span class="${state==='up'?'gain':state==='down'?'loss':''}">${deltaPct(ratio)}<small>${captions[names.indexOf(state)]}</small></span>${icon('down',13)}</summary>
        ${detail(doc,r,key)}</details>`;
    }).join('')}</div>`;
}
async function open(team='',pair='sense-sheet',budget=null){
  if(!enabled('ablation'))return;
  dialog('角色画像 · 配装对照','<div id="gearStudy" class="loading">正在核对留出档…</div>',true);
  const mount=$('#gearStudy');
  try{
    const doc=await getJSON('ablation',Date.now());
    if(!valid(doc,index.meta,teams))throw Error('unverified experiment');
    if(!mount.isConnected)return;
    mount.className='';
    let k=doc.teams.includes(team)?team:'',key=choices.includes(pair)?pair:choices[0];
    const current=()=>doc.points.filter(t=>!k||t.team===k);
    const draw=(selected=null,focus=null)=>{
      const items=current();
      mount.innerHTML=`<div class="gearPicker"><label>队伍<select id="gearParty"><option value="">全部七队</option>${doc.teams.map(t=>`<option value="${t}" ${t===k?'selected':''}>${safe(title(t))}</option>`).join('')}</select></label>
        <label>对照<select id="gearPair">${choices.map(t=>`<option value="${t}" ${t===key?'selected':''}>${label(t)}</option>`).join('')}</select></label></div>
        ${summaryView(doc,items,key)}${explain(doc,key)}
        ${k?`<button class="textbtn" data-look="">${icon('left',13)}全部七队</button><p>${teams[k].names.map(n=>safe(nameOf(n))).join(' · ')}</p>`:''}
        ${table(doc,items,key,k)}
        <div class="gearFooter"><button class="textbtn" data-gear-copy>${icon('share',14)} 分享当前对照</button>
        <button class="textbtn" data-gear-file>${icon('download',14)} 导出 CSV</button></div>
        <button class="learnLink" data-portrait="yanfei" data-portrait-tab="kit"><span>星谕 12 金 · 32 套换装实验</span>${icon('right',13)}</button>`;
      $('#dialogbody').scrollTop=0;
      if(focus)$(focus,mount)?.focus({preventScroll:true});
      if(selected&&k){
        const view=$('.studyPoint[data-budget="'+Number(selected)+'"]',mount);
        if(view){view.open=true;view.scrollIntoView({block:'start'})}
      }
    };
    draw(budget);
    mount.addEventListener('change',e=>{
      if(e.target.id==='gearParty'){k=e.target.value;draw(null,'#gearParty')}
      if(e.target.id==='gearPair'){key=e.target.value;draw(null,'#gearPair')}
    });
    mount.addEventListener('click',e=>{
      const b=e.target.closest('button')?.dataset;
      if(!b)return;
      if(b.look!=null){k=b.look;draw()}
      if(b.gearFile!=null)saveWeaponSheet('kirara-gear-'+(k||'seven')+'-'+key+'.csv',csv(doc,current(),key));
      if(b.gearCopy!=null){
        const gold=$('.studyPoint[open]',mount)?.dataset.budget;
        copy(home()+'?gearStudy='+key+(k?'&unit='+k:'')+(gold?'&budget='+gold:''));
      }
    });
  }catch{
    if(mount.isConnected)mount.innerHTML='<p>暂时无法核对配装实验。</p><button class="textbtn" data-gear-study="">重新读取</button>';
  }
}
return {link,open,valid,summary,csv,choices};
})();
