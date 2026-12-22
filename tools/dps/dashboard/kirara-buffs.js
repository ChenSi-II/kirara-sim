/* Exact 2³ paired trials of three named buff groups received by Yanfei. */
const buffStudy=(function supportPanel(){
const team='oracle',who=['pingmo','yelan','nicole'],colors=['#457493','#b77b33','#118574'];
const scope=[
  '合仪攻击力、固有天赋的元素伤害加成、涤尘附加伤害、满命暴伤',
  '固有天赋「妙转随心」的增伤',
  '战技、升阶天赋和二命的攻击力加成'
];
const flags=[1,2,4];
const labels=[['pingmo-major','pingmo-a4','pingmo-c6','pingmo-dust'],['yelan-a4'],['grace-of-kenosis','guidance-of-theosis','nicole-c2']];
const rate=x=>Number((x*100).toFixed(2))+'%';
const num=x=>Number.isFinite(x)&&x>=0;
const match=(u,v,t=.0011)=>Number.isFinite(u)&&Number.isFinite(v)&&Math.abs(u-v)<=t;
const sum=a=>a.reduce((x,y)=>x+y,0);
const possible=f=>f===2||f===3;
const cache=new Map();
function studyValid(doc,atlas,meta){
  const phase=atlas.phase,n=atlas.n,count=atlas.points.length;
  if(!possible(phase)||!doc||doc.version!=='direct-support-1'||doc.team!==team||atlas.team!==team||doc.phase!==phase||
     doc.engine!==meta.engine||doc.seedSpace!==meta.seedSpace||doc.sensor===doc.engine||doc.replay<4||
     JSON.stringify(doc.labels)!==JSON.stringify(labels)||doc.points?.length!==count||count!==39||
     doc.samples!==count*8*n||doc.comparisons!==count*7*n)return false;
  return doc.points.every((p,j)=>{
    const a=atlas.points[j];
    if(!a||p.team!==team||p.gold!==j+3||p.gold!==a.gold||p.seed!==a.seed||p.script!==a.script||
       p.n!==n||p.cells?.length!==8||p.effects?.length!==3||!p.total||
       !Number.isInteger(p.hits)||p.hits<=0||!(p.vapes>=0&&p.vapes<=p.hits)||
       !/^[a-f0-9]{64}$/.test(p.sequence))return false;
    const first=p.cells[0],end=p.cells[7];
    if(!match(first.mean,a.locked)||!match(p.total.mean,first.mean)||!match(p.total.delta,first.mean-end.mean,.002)||
       !num(p.total.half)||!match(sum(p.effects.map(q=>q[0])),p.total.delta,.003)||
       a.actors.some((actor,i)=>!match(actor.dps,first.members[i],.02)))return false;
    if(!p.cells.every((x,i)=>x.omit===i&&num(x.mean)&&x.members?.length===4&&x.members.every(num)&&
         num(x.direct)&&num(x.eye)&&x.direct+x.eye<=x.members[0]+.001&&match(sum(x.members),x.mean)&&
         x.members.slice(1).every((y,k)=>match(y,first.members[k+1]))&&
         match(x.lift?.delta,first.mean-x.mean,.002)&&match(x.lift.mean,first.mean)&&num(x.lift.half)))return false;
    return p.effects.every(([value,half],i)=>{
      const others=flags.filter(k=>k!==flags[i]),bit=flags[i];
      const change=m=>p.cells[m].mean-p.cells[m+bit].mean;
      const measured=(2*change(0)+2*change(7-bit)+change(others[0])+change(others[1]))/6;
      return num(half)&&match(value,measured,.002);
    });
  });
}
function link(key,gold,phase=2){
  if(key!==team||!possible(phase)||!enabled('buff'+phase))return '';
  return `<button class="learnLink studyLink" data-buff-group="${gold}" data-proof="${phase}"><span>${icon('compare',15)}队友给烟绯加了多少伤害</span><b>8 组 ${icon('right',14)}</b></button>`;
}
function title(mask,join='、'){
  return who.filter((_,i)=>mask&flags[i]).map(nameOf).join(join)||'无';
}
function tally(p){
  const main=p.cells[0],v=main.members[0];
  return `<section class="buffFirst">
    <div class="buffSplit"><span>烟绯个人 DPS<b>${fmt(v)}</b></span>
      <span>其中三组直接增益<b>${signed(p.total.delta)}</b></span></div>
    <div class="buffMeter" aria-hidden="true"><i style="width:${p.cells[7].members[0]*100/v}%"></i>
    ${p.effects.map(([x],i)=>`<i style="width:${Math.max(0,x*100/v)}%;background:${colors[i]}"></i>`).join('')}</div>
    <p>三组效果合计占烟绯伤害的 ${rate(p.total.delta/v)}。这些伤害已经计入烟绯个人 DPS。</p></section>
    <div class="buffLine"><span>队员</span><span>本人 DPS</span><span>给烟绯的增益</span></div>
    ${p.effects.map(([x,h],i)=>`<div class="buffLine">
      <span><i style="background:${colors[i]}"></i>${safe(nameOf(who[i]))}</span>
      <span>${fmt(main.members[i+1])}</span><b>${signed(x)} <small>± ${fmt(h)}</small></b></div>`).join('')}
    <p>按六种开启顺序平均分摊三组增益之间的交互。浅灰部分保留了挂水、减抗、减防和装备效果等其他贡献。</p>`;
}
function buttons(p,mask){
  const first=p.cells[0],chosen=p.cells[mask];
  const line=(label,x,y)=>`<div class="rollRow"><span>${label}</span><span>${fmt(x)}</span><b>${fmt(y)}</b></div>`;
  return `<div class="buffSwitch"><b>保留哪些效果</b>
     <button class="textbtn" data-buff-mask="${mask?0:7}">${mask?'全部开启':'全部关闭'}</button></div>
    <div class="buffKeys">${who.map((key,i)=>`<button data-buff-mask="${mask^flags[i]}" aria-pressed="${!(mask&flags[i])}">
    ${avatar(key,24)}<b>${safe(nameOf(key))}</b><small>${mask&flags[i]?'关':'开'}</small></button>`).join('')}</div>
    <div class="rollResult"><span>全队 DPS 变化<b class="${mask?'loss':''}">${signed(-chosen.lift.delta||0)} <em>± ${fmt(chosen.lift.half)}</em></b></span>
    <span>占原全队<b>${rate(-chosen.lift.delta/first.mean)}</b></span></div>
    <div class="rollRow"><span>DPS</span><span>全部开启</span><b>当前组合</b></div>
    ${line('全队',first.mean,chosen.mean)}
    ${line('烟绯',first.members[0],chosen.members[0])}
    ${line('重击本体',first.direct,chosen.direct)}
    ${line('法兽灼眼',first.eye,chosen.eye)}
    <p>${mask?'当前关闭'+safe(title(mask))+'对烟绯的下列增益。':'所有效果都已开启。'}每种组合都沿用原配装，逐场动作相同，队友伤害不变。单独关掉一项时，变化包含它和其他增益的交互。</p>
    <div class="buffNotes">${who.map((id,i)=>`<p><b>${safe(nameOf(id))}</b>${scope[i]}</p>`).join('')}</div>`;
}
function rows(doc,mask){
  return [['金数','保留直接增益','关闭直接增益','全队DPS','烟绯DPS','重击本体DPS','灼眼DPS','与全开之差','配对半宽','萍末本人','夜兰本人','尼可本人',
    ...who.flatMap(t=>[nameOf(t)+'分摊增益',nameOf(t)+'分摊半宽']),'场次','起始种子','配装和手法SHA256','动作序列SHA256'],
    ...doc.points.flatMap(p=>p.cells.filter(c=>mask==null||c.omit===mask).map(c=>[p.gold,title(7-c.omit),title(c.omit),c.mean,c.members[0],c.direct,c.eye,
      -c.lift.delta,c.lift.half,...c.members.slice(1),...p.effects.flat(),p.n,p.seed,p.script,p.sequence]))];
}
async function open(tier=12,remove=4,pick=2){
  const phase=+pick===3?3:2;
  if(!enabled('buff'+phase))return;
  dialog('队友对烟绯的直接增益','<div id="buffPanel" class="loading">正在核对逐金组合…</div>');
  const box=$('#buffPanel');
  try{
    const atlas=await roleAtlas.table(team,phase);
    const doc=cache.get(phase)||await getJSON('buff'+phase,index.meta.seedSpace);
    if(!studyValid(doc,atlas,index.meta))throw Error('support mismatch');
    if(!box.isConnected)return;
    cache.set(phase,doc);
    let p=doc.points.find(x=>x.gold===+tier)||doc.points[9],mask=Number.isInteger(+remove)&&+remove>=0&&+remove<=7?+remove:4;
    const draw=()=>{
      const stage=phase===2?'第三轮':'交叉复核';
      box.className='buffPane';
      box.innerHTML=`<div class="rollTop"><b>星谕 · ${stage}</b>
        <select id="buffGold" aria-label="选择金数">${doc.points.map(x=>`<option value="${x.gold}" ${x===p?'selected':''}>${x.gold} 金</option>`).join('')}</select>
        <button data-buff-share class="textbtn">${icon('share',15)} 分享</button></div>
        ${tally(p)}
        <div id="buffPick">${buttons(p,mask)}</div>
        <details class="armMethod"><summary>如何计算，哪些影响没有测</summary>
         <p>保留四位角色，只改变上列效果作用到烟绯身上的数值。用主案相同的 ${fmt(p.n)} 个种子遍历 8 种开关，检查出招时刻、重击蒸发、命中分组和队友伤害。原案的每一场都和主榜相符。</p>
         <p>挂水与反应、减抗与减防、武器、圣遗物和其他天赋仍然生效。数值只说明被开关的效果有多少收益，不能直接推断换人后的 DPS。关闭增益的组合只用于分析。</p>
         <p>上表先从三项都关闭开始，依次开启并记录每次带来的变化，对全部六种顺序取平均。每场先算分摊，再统计均值。± 为配对差值约 95% 区间半宽，未做多重比较校正。</p>
         <p>120 秒 · 本档起始种子 ${p.seed}。</p>
        </details>
        <button class="textbtn" data-buff-file>${icon('download',14)} 下载 39 档全部组合</button>
        <button class="learnLink" data-atlas="oracle" data-tier="${p.gold}" data-proof="${phase}"><span>查看星谕 ${p.gold} 金的队员画像</span>${icon('right',14)}</button>`;
      $('#dialogbody').scrollTop=0;
    };
    draw();
    box.addEventListener('change',e=>{
      if(e.target.id!=='buffGold')return;
      const next=doc.points.find(x=>x.gold===+e.target.value);
      if(next){p=next;draw();$('#buffGold',box).focus({preventScroll:true})}
    });
    box.addEventListener('click',e=>{
      const el=e.target.closest('button')?.dataset;
      if(!el)return;
      if(el.buffMask!=null){
        const before=mask,host=$('#dialogbody'),scroll=host.scrollTop;
        mask=+el.buffMask;
        $('#buffPick',box).innerHTML=buttons(p,mask);
        $('[data-buff-mask="'+before+'"]',box)?.focus({preventScroll:true});
        host.scrollTop=scroll;
      }
      if(el.buffShare!=null)copy(home()+'?buffs='+mask+'&budget='+p.gold+'&round='+phase+'#view=board&team=oracle&g='+p.gold+'&phase='+phase);
      if(el.buffFile!=null)saveWeaponSheet('kirara-oracle-buffs-'+phase+'.csv',rows(doc));
    });
  }catch{
    if(box.isConnected)box.innerHTML=`<p>暂时不能核对该轮增益与主案。</p>${link(team,+tier||12,phase)}`;
  }
}
return {link,open,studyValid,rows,tally,buttons};
})();
