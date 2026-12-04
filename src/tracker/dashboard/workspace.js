/* global AutoGuardUI, Chart, st -- provided by the dashboard/console host before this script loads. */
/* Indicator Lab and publisher RSS. No trading actions are available here. */
(() => {
  const q = s => document.querySelector(s);
  const safe = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = t => new Date(t*1000).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'})+' UTC';
  const names = {ema:'EMA crossover',sma:'SMA crossover',rsi:'RSI reversal',macd:'MACD momentum',bollinger:'Bollinger reversal',donchian:'Donchian breakout',momentum:'Rate-of-change momentum',stochastic:'Stochastic reversal',zscore:'Z-score mean reversion',vwap:'Session VWAP reversion'};
  let dataset = null, result = null, busy = false, timer = null, newsTimer = null, newsBusy = false, articles = [];
  const charts = {};
  async function api(path, body) {
    const r = await fetch(path, body === undefined ? {cache:'no-store'} : {method:'POST',headers:{'Content-Type':'application/json','X-AutoGuard':'1'},body:JSON.stringify(body)});
    let data; try { data = await r.json(); } catch { throw Error('The tracker returned an invalid response. Restart it and try again.'); }
    if(!r.ok) throw Error(data.error || 'Request failed ('+r.status+')');
    return data;
  }
  q('nav').insertAdjacentHTML('beforeend', `<button id="tab4"><svg viewBox="0 0 24 24"><path d="M4 19V5M4 19h17M7 15l4-7 4 4 6-8"/><circle cx="11" cy="8" r="1"/></svg>Indicator Lab</button><button id="tab5"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h10M7 12h4M7 16h10M15 12h2"/></svg>Market news</button>`);
  q('.brand span').textContent = 'Trading workspace';
  q('.bar').insertAdjacentHTML('afterbegin','<div><h1 id="workspace-title">Overview</h1><p id="workspace-subtitle" class="subtitle">Closed-trade results, drawdown, and positions for the selected account.</p></div>');
  q('#ttl').classList.add('hide');
  q('main').insertAdjacentHTML('beforeend', `
  <div id="p4" class="hide">
    <section class="panel workspace-hero"><div><h2>Strategy Research Lab</h2><p>Build a hypothesis. Test across markets. Inspect what survives out of sample. Ten strategy families, explicit execution costs, and repeatable chronological validation. Research never approves or blocks a manual trade.</p></div><div class="hero-icon" aria-hidden="true">⌁</div></section>
    <div class="lab-layout"><div class="lab-controls">
      <section class="panel"><h2>Market data</h2><div class="lab-form">
        <label class="wide">Asset class<select id="lab-asset"><option value="">All broker markets</option></select></label><label class="wide">Search instruments<input id="lab-symbol-search" class="in" placeholder="Symbol, description or broker group…"></label>
        <label class="wide">Instrument to download<select id="lab-symbol"><option value="EURUSD">EURUSD</option></select></label>
        <p id="lab-universe-status" class="help wide" role="status">Broker catalogue includes symbols outside Market Watch. CSV supports any instrument with verified contract inputs.</p><label class="wide">CSV instrument label<input id="lab-csv-symbol" class="in" value="EURUSD" maxlength="80"></label>
        <label>Timeframe<select id="lab-timeframe">${['M1','M5','M15','M30','H1','H4','D1','W1'].map(x=>`<option ${x==='M1'?'selected':''}>${x}</option>`).join('')}</select></label>
        <label>Download period<select id="lab-period-mode"><option value="years">Recent years</option><option value="dates">Custom dates (UTC)</option></select></label>
        <label id="lab-years-field">Years of history<input class="in" id="lab-count" type="number" min="1" max="20" step="1" value="1"></label>
        <label class="hide" id="lab-start-field">Start date (UTC)<input class="in" type="date" id="lab-start-date"></label>
        <label class="hide" id="lab-end-field">End date (UTC)<input class="in" type="date" id="lab-end-date"></label>
      </div><div class="lab-actions"><button class="btn pri" id="lab-load">Download from MT5</button><button class="btn" id="lab-history-refresh">Refresh saved MT5 history</button><button class="btn" id="lab-symbol-refresh">Refresh broker symbols</button><button class="btn" id="lab-sample">Try synthetic sample data</button></div>
      <p class="help">Choose the instrument, timeframe, and either 1–20 recent years or your own date range. Minimum: 365 days; incomplete coverage is rejected. Limit: 600,000 candles. Indicator signals use your selected timeframe. Saved tests work without an account and never download history. Matching saved M1 coverage is preferred; otherwise execution and replay use the saved timeframe, with coarser OHLC fills labeled in results. Repeat downloads check for new closed candles and fetch only missing date ranges. Refresh also rechecks the last saved candle. Demo history comes from the broker’s demo server; live spreads and fills can differ. Times are UTC.</p>
      <div class="lab-form" style="margin-top:16px"><label class="wide">Or import OHLC data<input type="file" id="lab-file" accept=".csv,.tsv,.txt"></label><label class="wide">Saved datasets<select id="lab-saved"><option value="">Choose saved data…</option></select></label></div>
      <div id="lab-data-status" class="notice" role="status">No dataset loaded. Download broker candles or import a CSV to begin.</div><div class="btns"><button class="chip" id="lab-export" disabled>Export candles ↓</button></div>
      </section>
      <section class="panel"><h2>Strategy setup</h2><div class="lab-form">
        <label class="wide">Strategy<select id="lab-indicator">${Object.entries(names).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></label>
        <div id="lab-parameters" class="lab-form wide"></div>
        <div class="wide"><h2>Indicator 2 &amp; Indicator 3</h2><p class="help">Add confirmation indicators with their own parameters. The selected strategy above is the primary indicator.</p><div id="lab-combinations"></div></div>
        <label class="wide">Combination rule<select id="lab-combine"><option value="all">All agree on direction</option><option value="majority">Strict majority agrees</option></select></label>
        <label>Balance risk regime<select class="in" id="lab-stop"><option value="1">NORMAL (1%)</option><option value="0.8">REDUCED (0.8%)</option></select></label>
        <label>Initial target (R)<input class="in" id="lab-take" type="number" min="0" max="100" step="0.1" value="2"></label>
        <label><span id="lab-balance-label">Independent batch starting balance</span><input class="in" id="lab-capital" type="number" min="0.01" max="1000000000000" step="0.01" value="5000"></label>
        <label>Round-trip commission / lot (account currency)<input class="in" id="lab-cost" type="number" min="0" max="1000000" step="0.1" value="" placeholder="Required · enter 0 if none"></label>
        <label>Exit study<select id="lab-exit"><option value="fixed">Fixed research SL / TP</option><option value="breakeven">Historical 50% / 2% profit lock</option><option value="partial_trail">Partial at 1R + ATR trail</option></select></label>
        <label>Slippage / side (points)<input class="in" id="lab-slippage" type="number" min="0" max="1000000" value="1" step="0.1"></label>
        <label>Validation windows<input class="in" id="lab-windows" type="number" min="2" max="10" value="3"></label>
        <label>Random trials / window<input class="in" id="lab-trials" type="number" min="2" max="100" value="20"></label>
        <label>Reproducible seed<input class="in" id="lab-seed" type="number" min="0" max="4294967295" value="42"></label>
        <label>Session (UTC)<select id="lab-session"><option value="0,24">All hours</option><option value="0,8">00:00–08:00</option><option value="8,16">08:00–16:00</option><option value="16,24">16:00–24:00</option></select></label>
        <label class="ck wide"><input id="lab-stress" type="checkbox" checked> Rerun validation with stressed costs</label>
        <label class="ck wide"><input id="lab-trend" type="checkbox"> Require closed trend-timeframe EMA agreement</label>
        <details class="wide lab-advanced"><summary>Advanced broker &amp; historical research inputs</summary><p class="help">CSV requires a verified broker contract object. Optional calendar filters require your own covered UTC archive. These research settings never affect live manual entries. Guided controls below override the same JSON keys.</p><label>Additional configuration (JSON)<textarea class="in" id="lab-execution" rows="7" spellcheck="false">{"execution":{"require_news":false},"spread_units":"points"}</textarea></label><a href="research-guide.html" target="_blank" rel="noopener">Research model documentation ↗</a></details><label class="wide">Trade direction<select id="lab-direction"><option value="both">Long & short</option><option value="long">Long only</option><option value="short">Short only</option></select></label>
      </div><div class="notice" id="lab-balance-status" role="status"></div><p class="help" id="lab-rule"></p><p class="help">Research model: ATR/structure stops, opposition-capped targets and historical discipline filters. This is a strategy study, not a replay of current live manual-stop or 25%/50% protection rules. Existing stops win ambiguous candles. No orders are sent.</p><div class="lab-actions"><button class="btn pri" id="lab-run" disabled>Run indicator test</button><button class="btn" id="lab-auto" disabled>Automatically compare up to 44 setups</button><button class="btn" id="lab-watch" disabled>Open replay chart popup</button></div>
      <label class="ck help"><input type="checkbox" id="lab-repeat">Refresh MT5 & compare every 60 seconds</label><div id="lab-test-status" class="notice" role="status">Proposals use the previous close; fills use next Bid/Ask open. Explicit broker rules, spread and commission are required. Research rules differ from live AutoGuard. All assumptions and blocked attempts appear in the report.</div>
      </section>
    </div><div class="lab-output">
      <section class="panel section-gap" id="lab-review-panel"><div class="hd"><h2>Past review<small>saved historical candles</small></h2><button class="btn" id="lab-review-open" disabled>Review downloaded history</button></div><p class="help">Downloaded MT5 history opens here directly. Indicator tests stay separate as historical simulations. Live account positions and updates are shown in Overview.</p><div id="lab-review-host"><div class="notice">Download MT5 history, import candles, or choose a saved dataset to review the past.</div></div></section>
      <div id="lab-empty" class="panel lab-empty"><div class="empty-mark">⌁</div><h2>Load history. Review the past.</h2><p>Your history opens directly in Past review. Optionally run indicator tests for simulated return, drawdown, win rate, trade details, and overlays. Automatic comparison selects by training return minus drawdown; validation stays separate.</p></div>
      <div id="lab-results" class="hide"><div class="hd"><div><h2 id="lab-result-title"></h2></div><button class="chip" id="lab-report">Export report ↓</button></div><div id="lab-metrics" class="metrics"></div>
      <section class="panel section-gap"><div class="hd"><h2>Strategy equity<small>full history vs. buy & hold</small></h2><span class="run-status" id="lab-completed"></span></div><div class="chart research-chart"><canvas id="lab-equity"></canvas></div><p class="result-caption" id="lab-validation"></p></section>
      <section class="panel section-gap"><h2>Price & indicator overlays</h2><div class="chart research-chart"><canvas id="lab-price"></canvas></div></section>
      <section class="panel section-gap"><h2>Setup comparison<small>ranked on initial training window only</small></h2><div class="sc tall"><table><thead><tr><th>Setup</th><th class="n">Train return</th><th class="n">Train DD</th><th class="n">Validation return</th><th class="n">Validation DD</th><th class="n">Trades</th></tr></thead><tbody id="lab-rankings"></tbody></table></div><p class="help">Each chronological evaluation window starts flat and selects configuration using earlier training data only. Compare every out-of-sample window and the random distributions. Repeated tuning against these windows can overfit. Full-history results are exploratory.</p></section>
      <section class="panel"><h2>Simulated trades<small>latest 200 · full history</small></h2><div class="sc tall"><table><thead><tr><th>Entry (UTC)</th><th>Side</th><th class="n">Entry</th><th class="n">Exit</th><th class="n">Net</th></tr></thead><tbody id="lab-trades"></tbody></table></div></section>
      </div>
    </div></div>
  </div>
  <div id="p5" class="hide">
    <div class="news-tools"><input class="in" id="news-search" placeholder="Filter headlines…" aria-label="Filter news headlines"><button class="btn" id="news-refresh">Refresh news</button><span class="run-status" id="news-updated" role="status">Waiting for first update</span></div><div id="news-status" class="notice hide" role="status" style="margin-bottom:18px"></div><div id="news-list" class="news-grid"><div class="panel news-empty"><p class="empty">Loading publisher feeds…</p></div></div>
  </div>`);
  const originalTab = window.tab;
  window.tab = n => {
    originalTab(n <= 3 ? n : 1);document.body.classList.toggle('research-mode',n===4);
    [1,2,3,4,5].forEach(i=>{q('#p'+i).classList.toggle('hide',n!==i);q('#tab'+i).classList.toggle('on',n===i);q('#tab'+i).setAttribute('aria-current',n===i?'page':'false');});
    const titles = ['','Overview','Account comparison','AutoGuard','Indicator Lab','Market news'];
    const subtitles = ['','Closed-trade results, drawdown, and positions for the selected account.','Compare your accounts over the same period.','Your terminal, protection coverage, and connection settings.','Test indicator rules on historical data and inspect the results.','The latest headlines, with clear sources and publication times.'];
    q('#workspace-title').textContent=titles[n];q('#workspace-subtitle').textContent=subtitles[n];q('.tools').classList.toggle('hide',n>=3);
    window.scrollTo({top:0,behavior:'instant'});
    if(n===4) {saved();refreshSymbols();} else window.AutoGuardChart.pause();
    if(newsTimer) clearInterval(newsTimer);
    if(n===5){window.AutoGuardNews?.resume();news();newsTimer=setInterval(news,30000);}
    else window.AutoGuardNews?.pause();
  };
  q('#tab4').onclick=()=>window.tab(4);q('#tab5').onclick=()=>window.tab(5);
  function notice(id,text,error=false) {q(id).textContent=text;q(id).classList.toggle('error',error);}
  function controls() {
    ['#lab-load','#lab-history-refresh','#lab-symbol-refresh','#lab-sample','#lab-file','#lab-saved','#lab-indicator','#lab-symbol','#lab-timeframe','#lab-count','#lab-period-mode','#lab-start-date','#lab-end-date','#lab-capital','#lab-cost','#lab-direction','#lab-stop','#lab-take','#lab-combine','#lab-asset','#lab-symbol-search','#lab-execution','#lab-exit','#lab-slippage','#lab-windows','#lab-trials','#lab-seed','#lab-session','#lab-stress','#lab-trend'].forEach(id=>q(id).disabled=busy);
    q('#lab-combinations').querySelectorAll('input,select').forEach(el=>el.disabled=busy);
    q('#lab-parameters').querySelectorAll('input,select').forEach(el=>el.disabled=busy);
    ['#lab-run','#lab-auto','#lab-export','#lab-review-open'].forEach(id=>q(id).disabled=busy||!dataset);
    const higherFrame=dataset&&dataset.timeframe!=='M1',canTest=!!dataset;
    q('#lab-run').disabled=q('#lab-auto').disabled=busy||!canTest;
    q('#lab-repeat').disabled=busy||!dataset||dataset.source!=='mt5'||!st.connected;
    q('#lab-run').textContent=busy?'Working…':higherFrame&&canTest?`Run ${dataset.timeframe} indicator test`:'Run indicator test';
    q('#lab-auto').textContent=higherFrame&&canTest?`Compare up to 44 ${dataset.timeframe} setups`:'Automatically compare up to 44 setups';
    q('#lab-watch').disabled=busy||!result;window.dispatchEvent(new CustomEvent('lab:busy',{detail:busy}));
  }
  async function selected(meta) {
    dataset=meta; result=null;window.dispatchEvent(new CustomEvent('lab:dataset',{detail:meta})); q('#lab-results').classList.add('hide');q('#lab-empty').classList.remove('hide');
    if(meta.source==='mt5'){ensureSymbol(meta.symbol);if(meta.start_date){q('#lab-period-mode').value='dates';q('#lab-start-date').value=meta.start_date;q('#lab-end-date').value=meta.end_date;}else{q('#lab-period-mode').value='years';q('#lab-count').value=meta.years||1;}q('#lab-period-mode').onchange();}q('#lab-csv-symbol').value=meta.symbol;q('#lab-timeframe').value=meta.timeframe;
    notice('#lab-data-status',`${meta.symbol} · ${meta.timeframe} · ${meta.count.toLocaleString()} candles\n${stamp(meta.first)} → ${stamp(meta.last)}\n${meta.server}${meta.source==='mt5'?' · '+(meta.account_type||'Unknown')+' account · Broker history':''}${meta.reused?' · Reused saved history':''}${meta.source==='mt5'?' · '+meta.coverage_days+' days · Requested '+(meta.start_date?meta.start_date+' → '+meta.end_date:(meta.years||1)+' year(s)'):''}${meta.warning?' · '+meta.warning:''}`);
    q('#lab-repeat').disabled=meta.source!=='mt5';if(meta.source!=='mt5'){q('#lab-repeat').checked=false;stopRepeat();} controls();
    balancePreview();
    notice('#lab-test-status',`Ready to test saved ${meta.timeframe} candles without an account. Matching saved M1 coverage is used when available; otherwise fills use ${meta.timeframe} OHLC estimates. Set commission before running.`);
    await reviewHistory();
  }
  async function saved() {
    try{const list=await api('/api/research/datasets');AutoGuardUI.html(q('#lab-saved'), '<option value="">Choose saved data…</option>'+list.map(d=>`<option value="${d.id}">${safe(d.symbol)} · ${safe(d.timeframe)} · ${d.count} · ${new Date(d.saved_at*1000).toLocaleDateString()}</option>`).join(''));q('#lab-saved').value=dataset?.id||'';q('#lab-saved')._datasets=list;window.dispatchEvent(new CustomEvent('lab:datasets',{detail:list}));}catch(e){notice('#lab-data-status',e.message,true);}
  }
  async function loadMT5(refresh=false){
    const p={source:'mt5',symbol:q('#lab-symbol').value,timeframe:q('#lab-timeframe').value,refresh};
    if(q('#lab-period-mode').value==='dates'){p.start_date=q('#lab-start-date').value;p.end_date=q('#lab-end-date').value;if(!p.start_date||!p.end_date)throw Error('Choose both download dates.');}else p.years=q('#lab-count').value;
    return api('/api/research/load',p);
  }
  const todayUTC=new Date().toISOString().slice(0,10),yearAgoUTC=new Date(Date.now()-365*86400000).toISOString().slice(0,10);
  q('#lab-start-date').value=yearAgoUTC;q('#lab-end-date').value=todayUTC;
  q('#lab-start-date').max=todayUTC;q('#lab-end-date').max=todayUTC;
  q('#lab-period-mode').onchange=()=>{const dates=q('#lab-period-mode').value==='dates';q('#lab-years-field').classList.toggle('hide',dates);q('#lab-start-field').classList.toggle('hide',!dates);q('#lab-end-field').classList.toggle('hide',!dates);};
  function balancePreview(){const balance=Number(q('#lab-capital').value),currency=dataset?.broker?.currency||'USD';q('#lab-capital').readOnly=false;q('#lab-balance-label').textContent='Independent batch starting balance';const amount=p=>Number.isFinite(balance*Number(p)/100)?(balance*Number(p)/100).toFixed(2):'—';notice('#lab-balance-status',`Batch starting balance: ${Number.isFinite(balance)?balance.toFixed(2):'—'} ${currency} · Standard risk budget: ${amount(q('#lab-stop').value)} · Initial target: ${q('#lab-take').value}R
Candle replay uses the persistent USD simulated wallet above. Batch comparisons use this independent amount. Broker balances never fund either simulation.`);}
  ['#lab-stop','#lab-take','#lab-capital'].forEach(id=>q(id).addEventListener('input',balancePreview));balancePreview();
  async function downloadHistory(refresh=false){if(busy)return;stopRepeat();q('#lab-repeat').checked=false;busy=true;controls();notice('#lab-data-status',refresh?'Refreshing saved MT5 candles…':'Checking saved history and fetching only missing dates…');try{await selected(await loadMT5(refresh));await saved();}catch(e){notice('#lab-data-status',e.message,true);}finally{busy=false;controls();}};
  q('#lab-load').onclick=()=>downloadHistory();
  q('#lab-history-refresh').onclick=()=>downloadHistory(true);
  q('#lab-sample').onclick=async()=>{if(busy)return;stopRepeat();q('#lab-repeat').checked=false;busy=true;controls();try{await selected(await api('/api/research/load',{source:'sample'}));q('#lab-cost').value='0';notice('#lab-test-status','Artificial demo contract loaded. Commission explicitly set to zero for this demonstration.');await saved();}catch(e){notice('#lab-data-status',e.message,true);}finally{busy=false;controls();}};
  let brokerSymbols=[], symbolBusy=false;
  function ensureSymbol(symbol){if(![...q('#lab-symbol').options].some(x=>x.value===symbol))q('#lab-symbol').add(new Option(symbol,symbol));q('#lab-symbol').value=symbol;}
  function filterSymbols(){
    const current=q('#lab-symbol').value,search=q('#lab-symbol-search').value.toLowerCase(),asset=q('#lab-asset').value;
    const list=brokerSymbols.filter(s=>(!asset||s.category===asset)&&[s.symbol,s.description,s.path].join(' ').toLowerCase().includes(search));
    const groups=[...new Set(list.map(s=>s.category))].sort();
    AutoGuardUI.html(q('#lab-symbol'),groups.map(g=>`<optgroup label="${safe(g)}">${list.filter(s=>s.category===g).map(s=>`<option value="${safe(s.symbol)}">${safe(s.symbol)}${s.description?' — '+safe(s.description):''}</option>`).join('')}</optgroup>`).join('')||'<option value="">No matching broker instruments</option>');
    if([...q('#lab-symbol').options].some(o=>o.value===current))q('#lab-symbol').value=current;
    notice('#lab-universe-status',`${list.length} of ${brokerSymbols.length} broker instruments · includes symbols outside Market Watch. Availability depends on this broker.`);
  }
  async function refreshSymbols(){if(symbolBusy||busy)return;symbolBusy=true;q('#lab-symbol-refresh').disabled=true;try{
    const d=await api('/api/research/symbols');brokerSymbols=(d.instruments||d.symbols.map(symbol=>({symbol,category:'Other'}))).map(s=>({...s,category:/crypto|bitcoin|ethereum|\bBTC|\bETH/i.test([s.symbol,s.description,s.path].join(' '))?'Crypto':s.category||'Other'})).sort((a,b)=>a.symbol.localeCompare(b.symbol));
    const asset=q('#lab-asset').value;AutoGuardUI.html(q('#lab-asset'),'<option value="">All broker markets</option>'+[...new Set(brokerSymbols.map(s=>s.category))].sort().map(g=>`<option>${safe(g)}</option>`).join(''));q('#lab-asset').value=asset;filterSymbols();
  }catch(e){notice('#lab-universe-status',e.message+' Saved datasets and CSV imports remain available.',true);}finally{symbolBusy=false;controls();}}
  q('#lab-symbol-refresh').onclick=refreshSymbols;q('#lab-symbol-search').oninput=filterSymbols;q('#lab-asset').onchange=filterSymbols;
  q('#lab-file').onchange=async e=>{const f=e.target.files[0];if(!f||busy)return;stopRepeat();q('#lab-repeat').checked=false;busy=true;controls();try{if(f.size>80000000)throw Error('CSV must be smaller than 80 MB.');const meta=await api('/api/research/load',{source:'csv',broker:window.AutoGuardLabContract?.(),csv:await f.text(),symbol:q('#lab-csv-symbol').value,timeframe:q('#lab-timeframe').value});await selected(meta);await saved();}catch(err){notice('#lab-data-status',err.message,true);}finally{busy=false;controls();e.target.value='';}};
  q('#lab-saved').onchange=async e=>{const meta=e.target._datasets?.find(d=>d.id===e.target.value);if(meta){stopRepeat();q('#lab-repeat').checked=false;await selected(meta);}};
  function parameters(){
    const k=q('#lab-indicator').value;
    const field=(id,label,v,min,max,step=1)=>`<label>${label}<input class="in" id="lab-${id}" type="number" value="${v}" min="${min}" max="${max}" step="${step}"></label>`;
    AutoGuardUI.html(q('#lab-parameters'),Object.entries(defaults[k]).filter(([key])=>key!=='volume_source').map(([key,v])=>field(key,{fast:'Fast period',slow:'Slow period',period:'Lookback period',signal:'Signal period',lower:'Oversold',upper:'Overbought',deviation:'Standard deviations',threshold:'ROC threshold (%)'}[key],v,key==='threshold'?0:key==='deviation'?.5:1,key==='deviation'?4:key==='threshold'?100:250,['deviation','threshold'].includes(key)?.1:1)).join(''));
    q('#lab-rule').textContent=rules[k];
  }
  const defaults={ema:{fast:12,slow:26},sma:{fast:12,slow:26},rsi:{period:14,lower:30,upper:70},macd:{fast:12,slow:26,signal:9},bollinger:{period:20,deviation:2},donchian:{period:20},momentum:{period:20,threshold:.1},stochastic:{period:14,lower:20,upper:80},zscore:{period:20,deviation:2},vwap:{deviation:2}};
  const rules={ema:'Trend: long above the slow EMA; short below. Filled on the next available open.',sma:'Trend: fast/slow SMA direction on completed candles.',rsi:'Reversion: oversold/overbought entry; neutral at 50.',macd:'Momentum: MACD relative to its signal line.',bollinger:'Reversion outside the bands; neutral at the middle band.',donchian:'Breakout beyond the previous N candles, excluding the signal candle; direction persists until an opposite breakout.',momentum:'Long/short when N-bar rate of change exceeds the positive/negative threshold.',stochastic:'Raw %K reversion; oversold/overbought entries, neutral at 50.',zscore:'Reversion outside the rolling standard-deviation threshold; neutral at the mean.',vwap:'Reversion outside UTC-session VWAP bands. Uses broker tick volume by default, a price-activity proxy rather than centralized traded volume.'};
  q('#lab-indicator').onchange=parameters;parameters();
  function comboParameters(card){const k=card.querySelector('select').value;AutoGuardUI.html(card.querySelector('.combo-parameters'), k?Object.entries(defaults[k]).map(([key,v])=>`<label>${key}<input class="in" type="number" data-param="${key}" value="${v}" step="${['deviation','threshold'].includes(key)?'.1':'1'}"></label>`).join(''):'');}
  AutoGuardUI.html(q('#lab-combinations'), [2,3].map(n=>`<div class="combo-card"><label>Indicator ${n}<select aria-label="Indicator ${n}"><option value="">Off · choose an indicator</option>${Object.entries(names).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></label><div class="lab-form combo-parameters"></div></div>`).join(''));
  q('#lab-combinations').querySelectorAll('select').forEach(el=>el.onchange=()=>comboParameters(el.closest('.combo-card')));
  function options(automatic){const p={dataset:dataset?.id, symbol:q('#lab-symbol').value, timeframe:q('#lab-timeframe').value, indicator:q('#lab-indicator').value,capital:q('#lab-capital').value,cost_bps:q('#lab-cost').value,direction:q('#lab-direction').value,stop_pct:q('#lab-stop').value,take_pct:q('#lab-take').value,combine:q('#lab-combine').value,automatic};['fast','slow','period','signal','lower','upper','deviation','threshold'].forEach(k=>{if(q('#lab-'+k))p[k]=q('#lab-'+k).value;});const parts=[{...p}];q('#lab-combinations').querySelectorAll('.combo-card').forEach(card=>{const k=card.querySelector('select').value;if(k){const c={indicator:k};card.querySelectorAll('[data-param]').forEach(el=>c[el.dataset.param]=el.value);parts.push(c);}});if(parts.length>1)p.indicators=parts;const extra=JSON.parse(q('#lab-execution').value);if(!extra||Array.isArray(extra)||typeof extra!=='object')throw Error('Advanced inputs must be a JSON object.');if(!q('#lab-cost').value.trim())throw Error('Enter round-trip commission per lot explicitly, including zero.');Object.assign(p,extra);p.dataset=dataset?.id;p.walk_windows=Number(q('#lab-windows').value);p.random_trials=Number(q('#lab-trials').value);p.seed=Number(q('#lab-seed').value);p.cost_stress=q('#lab-stress').checked;p.execution_model='autoguard';p.balance_source='simulation';p.execution={...extra.execution,exit_mode:q('#lab-exit').value,slippage_points:Number(q('#lab-slippage').value),require_trend:q('#lab-trend').checked,session_start:Number(q('#lab-session').value.split(',')[0]),session_end:Number(q('#lab-session').value.split(',')[1]),risk_regime:Number(q('#lab-stop').value)===0.8?'REDUCED':'NORMAL',reward_r:Number(q('#lab-take').value),commission:Number(q('#lab-cost').value)};if(dataset?.source==='csv'&&!p.broker&&!dataset.broker)p.broker=window.AutoGuardLabContract?.();p.timeframe=dataset?.timeframe||q('#lab-timeframe').value;return p;}
  async function reviewHistory(){
    const id=dataset?.id;if(!id)return;
    window.AutoGuardChart.pause();
    try{const history=await api('/api/research/review?id='+encodeURIComponent(id));if(dataset?.id===id)window.AutoGuardChart.open(history,null,api,q('#lab-review-host'));}
    catch(e){notice('#lab-data-status','Could not open past review: '+e.message,true);}
  }
  q('#lab-review-open').onclick=reviewHistory;
  q('#lab-watch').onclick=()=>{if(result)window.AutoGuardChart.open(result,{...result.settings,...result.selected,automatic:false},api);};
  async function test(automatic,refresh=false){if(busy||!dataset)return;busy=true;controls();notice('#lab-test-status',refresh?'Refreshing closed MT5 candles before comparison…':dataset.timeframe!=='M1'?`Testing saved ${dataset.timeframe} candles…`:automatic?'Comparing 44 indicator setups…':'Running historical indicator test…');try{if(refresh){await selected(await loadMT5(true));await saved();}const p=options(automatic);const response=await api('/api/research/run',p);if(response.dataset.id!==dataset.id){await selected(response.dataset);await saved();}result=response;result.settings={...result.experiment?.options,...p,dataset:result.dataset.id,timeframe:result.dataset.timeframe,capital:result.account.balance};render();notice('#lab-test-status',`${result.tested} setup${result.tested===1?'':'s'} tested · ${stamp(result.completed_at)}${timer?' · Next automatic refresh in 60 seconds':''}`);}catch(e){notice('#lab-test-status',e.message,true);if(refresh){stopRepeat();q('#lab-repeat').checked=false;}}finally{busy=false;controls();}}
  q('#lab-run').onclick=()=>test(false);q('#lab-auto').onclick=()=>test(true);
  function stopRepeat(){if(timer)clearInterval(timer);timer=null;}
  q('#lab-repeat').onchange=()=>{stopRepeat();if(q('#lab-repeat').checked){if(!dataset||dataset.source!=='mt5'){q('#lab-repeat').checked=false;return notice('#lab-test-status','Load MT5 data before enabling automatic refresh.',true);}timer=setInterval(()=>test(true,true),60000);test(true,true);}};
  const pct=v=>(v>=0?'+':'')+v.toFixed(2)+'%';
  const money=v=>v.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
  const color=v=>v>=0?'g':'r';
  function label(p){if(p.indicators)return p.indicators.map(label).join(' + ')+' ('+(p.combine==='majority'?'majority':'all agree')+')';const d={...defaults[p.indicator],...p};return (names[p.indicator]||p.indicator)+' · '+Object.keys(defaults[p.indicator]||{}).map(k=>d[k]).join(' / ');}
  function plot(id,labels,datasets){const config={type:'line',data:{labels,datasets},options:{maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},elements:{point:{radius:0},line:{borderWidth:2,tension:0}},plugins:{legend:{display:true,labels:{color:'#a5b2c8',boxWidth:10,usePointStyle:true}},tooltip:{callbacks:{title:items=>stamp(labels[items[0].dataIndex])}}},scales:{x:{ticks:{maxTicksLimit:5,color:'#7d8da8',callback:(v)=>new Date(labels[v]*1000).toLocaleDateString()},grid:{display:false}},y:{ticks:{color:'#a5b2c8'},grid:{color:'#263449'}},unbounded:{position:'right',display:datasets.some(x=>x.yAxisID==='unbounded'),grid:{drawOnChartArea:false},ticks:{color:'#e6ba7b'}},oscillator:{position:'right',display:datasets.some(x=>x.yAxisID==='oscillator'),min:0,max:100,grid:{drawOnChartArea:false},ticks:{color:'#b7a5fa'}}}}};if(charts[id]){charts[id].data=config.data;charts[id].options=config.options;charts[id].update('none');}else charts[id]=new Chart(q('#'+id),config);}
  function render(){
    window.dispatchEvent(new CustomEvent('lab:result',{detail:result}));
    q('#lab-empty').classList.add('hide');q('#lab-results').classList.remove('hide');
    const r=result,full=r.full,val=r.validation;
    q('#lab-result-title').textContent=label(r.selected)+' · '+r.dataset.symbol+' '+r.dataset.timeframe;
    q('#lab-completed').textContent=r.tested+' setup'+(r.tested===1?'':'s')+' tested';
    const metric=(name,value,foot,cls='')=>`<div class="metric"><span>${name}</span><b class="${cls}">${value}</b><small>${foot}</small></div>`;
    AutoGuardUI.html(q('#lab-metrics'), metric('Full-history return',pct(full.return_pct),money(full.net)+' net · simulated',color(full.return_pct))+metric('Maximum drawdown',full.max_dd_pct.toFixed(2)+'%','Full-history equity peak to trough','r')+metric('Mean OOS window',pct(r.validation_summary?.mean_return_pct??val.return_pct),(r.validation_summary?.trades??val.trades)+' trades · independent windows',color(r.validation_summary?.mean_return_pct??val.return_pct))+metric('Win rate',full.win_rate.toFixed(1)+'%',full.trades+' trades · PF '+(full.profit_factor??'—')));
    const curve=full.curve,step=Math.max(1,Math.floor(curve.length/600)),indexes=curve.map((_,i)=>i).filter(i=>i%step===0||i===curve.length-1),points=indexes.map(i=>curve[i]);
    plot('lab-equity',points.map(x=>x[0]),[{label:'Strategy',data:points.map(x=>x[1]),borderColor:'#8aaeff',backgroundColor:'#8aaeff15',fill:true},{label:'Buy & hold (no costs)',data:indexes.map(i=>full.benchmark_curve[i][1]),borderColor:'#5ed5b0',borderDash:[4,4]}]);
    plot('lab-price',r.price.map(x=>x[0]),[{label:'Close',data:r.price.map(x=>x[1]),borderColor:'#b9c8df'},...r.overlays.map((x,i)=>({label:x.label,data:x.values,yAxisID:x.axis||'y',borderColor:['#8aaeff','#e6ba7b','#5ed5b0'][i%3],borderWidth:1.3}))]);
    q('#lab-validation').textContent=`Validation begins ${stamp(r.split_time)} · Validation drawdown ${val.max_dd_pct.toFixed(2)}% · Buy & hold ${pct(full.benchmark_pct)} (no costs).${r.account?' · Starting balance '+money(r.account.balance)+' '+r.account.currency+' · Final stop + commission determine volume':''}${full.bankrupt?' Strategy depleted starting capital.':''}`;
    AutoGuardUI.html(q('#lab-rankings'), r.rankings.map(x=>`<tr><td>${safe(label(x.parameters))}</td><td class="n ${color(x.training.return_pct)}">${pct(x.training.return_pct)}</td><td class="n">${x.training.max_dd_pct.toFixed(2)}%</td><td class="n ${color(x.validation.return_pct)}">${pct(x.validation.return_pct)}</td><td class="n">${x.validation.max_dd_pct.toFixed(2)}%</td><td class="n">${x.training.trades} / ${x.validation.trades}</td></tr>`).join(''));
    let audit=q('#lab-audit');if(!audit){audit=document.createElement('section');audit.id='lab-audit';audit.className='panel section-gap';q('#lab-results').append(audit);}const output=document.createElement('section');
    const title=document.createElement('h2');title.textContent='Execution assumptions & limitations';output.append(title);
    for(const warning of r.warnings||[]){const text=document.createElement('p');text.textContent=warning;output.append(text);}
    AutoGuardUI.html(audit,output.innerHTML);
    AutoGuardUI.html(q('#lab-trades'), full.journal.slice(-200).reverse().map(t=>`<tr><td class="mu">${safe(stamp(t.entry_time))}</td><td><span class="tag ${t.side==='Long'?'buy':'sell'}">${t.side}</span></td><td class="n">${t.entry.toFixed(5)}</td><td class="n">${t.exit.toFixed(5)}</td><td class="n ${color(t.net)}">${money(t.net)}</td></tr>`).join('')||'<tr><td colspan="5" class="mu">No trades for these parameters.</td></tr>');
  }
  window.AutoGuardLab={api,options,label,downloadReport:r=>download(JSON.stringify(r,null,2),'AutoGuard_research_report.json','application/json'),get busy(){return busy;},setBusy(value){busy=value;controls();},stopRepeat,renderResult(r){result=r;render();},get dataset(){return dataset;}};
  function download(content,name,type){const url=URL.createObjectURL(new Blob([content],{type})),a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  q('#lab-export').onclick=()=>{if(!dataset)return;const a=document.createElement('a');a.href='/api/research/export?id='+dataset.id;a.download=dataset.symbol.replace(/[^a-z0-9_-]/ig,'_')+'_'+dataset.timeframe+'.csv';document.body.append(a);a.click();a.remove();};
  q('#lab-report').onclick=()=>{if(result)download(JSON.stringify(result,null,2),'AutoGuard_indicator_report.json','application/json');};
  function newsLink(url){try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)?safe(u.href):'#';}catch{return '#';}}
  function drawNews(){const filter=q('#news-search').value.toLowerCase(),category=q('#news-category')?.value||'',list=articles.filter(x=>(!category||x.category===category)&&(x.title+' '+(x.sources||[x.source]).join(' ')+' '+(x.summary||'')).toLowerCase().includes(filter)).slice(0,300);AutoGuardUI.html(q('#news-list'), list.map(x=>`<a class="panel news-card" href="${newsLink(x.url)}" target="_blank" rel="noopener noreferrer"><div class="news-meta"><span class="source-label">${safe((x.sources||[x.source]).join(" + "))}</span><span>${x.published?safe(stamp(x.published)):'Publication time unavailable'}</span></div><h3>${safe(x.title)}</h3><span class="volatility ${safe(String(x.volatility?.level||"Unknown").toLowerCase())}" title="${safe(x.volatility?.reason||"Insufficient context")}">Volatility: ${safe(x.volatility?.level||"Unknown")} · ${safe(x.volatility?.basis||"AutoGuard estimate")}</span><p class="help">${safe(x.ai_analysis?.summary||x.summary||'')}</p><span class="news-link">Read publisher article ↗${x.report_count>1?" · "+x.report_count+" matching reports":""}</span></a>`).join('')||'<div class="panel news-empty"><p class="empty">'+(articles.length?'No matching headlines.':'No headlines available. Check the feed status and try refreshing.')+'</p></div>');}
  async function news(){if(newsBusy)return;newsBusy=true;q('#news-refresh').disabled=true;q('#news-updated').textContent='Checking publisher feeds…';try{const d=await api('/api/news');articles=d.items;drawNews();window.AutoGuardNews?.update(d);q('#news-updated').textContent=(d.collecting?'Collecting · ':d.stale?'Cached · ':'Updated · ')+(d.updated?stamp(d.updated):'No successful update');q('#news-updated').classList.toggle('running',!d.stale);q('#news-status').classList.toggle('hide',!d.errors.length);q('#news-status').textContent=d.errors.length?'Some feeds are unavailable. '+(articles.length?'Showing available or cached headlines. ':'')+'Details in Source health.':'';}catch(e){q('#news-status').classList.remove('hide');notice('#news-status',e.message,true);q('#news-updated').textContent='Update failed';drawNews();}finally{newsBusy=false;q('#news-refresh').disabled=false;}}
  q('#news-refresh').onclick=news;q('#news-search').oninput=drawNews;
  addEventListener('pagehide',()=>{stopRepeat();if(newsTimer)clearInterval(newsTimer);});
  q('#p1').classList.add('no-history');
  q('#p1').insertAdjacentHTML('afterbegin','<section id="overview-empty" class="panel lab-empty"><h2>No account history yet</h2><p>Connect an MT5 account to see its performance and positions.</p><div class="btns"><button class="btn pri" id="overview-setup">Open AutoGuard settings</button><button class="btn" id="overview-lab">Open Indicator Lab</button><button class="btn" id="overview-news">Read market news</button></div></section>');
  q('#overview-setup').onclick=()=>q('#tab3').click();
  q('#overview-lab').onclick=()=>window.tab(4);q('#overview-news').onclick=()=>window.tab(5);
  const originalTick=window.tick;
  window.tick=async()=>{await originalTick();balancePreview();q('#p1').classList.toggle('no-history',!(st.accounts||[]).length);if(!(st.accounts||[]).length){q('#acc').selectedIndex=0;if(window.AutoGuardTrackerOnline&&!st.connected&&!st.running&&!st.error)AutoGuardUI.html(q('#st'), '<span class="dot"></span><span>MT5 not connected<br><span class="s">Saved data, CSV & demo testing available</span></span>');}};
  q('#lab-equity').setAttribute('aria-label','Strategy equity and buy and hold comparison');q('#lab-equity').setAttribute('role','img');
  q('#lab-price').setAttribute('aria-label','Closing price with selected indicator overlays');q('#lab-price').setAttribute('role','img');
  saved();
})();
