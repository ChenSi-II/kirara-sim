'use strict';
const $ = (selector, scope=document) => scope.querySelector(selector);
const $$ = (selector, scope=document) => Array.from(scope.querySelectorAll(selector));
const glyphs = {
  activity:'M2 12h5l3-8 4 16 3-8h5', rank:'M4 20v-7h4v7zM10 20V4h4v16zM16 20V9h4v11z',
  clock:'M3 11a9 9 0 1 1 3 8M3 5v6h6M12 7v5l3 2',
  book:'M12 6Q7 2 2 5v14q5-3 10 0 5-3 10 0V5q-5-3-10 1v13',
  refresh:'M20 11a8 8 0 0 0-14-5l-3 4m0-6v6h6M4 13a8 8 0 0 0 14 5l3-4m0 6v-6h-6',
  search:'M19 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0zm-2 6 5 6',
  x:'M6 6l12 12M18 6 6 18',right:'M9 5l7 7-7 7',left:'M15 5l-7 7 7 7',
  down:'M6 9l6 6 6-6',arrow:'M4 12h16m-6-6 6 6-6 6',
  rise:'M2 17l7-7 4 4 8-9m-6 0h6v6',plus:'M12 5v14M5 12h14',
  share:'M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2m3 6a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2',
  compare:'M3 9h17l-5-5M21 15H4l5 5',filter:'M3 7h4M11 7h10M3 17h10M17 17h4M7 4v6h4V4zM13 14v6h4v-6z',
  chart:'M3 4v16h18M7 15l4-5 3 2 6-7',download:'M12 2v13m-5-5 5 5 5-5M4 15v5h16v-5',
  copy:'M9 8h11v13H9zM15 8V3H4v13h5', code:'M7 6l-6 6 6 6M17 6l6 6-6 6M14 3l-4 18',
  ok:'M4 12l5 5L20 6',list:'M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1',
  layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  target:'M21 12a9 9 0 1 1-9-9m4 9a4 4 0 1 1-4-4m0 4 9-9m-1-1v4h4',
  timer:'M21 14a9 9 0 1 1-18 0 9 9 0 1 1 18 0zM12 14l4-4M10 2h4',
  grid:'M3 4h18v16H3zM3 10h18M3 15h18M10 4v16',
  info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0zM12 11v5m0-9v.5',
  play:'M7 4l13 8-13 8z',bars:'M6 5v14M12 10v9M18 2v17',teams:'M4 20h6v-6H4zM14 20h6v-6h-6zM4 10h6V4H4zM14 10h6V4h-6z'
};
function icon(name, size=17) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${glyphs[name] || ''}"/></svg>`;
}
$$('[data-icon]').forEach(i => i.outerHTML = icon(i.dataset.icon,18));
const safe = text => String(text??'').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = x => Number.isFinite(x) ? Math.round(x).toLocaleString('en-US') : '—';
const pct = x => Number.isFinite(x) ? (x*100).toFixed(1)+'%' : '—';
const sign = x => x>0?'+':'';
const pad = x => String(x).padStart(2,'0');
const stamp = ts => {
  const t = new Date((ts+8*3600)*1000);
  return `${pad(t.getUTCMonth()+1)}-${pad(t.getUTCDate())} ${pad(t.getUTCHours())}:${pad(t.getUTCMinutes())}:${pad(t.getUTCSeconds())}`;
};
function elapsed(n) {
  if (n<60) return `${Math.floor(n)} 秒`;
  if (n<3600) return `${Math.floor(n/60)} 分 ${Math.floor(n%60)} 秒`;
  return `${Math.floor(n/3600)} 小时 ${Math.floor(n%3600/60)} 分`;
}
const palette=['#087f70','#de8030','#7862bd','#347fc0'];
const elements = {cryo:'冰',hydro:'水',pyro:'火',geo:'岩',electro:'雷',anemo:'风',dendro:'草'};
const stats = {'atk%':'攻击力%',atk:'攻击力','hp%':'生命值%',hp:'生命值','def%':'防御力%',def:'防御力',er:'充能效率',em:'元素精通',cr:'暴击率',cd:'暴击伤害',heal:'治疗加成'};
for (let [key,cn] of Object.entries(elements)) stats[key+'%']=cn+'元素伤害';
const labels = {vaporize:'重击蒸发率',melt:'霜华矢融化率',freeze:'冻结目标命中率',aggravate:'超激化触发率','plunge-vape':'下落蒸发率'};
const reactions = {freeze:'冻结',melt:'融化',vaporize:'蒸发',aggravate:'超激化',spread:'蔓激化',bloom:'绽放',overload:'超载',electrocharged:'感电',superconduct:'超导',stellar:'星超导',burning:'燃烧',shatter:'碎冰',stellarSwirl:'星扩散',lunarcrystallize:'月结晶',swirlCryo:'扩冰',swirlPyro:'扩火',swirlHydro:'扩水',swirlElectro:'扩雷'};
const metrics = ['','120 秒 DPS'];
const steps = {focus4:'4 金专场',pilot:'候选初测',screen:'粗筛',select:'复选',verify:'独立复测',control:'产球对照',compare:'新旧复测',race:'方案复赛',weave:'手法组合',alternative:'同金方案复测',inputs:'固定配装对照',cross:'配装手法交叉对照'};
const faces='albedo bennett charlotte chiori dehya escoffier faruzan fischl furina ganyu hutao keqing kirara mona nahida ningguang shenhe sucrose xiangling xianyun xiao xingqiu yanfei yelan zhongli'.split(' ');
const published={survey:true,budget:false,quest:false,technique:false,research:true,network:false,nicole:true,duet:true,profile:true,ablation:true,curve:true,joint:true,clock:true,effects:true,supply:true,axes:true,crit:true,buff2:true,buff3:false,tempo:true,four:true,fourReview:true,fourCross:true,fourCodes:true,local:true,localResult:true,roles2:true,roles3:false,armHistory:false,path:true,matched:true,followPilot:true,follow:false};
const buffLink=(...a)=>typeof buffStudy==='undefined'?'':buffStudy.link(...a);
const rollLink=(...a)=>typeof rollStudy==='undefined'?'':rollStudy.link(...a);
const atlasLink=(...a)=>typeof roleAtlas==='undefined'?'':roleAtlas.link(...a);
const effectLink=(...a)=>typeof partyEffects==='undefined'?'':partyEffects.link(...a);
const jointLink=(...args)=>typeof partyFrontier==='undefined'?'':partyFrontier.link(...args);
const jointIndex=data=>typeof partyFrontier==='undefined'?null:partyFrontier.digest(data?.joint);
const jointMemory=(now,old)=>typeof partyFrontier==='undefined'?{}:partyFrontier.memory(now,old);
const tempoLink=(key='')=>typeof tempoStudy==='undefined'?'':tempoStudy.link(key);
const gearStudyLink=(k='',mini=false)=>typeof partyStudy==='undefined'?'':partyStudy.link(k,mini);
const portraitLink=(mini=false)=>typeof partyProfile==='undefined'?'':partyProfile.link(mini);
const enabled=key=>fieldEdition?false:classic?key==='research':published[key];
const edition=typeof location!=='undefined'&&new URLSearchParams(location.search).get('edition');
const classic=edition==='classic';
const liyueEdition=edition==='liyue';
const fieldEdition=edition==='field'||liyueEdition;
const leadRole=liyueEdition?'站场角色':'主 C';
const scoutPage=!fieldEdition&&typeof location!=='undefined'&&new URLSearchParams(location.search).has('scout');
const dataPrefix=fieldEdition?'kirara-120-'+edition+'-':classic?'kirara-120-':'kirara-120-c1-';
const home=()=>location.origin+'/'+(fieldEdition||classic?'?edition='+edition:'');
const S = {role:'ganyu',alt:0,altAt:0,view:'board',phase:null,fromPhase:null,toPhase:null,team:'frost',gold:12,metric:1,mode:'exact',compare:[],q:'',family:'all',tab:'gear',rankBy:'score',rankQuery:'',runFilter:'all',picks:[]};
let index, pulse, teams={}, catalog, clockOffset=0, activeDoc=null, jobNum=0, revision, busy=false, offline=false, timer, notifyTimer;
const memory = new Map();
function now() {return Math.floor((Date.now()+clockOffset)/1000)}
function status() {
  if (!pulse) return ['wait','连接中'];
  if (offline) return ['wait','连接中断'];
  if (pulse.status==='complete') return ['done',pulse.counts.at(-1)===pulse.total?'全部完成':
    pulse.counts[pulse.phase]<pulse.total?'本批完成':'本轮完成'];
  if (pulse.status==='paused') return ['wait','已暂停'];
  if (pulse.status==='error') return ['bad','运行异常'];
  if (now()-pulse.ts > 35) return ['wait','心跳延迟'];
  const newest = Math.max(0,...pulse.workers.map(w=>w.updated));
  if (newest && now()-newest > 150) return ['wait','等待任务响应'];
  return ['ok','计算中'];
}
const chosen = () => teams[S.team];
const allSelected=()=>[chosen(),...S.compare.map(k=>teams[k])].filter(Boolean);
const nameOf = k => catalog.characters[k]?.name || k;
const firstGold=()=>Math.min(...index.teams.map(t=>t.min));
const lastGold=()=>Math.max(...index.teams.map(t=>t.max));
const maxGold=t=>S.mode==='cap'?lastGold():t.max;
function refGold(t,g) {
  const value=Math.max(t.min,Math.min(maxGold(t),Math.round(Number.isFinite(g)?g:t.min)));
  if(!t.milestones||S.mode==='cap')return value;
  return t.points.reduce((best,p)=>Math.abs(p[0]-value)<Math.abs(best-value)?p[0]:best,t.min);
}
function stepGold(direction){
  const t=chosen();
  if(S.view!=='board'||!t.milestones||S.mode==='cap')return S.gold+direction;
  const p=direction>0?t.points.find(p=>p[0]>S.gold):t.points.findLast(p=>p[0]<S.gold);
  return p?.[0]??S.gold;
}
function point(t,g=S.gold,mode=S.mode,metric=S.metric) {
  if (!t || g<t.min || mode==='exact'&&g>t.max) return null;
  const match=t.points.find(p=>p[0]===g);
  if (mode==='exact') return match||null;
  return t.points.filter(p=>p[0]<=g&&Number.isFinite(p[metric])).reduce((a,p)=>
    !a||a[metric]<p[metric]||a[metric]===p[metric]&&p[0]<a[0]?p:a,null);
}
const aliases={vesna:'薇丝纳 薇丝娜 薇斯纳',anastasya:'安娜 安娜丝塔夏',wriothesley:'莱欧 莱欧斯利',
  kamisatoayaka:'绫华 神里 神里绫华 白鹭',pingmo:'萍末 莲花',qingping:'青枰 棋子',vodyanitsa:'沃雅妮莎 沃雅'};
function matches(t,q) {
  const str=[t.id,t.title,t.family,...t.names,...t.names.map(nameOf),...t.names.map(k=>aliases[k]||'')].join(' ').toLowerCase();
  return q.trim().toLowerCase().split(/[\s,，、]+/).every(k=>str.includes(k));
}
function clearPlan(){
  S.alt=0;S.altAt=0;S.duo=null;
}
function nextTeam(key,role=S.role) {
  if (!teams[key]) return;
  const prev=S.team;
  clearPlan();S.phase=null;S.fromPhase=null;S.toPhase=null;
  S.team=key;
  S.role=chosen().names?.includes(role)&&!(fieldEdition&&index.meta.drivers?.includes(role))?role:chosen().names?.[0];
  if(S.compare.includes(key)) S.compare=S.compare.map(k=>k===key?prev:k);
  S.gold=refGold(chosen(),S.gold);
  S.tab='gear';
  if (S.q && !matches(chosen(), S.q)) S.q='';
  if (S.family!=='all' && S.family!==chosen().family) S.family='all';
}
function readHash() {
  const p=new URLSearchParams(location.hash.slice(1));
  S.view=['board','rank','runs','changes'].includes(p.get('view')) ? p.get('view'):'board';
  if(S.view==='changes'){
    const range=p.get('range');
    changeQuery=p.get('topic')==='nicole'?'烟绯 尼可':'';
    changeRange=phaseWindow(range)||timeSpan(range)||timeWindows.includes(range)?range:'visit';
    changeGold=/^(0|[1-9][0-9]?)$/.test(p.get('gold'))&&+p.get('gold')<=lastGold()?p.get('gold'):'all';
    changeKind=['all','gain',phaseWindow(changeRange)?'down':'new','other'].includes(p.get('result'))?p.get('result'):'all';
    changeSort=['gain','percent','recent','count'].includes(p.get('order'))?p.get('order'):'gain';
  }
  const showNicole=scoutPage||openRoster==='yanfei'||openWork==='nicole';
  const fallback=!classic&&showNicole&&teams.oracle?.points.length?'oracle':index.teams[0].id;
  S.team=Object.hasOwn(teams,p.get('team'))?p.get('team'):fallback;
  S.role=chosen().names?.includes(p.get('role'))?p.get('role'):chosen().names?.[0];
  const variantPattern=fieldEdition?/^[1-9]\d?$/:/^[1-9]$/;
  S.alt=S.view==='board'&&variantPattern.test(p.get('alt'))?+p.get('alt'):0;
  if(fieldEdition){
    S.rankDriver=index.meta.drivers.includes(p.get('driver'))?p.get('driver'):'';
    S.rankRite=['yes','no'].includes(p.get('rite'))?p.get('rite'):'';
    S.rankExtent=['full','milestones'].includes(p.get('coverage'))?p.get('coverage'):'';
    S.rankBy=['personal','delta'].includes(p.get('sort'))?p.get('sort'):'score';
  }
  S.altAt=S.alt&&/^\d{10}$/.test(p.get('at'))?+p.get('at'):0;
  S.mode=p.get('mode')==='cap'?'cap':'exact';
  S.leadBy=fieldEdition&&index.specialists&&p.get('by')==='focus'?'focus':p.get('by')==='personal'?13:1;
  const startPrice=fieldEdition||!classic&&showNicole&&S.view==='board'&&enabled('four')&&teams[S.team].names?.includes('nicole')?4:12;
  const price=p.has('g') && p.get('g')!==''?Number(p.get('g')):startPrice;
  S.gold=Math.max(firstGold(),Math.min(lastGold(),Math.round(Number.isFinite(price)?price:12)));
  if(fieldEdition&&S.view==='board'&&!Object.hasOwn(teams,p.get('team'))){
    const target=index.meta.drivers?.includes(p.get('driver'))?p.get('driver'):index.meta.drivers[0];
    const range=index.meta.ranges?.[target];
    if(range&&p.has('driver'))S.gold=Math.max(range[0],Math.min(S.gold,S.mode==='cap'?lastGold():range[1]));
    S.team=driverBest(target,S.gold)?.team.id||index.teams.find(t=>point(t,S.gold))?.id||fallback;
    S.role=chosen().names[0];
  }
  if (S.view==='board') S.gold=refGold(chosen(),S.gold);
  S.metric=1;
  if(!p.has('g')&&S.view==='board'&&!point(chosen())&&chosen().points.length)
    S.gold=chosen().points.at(-1)[0];
  S.compare=Array.from(new Set((p.get('vs')||'').split(',').filter(k=>k!==S.team && Object.hasOwn(teams,k)))).slice(0,3);
  S.phase=/^[012]$/.test(p.get('phase'))?+p.get('phase'):null;
  S.fromPhase=/^[012]$/.test(p.get('from'))?+p.get('from'):null;
  S.toPhase=S.fromPhase!==null&&/^[123]$/.test(p.get('to'))&&+p.get('to')>S.fromPhase?+p.get('to'):null;
  S.tab=['gear','combat','script','table'].includes(p.get('tab'))?p.get('tab'):'gear';
  S.swap=S.view==='board'?p.get('swap'):null;
  S.duo=S.view==='board'&&S.tab==='combat'&&/^[0-5]-[0-5]$/.test(p.get('duo'))?p.get('duo'):null;
}
function storeHash(push=false) {
  const p=new URLSearchParams({view:S.view,team:S.team,g:S.gold});
  if(S.role&&S.role!==chosen().names?.[0])p.set('role',S.role);
  if(S.alt&&S.view==='board'){
    p.set('alt',S.alt);
    if(S.altAt)p.set('at',S.altAt);
  }
  if(S.metric!==1)p.set('m',S.metric);
  if(S.mode==='cap')p.set('mode',S.mode);
  if(fieldEdition&&S.view==='changes'&&(S.leadBy===13||S.leadBy==='focus'))p.set('by',S.leadBy==='focus'?'focus':'personal');
  if(fieldEdition&&S.view==='rank'){
    if(S.rankDriver)p.set('driver',S.rankDriver);
    if(S.rankRite)p.set('rite',S.rankRite);
    if(S.rankExtent)p.set('coverage',S.rankExtent);
    if(S.rankBy!=='score')p.set('sort',S.rankBy);
  }
  if(S.compare.length)p.set('vs',S.compare.join(','));
  if(S.tab!=='gear')p.set('tab',S.tab);
  if(S.duo&&S.tab==='combat'&&S.view==='board')p.set('duo',S.duo);
  if(S.phase!==null&&S.view==='board'&&(S.tab!=='table'||S.alt))p.set('phase',S.phase);
  if(S.fromPhase!==null&&S.view==='board'&&S.tab!=='table'){
    p.set('from',S.fromPhase);
    if(S.toPhase!==null)p.set('to',S.toPhase);
  }
  if(S.view==='changes'){
    if(changeRange!=='visit')p.set('range',changeRange);
    if(changeQuery==='烟绯 尼可')p.set('topic','nicole');
    if(changeGold!=='all')p.set('gold',changeGold);
    if(changeKind!=='all')p.set('result',changeKind);
    if(changeSort!=='gain')p.set('order',changeSort);
  }
  const target='#'+p;
  if(location.hash!==target)history[push?'pushState':'replaceState'](null,'',target);
}

const previewMarks={
  sandrone:'<path fill="#596886" d="m23 4 10 0 2 7 7-2 6 7-3 7 7 2v8l-7 2 3 7-7 6-7-3-2 7h-9l-2-7-7 3-6-7 3-7-7-2v-9l7-2-3-7 7-6 7 3z"/><circle cx="28" cy="28" r="16" fill="#e9fdff" stroke="#e1b566" stroke-width="3"/><path fill="#4889ae" d="M28 13 39 28 28 43 17 28z"/><path fill="#ffe8a4" d="M28 19 32 27 28 36 24 27z"/>',
  odette:'<path fill="#4589a9" d="M34 9C20 5 12 15 21 24q7 7 5 10Q15 24 6 24q5 20 24 20 16-1 20-20-8-1-18 8c5-13-16-13-7-18q5-2 9 6l7-5z"/><path fill="#f7ffff" d="M12 27q9 3 16 11 5-7 16-10-4 13-17 13-11-1-15-14"/><path fill="#dd9d3a" d="m31 18 12-3-9 7zm5-14-1 7-6-4 6-1z"/><path d="M12 47q15 3 31 0" stroke="#4589a9" fill="none" stroke-width="2.4" stroke-linecap="round"/>',
  vesna:'<path fill="#25857d" d="M12 44c3-27 4-29 35-37-7 30-13 33-35 37"/><path fill="none" d="m9 49 33-36m-20 23 13-2m-7-5V16" stroke="#f3ffec" stroke-width="3" stroke-linecap="round"/><path fill="#e3a051" d="m12 5 3 7 7 3-7 3-3 7-3-7-7-3 7-3zm30 28 2 6 6 2-6 2-2 6-2-6-6-2 6-2z"/>',
  cyno:'<path fill="#513973" stroke="#c49541" stroke-width="2" d="M10 5 24 19h8L46 5l-4 30-14 15-14-15z"/><path fill="#d9c5ff" d="M14 14 24 25h8l10-11-4 15-10 13-10-13z"/><path fill="#392849" d="m16 25 10 5-6 2zm24 0-10 5 6 2zM28 14l5 9-5 5-5-5z"/><circle cx="28" cy="21" r="3" fill="#f1c666"/>',
  wriothesley:'<path d="M10 30V16q4-5 8-1V9q4-4 9 0v3q4-6 9-1v5q6-4 9 2v14l-8 10H18z" fill="#52627a" stroke="#344057" stroke-width="2"/><path d="M18 14v12m9-14v14m9-10v11M13 29h30" stroke="#d4e9ed" stroke-width="3"/><path fill="#a44653" d="m13 36 30-2-3 13-22 1z"/><path fill="#c2efff" d="m28 33 6 7-6 7-6-7z"/>',
  nicole:'<circle cx="28" cy="28" r="19" fill="#492e52" stroke="#d99156" stroke-width="2"/><path d="M11 34Q22 28 25 13L29 8Q30 21 41 28L46 33Q29 43 11 34Z" fill="#a75c75" stroke="#ffe1ae" stroke-width="1.7"/><path d="M8 33Q25 29 47 25L50 29Q37 35 13 37Z" fill="#f2b650" stroke="#64405f" stroke-width="1.2"/><path d="M29 14L32 24L41 27L32 30L29 41L26 30L17 27L26 24Z" fill="#fffae6"/><path d="M29 22L32 27L29 32L26 27Z" fill="#eb9272"/><path d="M14 11L16 16L21 18L16 20L14 25L12 20L7 18L12 16Z" fill="#fff7d3"/>',
  anastasya:'<path fill="#277293" d="M10 17l11 8 7-15 7 15 11-8-5 21H15z"/><path fill="#effdff" d="M10 17l16 18-11-4zm36 0L30 35l11-4zM28 10l6 14-6 11-6-11z"/><path fill="#f4bd57" d="M28 18l4 7-4 6-4-6zM14 39h28l-1 4H15z"/><path d="M18 45q10-3 20 0" fill="none" stroke="#29789e" stroke-width="2.6" stroke-linecap="round"/><circle cx="10" cy="16" r="2.4" fill="#bf8842"/><circle cx="46" cy="16" r="2.4" fill="#bf8842"/>',
  mitya:'<path d="M28 7l7 9 11 2-3 11 2 11-11 2-6 7-7-8-10-1 2-11-3-11 11-2z" fill="#5a487c"/><circle cx="28" cy="28" r="13" fill="#c2aff4" stroke="#f8eeff" stroke-width="2.4"/><path d="M32 10L18 30h8l-2 15 14-20h-8z" fill="#fff6c8" stroke="#65499d" stroke-width="1.6"/>',
  danica:'<circle cx="28" cy="29" r="14" fill="#f2e7ff" stroke="#b6a0de" stroke-width="2"/><path d="M28 18v24M14 25h28M11 31c1 11 13 12 17 16 4-4 16-5 17-16" fill="none" stroke="#715198" stroke-width="4.5" stroke-linecap="round"/><circle cx="28" cy="14" r="5.5" fill="#fffaee" stroke="#715198" stroke-width="3.2"/><path d="M28 33l-7-7q-2-8 7-5 9-3 7 5z" fill="#ffafaa" stroke="#fff5e3" stroke-width="1.5"/>',
  valeriy:'<path d="M28 8q-8 6-17 7c0 17 6 25 17 33 11-8 17-16 17-33q-9-1-17-7z" fill="#3c4268" stroke="#e9b150" stroke-width="2.4"/><path d="M28 11q8 5 14 6c0 13-6 22-14 27z" fill="#796bab"/><path d="M28 15l4 9 9 2-9 3-4 11-4-11-9-3 9-2z" fill="#fff6de"/><path d="M28 22l3 5-3 6-3-6z" fill="#e9ad4b"/>'
};
function initials(k) {
  const lotus='<path d="M28 44C20 35 17 25 28 10Q42 27 28 44ZM26 44Q7 41 7 21Q20 26 26 44ZM30 44Q49 41 49 21Q36 26 30 44Z" fill="#e7faff" stroke="#4a9eb4" stroke-width="1.5"/><path d="M28 43Q17 39 5 43Q16 49 28 45Q39 49 51 43Q40 38 28 43Z" fill="#3a9993"/><path d="M28 36L24 28L28 20L32 28Z" fill="#e4b86d"/>';
  const go='<g transform="rotate(35 28 28)"><rect x="12" y="12" width="32" height="32" rx="4" fill="#dbf2f3" stroke="#428799" stroke-width="2"/><path d="M23 13v30m10 0V13M13 23h30M13 33h30" stroke="#68a8b6" stroke-width="1.4"/></g><circle cx="34" cy="24" r="7" fill="#215363"/><circle cx="24" cy="34" r="7" fill="#fffef6" stroke="#75a9ae" stroke-width="1.4"/><path d="M18 12l1.8 4.2L24 18l-4.2 1.8L18 24l-1.8-4.2L12 18l4.2-1.8Z" fill="#e6a142"/>';
  return `<svg viewBox="0 0 56 56" aria-hidden="true">${previewMarks[k]||(k==='pingmo'?lotus:go)}</svg>`;
}
function avatar(k, size=36) {
  const m=catalog.characters[k], title=safe(nameOf(k));
  const at=faces.indexOf(k);
  const face=k==='kamisatoayaka'?'<img src="/imgs/kirara-ayaka.webp" width="100%" height="100%" alt="">':at>=0?`<i class="portrait" style="background-position:${(at%5)*25}% ${Math.floor(at/5)*25}%"></i>`:
      (previewMarks[k]||['pingmo','qingping'].includes(k))?initials(k):`<i class="monogram">${title.slice(0,1)}</i>`;
  return `<span title="${title}" aria-label="${title}" role="img" class="avatar ${m.element}" style="--size:${size}px" data-initial="${title.slice(0,1)}">${face}</span>`;
}
function faceRow(t,size=32) {
  return `<span class="faces">${t.names.map(k=>avatar(k,size)).join('')}</span>`;
}
function msg(text) {
  $('#message').textContent=text;$('#message').hidden=false;
  clearTimeout(notifyTimer);notifyTimer=setTimeout(()=>$('#message').hidden=true,2900);
}
function dialog(title,body,wide=false) {
  const d=$('#modal');
  $('#dialogtitle').textContent=title;
  $('#dialogbody').innerHTML=body;
  d.classList.toggle('wide',wide);
  if(!d.open)d.showModal();
  $('#dialogbody').scrollTop=0;
}
function saveFile(name,content,mime='text/plain') {
  const a=document.createElement('a');
  const url=URL.createObjectURL(new Blob([content],{type:mime+';charset=utf-8'}));
  a.href=url;a.download=name;
  document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),3000);
}
async function copy(text) {
  try {await navigator.clipboard.writeText(text);msg('已复制到剪贴板')}
  catch {
    dialog('复制内容',`<textarea id="manual-copy" readonly rows="9">${safe(text)}</textarea>`);
    $('#manual-copy').select();
  }
}
function pulseLine(w=145,h=30,source=pulse.history) {
  const data=source.slice(1).map(([t,s],i)=>(s-source[i][1])/Math.max(1,t-source[i][0]));
  if (!data.length)return '';
  const max=Math.max(1,...data)*1.08;
  const x=i=>source===pulse.history?(i+32-data.length)*w/32:i*w/Math.max(1,data.length-1);
  const y=v=>h-1-v/max*(h-2);
  return `<svg class="wave" preserveAspectRatio="none" viewBox="0 0 ${w} ${h}" aria-hidden="true">
    <path d="M${x(0)} ${h} ${data.map((v,i)=>`L${x(i)} ${y(v)}`).join(' ')} V${h}Z" fill="currentColor" opacity=".13"/>
    <polyline points="${data.map((v,i)=>`${x(i)},${y(v)}`).join(' ')}" stroke="currentColor" fill="none" stroke-width="1.6" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>`;
}
const stageName=i=>index.meta.phases[i]?.label||'计算';
function updateAge() {
  if(!pulse)return;
  const [key,title]=status();
  const ago=Math.max(0,now()-pulse.ts);
  $$('.pulse-status').forEach(el=>{el.className=`status pulse-status ${key}`;el.innerHTML=`<i class="light"></i>${title}`});
  $$('.age').forEach(el=>el.textContent=key==='ok'||key==='wait'?`${elapsed(ago)}前更新`:stamp(pulse.ts).slice(0,-3));
  const hero=$('#heartbeat');
  if(hero?.dataset?.fourDate&&key==='done'){
    $('.pulse-status',hero).innerHTML='<i class="light"></i>复核完成';
    $('.age',hero).textContent=stamp(+hero.dataset.fourDate).slice(0,-3);
  }
  if(hero?.dataset?.background==='1'&&workload&&!offline&&now()-workload.ts<65){
    const badge=$('.pulse-status',hero);
    badge.className='status pulse-status ok';
    const live=workState()?.charge?.active||[];
    badge.innerHTML='<i class="light"></i>'+(live.length||typeof fourStudy!=='undefined'&&fourStudy.live()?'计算中':'搜索中');
    $('.age',hero).textContent=elapsed(Math.max(0,now()-workload.ts))+'前更新';
  }
}
function liveTasks(workers){
  return workers.map(w=>{
    const title=teams[w.team]?.title||w.team;
    const label=['learn','tempoFit'].includes(w.step)?'七队共享':title.split(' · ').at(-1);
    const price=w.gold==null?'训练':w.gold+'金';
    const line=title+' '+(w.gold==null?'训练':w.gold+' 金')+' · '+(steps[w.step]||chargePhases[w.step]||'计算中');
    return `<span title="${safe(line)}" aria-label="${safe(line)}">${safe(label)} ${price}</span>`;
  }).join('');
}
// Show the active cohort, but never conceal a worker outside that cohort.
function currentFocus(state){
  if(!state||!state.fresh||!state.focus||state.current.some(t=>!inQueue(t,state.focus)))return null;
  const list=state.rows.filter(t=>inQueue(t,state.focus));
  if(!list.length||pulse.status==='running'&&pulse.batch?.some(k=>!list.some(t=>t.id===k)))return null;
  const active=state.current.filter(t=>t.search).map(t=>({team:t.id,gold:t.search[1],step:t.search[2]}));
  const main=[0,1,2,3].map(i=>list.reduce((s,t)=>s+t.main[i],0));
  const charge=state.focus==='nicole'?state.charge:null;
  return {...cohort(state,state.focus),active,main,charge,ids:list.map(t=>t.id)};
}
function bannerProgress(){
  const [type]=status(), group=currentFocus(workState());
  const batch=group&&group.main[pulse.phase]!=null;
  if(type==='done'&&group?.charge?.active.length){
    const {stage,totals,labels,counts,active}=group.charge;
    const workers=active.slice(0,3).map(([team,gold,step])=>({team,gold,step}));
    const count=stage>=17?extraStageTotals(group.charge,stage)[0]:counts[stage]??group.charge.aux?.[stage-5]??0;
    const total=stageLimit(group.charge,stage);
    return {type,count,total,workers,background:true,isActive:true,label:labels[stage]};
  }
  const four=type==='done'&&group?.key==='nicole'&&typeof fourStudy!=='undefined'&&fourStudy.live();
  if(four)return four;
  const focus=typeof fourStudy==='undefined'||!scoutPage&&S.view!=='runs'?null:fourStudy.current();
  if(type==='done'&&focus&&typeof localStudy!=='undefined'&&localStudy.live())return localStudy.live();
  if(type==='done'&&focus&&typeof localStudy!=='undefined'&&localStudy.completed()&&!group?.active.length){
    return {type,count:2,total:2,workers:[],background:false,isActive:false,label:'4 金同预算对照',fourDate:localStudy.completed()};
  }
  if(type==='done'&&focus?.published[1]&&focus.tally[2]===7&&!group?.active.length&&
     (!group||group.key==='nicole')){
    return {type,count:7,total:7,workers:[],background:false,isActive:false,label:'4 金复核',fourDate:focus.published[1]};
  }
  const background=type==='done'&&group?.active.length;
  const count=background?group.searched:batch?group.main[pulse.phase]:pulse.counts[pulse.phase]||0;
  const total=batch?group.slots:pulse.total;
  const workers=background?group.active.slice(0,3):pulse.workers;
  const isActive=!!((background||type==='ok')&&workers.length);
  return {type,count,total,workers,background:!!background,isActive,label:background?'手法搜索':stageName(pulse.phase)};
}
function drawHero() {
  $(`[data-edition="${fieldEdition?edition:scoutPage?'scout':classic?'classic':'c1'}"]`)?.setAttribute('aria-current','page');
  if(fieldEdition){
    $('.hero h1').textContent=liyueEdition?'璃月与联动队 DPS 看板':'主 C 队伍 DPS 看板';
    document.title=(liyueEdition?'璃月与联动队':'七位主 C')+' · Kirara Sim 队伍 DPS 看板';
    $('[data-view="board"][type="button"]').innerHTML=icon('activity')+'队伍看板';
    $('[data-view="changes"]').innerHTML=icon('rise')+'逐金总览';
  }
  const {type,count,total,workers,background,isActive,label,fourDate}=bannerProgress();
  const progress=Math.min(100,100*count/Math.max(1,total));
  const available=index.teams.reduce((sum,t)=>sum+t.points.length,0);
  const samples=scoutPage?liveSampleCount(pulse,workload?.charge)+(typeof fourStudy==='undefined'?0:fourStudy.addCount(fourStudy.current())):pulse.samples;
  $('#metrics').innerHTML=`<span><b>${index.teams.filter(t=>t.points.length).length}</b> 队上榜</span><span><b>${fmt(available)}</b> 个档位</span><span><b>${fmt(samples)}</b> 场模拟</span>`;
  $('#ver').textContent=index.meta.version;
  $('#edition').textContent=classic?'旧榜 · 一命计费':'六人一命免费';
  $('#heartbeat').innerHTML=`<span class="livehead"><span class="pulse-status"></span><span class="age"></span>${icon('right',14)}</span>
    <span class="livework">${safe(label)}<span><b>${count}</b> / ${total}</span></span>
    <span class="liveline"><i style="width:${progress}%"></i></span>
    <span class="livefoot${isActive?' hasJobs':''}" data-lanes="${workers.length}">${isActive?liveTasks(workers):type==='done'?'查看本轮运行记录':'查看计算记录'}${isActive&&!background?pulseLine():icon('arrow',15)}</span>`;
  $('#heartbeat').dataset.background=background?'1':'0';
  $('#heartbeat').dataset.fourDate=fourDate||'';
  updateAge();
}
function findBar(value, id, placeholder='搜索角色或队伍') {
  return `<label class="find">${icon('search',16)}<input type="search" id="${id}" aria-label="${placeholder}" placeholder="${placeholder}" autocomplete="off" value="${safe(value)}"></label>`;
}
function priceControl(min,max) {
  return `<div class="price" aria-label="当前金数">
    <button type="button" aria-label="减少一金" data-inc="-1" ${S.gold<=min?'disabled':''}>${icon('left',15)}</button>
    <label><input type="number" aria-label="金数" id="gold" min="${min}" max="${max}" value="${S.gold}" inputmode="numeric">金</label>
    <button type="button" aria-label="增加一金" data-inc="1" ${S.gold>=max?'disabled':''}>${icon('right',15)}</button>
  </div>`;
}
function controls() {
  return `<div class="settings">
    <button class="textbtn cycleBtn" data-act="strategy">${icon('info',15)}队伍思路</button>
    <label class="mode"><select id="mode" aria-label="预算口径"><option value="exact" ${S.mode==='exact'?'selected':''}>恰好花完</option><option value="cap" ${S.mode==='cap'?'selected':''}>预算内最高</option></select>${icon('down',14)}</label>
  </div>`;
}
function focusedScore(t,g=S.gold){
  if(fieldEdition)return null;
  return typeof fourStudy!=='undefined'&&S.metric===1?fourStudy.score(t.id,g):null;
}
function teamList(refreshOnly=false) {
  const items=(S.showAll?index.teams:roleTeams(S.role)).filter(t=>matches(t,S.q)&&(S.family==='all'||t.family===S.family));
  $('#count').textContent=items.length;
  const current=$$('#teamList .teamline');
  const score=t=>{
    const special=focusedScore(t);
    if(special)return fmt(special);
    const p=point(t);
    return p?fmt(p[S.metric]):S.gold<t.min||S.gold>maxGold(t)?`${t.min}–${t.max} 金`:t.milestones?'本档未测':'待计算';
  };
  if(refreshOnly && current.length && items.length===current.length && items.every((t,i)=>t.id===current[i].dataset.team)) {
    for(let i=0;i<items.length;i++){
      const label=$('.lineDps',current[i]), value=score(items[i]);
      if(label.textContent!==value)label.textContent=value;
      const special=!!focusedScore(items[i]);
      label.classList.toggle('focusedScore',special);
      label.title=special?'4 金专场 · 独立复测':`${S.gold} 金 · ${metrics[S.metric]}`;
    }
    return;
  }
  $('#teamList').innerHTML=items.length?items.map(t=>{
    return `<button class="teamline" data-team="${t.id}" aria-pressed="${S.team===t.id}">
      <span class="lineHead"><b>${safe(t.title)}</b><span class="family">${t.milestones?'重点档':safe(t.family)}</span></span>
      <span class="lineBody">${faceRow(t,34)}<span class="lineDps${focusedScore(t)?' focusedScore':''}" title="${focusedScore(t)?'4 金专场 · 独立复测':S.gold+' 金 · '+metrics[S.metric]}">${score(t)}</span></span>
    </button>`;
  }).join(''):`<div class="empty">没有匹配的队伍<button class="textbtn" data-act="reset">清空筛选</button></div>`;
}
function side() {
  const filters=['all',...new Set(index.teams.map(t=>t.family))];
  return `<aside class="panel sidebar" aria-label="切换队伍">
    <div class="sideTop">
      <div class="split"><h2>队伍列表 <span id="count" class="count"></span></h2><label class="filter">${icon('filter',15)}<select id="family" aria-label="筛选队伍类型">${filters.map(k=>`<option value="${k}" ${S.family===k?'selected':''}>${k==='all'?'全部':safe(k)}</option>`).join('')}</select>${icon('down',12)}</label></div>
      <div class="roleScope"><button data-scope="role" aria-pressed="${!S.showAll}">${avatar(S.role,23)} ${safe(nameOf(S.role))}</button><button data-scope="all" aria-pressed="${!!S.showAll}">全部队伍</button></div>
      ${findBar(S.q,'search')}
      <div class="split eyebrow"><span>队伍成员</span><span id="sideprice">${S.gold} 金 · ${metrics[S.metric]}</span></div>
    </div>
    <div id="teamList"></div>
  </aside>`;
}
// Compare two disjoint groups with the same on-field character.
let squad=null;
function drivers(){
  const count=new Map();
  for(const t of index.teams)count.set(t.names[0],(count.get(t.names[0])||0)+1);
  return [...count].filter(([,n])=>n>1);
}
function squadChoices(driver){
  const rows=index.teams.filter(t=>t.names[0]===driver);
  const names=[...new Set(rows.flatMap(t=>t.names.slice(1)))].filter(k=>!rows.every(t=>t.names.includes(k)));
  const list=names.map(k=>({id:k,title:nameOf(k),labels:['有'+nameOf(k),'无'+nameOf(k)]}));
  const preferred=[...(driver==='yanfei'?['nicole']:driver==='xiao'?['xianyun']:[]),
    'pingmo','qingping','zhongli','yelan','furina','xianyun','bennett','nicole'];
  const order=k=>preferred.includes(k)?preferred.indexOf(k):preferred.length;
  list.sort((a,b)=>order(a.id)-order(b.id));
  if(driver==='ganyu'&&rows.every(t=>['freeze','melt'].includes(t.goal))&&new Set(rows.map(t=>t.goal)).size>1)
    list.unshift({id:'reaction',title:'冰水和融化',labels:['冰水','融化']});
  return list;
}
function singleSwaps(driver,base){
  const rows=index.teams.filter(t=>t.names[0]===driver);
  const pairs=[];
  for(let i=0;i<rows.length;i++)for(let j=i+1;j<rows.length;j++){
    let a=rows[i],b=rows[j];
    const shared=a.names.filter(n=>b.names.includes(n));
    if(shared.length!==3)continue;
    const nicoleDiff=a.names.includes('nicole')!==b.names.includes('nicole');
    if(nicoleDiff?b.names.includes('nicole'):b.id===base)[a,b]=[b,a];
    const labels=[a,b].map(t=>nameOf(t.names.find(n=>!shared.includes(n))));
    const here=[a.id,b.id].includes(base);
    const changing=[a,b].map(t=>t.names.find(n=>!shared.includes(n)));
    const priority=(here?0:8)+(changing.includes('nicole')?0:3)+(changing.includes('bennett')?0:1);
    const title=labels.join(' / ')+' · '+shared.slice(1).map(nameOf).join('、');
    pairs.push({id:'pair-'+a.id+'-'+b.id,title,labels,shared,priority,here});
  }
  return pairs.sort((a,b)=>a.priority-b.priority);
}
function squadBuckets(names,cut){
  if(cut.startsWith('pair-')){
    const [,a,b]=cut.split('-');
    return [names.filter(t=>t.id===a),names.filter(t=>t.id===b)];
  }
  const filter=t=>cut==='reaction'?t.goal==='freeze':t.names.slice(1).includes(cut);
  return [names.filter(filter),names.filter(t=>!filter(t))];
}
function squadLine(driver,cut,mode){
  const list=index.teams.filter(t=>t.names[0]===driver);
  const groups=squadBuckets(list,cut);
  const shown=groups.flat();
  const min=Math.min(...shown.map(t=>t.min));
  const max=mode==='cap'?lastGold():Math.max(...shown.map(t=>t.max));
  const values=[];
  for(let g=min;g<=max;g++){
    const scores=groups.map(group=>group.map(t=>({t,p:point(t,g,mode)})).filter(x=>x.p)
      .sort((a,b)=>b.p[1]-a.p[1]||a.p[0]-b.p[0]));
    const [a,b]=scores.map(items=>items[0]);
    const diff=a&&b?a.p[1]-b.p[1]:null;
    const error=a&&b?Math.hypot(a.p[4],b.p[4]):null;
    values.push({g,scores,a,b,diff,error});
  }
  return {min,max,values};
}
function squadEntry(t){
  const filters=squadChoices(t.names[0]);
  if(!filters.length)return '';
  const n=index.teams.filter(o=>o.names[0]===t.names[0]).length;
  return `<button class="squadEntry" data-act="squad">
    <span>${icon('compare',15)}<b>换队友看差距</b> · ${n} 队</span>
    <span>${filters[0].labels.map(safe).join(' / ')}${icon('right',14)}</span>
  </button>`;
}
function squadPlot(line,labels){
  const {values,max,min}=line;
  const limit=Math.max(1,...values.map(d=>Math.abs(d.diff||0)));
  const tags=values.filter(d=>Number.isFinite(d.diff));
  const ahead=tags.filter(d=>d.diff>d.error).length;
  const behind=tags.filter(d=>-d.diff>d.error).length;
  const bars=values.map(({diff,error,g})=>{
    const h=Math.abs(diff)/limit*45;
    const side=diff>=0?'first':'second';
    return `<i data-bar="${g}" class="${diff===null?'miss':side} ${Math.abs(diff)<=error?'close':''}" style="--h:${Math.max(2,h).toFixed(2)}%"></i>`;
  }).join('');
  return `<div class="squadCount">
    <b class="first">${safe(labels[0])}领先 ${ahead} 档</b><span>接近 ${tags.length-ahead-behind}</span>
    <b class="second">${safe(labels[1])}领先 ${behind} 档</b></div>
    <div class="squadGraphic">
      <div aria-hidden="true" class="squadBars">${bars}<i class="picker"></i></div>
      <input aria-label="选择对比金数" type="range" min="${min}" max="${max}" step="1" id="squadRange" value="${squad.gold}">
    </div>
    <div class="squadScale"><span>${min} 金</span><span>拖动或点选金档</span><span>${max} 金</span></div>`;
}
function squadScores(d,labels){
  const {a,b,diff,error,scores}=d;
  const winner=diff>0?0:1;
  const side=i=>i?'second':'first';
  const card=(v,i)=>{
    const title=`<strong class="${side(i)}">${safe(labels[i])}</strong>`;
    if(!v)return `<div class="squadCard none">${title}<span>暂无该档</span></div>`;
    const {p,t}=v;
    return `<button class="squadCard" data-squad-team="${t.id}" aria-label="查看${safe(t.title)} ${p[0]}金配装">${title}
      <b>${fmt(p[1])}</b>
      <span>${safe(t.title.split(' · ').at(-1))}${icon('right',12)}</span>
      <small>实投 ${p[0]} 金 · ${p[6]} 场</small></button>`;
  };
  const group=([lead,...other],i)=>lead?`<div class="squadList">
    <strong class="${side(i)}">${safe(labels[i])} · ${1+other.length} 队</strong>
    ${[lead,...other].map(({t,p})=>`<button data-squad-team="${t.id}">
      ${faceRow(t,26)}<span><b>${safe(t.title)}</b><small>${safe(t.names.slice(1).map(nameOf).join('、'))}</small></span>
      <span><b>${fmt(p[1])}</b><small>${p[0]} 金 · ${p[6]} 场</small></span>${icon('right',13)}</button>`).join('')}
  </div>`:'';
  let result='两边都有成绩时可比较差距';
  if(diff!==null){
    const caption=Math.abs(diff)<=error?'两组接近':safe(labels[winner])+'领先';
    result=`<strong class="${Math.abs(diff)>error?side(winner):''}">${caption}</strong><span>差 ${fmt(Math.abs(diff))} DPS · ${pct(Math.abs(diff)/Math.min(a.p[1],b.p[1]))}</span>`;
  }
  return `<div class="squadTop">${[a,b].map(card).join('')}</div>
    <div class="squadMargin">${result}</div>
    ${diff===null?'':`<button class="btn primary" data-act="squadPlot">${icon('compare',16)}叠加两队逐金曲线</button>`}
    ${scores.map(group).join('')}`;
}
function setSquadGold(g){
  const {line,labels}=squad;
  const gold=Math.max(line.min,Math.min(line.max,Math.round(Number(g))));
  if(!Number.isFinite(gold))return;
  const d=line.values[gold-line.min];
  squad.gold=gold;
  const slider=$('#squadRange');
  slider.value=gold;
  slider.setAttribute('aria-valuetext',gold+' 金');
  $('#squadGold').value=gold;
  $('[data-squad-step="-1"]').disabled=gold<=line.min;
  $('[data-squad-step="1"]').disabled=gold>=line.max;
  const pos=(gold-line.min+.5)/line.values.length;
  $('#squad .picker').style.left=100*pos+'%';
  $('#squadResult').innerHTML=squadScores(d,labels);
}
function renderSquad(focus){
  const {driver,mode,cut}=squad;
  const groups=squadChoices(driver);
  const swaps=singleSwaps(driver,S.team);
  const options=[...groups,...swaps];
  const current=options.find(x=>x.id===cut)||options[0];
  if(!current)return;
  const line=squadLine(driver,current.id,mode);
  Object.assign(squad,{cut:current.id,labels:current.labels,line,rev:revision});
  const select=(id,label,choices,value)=>`<label><span>${label}</span><span class="mode"><select id="${id}" aria-label="${label}">
    ${choices.map(([k,v])=>`<option value="${k}" ${k===value?'selected':''}>${safe(v)}</option>`).join('')}</select>${icon('down',15)}</span></label>`;
  $('#squad').innerHTML=`<div class="squadFilters">
      ${select('squadDriver','站场角色',drivers().map(([k,n])=>[k,nameOf(k)+' · '+n+' 队']),driver)}
      ${select('squadFilter',current.shared?'只换一人':'分组依据',options.map(x=>[x.id,x.title]),current.id)}
    </div>
    ${swaps.length?`<div class="swapPick">${current.shared?
      `<span>共同队员　<b>${safe(current.shared.map(nameOf).join('、'))}</b></span><button class="textbtn" data-pair-cut="${groups[0].id}">按组看</button>`:
      `<span>只换一人</span><button class="textbtn" data-pair-cut="${swaps[0].id}">${safe(swaps[0].labels.join(' / '))}${icon('right',14)}</button>`}
    </div>`:''}
    <div class="split squadControls">
      ${select('squadMode','预算口径',[['exact','恰好花完'],['cap','预算内最高']],mode)}
      <div class="price">
        <button type="button" data-squad-step="-1" aria-label="对比减少一金">${icon('left',15)}</button>
        <select id="squadGold" aria-label="当前对比金数">${line.values.map(x=>`<option value="${x.g}">${x.g} 金</option>`).join('')}</select>
        <button type="button" data-squad-step="1" aria-label="对比增加一金">${icon('right',15)}</button>
      </div>
    </div>
    ${squadPlot(line,current.labels)}
    <div id="squadResult"></div>
    <p class="note">${current.shared?'固定三名队员，分别查看两支队伍。':'每组取当前预算下均值最高的队伍。'}上方色柱代表左组领先，下方代表右组领先，长度按 DPS 差绘制。浅色表示差距在合并的约 95% 抽样误差内。缺少一组的金档留空，不参与统计。</p>
    <p class="note">百分比以较低的 DPS 为基准。两队的投资、配装和动作都可以不同，无法把差距单独归给某位队友。各档取最新发布值，计算中可能处在不同轮次。</p>`;
  setSquadGold(squad.gold);
  if(focus)$('#'+focus)?.focus({preventScroll:true});
}
function openSquad(cut=null){
  const row=drivers().find(([k])=>k===chosen().names[0])||drivers()[0];
  if(!row)return;
  squad={driver:row[0],mode:S.mode,gold:S.gold,cut};
  dialog('换队友看差距','<section id="squad"></section>');
  renderSquad();
}
function chooseSquad(key){
  const {line,gold,mode}=squad;
  const d=line.values[gold-line.min];
  const v=key?d.scores.flat().find(x=>x.t.id===key):d.a;
  if(!v||(!key&&!d.b))return;
  S.mode=key?'exact':mode;
  S.compare=[];S.picks=[];
  nextTeam(v.t.id);
  if(!key)S.compare=[d.b.t.id];
  S.gold=key?v.p[0]:gold;
  S.view='board';
  $('#modal').close();
  rebuild(true);
  $('.chartPanel').scrollIntoView({block:'start'});
}
function synchronizeSquad(){
  const node=$('#squad');
  if(!node||!$('#modal').open||!squad||squad.rev===revision||node.matches(':active'))return;
  const key=document.activeElement?.dataset?.squadTeam;
  const id=node.contains(document.activeElement)&&document.activeElement?.id;
  renderSquad(id);
  if(key)$(`[data-squad-team="${key}"]`)?.focus({preventScroll:true});
}
function roleTeams(k){return priorityTeams(k)}
function rosterRows(q=''){
  const roles=[...new Set([...index.teams.map(t=>t.names[0]),...index.teams.flatMap(t=>t.names.slice(1))])];
  const first=new Set(index.teams.map(t=>t.names[0]));
  const found=roles.filter(k=>(nameOf(k)+' '+k+' '+(aliases[k]||'')).toLowerCase().includes(q.toLowerCase().trim()));
  return [true,false].map(lead=>{
    const keys=found.filter(k=>first.has(k)===lead);
    if(!keys.length)return '';
    return `<h3>${lead?'站场角色':'其他队员'}</h3><div class="roleGrid">${keys.map(k=>{
      const n=roleTeams(k).length;
      return `<button data-role="${k}" aria-pressed="${S.role===k}">${avatar(k,44)}<b>${safe(nameOf(k))}</b><small>${n} 队</small></button>`;
    }).join('')}</div>`;
  }).join('')||'<div class="empty">没有匹配的角色</div>';
}
function chooseRole(){
  dialog('选择角色',`${findBar('','roleQuery','搜索角色')}<div id="roles">${rosterRows()}</div>`);
}
function priorityTeams(role){
  if(fieldEdition&&index.meta.drivers.includes(role))
    return index.teams.filter(t=>t.names[0]===role).sort((a,b)=>(point(b)?.[1]||0)-(point(a)?.[1]||0));
  const rows=index.teams.filter(t=>t.names.includes(role));
  const score=t=>t.names[0]!==role?2:role==='yanfei'&&t.names.includes('nicole')?0:1;
  return rows.sort((a,b)=>score(a)-score(b));
}
function pickerScore(t){
  const special=focusedScore(t);
  if(special)return `<span class="partyFour"><small>4 金专场</small><b>${fmt(special)}</b></span>`;
  const p=point(t);
  if(p)return `<span><small>${S.gold} 金${p[0]!==S.gold?' · 实投 '+p[0]:''}</small><b>${fmt(p[1])}</b></span>`;
  const worker=pulse?.status==='running'&&pulse.workers?.find(w=>w.team===t.id);
  const label=worker&&now()-pulse.ts<35?`${worker.gold} 金计算中`:
    t.points.length?'已出 '+t.points.length+' 档':'待建档';
  return `<span><small>${t.min}–${t.max} 金</small><em>${label}</em></span>`;
}
function teamNote(t){
  if(fieldEdition)return (t.milestones?'重点档 · ':'')+(t.rite?'小合仪 · ':'')+t.family;
  const focus=t.names[0]==='yanfei'&&t.names.includes('nicole');
  return focus?t.names.includes('sucrose')?'双魔导':t.names.includes('qingping')?'冰水':'双水':t.family;
}
function partyRow(t,role){
  const focuses=t.names[0]==='yanfei'&&t.names.includes('nicole');
  const lead=t.names[0]===role;
  const labels=lead?t.names.slice(1):t.names;
  const score=pickerScore(t);
  const name=lead?t.title.split(' · ').at(-1):t.title;
  return `<button class="partyChoice${focuses?' hasNicole':''}" data-party="${t.id}" data-anchor="${role}" aria-pressed="${t.id===S.team&&role===S.role}">
    <span class="partyCopy">
      <span class="partyLine"><b>${safe(name)}</b><span>${safe(teamNote(t))}</span>
      ${focuses?'<i>尼可</i>':''}</span>
      <span class="partyNames">${labels.map(k=>`<span>${avatar(k,25)}${safe(nameOf(k))}</span>`).join('')}</span>
    </span>
    <span class="partyValue">${score}${icon('right',15)}</span></button>`;
}
function filterParties(group){
  const root=$('#pickList.teamPicker');
  if(!root)return;
  $$('.partyFilters button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.partyGroup===group));
  for(const el of $$('.partyChoice',root)){
    el.hidden=group!=='all'&&el.classList.contains('hasNicole')!==(group==='with');
  }
  $('#dialogbody').scrollTop=0;
}
function updatePicker(){
  if(!$('#modal').open)return;
  const pick=$('#pickList.teamPicker');
  if(pick){
    if(roleTeams(pick.dataset.forRole).length!==$$('.partyChoice',pick).length){
      chooseParty(pick.dataset.forRole);
      return;
    }
    $$('.partyChoice',pick).forEach(el=>{
      const team=teams[el.dataset.party];
      const slot=$('.partyValue',el);
      const code=pickerScore(team)+icon('right',15);
      if(slot.innerHTML!==code)slot.innerHTML=code;
    });
  }
  const grid=$('.budgetGrid');
  if(grid)for(const button of $$('[data-budget]',grid)){
    const t=teams[button.dataset.choice],g=+button.dataset.budget;
    const p=point(t,g),special=focusedScore(t,g);
    if(special||p){
      $('span',button).textContent=fmt(special??p[1]);
      $('b',button).textContent=special?'4 金专场':g+' 金';
      button.classList.remove('waiting');
    }
  }
}
function chooseParty(role=S.role){
  const rows=roleTeams(role),added=rows.filter(t=>t.names[0]==='yanfei'&&t.names.includes('nicole')).length;
  const focus=role==='yanfei'&&added>0;
  const select=focus?`<div class="partyFilters" aria-label="按尼可筛选">
      <button data-party-group="all" aria-pressed="true">全部 ${rows.length}</button>
      <button data-party-group="with" aria-pressed="false">含尼可 ${added}</button>
      <button data-party-group="without" aria-pressed="false">无尼可 ${rows.length-added}</button>
    </div>`:'';
  dialog(nameOf(role)+'的队伍 · '+rows.length,`<div class="partyControls">
    <div class="partyBack"><button class="textbtn" data-act="roles">${icon('left',14)}切换角色</button>
      <button class="textbtn" data-act="everyTeam">全部 ${index.teams.length} 队 ${icon('right',14)}</button></div>
    ${select}
    <div class="split partyLabels"><span>${safe(nameOf(role))} · 队友</span><span>${S.gold} 金 · 主案 DPS</span></div>
    </div><div id="pickList" class="teamPicker" data-for-role="${safe(role)}">${rows.map(t=>partyRow(t,role)).join('')}</div>`);
}

function chooseBudget(t=chosen(),role=S.role){
  const n=maxGold(t)-t.min+1;
  const buttons=Array.from({length:n},(_,i)=>{
    const g=i+t.min,p=point(t,g),special=focusedScore(t,g);
    if(t.milestones&&!p)return '';
    return `<button data-budget="${g}" data-choice="${t.id}" data-anchor="${role}" aria-pressed="${S.gold===g}" class="${[8,12,16].includes(g)?'boundary':''}${p?'':' waiting'}"><b>${special?'4 金专场':g+' 金'}</b><span>${special?fmt(special):p?fmt(p[1]):'待计算'}</span></button>`;
  });
  dialog(t.title+' · 选择金数',`<div class="partyBack"><button data-act="backParty" data-anchor="${role}" class="textbtn">${icon('left',14)}切换队伍</button><span class="small">${S.mode==='cap'?'预算内最高':'恰好花完'} · 主案 DPS</span></div>
    <div class="party budgetParty">${t.names.map(k=>`<span>${avatar(k,28)} ${safe(nameOf(k))}</span>`).join('')}</div>
    <div class="budgetGrid">${buttons.join('')}</div>
    <p class="note">8 金可升 1 人，12 金放宽词条，16 金可全员百级。</p>`);
}
function selectBudget(t,role,gold){
  $('#modal').close();
  nextTeam(t,role);S.gold=refGold(chosen(),gold);S.showAll=false;S.q='';S.family='all';
  rebuild(true);
  const top=$('.chartPanel');
  if(top.getBoundingClientRect().top<0)top.scrollIntoView({block:'start'});
}
function pathBar(t){
  const teamTitle=t.title.split(' · ').at(-1);
  return `<div class="pathBar">
    <button data-act="roles">${avatar(S.role,34)}<span><small>角色</small><strong>${safe(nameOf(S.role))}</strong></span>${icon('down',14)}</button>
    <button data-act="choose" aria-label="选择队伍，当前为${safe(t.title)}"><span><small>队伍</small><strong>${safe(teamTitle)}</strong></span>${icon('down',14)}</button>
    <div class="pathGold">
      <button type="button" aria-label="减少一金" data-inc="-1" ${S.gold<=t.min?'disabled':''}>${icon('left',14)}</button>
      <button data-act="budget"><span><small>金数</small><strong>${S.gold} 金</strong></span>${icon('down',13)}</button>
      <button type="button" aria-label="增加一金" data-inc="1" ${S.gold>=maxGold(t)?'disabled':''}>${icon('right',14)}</button>
    </div></div>`;
}
function selectModal(compare=false) {
  S.picks=[...S.compare];
  dialog(compare?'添加对比队伍':'选择队伍',`${findBar('','chooseQuery')}<span class="small" id="compareHint">${compare?'可选 3 支队伍，与当前队伍在同一条金数轴对比。':'输入角色、队伍或反应名称筛选。'}</span><div id="pickList" data-kind="${compare?'compare':'choose'}"></div>
    ${compare?'<div class="dialogfoot"><button class="btn" data-act="clearCompare">清空对比</button><button class="btn primary" data-act="applyCompare" id="confirmPicks">确定</button></div>':''}`);
  pickList();
}
function pickList() {
  const compare=$('#pickList').dataset.kind==='compare';
  const rows=index.teams.filter(t=>matches(t,$('#chooseQuery').value));
  $('#pickList').innerHTML=rows.map(t=>{
    const locked=t.id===S.team, selected=locked || compare&&S.picks.includes(t.id);
    return `<button data-${compare?'pick':'team'}="${t.id}" aria-pressed="${selected}" ${locked?'disabled':''}>${faceRow(t,33)}
      <span><b>${safe(t.title)}</b><small>${t.names.map(nameOf).join(' · ')}</small></span>
      ${locked?'<small>当前</small>':selected?icon('ok'):icon(compare?'plus':'right',16)}</button>`;
  }).join('')||'<div class="empty">没有匹配的队伍</div>';
  if(compare)$('#confirmPicks').textContent=S.picks.length?`对比 ${S.picks.length+1} 支队伍`:'确定';
}
function changeText(t,p,g,metric=S.metric) {
  const prev=point(t,g-1,S.mode,metric);
  if(!prev||!p) return '<small>起始预算</small>';
  const delta=p[metric]-prev[metric];
  return `<span class="${delta<0?'loss':delta>0?'gain':'flat'}">${sign(delta)}${pct(delta/prev[metric])}</span>`;
}

let plotObserver;
function preview(t,p) {
  return `<button class="headlineTitle" data-act="choose" aria-label="更换当前队伍"><h2>${safe(t.title)}</h2>${icon('down',16)}</button>
    <span class="tag">${t.milestones?'重点档 · ':''}${safe(t.family)}</span>
    ${p?`<span class="accepted">${icon('ok',14)}${p[6]} 场复测</span>`:''}`;
}
function priceBand(t,p) {
  return `<div class="focusStats">
    <div><div class="small">${S.gold} 金 · ${metrics[S.metric]}${S.metric!==1?' DPS':''}${p&&S.gold!==p[0]?` · 实投 ${p[0]} 金`:''}</div>
      <div class="bigNum">${fmt(p?.[S.metric])}</div></div>
    <div class="statDelta">${p&&point(t,S.gold-1)?`<span class="small">较上一金</span><div>${changeText(t,p,S.gold)}</div>`:''}</div>
    ${controls()}
  </div>`;
}
function legend() {
  const names=allSelected();
  if(names.length===1) return `<div class="plotCaption"><span>${S.mode==='cap'?'同等预算可沿用更低档的实测配置':'每个点对应一套实测配置'}</span><button data-act="rules">${icon('info',14)} 8 / 12 / 16 金规则</button></div>`;
  return `<div class="legend">${names.map((t,i)=>`<span style="--line:${palette[i]}"><button data-team="${t.id}"><i></i>${safe(t.title)} <b>${fmt(point(t)?.[S.metric])}</b></button>
    ${i?`<button class="remove" aria-label="移除${safe(t.title)}" data-remove="${t.id}">${icon('x',13)}</button>`:''}</span>`).join('')}</div>`;
}
function chartCard() {
  const t=chosen(),p=point(t);
  return `<article class="panel chartPanel">
    <div id="pathbox">${pathBar(t)}</div>
    <div id="focusFour" hidden></div>
    <div class="split teamtop">
      <div class="teamTitle">${preview(t,p)}</div>
      <div class="actions"><button data-act="compare" class="btn compare" aria-label="对比队伍">${icon('compare')}<span>对比队伍</span></button><button class="iconbtn" data-act="share" title="复制当前视图链接" aria-label="复制当前视图链接">${icon('share')}</button></div>
    </div>
    <div id="band">${priceBand(t,p)}</div>
    <div id="currentPlan"></div>
    <div id="plot" role="slider" tabindex="0" aria-label="按左右键切换逐金 DPS" aria-valuemin="${t.min}" aria-valuemax="${maxGold(t)}" aria-valuenow="${S.gold}"></div>
    <div class="underplot"><div id="legend">${legend()}</div><div id="pricebox"><button class="textbtn" data-act="budget">逐金选择 ${icon('grid',15)}</button></div></div>
    ${fieldEdition?fieldEndpoints(t):''}
    ${squadEntry(t)}
  </article>`;
}
function niceCeiling(y) {
  if(!y) return 10000;
  const u=Math.pow(10,Math.floor(Math.log10(y/4)));
  const multiple=[1,1.25,1.5,1.75,2,2.5,3,3.5,4,5,6,7,8,9,10].find(n=>n>=y/(4*u))||10;
  return Math.round(u*multiple)*4;
}
function chart() {
  const root=$('#plot');
  if(!root)return;
  const t=chosen();
  const rows=allSelected(), w=Math.round(root.clientWidth), h=Math.round(root.clientHeight);
  if(w<50)return;
  const mobile=w<495;
  const left=mobile?42:54, right=mobile?14:21, top=26, base=h-32;
  const space=w-left-right;
  const lo=Math.min(...rows.map(x=>x.min)),hi=Math.max(...rows.map(maxGold));
  const size=hi-lo;
  const series=rows.map(team=>Array.from({length:maxGold(team)-team.min+1},(_,i)=>{
    const price=i+team.min, p=point(team,price);
    return p?{g:price,p}:null;
  }).filter(Boolean));
  const ceiling=niceCeiling(Math.max(0,...series.flat().map(e=>e.p[S.metric]))*1.04);
  const x=g=>left+(g-lo)/size*space;
  const y=value=>base-value/ceiling*(base-top);
  const tickLabel=v=>v===0?'0':parseFloat((v/10000).toFixed(2))+'万';
  const tickSize=mobile?8:4;
  const grid=Array.from({length:5},(_,i)=>{
    const v=i/4*ceiling,cy=y(v);
    return `<line x1="${left}" y1="${cy}" x2="${w-right}" y2="${cy}" class="gridline ${i===0?'base':''}"/><text x="${left-10}" y="${cy+4}" text-anchor="end">${tickLabel(v)}</text>`;
  }).join('');
  const xticks=[lo];
  for(let g=Math.ceil(lo/tickSize)*tickSize;g<hi;g+=tickSize) {
    if(x(g)-x(lo)>25 && x(hi)-x(g)>25) xticks.push(g);
  }
  xticks.push(hi);
  const ticks=xticks.filter(g=>Math.abs(x(g)-x(S.gold))>24).map(g=>
    `<text x="${x(g)}" y="${base+22}" text-anchor="middle">${g}</text>`).join('');
  const guides=[8,12,16].filter(g=>lo<=g&&hi>=g).map(g=>{
    const cx=x(g);
    const message={8:'1 人百级',12:'词条 +4',16:'全员百级'}[g];
    let label=space/size*4<30?g:mobile||space/size*4<73?`${g} 金`:message;
    return `<g class="guide"><title>${g} 金 · ${message}</title><path d="M${cx} ${top-5}V${base}"/><text x="${cx}" y="12" text-anchor="middle">${label}</text></g>`;
  }).join('');
  let lines='',dots='',fill='';
  series.forEach((data,i)=>{
    const color=palette[i];
    if(!data.length)return;
    let segments=[];
    for(const d of data){
      let pts=segments.at(-1);
      if(!pts||pts.at(-1).g+1!==d.g){pts=[];segments.push(pts)}
      pts.push(d);
    }
    for(const pts of segments) {
      const path=pts.map(({g,p},j)=>`${j?'L':'M'}${x(g).toFixed(1)},${y(p[S.metric]).toFixed(1)}`).join(' ');
      if(!i)fill+=`<path d="${path} V${base} H${x(pts[0].g)}Z" fill="url(#wash)"/>`;
      lines+=`<path d="${path}" stroke="${color}" fill="none" stroke-width="${i===0?2.8:2.2}" stroke-linejoin="round" stroke-linecap="round"/>`;
    }
    dots+=data.map(({g,p},j)=>{
      const active=g===S.gold, end=j===data.length-1;
      const cx=x(g),cy=y(p[S.metric]);
      if(!active&&!end&&!rows[i].milestones&&(i!==0||mobile&&j%3!==0))return '';
      return (active?`<circle cx="${cx}" cy="${cy}" r="10" fill="${color}" opacity=".13"/>`:'')+
       `<circle cx="${cx}" cy="${cy}" r="${active?5.3:end?3.4:2.35}" fill="${active||end?color:'#fff'}" stroke="${active?'#fff':color}" stroke-width="${active?2.4:1.55}"/>`;
    }).join('');
  });
  const selectedX=x(S.gold);
  const marker=Math.min(w-21,Math.max(21,selectedX));
  root.setAttribute('aria-valuenow',S.gold);
  root.setAttribute('aria-valuetext',`${S.gold} 金，${fmt(point(t)?.[S.metric])} DPS`);
  root.innerHTML=`<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true">
    <defs><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3cbea1" stop-opacity=".32"/><stop offset="1" stop-color="#6ad1b3" stop-opacity=".035"/></linearGradient></defs>
    ${grid}${ticks}${guides}${fill}${lines}
    <path d="M${selectedX} ${top}V${base+1}" stroke="#118979" stroke-width="1.3" stroke-dasharray="4 3"/>
    <rect x="${marker-19}" y="${base+6}" width="38" height="23" rx="6" fill="#107966"/><text x="${marker}" y="${base+22}" class="pin" text-anchor="middle">${S.gold} 金</text>
    ${dots}<path class="hoverline" d="M0 ${top}V${base}" stroke="#7c9392" stroke-dasharray="3 3" visibility="hidden"/>
    </svg><div class="chartTip" hidden></div>`;
  const round=e=>Math.max(lo,Math.min(hi,Math.round(lo+(e.clientX-root.getBoundingClientRect().left-left)/space*size)));
  const tip=$('.chartTip',root), hover=$('.hoverline',root);
  root.onpointermove=e=>{
    if(e.pointerType==='touch')return;
    const g=round(e), cx=x(g);
    hover.setAttribute('transform',`translate(${cx})`);
    hover.setAttribute('visibility','visible');
    tip.hidden=false;
    tip.innerHTML=`<b>${g} 金 · ${metrics[S.metric]}</b>`+rows.map((t,i)=>{
      const p=point(t,g);
      return `<span><i style="background:${palette[i]}"></i>${safe(t.title)}${p&&p[0]!==g?` (${p[0]}金)`:''}<strong>${fmt(p?.[S.metric])}</strong></span>`;
    }).join('');
    tip.style.left=Math.min(w-tip.offsetWidth,Math.max(0,cx+tip.offsetWidth+18>w?cx-tip.offsetWidth-14:cx+14))+'px';
  };
  root.onpointerleave=()=>{tip.hidden=true;hover.setAttribute('visibility','hidden')};
  root.onclick=e=>{
    const g=round(e);
    if(g<t.min||g>maxGold(t)){
      const other=rows.find(u=>point(u,g));
      if(other){nextTeam(other.id);S.gold=g;rebuild(true)}
    } else setGold(g);
  };
  root.onkeydown=e=>{
    if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(e.key))return;
    e.preventDefault();
    setGold(e.key==='Home'?t.min:e.key==='End'?maxGold(t):stepGold(['ArrowLeft','ArrowDown'].includes(e.key)?-1:1));
  };
}

const tabs={gear:'配装详情',combat:'伤害与反应',script:'轮转脚本',table:'逐金明细'};
const freeChars=new Set('diluc jean keqing mona qiqi tighnari dehya yumemizukimizuki'.split(' '));
const freeWeapons=new Set('aquilafavonia skywardblade wolfsgravestone skywardpride primordialjadewingedspear skywardspine lostprayertothesacredwinds skywardatlas amosbow skywardharp'.split(' '));
const weaponName=m=>(catalog.weapons[m.weapon]?.name||m.weapon).replace(/^长柄(1351[89])$/,'长柄 $1');
const freeFirst=name=>index?.meta?.freeC1?.includes(name)===true;
const characterCost=m=>catalog.characters[m.name].rarity===5&&!freeChars.has(m.name)
  ?1+m.cons-Number(m.cons>=1&&freeFirst(m.name)):0;
const weaponCost=m=>catalog.weapons[m.weapon]?.rarity===5&&!freeWeapons.has(m.weapon)?m.refine:0;
const memberCost=m=>characterCost(m)+weaponCost(m);
const affix=(stat,n)=>`<span>${safe(stats[stat]||stat)} <b>${n}</b></span>`;
const substats=rolls=>Object.entries(rolls).map(([k,n])=>affix(k,n)).join('');
function detailShell() {
  return `<section id="detail" class="panel">
    <div class="detailNav">${Object.entries(tabs).map(([k,v])=>`<button aria-pressed="${S.tab===k}" data-tab="${k}">${v}</button>`).join('')}
    <button class="iconbtn" data-act="export" title="导出本队逐金 CSV" aria-label="导出本队逐金 CSV">${icon('download',16)}</button></div>
    <div id="detailBody"></div></section>`;
}
function cards(d) {
  const t=chosen();
  return `<div class="summary"><b>${d.gold} 金配装</b><span>${safe(t.why)}</span></div>
    ${routeNote(d)}
    <div class="gearGrid">${d.members.map((m,i)=>{
      const rolls=Object.values(m.rolls).reduce((s,v)=>s+v,0);
      return `<button class="build" data-piece="${i}">
        <span class="gearHead">${avatar(m.name,44)}<span><strong>${safe(nameOf(m.name))}</strong>
        <em>${m.cons} 命</em><small>Lv.${m.level}</small></span>
        <span class="cost">${memberCost(m)} 金 ${icon('right',14)}</span></span>
        <span class="gearLine"><small>武器</small> ${safe(weaponName(m))}<span>精 ${m.refine}</span></span>
        <span class="gearLine"><small>套装</small> ${safe(catalog.sets[m.set])}<span>4 件</span></span>
        <span class="gearLine"><small>沙杯冠</small> ${safe(m.mains.map(k=>stats[k]).join(' / '))}</span>
        <span class="rolls"><strong>${rolls} 词条</strong>${substats(m.rolls)}</span></button>`;
    }).join('')}</div>
    <div class="split note"><span>点击队员查看逐件分配与技能伤害</span><button class="textbtn" data-act="rules">配置规则 ${icon('right',13)}</button></div>`;
}
function showPiece(i) {
  const d=activeDoc;
  if(!d)return;
  const m=d.members[i], scenes=d.scenes.map(s=>s.members[i]);
  const parts=['生之花','死之羽','时之沙','空之杯','理之冠'];
  const total=Object.values(m.rolls).reduce((a,b)=>a+b,0);
  const keys=[...new Set(scenes.flatMap(s=>Object.keys(s.sources)))].sort((a,b)=>
    scenes.reduce((v,s)=>v+(s.sources[b]||0)-(s.sources[a]||0),0));
  dialog(`${nameOf(m.name)} · ${m.cons} 命 / Lv.${m.level}`,`
    <div class="buildTitle">${avatar(m.name,56)}<div><b>${safe(weaponName(m))} · 精 ${m.refine}</b><p>${safe(catalog.sets[m.set])} 4 件 · 该角色共 ${memberCost(m)} 金</p>${['carpio','jiegui'].includes(m.weapon)?`<p>预览长柄 · 脚本名 ${safe(m.weapon)}</p>`:''}</div></div>
    <h3>圣遗物分配</h3>
    <p>${total} 条有效副词条，双暴共 ${(m.rolls.cr||0)+(m.rolls.cd||0)} 条。灰色词条用于验证五件分配可行性，不计入模拟面板。</p>
    <div class="pieces">${m.pieces.map((piece,j)=>`<div><b>${parts[j]}<small>${stats[piece.main]}</small></b><span class="rolls">${Object.entries(piece.substats).map(([k,n])=>`<span class="${m.rolls[k]?'effective':'filler'}">${stats[k]} <b>${n}</b></span>`).join('')}</span></div>`).join('')}</div>
    <h3>战斗表现</h3>
    <div class="scroll"><table><thead><tr><th>单场统计</th><th>120 秒</th></tr></thead><tbody>
      ${[['平均 E 次数','skill'],['平均 Q 次数','burst'],['下落类命中（含追加）','plunge'],['伤害加权暴击率','cr'],['伤害加权暴伤','cd'],['暴击率超出 100% 的部分','overflow']].map(([label,key])=>`<tr><td>${label}</td>${scenes.map(s=>`<td>${['skill','burst','plunge'].includes(key)?s[key]:pct(s[key])}</td>`).join('')}</tr>`).join('')}
      </tbody></table></div>
    <p>暴击率取命中快照封顶前的值，伤害加权只统计可暴击伤害，非静态面板。六命胡桃的部分溢出可以转为暴伤。</p>
    <h3>技能 DPS</h3>
    <div class="scroll"><table><thead><tr><th>伤害来源</th><th>120 秒</th></tr></thead>
      <tbody>${keys.map(key=>`<tr><td>${safe(key)}</td>${scenes.map(s=>`<td>${fmt(s.sources[key]||0)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
}
const assumed=['pingmo','qingping','anastasya','valeriy','danica','mitya'];
const sum=values=>values.reduce((a,b)=>a+b,0);
const ratioText=(n,total)=>total?pct(n/total):'—';
function mechanicsView(d){
  const y=d.trace?.yanfei,h=d.trace?.hutao;
  const rows=(items,heads)=>`<div class="scroll"><table class="diag"><thead><tr>${heads.map(t=>`<th>${t}</th>`).join('')}</tr></thead><tbody>${items.map(items=>`<tr>${items.map(t=>`<td>${t}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  if(y){
    const parts=Object.entries(y.groups).sort((a,b)=>sum(b[1].seals)-sum(a[1].seals));
    const counts=i=>sum(parts.map(([,g])=>g.seals[i]));
    const hist=[0,1,2,3,4].map(counts);
    const qhist=[0,1,2,3,4].map(i=>sum(parts.map(([,g])=>g.burst[i])));
    const all=sum(hist);
    return `<h3>烟绯 · 丹火印与双 E</h3>
    <div class="proofGroup"><span><b>${ratioText(hist[4],all)}</b>满印起手</span><span><b>${ratioText(y.doubleHit,y.bursts)}</b>Q 内两次 E 命中</span>
    <span><b>${ratioText(y.followVape,y.followUp)}</b>第二 E 后重击蒸发</span></div>
    <div class="histogram">${hist.map((v,i)=>`<div><b>${i} 印</b><span class="track"><i style="width:${all?pct(v/all):'0%'}"></i></span><span>${fmt(v)}</span><span>${ratioText(v,all)}</span></div>`).join('')}</div>
    <p class="note">${fmt(all)} 次主动重击起手，Q 期间满印 ${ratioText(qhist[4],sum(qhist))}，无 Q 时 ${ratioText(hist[4]-qhist[4],all-sum(qhist))}。按起手时实际消耗统计，普攻弹道可能在之后才命中。法兽灼眼不计入主动重击。</p>
    <h3>实际普重组合</h3>
    ${rows(parts.map(([tag,g])=>[safe(tag), (sum(g.seals)/d.n).toFixed(2),ratioText(g.seals[4],sum(g.seals)),ratioText(g.vaped,g.hits),fmt(g.damage/d.n/120)]),['动作','每场','满印','蒸发','重击 DPS'])}
    <p class="note">A 为普通攻击，Z 为重击。QAZ、EAZ 单列，临时补 A 按实际次数分组。蒸发以命中的主动重击为分母，结算前尚未命中的重击只计起手。</p>
    <p class="note">共 ${fmt(y.bursts)} 次 Q。其中 ${fmt(y.doubleCast)} 次在 Q 内施放两次 E，${fmt(y.doubleHit)} 次两发都命中。第二次 E 后有 ${fmt(y.followUp)} 发重击在 Q 内命中，${fmt(y.followVape)} 发蒸发。计时结束时未打完的 Q 也计入分母。</p>`;
  }
  if(h){
    const valid=sum(h.shadows.map(sum)), full=sum(h.shadows.map(r=>r.at(-1)));
    return `<h3>胡桃 · 彼岸蝶舞</h3>
    <div class="proofGroup"><span><b>${(h.windows/d.n).toFixed(2)}</b>场均开 E</span>
    <span><b>${(sum(h.hits)/d.n).toFixed(2)}</b>场均火重击</span>
    <span><b>${h.enabled?ratioText(full,valid):'未开启'}</b>前三发满影</span></div>
    ${rows([...h.shadows.map((hist,i)=>[('一二三'[i])+'重',h.enabled?ratioText(hist.at(-1),sum(hist)):'—',(h.hits[i]/d.n).toFixed(2),ratioText(h.vaped[i],h.hits[i]),fmt(h.damage[i]/d.n/120)]),
      ['后续','—',(h.hits[3]/d.n).toFixed(2),ratioText(h.vaped[3],h.hits[3]),fmt(h.damage[3]/d.n/120)]],['E 内','满影','命中/场','蒸发','重击 DPS'])}
    <p class="note">${h.enabled?`小合仪下一命起，E 的前三发重击各自积攒至多 ${h.shadows[0].length-1} 层蝶影。层数按重击起手前读取，累计 ${fmt(full)} 次满影起手，${fmt(sum(h.fullVapes))} 次满影命中且蒸发。`:'当前配置未开启小合仪一命叠层，前三次重击没有满层增幅。'}窗口外重击共 ${fmt(h.offWindow)} 次。</p>`;
  }
  return '';
}
function timeline(d){
  const actions={attack:'A',charge:'Z',skill:'E',hold:'长E',burst:'Q',jump:'跳',high_plunge:'高落',low_plunge:'低落',dash:'闪',aim:'蓄力',hitA:'普攻命中',hitE:'E 命中',hitZ:'重击命中',hitQ:'Q 命中'};
  if(!d.trace?.events)return '';
  if(fieldEdition)return fieldTimeline(d,actions);
  const marks=d.trace.events;
  const groups=[];
  for(const [frame,slot,act,n,q] of marks){
    if(act.startsWith('hit'))continue;
    if(groups.at(-1)?.slot!==slot)groups.push({slot,frame,tokens:[]});
    const tokens=groups.at(-1).tokens;
    if(act==='attack'&&tokens.at(-1)?.act==='attack')tokens.at(-1).n++;
    else tokens.push({act,n:1});
  }
  const lines=groups.map(({slot,frame,tokens})=>`<div><time>${(frame/60).toFixed(1)}s</time>${avatar(d.members[slot].name,25)}<b>${safe(nameOf(d.members[slot].name))}</b><span>${tokens.map(({act,n})=>(n>1?n:'')+safe(actions[act]||act)).join(' ')}</span></div>`).join('');
  const events=marks.map(([f,slot,a,n,q])=>{
    const hit=a.startsWith('hit');
    const note=hit?fmt(n)+(q==='vape'?' · 蒸发':q==='melt'?' · 融化':''):
      (n>=0?n+(d.trace.hutao?' 层':' 印'):'')+(q?(d.trace.hutao?' E 内':' Q 内'):'');
    return `<tr><td>${f}</td><td>${safe(nameOf(d.members[slot].name))}</td><td>${safe(actions[a]||a)}</td><td>${note}</td></tr>`;
  }).join('');
  return `<h3>实战顺序 · 首个样本前 35 秒</h3>
    <div class="timeRows">${lines}</div>
    <details class="how"><summary>查看动作帧与命中明细</summary>
    <p>60 帧为 1 秒。列出全队输入，烟绯额外列出普攻、主动重击及战技、爆发命中，胡桃额外列出重击命中。数字为本场实际伤害。</p>
    <div class="scroll"><table><thead><tr><th>帧</th><th>角色</th><th>事件</th><th>状态 / 伤害</th></tr></thead><tbody>${events}</tbody></table></div></details>`;
}

function fieldTimeline(d,labels){
  const extra=d.trace.replay;
  const marks=[...d.trace.events,...(extra?.actions||[])];
  const end=extra?120:35;
  const groups=[];
  const actionName=a=>safe(labels[a]||a);
  for(const [frame,slot,act] of marks){
    if(groups.at(-1)?.slot!==slot)groups.push({slot,frame,tokens:[]});
    const tokens=groups.at(-1).tokens;
    if(act==='attack'&&tokens.at(-1)?.act==='attack')tokens.at(-1).n++;
    else tokens.push({act,n:1});
  }
  const visits=groups.map(({slot,frame,tokens})=>`<div><time>${(frame/60).toFixed(1)}s</time>${avatar(d.members[slot].name,25)}<b>${safe(nameOf(d.members[slot].name))}</b><span>${tokens.map(({act,n})=>(n>1?n:'')+actionName(act)).join(' ')}</span></div>`).join('');
  const blocks=extra?.blocked||[];
  const reasons={skill_cd:'等战技冷却',burst_cd:'等爆发冷却',dash_cd:'等冲刺冷却',swap_cd:'等切人冷却',insufficient_energy:'等能量',insufficient_stamina:'等体力'};
  const moments=[...marks.map(([f,i,a])=>[f,i,actionName(a),'']),...blocks.map(([f,i,a,to])=>[f,i,safe(reasons[a]||a),(to-f)+' 帧'])];
  moments.sort((a,b)=>a[0]-b[0]);
  const rows=moments.map(([f,i,a,n])=>`<tr><td>${f}</td><td>${(f/60).toFixed(2)} 秒</td><td>${safe(nameOf(d.members[i].name))}</td><td>${a}</td><td>${n}</td></tr>`).join('');
  return `<h3>首场动作 · ${end} 秒</h3>
    <p class="note">A 为普攻，Z 为重击，E 为战技，Q 为爆发。按本场真实输入分组，时间为每组首次输入。${extra?'35 秒后短按与长按统一显示 E。':''}</p>
    <div class="timeRows fieldTime">${visits}</div>
    <details class="how"><summary>逐帧输入${extra?'与等待记录':''} · ${marks.length} 次动作</summary>
    <p>60 帧为 1 秒。这里只记录动作输入${extra?'和引擎报告的等待。脚本主动延迟不计为冷却等待。':'。'}</p>
    <div class="scroll"><table><thead><tr><th>帧</th><th>时刻</th><th>角色</th><th>动作</th><th>等待</th></tr></thead><tbody>${rows}</tbody></table></div></details>`;
}

// Only action events prove an E was issued. Damage tagged as plunge can
// include the additional Feather hits and cannot be used as a landing count.
function xiaoChains(events){
  const inputs=(events||[]).filter(e=>!e[2].startsWith('hit'));
  const rows=[];
  let burst=null;
  for(let i=0;i<inputs.length;i++){
    const [frame,slot,kind]=inputs[i];
    if(slot!==0){burst=null;continue}
    if(kind==='burst'){burst=frame;continue}
    if(burst==null||!['low_plunge','high_plunge'].includes(kind))continue;
    let j=i+1,last=frame;
    const es=[];
    while(j<inputs.length){
      const [at,who,a]=inputs[j];
      if(who!==0||a!=='skill'||at-last>(es.length?42:106))break;
      es.push(at);last=at;j++;
    }
    // A chain cut short by the 35-second trace boundary is not a miss.
    if(j===inputs.length && last+(es.length?42:106)>2100)continue;
    rows.push({frame,low:kind==='low_plunge',es,burst});
  }
  return rows;
}

function xiaoView(d){
  if(d.members?.[0]?.name!=='xiao')return '';
  const hero=d.scenes[0].members[0], src=hero.sources||{};
  const rows=xiaoChains(d.trace?.events), triple=rows.filter(x=>x.es.length>=3);
  const cons=d.members[0].cons;
  const types=['Lemniscatic Wind Cycling','Xiao: Feather','High Plunge','Low Plunge'];
  const titles=['风轮两立 · E','奋羽追加','高空下落','低空下落'];
  const total=hero.dps;
  return `<h3>魈 · 下落与穿梭</h3>
    <div class="proofGroup"><span><b>${hero.skill}</b>场均 E 次数</span>
      <span><b>${hero.burst}</b>场均 Q 次数</span>
      <span><b>${pct(total?(src[types[1]]||0)/total:0)}</b>奋羽占个人伤害</span></div>
    <div class="xiaoShares">${types.map((k,i)=>!src[k]?'':`<div><span>${titles[i]}</span>
      <span class="track"><i style="width:${pct(src[k]/total)}"></i></span>
      <b>${fmt(src[k])}</b><small>${pct(src[k]/total)}</small></div>`).join('')}</div>
    <p class="note">按 ${fmt(d.n)} 场平均，数值为魈各伤害来源的 DPS。奋羽是追加伤害，独立于高落和低落。</p>
    ${cons===6?`<div class="chainPanel">
      <div class="split"><b>下落后连 E</b><span>首场前 35 秒</span></div>
      ${rows.length?`<p>${rows.length} 次可观察的下落中，<b>${triple.length} 次</b> 紧接至少三次 E。</p>
      <div class="chainRows">${rows.map(x=>`<div><time>${(x.frame/60).toFixed(1)}s</time>
        <span>${x.low?'低落':'高落'}</span><strong>${x.es.length?'E'.repeat(x.es.length):'—'}</strong>
        <small>${x.es.length?x.es.map(f=>f+'').join(' · ')+' 帧':'未紧接 E'}</small></div>`).join('')}</div>`:
        '<p>样本开头未观察到完整的开 Q 后下落片段。</p>'}
      <p class="note">只统计开 Q 后至换人前的相邻输入，尾段截断会跳过。时间从下落输入算起，右侧为各次 E 的输入帧。相邻 E 也可能消耗已有次数。</p></div>
      <details class="how"><summary>一个敌人也能连 E 吗？</summary><p>本期启玄模拟里，小合仪生效时，六命魈开 Q 后用风元素下落命中并消耗奋羽，单个目标就能触发。常规六命的双目标判定仍然存在。</p><p>三 E 路线先检测六命状态，前两次在窗口内施放，第三次检查战技是否已经可用。部分早期脚本只在窗口内尝试第三次。具体以本页输入帧为准。</p></details>`:
      '<p class="note">本档魈未达到六命。可对比普通下落、普攻穿插或普重穿插的实测表现。</p>'}`;
}

function projectionView(d){
  const slot=d.members?.findIndex(m=>m.name==='nicole');
  if(!(slot>=0))return '';
  const members=d.scenes[0].members;
  const nicole=members[slot];
  const parts=members.map(m=>(m.sources?.['Arcane Projection']||0)+(m.sources?.['Arcane Projection: Unity']||0));
  const total=parts.reduce((a,b)=>a+b,0);
  return `<h3>尼可 · 奥术投影</h3>
    <div class="proofGroup"><span><b>${nicole.skill}</b>场均 E 次数</span>
    <span><b>${nicole.burst}</b>场均 Q 次数</span>
    <span><b>${fmt(total)}</b>投影 DPS</span></div>
    <p class="note">${total?`其中 ${safe(nameOf(d.members[0].name))} 名下 ${fmt(parts[0])} DPS。投影及其追加伤害已计入各触发角色，不能再加到全队总伤害上。`:'此方案未记录投影伤害。'}加攻和护盾的收益没有单独折算。</p>`;
}

function driverLegend(d){
  const field=d.rotation.field;
  if(d.members?.[0]?.name!=='xiao')return field;
  // Historical codes described the attempted window, not actual casts.
  if(d.members[0].cons!==6){
    return field.replace(/(落)E+/g,'$1').replaceAll('（仅窗内）','');
  }
  return field.includes('落EEE')&&!d.script?.replace(/\s+/g,' ').includes('if .xiao.status.xiao-c6 > 0 && .xiao.skill.ready { xiao skill; if ')
    ?field.replace(/落EEE(?!（)/g,'落EEE（仅窗内）'):field;
}

function actualInputs(d){
  const y=d.trace?.yanfei,h=d.trace?.hutao;
  const scene=d.scenes?.[0], front=scene?.members?.[0];
  const goal=teams[d.team]?.goal;
  const actual=goal==='plunge-vape'&&front?
    `<span>场均下落 <b>${front.plunge}</b> 次 · 火下落蒸发 <b>${pct(d.rate)}</b></span>`:'';
  if(y){
    if(!y.bursts)return '<div class="actual">本次复测未开 Q，实际使用无 Q 分支。</div>';
    const two=y.doubleHit?`Q 内双 E 命中 <b>${fmt(y.doubleHit)} / ${fmt(y.bursts)}</b>`:
      `${fmt(y.bursts)} 次 Q 中<span>未打出双 E 命中</span>`;
    const last=y.followUp?`第二次 E 后重击蒸发 <b>${ratioText(y.followVape,y.followUp)}</b>`:
      `重击蒸发率 <b>${pct(d.rate)}</b>`;
    return `<div class="actual"><span>${two}</span><span>${last}</span></div>`;
  }
  if(h&&h.enabled){
    const counts=h.shadows.map(hist=>ratioText(hist.at(-1),sum(hist)));
    return `<div class="actual"><span>前三发满影率 <b>${counts.join(' / ')}</b></span>
      <span>后续火重击 <b>${(h.hits[3]/d.n).toFixed(1)}</b> 次 / 场</span>${actual}</div>`;
  }
  if(d.members?.[0]?.name==='xiao'&&front){
    const rows=xiaoChains(d.trace?.events);
    const info=d.members[0].cons===6&&rows.length?`<span>首场前 35 秒 · 落接三 E <b>${rows.filter(x=>x.es.length>=3).length} / ${rows.length}</b></span>`:'';
    return `<div class="actual"><span>场均 E <b>${front.skill}</b> · Q <b>${front.burst}</b></span>${info}</div>`;
  }
  if(actual)return `<div class="actual">${actual}</div>`;
  if(front){
    const ratio=labels[goal]&&Number.isFinite(d.rate)?`<span>${labels[goal]} <b>${pct(d.rate)}</b></span>`:'';
    const cast=front.plunge&&front.plunge>1?`场均下落 <b>${front.plunge}</b>`:`场均 E <b>${front.skill}</b>`;
    return `<div class="actual">${ratio}<span>${cast} · Q <b>${front.burst}</b></span></div>`;
  }
  return '';
}
function routeNote(d){
  const x=d.prior;
  const hint=x?.same?'同方案增加样本 · ':Number.isFinite(x?.delta)?`同种子对照 ${fmt(x.n)} 场　${signed(x.delta)} ± ${fmt(x.halfDelta)} DPS<br>`:'';
  return `<div class="rotationCard">
    <div class="split"><b>${d.rotation.composed?'组合手法':'入选手法'}</b><button class="textbtn" data-tab="script">看实际动作 ${icon('right',14)}</button></div>
    <p>${safe(driverLegend(d))}</p>
    ${actualInputs(d)}
    <small>${hint}独立复测 ${fmt(d.n)} 场</small>
    <div class="routeLinks">${(d.trace.yanfei||d.trace.hutao||d.members[0].name==='xiao')?`<button class="textbtn" data-tab="combat">${d.trace.yanfei?'耗印与双 E':d.trace.hutao?'前三发叠层':'奋羽与连 E'} ${icon('right',14)}</button>`:''}
    ${!d.variant&&(d.actions||d.phase>0&&enabled('research')&&archiveVersions().includes(0)&&(!index.surveyTeams||index.surveyTeams.includes(d.team)))?`<button class="textbtn" data-act="variants">${d.actions?'固定配装':'首轮'}手法对照 ${icon('right',14)}</button>`:''}</div>
    </div>`;
}

function controlCode(d,idx){
  const row=d.actions.cases[idx];
  return d.script.split('active ',1)[0].replace(/iteration=\d+/, 'iteration='+d.actions.n)+row.body;
}
function inputDifference(lab,base,other){
  if(base===other)return [0,0];
  const hi=Math.max(base,other),lo=Math.min(base,other);
  const found=lab.pairs?.[hi-1]?.[lo];
  const [delta,half]=found||[lab.cases[hi-1].delta,lab.cases[hi-1].half];
  if(lo&&!found)throw new Error('缺少配对数据');
  return [base>other?-delta:delta,half];
}
function labDelta(lab,base,other,reference){
  if(base===other)return '<small class="baseline">当前基准</small>';
  const [change,err]=inputDifference(lab,base,other);
  return `<small class="${change>err?'gain':change<-err?'loss':''}">${signed(change)} ± ${fmt(err)}</small>
    ${lab.pairs?`<small class="labPercent">${compactDelta(change,reference)}</small>`:''}`;
}
function controlPanel(d,base=0){
  const lab=d.actions;
  if(!lab?.cases?.length)return '';
  const hu=d.trace.hutao, yf=d.trace.yanfei;
  const options=['入选手法',...lab.cases.map(x=>x.name)];
  if(!lab.pairs||!options[base])base=0;
  const reference=base?lab.cases[base-1].mean:lab.reference;
  const note=yf?'各组都尝试 QZ、EAZ 起手，无 Q 时用 2AZ ×3。表中“再 E”取决于实际冷却，展开可查两发是否命中。':
    hu?'前三发之后继续打'+(chosen().goal==='plunge-vape'?'普重下落。':'AZ。')+'体力或冲刺冷却不足时，脚本会调整取消方式。':'展开查看动作、命中和完整配置。';
  const peak=Math.max(lab.reference,...lab.cases.map(x=>x.mean));
  function detailsFor(x){
    const s=x.stats;
    const detail=[['站场角色 DPS',fmt(s.personal)],['场均 E / Q',(s.e/lab.n).toFixed(2)+' / '+(s.q/lab.n).toFixed(2)]];
    if(chosen().goal)detail.push([labels[chosen().goal],pct(s.rate)+' · '+fmt(s.success)+' / '+fmt(s.eligible)]);
    if(yf)detail.push(['满印重击',ratioText(s.full,s.charges)],
      ['Q 内两次 E 命中',fmt(s.doubleHit)+' / '+fmt(s.q)],
      ['第二 E 后重击蒸发',fmt(s.vaped)+' / '+fmt(s.follow)]);
    if(hu)detail.push(['前三发满影率',s.enabled?s.first.map((n,i)=>ratioText(s.shadows[i],n)).join(' / '):'未开启'],
      ['满影且蒸发',fmt(s.fullVapes)+' 次'],['前三发后火重击', (s.follow/lab.n).toFixed(2)+' 次 / 场']);
    return detail.map(([k,v])=>`<div><span>${k}</span><b>${v}</b></div>`).join('');
  }
  return `<section class="lab"><div class="split"><h3>固定配装 · 手法对照</h3>
    ${lab.pairs?`<button class="textbtn" data-act="byDriver">跨金档对比 ${icon('right',13)}</button>`:''}</div>
    <p class="note">固定四人配装和辅助动作，用本档复测的前 ${lab.n} 个种子重跑 120 秒。${lab.engine?'首轮样本已逐场复现。':''}${note}</p>
    ${lab.pairs?`<div class="labPick"><label for="labAgainst">对比基准</label>
      <span class="mode"><select id="labAgainst">${options.map((name,i)=>`<option value="${i}" ${base===i?'selected':''}>${safe(name)}</option>`).join('')}</select>${icon('down',14)}</span></div>`:''}
    <div class="labBase"><span>入选手法 · 同组种子</span><span><b>${fmt(lab.reference)} DPS</b>${base?labDelta(lab,base,0,reference):''}</span></div>
    ${lab.cases.map((x,i)=>{
      return `<details class="labCase${i+1===base?' isReference':''}"><summary><span><b>${safe(x.name)}</b>
        <span class="track"><i style="width:${pct(x.mean/peak)}"></i></span></span>
        <span><b>${fmt(x.mean)}</b>${labDelta(lab,base,i+1,reference)}</span>${icon('down',15)}</summary>
        <div class="labBody"><p>${safe(x.field)}</p>${detailsFor(x)}
          <button class="textbtn" data-case="${i}">${icon('download',14)}下载这套手法</button></div></details>`;
    }).join('')}
    <p class="note">各行减去${lab.pairs?'所选基准「'+safe(options[base])+'」':'入选手法'}。± 后为逐场配对差值的约 95% 区间半宽。手法对照在选定方案后进行，不据此改写主榜成绩。</p></section>`;
}

const questActors=new Set('xiao yanfei hutao keqing ganyu xianyun yelan qingping pingmo zhongli'.split(' '));
function hasQuest(name){
  return questActors.has(name)||(index?.meta?.version!=='7.3.50'&&['chongyun','shenhe'].includes(name));
}
function nicoleStudy(d,kind){
  const t=teams[d.team];
  return enabled(kind)&&!d.variant&&d.phase===3&&t?.names?.[0]==='yanfei'&&t.names.includes('nicole');
}
function questFold(d){
  if(d.phase!==3||!d.members.some(m=>hasQuest(m.name)))return '';
  return `<details class="how quest"><summary>启玄开关 · 同配装能差多少</summary><div class="questBody"></div></details>`;
}
async function checkQuest(doc,d){
  const row=doc.rows?.[d.gold];
  if(doc.origin!==index.meta.engine||doc.seedSpace!==index.meta.seedSpace||doc.begin!==index.begin||
     doc.team!==d.team||!row||row.team!==d.team||row.gold!==d.gold||row.n!==doc.n||
     row.point?.[0]!==d.phase||row.point[1]!==d.at||row.point[2]!==await digestBody(d)||
     row.point[3]!==d.mean||row.seed!==d.scenes[0].seed||row.all?.rite!==0)
    throw new Error('启玄对照数据与配装不符');
  const ids=d.members.map(m=>m.name).filter(hasQuest);
  if(!!row.driver!==(ids.length>1&&ids[0]===d.members[0].name))throw new Error('启玄对照缺失');
  for(const key of row.driver?['driver','all']:['all']){
    const values=row[key];
    if(!Number.isFinite(values.delta)||!(values.half>=0)||!(values.mean>0)||
       Math.abs(values.mean+values.delta-row.on.mean)>.00101||
       values.off.join()!==(key==='all'?ids:[ids[0]]).join())throw new Error('启玄差值不符');
  }
  return row;
}
function questView(d,v){
  const ref=v.on;
  const rows=(key,label)=>{
    const item=v[key];
    if(!item)return '';
    const cls=item.delta>item.half?'gain':item.delta<-item.half?'loss':'';
    const names=item.off.map(id=>safe(nameOf(id))).join('、');
    const contribution=ref.dps.map((score,i)=>{
      const delta=score-item.dps[i];
      return `<div><span>${safe(nameOf(d.members[i].name))}</span><span>${item.q[i]} → ${ref.q[i]}</span><b>${signed(delta)}</b></div>`;
    }).join('');
    return `<div class="questCase">
      <div class="split"><b>${label}</b><strong class="${cls}">${compactDelta(item.delta,item.mean)}</strong></div>
      <p>关闭${names}的启玄后为 ${fmt(item.mean)} DPS。开启后相差 <b class="${cls}">${signed(item.delta)} ± ${fmt(item.half)}</b>。</p>
      <div class="questTable"><div><small>队员</small><small>平均 Q · 关 → 开</small><small>DPS 差值</small></div>${contribution}</div>
      <p>大合仪覆盖　${pct(item.rite)} → ${pct(ref.rite)}${labels[teams[d.team].goal]?`<br>${labels[teams[d.team].goal]}　${pct(item.rate)} → ${pct(ref.rate)}`:''}</p>
      <button class="textbtn" data-toggle-script="${key}">${icon('download',14)}下载关闭后的脚本</button>
    </div>`;
  };
  return `<div class="questLead">启玄开启 · 复测前 ${v.n} 场 <b>${fmt(ref.mean)} DPS</b></div>
    ${rows('driver','仅切换站场角色')}${rows('all','切换全队启玄')}
    <p>相同种子下比较，差值和增幅均以关闭时为基准。± 表示约 95% 配对半宽。保持装备和输入脚本，角色能否打出动作由引擎决定。关闭开关也会影响合仪、回能和队友收益，未另行优化关闭后的队伍。</p>`;
}
function questScript(d,row){
  return d.script.split('\n').map(line=>{
    if(line.startsWith('options '))return line.replace(/iteration=\d+/, 'iteration='+row.n);
    if(row.off.some(k=>line.startsWith(k+' char lvl=')))return line.replace(/;$/,' +params=[qixuan=0];');
    return line;
  }).join('\n');
}
function prepareQuest(d){
  const panel=$('.quest');
  if(!panel)return;
  const node=panel.querySelector('.questBody');
  let pending=false, row;
  async function read(){
    if(!panel.open||pending||row)return;
    pending=true;
    node.textContent='核对启玄开关与种子…';
    try{
      const id='quest-'+d.team;
      const doc=memory.get(id)||await getJSON(id,d.at);
      const data=await checkQuest(doc,d);
      if(!node.isConnected)return;
      node.innerHTML=questView(d,data);
      row=data;
      putDetail(id,doc);
    }catch{
      node.innerHTML='暂时无法核对启玄实验。<button class="textbtn" data-retry-toggle>重试</button>';
    }finally{pending=false}
  }
  panel.addEventListener('toggle',read);
  panel.addEventListener('click',e=>{
    if(e.target.closest('[data-retry-toggle]'))read();
    const mode=e.target.closest('[data-toggle-script]')?.dataset.toggleScript;
    if(row&&mode&&row[mode]?.off)saveFile(`${d.team}-${d.gold}-${mode}-off.gcsim`,questScript(d,{...row[mode],n:row.n}));
  });
}

function techniqueFold(d){
  if(d.phase!==3||!['hutao','yanfei'].includes(d.members[0].name))return '';
  const hu=d.members[0].name==='hutao';
  return `<details class="how handTest"><summary>${hu?'胡桃一命 · 换起手的收益':'烟绯 · 第二次 E 和普攻次数'}</summary>
    <div class="handBody"></div></details>`;
}
function handDiff(row,left,right){
  const x=Math.min(left,right),y=Math.max(left,right);
  const pair=row.pairs.find(r=>r[0]===x&&r[1]===y);
  if(!pair||x===y)throw new Error('缺少手法组合');
  return [2,4,6].map(i=>[left<right?pair[i]:-pair[i],pair[i+1]]);
}
function handColumns(hint,hu){
  const def=hu?[3,1]:[1,0];
  if(!/^[0-5]-[0-5]$/.test(hint))return def;
  const [a,b]=hint.split('-').map(Number);
  return a!==b&&Math.max(a,b)<(hu?6:2)?[a,b]:def;
}
function validateHands(row,hu){
  const cols=hu?6:2, ok=(x,y)=>Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<.0016;
  if(row.cells?.length!==2||row.cells.some(arm=>arm.length!==cols||arm.some(c=>
      c.length!==8||!c.every(Number.isFinite)||c[0]<=0||c[1]>c[2]||c[5]>c[6]||
      (hu?c[3]>c[1]:c[3]>c[4]||c[4]>c[1])))||row.arms.length!==cols||
      row.pairs.length!==cols*(cols-1)/2)throw new Error('手法记录不完整');
  const [u,v]=row.cells;
  for(let i=0;i<cols;i++){
    if(!ok(row.arms[i][0],v[i][0]-u[i][0])||!(row.arms[i][1]>=0))throw new Error('两组条件不匹配');
    for(let j=i+1;j<cols;j++){
      const [a,b,interaction]=handDiff(row,i,j);
      if(![a,b,interaction].every(part=>Number.isFinite(part[1])&&part[1]>=0)||
        !ok(a[0],u[j][0]-u[i][0])||!ok(b[0],v[j][0]-v[i][0])||!ok(interaction[0],b[0]-a[0]))
        throw new Error('手法差值不匹配');
    }
  }
  return row;
}
async function checkHands(doc,d){
  const row=doc.points?.find(r=>r.gold===d.gold);
  const hu=d.members[0].name==='hutao',cons=d.members[0].cons;
  const discount=hu&&freeFirst('hutao');
  const price=hu?d.gold-Math.max(0,cons-Number(discount)):d.gold;
  if(!row||doc.schema!==1||doc.seedSpace!==index.meta.seedSpace||doc.phase!==d.phase||
      doc.team!==d.team||row.team!==d.team||row.n!==128||row.phase!==d.phase||
      row.mean!==d.mean||row.at!==d.at||row.origin!==await digestBody(d)||row.seed!==d.scenes[0].seed||
      row.cons!==cons||row.price[0]!==price||row.price[1]!==price+Number(hu&&!discount)||
      doc.labels?.length!==(hu?6:2))throw new Error('未找到匹配的手法实验');
  return validateHands(row,hu);
}
function handView(d,labels,row,a,b){
  const hu=d.members[0].name==='hutao';
  const state=hu?['0 命','1 命']:['不追加 E','尝试再 E'];
  const [off,on,delta]=handDiff(row,a,b);
  const style=([v,h])=>v>h?'gain':v < -h?'loss':'';
  const line=pair=>`<b class="${style(pair)}">${signed(pair[0])}</b><small>± ${fmt(pair[1])}</small>`;
  const choices=(id,chosen)=>`<label><b>${id}</b><select aria-label="手法 ${id}" data-hand="${id}">${labels.map((v,j)=>`<option value="${j}" ${j===chosen?'selected':''}>${safe(v)}</option>`).join('')}</select>${icon('down',14)}</label>`;
  const bars=(title,x,y)=>`<div><span>${title}</span><span>${x}</span><span>${y}</span></div>`;
  const cap=row.changes.map(({slot,level,removed})=>{
    const sub=Object.entries(removed).map(([k,n])=>safe(stats[k]||k)+'减 '+n+' 条');
    if(d.members[slot].level!==level)sub.unshift('降至 '+level+' 级');
    return safe(nameOf(d.members[slot].name))+' '+sub.join('、');
  });
  const hint=hu?`以本档队友和装备为底，扣掉胡桃的付费命座，再单独比较 0 命与 1 命。`:
    '都以 QZ、EAZ 起手，只改变中间的普重段和是否尝试再打 EAZ。无 Q 时动作相同。';
  const count=(c,i)=>hu&&!i?'—':ratioText(c[1],c[2]);
  const head=hu?'前三发满影率':'双 E 命中 / Q';
  const tail=hu?'满影且蒸发 / 场':'第二 E 后蒸发率';
  const metric=(c,i)=>hu?(i?(c[3]/row.n).toFixed(2):'—'):ratioText(c[3],c[4]);
  const value=delta[0];
  const outcome=Math.abs(value)<=delta[1]?'两种条件下的手法收益接近':
      (hu?'升到一命后':'尝试第二次 E 后')+'，换手法的收益'+(value>0?'增加':'减少');
  const title=hu?'加一命':'追加 EAZ';
  return `<p>${hint}</p>
    ${cap.length?`<p>两边共同按 ${row.price[0]} 金的上限调整。 ${cap.join('。')}。</p>`:''}
    <div class="handPick">${choices('A',a)}${choices('B',b)}</div>
    <div class="handCells">
      ${bars('队伍 DPS','手法 A','手法 B')}
      ${row.cells.map((r,i)=>bars(state[i]+(hu?` · ${row.price[i]} 金`:''),fmt(r[a][0]),fmt(r[b][0]))).join('')}
      ${bars(title+' 的差值',line(row.arms[a]),line(row.arms[b]))}
    </div>
    <div class="handGain">
      <div>从 A 换到 B，队伍 DPS 变化</div>
      <div>${[off,on].map((q,i)=>`<span>${state[i]} ${line(q)}</span>`).join('')}</div>
      <strong>${outcome}</strong><div>两项收益之差　<b class="${style(delta)}">${signed(value)} ± ${fmt(delta[1])}</b></div>
    </div>
    <div class="handCells">
      ${bars(head,'手法 A','手法 B')}
      ${row.cells.map((r,i)=>bars(state[i],count(r[a],i),count(r[b],i))).join('')}
      ${bars(tail,'A','B')}
      ${row.cells.map((r,i)=>bars(state[i],metric(r[a],i),metric(r[b],i))).join('')}
    </div>
    <p>${hu?'起手后继续普重，带闲云时尝试普重下落。体力保护随命座切换。满影率按 E 内前三次重击的实际起手统计。':'追加 EAZ 受冷却和 Q 剩余时间限制，可能穿插 AZ 过渡。双 E 按 Q 内两发均命中统计。第二 E 后蒸发率只看紧接的那次重击。'}</p>
    <p>四组使用同一组 ${row.n} 个种子。逐场计算差值后给出均值和约 95% 半宽。只作对照，不替换本档成绩。</p>
    <button class="textbtn" data-share-hand>${icon('share',15)}复制本组对照链接</button>`;
}
function prepareHands(d){
  const panel=$('.handTest');
  if(!panel)return;
  const node=panel.querySelector('.handBody');
  const hint=S.duo;
  let [a,b]=handColumns(hint,d.members[0].name==='hutao');
  let row,labels,pending=false;
  const render=()=>{node.innerHTML=handView(d,labels,row,a,b)};
  async function read(){
    if(pending||row||!panel.open)return;
    pending=true;
    node.textContent='正在核对四组手法…';
    try{
      const id='tech-'+d.team;
      const doc=memory.get(id)||await getJSON(id,d.at);
      const data=await checkHands(doc,d);
      if(!node.isConnected)return;
      labels=doc.labels;row=data;render();putDetail(id,doc);
    }catch{
      row=null;
      node.innerHTML='暂时无法核对这组手法。<button class="textbtn" data-retry-hand>重试</button>';
    }finally{pending=false}
  }
  panel.addEventListener('toggle',()=>{
    if(panel.open)read();
    else if(S.duo){S.duo=null;storeHash()}
  });
  panel.addEventListener('change',e=>{
    const side=e.target.dataset.hand;
    if(!row||!side)return;
    const v=Number(e.target.value);
    if(side==='A'){if(v===b)b=a;a=v}
    else{if(v===a)a=b;b=v}
    S.duo=a+'-'+b;storeHash();render();
    node.querySelector('[data-hand='+side+']')?.focus({preventScroll:true});
  });
  panel.addEventListener('click',e=>{
    if(e.target.closest('[data-retry-hand]'))read();
    if(e.target.closest('[data-share-hand]')&&row)
      copy(home()+'#view=board&team='+d.team+'&g='+d.gold+'&tab=combat&duo='+a+'-'+b);
  });
  if(/^[0-5]-[0-5]$/.test(hint)){
    panel.open=true;
    read().then(()=>{if(panel.isConnected)panel.scrollIntoView({block:'start'})});
  }
}

function combat(d) {
  const t=chosen(), goal=labels[t.goal];
  const after=d.scenes[0];
  const values=d.members.map((m,i)=>{
    const v=d.scenes.map(s=>s.members[i].dps);
    return {m,i,v:v[0]};
  });
  const total=values.reduce((a,row)=>a+row.v,0);
  const srow=(title,fn)=>`<tr><td>${title}</td>${d.scenes.map(s=>`<td>${fn(s)}</td>`).join('')}</tr>`;
  const wait=(s,key)=>((s.wait[key]||0).toFixed(1)+' 秒');
  const report=Object.keys(reactions).filter(k=>d.scenes.some(s=>s.reactions[k]));
  return `<div class="pad">
    <h3>${metrics[S.metric]} · 队员贡献</h3>
    <div class="contrib">${values.sort((a,b)=>b.v-a.v).map(({m,i,v})=>`<button data-piece="${i}">${avatar(m.name,31)}<b>${safe(nameOf(m.name))}</b>
      <span class="track"><i style="background:${palette[i]};width:${pct(v/total)}"></i></span><strong>${fmt(v)}</strong><small>${pct(v/total)}</small></button>`).join('')}</div>
    ${leadCombat(d)}
    ${atlasLink(d)}
    ${d.team==='oracle'&&d.gold===12&&d.phase===2&&!d.variant?portraitLink():''}
    ${nicoleStudy(d,'quest')?questFold(d):''}
    ${nicoleStudy(d,'technique')?techniqueFold(d):''}
    ${nicoleStudy(d,'follow')&&d.rotation?.phrases?followLink(d.team,d.gold):''}
    ${mechanicsView(d)}
    ${xiaoView(d)}
    ${projectionView(d)}
    ${controlPanel(d)}
    ${d.switches?`<details class="how"><summary>与上一轮对照 · 配装和手法各影响多少</summary>${crossoverView(d.switches)}</details>`:''}
    <h3>爆发循环</h3>
    <div class="scroll"><table><thead><tr><th>队员</th><th>前 60 秒</th><th>后 60 秒</th><th>合计 Q</th></tr></thead><tbody>
    ${after.members.map((m,i)=>`<tr><td>${safe(nameOf(t.names[i]))}</td><td>${m.early.toFixed(2)}</td><td>${Math.max(0,m.burst-m.early).toFixed(2)}</td><td>${m.burst.toFixed(2)}</td></tr>`).join('')}
    </tbody></table></div>
    <h3>反应与等待</h3>
    <div class="scroll"><table><thead><tr><th>同一配装与轮转</th><th>120 秒 · 每 6 秒掉球</th></tr></thead><tbody>
      ${srow('平均 DPS',s=>fmt(s.mean))}${srow('95% 区间半宽',s=>'± '+fmt(1.96*s.sd/Math.sqrt(s.n)))}
      ${srow('大合仪覆盖',s=>pct(s.rite))}
      ${goal?srow(goal,s=>pct(s.rate))+srow('成功 / 机会（每场）',s=>`${(s.success/s.n).toFixed(1)} / ${(s.eligible/s.n).toFixed(1)}`)+srow('达成条件的伤害占比',s=>pct(s.fraction)):''}
      ${srow('能量等待',s=>wait(s,'insufficient_energy'))}
      ${srow('体力等待',s=>wait(s,'insufficient_stamina'))}
      ${srow('冷却等待',s=>`${['swap_cd','skill_cd','burst_cd','dash_cd'].reduce((n,k)=>n+(s.wait[k]||0),0).toFixed(1)} 秒`)}
      ${report.map(k=>srow(`${reactions[k]}次数`,s=>(s.reactions[k]||0).toFixed(1))).join('')}
    </tbody></table></div>
    <p class="note">独立复测 ${after.n} 场。${t.goal==='freeze'?'冻结目标命中率统计站场角色的冰伤命中前敌人已冻结的比例，不代表整场冻结时间。':goal?'触发率按主输出指定伤害通过附着冷却的命中统计。伤害占比的分母是同类全部伤害，含未附着的命中。':'反应次数统计全队实际触发事件。'}能量不足时脚本也可跳过爆发，请结合队员详情里的 Q 次数判断循环。</p>
    ${d.particles?`<div class="callout"><h3>战技产球对照</h3><p>${d.members.filter(m=>assumed.includes(m.name)).map(m=>nameOf(m.name)).join('、')}的普通战技从 4 球改为 5 球，固定配装与手法，配对 ${d.particles.n} 个种子。120 秒 DPS 变化 <b>${sign(d.particles.delta)}${fmt(d.particles.delta)} ± ${fmt(d.particles.half)}</b>，仅用于评估假设影响。</p></div>`:''}
    <h3>采样信息</h3>
    ${!classic&&teams[d.team]?.names?.[0]==='yanfei'&&teams[d.team].names.includes('nicole')?weaponTestLink('10 把法器对照'):''}
    ${networkAvailable(d.team)?`<button class="textbtn" data-act="teamNetwork">本队神经网络手法对照 ${icon('right',14)}</button>`:''}
    ${d.search?.pilot?`<p class="note">先用 ${d.search.pilot} 场初测，${d.search.promoted} 案各跑 ${d.search.fullScreen} 场重筛，复选每案 ${d.search.selection} 场。${d.search.peerPlans?'另借用 '+d.search.peerPlans+' 套其他队伍的动作或圣遗物思路，在本队重新测试。':''}${d.search.rollProbes?'副词条单人调整 '+d.search.rollProbes+' 案，多人组合 '+d.search.rollJoins+' 案。':''}</p>`:''}
     ${buffLink(d.team,d.gold,d.phase)}
    ${networkAvailable(d.team)?jointLink(null,false,d.team,d.gold)+pathLink(d.team,d.gold,d.phase)+gearStudyLink(d.team)+tempoLink(d.team)+experimentLink('duet',d.team)+experimentLink('curve',d.team):''}
    ${d.ordered?orderedSummary(d):''}
    ${d.discovery?.guided?`<p class="note">神经网络对 ${fmt(d.discovery.guided.predicted)} 条动作排序，等量抽取推荐和随机手法，合计实测 ${fmt(d.discovery.guided.measured)} 条。两组共补入 ${d.discovery.guided.added} 条复赛手法，由模拟器与其他方案一起选拔。预测分数不计入榜单。</p>`:''}
    ${d.discovery?`<p class="note">七代手法搜索另测 ${fmt(d.discovery.measured)} 套方案，含 ${fmt(d.discovery.scripts)} 种动作编码。${fmt(d.discovery.raced)} 套复赛后保留 ${d.discovery.retained} 套参加本轮交叉筛选。${d.discovery.refit?`另固定手法、武器、套装与主词条，实测 ${d.discovery.refit.measured} 套副词条分配，补入 ${d.discovery.refit.added} 案。`:''} </p>`:''}
    <p class="note">${d.variant?'备选与主案配对复测 '+fmt(d.n)+' 场。':'本阶段实际测量 '+fmt(d.candidates)+' 个不同方案，共 '+fmt(d.samples)+' 场。'}${d.invalid?`另有 ${fmt(d.invalid)} 次无效输入，未计入成绩。`:''}${d.prescreen?`其中本地筛选 ${fmt(d.prescreen.samples)} 场，服务器复测与对照 ${fmt(d.samples-d.prescreen.samples)} 场。`:''}复测起始种子为 ${d.scenes.map(s=>s.seed).join(' / ')}，各自逐次加一。约 95% 区间只反映模拟抽样误差。</p></div>`;
}
const scriptDuration=120;
function sourceText(d) { return d.script; }
function supportInfo(d){
  if(!d.support?.length)return '';
  return `<div class="supportMoves"><b>辅助动作</b>
    ${d.support.map(({slot,label})=>{
      const who=d.members[slot].name;
      return `<div>${avatar(who,26)}<span>${safe(nameOf(who))}</span><b>${safe(label)}</b></div>`;
    }).join('')}
    <small>${d.rotation.split?'分段回场时，同一人的动作可能拆开执行。':''}${d.support.some(x=>x.label.includes('接球'))?'接球时先判断能量与冷却，必要时最多补两次普攻并短等 16 帧，再检查 Q。':''}实际施放见下方时间线。</small>
  </div>`;
}
function scriptTab(d) {
  return `<div class="pad"><p class="strategy">${safe(chosen().why)}</p>
    <div class="sequence">${d.rotation.order.map(i=>`<span>${avatar(d.members[i].name,30)} ${safe(nameOf(d.members[i].name))}</span>`).join(icon('arrow',13))}</div>
    <p class="note">${safe(driverLegend(d))}${weaveLegend(d)}。技能按实际冷却和能量状态执行，出场顺序可能变化。</p>
    ${actualInputs(d)}
    ${supportInfo(d)}
    ${timeline(d)}
    <div class="split codebar"><b>120 秒 · GCSL</b>
      <div class="actions"><button class="btn" data-act="copyCode">${icon('copy',15)}复制</button><button class="btn" data-act="saveCode">${icon('download',15)}GCSL</button></div></div>
    <pre><code>${safe(sourceText(d))}</code></pre>
    <div class="note">适用于支持本批预览角色的 kirara-sim 构建。常规 CLI 会使用新的随机种子。</div>
    <button class="textbtn" data-act="json">${icon('download')}下载该档完整 JSON</button></div>`;
}
function tableTab() {
  const t=chosen();
  let rows='';
  for(let g=t.min;g<=maxGold(t);g++){
    const p=point(t,g);
    if(t.milestones&&!p)continue;
    rows+=`<tr class="${g===S.gold?'current':''}"><td><button class="textbtn" data-go="${g}">${g} 金 ${icon('right',13)}</button></td><td>${p?p[0]+' 金':'—'}</td><td>${fmt(p?.[1])}</td>${fieldEdition?`<td>${fmt(p?.[13])}</td><td>${p?pct(p[13]/p[1]):'—'}</td><td>${p?p[14].toFixed(1)+' 秒':'—'}</td>`:''}<td>${p?'±'+fmt(p[4]):'—'}</td><td>${changeText(t,p,g)}</td><td>${p?p[6]+' 场':'—'}</td></tr>`;
  }
  return `<div class="pad"><div class="split"><p class="small">增幅按${metrics[S.metric]}计算，点击金数打开该档配装。</p><button class="btn" data-act="export">${icon('download',14)} CSV</button></div>
    <div class="scroll tableBox"><table><thead><tr><th>预算</th><th>实投</th><th>120 秒 DPS</th>${fieldEdition?'<th>个人 DPS</th><th>占比</th><th>站场</th>':''}<th>全队 95% 半宽</th><th>较上一金</th><th>复测</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
}
async function getJSON(name, key) {
  const req={cache:'no-store'};
  if(typeof AbortSignal!=='undefined'&&AbortSignal.timeout)req.signal=AbortSignal.timeout(12500);
  const response=await fetch('/assets/'+dataPrefix+name+'.js?v='+encodeURIComponent(key),req);
  if(!response.ok)throw new Error('HTTP '+response.status);
  if(name==='live' && response.headers.has('Date')) {
    const clock=Date.parse(response.headers.get('Date'));
    if(Number.isFinite(clock))clockOffset=clock-Date.now();
  }
  const data=await response.json();
  if(!Array.isArray(data)||!data[0])throw new Error('读取数据失败');
  return data[0];
}
const phaseTitle=fieldEdition?['独立复测']:['首轮','分段组合','多轮进化','交叉复核'];
function archiveVersions(){
  // The first public site supported only the first-phase bundle.
  const stored=index.archives??[0];
  return enabled('survey')&&!stored.includes(0)?[0,...stored]:stored;
}
function putDetail(id,d){
  if(!memory.has(id)&&memory.size>=50)memory.delete(memory.keys().next().value);
  memory.set(id,d);
  return d;
}
async function archived(t,g,phase){
  const key='p'+phase+'-'+t.id+'-'+g;
  if(memory.has(key))return memory.get(key);
  const d=await getJSON(key,index.meta.seedSpace);
  if(d.team!==t.id||d.gold!==g||d.phase!==phase||d.duration!==120)
    throw new Error('historical build mismatch');
  return putDetail(key,d);
}
function diffOptions(list,selected){
  return list.map(v=>`<option value="${v}" ${v===selected?'selected':''}>${phaseTitle[v]}</option>`).join('');
}
function diffCaption(a,b,latest){
  return '从'+phaseTitle[a]+'到'+(b===latest?'最新':phaseTitle[b])+'，改了什么';
}
function choosePair(phases,a,b,changed){
  // A tap on either end should always yield two ordered, available stages.
  const valid=phases.filter((v,i,x)=>i===0||v>x[i-1]);
  if(valid.length<2)return null;
  if(!valid.includes(b)||b===valid[0])b=valid.at(-1);
  if(!valid.includes(a)||a===valid.at(-1))a=valid.at(-2);
  if(a>=b){
    if(changed==='to')a=valid[valid.indexOf(b)-1];
    else b=valid[valid.indexOf(a)+1];
  }
  return [a,b];
}
function phaseSelector(d,current){
  const phases=archiveVersions().filter(v=>v<current.phase);
  if(!phases.length)return '';
  const old=d.phase!==current.phase;
  const previous=previousVisit?.points[d.team+'-'+d.gold]?.[3];
  const from=phases.includes(S.fromPhase)?S.fromPhase:old?d.phase:phases.includes(previous)?previous:phases.at(-1);
  const all=[...phases,current.phase];
  const [a,b]=choosePair(all,from,S.toPhase);
  return `<div class="archiveStrip">
    <div class="phaseTabs" role="group" aria-label="历史配装">
      <button data-phase="latest" aria-pressed="${!old}">最新</button>
      ${phases.map(v=>`<button data-phase="${v}" aria-pressed="${v===d.phase}">${phaseTitle[v]}</button>`).join('')}
    </div>
    ${old?`<div class="oldPoint"><b>${phaseTitle[d.phase]} · ${fmt(d.mean)} DPS</b>
      <small>${stamp(d.at)} · ${d.n} 场<br>当前为历史方案，曲线仍显示最新成绩。</small></div>`:''}
    <details class="how historyDiff"><summary data-compare-phase="${a}" data-to-phase="${b}">${diffCaption(a,b,current.phase)}</summary>
      ${phases.length>1?`<div class="diffRange">
        <label class="mode"><select aria-label="原方案轮次" data-end="from">${diffOptions(phases,a)}</select>${icon('down',14)}</label>
        ${icon('arrow',15)}
        <label class="mode"><select aria-label="新方案轮次" data-end="to">${diffOptions(all.slice(1),b)}</select>${icon('down',14)}</label>
      </div>`:''}
      <div class="difference" aria-live="polite" data-source="${current.at}"></div></details>
    ${nicoleStudy(d,'budget')?budgetFold(d):''}
    </div>`;
}
let studyIndex=null, studyRequest=null, studyRead=0;
async function loadStudies(){
  if(!enabled('research'))throw new Error('暂未发布实测对照');
  if(studyIndex&&Date.now()-studyRead<300000)return studyIndex;
  if(!studyRequest)studyRequest=getJSON('research',Math.floor(Date.now()/300000)).then(doc=>{
    if(doc.seedSpace!==index.meta.seedSpace||doc.engine!==index.meta.engine||
        doc.begin!==index.begin||!Array.isArray(doc.studies))throw new Error('研究数据版本不同');
    studyRead=Date.now();
    return studyIndex=doc;
  }).finally(()=>{studyRequest=null});
  return studyRequest;
}
const scriptBody=d=>d.script.slice(d.script.indexOf('\n')+1);
async function digestBody(d){
  const bytes=new TextEncoder().encode(scriptBody(d));
  const hash=await crypto.subtle.digest('SHA-256',bytes);
  return Array.from(new Uint8Array(hash,0,8),n=>n.toString(16).padStart(2,'0')).join('');
}
async function verifyStudy(doc,before,after){
  const row=doc.rows?.[after.gold];
  const matchesTag=async(tag,d)=>tag?.[0]===d.phase&&tag[1]===d.at&&
    tag[3]===d.mean&&tag[2]===await digestBody(d);
  const x=row?.switches;
  const valid=v=>Number.isFinite(v?.delta)&&Number.isFinite(v?.half)&&v.half>=0;
  if(doc.team!==after.team||doc.seedSpace!==index.meta.seedSpace||!row||
      row.team!==after.team||row.gold!==after.gold||row.seed!==after.scenes[0].seed||
      before.team!==after.team||before.gold!==after.gold||before.phase>=after.phase||
      !await matchesTag(row.old,before)||!await matchesTag(row.new,after)||
      x?.n!==Math.min(192,after.n)||!(x.origin>0)||
      !['gear','inputs','both','interaction'].every(k=>valid(x[k]))||
      Math.abs(x.both.delta-x.gear.delta-x.inputs.delta-x.interaction.delta)>.00201)
    throw new Error('对照数据与当前配装不一致');
  if(after.phase===before.phase+1&&(x.both.delta!==after.prior?.delta||x.both.half!==after.prior?.halfDelta))
    throw new Error('对照结果与发布记录不一致');
  return x;
}
function follows(before,after){
  const prev=after.prior;
  return after.phase===before.phase+1&&prev?.phase===before.phase&&
      prev.at===before.at&&prev.mean===before.mean;
}
async function pairedStudy(before,after){
  if(scriptBody(before)===scriptBody(after))return null;
  if(after.phase===before.phase+1){
    if(!follows(before,after))throw new Error('上一轮的方案不同');
    if(after.switches)return after.switches;
  }
  if(!enabled('research'))return null;
  const studies=await loadStudies();
  const listing=studies.studies.find(r=>r.a===before.phase&&r.b===after.phase);
  if(!listing)return null;
  const id='compare'+before.phase+after.phase+'-'+after.team;
  const key=id+'-'+listing.sha;
  const doc=memory.get(key)||await getJSON(id,listing.sha.slice(0,16));
  const x=await verifyStudy(doc,before,after);
  putDetail(key,doc);
  return x;
}
function crossoverView(x){
  if(!x)return '';
  const versions=[['gear','只换配装'],['inputs','只换手法'],['both','两者都换']];
  const scale=Math.max(1,...versions.map(([k])=>Math.abs(x[k].delta)));
  return `<section class="matrix">
    <b>拆开看差值 · 同组 ${x.n} 场</b>
    <p>原方案 ${fmt(x.origin)} DPS</p>
    ${versions.map(([k,label])=>{
      const v=x[k],w=Math.abs(v.delta)/scale*50;
      return `<div><span>${label}</span><span class="barCenter"><i class="${v.delta>=0?'plus':'minus'}" style="width:${w}%"></i></span>
         <span>${signed(v.delta)} ± ${fmt(v.half)}</span></div>`;
    }).join('')}
    ${x.interaction?`<p class="interaction">交互项　${signed(x.interaction.delta)} ± ${fmt(x.interaction.half)} DPS</p>`:''}
    <p>三项都与原方案比较。配装包括命座、等级、武器与圣遗物，动作按实际命座执行。两者都换的收益减去两项单独收益，就是交互项。± 表示配对差约 95% 区间的半宽。</p>
  </section>`;
}

// Adjacent gold controls use the current validation prefix. Earlier phases
// don't have this data, and their published numbers must stay unchanged.
const thresholds={8:'首位 100 级',12:'圣遗物词条上限',16:'全队 100 级'};
function budgetFold(doc){
  const t=teams[doc.team];
  if(!t)return '';
  const current=t.points.find(p=>p[0]===doc.gold);
  const prior=t.points.find(p=>p[0]===doc.gold-1);
  if(doc.phase!==3||current?.[5]!==3||prior?.[5]!==3)return '';
  const label=thresholds[doc.gold];
  return `<details class="how goldDiff"><summary>${doc.gold-1} → ${doc.gold} 金 · ${label?label+'带来多少变化':'多花一金，改了什么'}</summary>
    <div class="budgetBody" aria-live="polite"></div></details>`;
}
function matchesBudget(doc,t,current,prior){
  const g=current[0],v=doc.rows?.[g];
  const agrees=(tag,p)=>tag?.[0]===p[5]&&tag[1]===p[8]&&tag[2]===p[12]&&tag[3]===p[1];
  if(doc.origin!==index.meta.engine||doc.seedSpace!==index.meta.seedSpace||doc.begin!==index.begin||
    doc.team!==t.id||!v||v.team!==t.id||v.gold!==g||v.n!==doc.n||prior[0]+1!==g||
    !agrees(v.old,prior)||!agrees(v.new,current)||!!thresholds[g]!==!!v.unlocked||
    !Number.isFinite(v.total?.delta)||!(v.total.half>=0)||!(v.total.mean>0)||!(v.total.from>0)||
    Math.abs(v.total.mean-v.total.from-v.total.delta)>.00101||
    v.unlocked&&(![v.unlocked,v.other].every(x=>x&&x.from>0&&x.mean>0&&x.half>=0&&Number.isFinite(x.delta)&&Math.abs(x.mean-x.from-x.delta)<=.00101)||
      v.other.from!==v.total.from||v.other.mean!==v.unlocked.from||v.unlocked.mean!==v.total.mean)||
    v.unlocked&&Math.abs(v.unlocked.delta+v.other.delta-v.total.delta)>.00101)
    throw new Error('逐金实验与当前成绩不符');
  return v;
}
function unlockView(t,row){
  if(!row.unlocked)return '';
  const title=thresholds[row.gold];
  const effect=col=>`<span class="${col.delta>col.half?'gain':col.delta<-col.half?'loss':''}">${signed(col.delta)} ± ${fmt(col.half)}</span>`;
  const steps=row.adjustments.map((m,i)=>{
    const changed=m.to!==m.level?`Lv.${m.level} → ${m.to}`:
      Object.entries(m.add).map(([k,n])=>safe(stats[k])+' +'+n).join('　');
    return changed?`<div><small>${safe(nameOf(t.names[i]))}</small><span>${changed}</span></div>`:'';
  }).join('');
  const note=row.gold===12?'保留主属性和每一种有效副词条，减去满足旧上限所需的最少词条数，用独立样本挑选一组分配。':
    row.gold===16?'在最多一位 100 级的方案中，用独立样本选择对照。':'对照方案中四人都是 90 级。';
  return `<section class="unlock">
    <b>${title} · 固定本档投入</b>
    <p>${row.gold} 金沿用旧限制时为 ${fmt(row.unlocked.from)} DPS。解除限制后为 ${fmt(row.unlocked.mean)} DPS。</p>
    <div class="split"><span>新上限的影响</span>${effect(row.unlocked)}</div>
    <div class="split"><span>其他变化合计</span>${effect(row.other)}</div>
    <div class="unlockChanges">${steps||'本档未使用新增额度'}</div>
    <p>上面列出对照和本档之间的差别。${note}其他变化包括两档间的投资、配装和操作调整。每个区间单独从配对样本计算。</p>
  </section>`;
}
function prepareBudget(current){
  const fold=$('.goldDiff');
  if(!fold)return;
  const node=fold.querySelector('.budgetBody');
  const t=teams[current.team],g=current.gold;
  const a=t.points.find(p=>p[0]===g-1), b=t.points.find(p=>p[0]===g);
  let pending=false;
  async function read(){
    if(!fold.open||pending||node.querySelector('.diffHead'))return;
    pending=true;
    node.textContent='读取两档实测…';
    try{
      const id=t.id+'-'+a[0]+'-'+a[8],key='budget-'+t.id;
      const [before,doc]=await Promise.all([memory.get(id)||getJSON(t.id+'-'+a[0],a[8]),
                                         memory.get(key)||getJSON(key,b[8])]);
      const row=matchesBudget(doc,t,b,a);
      if(before.team!==t.id||before.gold!==g-1||before.phase!==3||before.at!==a[8]||
        before.mean!==a[1]||row.seed!==current.scenes[0].seed)throw new Error('相邻金数不符');
      if(node.isConnected){
        putDetail(id,before);
        putDetail(key,doc);
        node.innerHTML=deltaView(before,current,null,row);
      }
    }catch{
      node.innerHTML='暂时无法核对这两档。<button class="textbtn" data-retry-gold>重试</button>';
    }finally{pending=false}
  }
  fold.addEventListener('toggle',read);
  fold.addEventListener('click',e=>{if(e.target.closest('[data-retry-gold]'))read()});
}

function deltaView(before,after,cross=null,adjacent=null){
  const delta=after.mean-before.mean;
  const names=before.members.map(m=>nameOf(m.name));
  const group=d=>d.rotation.order.map(i=>names[i]).join(' → ');
  const rate=labels[teams[after.team].goal];
  const stages=follows(before,after);
  const pair=after.prior;
  const same=scriptBody(before)===scriptBody(after);
  const half=Math.hypot(before.half,after.half);
  const control=adjacent?
    `同种子复测 ${adjacent.n} 场　${fmt(adjacent.total.from)} → ${fmt(adjacent.total.mean)}<br>配对差值 ${signed(adjacent.total.delta)} ± ${fmt(adjacent.total.half)} DPS（约 95% 半宽）`:
    same?'同一方案更新样本，差异来自抽样。':cross?
      `同种子差值 ${signed(cross.both.delta)} ± ${fmt(cross.both.half)} DPS（${cross.n} 场）`:
      stages&&Number.isFinite(pair?.delta)?
      `同种子差值 ${signed(pair.delta)} ± ${fmt(pair.halfDelta)} DPS（${pair.n} 场）`:
      `跨轮均值差 ${signed(delta)} ± ${fmt(half)} DPS`;
  const changes=after.members.map((m,i)=>{
    const old=before.members[i], a=before.scenes[0].members[i], b=after.scenes[0].members[i];
    const values=[];
    const diff=(label,x,y)=>{if(x!==y)values.push(`<div><small>${label}</small><span>${safe(x)} → ${safe(y)}</span></div>`)};
    const describe=v=>`${v.cons} 命 · Lv.${v.level}`;
    const weapon=v=>weaponName(v)+' 精'+v.refine;
    const main=v=>v.mains.map(s=>stats[s]).join(' / ');
    diff('角色',describe(old),describe(m));
    diff('武器',weapon(old),weapon(m));
    diff('套装',catalog.sets[old.set],catalog.sets[m.set]);
    diff('主属性',main(old),main(m));
    const keys=new Set([...Object.keys(old.rolls),...Object.keys(m.rolls)]);
    const changes=[...keys].map(k=>[k,(m.rolls[k]||0)-(old.rolls[k]||0)]).filter(([,x])=>x!==0);
    if(changes.length)values.push(`<div><small>词条</small><span>${changes.map(([k,v])=>safe(stats[k])+' '+signed(v)).join('　')}</span></div>`);
    const priorMove=before.support?.find(v=>v.slot===i), move=after.support?.find(v=>v.slot===i);
    if(move&&priorMove)diff('辅助动作',priorMove.label,move.label);
    if(move?.extended&&!priorMove)values.push(`<div><small>本轮辅助</small><span>${safe(move.label)}</span></div>`);
    if(Math.abs(a.burst-b.burst)>=.15)diff('场均 Q',a.burst,b.burst);
    if(Math.abs(a.skill-b.skill)>=.15)diff('场均 E',a.skill,b.skill);
    if(!values.length)return '';
    return `<div class="diffBuild"><b>${avatar(m.name,24)}${safe(names[i])}<small>${adjacent?'榜单个人':'个人'} DPS ${signed(b.dps-a.dps)}</small></b>${values.join('')}</div>`;
  }).join('');
  const rot=driverLegend(before)!==driverLegend(after);
  const position=group(before)!==group(after);
  return `<div class="diffHead">${adjacent?'<small>榜单均值　</small>':''}<b>${fmt(before.mean)} → ${fmt(after.mean)}</b>　${compactDelta(delta,before.mean)}
    <p>${control}</p>
    ${adjacent?unlockView(teams[after.team],adjacent):crossoverView(cross||(stages?after.switches:null))}
    ${rate?`<p>${rate}　${pct(before.rate)} → ${pct(after.rate)}</p>`:''}
    ${position?`<p>原顺序　${safe(group(before))}<br>新顺序　${safe(group(after))}</p>`:''}
    ${rot?`<p>原手法　${safe(driverLegend(before))}<br>新手法　${safe(driverLegend(after))}</p>`:''}
    ${!same&&!rot&&!position&&before.script.split('active ').at(-1)!==after.script.split('active ').at(-1)?'<p>技能或辅助动作有调整，可在对应轮次查看完整脚本。</p>':''}
    ${changes}</div>`;
}
function prepareDifference(current,d){
  const fold=$('.historyDiff');
  if(!fold)return;
  const node=fold.querySelector('.difference');
  const label=fold.querySelector('summary');
  const stages=[...archiveVersions().filter(v=>v<current.phase),current.phase];
  const load=v=>v===current.phase?current:v===d.phase?d:archived(teams[current.team],current.gold,v);
  let turn=0;
  async function compare(){
    const ticket=++turn;
    node.textContent='读取两轮配装…';
    try{
      const [old,next]=await Promise.all([load(+label.dataset.comparePhase),load(+label.dataset.toPhase)]);
      if(!node.isConnected||turn!==ticket)return;
      node.innerHTML=deltaView(old,next);
      try{
        const x=await pairedStudy(old,next);
        if(x&&turn===ticket&&node.isConnected)node.innerHTML=deltaView(old,next,x);
      }catch{
        if(turn===ticket&&node.isConnected)node.insertAdjacentHTML('beforeend',
          '<p class="note">配装和手法的分项数据暂未通过核对。<button class="textbtn" data-retry-diff>重试</button></p>');
      }
    }catch{
      if(turn===ticket)node.innerHTML='无法读取历史配装。<button class="textbtn" data-retry-diff>重试</button>';
    }
  }
  fold.addEventListener('toggle',()=>{
    if(fold.open){
      if(!node.querySelector('.diffHead'))compare();
    }else if(fold.isConnected&&S.fromPhase!==null){
      S.fromPhase=null;S.toPhase=null;storeHash();
    }
  });
  fold.addEventListener('change',e=>{
    const end=e.target.dataset.end;
    if(!end)return;
    const first=fold.querySelector('[data-end=from]'), last=fold.querySelector('[data-end=to]');
    const [a,b]=choosePair(stages,+first.value,+last.value,end);
    first.value=a;last.value=b;
    label.dataset.comparePhase=a;label.dataset.toPhase=b;
    label.textContent=diffCaption(a,b,current.phase);
    S.fromPhase=a;S.toPhase=b;
    storeHash();
    compare();
  });
  fold.addEventListener('click',e=>{
    if(e.target.closest('[data-retry-diff]')){studyRead=0;compare()}
  });
}
// The chart and visit log use the preselected main result. An alternative has
// its own sample count and diagnostics, paired with a prefix of that result.
function optionDoc(d,i){
  const v=d.alternatives?.[i-1];
  if(!v||v.members.length!==4||v.members.some((m,j)=>m.name!==d.members[j].name)||
    !Number.isFinite(v.mean)||!Number.isFinite(v.paired?.half)||v.paired.half<0||
    v.n>d.n||v.scenes[0].seed!==d.scenes[0].seed||v.scenes[0].n!==v.n||
    Math.abs(v.mean-v.ref-v.paired.delta)>.002||!v.script||
    v.members.reduce((sum,m)=>sum+memberCost(m),0)!==d.gold)return null;
  return {...v,team:d.team,gold:d.gold,at:d.at,phase:d.phase,duration:d.duration,
    variant:i,reference:d.mean,samples:v.n,candidates:1};
}
function planTitle(d){
  if(fieldEdition&&d.personalPick)return d.variant?'个人优先':'主案兼个人优先';
  if(fieldEdition&&d.supplement)return '分配 '+d.variant;
  return d.variant?'备选 '+d.variant:'主案';
}
function extraSpend(m){
  const c=Math.max(characterCost(m)-1,0),w=weaponCost(m);
  return [c?'命+'+c:'',w?'武+'+w:''].filter(Boolean).join(' ')||'—';
}
function goldChoices(d,selected,compare=false){
  const options=[d,...d.alternatives],u=d.allocations;
  const price=d.members.reduce((v,m)=>v+Number(characterCost(m)>0),0);
  const attr=compare?'data-ledger':'data-option';
  const title=m=>`${safe(nameOf(m.name))} · ${m.cons} 命 · ${safe(weaponName(m))} 精${m.refine} · ${memberCost(m)} 金`;
  const rows=options.map((v,i)=>({v,i})).filter(({i})=>!compare||i);
  rows.sort((a,b)=>(a.i===0?-1:b.i===0?1:b.v.mean-a.v.mean)||a.i-b.i);
  return `<div class="goldChoices">
    <div class="goldMeta"><b>4 金分配</b><span>起步 ${price} 金 · 追加 ${4-price} 金</span>
      <span>合格 ${u.published} / ${u.possible} 种</span></div>
    <div class="goldHead"><span>方案</span>${d.members.map(m=>`<span title="${safe(nameOf(m.name))}">${safe(nameOf(m.name))}</span>`).join('')}<span>团队 DPS</span></div>
    <div class="goldList" role="group" aria-label="${compare?'选择同金对照':'同金方案'}">${rows.map(({v,i})=>{
      const current=i===selected,kind=v.personalPick?'个人':v.supplement?'分配':i?'备选':'主案';
      return `<button ${attr}="${i}" aria-pressed="${current}"><span>${i?kind+' '+i:'主案'}</span>${
        v.members.map(m=>`<span title="${title(m)}" aria-label="${title(m)}">${extraSpend(m)}</span>`).join('')}
        <strong>${fmt(v.mean)}<small>${i&&compare?compactDelta(v.paired.delta,v.ref):v.n+' 场'}</small></strong></button>`;
    }).join('')}</div>
    <div class="goldTips">命、武分别表示在命座、武器上追加的金数。横线表示不追加。标为“分配”的方案搜索较短。</div>
  </div>`;
}
function positionChoice(panel){
  const row=panel?.querySelector?.('.goldList [aria-pressed=true]');
  if(!row)return;
  const list=row.parentElement;
  list.scrollTop=Math.max(0,row.offsetTop-(list.clientHeight-row.offsetHeight)/2);
}
function planSelector(d,selected){
  if(!d.alternatives?.length)return '';
  if(d.allocations&&d.alternatives.length>=6)return goldChoices(d,selected);
  return `<div class="optionsBar" role="group" aria-label="同金方案">${[d,...d.alternatives].map((v,i)=>{
    const diff=i?compactDelta(v.mean-d.mean,d.mean):'';
    return `<button data-option="${i}" aria-pressed="${selected===i}"><b>${v.personalPick?(i?'个人优先':'主案兼个人优先'):i?'备选 '+i:'主案'}</b><strong>${fmt(v.mean)}</strong><small>${i?diff:v.n+' 场'}</small></button>`;
  }).join('')}</div>`;
}
let activePrimary=null;
let ledger=null;
function movement(base,v){
  const parts=base.members.map((m,i)=>{
    const other=v.members[i],cons=characterCost(other)-characterCost(m),weapon=weaponCost(other)-weaponCost(m);
    const title=safe(nameOf(m.name));
    const label=(s,n)=>n?`<span class="${n>0?'buy':'return'}">${title}${s} <b>${signed(n)}</b></span>`:'';
    return label('命座',cons)+label('武器',weapon);
  }).join('');
  return parts||'<span>金数分配相同，比较装备变化</span>';
}
function ledgerBody(base,i){
  const alt=optionDoc(base,i);
  if(!alt)return '<div class="empty">当前档暂无这套备选。</div>';
  const value=alt.paired.delta,h=alt.paired.half;
  const amount=m=>`<span class="splitCost">角色 ${characterCost(m)} ＋ 武器 ${weaponCost(m)}</span>`;
  const cell=(m,a)=>`<div class="spendingCell">
    <span class="${m.cons!==a.cons?'changedCell':''}"><b>${m.cons} 命</b> · Lv.${m.level}</span>
    <span class="${m.weapon!==a.weapon||m.refine!==a.refine?'changedCell':''}">${safe(weaponName(m))} <b>精${m.refine}</b></span>
    ${amount(m)}</div>`;
  const nav=base.allocations&&base.alternatives.length>=6?goldChoices(base,i,true):
    `<div class="ledgerNav" role="group" aria-label="选择同金对照">${base.alternatives.map((v,j)=>
        `<button data-ledger="${j+1}" aria-pressed="${i===j+1}">${v.personalPick?'个人优先':'备选 '+(j+1)}<small>${compactDelta(v.paired.delta,v.ref)}</small></button>`).join('')}</div>`;
  return `${nav}
    <div class="investment"><span>${phaseTitle[base.phase]} · 每案 ${base.gold} 金</span>${movement(base,alt)}</div>
    <div class="ledgerTable">
      <div class="ledgerBase"><span>同种子<br>${alt.n} 场</span>
        <span>主案<b>${fmt(alt.ref)}</b></span><span>备选 ${i}<b>${fmt(alt.mean)}</b></span></div>
      ${base.members.map((m,j)=>{
        const n=alt.members[j];
        return `<div><span>${avatar(m.name,27)}<small>${safe(nameOf(m.name))}</small></span>${cell(m,n)}${cell(n,m)}</div>`;
      }).join('')}
    </div>
    <p class="pairedLine">配对差值 <b>${signed(value)} ± ${fmt(h)} DPS</b>　${compactDelta(value,alt.ref)}</p>
    <p class="note">主案全 ${base.n} 场均值 ${fmt(base.mean)}。本表只对照相同种子，金色标出变化。</p>
    <div class="dialogfoot"><button data-act="ledgerCSV" class="btn">${icon('download',15)}全部方案</button>
      <button class="btn primary" data-adopt="${i}">看备选 ${i} 详情 ${icon('right',14)}</button></div>`;
}
function showLedger(i){
  if(!activePrimary?.alternatives?.length)return;
  ledger=activePrimary;
  dialog(ledger.allocations?nameOf(ledger.members[0].name)+'队 · 4 金对照':chosen().title+' · 同金对照',ledgerBody(ledger,i));
  positionChoice($('#dialogbody'));
}
function optionRows(base){
  const header=['队伍','金数','轮次','方案','120秒DPS','复测场数','95%半宽','主案同种子均值','配对差值','差值95%半宽','角色','命座','角色金数','武器','精炼','武器金数','等级','套装','站场动作','链接'];
  const team=teams[base.team];
  const rows=[base,...base.alternatives.map((_,i)=>optionDoc(base,i+1))].filter(Boolean);
  return [header,...rows.flatMap(d=>{
    const q=new URLSearchParams({view:'board',team:base.team,g:base.gold});
    if(base.phase<3)q.set('phase',base.phase);
    if(d.variant){q.set('alt',d.variant);q.set('at',base.at)}
    return d.members.map(m=>[team.title,d.gold,phaseTitle[d.phase],planTitle(d),d.mean,d.n,d.half,
      d.ref??'',d.paired?.delta??'',d.paired?.half??'',nameOf(m.name),m.cons,characterCost(m),
      weaponName(m),m.refine,weaponCost(m),m.level,catalog.sets[m.set],driverLegend(d),home()+'#'+q]);
  })];
}
function exportOptions(){
  if(!ledger)return;
  const csv=optionRows(ledger).map(r=>r.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n');
  saveFile(ledger.team+'-'+ledger.gold+'-options.csv','\uFEFF'+csv,'text/csv');
}
function allocationNote(base,d){
  if(!d.variant)return '';
  const delta=d.paired.delta;
  const changes=d.members.map((m,i)=>{
    const original=base.members[i],parts=[];
    if(m.cons!==original.cons)parts.push(original.cons+' → '+m.cons+' 命');
    if(m.weapon!==original.weapon||m.refine!==original.refine){
      const text=v=>safe(weaponName(v))+(weaponCost(v)?'精'+v.refine:'');
      parts.push(text(original)+' → '+text(m));
    }
    return parts.length?`<span><b>${safe(nameOf(m.name))}</b> ${parts.join('，')}</span>`:'';
  }).join('');
  return `<details class="optionDetail"><summary>
    ${d.different?'重分配':changes?'换武器':'配装或操作'} · 同种子 ${d.n} 场 <b>${signed(delta)} ± ${fmt(d.paired.half)}</b> DPS ${icon('down',14)}
    </summary><div class="optionChanges">${changes}</div>
    <p>同种子 ${d.n} 场，主案 ${fmt(d.ref)}，备选 ${fmt(d.mean)}，差值 ${compactDelta(delta,d.ref)}。${Math.abs(delta)<=d.paired.half?'这次差距在约 95% 抽样误差范围内。':''}主案和备选在复测前选定。曲线与排行保留主案。${!d.different?'本档入围方案中的金数分配有限。':''}</p></details>`;
}
function purchaseRows(base){
  const step=base.increment;
  if(!step||base.gold!==4||!Number.isInteger(step.n)||step.n<2||!Number.isFinite(step.team)||step.team<=0)return [];
  const seen=new Set(),rows=[];
  for(const row of step.checks){
    const x=row.axis,i=Math.floor(x/2),m=base.members[i];
    if(!Number.isInteger(x)||!m||seen.has(x)||!row.script||
        ['team','own'].some(k=>!Number.isFinite(row[k]?.mean)||!Number.isFinite(row[k].delta)||
          !Number.isFinite(row[k].half)||row[k].half<0||Math.abs(row[k].mean-step[k]-row[k].delta)>.002))return [];
    seen.add(x);
    const next={...m,cons:row.cons,weapon:row.weapon,refine:row.refine};
    if(memberCost(next)!==memberCost(m)+1)return [];
    let change;
    if(x%2===0){
      if(m.weapon!==next.weapon||m.refine!==next.refine)return [];
      change=m.cons+' 命 → '+next.cons+' 命';
    }else{
      if(m.cons!==next.cons||weaponCost(m)&&m.weapon!==next.weapon)return [];
      change=weaponName(m)+'精'+m.refine+' → '+(m.weapon===next.weapon?'':weaponName(next))+'精'+next.refine;
    }
    rows.push({...row,key:m.name,change});
  }
  return rows.sort((a,b)=>Number(b.valid)-Number(a.valid)||b.team.delta-a.team.delta||a.axis-b.axis);
}
function purchaseCSV(base,rows){
  const d=base.increment;
  return [['队伍','改动角色','只加 1 金','4 金队伍','5 金队伍','队伍差值','差值 95% 半宽','4 金个人','5 金个人',
    '个人差值','个人差值 95% 半宽','两个方案均达标','配对场数','起始种子','4 金原方案'],
    ...rows.map(v=>[teams[base.team].title,nameOf(v.key),v.change,d.team,v.team.mean,v.team.delta,v.team.half,
      d.own,v.own.mean,v.own.delta,v.own.half,v.valid?'是':'否',d.n,d.seed,home()+'#view=board&team='+base.team+'&g=4'])];
}
function purchaseView(base,rows){
  const d=base.increment;
  function show(v){
    const direction=Math.abs(v.team.delta)<=v.team.half?'flat':v.team.delta>0?'gain':'loss';
    return `<div class="purchaseItem">
      <div>${avatar(v.key,30)}<span><b>${safe(nameOf(v.key))}</b><small>${safe(v.change)}</small></span></div>
      <span><b>${fmt(v.team.mean)}</b><small>个人 ${fmt(v.own.mean)}</small></span>
      <span class="${v.valid?direction:'flat'}"><b>${signed(v.team.delta)} ± ${fmt(v.team.half)}</b>
        <small>${v.valid?direction==='flat'?'差异不明确':sign(v.team.delta)+pct(v.team.delta/d.team):'未同时达标'}</small></span>
      <button class="textbtn" data-purchase="${v.axis}" aria-label="下载${safe(nameOf(v.key)+v.change)}的 5 金脚本">${icon('download',15)} 脚本</button></div>`;
  }
  return `<section class="purchaseList">
    <div class="purchaseBase"><span>4 金主案 · 同种子 ${fmt(d.n)} 场</span><b>队伍 ${fmt(d.team)}</b><span>个人 ${fmt(d.own)}</span></div>
    <div class="purchaseHead"><span>仅改一处</span><span>5 金 DPS</span><span>队伍增量 ± 95% 半宽</span></div>
    ${rows.map(show).join('')}
    <p class="note">固定 4 金主案的阵容、圣遗物和条件动作。每人分别试命座和武器。免费武器可换限定精一，已有限定武器只升精炼。个人一栏为${safe(nameOf(base.members[0].name))}的 DPS。</p>
    <p class="note">共考察 ${fmt(d.tally.options)} 种加法。先筛选各人的武器，再用另一批种子复测，起始种子 ${d.seed}。4 金对照均值会与主榜略有差异。相近的增量不宜据此分高低。这些结果单独展示，不进入 5 金排行。</p>
    <div class="dialogfoot"><button class="btn" id="purchaseBase">${icon('download',15)} 4 金对照脚本</button>
    <button class="btn primary" id="purchaseCSV">${icon('download',15)} 配对差值 CSV</button></div></section>`;
}
function showPurchases(base){
  if(!base?.increment)return;
  const rows=purchaseRows(base);
  if(!rows.length){msg('加金对照数据不完整');return}
  dialog('第 5 金投给谁 · '+teams[base.team].title,purchaseView(base,rows),true);
  $('#purchaseCSV').onclick=()=>downloadRows(base.team+'-4-to-5.csv',purchaseCSV(base,rows));
  $('#purchaseBase').onclick=()=>saveFile(base.team+'-4-base.gcsim',base.script.replace(/iteration=\d+/, 'iteration='+base.increment.n));
  $$('#dialogbody [data-purchase]').forEach(button=>button.onclick=()=>{
    const row=rows.find(v=>v.axis===Number(button.dataset.purchase));
    if(row)saveFile(base.team+'-5-'+row.axis+'.gcsim',row.script);
  });
}
function memberStrip(d,base){
  return `<div class="lineup" aria-label="队员命座与武器">${d.members.map((m,i)=>{
    const original=base.members[i],spend=weaponCost(m);
    const consChange=original.cons!==m.cons;
    const equipChange=original.weapon!==m.weapon||original.refine!==m.refine;
    return `<button data-piece="${i}" class="${consChange||equipChange?'adjusted':''}">
      <span class="lineupTop">${avatar(m.name,30)}<b>${safe(nameOf(m.name))}</b><strong class="${consChange?'swapped':''}">${m.cons}命</strong></span>
      <span class="lineupWeapon ${equipChange?'swapped':''}"><span>${safe(weaponName(m))}</span><em class="${spend?'limited':''}">精${m.refine}</em></span>
      <small>${memberCost(m)} 金${freeFirst(m.name)&&m.cons>=1?' · 一命免费':''}${icon('right',12)}</small></button>`;
  }).join('')}</div>`;
}
function activeBand(base,doc,p){
  const t=chosen(),past=doc.phase!==p[5];
  const mark=past?phaseTitle[doc.phase]+' · ':'';
  const label=mark+planTitle(doc);
  if(doc.variant||past){
    $('#band').innerHTML=`<div class="focusStats"><div><div class="small">${doc.gold} 金 · ${label}${doc.personalPick?' · 团队':''} DPS</div>
      <div class="bigNum">${fmt(doc.mean)}</div></div>
      <div class="statDelta"><span class="small">${doc.variant?'较主案均值':'最新主案'}</span>
      <div>${doc.variant?compactDelta(doc.mean-base.mean,base.mean):fmt(p[1])}</div></div>${controls()}</div>`;
  }else $('#band').innerHTML=priceBand(t,p);
  $('.teamTitle').innerHTML=preview(t,[...p.slice(0,6),doc.n]);
  $('#currentPlan').innerHTML=`${leadSummary(doc)}${planSelector(base,doc.variant||0)}
    ${allocationNote(base,doc)}
    ${memberStrip(doc,base)}
    ${typeof fourStudy==='undefined'?'':fourStudy.activeLink(doc)}
    ${typeof partyFrontier==='undefined'?'':partyFrontier.inline(doc)}
    ${doc.team==='oracle'&&doc.gold===12&&doc.phase===2&&!doc.variant?portraitLink(true):atlasLink(doc,true)}
    ${base.alternatives?.length||base.increment?`<div class="ledgerOpen">
      ${base.increment?`<button data-act="spendOne" class="textbtn">第 5 金投给谁${doc.variant?' · 主案':''} ${icon('right',14)}</button>`:
      `<small>${base.alternatives.some(x=>x.different)?'命座与武器可重新分配':'同分配下更换装备'}</small>`}
      ${base.alternatives?.length?`<button data-act="ledger" class="textbtn">同金对照 ${icon('compare',15)}</button>`:''}</div>`:''}
    ${doc.variant||past?'<div class="chartRef">下方曲线为最新主案</div>':''}`;
}
function detailNav(base,doc,current){
  const options=base.alternatives?.length;
  return `${options?`<div class="selectedPlan"><span>${doc.gold} 金 · ${planTitle(doc)}　<b>${fmt(doc.mean)} DPS</b></span>
    <button data-act="toPlan" class="textbtn">切换同金方案 ${icon('layers',15)}</button></div>`:''}
    ${doc.variant?`<div class="altContext">备选使用相同种子的前 ${doc.n} 场。<button class="textbtn" data-option="0">回到主案</button></div>`:phaseSelector(base,current)}`;
}
function setOption(value){
  if(!activeDoc||S.alt===value)return;
  clearPlan();
  S.alt=value;
  S.altAt=value?activeDoc.at:0;
  S.phase=value&&activeDoc.phase<3?activeDoc.phase:S.phase;
  if(value&&S.tab==='table')S.tab='gear';
  storeHash(true);details();
}
async function details() {
  const target=$('#detailBody');
  if(!target)return;
  const n=++jobNum, t=chosen(), p=point(t);
  if(typeof fourStudy!=='undefined')fourStudy.syncPanel();
  activeDoc=null;activePrimary=null;
  $$('.detailNav [data-tab]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.tab===S.tab));
  const strip=$('#currentPlan'),table=S.tab==='table';
  if(table)target.innerHTML=tableTab();
  if(!p){
    const worker=pulse?.workers?.find(w=>w.team===t.id);
    const ready=t.points.slice().sort((a,b)=>Math.abs(a[0]-S.gold)-Math.abs(b[0]-S.gold))[0];
    const status=worker&&pulse.status==='running'&&now()-worker.updated<80?'正在计算 '+worker.gold+' 金':
      t.points.length?'已出 '+t.points.length+' 档':'等待首档复测';
    strip.innerHTML=`<div class="pendingParty"><div class="party">${t.names.map(k=>`<span>${avatar(k,28)}${safe(nameOf(k))}</span>`).join('')}</div>
      <div class="split"><span>${safe(status)}</span>${ready?`<button data-go="${ready[0]}" class="textbtn">查看 ${ready[0]} 金 · ${fmt(ready[1])} ${icon('right',13)}</button>`:''}</div></div>`;
    if(!table)target.innerHTML=t.milestones?'<div class="empty">这支队伍在该实投没有复测数据。</div>':`<div class="empty">${S.gold} 金尚未发布，出分后会自动更新。</div>`;
    return;
  }
  const key=t.id+'-'+p[0], id=key+'-'+p[8];
  if(!memory.has(id)){
    strip.innerHTML='<div class="planWait">正在读取同金方案…</div>';
    if(!table)target.innerHTML='<div class="loading">正在读取配装…</div>';
  }
  try {
    const current=memory.get(id)||(p[5]===0&&enabled('research')&&archiveVersions().includes(0)
      ?await archived(t,p[0],0).catch(()=>getJSON(key,p[8])):await getJSON(key,p[8]));
    const base=S.phase!=null&&S.phase<p[5]&&archiveVersions().includes(S.phase)
      ?await archived(t,p[0],S.phase):current;
    if (n!==jobNum || !target.isConnected)return;
    if(current.team!==t.id||current.gold!==p[0]||current.at!==p[8]||Math.abs(current.mean-p[1])>.002) {
      target.innerHTML='<div class="empty">该档刚刚更新，正在同步新结果。<button data-act="refresh" class="textbtn">立即同步</button></div>';
      setTimeout(()=>sync(true),1800);
      return;
    }
    putDetail(id,current);
    const alt=S.alt&&(!S.altAt||S.altAt===base.at)?optionDoc(base,S.alt):null;
    if(S.alt&&!alt){
      clearPlan();storeHash();msg('这个备选已更新，已切回主案。');
    }
    const d=alt||base;
    activeDoc=d;activePrimary=base;
    activeBand(base,d,p);
    if(base.allocations)positionChoice($('#currentPlan'));
    if(table)return;
    target.innerHTML=detailNav(base,d,current)+(S.tab==='gear'?cards(d):S.tab==='combat'?combat(d):scriptTab(d))+
      `<div class="sourceLine">${safe(stageName(d.phase))} · ${stamp(d.at)} 更新 <span>120 秒 DPS ${fmt(d.mean)} ± ${fmt(d.half)} <button data-act="rules" aria-label="了解置信区间">${icon('info',13)}</button></span></div>`;
    if(d.variant)return;
    prepareDifference(current,d);
    prepareBudget(d);
    prepareQuest(d);
    prepareHands(d);
    if(S.fromPhase!==null&&S.tab==='gear'){
      const fold=target.querySelector('.historyDiff');
      if(fold&&+fold.querySelector('summary').dataset.comparePhase===S.fromPhase)fold.open=true;
    }
  } catch {
    if(n===jobNum)strip.innerHTML='';
    if(n===jobNum&&!table)target.innerHTML='<div class="empty">未能读取该档详情 <button class="textbtn" data-act="retry">重试</button></div>';
  }
}

function weaveLegend(d){
  if(!d.rotation.wave)return '';
  if(d.rotation.weaveSlots?.length){
    const names=d.rotation.weaveSlots.map(i=>nameOf(d.members[i].name)).join('、');
    return ' · 行秋或夜兰爆发期间，'+safe(names)+'出手后若仍在场则穿插普攻';
  }
  return fieldEdition?' · 辅助出手后若仍在场则补一次普攻':' · 协同爆发期间辅助穿插普攻';
}
function costedBuilds(doc,expected) {
  const gold=doc.gold;
  if(gold!==expected||doc.rev!==index.rev)throw Error('配装索引已更新');
  const options=[];
  const entered=index.teams.map(t=>({t,p:point(t,gold,'exact')})).filter(r=>r.p);
  if(Object.keys(doc.teams).length!==entered.length)throw Error('配装队伍数不一致');
  for(const {t,p} of entered){
    const row=doc.teams[t.id];
    if(!row?.length||row[0][0]!==p[1]||row[0][2]!==p[6])throw Error('主案已更新');
    row.forEach(([mean,half,n,own,personalPick,members],variant)=>{
      const party=members.map(([cons,weapon,refine,set,level],i)=>
        ({name:t.names[i],cons,weapon,refine,set,level}));
      if(party.length!==4||!party.every(m=>catalog.characters[m.name]&&catalog.weapons[m.weapon]&&catalog.sets[m.set])
          ||party.reduce((a,m)=>a+memberCost(m),0)!==gold)throw Error('投入校验失败');
      options.push({t,gold,at:p[8],mean,half,n,own,personalPick,party,variant,primary:p[1]});
    });
  }
  if(options.length!==index.meta.configurations[gold])throw Error('配装数量不一致');
  return options;
}
function spendingFits(party,rule){
  const base=m=>characterCost(m)<=1;
  const start=m=>base(m)&&!weaponCost(m);
  switch(rule){
    case 'minimum':return party.every(base);
    case 'entry':return start(party[0]);
    case 'one':return base(party[0])&&weaponCost(party[0])===1;
    case 'carry':return party.slice(1).every(start);
    default:return true;
  }
}
function fitsRoster(party,conditions){
  return conditions.every(c=>{
    const m=party.find(p=>p.name===c.unit);
    if(c.mode==='exclude')return !m;
    if(!m)return c.mode==='optional';
    return m.cons<=c.cons&&weaponCost(m)<=c.weapon;
  });
}
function chooseBuilds(all,unit,cons,scope,rule='',sort='',conditions=[],unique=false){
  const filtered=[];
  for(const item of all){
    const {t,party}=item;
    const selected=unit?party.find(m=>m.name===unit):party[0];
    if(!selected||selected.cons>cons||!spendingFits(party,rule)||!fitsRoster(party,conditions))continue;
    if((scope==='unit'&&weaponCost(selected)>0)||(scope==='party'&&party.some(weaponCost))||
       (scope==='four'&&party.some(m=>catalog.weapons[m.weapon].rarity!==4)))continue;
    filtered.push({...item,selected});
  }
  // Browsing a filtered result in another order never changes the locked team pick.
  const metric=sort==='own'?'own':sort==='team'?'mean':'primary';
  filtered.sort((a,b)=>b[metric]-a[metric]||b.primary-a.primary||
    a.t.id.localeCompare(b.t.id)||a.variant-b.variant);
  if(!unique)return filtered;
  const seen=new Set();
  return filtered.filter(r=>{
    if(seen.has(r.t.id))return false;
    seen.add(r.t.id);
    return true;
  });
}
function buildCSV(rows){
  const fields=['角色','命座','武器','精炼','圣遗物','等级','实投'];
  return [['队伍','金数','方案','队伍 DPS','95% 半宽',leadRole+' 个人 DPS','复测数',
    ...[1,2,3,4].flatMap(j=>fields.map(s=>j+'号位'+s)),'链接'],
    ...rows.map(r=>[r.t.title,r.gold,planTitle(r),r.mean,r.half,r.own,r.n,
      ...r.party.flatMap(m=>[nameOf(m.name),m.cons,weaponName(m),m.refine,catalog.sets[m.set],m.level,memberCost(m)]),
      home()+'#view=board&team='+r.t.id+'&g='+r.gold+(r.variant?'&alt='+r.variant+'&at='+r.at:'')])];
}
async function showBuilds(){
  const gold=S.gold;
  dialog('同金配装 · 实投 '+gold+' 金','<div id="buildPanel" class="buildPanel"><div class="loading">正在核对同金方案…</div></div>',true);
  const host=$('#buildPanel');
  try {
    const doc=await getJSON('builds-'+gold,index.rev);
    if(!host.isConnected||!$('#modal').open)return;
    const all=costedBuilds(doc,gold).filter(o=>inRanking(o.t));
    const units=[...new Set(all.flatMap(o=>o.t.names))].sort((a,b)=>nameOf(a).localeCompare(nameOf(b),'zh'));
    const pick=(id,label,options)=>`<label class="mode"><select id="${id}" aria-label="${label}">${options.map(([v,k])=>`<option value="${safe(v)}">${safe(k)}</option>`).join('')}</select>${icon('down',14)}</label>`;
    const unitsList=units.map(k=>[k,nameOf(k)]);
    const consList=[['6','不限命座'],...Array.from({length:6},(_,i)=>[String(i),'至多 '+i+' 命'])];
    host.innerHTML=`<div class="fieldFilters">
      ${pick('costUnit','筛选队员',[['','各队的'+leadRole],...unitsList])}
      ${pick('costCons','该角色命座上限',consList)}
      ${pick('costArms','武器限制',[['','不限武器'],['unit','该角色不用限定武器'],['party','全队不用限定武器'],['four','全队只用四星武器']])}
      ${pick('costRule','金数分配',[['','不限金数分配'],['minimum','全队起步命座'],['entry','站场者仅起步投入'],['one','站场起步命座＋1 金武器'],['carry','队友仅起步投入']])}
      ${pick('costSort','配置排序',[['','按各队主案分组'],['team','按队伍 DPS'],['own','按站场个人 DPS']])}
      <button class="btn" id="buildCSV">${icon('download',15)} 导出所选</button></div>
      <div class="costExtras">
        <button class="textbtn" id="costAdd" aria-expanded="false" aria-controls="costEditor">＋ 多人条件</button>
        <label><input id="costUnique" type="checkbox"> 每队只看排序第一套</label>
      </div>
      <div id="costEditor" hidden>
        <div class="fieldFilters">
          ${pick('extraUnit','添加队员条件',unitsList)}
          ${pick('extraMode','在队要求',[['require','必须在队'],['exclude','排除'],['optional','仅在队时限制']])}
          ${pick('extraCons','队员命座上限',consList)}
          ${pick('extraArms','限定武器上限',[['5','不限武器'],['0','不用限定武器'],...[1,2,3,4].map(v=>[v,'限定武器至多精 '+v])])}
          <button class="btn" id="costApply">添加条件</button>
        </div>
        <small>只在本次筛选生效。再次添加同一角色会更新条件。</small>
      </div>
      <div id="costTags"></div>
      <p class="note">沿用排行筛选，只看恰好 ${gold} 金。起步命座含免费命座，起步投入还要求不用限定武器。备选复测场数可能更少，按 DPS 排序时请留意误差。</p>
      <div class="split buildCount"><b id="buildCount"></b><div id="buildPage"></div></div>
      <div id="buildTable"></div>`;
    const conditions=new Map();
    let rows=[],start=0;
    const size=30;
    function draw(){
      const end=Math.min(start+size,rows.length);
      $('#buildCSV').disabled=!rows.length;
      $('#buildCount').textContent=new Set(rows.map(r=>r.t.id)).size+' 队 · '+rows.length+' 套配置';
      $('#buildPage').innerHTML=rows.length<=size?'':`<button class="textbtn" data-prev ${start?'':'disabled'}>上一页</button>
        <span>${start+1}–${end}</span><button class="textbtn" data-next ${end<rows.length?'':'disabled'}>下一页</button>`;
      $('#buildTable').innerHTML=rows.length?`<div class="scroll"><table><thead><tr>
        <th>队伍与方案</th><th>队伍 DPS</th><th>所选队员</th><th>武器与套装</th><th>${leadRole}个人 DPS</th></tr></thead>
        <tbody>${rows.slice(start,end).map(r=>{
          const m=r.selected;
          return `<tr><td><button class="buildJump" data-lead="${r.t.id}" data-cost="${gold}" data-plan="${r.variant}" data-at="${r.at}" data-build="1">
            <b>${safe(planTitle(r))} ${icon('right',13)}</b><small>${r.t.names.map(k=>safe(nameOf(k))).join(' / ')}</small></button></td>
            <td><b>${fmt(r.mean)}</b><small>± ${fmt(r.half)} · ${r.n} 场</small></td>
            <td>${safe(nameOf(m.name))} ${m.cons} 命<small>Lv.${m.level} · ${memberCost(m)} 金</small></td>
            <td>${safe(weaponName(m))} 精${m.refine}<small>${safe(catalog.sets[m.set])}</small></td>
            <td>${fmt(r.own)}</td></tr>`;
        }).join('')}</tbody></table></div>`:'<div class="empty">没有符合条件的已复测配置，可放宽限制或更换实投。</div>';
    }
    function filter(){
      rows=chooseBuilds(all,$('#costUnit').value,+$('#costCons').value,$('#costArms').value,
        $('#costRule').value,$('#costSort').value,[...conditions.values()],$('#costUnique').checked);
      start=0;draw();
    }
    function update(){
      $('#costTags').innerHTML=[...conditions.values()].map(c=>
        `<button data-remove-unit="${safe(c.unit)}" aria-label="移除${safe(c.caption)}">${safe(c.caption)} ${icon('x',13)}</button>`).join('');
      $('#costApply').textContent=conditions.has($('#extraUnit').value)?'更新条件':'添加条件';
      filter();
    }
    $('#costAdd').onclick=()=>{
      const box=$('#costEditor');
      box.hidden=!box.hidden;
      $('#costAdd').setAttribute('aria-expanded',String(!box.hidden));
      $('#costAdd').textContent=box.hidden?'＋ 多人条件':'收起多人条件';
      if(!box.hidden)$('#extraUnit').focus();
    };
    $('#costApply').disabled=!units.length;
    $('#costApply').onclick=()=>{
      const unit=$('#extraUnit').value,mode=$('#extraMode').value;
      const cons=+$('#extraCons').value,weapon=+$('#extraArms').value;
      const tags=[nameOf(unit),$('#extraMode').selectedOptions[0].textContent];
      if(mode!=='exclude'&&cons<6)tags.push('至多 '+cons+' 命');
      if(mode!=='exclude'&&weapon<5)tags.push($('#extraArms').selectedOptions[0].textContent);
      conditions.set(unit,{unit,mode,cons,weapon,caption:tags.join(' · ')});
      update();
    };
    $('#costTags').onclick=e=>{
      const btn=e.target.closest('[data-remove-unit]');
      if(btn){conditions.delete(btn.dataset.removeUnit);update()}
    };
    host.onchange=e=>{
      if(!e.target.closest('#costEditor'))return filter();
      if(e.target.id==='extraUnit'){
        const c=conditions.get(e.target.value);
        $('#extraMode').value=c?.mode??'require';
        $('#extraCons').value=c?.cons??6;
        $('#extraArms').value=c?.weapon??5;
        $('#costApply').textContent=c?'更新条件':'添加条件';
      }
      $('#extraCons').disabled=$('#extraArms').disabled=$('#extraMode').value==='exclude';
    };
    $('#buildPage').onclick=e=>{
      if(e.target.hasAttribute('data-prev')&&start)start-=size;
      else if(e.target.hasAttribute('data-next')&&start+size<rows.length)start+=size;
      else return;
      draw();
    };
    $('#buildCSV').onclick=()=>downloadRows('kirara-'+edition+'-builds-'+gold+'.csv',buildCSV(rows));
    filter();
  } catch(e) {
    host.textContent='无法读取这档配装，请刷新数据后重试。';
    console.warn('Kirara: build directory',e);
  }
}
function fieldFilters(){
  if(!fieldEdition)return '';
  const option=(id,label,picked)=>`<option value="${id}" ${picked===id?'selected':''}>${safe(label)}</option>`;
  return `<div class="fieldFilters">
    <label class="mode"><select id="rankDriver" aria-label="筛选站场角色">
    <option value="">全部站场角色</option>${index.meta.drivers.map(k=>option(k,displayLead(k)+'站场',S.rankDriver)).join('')}</select>${icon('down',14)}</label>
    <label class="mode"><select id="rankRite" aria-label="筛选小合仪组队条件">
    <option value="">全部阵容</option>${option('yes','满足小合仪',S.rankRite)}${option('no','未满足小合仪',S.rankRite)}</select>${icon('down',14)}</label>
    ${index.meta.milestones?`<label class="mode"><select id="rankExtent" aria-label="筛选复测档位">
    <option value="">全部复测队伍</option>${option('full','只看逐金队',S.rankExtent)}${option('milestones','只看重点档队',S.rankExtent)}</select>${icon('down',14)}</label>`:''}
    ${index.meta.configurations?`<button class="btn" data-act="builds">${icon('layers',15)} 同金配装</button>`:''}
    ${index.meta.revisions?`<button class="btn" data-act="versions">${icon('compare',15)} 4 金改版对照</button>`:''}
    <span class="small">搜索框匹配全队成员，可用空格指定多名队友。</span></div>`;
}
function inRanking(t){
  return matches(t,S.rankQuery)&&(!fieldEdition||((!S.rankDriver||t.names[0]===S.rankDriver)&&
    (!S.rankRite||!!t.rite===(S.rankRite==='yes'))&&(!S.rankExtent||!!t.milestones===(S.rankExtent==='milestones'))));
}
function revisionStatus(r,personal=false){
  if(r.unavailable)return '旧版未能执行';
  if(personal?r.ownIdentical:r.identical)return '逐场相同';
  const d=personal?r.own:r.delta;
  return d.delta>d.half?'提高':-d.delta>d.half?'降低':'区间含零';
}
function moduleEffects(d,r){
  const rows=d.ablation;
  if(!rows?.length||index.meta.ablation?.n!==r.n||rows.some(x=>x.team!==r.team||x.gold!==4||
      x.seed!==r.seed||x.n!==r.n||x.id!==r.id||x.mean!==r.mean||x.personal!==r.personal))return '';
  function output(e){
    return e?`<b>${signed(e.delta)}</b><small>± ${fmt(e.half)}</small>`:'—';
  }
  return `<div class="moduleEffects">
    <h4>哪项调整影响了这支队</h4>
    <div class="moduleLine"><span>单独回退</span><span>团队差值</span><span>${safe(displayLead(d.members[0].name))}个人差值</span></div>
    ${rows.map(x=>`<div class="moduleLine"><span>${safe(x.label)}
      <small>${x.unavailable?'原动作未能执行':revisionStatus(x)}${!x.unavailable&&!x.qualified?' · 回退后站场未达标':''}</small></span>
      <span>${output(x.delta)}</span><span>${output(x.own)}</span></div>`).join('')}
    <p>每次只回退一项。正数表示这项改动使新版 DPS 更高。角色技能与启玄组队规则分开测试，差值不能直接相加。</p></div>`;
}
function versionSummary(d){
  if(d.gold!==4||d.variant||!index.meta?.revisions)return '';
  const r=teams[d.team]?.revision;
  if(!r||r.team!==d.team||r.gold!==4||r.seed!==d.scenes?.[0]?.seed||r.n!==index.meta.revisions.n||r.n>d.n)return '';
  const single=moduleEffects(d,r);
  if(r.unavailable)return '<p class="note">旧版未能执行这套操作，暂缺整体改版对照。</p>'+
    (single?`<details class="versionSummary"><summary>启玄单项调整 · 4 金主案${icon('down',14)}</summary>${single}</details>`:'');
  return `<details class="versionSummary"><summary>启玄调整前后 · 4 金主案
    <b>${compactDelta(r.delta.delta,r.old)}</b>${icon('down',14)}</summary>
    <div>团队 DPS　${fmt(r.old)} → ${fmt(r.mean)}　<b>${signed(r.delta.delta)} ± ${fmt(r.delta.half)}</b></div>
    <div>${safe(displayLead(d.members[0].name))}个人　${fmt(r.earlier)} → ${fmt(r.personal)}　<b>${signed(r.own.delta)} ± ${fmt(r.own.half)}</b></div>
    <p>固定本队装备和操作脚本，比较 7.3.50 与 7.3.52 启玄机制。沿用主案前 ${r.n} 场种子，差值为新版减旧版，± 为配对 95% 半宽。${r.qualified?'':'旧版未满足站场条件。'}实际出手可能变化。</p>${single}</details>`;
}
function revisionTeams(sort='gain',personal=false){
  const rows=index.teams.filter(t=>t.revision&&inRanking(t));
  function score(r){
    if(sort==='new')return personal?r.personal:r.mean;
    if(r.unavailable)return -Infinity;
    if(sort==='old')return personal?r.earlier:r.old;
    const change=personal?r.ownChange:r.change;
    return change==null?-Infinity:sort==='loss'?-change:change;
  }
  return rows.sort((a,b)=>score(b.revision)-score(a.revision)||a.id.localeCompare(b.id));
}
function revisionCSV(rows){
  return [['阵容',leadRole,'小合仪条件','旧版团队DPS','新版团队DPS','变化%','差值','差值95%半宽','团队判定','旧版个人DPS','新版个人DPS','个人变化%','个人差值','个人差95%半宽','个人判定','旧版站场达标','计划场数','起始种子','新版4金主案'],
    ...rows.map(t=>{
      const r=t.revision;
      return [t.names.map(nameOf).join(' / '),nameOf(t.names[0]),t.rite?'是':'否',r.old??'',r.mean,r.change??'',
        r.delta?.delta??'',r.delta?.half??'',revisionStatus(r),r.earlier??'',r.personal,r.ownChange??'',r.own?.delta??'',r.own?.half??'',
        revisionStatus(r,true),r.unavailable?'':r.qualified?'是':'否',r.n,r.seed,home()+'#view=board&team='+t.id+'&g=4'];
    })];
}
function openVersions(){
  if(!fieldEdition||!index.meta.revisions)return;
  dialog('4 金主案 · 启玄调整前后',`<div class="versionPanel">
    <p class="note">沿用新版 4 金主案前 ${index.meta.revisions.n} 场的种子、配装和脚本，复跑旧版启玄。实际出手可能不同。</p>
    <div class="split"><label class="mode"><select id="versionMetric" aria-label="对照指标">
    <option value="team">团队 DPS</option><option value="own">站场者个人 DPS</option></select>${icon('down',14)}</label>
    <label class="mode"><select id="versionSort" aria-label="改版对照排序">
    <option value="gain">涨幅最大</option><option value="loss">跌幅最大</option>
    <option value="new">新版最高</option><option value="old">旧版最高</option></select>${icon('down',14)}</label></div>
    <div class="small" id="versionCount" aria-live="polite"></div><div id="versionList"></div>
    <p class="note">变化为新版减旧版，± 为配对差的约 95% 半宽。旧版未重新优化。点击队伍查看主案。</p>
    <div class="dialogfoot"><button class="btn" id="versionCSV">${icon('download',15)} 改版对照 CSV</button></div>
    </div>`,true);
  function show(){
    const personal=$('#versionMetric').value==='own';
    const rows=revisionTeams($('#versionSort').value,personal);
    const count=label=>rows.reduce((n,t)=>n+Number(revisionStatus(t.revision,personal)===label),0);
    $('#versionCount').textContent=[rows.length+' 队',...['提高','降低','逐场相同','区间含零','旧版未能执行']
      .filter(s=>count(s)>0).map(s=>count(s)+' '+s)].join(' · ');
    const box=$('#versionList');
    box.innerHTML=rows.length?`<div class="verRow verHead"><span>队伍</span><span>7.3.50</span><span>7.3.52</span><span>${personal?'个人':'团队'}变化</span></div>`+
      rows.map(t=>{
        const r=t.revision;
        const [old,now,d]=personal?[r.earlier,r.personal,r.own]:[r.old,r.mean,r.delta];
        return `<button class="verRow" data-lead="${t.id}" data-cost="4" data-build="1" data-plan="0">
          <span>${t.names.map(k=>'<span>'+safe(nameOf(k))+'</span>').join(' / ')}<small>${revisionStatus(r,personal)}${!r.unavailable&&!r.qualified?' · 旧版站场未达标':''}</small></span>
          <span>${r.unavailable?'—':fmt(old)}</span><span>${fmt(now)}</span>
          <span><b>${r.unavailable?'—':compactDelta(d.delta,old)}</b><small>${r.unavailable?'':signed(d.delta)+' ± '+fmt(d.half)}</small></span></button>`;
      }).join(''):'<p class="empty">当前筛选没有对应的 4 金阵容。</p>';
    box.scrollTop=0;
    $('#versionCSV').disabled=!rows.length;
    $('#versionCSV').onclick=()=>downloadRows('kirara-'+edition+'-revisions.csv',revisionCSV(rows));
  }
  $('#versionSort').onchange=show;
  $('#versionMetric').onchange=show;
  show();
}
function ranking() {
  return `<article class="panel pagePanel"><div class="split pagetop"><div class="teamTitle"><h2>逐金排行</h2>${priceControl(firstGold(),lastGold())}</div>${controls()}</div>
    <div class="split rankTools">${findBar(S.rankQuery,'rankQuery')}<div class="actions"><button class="btn" data-act="rankExport">${icon('download',15)}全部 CSV</button><button data-act="compareRank" class="btn primary" id="compareRank">${icon('compare',16)}对比所选</button></div></div>
    ${fieldFilters()}<div id="fourUpdates" hidden></div><div class="small" id="rankNote"></div><div id="rankRows"></div></article>`;
}
function rankMetric(){
  return fieldEdition&&(S.view==='changes'?S.leadBy===13||S.leadBy==='focus':S.view==='rank'&&S.rankBy==='personal')?13:S.metric;
}
function rankRows() {
  if(typeof fourStudy!=='undefined')fourStudy.syncFeed();
  const box=$('#rankRows');
  if(!box)return;
  const metric=rankMetric(),personal=metric===13;
  const link=p=>personal?' data-g="'+p[0]+'" data-actual="1"':'';
  const sorted=index.teams.filter(t=>inRanking(t)&&point(t)).map(t=>{
    const p=point(t,S.gold,S.mode,metric),prev=point(t,S.gold-1,S.mode,metric);
    return {t,p,v:p[S.metric],change:prev?p[metric]/prev[metric]-1:null};
  });
  const peak=Math.max(1,...sorted.map(row=>row.v));
  sorted.sort((a,b)=>S.rankBy==='delta'?(b.change??-Infinity)-(a.change??-Infinity):S.rankBy==='personal'?b.p[13]-a.p[13]:b.v-a.v);
  $('#compareRank').textContent=S.picks.length>0?`对比所选 (${S.picks.length})`:'对比所选';
  $('#rankNote').textContent=`逐金主榜 ${S.gold} 金有 ${sorted.length} 支符合条件的队伍。选 2–4 支可叠加曲线。${liyueEdition?'首位角色站场最久，伤害最高者可能是队友。':''}${personal?'当前按'+leadRole+'个人 DPS 选档、排序并计算涨幅，点击队伍可查看对应实投。':''}`;
  box.innerHTML=sorted.length?`<div class="scroll"><table class="rankTable"><thead><tr><th>对比</th><th>排名</th><th>队伍</th><th>实投</th>
    <th class="valuecol"><button data-sort="score">${metrics[S.metric]} ${S.rankBy==='score'?'↓':''}</button></th>
    ${fieldEdition?`<th><button data-sort="personal">个人 DPS ${S.rankBy==='personal'?'↓':''}</button></th>`:''}
    <th><button data-sort="delta">较上一金 ${S.rankBy==='delta'?'↓':''}</button></th><th>复测场次</th><th>查看</th></tr></thead>
    <tbody>${sorted.map(({t,p,v},i)=>`<tr>
      <td><input class="check" type="checkbox" aria-label="对比${safe(t.title)}" data-rank-pick="${t.id}" ${S.picks.includes(t.id)?'checked':''}></td>
      <td><b class="rankNo ${i<3?'high':''}">${pad(i+1)}</b></td>
      <td><button class="rankTeam" data-team="${t.id}"${link(p)}>${faceRow(t,34)}<span><b><span class="mobileNo">${pad(i+1)} </span>${safe(t.title)}</b><small>${t.milestones?'重点档 · ':''}${t.names.map(nameOf).join(' · ')}</small></span></button></td>
      <td>${p[0]} 金</td><td class="valuecol"><div class="rankValue"><span class="track"><i style="width:${pct(v/peak)}"></i></span><b>${fmt(v)}</b></div></td>
      ${fieldEdition?`<td><b>${fmt(p[13])}</b></td>`:''}
      <td>${changeText(t,p,S.gold,metric)}</td><td>${p[6]} 场</td>
      <td><button class="iconbtn" title="查看配装" aria-label="查看${safe(t.title)}配装" data-team="${t.id}"${link(p)}>${icon('right',15)}</button></td></tr>`).join('')}</tbody></table></div>`:
    '<div class="empty">当前没有可比较的队伍，请更换金数或搜索词。<button class="textbtn" data-act="rankReset">重置为 12 金</button></div>';
}
function exportCSV(all=false) {
  const lines=[['队伍','成员','类型','预算','实投','口径','时长','120 秒 DPS','前次公布 DPS','与前次同种子差值','95% 半宽','独立复测数','检查项','检查比例','阶段','更新时间（北京时间）']];
  if(fieldEdition)lines[0].push(leadRole+' 个人 DPS','站场秒数','个人 95% 半宽','伤害第一场次占比','站场第一场次占比','链接');
  for(const t of all?index.teams:allSelected()){
    for(let g=t.min;g<=maxGold(t);g++) {
      const metric=all?rankMetric():S.metric;
      const p=point(t,g,S.mode,metric);
      if(!p)continue;
      lines.push([t.title,t.names.map(nameOf).join('/'),t.family,g,p[0],S.mode==='cap'?(metric===13?'预算内个人最高':'预算内最高'):'恰好花完','120 s',...p.slice(1,5).map(x=>x??''),p[6],labels[t.goal]||'',p[7]??'',stageName(p[5]),stamp(p[8])]);
      if(fieldEdition)lines.at(-1).push(...p.slice(13,18),home()+'#view=board&team='+t.id+'&g='+p[0]);
    }
  }
  downloadRows('kirara-'+(all?'all':S.team)+'-'+S.mode+'.csv',lines);
}
function downloadRows(filename,lines){
  const csv=lines.map(row=>row.map(v=>`"${String(v).replaceAll('"','""')}"`).join(',')).join('\r\n');
  saveFile(filename,'\uFEFF'+csv,'text/csv');
}
// Matched inputs are summaries of a separate, fixed-build experiment.
// Each gold counts once, even when the same build also wins other budgets.
let labRequest=0, experiment=null;
function inputSummary(rows){
  if(!rows.length)return null;
  const rates=rows.map(x=>x.ratio).sort((a,b)=>a-b);
  const n=rates.length, mid=Math.floor(n/2);
  const up=rows.filter(x=>x.change>x.error).length;
  const down=rows.filter(x=>x.change<-x.error).length;
  return {n,up,down,flat:n-up-down,median:(rates[mid]+rates[n-1-mid])/2};
}
function evaluateInputs(doc,filters){
  const {a,b,team,enabled}=filters;
  const results=[];
  for(const [key,g,cons,ids,values,pairs,shadow] of doc.rows){
    if(team!=='all'&&key!==team||enabled&&shadow!==true)continue;
    const i=ids.indexOf(a)+1,j=ids.indexOf(b)+1;
    if(i<1||j<1||i===j)continue;
    const [change,error]=inputDifference({pairs},i,j);
    if(!(values[i]>0)||!Number.isFinite(change)||!(error>=0)||
       Math.abs(change-(values[j]-values[i]))>.00101)throw new Error('实验数值不符');
    results.push({key,g,i,j,cons,change,error,ratio:change/values[i],before:values[i],after:values[j]});
  }
  return results;
}
function availableCases(doc,q){
  const ids=new Set();
  for(const [key,,,found,,,enabled] of doc.rows){
    if(q.team!=='all'&&key!==q.team||q.enabled&&!enabled)continue;
    found.forEach(id=>ids.add(id));
  }
  return doc.labels.map((name,i)=>[i,name]).filter(([id])=>ids.has(id));
}
function pickExperiment(label,type,choices,value){
  return `<label><small>${label}</small><span class="mode">
    <select aria-label="${label}" data-experiment="${type}">
      ${choices.map(([k,t])=>`<option value="${safe(k)}" ${k===value?'selected':''}>${safe(t)}</option>`).join('')}
    </select>${icon('down',13)}</span></label>`;
}
function labTotals(rows){
  const stats=inputSummary(rows);
  if(!stats)return '<p class="empty">当前筛选没有同时测过这两种手法的金档。</p>';
  const {n,median,up,flat,down}=stats;
  const counts=[['up','上升',up],['flat','波动内',flat],['down','下降',down]];
  return `<div class="expSummary"><div class="split">
      <b class="${median>0?'gain':median<0?'loss':''}">${compactDelta(median,1)}</b>
      <span>${n} 档 · 相对变化中位数</span></div>
    <div class="expRatio" aria-hidden="true">${counts.map(([kind,,v])=>`<i class="${kind}" style="width:${100*v/n}%"></i>`).join('')}</div>
    <div class="split">${counts.map(([kind,label,v])=>`<span><i class="${kind}"></i>${label} <b>${v}</b></span>`).join('')}</div>
  </div>`;
}
function experimentList(rows,head){
  return `<div class="expRows">${head?`<div class="split"><small>按金数排列 · 点击查看实测</small><small>差值 ± 95% 半宽</small></div>`:''}
    ${rows.map(x=>{
      const cls=x.change>x.error?'gain':x.change<-x.error?'loss':'';
      return `<button data-study-point="${x.key}-${x.g}">
        <span><b>${x.g} 金</b> <small>${x.cons} 命</small></span>
        <span><strong class="${cls}">${compactDelta(x.change,x.before)}</strong>
          <small>${signed(x.change)} ± ${fmt(x.error)}</small></span>${icon('right',14)}</button>`;
    }).join('')}</div>`;
}
function renderExperiment(focus){
  const {doc,q}=experiment;
  const stages=studyIndex.stages.filter(s=>s.labs.length);
  const drivers=stages.find(s=>s.phase===doc.phase).labs.map(v=>[v.driver,nameOf(v.driver)]);
  const teamsHere=Array.from(new Set(doc.rows.map(r=>r[0])));
  const cases=availableCases(doc,q);
  if(!cases.some(([id])=>id===q.a))q.a=cases[0]?.[0];
  if(q.a===q.b||!cases.some(([id])=>id===q.b))q.b=cases.find(([id])=>id!==q.a)?.[0];
  const rows=evaluateInputs(doc,q);
  experiment.rows=rows;
  const groups=teamsHere.map(key=>{
    const subset=rows.filter(x=>x.key===key);
    const info=inputSummary(subset);
    if(!info)return '';
    if(q.team===key)return experimentList(subset,true);
    return `<details class="expTeam"><summary>
      <span><b>${safe(teams[key].title)}</b><small>${info.n} 档 · 上升 ${info.up} · 下降 ${info.down}</small></span>
      <strong class="${info.median>0?'gain':info.median<0?'loss':''}">${compactDelta(info.median,1)}</strong>
       ${icon('down',14)}</summary>${experimentList(subset,true)}</details>`;
  }).join('');
  const lineup=[['all','全部队伍'],...teamsHere.map(k=>[k,teams[k].title])];
  const choose=pickExperiment;
  const info=doc.driver==='hutao'?' 前三发后的动作随队伍选择普重或下落。':doc.driver==='yanfei'?' AZ 是一普接重击，补 E 取决于实际冷却。':'';
  const target=$('#experiment');
  if(!target)return;
  target.innerHTML=`
    <div class="expPick">${choose('站场角色','driver',drivers,doc.driver)}${choose('队伍','team',lineup,q.team)}</div>
    <div class="expExtra">
      ${stages.length>1?choose('配装来自','phase',stages.map(s=>[s.phase,phaseTitle[s.phase]]),doc.phase):'<span>'+phaseTitle[0]+'配装</span>'}
      ${doc.driver==='hutao'?`<label class="expCheck"><input type="checkbox" data-experiment="enabled" ${q.enabled?'checked':''}>只看一命叠影生效</label>`:''}
    </div>
    <div class="expPair${[q.a,q.b].some(i=>(doc.labels[i]?.replace(/[^\x00-\x7f]/g,'xx').length||0)>14)?' longLabel':''}">${choose('原手法','a',cases,q.a)}
      <button class="square" data-act="flipInputs" aria-label="交换手法">${icon('compare',16)}</button>
      ${choose('对照手法','b',cases,q.b)}
    </div>
    ${labTotals(rows)}
    <p>每档固定四人配装和辅助动作，用同一组 ${doc.n} 个种子比较两种输入。${info} 每档等权，按配对差约 95% 区间判断升降。只统计两种输入都测过的档位。</p>
    ${groups}`;
  if(focus)target.querySelector(`[data-experiment="${focus}"]`)?.focus({preventScroll:true});
}
async function showExperiment(driver='yanfei',phase=null,keep=null){
  const token=++labRequest;
  dialog('跨金档手法对照','<div id="experiment"><div class="loading">正在读取手法对照…</div></div>',true);
  const mount=$('#experiment');
  try{
    const info=await loadStudies();
    const stages=info.stages.filter(s=>s.labs.length);
    const target=stages.find(s=>s.phase===phase)||stages.at(-1);
    const file=target.labs.find(x=>x.driver===driver);
    const id='lab'+target.phase+'-'+driver, key=id+'-'+file.sha;
    const doc=memory.get(key)||await getJSON(id,file.sha.slice(0,16));
    if(token!==labRequest||!mount.isConnected)return;
    if(doc.driver!==driver||doc.phase!==target.phase||doc.seedSpace!==info.seedSpace||
       doc.engine!==info.engine||doc.begin!==info.begin||doc.rows.length!==file.points||doc.n!==128||
       doc.rows.some(([team,g])=>teams[team]?.names[0]!==driver||!Number.isInteger(g)))
       throw new Error('实验版本不符');
    const q={a:driver==='yanfei'?1:0,b:driver==='yanfei'?0:1,team:'all',enabled:driver==='hutao'};
    if(keep){
      q.team=keep.q.team;q.enabled=keep.q.enabled;
      for(const k of ['a','b'])q[k]=doc.labels.indexOf(keep.doc.labels[keep.q[k]]);
    }
    putDetail(key,doc);
    experiment={doc,q};
    renderExperiment();
  }catch{
    if(mount.isConnected)mount.innerHTML='<p>暂时无法读取手法对照。</p><button class="textbtn" data-act="experiments">重新读取</button>';
  }
}
function changeExperiment(el){
  const {doc,q}=experiment;
  const field=el.dataset.experiment;
  if(field==='phase'){showExperiment(doc.driver,+el.value,experiment);return}
  if(field==='driver'){showExperiment(el.value,doc.phase);return}
  if(field==='enabled')q.enabled=el.checked;
  else if(field==='team')q.team=el.value;
  else{
    const other=field==='a'?'b':'a';
    if(+el.value===q[other])q[other]=q[field];
    q[field]=+el.value;
  }
  renderExperiment(field);
}
async function jumpToInput(id){
  const x=experiment?.rows.find(r=>r.key+'-'+r.g===id);
  if(!x)return;
  $('#modal').close();
  nextTeam(x.key);S.mode='exact';S.gold=x.g;S.tab='combat';
  S.view='board';S.compare=[];S.phase=experiment.doc.phase===0?0:null;
  await rebuild(true);
  if(activeDoc?.team!==x.key||activeDoc.gold!==x.g||activeDoc.phase!==experiment.doc.phase||
     activeDoc.actions?.cases[x.i-1]?.mean!==x.before||activeDoc.actions?.cases[x.j-1]?.mean!==x.after){
    msg('请确认本档手法对照已发布');return;
  }
  switchReference(x.i);
  const target=$$('.labCase')[x.j-1];
  target.open=true;
  target.scrollIntoView({block:'center'});
}

const policyOrder=[
  ['guided_base','网络八选一','原手法'],
  ['top_base','网络首选','原手法'],
  ['uniform_base','随机八选一','原手法'],
  ['guided_uniform','网络八选一','随机八选一'],
  ['guided_top','网络八选一','网络首选']
];
function networkKeys(){
  if(enabled('network'))return Object.keys(teams);
  if(!enabled('nicole'))return [];
  const live=workload?.networks||[];
  return [...new Set(['oracle',...live,...Object.keys(policyData?.teams||{})])].filter(k=>
    teams[k]?.names?.[0]==='yanfei'&&teams[k].names.includes('nicole'));
}
function networkAvailable(key=''){
  const available=networkKeys();
  return key?available.includes(key):available.length>0;
}
function policyValid(doc,meta){
  if(doc?.version!=='rank-check-1'||doc.seedSpace!==meta.seedSpace||doc.n!==128||doc.width!==8||
     doc.size!==768||doc.screen!==3||!doc.teams||!doc.counts)return false;
  const entries=Object.entries(doc.teams);
  if(!entries.length||entries.some(([id,t])=>!teams[id]||!t.counts||t.held?.length!==t.counts.budgets))return false;
  for(const f of ['groups','samples','budgets','skipped']){
    if(entries.reduce((s,[,v])=>s+v.counts[f],0)!==doc.counts[f])return false;
  }
  return [doc,...Object.values(doc.teams)].every(t=>policyOrder.every(([k])=>{
    const p=t.pairs?.[k];
    return p?.n>0&&p.n===t.counts.groups&&[p.up,p.down,p.uncertain,p.aboveOne].every(v=>Number.isInteger(v)&&v>=0&&v<=p.n)&&
      p.up+p.down+p.uncertain===p.n&&Number.isFinite(p.median);
  }));
}
function policyBreakdown(doc,key){
  const scope=doc.teams[key]||doc, c=scope.counts;
  const labels=Object.keys(doc.teams).sort((a,b)=>teams[a].title.localeCompare(teams[b].title,'zh-Hans-CN'));
  const row=([k,a,b])=>{
    const r=scope.pairs[k], delta=r.median, first=r.up/r.n*100, last=r.down/r.n*100;
    return `<section class="policyLine">
      <div class="split"><span><b>${a}</b> 比 ${b}</span><b class="${delta>0?'gain':''}">${delta>0?'+':''}${(delta*100).toFixed(2)}%</b></div>
      <div class="policyBar" aria-hidden="true"><i style="width:${first}%"></i><i style="width:${last}%"></i></div>
      <small>提升 ${fmt(r.up)}　波动内 ${fmt(r.uncertain)}　下降 ${fmt(r.down)}</small>
    </section>`;
  };
  return `<select id="policyScope" aria-label="按队伍看网络对照">
    <option value="">${enabled('network')?'全部':'烟绯 × 尼可 · 已验证'} ${labels.length} 队</option>
    ${labels.map(k=>`<option value="${safe(k)}" ${k===key?'selected':''}>${safe(teams[k].title)}</option>`).join('')}</select>
    <div class="policyIntro">${scope.held&&teams[key]?.names&&catalog?`<small>${safe(teams[key].names.map(nameOf).join(' · '))}</small>`:''}<b>${fmt(c.budgets)} 个留出金档 · ${fmt(c.groups)} 组配装</b>
      <small>${scope.held?'本队留出 '+scope.held.join('、')+' 金':'每队从最低金起，每五档留出一档'} · 共实测 ${fmt(c.samples)} 场</small></div>
    <p class="note">百分比是各组 DPS 变化的中位数。下方按同种子差值的约 95% 区间统计组数。</p>
    ${policyOrder.map(row).join('')}
    <details class="how"><summary>四组手法如何选出</summary>
      <p>每支队伍各训练一个小型网络。留出档的分数未参与拟合，邻档之间仍会交换起手和动作。固定四人的装备与投入，原手法取自七代组合搜索。</p>
      <p>每组另生成 768 条动作。网络首选直接取预测第一条。网络八选一和随机八选一分别从同一批动作中挑八条，各跑 3 场后锁定一条。</p>
      <p>四组用同一批全新的 128 个种子逐场比较，脚本相同只计算一次。${c.skipped?'本次有 '+fmt(c.skipped)+' 组缺少入围方案，已跳过。':''}图中绿色为提升，灰色为波动内，棕色为下降。区间只描述单组抽样波动，未校正多重比较。对照数据不参与榜单选拔。</p>
    </details>`;
}
let policyData;
async function showPolicy(key=''){
  if(!networkAvailable(key))return;
  dialog('神经网络选手法','<div id="policyStudy" class="loading">正在读取对照…</div>');
  const mount=$('#policyStudy');
  try{
    const full=enabled('network');
    const doc=full?(policyData||await getJSON('network',1)):await getJSON('model-nicole',Date.now());
    if(!mount.isConnected)return;
    if(!policyValid(doc,index.meta)||key&&!doc.teams[key]||
        !full&&Object.keys(doc.teams).some(k=>teams[k].names[0]!=='yanfei'||!teams[k].names.includes('nicole')))throw new Error('网络对照数据不匹配');
    policyData=doc;
    mount.classList.remove('loading');
    mount.innerHTML=policyBreakdown(doc,key);
    mount.addEventListener('change',e=>{
      if(e.target.id!=='policyScope')return;
      mount.innerHTML=policyBreakdown(doc,e.target.value);
      $('#policyScope').focus({preventScroll:true});
      $('#dialogbody').scrollTop=0;
    });
  }catch{
    if(mount.isConnected)mount.innerHTML='<p>暂时无法读取网络对照。</p><button class="textbtn" data-act="network">重新读取</button>';
  }
}

function researchSummary(info){
  const stages=info.stages, recent=stages.at(-1);
  const done=stages.filter(s=>s.phase>0);
  const lab=stages.filter(s=>s.labs.length).at(-1);
  const total=info.studies.reduce((s,x)=>s+x.samples,0);
  return `<div class="archivedStats">
    ${done.length?`<div class="split"><h3>已完成的轮次</h3><small>与上一轮比较</small></div>
      <div class="roundRows">
        <div><span>阶段</span><span>提升</span><span>波动内</span><span>同案</span><span>下降</span></div>
        ${done.map(s=>`<div><span><button class="roundShortcut" data-view="changes" data-range="r${s.phase-1}${s.phase}" title="查看本轮的逐队提升">${phaseTitle[s.phase]}${icon('right',12)}</button></span>${['提升','波动内','同案复测','下降'].map(k=>`<b class="${k==='提升'?'gain':''}">${fmt(s.kinds[k]||0)}</b>`).join('')}</div>`).join('')}
      </div>
      <p class="note">${phaseTitle[recent.phase]}相对首轮有 ${recent.first.teams} 队、${fmt(recent.first.total)} 档提升。全部同档变化中位数为 ${compactDelta(recent.first.median,1)}。</p>`:''}
    <div class="researchEntry">
      <button data-act="experiments"><span><b>跨金档手法对照</b>
      <small>${phaseTitle[lab.phase]} · ${lab.labs.length} 位角色 · ${fmt(lab.pairs)} 组差值</small></span>${icon('right',15)}</button>
      <p class="note">每档用相同的 128 个种子对比不同手法。${total?'另有 '+fmt(total)+' 场跨轮配装与手法实验。':''}补做的实验不计入主榜场次。</p>
      ${networkAvailable()?`<button data-act="network"><span><b>${enabled('network')?'':'烟绯 × 尼可 · '}神经网络选手法</b><small>原手法、网络首选与两组八选一 · 每案 128 场</small></span>${icon('right',15)}</button>`:''}
    </div></div>`;
}
function fillResearch(){
  const panel=$('#runResearch');
  if(!panel)return;
  if(!enabled('research')){panel.hidden=true;return}
  loadStudies().then(doc=>{if(panel.isConnected)panel.innerHTML=researchSummary(doc)}).catch(()=>{
    if(panel.isConnected)panel.innerHTML='<button class="textbtn" data-act="experiments">跨金档手法对照</button>';
  });
}

// Formal scores are supplied only by index/live. The second feed can
// display planned teams before a first score exists, without ranking them.
let workload=null, workStamp=0, workBusy=false, workFilter='all';
let openWork=typeof location==='undefined'?null:new URLSearchParams(location.search).get('training');
let openRoster=typeof location==='undefined'?null:new URLSearchParams(location.search).get('role');
let openPanel=typeof location==='undefined'?null:new URLSearchParams(location.search).get('panel');
function useEntry(key){
  const url=new URL(location.href);
  if(!url.searchParams.has(key))return;
  url.searchParams.delete(key);
  history.replaceState(history.state,'',url);
}
// Equal-spending arms are diagnostic. Keep them separate from leaderboard scores.
function weaponTestLink(title='烟绯的法器怎么选'){
  return `<button class="learnLink catalystLink" data-act="weaponTest">
    <span>${icon('compare',16)}${safe(title)}</span><b>同金实测 ${icon('right',14)}</b></button>`;
}
const weaponUrl=(team,gold,pilot=false,anchor='',mode='fit')=>home()+'?catalyst='+encodeURIComponent(team)+'&budget='+gold+
  (pilot?'&sample=pilot':'')+(anchor?'&against='+encodeURIComponent(anchor):'')+(mode==='raw'?'&gear=raw':'');
const precisePct=value=>Number.isFinite(value)?(100*value).toFixed(2)+'%':'—';
const deltaPct=value=>sign(value)+precisePct(value);
function validArms(doc,source){
  const all=doc?.rows;
  if(doc?.phase!==source.phase||!Array.isArray(all)||all.length!==10||doc.verify!==source.verify||
     (doc.pairs&&!weaponMatrixValid(doc))||
     doc.width!==source.width||!teams[doc.team]?.names?.includes('nicole')||
     !source.teams[doc.team]?.golds.includes(doc.gold)||!all.some(x=>x.id===doc.ref)||
     !all.some(x=>x.id===doc.weapon)||new Set(all.map(x=>x.id)).size!==10)return false;
  return all.every(x=>x.rank>0&&x.rank<=5&&['fit','raw'].every(k=>x[k]?.dps>0&&
    x[k].half>=0&&x[k].vs?.length===3&&x[k].vs.every(Number.isFinite)&&x[k].vs[1]>=0));
}
function armBuild(row){
  const [set,mains,rolls]=row;
  return `<p><b>${safe(catalog.sets[set]||set)} 4 件</b> · ${mains.map(x=>safe(stats[x]||x)).join(' / ')}</p>
    <div class="armRolls">${Object.entries(rolls).map(([k,n])=>`<span>${safe(stats[k]||k)} ${n}</span>`).join('')}</div>`;
}

function weaponMatrixValid(doc){
  return ['raw','fit'].every(mode=>{
    const tri=doc.pairs?.[mode];
    return Array.isArray(tri)&&tri.length===doc.rows.length-1&&tri.every((row,i)=>
      Array.isArray(row)&&row.length===i+1&&row.every((cell,j)=>Array.isArray(cell)&&cell.length===2&&
       cell.every(Number.isFinite)&&cell[1]>=0&&
       Math.abs(doc.rows[i+1][mode].dps-doc.rows[j][mode].dps-cell[0])<.002));
  });
}
function armReference(doc,mode,key){
  const j=doc.rows.findIndex(r=>r.id===key);
  if(!doc.pairs||j<0||key===doc.ref)return doc;
  const base=doc.rows[j][mode].dps;
  const rows=doc.rows.map((row,i)=>{
    const cell=j===i?[0,0]:doc.pairs[mode][Math.max(i,j)-1][Math.min(i,j)];
    const delta=i<j?-cell[0]:cell[0];
    return {...row,[mode]:{...row[mode],vs:[delta,cell[1],delta/base]}};
  });
  return {...doc,ref:key,rows};
}
function saveWeaponSheet(name,lines){
  const cell=v=>{
    let s=String(v??'');
    if(typeof v==='string'&&/^\s*[=+@-]/.test(s))s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  };
  saveFile(name,'\uFEFF'+lines.map(row=>row.map(cell).join(',')).join('\r\n'),'text/csv');
}
function weaponRows(doc,key){
  const team=teams[doc.team],equipped=doc.rows.find(v=>v.id===doc.weapon);
  const output=[['队伍','金数','轮次','条件','队伍成员','烟绯原武器','比较基准','基准精炼','名次',
    '法器','精炼','队伍 DPS','均值半宽','配对差值','差值半宽','相对变化','烟绯 DPS','普攻 DPS',
    '重击含灼眼 DPS','重击蒸发率','暴击溢出','场均战技','场均爆发','套装','沙杯冠','副词条',
    '每把初筛套数','每把复测场数','验证起始种子','站场动作']];
  for(const mode of ['raw','fit']){
    const d=armReference(doc,mode,key);
    const base=d.rows.find(v=>v.id===d.ref);
    const sorted=d.rows.slice().sort((a,b)=>b[mode].dps-a[mode].dps);
    sorted.forEach((r,i)=>{
      const x=r[mode],[set,mains,rolls]=mode==='fit'?r.build:doc.source;
      output.push([team.title,d.gold,d.phase+1,mode==='raw'?'只换武器':'各自重配',
        team.names.map(nameOf).join('/'),equipped.weapon,base.weapon,base.rank,
        i+1,r.weapon,r.rank,x.dps,x.half,...x.vs,x.driver,x.a,x.z,x.rate,x.over,x.e,x.q,
        catalog.sets[set]||set,mains.map(m=>stats[m]||m).join('/'),
        Object.entries(rolls).map(([k,n])=>(stats[k]||k)+n).join(' '),
        mode==='fit'?d.width:'',d.verify,d.seed,d.rotation]);
    });
  }
  return output;
}
function pathRows(doc,id,g){
  const output=[['队伍','金数','轮次','法器','费用组','入选','入选精炼','锁定 DPS','主榜调用',
    '主榜场数','初测','筛选','终选','终选最高 DPS','联合起步','联合初测','联合复赛','联合决选']];
  doc.teams[id][g].forEach((stage,i)=>{
    const names=new Set([...Object.keys(stage.calls),...Object.keys(stage.joint)]);
    for(const name of names){
      const win=stage.weapon===name;
      const [start,race,last,grid]=stage.joint[name]||[0,0,0,0];
      output.push([teams[id].title,g,i+1,doc.gear[name][0],doc.gear[name][1]?'限定':'零金',
        win?'是':'否',win?stage.rank:'',win?stage.dps:'',...(stage.calls[name]||[0,0,0,0,0,0]),
        grid,start,race,last]);
    }
  });
  return output;
}
function weaponSummary(meta,doc,mode){
  const group=meta.overview?.[doc.paid?'paid':'free'];
  if(meta.pilot||!group?.n)return '';
  const rows=Object.values(group.arms).sort((a,b)=>b[mode].first-a[mode].first||b[mode].median-a[mode].median);
  const reference=doc.paid?'冲浪时光':'各档原武器';
  return `<details class="armMethod weaponRanks"><summary>七队中${doc.paid?'限定':'零金'}法器的表现 · ${group.n} 档</summary>
    <p>统计原案使用${doc.paid?'限定':'零金'}法器的金档。左列是主榜入选次数，右侧是${mode==='raw'?'固定圣遗物':'各自重配'}后，在十把法器中排第一的次数及相对${reference}的变化中位数。</p>
    <div class="armRankLine"><span>法器</span><span>入选</span><span>第一</span><span>中位数</span></div>
    ${rows.map(r=>`<div class="armRankLine"><b>${safe(r.name)}</b><span>${r.selected}</span><b>${r[mode].first}</b><span>${deltaPct(r[mode].median)}</span></div>`).join('')}
    <p>比较限定法器时，每个档位单独固定精炼。各档队伍与投入不同，第一名按样本均值统计。小幅差距可能来自抽样波动。</p></details>`;
}
function equippedLine(doc,t){
  if(doc.teamGear?.length!==4||!catalog?.weapons)return '';
  return `<details class="armMethod armLoadout"><summary>原案命座与武器</summary>
    ${doc.teamGear.map(([c,id,r,lv],j)=>`<div class="split"><span>${safe(nameOf(t.names[j]))} <b>${c} 命</b> · ${lv} 级</span>
      <span>${safe(weaponName({weapon:id}))} <b>精 ${r}</b></span></div>`).join('')}</details>`;
}

function armTable(doc,mode){
  const sorted=doc.rows.slice().sort((a,b)=>b[mode].dps-a[mode].dps);
  const base=doc.rows.find(r=>r.id===doc.ref),first=sorted[0];
  const price=doc.paid?'限定法器 · 精 '+base.rank:'零金法器';
  const fixed=mode==='raw', other=sorted.find(r=>r.id!==base.id);
  const holder=first===base?other:first;
  const gap=holder[mode].vs;
  const line=Math.abs(gap[0])<=gap[1]?'差距在波动内':gap[0]>0?'领先':'落后';
  const rows=sorted.map((v,i)=>{
    const x=v[mode], ref=v===base, small=Math.abs(x.vs[0])<=x.vs[1],diff=v.refit;
    const delta=ref?'基准':deltaPct(x.vs[2]);
    return `<details class="armRow ${ref?'armRef':''}" data-weapon="${safe(v.id)}">
      <summary><span class="armName"><i>${i+1}</i><span><b>${safe(v.weapon)}</b><small>精 ${v.rank}${v.id===doc.weapon?' · 原武器':''}</small></span></span>
      <span class="armNumber"><b>${fmt(x.dps)}</b><small>± ${fmt(x.half)}</small></span>
      <strong class="${small?'flat':x.vs[0]>0?'ahead':'behind'}">${delta}</strong>${icon('down',14)}</summary>
      <div class="armExpand">
        ${ref?'':`<p>相对${safe(base.weapon)}，队伍 DPS ${sign(x.vs[0])}${fmt(x.vs[0])} ± ${fmt(x.vs[1])}${small?'，在波动内':''}。</p>`}
        <div class="armFacts"><span>烟绯 DPS<b>${fmt(x.driver)}</b></span><span>重击蒸发率<b>${pct(x.rate)}</b></span><span>暴击溢出<b>${precisePct(x.over)}</b></span>
        <span>普攻 DPS<b>${fmt(x.a)}</b></span><span>重击含灼眼<b>${fmt(x.z)}</b></span><span>均 E / Q<b>${x.e} / ${x.q}</b></span></div>
        ${v.id==='surfsup'?'<p>冲浪时光的层数只提高普攻伤害。重击和法兽灼眼都按重击结算，不吃这个加成。</p>':''}
        ${v.id==='starsealededict'?'<p>秘星典谕常驻暴伤。施放战技获得精通，队伍触发元素反应还可叠加精通，最多三层。</p>':''}
        ${v.id==='reliquaryoftruth'?'<p>真语秘匣提供暴击率，施放战技后提高精通。额外暴伤需要持有者造成月绽放伤害。</p>':''}
        ${armBuild(fixed?doc.source:v.build)}
        ${fixed?'':`<small>相比同武器原圣遗物，重配后队伍 DPS ${sign(diff[0])}${fmt(diff[0])} ± ${fmt(diff[1])}。</small>`}
      </div></details>`;
  }).join('');
  return `<div class="armLead">
    <span><small>${price} · 队伍 DPS 最高</small><b>${safe(first.weapon)} <em>精 ${first.rank}</em></b></span>
    <strong>${fmt(first[mode].dps)}</strong>
    <p>${safe(holder.weapon)} vs ${safe(base.weapon)}　${deltaPct(gap[2])} · ${line}</p>
  </div>
  <div class="armHeader"><span>法器 · 精炼</span><span>队伍 DPS</span><span>相对基准</span></div>${rows}`;
}

async function weaponTest(team=S.team,gold=S.gold,pilot=false,anchor='',comparison='fit'){
  if(classic)return;
  dialog('烟绯 · 法器对照','<div id="armPanel" class="loading">正在读取武器复测…</div>');
  const mount=$('#armPanel');
  const cache=new Map();
  let meta,current,serial=0,mode=comparison==='raw'?'raw':'fit';
  const fail=()=>{
    mount.className='';
    mount.innerHTML='<p class="note">暂时无法核对这批法器数据。</p><button class="textbtn" data-act="weaponTest">重新读取</button>';
  };
  function jump(dir){
    const gs=meta.teams[team].golds,g=gs[gs.indexOf(gold)+dir];
    if(g)load(team,g).catch(fail);
  }
  async function load(key,g){
    const ticket=++serial, gs=meta.teams[key].golds;
    if(!cache.has(key))cache.set(key,getJSON('catalyst-'+key+'-'+meta.rev,meta.rev));
    const data=await cache.get(key);
    if(ticket!==serial||!mount.isConnected)return;
    if(!data||data.id!==key||data.rev!==meta.rev||data.items.length!==gs.length)throw new Error('data group changed');
    team=key;
    gold=gs.reduce((a,b)=>Math.abs(g-a)<=Math.abs(g-b)?a:b,gs[0]);
    const doc=data.items.find(t=>t.gold===gold);
    if(!validArms(doc,meta)||doc.team!==team||doc.gold!==gold)throw new Error('invalid test');
    const group=teams[team],v=doc.rows.find(r=>r.id===doc.weapon);
    const shown=armReference(doc,mode,anchor);
    current=doc;
    mount.className='';
    const positions=Object.keys(meta.teams).sort((a,b)=>teams[a].min-teams[b].min);
    const label=meta.pilot?'第二轮专项 · '+meta.counts.budgets+' 档':'终审配装 · '+meta.counts.budgets+' 档';
    mount.innerHTML=`<div class="armTools">
      <select id="armTeam" aria-label="实测队伍">${positions.map(k=>`<option value="${safe(k)}" ${team===k?'selected':''}>${safe(teams[k].title.split(' · ').at(-1))}</option>`).join('')}</select>
      <div class="queuePricePick">
        <button aria-label="前一档" data-arm="less" ${gs[0]===gold?'disabled':''}>${icon('left',16)}</button>
        <select id="armGold" aria-label="武器实测金数">${gs.map(n=>`<option value="${n}" ${gold===n?'selected':''}>${n} 金</option>`).join('')}</select>
        <button aria-label="后一档" data-arm="more" ${gs.at(-1)===gold?'disabled':''}>${icon('right',16)}</button>
      </div><button data-arm="copy" aria-label="复制法器对照链接">${icon('share')}</button></div>
      <div class="armParty">${faceRow(group,26)}<span>${safe(group.names.map(nameOf).join(' · '))}</span></div>
      ${enabled('armHistory')?`<div class="workSwitch armHistory"><button data-arm="final" aria-pressed="${!meta.pilot}">终审 · 全部金档</button><button data-arm="pilot" aria-pressed="${meta.pilot}">第二轮 · 两档试验</button></div>`:''}
      <p class="note">${label}　原案用${safe(v.weapon)}精 ${v.rank}。${meta.pilot?'本表只做对照，主榜沿用对应轮次的成绩。':''}</p>
      ${equippedLine(doc,group)}
      <div class="workSwitch armModes"><button data-arm="raw" aria-pressed="${mode==='raw'}">只换武器</button>
        <button data-arm="fit" aria-pressed="${mode==='fit'}">各自重配圣遗物</button></div>
      ${pathLink(team,gold,doc.phase)}
      ${doc.pairs?`<label class="armAgainst">比较基准 <select id="armBase">
        ${doc.rows.map(r=>`<option value="${safe(r.id)}" ${r.id===shown.ref?'selected':''}>${safe(r.weapon)} · 精 ${r.rank}</option>`).join('')}</select></label>`:''}
      <div id="armResults">${armTable(shown,mode)}</div>
      <button class="learnLink studyLink" data-arm="sheet"><span>${icon('download',15)}导出本档法器对照</span><b>两种条件 · CSV</b></button>
      ${weaponSummary(meta,doc,mode)}
      <p class="note">固定命座、等级、队友配装和 120 秒手法。${doc.paid?'限定法器统一精炼等级，默认以冲浪时光为基准。':'四星精 5，常驻五星精 1，默认以原武器为基准。'}展开一行看重击、蒸发和暴击溢出。</p>
      <details class="armMethod"><summary>怎么测的 · 每把 ${fmt(doc.verify)} 场复测</summary>
        <p>只换武器时保留原圣遗物。重配时，每把法器都从相同的 ${doc.width} 套烟绯圣遗物里选，每套先跑 ${meta.screen} 场，前 ${meta.keep} 套各跑 ${meta.race} 场，选出一套。</p>
        <p>所有方案锁定后用相同的 ${doc.verify} 个新种子复测。队伍 DPS 旁的 ± 表示均值的约 95% 置信区间半宽。逐行差值用配对样本计算，未作多重比较校正。小幅领先可能来自抽样波动。</p>
        <p>暴击溢出按可暴击伤害加权。重击一栏计入法兽灼眼，蒸发率只看主动重击。普攻特效不会加到重击上。</p>
        <p>${safe(doc.rotation)}</p>
        <small>${stamp(doc.at)} · 验证种子 ${doc.seed} · 共 ${fmt(doc.count)} 场</small>
      </details>
      <button class="learnLink" data-result="${team}" data-g="${gold}" data-work-phase="${doc.phase}"><span>查看本档原配装</span><b>${phaseTitle[doc.phase]} ${icon('right',14)}</b></button>`;
    $('#dialogbody').scrollTop=0;
  }
  try{
    meta=await getJSON(pilot&&enabled('armHistory')?'catalyst-pilot':'catalyst',Date.now());
    if(meta.version!=='weapon-test-1'||meta.engine!==index.meta.engine||!/^[a-f0-9]{16}$/.test(meta.rev)||
       !Object.keys(meta.teams).every(k=>teams[k]&&teams[k].names.includes('nicole')))throw new Error('invalid catalyst data');
    const start=Object.hasOwn(meta.teams,team)?team:meta.teams.lily?'lily':Object.keys(meta.teams)[0];
    await load(start,gold);
    mount.addEventListener('change',e=>{
      if(e.target.id==='armBase'){anchor=e.target.value;load(team,gold).catch(fail)}
      if(e.target.id==='armTeam')load(e.target.value,gold).catch(fail);
      if(e.target.id==='armGold')load(team,Number(e.target.value)).catch(fail);
    });
    mount.addEventListener('click',e=>{
      const act=e.target.closest('[data-arm]')?.dataset.arm;
      if(act==='fit'||act==='raw'){mode=act;load(team,gold).catch(fail)}
      if(act==='more'||act==='less')jump(act==='more'?1:-1);
      if(act==='sheet'&&current)return saveWeaponSheet('kirara-'+team+'-'+gold+'-r'+(current.phase+1)+'-weapons.csv',
        weaponRows(current,$('#armBase')?.value));
      if(act==='copy')copy(weaponUrl(team,gold,meta.pilot,$('#armBase')?.value,mode));
      if(act==='final'||act==='pilot')weaponTest(team,gold,act==='pilot');
    });
  }catch{fail()}
}


// Read-only independent diagnostics. Results never nominate a build for the leaderboard.
const duelNames=['原手法','网络','随机','进化'];
const duelOrder=[
  ['network_evolution',1,3],['network_random',1,2],['network_old',1,0],
  ['evolution_old',3,0],['random_old',2,0],['evolution_random',3,2]
];
function experimentValid(kind,doc,meta) {
  if(!doc||doc.engine!==meta.engine||doc.seedSpace!==meta.seedSpace||!(doc.replay>=3))return false;
  const team=k=>teams[k]?.names?.[0]==='yanfei'&&teams[k].names.includes('nicole');
  const held=k=>Array.from({length:Math.ceil((teams[k].max-teams[k].min+1)/5)},(_,j)=>teams[k].min+5*j);
  const totals=(r,n)=>r?.n===n&&[r.up,r.down,r.uncertain].every(x=>Number.isInteger(x)&&x>=0)
    &&r.up+r.down+r.uncertain===n&&Number.isFinite(r.median)&&Number.isFinite(r.mean);
  const pair=(p,a,b)=>p&&Number.isFinite(p.delta)&&Number.isFinite(p.ratio)&&Number.isFinite(p.half)
    &&p.half>=0&&Math.abs(a-b-p.delta)<.002&&Math.abs(a/b-1-p.ratio)<.00001;
  const scores=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(x=>Number.isFinite(x)&&x>0);
  if(kind==='duet'){
    if(doc.version!=='charge-test-1'||doc.n!==256||doc.candidates!==4096||doc.width!==96||doc.gens!==8||
       doc.pilot!==2||doc.select!==32||doc.keep!==3||!doc.counts?.groups||!doc.teams)return false;
    let samples=0,groups=0,budgets=0;
    for(const [k,t] of Object.entries(doc.teams)){
      if(!team(k)||!Array.isArray(t.groups)||t.held?.join()!==held(k).join()||!t.trained||
         !t.held.every(g=>t.groups.some(r=>r.gold===g&&r.j===0))||
         new Set(t.groups.map(r=>[r.gold,r.j].join())).size!==t.groups.length||
         !duelOrder.every(([key])=>totals(t.pairs?.[key],t.groups.length)))return false;
      for(const r of t.groups)if(!scores(r.scores,4)||!t.held.includes(r.gold)||![0,1,2].includes(r.j)||
        !duelOrder.every(([key,i,j])=>pair(r.pairs?.[key],r.scores[i],r.scores[j])))return false;
      groups+=t.groups.length;samples+=t.samples;budgets+=t.held.length;
    }
    return groups===doc.counts.groups&&samples===doc.counts.samples&&budgets===doc.counts.budgets&&
      duelOrder.every(([k])=>totals(doc.pairs?.[k],groups));
  }
  if(kind!=='curve'||doc.version!=='charge-curve-1'||doc.verify!==256||doc.promote!==40||
     doc.race!==12||doc.keep!==6||doc.select!==48||!doc.points?.length||!scores(doc.counts,5)||
     !doc.counts.every((x,i,v)=>!i||v[i-1]<x)||doc.pairs?.length!==5||doc.deeper?.length!==4)return false;
  const points=doc.points;
  if(![...doc.pairs,...doc.deeper].every(t=>totals(t,points.length))||
     points.reduce((s,r)=>s+r.samples,0)!==doc.samples)return false;
  const keys=new Set(points.map(r=>r.team));
  for(const k of keys)if(!team(k)||points.filter(r=>r.team===k).map(r=>r.gold).sort((a,b)=>a-b).join()!==held(k).join())return false;
  return points.every(r=>scores(r.scores,6)&&r.pairs?.length===5&&r.deeper?.length===4&&
    r.pairs.every((p,i)=>pair(p,r.scores[i+1],r.scores[0]))&&r.deeper.every((p,i)=>pair(p,r.scores[5],r.scores[i+1])));
}
function experimentLink(k='duet',key=''){
  if(!enabled(k))return '';
  return `<button class="learnLink studyLink" data-study="${k}" data-scope="${safe(key)}">
    <span>${icon('chart',14)}${k==='duet'?'网络与进化搜索':'加深搜索的收益'}</span><b>留出对照 ${icon('right',14)}</b></button>`;
}
function studyBar(r,a,b){
  return `<section class="policyLine">
    <div class="split"><span><b>${a}</b> 比 ${b}</span><b class="${r.median>0?'gain':''}">${deltaPct(r.median)}</b></div>
    <div class="policyBar" aria-hidden="true"><i style="width:${100*r.up/r.n}%"></i><i style="width:${100*r.down/r.n}%"></i></div>
    <small>提升 ${r.up}　波动内 ${r.uncertain}　下降 ${r.down}</small>
  </section>`;
}

function cohortSummary(points){
  const ratios=points.map(x=>x.ratio).sort((a,b)=>a-b);
  const up=points.filter(x=>x.delta>x.half).length,down=points.filter(x=>x.delta<-x.half).length,n=ratios.length;
  return {up,down,n,uncertain:n-up-down,median:(ratios[(n-1)>>1]+ratios[n>>1])/2};
}
function pairBadge(p){
  const color=p.delta>p.half?'ahead':p.delta<-p.half?'behind':'flat';
  return `<span class="${color}">${deltaPct(p.ratio)}<small>${signed(p.delta)} ± ${fmt(p.half)}</small></span>`;
}
function duelPoint(row,doc){
  const choices=[0,1,3,2];
  return `<details class="testRecord"><summary><span>${row.gold} 金 · 配装 ${row.j+1}</span>
    ${pairBadge(row.pairs.network_evolution)}${icon('down',14)}</summary>
    <div class="scoreLines">${choices.map(i=>{
      const s=row.stats?.[i];
      return `<div><span><b>${duelNames[i]}</b>${s&&s.charges?`<small>Q 内双 E ${ratioText(s.doubleHit,s.q)} · 满印 ${ratioText(s.full,s.charges)}</small>`:''}</span><span>${fmt(row.scores[i])}
      <small>${i?'相对原手法 '+deltaPct(row.pairs[['','network_old','random_old','evolution_old'][i]].ratio):doc.n+' 场'}</small></span></div>`;
    }).join('')}</div></details>`;
}
function duelBody(doc,k){
  const ts=doc.teams[k],scope=ts||doc;
  const c=ts?{budgets:ts.held.length,groups:ts.groups.length,samples:ts.samples}:doc.counts;
  return `<div class="policyIntro"><b>${fmt(c.budgets)} 个留出金档 · ${fmt(c.groups)} 组配装</b>
    <small>${ts?'训练用 '+fmt(ts.trained)+' 条动作':'按队伍单独训练'} · 对照实测 ${fmt(c.samples)} 场</small></div>
    <p class="note">固定队伍和配装，每种方法实测 96 条新手法。百分比为每组配对变化的中位数。</p>
    ${duelOrder.map(([key,i,j])=>studyBar(scope.pairs[key],duelNames[i],duelNames[j])).join('')}
    <details class="armMethod"><summary>等量实测是怎么做的</summary>
      <p>每队从最低金起每五档留出一档。两个网络分别训练，只学习未留出档位的标签。不同档之间仍会借鉴手法。</p>
      <p>原手法取自第三轮。网络综合预测和动作多样性，从 4,096 条中选 96 条。随机组从同一池抽 96 条。进化组独立跑 8 代，每代 12 条。</p>
      <p>三组各先跑 2 场，前三各再跑 32 场，锁定后与原手法共用 256 个新种子。这里等量的是送进引擎的候选数。模型推理也会用时。</p>
    </details>
    ${ts?`<div class="studyRows"><h3>逐档看网络与进化的差距</h3><small>展开查看四种手法的队伍 DPS</small>
      ${ts.groups.map(r=>duelPoint(r,doc)).join('')}</div>`:'<p class="note">选一支队伍，可以展开每档每套配装的四组成绩。</p>'}`;
}

function curveBody(doc,k){
  const scope=doc.points.filter(r=>!k||r.team===k).sort((a,b)=>a.gold-b.gold);
  const counts=doc.counts,top=fmt(counts.at(-1));
  const summary=(method,j)=>k?cohortSummary(scope.map(r=>r[method][j])):doc[method][j];
  const start=summary('deeper',2),mid=summary('deeper',3);
  const height=Math.max(.0001,...counts.map((v,i)=>Math.abs(summary('pairs',i).median)));
  return `<div class="policyIntro"><b>候选从 ${fmt(counts[2])} 增至 ${top} 条</b>
    <small>${scope.length} 个留出档 · 变化中位数 ${deltaPct(start.median)}</small>
    <small>对照实测 ${fmt(scope.reduce((n,r)=>n+r.samples,0))} 场</small></div>
    <h3>相对第三轮的变化</h3>
    <div class="depthPlot">${counts.map((n,j)=>{
      const r=summary('pairs',j),x=r.median;
      return `<span><b>${fmt(n)}</b><span class="depthTrack"><i class="${x<0?'behind':'ahead'}" style="width:${Math.abs(x/height)*50}%;${x<0?'right':'left'}:50%"></i></span><em>${deltaPct(x)}</em></span>`;
    }).join('')}</div>
    <h3>继续加深还有多少收益</h3>
    ${counts.slice(0,-1).map((n,i)=>studyBar(i===3?mid:summary('deeper',i),top+' 条',fmt(n)+' 条')).join('')}
    <details class="armMethod"><summary>怎么控制不同深度的复测预算</summary>
    <p>截取同一次联合搜索前 10%、25%、50%、75% 和全部候选，分别选出包含第三轮原案在内的 40 个方案。每案 12 场，前六各 48 场，再锁定一案。</p>
    <p>五案和第三轮原案用相同的 256 个新种子复测。不按验证成绩挑档或回填主榜。每档的对照包含手法和配装变化。这只反映本轮搜索路径，不能证明全局最优。</p></details>
    ${k?`<div class="studyRows"><h3>加倍候选数的逐金结果</h3><small>${top} 条与 ${fmt(counts[2])} 条的配对差值</small>
      ${scope.map(r=>`<details class="testRecord"><summary><span>${r.gold} 金</span>${pairBadge(r.deeper[2])}${icon('down',14)}</summary>
        <div class="scoreLines">${r.scores.map((s,i)=>`<div><b>${i?fmt(counts[i-1])+' 条':'第三轮'}</b><span>${fmt(s)}<small>${i?'比第三轮 '+deltaPct(r.pairs[i-1].ratio):'队伍 DPS'}</small></span></div>`).join('')}</div></details>`).join('')}</div>`:
        '<p class="note">选一支队伍，查看每档五种深度的队伍 DPS。</p>'}`;
}

async function openComparison(kind,k=''){
  if(!['duet','curve'].includes(kind)||!enabled(kind))return;
  dialog(kind==='duet'?'第二版网络 · 手法对照':'搜索深度 · 收益对照',
    '<div id="duetBox" class="loading">正在核对留出实验…</div>');
  const mount=$('#duetBox');
  try{
    const doc=await getJSON(kind,Date.now());
    if(!mount.isConnected)return;
    if(!experimentValid(kind,doc,index.meta))throw new Error('inconsistent experiment');
    const ids=(kind==='duet'?Object.keys(doc.teams):[...new Set(doc.points.map(p=>p.team))])
      .sort((a,b)=>teams[a].title.localeCompare(teams[b].title,'zh-Hans-CN'));
    const draw=team=>{
      k=ids.includes(team)?team:'';
      const other=kind==='duet'?'curve':'duet';
      mount.className='';
      mount.innerHTML=`<div class="armTools">
        <select id="studyTeam" aria-label="按队伍查看实验">
        <option value="">烟绯 × 尼可 · 已核验 ${ids.length} 队</option>
        ${ids.map(v=>`<option value="${v}" ${k===v?'selected':''}>${safe(teams[v].title)}</option>`).join('')}</select>
        <button aria-label="复制对照链接" data-lab-share>${icon('share')}</button></div>
        ${k?`<div class="armParty">${faceRow(teams[k],26)}<span>${safe(teams[k].names.map(nameOf).join(' · '))}</span></div>`:''}
        <p class="note">绿色为提升，灰色为波动内，棕色为下降。按同一组种子逐场相减，± 为约 95% 区间半宽，未校正多重比较。</p>
        ${kind==='duet'?duelBody(doc,k):curveBody(doc,k)}
        ${experimentLink(other,k)}<button class="learnLink studyLink" data-act="seqView"><span>查看逐段组合器</span>${icon('right',14)}</button>`;
      $('#dialogbody').scrollTop=0;
    };
    draw(k);
    mount.addEventListener('change',e=>{
      if(e.target.id==='studyTeam'){draw(e.target.value);$('#studyTeam').focus({preventScroll:true})}
    });
    mount.addEventListener('click',e=>{
      if(e.target.closest('[data-lab-share]'))copy(home()+'?trial='+kind+(k?'&unit='+encodeURIComponent(k):''));
    });
  }catch{
    if(mount.isConnected)mount.innerHTML=`<p>暂时无法核对实验数据。</p><button class="textbtn" data-study="${kind}">重新读取</button>`;
  }
}


function validPath(doc,meta){
  if(doc?.version!=='weapon-history-1'||doc.engine!==meta.engine||doc.seedSpace!==meta.seedSpace||
     ![2,3].includes(doc.through)||doc.total!==225||!doc.gear||!doc.teams||doc.wins?.length!==doc.through+1)return false;
  const wins=doc.wins.map(()=>new Map());
  let count=0;
  const numbers=(r,n)=>Array.isArray(r)&&r.length===n&&r.every(x=>Number.isSafeInteger(x)&&x>=0);
  for(const [k,points] of Object.entries(doc.teams)){
    if(teams[k]?.names?.[0]!=='yanfei'||!teams[k].names.includes('nicole'))return false;
    for(let g=teams[k].min;g<=teams[k].max;g++){
      const stages=points[g];
      if(stages?.length!==wins.length)return false;
      for(let i=0;i<stages.length;i++){
        const v=stages[i],w=v.weapon;
        if(!(v.dps>0)||v.n!==[128,256,512,1024][i]||!(v.rank>=1&&v.rank<=5)||!v.calls?.[w]?.[4]||
           !Object.entries(v.calls).every(([id,r])=>doc.gear[id]&&numbers(r,6)&&r[0]>=r[2]+r[3]+r[4]&&r[1]>=r[0])||
           !v.joint||!Object.entries(v.joint).every(([id,r])=>doc.gear[id]&&numbers(r,4)&&r[0]>=r[3]))return false;
        wins[i].set(w,(wins[i].get(w)||0)+1);
      }
      count++;
    }
  }
  return count===doc.total&&wins.every((r,i)=>Object.keys(doc.wins[i]).length===r.size&&
    [...r].every(([k,v])=>doc.wins[i][k]===v));
}
function pathLink(team='',g='',phase=''){
  if(!enabled('path'))return '';
  return `<button class="learnLink studyLink" data-trace-weapon="${safe(team)}" data-g="${g}" data-step="${phase}">
    <span>${icon('chart',15)}法器是怎么选出的</span><b>筛选记录 ${icon('right',14)}</b></button>`;
}

function trialPath(doc,key,g,s){
  const v=doc.teams[key][g][s],winner=v.weapon;
  const entry=w=>v.calls[w]||[0,0,0,0,0,0];
  const arm=w=>v.joint[w]||[0,0,0,0];
  const rows=[...new Set([...Object.keys(v.calls),...Object.keys(v.joint)])].sort((u,w)=>
    Number(w===winner)-Number(u===winner)||entry(w)[4]-entry(u)[4]||entry(w)[0]-entry(u)[0]||arm(w)[0]-arm(u)[0]);
  const surface=doc.wins[s].surfsup||0;
  const table=rows.map(w=>{
    const [calls,total,pilot,full,final,top]=entry(w),[init,short,last,grids]=arm(w);
    return `<details class="weaponAudit ${w===winner?'armRef':''}">
      <summary><span>${safe(doc.gear[w][0])}<small>${w===winner?'入选 · 精 '+v.rank:doc.gear[w][1]?'限定':'零金'}</small></span>
        <b>${fmt(calls)}</b><b>${fmt(final)}</b><b>${top?fmt(top):'—'}</b>${icon('down',14)}</summary>
      <p>主榜${pilot?`初测 ${fmt(pilot)} 次，复筛`:'筛选'} ${fmt(full)} 次，终选 ${fmt(final)} 次。连同锁定复测、备选和对照，共运行 ${fmt(calls)} 次、${fmt(total)} 场。</p>
      ${init?`<p>送交主榜前，联合搜索与跨档复选共初测 ${fmt(init)} 案，其中等量起步 ${fmt(grids)} 案。${fmt(short)} 案进入 12 场复赛，${fmt(last)} 案参加 48 场决选。</p>`:''}
    </details>`;
  }).join('');
  return `<div class="armParty">${faceRow(teams[key],26)}<span>${safe(teams[key].names.map(nameOf).join(' · '))}</span></div>
    <div class="workSwitch auditRounds">${doc.wins.map((_,i)=>`<button data-track="${i}" aria-pressed="${s===i}">第${'一二三四'[i]}轮</button>`).join('')}</div>
    <div class="armLead"><span><small>${g} 金 · 主榜入选</small><b>${safe(doc.gear[winner][0])} <em>精 ${v.rank}</em></b></span>
      <strong>${fmt(v.dps)}</strong><p>${fmt(v.n)} 场锁定 DPS · 点击法器展开各阶段次数</p></div>
    <div class="auditColumns"><span>烟绯法器</span><span>调用</span><span>终选</span><span>终选最高</span></div>
    ${table}
    <p class="note">主榜每次调用对应一个方案的一批次模拟。同一套配装的不同手法、精炼和复测都会分别计数。终选最高为当轮筛选均值，锁定 DPS 使用另一批种子。</p>
    <details class="armMethod"><summary>冲浪时光本轮入选 ${surface} / ${doc.total} 档</summary>
      ${Object.entries(doc.wins[s]).sort((a,b)=>b[1]-a[1]).map(([w,n])=>`<div class="split"><span>${safe(doc.gear[w][0])}</span><b>${n} 档</b></div>`).join('')}
      <p>${s<3?'前三轮预设了 4 把零金法器和 3 把限定法器，冲浪时光排在限定起始位，之后的试算次数也受上一档和上一轮入选方案影响。':'第四轮联合搜索把两类法器各扩至 10 把。能使用同类法器时，先分配相同数量的起步配装，随后按表现竞争。'}</p>
      <p>这里统计七队全部金档，包括不使用限定法器的方案。入选次数和不同配装下的终选均值都不能当成同条件的武器排名。</p></details>
    <button class="learnLink studyLink" data-audit="sheet"><span>${icon('download',15)}导出本档筛选记录</span><b>${doc.wins.length} 轮 · CSV</b></button>
    <button class="learnLink studyLink" data-result="${key}" data-g="${g}" data-work-phase="${s}"><span>查看入选配装</span><b>${phaseTitle[s]} ${icon('right',14)}</b></button>`;
}

async function openWeaponPath(key='lily',gold=25,step=1){
  if(!enabled('path'))return;
  dialog('烟绯 · 法器筛选记录','<div id="weaponPath" class="loading">正在核对迭代记录…</div>');
  const mount=$('#weaponPath');
  try{
    const doc=await getJSON('path',Date.now());
    if(!mount.isConnected)return;
    if(!validPath(doc,index.meta))throw new Error('invalid history');
    if(!Object.hasOwn(doc.teams,key))key='lily';
    let g=Number(gold)||25;
    let s=Math.min(doc.through,Math.max(0,Number.isInteger(step)?step:doc.through));
    const labels=Object.keys(doc.teams);
    const draw=()=>{
      const t=teams[key];
      g=Math.round(Math.max(t.min,Math.min(t.max,g)));
      mount.className='';
      mount.innerHTML=`<div class="armTools">
        <select id="auditTeam" aria-label="筛选记录的队伍">${labels.map(k=>`<option value="${k}" ${key===k?'selected':''}>${safe(teams[k].title.split(' · ').at(-1))}</option>`).join('')}</select>
        <div class="queuePricePick"><button aria-label="前一档" data-audit="less" ${g===t.min?'disabled':''}>${icon('left',16)}</button>
        <select id="auditGold" aria-label="筛选记录的金数">${Object.keys(doc.teams[key]).map(n=>`<option value="${n}" ${Number(n)===g?'selected':''}>${n} 金</option>`).join('')}</select>
        <button aria-label="后一档" data-audit="more" ${g===t.max?'disabled':''}>${icon('right',16)}</button></div>
        <button aria-label="复制筛选记录链接" data-audit="share">${icon('share')}</button></div>
        ${trialPath(doc,key,g,s)}
        ${(enabled('armHistory')||key==='lily'&&g===25||key==='fable'&&g===12)?`<button class="learnLink studyLink" data-audit="compare"><span>同金换武器</span><b>${enabled('armHistory')&&!(s===1&&(key==='lily'&&g===25||key==='fable'&&g===12))?'终审配装':'第二轮配装'} ${icon('right',14)}</b></button>`:''}`;
      $('#dialogbody').scrollTop=0;
    };
    draw();
    mount.addEventListener('change',e=>{
      if(e.target.id==='auditTeam')key=e.target.value;
      if(e.target.id==='auditGold')g=Number(e.target.value);
      draw();
    });
    mount.addEventListener('click',e=>{
      const btn=e.target.closest('button')?.dataset;
      if(!btn)return;
      if(btn.audit==='sheet')return saveWeaponSheet('kirara-'+key+'-'+g+'-selection.csv',pathRows(doc,key,g));
      if(btn.audit==='share')return copy(home()+'?weapons='+key+'&budget='+g+'&round='+(s+1));
      if(btn.audit==='compare')return weaponTest(key,g,s===1&&(key==='lily'&&g===25||key==='fable'&&g===12));
      if(btn.track!=null)s=Number(btn.track);
      else if(btn.audit==='less')g--;
      else if(btn.audit==='more')g++;
      else return;
      draw();
    });
  }catch{
    if(mount.isConnected)mount.innerHTML='<p>暂时无法核对法器筛选记录。</p><button class="textbtn" data-trace-weapon="lily" data-g="25" data-step="1">重新读取</button>';
  }
}


// The solver never receives second-E control outcomes.
function followLink(key,g,pilot=false){
  if(!enabled(pilot?'followPilot':'follow'))return '';
  return `<button class="learnLink studyLink" data-follow="${safe(key)}" data-g="${g}" data-pilot="${+pilot}">
    <span>${icon('chart',14)}第二次 E 怎么接</span><b>8 种接法 ${icon('right',14)}</b></button>`;
}
function validFollow(doc,meta,key,g,pilot){
  const item=doc?.points?.[g];
  if(!item||item.gold!==g||doc.team!==key||doc.engine!==meta.engine||doc.seedSpace!==meta.seedSpace||
      doc.stage!==(pilot?'tune':'review')||doc.version!=='charge-follow-1'||doc.labels?.length!==8||
      !Number.isInteger(doc.n)||doc.n<128||doc.n>1024||!Number.isInteger(item.seed)||
      !Number.isInteger(item.start)||!(item.start>=0&&item.start<8)||!Number.isInteger(item.source)||
      !/^[a-f0-9]{16}$/.test(item.tag)||item.members?.length!==4||
      item.rows?.length!==8||item.pairs?.length!==7)return false;
  const ref=item.rows[item.start];
  return item.rows.every((r,i)=>{
    const counts=['q','e','doubleCast','doubleHit','follow','vaped','charges','full','success','eligible'];
    if(counts.some(k=>!Number.isInteger(r[k])||r[k]<0)||r.doubleCast>r.q||r.doubleHit>r.q||
       r.follow>r.doubleHit||r.vaped>r.follow||r.charges<r.full||r.success>r.eligible||
       !Number.isFinite(r.mean)||!(r.mean>0)||!(r.half>=0)||Math.abs(r.mean-ref.mean-r.delta)>.002||
       ![r.delta,r.half,r.personal].every(Number.isFinite)||!Array.isArray(r.example)||
       !r.example.every(e=>Array.isArray(e)&&e.length===5&&Number.isInteger(e[0])&&e[0]>=0&&e[0]<2100&&e[1]===0))return false;
    if(i===item.start&&(r.half!==0||r.delta!==0))return false;
    if(i===0)return true;
    const row=item.pairs[i-1];
    return row?.length===i&&row.every(([d,h],j)=>Number.isFinite(d)&&Number.isFinite(h)&&h>=0&&
      Math.abs(r.mean-item.rows[j].mean-d)<.002&&
      (i!==item.start&&j!==item.start||Math.abs((j===item.start?item.rows[i].delta:-item.rows[j].delta)-d)<.002&&
       Math.abs(item.rows[j===item.start?i:j].half-h)<.002));
  });
}
function followGap(point,i,j){
  if(i===j)return [0,0];
  const [delta,half]=point.pairs[Math.max(i,j)-1][Math.min(i,j)];
  return [i<j?-delta:delta,half];
}
function followTimeline(events){
  if(!events.length)return '<p>首场前 35 秒内没有记录到第二次 E。</p>';
  const names={skill:'E',charge:'重击',attack:'普攻',dash:'闪避',jump:'跳跃',burst:'Q',
    hitA:'普攻命中',hitQ:'Q 命中',hitE:'E 命中',hitZ:'重击命中'};
  return '<p>首场片段 · 从模拟开始计时</p><div class="followEvents">'+events.map(([f,,k,a,s])=>{
    if(!Object.hasOwn(names,k))return '';
    const status=typeof s==='boolean'?(s?'Q 内':'Q 外'):s==='vape'?'蒸发':'';
    return `<div class="${k==='hitZ'||k==='skill'?'emphasis':''}"><time>${(f/60).toFixed(2)} s</time><span>${names[k]}${k==='charge'?' · '+a+' 印':''}</span>
      <b>${status}${k.startsWith('hit')?' '+fmt(a):''}</b></div>`;
  }).join('')+'</div>';
}
function followSheet(doc,d,j){
  const headers=['队伍','金数','来源','原接法','比较基准','接法','场数','队伍 DPS','相对基准','配对半宽',
    '烟绯 DPS','场均 Q','场均 E','Q 内双 E 命中','Q 内后续重击','其中蒸发','重击总体蒸发率','满印','主动重击',
    '普攻 DPS','重击含灼眼 DPS','暴击溢出','起始种子','原手法'];
  const rows=d.rows.map((v,i)=>[teams[doc.team].title,d.gold,doc.stage==='review'?'终审':'联合搜索',
    doc.labels[d.start],doc.labels[j],doc.labels[i],doc.n,v.mean,...followGap(d,i,j),v.personal,
    v.q/doc.n,v.e/doc.n,v.doubleHit,v.follow,v.vaped,v.rate,v.full,v.charges,v.normal,v.charged,v.overflow,d.seed,d.field]);
  return [headers,...rows];
}
function followTable(doc,d,j){
  const label=i=>safe(doc.labels[i]);
  const prior=d.rows[d.start],ratio=(a,b)=>b?pct(a/b):'—';
  const brief=(r,i)=>{
    const [gap,half]=followGap(d,i,j),significant=Math.abs(gap)>half;
    const percent=gap/d.rows[j].mean;
    const name=i===d.start?'原接法':i===0?'对照':'';
    return `<details class="armRow ${i===j?'armRef':''}" data-sequence="${i}">
      <summary><span><b>${label(i)}</b>${name?'<small>'+name+'</small>':''}</span>
        <span><b>${fmt(r.mean)}</b><small>${i===j?'基准':deltaPct(percent)}</small></span>
        <span><b>${r.follow?ratio(r.vaped,r.follow):'—'}</b><small>${r.follow?fmt(r.vaped)+' / '+fmt(r.follow):'无命中'}</small></span>${icon('down',14)}</summary>
      <div class="armExpand">
        ${i===j?'':`<p>相对${label(j)}，队伍 DPS <b>${signed(gap)} ± ${fmt(half)}</b>${significant?'':'，差距在波动内'}。</p>`}
        <div class="armFacts"><span>Q 内双 E<b>${ratio(r.doubleHit,r.q)}</b></span>
          <span>重击蒸发率<b>${pct(r.rate)}</b></span><span>满印重击<b>${ratio(r.full,r.charges)}</b></span>
          <span>平均 E / Q<b>${(r.e/doc.n).toFixed(1)} / ${(r.q/doc.n).toFixed(1)}</b></span>
          <span>烟绯 DPS<b>${fmt(r.personal)}</b></span><span>暴击溢出<b>${precisePct(r.overflow)}</b></span>
        </div>
        <p>共 ${fmt(r.q)} 次 Q，${fmt(r.doubleHit)} 次在 Q 内命中两次 E。${r.follow?'接下来的 '+fmt(r.follow)+' 次重击仍在 Q 内命中，其中 '+fmt(r.vaped)+' 次蒸发。':'没有在该次 Q 内命中紧接的重击，蒸发率留空。'}</p>
        ${followTimeline(r.example)}
      </div></details>`;
  };
  const [diff,h]=followGap(d,d.start,0);
  return `<div class="armLead">
      <span><small>原接法 · 120 秒 DPS</small><b>${label(d.start)}</b></span><strong>${fmt(prior.mean)}</strong>
      <p>${d.start?'相比去掉第二次 E 这段，差值 '+signed(diff)+' ± '+fmt(h)+'。':'本档原案未安排第二次 E。'}全轴重击蒸发率 ${pct(prior.rate)}。</p></div>
    <label class="armAgainst">比较基准<select id="followBase">${doc.labels.map((l,i)=>`<option value="${i}" ${j===i?'selected':''}>${safe(l)}${i===d.start?' · 原接法':''}</option>`).join('')}</select></label>
    <div class="armHeader"><span>第二次 E</span><span>队伍 DPS</span><span>紧接蒸发</span></div>
    ${d.rows.map((r,i)=>({r,i})).sort((a,b)=>b.r.mean-a.r.mean).map(({r,i})=>brief(r,i)).join('')}`;
}
async function followView(k,g,pilot=false,hint=-1){
  if(!enabled(pilot?'followPilot':'follow')||!Object.hasOwn(teams,k)||!teams[k].names.includes('nicole')||
    !(Number.isInteger(g)&&g>=teams[k].min&&g<=teams[k].max)||pilot&&(k!=='prism'||g!==8))return;
  dialog('第二次 E · 同配装对照','<div id="followBox" class="loading">正在读取逐场对照…</div>');
  const pane=$('#followBox');
  try{
    const doc=await getJSON('follow-'+(pilot?'pilot':k),Date.now());
    if(!pane.isConnected)return;
    if(!validFollow(doc,index.meta,k,g,pilot))throw new Error('wrong rotation');
    const d=doc.points[g],team=teams[k],main=activePrimary;
    if(!pilot&&main?.team===k&&main.gold===g&&main.phase===3&&
       (main.at!==d.source||await digestBody(main)!==d.tag))throw new Error('changed build');
    let j=Number.isInteger(hint)&&hint>=0&&hint<8?hint:d.start;
    pane.className='';
    pane.innerHTML=`<div class="split followIntro"><strong>${safe(team.title)} · ${g} 金</strong>
      <button class="iconbtn" aria-label="复制第二次 E 对照链接" data-jump="share">${icon('share')}</button></div>
      <p class="note">${pilot?'联合搜索候选':'终审主案'} · 每案 ${doc.n} 场。A 是普攻，Z 是重击。「紧接蒸发」只统计第二次 E 后紧接的重击，须在同一次 Q 内命中。</p>
      <details class="armMethod"><summary>原案配装与手法</summary>
        ${d.members.map(([c,w,r,lv],i)=>`<div class="split"><span>${safe(nameOf(team.names[i]))} ${c} 命 · ${lv} 级</span><b>${safe(w)} 精 ${r}</b></div>`).join('')}
        <p>${safe(d.field)}</p></details>
      <div id="followResult">${followTable(doc,d,j)}</div>
      <p class="note">展开可看前 35 秒内首个双 E 片段。时间按 60 帧每秒换算，Q 内外标在出手时。命中行显示实际伤害。</p>
      <details class="armMethod"><summary>固定了哪些条件</summary>
        <p>保留四人配装、队友动作、Q 起手、分段普重和收尾策略。只替换第二次 E 这段。脚本按各接法所需时间判断是否使用，后续循环也可能变化。</p>
        <p>共用 ${doc.n} 个新种子，差值旁为配对的约 95% 半宽，未校正多重比较。结果不参与主榜选拔。</p>
        <small>验证种子 ${d.seed}</small></details>
      <button class="learnLink" data-jump="sheet"><span>${icon('download',14)}导出本档对照</span><b>8 种接法 · CSV</b></button>
      <button class="learnLink" ${pilot?'data-jump="back"':'data-result="'+k+'" data-g="'+g+'" data-work-phase="3"'}><span>${pilot?'查看联合搜索候选':'查看终审主案'}</span><b>${g} 金 ${icon('right',14)}</b></button>`;
    pane.addEventListener('change',e=>{
      if(e.target.id!=='followBase')return;
      j=+e.target.value;
      $('#followResult').innerHTML=followTable(doc,d,j);
    });
    pane.addEventListener('click',e=>{
      const act=e.target.closest('button')?.dataset.jump;
      if(act==='sheet')saveWeaponSheet('kirara-'+k+'-'+g+'-'+doc.stage+'-second-E.csv',followSheet(doc,d,j));
      if(act==='share')copy(home()+'?second='+k+'&budget='+g+'&base='+j+(pilot?'&sample=pilot':''));
      if(act==='back'&&pilot)showMatched(k,g,0);
    });
  }catch{
    if(pane.isConnected)pane.innerHTML='<p>暂时无法核对这档第二次 E 的对照。</p>';
  }
}


const matchNames=['联合搜索','跨档复选'];
function matchIndex(data){
  const x=data?.matched;
  if(!Number.isInteger(x?.at)||!Array.isArray(x.counts)||x.counts.length!==2||
    !x.counts.every(a=>Array.isArray(a)&&a.length===5&&a.every(x=>Number.isInteger(x)&&x>=0&&x<=225)&&
      a[0]===a[1]+a[2]+a[3]+a[4])||x.counts[0][0]<x.counts[1][0]||
      x.samples!==(2*x.counts[0][0]+x.counts[1][0])*192)return null;
  return x;
}
// Match batches publish atomically. Cache their own cutoffs, not the wall
// clock from a heartbeat which might be in the middle of a batch.
function matchDiff(now,previous){
  if(!now||!previous||!matchIndex({matched:now})||!matchIndex({matched:previous})||now.at<=previous.at)return null;
  const change=now.counts.map((r,j)=>r.map((n,i)=>n-previous.counts[j][i]));
  if(change.flat().some(x=>x<0)||change.every(r=>!r[0]))return null;
  return {since:previous.at,until:now.at,change,up:change[0][1]+change[1][1],n:change[0][0]+change[1][0]};
}
function matchMemory(current,previous){
  const last=matchIndex(previous);
  if(!current)return last?{matched:last,earlier:matchIndex({matched:previous.earlier})}:{};
  const fresh=matchDiff(current,last);
  if(fresh)return {matched:current,earlier:last};
  if(last?.at===current.at&&last.samples===current.samples&&matchDiff(current,previous.earlier))
    return {matched:current,earlier:previous.earlier};
  return {matched:current};
}
function matchWindow(data,j,from,until){
  if(!Number.isInteger(from)||from<0||!Number.isInteger(until)||until<=from)return data;
  return {...data,points:data.points.filter(r=>r.tests[j]?.at>from&&r.tests[j].at<=until)};
}
function matchPeriod(data){
  if(!seqBaseline)return null;
  const diff=matchDiff(data,matchIndex(seqBaseline));
  if(diff)return {...diff,fresh:true};
  const prior=matchDiff(data,seqBaseline.earlier);
  return prior?{...prior,fresh:false}:null;
}
function matchCSV(doc,k,j){
  const header=['队伍','金数','阶段','完成对照时间（北京）','第三轮重放','候选 DPS','配对差值','差值半宽','相对变化',
    '状态','原武器','原精炼','烟绯武器','新精炼','烟绯 DPS','场均 Q','场均 E','双 E 命中','随后重击','其中蒸发',
    '满印重击','重击总数','候选手法','各案场数','起始种子','原案手法','直达链接'];
  const rows=doc.points.filter(r=>r.tests[j]&&(!k||r.team===k)).map(r=>{
    const t=r.tests[j],v=r.old,b=t.members[0],a=v.members[0];
    const kind=t.same?'相同':t.delta>t.half?'提升':t.delta<-t.half?'下降':'波动内';
    return [teams[r.team].title,r.gold,matchNames[j],stamp(t.at),v.mean,t.mean,t.delta,t.half,t.ratio,kind,
      doc.gear[a[1]],a[2],doc.gear[b[1]],b[2],t.driver,t.q/doc.n,t.e/doc.n,t.double,t.follow,t.vape,
      t.full,t.charges,t.field,doc.n,r.seed,v.field,home()+'?proposals='+r.team+'&pass='+(j+1)+'&budget='+r.gold];
  });
  return [header,...rows];
}

function matchCount(rows,j){
  const summary=[rows.length,0,0,0,0];
  for(const r of rows){
    const t=r.tests[j];
    summary[t.same?2:t.delta>t.half?1:t.delta<-t.half?4:3]++;
  }
  return summary;
}
function validMatches(doc,meta){
  if(!doc||doc.version!=='charge-matched-1'||doc.engine!==meta.engine||doc.seedSpace!==meta.seedSpace||
    doc.n!==192||!doc.gear||!Array.isArray(doc.points)||!doc.points.length||doc.points.length>225||
    !Array.isArray(doc.summary)||doc.summary.length!==2||!Number.isInteger(doc.at))return false;
  const ids=new Set();
  for(const {team:k,gold:g,seed,old,tests} of doc.points){
    const t=teams[k],id=k+'-'+g;
    if(t?.names?.[0]!=='yanfei'||!t.names.includes('nicole')||!Number.isInteger(g)||g<t.min||g>t.max||
       ids.has(id)||!Number.isSafeInteger(seed)||!Array.isArray(tests)||![1,2].includes(tests.length))return false;
    ids.add(id);
    for(const arm of [old,...tests]){
      if(!(arm?.mean>0&&arm.half>=0)||!Number.isFinite(arm.delta)||!Number.isFinite(arm.ratio)||
        Math.abs(arm.mean-old.mean-arm.delta)>=.002||Math.abs(arm.mean/old.mean-1-arm.ratio)>.00001||
        arm.members?.length!==4||!arm.members.every(([c,w,r,lv])=>c>=0&&c<=6&&doc.gear[w]&&r>=1&&r<=5&&[90,100].includes(lv))||
        arm.double>arm.q||arm.follow>arm.double||arm.vape>arm.follow||arm.full>arm.charges||
        !Number.isInteger(arm.at)||arm.at>doc.at||typeof arm.field!=='string')return false;
    }
  }
  return doc.summary.every((c,j)=>{
    const rows=doc.points.filter(r=>r.tests[j]);
    const a=matchCount(rows,j);
    return c&&[c.count,c.up,c.same,c.uncertain,c.down].every((n,i)=>n===a[i]);
  })&&doc.samples===doc.n*(2*doc.summary[0].count+doc.summary[1].count);
}
function matchLink(state,compact=false){
  const x=state?.charge?.matched;
  if(!x||!enabled('matched'))return '';
  const j=x.counts[1][0]?1:0,[all,up]=x.counts[j];
  if(!all)return '';
  const period=matchPeriod(x);
  if(period?.fresh){
    return `<button data-check-progress="recent" class="${compact?'studyStrip':'learnLink studyLink'}"><span>${icon('chart',14)}新对照 ${period.n} 项</span><b>${period.up} 项提升 ${icon('right',14)}</b></button>`;
  }
  const label='第二版 · '+matchNames[j];
  return compact?`<button data-check-progress class="studyStrip"><span>${icon('chart',14)}${label}</span><b>${up} / ${all} 档提升 ${icon('right',13)}</b></button>`:
    `<button data-check-progress class="learnLink studyLink"><span>${icon('chart',14)}${label}</span><b>已测 ${all} 档 ${icon('right',14)}</b></button>`;
}
function matchPlan(doc,t,side,name){
  return `<div class="matchPlan"><div class="split"><b>${name}</b><strong>${fmt(side.mean)}</strong></div>
    ${side.members.map(([c,w,r,lv],i)=>`<div class="split"><span>${safe(nameOf(t.names[i]))} <b>${c} 命</b> · ${lv} 级</span><span>${safe(doc.gear[w])} <b>精 ${r}</b></span></div>`).join('')}
    <p>${safe(side.field)}</p>
    <div class="matchFacts"><span>Q 内双 E<b>${ratioText(side.double,side.q)}</b></span>
      <span>满印重击<b>${ratioText(side.full,side.charges)}</b></span>
      <span>二 E 后蒸发<b>${side.follow?fmt(side.vape)+' / '+fmt(side.follow):'无后续重击'}</b></span></div>
      <small>平均每场烟绯 E ${(side.e/doc.n).toFixed(2)} 次，Q ${(side.q/doc.n).toFixed(2)} 次，个人 DPS ${fmt(side.driver)}。</small></div>`;
}
function matchTable(doc,k,j,selected,sort='gold'){
  const rows=doc.points.filter(r=>r.tests[j]&&(!k||r.team===k));
  if(!rows.length)return '<p class="note">所选时段内没有这一阶段的复测。切换到全部结果即可查看历史。</p>';
  const count=matchCount(rows,j);
  const median=cohortSummary(rows.map(t=>t.tests[j])).median;
  const heading=`<div class="policyIntro"><b>已对照 ${count[0]} 档 · 变化中位数 ${deltaPct(median)}</b>
      <small>提升 ${count[1]}　波动内 ${count[3]}　相同 ${count[2]}　下降 ${count[4]}</small></div>`;
  if(!k){
    const ids=Object.keys(teams).filter(k=>rows.some(r=>r.team===k));
    return heading+`<div class="matchCols"><span>队伍</span><span>提升 / 已测</span><span>中位数</span></div>`+
      ids.map(id=>{
        const points=rows.filter(r=>r.team===id);
        const [n,up]=matchCount(points,j), ratio=cohortSummary(points.map(t=>t.tests[j])).median;
        return `<button class="matchSummary" data-match-team="${id}"><span><b>${safe(teams[id].title.split(' · ').at(-1))}</b>
          <small>${safe(teams[id].names.slice(1).map(nameOf).join(' · '))}</small></span><span>${up} / ${n}</span>
          <b class="${ratio>0?'gain':''}">${deltaPct(ratio)}</b>${icon('right',14)}</button>`;
      }).join('');
  }
  const team=teams[k];
  return `<div class="armParty">${faceRow(team,26)}<span>${safe(team.names.map(nameOf).join(' · '))}</span></div>`+
    heading+`<div class="matchCols"><span>金数</span><span>候选 DPS</span><span>相对第三轮</span></div>`+
    rows.sort((a,b)=>(sort==='latest'?b.tests[j].at-a.tests[j].at:
      sort==='gain'?b.tests[j].ratio-a.tests[j].ratio:
      sort==='down'?a.tests[j].ratio-b.tests[j].ratio:0)||a.gold-b.gold).map(r=>{
      const v=r.tests[j],color=v.delta>v.half?'gain':v.delta<-v.half?'loss':'';
      const extra=v.same?'手法配装相同':v.delta>v.half?'提升':v.delta<-v.half?'下降':'波动内';
      return `<details class="matchRecord" data-entry="${r.gold}" ${selected===r.gold?'open':''}>
        <summary class="matchSummary"><span><b>${r.gold} 金</b><small>${stamp(v.at).slice(0,-3)}</small></span>
          <span><b>${fmt(v.mean)}</b><small>${safe(doc.gear[v.members[0][1]])} 精${v.members[0][2]}</small></span>
          <span class="${color}"><b>${deltaPct(v.ratio)}</b><small>${extra}</small></span>${icon('down',14)}</summary>
        <div class="matchExpand"><b>配对差值　${signed(v.delta)} ± ${fmt(v.half)} DPS</b><small>两案各 ${doc.n} 场 · 仅用于对照</small>
          ${j===1&&r.step?`<p>与联合搜索的候选相比，${deltaPct(r.step.ratio)}，差值 ${signed(r.step.delta)} ± ${fmt(r.step.half)}。</p>`:''}
          ${matchPlan(doc,team,v,matchNames[j]+'候选')}${matchPlan(doc,team,r.old,'第三轮原案')}
          ${k==='prism'&&r.gold===8&&j===0?followLink(k,8,true):''}
          ${k==='oracle'&&r.gold===12?portraitLink():''}
          <small>共同种子 ${r.seed}</small>
          <div class="split"><button class="textbtn" data-share-match="${r.gold}">分享本档 ${icon('share',14)}</button>
            <button class="textbtn" data-result="${k}" data-g="${r.gold}" data-work-phase="2">第三轮详情 ${icon('right',14)}</button></div>
        </div>
      </details>`;
    }).join('');
}

async function showMatched(key='',gold=0,stage=-1,recent=false,range=null){
  if(!enabled('matched'))return;
  dialog('第二版 · 独立对照','<div id="matched" class="loading">正在读取配对结果…</div>');
  const mount=$('#matched');
  try{
    const doc=await getJSON('advance',Date.now());
    if(!mount.isConnected)return;
    if(!validMatches(doc,index.meta))throw new Error('bad matched observations');
    const twice=doc.summary[1].count>0;
    let j=stage===0||!twice?0:1;
    const snapshot=matchIndex({matched:{at:doc.at,counts:[0,1].map(i=>matchCount(doc.points.filter(t=>t.tests[i]),i)),samples:doc.samples}});
    const fixed=Number.isSafeInteger(range?.since)&&Number.isSafeInteger(range?.until)&&range.since>=0&&range.until>range.since&&range.until<=doc.at;
    const period=fixed?range:matchPeriod(snapshot);
    let filtered=!!period&&(recent||fixed),sort=filtered?'latest':'gold',shown=doc;
    if(filtered&&stage<0&&period.change&&!period.change[j][0])j=1-j;
    function draw(){
      shown=filtered?matchWindow(doc,j,period.since,period.until):doc;
      const ids=[...new Set(shown.points.filter(r=>r.tests[j]).map(r=>r.team))];
      if(!ids.includes(key))key='';
      mount.className='';
      mount.innerHTML=`<div class="armTools"><select id="matchTeam" aria-label="查看队伍的搜索结果">
        <option value="">烟绯 × 尼可 · 已测 ${ids.length} 队</option>
        ${ids.map(k=>`<option value="${k}" ${key===k?'selected':''}>${safe(teams[k].title)}</option>`).join('')}</select>
        <button aria-label="分享候选实测" data-share-match="0">${icon('share')}</button></div>
        ${twice?`<div class="workSwitch">${matchNames.map((n,i)=>`<button data-match-step="${i}" aria-pressed="${i===j}">${n}</button>`).join('')}</div>`:''}
        <p class="note">每档取${matchNames[j]}锁定的第一案，与第三轮原案各跑 192 场。这里同时允许改手法和配装，正式成绩另看主榜。</p>
        ${period?`<div class="matchFilters"><button data-match-range="all" aria-pressed="${!filtered}">全部结果</button>
          <button data-match-range="latest" aria-pressed="${filtered}">${fixed?'分享时段':period.fresh?'离开后更新':'上批更新'}</button></div>
          ${filtered?`<p class="note">对照完成于 ${stamp(period.since)} 之后，至 ${stamp(period.until)}。</p>`:''}`:''}
        ${key?`<label class="armAgainst">金档排序<select id="matchSort">
          ${[['gold','从低金到高金'],['latest','最近完成优先'],['gain','提升最多优先'],['down','降幅最大优先']].map(([s,n])=>`<option value="${s}" ${sort===s?'selected':''}>${n}</option>`).join('')}</select></label>`:''}
        ${matchTable(shown,key,j,gold,sort)}
        ${ids.length?`<button class="learnLink studyLink" data-match-file><span>${icon('download',14)}导出当前对照</span><b>${key?'本队':'所选队伍'} · CSV</b></button>`:''}
        <details class="armMethod"><summary>如何解读差值</summary>
          <p>锁定候选后才分配本次独立种子。相同金数、队伍与场序下逐场相减，± 为差值均值的约 95% 区间半宽。下降与差异不确定的档位全部保留，未校正多重比较。</p>
          <p>Q 内双 E 指两次 E 都命中的 Q 占比。二 E 后蒸发按 Q 内第二次 E 后的重击命中数作分母。命座、武器、等级和动作都可能发生变化，不能把总差值全部归于某一项。</p>
          <p>本对照分批发布，使用独立种子，任何差值都不参与模型拟合、搜索或主榜复选。第三轮重放均值可能和当时的 512 场公开成绩不同。</p></details>
        <p class="note">${stamp(doc.at)} 更新 · 共 ${fmt(doc.samples)} 场</p>
        <button class="learnLink" data-act="seqView"><span>查看训练进度</span>${icon('right',14)}</button>`;
      $('#dialogbody').scrollTop=0;
      if(gold)$('#matched .matchRecord[open]')?.scrollIntoView({block:'start'});
    }
    draw();
    mount.addEventListener('change',e=>{
      if(e.target.id==='matchSort'){sort=e.target.value;gold=0;draw();$('#matchSort')?.focus({preventScroll:true})}
      if(e.target.id==='matchTeam'){key=e.target.value;gold=0;draw();$('#matchTeam').focus({preventScroll:true})}
    });
    mount.addEventListener('click',e=>{
      const el=e.target.closest('button')?.dataset;
      if(!el)return;
      if(el.matchRange!=null){filtered=el.matchRange==='latest';gold=0;draw();return}
      if(el.matchFile!=null){
        saveWeaponSheet('kirara-'+(key||'nicole')+'-pass'+(j+1)+(filtered?'-'+period.until:'')+'.csv',matchCSV(shown,key,j));
        return;
      }
      if(el.shareMatch!=null){
        const g=Number(el.shareMatch);
        copy(home()+'?proposals='+(key||'all')+'&pass='+(j+1)+(g?'&budget='+g:'')+
          (filtered&&!g?'&since='+period.since+'&until='+period.until:''));
      }
      if(el.matchStep!=null){j=Number(el.matchStep);gold=0;draw()}
      if(el.matchTeam){key=el.matchTeam;gold=0;draw()}
    });
  }catch{
    if(mount.isConnected)mount.innerHTML='<p>暂时无法核对候选数据。</p><button class="textbtn" data-check-progress>重新读取</button>';
  }
}

const seqVisitKey='kirara.charge.visit.1';
const seqFields=['corpus','train','duel','tune','final','weapons','curve','marginal','quest','technique','follow','profile','gear','learn','ablate','guided','polish','tempoData','tempoFit','tempoTest','atlas2','atlas3','axes'];
const seqNames=['动作采样','序列训练','留出对照','联合搜索','方案复选','法器实测','深度复测','逐金差异','启玄对照','手法对照','二 E 接法','角色画像','配装采样','属性训练','配装对照','协同搜索','跨档复选','联合采样','联合训练','联合对照','逐击复核','终审画像','词条补试'];
const sharedStage=i=>[1,13,18].includes(i);
function extraStageTotals(state,i){
  const t=state.timing;
  const a=state.atlas;
  switch(i){
    case 17:return [t?.n??0,state.totals[0]-state.totals[2]];
    case 18:return [t?.done||0,t?.epochs||48];
    case 19:return [t?.test||0,state.totals[2]];
    case 20:return [a?.phase===3?state.totals[0]:a?.n||0,state.totals[0]];
    case 21:return [a?.phase===3?a.n:0,state.totals[0]];
    case 22:return [state.axes?.n||0,state.totals[0]];
    default:return [0,0];
  }
}
function stageCaption(j,n){
  if(sharedStage(j))return '已训练';
  if(j===17)return '3,072 条';
  if(j===20)return '512 场回放';
  return fmt(n)+' 场';
}

let seqBaseline,seqLastSave=0;
function countLedger(data) {
  if(!data?.samples)return null;
  const parts=['corpus','duel','tune','final','weapons','curve'].map(k=>data.samples[k]);
  if(!parts.every(n=>Number.isSafeInteger(n)&&n>=0))return null;
  const [warm,test,tune,final,weapons,curve]=parts;
  const post=['marginal','quest','technique','follow'].map(k=>data.post?.[k]??0);
  if(!post.every(n=>Number.isSafeInteger(n)&&n>=0))return null;
  const sense=['profile','gear','ablate','guided','polish'].map(k=>data.sense?.[k]??0);
  if(!sense.every(n=>Number.isSafeInteger(n)&&n>=0))return null;
  const [profile,gear,ablate,guided,polish]=sense;
  const search=warm+tune+final+gear+guided+polish,control=test+weapons+curve+profile+ablate+post.reduce((a,b)=>a+b,0)+(matchIndex(data)?.samples||0)+(jointIndex(data)?.samples||0)+(timingStatus(data)?.samples||0)+(atlasStatus(data)?.samples||0)+(axisStatus(data)?.samples||0);
  return {search,control,total:search+control};
}
function liveSampleCount(p,charge){
  const ledger=countLedger(charge);
  const pending=ledger?Math.max(0,ledger.search-(p.orderedSamples||0))+ledger.control:0;
  return p.samples+(p.prescreenSamples||0)+(p.discoverySamples||0)+pending;
}
function previousSampling(){
  try{
    const v=JSON.parse(localStorage.getItem(seqVisitKey));
    if(v?.space===index.meta.seedSpace&&v.start===index.begin&&Number.isInteger(v.at)&&v.rows)return v;
  }catch{}
  return null;
}
function saveSampling(raw,state){
  if(!state?.charge||!state.fresh||document.hidden||!index||offline)return;
  if(seqBaseline===undefined)seqBaseline=previousSampling();
  const at=raw.ts;
  if(at<=seqLastSave)return;
  const rows=Object.fromEntries(state.rows.filter(t=>t.sequence).map(t=>[t.id,[...t.sequence,...(t.aux||[])]]));
  try{
    if((previousSampling()?.at||0)<at){
      localStorage.setItem(seqVisitKey,JSON.stringify({space:index.meta.seedSpace,start:index.begin,at,rows,...matchMemory(state.charge.matched,seqBaseline||previousSampling()),...jointMemory(state.charge.joint,seqBaseline||previousSampling())}));
    }
  }catch{}
  seqLastSave=at;
}
function samplingChanges(state){
  if(!seqBaseline||!state?.charge||state.ts<seqBaseline.at)return [];
  const entries=[];
  for(const t of state.rows){
    const old=seqBaseline.rows[t.id];
    if(!t.sequence||!Array.isArray(old))continue;
    const v=[...t.sequence,...(t.aux||[])];
    for(const [i,n] of v.entries()){
      if(Number.isInteger(old[i])&&old[i]<n)entries.push({id:t.id,i,n:n-old[i],title:t.title.split(' · ').at(-1)});
    }
  }
  const seen=new Map();
  for(const [at,id,g,i] of state.charge.recent||[]){
    if(i<17||at<=seqBaseline.at||at>state.ts)continue;
    const tag=i+'/'+id;
    if(!seen.has(tag))seen.set(tag,new Set());
    seen.get(tag).add(g);
  }
  for(const [tag,prices] of seen){
    const [pos,id]=tag.split('/'),i=Number(pos),t=state.rows.find(row=>row.id===id);
    if(t)entries.push({id,i,n:prices.size,title:i===18?'七队共享':t.title.split(' · ').at(-1)});
  }
  return entries;
}
function samplingStrip(state){
  const entries=samplingChanges(state),s=state.charge;
  if(!entries.length||!s)return '';
  const names=[...new Set(entries.map(e=>e.title))],n=entries.reduce((sum,t)=>sum+t.n,0);
  const line=names.slice(0,2).join('、')+(names.length>2?'等 '+names.length+' 队':'');
  return `<button class="sampleStrip" data-act="seqView"><span>${icon('clock',14)}离开后 · ${safe(line)}</span>
    <b>新增 ${fmt(n)} 项进度 ${icon('right',13)}</b></button>`;
}
function samplingBook(state){
  const s=state.charge;
  const all=samplingChanges(state);
  const names=seqNames;
  const details=(all.some(e=>e.i===18)?'<div><b>七队共享</b><span>联合网络已训练</span></div>':'')+state.rows.map(t=>{
    const values=all.filter(e=>e.id===t.id&&e.i!==18);
    return !values.length?'':`<div><b>${safe(values[0].title)}</b>
      <span>${values.map(e=>e.i===1?'动作模型已训练':e.i===13?'属性模型已训练':names[e.i]+' +'+e.n).join(' · ')}</span></div>`;
  }).join('');
  const more=s.aux?.some(n=>n>0);
  const caps=[s.totals[0],s.totals[2],s.totals[0]-s.totals[1],s.totals[0],s.totals[0],s.totals[0]];
  const header=s.ledger?`<div class="seqLedger"><span>本批逐段模拟<b>${fmt(s.ledger.total)} 场</b></span>
    <span>动作与配装<b>${fmt(s.ledger.search)}</b></span><span>独立对照<b>${fmt(s.ledger.control)}</b></span></div>`:'';
  return header+(details?`<details class="sinceBook" open><summary>${shortClock(seqBaseline.at)} 后完成的工作</summary>
    ${details}<small>每完成一队模型或一个金档的一项工作记一次。复用和回放不增加模拟总数。主榜 DPS 变化见「更新速览」。</small></details>`:'')+
    (more?`<div class="extraMeter">${s.aux.slice(0,6).map((n,i)=>n?workMeter(names[i+5],n,caps[i]):'').join('')}</div>`:'');
}

const chargePhases=Object.fromEntries(seqFields.map((k,i)=>[k,seqNames[i]]));

function laneJournal(seq,roster,ts){
  const recent=(Array.isArray(seq.recent)?seq.recent:[]).filter(row=>{
    if(!Array.isArray(row)||row.length!==5)return false;
    const [at,k,g,j,n]=row,t=roster.get(k);
    return t&&Number.isInteger(at)&&at>0&&at<=ts&&Number.isInteger(j)&&j>=0&&j<seqFields.length&&
      (sharedStage(j)?g===null:Number.isInteger(g)&&g>=t.lo&&g<=t.hi)&&Number.isSafeInteger(n)&&n>=0&&
      (j<17||(j===17&&n===0&&(g-t.lo)%5!==0)||(j===18&&n===0&&k==='oracle')||
       (j===19&&n>0&&(g-t.lo)%5===0)||(j===20&&n===0)||(j===21&&n>=4096&&n<=5632&&n%128===0)||
       (j===22&&n>=256&&n<=2816&&n%256===0));
  });
  const history=Array.isArray(seq.history)?seq.history.slice(-31):[];
  if(!history.every((r,i)=>Array.isArray(r)&&r.length===2&&r.every(Number.isSafeInteger)&&r[0]>0&&r[1]>=0&&
      (!i||r[0]>history[i-1][0]&&r[1]>=history[i-1][1]&&r[0]-history[i-1][0]<=75))||history.at(-1)?.[0]!==ts)
    return {recent,history:[]};
  const seconds=ts-history[0][0],delta=history.at(-1)[1]-history[0][1];
  return {recent,history,seconds,rate:seconds>0?delta/seconds:null};
}
function stageLimit(s,i){
  if(i>=17)return extraStageTotals(s,i)[1];
  if(i>=11)return [s.totals[0],s.totals[0]-s.totals[2],s.totals[1],s.totals[2],s.totals[0],s.totals[0]][i-11];
  return s.totals[i]??(i===6?s.totals[2]:s.totals[0]-(i===7?s.totals[1]:0));
}
function recentStages(s,limit=6){
  if(!s?.recent?.length)return '';
  return s.recent.slice(0,limit).map(([ts,k,g,j,n])=>{
    const title=j===18?'七队共享':teams[k].title.split(' · ').at(-1), price=g==null?'':g+' 金';
    return `<div class="stageEvent"><time>${stamp(ts).slice(-8)}</time>
      <b>${safe(title)} ${price}</b><span>${seqNames[j]}</span><small>${stageCaption(j,n)}</small></div>`;
  }).join('');
}
function recentGroups(s){
  const entries=s?.recent||[];
  if(!entries.length)return '';
  const after=seqBaseline?.at||0;
  const own=entries.filter(row=>row[0]>after);
  const subset=after&&own.length?own:entries.slice(0,100);
  const groups=new Map();
  for(const [ts,k,g,j] of subset){
    const row=k+':'+j;
    if(!groups.has(row))groups.set(row,{k,j,ts,golds:[]});
    if(g!=null)groups.get(row).golds.push(g);
  }
  const since=after&&own.length?shortClock(after)+' 后完成的金档':'最近完成的 '+subset.length+' 项工作';
  return `<details class="stageFold" id="recentGold"><summary>${since}</summary>
    <p>时间为该队这项工作最近完成的时间。采样和搜索结果还要先复核，主榜变化见更新速览。</p>
    ${Array.from(groups.values(),({k,j,ts,golds})=>{
      const values=golds.sort((a,b)=>a-b);
      return `<div class="stageGroup"><b>${j===18?'七队共享':safe(teams[k].title.split(' · ').at(-1))} · ${seqNames[j]}</b>
        <small>${stamp(ts)}</small><span>${values.length?values.join('、')+' 金':'模型训练完成'}</span></div>`;
    }).join('')}</details>`;
}
function currentStudy(state){
  const s=state.charge;
  if(!s?.ledger||state.focus!=='nicole')return '';
  const live=state.fresh&&s.active.length>0;
  const rate=live&&Number.isFinite(s.rate);
  const stampText=stamp(state.ts);
  const header=live?`${s.active.length} 项运行中`:state.fresh?'最新进度':'最近记录';
  const label='逐段模拟';
  return `<section class="seqPanel activeStudy">
    <div class="split"><h2>烟绯 × 尼可</h2><span class="status ${live?'ok':'done'}">${live?'<i class="light"></i>':''}${header}</span></div>
    <div class="seqLedger"><span>${label}累计<b>${fmt(s.ledger.total)} 场</b></span><span>独立对照<b>${fmt(s.ledger.control)} 场</b></span><span>近期场次 / 秒<b>${rate?fmt(s.rate):'—'}</b></span></div>
    ${rate&&s.history.length>2?`<div class="seqTrend">${pulseLine(760,56,s.history)}</div>`:''}
    <div class="stageClock"><small>${rate?'近 '+s.seconds+' 秒平均速度':'不计模型预测和重复回放'}</small><small>${stampText} 采样</small></div>
    ${sequenceActivity(s.active)}
    ${jointLink(state)}${tempoLink()}${portraitLink()}${gearStudyLink()}${matchLink(state)}
    ${s.recent.length?`<h3>最近完成的工作</h3>${recentStages(s)}`:''}
    <button class="learnLink studyLink" data-act="seqView"><span>按队伍看训练和搜索</span><b>逐档明细 ${icon('right',14)}</b></button>
    <p class="note">本批计数不含模型预测与重复回放。队伍成绩在方案锁定、独立复测后才会更新。</p>
    </section>`;
}

function sequenceState(raw,rows,fresh){
  const data=raw.charge;
  if(!data||!Array.isArray(data.rows)||!Array.isArray(data.active))return null;
  const byId=new Map(data.rows.map(x=>[x[0],x]));
  const group=rows.filter(t=>inQueue(t,'nicole'));
  if(!group.length||group.length!==byId.size||group.some(t=>!byId.has(t.id)))return null;
  const slots=group.reduce((s,t)=>s+t.n,0), held=group.reduce((s,t)=>s+Math.ceil(t.n/5),0);
  const totals=[slots,group.length,held,slots,slots];
  const counts=[0,0,0,0,0];
  for(const t of group){
    const values=byId.get(t.id).slice(1);
    const caps=[t.n,1,Math.ceil(t.n/5),t.n,t.n];
    if(values.length!==5||values.some((v,j)=>!Number.isInteger(v)||v<0||v>caps[j]))return null;
    values.forEach((v,j)=>counts[j]+=v);
  }
  const active=fresh?data.active.filter(r=>byId.has(r[0])&&Object.hasOwn(chargePhases,r[2])&&
     now()-r[3]<(['train','learn','tempoFit'].includes(r[2])?180:120)&&r[5]>=0&&r[5]<=r[6]&&r[6]>0):[];
  for(const t of group){
    t.sequence=byId.get(t.id).slice(1);
    t.working=active.filter(r=>r[0]===t.id);
  }
  let aux=null;
  const extra=new Map((Array.isArray(data.auxiliary)?data.auxiliary:[]).map(x=>[x[0],x.slice(1)]));
  const width=extra.get(group[0].id)?.length;
  if([5,6,12].includes(width)&&group.every(t=>extra.get(t.id)?.length===width&&extra.get(t.id).every((v,i)=>
      Number.isInteger(v)&&v>=0&&v<=[t.n,Math.ceil(t.n/5),t.n-1,t.n,t.n,t.n,t.n,t.n-Math.ceil(t.n/5),1,Math.ceil(t.n/5),t.n,t.n][i]))){
    aux=Array(width).fill(0);
    for(const t of group){
      t.aux=extra.get(t.id);
      t.aux.forEach((v,i)=>aux[i]+=v);
    }
  }
  const labels=seqNames;
  const stage=active.length?seqFields.indexOf(active[0][2]):totals.findIndex((v,j)=>counts[j]<v);
  return {counts,totals,active,labels,stage,depth:data.depth,rounds:data.rounds,parents:data.parents,n:data.n,aux,
          matched:matchIndex(data),joint:jointIndex(data),timing:timingStatus(data),atlas:atlasStatus(data),axes:axisStatus(data),ledger:countLedger(data),...laneJournal(data,new Map(group.map(t=>[t.id,t])),raw.ts)};
}
function orderedSummary(d){
  const v=d.ordered;
  const grid=(v.grids||[]).join(' / ');
  const layers=Array.isArray(v.rounds)?v.rounds.join(' + '):'';
  return `<div class="seqReport"><b>逐段手法与配装 · ${fmt(v.sampled)} 场</b>
    <p>动作训练数据来自 ${v.groups} 套配装，实测 ${fmt(v.warm)} 条脚本。联合搜索和跨档复选用 ${layers} 代，共初测 ${fmt(v.measured)} 套候选。</p>
    ${v.gearPredicted?`<p>画像网络评估 ${fmt(v.gearPredicted)} 套配装，其中 ${fmt(v.screened)} 套进入本档初测。更新画像 ${v.refresh} 次，实测 ${fmt(v.probes)} 场。${v.trainingSamples?'本档另含训练样本 '+fmt(v.trainingSamples)+' 场。':'本档为配装网络的留出档。'}</p>`:''}
    ${v.weapons?`<p>${v.weapons} 把法器参加筛选。两轮起始时，每把分别试 ${grid} 套圣遗物。</p>`:''}
    ${v.jointPredicted?`<p>联合网络每档更新 ${v.clockWindows} 次动作时间记录，给 ${fmt(v.jointPredicted)} 套手法与配装组合打分。实测其中 ${fmt(v.jointScreened)} 套，另测 ${fmt(v.clockScreened)} 套充能和节奏调整。${v.reused?'训练复用了本档 '+fmt(v.reused)+' 套初测记录。':'本档未参与网络训练。'}${v.legacy?'本档也保留此前 16,384 套深搜的首选参加重筛。':''}</p>`:''}
    ${v.axisTested?`<p>依据实测补试未分配的副词条，共 ${fmt(v.axisTested)} 套，包含在初测中。涉及${v.axes.flatMap((vs,j)=>vs.map(x=>safe(nameOf(d.members[j].name))+'的'+safe(stats[x]))).join('、')}。按合规的五件圣遗物重新分配。</p>`:''}
    <p>模型评估 ${fmt(v.predicted)} 条动作。${v.nominees} 案送交主榜，${d.search?.orderedScreened||0} 案重筛，${d.search?.orderedFinalists||0} 案进入终选。模型打分不计入 DPS。</p></div>`;
}
function sequenceActivity(items){
  return items.map(([id,g,mode,at,samples,count,total,j,max])=>{
    const gold=g==null?'':g+' 金 · ';
    const post=['marginal','quest','technique','follow','tempoTest'].includes(mode);
    const group=mode==='corpus'&&workload?.charge?.depth?'第 '+Math.max(1,Math.ceil(count/workload.charge.depth))+' 套 · ':'';
    const detail=mode==='atlas2'?'逐击核对':mode==='atlas3'?fmt(samples)+' 场属性实测':['train','learn','tempoFit'].includes(mode)?fmt(samples)+' 条样本':mode==='corpus'?group+j+'/'+max+' 代':
      ['tune','final','guided','polish'].includes(mode)?j+'/'+max+' 代 · '+fmt(samples)+' 场':post?'同种子实测':fmt(samples)+' 场';
    const label=['learn','tempoFit'].includes(mode)?'七队共享':teams[id].title.split(' · ').at(-1);
    return `<div class="seqRun"><span><b>${safe(label)} ${gold}${chargePhases[mode]}</b><small>${detail}</small></span>
      <strong>${post?'配对中':mode==='atlas2'?'512 场回放':fmt(count)+' / '+fmt(total)}</strong><span class="track"><i style="width:${pct(count/total)}"></i></span></div>`;
  }).join('');
}
function senseCounts(s){
  return s?.aux?.length===12?s.aux.slice(6):null;
}
function axisStatus(s){
  const a=s?.axes,z=a?.points;
  if(!Array.isArray(z)||z.length!==7||new Set(z.map(r=>r[0])).size!==7||
     !z.every(([k,n])=>typeof k==='string'&&Number.isInteger(n)&&n>=0&&n<=40))return null;
  const n=z.reduce((s,v)=>s+v[1],0);
  if(n>225||!Number.isSafeInteger(a.samples)||a.samples<n*256||a.samples>n*11*256||a.samples%256)return null;
  return {...a,n};
}
function axisBadge(a){
  if(!a)return '';
  return `<section class="timingBadge"><div class="split"><b>补试遗漏的副词条</b><small>${a.n}/225 档</small></div>
    <p>从第三轮方案出发。对先前有收益、配装却没有的属性，分别在规则允许时增加词条，以及保持总数不变做交换。每套分配验证五件圣遗物，另用 256 场配对。</p>
    <div class="extraMeter">${workMeter('同金验证',a.n,225)}</div>${rollLink('axes')}${rollLink('supply')}${buffLink('oracle',12,2)}</section>`;
}
function timingStatus(s){
  const t=s?.timing;
  if(!t||!Array.isArray(t.points)||t.points.length!==7||new Set(t.points.map(x=>x[0])).size!==7||
     !t.points.every(x=>x.length===3&&Number.isInteger(x[1])&&x[1]>=0&&x[1]<=40&&Number.isInteger(x[2])&&x[2]>=0&&x[2]<=8))return null;
  const n=t.points.reduce((a,r)=>a+r[1],0),test=t.points.reduce((a,r)=>a+r[2],0);
  if(n>177||test>48||t.rows!==n*3072||t.trained&&n!==177||!Number.isSafeInteger(t.samples)||t.samples<0||
    !Number.isInteger(t.done)||!Number.isInteger(t.epochs)||t.done<0||t.epochs<t.done)return null;
  return {...t,n,test};
}
function atlasStatus(s){
  const a=s?.atlas;
  if(!Array.isArray(a)||a.length<1||a.length>2||a.length===2&&(a[0]?.phase!==2||a[1]?.phase!==3))return null;
  for(const d of a){
    if(!d||![2,3].includes(d.phase)||d.actors?.length!==7||new Set(d.actors.map(v=>v[0])).size!==7||
       !d.actors.every(([id,n])=>typeof id==='string'&&Number.isInteger(n)&&n>=0&&n<=40)||
       !Number.isSafeInteger(d.samples)||d.samples<0)return null;
    const count=d.actors.reduce((x,y)=>x+y[1],0);
    if(count>225||(d.phase===2?d.samples!==0:d.samples<count*4096||d.samples>count*5632||d.samples%128))return null;
  }
  const latest=a.at(-1);
  return {...latest,n:latest.actors.reduce((x,y)=>x+y[1],0)};
}
function atlasBadge(a){
  if(!a)return '';
  const v=a.phase===2?'第三轮':'交叉复核';
  const b=enabled('roles'+a.phase)?atlasLink({team:'oracle',gold:12,phase:a.phase}):'';
  const desc=a.phase===2?'按每档主案的 512 场逐击核对技能占比，属性对照复用搜索样本。':'核对每档主案的 1,024 场，再逐项试加属性，每项 128 对。';
  return `<section class="timingBadge"><div class="split"><b>七队逐金画像</b><small>${v} · ${a.n}/225 档</small></div>
    <p>${desc}${a.samples?'已完成 '+fmt(a.samples)+' 场属性对照。':''}</p>
    ${b||'<div class="extraMeter">'+workMeter('逐击核对',a.n,225)+'</div>'}</section>`;
}
function timingBadge(t){
  if(!t)return '';
  const stage=t.trained?'已训练':t.epochs?'训练中':t.n===177?'训练样本齐备':'提取样本中';
  return `<section class="timingBadge"><div class="split"><b>手法与配装联合预测</b><small>${stage}</small></div>
    <p>从已完成的搜索中读取 ${fmt(t.rows)} 套。按改动前的回场、重击出手和命中等信息选方案。训练复用已有模拟。</p>
    <div class="extraMeter">${workMeter('已取样',t.n,177)}${t.epochs?workMeter('模型训练',t.done,t.epochs):''}${t.trained?workMeter('独立对照',t.test,48):''}</div>
    ${effectLink('pingmo')}</section>`;
}
function senseGrid(s,rows){
  const counts=senseCounts(s);
  if(!counts)return '';
  const labels=['画像','采样','训练','对照','搜索','复选'];
  const line=(t)=>{
    const [a,b,c,d,e,f]=t?.aux?.slice(6)||counts;
    const cap=t?[t.n,t.n-Math.ceil(t.n/5),1,Math.ceil(t.n/5),t.n,t.n]:labels.map((_,i)=>stageLimit(s,i+11));
    return [a,b,c,d,e,f].map((n,j)=>`<span class="${n===cap[j]?'full':n?'':'muted'}">${t&&n===cap[j]?icon('ok',14):n||'—'}</span>`).join('');
  };
  return `<div class="senseGrid">
    <div class="split"><h3>角色感知 · 配装搜索</h3><small>${counts[2]===s.totals[1]?'已训练':counts[1]===stageLimit(s,12)?'样本齐备':'采集中'}</small></div>
    <p>每人测 8 项属性，分别记录本人、队友和爆发次数的变化。固定手法，每个训练档测 768 套配装。每五档留一档给对照。</p>
    <div class="profileCountRow label"><span>队伍</span>${labels.map(n=>`<span>${n}</span>`).join('')}</div>
    <div class="profileCountRow perSum"><b>合计</b>${line()}</div>
    ${rows.map(t=>`<button type="button" class="profileCountRow" data-result="${t.id}" data-g="${t.latest?.[0]||t.lo}">
      <b>${safe(t.title.split(' · ').at(-1))}</b>${line(t)}</button>`).join('')}
    <small>✓ 表示这队该项已完成。训练列按覆盖的队伍计，其余按金档计。点队名看主榜。</small>${gearStudyLink()}</div>`;
}
function sequenceMeters(data){
  const sensed=senseCounts(data);
  // Follow the active experiment on small screens. Historical method counts
  // remain in the per-team table, including the two-team 16k comparison.
  const t=data.timing,a=data.atlas;
  const meter=(i,label=seqNames[i])=>workMeter(label,...extraStageTotals(data,i));
  if(sensed&&sensed[5]===data.totals[0]&&a?.phase===3){
    return [meter(21),...[5,8,10].map(i=>workMeter(seqNames[i],data.aux[i-5],stageLimit(data,i)))].join('');
  }
  if(sensed&&t&&sensed[4]){
    const training=t.n===stageLimit(data,17)?meter(18):meter(17);
    return [workMeter('协同搜索',sensed[4],data.totals[0]),training,
        t.trained?meter(19):data.axes&&a?.n===225?meter(22):meter(20),workMeter('跨档复选',sensed[5],data.totals[0])].join('');
  }
  if(sensed&&sensed[0]>0){
    const first=sensed[3]===stageLimit(data,14)||sensed[4]>0?2:0;
    return sensed.slice(first,first+4).map((v,i)=>workMeter(seqNames[i+11+first],v,stageLimit(data,i+11+first))).join('');
  }
  const indices=data.counts[2]===data.totals[2]?[1,2,3,4]:[0,1,2,3];
  return indices.map(j=>workMeter(data.labels[j],data.counts[j],data.totals[j])).join('');
}
function sequenceView(state,list){
  const s=state.charge;
  if(!s)return '';
  const table=list.map(t=>{
    const caps=[t.n,1,Math.ceil(t.n/5),t.n,t.n];
    return `<button class="queueRow seqTeam" data-result="${t.id}" data-g="${t.latest?.[0]||t.lo}">
      <span><b>${safe(t.title.split(' · ').at(-1))}</b><small>${t.lo}–${t.hi} 金</small></span>
      ${t.sequence.map((v,j)=>`<span class="${v===caps[j]?'full':v?'':'muted'}">${v===caps[j]?icon('ok',16):v||'—'}</span>`).join('')}
      <small class="queueNames">${safe(t.members.slice(1).join(' · '))}</small></button>`;
  }).join('');
  return `<section class="seqPanel">
    ${jointLink(state)}${tempoLink()}${sequenceActivity(s.active)}${samplingBook(state)}${recentGroups(s)}${timingBadge(s.timing)}${atlasBadge(s.atlas)}${axisBadge(s.axes)}${senseGrid(s,list)}
    <div class="split"><h3>逐段组合器</h3><small>${stamp(state.ts).slice(-8)} 采样</small></div>
    <p>Q 内逐次安排 2–10 段普重。第二次 E 可以按段插入，也可以在冷却结束后择机使用。缺水、印数不足、Q 快结束时可以改招。</p>
    ${matchLink(state)}${portraitLink()}
    <div class="queueCount">${list.length} 队 · ${s.totals[0]} 档 <small>✓ 表示本项已完成</small></div>
    <div class="queueRow queueHeader"><span>队伍</span><span>采样</span><span>训练</span><span>对照</span><span>搜索</span><span>复选</span></div>
    <div class="queueRow queueTotal"><span>完成数</span>${s.counts.map(v=>`<b>${v}</b>`).join('')}</div>
    ${table}
    ${weaponTestLink('烟绯同金换武器')}${pathLink('lily',25,1)}
    ${experimentLink('duet')}${experimentLink('curve')}
    ${followLink('prism',8,true).replace('8 种接法','映雨 8 金')}
    <h3>模型怎么学</h3>
    <p>每档最多 ${s.parents} 套配装，每套用 ${s.rounds} 代搜索 ${fmt(s.depth)} 条不重复脚本，每条实测 ${s.n} 场。每队从最低金起每五档留一档，共留出 ${s.totals[2]} 档。</p>
    <p>每队的动作网络学习出手顺序、相邻两段的搭配和辅助安排。早期联合搜索仅覆盖星谕和映雨 72 档，每档 16,384 套。后续七队协同搜索每档实测 8,192 套，每套先测 2 场，逐步加到 12 场和 48 场。</p>
    <p>跨档复选会借用邻档和其他六队的方案，并检查回场、重击与第二次 E。主榜终审在复选结束后单独测 1,024 场。</p>
    <p>第一版网络从两个重复动作段中选招，下面是它的独立测试。</p>
    <button class="learnLink" data-act="network"><span>${icon('chart',14)}第一版网络</span><b>查看对照 ${icon('right',14)}</b></button>
  </section>`;
}
function workState(raw=workload){
  if(!raw||raw.v!==1||classic)return null;
  const byId=new Map(raw.rows.map(r=>[r[0],r]));
  const fresh=!offline&&now()-raw.ts<65;
  const active=fresh?raw.active.filter(r=>now()-r[3]<100):[];
  const workers=status()[0]==='ok'?pulse.workers||[]:[];
  const rows=raw.roster.map(([id,title,role,lo,hi,nicole])=>{
    const [,found,measured,held,reverse,model]=byId.get(id);
    const task=workers.find(w=>w.team===id), search=active.find(w=>w[0]===id);
    const points=teams[id]?.points||[], n=hi-lo+1;
    const main=[0,1,2,3].map(s=>points.filter(p=>p[5]>=s).length);
    const latest=points.reduce((a,b)=>!a||b[8]>a[8]?b:a,null);
    const members=raw.names?.[id]||teams[id]?.names?.map(nameOf)||[];
    return {id,title,role,lo,hi,n,nicole,main,task,search,found,measured,held,reverse,model,latest,members};
  });
  const sum=f=>rows.reduce((n,t)=>n+f(t),0);
  const counts=[0,1,2,3].map(j=>sum(t=>t.main[j]));
  const charge=sequenceState(raw,rows,fresh);
  const targets=raw.targets||[raw.total-rows.length,raw.total,sum(t=>['yanfei','hutao'].includes(t.role)?t.n:0)];
  return {rows,fresh,counts,targets,charge,focus:raw.focus,n:raw.total,ts:raw.ts,models:raw.models,checks:raw.checks,holdout:raw.holdout,
    measured:sum(t=>t.measured),found:sum(t=>t.found),held:sum(t=>t.held),reverse:sum(t=>t.reverse),
    current:rows.filter(t=>t.task||t.search||t.working?.length),finished:counts[3]===raw.total&&sum(t=>t.held)===raw.holdout&&raw.checks.every((n,i)=>n===targets[i])};
}
function inQueue(t,kind){
  if(kind==='nicole')return t.role==='yanfei'&&t.nicole;
  if(kind==='xiao')return t.role==='xiao';
  if(kind==='active')return t.task||t.search||t.working?.length;
  return kind==='all'||t.role===kind;
}
function workMeter(label,done,total){
  return `<span class="workMeter"><small>${safe(label)}</small><span><b>${done}</b><em> / ${total}</em></span>
    <i class="track"><i style="width:${pct(done/total)}"></i></i></span>`;
}
function cohort(state,f){
  if(!['nicole','xiao','yanfei'].includes(f))return null;
  const list=state.rows.filter(t=>inQueue(t,f));
  if(!list.length)return null;
  const sum=key=>list.reduce((n,t)=>n+t[key],0);
  const withheld=list.reduce((n,t)=>n+Math.ceil(t.n/5),0);
  return {key:f,total:list.length,slots:sum('n'),trained:sum('model'),verified:sum('held'),withheld,
    searched:sum('found'),tested:sum('measured'),active:list.find(t=>t.search),
    title:({nicole:'烟绯 × 尼可',xiao:'魈',yanfei:'烟绯'})[f]};
}
function focusMeters(d){
  return [['手法搜索',d.searched,d.slots],['模型训练',d.trained,d.total],
    ['候选实测',d.tested,d.slots],['留出复测',d.verified,d.withheld]].map(a=>workMeter(...a)).join('');
}
function workOverview(state){
  const d=cohort(state,state.focus);
  if(d?.key==='nicole'&&teams.oracle){
    const rows=state.rows.filter(t=>inQueue(t,'nicole')),scored=rows.reduce((s,t)=>s+t.main[0],0);
    const completed=rows.reduce((s,t)=>s+t.main[3],0);
    const seq=state.charge;
    const four=typeof fourStudy==='undefined'?null:fourStudy.current();
    const focus=four&&(S.view==='runs'?fourStudy.feed('runs'):fourStudy.overview(four));
    if(focus)return focus;
    const line=four?'4 金专场':completed?'终审 '+completed+'/'+d.slots:senseCounts(seq)?'角色感知与配装':seq?'逐段组合器':scored+' / '+d.slots+' 档出分';
    return `<button type="button" data-role="yanfei" class="focusLink">
      <span class="focusFaces">${avatar('yanfei',35)}${avatar('nicole',35)}</span>
      <span><strong>烟绯 × 尼可 ${icon('right',14)}</strong><small>${d.total} 支队伍 · ${line}</small></span>
    </button><button class="workMeters" data-queue="nicole" aria-label="烟绯与尼可训练进度">${four?fourStudy.pills(four):seq?sequenceMeters(seq):focusMeters(d)}</button>
    <div class="workTopics"><button data-act="weaponTest">法器实测</button><button data-queue="nicole">训练进度 ${icon('right',13)}</button><button data-queue="all">全部进度 ${icon('right',13)}</button></div>${four?fourStudy.ribbon(four):samplingStrip(state)}${jointLink(state,true)||(completed<d.slots?matchLink(state,true):'')}${atlasLink({team:'oracle',gold:four?4:12,phase:enabled('roles3')?3:2},true)||portraitLink(true)}`;
  }
  if(d&&d.verified<d.withheld){
    return `<button type="button" class="workCaption" data-queue="all"><span>${icon('layers',16)}<b>服务器进度</b></span>
      <small>${state.fresh?'训练优先 · '+safe(d.title):'最近记录'}</small><strong>计划 ${state.rows.length} 队 ${icon('right',14)}</strong></button>
      <button type="button" class="workMeters" data-queue="${d.key}" aria-label="${safe(d.title)}训练进度">${focusMeters(d)}</button>
      <div class="workTopics"><button data-queue="${d.key}">${safe(d.title)}<small>${d.total} 队</small>${icon('right',13)}</button>
      <button data-queue="${d.key==='xiao'?'nicole':'xiao'}">${d.key==='xiao'?'烟绯 × 尼可':'魈'}${icon('right',13)}</button></div>`;
  }
  const {counts,models,rows,found,n,checks}=state;
  const lead=state.current.find(t=>t.search);
  const label=state.finished?'计算完成':!state.fresh?'最近记录':lead?'搜索中 · '+lead.title.split(' · ').at(-1)+' '+lead.search[1]+'金':'主榜 '+pct(counts.reduce((a,b)=>a+b,0)/(4*n));
  const last=counts[3]===n;
  const meters=last?[['终审',n,n],['逐金对照',checks[0],state.targets[0]],['启玄对照',checks[1],state.targets[1]],['手法对照',checks[2],state.targets[2]]]:
    [['主榜建档',counts[0],n],['手法搜索',found,n],['已训练模型',models,rows.length],['主榜终审',counts[3],n]];
  return `<button type="button" class="workCaption" data-queue="all"><span>${icon('layers',16)}<b>服务器进度</b></span>
    <small>${label}</small><strong>计划 ${rows.length} 队 ${icon('right',14)}</strong></button>
    <button type="button" class="workMeters" data-queue="all" aria-label="查看服务器各阶段统计">${meters.map(a=>workMeter(...a)).join('')}</button>
    <div class="workTopics">${[['nicole','烟绯 × 尼可'],['xiao','魈']].map(([f,title])=>{
      const list=rows.filter(t=>inQueue(t,f));
      return `<button data-queue="${f}">${title}<small>${list.length} 队</small>${icon('right',13)}</button>`;
    }).join('')}</div>`;
}
function workAside(state){
  const {n,rows,found,held,holdout,models,measured,reverse,checks}=state;
  const activity=state.current.filter(t=>t.search).map(t=>`<span>${safe(t.title)} · ${t.search[1]} 金 · ${t.search[6]?'反向搜索':steps[t.search[2]]} · ${fmt(t.search[5])} 次评估</span>`);
  const data=[['七代手法搜索',found,n],['模型训练',models,rows.length],['模型与随机选招',measured,n],['留出档复测',held,holdout]];
  if(checks.some(Boolean)||state.counts[3]===n)data.push(['相邻金数对照',checks[0],state.targets[0]],['启玄增益对照',checks[1],state.targets[1]],['固定配装手法',checks[2],state.targets[2]]);
  return `<div class="split"><h2>手法搜索与验证</h2><button class="textbtn" data-queue="all">${rows.length} 队明细 ${icon('right',14)}</button></div>
    <div class="stages">${data.map(([title,done,total])=>`<div><b>${title}</b><span class="track"><i style="width:${pct(done/total)}"></i></span><strong>${done} / ${total}</strong></div>`).join('')}</div>
    ${activity.length?`<div class="searchNow">${activity.join('')}</div>`:''}
    ${state.charge?`<button class="learnLink" data-act="seqView"><span>烟绯 × 尼可 · 逐段训练</span><b>查看记录 ${icon('right',14)}</b></button>`:''}
    <p class="note">${checks.some(Boolean)||state.counts[3]===n?'逐金对照从每队第二档开始，启玄对照只统计可开关的队伍，固定配装手法只看烟绯与胡桃。':''}这里统计第一版网络。每五档留出一档，比较原手法、模型首选、模型八选一和随机八选一，每案另测 128 场。模型只提名手法，主榜单独锁定方案并复测。${reverse?'另完成 '+fmt(reverse)+' 档反向搜索。':''}</p>
    <small>${state.finished?'已归档':state.fresh?'进度采样':'上次采样'} · ${stamp(state.ts)}（北京）</small>`;
}
let queueMode='progress', queueGold=12;
function stageScore(team,g,phase){
  if(!team)return null;
  const p=point(team,g,'exact');
  if(!p||p[5]<phase)return null;
  if(p[5]===phase)return {mean:p[1],half:p[4],rate:p[7],phase};
  const h=latestHistory(team.id+'-'+g,p)?.find(x=>x[3]===phase);
  return h?{mean:h[1],half:h[2],phase}:null;
}
function sameCore(t){
  if(!t||t.names[0]!=='yanfei'||!t.names.includes('nicole'))return null;
  const others=t.names.filter(k=>k!=='nicole');
  return index.teams.find(y=>y.names[0]==='yanfei'&&y.names.includes('bennett')&&
    others.every(k=>y.names.includes(k)))||null;
}
function queueRank(list,g){
  // Restrict a cross-team table to one exact price and a shared pass.
  const included=list.map(t=>({t,p:point(teams[t.id],g,'exact')}));
  const known=included.filter(r=>r.p);
  const phase=known.length?Math.min(...known.map(r=>r.p[5])):0;
  const result=included.map(({t,p})=>{
    const team=teams[t.id];
    if(!p)return {t,missing:g<t.lo?t.lo+' 金起':g>t.hi?'最高 '+t.hi+' 金':'待建档'};
    const value=stageScore(team,g,phase);
    if(!value)return {t,missing:'读取历史中',loading:true};
    const other=sameCore(team), rival=stageScore(other,g,phase);
    const pair=rival?{delta:value.mean-rival.mean,error:Math.hypot(value.half,rival.half),
      base:rival.mean,other}:null;
    return {t,value,pair,loading:!!other&&!pair&&point(other,g,'exact')?.[5]>phase};
  });
  result.sort((a,b)=>(b.value?.mean??0)-(a.value?.mean??0));
  return {phase,result,loaded:result.filter(r=>r.value).length,loading:result.some(r=>r.loading)};
}
function queuePrices(list,scope,g){
  const lo=Math.min(...list.map(t=>t.lo)),hi=Math.max(...list.map(t=>t.hi));
  g=Math.max(lo,Math.min(hi,g));
  const {phase,result,loaded,loading}=queueRank(list,g);
  const best=result[0]?.value?.mean;
  const lines=result.map(({t,value,pair,missing})=>{
    const delta=pair?compactDelta(pair.delta,pair.base):'';
    const side=pair&&Math.abs(pair.delta)>pair.error?(pair.delta>0?'gain':'loss'):'';
    const attach=pair?`<span class="queuePair ${side}">较班尼特队 ${signed(pair.delta)} · ${delta}${side?'':' · 接近'}</span>`:'';
    return `<button class="priceRow" ${value?`data-result="${safe(t.id)}" data-g="${g}" data-work-phase="${phase}"`:'disabled'}>
       <span><b>${safe(t.title.split(' · ').at(-1))}</b><small>${safe(t.members.slice(1).join(' · '))}</small></span>
       <span>${value?`<strong>${fmt(value.mean)}</strong><small>± ${fmt(value.half)}</small>`:`<small>${safe(missing)}</small>`}</span>
       ${value?`<span class="track"><i style="width:${pct(value.mean/best)}"></i></span>`:''}${attach}</button>`;
  }).join('');
  return `<div class="queuePrices"><div class="split"><b>${loaded?phaseTitle[phase]+' · '+loaded+' 队有分':'本档暂无结果'}</b>
    <div class="queuePricePick">
    <button aria-label="对比少一金" data-queue-g="${g-1}" ${g<=lo?'disabled':''}>${icon('left',16)}</button>
    <select id="workGold" aria-label="同金对比金数">${Array.from({length:hi-lo+1},(_,j)=>`<option value="${lo+j}" ${g===lo+j?'selected':''}>${lo+j} 金</option>`).join('')}</select>
    <button aria-label="对比多一金" data-queue-g="${g+1}" ${g>=hi?'disabled':''}>${icon('right',16)}</button></div></div>
    <p class="note">恰好花完 ${g} 金，按有成绩队伍的最新共同轮比较主案。± 为约 95% 半宽。${scope==='nicole'||scope==='yanfei'?'有对应班尼特队时，固定其余三名角色，比较两队各自优化后的总 DPS。':''}</p>
    ${lines}${loading?`<button class="textbtn" data-work-retry="1">${logError?'重新读取历史':'同步历史轮次'} ${icon('refresh',13)}</button>`:''}
    ${result.some(r=>r.pair)?'<p class="note">接近表示均值差未超过两队误差半宽的平方和开方。命座、武器和手法可变，不能把差值全归给一位辅助。</p>':''}</div>`;
}
function workHead(available,seq=false){
  return available?`<div class="workSwitch"><button data-work-mode="progress" aria-pressed="${queueMode==='progress'}">逐队进度</button><button data-work-mode="price" aria-pressed="${queueMode==='price'}">同金 DPS</button>${seq?`<button data-work-mode="depth" aria-pressed="${queueMode==='depth'}">逐段训练</button>`:''}</div>`:'';
}
function switchPrice(g){
  if(g!=null)queueGold=Math.round(g);
  refreshWork(true);
  if(queueMode==='price'&&$('.queuePrices [data-work-retry]')&&!logError)readLog();
}
function queueTable(state,scope){
  const list=state.rows.filter(t=>inQueue(t,scope));
  const available=['nicole','xiao','yanfei'].includes(scope)&&list.some(t=>t.latest);
  const seq=scope==='nicole'&&state.charge;
  const nav=workHead(available,!!seq);
  if(seq&&queueMode==='depth')return nav+sequenceView(state,list);
  if(available&&queueMode==='price')return nav+queuePrices(list,scope,queueGold);
  const totals=list.reduce((r,t)=>r.map((x,j)=>x+[t.found,...t.main,t.n][j]),[0,0,0,0,0,0]);
  const n=totals.pop();
  const cells=(a,total)=>a.map(v=>`<span class="${!v?'muted':v===total?'full':''}">${v===total?icon('ok',16):v||'—'}</span>`).join('');
  const lines=list.map(t=>{
    const data=[t.found,...t.main];
    const doing=[t.task?`${t.task.gold} 金 · ${steps[t.task.step]||'计算中'}`:'',
      t.search?`${t.search[1]} 金 · ${t.search[6]?'反向搜索':steps[t.search[2]]}`:'',
      ...(t.working||[]).map(w=>(w[1]===null?'':w[1]+'金 · ')+chargePhases[w[2]])].filter(Boolean).join('　');
    return `<button class="queueRow" ${t.latest?`data-result="${safe(t.id)}" data-g="${t.latest[0]}"`:'disabled'}>
      <span><b>${safe(t.title)}</b><small>${t.lo}–${t.hi} 金 · ${t.n} 档</small></span>${cells(data,t.n)}
      <small class="queueNames">${safe(t.members.slice(1).join(' · '))}</small>
      ${scope!=='all'&&scope!=='active'?`<small class="queueLearn">${t.model?'模型已训练':'模型待训练'} · 候选 ${t.measured}/${t.n} · 留出 ${t.held}/${Math.ceil(t.n/5)}</small>`:''}
      ${doing?`<small class="queueActive">${safe(doing)}</small>`:''}</button>`;
  }).join('');
  const focus=cohort(state,scope);
  const study=scope==='nicole'&&networkAvailable()?`<button data-act="network" class="learnLink">
    <span>${icon('chart',16)} 第一版网络与七代搜索</span><b>实测对照 ${icon('right',14)}</b></button>`:'';
  const line=focus?`<div class="workMeters trainingMeter">${focusMeters(focus)}</div>${study}${scope==='nicole'?experimentLink('duet')+experimentLink('curve')+weaponTestLink()+pathLink('lily',25,1):''}`:'';
  return `${nav}${line}<div class="queueCount">${list.length} 队 · ${fmt(n)} 档 <small>数字为完成档数，✓ 表示全档完成</small></div>
    <div class="queueRow queueHeader"><span>队伍</span><span>搜索</span><span>建档</span><span>二轮</span><span>三轮</span><span>终审</span></div>
    ${n?`<div class="queueRow queueTotal"><span>合计</span>${totals.map(v=>`<b>${v}</b>`).join('')}</div>${lines}`:'<p class="empty">当前没有主榜或手法搜索在运行。</p>'}`;
}

function queueSummary(state,scope){
  const list=state.rows.filter(t=>inQueue(t,scope));
  const n=list.reduce((s,t)=>s+t.n,0);
  const done=list.reduce((s,t)=>s+t.main.reduce((a,b)=>a+b,0),0);
  return scope==='active'?list.length+' 队在算':fmt(done)+' / '+fmt(n*4)+' 次主榜复测';
}
function openQueue(scope){
  const state=workState();
  if(!state)return;
  workFilter=scope;queueMode=scope==='nicole'&&state.charge?'depth':'progress';queueGold=S.gold??12;
  const filters=[['all','全部队伍'],['active','计算中'],['nicole','烟绯 × 尼可'],['xiao','魈']];
  for(const t of state.rows)if(!filters.some(([k])=>k===t.role))filters.push([t.role,nameOf(t.role)]);
  const summary=queueSummary(state,scope);
  dialog('服务器进度',`<div class="queueBox"><div class="split"><b id="workOverall">${summary}</b>
     <label class="mode"><select id="workPick" aria-label="按角色查看进度">${filters.map(([k,v])=>`<option value="${safe(k)}" ${scope===k?'selected':''}>${safe(v)}</option>`).join('')}</select>${icon('down',13)}</label></div>
    <p class="note">每档四轮主榜复测，依次为 128、256、512、1,024 场。搜索独立进行。点队伍查看配装。</p>
    <div id="workList">${queueTable(state,scope)}</div></div>`,true);
}
function refreshWork(force=false){
  if(typeof fourStudy!=='undefined')fourStudy.syncFeed();
  const state=workState(), top=$('#workbar'), card=$('#workAside');
  if(top)top.hidden=!state||!(S.view==='runs'||scoutPage&&S.view==='board');
  if(!state)return;
  if(top&&!top.hidden&&!top.matches(':active')&&(!top.contains(document.activeElement)||!document.activeElement?.matches(':focus-visible'))){
    top.innerHTML=workOverview(state);
  }
  const journal=$('#workNow');
  if(journal&&!journal.matches(':active')){
    const html=currentStudy(state);
    journal.hidden=!html;
    journal.innerHTML=html;
  }
  if(card&&!card.matches(':active')){
    card.hidden=false;card.innerHTML=workAside(state);
  }
  const list=$('#workList');
  if(list&&$('#modal').open&&(force||!list.matches(':active')&&document.activeElement?.id!=='workGold')){
    const prev=document.activeElement?.dataset?.result;
    const restore=document.activeElement?.id==='workGold';
    const prevButton=document.activeElement?.dataset?.workMode;
    $('#workOverall').textContent=queueSummary(state,workFilter);
    const text=queueTable(state,workFilter);
    if(list.renderedValue===text)return;
    const recentOpen=$('#recentGold')?.open,sinceOpen=$('#workList .sinceBook')?.open;
    list.innerHTML=text;
    if(recentOpen&&$('#recentGold'))$('#recentGold').open=true;
    if(sinceOpen===false&&$('#workList .sinceBook'))$('#workList .sinceBook').open=false;
    list.renderedValue=text;
    if(restore)$('#workGold')?.focus({preventScroll:true});
    if(prevButton)$$('#workList [data-work-mode]').find(t=>t.dataset.workMode===prevButton)?.focus({preventScroll:true});
    if(prev)$$('#workList [data-result]').find(b=>b.dataset.result===prev)?.focus({preventScroll:true});
  }
}
async function readWork(force=false){
  if(fieldEdition||classic||workBusy||!force&&Date.now()-workStamp<15500)return;
  workBusy=true;
  workStamp=Date.now();
  try {
    const data=await getJSON('work',workStamp);
    if(data.v!==1||!Array.isArray(data.roster)||!Array.isArray(data.rows)||!Array.isArray(data.active)||
       !Array.isArray(data.checks)||data.rows.length!==data.roster.length||!Number.isInteger(data.ts))return;
    const state=workState(data);
    if(!state||state.rows.reduce((n,t)=>n+t.n,0)!==state.n||state.ts<(workload?.ts||0))return;
    workload=data;
    saveSampling(data,state);
    if(typeof partyFrontier!=='undefined')partyFrontier.refresh(state);
    if(typeof fourStudy!=='undefined'){fourStudy.refresh();fourStudy.preload(fourStudy.current())}
    drawHero();drawDigest();refreshWork();
    if(openWork&&!$('#modal').open&&['nicole','xiao','yanfei','all','active'].includes(openWork)){
      const key=openWork;openWork=null;useEntry('training');openQueue(key);
      if(openPanel&&['depth','price'].includes(openPanel)&&key==='nicole'){
        if(openPanel==='price'||state.charge){queueMode=openPanel;switchPrice()}
        useEntry('panel');openPanel=null;
      }
    }
  }catch{/* A missing diagnostic never blocks the leaderboard. */}
  finally{workBusy=false}
}

function recentResults(rows){
  const head=rows[0];
  const time=head?stamp(head[8]).slice(0,5):'';
  return rows.map((p,i)=>{
    const title=safe(teams[p[9]]?.title);
    const split=i>0&&rows[i-1][8]>=pulse.start&&p[8]<pulse.start;
    const day=stamp(p[8]).slice(0,5);
    const released=(i===0||split||day!==stamp(rows[i-1][8]).slice(0,5))?
      `<div class="releaseGroup">${day===time?'最近发布':day}${p[8]<pulse.start?' · 早于本批':''}</div>`:'';
    const metric=p[10]!=null&&p[3]!=null&&!p[11]?p[3]>p[10]?'gain':p[3]<-p[10]?'loss':'':'';
    const change=metric&&p[2]>0?`<small class="${metric}">${compactDelta(p[1]-p[2],p[2])}</small>`:'';
    return `${released}<button class="recentRow" data-team="${safe(p[9])}" data-g="${p[0]}" data-released="${p[5]}">${avatar(teams[p[9]]?.names[0]||chosen().names[0],35)}
      <span><b>${title} · ${p[0]} 金</b><small>${stamp(p[8])} · ${safe(stageName(p[5]))}</small></span>
      <strong>${fmt(p[1])}${change}</strong>${icon('right',14)}</button>`;
  }).join('')||'<div class="empty">等待首个结果…</div>';
}
function runs() {
  if(fieldEdition)return fieldRuns();
  const [type]=status(), count=pulse.counts[pulse.phase], actual=type==='ok';
  const recent=pulse.recent||[];
  const exploring=!workload&&actual?pulse.exploring||[]:[];
  const progress=index.meta.phases.map((step,i)=>{
    const n=pulse.counts[i]||0;
    return `<div><span><b>${i+1} · ${safe(step.label)}</b><small>${step.verify} 场</small></span><span class="track"><i style="width:${pct(n/pulse.total)}"></i></span><strong>${n} / ${pulse.total}</strong></div>`;
  }).join('');
  const extraPulse='<article class="panel pad" id="workNow" hidden></article>';
  return `<div class="runLayout"><div>
    ${actual?'':extraPulse}
    <article class="panel pad runPanel"><div class="split"><h2>主榜计算心跳</h2><span class="pulse-status"></span></div>
      <div class="runKPI"><span><small>主榜计算场次</small><b>${fmt(pulse.samples)}</b></span><span><small>方案评估</small><b>${fmt(pulse.trials)}</b></span>
      <span><small>近期场次 / 秒</small><b>${actual?fmt(pulse.rate):'—'}</b></span><span><small>本次用时</small><b>${elapsed(pulse.elapsed)}</b></span></div>
      <div class="history">${pulseLine(760,72)}</div>
      <div class="split note"><span>最近 ${Math.max(0,pulse.ts-(pulse.history[0]?.[0]||pulse.ts))} 秒吞吐量 · 每 4 秒采样</span><span>更新于 ${stamp(pulse.ts)}</span></div>
      ${pulse.workers.length||exploring.length?`<div class="workerGrid">${[...pulse.workers,...exploring.map(w=>({...w,extra:true}))].map(w=>`<button class="worker" data-team="${w.team}" data-g="${w.gold}">
        <span class="split"><b>${w.extra?'搜索':'节点'} ${pad(w.id)}</b><span class="tag">${actual?steps[w.step]:'最近记录'}</span></span>
        <strong>${safe(teams[w.team]?.title)} · ${w.gold} 金</strong>
        <small>该档 ${fmt(w.samples)} 场 · ${fmt(w.trials)} 次评估</small>
        <small>最近活动 ${stamp(w.updated).slice(-8)}</small></button>`).join('')}</div>`:
        `<div class="callout">${type==='done'?'本批主榜已完成。手法搜索与模型训练单独统计，进度见下方。':'当前没有活跃任务。'}</div>`}
       ${pulse.prescreenSamples||pulse.discoverySamples?`<div class="prescreen">动作搜索已合入 <b>${fmt(pulse.discoverySamples||0)} 场</b>，粗筛与复选另有 <b>${fmt(pulse.prescreenSamples||0)} 场</b>。相同批次只记一次，正式复测由服务器独立完成。</div>`:''}
      <p class="note">服务器${actual?'正以':'本次采用'}低优先级${actual?'运行':'执行'} ${pulse.lanes||2} 路主榜计算。${actual&&pulse.exploring?.length?'另有后台手法搜索，候选合入后计数。':''}评估数包含复选和对照，不等同于不同配置数。累计 ${pulse.errors} 次无效计算。</p>
    </article>
    ${actual?extraPulse:''}
    <article class="panel pad" id="workAside" hidden></article>
    <article class="panel pad"><div class="split"><h2>逐金覆盖</h2><span class="small">${safe(stageName(pulse.phase))} · ${pct(count/pulse.total)}</span></div>
      <div class="stages">${progress}</div><p class="note">每完成一个预算点就更新曲线。复测为锁定方案后的独立模拟，每个点均保留实际样本量。</p>
      <div id="runResearch"></div>
    </article></div>
    <article class="panel pad recent"><div class="split"><h2>主榜最新结果</h2><span class="small">北京时间</span></div>
      <p class="latestNote">下方是已发布的主榜成绩。正在计算的队伍以心跳为准。</p>
      ${recentResults(recent)}
    </article></div>`;
}
function rules() {
  dialog('计算规则',`<div class="ruleIntro"><b>启玄预览 · ${safe(index.meta.version)}</b> <span>单目标 · 等级 100 · 全抗 10%</span></div>
    <h3>一金怎么算</h3>
    <p>限定五星角色入队算 1 金，每增加一命加 1 金。${index.meta.freeC1?.length?`<b>闲云、申鹤、神里绫华、甘雨、魈、胡桃的一命免费。</b>这六人零命和一命均算 1 金，二命 2 金，满命 6 金。`:''}限定五星武器精几算几金。四星与常驻五星角色均免费满命，四星武器精五、常驻五星武器精一免费。武器 90 级，基础天赋均为 10 / 10 / 10。</p>
    <p>每队从可行最低投入逐金算到限定角色满命、四把限定武器精五。各档可以重配，未要求按上档购买。恰好花完时，换走西风武器或改变循环都可能令 DPS 降低。预算内最高则沿用不超过预算、在所选场景中表现最好的实测点，并标出实际投入。</p>
    ${!classic?'<h3>同金方案</h3><p>每档在复选后锁定主案和备选，优先保留金数分配不同的组合。最低、最高等分配受限的档位也会比较换武器的方案。方案按钮上的百分比直接比较各自全部复测的均值。展开备选下方的同种子对照，可查看相同样本数的差值与约 95% 区间半宽。两者可能因抽样波动而方向相反。备选偶尔会领先，仍然保留复选时锁定的主案。曲线、排行和回访记录统一使用主案成绩。</p>':''}
    <p><a class="textbtn" href="${classic||fieldEdition?'/':'/?edition=classic'}">${classic||fieldEdition?'返回各队伍看板':'查阅原计费榜（42 队）'} ${icon('right',14)}</a>　各榜单独立计算和保存回访记录。</p>
    <h3>等级与圣遗物</h3>
    <div class="milestones"><span><b>8 金起</b>1 人可升 100 级</span><span><b>12 金起</b>词条上限放宽</span><span><b>16 金起</b>全队可升 100 级</span></div>
    <div class="scroll"><table><thead><tr><th>有效属性数</th><th>12 金前</th><th>12 金起</th></tr></thead><tbody>
      <tr><td>1 种</td><td colspan="2">与沙杯冠主属性冲突 ≤ 8，否则 ≤ 14</td></tr>
      <tr><td>2 种</td><td colspan="2">总数 ≤ 20，单属性 ≤ 10</td></tr>
      <tr><td>3 种</td><td>≤ 32</td><td>≤ 36</td></tr>
      <tr><td>4 种</td><td>≤ 34</td><td>≤ 38</td></tr>
      <tr><td>5 种</td><td>≤ 36</td><td>≤ 40</td></tr>
      <tr><td>双暴合计（3–5 种）</td><td>≤ 24</td><td>≤ 28</td></tr></tbody></table></div>
    <p>四种、五种有效属性时，任意三种仍遵守三种上限，任意四种仍遵守四种上限。只统计实际分配的有效副词条，按平均档位计算。逐件校验每件 4 种副属性、共 9 条、单项最多 6 条并排除与主属性重叠。</p>
    <h3>战斗与取样</h3>
    <p>同一单目标持续 120 秒。满能量开局，开启命中停顿，换人延迟 12 帧。敌人每 6 秒掉 1 颗无元素微粒，前台获得 2 点基础能量，后台各 1.2 点，再乘各自的充能效率。计时结束前共收到 19 次。无额外伤害阈值掉球。</p>
    <p>计算器在候选武器、命座、等级、套装、词条和动作之间搜索，粗筛后重新选拔，再用独立种子复测。所有曲线点都来自实际模拟。${fieldEdition?'':'相近时优先稳定触发关键反应。'}区间采用均值 ± 1.96 倍标准误，仅衡量抽样波动，无法保证全局最优。</p>
    ${fieldEdition?`<h3>${liyueEdition?'站场角色判定':'主 C 判定'}</h3>
    <p>队伍第一人在 120 秒内平均站场至少 32.4 秒，且比每位队友长。${liyueEdition?'平均每场至少执行 4 次普攻、重击、瞄准或下落输入，允许队友的个人伤害更高。':'平均每场至少执行 4 次普攻或重击，个人伤害全队最高。'}每位成员平均至少使用 2 次战技或爆发。个人 DPS 按该角色名下伤害除以全程 120 秒计算，含离场伤害。</p>
    <p>${fieldCoverage(index.meta)} 排除没有统一计费的旅行者和埃洛伊。手选阵容、旧榜配装和分段循环进入复选，全部在当前引擎重算。队伍类型按 4 金反应记录标注。${index.specialists?'“主案个人 DPS”在团队优先的主案里比较个人伤害。“个人优先配装”另按本人输出搜索，在复测前每人每金选一套。':''}</p>
    ${liyueEdition?`<h3>启玄与联动队</h3>
    <p>本榜包含 12 名启玄角色和两名配队对照角色神里绫华、达妮卡。小合仪要求至少两名启玄角色且同时具备洞阴、显阳。大合仪还要两名不同角色在 8 秒内用战技或爆发，持续 30 秒，触发间隔 18 秒。详见“伤害与反应”中的实际覆盖率。</p>
    <p>本轮按 7.3.52 预览计算。重云、申鹤加入启玄，申鹤小合仪下的冰翎也可由启玄水伤触发。钟离的天星随璃月队友人数提高生命倍率。胡桃一命前三次重击改为三层蝶影满层，魈二命可由在场损失生命触发。旧榜保留原版本。</p>
    <p>重云重击帧参考诺艾尔。钟离二命的两根岩脊按同一帧、同一陨落点生成。甘雨巨大冰棱间隔、萍末与青枰的部分动作帧和产球仍含估算。</p>
    <p>刻晴、烟绯、重云、青枰站场可覆盖 0 至 41 金。享有一命减免的限定站场角色最多 47 金，其余限定站场角色最多 48 金。每个固定阵容有自己的起步价和满配价。</p>`:''}
    <h3>录帧与假设</h3>
    <p>启玄开启。参考<a class="textbtn" href="https://www.bilibili.com/video/BV1txKd6sEig" target="_blank" rel="noopener">桑多涅录帧</a>与<a class="textbtn" href="https://www.bilibili.com/video/BV1hUuo6uE3i" target="_blank" rel="noopener">奥黛塔录帧</a>。这两人使用 community_frames 路径。桑多涅长重击后段、过载附着计时、奥黛塔延后接 E 和薇丝纳未武装动作仍有估算。赛诺不使用步行取消。莱欧斯利部分增益快照时点仍待实测。</p>
    <p>米提亚开炉、安娜和达妮卡的战技各产 5 球，瓦列里战技产 3 球，按各自技能的产球冷却计算。萍末与青枰采用 4 球，延迟 100 帧。薇丝纳只转换冰扩散。米提亚的信标优先于常规棱晶。新榜修订了动作帧数和星反应，与历史榜存在版本差异。</p>`:`
    <h3>预览假设</h3>
    <p>启玄默认开启。萍末、青枰、安娜丝塔夏和达妮卡按普通战技首次命中产 4 球、延迟 100 帧拾取估算。米提亚开炉和瓦列里战技按模块默认的 5 球和 3 球计算。特殊战技按各自模块处理。交叉复核以相同种子测试 5 球和多组站场手法，见“伤害与反应”。甘雨单冰巨大冰棱间隔按 108 帧估计。新角色帧数、附着规则和未实测倍率仍有不确定性。莲花、棋子分别代指萍末、青枰。预览长柄 13518 的脚本名为 carpio，金滕之镗（13519）的脚本名为 jiegui。</p>
    `}<p class="note">引擎 SHA-256 <code>${safe(index.meta.engine)}</code></p>`,true);
}


// Visit snapshots stay on this browser. A page keeps its opening baseline
// while live updates arrive. A background tab never marks unseen data read.
const VISIT_KEY='kirara.visit.120s.drop6.'+(fieldEdition?edition+'.v1':classic?'v1':'c1.v2');
let previousVisit=null, cachedVisit=null, visitReady=false, localBlocked=false, awayAt=0;
let changeLog=null, fetchingLog=false, logError=false, logReadAt=0, logTimer;
let changeRange='visit', changeKind='all', changeSort='gain', changeQuery='', changeGold='all';
let expanded=new Set(), hiddenDigest=false;
const shortClock=t=>stamp(t).slice(0,-3);
const signed=v=>sign(Math.round(v))+fmt(v);
function readVisit(){
  try{
    const o=JSON.parse(localStorage.getItem(VISIT_KEY));
    if(o?.space===index.meta.seedSpace&&o?.start===index.begin&&o.points&&typeof o.points==='object'&&Number.isFinite(o.at))return o;
  }catch{localBlocked=true}
  return null;
}
function initVisit(){
  if(visitReady)return;
  previousVisit=readVisit();
  if(previousVisit?.rev>index.rev)previousVisit=null;
  visitReady=true;
}
function remember(){
  if(!index||!pulse||document.hidden||offline||!visitReady)return;
  const at=Math.max(pulse.ts,...index.teams.flatMap(t=>t.points.map(p=>p[8])));
  // Keep the publication boundary separate. Training can run for hours
  // while the board revision and its latest timestamp stay unchanged.
  const viewed=now();
  if(cachedVisit&&cachedVisit.rev===index.rev&&at-cachedVisit.at<30&&viewed-cachedVisit.viewed<30)return;
  const points={};
  for(const t of index.teams)for(const p of t.points)
    points[t.id+'-'+p[0]]=[p[8],p[1],p[4],p[5],p[12]];
  cachedVisit={space:index.meta.seedSpace,start:index.begin,rev:index.rev,at,viewed,points};
  try{
    const existing=readVisit();
    cachedVisit.ranges=keepSpans(previousVisit,cachedVisit,existing);
    if(!existing||existing.rev<index.rev||existing.rev===index.rev&&(existing.at<at||existing.at===at&&viewed>(existing.viewed||0)))
      localStorage.setItem(VISIT_KEY,JSON.stringify(cachedVisit));
  }catch{localBlocked=true}
}
function returnVisit(){
  if(awayAt && Date.now()-awayAt>=30000 && visitReady){
    previousVisit=readVisit()||cachedVisit||previousVisit;
    seqBaseline=previousSampling()||seqBaseline;
    if(typeof fourStudy!=='undefined')fourStudy.revisit();
    hiddenDigest=false;
  }
  awayAt=0;
  sync(true);
}
function dataKey(t,p){return t.id+'-'+p[0]}
// A comparison range snapshots both endpoints. Later rounds must not change
// the values, the significance label or the drill-down for a past range.
const timeWindows=['visit','1','6','24','all'];
function phaseWindow(key){
  const m=/^r([012])([123])$/.exec(key);
  return m&&+m[1]<+m[2]?[+m[1],+m[2]]:null;
}
// Absolute intervals refer to publication times in China Standard Time.
// A blank end follows new results. A fixed end restores the plans as published.
function timeSpan(key){
  const m=/^t([1-3]\d{9})(?:-([1-3]\d{9}))?$/.exec(key);
  if(!m||m[2]&&+m[2]<+m[1])return null;
  return [+m[1],m[2]?+m[2]:null];
}
function inputMoment(sec){
  return new Date((sec+28800)*1000).toISOString().slice(0,16);
}
function readMoment(value){
  if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value))return null;
  const sec=Date.parse(value+':00+08:00')/1000;
  return Number.isFinite(sec)&&inputMoment(sec)===value?sec:null;
}
function spanTitle(pair){
  const [first,last]=pair;
  const a=stamp(first);
  if(last===null)return a+' 至今';
  const b=stamp(last);
  return a+' 至 '+(a.slice(0,5)===b.slice(0,5)?b.slice(6):b);
}
function recentSpans(visit){
  if(!Array.isArray(visit?.ranges))return [];
  return visit.ranges.filter(key=>{
    const span=typeof key==='string'&&timeSpan(key);
    return span&&span[1]!==null&&span[0]>=index.begin&&span[1]<=visit.at;
  }).slice(0,4);
}
function keepSpans(before,after,other){
  const ranges=[...recentSpans(before),...recentSpans(other)];
  if(before&&before.at<after.at&&Object.entries(after.points).some(([key,p])=>
      p[0]>before.at&&p[3]>(before.points[key]?.[3]??-1))){
    const start=before.at+1;
    const k='t'+start+'-'+after.at;
    if(timeSpan(k))ranges.push(k);
  }
  // Several heartbeats during a single visit extend one record.
  const newest=new Map();
  for(const key of ranges){
    const [a,b]=timeSpan(key);
    newest.set(a,Math.max(b,newest.get(a)||0));
  }
  return [...newest].sort((a,b)=>b[0]-a[0]).slice(0,4).map(([a,b])=>'t'+a+'-'+b);
}
function openPeriod(){
  const [a,b]=timeSpan(changeRange)||[Math.max(index.begin,previousVisit?.at||pulse.ts-21600),null];
  const history=recentSpans(cachedVisit||previousVisit);
  dialog('按时间回看',`<div class="pickTime">
    <p>按北京时间，与开始前的成绩对比。起止时间所在的整分钟都计入。</p>
    <label>开始时间<input id="sinceTime" type="datetime-local" required value="${inputMoment(a)}"></label>
    <label>结束时间 <span>留空可跟随最新结果</span><input id="untilTime" type="datetime-local" value="${b===null?'':inputMoment(b)}"></label>
    <div id="periodError" role="alert" hidden></div>
    <button class="btn primary" data-act="applyPeriod">查看这段时间的变化</button>
    ${history.length?`<h3>这台设备最近看过的时段</h3>${history.map(key=>`<button class="periodRow" data-period="${key}">${spanTitle(timeSpan(key))}${icon('right',15)}</button>`).join('')}`:''}
  </div>`);
}
function applyPeriod(key){
  if(!key){
    const a=readMoment($('#sinceTime').value),raw=$('#untilTime').value;
    const b=readMoment(raw);
    const problem=$('#periodError');
    key='t'+a+(raw?'-'+(b+59):'');
    if(!a||raw&&!b||!timeSpan(key)||a>now()){
      problem.hidden=false;
      problem.textContent=!a||raw&&!b?'请选择有效的日期和时间。':b!==null&&b<a?'结束时间不能早于开始时间。':
        a>now()?'开始时间不能晚于现在。':'请检查日期范围。';
      return;
    }
  }
  if(!timeSpan(key))return;
  $('#modal').close();
  changeRange=key;
  if(changeKind==='down')changeKind='all';
  storeHash(true);
  updateChanges();
}
function windowChoices(){
  const keys=[];
  for(let to=1;to<phaseTitle.length;to++){
    if(!pulse.counts?.[to])continue;
    for(let from=to-1;from>=0;from--)keys.push('r'+from+to);
  }
  if(phaseWindow(changeRange)&&!keys.includes(changeRange))keys.push(changeRange);
  const make=r=>`<option value="${r}" ${r===changeRange?'selected':''}>${rangeLabel(r)}</option>`;
  const custom=timeSpan(changeRange)?make(changeRange):'';
  return timeWindows.map(make).join('')+custom+(keys.length?
    `<optgroup label="按轮次比较">${keys.map(make).join('')}</optgroup>`:'');
}
function pointFromHistory(g,hist,phase){
  const r=hist[phase];
  if(!r||r[3]!==phase||phase>0&&hist[phase-1]?.[3]!==phase-1)return null;
  return [g,r[1],hist[phase-1]?.[1]??null,r[5],r[2],phase,index.meta.phases[phase].verify,
          null,r[0],r[6],r[4],r[7],r[8]];
}
function changeMedian(rows){
  const data=rows.map(r=>r.percent).filter(Number.isFinite).sort((a,b)=>a-b);
  const n=data.length;
  return n?(data[(n-1)>>1]+data[n>>1])/2:null;
}
function changeKindLabel(k){
  return {gain:'提升',pending:'待核对',new:'新档',down:'下降',repeat:'同案复测',flat:'波动内'}[k];
}
function rangeLabel(range){
  const pair=phaseWindow(range);
  if(pair)return pair.map(i=>phaseTitle[i]).join(' → ');
  if(timeSpan(range))return '自选时段';
  if(range==='visit')return previousVisit?'自上次访问以来':'最近计算';
  return range==='all'?'自首次建档以来':'最近 '+range+' 小时';
}
function baselineLabel(range) {
  if(phaseWindow(range))return '仅比较两轮均已出分的金档';
  if(timeSpan(range))return spanTitle(timeSpan(range));
  if(range==='visit'&&previousVisit)return shortClock(previousVisit.viewed||previousVisit.at)+' 至今';
  if(range==='visit')return '首次查看 · 对比上次发布';
  if(range==='all')return '首次结果与最新成绩对比';
  return shortClock(now()-Number(range)*3600)+' 至今';
}
function compactDelta(n,base){return base>0?(n>0?'+':'')+(n/base*100).toFixed(2)+'%':'—'}
function historyRow(p){
  if(p.length<13 && p[5]!==0)return null;
  return [p[8],p[1],p[4],p[5],p[10],p[3],p[9],p[11],p[12]];
}
function addHistory(recent,newRevision){
  // New heartbeats carry all measurements for the increment. No need to
  // redownload thousands of historical records as each point arrives.
  if(!changeLog||changeLog.rev!==revision)return;
  for(const row of recent){
    const key=row[9]+'-'+row[0];
    const trail=changeLog.byKey.get(key)||[];
    const last=historyRow([...row.slice(0,9),...row.slice(10)]);
    if(!last || trail.length!==last[3])return;
    changeLog.byKey.set(key,[...trail,last]);
  }
  changeLog.rev=newRevision;
}
function latestHistory(key,p){
  const trail=changeLog?.byKey.get(key);
  if(trail?.at(-1)?.[0]===p[8] && trail.at(-1)[3]===p[5])return trail;
  if(p[5]===0)return [historyRow(p)];
  return null;
}
function changes(range='visit',filter=false,scope=null){
  const span=timeSpan(range);
  const group=[], since=span?span[0]:range==='all'?0:range==='visit'?previousVisit?.at||0:now()-Number(range)*3600;
  const rounds=phaseWindow(range);
  const hasVisit=range==='visit'&&!!previousVisit;
  let gains=0, news=0, updated=0, gainTeams=0, total=0;
  for(const t of index.teams){
    if(scope&&!scope.includes(t.id)||filter&&!matches(t,changeQuery))continue;
    const rows=[];
    for(const current of t.points){
      if(filter&&changeGold!=='all'&&current[0]!==+changeGold)continue;
      const key=dataKey(t,current), hist=latestHistory(key,current);
      let p=current,base=null,same=false,test=null,fresh=false;
      if(rounds){
        if(!hist||!hist[rounds[0]]||hist[rounds[0]][3]!==rounds[0])continue;
        p=pointFromHistory(current[0],hist,rounds[1]);
        if(!p)continue;
        base=hist[rounds[0]];
      }else if(hasVisit){
        base=previousVisit.points[key]||null;
        if(base&&p[8]<=base[0]&&p[5]<=base[3])continue;
      }else if(range==='visit'){
        if(Number.isFinite(p[2]))base=[null,p[2],null,p[5]-1];
      }else{
        if(p[8]<since)continue;
        if(!hist)continue;
        if(span&&span[1]!==null){
          const end=[...hist].reverse().find(row=>row[0]<=span[1]);
          if(!end||end[0]<since)continue;
          p=pointFromHistory(current[0],hist,end[3]);
          if(!p)continue;
        }
        if(range==='all')base=hist.length>1?hist[0]:null;
        else base=[...hist].reverse().find(row=>row[0]<since)||null;
      }
      if(base && !Number.isFinite(base[1]))base=null;
      // A new gold tier can be both introduced and improved while the
      // visitor is away. Compare to its first result in that case.
      if(!base){
        fresh=true;
        if(p[5]>0&&hist?.length>1)base=hist[0];
      }
      const value=p[1], diff=base?value-base[1]:null;
      const last=hist?.[p[5]]||historyRow(p);
      const baseID=(hasVisit&&!fresh?base?.[4]:base?.[8])||hist?.find(r=>r[3]===base?.[3])?.[8];
      const equalID=baseID&&last?.[8]&&baseID===last[8];
      if(base&&p[5]===base[3]+1){
        same=equalID||last?.[4]===true||(!last&&p[2]!==null&&p[3]===null);
        if(last&&Number.isFinite(last[5])&&Number.isFinite(last[6]))test=[last[5],last[6]];
      }else if(base){
        same=equalID||hist?.filter(x=>x[3]>base[3]&&x[3]<=p[5]).every(x=>x[4]===true)||false;
      }
      // Require change beyond the 95% half-width when both measurements
      // are known. Keep every signed movement in the expanded detail.
      const half=base&&typeof base[2]==='number'?Math.hypot(p[4],base[2]):null;
      const adjacent=base&&p[5]===base[3]+1;
      const confirmed=test?test[0]-test[1]>0:!adjacent&&half!=null&&(hist||baseID&&last?.[8])?diff>half:null;
      const gain=diff>0&&!same&&confirmed===true;
      const lost=test?test[0]+test[1]<0:half!=null&&diff<-half;
      const kind=!base?'new':same?'repeat':gain?'gain':confirmed===null?'pending':diff<0&&lost?'down':'flat';
      const item={t,p,base,diff,kind,fresh,test,confirmed,rounds,fixedEnd:!!rounds||!!span?.[1],percent:base?diff/base[1]:null};
      if(filter&&changeKind!=='all'&&!(changeKind==='new'?fresh:changeKind==='other'?
         (rounds?['flat','repeat','pending']:['down','flat','repeat','pending']).includes(kind):kind===changeKind))continue;
      rows.push(item);
      total++;
      if(gain)gains++;
      if(fresh)news++;
      else updated++;
    }
    if(!rows.length)continue;
    const improved=rows.filter(x=>x.kind==='gain');
    if(improved.length)gainTeams++;
    const prop=filter&&changeSort==='percent'?'percent':'diff';
    const top=improved.sort((a,b)=>b[prop]-a[prop])[0];
    const newest=rows.reduce((a,b)=>b.p[8]>a.p[8]?b:a);
    const leader=top||newest;
    const fresh=rows.filter(x=>x.fresh).length;
    group.push({t,rows,improved,top,leader,newest,fresh});
  }
  const sorting=filter?changeSort:'gain';
  group.sort((a,b)=>sorting==='recent'?b.newest.p[8]-a.newest.p[8]:
             sorting==='count'?b.rows.length-a.rows.length:
             sorting==='percent'?(b.top?.percent??0)-(a.top?.percent??0)||b.newest.p[8]-a.newest.p[8]:
             ((b.top?.diff??0)-(a.top?.diff??0))||b.newest.p[8]-a.newest.p[8]);
  return {group,gains,news,updated,gainTeams,total};
}
function drawDigest(){
  const panel=$('#digest');
  panel.hidden=fieldEdition||hiddenDigest||S.view!=='board'||!previousVisit&&!scoutPage;
  if(panel.hidden)return;
  const active=previousVisit?null:currentFocus(workState());
  const scoped=active?.key==='nicole';
  const {group,gains,news,updated,total}=changes('visit',false,scoped?active.ids:null);
  const lead=group[0]?.leader;
  const names=group.slice(0,3).map(g=>g.t.title.replace(' · ','')).join('、');
  const last=previousVisit?shortClock(previousVisit.viewed||previousVisit.at):scoped?'烟绯 × 尼可':'全部队伍';
  const revisit=recentSpans(previousVisit)[0];
  const line=total?`<span><b>${group.length}</b> 队</span><span><b>${news}</b> 新档</span><span><b>${updated}</b> 复测</span><span class="gain"><b>${gains}</b> 提升</span>`:
      `<span>主榜暂无更新，${revisit?'回看上个时段':'查看本轮历史'}</span>`;
  const summary=lead?(lead.kind==='gain'?
    `<strong>${safe(lead.t.title)} · ${lead.p[0]} 金</strong><span class="gain">${signed(lead.diff)} DPS　${compactDelta(lead.diff,lead.base[1])}</span>`:
    `<span>${safe(names)}${group.length>3?'等':''}</span><small>${stamp(group[0].newest.p[8]).slice(-8)}</small>`):'';
  panel.classList.toggle('noVisit',!previousVisit||!total);
  panel.innerHTML=`<button class="digestBody" data-view="changes" data-range="${total?'visit':revisit||'all'}" ${scoped?'data-topic="nicole"':''}>
    <span class="digestHead"><i>${icon('rise',18)}</i><b>${previousVisit?'主榜 · 上次访问':'主榜 · 最近一轮'}</b><small>${last}</small></span>
    <span class="digestCounts">${line}</span>
    ${summary?`<span class="digestTop">${summary}</span>`:''}
    <span class="digestGo">${scoped?'七队动态':'全部动态'} ${icon('right',14)}</span></button>`;
}
function changeFile(group){
  const rows=[['队名','实际金数','原轮次','本轮次','原 DPS','本轮 DPS','均值差','相对变化','结论','新增金档','同种子差值','配对 95% 半宽','验证场数','发布时间（北京时间）','查看详情']];
  for(const team of group){
    for(const x of [...team.rows].sort((a,b)=>a.p[0]-b.p[0])){
      const {p,t,base,diff,test,kind,percent,fresh}=x;
      const pair=base?'&from='+base[3]+'&to='+p[5]:'';
      const link=home()+'#view=board&team='+t.id+'&g='+p[0]+(p[5]<3?'&phase='+p[5]:'')+pair;
      rows.push([t.title,p[0],base?phaseTitle[base[3]]:'',phaseTitle[p[5]],base?.[1]??'',p[1],
        diff==null?'':diff.toFixed(3),percent==null?'':(100*percent).toFixed(3)+'%',
        changeKindLabel(kind),fresh?'是':'否',test?.[0]??'',test?.[1]??'',p[6],stamp(p[8]),link]);
    }
  }
  return '\uFEFF'+rows.map(row=>row.map(v=>`"${String(v).replaceAll('"','""')}"`).join(',')).join('\r\n');
}
function exportChanges(){
  if((changeRange!=='visit'||needsHistory())&&changeLog?.rev!==revision){
    msg('请等待历史记录同步后再下载');readLog();return;
  }
  const {group}=changes(changeRange,true);
  if(!group.length){msg('当前没有匹配的更新');return}
  saveFile('kirara-changes-'+changeRange+'-'+pulse.ts+'.csv',changeFile(group),'text/csv');
}
function rowTag(x){
  const label=changeKindLabel(x.kind);
  return `<span class="deltaBadge ${x.kind}">${label}</span>`;
}
function changeLine(x){
  const {p,t,base,diff,test}=x;
  return `<button class="changeLine" data-team="${t.id}" data-g="${p[0]}" ${base?`data-from="${base[3]}"`:''} ${x.fixedEnd?`data-to="${p[5]}"`:''}>
    <span><b>${p[0]} 金</b> ${rowTag(x)}<small>${x.fresh&&base?'新档 · ':''}${shortClock(p[8])}</small></span>
    <span class="changeValue"><b>${base?fmt(base[1])+' → ':''}${fmt(p[1])}</b>
    ${base?`<small class="${x.kind==='gain'?'gain':x.kind==='down'?'loss':''}">${signed(diff)} DPS（${compactDelta(diff,base[1])}）</small>`:`<small>${p[6]} 场 · ± ${fmt(p[4])}</small>`}
    ${test?`<small>同种子 ${signed(test[0])} ± ${fmt(test[1])}</small>`:''}
    </span>${icon('right',14)}</button>`;
}
function teamChanges(g) {
  const x=g.leader;
  const open=expanded.has(g.t.id);
  const mid=open?changeMedian(g.rows):null;
  const note=mid===null||g.rows.length<2?'':`<div class="groupMid"><span>可比档位涨幅中位数</span><b>${compactDelta(mid,1)}</b></div>`;
  return `<article class="changeCard panel">
    <button class="changeFold" data-expand="${g.t.id}" aria-expanded="${open}">
      ${avatar(g.t.names[0],40)}
      <span><b>${safe(g.t.title)}</b><small>${g.rows.length} 档 · ${g.fresh?'新增 '+g.fresh+' · ':''}提升 ${g.improved.length}</small></span>
      <span class="changeValue">${g.top?
        `<b class="gain">${signed(x.diff)} <em>${compactDelta(x.diff,x.base[1])}</em></b><small>${x.p[0]} 金 · ${changeSort==='percent'?'最大涨幅':'最大提升'}</small>`:
        `<b>${fmt(x.p[1])}</b><small>最近 · ${x.p[0]} 金</small>`}
      </span>${icon('down',17)}
    </button>
    ${open?`<div class="changeDetails">${note}${g.rows.sort((a,b)=>a.p[0]-b.p[0]).map(changeLine).join('')}</div>`:''}
  </article>`;
}

function filterButtons(){
  const special=phaseWindow(changeRange)?{down:'有下降'}:{new:'新金档'};
  return Object.entries({all:'全部',gain:'有提升',...special,other:'其他复测'})
    .map(([k,title])=>`<button data-kind="${k}" aria-pressed="${changeKind===k}">${title}</button>`).join('');
}
function activity(){
  return `<div id="fourUpdates" class="panel" hidden></div>
    <article class="panel pagePanel updatesTop">
    <div class="split"><h2>主榜更新速览</h2><label class="mode"><select id="changeRange" aria-label="统计时间">
    ${windowChoices()}
    </select>${icon('down',14)}</label></div>
    <div id="updateSummary"></div>
    <div class="filterGroup" role="group" aria-label="结果类型">${filterButtons()}</div>
    <div class="updateFind">${findBar(changeQuery,'changeQuery','搜索队伍或角色')}
      <label class="mode"><select id="changeGold" aria-label="筛选金数">${['all',...Array.from({length:lastGold()+1},(_,i)=>String(i))].map(k=>`<option value="${k}" ${k===changeGold?'selected':''}>${k==='all'?'全部金数':k+' 金'}</option>`).join('')}</select>${icon('down',14)}</label>
      <label class="mode"><select id="changeSort" aria-label="更新顺序">${Object.entries({gain:'提升优先',percent:'涨幅优先',recent:'最新在前',count:'档位最多'}).map(([k,title])=>`<option value="${k}" ${k===changeSort?'selected':''}>${title}</option>`).join('')}</select>${icon('down',14)}</label></div>
    <div class="changeTools"><button class="textbtn" data-act="openPeriod">${icon('clock',15)}选时段</button><button class="textbtn" data-act="changeExport" aria-label="导出筛选结果">${icon('download',15)}导出 CSV</button></div>
    <details class="how"><summary>提升如何判定</summary>
    <p>只比较同一队伍、同一实际金档的 120 秒成绩。每档显示新旧均值差和百分比。相邻两轮优先用相同种子对照，跨轮合并两次均值的抽样误差。换方案且均值上升、约 95% 区间高于零才标记提升。同方案的波动另列。</p>
    <p>时间范围按北京时间计算。首次打开默认比较各档最近两次发布。按轮次可固定比较两轮。「选时段」可设起止时间，结束时间之前最后发布的方案会保留在列表里。本浏览器还会按秒记住最近四个有更新的时段。中位数按筛选后有前后成绩的档位等权计算。所选时段内新建又复测的档位，会对比首轮和最新成绩，新档也可以有提升。上次访问的成绩仅保存在本浏览器，换设备、无痕浏览或清理缓存后可用时间筛选回看。</p></details>
    </article>
    <div id="changeRows"></div>`;
}
function updateChanges(keepPosition=false){
  if(!$('#changeRows'))return;
  // On a phone a single expanded team can span several screens. Keep
  // the first visible result in place while fresh data changes the order.
  const anchor=keepPosition&&$$('#changeRows button').find(b=>{
    const r=b.getBoundingClientRect();
    return r.bottom>0&&r.top<innerHeight;
  });
  const rect=anchor&&anchor.getBoundingClientRect(), focusedChange=document.activeElement;
  const logReady=changeLog&&changeLog.rev>=revision;
  if(!logReady&&!logError&&!fetchingLog&&(changeRange!=='visit'||needsHistory()))readLog();
  const fixed=!!phaseWindow(changeRange);
  if(!$('.filterGroup [data-kind='+(fixed?'down':'new')+']'))$('.filterGroup').innerHTML=filterButtons();
  const controls=$$('.filterGroup [data-kind]');
  controls.forEach(b=>b.setAttribute('aria-pressed',b.dataset.kind===changeKind));
  const selector=$('#changeRange');
  const choices=windowChoices();
  if(selector&&selector.dataset.rounds!==choices){
    selector.innerHTML=choices;selector.dataset.rounds=choices;
  }
  const {group,gains,news,total,gainTeams}=changes(changeRange,true);
  const rows=group.flatMap(g=>g.rows);
  const median=changeMedian(rows);
  const declines=rows.filter(r=>r.kind==='down').length;
  const summary=$('#updateSummary');
  summary.innerHTML=`<div class="small">${baselineLabel(changeRange)} · 北京时间</div>
    <div class="updateNumbers"><span><b>${group.length}</b>已算队伍</span><span><b>${total}</b>更新档位</span>
    <span><b class="${fixed&&declines?'loss':''}">${fixed?declines:news}</b>${fixed?'下降档位':'首次出分'}</span><span><b>${gains}</b>提升档位</span></div>
    <p class="note">${logError&&changeRange==='visit'?'<button class="textbtn" data-act="retryLog">部分对照未加载，点此重试</button> ':''}${localBlocked?'此浏览器未保存访问记录，仍可按时间查看。':''}${gainTeams?`${gainTeams} 支队伍有提升。`:''}${median!==null?`可比档位涨幅中位数 <b>${compactDelta(median,1)}</b>。`:''}展开看每档差值，点金档查看配装。</p>`;
  $('#changeRows').innerHTML=(!logReady&&changeRange!=='visit'&&!changeLog)?
     logError?'<div class="empty">未能读取历史记录<button class="btn" data-act="retryLog">重新读取</button></div>':'<div class="loading">正在读取本轮历史…</div>':
     group.map(teamChanges).join('')||`<div class="panel empty">这个范围内还没有匹配的更新<button class="btn" data-act="allHistory">查看本轮全部记录</button></div>`;
  if(anchor){
    const {team,g,expand}=anchor.dataset;
    const next=expand?$(`[data-expand="${expand}"]`):$(`.changeLine[data-team="${team}"][data-g="${g}"]`);
    if(next){
      if(anchor===focusedChange)next.focus({preventScroll:true});
      if(rect.top<40)
        window.scrollBy({top:next.getBoundingClientRect().top-rect.top,behavior:'instant'});
    }
  }
}
function needsHistory(){
  return index.teams.some(t=>t.points.some(p=>{
    if(p[5]===0||latestHistory(dataKey(t,p),p))return false;
    const baseline=previousVisit?.points[dataKey(t,p)];
    if(previousVisit&&!baseline)return true;
    if(previousVisit&&baseline[3]===p[5])return false;
    return p.length<13||baseline&&p[5]>baseline[3]+1&&!baseline[4];
  }));
}
async function readLog(){
  if(fetchingLog)return;
  clearTimeout(logTimer);
  const wait=logReadAt+45000-Date.now();
  if(wait>0&&changeLog&&!logError){
    logTimer=setTimeout(()=>{if(!document.hidden&&changeLog?.rev<revision)readLog()},wait+50);
    return;
  }
  logReadAt=Date.now();
  fetchingLog=true;
  try{
    const rows=await getJSON('changes',revision);
    const byKey=new Map();
    for(const [k,g,...trail] of rows.history)byKey.set(k+'-'+g,trail);
    changeLog={rev:rows.rev,byKey};
    logError=false;
    if(queueMode==='price')refreshWork(true);
    drawDigest();
    updateChanges(true);
  }catch{
    logError=true;updateChanges();
  }finally{fetchingLog=false}
}

function driverBest(driver,g,mode=S.mode,metric=1){
  let best;
  for(const team of index.teams){
    if(team.names[0]!==driver)continue;
    const p=point(team,g,mode,metric);
    if(!p||!Number.isFinite(p[metric]))continue;
    if(!best||p[metric]>best.p[metric]||p[metric]===best.p[metric]&&p[0]<best.p[0])best={team,p};
  }
  return best;
}
const displayLead=k=>({anastasya:'安娜',vesna:'薇丝纳',wriothesley:'莱欧斯利'})[k]||nameOf(k);
function fieldCoverage(m){
  const c=m.coverage||{};
  if(c.exhaustive)return `4 金初筛逐一尝试每位${leadRole}的 ${fmt(c.possible)} 种队友组合，共 ${fmt(c.four)} 队，其中 ${fmt(c.acceptedFour)} 队跑通至少一套配置。`+
    (c.qualifiedFour?`初筛有 ${fmt(c.firstFour)} 队达到${leadRole}条件。计入后续复选记录，累计 ${fmt(c.qualifiedFour)} 队至少一次达标。正式上榜需再通过独立复测。`:'');
  if(c.teams)return `当前版本尝试了 ${fmt(c.teams)} 种含站场标识的阵容，4 金跑通 ${fmt(c.acceptedFour)} 种。`;
  return '本批结果来自有限的阵容、投入和操作搜索。';
}
function specialistBest(driver,g,mode) {
  let choice;
  for(const {team,alt,point:p} of index.specialists?.[driver]||[]){
    if(!teams[team]||teams[team].names[0]!==driver||!Number.isFinite(p[13])||
      (mode==='cap'?p[0]>g:p[0]!==g))continue;
    if(!choice||p[13]>choice.p[13]||p[13]===choice.p[13]&&p[0]<choice.p[0])
      choice={team:teams[team],alt,p};
  }
  return choice;
}
function leadCells(g,drivers,mode,metric,tiles=false,focus=false){
  return drivers.map(k=>{
    const selected=focus?specialistBest(k,g,mode):driverBest(k,g,mode,metric);
    if(!selected){
      const range=index.meta.ranges?.[k];
      const text=range?(g<range[0]?`${range[0]} 金起步`:`最高 ${range[1]} 金`):'暂无';
      return tiles?`<button disabled>${safe(displayLead(k))}<small>${text}</small></button>`:`<td title="${text}">—</td>`;
    }
    const {team:t,p}=selected;
    const name=safe(displayLead(k)),active=chosen()?.names[0]===k;
    const info=`${p[0]} 金 · ${t.names.map(nameOf).join('、')} · 全队 ${fmt(p[1])} · 个人 ${fmt(p[13])}`;
    const attrs=`data-lead="${t.id}" data-driver="${k}" data-g="${g}" data-cost="${p[0]}" data-plan="${selected.alt||0}" data-at="${p[8]}" aria-label="${safe(info)}" title="${safe(info)}"`;
    if(!tiles)return `<td><button ${attrs}><strong>${fmt(p[metric])}</strong>
      <small>${fmt(p[metric===1?13:1])}${p[0]===g?'':' · '+p[0]+'金'}</small></button></td>`;
    return `<button ${attrs} aria-pressed="${active&&t.id===S.team}">
      <span>${avatar(k,24)}<b>${name}</b></span><strong>${fmt(p[1])}</strong>
      <small>个人 ${fmt(p[13])}${g!==p[0]?' · '+p[0]+'金':''}</small></button>`;
  }).join('');
}
function drawLeaders(){
  const host=$('#fieldLeads');
  if(!host||!fieldEdition)return;
  host.hidden=S.view!=='board'&&S.view!=='rank';
  if(host.hidden)return;
  host.innerHTML=`<div class="split"><b>${S.gold} 金 · ${liyueEdition?'各角色站场':'各主 C'}的最高队伍 DPS</b>
    <button data-view="changes" class="textbtn">逐金总览 ${icon('right',14)}</button></div>
    <div class="leadCards${liyueEdition?' expanded':''}">${leadCells(S.gold,index.meta.drivers,S.mode,1,true)}</div>
    ${liyueEdition?'<p class="note">上排数字为队伍 DPS，下排为站场角色的个人 DPS。队友可能贡献更多伤害。</p>':''}`;
  const row=host.querySelector('.leadCards');
  const focus=row.querySelector(`[data-driver="${chosen().names[0]}"]`);
  if(focus&&row.scrollWidth>row.clientWidth){
    const pos=focus.getBoundingClientRect().left-row.getBoundingClientRect().left;
    row.scrollLeft+=pos+(focus.offsetWidth-row.clientWidth)/2;
  }
}
function fieldEndpoints(team) {
  const start=point(team,team.min,'exact',1),full=point(team,team.max,'exact',1);
  if(!start||!full)return '';
  const peak=point(team,team.max,'cap',1);
  const endpoint=(label,p)=>`<button data-endpoint="${p[0]}" aria-label="${label} ${p[0]} 金，队伍 ${fmt(p[1])}，个人 ${fmt(p[13])}">
    <span>${label} · ${p[0]} 金</span><b>${fmt(p[1])}</b><small>个人 ${fmt(p[13])}</small>
  </button>`;
  return `<div class="leadEnds">${endpoint('本队起步',start)}${endpoint('本队满配',full)}${endpoint('本队峰值',peak)}</div>
    ${team.milestones?'<p class="note">重点档队伍只复测了 '+team.points.map(p=>p[0]).join('、')+' 金。图中空档未测，峰值取自已测主案。</p>':''}`;
}
function leadSummary(doc){
  if(!fieldEdition)return '';
  const members=doc.scenes[0].members,m=members[0];
  const highest=members.reduce((i,x,j)=>x.dps>members[i].dps?j:i,0);
  return `<div class="leadStats">
    <div>${avatar(doc.members[0].name,28)}<span>${safe(displayLead(doc.members[0].name))}个人 DPS</span><b>${fmt(m.dps)}</b>
    <small title="95% 区间半宽">± ${fmt(m.half)}</small></div>
    <div><span>伤害占比</span><b>${pct(m.dps/doc.mean)}</b></div>
    <div><span>站场</span><b>${m.field.toFixed(1)} 秒</b></div>
    <button class="textbtn" data-tab="combat">队员贡献 ${icon('right',14)}</button>
  </div>${highest?`<p class="note leadContributor">本队个人伤害最高的是${safe(nameOf(doc.members[highest].name))}，DPS ${fmt(members[highest].dps)}，占全队 ${pct(members[highest].dps/doc.mean)}。</p>`:''}
  ${versionSummary(doc)}
  ${doc.personalDelta?`<div class="note">个人优先方案与本队主案同种子对照，个人 DPS ${signed(doc.personalDelta.delta)} ± ${fmt(doc.personalDelta.half)}，全队 ${signed(doc.paired.delta)} ± ${fmt(doc.paired.half)}。</div>`:''}`;
}
function leadCombat(doc){
  if(!fieldEdition)return '';
  const team=doc.scenes[0].members;
  return `<h3>实际站场与动作</h3><div class="scroll"><table>
    <thead><tr><th>队员</th><th>平均秒数</th><th>普攻</th><th>重击</th><th>瞄准</th><th>下落</th><th>战技</th><th>爆发</th><th>个人 DPS ± 95% 半宽</th></tr></thead>
    <tbody>${team.map((m,i)=>`<tr><td>${safe(nameOf(doc.members[i].name))}</td>
    <td>${m.field.toFixed(2)}</td><td>${m.normal}</td><td>${m.charge}</td><td>${m.aim??0}</td><td>${m.plungeInput??0}</td><td>${m.skill}</td><td>${m.burst}</td>
    <td>${fmt(m.dps)} ± ${fmt(m.half)}</td></tr>`).join('')}</tbody></table></div>
    <p class="note">${fmt(doc.n)} 场中，${safe(nameOf(doc.members[0].name))}有 ${fmt(doc.first)} 场伤害最高（${pct(doc.first/doc.n)}），有 ${fmt(doc.longest)} 场站场最久（${pct(doc.longest/doc.n)}）。站场按实际切人时间累计，包含等待。动作按输入次数计，多段伤害只记一次输入。</p>`;
}
function leaderRows(){
  const focus=S.leadBy==='focus',metric=focus||S.leadBy===13?13:1;
  const lines=[[leadRole,'选择依据','口径','预算','实投','队伍','队伍 DPS','队伍 95% 半宽',
    leadRole+' 个人 DPS','个人 95% 半宽','个人伤害占比','站场秒数','独立复测数','伤害第一场次占比','站场第一场次占比','满配金数','链接']];
  for(let g=firstGold();g<=lastGold();g++){
    for(const k of index.meta.drivers){
      const selected=focus?specialistBest(k,g,S.mode):driverBest(k,g,S.mode,metric);
      if(!selected)continue;
      const {team:t,p}=selected;
      lines.push([displayLead(k),focus?'个人优先':metric===13?'个人 DPS':'队伍 DPS',S.mode==='cap'?'预算内最高':'恰好花完',
        g,p[0],t.names.map(nameOf).join('/'),p[1],p[4],p[13],p[15],p[13]/p[1],p[14],p[6],p[16],p[17],t.max,
        home()+'#view=board&team='+t.id+'&g='+p[0]+(selected.alt?'&alt='+selected.alt+'&at='+p[8]:'')]);
    }
  }
  return lines;
}
function leadOverview(){
  const focus=S.leadBy==='focus',drivers=index.meta.drivers,by=focus||S.leadBy===13?13:1;
  const mode=S.mode;
  let lines='';
  for(let g=firstGold();g<=lastGold();g++){
    lines+=`<tr class="${S.gold===g?'current':''}"><th>${g} 金</th>${leadCells(g,drivers,mode,by,false,focus)}</tr>`;
  }
  return `<article class="panel pagePanel">
    <div class="split leadTop"><h2>逐金总览</h2><div class="actions">
      <label class="mode"><select id="leadBy" aria-label="总览比较指标">
      <option value="1" ${by===1?'selected':''}>按队伍 DPS</option><option value="13" ${by===13&&!focus?'selected':''}>主案个人 DPS</option>${index.specialists?`<option value="focus" ${focus?'selected':''}>个人优先配装</option>`:''}</select>${icon('down',14)}</label>
      <label class="mode"><select id="mode" aria-label="预算口径"><option value="exact" ${mode==='exact'?'selected':''}>恰好花完</option><option value="cap" ${mode==='cap'?'selected':''}>预算内最高</option></select>${icon('down',14)}</label>
      <button class="btn" data-act="leadExport">${icon('download',15)} 总览 CSV</button></div></div>
    <p class="note">${focus?'每格展示按本人输出单独调优的方案。复测前已选定，可能低于主案。':`每格取该角色已上榜主案中${by===1?'全队':'个人'} DPS 最高的一队。${by===1?'':'配装和循环以全队输出为优化目标。'}`}上行为${by===1?'全队':'个人'} DPS，下行为${by===1?'个人':'全队'} DPS。点击数字查看当档实投与脚本。各档可换队。${liyueEdition?'横线表示该角色在此档没有合法实投。青枰、刻晴、烟绯、重云可从 0 金起步。':''}</p>
    <div class="scroll leadTable"><table><thead><tr><th>预算</th>${drivers.map(k=>`<th>${safe(displayLead(k))}</th>`).join('')}</tr></thead><tbody>${lines}</tbody></table></div>
  </article>`;
}
function screenReview(drivers) {
  const leaders=drivers.map(k=>driverBest(k,4,'exact',1));
  if(!leaders.length||!leaders.every(v=>v?.team.screen))return '';
  const top=leaders.filter(v=>v.team.screen.rank>0&&v.team.screen.rank<=10).length;
  const kept=leaders.filter(v=>v.team.screen.lists.includes('全池提名')).length;
  return `<details class="how"><summary>只取初筛前十，能找到几支 4 金榜首队？</summary>
    <p class="note">${leaders.length} 支 4 金榜首队中，首轮各自排进前十的有 ${top} 支。按起步花费分组，兼顾队伍、个人和队友多样性的全池提名选中 ${kept} 支。其他队可经定向复选、保留或替换队友入围。</p>
    <div class="scroll"><table><thead><tr><th>${leadRole}</th><th>初筛名次</th><th>达标队数</th><th>全池提名</th><th>单场 DPS</th><th>4 金主案</th></tr></thead>
    <tbody>${leaders.map(({team:t,p})=>{
      const r=t.screen;
      return `<tr><td>${safe(displayLead(t.names[0]))}</td><td>${r.passed?fmt(r.rank):r.score?'未达标':'未跑通'}</td>
        <td>${fmt(r.qualified)}</td><td>${r.lists.includes('全池提名')?'是':'否'}</td>
        <td>${fmt(r.score||null)}</td><td><button class="textbtn" data-lead="${t.id}" data-g="4" data-actual="1">${fmt(p[1])} ${icon('right',13)}</button></td></tr>`;
    }).join('')}</tbody></table></div>
    <p class="note">名次只在各自初筛达标的单场结果中计算。初筛只有一套预设，正式复测前可同时更换配装与循环。此处比较入围队的起点，未入围队伍的优化上限仍未知。</p>
    </details>`;
}
function fieldRuns(){
  const m=index.meta;
  return `<div class="runLayout"><article class="panel pad">
    <div class="split"><h2>${liyueEdition?'站场角色搜索与验证':'主 C 搜索与验证'}</h2><span class="pulse-status"></span></div>
    <div class="runKPI"><span><small>队伍</small><b>${index.teams.length}</b></span>
    <span><small>逐金档位</small><b>${fmt(index.total)}</b></span>
    <span><small>模拟场次</small><b>${fmt(pulse.samples)}</b></span>
    <span><small>完成时间</small><b>${stamp(pulse.ts).slice(0,11)}</b></span></div>
    <div class="scroll"><table><thead><tr><th>阶段</th><th>模拟场次</th><th>评估次数</th></tr></thead>
    <tbody>${m.stages.map(s=>`<tr><td>${safe(s.label)}</td><td>${fmt(s.samples)}</td><td>${fmt(s.trials)}</td></tr>`).join('')}</tbody></table></div>
    <p class="note">${fieldCoverage(m)} 自动筛选与手选阵容共同参加复选。仅入围队逐金优化，单场初筛不会进入实测曲线。</p>
    ${screenReview(m.drivers)}
    ${m.revisions?`<p class="note">固定 4 金主案，${m.revisions.supported} 队可在旧版启玄中复跑。每队取新版主案前 ${m.revisions.n} 场的种子配对，另计旧版模拟。逐金排行可查看改版对照。</p>`:''}
    ${m.allocations?`<p class="note">4 金共 ${fmt(m.allocations.possible)} 种合法花费分配，${fmt(m.allocations.published)} 种有合格配装，${m.allocations.complete} 队覆盖了全部分配。追加分配每案另测 ${m.allocations.n} 场。</p>`:''}
    ${m.configurations?`<p class="note">共发布 ${fmt(Object.values(m.configurations).reduce((a,b)=>a+b,0))} 套复测配置，其中 4 金 ${fmt(m.configurations[4])} 套。同一装备配不同操作分开计数。可在逐金排行中按命座和武器筛选。</p>`:''}
    ${m.milestones?`<p class="note">${index.teams.length-m.milestones} 队逐金复测，另有 ${m.milestones} 队只复测起步、4、8、12、24 金和满配中的可用档位。</p>`:''}
    ${m.increment?`<p class="note">“第 5 金投给谁”另计 ${fmt(m.increment.samples)} 场。固定 4 金主案试了 ${fmt(m.increment.options)} 种加法，配对复测 ${fmt(m.increment.pairs)} 项，其中 ${fmt(m.increment.valid)} 项两组都达标。</p>`:''}
    ${m.coverage?.byDriver?`<details class="how"><summary>查看各角色的候选阵容与入围数</summary>
    <div class="scroll"><table><thead><tr><th>${leadRole}</th><th>4 金跑通</th><th>初筛达标</th><th>累计达标</th><th>可组成小合仪</th><th>逐金</th><th>重点档</th></tr></thead>
    <tbody>${m.drivers.map(k=>{const r=m.coverage.byDriver[k],teams=index.teams.filter(t=>t.names[0]===k);return `<tr><td>${safe(displayLead(k))}</td><td>${fmt(r.acceptedFour)}</td><td>${fmt(r.firstFour)}</td><td>${fmt(r.qualifiedFour)}</td><td>${fmt(r.rite)}</td><td>${teams.filter(t=>!t.milestones).length}</td><td>${teams.filter(t=>t.milestones).length}</td></tr>`}).join('')}</tbody></table></div></details>`:''}
    <p class="note">同档复选使用共同种子，确定方案后再换种子独立复测。每个主案复测 ${m.samples.join(' 或 ')} 场，备选采用主案的同种子前缀。备选均值更高也不替换主案。</p>
    <button class="textbtn" data-act="rules">计算规则 ${icon('right',14)}</button>
    <details class="how"><summary>结果标识</summary><div class="note">引擎 SHA-256 <code>${safe(m.engine)}</code></div>
    <div class="note">锁定方案 SHA-256 <code>${safe(m.lock)}</code></div></details></article>
    <article class="panel pad recent"><div class="split"><h2>最近核验的档位</h2><span class="small">北京时间</span></div>${recentResults(pulse.recent)}</article></div>`;
}
function board() {
  return `<div class="layout">${side()}<div class="mainCol">${chartCard()}${detailShell()}</div></div>`;
}
function rebuild(push=false,resetScroll=false) {
  if(!index)return;
  let loaded;
  if(S.view==='board')S.gold=refGold(chosen(),S.gold);
  const old=$('#teamList')?.scrollTop||0;
  storeHash(push);
  $$('#mainnav button').forEach(el=>{if(el.dataset.view===S.view)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current')});
  plotObserver?.disconnect();
  $('#content').innerHTML=S.view==='board'?board():S.view==='rank'?ranking():S.view==='changes'?(fieldEdition?leadOverview():activity()):runs();
  drawLeaders();
  drawDigest();refreshWork();
  if(S.view==='board'){
    teamList();
    const host=$('#teamList');
    host.scrollTop=old;
    const active=$('#teamList [aria-pressed=true]');
    if(active&&host.clientHeight) {
      const area=host.getBoundingClientRect(), selected=active.getBoundingClientRect();
      if(selected.top<area.top||selected.bottom>area.bottom)host.scrollTop+=selected.top-area.top-18;
    }
    chart();
    plotObserver=new ResizeObserver(chart);
    plotObserver.observe($('#plot'));
    loaded=details();
    if(S.swap&&squadChoices(chosen().names[0]).some(f=>f.id===S.swap))openSquad(S.swap);
    S.swap=null;
  } else if(S.view==='rank')rankRows();
  else if(S.view==='changes'){if(!fieldEdition)updateChanges()}
  else {updateAge();if(!fieldEdition)fillResearch()}
  if(resetScroll)window.scrollTo({top:0,behavior:'instant'});
  return loaded;
}
function setGold(g) {
  const rank=S.view==='rank';
  if(+g!==S.gold){clearPlan();S.phase=null;S.fromPhase=null;S.toPhase=null}
  S.gold=rank?Math.max(firstGold(),Math.min(lastGold(),Math.round(+g||firstGold()))):refGold(chosen(),+g);
  storeHash();
  drawLeaders();
  if(rank){
    S.picks=S.picks.filter(k=>point(teams[k]));
    $('.price').outerHTML=priceControl(firstGold(),lastGold());
    rankRows();return;
  }
  if(S.view!=='board')return;
  $('#band').innerHTML=priceBand(chosen(),point(chosen()));
  $('#pathbox').innerHTML=pathBar(chosen());
  $('#legend').innerHTML=legend();
  $('.teamTitle').innerHTML=preview(chosen(),point(chosen()));
  $('#sideprice').textContent=`${S.gold} 金 · ${metrics[S.metric]}`;
  teamList(true);chart();details();
}
function view(key) {
  if(S.view!==key){S.picks=[];clearPlan()}
  S.view=key;rebuild(true,true);
}
function changeTab(key) {
  S.duo=null;S.tab=key;storeHash();details();
}
function warn(text) {
  const target=$('#warning');
  target.hidden=!text;
  target.innerHTML=text?`${icon('info',16)}<span>${safe(text)}</span><button class="textbtn" data-act="refresh">重试</button>`:'';
}
// The first published ordered search can introduce previously unknown catalysts.
// An incremental row update contains no equipment catalog.
function catalogTransition(oldTick,newTick) {
  return (newTick.orderedSamples||0)>0&&!(oldTick?.orderedSamples>0);
}
async function sync(force=false) {
  if(busy)return;
  if(force){logReadAt=0;logError=false}
  busy=true;
  clearTimeout(timer);
  $('.refresh').classList.add('working');
  const first=!index;
  try {
    const tick=await getJSON('live',Date.now());
    if(!Number.isInteger(tick.ts)||!Array.isArray(tick.counts))throw new Error('bad pulse');
    const prev=first?'':JSON.stringify(allSelected().map(t=>t.points));
    const prevAt=first?undefined:point(chosen())?.[8];
    const fullRead=force||first||catalogTransition(pulse,tick);
    const changed=fullRead||tick.rev!==revision;
    if(changed){
      let data;
      const n=tick.rev-revision;
      if(!fullRead&&n>0&&n<=tick.recent.length){
        const recent=tick.recent.slice(0,n).reverse();
        addHistory(recent,tick.rev);
        const bumped=index.teams.map(t=>{
          const add=recent.filter(row=>row[9]===t.id);
          if(!add.length)return t;
          const entries=new Map(t.points.map(p=>[p[0],p]));
          add.forEach(p=>entries.set(p[0],[...p.slice(0,9),...p.slice(10)]));
          return {...t,points:[...entries.values()].sort((a,b)=>a[0]-b[0])};
        });
        data={...index,teams:bumped,rev:tick.rev};
      }else data=await getJSON('index',tick.rev);
      if(!data.teams?.length||!data.meta?.engine||data.meta?.duration!==120)throw new Error('bad index');
      index=data;revision=data.rev;catalog=data.catalog;
      teams=Object.fromEntries(data.teams.map(t=>[t.id,t]));
      if(first||!chosen()){pulse=tick;readHash()}
    }
    pulse=tick;
    offline=false;
    warn('');
    initVisit();
    drawHero();
    drawDigest();
    if(first){
      rebuild();
      const entry=new URLSearchParams(location.search);
      if(enabled('localResult')&&entry.has('fourTest')&&!$('#modal').open&&typeof localStudy!=='undefined'){
        useEntry('fourTest');
        localStudy.open(entry.get('fourTest'));
      }
      if(enabled('four')&&entry.has('four')&&!$('#modal').open&&typeof fourStudy!=='undefined'){
        for(const k of ['four','plan','round'])useEntry(k);
        fourStudy.open(entry.get('four')||'',entry.get('plan')||'',entry.get('round')||'');
      }
      if(entry.has('buffs')&&!$('#modal').open&&typeof buffStudy!=='undefined'&&enabled('buff'+(+entry.get('round')===3?3:2))){
        for(const k of ['buffs','budget','round'])useEntry(k);
        buffStudy.open(entry.get('budget')||12,entry.get('buffs'),entry.get('round')||2);
      }
      if(!fieldEdition&&entry.has('rollStudy')&&!$('#modal').open&&typeof rollStudy!=='undefined'){
        const names=['rollStudy','unit','budget','trial','slot','fromRolls'];
        for(const k of names)useEntry(k);
        rollStudy.open(...names.map(k=>entry.get(k)||undefined));
      }
      if(enabled('roles2')&&entry.has('members')&&!$('#modal').open&&typeof roleAtlas!=='undefined'){
        const names=['members','budget','slot','panel','trend','round'];
        for(const k of names)useEntry(k);
        roleAtlas.open(...names.map(k=>entry.get(k)||undefined));
      }
      if(enabled('effects')&&entry.has('levers')&&!$('#modal').open&&typeof partyEffects!=='undefined'){
        for(const k of ['levers','panel','axis','crit','er'])useEntry(k);
        partyEffects.open(...['levers','panel','axis','crit','er'].map(k=>entry.get(k)));
      }
      if(enabled('clock')&&entry.has('clock')&&!$('#modal').open&&typeof partyFrontier!=='undefined'){
        useEntry('clock');
        partyFrontier.clock(entry.get('clock'));
      }
      if(enabled('joint')&&entry.has('frontier')&&!$('#modal').open&&typeof partyFrontier!=='undefined'){
        for(const k of ['frontier','unit','budget'])useEntry(k);
        partyFrontier.open(entry.get('unit'),entry.get('frontier'),entry.get('budget'));
      }
      if(enabled('tempo')&&entry.has('jointModel')&&!$('#modal').open&&typeof tempoStudy!=='undefined'){
        for(const k of ['jointModel','unit','budget'])useEntry(k);
        tempoStudy.open(entry.get('unit'),entry.get('jointModel'),entry.get('budget'));
      }
      if(enabled('ablation')&&entry.has('gearStudy')&&!$('#modal').open&&typeof partyStudy!=='undefined'){
        for(const k of ['gearStudy','unit','budget'])useEntry(k);
        partyStudy.open(entry.get('unit'),entry.get('gearStudy'),entry.get('budget'));
      }
      if(enabled('profile')&&entry.has('profile')&&!$('#modal').open&&typeof partyProfile!=='undefined'){
        const who=entry.get('profile'),tab=entry.get('panel'),rolls=entry.has('rolls')?Number(entry.get('rolls')):3;
        useEntry('profile');useEntry('panel');useEntry('rolls');useEntry('kit');
        partyProfile.open(who,tab,rolls,entry.has('kit')?Number(entry.get('kit')):15);
      }
      if(!fieldEdition&&!classic&&entry.has('second')&&!$('#modal').open){
        const k=entry.get('second'),g=Number(entry.get('budget')),j=entry.has('base')?+entry.get('base'):-1,pilot=entry.get('sample')==='pilot';
        useEntry('second');useEntry('budget');useEntry('sample');useEntry('base');
        followView(k,g,pilot,j);
      }
      if(enabled('matched')&&entry.has('proposals')&&!$('#modal').open){
        const k=entry.get('proposals'),g=Number(entry.get('budget')),j=Number(entry.get('pass'))-1;
        useEntry('proposals');useEntry('budget');useEntry('pass');
        const range={since:Number(entry.get('since')),until:Number(entry.get('until'))};
        useEntry('since');useEntry('until');
        showMatched(k,g,j,false,range);
      }
      if(enabled('path')&&entry.has('weapons')&&!$('#modal').open){
        const k=entry.get('weapons'),g=Number(entry.get('budget')),r=Number(entry.get('round'));
        useEntry('weapons');useEntry('budget');useEntry('round');
        openWeaponPath(k,g,r>=1&&r<=4?r-1:1);
      }
      if(!classic&&['duet','curve'].includes(entry.get('trial'))&&!$('#modal').open){
        const k=entry.get('trial'),unit=entry.get('unit');
        if(enabled(k)){useEntry('trial');useEntry('unit');openComparison(k,unit)}
      }
      if(!fieldEdition&&!classic&&entry.has('catalyst')&&!$('#modal').open){
        const k=entry.get('catalyst'),g=Number(entry.get('budget'));
        useEntry('catalyst');useEntry('budget');useEntry('sample');useEntry('against');useEntry('gear');
        weaponTest(k,Number.isInteger(g)&&g>0?g:S.gold,entry.get('sample')==='pilot',entry.get('against'),entry.get('gear'));
      }
      if(openRoster&&!$('#modal').open&&catalog.characters[openRoster]&&roleTeams(openRoster).length){
        const role=openRoster;openRoster=null;useEntry('role');chooseParty(role);
      }
    }
    else if(S.view==='runs'){
      const focused=document.activeElement?.dataset;
      const stay=focused?.team;
      $('#content').innerHTML=runs();updateAge();if(!fieldEdition)fillResearch();
      if(stay)$$('#content [data-team]').find(b=>b.dataset.team===stay&&b.dataset.g===focused.g)?.focus({preventScroll:true});
    } else if(S.view==='changes'&&changed){
      if(fieldEdition)$('#content').innerHTML=leadOverview();else updateChanges(true);
    }
    else if(S.view==='rank'&&changed)rankRows();
    else if(S.view==='board'&&changed){
      const changedTeam=prev!==JSON.stringify(allSelected().map(t=>t.points));
      if(changedTeam||force) {
        if(prevAt!==point(chosen())?.[8]||force)setGold(S.gold);
        else {chart();teamList(true);$('#legend').innerHTML=legend();if(S.tab==='table')details()}
      } else teamList(true);
    }
    synchronizeSquad();updatePicker();
    refreshWork();readWork(force);
    if(changed&&pulse.counts[1]>0&&S.view!=='changes'&&needsHistory()&&(!logError||force))readLog();
    remember();
    if(force)msg('已同步最新结果');
  } catch(e) {
    offline=true;
    if(first)$('#content').innerHTML='<div class="loading">暂时无法读取计算数据，请稍后重试。</div>';
    warn(first?'未能连接看板数据源。':'数据更新中断，当前保留上次成功读取的结果。');
    console.warn('Kirara:',e.message);
    updateAge();
  } finally {
    $('.refresh').classList.remove('working');
    busy=false;
    if(!document.hidden)timer=setTimeout(()=>sync(),offline?15000:pulse?.status==='running'?6500:typeof localStudy!=='undefined'&&localStudy.live()?17000:workload&&!workState().finished?18000:45000);
  }
}
async function openLab(){
  if(!activeDoc)return;
  if(!activeDoc.actions)S.phase=0;
  S.fromPhase=null;S.toPhase=null;
  S.tab='combat';
  storeHash(true);
  await details();
  const lab=$('.lab');
  if(lab)lab.scrollIntoView({block:'start'});
  else msg('本档尚未发布手法对照');
}
function switchReference(value){
  const section=$('.lab');
  if(!section||!activeDoc?.actions)return;
  const opened=$$('.labCase').map(el=>el.open);
  const top=section.getBoundingClientRect().top;
  section.outerHTML=controlPanel(activeDoc,value);
  $$('.labCase').forEach((el,i)=>el.open=opened[i]);
  $('#labAgainst')?.focus({preventScroll:true});
  const shift=$('.lab').getBoundingClientRect().top-top;
  if(Math.abs(shift)>1)window.scrollBy({top:shift,behavior:'instant'});
}
function handleAction(a) {
  switch(a){
    case 'refresh':sync(true);break;
    case 'allHistory':logReadAt=0;changeRange='all';changeKind='all';changeGold='all';changeQuery='';rebuild();break;
    case 'retryLog':logError=false;logReadAt=0;readLog();break;
    case 'close':$('#modal').close();break;
    case 'rules':rules();break;
    case 'variants':openLab();break;
    case 'experiments':showExperiment();break;
    case 'seqView':openQueue('nicole');queueMode='depth';switchPrice();break;
    case 'weaponTest':weaponTest();break;
    case 'network':showPolicy();break;
    case 'teamNetwork':showPolicy(activeDoc?.team);break;
    case 'byDriver':showExperiment(chosen().names[0],activeDoc?.phase);break;
    case 'flipInputs':{
      if(!experiment)break;
      const q=experiment.q;[q.a,q.b]=[q.b,q.a];renderExperiment();
      $('#experiment [data-act=flipInputs]')?.focus({preventScroll:true});
      break;
    }
    case 'ledger':showLedger(S.alt||1);break;
    case 'versions':openVersions();break;
    case 'spendOne':showPurchases(activePrimary);break;
    case 'ledgerCSV':exportOptions();break;
    case 'toPlan':$('#currentPlan').scrollIntoView({block:'center'});break;
    case 'roles':chooseRole();break;
    case 'choose':chooseParty();break;
    case 'everyTeam':selectModal();break;
    case 'budget':chooseBudget();break;
    case 'compare':selectModal(true);break;
    case 'squad':openSquad();break;
    case 'squadPlot':chooseSquad();break;
    case 'clearCompare':S.picks=[];pickList();break;
    case 'applyCompare':S.compare=[...S.picks];$('#modal').close();rebuild(true);break;
    case 'reset':S.q='';S.family='all';rebuild();break;
    case 'share':storeHash();copy(location.href);break;
    case 'strategy':dialog(chosen().title,`<div class="party">${chosen().names.map(k=>`<span>${avatar(k,36)}${nameOf(k)}</span>`).join('')}</div><p>${safe(chosen().why)}</p><p>${chosen().min} 至 ${chosen().max} 金，共 ${chosen().points.length} 个已测点。</p>`);break;
    case 'export':exportCSV();break;
    case 'rankExport':exportCSV(true);break;
    case 'builds':if(fieldEdition&&index.meta.configurations)showBuilds();break;
    case 'leadExport':
      if(fieldEdition)downloadRows('kirara-'+edition+'-'+(S.leadBy==='focus'?'focus':S.leadBy===13?'personal':'team')+'-'+S.mode+'.csv',leaderRows());
      break;
    case 'changeExport':exportChanges();break;
    case 'openPeriod':openPeriod();break;
    case 'applyPeriod':applyPeriod();break;
    case 'copyCode':if(activeDoc)copy(sourceText(activeDoc));break;
    case 'saveCode':if(activeDoc)saveFile(`${S.team}-${activeDoc.gold}${S.alt?'-alt'+S.alt:''}-${scriptDuration}.gcsim`,sourceText(activeDoc));break;
    case 'json':if(activeDoc)saveFile(`${S.team}-${activeDoc.gold}${S.alt?'-alt'+S.alt:''}.json`,JSON.stringify(activeDoc,null,2),'application/json');break;
    case 'retry':details();break;
    case 'rankReset':S.rankQuery='';S.rankRite='';S.rankDriver='';S.rankExtent='';S.gold=12;rebuild();break;
    case 'compareRank':
      if(S.picks.length<2){msg('请勾选 2–4 支队伍');return}
      nextTeam(S.picks[0]);S.compare=S.picks.slice(1);view('board');break;
    case 'links':
      dialog('草猫站点服务',`<div class="links">${[['/genshin/sim','战斗模拟'],['/genshin/host','主机状态'],['/genshin/data','图鉴数据'],['/genshin/ocr','竞速视频 OCR'],['/genshin/voice','配音'],['/starrail','星穹铁道'],['/zzz','绝区零']].map(([url,title])=>`<a href="${url}">${title}${icon('right',15)}</a>`).join('')}</div>`);break;
  }
}
document.addEventListener('click',e=>{
  const el=e.target.closest('button,[data-view]');
  if(!el||el.disabled)return;
  const d=el.dataset;
  if(d.view)e.preventDefault();
  if(!index&&!['refresh','close','links'].includes(d.act)){msg('等待数据加载');return}
  if(d.view){
    if(d.view==='changes'&&d.range){
      changeRange=d.range;changeKind='all';changeGold='all';changeQuery=d.topic==='nicole'?'烟绯 尼可':'';expanded.clear();
    }
    view(d.view);
  }
  else if(d.checkProgress!=null)showMatched('',0,-1,d.checkProgress==='recent');
  else if(d.buffGroup!=null&&typeof buffStudy!=='undefined')buffStudy.open(d.buffGroup,d.remove||4,d.proof);
  else if(d.rollStudy!=null&&typeof rollStudy!=='undefined')rollStudy.open(d.rollStudy,d.unit,+d.tier,d.sample,+d.ally);
  else if(d.atlas!=null&&typeof roleAtlas!=='undefined')roleAtlas.open(d.atlas,+d.tier,+d.atlasMember||0,d.atlasView,'share',+d.proof);
  else if(d.effect!=null&&typeof partyEffects!=='undefined')partyEffects.open(d.effect);
  else if(d.playedClock!=null&&typeof partyFrontier!=='undefined')partyFrontier.clock();
  else if(d.frontier!=null&&typeof partyFrontier!=='undefined')partyFrontier.open(d.frontier,d.frontPair,d.frontGold,d.frontier==='recent');
  else if(d.localTrial!=null&&typeof localStudy!=='undefined')localStudy.open(d.which);
  else if(d.four!=null&&typeof fourStudy!=='undefined')fourStudy.open(d.four,d.fourPlan||'',d.fourKind);
  else if(d.tempo!=null&&typeof tempoStudy!=='undefined')tempoStudy.open(d.tempo);
  else if(d.gearStudy!=null&&typeof partyStudy!=='undefined')partyStudy.open(d.gearStudy);
  else if(d.portrait&&typeof partyProfile!=='undefined')partyProfile.open(d.portrait,d.portraitTab);
  else if(d.study)openComparison(d.study,d.scope);
  else if(d.follow)followView(d.follow,+d.g,d.pilot==='1');
  else if(d.traceWeapon!=null)openWeaponPath(d.traceWeapon,+d.g,d.step===''?1:+d.step);
  else if(d.queue)openQueue(d.queue);
  else if(d.workMode){queueMode=d.workMode;switchPrice()}
  else if(d.queueG!=null)switchPrice(+d.queueG);
  else if(d.workRetry){logReadAt=0;logError=false;readLog()}
  else if(d.result&&teams[d.result]){
    $('#modal').close();
    S.mode='exact';S.metric=1;S.picks=[];S.compare=[];
    nextTeam(d.result,teams[d.result].names[0]);S.gold=+d.g;
    if(d.workPhase!=null&&+d.workPhase<point(chosen())?.[5])S.phase=+d.workPhase;
    S.view='board';rebuild(true);
    $('.chartPanel').scrollIntoView({block:'start'});
  }
  else if(d.ledger){
    $('#dialogbody').innerHTML=ledgerBody(ledger,+d.ledger);
    $('#dialogbody').scrollTop=0;
    positionChoice($('#dialogbody'));
    $(`[data-ledger="${d.ledger}"]`)?.focus({preventScroll:true});
  }
  else if(d.adopt){
    $('#modal').close();
    if(!activePrimary||activePrimary.at!==ledger.at||ledger.team!==S.team||activePrimary.gold!==ledger.gold){
      msg('这一档已更新，请重新打开对照。');return;
    }
    setOption(+d.adopt);$('#currentPlan').scrollIntoView({block:'start'});
  }
  else if(fieldEdition&&d.lead&&teams[d.lead]){
    S.q='';S.family='all';S.showAll=false;S.compare=[];
    nextTeam(d.lead,teams[d.lead].names[0]);
    if(d.build){$('#modal').close();S.tab='gear'}
    const individual=d.build||S.view==='changes'&&(S.leadBy===13||S.leadBy==='focus');
    S.gold=individual?Number(d.cost):Number(d.g);
    if(individual||d.actual)S.mode='exact';
    if(individual&&+d.plan){S.alt=+d.plan;S.altAt=+d.at}
    S.view='board';rebuild(true);
    if($('.chartPanel').getBoundingClientRect().top<0)$('.chartPanel').scrollIntoView({block:'start'});
  }
  else if(d.option!=null)setOption(+d.option);
  else if(d.role)chooseParty(d.role);
  else if(d.act==='backParty')chooseParty(d.anchor);
  else if(d.partyGroup)filterParties(d.partyGroup);
  else if(d.party)chooseBudget(teams[d.party],d.anchor);
  else if(d.budget!=null)selectBudget(d.choice,d.anchor,+d.budget);
  else if(d.scope){S.showAll=d.scope==='all';S.q='';S.family='all';rebuild()}
  else if(d.period)applyPeriod(d.period);
  else if(d.team) {
    const from=S.view;
    if($('#modal').open)$('#modal').close();
    nextTeam(d.team,from==='board'?S.role:teams[d.team].names[0]);if(d.g)S.gold=+d.g;
    if(fieldEdition&&d.actual)S.mode='exact';
    if(from==='runs'&&d.released!=null&&+d.released<point(chosen(),S.gold,'exact')?.[5])S.phase=+d.released;
    if(from==='changes'&&d.from!=null&&/^[012]$/.test(d.from))S.fromPhase=+d.from;
    if(from==='changes'&&S.fromPhase===null&&/^[012]$/.test(d.to))S.phase=+d.to;
    if(from==='changes'&&S.fromPhase!==null&&/^[123]$/.test(d.to)&&+d.to>S.fromPhase){
      S.toPhase=+d.to;S.phase=+d.to<3?+d.to:null;
    }
    if(from!=='board'){
      S.compare=[];
      if(from==='runs'||from==='changes'){S.mode='exact';S.metric=1}
    }
    S.view='board';rebuild(true,from!=='board');
    if(from==='board'&&$('.chartPanel').getBoundingClientRect().top<0) {
      $('.chartPanel').scrollIntoView({block:'start'});
    }
  }
  else if(d.phase!=null){
    clearPlan();S.phase=d.phase==='latest'?null:+d.phase;
    S.fromPhase=null;S.toPhase=null;
    storeHash(true);details();
  }
  else if(d.pairCut){squad.cut=d.pairCut;renderSquad('squadFilter')}
  else if(d.squadStep)setSquadGold(squad.gold+Number(d.squadStep));
  else if(d.squadTeam)chooseSquad(d.squadTeam);
  else if(d.studyPoint)jumpToInput(d.studyPoint);
  else if(d.case!=null && activeDoc?.actions?.cases[+d.case]){
    saveFile(S.team+'-'+activeDoc.gold+'-case-'+(+d.case+1)+'.gcsim',controlCode(activeDoc,+d.case));
  }
  else if(d.kind){changeKind=d.kind;storeHash();updateChanges()}
  else if(d.expand){
    const id=d.expand;
    if(expanded.has(id))expanded.delete(id);else expanded.add(id);
    const group=changes(changeRange,true).group.find(g=>g.t.id===id);
    if(group)el.closest('.changeCard').outerHTML=teamChanges(group);
    $(`[data-expand="${id}"]`)?.focus({preventScroll:true});
  }
  else if(d.pick) {
    if(S.picks.includes(d.pick))S.picks=S.picks.filter(k=>k!==d.pick);
    else if(S.picks.length<3)S.picks.push(d.pick);
    else {$('#compareHint').textContent='已经选满 3 支对比队伍。取消一支后即可更换。';return}
    pickList();$(`[data-pick="${d.pick}"]`)?.focus({preventScroll:true});
  }
  else if(d.remove){S.compare=S.compare.filter(k=>k!==d.remove);rebuild(true)}
  else if(d.tab)changeTab(d.tab);
  else if(fieldEdition&&d.endpoint){
    S.mode='exact';clearPlan();setGold(+d.endpoint);
    $('.chartPanel').scrollIntoView({block:'start'});
  }
  else if(d.go){S.tab='gear';setGold(+d.go);$('#detail').scrollIntoView({block:'start'})}
  else if(d.metric){S.metric=+d.metric;rebuild()}
  else if(d.inc){setGold(stepGold(Number(d.inc)));$(`[data-inc="${d.inc}"]`)?.focus({preventScroll:true})}
  else if(d.piece)showPiece(+d.piece);
  else if(d.sort){S.rankBy=d.sort;rankRows();if(fieldEdition)storeHash()}
  else handleAction(d.act);
});
$('#modal').addEventListener('click',e=>{
  const rect=e.currentTarget.getBoundingClientRect();
  if(e.target===e.currentTarget&&(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom))e.currentTarget.close();
});
document.addEventListener('input',e=>{
  const el=e.target;
  if(el.id==='search'){S.q=el.value;teamList()}
  if(el.id==='chooseQuery')pickList();
  if(el.id==='roleQuery')$('#roles').innerHTML=rosterRows(el.value);
  if(el.id==='changeQuery'){changeQuery=el.value;updateChanges();storeHash()}
  if(el.id==='squadRange')setSquadGold(el.value);
  if(el.id==='rankQuery'){S.rankQuery=el.value;rankRows()}
});
document.addEventListener('change',e=>{
  const el=e.target;
  if(el.id==='leadBy'){S.leadBy=el.value==='focus'&&index.specialists?'focus':el.value==='13'?13:1;rebuild()}
  if(fieldEdition&&['rankDriver','rankRite','rankExtent'].includes(el.id)){S[el.id]=el.value;rankRows();storeHash()}
  if(el.id==='mode'){clearPlan();S.mode=el.value;S.fromPhase=null;S.toPhase=null;S.phase=null;rebuild()}
  if(el.dataset.experiment&&experiment){changeExperiment(el);return}
  if(el.id==='labAgainst')switchReference(+el.value);
  if(el.id==='changeRange'){
    if(['new','down'].includes(changeKind)&&!!phaseWindow(changeRange)!==!!phaseWindow(el.value))changeKind='all';
    changeRange=el.value;storeHash();updateChanges();
  }
  if(el.id==='squadGold')setSquadGold(el.value);
  if(el.id==='squadFilter'){squad.cut=el.value;renderSquad(el.id)}
  if(el.id==='squadDriver'){squad.driver=el.value;squad.cut=null;renderSquad(el.id)}
  if(el.id==='squadMode'){squad.mode=el.value;renderSquad(el.id)}
  if(el.id==='changeGold'){changeGold=el.value;storeHash();updateChanges()}
  if(el.id==='changeSort'){changeSort=el.value;storeHash();updateChanges()}
  if(el.id==='workGold')switchPrice(+el.value);
  if(el.id==='workPick'){workFilter=el.value;queueMode=workFilter==='nicole'&&workState()?.charge?'depth':'progress';refreshWork(true);$('#dialogbody').scrollTop=0}
  if(el.id==='family'){S.family=el.value;teamList()}
  if(el.id==='gold')setGold(el.value||S.gold);
  const pick=el.dataset.rankPick;
  if(pick){
    if(!el.checked)S.picks=S.picks.filter(k=>k!==pick);
    else if(S.picks.length<4)S.picks.push(pick);
    else{el.checked=false;msg('最多对比 4 支队伍');return}
    $('#compareRank').textContent=S.picks.length?`对比所选 (${S.picks.length})`:'对比所选';
  }
});
document.addEventListener('keydown',e=>{
  if(e.target.id==='gold'&&e.key==='Enter')e.target.blur();
});
document.addEventListener('error',e=>{
  if(e.target.matches?.('.avatar img')){e.target.parentElement.classList.add('missing');e.target.remove()}
},true);
window.addEventListener('hashchange',()=>{if(index){readHash();rebuild()}});
document.addEventListener('visibilitychange',()=>{
  if(document.hidden){awayAt=Date.now();clearTimeout(timer)}
  else returnVisit();
});
window.addEventListener('pageshow',e=>{if(e.persisted)returnVisit()});
setInterval(updateAge,1000);
sync();
