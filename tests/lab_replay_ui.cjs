const assert=require('node:assert/strict'),path=require('node:path'),{spawn}=require('node:child_process');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
(async()=>{
 const server=spawn('C:/Python314/python.exe',['tests/lab_preview_server.py'],{windowsHide:true,stdio:['ignore','pipe','pipe']});let browser;
 try{
  const port=await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Fixture timeout')),15000);server.stdout.once('data',x=>{clearTimeout(timer);resolve(Number(x.toString().trim()));});server.once('exit',code=>reject(Error('Fixture exited '+code)));});
  browser=await chromium.launch({channel:'msedge',headless:true});const page=await browser.newPage({viewport:{width:1512,height:1100}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{const url=new URL(route.request().url());return url.hostname==='127.0.0.1'&&Number(url.port)===port?route.continue():route.fulfill({status:404,contentType:'application/json',body:'{}'});});
  await page.goto(`http://127.0.0.1:${port}/`);await page.locator('#tab4').click();
  await page.waitForFunction(()=>document.querySelector('#lab-wallet-status').textContent.includes('5,000.00 USD'));
  assert.equal(await page.locator('#lab-test-view').inputValue(),'native');
  await page.locator('[data-control="0"]').click();
  await page.locator('#lab-sample').click();await page.waitForFunction(()=>!window.AutoGuardLab.busy&&window.AutoGuardLab.dataset);
  await page.locator('#lab-test-view').selectOption('browser');await page.evaluate(()=>document.querySelector('#lab-live-speed').value='1000');await page.locator('#lab-run').click();
  await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame?.phase==='open');
  await page.locator('#lab-live-play').click();
  await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame?.playing===false);
  const initial=await page.evaluate(()=>window.AutoGuardLiveReplay.frame);
  assert.equal(initial.account.balance,5000);assert.equal(initial.account.currency,'USD');
  assert.equal(initial.phase,'open');assert.equal(initial.bars.length,2);
  assert.equal(initial.bars.at(-1).high,initial.bars.at(-1).open);assert.equal(initial.bars.at(-1).low,initial.bars.at(-1).open);
  await page.waitForTimeout(700);assert.equal(await page.evaluate(()=>window.AutoGuardLiveReplay.frame.revision),initial.revision);
  // An API error must leave controls usable and resume observing server state.
  await page.route('**/api/research/replay/step',route=>route.fulfill({status:503,contentType:'application/json',body:'{"error":"Temporary fixture failure"}'}));
  await page.locator('#lab-live-step').click();await page.waitForFunction(()=>document.querySelector('#lab-live-step').disabled===false);
  assert.equal(await page.evaluate(()=>window.AutoGuardLiveReplay.frame.revision),initial.revision);
  await page.unroute('**/api/research/replay/step');
  await page.locator('#lab-live-step').click();await page.waitForFunction(r=>window.AutoGuardLiveReplay.frame.revision===r+1,initial.revision);
  assert.equal(await page.evaluate(()=>window.AutoGuardLiveReplay.frame.phase),'close');
  await page.reload();await page.locator('#tab4').click();await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame);
  assert.equal(await page.locator('#lab-indicator').isVisible(),true,'Recovery does not replace requested strategy view');
  await page.locator('[data-lab-view="replay"]').click();
  assert.equal(await page.locator('#lab-live-play').innerText(),'Play');assert.equal(await page.locator('#lab-run').isDisabled(),true);
  // Starting playback then closing the page must not stop or slow the clock.
  await page.locator('#lab-live-speed').selectOption('150');
  await page.locator('#lab-live-play').click();await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame.playing);
  await page.locator('[data-lab-view="notebook"]').click();await page.waitForTimeout(750);
  assert.equal(await page.locator('#lab-notebook').isVisible(),true,'Polling preserves selected workspace');
  assert.equal(await page.locator('#lab-live-panel').isVisible(),false);
  const beforeClosed=await page.evaluate(()=>window.AutoGuardLiveReplay.frame);
  await page.goto('about:blank');await page.waitForTimeout(650);
  const afterClosed=await page.request.post(`http://127.0.0.1:${port}/api/research/replay/status`,{data:{id:beforeClosed.id}});
  assert.ok((await afterClosed.json()).index>beforeClosed.index,'Server clock advances with no page loaded');
  await page.request.post(`http://127.0.0.1:${port}/api/research/replay/pause`,{data:{id:beforeClosed.id}});
  await page.goto(`http://127.0.0.1:${port}/`);await page.locator('#tab4').click();await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame&&!window.AutoGuardLiveReplay.frame.playing);
  // Advance the real backend while paused, then refresh to inspect a real simulated entry.
  await page.evaluate(async()=>{let f=window.AutoGuardLiveReplay.frame;for(let i=0;i<800&&!f.open_position&&!f.complete;i++){f=await window.AutoGuardLab.api('/api/research/replay/step',{id:f.id,revision:f.revision});}if(!f.open_position)throw Error('Expected a simulated entry');});
  await page.reload();await page.locator('#tab4').click();await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame?.open_position);
  await page.locator('[data-lab-view="replay"]').click();
  assert.match(await page.locator('#lab-live-position').innerText(),/Entry .* SL .* TP/);
  await page.locator('#lab-live-panel').scrollIntoViewIfNeeded();await page.screenshot({path:'build-output/lab-live-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'build-output/lab-live-mobile.png',fullPage:true});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  // Stop feedback is immediate even while the backend response is delayed.
  await page.route('**/api/research/replay/stop',async route=>{await new Promise(r=>setTimeout(r,800));await route.continue();});
  await page.locator('#lab-live-stop').click();
  assert.match(await page.locator('#lab-live-status').innerText(),/Stopping replay and returning/);
  assert.equal(await page.locator('#lab-live-stop').isDisabled(),true);
  assert.equal(await page.locator('#lab-live-play').isDisabled(),true);
  await page.waitForFunction(()=>!window.AutoGuardLab.busy);
  await page.unroute('**/api/research/replay/stop');
  assert.match(await page.locator('#lab-live-status').innerText(),/Stopped/);
  assert.match(await page.locator('#lab-live-position').innerText(),/Simulation flat/);
  const settled=await page.request.post(`http://127.0.0.1:${port}/api/research/replay/wallet`,{data:{}});
  const money=await settled.json();assert.equal(money.active_run,null);assert.ok(money.closed_trades>0);assert.notEqual(money.balance,5000);
  assert.equal(await page.locator('#lab-wallet-export').isEnabled(),true);
  // A completed batch replaces the visible replay, while each stays reachable.
  await page.locator('[data-control="0"]').click();await page.locator('#lab-sample').click();await page.waitForFunction(()=>!window.AutoGuardLab.busy);
  await page.locator('#lab-test-view').selectOption('batch');await page.locator('#lab-trials').fill('2');await page.locator('#lab-run').click();
  await page.waitForFunction(()=>window.AutoGuardLab.view==='results'&&!window.AutoGuardLab.busy,null,{timeout:60000});
  assert.equal(await page.locator('#lab-evidence').isVisible(),true);assert.equal(await page.locator('#lab-live-panel').isVisible(),false);
  await page.locator('[data-lab-view="replay"]').click();assert.equal(await page.locator('#lab-live-panel').isVisible(),true);assert.equal(await page.locator('#lab-evidence').isVisible(),false);
  await page.evaluate(async id=>window.AutoGuardLab.api('/api/research/replay/start',{dataset:id,native:false,autoplay:true,interval_ms:500,indicator:'ema',execution_model:'autoguard',capital:10000,spread_units:'points',execution:{commission:0,require_news:false,require_trend:false,exit_mode:'fixed'}}),initial.dataset.id);
  await page.reload();await page.locator('#tab4').click();await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame?.playing);
  const remote=await page.evaluate(()=>window.AutoGuardLiveReplay.frame);
  await page.request.post(`http://127.0.0.1:${port}/api/research/replay/speed`,{data:{id:remote.id,interval_ms:250}});
  await page.waitForFunction(()=>document.querySelector('#lab-live-speed').value==='250');
  await page.request.post(`http://127.0.0.1:${port}/api/research/replay/stop`,{data:{id:remote.id}});
  await page.waitForFunction(()=>!window.AutoGuardLab.busy&&!window.AutoGuardLiveReplay.frame);
  assert.match(await page.locator('#lab-live-status').innerText(),/stopped or expired/);
  // A ready native bridge starts directly; no launcher call or fixed wait.
  await page.locator('[data-control="0"]').click();await page.locator('#lab-sample').click();await page.waitForFunction(()=>!window.AutoGuardLab.busy&&window.AutoGuardLab.dataset);
  let launcherCalls=0;
  await page.route('http://127.0.0.1:8766/**',route=>{launcherCalls++;return route.fulfill({status:200,contentType:'application/json',body:'{"ok":true}'});});
  await page.route('**/api/research/replay/start',async route=>{
    const p=route.request().postDataJSON();assert.equal(p.native,true);
    const response=await route.fetch({postData:JSON.stringify({...p,native:false})});await route.fulfill({response});
  });
  await page.locator('#lab-test-view').selectOption('native');
  await page.locator('#lab-run').click();await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame);
  assert.equal(launcherCalls,0,'Already-ready MT5 must skip the launcher');
  const failed=await page.evaluate(()=>({...window.AutoGuardLiveReplay.frame,revision:window.AutoGuardLiveReplay.frame.revision+100,phase:'stopped',stopped:true,playing:false,complete:false,playback_error:'Simulation aborted'}));
  await page.route('**/api/research/replay/status',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(failed)}));
  await page.waitForFunction(()=>window.AutoGuardLiveReplay.frame?.stopped&&!window.AutoGuardLab.busy);
  assert.equal(await page.locator('#lab-live-play').isDisabled(),true);
  assert.equal(await page.locator('#lab-live-report').isDisabled(),true);
  assert.match(await page.locator('#lab-live-status').innerText(),/Simulation aborted/);
  await page.locator('#lab-live-stop').click();await page.waitForFunction(()=>!window.AutoGuardLab.busy);
  assert.deepEqual(errors,[]);
  console.log('PASS: real-engine replay clock advances with page closed, pause/step/reload recovery, open-before-close, observed SL/TP, stop and desktop/mobile. No input in native apps.');
 }finally{if(browser)await browser.close();server.kill();}
})().catch(e=>{console.error(e);process.exit(1)});
