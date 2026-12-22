'use strict';
// These contrasts are a separate, sealed study of the 12-gold example.
// Switching axes never changes the active team or the official score.
const partyEffects=(function effects(){
const ids=['yanfei','pingmo','yelan','nicole','rotation'];
const labels=['烟绯','萍末','夜兰','尼可','手法'];
const zeroSum=items=>items.reduce((s,v)=>s+v,0);
const number=x=>Number(x.toFixed(2)).toLocaleString('zh-CN');
const tone=(x,h=0)=>x>h?'gain':x< -h?'loss':'';
const signedSmall=x=>(x>=.005?'+':'')+number(x);
const clockFile='e5fbbbf394b197002789f709528a85978e9d2a2197b5ea4105f5c5defe6648e1';
const fixed=(d,m)=>d&&d.clock===clockFile&&d.team==='oracle'&&d.gold===12&&d.engine===m.engine&&
  d.seedSpace===m.seedSpace&&d.n===1024&&Number.isSafeInteger(d.seed)&&d.samples===d.n*d.points?.length;
const coherent=(row,b,a)=>row&&Math.abs(row.mean-a)<.002&&row.half>=0&&Math.abs(row.delta-a+b)<.002;
function valid(d,meta){
  if(!fixed(d,meta)||d.version!=='driver-allies-1'||d.points.length!==32||d.effects?.length!==5||
    !coherent(d.total,d.points[0].mean,d.points[31].mean))return false;
  for(const [i,t] of d.points.entries()){
    if(t.mask!==i||!(t.mean>0)||t.actors?.length!==4||t.visit!==d.n||t.hits>t.casts||t.vape>t.eligible||
      t.double>t.q||t.eligible>t.hits||Math.abs(zeroSum(t.actors.map(x=>x.dps))-t.mean)>.005)return false;
  }
  for(const [i,e] of d.effects.entries()){
    const bit=1<<i;
    if(!coherent(e.solo?.[0],d.points[0].mean,d.points[bit].mean)||
       !coherent(e.solo?.[1],d.points[31-bit].mean,d.points[31].mean)||e.dps?.length!==4||e.half<0||
       Math.abs(zeroSum(e.dps)-e.delta)>.002||![e.delta,e.half,e.hits,e.charges,e.charged].every(Number.isFinite))return false;
    const sum=d.points.reduce((v,p,j)=>{
      const size=j.toString(2).split('1').length-1;
      return v+(j&bit?0:(d.points[j+bit].mean-p.mean)/[5,20,30,20,5][size]);
    },0);
    if(Math.abs(sum-e.delta)>.002)return false;
  }
  return Math.abs(zeroSum(d.effects.map(x=>x.delta))-d.total.delta)<.005;
}
function validCurve(d,meta){
  if(!fixed(d,meta)||d.version!=='ally-burst-1'||d.points?.length!==28||d.levels?.join()!=='2,3,4,5,6,7,8'||
    !(d.step>0&&d.step<.1))return false;
  const rows=d.points;
  for(const [i,p] of rows.entries()){
    const y=p.support,s=i-i%7,
      c=(Math.floor(i/7)%2),axis=Math.floor(i/14);
    if(p.crit!==c||p.er!==2+i%7||p.rotation!==axis||p.against?.length!==7||!(p.mean>p.yanfei&&p.pingmo>0)||
      !y||y.paired!==y.one+y.noNormal+y.many||y.paired>y.q||y.bridge<y.one+2*y.many||!(y.delay>0)||
      p.vapes>p.hits||p.lastHits>p.hits||p.hits>p.casts||p.double>p.q||!(p.arrival>0&&p.arrival<d.n*7200))return false;
    if(!coherent(p.critSwap,rows[i+(c?-7:7)].mean,p.mean)||
       !coherent(p.reference,rows[axis*14].mean,p.mean)||
       !p.against.every((e,j)=>coherent(e,rows[s+j].mean,p.mean)))return false;
  }
  return true;
}
function link(k='pingmo',mini=false){
  return enabled('effects')?`<button class="${mini?'studyStrip':'learnLink studyLink'}" data-effect="${k}"><span>${icon('rise',15)}星谕 12 金 · 团队收益</span><b>逐人拆解 ${icon('right',14)}</b></button>`:'';
}
function compare(v){
  return `<b class="${tone(v.delta,v.half)}">${signed(v.delta)}</b> <small>± ${fmt(v.half)}</small>`;
}
function caption(t){return `<small>${t}</small>`}
function changes(c,i){
  const a=c.arms.aa.members[i],b=c.arms.bb.members[i];
  if(i===4)return `<p>队伍顺序与各角色输入可以同时变化。两套手法的站场时间和每段重击见回场实验。</p>`;
  const other=Object.fromEntries(b[5]);
  return `<p>${labels[i]} ${b[0]} 命 · ${safe(c.gear[b[1]])} 精 ${b[2]} · ${safe(c.sets[b[3]])}</p>
    <div class="rollShift">${a[5].filter(([id,v])=>v!==other[id]).map(([id,v])=>`<span>${safe(stats[id]||id)} <b>${v} → ${other[id]}</b></span>`).join('')}</div>`;
}
function split(d,c,i){
  const v=d.effects[i],start=d.points[0],end=d.points[31];
  const bold=labels[i]+(i===4?'':'的副词条');
  const max=Math.max(...d.effects.map(t=>Math.abs(t.delta)));
  const peak=Math.max(...v.dps.map(Math.abs),1);
  return `<section class="gearOverview">
    <b>整套新版换到整套旧版</b>
    <div><strong class="${tone(d.total.delta,d.total.half)}">${signed(d.total.delta)} DPS</strong><small>± ${fmt(d.total.half)}</small></div>
    <span>团队 ${fmt(start.mean)} → ${fmt(end.mean)} · 同为 12 金</span></section>
    <p>逐人换副词条，再把手法作为第五项。轮流改变替换顺序，测出每项对全队的平均影响。点击一行查看哪位队员得益。</p>
    <div class="leverHead"><span>替换项</span><span>团队 DPS 变化</span></div>
    <div class="leverChoices">${d.effects.map((e,j)=>`<button class="leverLine" data-factor="${j}" aria-pressed="${j===i}">
      <b>${labels[j]}</b><span class="leverTrack"><i style="width:${Math.abs(e.delta)/max*100}%" class="${tone(e.delta,e.half)}"></i></span>
      <span>${compare(e)}</span>${icon('right',13)}</button>`).join('')}</div>
    <section class="leverDetail"><div class="split"><b>${bold}</b><span>${compare(v)}</span></div>
      ${changes(c,i)}
      <div class="leverHead"><span>伤害归属</span><span>个人 DPS 变化</span></div>
      ${v.dps.map((a,j)=>`<div class="leverLine"><span>${labels[j]}</span>
        <span class="leverTrack"><i class="${tone(a)}" style="width:${100*Math.abs(a)/peak}%"></i></span>
        <b class="${tone(a)}">${signed(a)}</b></div>`).join('')}
      <p>烟绯场均重击命中 ${signedSmall(v.hits)} 次，重击伤害 ${signed(v.charged)} DPS。</p>
      <div class="split"><small>最先换这一项</small><span>${compare(v.solo[0])}</span></div>
      <div class="split"><small>最后换这一项</small><span>${compare(v.solo[1])}</span></div>
      ${i===1?`<button class="learnLink" data-effect-panel="energy"><span>萍末只换充能会怎样</span>${icon('right',14)}</button>`:''}
    </section>
    <details class="armMethod"><summary>贡献如何计算</summary>
      <p>新方案来自画像搜索，旧方案来自初测 16,384 套的深搜。两案的武器、命座、等级、套装和主词条相同。四人的副词条和全队手法分别取新或旧，共 32 个组合。</p>
      <p>每个组合用同样的 1,024 个新种子，按 Shapley 值均分联动收益。每个种子都算完全部 120 种替换顺序，再按种子取平均和 95% 区间半宽。五项可以相加，显示时各自取整。个人栏是同一算法按伤害来源拆分。</p>
      <p>这只衡量两套具体方案之间的差距。尼可自身的词条变化很小，也不能由此推算她离队的影响。独立研究从种子 ${d.seed} 开始，正负结果均保留。</p>
    </details>`;
}
function overallSheet(d){
  const table=[['组合','烟绯词条','萍末词条','夜兰词条','尼可词条','手法','团队DPS',...labels.slice(0,4).map(k=>k+'DPS'),'烟绯重击DPS',
    '场均重击出手','场均重击命中','场均重击蒸发','场均Q','场均双E','第六次回场秒','种子','场次']];
  for(const x of d.points)table.push([x.mask,...ids.map((k,i)=>x.mask>>i&1?'旧':'新'),x.mean,...x.actors.map(q=>q.dps),x.charged,
    x.casts/d.n,x.hits/d.n,x.vape/d.n,x.q/d.n,x.double/d.n,x.arrival/d.n/60,d.seed,d.n]);
  return table;
}
function energySheet(d){
  const data=[['手法','攻击力%条数','充能条数','暴击率条数','暴伤条数','团队DPS','相比同手法起点','配对半宽','烟绯DPS','萍末DPS',
    '场均萍末Q','场均E与Q之间的普攻次数','每次E到Q秒','烟绯第六次回场秒','场均重击出手','场均重击命中','最后一次站场命中',
    '场均蒸发','烟绯每场Q','烟绯每场双E','种子','场次']];
  for(const x of d.points){
    const y=x.support,n=d.n;
    data.push([x.rotation?'旧':'新',10-x.er,x.er,11+x.crit,17-x.crit,x.mean,x.reference.delta,x.reference.half,x.yanfei,x.pingmo,y.q/n,
      y.bridge/n,y.delay/y.paired/60,x.arrival/n/60,x.casts/n,x.hits/n,x.lastHits/n,x.vapes/n,x.q/n,x.double/n,d.seed,n]);
  }
  return data;
}
function energy(d,r,cr,er){
  const n=d.n,base=r*14+cr*7;
  const rows=d.points.slice(base,base+7);
  const origin=rows[0],x=rows[er-2];
  const delta=x.against[0];
  const top=Math.max(...rows.map(y=>y.mean));
  const low=Math.min(...rows.map(y=>y.mean));
  const time=a=>number(a.arrival/n/60);
  const rate=a=>number(a.support.delay/60/a.support.paired);
  const c=cr?'12 暴率 · 16 暴伤':'11 暴率 · 17 暴伤';
  const line=(label,b,a)=>`<div class="clockTriple"><span>${label}</span><span>${b}</span><span>${a}</span></div>`;
  return `<div class="leverFilters">
    <label>固定手法<select id="actorRotation"><option value="0" ${r?'':'selected'}>新版</option><option value="1" ${r?'selected':''}>旧版</option></select></label>
    <label>萍末双暴词条<select id="actorCrit"><option value="0" ${cr?'':'selected'}>11 暴率 · 17 暴伤</option><option value="1" ${cr?'selected':''}>12 暴率 · 16 暴伤</option></select></label>
  </div>
  <section class="gearOverview">
    <b>萍末 · ${er} 条充能，${10-er} 条攻击</b>
    <div><strong>${fmt(x.mean)} DPS</strong></div><span>相比 2 条充能 ${compare(delta)}</span>
  </section>
  <p>每次将一条攻击力百分比换成充能效率，仍为 38 条。其余队友使用新版配装。选择一行查看循环细节。</p>
  <div class="energyTally"><div class="energyLine head"><span>充能</span><span>补普攻</span><span>回场 / 秒</span><span>团队 DPS</span></div>
    ${rows.map(q=>`<button class="energyLine" aria-pressed="${er===q.er}" data-ally-er="${q.er}"><b>${q.er} 条</b><span>${number(q.support.bridge/n)}</span><span>${time(q)}</span><b>${fmt(q.mean)}</b>
      <i style="width:${12+85*(q.mean-low)/Math.max(1,top-low)}%"></i></button>`).join('')}</div>
  <small>补普攻为萍末每场 E 与 Q 之间的普攻总数。回场指烟绯第六次上场。短线按本表最低到最高值缩放。</small>
  <div class="clockRows">
    ${line('每场平均','2 条充能',er+' 条充能')}
    ${line('萍末 Q',number(origin.support.q/n),number(x.support.q/n))}
    ${line('每次 E 到 Q',rate(origin)+' 秒',rate(x)+' 秒')}
    ${line('最后重击命中',number(origin.lastHits/n),number(x.lastHits/n))}
    ${line('烟绯 DPS',fmt(origin.yanfei),fmt(x.yanfei))}
    ${line('萍末 DPS',fmt(origin.pingmo),fmt(x.pingmo))}
    ${line('团队 DPS',fmt(origin.mean),fmt(x.mean))}
  </div>
  <section class="leverDetail"><b>单独替换双暴</b><p>${er} 条充能下，选中「${c}」相对另一组双暴的团队差值为 ${compare(x.critSwap)} DPS。</p>
    <button class="textbtn" data-swap-crit>切换双暴看结果 ${icon('right',14)}</button></section>
  <details class="armMethod"><summary>如何理解充能收益</summary>
    <p>固定 12 金，用两套手法、两组双暴、七组攻充各跑 1,024 场。每条充能增加 ${(d.step*100).toFixed(3)} 个百分点，只有满足逐件限制的配装参加。</p>
    <p>两套手法都会判断萍末能量是否接近开大，在可用时补至多两次普攻。这些动作会改变交接时间。所以即使 Q 总数不变，也可以影响烟绯最后能打出几次重击。</p>
    <p>起始种子 ${d.seed}，差值附配对 95% 半宽，未校正多重比较。每行均值仅供参考，阈值会随手法和产球假设变化。萍末 E 暂按 4 球、100 帧后到账。</p>
  </details>`;
}
async function open(who='pingmo',name='',axis=0,crit=0,rolls=4){
  if(!enabled('effects'))return;
  dialog('星谕 12 金 · 团队收益','<div class="loading" id="partyEffects">正在核对独立实验…</div>',true);
  const mount=$('#partyEffects');
  let idx=ids.includes(who)?ids.indexOf(who):1;
  let panel=name==='energy'?'energy':'parts',r=+axis===1?1:0,cr=+crit===1?1:0,er=[2,3,4,5,6,7,8].includes(+rolls)?+rolls:4;
  try{
    const [d,c,b]=await Promise.all(['effects','clock','ally'].map(k=>getJSON(k,Date.now())));
    if(!valid(d,index.meta)||!partyFrontier.validClock(c,index.meta)||!validCurve(b,index.meta)||
      new Set([b.seed,c.seed,d.seed]).size!==3||d.sensor!==c.sensor||b.sensor!==c.sensor||d.model!==c.model)throw Error('study mismatch');
    if(!mount.isConnected)return;
    mount.className='';
    const draw=(stay=false,focus='')=>{
      const offset=stay?$('#dialogbody').scrollTop:0;
      mount.innerHTML=`<div class="leverToolbar"><small>烟绯 · 萍末 · 夜兰 · 尼可</small>
          <button class="textbtn" data-factor-copy>${icon('share',14)} 分享</button></div>
        <div class="frontRange"><button data-effect-panel="parts" aria-pressed="${panel==='parts'}">五项拆解</button>
        <button data-effect-panel="energy" aria-pressed="${panel==='energy'}">萍末充能</button></div>
        ${panel==='energy'?energy(b,r,cr,er):split(d,c,idx)}
        <button class="learnLink" data-effect-download><span>${icon('download',14)} 导出 ${panel==='parts'?32:28} 组明细</span><b>CSV</b></button>
        ${partyFrontier.clockLink()}
        <button class="learnLink" data-portrait="${ids[idx]=== 'rotation'?'yanfei':ids[idx]}"><span>查看第三轮角色画像</span>${icon('right',13)}</button>`;
      $('#dialogbody').scrollTop=offset;
      if(focus)$(focus,mount)?.focus({preventScroll:true});
    };
    draw();
    mount.addEventListener('change',e=>{
      if(e.target.id==='actorRotation'){r=Number(e.target.value);draw(true,'#actorRotation')}
      if(e.target.id==='actorCrit'){cr=Number(e.target.value);draw(true,'#actorCrit')}
    });
    mount.addEventListener('click',e=>{
      const z=e.target.closest('button')?.dataset;
      if(!z)return;
      if(z.effectPanel!=null){panel=z.effectPanel;draw()}
      if(z.factor!=null){idx=Number(z.factor);draw(true,'[data-factor="'+idx+'"]')}
      if(z.allyEr!=null){er=Number(z.allyEr);draw(true,'[data-ally-er="'+er+'"]')}
      if(z.swapCrit!=null){cr=1-cr;draw(true,'[data-swap-crit]')}
      if(z.effectDownload!=null)saveWeaponSheet('kirara-oracle-12-'+panel+'.csv',panel==='parts'?overallSheet(d):energySheet(b));
      if(z.factorCopy!=null)copy(home()+'?levers='+ids[idx]+'&panel='+panel+(panel==='energy'?'&axis='+r+'&crit='+cr+'&er='+er:''));
    });
  }catch{
    if(mount.isConnected)mount.innerHTML='<p>暂时无法核对拆解结果。</p><button class="textbtn" data-effect="pingmo">重新读取</button>';
  }
}
return {valid,validCurve,overallSheet,energySheet,link,open};
})();
