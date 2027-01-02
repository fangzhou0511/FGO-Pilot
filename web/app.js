'use strict';

// The browser never contacts Android. All real actions require the local API.
const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const put = (id, value) => { $(id).textContent = value === '' || value == null ? '—' : String(value); };
const node = (tag, value, cls) => {
  const el = document.createElement(tag);
  if (value != null) el.textContent = value;
  if (cls) el.className = cls;
  return el;
};
const options = (el, values) => {
  el.replaceChildren(...Object.entries(values).map(([key, value]) => new Option(value,key)));
};
const byField = name => document.querySelector('[data-field="' + name + '"]');
const cls = {saber:'剑士',archer:'弓兵',lancer:'枪兵',rider:'骑兵',caster:'术士',assassin:'杀阶',berserker:'狂战士',
  ruler:'裁定者',avenger:'复仇者',moonCancer:'月之癌',alterEgo:'他人格',foreigner:'降临者',pretender:'身披角色者',shielder:'盾兵',beast:'兽'};
const roles = {aoe:'群体输出',single:'单体输出',support:'辅助',castoria:'术呆辅助',auto:'自动'};
const icons = {
  supportStar:'M12 2l3 6.5 7 .9-5 5 1.1 7-6.1-3.3-6.1 3.3 1.1-7-5-5 7-.9z',
  home:'M3 3h7v8H3z M14 3h7v5h-7z M3 15h7v6H3z M14 12h7v9h-7z',
  compass:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M16.5 7.5l-3 6-6 3 3-6z',
  users:'M15 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M12.5 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M17 4a4 4 0 0 1 0 7 M18 14q4 1 4 5',
  shield:'M12 2l9 4v6q0 6-9 10-9-4-9-10V6z M8 12l3 3 5-6',
  logs:'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2 M7 8l4 4-4 4 M13 16h4',
  device:'M4 4h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2 M12 17v4 M8 21h8',
  play:'M5 3l15 9-15 9z',stop:'M5 5h14v14H5z',
  flag:'M5 22V4q3-3 8 0t7 0v10q-3 3-7 0t-8 0',
  layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  repeat:'M3 10V8a3 3 0 0 1 3-3h14m-3-3 3 3-3 3 M21 14v2a3 3 0 0 1-3 3H4m3-3-3 3 3 3',
  fruit:'M12 8C2 2 0 17 7 21q2 1 5 0 3 1 5 0C24 17 22 2 12 8 M12 8Q12 3 17 2 M12 8L9 3',
  scan:'M3 8V3h5 M16 3h5v5 M3 16v5h5 M16 21h5v-5 M2 12h20'
};
for (const el of all('[data-icon]')) {
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  const path=document.createElementNS(svg.namespaceURI,'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('class','icon');
  svg.setAttribute('aria-hidden','true');
  path.setAttribute('d',icons[el.dataset.icon]);
  svg.append(path);
  el.prepend(svg);
}
options(byField('enemy'),{'':'自动识别',...cls});
options(byField('party'),Object.fromEntries(Array.from({length:15},(_,i)=>[i+1,'第 '+(i+1)+' 队'])));
options($('classFilter'),{'':'全部职阶',...cls});
options($('editForm').elements.class_name,{'':'未识别',...cls});
options($('editForm').elements.role,{'':'未识别',aoe:roles.aoe,single:roles.single,support:roles.support});

const demo = new URLSearchParams(location.search).get('demo') === '1';
const defaults = {bond_goals:{},bond_rate:500,bond_budget:60,overflow:'stop',burn_count:5,story_claims:false,mode:'story',quest:'',runs:1,party:1,auto_party:true,team:[],allow:[],deny:[],locked:true,
  apples:[],auto_train:false,level_cap:80,skill_cap:6,np_cap:10,farm_bonus:'power',support:'auto',enemy:'',target:'aoe',train_ids:[]};
const sample = () => ({
  demo:true, preview:false, status:{running:true,quest:'第 12 节  炎之村 · 2/5',activity:'战斗',status:'运行中',wave:'2/3',
    support:'摩根',mode:'aoe',enemy:'lancer',attempt:1,settlements:24,apples:{白银果实:3},party:'I',retries:{},last:'使用鉴识眼'},
  config:{...defaults,team:['s1','s2','s3','s4','s5'],auto_party:false,apples:['gold','silver','bronze','copper']},
  roster:[['太空埃列什基伽勒','beast','aoe'],['诸葛孔明','caster','support'],['阿尔托莉雅','saber','aoe'],
    ['弗拉德三世','berserker','single'],['斯卡哈','lancer','single'],['玛修','shielder','support']].map(([name,class_name,role],i)=>
    ({name,class_name,role,id:'s'+(i+1),locked:true,level:i===5?60:90,max_level:i===5?80:90,cost:i===5?0:16})),
  logs:['14:26:07  进入第 12 节 · 炎之村','14:26:18  选中群体助战「摩根」','14:26:24  第 I 队开始战斗',
    '14:27:02  使用军师的指挥，提升全队攻击力','14:27:35  进入第 2 波战斗','14:27:41  使用「鉴识眼」为第 1 位充能'],
  events:[{time:'14:26:24',event:'出战',quest:'炎之村'}]
});

let state = {config:defaults, roster:[], status:{}, logs:[], events:[]};
let draft = structuredClone(defaults), baseline='', online=false, dirty=false, pending='', page=0;
let previewWanted=true, renderedFrame=0;
let editId='', frozen=false, noticeTimer, request=0, lastPreview=0, lastLog='', lastRecent='', current='home';
const readOnly = () => demo || Boolean(state.demo);
const selected = id => state.roster.find(x=>String(x.id)===id);
const named = id => selected(id)?.name || '编号 '+id;
const metric = val => val==null?'—':Number(val).toLocaleString('zh-CN');
const clock = value => new Date(value*1000).toLocaleTimeString('zh-CN',{hour12:false});
// Compare nested bond goals too. A root-key JSON whitelist drops all servant IDs.
const signature = obj => JSON.stringify(obj,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)
  ?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
const configOf = obj => structuredClone({...defaults,...obj});
// The desktop WebView runs in private mode. Keep these two display options
// separately from the game configuration so they survive a window restart.
let preferences={}, checkedDevice=null;
const uiPref=(key,fallback)=>preferences[key]??fallback;
function displayPreferences(){
  const simple=uiPref('simple',false);
  document.body.classList.toggle('simple',simple);
  $('simpleMode').checked=simple;
}
let prefWrites=Promise.resolve();
function setUiPref(key,value){
  preferences[key]=value;
  displayPreferences();
  if(readOnly()||!online||!state.ui)return;
  // Do not lock, refresh, or block the stop button for display-only requests.
  const token=state.token;
  prefWrites=prefWrites.then(async()=>{
    const response=await fetch('/api/command',{method:'POST',headers:{'Content-Type':'application/json','X-Pilot-Token':token},
      body:JSON.stringify({action:'ui_pref',key,value}),signal:AbortSignal.timeout(6000)});
    if(!response.ok||!(await response.json()).ok)throw Error();
  }).catch(()=>notify('显示偏好仅在本窗口生效，未能写入本机。',true));
}
$('simpleMode').onchange=()=>setUiPref('simple',$('simpleMode').checked);
function guideMessage(box,message){
  box.replaceChildren(document.createTextNode(message));
  const route=[
    [/资源保护/,'safe','查看资源设置'],
    [/从者与编队/,'team','设置名单'],
    [/模拟器|设备|ADB|前台|实例|区服/i,'devices','核对模拟器'],
    [/助战名单|关注名单/,'supports','检查助战名单'],
    [/名单|编队|队伍|仓库|强化对象|从者选择/,'team','检查编队'],
    [/满仓|变还|种火|果实|苹果|体力|经验强化/,'safe','查看资源设置'],
    [/定时|日常|周常|每日|每周/,'routine','查看日常'],
    [/活动攻略|导入攻略/,'events','查看活动攻略'],
    [/标记|连续返回助战|刷本|关卡列表/,'task','核对关卡'],
    [/日志|异常退出|进程已退出/,'log','查看日志']
  ].find(([pattern])=>pattern.test(message));
  if(route && box.closest('section')?.id!==route[1]){
    const link=node('a',route[2]+' →','guideLink');
    link.href='#'+route[1];
    box.append(link);
  }
}
function notify(message,error=false) {
  if($('library').open){
    put('libraryNotice',message);
    $('libraryNotice').classList.toggle('error',error);
    return;
  }
  clearTimeout(noticeTimer);
  $('notice').classList.toggle('error',error);
  $('notice').hidden=false;
  if(error)guideMessage($('notice'),message);
  else put('notice',message);
  noticeTimer=setTimeout(()=>$('notice').hidden=true,error?12000:5500);
}
const pageGuides={
  devices:'选择实例后，请核对 FGO 区服和账号。',
  events:'保存攻略后，在「日常与材料」选择活动关卡。'
};
const pages={
  task:{label:'关卡',keys:['mode','quest','runs','farm_bonus','support','enemy','target']},
  team:{label:'编队',keys:['party','auto_party','locked','team','allow','deny','train_ids','bond_rate','bond_budget','bond_goals']},
  safe:{label:'资源设置',keys:['apples','overflow','burn_count','auto_train','story_claims','level_cap','skill_cap','np_cap']}
};
let original=structuredClone(defaults);
function changedKeys(scope){
  return pages[scope].keys.filter(k=>signature(draft[k])!==signature(original[k]));
}
const edited=scope=>changedKeys(scope).length>0;
const hasConflict=scope=>changedKeys(scope).some(k=>signature(original[k])!==signature(state.config[k]));
function scopedConfig(scope){
  const cfg=configOf(state.config);
  for(const k of pages[scope].keys)cfg[k]=structuredClone(draft[k]);
  return cfg;
}
function pageControls(live,ro){
  for(const [scope,{label}] of Object.entries(pages)){
    const box=$(scope).querySelector('[data-page-actions]');
    const changedHere=edited(scope), clash=hasConflict(scope);
    const nav=document.querySelector('nav a[href="#'+scope+'"]');
    nav.classList.toggle('modified',changedHere);
    nav.title=changedHere?'本页尚未保存':'';
    const save=box.querySelector('.pageSave'), undo=box.querySelector('.pageReset');
    save.disabled=!changedHere||!online||ro||live||!!pending||clash;
    undo.hidden=!changedHere;
    undo.disabled=!!pending;
    undo.textContent=clash?'载入最新设置':'撤销本页';
    box.classList.toggle('modified',changedHere);
    box.querySelector('.pageStatus').textContent=clash?'本页同一项已在另一窗口修改，请载入最新设置。':
      !online?'未连接':ro?'':changedHere?(live?'停止后可保存':scope==='task'?'':'本页尚未保存'):'';
    save.textContent='保存'+label;
  }
}
for(const box of all('[data-page-actions]')){
  const scope=box.dataset.pageActions;
  box.append($('pageActions').content.cloneNode(true));
  box.querySelector('.pageReset').onclick=()=>resetPage(scope);
  box.querySelector('.pageSave').onclick=()=>savePage(scope);
}
// Keep the save action with its page, including when the page is scrolled.
for(const link of all('nav a')){
  const section=$(link.hash.slice(1));
  const header=node('header');
  header.append(node('h1',link.textContent));
  const guide=pageGuides[section.id];
  if(guide)header.append(node('p',guide,'advanced-only'));
  if(['task','routine'].includes(section.id)){
    const library=node('button','我的方案','openPlans');
    library.onclick=()=>openLibrary(section.id);
    header.append(library);
  }
  const actions=section.querySelector('[data-page-actions],[data-batch="routine_save"]');
  if(actions)header.append(actions);
  section.prepend(header);
}
const smallView=matchMedia('(max-width:960px), (max-height:720px)');
function placeDock(){
  const section=$(current);
  const area=section.matches('[data-run-area]')?section:
    section.querySelector('[data-run-area]')||section.parentElement;
  const dock=$('runDock');
  // Give compact windows a dedicated row outside the scroll area. In a large
  // window the row stays attached to the cards, unless a live stop could be lost.
  const separated=(smallView.matches||state.status.running)&&['task','routine','devices'].includes(current);
  const parent=separated?section.parentElement:area;
  if(dock.parentElement!==parent)parent.append(dock);
}
smallView.addEventListener('change',placeDock);
function navigation() {
  const link=all('nav a').find(el=>el.hash===location.hash)||document.querySelector('nav a');
  const next=link.hash.slice(1);
  if(current!==next)$('notice').hidden=true;
  current=next;
  const section=$(current);
  section.querySelector('header').after($('banner'),$('notice'));
  // Move one set of bound buttons. Polling never recreates or repositions them.
  controls();
  for (const a of all('nav a')) a===link?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current');
  for(const view of all('main > section'))view.hidden=view!==section;
  section.scrollTop=0;
  const nav=link.parentElement;
  const bounds=nav.getBoundingClientRect(), tab=link.getBoundingClientRect();
  if(tab.left<bounds.left||tab.right>bounds.right){
    nav.scrollLeft+=(tab.left+tab.right-bounds.left-bounds.right)/2;
  }
  if(current!=='home') hidePreview();
  else if(online && previewWanted && !document.hidden) loadPreview();
  window.scrollTo(0,0);
  if (current==='log') showLog(true);
  if(online)batchState();
}
function questControls(){
  const farm=draft.mode==='farm', unsaved=edited('task');
  const job=state.farmJob||{};
  const marked=farm&&job.quest===draft.quest&&job.runs===draft.runs&&Number.isInteger(job.done)&&job.done>=0;
  const done=marked&&job.done>=job.runs;
  const blocked=marked&&!done&&!!state.farmReason;
  const progress=marked?job.done+' / '+job.runs:'';
  const mark=document.querySelector('[data-command=mark]');
  mark.classList.toggle('primary',!marked&&!unsaved);
  put('markLabel',marked?'重新标记':'标记关卡');
  put('draftLabel',unsaved?'未保存':!farm?'已保存':done?'已完成':!marked?'待标记':blocked?'待核对':'已标记');
  put('planTitle',farm?(draft.quest.trim()||'指定关卡'):'推进主线');
  put('planSummary',[!farm?'自动跟随主线':marked?'已完成 '+progress+' 次':'重复 '+(draft.runs||'—')+' 次',
    '第 '+state.config.party+' 队','助战'+(draft.support==='auto'?'自动判断':' · '+roles[draft.support])].join('　'));
  put('markHint',unsaved?'先保存关卡，再核对标记。':!marked?
    (state.farmReason||'打开游戏关卡列表，标记后即可启动。'):
    (done?'本轮已完成。':blocked?state.farmReason+'。':job.done?'可继续本轮。':'可以启动。')+'重新标记将清零进度。');
  put('startLabel',!farm?'启动主线':unsaved?'启动刷本':done?'已完成 '+progress:
    blocked?'待核对关卡':!marked?'请先标记':job.done?'继续刷本 '+progress:'启动刷本');
  return !farm||(marked&&!done&&!blocked);
}
function showDevice(){
  const link=$('deviceHealth');
  link.hidden=readOnly()||!online||current==='devices';
  if(checkedDevice&&(checkedDevice.device!==state.directory?.device||!online))checkedDevice=null;
  const c=checkedDevice;
  if(!c){
    put('deviceHealth','设备未核对 →');
    put('deviceStatus','仅检查已连接的设备，不启动游戏。');
    return;
  }
  const label=!c.connected?'未连接':c.foreground===true?'FGO 在前台':c.foreground===false?'FGO 不在前台':'前台未知';
  const instance=c.index==null?'ADB':'MuMu '+c.index;
  const stale=Date.now()-c.at>60000;
  put('deviceHealth',stale?'设备待复核 →':instance+' · '+label+' →');
  put('deviceStatus',[clock(c.at/1000)+' 核对',instance,c.serial,label,stale?'请重新核对':''].filter(Boolean).join(' · '));
}
$('checkDevice').onclick=async()=>{
  const device=state.directory?.device;
  checkedDevice=null;
  const result=await execute('device_check',{});
  if(result?.check&&device===state.directory?.device)checkedDevice={...result.check,device,at:Date.now()};
  showDevice();
};
function controls() {
  supportView();
  batchControls();
  const live=state.status.running;
  const ro=readOnly();
  placeDock();
  for(const b of all('.openPlans'))b.disabled=ro||!online||!!pending;
  $('checkDevice').disabled=ro||!online||!!pending||live;
  const stopOK=online && !ro && (live||['start','launch','routine_start','follow_apply'].includes(pending)) && pending!=='stop';
  const start=document.querySelector('[data-command="start"]');
  const daily=document.querySelector('[data-batch="routine_start"]');
  const stop=document.querySelector('[data-command="stop"]');
  start.hidden=current!=='task';
  daily.hidden=current!=='routine';
  stop.hidden=!live&&!stopOK&&!['task','routine'].includes(current);
  $('runDock').classList.toggle('hasRun',!stop.hidden);
  const ready=questControls();
  const locks={start:edited('task')||!ready,mark:edited('task')||draft.mode!=='farm',compose:edited('team'),recommend:edited('team'),
    train:edited('team')||edited('safe')||!state.config.auto_train||!state.config.train_ids.length};
  for(const b of all('[data-command]')){
    const cmd=b.dataset.command;
    b.disabled=cmd==='stop'?!stopOK:!online||ro||!!pending||!!locks[cmd]||(live&&cmd!=='recommend');
  }
  pageControls(live,ro);
  for(const el of [$('readStrength'),$('readCE')])el.disabled=!online||ro||live||!!pending;
  for (const el of all('[data-field], [name=mode], .fruit input')) {
    el.disabled=!baseline||pending==='save_page';
  }
  const warn=[];
  if (!online) warn.push('本地服务未连接。紧急停止可运行 stop.cmd。');
  if (live && !ro && Date.now()/1000-state.status.updated>30) warn.push('进程仍在运行，状态超过 30 秒没有更新。');
  $('banner').hidden=!warn.length;
  $('banner').textContent=warn.join(' ');
  put('connection',ro?'演示模式 · 仅预览':!online?'控制台离线':pending?'正在处理…':live?'运行中':'控制台在线');
  $('connection').dataset.ok=online?'yes':'no';
  showDevice();
}
function dashboard() {
  const s=state.status, live=s.running;
  const job=s.farm?.runs?s.farm:null;
  const farming=s.routine||!!job;
  const title=s.quest||job?.quest||s.activity||(s.routine?'日常与材料':'暂无关卡记录');
  const phase=farming?null:title.match(/\s*·\s*(\d+)\s*\/\s*(\d+)\s*$/);
  put('quest',title.slice(0,phase?.index??title.length));
  put('runState',!online?'状态未知':live?(s.activity||'运行中'):s.reason?'待接手':s.status==='已完成'?'已完成':'已停止');
  $('runState').dataset.live=online && live?'yes':'no';
  put('runKind',(s.routine?'日常与材料':s.operation?'本机操作':job?'重复刷本':'主线任务')+(live?'':' · 上次记录'));
  const cfg=state.config;
  $('nextLine').hidden=live;
  put('nextPlan',(cfg.mode==='farm'?cfg.quest+' · '+cfg.runs+' 次':'推进主线')+'　→');
  const step=Number(job?.done??phase?.[1]), total=Number(job?.runs??phase?.[2]);
  $('progress').hidden=!(step>=(job?0:1) && step<=total && total<=999);
  if (!$('progress').hidden) {
    const pieces=Math.min(total,24);
    const complete=job?Math.floor(step*pieces/total):Math.floor((step-1)*pieces/total);
    $('segments').replaceChildren(...Array.from({length:pieces},(_,i)=>node('i',null,!job&&i===complete?'current':i<complete?'passed':'')));
    put('step',job?'已完成 '+step+' / '+total+' 次':'第 '+step+' / '+total+' 段');
  }
  put('detail',[s.last && '最近动作 · '+s.last,s.updated && clock(s.updated)+' 更新'].filter(Boolean).join('　'));
  $('reason').hidden=!s.reason;
  if($('reason').dataset.last!==String(s.reason||'')){
    $('reason').dataset.last=s.reason||'';
    guideMessage($('reason'),s.reason||'');
  }
  put('wins',metric(s.settlements));
  put('wave',s.wave?.replace('/',' / '));
  put('attempt',metric(s.attempt));
  put('apples',s.apples?metric(Object.values(s.apples).reduce((a,b)=>a+Number(b),0)):null);
  put('usedParty',s.party?'第 '+s.party+' 队':null);
  put('enemy',cls[s.enemy]||s.enemy);
  put('strategy',roles[s.mode]||s.mode);
  put('support',s.support);
  put('loss',s.key||s.quest?(s.retries?.total||0)+' 次':null);
  const recent=state.logs.filter(l=>!l.includes('等待 ')).slice(-5).reverse();
  const logKey=JSON.stringify(recent);
  if(lastRecent!==logKey){
    lastRecent=logKey;
    const list=recent.map(l=>{
      const m=l.match(/^(?:\d{4}-\d\d-\d\d )?(\d\d:\d\d:\d\d)(?:[.,]\d+)?\s+(.*)$/);
      const item=node('li');
      item.append(node('time',m?.[1]||'--:--:--'),node('span',m?.[2]||l));
      item.title=l;
      return item;
    });
    $('latest').replaceChildren(...list.length?list:[node('li','暂无操作记录','empty')]);
  }
  $('togglePreview').disabled=!state.preview||readOnly()||!online;
  if ($('togglePreview').disabled) hidePreview();
  if (previewWanted && current==='home' && !document.hidden){
    if ($('preview').hidden || (Date.now()-lastPreview>=3000 && renderedFrame!==state.previewAt)) loadPreview();
    else previewCaption();
  }
}
function hidePreview() {
  renderedFrame=0;
  $('previewHint').dataset.stale='no';
  $('preview').hidden=true;
  $('preview').removeAttribute('src');
  put('togglePreview','显示截图');
  put('previewHint',readOnly()?'演示模式下不会读取模拟器画面。':!online?'连接恢复后再读取画面。':
    !state.preview?'等待模拟器画面。':previewWanted?'正在获取新画面。':'已隐藏本机画面。');
}
function previewCaption(){
  const age=renderedFrame ? Date.now()/1000-renderedFrame : Infinity;
  const stale=!state.status.running || age>30;
  $('previewHint').dataset.stale=stale?'yes':'no';
  const stamp=renderedFrame ? new Date(renderedFrame*1000).toLocaleString('zh-CN',{hour12:false}):'时间未知';
  put('previewHint',(stale?'历史截图 · ':'截图时间 · ')+stamp+'　'+(stale?'请以模拟器当前画面为准。':'本机原图可能包含昵称，分享前请检查。'));
}
function loadPreview() {
  if (!state.preview||readOnly()||!online||current!=='home') return;
  lastPreview=Date.now();
  renderedFrame=state.previewAt||0;
  $('preview').src='/preview.jpg?t='+lastPreview;
  $('preview').hidden=false;
  put('togglePreview','隐藏截图');
  previewCaption();
}
$('togglePreview').onclick=()=>{
  previewWanted=$('preview').hidden;
  if(previewWanted)loadPreview();else hidePreview();
};
$('preview').onerror=hidePreview;
document.addEventListener('visibilitychange',()=>{
  if (!document.hidden && current==='home' && online && !pending && !readOnly()) refresh();
});
function showLog(force=false) {
  if (current!=='log'||(frozen&&!force)) return;
  const query=$('logQuery').value.toLowerCase();
  const rows=$('source').value==='logs'?state.logs:state.events.map(e=>[
    e.time?.replace('T',' '),e.event,e.quest,e.support,e.reason,e.note].filter(Boolean).join('  '));
  const lines=rows.filter(l=>l.toLowerCase().includes(query));
  const rendered=lines.join('\n')||'没有匹配的记录';
  if (!force && rendered===lastLog) return;
  put('lines',lines.length+' 条');
  put('console',rendered);
  lastLog=rendered;
  $('console').scrollTop=$('console').scrollHeight;
}
$('freeze').onclick=()=>{
  frozen=!frozen;
  put('freeze',frozen?'继续滚动':'暂停滚动');
  if (!frozen) showLog(true);
};
$('logQuery').oninput=$('source').onchange=()=>showLog(true);
function syncForm() {
  for (const el of all('[data-field]')) {
    const value=draft[el.dataset.field];
    if (el.type==='checkbox') el.checked=value;
    else el.value=value;
  }
  for (const el of all('[name=mode]')) el.checked=el.value===draft.mode;
  for (const el of all('.fruit input')) el.checked=draft.apples.includes(el.value);
  summaries();
  roster();
}
function summaries() {
  const saved=state.config;
  $('task').classList.toggle('customEnemy',!!draft.enemy||draft.target==='single');
  $('task').classList.toggle('customBonus',draft.farm_bonus!=='power');
  put('taskEnemyLabel',draft.mode==='story'&&!draft.enemy?'自动识别':(cls[draft.enemy]||'自动职阶')+' · '+(draft.target==='single'?'单体':'群体'));
  put('taskBonusLabel',byField('farm_bonus').selectedOptions[0]?.textContent||'战力优先');
  put('fruitHint',(saved.overflow==='auto'?'满仓自动变还 · ':'')+(saved.apples.length?'允许 '+saved.apples.length+' 种果实 →':'不使用果实 →'));
  $('farm').hidden=draft.mode!=='farm';
  $('storyHint').hidden=draft.mode==='farm';
  put('formationHint','第 '+saved.party+' 队 · '+(saved.auto_party?'自动选人':'自定义 '+saved.team.length+' 人'));
  put('trainHint','管理强化名单（'+saved.train_ids.length+' 人）→');
  const slots=[];
  for (let pos=0;pos<6;pos++) {
    const offset=pos>2?pos-1:pos, id=draft.team[offset];
    const el=node('li',null,pos===2?'help':id?'filled':'');
    el.append(node('small',(pos<3?'前排 ':'后备 ')+(pos+1)));
    if (pos===2) el.append(node('strong',roles[saved.support]||'自动'),node('small','助战'));
    else if (id) {
      const button=node('button','移除');
      button.setAttribute('aria-label','移除'+named(id));
      button.onclick=()=>{draft.team.splice(offset,1);draft.auto_party=false;changed(true);};
      el.append(node('strong',named(id)),button);
    } else el.append(node('small',draft.auto_party?'自动选人':'未选择'));
    slots.push(el);
  }
  $('slots').replaceChildren(...slots);
  const goals=Object.entries(draft.bond_goals);
  put('bondSummary','本机目标 '+goals.length+' 名 · 预计达标 '+goals.filter(([id,g])=>!bondLeft(id,g)).length+' 名');
  $('bondResult').hidden=true;
}
function changed(refresh=false) {
  // When a conflicting edit is reverted, show the latest saved value immediately.
  for(const k of Object.keys(defaults)){
    const saved=state.config[k];
    if(signature(saved)===signature(original[k]))continue;
    if(signature(draft[k])===signature(original[k])||signature(draft[k])===signature(saved)){
      original[k]=structuredClone(saved);
      draft[k]=structuredClone(saved);
      refresh=true;
    }
  }
  safeFields();
  dirty=Object.keys(pages).some(edited);
  $('recommended').hidden=true;
  if (refresh) syncForm(); else summaries();
  controls();
}
function reset() {
  original=configOf(state.config);
  draft=structuredClone(original);
  baseline=signature(original);
  page=0;
  changed(true);
}
function resetPage(scope){
  for(const k of pages[scope].keys){
    original[k]=structuredClone(state.config[k]);
    draft[k]=structuredClone(state.config[k]);
  }
  $('notice').hidden=true;
  changed(true);
}
for (const el of all('[data-field], [name=mode], .fruit input')) {
  el.oninput=()=>{
    if (el.name==='mode') {
      draft.mode=el.value;
      // A hidden invalid count must never prevent saving main story mode.
      if(draft.mode==='story'&&(!draft.runs||!byField('runs').validity.valid)){
        draft.runs=original.runs;
        byField('runs').value=draft.runs;
      }
    }
    else if (el.dataset.field) draft[el.dataset.field]=el.type==='checkbox'?el.checked:
      el.type==='number'||el.dataset.field==='party'?(el.value===''?null:Number(el.value)):el.value;
    else draft.apples=all('.fruit input:checked').map(x=>x.value);
    changed(el.dataset.field==='locked');
  };
}
const has=(key,id)=>draft[key].includes(id);
const allowed=id=>!has('deny',id)&&(!draft.allow.length||has('allow',id))&&(draft.locked||selected(id)?.locked===false);
function toggle(key,id,add) {
  draft[key]=draft[key].filter(x=>x!==id);
  if (add) draft[key].push(id);
}
function bondLeft(id,g){
  return Math.max(0,g.left-Math.max(0,(state.bondTotals?.[id]||0)-g.base));
}
$('bondPlan').onclick=async()=>{
  if(readOnly())return notify('请在本机控制台规划羁绊。',true);
  const config=scopedConfig('team');
  config.team=config.team.slice(0,2);
  const sig=signature(draft);
  const result=await execute('bond_plan',{config});
  if(!result?.bondPlan||sig!==signature(draft))return;
  const p=result.bondPlan, box=$('bondResult');
  const apply=node('button','采用后排');
  const count=node('button','采用后排并填入重复刷本次数');
  apply.onclick=()=>{
    draft.team=p.team.slice();draft.auto_party=false;changed(true);
    notify('已更新编队草稿，请保存编队并写入空队。');
  };
  count.onclick=()=>{
    draft.team=p.team.slice();draft.auto_party=false;
    draft.runs=Math.min(999,p.runs);changed(true);
    notify('请保存编队。次数已填入「主线与指定关卡」草稿，需在那一页单独保存。');
  };
  box.replaceChildren(node('p',p.bench.map(([id,n])=>named(id)+' 约 '+n+' 场').join(' · ')),
    node('p','从者 COST '+p.cost+' · 预计 '+p.runs+' 场后首位达标，再规划轮换。'),apply,count);
  box.hidden=false;
};
function safeFields(){
  const burn=draft.overflow==='auto';
  $('burnOptions').hidden=$('burnWarning').hidden=!burn;
  $('trainOptions').hidden=!draft.auto_train;
  // Retain valid drafts across toggles. Unfinished numbers must not block a safer choice.
  for(const el of all('#safe [hidden] [data-field][type=number]')){
    const key=el.dataset.field,value=draft[key];
    if(Number.isInteger(value)&&value>=Number(el.min)&&value<=Number(el.max))continue;
    el.value=draft[key]=original[key];
  }
}
function rosterView(view){
  if(view===uiPref('roster','list'))return;
  setUiPref('roster',view);
  roster();
}
for(const button of all('[data-roster-view]'))button.onclick=()=>rosterView(button.dataset.rosterView);
function focusRosterList(){
  rosterView('list');
  for(const key of ['filter','classFilter','listFilter'])$(key).value='';
  page=0;
  roster();
  $('warehouse').scrollIntoView({block:'start'});
  $('filter').focus({preventScroll:true});
}
$('bondList').onclick=focusRosterList;
$('trainHint').onclick=e=>{
  if(e.ctrlKey||e.shiftKey||e.altKey||e.metaKey)return;
  if(location.hash==='#team')focusRosterList();
  else window.addEventListener('hashchange',()=>{if(current==='team')focusRosterList();},{once:true});
};
function roster() {
  const view=uiPref('roster','list'),grid=view==='grid';
  $('roster').dataset.view=view;
  for(const button of all('[data-roster-view]'))button.setAttribute('aria-pressed',String(view===button.dataset.rosterView));
  const q=$('filter').value.toLowerCase(), c=$('classFilter').value, list=$('listFilter').value;
  const units=state.roster.filter(u=>(!q||(u.name+' '+u.id).toLowerCase().includes(q))&&
    (!c||c===u.class_name)&&(!list||has(list,String(u.id))));
  put('unitCount','共 '+state.roster.length+' 名');
  const pages=Math.max(1,Math.ceil(units.length/12));
  page=Math.max(0,Math.min(page,pages-1));
  put('pageCount',units.length+' 条 · '+(page+1)+' / '+pages+' 页');
  $('prev').disabled=!page;
  $('next').disabled=page+1>=pages;
  const rows=units.slice(12*page,12*page+12).map(u=>{
    const id=String(u.id), name=u.name||'待校正', row=node('li');
    const identity=node('div',null,'unitIdentity'),job=cls[u.class_name]||u.class_name||'未知';
    const badge=node('span',job.slice(0,1),'portrait classBadge');
    badge.setAttribute('aria-hidden','true');
    if (!readOnly() && /^portraits\/[a-zA-Z0-9_-]+\.png$/.test(u.portrait)) {
      const avatar=node('img',null,'portrait');
      avatar.alt='';
      avatar.loading='lazy';
      const art=/^portraits\/card_[a-zA-Z0-9_-]+\.png$/.test(u.art)?u.art:null;
      avatar.onerror=()=>{
        if(avatar.getAttribute('src')==='/'+u.portrait)avatar.replaceWith(badge);
        else avatar.src='/'+u.portrait;
      };
      avatar.src='/'+(art||u.portrait);
      identity.append(avatar);
    }else identity.append(badge);
    const edit=node('button',name,'name');
    edit.title='校正 '+id;
    edit.onclick=()=>editUnit(u);
    const copy=node('div');
    const lock=u.locked?'已锁定':u.locked===false?'未锁定':'锁定未知';
    copy.append(edit,node('small',[job,roles[u.role]||'待校正',grid?'Lv.'+(u.level??'?'):lock].join(' · ')));
    if(!grid){
      const levels=Array.isArray(u.skills)&&u.skills.length===3&&u.skills.every(v=>Number.isInteger(v)&&v>=0&&v<=10);
      copy.append(node('small','等级 '+(u.level??'?')+' / '+(u.max_level??'?')+' · COST '+(u.cost??'—')),
        node('small',levels?'技能 '+u.skills.map(v=>v||'未解锁').join(' / '):'技能未记录'));
    }
    identity.append(copy);
    const member=has('team',id);
    const add=node('button',member?'移除':'加入','rosterPick');
    add.setAttribute('aria-label',member?'移除 '+name:'加入 '+name);
    add.disabled=!member&&(!allowed(id)||draft.team.length>=5);
    if(add.disabled)add.title=!allowed(id)?'名单或锁定条件不符':'已选满 5 名自有从者';
    add.onclick=()=>{toggle('team',id,!member);draft.auto_party=false;changed(true);};
    row.classList.toggle('inTeam',member);
    row.append(identity);
    if(grid){
      row.append(add);
      return row;
    }
    const policy=node('select');
    policy.setAttribute('aria-label',name+' 名单');
    options(policy,{'':'默认',allow:'白名单',deny:'黑名单'});
    policy.value=has('deny',id)?'deny':has('allow',id)?'allow':'';
    policy.onchange=()=>{
      for (const value of ['allow','deny']) toggle(value,id,policy.value===value);
      changed(true);
    };
    const train=node('input');
    train.type='checkbox';
    train.checked=has('train_ids',id);
    train.setAttribute('aria-label','允许强化 '+name);
    train.onchange=()=>{toggle('train_ids',id,train.checked);changed(Boolean(list));};
    const restrictions=node('div',null,'unitRules'),training=node('label',null,'inline');
    training.append(train,'可强化');
    restrictions.append(node('small','名单'),policy,training);
    const goal=draft.bond_goals[id], cell=node('div',null,'unitBond'), left=node('input'), rank=node('select');
    left.type='number';left.min=1;left.max=100000000;left.placeholder='未设置';
    left.setAttribute('aria-label',name+' 羁绊差值');
    left.value=goal?.left??'';
    options(rank,{1:'普通',2:'优先',3:'最高'});
    rank.value=String(goal?.priority||1);
    rank.setAttribute('aria-label',name+' 羁绊优先级');
    const hint=node('small');
    function update(){
      const g=draft.bond_goals[id];
      rank.disabled=!g;
      hint.textContent=g?'估计剩余 '+bondLeft(id,g)+' 点':'';
    }
    left.onchange=()=>{
      if(!left.validity.valid){left.value=draft.bond_goals[id]?.left??'';return notify('请填正整数。',true);}
      if(!left.value)delete draft.bond_goals[id];
      else draft.bond_goals[id]={left:Number(left.value),priority:Number(rank.value),base:state.bondTotals?.[id]||0};
      update();changed();
    };
    rank.onchange=()=>{draft.bond_goals[id].priority=Number(rank.value);changed();};
    update();
    cell.append(node('small','羁绊差值 / 优先级'),left,rank,hint);
    row.append(restrictions,cell,add);
    return row;
  });
  if (!rows.length) {
    rows.push(node('li',state.roster.length?'没有符合条件的从者。':'暂无从者记录，请先扫描仓库。','empty'));
  }
  $('roster').replaceChildren(...rows);
}
for(const id of ['filter','classFilter','listFilter']) $(id).oninput=()=>{page=0;roster();};
$('prev').onclick=()=>{page--;roster();};
$('next').onclick=()=>{page++;roster();};
function editUnit(u) {
  if (!online || state.status.running || readOnly() || pending)
    return notify(readOnly()?'演示模式不修改仓库。':'请连接本地服务，停止脚本后再校正。',true);
  editId=String(u.id);
  for (const name of ['name','class_name','role']) $('editForm').elements[name].value=u[name]||'';
  const cost=$('editForm').elements.cost;
  cost.value='';
  cost.options[0].textContent='保留原值（'+(u.cost??'未知')+'）';
  $('edit').showModal();
}
$('cancelEdit').onclick=()=>$('edit').close();
$('editForm').onsubmit=e=>{
  e.preventDefault();
  const data=Object.fromEntries(new FormData(e.target));
  if (!data.name.trim()||!data.class_name||!data.role) return;
  if (data.cost==='') delete data.cost;
  else data.cost=Number(data.cost);
  $('edit').close();
  execute('rename',{id:editId,...data});
};
function invalidNumber(scope){
  return all('#'+scope+' [data-field][type=number]').find(el=>
    !(el.dataset.field==='runs'&&draft.mode!=='farm')&&(!el.value||!el.validity.valid));
}
function validate(scope='task') {
  if(scope==='task'&&draft.mode==='farm'&&!draft.quest.trim())return '填写上方关卡标题，或切换为推进主线。';
  const el=invalidNumber(scope);
  if(el)return '请检查'+el.parentElement.textContent.trim()+'，可填 '+el.min+' 到 '+el.max+' 的整数。';
  if(scope==='team'){
    if(!draft.auto_party&&!draft.team.length)return '请加入自有从者或启用自动选人。';
    if(draft.team.some(id=>!allowed(id)||!selected(id)))return '编队成员与名单或锁定限制冲突。';
    if(draft.train_ids.some(id=>!allowed(id)||!selected(id)))return '强化名单与仓库或人选限制冲突。';
    if(!draft.train_ids.length&&state.config.auto_train)return '请先在资源保护关闭经验强化，再清空强化名单。';
  }
  if(scope==='safe'&&draft.auto_train&&!state.config.train_ids.length)
    return '请先在从者与编队勾选可强化对象并保存编队。';
  return '';
}
async function savePage(scope){
  if(!edited(scope)||hasConflict(scope)||state.status.running||pending||!online||readOnly())return;
  const error=validate(scope);
  if(error){
    notify(error,true);
    const target=scope==='task'&&draft.mode==='farm'&&!draft.quest.trim()?byField('quest'):
      invalidNumber(scope)||byField(scope==='team'?'auto_party':'auto_train');
    const detail=target.closest('details');
    if(detail)detail.open=true;
    target.scrollIntoView({block:'center'});
    target.focus({preventScroll:true});
    return;
  }
  const keys=changedKeys(scope);
  const fields=obj=>Object.fromEntries(keys.map(k=>[k,structuredClone(obj[k])]));
  return execute('save_page',{page:scope,changes:fields(draft),base:fields(original)});
}
function recommend(team) {
  const box=$('recommended');
  box.hidden=false;
  box.replaceChildren(node('p',team.length?'推荐人选 · '+team.map(u=>u.name||u.id).join('、'):'未找到符合条件的从者。'));
  if (team.length>0 && team.length<=5) {
    const adopt=node('button','应用到自定义阵容');
    adopt.onclick=()=>{draft.team=team.map(u=>String(u.id)); draft.auto_party=false; changed(true);};
    box.append(adopt);
  }
}
async function confirmAction(title, message) {
  const el=$('confirm');
  put('confirmTitle',title);
  put('confirmText',message);
  el.returnValue='';
  el.showModal();
  return new Promise(resolve=>el.onclose=()=>resolve(el.returnValue==='accept'));
}
let libraryScope='',libraryRevision='';
function planDetails(p){
  if(p.mode)return [p.mode==='story'?'主线':p.quest+' × '+p.runs,
    '助战'+(roles[p.support]||'自动'),cls[p.enemy],p.mode==='farm'&&p.farm_bonus!=='power'?
      byField('farm_bonus').querySelector('option[value="'+p.farm_bonus+'"]')?.textContent:''].filter(Boolean).join(' · ');
  const extra=p.kind==='event'?('活动 · '+p.stage):p.kind==='resource'?p.resource:p.kind==='servant'?p.servant:'';
  return [p.stockpile?'囤资源 · 不吃苹果':Object.keys(flagLabels).filter(k=>p[k]).map(k=>flagLabels[k]).join('、'),
    extra,'最多 '+p.limit+' 战'].filter(Boolean).join(' · ');
}
function libraryBusy(value){
  for(const el of all('#library button,#library input'))el.disabled=value;
}
async function changeLibrary(action,attrs={}){
  const scope=libraryScope;
  libraryBusy(true);
  try{
    const result=await execute(action,{scope,revision:libraryRevision,...attrs});
    if(!$('library').open||libraryScope!==scope)return;
    if(!result){
      if(action==='plan_list'){
        $('library').close();
        notify($('libraryNotice').textContent||'读取方案失败，请检查控制台连接后重试。',true);
      }
      return;
    }
    libraryRevision=result.revision;
    $('planName').value='';
    const rows=result.plans.map(({name,plan})=>{
      const row=node('div',null,'planRow'), use=node('button','载入'),remove=node('button','删除');
      const desc=node('div');
      desc.append(node('strong',name),node('small',planDetails(plan)));
      row.append(desc,use,remove);
      use.onclick=async()=>{
        if((scope==='task'?edited('task'):routineDirty)&&
          !await confirmAction('载入「'+name+'」','本页有未保存的更改。载入后将替换本页草稿。'))return;
        libraryBusy(true);
        try{
          if(scope==='task'){
            for(const k of pages.task.keys)draft[k]=plan[k];
            changed(true);
          }else await applyRoutineDraft(plan);
          $('library').close();
          notify('已载入「'+name+'」。'+(scope==='task'?'核对后保存关卡。':'预览后可仅运行一次。'));
        }catch(e){notify(e.message,true);}
        finally{libraryBusy(false);}
      };
      remove.onclick=async()=>{
        if(await confirmAction('删除「'+name+'」','只删除本机收藏，当前设置、任务进度和定时不变。'))
          await changeLibrary('plan_remove',{name});
      };
      return row;
    });
    $('libraryList').replaceChildren(...(rows.length?rows:[node('p','暂无方案，可在上方保存本页设置。','empty')]));
    $('planForm').onsubmit=async event=>{
      event.preventDefault();
      const name=$('planName').value.trim();
      if(!name)return notify('请先填写方案名称。',true);
      const issue=scope==='task'?validate('task'):dailyIssue();
      if(issue)return notify(issue,true);
      const plan=scope==='task'?Object.fromEntries(pages.task.keys.map(k=>[k,draft[k]])):readBatch();
      if(result.plans.some(p=>p.name===name)&&
        !await confirmAction('替换「'+name+'」','同名方案将更新为本页当前设置。'))return;
      await changeLibrary('plan_put',{name,plan});
    };
  }finally{libraryBusy(false);}
}
async function openLibrary(scope){
  libraryScope=scope;
  libraryRevision='';
  put('libraryTitle',scope==='task'?'我的关卡方案':'我的日常方案');
  put('libraryHelp',scope==='task'?'保存本页关卡和助战设置。载入后请核对标记，编队和资源设置不变。':
    '保存日常、材料或活动目标。载入只改本页草稿，默认方案和定时不变。');
  $('libraryNotice').textContent='';
  $('libraryList').replaceChildren();
  $('planForm').onsubmit=e=>e.preventDefault();
  $('library').showModal();
  await changeLibrary('plan_list');
}
$('libraryClose').onclick=()=>$('library').close();
const confirms={
  scan:()=> '请打开从者选择页。脚本将翻页读取仓库，扫描时请勿操作游戏。',
  train:()=> '将从 '+draft.train_ids.map(named).join('、')+' 中选择一名符合条件的从者强化一批。等级上限 '+draft.level_cap+'，可能消耗经验卡和量子。请确认已打开强化对象选择页。',
  compose:()=> '将写入第 '+draft.party+' 队。'+(draft.auto_party?'按自动推荐编队。':'自有人选为 '+draft.team.map(named).join('、')+'。')+'请确认队伍确认页显示目标队伍，助战位在第 3 位，其余 5 位为空。',
  mark:()=> '标记当前关卡列表里的「'+draft.quest+'」，计划刷本 '+draft.runs+' 次。重新标记会将已完成次数清零。'
};
for (const button of all('[data-command]')) button.onclick=async()=>{
  const cmd=button.dataset.command;
  if (button.disabled) return;
  const atOpen=baseline;
  let prompt=confirms[cmd]?.();
  if(cmd==='start'&&(edited('team')||edited('safe'))){
    prompt='其他页面有未保存的更改。本次按已保存的队伍与资源设置执行。'+savedPolicy();
  }
  if(prompt&&!await confirmAction(button.textContent,prompt))return;
  if(button.disabled||(cmd!=='stop'&&atOpen!==baseline))return notify('设置或运行状态已改变，请检查后重试。',true);
  execute(cmd,{});
};
function savedPolicy(stockpile=false){
  const cfg=state.config;
  const fruitNames={gold:'黄金',silver:'白银',bronze:'青铜',copper:'赤铜'};
  const fruit=stockpile||!cfg.apples.length?'不吃苹果':'允许使用'+cfg.apples.map(k=>fruitNames[k]).join('、')+'果实';
  const overflow={stop:'满仓暂停',review:'满仓时进入变还页并暂停',auto:'满仓自动变还 '+cfg.burn_count+' 张种火'};
  return '第 '+cfg.party+' 队 · '+fruit+' · '+overflow[cfg.overflow]+'。';
}
$('readCE').onclick=async()=>{
  const field=byField('farm_bonus'), goal=field.value, box=$('ceChoices');
  box.replaceChildren();
  if(goal==='power')return notify('请先选择周回收益类型。',true);
  const data=await execute('ce_preview',{});
  for(const [token,png] of Object.entries(data?.strips||{})){
    const btn=document.createElement('button'), img=document.createElement('img');
    img.src='data:image/png;base64,'+png;
    img.width=182;
    img.alt='登记这张满破礼装';
    btn.append(img);
    btn.onclick=async()=>{
      if(field.value!==goal)return notify('收益类型已变，请重新读取。',true);
      if(!confirm('已在游戏确认这张礼装满破且加成是'+field.selectedOptions[0].text+'？将覆盖本机同类样本。'))return;
      if(await execute('ce_save',{goal,token}))box.replaceChildren();
    };
    box.append(btn);
  }
};
$('readStrength').onclick=async()=>{
  const picker=$('strengthChoice');
  picker.disabled=true;
  picker.replaceChildren(new Option('请选择当前页的从者',''));
  const data=await execute('strength_list',{});
  if(!data?.options?.length)return;
  for(const [name,ap] of data.options)picker.add(new Option(name.slice(4)+' · AP '+ap,name));
  picker.disabled=false;
};
$('strengthChoice').onchange=e=>{
  if(!e.target.value)return;
  draft.quest=e.target.value;
  draft.runs=1;
  changed(true);
};
async function execute(action, extra) {
  if (readOnly() || !online || !state.token || (pending && action!=='stop')) return;
  if (action==='rename' && state.status.running) return;
  pending=action;
  request++;
  controls();
  try {
    const resp=await fetch('/api/command',{
      method:'POST',headers:{'Content-Type':'application/json','X-Pilot-Token':state.token},
      body:JSON.stringify({action,...extra}),cache:'no-store',signal:AbortSignal.timeout(action==='launch'?225000:120000)
    });
    const data=await resp.json();
    if (!resp.ok||!data.ok) throw new Error(data.message||'操作未完成。');
    if(action==='save_page'){
      for(const k of Object.keys(extra.changes)){
        const saved=data.saved[k];
        if(signature(draft[k])===signature(extra.changes[k]))draft[k]=structuredClone(saved);
        original[k]=structuredClone(saved);
        state.config[k]=structuredClone(saved);
      }
      baseline=signature(state.config);
      changed(true);
    }
    if (action==='recommend' && Array.isArray(data.team)) recommend(data.team);
    if(!['catalog','plan_list'].includes(action))notify(data.message||'操作已完成。');
    return data;
  } catch(e) {
    notify(e.name==='TimeoutError'?'请求超时，实际结果未知。请核对日志，勿重复提交。':e.message,true);
  } finally {
    if (pending===action) pending='';
    await refresh();
  }
}
function present(data) {
  const before=JSON.stringify([state.roster,state.bondTotals]);
  state={...data, roster:data.roster||[], config:configOf(data.config), status:data.status||{},
    logs:data.logs||[],events:data.events||[]};
  online=true;
  const sig=signature(state.config);
  if(!baseline){
    preferences={...state.ui,...preferences};
    displayPreferences();
    reset();
  }
  else if(sig!==baseline){
    baseline=sig;
    changed(true);
  }else if(before!==JSON.stringify([state.roster,state.bondTotals])){summaries();roster();}
  if(batchProof&&proofPolicy!==policyKey())invalidate();
  controls();
  dashboard();
  batchState();
  showLog();
}
async function refresh() {
  if (demo) return present(sample());
  const seq=++request;
  try {
    const response=await fetch('/api/state',{cache:'no-store',signal:AbortSignal.timeout(6500)});
    if (!response.ok) throw new Error();
    const data=await response.json();
    if (!data.status||!data.config||(!data.demo&&!data.token)) throw new Error();
    if (seq===request) present(data);
  } catch {
    if (seq!==request) return;
    online=false;
    controls();
    hidePreview();
    put('runState','状态未知');
    $('runState').dataset.live='no';
  }
}
async function poll() {
  if (!pending) await refresh();
  if (!demo) setTimeout(poll,document.hidden?7000:2200);
}
// Batches have a separate, finite execution budget and an independent draft.
const flagLabels={launch:'启动游戏',login:'登录奖励',friend:'免费友情十连',weekly:'每周任务',daily:'每日任务',tickets:'每月呼符',store_ap:'存蓝苹果'};
const field=k=>$('r-'+k);
let proofPolicy='', initialized=false, guideCache=[], loadedCatalog=false, guideProof='', batchProof='', reportSig='';
const blockedLive=new Set(['device','device_reset','launch','routine_start','schedule']);
function policyKey(){
  const {mode,quest,runs,story_claims,...settings}=state.config;
  return signature([settings,state.directory?.device]);
}
function dailyIssue(dailyOnly=false){
  let r;
  try{r=readBatch(dailyOnly);}catch(e){return e.message;}
  if(r.kind==='none'&&!Object.keys(flagLabels).some(k=>k!=='launch'&&r[k]))
    return dailyOnly?'请先勾选要定时执行的日常。':'勾选日常、加刷关卡，或选「囤资源」。';
  if(!r.limit||!field('limit').validity.valid)return '战斗上限须为 1 至 999 的整数。';
  if(r.store_ap&&r.store_limit&&(!field('store_reserve').value||!field('store_reserve').validity.valid))
    return '请填写保留 AP，范围为 0 至 999。';
  if(r.kind==='resource'&&!r.resource)return '请输入要收集的资源名。';
  if(r.kind==='servant'&&!r.servant)return '请输入从者名或别名。';
  if(r.kind==='servant'&&!r.target_level&&!r.target_skills)return '请填写目标等级，或填入当前和目标技能。';
  if(r.target_level<r.level||r.target_skills?.some((goal,i)=>goal<r.skills[i]))return '目标等级或技能不能低于当前值。';
  if('runs'in r&&(!r.runs||!field('runs').validity.valid))return '请填写加刷次数，范围为 1 至 999。';
  for(const k of ['amount','max_war','level','target_level','ascension']){
    if(k in r&&!field(k).validity.valid)return '请检查「'+field(k).parentElement.textContent.trim()+'」的数值范围。';
  }
  if(dailyOnly&&(!field('hour').value||!field('hour').validity.valid))return '定时仅支持北京时间 4 至 23 点整。';
  return '';
}
function batchControls(){
  const issue=dailyIssue(),scheduled=dailyIssue(true);
  $('goPreview').disabled=!online||readOnly()||!!pending||!!issue;
  $('scheduleIssue').hidden=!scheduled;
  if(scheduled)put('scheduleIssue',scheduled);
  for(const b of all('[data-batch]')){
    const operation=b.dataset.batch;
    b.disabled=!online||readOnly()||!!pending||
      (blockedLive.has(operation)&&state.status.running)||
      (operation==='schedule'&&!!scheduled)||
      (operation==='schedule_off'&&!state.schedule?.enabled)||
      (operation==='routine_save'&&(!routineDirty||!!issue))||
      (operation==='guide_update'&&(!guideProof||guideProof!==$('guideText').value))||
      (operation==='routine_start'&&(!batchProof||!!issue));
  }
}
let customCycle,quickStockRequested=false, routineBaseline='', routineDirty=false;
function trackRoutine(saved){
  if(saved)routineBaseline=signature(saved);
  try{routineDirty=signature(readBatch())!==routineBaseline;}
  catch{routineDirty=true;}
  const tab=document.querySelector('nav a[href="#routine"]');
  tab.classList.toggle('modified',routineDirty);
  tab.title=routineDirty?'本页尚未保存':'';
}
function batchFields(){
  const saving=field('preset').value==='stockpile';
  const fixed={...Object.fromEntries(Object.keys(flagLabels).map(k=>[k,k!=='tickets'])),
    kind:'none',store_limit:'0',store_reserve:'0'};
  if(saving&&!customCycle)customCycle=Object.fromEntries(Object.keys(fixed).map(k=>
    [k,k in flagLabels?field(k).checked:field(k).value]));
  for(const k of Object.keys(fixed)){
    const el=field(k);
    el.disabled=saving;
    if(saving||customCycle)el[k in flagLabels?'checked':'value']=(saving?fixed:customCycle)[k];
  }
  if(!saving)customCycle=null;
  $('stockHint').hidden=!saving;
  $('cycles').hidden=saving;
  $('kindPicker').hidden=saving;
  $('storeCap').hidden=!field('store_ap').checked;
  $('storeKeep').hidden=!field('store_ap').checked||field('store_limit').value==='0';
  $('eventLink').hidden=field('kind').value!=='event';
  const kind=field('kind').value;
  $('runsPicker').hidden=kind!=='event'&&(kind!=='resource'||!!field('amount').value);
  field('runs').disabled=$('runsPicker').hidden;
  $('dataHint').hidden=!['servant','resource'].includes(kind);
  $('ticketCost').hidden=!field('tickets').checked;
  $('dailySafety').hidden=saving||!field('friend').checked;
  const extra=kind!=='none',dynamic=field('weekly').checked||field('daily').checked;
  $('budgetHint').hidden=!dynamic;
  $('dailyBudget').hidden=!dynamic&&!extra&&field('limit').validity.valid&&!!field('limit').value;
  put('budgetHint',extra?'先加刷，再做周常与每日。三项共用战斗上限。':'按任务进度补足场次，已完成的任务不会重刷。');
  const steps=['launch','login','friend','farm','weekly','daily','tickets','store_ap']
    .filter(k=>k==='farm'?extra:field(k).checked)
    .map(k=>k==='farm'?field('kind').selectedOptions[0].textContent:flagLabels[k]);
  const issue=dailyIssue();
  $('routineSummary').hidden=saving&&!issue;
  $('routineSummary').classList.toggle('needsInput',!!issue);
  put('routineSummary',issue||steps.join(' → '));
  for(const el of all('[data-kinds]'))el.hidden=!el.dataset.kinds.split(' ').includes(kind);
}
function invalidate(){
  batchProof='';
  $('planList').replaceChildren();
  trackRoutine();
  put('planMeta','预览后可运行本轮。');
  batchControls();
}
function fillRoutine(r){
  // Clear fields omitted by this profile, including optional inventory and skill targets.
  customCycle=null;
  for(const el of all('#routineSetup [id^="r-"]')){
    if(el.type==='checkbox')el.checked=false;
    else if(el.tagName==='SELECT')el.selectedIndex=0;
    else if('defaultValue' in el)el.value=el.defaultValue;
  }
  field('preset').value=r.stockpile?'stockpile':'custom';
  if(r.kind==='servant'&&r.target_level==null)field('target_level').value='';
  for(const [k,v] of Object.entries(r)){
    if(!field(k)||k==='hour'||k==='preset'||k==='stage'||(r.stockpile&&k!=='limit'))continue;
    if(k in flagLabels)field(k).checked=v;
    else if(k==='inventory')field(k).value=Object.entries(v).map(([key,n])=>key+'='+n).join('\n');
    else field(k).value=Array.isArray(v)?v.join('/'):v;
  }
  if(guideCache.length)stages(r.stage);
  batchFields();
}
async function applyRoutineDraft(r){
  if(!initialized||pending)throw Error('请等当前操作完成再载入方案。');
  if(!r||!['none','event','resource','servant'].includes(r.kind))throw Error('日常方案格式有误。');
  if(r.kind!=='none'&&!loadedCatalog)await loadCatalog();
  if(r.kind==='event'&&!guideCache.some(g=>g.id===r.event&&g.version===r.version&&g.stages.some(t=>t.id===r.stage)))
    throw Error('活动攻略或关卡已变更，请在「活动攻略」核实后重新选关。');
  if(r.difficulty&&![...field('difficulty').options].some(o=>o.value===r.difficulty))
    throw Error('当前资料中找不到该难度，请重新选择。');
  fillRoutine(r);
  invalidate();
}
let todaySig='';
function dailyTracking(){
  const s=state.schedule||{},report=state.report||{},today=state.today||{};
  put('scheduleState',s.enabled?(s.paused?'已暂停':'下次 · '+(s.next||'每天 '+s.hour+':00')):'未开启');
  put('scheduleDetail',s.enabled?[
    '每天 '+String(s.hour).padStart(2,'0')+':00',
    s.config?.stockpile?'囤资源 · 不吃苹果':Object.keys(flagLabels).filter(k=>s.config?.[k]).map(k=>flagLabels[k]).join('、'),
    '上限 '+s.config?.limit+' 次',s.ranToday?'今日已提交':'',s.paused?'请核实执行记录后再启用':''
  ].filter(Boolean).join(' · '):'保存默认方案不会启用或更新定时。');
  document.querySelector('[data-batch="schedule"]').textContent=s.enabled&&!s.paused?'更新定时':'启用定时';
  if(todaySig!==JSON.stringify(today)){
    todaySig=JSON.stringify(today);
    put('todayDate',[today.day,'北京时间每天 04:00 刷新'].filter(Boolean).join(' · '));
    const rows=(today.items||[]).map(item=>{
      const row=node('div',null,'dailyRecord');
      row.dataset.result=item.status;
      row.append(node('time',item.time),node('span',item.name||flagLabels[item.kind]),node('strong',item.status));
      if(item.detail)row.append(node('small',item.detail));
      return row;
    });
    $('todayItems').replaceChildren(...(rows.length?rows:[node('p','今天暂无执行记录')]));
  }
  $('latestBatch').hidden=!report.day;
  if(report.day&&reportSig!==JSON.stringify(report)){
    reportSig=JSON.stringify(report);
    $('batchReport').replaceChildren(node('strong',report.day+' · 已结算 '+report.done+' / '+report.limit+' 次'),
      ...[...(report.notes||[])].reverse().map(line=>node('p',line)),
      ...Object.entries(report.lines||{}).flatMap(([key,lines])=>[node('strong',flagLabels[key]||key),...lines.map(line=>node('p',line))]));
  }
}
function batchState(){
  if(!initialized){
    options(field('class_name'),{'':'自动匹配',...cls});
    fillRoutine(state.routine||{});
    if(state.schedule?.hour)field('hour').value=state.schedule.hour;
    initialized=true;
    // An event selector is populated only after loading the local catalog.
    try{routineBaseline=signature(readBatch());}catch{routineBaseline='';}
    if(quickStockRequested){
      field('preset').value='stockpile';
      batchFields();
      trackRoutine();
    }
  }
  dailyTracking();
  batchControls();
  if((current==='events'||(current==='routine'&&field('kind').value!=='none'))&&!loadedCatalog&&!readOnly()&&!pending)loadCatalog();
}
function readBatch(dailyOnly=false){
  const kind=dailyOnly?'none':field('kind').value, r={kind,limit:Number(field('limit').value)};
  if(field('preset').value==='stockpile')r.stockpile=true;
  for(const k of Object.keys(flagLabels))r[k]=field(k).checked;
  if(r.store_ap){
    r.store_limit=Number(field('store_limit').value);
    r.store_reserve=r.store_limit?Number(field('store_reserve').value):0;
  }
  if(kind==='event'){
    r.event=field('event').value;
    r.stage=field('stage').value;
    r.version=guideCache.find(g=>g.id===r.event)?.version;
    if(!r.version||!r.stage)throw Error('请先保存活动攻略并选择关卡。');
  }
  if(kind==='resource'){
    r.resource=field('resource').value.trim();
    if(field('difficulty').value)r.difficulty=field('difficulty').value;
    if(field('amount').value)r.amount=Number(field('amount').value);
  }
  if(kind==='servant'){
    r.servant=field('servant').value.trim();
    r.class_name=field('class_name').value;
    for(const k of ['level','target_level','ascension'])if(field(k).value)r[k]=Number(field(k).value);
    if(field('skills').value||field('target_skills').value){
      for(const k of ['skills','target_skills']){
        const v=field(k).value.trim().split(/[/，、,\s]+/).map(Number);
        if(v.length!==3||v.some(n=>!Number.isInteger(n)||n<1||n>10))throw Error('请同时填写当前、目标技能，例如 6/6/10。');
        r[k]=v;
      }
    }
  }
  if(kind==='event'||(kind==='resource'&&r.amount===undefined))r.runs=Number(field('runs').value);
  if(['resource','servant'].includes(kind)){
    if(field('max_war').value)r.max_war=Number(field('max_war').value);
    r.inventory=Object.create(null);
    for(const line of field('inventory').value.split(/\r?\n/)){
      if(!line.trim())continue;
      const m=line.trim().match(/^([^=：:]+?)\s*[=：:]\s*(\d+)$/);
      if(!m||m[1] in r.inventory)throw Error('材料有重复或格式错误，请每行写一项，如 QP=100。');
      r.inventory[m[1]]=Number(m[2]);
    }
  }
  return r;
}
function renderPlan(plan,r){
  const box=$('planList');
  box.replaceChildren();
  let left=r.limit,ap=0,planned=0;
  for(const t of plan.tasks){
    const runs=t.available_today===false?0:Math.min(left,t.runs);
    left-=runs;ap+=t.ap*runs;planned+=runs;
    const line=node('div',null,'line');
    line.append(node('strong',t.quest+' · '+runs+' 次 × '+t.ap+' AP'),
      node('p',[t.entry,t.chapter!==t.entry&&t.chapter,t.spot,t.resource,roles[t.target],cls[t.enemy]].filter(Boolean).join(' → ')),
      node('p',[t.reason,t.requires,t.available_today===false?'常规轮换未开放，跳过':''].filter(Boolean).join(' · ')));
    box.append(line);
  }
  const order=plan.order||plan.steps;
  const steps=order.map(s=>s==='farm'?'加刷 '+(plan.extraRuns??planned)+' 次（约 '+ap+' AP）':flagLabels[s]);
  const budget=order.includes('farm')||r.weekly||r.daily?'战斗上限 '+r.limit+' 次':'';
  const remaining=order.includes('farm')&&(r.weekly||r.daily)?'周常与每日预计剩余 '+(plan.remainingRuns??left)+' 次':'';
  put('planMeta',[steps.join(' → '),budget,remaining,
    savedPolicy(r.stockpile)].filter(Boolean).join('　'));
  if(plan.needs.length)box.append(node('p','缺口 · '+(plan.needs.filter(n=>n.missing).map(n=>n.resource+' '+metric(n.missing)+' '+n.unit).join('、')||'库存已满足')));
  for(const w of [...plan.warnings,plan.reason].filter(Boolean))box.append(node('p',w,'line'));
  proofPolicy=policyKey();
  batchProof=plan.ok&&JSON.stringify(readBatch())===JSON.stringify(r)?JSON.stringify(r):'';
  batchControls();
}
function stageDetails(){
  const g=guideCache.find(g=>g.id===field('event').value);
  const t=g?.stages.find(t=>t.id===field('stage').value);
  put('eventAdvice',t?[g.name+' v'+g.version,(t.opens||g.start)+' 至 '+(t.closes||g.end),t.drops.join('、'),t.strategy,t.requires].filter(Boolean).join(' · '):'请先导入攻略。');
}
function stages(value){
  const g=guideCache.find(g=>g.id===field('event').value);
  options(field('stage'),Object.fromEntries((g?.stages||[]).map(t=>[t.id,[t.spot,t.quest,t.ap+' AP'].filter(Boolean).join(' · ')])));
  if(g?.stages.some(t=>t.id===value))field('stage').value=value;
  stageDetails();
}
function setGuides(list){
  const current=field('event').value;
  const selectedId=current||state.routine?.event;
  const stage=current?field('stage').value:state.routine?.stage;
  const version=current?guideCache.find(g=>g.id===current)?.version:state.routine?.version;
  guideCache=list;
  options(field('event'),Object.fromEntries(list.map(g=>[g.id,g.name+' · v'+g.version])));
  if(selectedId){
    const match=list.find(g=>g.id===selectedId&&g.version===version&&g.stages.some(t=>t.id===stage));
    if(match)field('event').value=match.id;
    else{
      field('event').add(new Option('攻略已变更，请重新选择',''),0);
      field('event').value='';
    }
  }
  stages(stage);
  $('guideList').replaceChildren(...list.map(g=>{
    const line=node('div',null,'line'),b=node('button','载入编辑');
    b.onclick=()=>setGuide(g);
    line.append(node('strong',g.name+' · v'+g.version+' · '+g.stages.length+' 关'),node('p',g.start+' 至 '+g.end),b);
    return line;
  }));
  if(!list.length)put('guideList','暂无攻略');
}
async function loadCatalog(){
  loadedCatalog=true;
  const data=await execute('catalog',{});
  if(!data?.catalog){put('dataHint','资料读取失败，请刷新页面重试。');return;}
  const c=data.catalog;
  const fill=(id,list)=>$(id).replaceChildren(...list.map(v=>new Option(v,v)));
  fill('resources',c.resources);
  fill('servants',[...new Set(c.servants.flatMap(u=>[u.name,...u.aliases]))]);
  const level=field('difficulty').value||state.routine?.difficulty;
  options(field('difficulty'),{'':'自动',...Object.fromEntries(c.difficulties.map(d=>[d,d]))});
  if(level)field('difficulty').value=level;
  put('dataHint',c.limited?'使用基础资料。运行 python routine_planner.py --build 补全数据。':c.servants.length+' 位从者 · '+c.resources.length+' 种资源');
  setGuides(data.guides);
  batchFields();
  if(!routineDirty){
    try{routineBaseline=signature(readBatch());}catch{routineBaseline='';}
  }else trackRoutine();
  batchControls();
}
function setGuide(obj){
  $('guideText').value=JSON.stringify(obj,null,2);
  $('guideText').dispatchEvent(new Event('input'));
}
$('guideExample').onclick=()=>setGuide({id:'demo-cn',server:'CN',version:1,name:'示例活动',start:'2020-01-01 18:00',end:'2020-01-14 12:00',
  sources:['https://fgo.wiki/'],stages:[{id:'stage-1',quest:'示例关卡',ap:40,target:'aoe',enemy:'caster',drops:['示例材料'],strategy:'仅演示格式，请按实际攻略替换'}]});
$('guideText').oninput=()=>{guideProof='';$('guideReview').replaceChildren();batchControls();};
$('guideFile').onchange=async e=>{
  const f=e.target.files[0];if(!f)return;
  try{if(f.size>60000)throw Error('请选择小于 60 KB 的 JSON 文件。');setGuide(JSON.parse(await f.text()));}
  catch(error){notify(error.message,true);}
};
function renderGuide(data){
  const {guide:g,previous,windows}=data.preview;
  $('guideReview').replaceChildren(node('strong',g.name+' · v'+previous+' → v'+g.version+' · 国服'),
    node('p',g.sources.join('　')), ...g.stages.map(t=>node('p',[windows[t.id],t.spot,t.quest,t.ap+' AP',roles[t.target],t.strategy].filter(Boolean).join(' · '),'line')));
}
function devices(result){
  const desc=d=>[d.name,d.index!=null?'实例 '+d.index:'ADB',d.serial,d.special?'明日方舟特制版':''].filter(Boolean).join(' · ');
  put('deviceCurrent','当前 · '+desc(result.current));
  $('deviceList').replaceChildren(...result.warnings.map(t=>node('p',t)),...result.devices.map(d=>{
    const line=node('div',null,'line bar'),b=node('button','选用');
    b.dataset.batch='device';
    b.onclick=()=>batchAction('device',d);
    line.append(node('strong',desc(d)),node('p',d.connected?'已连接':d.running?'已启动':'未启动'),b);
    return line;
  }));
  batchControls();
}
async function batchAction(action,device){
  if(readOnly()||pending||!online)return;
  try{
    const policy=policyKey();
    const extra={};
    const text=$('guideText').value;
    if(['preview','routine_save','routine_start','schedule'].includes(action)){
      const issue=dailyIssue(action==='schedule');
      if(issue)throw Error(issue);
      extra.routine=readBatch(action==='schedule');
    }
    if(action==='schedule'){
      extra.hour=Number(field('hour').value);
      const list=Object.keys(flagLabels).filter(k=>extra.routine[k]).map(k=>flagLabels[k]);
      if(extra.routine.stockpile)list.push('全程不吃苹果');
      if(extra.routine.tickets)list.push('最多花 100 绿方块');
      const when=state.schedule?.ranToday?'本游戏日已提交，下个游戏日起按新时间执行。':'若已过设定时间，本游戏日未提交时会在空闲时补跑。';
      if(!await confirmAction('按日自动执行','每天 '+extra.hour+' 点执行 '+list.join('、')+'，上限 '+extra.routine.limit+' 次。'+when+'不含加刷关卡。使用已保存设置，'+savedPolicy(extra.routine.stockpile)))return;
    }
    if(action==='routine_start'){
      if(!batchProof||batchProof!==JSON.stringify(extra.routine))throw Error('请重新预览。');
      if(!await confirmAction('仅运行一次',$('planMeta').textContent+'\n请核对设备与账号。本轮重新计数，不修改默认日常和定时任务。'))return;
    }
    if(action==='discover'){extra.adb=$('deviceAdb').value.trim();extra.manager=$('deviceManager').value.trim();}
    if(action==='device')extra.device=device;
    if(action==='launch'&&!await confirmAction('启动所选设备','在明日方舟特制版上，启动流程可能关闭自动打开的明日方舟。启动后请核实 FGO 区服和账号。'))return;
    if(action.startsWith('guide_')){
      extra.guide=JSON.parse(text);
      if(action==='guide_update'&&guideProof!==text)throw Error('请先校验攻略。');
    }
    if(blockedLive.has(action)&&state.status.running)throw Error('请先停止当前任务。');
    if(['schedule','routine_start'].includes(action)&&policy!==policyKey())throw Error('设备或执行设置有更新，请重新核对。');
    if(['device','device_reset','launch','routine_start'].includes(action))checkedDevice=null;
    const data=await execute(action,extra);
    if(!data)return;
    if(action==='routine_save')trackRoutine(extra.routine);
    if(data.plan&&signature(readBatch())===signature(extra.routine))renderPlan(data.plan,extra.routine);
    if(data.devices)devices(data.devices);
    if(data.device)await batchAction('discover');
    if(action==='routine_start'){invalidate();location.hash='home';}
    if(data.preview){
      renderGuide(data);
      guideProof=action==='guide_preview'?text:'';
      if(action==='guide_update'){
        setGuides([...guideCache.filter(g=>g.id!==extra.guide.id),extra.guide]);
        batchFields();invalidate();
      }
    }
    batchControls();
  }catch(e){notify(e.message,true);}
}
for(const b of all('[data-batch]'))b.onclick=()=>batchAction(b.dataset.batch);
$('quickStock').onclick=()=>{
  if(!initialized){quickStockRequested=true;return;}
  field('preset').value='stockpile';
  batchFields();invalidate();
};
$('goPreview').onclick=async()=>{
  await batchAction('preview');
  if(batchProof)$('previewTitle').parentElement.scrollIntoView({block:'start'});
};
$('routine').oninput=e=>{
  if(!e.target.id.startsWith('r-'))return;
  if(e.target===field('hour'))return batchControls();
  if(e.target===field('login') && field('login').checked)field('friend').checked=true;
  if(e.target===field('event'))stages();
  batchFields();invalidate();
  if(e.target===field('kind')&&online)batchState();
};
field('stage').onchange=stageDetails;

// Recruitment IDs are public. No live nickname, login or user identifier
// is needed for the static directory, and the demo never calls the backend.
let picks=null, savedPicks='', pickDevice='', pickDirty=false, lastCards='';
const exampleOffers=[
  ['摩根与术呆','摩根、术呆、奥伯龙','混合职阶清场，或给蓝卡主力充能。'],
  ['太空伊什塔尔','太空伊什塔尔、埃列什基伽勒','适合多波敌人，按辅助调整宝具颜色。'],
  ['蓝卡辅助','术呆、孔明','搭配自有水伊吹，用群充和指定充能衔接宝具。'],
  ['单体输出','坂田金时、斯卡哈','对单优先。先凑齐充能，再开增伤。'],
  ['红卡辅助','光之高扬斯卡娅、奥伯龙','给红卡主力充能，留出关底爆发。'],
  ['绿卡辅助','斯卡蒂、斯卡哈','绿卡主力需要充能或增伤时选择。'],
  ['弓阶单体','俄里翁','对剑阶男性敌人。'],['弓阶群体','吉尔伽美什','多名剑阶敌人。'],
  ['剑阶群体','阿尔托莉雅','清理枪阶小怪。'],['术阶辅助','孔明','按充能缺口选技能。'],
  ['狂阶群体','水伊吹','混合职阶多波敌人。'],['骑阶单体','拉美西斯二世','对术阶首领。'],
  ['杀阶单体','迦摩','对骑阶首领。'],['枪阶单体','斯卡哈','神性敌人优先。'],
  ['狂阶单体','弗拉德三世','配合术呆连续释放宝具。']
];
const demoPicks=exampleOffers.map((_,i)=>String(i+1).padStart(12,'0'));
const demoBook={offers:demoPicks.map((id,i)=>({id,title:exampleOffers[i][0],observed:exampleOffers[i][1],
  offer:'示例配置 · 不对应实际御主',usage:exampleOffers[i][2]})),defaults:demoPicks.slice(0,4),
  selected:demoPicks.slice(0,4),statuses:{},device:'demo',slots:[3,10]};
function directory(){return readOnly()?demoBook:state.directory;}
function supportView(){
  const data=directory(), btn=$('pickApply');
  const locked=!online||readOnly()||!!pending||!!state.status.running||!data;
  btn.disabled=true;
  if(!data){
    put('pickHint','连接本地控制台后可读取助战名单。');
    if(lastCards){$('supportCards').replaceChildren();lastCards='';}
    return;
  }
  const saved=JSON.stringify(data.selected);
  if(!picks||pickDevice!==data.device||(!pickDirty&&savedPicks!==saved)){
    picks=[...data.selected];savedPicks=saved;pickDevice=data.device;pickDirty=false;
  }
  const conflict=savedPicks!==saved;
  if(!conflict)pickDirty=JSON.stringify(picks)!==saved;
  const checked=data.slots, available=checked?checked[1]-checked[0]:null;
  put('supportCapacity',checked?checked.join(' / '):'未核对');
  put('supportChecked',readOnly()?'演示数据':data.checked?new Date(data.checked*1000).toLocaleString('zh-CN'):'首次设置时读取');
  put('pickCount','已选 '+picks.length+' / 10');
  const source=$('offerSource');
  source.hidden=!data.source;
  if(data.source&&data.source.startsWith('https://news.17173.com/'))source.href=data.source;
  const todo=picks.filter(id=>!data.statuses[id]?.state);
  btn.disabled=locked||conflict||(!pickDirty&&data.configured&&!todo.length);
  btn.textContent=todo.length?'保存并关注 '+todo.length+' 人':'保存选择';
  $('pickDefault').disabled=$('pickClear').disabled=!!pending;
  put('pickHint',conflict?'另一窗口已更改选择，请刷新后再试。':readOnly()?'示例数据，当前只预览。':
      state.status.running?'任务运行中。可先调整选择，停机后再保存。':
      data.selected.some(id=>data.statuses[id]?.state==='uncertain')?'有一次关注未能确认。请先核实游戏画面，不会自动重发。':
      available!==null&&available<todo.length?'上次还剩 '+available+' 个名额，按选择顺序处理，满额即停。':
      todo.length?'请先停在国服 iOS 的主线地图。只核对未处理的人选，不申请好友。':
      '下次启动直接沿用记录。用尽可选助战仍找不到合适人选时，才复核缺失名单。');
  const term=$('pickSearch').value.trim().toLowerCase().replace(/[,，\s]/g,''), scope=$('pickScope').value;
  const signature=JSON.stringify([picks,scope,term,data.statuses,data.device,data.offers,!!pending]);
  if(signature===lastCards)return;
  lastCards=signature;
  const host=$('supportCards'),previous=host.contains(document.activeElement)?document.activeElement.value:null;
  const cards=[];
  for(const item of data.offers){
    const inList=picks.includes(item.id), isDefault=data.defaults.includes(item.id);
    if((scope==='chosen'&&!inList)||(scope==='default'&&!isDefault))continue;
    if(term&&![item.id,item.title,item.offer,item.usage,item.observed].join('').replace(/[,，\s]/g,'').toLowerCase().includes(term))continue;
    const label=node('label',null,'card offer'+(inList?' chosen':''));
    const check=node('input');check.type='checkbox';check.value=item.id;check.checked=inList;
    check.disabled=!!pending||(!inList&&picks.length===10);
    check.onchange=()=>{
      if(check.checked&&!picks.includes(item.id)&&picks.length<10)picks.push(item.id);
      else picks=picks.filter(id=>id!==item.id);
      pickDirty=true;supportView();
    };
    const head=node('span',null,'offerHead');
    head.append(check,node('b',item.title));
    if(isDefault)head.append(node('small','默认'));
    const line=node('span',null,'offerLine'),receipt=data.statuses[item.id];
    line.append(node('code',item.id),node('span',inList?'优先级 '+(picks.indexOf(item.id)+1):''));
    label.append(head,line,node('span',item.offer,'offerOld'));
    if(item.observed)label.append(node('span',(readOnly()?'示例 · ':'实查 · ')+item.observed,'offerSeen'));
    label.append(node('span',item.usage,'offerUse'));
    if(receipt?.state){
      const result={existing:'原已关注',followed:'已新增关注',uncertain:'反馈待核实'}[receipt.state]||'待核实';
      label.append(node('span',result+(receipt.last?' · 当时显示 '+receipt.last+'登录':''),'offerResult'));
    }
    cards.push(label);
  }
  host.replaceChildren(...(cards.length?cards:[node('p','没有匹配的候选，请调整筛选条件。','card')]));
  if(previous)Array.from(host.querySelectorAll('input')).find(e=>e.value===previous)?.focus({preventScroll:true});
}
$('pickClear').onclick=()=>{picks=[];pickDirty=true;supportView();};
$('pickDefault').onclick=()=>{picks=[...directory().defaults];pickDirty=true;supportView();};
$('pickScope').onchange=$('pickSearch').oninput=supportView;
$('pickApply').onclick=async()=>{
  if($('pickApply').disabled)return;
  const data=directory(), selected=[...picks], baseline=JSON.parse(savedPicks), device=pickDevice;
  const requested=selected.filter(id=>!data.statuses[id]?.state), stopStamp=data.stopStamp;
  const notice=stopStamp==='clear'?'':'当前已停机。本次只执行助战设置，保留原有停止状态，不恢复推关。';
  if(requested.length&&!await confirmAction('核对关注名单',
    notice+'将按顺序在当前国服 iOS 账号搜索 '+requested.join('、')+'。有空位就单向关注。未勾选的账号不会被取消关注。'))return;
  if($('pickApply').disabled||device!==pickDevice||JSON.stringify(selected)!==JSON.stringify(picks))return;
  const response=await execute('follow_apply',{selected,baseline,device,stopStamp});
  if(response){pickDirty=false;savedPicks=JSON.stringify(selected);supportView();}
};

window.addEventListener('hashchange',navigation);
window.addEventListener('beforeunload',e=>{if ((dirty||routineDirty||pickDirty) && !readOnly()) {e.preventDefault();e.returnValue=true;}});
navigation();
controls();
poll();

