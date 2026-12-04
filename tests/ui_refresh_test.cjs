const fs=require('fs'),path=require('path'),assert=require('assert');
let playwright;
try{playwright=require('playwright');}catch{playwright=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));}
const root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await playwright.chromium.launch({channel:'msedge',headless:true});
 try{
 const page=await browser.newPage();
 await page.setContent('<div id="host"></div><div id="journal"></div>');
 await page.addScriptTag({path:path.join(root,'src/ui-refresh.js')});
 await page.addScriptTag({path:path.join(root,'src/tracker/dashboard/journal.js')});
 const result=await page.evaluate(async()=>{
  const host=document.querySelector('#host');
  const markup=n=>`<section><details><summary>Details</summary><input id="edit" value="broker"><select id="choice"><option value="a">A</option><option value="b">B</option></select><strong>${n}</strong></details><div class="scroll" style="height:40px;overflow:auto"><div style="height:500px">Rows</div></div></section>`;
  AutoGuardUI.html(host,markup(1));const section=host.firstChild,detail=host.querySelector('details'),input=host.querySelector('input'),scroll=host.querySelector('.scroll');
  detail.open=true;input.focus();input.value='unfinished';input.setSelectionRange(3,5);scroll.scrollTop=80;
  let mutations=0;const observer=new MutationObserver(m=>mutations+=m.length);observer.observe(host,{childList:true,attributes:true,subtree:true,characterData:true});
  for(let i=0;i<30;i++)AutoGuardUI.html(host,markup(1));await Promise.resolve();
  const noOp=mutations===0;
  AutoGuardUI.html(host,markup(2));
  const stable=host.firstChild===section&&document.activeElement===input&&input.value==='unfinished'&&input.selectionStart===3&&detail.open&&scroll.scrollTop===80&&host.querySelector('strong').textContent==='2';
  AutoGuardUI.html(host,'<table><tbody><tr data-key="a"><td>1</td></tr><tr data-key="b"><td>2</td></tr></tbody></table>');
  const row=host.querySelector('[data-key="b"]');
  AutoGuardUI.html(host,'<table><tbody><tr data-key="b"><td>3</td></tr><tr data-key="c"><td>4</td></tr></tbody></table>');
  const keyed=host.querySelector('tr')===row&&row.textContent==='3'&&!host.querySelector('[data-key="a"]');
  const journal=document.querySelector('#journal'),trade={id:7,symbol:'EURUSD',side:'buy',net:5};
  renderJournal({trades:[trade]},'1234',journal);
  const card=journal.querySelector('.journal-card'),editor=card.querySelector('input');editor.focus();editor.value='new setup';editor.dispatchEvent(new Event('input'));card.open=true;
  for(let i=0;i<10;i++)renderJournal({trades:[{...trade}]},'1234',journal);
  const journalStable=journal.querySelector('.journal-card')===card&&document.activeElement===editor&&editor.value==='new setup'&&card.open;
  renderJournal({trades:[]},'1234',journal);const removed=!journal.querySelector('.journal-card');
  return {noOp,stable,keyed,journalStable,removed};
 });
 for(const [name,passed] of Object.entries(result)){assert(passed,name);console.log('PASS '+name);}
 // Parse every first-party UI source, including inline dashboard code.
 for(const file of ['sidebar-live.js','sidebar-effects.js','ui-refresh.js',...fs.readdirSync(path.join(root,'src/tracker/dashboard')).filter(f=>f.endsWith('.js')&&f!=='chart.umd.min.js').map(f=>'tracker/dashboard/'+f)])new Function(fs.readFileSync(path.join(root,'src',file),'utf8'));
 const html=fs.readFileSync(path.join(root,'src/tracker/dashboard/index.html'),'utf8');
 for(const match of html.matchAll(/<script>([\s\S]*?)<\/script>/g))new Function(match[1]);
 assert.equal(fs.readFileSync(path.join(root,'src/ui-refresh.js'),'utf8'),fs.readFileSync(path.join(root,'src/tracker/dashboard/ui-refresh.js'),'utf8'));
 console.log('PASS all UI JavaScript parses; shared renderer matches');
 // The real embedded console, driven only by fixture snapshots in a hidden browser.
 const sidebar=await browser.newPage();
 const sidebarHTML=fs.readFileSync(path.join(root,'src/sidebar-reference.html'),'utf8').replace(/<script>[\s\S]*?<\/script>/g,'');
 await sidebar.setContent(sidebarHTML);
 await sidebar.evaluate(()=>{window.chrome={webview:{postMessage(){},addEventListener(type,fn){window.publish=fn;}}};});
 await sidebar.addScriptTag({path:path.join(root,'src/ui-refresh.js')});
 await sidebar.addScriptTag({path:path.join(root,'src/sidebar-live.js')});
 const consoleResult=await sidebar.evaluate(()=>{
  const p={state:{symbol:'EURUSD',timeframe:'M1',session:'fixture',quote_valid:'1',connected:'1',bid:'1.10000',ask:'1.10002',quote_time:'1',confirm:'1',draft:'draft1',confirm_title:'BUY - review before entry',confirm_plan:'Entry 1.10002 | SL 1.09900 | TP 1.10206 | 0.01 lots',confirm_valid:'1',risk_percent:'1',buy_checks:'OK: Margin | INFO: User stop',sell_checks:'OK: Margin',zone_count:'1',zone_0:'Support 1.09800 - 1.09900 | SWING',support:'1.09800 - 1.09900',resistance:'1.10200 - 1.10300',watch_count:'1',watch_0:'EURUSD\t1.10000\t1.10002\t2\t0.1'},fresh:true,side:'buy',ack:true,ackLots:.01,key:'revision1',confirmEnabled:true,cancelEnabled:true,lot:'.01',risk:'1',sl:'1.09900',tp:'1.10206',budget:'10',slDistance:'102',tpDistance:'204',widthPercent:35};
  publish({data:p});
  const ack=document.querySelector('#riskAck'),zone=document.querySelector('#view-zones .zone-row'),check=document.querySelector('#view-checks li'),watch=document.querySelector('.watch-row');
  const stop=document.querySelector('#reviewStopInput');stop.focus();
  for(let i=2;i<22;i++){p.key='revision'+i;p.state.quote_time=String(i);p.state.bid=(1.1+i/100000).toFixed(5);publish({data:p});}
  return {consoleStable:zone===document.querySelector('#view-zones .zone-row')&&check===document.querySelector('#view-checks li')&&watch===document.querySelector('.watch-row'),ackStable:ack.checked&&document.activeElement===stop,noQuoteFlash:!document.querySelector('.updated,.quote-updated')};
 });
 for(const [name,passed] of Object.entries(consoleResult)){assert(passed,name);console.log('PASS '+name);}
 // Serve the complete dashboard from fixtures: no running tracker or broker required.
 const dashboard=await browser.newPage(), errors=[];
 dashboard.on('pageerror',e=>errors.push(e.message));
 await dashboard.addInitScript(()=>{window.setInterval=()=>0;window.BroadcastChannel=undefined;});
 await dashboard.route('**/*',async route=>{
  const url=new URL(route.request().url());
  if(url.pathname.startsWith('/api/')||url.pathname.startsWith('/ag/'))return route.fulfill({json:url.pathname==='/api/state'?{accounts:[],running:false,connected:false}:url.pathname==='/api/research/datasets'?[]:url.pathname==='/ag/status'?null:{rows:[],sources:[],calendar:[],ai:{limits:{}},instruments:[]},headers:{'Access-Control-Allow-Origin':'*'}});
  const local=path.join(root,'src/tracker/dashboard',url.pathname==='/'?'index.html':url.pathname.slice(1));
  if(fs.existsSync(local)&&fs.statSync(local).isFile())return route.fulfill({path:local});
  return route.abort();
 });
 await dashboard.goto('http://127.0.0.1:8765/');
 await dashboard.waitForFunction(()=>!!window.AutoGuardVisuals&&!!window.renderJournal);
 const stats=Object.fromEntries([...html.matchAll(/\bs\.([a-z_]+)/g)].map(m=>[m[1],0]));
 const dashboardResult=await dashboard.evaluate(stats=>{
  cur='1234';st={accounts:[{id:'1234',login:1234,server:'Fixture',currency:'USD'}],connected:true,live:{login:1234,balance:1000,equity:1001,profit:1,margin:0,margin_free:1000,positions:[{ticket:7,symbol:'EURUSD',side:'buy',vol:.01,open:1.1,sl:1.09,tp:1.12,profit:1}]}};
  A={stats,meta:{login:1234,currency:'USD'},curve:[],daily:[],trades:[],insights:[],symbols:[],sides:[],closers:[]};draw();
  const tile=document.querySelector('#tiles .tile'),live=document.querySelector('#live .cell'),row=document.querySelector('#open tbody tr'),chart=ch.c1,journal=document.querySelector('.journal-section');
  for(let i=0;i<10;i++){st.live.profit=i;draw();}
  const news={ai:{limits:{routes:{},accounts:[]}},sources:[],calendar:[]};
  AutoGuardNews.update(news);const capacity=document.querySelector('#ai-capacity details');capacity.open=true;
  for(let i=0;i<10;i++)AutoGuardNews.update(news);
  return {dashboardNodes:tile===document.querySelector('#tiles .tile')&&live===document.querySelector('#live .cell')&&row===document.querySelector('#open tbody tr'),dashboardCharts:chart===ch.c1,dashboardJournal:journal===document.querySelector('.journal-section'),capacityStable:capacity===document.querySelector('#ai-capacity details')&&capacity.open&&document.querySelectorAll('#ai-capacity details').length===2};
 },stats);
 for(const [name,passed] of Object.entries(dashboardResult)){assert(passed,name);console.log('PASS '+name);}
 const asyncResult=await dashboard.evaluate(async()=>{
  const originalFetch=window.fetch, pending=[];
  window.fetch=()=>new Promise(resolve=>pending.push(data=>resolve({json:async()=>data,ok:true})));
  const first={...A,meta:{...A.meta,name:'old'}},latest={...A,meta:{...A.meta,name:'new'}};
  rng='all';const oldLoad=load();rng='7d';const newLoad=load();
  pending[1](latest);await newLoad;pending[0](first);await oldLoad;
  const latestWins=A.meta.name==='new';
  const removal=load();st.accounts=[];pending[2](first);await removal;
  const removedCannotReturn=A.meta.name==='new';
  // Planner keeps the previous result while a slow refresh is outstanding.
  const out=document.querySelector('#sizing-table');AutoGuardUI.html(out,'<table><tbody><tr><td>Existing plan</td></tr></tbody></table>');
  const row=out.querySelector('tr');document.querySelector('#sizing-refresh').dispatchEvent(new Event('click'));
  const plannerRetainsRows=out.querySelector('tr')===row&&out.getAttribute('aria-busy')==='true';
  pending[3]({rows:[],currency:'USD',login:1234,balance:1000,budget:10,ts:1});await new Promise(resolve=>setTimeout(resolve,0));
  window.fetch=originalFetch;
  return {latestWins,removedCannotReturn,plannerRetainsRows};
 });
 for(const [name,passed] of Object.entries(asyncResult)){assert(passed,name);console.log('PASS '+name);}
 assert.deepEqual(errors,[]);console.log('PASS complete dashboard loads without script errors');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
