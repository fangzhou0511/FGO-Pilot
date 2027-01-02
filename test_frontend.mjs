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
    if(window.innerWidth>890){
      assert(where(nav).bottom<=where(art).top+1,'drawing covers navigation');
      if(innerHeight>=640)assert(where(art).height>=70&&where(art).bottom<=innerHeight,'drawing clipped');
      assert(side.scrollWidth<=side.clientWidth,'sidebar overflow '+side.scrollWidth+'/'+side.clientWidth);
    }else{
      assert(where(art).width>35&&where(art).bottom<=where(nav).top+1,'mobile drawing position');
      const active=where(nav.querySelector('[aria-current]'));
      assert(active.left>=where(nav).left-1&&active.right<=where(nav).right+1,'offscreen nav');
    }
    const stop=document.querySelector('[data-command=stop]');
    assert(where(stop).right<=innerWidth && where(stop).bottom<innerHeight,'stop visible');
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
        section.hidden=section.id!==current;
      }
      if(current==='task') {
        draft.mode='farm';
        draft.quest='黎明的沙丘';
        draft.runs=12;
        draft.enemy='lancer';
        syncForm();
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
      assert(!document.querySelector('[data-command=start]').disabled,'start initially enabled');
      document.querySelector('[name=mode][value=farm]').click();
      assert(dirty && validate(),'reproduce missing farm title');
      history.replaceState(null,'','#routine');
      navigation();
      assert($('changes').hidden&&!document.querySelector('[data-batch=schedule]').disabled,'farm draft must not block routine');
      assert(!$('draftRoute').hidden&&draft.mode==='farm','preserve separate draft');
      draft.apples=['gold'];
      changed();
      assert(document.querySelector('[data-batch=schedule]').disabled,'protect unsaved resource settings');
      assert(!$('discardQuest').hidden,'offer selective reset');
      $('discardQuest').click();
      assert(draft.mode==='story'&&draft.apples[0]==='gold'&&dirty,'keep resource edits');
      $('quickStock').click();
      assert(readBatch().stockpile&&$('cycles').hidden&&$('kindPicker').hidden,'guided stockpile');
      field('preset').value='custom';
      batchFields();
      reset();
      history.replaceState(null,'','#home');
      navigation();
      const left=$('roster').querySelector('input[aria-label$="羁绊差值"]');
      left.value='3000';
      left.dispatchEvent(new Event('change'));
      assert(draft.bond_goals['demo-1'].left===3000,'bond goal');
      const add=$('roster').querySelector('td:nth-child(7) button');
      add.click();
      assert(draft.team[0]==='demo-1' && !draft.auto_party,'team');
      const radio=document.querySelector('[value=farm]');
      radio.click();
      assert(!$('farm').hidden,'farm');
      byField('quest').value='自定义关卡';
      byField('quest').dispatchEvent(new Event('input'));
      assert(dirty && document.querySelector('[data-command=start]').disabled,'dirty');
      await refresh();
      assert(draft.quest==='自定义关卡','poll lost edit');
      await execute('save',{config:structuredClone(draft)});
      assert(!dirty && state.config.quest==='自定义关卡','save');
      present({...state,status:{...state.status,farm:{quest:'自定义关卡',runs:1,done:1,phase:'list'}}});
      assert($('step').textContent.includes('已完成 1 / 1'),'farm progress');
      present({...state,status:{...state.status,running:true}});
      assert(!document.querySelector('[data-command=stop]').disabled,'stop');
      assert(document.querySelector('[data-command=compose]').disabled,'compose');
      present({...state,status:{...state.status,running:false}});
      $('roster').querySelector('input').click();
      present({...state,config:{...state.config,party:9}});
      assert(conflict && !$('conflict').hidden,'conflict');
      $('reset').click();
      assert(!dirty && draft.party===9,'discard');
      byField('skill_cap').value=7;
      byField('skill_cap').dispatchEvent(new Event('input'));
      assert(validate().includes('普通技能'),'caps');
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
  const match=path.match(/^\/viewport-(320|390|375)-(home|supports)$/);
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
    if(req.headers['x-pilot-token']!=='local-test'||msg.action!=='save')return res.writeHead(401).end();
    commands.push(msg);
    fixture.config=msg.config;
    return res.end(JSON.stringify({ok:true,message:'saved'}));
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
  await check('compact',920,640,'?demo=1#routine',false);
  await check('team',1280,940,'?demo=1#team',false);
  await check('supports',1440,950,'?demo=1#supports',true);
  await check('support-mobile',375,812,'?demo=1#supports',false);
  if(commands.length||reads)throw new Error('Demo touched API.');
  suffixIsMock=true;
  await check('mock',1280,940,'',false);
  if(commands.length!==1||commands[0].config.team[0]!=='demo-1')throw new Error('Mock API failed.');
  console.log('demo isolation + mock save passed');
} finally {server.close();}
