/* global Chart -- provided by the dashboard/console host before this script loads. */
/* Running simulation: each advance is acknowledged; no completed result is animated. */
(() => {
  'use strict';
  const lab=window.AutoGuardLab,q=s=>document.querySelector(s);
  const walletPanel=document.createElement('section');walletPanel.id='lab-wallet-panel';walletPanel.className='panel section-gap';
  walletPanel.innerHTML='<div class="eyebrow">Simulated account · USD</div><h2>Strategy wallet</h2><p class="notice" id="lab-wallet-status" role="status">Loading simulated wallet…</p><p class="help">Starts with 5,000 USD. Candle replay uses this money for sizing, margin, fees and profit/loss with your selected Lab strategy and exit settings. Paused trades and money survive restarts. Stop closes paper positions at the last observed quote with configured costs. Batch tests are independent.</p><button class="btn" id="lab-wallet-export" disabled>Export latest wallet run</button>';
  q('#p4 .lab-output').prepend(walletPanel);
  walletPanel.insertAdjacentHTML('beforeend','<button class="btn" id="lab-wallet-replay" hidden>Open current replay</button>');
  q('#lab-wallet-replay').onclick=()=>lab.navigate('replay',{scroll:true});
  let wallet=null,walletPending=false;
  async function refreshWallet(){
    if(walletPending)return;walletPending=true;
    try{wallet=await lab.api('/api/research/replay/wallet',{});const cash=x=>Number(x).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});q('#lab-wallet-status').textContent=`Balance ${cash(wallet.balance)} USD · Equity ${cash(wallet.equity)} USD · Floating ${cash(wallet.floating)} USD · ${wallet.closed_trades} closed trades`;q('#lab-wallet-export').disabled=!wallet.last_run;q('#lab-wallet-replay').hidden=!wallet.active_run;}
    catch(e){q('#lab-wallet-status').textContent=e.message;}
    finally{walletPending=false;}
  }
  q('#lab-wallet-export').onclick=async()=>{try{if(wallet?.last_run)lab.downloadReport(await lab.api('/api/research/replay/wallet-report',{id:wallet.last_run}));}catch(e){q('#lab-wallet-status').textContent=e.message;}};
  refreshWallet();
  const mode=document.createElement('label');mode.className='help';
  mode.innerHTML='Test view <select id="lab-test-view"><option value="native">Live candle replay in MT5</option><option value="browser">Live candle replay here</option><option value="batch">Batch validation report</option></select>';
  q('#lab-selected-data').closest('.lab-test-context').after(mode);
  const panel=document.createElement('section');panel.className='panel section-gap';panel.id='lab-live-panel';panel.hidden=true;
  panel.innerHTML=`<div class="eyebrow">Sequential historical simulation</div><h2 id="lab-live-title">Live candle replay</h2>
    <p class="help">Decisions use completed candles. The next candle first appears at its open, with simulated entry, SL and TP; its completed range appears on the next step. OHLC data does not contain the actual intrabar path.</p>
    <div class="btns"><button class="btn pri" id="lab-live-play">Pause</button><button class="btn" id="lab-live-step">Next phase</button><button class="btn" id="lab-live-stop">Stop replay</button><label>Phase interval <select id="lab-live-speed"><option value="1000">1 second</option><option value="500" selected>0.5 seconds</option><option value="150">0.15 seconds</option></select></label><button class="btn" id="lab-live-report" disabled>Export completed replay</button></div>
    <p class="notice" role="status" id="lab-live-status"></p><div class="viewer-chart"><canvas id="lab-live-chart" role="img" aria-label="Only reached candles, simulated entry, SL and TP"></canvas></div>
    <p class="help" id="lab-live-position"></p><details><summary>Model and accuracy</summary><ul id="lab-live-limitations"></ul></details><h2>Recent completed trades</h2><div class="sc"><table><thead><tr><th>Entry UTC</th><th>Side</th><th>Entry</th><th>Exit</th><th>Net</th><th>Reason</th></tr></thead><tbody id="lab-live-events"></tbody></table></div>`;
  q('#p4 .lab-output').prepend(panel);
  let frame=null,chart=null,playing=false,pending=false,timer=null,generation=0;
  const time=t=>new Date(t*1000).toISOString().slice(0,19).replace('T',' '),num=x=>Number(x).toLocaleString(undefined,{maximumFractionDigits:6});
  const status=t=>q('#lab-live-status').textContent=t;
  const message=e=>e.message==='Unknown endpoint.'?'Restart the tracker from the AutoGuard tray menu, then reload Indicator Lab to activate this update.':e.message;
  function buttonLabel(){
    const comparing=lab.view==='compare',batch=comparing||q('#lab-test-view').value==='batch';
    mode.hidden=comparing;q('#lab-run').closest('.lab-actions').hidden=comparing;
    if(!lab.busy)q('#lab-run').textContent=batch?'Run batch validation':'Start live candle replay';
    ['#lab-capital','#lab-windows','#lab-trials','#lab-seed','#lab-stress','#lab-repeat'].forEach(id=>q(id).closest('label').hidden=!batch);
    q('#lab-balance-status').hidden=!batch;
    q('#lab-auto').hidden=q('#lab-watch').hidden=!batch;
  }
  q('#lab-test-view').onchange=()=>{lab.stopRepeat();q('#lab-repeat').checked=false;buttonLabel();};
  addEventListener('lab:view',buttonLabel);
  addEventListener('lab:busy',e=>{q('#lab-test-view').disabled=e.detail;buttonLabel();});buttonLabel();
  function pause(){playing=false;clearTimeout(timer);q('#lab-live-play').textContent='Play';}
  // The tracker owns time. This timer only observes; hiding/closing this page
  // must never stop the MT5 replay or change its speed.
  function schedule(){clearTimeout(timer);if(frame&&!frame.complete&&!frame.stopped)timer=setTimeout(()=>refresh(),350);}
  const candles={id:'observedCandles',afterDatasetsDraw(c){
    if(!c.$bars)return;
    const {ctx,scales:{x,y}}=c,width=Math.max(2,Math.min(9,c.chartArea.width/c.$bars.length*.65));ctx.save();
    for(const b of c.$bars){const px=x.getPixelForValue(b.time),o=y.getPixelForValue(b.open),z=y.getPixelForValue(b.close);ctx.fillStyle=ctx.strokeStyle=b.close>=b.open?'#5ed5b0':'#fb8192';ctx.beginPath();ctx.moveTo(px,y.getPixelForValue(b.high));ctx.lineTo(px,y.getPixelForValue(b.low));ctx.stroke();ctx.fillRect(px-width/2,Math.min(o,z),width,Math.max(1,Math.abs(o-z)));}
    if(c.$position)for(const [key,color] of [['entry','#8aaeff'],['sl','#fb8192'],['tp','#5ed5b0']]){const py=y.getPixelForValue(c.$position[key]);ctx.strokeStyle=ctx.fillStyle=color;ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(c.chartArea.left,py);ctx.lineTo(c.chartArea.right,py);ctx.stroke();ctx.font='12px sans-serif';ctx.fillText('Current '+key.toUpperCase()+' '+num(c.$position[key]),c.chartArea.left+6,py-5);}ctx.restore();
  }};
  function draw(f){
    if(frame?.id===f.id&&f.revision<frame.revision)return;
    const unchanged=frame?.id===f.id&&frame.revision===f.revision;
    frame=f;q('#lab-live-title').textContent=f.dataset.symbol+' · '+f.dataset.timeframe+' signals / '+f.execution_timeframe+' execution';
    if(!unchanged)refreshWallet();
    playing=!!f.playing;q('#lab-live-play').textContent=playing?'Pause':'Play';
    q('#lab-live-stop').disabled=false;
    const speed=q('#lab-live-speed'),interval=String(f.interval_ms||500);
    if(![...speed.options].some(o=>o.value===interval))speed.add(new Option(`${Number(interval)/1000} seconds`,interval));
    speed.value=interval;
    lab.refreshView();
    const bars=f.bars,now=bars.at(-1).time,dt=({M1:60,M5:300,M15:900,M30:1800,H1:3600,H4:14400,D1:86400,W1:604800})[f.execution_timeframe],first=bars[0].time;
    const phase=f.phase==='open'?'OPEN — high, low and close withheld':f.phase==='close'?'CLOSE — completed candle revealed':'COMPLETE';
    status(`${playing?'PLAYING':'PAUSED'} · ${f.native?(f.native_ready?'MT5 chart confirmed · ':'Waiting for MT5 chart acknowledgement · '):''}${time(now)} UTC · ${phase} · ${f.index+1} / ${f.total} candles · Equity ${num(f.equity)} · ${f.trades} closed trades`);
    if(f.native_error){pause();status(f.native_error);}
    if(f.playback_error)status(f.playback_error);
    q('#lab-live-report').disabled=!f.complete;q('#lab-live-play').disabled=f.complete||f.stopped;q('#lab-live-step').disabled=f.complete||f.stopped||playing;
    if(f.complete||f.stopped){pause();lab.setBusy(false);}
    if(unchanged)return; // Control state can change without a new candle revision.
    const pos=f.open_position;
    q('#lab-live-position').textContent=pos?`${pos.side} (simulated) · Entry ${num(pos.entry)} · SL ${num(pos.sl)} · TP ${num(pos.tp)} · ${num(pos.remaining)} lots`:'Simulation flat';
    q('#lab-live-limitations').replaceChildren(...f.warnings.map(w=>{const li=document.createElement('li');li.textContent=w;return li;}));
    q('#lab-live-events').replaceChildren(...f.journal.slice(-30).reverse().map(t=>{const tr=document.createElement('tr');[time(t.entry_time),t.side,num(t.entry),num(t.exit),num(t.net),t.reason].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.append(td);});return tr;}));
    const datasets=[{label:'High',data:bars.map(b=>({x:b.time,y:b.high})),pointRadius:0,borderColor:'transparent'}, {label:'Low',data:bars.map(b=>({x:b.time,y:b.low})),pointRadius:0,borderColor:'transparent'}];
    const line=(label,a,b,price,color)=>{if(b<first||a>now+dt)return;datasets.push({label,data:[{x:Math.max(a,first),y:price},{x:Math.max(a+dt*.4,b),y:price}],showLine:true,pointRadius:0,borderColor:color,borderWidth:1.5});};
    for(const t of [...f.journal,...(pos?[pos]:[])]){
      const end=t.exit_time??(now+(f.phase==='open'?0:dt)),history=t.stop_history||[{time:t.entry_time,sl:t.sl}];
      history.forEach((h,i)=>{if(h.time<=end)line('SL',h.time,Math.min(end,history[i+1]?.time??end),h.sl,'#fb8192');});
      line('TP',t.entry_time,end,t.tp,'#5ed5b0');line(t.side+' entry',t.entry_time,end,t.entry,'#8aaeff');
      if(t.exit_time>=first)datasets.push({label:'Exit',data:[{x:t.exit_time,y:t.exit}],pointStyle:'crossRot',pointRadius:6,borderColor:'#e6ba7b'});
    }
    if(!chart)chart=new Chart(q('#lab-live-chart'),{type:'scatter',data:{datasets:[]},plugins:[candles],options:{animation:false,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{type:'linear',ticks:{maxTicksLimit:6,callback:x=>time(x).slice(5,16)}},y:{}}}});
    chart.$bars=bars;chart.$position=pos;chart.data.datasets=datasets;chart.options.scales.x.min=first-dt;chart.options.scales.x.max=now+dt*2;chart.update('none');
  }
  async function refresh(){
    if(pending){schedule();return;}if(!frame||frame.complete||frame.stopped)return;pending=true;const version=generation;
    try{const f=await lab.api('/api/research/replay/status',{id:frame.id});if(version===generation)draw(f);}
    catch(e){if(version===generation){pause();if(e.message.startsWith('Replay expired or was replaced')){frame=null;lab.setBusy(false);q('#lab-live-play').disabled=q('#lab-live-step').disabled=q('#lab-live-report').disabled=true;status('Replay stopped or expired. Start a new test.');}else status(message(e));}}
    finally{pending=false;if(version===generation)schedule();}
  }
  let controlling=false;
  async function control(action,extra={}){
    if(!frame||controlling)return;const version=++generation;controlling=true;clearTimeout(timer);
    q('#lab-live-play').disabled=q('#lab-live-step').disabled=true;
    status(action==='step'?'Advancing one phase…':action==='speed'?'Updating speed…':action==='play'?'Resuming…':'Pausing…');
    try{const f=await lab.api('/api/research/replay/'+action,{id:frame.id,revision:frame.revision,...extra});if(version===generation){draw(f);schedule();}}
    catch(e){if(version===generation)status(message(e));}
    finally{controlling=false;if(version===generation){q('#lab-live-play').disabled=!frame||frame.complete||frame.stopped;q('#lab-live-step').disabled=!frame||frame.complete||frame.stopped||playing;schedule();}}
  }
  q('#lab-live-play').onclick=()=>control(playing?'pause':'play');
  q('#lab-live-step').onclick=()=>control('step');q('#lab-live-speed').onchange=()=>control('speed',{interval_ms:Number(q('#lab-live-speed').value)});
  q('#lab-live-stop').onclick=async()=>{
    pause();const version=++generation;
    q('#lab-live-play').disabled=q('#lab-live-step').disabled=q('#lab-live-stop').disabled=true;
    status('Stopping replay and returning to live charts…');
    if(!frame){lab.setBusy(false);q('#lab-live-stop').disabled=false;status('Replay start cancelled.');return;}
    try{const result=await lab.api('/api/research/replay/stop',{id:frame.id});if(version!==generation)return;frame=null;lab.setBusy(false);q('#lab-live-position').textContent='Simulation flat · paper positions settled in the wallet';refreshWallet();status(result.warning||'Stopped. Returning to live charts. Paper positions settled at the last observed quote with configured costs.');}
    catch(e){
      if(version===generation){
        if(e.message.startsWith('Replay expired or was replaced')){
          frame=null;lab.setBusy(false);refreshWallet();
          status('Replay stopped or expired. Start a new test.');
        }else{status(e.message);schedule();}
      }
    }
    finally{if(version===generation){q('#lab-live-stop').disabled=false;q('#lab-live-play').disabled=!frame||frame.complete||frame.stopped;q('#lab-live-step').disabled=!frame||frame.complete||frame.stopped||playing;q('#lab-live-report').disabled=!frame?.complete;}}
  };
  q('#lab-live-report').onclick=async()=>{try{lab.downloadReport(await lab.api('/api/research/replay/report',{id:frame.id}));}catch(e){status(e.message);}};
  const batch=q('#lab-run').onclick;
  q('#lab-run').onclick=async()=>{
    if(q('#lab-test-view').value==='batch')return batch();
    if(lab.busy||!lab.dataset)return;
    const version=++generation;pause();lab.stopRepeat();q('#lab-repeat').checked=false;
    let settings;try{settings=lab.options(false);}catch(e){q('#lab-test-status').textContent=e.message;return;}
    lab.setBusy(true);lab.navigate('replay',{scroll:true});q('#lab-live-stop').disabled=false;status('Preparing sequential replay…');
    try{
      if(frame&&!frame.complete&&!frame.stopped){
        try{await lab.api('/api/research/replay/stop',{id:frame.id});}
        catch(e){if(!e.message.startsWith('Replay expired or was replaced'))throw e;}
      }
      frame=null;
      const native=q('#lab-test-view').value==='native';
      let f;
      for(let attempt=0;attempt<120;attempt++){
        if(version!==generation)return;
        try{f=await lab.api('/api/research/replay/start',{...settings,automatic:false,native,autoplay:true,interval_ms:Number(q('#lab-live-speed').value)});break;}
        catch(e){
          if(!native||!e.message.startsWith('Waiting for the updated')||attempt===119)throw e;
          if(attempt===0){
            status('Opening MT5 and waiting for its updated AutoGuard chart…');
            const r=await fetch('http://127.0.0.1:8766/ag/do?a=start',{method:'POST',headers:{'X-AutoGuard':'1'}});
            const result=await r.json();if(!r.ok||result.error)throw Error(result.error||'Could not open MT5. Open AutoGuard.exe and retry.');
          }
          await new Promise(resolve=>setTimeout(resolve,250));
        }
      }
      if(version!==generation){if(f)await lab.api('/api/research/replay/stop',{id:f.id});return;}
      draw(f);schedule();
    }catch(e){if(version===generation){status(message(e));lab.setBusy(false);q('#lab-live-stop').disabled=!frame;}}
  };
  const initialGeneration=generation;
  lab.api('/api/research/replay/current',{}).then(f=>{if(generation===initialGeneration&&f.id&&!frame&&!lab.busy){draw(f);schedule();if(!f.complete&&!f.stopped)lab.setBusy(true);}}).catch(()=>{});
  addEventListener('pagehide',()=>clearTimeout(timer));
  window.AutoGuardLiveReplay={get frame(){return frame;},pause:()=>control('pause')};
  q('#lab-live-play').disabled=q('#lab-live-step').disabled=q('#lab-live-stop').disabled=q('#lab-live-report').disabled=true;
  status('No replay started. Open Test strategy to choose a strategy and start candle replay.');
  lab.refreshView();
})();
