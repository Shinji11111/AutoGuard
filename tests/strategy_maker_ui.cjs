const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs/promises');
const {spawn} = require('node:child_process');
const {chromium} = require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));

(async()=>{
  const server=spawn('python',['tests/lab_preview_server.py','--strategy-fixture'],{windowsHide:true});
  let browser;
  try {
    const port=await new Promise((resolve,reject)=>{
      server.stdout.once('data',x=>resolve(Number(x.toString().trim())));
      server.once('exit',code=>reject(Error('Fixture exited '+code)));
    });
    browser=await chromium.launch({channel:'msedge',headless:true});
    const page=await browser.newPage({viewport:{width:1440,height:960},permissions:['clipboard-read','clipboard-write']});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',route=>new URL(route.request().url()).origin==='http://127.0.0.1:'+port
      ?route.continue():route.fulfill({status:404,body:'{}'}));
    await page.goto('http://127.0.0.1:'+port);
    await page.locator('#tab4').click();
    await page.getByRole('button',{name:'Strategy Maker',exact:true}).click();
    const panel=page.locator('#strategy-maker');
    await panel.locator('[name=symbol]').fill('EURUSD');
    await panel.getByRole('button',{name:'Generate report',exact:true}).click();
    await panel.getByText('Report and AI interpretation ready.').waitFor();
    assert.match(await panel.locator('[data-feed]').innerText(),/News unavailable/);
    assert.match(await panel.locator('[data-ai]').innerText(),/Mixed/);
    assert.equal(await panel.locator('[data-backtest]').isEnabled(),true);
    await panel.locator('[data-fee]').fill('5');
    await panel.locator('[data-slippage]').fill('3');
    await panel.locator('[data-train]').fill('60');
    await panel.getByRole('button',{name:'Run rules backtest',exact:true}).click();
    await panel.locator('[data-backtest-status]').filter({hasText:'Backtest complete'}).waitFor();
    assert.match(await panel.locator('[data-backtest-results]').innerText(),/Profit factor/);
    assert.match(await panel.locator('[data-backtest-results]').innerText(),/Overfitting risk/);
    assert.match(await panel.locator('[data-backtest-results]').innerText(),/Holdout/);
    await panel.getByRole('button',{name:'Copy report'}).click();
    assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/EURUSD · H1/);
    for(const ext of ['json','md']){
      const wait=page.waitForEvent('download');
      await panel.locator('[data-export='+ext+']').click();
      const d=await wait;
      assert.match(d.suggestedFilename(),new RegExp(ext+'$'));
      const contents=await fs.readFile(await d.path(),'utf8');
      if(ext==='json'){
        const saved=JSON.parse(contents);
        assert.equal(saved.meta.timeframes_used.length,5);
        assert.equal(saved.ai_strategy.rules.direction,'long');
        assert.equal(saved.backtest.settings.fee_bps,5);
        assert.equal(saved.backtest.settings.slippage_bps,3);
        assert.equal(saved.backtest.walk_forward.train_fraction,.6);
      }
      else assert.match(contents,/market_snapshot/);
    }
    await panel.locator('[name=mode]').selectOption('full');
    await panel.locator('[data-retry]').click();
    await panel.getByText('isolated fixture · full report').waitFor();
    await panel.getByRole('button',{name:'Run rules backtest',exact:true}).click();
    await panel.locator('[data-backtest-status]').filter({hasText:'Backtest complete'}).waitFor();
    for(const width of [1440,768,390]){
      await page.setViewportSize({width,height:960});
      await panel.scrollIntoViewIfNeeded();
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await panel.screenshot({path:'build-output/strategy-maker-'+width+'.png'});
    }
    await panel.locator('[data-fee]').fill('4');
    assert.equal(await panel.locator('[data-backtest-results]').innerText(),'');
    await page.route('**/api/research/strategy/interpret',async route=>{
      const response=await route.fetch();
      const ai=await response.json();
      ai.rules=null;ai.rules_warning='Rules unavailable or invalid; free-text strategy retained.';
      await route.fulfill({json:ai});
    });
    await panel.locator('[data-retry]').click();
    await panel.getByRole('alert').filter({hasText:'free-text strategy retained'}).waitFor();
    assert.match(await panel.locator('[data-ai]').innerText(),/Mixed/);
    assert.equal(await panel.locator('[data-backtest]').isEnabled(),false);
    await panel.screenshot({path:'build-output/strategy-maker-invalid-rules.png'});
    await panel.locator('[name=symbol]').fill('NEW');
    await panel.locator('[name=symbol]').blur();
    assert.equal(await panel.locator('[data-results]').isVisible(),false);
    await page.locator('[data-lab-view=test]').click();
    assert.equal(await page.locator('#lab-indicator').isVisible(),true);
    assert.deepEqual(errors,[]);
    console.log('PASS Strategy Maker generation, AI fixture, news fallback, clipboard, both exports, regeneration, navigation and three viewport sizes.');
  }finally{
    if(browser)await browser.close();
    server.kill();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
