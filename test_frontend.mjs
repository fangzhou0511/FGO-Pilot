/* Node >= 20. A throwaway loopback origin hosts ONLY this synthetic fixture.
   It never loads an existing server or reads the user's status or credentials. */
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {readFileSync,existsSync,mkdtempSync,rmSync,mkdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {resolve,dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {once} from 'node:events';
const here=dirname(fileURLToPath(import.meta.url));
const base=join(here,'web');
const exe=process.env.CHROME || ['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','/usr/bin/chromium','/usr/bin/google-chrome'].find(p=>existsSync(p));
if(!exe) throw new Error('Set CHROME to your browser executable.');
const mime={'index.html':'text/html','app.js':'text/javascript','style.css':'text/css','crest.svg':'image/svg+xml','companions.webp':'image/webp','avalon.webp':'image/webp'};
let commands=[],reads=0,suffixIsMock=false;
const fixture={
  token:'local-test',status:{status:'已停止',running:false,quest:'第12节 炎之村 · 1/5',wave:'3/3',enemy:'lancer',support:'示例'},
  config:{mode:'story',party:1,level_cap:80,auto_party:true,locked:true},
  logs:['15:30:15  测试日志 <script>alert(1)</script>'],events:[{time:'15:30:15',event:'示例'}],
  roster:[{id:'demo-1',name:'示例<svg onload=alert(1)>',class_name:'archer',role:'single',level:75,max_level:90,cost:16,locked:true,portrait:'portraits/testing_1.png'}]
};
const testCode=async function(){
  function assert(x,message){if(!x)throw new Error(message);}
  try {
    for(let i=0;i<24&&!online;i++) await new Promise(r=>setTimeout(r,150));
    assert(online,'initial state');
    const original=JSON.stringify(readBatch());
    field('preset').value='stockpile';
    batchFields();
    const saving=readBatch();
    assert(saving.stockpile&&saving.kind==='none'&&saving.store_limit===0&&!saving.tickets&&
      saving.login&&saving.launch&&saving.friend&&saving.daily&&saving.weekly&&saving.store_ap,'stockpile preset');
    field('preset').value='custom';
    batchFields();
    assert(JSON.stringify(readBatch())===original,'restore custom routine');
    if(window.frameElement)assert(innerWidth===Number(frameElement.width),'unexpected viewport '+innerWidth);
    assert(document.title==='FGO 脚本' && document.querySelector('.brand').textContent.trim()==='FGO 脚本','product name');
    const art=document.querySelector('.companions');
    const scene=new Image();
    const loadImage=img=>img.complete&&img.naturalWidth?Promise.resolve():new Promise((resolve,reject)=>{
      img.addEventListener('load',resolve,{once:true});img.addEventListener('error',()=>reject(new Error(img.src)),{once:true});
    });
    scene.src='avalon.webp';
    await Promise.all([loadImage(art),loadImage(scene)]);
    assert(art.naturalWidth>400&&scene.naturalWidth>1200,'local artwork');
    const where=el=>el.getBoundingClientRect();
    assert(window.scrollY<2,'initial section scroll '+window.scrollY);
    const nav=document.querySelector('nav'), side=document.querySelector('aside');
    const mode=where(document.querySelector('.simpleSwitch'));
    if(innerWidth<=890)assert(mode.right<=where(art).left&&mode.left>=where(document.querySelector('.brand')).right,'mode toggle overlaps illustration or brand');
    else assert(mode.top>=where(nav).bottom&&(!where(art).height||mode.bottom<=where(art).top),'mode toggle overlaps navigation or drawing');
    assert(!side.querySelector('button')&&$('runDock').closest('main'),'run controls must follow the page cards, not the sidebar');
    assert(nav.querySelector('a[href="#log"]').previousElementSibling.hash==='#devices','emulator directly above log');
    if(window.innerWidth>890){
      if(innerHeight>605){
        assert(where(nav).bottom<=where(art).top+1&&where(art).bottom<=innerHeight+1,'drawing covers navigation');
      }else{
        assert(!where(art).height&&where(nav).bottom<=innerHeight+1,'short window needs accessible controls');
      }
      if(innerHeight>=640)assert(where(art).height>=70&&where(art).bottom<=innerHeight,'drawing clipped');
      if(innerHeight>=640)assert(nav.scrollHeight<=nav.clientHeight+1&&where(nav.lastElementChild).bottom<=where(art).top,'navigation should fit');
      assert(side.scrollWidth<=side.clientWidth,'sidebar overflow '+side.scrollWidth+'/'+side.clientWidth);
    }else{
      assert(where(art).width>35&&where(art).bottom<=where(nav).top+1,'mobile drawing position');
      const active=where(nav.querySelector('[aria-current]'));
      assert(active.left>=where(nav).left-1&&active.right<=where(nav).right+1,'offscreen nav');
    }
    const stop=document.querySelector('[data-command=stop]');
    assert(!document.querySelector('header button[data-command]')&&stop.closest('#runDock'),'controls outside header');
    assert(!document.querySelector('footer,[data-command=save]'),'no global save');
    if(current==='home')assert(where($('home').querySelector('.hero')).height<155,'compact overview');
    if(current==='task')assert(where($('task').querySelector('.taskPlan')).height<110,'compact plan');
    function checkRunRow(){
      const daily=current==='routine';
      const before=daily?($('planList').childElementCount?$('planList'):$('planMeta')):document.querySelector('#task .taskSetup');
      const start=document.querySelector(daily?'[data-batch=routine_start]':'[data-command=start]');
      const box=where(before), rect=where(start), gap=rect.top-box.bottom;
      assert(where(stop).left>=rect.right&&Math.abs(rect.top-where(stop).top)<3,'actions share a row');
      if(innerWidth<=960||innerHeight<=720||state.status.running){
        const section=$(current), viewport=where(section);
        assert(start.closest('main')&&!start.closest('section')&&viewport.bottom<=rect.top+1&&rect.bottom<=innerHeight,'separate run row must stay visible');
        section.scrollTop=section.scrollHeight;
        assert(where(section.lastElementChild).bottom<=rect.top+1&&where(start).top===rect.top,'scroll to end without covering cards');
        section.scrollTop=0;
        return;
      }
      assert(start.closest('section')===$(current),'start belongs to settings');
      assert(Math.abs(rect.left-box.left)<2&&gap>=0&&gap<32,'run buttons just below and aligned with cards '+current+' gap '+gap);
      assert(getComputedStyle($('runDock')).position==='static','buttons scroll with settings');
      if(daily)assert($('previewTitle').parentElement.contains(start),'run within daily review');
    }
    if(current==='task'||current==='routine')checkRunRow();
    else if(current==='devices'){
      const launch=document.querySelector('[data-batch=launch]');
      assert(launch.parentElement.firstElementChild===launch&&where(stop).bottom<=innerHeight,'device controls accessible');
    }else if(demo){
      assert(where(stop).width>0&&where(stop).left<innerWidth/2&&where(stop).bottom<=innerHeight,'accessible stop on running pages');
      assert(where($(current)).bottom<=where(stop).top,'stop must not cover the active page');
      if(current==='supports'){
        const view=$(current);
        view.scrollTop=view.scrollHeight;
        assert(view.scrollTop>0&&where(view.lastElementChild).bottom<=where(stop).top+1,'last support is reachable');
        view.scrollTop=0;
      }
    }
    assert(document.documentElement.scrollWidth<=window.innerWidth,'page overflow');
    assert($('quest').textContent.includes('炎之村'),'status');
    assert($('latest').children.length>0,'log');
    if(demo){
      assert(all('[data-command]').every(b=>b.disabled),'demo command');
      assert($('pickApply').disabled&&$('supportCards').children.length===15,'demo picks');
      if(current==='supports'){
        assert(all('#supportCards input:checked').length===4,'selected presets');
        $('pickClear').click();
        assert(!all('#supportCards input:checked').length,'clear picks');
        $('pickDefault').click();
        assert(all('#supportCards input:checked').length===4,'reset picks');
        $('pickScope').value='chosen';$('pickScope').onchange();
        assert($('supportCards').children.length===4,'filter picks');
        $('pickScope').value='all';$('pickScope').onchange();
      }
      for(const section of all('main > section')){
        section.hidden=false;
        assert(document.documentElement.scrollWidth<=window.innerWidth,'overflow '+section.id);
        if(section.id==='team'){
          // The page used to fit while the table itself clipped its rightmost fields.
          const host=$('roster');
          for(const view of ['list','grid','list']){
            document.querySelector('[data-roster-view="'+view+'"]').click();
            assert(host.dataset.view===view&&host.scrollWidth<=host.clientWidth+1,'roster overflow '+view);
            assert(all('#roster .rosterPick').every(b=>where(b).width&&where(b).right<=where(host).right+1),'team action reachable');
            if(view==='list'){
              const rank=host.querySelector('select[aria-label$="羁绊优先级"]');
              assert(where(rank).width&&where(rank).right<=where(host).right+1,'bond priority clipped');
            }
          }
        }
        section.hidden=section.id!==current;
      }
      if(current==='task') {
        draft.mode='farm';
        draft.quest='黎明的沙丘';
        draft.runs=12;
        draft.enemy='lancer';
        changed(true);
        assert($('startLabel').textContent==='启动刷本','mode-aware start label');
        checkRunRow();
        const picker=$('farm').querySelector('details'), top=where($('runDock')).top;
        picker.open=true;
        assert(where($('runDock')).top>=top&&where($('runDock')).bottom<=innerHeight,'live controls must stay visible when expanding options');
        checkRunRow();
        picker.open=false;
      }
      if(current==='routine'&&innerWidth>=1200){
        // Documentation fixture: no account, real profile or network requests.
        $('quickStock').onclick();
        present({...state,status:{running:false,quest:'示例日常',routine:true},
          schedule:{enabled:true,hour:6,next:'明天 06:00',ranToday:true,config:{stockpile:true,limit:12}},
          today:{items:[{name:'免费友情十连',status:'已完成',time:'06:02'},
            {name:'每周任务',status:'已跳过',detail:'本周任务已完成',time:'06:04'},
            {name:'每日任务',status:'已完成',time:'06:11'}]}});
        renderPlan({steps:['launch','login','friend','weekly','daily','store_ap'],tasks:[],needs:[],warnings:[],ok:true},readBatch());
        assert(document.querySelector('[data-batch=routine_start]').disabled,'demo daily remains read only');
        checkRunRow();
      }
    }else{
      present({...state,preview:true,previewAt:Date.now()/1000-61});
      assert(!$('preview').hidden&&$('previewHint').textContent.includes('历史截图'),'old frame label');
      $('togglePreview').click();
      present({...state,preview:true,previewAt:Date.now()/1000});
      assert($('preview').hidden && !$('preview').hasAttribute('src'),'respect hidden preview');
      $('togglePreview').click();
      assert(!$('preview').hidden,'reopen preview');
      assert(!$('roster').querySelector('svg'),'unsafe markup');
      assert($('roster').querySelector('.portrait')?.getAttribute('src')==='/portraits/testing_1.png','portrait');
      const identity=$('roster').querySelector('.unitIdentity');
      assert(!identity.textContent.includes('demo-1')&&identity.textContent.includes('已锁定'),'hide internal id');
      assert(getComputedStyle(identity.querySelector('img')).objectFit==='contain','preserve face proportions');
      current='log';
      showLog(true);
      assert($('console').textContent.includes('<script>')&&!$('console').querySelector('script'),'unsafe logs');
      current='home';
      assert(document.querySelector('[data-command=start]').hidden&&stop.hidden,'idle home has no controls');
      history.replaceState(null,'','#task');
      navigation();
      assert(!document.querySelector('[data-command=start]').disabled&&!stop.hidden,'task controls');
      checkRunRow();
      document.querySelector('[name=mode][value=farm]').click();
      assert(dirty && validate(),'reproduce missing farm title');
      byField('runs').value='';
      byField('runs').dispatchEvent(new Event('input'));
      document.querySelector('[name=mode][value=story]').click();
      assert(!dirty&&draft.runs===1,'invalid hidden farm count');
      document.querySelector('[name=mode][value=farm]').click();
      history.replaceState(null,'','#routine');
      navigation();
      const dailyEnabled=op=>!document.querySelector('[data-batch="'+op+'"]').disabled;
      assert(!dailyEnabled('routine_save')&&!dailyEnabled('schedule')&&$('goPreview').disabled,'empty daily selection');
      const toggleDaily=(key,on)=>{field(key).checked=on;field(key).dispatchEvent(new Event('input',{bubbles:true}));};
      toggleDaily('launch',true);
      assert(!dailyEnabled('schedule')&&$('goPreview').disabled,'launch alone is not a daily task');
      toggleDaily('weekly',true);
      assert(edited('task')&&draft.mode==='farm'&&dailyEnabled('schedule')&&dailyEnabled('routine_save')&&!$('goPreview').disabled,'farm draft must not block routine');
      toggleDaily('weekly',false);
      toggleDaily('launch',false);
      assert(document.querySelector('[data-command=start]').hidden&&!document.querySelector('[data-batch=routine_start]').hidden,'daily controls');
      checkRunRow();
      draft.apples=['gold'];
      changed(true);
      assert(!document.querySelector('#safe .pageSave').disabled,'independent resource save');
      await savePage('safe');
      assert(state.config.apples[0]==='gold'&&state.config.mode==='story'&&edited('task')&&!edited('safe'),'keep invalid draft separate');
      resetPage('task');
      assert(draft.mode==='story'&&draft.apples[0]==='gold'&&!dirty,'reset only task');
      $('quickStock').click();
      assert(routineDirty&&document.querySelector('nav a[href="#routine"]').classList.contains('modified'),'daily draft indicator');
      assert(readBatch().stockpile&&$('cycles').hidden&&$('kindPicker').hidden,'guided stockpile');
      assert(!$('goPreview').disabled&&dailyEnabled('schedule')&&$('stockHint').textContent.includes('不吃苹果'),'stockpile ready');
      field('preset').value='custom';
      batchFields();trackRoutine();
      assert(!routineDirty,'daily draft restored');
      field('kind').value='event';
      assert(readBatch(true).kind==='none','daily schedule ignores incomplete bonus target');
      toggleDaily('weekly',true);
      assert(dailyEnabled('schedule')&&$('goPreview').disabled,'incomplete extra target only blocks manual run');
      field('kind').value='none';
      toggleDaily('weekly',false);
      await applyRoutineDraft({kind:'none',login:true,weekly:true,daily:true,limit:3});
      assert(routineDirty&&!batchProof&&field('friend').checked===false,'daily draft loaded without implicit summons');
      field('kind').value='resource';
      field('runs').value=3;
      batchFields();invalidate();
      renderPlan({steps:['login','weekly','daily'],order:['login','farm','weekly','daily'],tasks:[{quest:'QP',runs:3,ap:40}],
        extraRuns:3,remainingRuns:0,needs:[],warnings:[],ok:true},readBatch());
      const summary=$('planMeta').textContent;
      assert(summary.indexOf('加刷')>summary.indexOf('登录')&&summary.indexOf('加刷')<summary.indexOf('每周')&&
        summary.includes('剩余 0 次')&&batchProof,'actual extra quest order and exhausted battle budget');
      field('kind').value='none';
      toggleDaily('weekly',false);
      assert(!batchProof,'edit invalidates preview');
      present({...state,schedule:{enabled:true,next:'明天 06:00',hour:6,ranToday:true,config:{daily:true,limit:3}},
        today:{day:'2026-01-01',items:[{kind:'daily',name:'每日任务',time:'06:03',status:'已完成',detail:'<svg>测试'}]}});
      assert($('scheduleState').textContent.includes('明天 06:00')&&$('todayItems').textContent.includes('已完成')&&
        !$('todayItems').querySelector('svg'),'daily history and next run');
      fillRoutine({kind:'servant',servant:'阿拉什',skills:[1,1,1],target_skills:[1,1,6],limit:4});
      assert(!('target_level' in readBatch()),'skill-only profile must not gain a level target');
      state.routine={kind:'event',event:'old',stage:'old',version:1,limit:12};
      fillRoutine(state.routine);
      setGuides([{id:'different',name:'示例',version:1,stages:[{id:'stage-x',quest:'新关卡',drops:[],ap:30}]}]);
      assert(!field('event').value&&!field('stage').value&&dailyIssue(),'stale event must not switch quests');
      state.routine={};setGuides([]);
      await applyRoutineDraft({kind:'none',login:true,limit:12});
      reset();
      history.replaceState(null,'','#home');
      navigation();
      const left=$('roster').querySelector('input[aria-label$="羁绊差值"]');
      left.value='3000';
      left.dispatchEvent(new Event('change'));
      assert(draft.bond_goals['demo-1'].left===3000&&edited('team'),'bond goal');
      document.querySelector('[data-roster-view=grid]').click();
      roster();
      assert($('roster').dataset.view==='grid'&&!$('roster').querySelector('select'),'remember portrait mode');
      const add=$('roster').querySelector('.rosterPick');
      add.click();
      assert(draft.team[0]==='demo-1' && !draft.auto_party,'team');
      document.querySelector('[data-roster-view=list]').click();
      assert($('roster').querySelector('input[aria-label$="羁绊差值"]').value==='3000','retain bond goal across views');
      assert($('roster').textContent.includes('技能未记录'),'missing skills must not be invented');
      state.roster[0].skills=[10,6,0];roster();
      assert($('roster').textContent.includes('10 / 6 / 未解锁'),'recorded skills and locked slot');
      const radio=document.querySelector('[value=farm]');
      radio.click();
      assert(!$('farm').hidden,'farm');
      byField('quest').value='自定义关卡';
      byField('quest').dispatchEvent(new Event('input'));
      assert(dirty && document.querySelector('[data-command=start]').disabled,'dirty');
      await refresh();
      assert(draft.quest==='自定义关卡','poll lost edit');
      renderPlan({steps:['login'],tasks:[],needs:[],warnings:[],ok:true},readBatch());
      assert(batchProof,'daily preview available');
      await savePage('task');
      assert(batchProof,'main quest selection must not clear daily preview');
      assert(!edited('task')&&edited('team')&&state.config.quest==='自定义关卡'&&!state.config.team.length,'save task only');
      await savePage('team');
      assert(!batchProof,'saved team change invalidates daily preview');
      assert(!dirty&&state.config.team[0]==='demo-1','save team');
      const start=document.querySelector('[data-command=start]');
      const farmJob={quest:'自定义关卡',runs:5,done:2};
      present({...state,status:{...state.status,reason:'检查队伍'},config:{...state.config,runs:5},farmJob:{}});
      assert($('quest').textContent.includes('炎之村')&&$('nextPlan').textContent.includes('自定义关卡')&&
        $('reason').querySelector('a').hash==='#team','history and next quest must not mix');
      assert(start.disabled&&!document.querySelector('[data-command=mark]').disabled,'no marker yet');
      present({...state,farmJob});
      assert(!start.disabled&&start.textContent.includes('2 / 5'),'resume progress');
      present({...state,farmReason:'连续返回助战页，请重新核实关卡'});
      assert(start.disabled&&$('markHint').textContent.includes('助战'),'support loop');
      present({...state,farmReason:'',farmJob:{...farmJob,done:5}});
      assert(start.disabled&&start.textContent.includes('已完成'),'completed farm');
      present({...state,status:{...state.status,farm:{quest:'自定义关卡',runs:1,done:1,phase:'list'}}});
      assert($('step').textContent.includes('已完成 1 / 1'),'farm progress');
      present({...state,status:{...state.status,running:true}});
      assert(!document.querySelector('[data-command=stop]').disabled,'stop');
      assert(document.querySelector('[data-command=compose]').disabled,'compose');
      present({...state,status:{...state.status,running:false}});
      draft.party=2;changed(true);
      present({...state,config:{...state.config,party:9}});
      assert(hasConflict('team')&&document.querySelector('#team .pageSave').disabled,'conflict');
      document.querySelector('#team .pageReset').click();
      assert(!dirty && draft.party===9,'discard');
      draft.party=4;changed(true);
      present({...state,config:{...state.config,party:7}});
      draft.party=9;changed();
      assert(!dirty&&draft.party===7&&byField('party').value==='7','reverted conflict must use current saved value');
      $('simpleMode').click();
      assert(document.body.classList.contains('simple')&&getComputedStyle(document.querySelector('.battleRecord')).display==='none','simple mode');
      $('simpleMode').click();
      assert(!document.body.classList.contains('simple')&&$('connection').textContent==='控制台在线'&&$('deviceHealth').textContent.includes('未核对'),'control plane distinct from device');
      checkedDevice={index:0,serial:'test',connected:true,foreground:false,at:Date.now()};
      showDevice();
      assert($('deviceHealth').textContent.includes('FGO 不在前台'),'inactive game');
      checkedDevice.foreground=true;
      showDevice();
      assert($('deviceHealth').textContent.includes('FGO 在前台'),'active game');
      checkedDevice.at-=61000;
      showDevice();
      assert($('deviceHealth').textContent.includes('待复核'),'check expired');
      present({...state,status:{status:'已完成',running:false}});
      assert($('runState').textContent==='已完成','completed run label');
      const changeField=(key,value)=>{
        const input=byField(key);
        if(input.type==='checkbox')input.checked=value;
        else input.value=value;
        input.dispatchEvent(new Event('input'));
      };
      assert($('burnOptions').hidden&&$('trainOptions').hidden,'hide inactive resource choices');
      changeField('overflow','auto');
      assert(!$('burnOptions').hidden&&!$('burnWarning').hidden,'show automatic burn warning');
      changeField('burn_count',8);changeField('overflow','review');
      assert($('burnOptions').hidden&&$('burnWarning').hidden,'review has no burn batch');
      changeField('overflow','auto');
      assert(byField('burn_count').value==='8','preserve valid burn choice');
      changeField('burn_count','');changeField('overflow','stop');
      assert(!validate('safe')&&draft.burn_count===state.config.burn_count,'inactive invalid burn value');
      changeField('auto_train',true);
      assert(!$('trainOptions').hidden,'show caps when active');
      byField('skill_cap').value=7;
      byField('skill_cap').dispatchEvent(new Event('input'));
      assert(validate('safe').includes('普通技能'),'caps');
      changeField('auto_train',false);
      assert(!validate('safe')&&draft.skill_cap===state.config.skill_cap,'inactive invalid skill cap');
      reset();
      const real=window.fetch;
      window.fetch=async()=>new Response('Unavailable',{status:503});
      await refresh();
      assert(!online&&all('[data-command]').every(b=>b.disabled),'offline');
      window.fetch=real;
      await refresh();
      assert(online,'recovery');
    }
    document.body.setAttribute('data-checked','passed');
  }catch(e){document.body.setAttribute('data-checked',String(e.stack));}
  if(window.frameElement)parent.document.body.dataset.checked=document.body.dataset.checked;
};
const server=createServer(async(req,res)=>{
  const path=new URL(req.url,'http://127.0.0.1').pathname;
  // Headless Chrome on Windows enforces a minimum outer window width.
  // In the fixture, use a real sub-500px viewport and assert its innerWidth.
  const match=path.match(/^\/viewport-(320|390|375)-(home|supports|task)$/);
  if(match){
    res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});
    return res.end('<!doctype html><style>body{margin:0}iframe{border:0;display:block;height:100vh}</style>'+
      '<body><iframe width="'+match[1]+'" src="/?demo=1#'+match[2]+'"></iframe></body>');
  }
  if(path==='/api/state') {
    reads++;
    res.writeHead(200,{'Content-Type':'application/json'});
    return res.end(JSON.stringify(fixture));
  }
  if(path==='/api/command'){
    let body='';
    for await (const chunk of req)body+=chunk;
    const msg=JSON.parse(body);
    if(req.headers['x-pilot-token']!=='local-test'||msg.action!=='save_page')return res.writeHead(401).end();
    commands.push(msg);
    fixture.config={...fixture.config,...msg.changes};
    return res.end(JSON.stringify({ok:true,message:'saved',saved:msg.changes}));
  }
  const name=path==='/'?'index.html':path.slice(1);
  if(path==='/preview.jpg'){
    if(!suffixIsMock)throw new Error('unexpected game preview request');
    return res.writeHead(200,{'Content-Type':'image/webp'}).end(readFileSync(join(base,'companions.webp')));
  }
  if(name==='portraits/testing_1.png'){
    return res.writeHead(200,{'Content-Type':'image/svg+xml'}).end('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"/>');
  }
  if(!Object.hasOwn(mime,name))return res.writeHead(404).end();
  if(mime[name].startsWith('image/'))return res.writeHead(200,{'Content-Type':mime[name]}).end(readFileSync(join(base,name)));
  let text=readFileSync(join(base,name),'utf8');
  if(name==='app.js') text+='\n;('+testCode.toString()+')();';
  res.writeHead(200,{'Content-Type':mime[name]+'; charset=utf-8'});
  res.end(text);
});
server.listen(0,'127.0.0.1');
await once(server,'listening');
const port=server.address().port;
async function check(label,w,h,suffix,screen){
  const dir=mkdtempSync(join(tmpdir(),'pilot-web-test-'));
  const route=w<500?'viewport-'+w+'-'+(suffix.split('#')[1]||'home'):suffix;
  const launch=async args=>{
    const child=spawn(exe,['--headless=new','--disable-gpu','--no-first-run','--disable-sync','--disable-background-networking','--no-default-browser-check','--user-data-dir='+dir,'--window-size='+w+','+h,'--virtual-time-budget=1800',...args,'http://127.0.0.1:'+port+'/'+route],{windowsHide:true,stdio:['ignore','pipe','pipe']});
    let html='',err='';
    child.stdout.setEncoding('utf8');child.stderr.setEncoding('utf8');
    child.stdout.on('data',x=>html+=x);child.stderr.on('data',x=>err+=x);
    const [code]=await once(child,'close');
    if(code!==0)throw new Error('Browser '+code+' '+err.slice(-360));
    return html;
  };
  try{
    const html=await launch(['--dump-dom']);
    const checked=html.match(/<body[^>]*data-checked="([^"]*)"/)?.[1];
    if(checked!=='passed')throw new Error(label+' '+(checked||html.slice(0,200)));
    if((screen && process.argv.includes('--screens'))||(suffix.startsWith('?demo=1')&&process.argv.includes('--inspect'))){
      const folder=process.argv.includes('--inspect')?join(here,'local','ui-check'):join(here,'docs','images');
      mkdirSync(folder,{recursive:true});
      await launch(['--screenshot='+join(folder,label+'.png')]);
    }
    console.log(label,'passed');
  } finally {
    // This is exclusively the isolated profile created above, never a regular browser profile.
    if(dirname(resolve(dir))===resolve(tmpdir()) && dir.includes('pilot-web-test-'))rmSync(dir,{force:true,recursive:true,maxRetries:3});
  }
}
try{
  await check('dashboard',1440,910,'?demo=1',true);
  await check('settings',1366,808,'?demo=1#task',true);
  await check('narrow',320,844,'?demo=1',false);
  await check('mobile',390,844,'?demo=1',false);
  await check('laptop',1280,720,'?demo=1',false);
  await check('routine',1280,940,'?demo=1#routine',true);
  await check('daily-small',1000,660,'?demo=1#routine',false);
  await check('small-task',375,812,'?demo=1#task',false);
  await check('compact',920,640,'?demo=1#routine',false);
  await check('devices',1280,800,'?demo=1#devices',false);
  await check('team',1280,940,'?demo=1#team',false);
  await check('supports',1440,950,'?demo=1#supports',true);
  await check('support-mobile',375,812,'?demo=1#supports',false);
  if(commands.length||reads)throw new Error('Demo touched API.');
  suffixIsMock=true;
  await check('mock',1280,940,'',false);
  if(commands.map(m=>m.page).join()!=='safe,task,team'||Object.keys(commands[0].changes).join()!=='apples'||
    'team' in commands[1].changes||commands[2].changes.team[0]!=='demo-1'||commands[2].changes.bond_goals['demo-1'].left!==3000)throw new Error('Mock API failed.');
  console.log('demo isolation + mock save passed');
} finally {server.close();}
