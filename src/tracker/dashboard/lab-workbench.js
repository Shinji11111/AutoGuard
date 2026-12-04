/* global Chart -- provided by the dashboard/console host before this script loads. */
/* Research-only workspace. Calls research endpoints; never submits live commands. */
(() => {
  'use strict';
  const lab=window.AutoGuardLab, q=s=>document.querySelector(s);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num=v=>v==null?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:2});
  const pct=v=>v==null?'—':num(v)+'%';
  const date=t=>new Date(t*1000).toISOString().slice(0,10);
  const minute=t=>new Date(t*1000).toISOString().replace('T',' ').slice(0,16);
  const table=(headers,rows)=>`<div class="sc"><table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
  const row=values=>'<tr>'+values.map(v=>`<td>${v}</td>`).join('')+'</tr>';
  let datasets=[], savedRuns=[], stopped=false, comparisonBusy=false;
  const key='autoguard.research.experiments.v2';
  try {const data=JSON.parse(localStorage.getItem(key)||'[]');if(Array.isArray(data))savedRuns=data.slice(0,20);} catch {}
  const output=q('#p4 .lab-output');
  const controlPanels=[...q('#p4 .lab-controls').children];
  const controlTabs=document.createElement('div');controlTabs.className='lab-control-tabs';controlTabs.setAttribute('aria-label','Indicator Lab navigation');
  controlTabs.innerHTML='<button class="btn" data-lab-home>Home</button>'+[['data','Market data'],['test','Test strategy'],['maker','Strategy Maker'],['history','History'],['replay','Replay'],['results','Results'],['compare','Compare'],['notebook','Notebook']].map(([id,label])=>`<button class="btn" data-lab-view="${id}" ${id==='data'?'data-control="0"':id==='test'?'data-control="1"':''} aria-pressed="false">${label}</button>`).join('');
  q('#p4 .lab-layout').before(controlTabs);
  const context=document.createElement('div');context.className='notice lab-test-context';context.setAttribute('role','status');
  context.innerHTML='<p id="lab-selected-data"></p><button class="btn" id="lab-choose-data">Choose market data</button>';
  controlPanels[1].querySelector('h2').after(context);
  let activeView='test';
  const emptyView=document.createElement('section');emptyView.id='lab-view-empty';emptyView.className='panel';
  emptyView.innerHTML='<p></p><button class="btn pri">Open Test strategy</button>';
  emptyView.querySelector('button').onclick=()=>navigate('test',{scroll:true});output.append(emptyView);
  function navigate(view,{scroll=false}={}){
    if(!['data','test','maker','history','replay','results','compare','notebook'].includes(view))return;
    activeView=view;q('#p4').dataset.labView=view;
    controlPanels.forEach((p,i)=>p.hidden=!(i===0&&view==='data'||i===1&&['test','compare'].includes(view)));
    q('#p4 .lab-controls').hidden=!['data','test','compare'].includes(view);
    controlTabs.querySelectorAll('[data-lab-view]').forEach(b=>{const selected=b.dataset.labView===view;b.classList.toggle('on',selected);b.setAttribute('aria-pressed',String(selected));});
    for(const child of output.children){
      const views=child.id==='strategy-maker'?['maker']:child.id==='lab-live-panel'?['replay']:child.id==='lab-wallet-panel'?['test']:child.classList.contains('lab-history')?['history']:child.id==='lab-evidence'||child.id==='lab-results'?['results']:child.classList.contains('lab-cross')?['compare']:child.id==='lab-notebook-panel'?['notebook']:[];
      child.hidden=!views.includes(view)||(child.id==='lab-results'&&resultView!=='Performance');
    }
    q('#p4 .lab-output').hidden=['data'].includes(view);
    emptyView.hidden=!(view==='results'&&!current);
    emptyView.querySelector('p').textContent='No batch results yet. Open Test strategy, choose Batch validation report and run a test.';
    if(view==='history'){review.open=true;window.dispatchEvent(new Event('resize'));}
    if(view==='results')drawdownChart?.resize();
    window.dispatchEvent(new CustomEvent('lab:view',{detail:view}));
    if(scroll&&!q('#p4').classList.contains('hide')){q('#p4 .lab-controls').scrollTop=0;controlTabs.scrollIntoView({block:'start'});}
  }
  function updateContext(){q('#lab-selected-data').textContent=lab.dataset?`${lab.dataset.symbol} · ${lab.dataset.timeframe} · ${num(lab.dataset.count)} saved candles. Choose a strategy and test view below.`:'Choose saved data, download history or load sample candles before running your strategy.';q('#lab-choose-data').textContent=lab.dataset?'Change market data':'Choose market data';}
  controlTabs.querySelector('[data-lab-home]').onclick=()=>window.tab(1);
  controlTabs.querySelectorAll('[data-lab-view]').forEach(b=>b.onclick=()=>navigate(b.dataset.labView,{scroll:true}));
  q('#lab-choose-data').onclick=()=>navigate('data',{scroll:true});
  lab.navigate=navigate;lab.refreshView=()=>navigate(activeView);Object.defineProperty(lab,'view',{get:()=>activeView});
  const combinations=q('#lab-combinations').parentElement;
  const comboDetails=document.createElement('details');comboDetails.className='wide lab-advanced';
  comboDetails.innerHTML='<summary>Optional confirmation indicators</summary>';
  combinations.before(comboDetails);comboDetails.append(combinations);
  comboDetails.append(q('#lab-combine').closest('label'));
  // Long operational explanations remain available without hiding the controls.
  const dataHelp=controlPanels[0].querySelector('p.help');
  const dataDetails=document.createElement('details');dataDetails.className='lab-advanced';dataDetails.innerHTML='<summary>History coverage & download limits</summary>';
  dataHelp.before(dataDetails);dataDetails.append(dataHelp);
  const contract=document.createElement('details');contract.className='lab-advanced';
  const contractFields={point:'Price per spread point',tick_size:'Minimum price tick',tick_value:'Loss tick value / lot',volume_min:'Minimum lot',volume_max:'Maximum lot',volume_step:'Lot increment',margin_per_lot:'Margin / lot'};
  contract.innerHTML='<summary>CSV contract specification</summary><p class="help">Enter the actual contract values in account currency before importing CSV. Spread must be in points. These values are saved with that dataset and used for cross-instrument studies. Values must come from your broker or data provider.</p><div class="lab-form">'+Object.entries(contractFields).map(([id,title])=>`<label>${title}<input class="in" type="number" step="any" min="0" data-contract="${id}"></label>`).join('')+'<label>Account currency<input class="in" data-contract="currency" maxlength="16" placeholder="e.g. USD"></label></div>';
  q('#lab-file').closest('.lab-form').before(contract);
  window.AutoGuardLabContract=()=>{const fields=[...contract.querySelectorAll('input')];if(fields.every(el=>!el.value.trim()))return null;if(fields.some(el=>!el.value.trim()))throw Error('Complete every CSV contract specification field before importing or testing.');return Object.fromEntries(fields.map(el=>[el.dataset.contract,el.dataset.contract==='currency'?el.value.trim():Number(el.value)]));};
  const history=q('#lab-review-panel');
  const review=document.createElement('details');review.className='panel lab-history';
  review.innerHTML='<summary>Historical chart & candle replay</summary>';
  history.before(review);review.append(history);
  // Inputs remain first in the reading order; history is available on demand.
  const nav=document.createElement('p');nav.className='lab-workflow';
  nav.textContent='Choose data → Test strategy → Inspect replay or results · Research only';
  controlTabs.before(nav);
  q('#lab-empty').innerHTML='<div class="eyebrow">Evidence before conviction</div><h2>Your next experiment starts here.</h2><p>Choose broker history, import saved candles, or load the artificial demo. Set explicit costs, then run a strategy. Validation windows, cost stress and trade diagnostics will appear here.</p><div class="lab-empty-grid"><div><b>10</b><span>Strategy families</span></div><div><b>44</b><span>Candidate configurations</span></div><div><b>OOS</b><span>Chronological validation</span></div></div>';
  const diagnostics=document.createElement('section');diagnostics.id='lab-evidence';diagnostics.className='hide';
  q('#lab-results').before(diagnostics);
  const basket=document.createElement('section');basket.className='panel lab-cross section-gap';
  basket.innerHTML=`<div class="hd"><div><div class="eyebrow">Cross-market robustness</div><h2>Test the same hypothesis across instruments</h2></div></div><p class="help">Choose up to six saved datasets with their own contract snapshots. Every instrument starts with the same test settings; each window starts flat. These are independent tests, not a shared-capital portfolio. No connected account is required. Tests use the independent batch starting balance and never change the simulated wallet. Saved M1 coverage is preferred; otherwise execution uses each dataset’s native OHLC candles. Different dates, currencies and specifications are shown explicitly.</p><div id="lab-basket-list" class="lab-dataset-list">Load broker datasets to build a comparison.</div><div class="btns"><button class="btn pri" id="lab-basket-run">Compare selected datasets</button><button class="btn" id="lab-basket-stop" disabled>Stop after current test</button></div><p class="notice" id="lab-basket-status" role="status">Each run uses the selected strategy and confirmations. No parameter search across instruments.</p><div id="lab-basket-results"></div>`;
  output.append(basket);
  const notebook=document.createElement('section');notebook.id='lab-notebook-panel';notebook.className='panel section-gap';
  notebook.innerHTML='<div class="hd"><h2>Experiment notebook<small>latest 20 · saved in this browser</small></h2><button class="chip" id="lab-notebook-export">Export notebook ↓</button></div><p class="help">Each snapshot preserves dataset hashes, effective settings, cost assumptions and validation summaries. Full reports and trade CSVs are available for the current run. Rerunning or tuning against validation reduces its independence.</p><div id="lab-notebook"></div><p class="help" id="lab-notebook-status"></p>';
  output.append(notebook);
  function compact(r){return {id:Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,7),completed_at:r.completed_at,
    symbol:r.dataset.symbol,timeframe:r.dataset.timeframe,source:r.dataset.source,first:r.dataset.first,last:r.dataset.last,
    currency:r.broker?.currency||r.account?.currency,capital:r.account?.balance,selected:r.selected,
    full:{return_pct:r.full.return_pct,max_dd_pct:r.full.max_dd_pct,trades:r.full.trades,expectancy_r:r.full.expectancy_r},
    validation:r.validation_summary,experiment:r.experiment,
    windows:(r.walk_forward||[]).map(w=>({start:w.test_start,end:w.test_end,selected:w.selected,out_of_sample:w.out_of_sample,cost_stress:w.cost_stress}))};}
  function remember(r){savedRuns.unshift(compact(r));savedRuns=savedRuns.slice(0,20);try{localStorage.setItem(key,JSON.stringify(savedRuns));q('#lab-notebook-status').textContent='Saved locally. Export a notebook to keep it outside this browser.';}catch{q('#lab-notebook-status').textContent='Browser storage unavailable or full. Export the notebook to preserve these experiments.';}drawNotebook();}
  function drawNotebook(){q('#lab-notebook').innerHTML=savedRuns.length?table(['Instrument / source','Setup','Period','Mean OOS','OOS trades','Worst OOS DD'],savedRuns.map(r=>row([`${esc(r.symbol)} ${esc(r.timeframe)}<small>${esc(r.source)} · ${esc(r.currency)} · balance ${num(r.capital)}</small>`,esc(lab.label(r.selected)),`${date(r.first)} → ${date(r.last)}`,pct(r.validation?.mean_return_pct),num(r.validation?.trades),pct(r.validation?.worst_drawdown_pct)]))):'<p class="empty">Your completed research runs will be recorded here.</p>';}
  function download(text,name,type='text/csv'){const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  q('#lab-notebook-export').onclick=()=>download(JSON.stringify(savedRuns,null,2),'AutoGuard_experiment_notebook.json','application/json');
  drawNotebook();
  let current=null, drawdownChart=null, resultView='Validation';
  const resultTabs=['Validation','Performance','Trades','Assumptions'];
  function selectView(name){resultView=name;diagnostics.querySelectorAll('[data-view]').forEach(el=>el.hidden=el.dataset.view!==name);diagnostics.querySelectorAll('[data-tab]').forEach(el=>{el.classList.toggle('on',el.dataset.tab===name);el.setAttribute('aria-pressed',String(el.dataset.tab===name));});q('#lab-results').hidden=activeView!=='results'||name!=='Performance';if(name==='Performance')drawdownChart?.resize();}
  function show(r){
    current=r;remember(r);diagnostics.classList.remove('hide');
    const d=r.diagnostics||{},v=r.validation_summary||{},walks=r.walk_forward||[];
    diagnostics.innerHTML=`<div class="lab-result-heading"><div><div class="eyebrow">Completed experiment · ${esc(r.dataset.source==='sample'?'ARTIFICIAL DEMO':r.dataset.source)}</div><h2>${esc(r.dataset.symbol)} <span>${esc(r.dataset.timeframe)} / ${esc(r.execution_timeframe)} OHLC fills</span></h2><p class="help">${esc(lab.label(r.selected))} · ${date(r.dataset.first)} → ${date(r.dataset.last)}</p></div><div class="btns"><button class="chip" id="lab-full-report">Full report ↓</button><button class="chip" id="lab-trades-csv">Trade CSV ↓</button></div></div>
      <div class="lab-result-tabs" aria-label="Research result sections">${resultTabs.map(t=>`<button class="btn" data-tab="${t}" aria-pressed="false">${t}</button>`).join('')}</div>
      <div data-view="Validation"><div class="metrics lab-evidence-metrics"><div class="metric"><span>Mean OOS window</span><b>${pct(v.mean_return_pct)}</b><small>Independent windows · not compounded</small></div><div class="metric"><span>Positive windows</span><b>${num(v.positive_windows)} / ${num(v.windows)}</b><small>${num(v.trades)} out-of-sample trades</small></div><div class="metric"><span>OOS expectancy</span><b>${num(v.expectancy_r)} R</b><small>Trade-weighted across windows</small></div><div class="metric"><span>Worst window drawdown</span><b>${pct(v.worst_drawdown_pct)}</b><small>Equity peak to trough</small></div></div>
      <section class="panel section-gap"><h2>Walk-forward validation</h2><p class="help">First half trains the initial setup. Each later window uses only earlier data to select parameters. All windows reset capital and positions. Random percentile is a descriptive comparison, not statistical significance.</p>${table(['OOS period (UTC)','Training-selected setup','Trades','Net return','DD','Expectancy','Random percentile','Stressed return'],walks.map(w=>row([`${minute(w.test_start)} → ${minute(w.test_end)}`,esc(lab.label(w.selected)),num(w.out_of_sample.trades),pct(w.out_of_sample.return_pct),pct(w.out_of_sample.max_dd_pct),num(w.out_of_sample.expectancy_r)+' R',pct(w.random_percentile),pct(w.cost_stress?.return_pct)])))}<p class="help">Cost stress: twice commission and twice slippage plus one point per side. Uses the same training-selected parameters. No spread, liquidity or swap shock.</p></section>
      <section class="panel section-gap"><h2>Why entries did not happen</h2>${table(['Window','Blocked attempts / reasons'],walks.map((w,i)=>row([i+1,esc(Object.entries(w.out_of_sample.blocked||{}).map(([k,n])=>`${k}: ${n}`).join(' · ')||'None')])))}<p class="help">${esc(v.basis||'')} ${v.trades<30?'Small OOS sample: fewer than 30 trades. No evidence of a reliable edge has been established.':''}</p></section></div>
      <div data-view="Performance"><section class="panel section-gap"><h2>Drawdown below previous peak<small>full history · exploratory</small></h2><div class="research-chart"><canvas id="lab-underwater" role="img" aria-label="Full-history percentage drawdown"></canvas></div></section><section class="panel section-gap"><h2>Monthly marked-to-market returns<small>partial boundary months included</small></h2><div class="lab-months">${(d.monthly||[]).map(m=>`<div class="${m.return_pct>=0?'g':'r'}"><span>${esc(m.month)}</span><b>${pct(m.return_pct)}</b></div>`).join('')}</div></section></div>
      <div data-view="Trades"><section class="panel section-gap"><h2>Trade quality<small>full history · exploratory</small></h2><p class="help">${esc(d.sample_note||'')} Win frequency 95% Wilson interval: ${d.win_rate_interval_95?.map(pct).join(' – ')||'Unavailable'}. This assumes independent observations and is not a profit forecast.</p>${table(['Side','Trades','Net','Expectancy'],Object.entries(d.by_side||{}).map(([side,s])=>row([esc(side),num(s.trades),num(s.net),num(s.expectancy_r)+' R'])))}<p class="help">Average net / trade: ${num(d.average_trade)} ${esc(r.broker?.currency)} · Average holding time: ${num(d.average_hold_minutes)} minutes</p><h2>Exit attribution</h2>${table(['Exit reason','Trades','Net'],Object.entries(d.exits||{}).map(([reason,s])=>row([esc(reason),num(s.trades),num(s.net)])))}</section><section class="panel section-gap"><h2>Latest 200 simulated trades</h2>${table(['Entry UTC','Side','Lots','Net','R','MAE / MFE (R)','Exit'],r.full.journal.slice(-200).reverse().map(t=>row([esc(new Date(t.entry_time*1000).toISOString().replace('T',' ').slice(0,19)),esc(t.side),num(t.lots),num(t.net),num(t.r),num(t.mae_r)+' / '+num(t.mfe_r),esc(t.reason)])))}</section></div>
      <div data-view="Assumptions"><section class="panel section-gap"><h2>Data & execution audit</h2><p class="help">${esc(r.dataset.symbol)} · ${num(r.dataset.count)} signal candles · ${num(r.execution_dataset?.count)} ${esc(r.execution_timeframe)} execution candles · ${num(r.missing_minutes)} missing elapsed minutes (includes market closures). No interpolation.</p><p class="help">Signal data SHA-256: <code>${esc(r.experiment?.signal_sha256||'Unavailable')}</code></p><ul class="lab-limitations">${(r.warnings||[]).map(w=>`<li>${esc(w)}</li>`).join('')}</ul><details><summary>Effective reproducible configuration</summary><pre>${esc(JSON.stringify(r.experiment,null,2))}</pre></details></section></div>`;
    diagnostics.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>selectView(b.dataset.tab));
    q('#lab-full-report').onclick=()=>lab.downloadReport(r);
    q('#lab-trades-csv').onclick=()=>{const fields=['entry_time','exit_time','side','entry','exit','lots','net','r','mae_r','mfe_r','reason'];const cell=x=>'"'+String(x??'').replace(/"/g,'""')+'"';download([fields.join(','),...current.full.journal.map(t=>fields.map(f=>cell(t[f])).join(','))].join('\r\n'),'AutoGuard_simulated_trades.csv');};
    drawdownChart?.destroy();
    drawdownChart=new Chart(q('#lab-underwater'),{type:'line',data:{labels:(d.drawdown||[]).map(p=>p[0]),datasets:[{label:'Drawdown %',data:(d.drawdown||[]).map(p=>p[1]),fill:true,borderColor:'#ed8a91',backgroundColor:'#ed8a9120',pointRadius:0,borderWidth:1.5}]},options:{maintainAspectRatio:false,animation:false,scales:{x:{ticks:{maxTicksLimit:6,callback:value => d.drawdown?.[value] ? date(d.drawdown[value][0]) : ''}},y:{max:0}},plugins:{legend:{display:false},tooltip:{callbacks:{title:items=>date(d.drawdown[items[0].dataIndex][0])}}}}});
    selectView('Validation');
    if(['test','results'].includes(activeView))navigate('results',{scroll:true});
    else lab.refreshView();
  }
  addEventListener('lab:result',e=>show(e.detail));
  addEventListener('lab:dataset',()=>{diagnostics.classList.add('hide');current=null;updateContext();navigate('test',{scroll:true});});
  function drawDatasets(){q('#lab-basket-list').innerHTML=datasets.length?datasets.map(d=>`<label class="lab-dataset"><input type="checkbox" value="${esc(d.id)}" ${!d.broker?'disabled':''}><span><b>${esc(d.symbol)} · ${esc(d.timeframe)}</b><small>${esc(d.source)} · ${date(d.first)} → ${date(d.last)} · ${num(d.count)} bars${!d.broker?' · requires a saved contract snapshot':''}</small></span></label>`).join(''):'<p class="help">No saved datasets. Download each instrument you want to compare.</p>';}
  addEventListener('lab:datasets',e=>{datasets=e.detail;drawDatasets();});
  addEventListener('lab:busy',e=>{q('#lab-basket-run').disabled=e.detail;contract.querySelectorAll('input').forEach(el=>el.disabled=e.detail);q('#lab-basket-list').querySelectorAll('input').forEach(el=>el.disabled=e.detail||!datasets.find(d=>d.id===el.value)?.broker);});
  q('#lab-basket-stop').onclick=()=>{stopped=true;q('#lab-basket-status').textContent='Stopping after the current test finishes; completed rows are retained.';q('#lab-basket-stop').disabled=true;};
  q('#lab-basket-run').onclick=async()=>{
    if(lab.busy||comparisonBusy)return;
    const ids=[...q('#lab-basket-list').querySelectorAll('input:checked')].map(x=>x.value);
    if(!ids.length||ids.length>6){q('#lab-basket-status').textContent='Choose between one and six datasets with saved contract snapshots.';return;}
    let settings;try{settings=lab.options(false);}catch(e){q('#lab-basket-status').textContent=e.message;return;}
    lab.stopRepeat();q('#lab-repeat').checked=false;comparisonBusy=true;stopped=false;lab.setBusy(true);q('#lab-basket-stop').disabled=false;
    const rows=[];let completed=0,failed=0;
    try{for(const [i,id] of ids.entries()){
      if(stopped)break;
      const d=datasets.find(x=>x.id===id);q('#lab-basket-status').textContent=`Testing ${i+1} / ${ids.length}: ${d.symbol} ${d.timeframe}…`;
      try{const p={...settings,dataset:id,automatic:false,broker:d.broker,timeframe:d.timeframe};const r=await lab.api('/api/research/run',p);remember(r);completed++;
        rows.push(row([`${esc(d.symbol)} ${esc(d.timeframe)}<small>${date(d.first)} → ${date(d.last)} · ${esc(d.source)} · ${esc(r.execution_timeframe)} OHLC fills</small>`,esc(r.broker.currency)+' / '+num(r.account.balance),num(r.validation_summary.trades),pct(r.validation_summary.mean_return_pct),pct(r.validation_summary.worst_drawdown_pct),`${num(r.validation_summary.positive_windows)} / ${num(r.validation_summary.windows)}`]));
      }catch(e){failed++;rows.push(row([esc(d.symbol),`<span class="r">${esc(e.message)}</span>`,'—','—','—','—']));}
      q('#lab-basket-results').innerHTML=table(['Dataset','Currency / balance','OOS trades','Mean OOS','Worst DD','Positive windows'],rows);
    }}finally{q('#lab-basket-status').textContent=`${stopped?'Stopped. ':''}${completed} completed · ${failed} failed · ${ids.length-completed-failed} not run. Independent instrument studies; no combined portfolio return.`;comparisonBusy=false;lab.setBusy(false);q('#lab-basket-stop').disabled=true;}
  };
  updateContext();navigate('test');
})();
