'use strict';
// These are independent, matched diagnostics of round 3. Their fresh samples
// never become optimizer inputs and never replace a leaderboard score.
const rollStudy=(function rollPanel(){
const formats={supply:'西风弓与循环',crit:'烟绯双暴',axes:'副词条取舍'};
const sampleNames={base:'原配装',add:'空位加 2 精通',swap:'2 暴击换精通',cd:'2 暴伤换精通',hp:'2 生命换精通',
  one:'1 暴击换精通',three:'3 暴击换精通',four:'4 暴击换精通',recharge:'2 暴击换充能',
  rescue:'2 暴击换精通 · 2 生命换充能'};
const cache=new Map();
const close=(a,b,t=.002)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=t;
const chance=x=>Number.isFinite(x)&&x>=0;
const numeric=(x,d=2)=>Number(x.toFixed(d)).toLocaleString('zh-CN');
const percent=(v,d=2)=>numeric(v*100,d)+'%';
const delta=(x,d=2)=>sign(x)+numeric(x,d);
const bench=(s,mean)=>close(s.mean,mean+s.delta)&&chance(s.half);
const style=s=>s.delta>s.half?'gain':s.delta< -s.half?'loss':'flat';
const conclusion=s=>({gain:'提高',loss:'降低',flat:'差异未定'}[style(s)]);
const tone=(a,b)=>a>b?'gain':a<b?'loss':'flat';
const picks=d=>Object.keys(d.points);
const short=k=>teams[k].title.split(' · ').at(-1);
const digest=s=>/^[a-f0-9]{64}$/.test(s);
const inScope=(t,g)=>t?.names[0]==='yanfei'&&t.names.includes('nicole')&&Number.isInteger(g)&&g>=t.min&&g<=t.max;
const aligned=(d,meta)=>d&&d.phase===2&&d.engine===meta.engine&&d.seedSpace===meta.seedSpace;
const row=(name,a,b,cls='')=>`<div class="rollRow"><span>${name}</span><span>${a}</span><b class="${cls}">${b}</b></div>`;
const count=(x,f)=>x.reduce((s,v)=>s+f(v),0);
const steps=['base','one','swap','three','four'];
const levels={base:'原配装',extra:'仅加暴击',1:'1 暴伤换暴击',2:'2 暴伤换暴击','-1':'1 暴击换暴伤','-2':'2 暴击换暴伤'};
const stat=s=>({'hp%':'生命','atk%':'攻击','def%':'防御',cr:'暴击',cd:'暴伤',em:'精通',er:'充能'}[s]||stats[s]||s);
const amount=r=>Object.entries(r).map(([s,n])=>stat(s)+n).join(' · ');
const ready=k=>Object.hasOwn(formats,k)&&enabled(k);

function supplyValid(d,meta){
  if(!aligned(d,meta)||d.version!=='supply-case-1'||d.team!=='oracle'||d.gold!==12||d.n!==1024||!digest(d.locked)||
     !d.points||!d.received||picks(d).length!==10||d.samples!==10240||!Number.isSafeInteger(d.seed)||
     !Object.keys(sampleNames).every(k=>d.points[k]&&d.received[k]))return false;
  for(const [k,p] of Object.entries(d.points)){
    const counts=d.received[k];
    if(![p.used,p.raw,p.ally,p.driver,p.q,p.e,p.rate,p.mean,p.hydro,p.water,p.packets,p.hits,p.vapes].every(chance)||
       !Number.isInteger(p.full)||p.full<0||p.full>d.n||p.hits<p.vapes||p.hydro>p.water||p.rate>1.5||
       p.raw<p.used||p.driver+p.ally>p.mean||p.n!==d.n||counts.length!==4||
       !counts.every(x=>Number.isInteger(x)&&x>=0)||!close(counts.reduce((a,b)=>a+b,0),p.packets*d.n)||
       count(Object.values(p.rolls),x=>x)!==(k==='add'?40:38)||p.rolls.cr!==d.points.base.rolls.cr-Math.max(0,steps.indexOf(k))&&steps.includes(k)||
       !picks(d).every(ref=>p.against[ref]&&bench(p.against[ref],d.points[ref].mean)&&close(p.mean,p.against[ref].mean)))return false;
  }
  for(const field of ['lost','packets']){
    const list=Object.values(d.subsets?.[field]||{});
    if(!list.length||!list.every(x=>x.before.n===x.after.n&&x.before.n>0)||count(list,x=>x.before.n)!==d.n||
       !close(count(list,x=>x.contribution),d.points.swap.against.base.delta))return false;
  }
  return true;
}
function critValid(d,meta,list){
  if(!aligned(d,meta)||d.version!=='critical-diagnosis-1'||d.n!==2048||d.points?.length!==8)return false;
  const seen=new Set();
  for(const p of d.points){
    const choices=p.pairs;
    if(!inScope(list[p.team],p.gold)||!digest(p.locked)||!Number.isSafeInteger(p.seed)||seen.has(p.locked)||
       !choices.base||!choices.extra||p.prior?.length!==2||!p.prior.every(Number.isFinite)||p.prior[0]>p.prior[1])return false;
    for(const [label,r] of Object.entries(choices)){
      if(!Object.hasOwn(levels,label)||!validSeals(r)||!bench(r,choices.base.mean)||!digest(r.script)||
         ![r.mean,r.personal,r.hits,r.vapes,r.eye,r.crits,r.damage,r.bonus,r.over,r.full,r.q].every(chance)||
         r.hits<1||r.hits<Math.max(r.crits,r.full,r.vapes)||r.personal>r.mean||r.bonus+r.damage>r.personal+.001)return false;
    }
    seen.add(p.locked);
  }
  return count(d.points,p=>Object.keys(p.pairs).length*d.n)===d.samples;
}
function axesValid(d,meta,list){
  if(!aligned(d,meta)||d.version!=='role-axis-test-1'||d.training!==16||d.n!==256||d.replayed<4||d.points?.length!==225)return false;
  const seen=new Set(),validIndex=(p,i)=>Number.isInteger(i)&&i>0&&i<p.observed.length;
  for(const p of d.points){
    const label=p.team+'/'+p.gold,t=list[p.team],xs=p.observed;
    if(!inScope(t,p.gold)||!digest(p.locked)||!Number.isSafeInteger(p.seed)||p.seed===p.anchor||seen.has(label)||
       p.n!==d.n||p.samples!==d.n*xs.length||p.scripts?.length!==xs.length||new Set(p.scripts).size!==xs.length||!p.scripts.every(digest)||
       new Set(p.edits.map(e=>e.slot)).size!==p.edits.length||!xs[0]||xs[0].delta||xs[0].ratio||xs[0].half)return false;
    seen.add(label);
    if(!xs.every(x=>bench(x,xs[0].mean)&&close(x.mean/xs[0].mean-1,x.ratio,1e-7)&&x.changes?.length===4&&x.q?.length===4&&
       x.q.every(chance)&&close(x.changes.reduce((a,b)=>a+b,0),x.delta)&&x.success>=0&&x.success<=x.eligible&&x.eligible<=x.hits))return false;
    const indices=new Set([0]);
    for(const e of p.edits){
      if(!Number.isInteger(e.slot)||!t.names[e.slot]||![1,2].includes(e.amount)||!validIndex(p,e.add)||
         !Object.hasOwn(stats,e.stat)||!(e.estimated>Math.max(.0001,e.spread))||
         (e.swap==null?e.donor!=null:!validIndex(p,e.swap)||e.donor==='er'||e.donor===e.stat||!Object.hasOwn(stats,e.donor)))return false;
      indices.add(e.add);if(e.swap!=null)indices.add(e.swap);
    }
    for(const k of ['add','swap']){
      const valid=p.edits.length&&p.edits.every(e=>e[k]!=null);
      if(valid?!validIndex(p,p.combined[k]):p.combined[k]!=null)return false;
      if(valid)indices.add(p.combined[k]);
    }
    if(indices.size!==xs.length)return false;
  }
  const tests=['add','swap'].every(k=>{
    const rows=d.points.filter(p=>p.combined[k]!=null).map(p=>p.observed[p.combined[k]]).sort((x,y)=>x.ratio-y.ratio);
    const n=rows.length,s=d.summary[k];
    if(!n)return s==null;
    return s?.count===n&&s.up===rows.filter(r=>style(r)==='gain').length&&s.down===rows.filter(r=>style(r)==='loss').length&&
      s.uncertain===n-s.up-s.down&&close(s.median,(rows[(n-1)>>1].ratio+rows[n>>1].ratio)/2,1e-9);
  });
  return tests&&count(d.points,p=>p.samples)===d.samples;
}

function link(k,team='oracle',gold=12,variant='',slot=0){
  if(!ready(k))return '';
  const text={supply:['夜兰的暴击和接球','1,024 对'],crit:['暴击率溢出后怎么换','2,048 对'],axes:['加词条还是换词条','256 对']};
  return `<button class="learnLink studyLink" data-roll-study="${k}" data-unit="${team}" data-tier="${gold}" data-sample="${variant}" data-ally="${slot}">
    <span>${icon('compare',15)}${text[k][0]}</span><b>${text[k][1]} ${icon('right',14)}</b></button>`;
}
function links(p,i){
  if(p.phase!==2)return '';
  const crit=p.actors[0].probes.find(x=>x[0]==='increment'&&x[1]==='cr');
  const more=i===0&&crit&&crit[3]<=crit[4]?link('crit',p.team,p.gold):'';
  const night=p.team==='oracle'&&p.gold===12?link('supply'):'';
  return more+night+link('axes',p.team,p.gold,'',i);
}
function result(current,ref){
  const ratio=current.delta/ref.mean;
  return `<div class="rollResult"><span>全队 DPS 变化<b class="${style(current)}">${signed(current.delta)} <em>± ${fmt(current.half)}</em></b></span>
    <span class="${style(current)}">${conclusion(current)}<b>${sign(ratio)+percent(ratio,3)}</b></span></div>`;
}
function options(rows,select){
  return rows.map(([k,t])=>`<option value="${safe(String(k))}" ${k===select?'selected':''}>${safe(t)}</option>`).join('');
}
function supply(d,key,ref){
  const a=d.points[ref],b=d.points[key],n=d.n;
  const line=(name,fn)=>row(name,fn(a,ref),fn(b,key));
  const groups=d.subsets;
  const rank=['base','one','swap','three','four'];
  const receive=k=>count(d.received[k],x=>x);
  const before=d.points.base,low=d.points.swap,again=d.points.rescue;
  const lost=groups.lost.less,kept=groups.packets.same;
  return `<h3>夜兰少两条暴击，烟绯少了多少蒸发</h3>
    <p>星谕 12 金 · 第三轮 · 夜兰 0 命 · 西风猎弓精 5。固定手法和队友，只改夜兰的副词条。下图把暴击率逐条换成精通。</p>
    <div class="rollScale"><b>开出至少 6 次 Q 的比例</b><small>按 E 的暴击率排列</small></div>
    <div class="rollBars">${rank.map(k=>{
      const p=d.points[k],v=p.full/n;
      return `<button data-compare-cell="${k}" aria-pressed="${key===k}"><b>${percent(v,1)}</b>
         <i><u style="height:${v*100}%"></u></i><span>${percent(p.rate,1)}</span></button>`}).join('')}</div>
    <div class="rollChoices"><label>从<select id="rollRef">${options(Object.entries(sampleNames),ref)}</select></label>
    <label>到<select id="rollPick">${options(Object.entries(sampleNames),key)}</select></label></div>
    ${result(b.against[ref],a)}
    <div class="rollNums">${row('场均','调整前','调整后')}
    ${line('全队 DPS',p=>fmt(p.mean))}${line('烟绯 DPS',p=>fmt(p.driver))}${line('夜兰 DPS',p=>fmt(p.ally))}
    ${line('夜兰 E 暴击率',p=>percent(p.rate,3))}
    ${line('西风到球批次',p=>numeric(p.packets,3))}${line('夜兰前台接球',(p,k)=>percent(d.received[k][2]/receive(k)))}
    ${line('夜兰实收能量',p=>numeric(p.used,2))}${line('夜兰开 Q',p=>numeric(p.q,3))}
    ${line('夜兰挂水次数',p=>numeric(p.hydro,2))}
    ${line('重击本体命中',p=>numeric(p.hits,2))}${line('其中蒸发',p=>numeric(p.vapes,2))}
    ${line('打满六 Q 场次',p=>fmt(p.full))}</div>
    <p>每批西风球含 3 颗。前台接球按西风批次统计，实收只计这把弓带给夜兰的能量，剔除溢出。挂水按夜兰的水元素附着事件计数。</p>
    <details class="armMethod"><summary>两套词条与接球人</summary>
      <p>${sampleNames[ref]}　${amount(a.rolls)}</p><p>${sampleNames[key]}　${amount(b.rolls)}</p>
      ${row('共 '+fmt(n)+' 场','调整前','调整后')}
      ${teams.oracle.names.map((v,i)=>line(safe(nameOf(v)),(p,k)=>fmt(d.received[k][i])+' 批')).join('')}
      ${line('每场回能上限',p=>numeric(p.raw,2))}<p>最后一行是收到的西风球按前后台和充能折算的场均能量，未扣除能量槽溢出。等量交换使用 38 条。空位加 2 精通后有 5 类有效属性，使用 40 条。</p>
    </details>
    <div class="rollTake"><h3>为什么批数接近，开大却变少</h3>
     <p>看原配装和 2 暴击换精通。${fmt(kept?.before.n||0)} 对收到的西风批数相同。但全部 ${fmt(n)} 场里，烟绯前台接球从 ${fmt(d.received.base[0])} 批增到 ${fmt(d.received.swap[0])} 批。夜兰在后台时，得到的基础能量只有前台的 60%。</p>
     <p>有 ${fmt(lost?.before.n||0)} 对中夜兰少开了 Q，这些场次折合到整体均值是 ${signed(lost?.contribution||0)} DPS。这是按结果分组的统计，不能把损失全算在少开 Q 上。</p>
     <p>保持较低暴击率和两条精通，再把两条生命换成充能。夜兰打满六 Q 从 ${fmt(low.full)} 恢复到 ${fmt(again.full)} 场，原配装是 ${fmt(before.full)} 场。</p>
     <button class="textbtn" data-roll-rescue>看补充能后的差值 ${icon('right',14)}</button>
    </div>`;
}
function supplySheet(d,ref){
  return [['金数','调整前','调整后','副词条','暴击率','全队DPS','差值','配对半宽','夜兰DPS','烟绯DPS','西风场均批次','烟绯接球批数','萍末接球批数','夜兰接球批数','尼可接球批数','西风给夜兰的场均能量','场均实收','夜兰场均Q','六Q场次','夜兰水附着','烟绯重击命中','烟绯重击蒸发','场次','起始种子'],
    ...picks(d).map(k=>{const v=d.points[k];return [12,sampleNames[ref],sampleNames[k],amount(v.rolls),v.rate,v.mean,v.against[ref].delta,
      v.against[ref].half,v.ally,v.driver,v.packets,...d.received[k],v.raw,v.used,v.q,v.full,v.hydro,v.hits,v.vapes,d.n,d.seed]})];
}

function validSeals(r){
  const rows=r.bySeal;
  if(!Array.isArray(rows)||!rows.length||rows.some(a=>!Array.isArray(a)||a.length!==8))return false;
  const ids=new Set(rows.map(a=>a[0]));
  if(ids.size!==rows.length||!ids.has(-1)||rows.some(([s,h,c,v,m,d,cr,x])=>
    !Number.isInteger(s)||s< -1||s>4||!Number.isSafeInteger(h)||h<1||
    ![c,v,m].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=h)||![d,cr,x].every(chance)||x>cr))return false;
  const direct=rows.filter(a=>a[0]>=0),eye=rows.find(a=>a[0]===-1);
  return eye[1]===r.eye&&close(eye[5],r.bonus)&&close(count(direct,a=>a[5]),r.damage)&&
    [r.hits,r.crits,r.vapes,r.full].every((v,i)=>v===count(direct,a=>a[1+i]));
}
const sealLabel=s=>s===-1?'灼眼':s+' 印';
function critSeals(a,b,n){
  if(!a.bySeal||!b.bySeal)return '';
  const keys=[...new Set([...a.bySeal,...b.bySeal].map(r=>r[0]))].sort((x,y)=>y-x);
  const both=(x,y,f)=>`<span><small>${x?f(x):'—'}</small><b>${y?f(y):'—'}</b></span>`;
  return `<details class="armMethod"><summary>逐印查看暴击率与命中次数</summary>
    <p>每格上方为原配装，下方为调整后。暴击率按伤害加权，保留超过 100% 的部分。灼眼单独判定暴击。</p>
    <div class="rollSeals"><span>伤害</span><span>暴击率</span><span>场均命中</span><span>Δ DPS</span></div>
    ${keys.map(s=>{
      const x=a.bySeal.find(t=>t[0]===s),y=b.bySeal.find(t=>t[0]===s);
      const diff=(y?.[5]||0)-(x?.[5]||0);
      return `<div class="rollSeals"><span>${sealLabel(s)}</span>${both(x,y,t=>percent(t[6],3))}
        ${both(x,y,t=>numeric(t[1]/n))}<b class="${tone(diff,0)}">${signed(Math.round(diff)||0)}</b></div>`;
    }).join('')}
    <p>各行的 DPS 变化同时包含印数分布、命中次数和每次伤害的变化。</p></details>`;
}
function sealSheet(d){
  const rows=[['队伍','金数','改动','来源','场均命中','场均暴击命中','场均蒸发','场均满暴击命中','DPS','封顶前暴击率','平均溢出','场次','起始种子']];
  for(const point of d.points)for(const [k,r] of Object.entries(point.pairs)){
    for(const [s,h,c,v,m,damage,rate,x] of r.bySeal)rows.push([short(point.team),point.gold,levels[k],sealLabel(s),h/d.n,c/d.n,v/d.n,m/d.n,damage,rate,x,d.n,point.seed]);
  }
  return rows;
}
function critParts(v,b){
  const main=v.damage-b.damage,eye=v.bonus-b.bonus,personal=v.personal-b.personal;
  return [main,eye,personal-main-eye,v.delta-personal];
}
function critGains(v,b){
  if(v===b)return '';
  const values=critParts(v,b),labels=['重击本体','法兽灼眼','烟绯其他','三位队友'];
  const peak=Math.max(1,...values.map(Math.abs));
  return `<div class="rollGains"><b>全队 DPS 变化来自哪里</b>
    ${values.map((v,i)=>`<div><span>${labels[i]}</span>
      <i aria-hidden="true"><u style="width:${Math.abs(v)*50/peak}%;${v<0?'right':'left'}:50%;background:${v<0?'#c75844':'var(--green)'}"></u></i>
      <strong class="${tone(v,0)}">${signed(Math.round(v)||0)}</strong></div>`).join('')}
    <small>四项为均值变化，只有全队合计检验了配对误差。</small></div>`;
}
function crit(doc,p,k){
  const b=p.pairs.base,v=p.pairs[k],n=doc.n;
  const line=(x,f)=>row(x,f(b),f(v));
  const trad=['-2','-1','base','1','2'].filter(x=>p.pairs[x]);
  const extra=p.pairs.extra;
  return `<h3>四印满暴击，其他伤害还吃暴击吗</h3>
    <p>第三轮有 8 档的暴击率增量无法用 16 对初测判定，已对这些档位分别用 ${fmt(n)} 组新种子复测。</p>
    <div class="rollTake"><b>只加 3.305 个百分点的暴击率</b>
      <p>原初测 ${sign(p.prior[0])+percent(p.prior[0],3)} ± ${percent(p.prior[1],3)}。复测 ${sign(extra.delta)+percent(extra.delta/b.mean,3)} ± ${percent(extra.half/b.mean,3)}。</p>
      <p>只加暴击率用来测收益，未扣除暴击伤害。下方的双暴交换才是相同词条数的合法配装。</p>
    </div>
    <div class="rollScale"><b>用暴伤换暴击的词条数</b><small>负数为换回暴伤</small></div>
    <div class="rollSteps">${trad.map(id=>{
      const r=p.pairs[id];
      return `<button data-compare-cell="${id}" aria-pressed="${k===id}"><span>${id==='base'?'原配':sign(+id)+id}</span>
      <b class="${style(r)}">${id==='base'?'—':sign(r.delta)+percent(r.delta/b.mean,2)}</b></button>`}).join('')}</div>
    <label class="rollSelect">查看<select id="rollPick">${options([...trad,'extra'].map(id=>[id,levels[id]]),k)}</select></label>
    ${result(v,b)}
    ${critGains(v,b)}
    ${critSeals(b,v,n)}
    ${row('烟绯 · 场均','原配装','调整后')}
    ${line('全队 DPS',x=>fmt(x.mean))}${line('烟绯 DPS',x=>fmt(x.personal))}
    ${line('重击本体 DPS',x=>fmt(x.damage))}${line('法兽灼眼 DPS',x=>fmt(x.bonus))}
    ${line('本体命中',x=>numeric(x.hits/n))}${line('本体暴击命中',x=>numeric(x.crits/n))}
    ${line('本体蒸发率',x=>percent(x.vapes/x.hits))}
    ${line('本体满暴击占比',x=>percent(x.full/x.hits))}${line('本体平均溢出',x=>percent(x.over,3))}
    ${line('灼眼命中',x=>numeric(x.eye/n))}${line('施放 Q',x=>numeric(x.q))}
    <p>满暴击占比按重击本体的命中次数计算，平均溢出按伤害加权。法兽灼眼在重击暴击后触发，自身另判暴击。仅这 8 档经过这组复测。</p>`;
}
function critSheet(d){
  const out=[['队伍','金数','改动','等量配装','全队DPS','差值','配对半宽','烟绯DPS','本体DPS','灼眼DPS','本体命中','本体蒸发','本体暴击命中','本体满暴击次数','平均溢出','灼眼命中','场均Q','场次','起始种子']];
  for(const p of d.points)for(const [k,r] of Object.entries(p.pairs)){
    out.push([short(p.team),p.gold,levels[k],k==='extra'?'否':'是',r.mean,r.delta,r.half,r.personal,r.damage,r.bonus,
      r.hits/d.n,r.vapes/d.n,r.crits/d.n,r.full/d.n,r.over,r.eye/d.n,r.q,d.n,p.seed]);
  }
  return out;
}

const modeLabels={add:'空位增加',swap:'等量交换'};
const editText=(e,h)=>e.amount+' 条'+(h==='swap'?stat(e.donor)+'换':'')+stat(e.stat);
function variants(p){
  const pool=[];
  for(const e of p.edits){
    const name=nameOf(teams[p.team].names[e.slot]);
    for(const mode of ['add','swap']){
      if(e[mode]!=null)pool.push({i:e[mode],ally:e.slot,mode,label:name+' · '+editText(e,mode),edits:[e]});
    }
  }
  if(p.edits.length>1)for(const mode of ['add','swap']){
    if(p.combined[mode]!=null)pool.push({i:p.combined[mode],ally:-1,mode,label:'队员一起 · '+modeLabels[mode],edits:p.edits});
  }
  return pool;
}
function axisSummary(d){
  const all=k=>{
    const q=d.summary[k];
    return q?`<div><small>${modeLabels[k]} · ${q.count} 档</small>
      <b>${sign(q.median)+percent(q.median,3)}</b>
      <span>${q.up} 升 · ${q.down} 降</span><span>${q.uncertain} 未定</span></div>`:'';
  };
  return `<details class="armMethod"><summary>七队 225 档的整体变化</summary>
    <div class="atlasDirect">${all('add')}${all('swap')}</div>
    <p>数字为所有可执行档位里，队员一起调整时的团队 DPS 变化率中位数。没有可执行方案的档位不参加该项统计。每档只计一次。</p></details>`;
}
function axes(d,p,key){
  const list=variants(p),v=list.find(e=>e.i===+key)||list[0];
  const base=p.observed[0],names=teams[p.team].names.map(nameOf);
  if(!v)return `<p>本档未发现能通过初测且符合词条规则的新增属性。原方案另测 ${d.n} 场，均值 ${fmt(base.mean)} DPS。</p>${axisSummary(d)}`;
  const b=p.observed[v.i];
  const buttons=list.filter(t=>t.ally===v.ally);
  const label=e=>safe(names[e.slot])+' · '+safe(editText(e,v.mode));
  return `<h3>词条有收益，值得换掉什么</h3>
    <p>从第三轮锁定配装出发。新增第 4 或第 5 类有效属性时，总上限增加 2 条。空位增加会用掉这个额度，等量交换保持总词条数不变。每组固定命座、武器和手法，配对 ${d.n} 场。</p>
    <label class="rollSelect">方案<select id="rollPick">${options(list.map(t=>[t.i,t.label]),v.i)}</select></label>
    <div class="rollToggle">${buttons.map(t=>`<button aria-pressed="${t===v}" data-compare-cell="${t.i}">${modeLabels[t.mode]}</button>`).join('')}</div>
    <div class="rollChanges">${v.edits.map(e=>`<span>${label(e)}</span>`).join('')}</div>
    ${result(b,base)}
    ${row('团队 DPS',fmt(base.mean),fmt(b.mean))}
    ${row('重击蒸发率',percent(base.success/base.eligible),percent(b.success/b.eligible))}
    <div class="rollActors">
    ${row('角色','DPS 变化','场均 Q 变化')}
    ${names.map((x,i)=>row((v.edits.some(e=>e.slot===i)?'● ':'')+safe(x),signed(b.changes[i]),delta(b.q[i]-base.q[i],3))).join('')}</div>
    <p>● 是改动过的队员。四人变化之和等于全队变化，四舍五入后可能略有差异。重击蒸发率只计满足附着条件的命中。</p>
    ${axisSummary(d)}
    <details class="armMethod"><summary>为什么只选这些属性</summary>
     <p>搜索初测每项 16 对。只选原来有 3 或 4 类有效副词条、配装中缺少一类属性的角色。这类属性须有伤害来源或队友收益支持，增量超过初测区间半宽和 0.01%，每人最多选一类。</p>
     <p>增加 1 或 2 条时，分别检查总量、子集和五件圣遗物。交换时选择能等量让出、初测边际收益最低的非充能属性。这只测试一种交换方式，不能据此断定全部换法的优劣。</p></details>`;
}
function axesSheet(d,team){
  const ids=teams[team].names.map(nameOf);
  const lines=[['队伍','金数','方案','改动','原均值','调整均值','差值','配对半宽','变化率','蒸发率','场次','起始种子',
     ...ids.map(k=>k+'DPS变化'),...ids.map(k=>k+'Q变化')]];
  for(const p of d.points.filter(x=>x.team===team)){
    const base=p.observed[0],rows=variants(p);
    for(const v of (rows.length?rows:[{i:0,label:'仅原案',edits:[]}])){
      const r=p.observed[v.i];
      lines.push([short(team),p.gold,v.label,v.edits.map(e=>ids[e.slot]+editText(e,v.mode)).join(' / '),base.mean,
        r.mean,r.delta,r.half,r.ratio,r.success/r.eligible,d.n,p.seed,...r.changes,...r.q.map((x,j)=>x-base.q[j])]);
    }
  }
  return lines;
}

async function get(kind){
  if(cache.has(kind))return cache.get(kind);
  const doc=await getJSON(kind==='crit'?'crit-hits':kind,index.meta.seedSpace);
  if(!({supply:supplyValid,crit:critValid,axes:axesValid}[kind])(doc,index.meta,teams))throw Error('data mismatch');
  cache.set(kind,doc);
  return doc;
}
async function open(kind,unit='oracle',tier=12,choice='',ally=0,against='base'){
  if(!ready(kind))return;
  dialog('副词条对照','<div id="rollStudy" class="loading">正在核对配装与复测…</div>');
  const box=$('#rollStudy');
  try{
    const doc=await get(kind);
    if(!box.isConnected)return;
    const fixed=kind==='supply',rows=fixed?[doc]:doc.points;
    const keys=[...new Set(rows.map(p=>p.team))];
    const team=keys.includes(unit)?unit:keys.includes('oracle')?'oracle':keys[0];
    const group=rows.filter(p=>p.team===team);
    const point=group.find(p=>p.gold===+tier)||group.find(p=>p.gold===12)||group[0];
    const {gold}=point;
    const atlas=await roleAtlas.table(team,2);
    if(!box.isConnected)return;
    const anchor=atlas.points.find(z=>z.gold===gold);
    if(!anchor||point.locked!==anchor.script||!fixed&&[anchor.seed,anchor.probeSeed].includes(point.seed))throw Error('wrong lock');
    if(kind==='axes'&&point.edits.some(e=>anchor.equipment[e.slot][5].some(([s])=>s===e.stat)))throw Error('existing stat');
    let active=String(choice||''),ref=Object.hasOwn(sampleNames,against)?against:'base';
    if(fixed&&!Object.hasOwn(sampleNames,active))active='swap';
    if(kind==='crit'&&!Object.hasOwn(point.pairs,active))active=Object.hasOwn(point.pairs,'1')?'1':'extra';
    const edits=kind==='axes'?variants(point):[];
    if(kind==='axes'&&!edits.some(v=>v.i===+active))active=String((edits.find(x=>x.ally===+ally)||edits.find(x=>x.ally===-1)||edits[0])?.i||0);
    const currentSlot=()=>kind==='supply'?2:kind==='crit'?0:Math.max(0,edits.find(v=>v.i===+active)?.ally||0);
    const tabs=()=>`<div class="senseNav" aria-label="对照实验">${Object.entries(formats).filter(([k])=>ready(k)).map(([k,name])=>
         `<button data-roll-tab="${k}" aria-pressed="${k===kind}">${name}</button>`).join('')}</div>`;
    box.className='rollPane';
    box.innerHTML=`${tabs()}<div class="rollTop">
      ${fixed?'<b>星谕 · 12 金</b>':`<select aria-label="选择队伍" id="rollTeam">${options(keys.map(k=>[k,short(k)]),team)}</select>
      <select aria-label="选择金数" id="rollGold">${options(group.map(p=>[p.gold,p.gold+' 金']),gold)}</select>`}
      <button data-roll-share class="textbtn" aria-label="分享当前对照">${icon('share',15)} 分享</button></div>
      <section id="rollCurrent"></section>
      <p>第三轮独立对照 · 120 秒。± 为同一种子下全队 DPS 差值的约 95% 区间半宽。区间未做多重比较校正。复测种子从 ${point.seed} 起。对照均值与主榜均值会有差异。</p>
      <button class="textbtn" data-roll-file>${icon('download',14)} ${kind==='crit'?'下载八档复测':fixed?'下载十套配装对照':'下载本队逐金对照'}</button>
      ${kind==='crit'?'<button class="textbtn" data-roll-seals>'+icon('download',14)+' 下载逐印明细</button>':''}
      <button class="learnLink" data-roll-return><span>${safe(short(team))} ${gold} 金 · 查看队员画像</span>${icon('right',14)}</button>
      <button class="learnLink" data-result="${team}" data-g="${gold}" data-work-phase="2"><span>查看第三轮配装与手法</span>${icon('right',14)}</button>`;
    function draw(selector){
      const cur=$('#rollCurrent',box),host=$('#dialogbody');
      const scroll=host.scrollTop;
      cur.innerHTML=fixed?supply(doc,active,ref):kind==='crit'?crit(doc,point,active):axes(doc,point,active);
      if(selector){
        $(selector,box)?.focus({preventScroll:true});
        host.scrollTop=scroll;
      }
    }
    draw();
    box.addEventListener('change',e=>{
      const id=e.target.id,v=e.target.value;
      if(id==='rollPick'){active=v;draw('#rollPick')}
      if(id==='rollRef'){ref=v;draw('#rollRef')}
      if(id==='rollGold')open(kind,team,+v,kind==='crit'?active:'',currentSlot());
      if(id==='rollTeam')open(kind,v,gold,kind==='crit'?active:'');
    });
    box.addEventListener('click',e=>{
      const data=e.target.closest('button')?.dataset;
      if(!data)return;
      if(data.rollTab&&data.rollTab!==kind)open(data.rollTab,team,gold,'',currentSlot());
      if(data.compareCell!=null){
        active=data.compareCell;
        if(fixed)ref='base';
        draw('[data-compare-cell="'+active+'"]');
      }
      if(data.rollRescue!=null){
        active='rescue';ref='swap';draw();
        $('.rollChoices',box).scrollIntoView({block:'start'});
      }
      if(data.rollShare!=null){
        const query=new URLSearchParams({rollStudy:kind,unit:team,budget:gold,trial:active});
        if(fixed)query.set('fromRolls',ref);
        copy(home()+'?'+query+'#view=board&team='+team+'&g='+gold+'&phase=2');
      }
      if(data.rollReturn!=null)roleAtlas.open(team,gold,currentSlot(),'stat','share',2);
      if(kind==='crit'&&data.rollSeals!=null)saveWeaponSheet('kirara-crit-by-seal.csv',sealSheet(doc));
      if(data.rollFile!=null){
        const content=fixed?supplySheet(doc,ref):kind==='crit'?critSheet(doc):axesSheet(doc,team);
        saveWeaponSheet('kirara-'+kind+'-'+(kind==='crit'?'eight':team)+'.csv',content);
      }
    });
  }catch{
    if(box.isConnected)box.innerHTML=`<p>暂时无法核对该档实验与第三轮配装。</p>${link(kind)}`;
  }
}
return {open,links,link,axesValid,supplyValid,critValid,variants,supplySheet,critSheet,critParts,validSeals,sealSheet,axesSheet,supply,crit,axes};
})();
