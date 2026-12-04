/* global AutoGuardUI -- provided by the dashboard/console host before this script loads. */
/* Broker instruments, source health and explainable news assessments. */
(() => {
  const q = s => document.querySelector(s);
  const esc = x => String(x ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const stamp = x => x ? new Date(x*1000).toLocaleString() : 'Unavailable';
  const link = url => {try {const u=new URL(url);return ['https:','http:'].includes(u.protocol)?esc(u.href):'#';}catch{return '#';}};
  let instruments=[], selected='', generation=0, lastBrokerRefresh=0, symbolBusy=false, analyzing=null, pollTimer=null, paused=false;
  function clearPoll(){if(pollTimer&&typeof clearTimeout==='function'){clearTimeout(pollTimer);pollTimer=null;}}
  function reviewRunning(r){
    if(!r||r.available)return false;
    if(/queued or running|hierarchy running|running ·|continuing on fallback|reviewed batch/i.test(r.status||''))return true;
    return Object.values(r.stages||{}).some(s=>s&&s.status==='running');
  }
  async function api(url) {const r=await fetch(url,{cache:'no-store'}),d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d;}
  q('#news-list').insertAdjacentHTML('beforebegin', `
    <div class="news-intelligence">
      <section class="panel research-notice"><h2>Optional news research</h2><p>AI, news and market positioning do not block your manual trades or change their levels, size or risk. NO TRADE means this research has no supported view. Live entry uses support/resistance assistance and a fresh risk acknowledgement for every trade, with the existing execution safeguards.</p></section>
      <section class="panel instrument-panel"><h2>Broker instruments</h2><p class="help" id="news-broker">Connect MT5 to list your broker's contracts.</p>
        <input class="in" id="instrument-search" placeholder="Search symbol or company…" aria-label="Search broker instruments">
        <select class="in" id="instrument-category" aria-label="Instrument category"><option value="">All instruments</option>${['Forex','Futures','Stocks','Indices','Commodities','Other'].map(x=>`<option>${x}</option>`).join('')}</select>
        <button class="btn" id="instrument-refresh">Refresh broker list</button><div id="instrument-list" class="instrument-list" role="group" aria-label="Broker instruments"></div><p class="help" id="instrument-count"></p>
      </section>
      <section class="panel assessment-panel"><div class="eyebrow">News, price & calendar verdict</div><h2 id="assessment-title">Select an instrument</h2><p class="help" id="assessment-description">Click any broker instrument to assess favorable and unfavorable news for the day and week.</p>
        <button class="btn" id="news-analyze">Analyze now · free AI review</button><p class="help">On demand · shares the headline API budget · no orders placed</p><section id="ai-capacity" class="panel" aria-live="polite"></section><div id="assessment-status" role="status"></div><div id="assessment-results"></div>
      </section>
    </div>
    <details class="panel calendar-panel"><summary>Economic calendar</summary><p class="help">Expected volatility · times shown in your local timezone · refreshed every 15 minutes. Forex Factory and TradingView public events. Forecasts are not release results. <a href="https://www.forexfactory.com/news" target="_blank" rel="noopener noreferrer">Forex Factory news ↗</a></p><div id="ff-calendar" role="status">Awaiting calendar collection.</div></details>
    <details class="panel source-health"><summary>Source health, coverage & archive</summary><p id="news-coverage" class="help"></p><div id="news-sources"></div></details>
    <details class="panel calibration"><summary>Accuracy check against real price moves</summary><p class="help">Compares past BUY/SELL/lean calls with what MT5 price actually did afterwards (in daily-range units). Needs MT5 connected and assessments that are at least a day old.</p><button class="btn" id="calibration-run">Check accuracy</button><div id="calibration-out" class="help" role="status"></div></details>
    <div class="news-tools"><select class="in" id="news-category" aria-label="News category"><option value="">All news categories</option><option>Forex</option><option>Futures</option><option>Stocks</option><option>Macro</option></select><span class="help">Publisher summaries · rolling 35-day archive</span></div>`);
  // Keep the headline feed immediately after the instrument outlook.
  const headlineTools=q('#news-category').closest('.news-tools');
  q('.news-intelligence').after(headlineTools, q('#news-list'));
  function drawInstruments(){
    const text=q('#instrument-search').value.toLowerCase(),category=q('#instrument-category').value;
    const rows=instruments.filter(x=>(!category||x.category===category)&&(x.symbol+' '+x.description+' '+x.path).toLowerCase().includes(text));
    AutoGuardUI.html(q('#instrument-list'), rows.map(x=>`<button data-key="${esc(x.symbol)}" class="instrument ${x.symbol===selected?'selected':''}" data-symbol="${esc(x.symbol)}" aria-pressed="${x.symbol===selected}"><strong>${esc(x.symbol)}</strong><span>${esc(x.description||x.category)}</span><small>${esc(x.category)} · ${esc(x.base)}${x.quote?' / '+esc(x.quote):''}</small></button>`).join('')||'<p class="help">No instruments match.</p>');
    q('#instrument-count').textContent=`${rows.length} shown · ${instruments.length} broker contracts`;
  }
  function capacity(a){
    if(!a)return;
    const l=a.limits||{}, account=l.account||{}, quota=account.free_requests;
    const cooling=a.next_attempt>Date.now()/1000 && /HTTP (402|429)/.test(a.status||'');
    const title=l.reached?'AI limit reached':cooling?'AI temporarily unavailable':'AI capacity';
    AutoGuardUI.html(q('#ai-capacity'), `<h3 ${l.reached||cooling?'role="alert"':''}>${title}</h3><p>${esc(l.reason||a.status||'Checking capacity')}</p><p>AutoGuard attempts: ${esc(a.requests_today)} / ${esc(a.daily_budget)} · ${esc(l.remaining??'unknown')} remaining · daily reset ${esc(stamp(l.reset_at))}</p><p>OpenRouter account: ${account.status==='verified'&&quota?`${esc(quota.used)} / ${esc(quota.limit)} free requests used · ${esc(quota.remaining)} remaining`:'remaining capacity unavailable'}${account.checked_at?' · checked '+esc(stamp(account.checked_at)):''}${cooling?' · retry after '+esc(stamp(a.next_attempt)):''}</p><details><summary>Sequential AI routes and usage</summary>${Object.entries(l.routes||{}).map(([role,models])=>`<p>${esc(role)}: ${esc(models.join(' → '))} · ${esc(a.role_requests?.[role]||0)} attempts today</p>`).join('')}<p>Fallback keeps the same stage input and validation. Models share account limits. Headline reserves preserve critic, context and senior review capacity. No automatic orders.</p></details>` + `<details><summary>Configured OpenRouter accounts (${esc(a.limits?.accounts?.length||0)})</summary>${(a.limits?.accounts||[]).map(row=>{
      const c=row.capacity||{},r=c.free_requests;
      return `<p><strong>${esc(row.label)}</strong> · ${row.available?'Eligible for rotation':'Exhausted or unavailable'} · ${c.status==='verified'&&r?`${esc(r.used)} / ${esc(r.limit)} reported free requests used · ${esc(row.remaining??'unknown')} estimated remaining`:'quota unavailable'}${row.quota_fresh===false?' · quota unverified or stale':''}${c.checked_at?' · checked '+esc(stamp(c.checked_at)):''}${row.blocked_until>Date.now()/1000?' · retry '+esc(stamp(row.blocked_until)):''}${row.error?' · '+esc(row.error):''}${c.credit_remaining!=null?' · key credit cap remaining $'+esc(c.credit_remaining):''}${c.credit_reset?' · credit cap resets '+esc(c.credit_reset):''}</p>`;
    }).join('')}<p>The local 50-attempt safety budget is shared. Duplicate keys are ignored. Usable keys rotate between requests. Keys may share provider quotas; their allowances are not added together. Throttling pauses requests. Only zero-price routes are permitted; credit capacity does not authorize spending. Model reuse is not independent consensus.</p></details>`);
  }
  async function refreshInstruments(){
    if(symbolBusy)return;symbolBusy=true;q('#instrument-refresh').disabled=true;
    try{const d=await api('/api/research/symbols');instruments=(d.instruments||[]).sort((a,b)=>a.symbol.localeCompare(b.symbol));lastBrokerRefresh=Date.now();q('#news-broker').textContent=d.broker||'Connected MT5 broker';
      if(selected&&!instruments.some(x=>x.symbol===selected)){selected='';generation++;clearPoll();AutoGuardUI.html(q('#assessment-results'), '');q('#assessment-title').textContent='Select an instrument';}drawInstruments();
    }catch(e){instruments=[];selected='';generation++;clearPoll();drawInstruments();q('#news-broker').textContent=e.message;AutoGuardUI.html(q('#assessment-results'), '');q('#assessment-status').textContent='Broker connection unavailable. Reconnect and refresh the instrument list.';}
    finally{symbolBusy=false;q('#instrument-refresh').disabled=false;}
  }
  function horizon(name,h){return `<section class="bias-card"><div class="bias-heading"><h3>${name}</h3><span class="bias ${(h.decision==='NO TRADE'?'wait':esc(String(h.bias || 'wait').toLowerCase()))}">${esc(h.decision||h.bias)}</span></div>${h.verdict?`<p class="news-verdict">${esc(h.verdict)}</p>`:''}<p>News pressure: ${h.score>0?'bullish':h.score<0?'bearish':'neutral/unresolved'} · Evidence rating ${esc(h.evidence_rating_pct??Math.abs(h.score))}% (${esc(h.rating_note||'coverage and agreement, not probability of profit')})</p><p>${h.decision==='NO TRADE'?'No supported entry · '+esc(h.decision_state||'UNCONFIRMED'):'Deterministic confirmation passed · final advice above'}</p><p>${esc(h.strength)} evidence · pressure ${h.score>0?'+':''}${esc(h.score)} / 100</p><p class="help">${esc(h.confidence_note)} · ${h.count} ${h.stories!==undefined?`events from ${h.stories} reports`:'stories'} · ${h.publishers} publishers${h.drivers!==undefined?` · ${h.drivers} cause-type`:''}${h.conflict?' · Conflicting drivers':''}</p><p class="help">${h.baseline_count?`Previous period: ${h.baseline_score} · change ${h.change>0?'+':''}${h.change} points (${h.baseline_count} stories)`:'Previous period: archive still building; no comparison available.'}</p>${h.reasons.length?`<ul class="help">${h.reasons.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}
    ${h.analysis?analysis(h.analysis):''}<details><summary>Evidence and interpretation (${h.evidence.length})</summary>${h.evidence.map(x=>`<article class="evidence"><span class="effect ${x.sign>0?'buy':x.sign<0?'sell':''}">${esc(x.effect)}</span><a href="${link(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a><p><span class="volatility ${esc(String(x.volatility?.level||'Unknown').toLowerCase())}">Volatility: ${esc(x.volatility?.level||'Unknown')}</span></p><p>${esc(x.reason)}${x.kind==='echo'?' · reports a price move already made':''}</p><small>${esc(x.source)} · ${esc(stamp(x.published))}${x.corroboration>1?` · also reported by ${x.corroboration-1} other publisher${x.corroboration>2?'s':''}`:''}</small></article>`).join('')||'<p class="help">No instrument-specific evidence could be interpreted.</p>'}</details></section>`;}
  function analysis(a){const cases=(name,rows)=>`<h4>${name}</h4><ul>${rows.map(x=>`<li>${esc(x)}</li>`).join('')||'<li>No interpretable drivers in this direction.</li>'}</ul>`;return `<details class="decision-analysis"><summary>Analysis and what would change the decision</summary>${cases('Bull case',a.bull_case)}${cases('Bear case',a.bear_case)}<p>Calendar risk: ${a.calendar_verified?'verified from recent collection':'unverified'}. ${a.calendar_events.length} relevant events over the next seven days / last 30 minutes.</p><p>${esc(a.invalidation)}</p></details>`;}
  function prices(p){if(!p)return '';if(!p.available)return `<p class="help">Price analysis: ${esc(p.error)}</p>`;return `<section class="price-analysis"><h3>Live price confirmation</h3><p class="help">Completed candles · ATR over 14 bars · trend uses close and 20/50-bar means · spread ${(p.spread_atr*100).toFixed(1)}% of H1 ATR</p>${Object.entries(p.frames).map(([name,f])=>`<p><strong>${esc(name)}: ${esc(f.trend)}</strong> · 5-bar momentum ${esc(f.momentum_atr)} ATR · last range ${esc(f.range_atr)} ATR<br>20-bar support ${esc(f.support)} · resistance ${esc(f.resistance)}</p>`).join('')}</section>`;}
  function senior(r){
    if(!r)return '';
    const d=r.decision||{}, final=r.available&&['BUY','SELL','NO_TRADE'].includes(d.final_verdict)?d.final_verdict:'NO_TRADE';
    const hasStages=Boolean(r.stages&&Object.keys(r.stages).length);
    const fmtReason=s=>s==='provider did not report reasoning usage'?'not reported':(s||'pending');
    const stages=['critic','context','senior'].map(role=>{const s=r.stages?.[role]||{};
      return `<li><strong>${esc(role[0].toUpperCase()+role.slice(1))}</strong>: ${esc(s.status||'pending')} · ${esc(s.model||'model pending')}${s.fallback?' · fallback':''} · reasoning ${esc(fmtReason(s.reasoning_status))}${s.error?' · '+esc(s.error):''}${s.coverage?`<br>Validated: ${esc(s.output?.clusters?.length||0)}/${esc(s.coverage.total_count)} clusters · selected ${esc(s.coverage.selected_ids.length)} · ${esc(s.coverage.weight_coverage_pct)}% weight selected · ${esc(s.coverage.excluded_count)} excluded`:''}</li>`;
    }).join('');
    const seen=new Set(), blockers=(d.blockers||[]).filter(x=>{const key=String(x.code||'')+'|'+String(x.reason||'');if(seen.has(key))return false;seen.add(key);return true;});
    const blockerList=blockers.length?`<ul>${blockers.map(x=>`<li><code>${esc(x.code)}</code> · ${esc(x.reason)}</li>`).join('')}</ul>`:'';
    const blockerHtml=!blockers.length?'':(hasStages||d.disagreement==='CRITICAL')?blockerList:`<details><summary>Current blockers (${blockers.length})</summary>${blockerList}</details>`;
    const stageHtml=hasStages?`<ul>${stages}</ul>`:'';
    return `<section class="panel hierarchy-review" ${r.valid_until?`data-expires="${esc(r.valid_until)}"`:''}><h3>Final advice: <span class="bias ${final==='NO_TRADE'?'wait':final.toLowerCase()}">${esc(final.replace('_',' '))}</span></h3><p>${esc(r.status)}</p><p>Deterministic direction: ${esc(d.deterministic_direction||'unavailable')} · gated: ${esc(d.deterministic_verdict||'NO_TRADE')} · Senior: ${esc(d.senior_available===false?'unavailable':d.senior_verdict||'unavailable')}</p>${d.disagreement==='CRITICAL'?'<p role="alert"><strong>CRITICAL disagreement · NO TRADE</strong></p>':''}${stageHtml}${blockerHtml}${r.verdict?`<p>Senior advice: ${esc(r.verdict.replace('_',' '))} · subjective conviction ${esc(r.confidence)}/100 · not probability of profit · horizon ${esc(r.expected_horizon||'unknown')}</p><ul>${(r.why||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul><h4>Strongest opposite case</h4><ul>${(r.against||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul><p>Uncertainties: ${esc((r.uncertainties||[]).join(' · '))}</p><p>Invalidated if: ${esc(r.invalidated_if)}</p>`:''}<p class="help">${esc(r.model||'')} · valid until ${esc(stamp(r.valid_until))} · ${r.model_reuse?'Model reused across roles. ':''}Fallback/reuse is not independent consensus. ${esc(r.limitations||'')}</p></section>`;
  }
  function pressure(w){if(!w)return '';return `<p class="help">Supporting news pressure: ${Object.entries(w).map(([k,v])=>`${esc(k)} ${v.available?esc(v.score):'unavailable'} (${esc(v.count)} events)`).join(' · ')}. Short windows are uncalibrated.</p>`;}
  async function assess(analyze=false){
    if(paused||!selected||analyzing===generation)return;
    const symbol=selected,id=++generation;clearPoll();
    if(analyze){analyzing=id;q('#news-analyze').disabled=true;}
    if(q('#assessment-title').textContent!==symbol)AutoGuardUI.html(q('#assessment-results'), '');q('#assessment-title').textContent=symbol;q('#assessment-status').textContent=analyze?'Starting free AI review…':'Assessing archived and current news…';
    try{const d=analyze?await fetch('/api/news/analyze',{method:'POST',headers:{'Content-Type':'application/json','X-AutoGuard':'1'},body:JSON.stringify({symbol})}).then(async r=>{const v=await r.json();if(!r.ok)throw Error(v.error||'Review failed');return v;}):await api('/api/news/assessment?symbol='+encodeURIComponent(symbol));if(id!==generation)return;capacity(d.ai);
      q('#assessment-description').textContent=(d.instrument.description||symbol)+' · '+d.instrument.category;
      q('#assessment-status').textContent='Assessed '+stamp(d.assessed_at)+' · '+d.method+(d.calibration_warning?' · '+d.calibration_warning:'');
      AutoGuardUI.html(q('#assessment-results'), `${senior(d.senior_review?{...d.senior_review,decision:d.final_advice||d.senior_review.decision}:null)}${pressure(d.news_pressure)}${prices(d.price_analysis)}<p class="help">Bulk headline review: ${esc(d.ai.status)} · actual models ${esc((d.ai.resolved_models||[]).join(', ')||'pending')} · reasoning off · ${esc(d.ai.validated)} / ${esc(d.ai.total)} reviewed · ${esc(d.ai.pending)} pending · ${esc(d.ai.requests_today)} / ${esc(d.ai.daily_budget)} requests today${d.ai.next_attempt>Date.now()/1000?' · Next attempt '+esc(stamp(d.ai.next_attempt)):''}. Selected instrument evidence is prioritized.</p><div class="bias-grid" ${d.valid_until?`data-expires="${d.valid_until}"`:''}>${horizon('Deterministic · trailing 24 hours',d.horizons.day)}${horizon('Week news view · trailing 7 days',d.horizons.week)}</div><p class="help assessment-limits">${esc(d.limitations)}</p>`);
      for(const [index,h] of Object.values(d.horizons).entries()){const card=q('#assessment-results').querySelectorAll('.bias-card')[index];if(h.checklist){let checks=card.querySelector('.assessment-checks');if(!checks){checks=document.createElement('p');checks.className='help assessment-checks';card.append(checks);}AutoGuardUI.html(checks,`Checks: ${Object.entries(h.checklist).map(([k,v])=>`${esc(k.toUpperCase())}: ${esc(v)}`).join(' · ')}${h.ai_readiness?`<br>Decision evidence reviewed: ${esc(h.ai_readiness.coverage_pct)}% by weight · ${esc(h.ai_readiness.contested_ids?.length||0)} contested events · archive backlog ${esc(h.ai_readiness.archive_pending)} (background)` : ''}`);}}
      const btn=q('#news-analyze');
      if(reviewRunning(d.senior_review)){
        btn.disabled=true;btn.textContent='AI review running…';
        if(!paused&&typeof setTimeout==='function')pollTimer=setTimeout(()=>{pollTimer=null;if(selected===symbol)assess(false);},3000);
      }else{btn.disabled=false;btn.textContent='Analyze now · free AI review';}
    }catch(e){if(id===generation){q('#assessment-status').textContent=e.message;AutoGuardUI.html(q('#assessment-results'), '');q('#news-analyze').disabled=false;q('#news-analyze').textContent='Analyze now · free AI review';}}
    finally{if(analyzing===id)analyzing=null;}
  }
  q('#news-analyze').onclick=()=>assess(true);
  setInterval(()=>{for(const card of document.querySelectorAll('[data-expires]')){if(card.dataset.expired)continue;if(Date.now()/1000>=Number(card.dataset.expires)){for(const label of card.querySelectorAll('.bias')){label.className='bias wait';label.textContent='EXPIRED';}card.dataset.expired='1';card.insertAdjacentHTML('afterbegin','<p class="help">Assessment expired. Refresh before relying on it.</p>');}}},1000);
  const pct=x=>x==null?'–':Math.round(x*100)+'%';
  q('#calibration-run').onclick=async()=>{const out=q('#calibration-out'),b=q('#calibration-run');b.disabled=true;out.textContent='Resolving past calls against price…';
    try{const d=await api('/api/news/calibration');
      const row=(name,t)=>t.n?`<tr><td>${name}</td><td>${esc(t.n)} (${esc(t.flat||0)} flat)</td><td>${t.hit_rate==null?'–':pct(t.hit_rate)+' ('+pct(t.interval?.[0])+'–'+pct(t.interval?.[1])+')'}</td><td>${esc(t.mean_edge??'–')}</td></tr>`:'';
      const table=(h,l)=>`<h4>${l}</h4><div class="cal-scroll"><table class="cal"><tr><th>Tier</th><th>Resolved</th><th>Hit rate (95% interval)</th><th>Mean edge</th></tr>${['BUY','SELL','LEAN'].map(k=>row(k,d.horizons[h][k])).join('')||'<tr><td colspan="4">No resolved calls yet</td></tr>'}</table></div><p>Market rose in ${pct(d.horizons[h].market_up_rate)} of decisive cases. WAIT: ${esc(d.horizons[h].WAIT.n)} resolved; mean absolute move ${esc(d.horizons[h].WAIT.mean_abs_move??'–')}.</p>`;
      AutoGuardUI.html(out, `<p>${esc(d.resolved)} resolved · ${esc(d.pending)} still pending · ${esc(d.logged)} logged</p>${table('day','Daily')}${table('week','Weekly')}<p>${esc(d.note)}</p><p>Event weights remain neutral (×1.0). Automatic learning is disabled.</p>`);
    }catch(e){out.textContent=e.message;}finally{b.disabled=false;}};
  q('#instrument-search').oninput=drawInstruments;q('#instrument-category').onchange=drawInstruments;
  q('#instrument-refresh').onclick=async()=>{await refreshInstruments();await assess();};
  q('#instrument-list').onclick=e=>{const b=e.target.closest('[data-symbol]');if(!b)return;if(selected!==b.dataset.symbol){selected=b.dataset.symbol;generation++;clearPoll();}drawInstruments();assess(false);};
  q('#news-category').onchange=()=>q('#news-search').dispatchEvent(new Event('input'));
  window.AutoGuardNews={pause(){paused=true;clearPoll();},resume(){paused=false;},update(d){
    capacity(d.ai);
    AutoGuardUI.html(q('#ff-calendar'), (d.calendar||[]).map(x=>`<article class="calendar-event"><span class="volatility ${esc(String(x.volatility?.level||'Unknown').toLowerCase())}">${esc(x.volatility?.level||'Unknown')} impact</span><strong>${esc(x.currency||x.country||'Global')} · ${esc(x.title)}</strong><small>${esc(stamp(x.scheduled))} · ${x.actual?'Result supplied':x.scheduled>Date.now()/1000?'Scheduled':'Scheduled time passed; result not supplied'} · ${esc((x.sources||[x.source||'Forex Factory Calendar']).join(' + '))}</small><p class="help">Actual ${esc(x.actual||'—')} · Forecast ${esc(x.forecast||'—')} · Previous ${esc(x.previous||'—')}${x.unit?' · Unit '+esc(x.unit):''}</p>${(x.reports||[]).length>1?`<details><summary>Provider reports and values</summary>${x.reports.map(r=>`<p class="help"><a href="${link(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.source)}</a> · ${esc(r.title)} · Actual ${esc(r.actual||'—')} · Forecast ${esc(r.forecast||'—')} · Previous ${esc(r.previous||'—')} ${esc(r.unit||'')}</p>`).join('')}</details>`:''}</article>`).join('')||'<p class="help">No current calendar entries available. Check calendar source health below.</p>');
    q('#news-coverage').textContent=`${d.coverage||''} Collection every ${d.poll_seconds||30}s while tracker is running. Archive: ${d.archive_count||0} stories; ${d.retention||'two months'}. Historical coverage begins when collection starts.`;
    AutoGuardUI.html(q('#news-sources'), (d.sources||[]).map(s=>`<div data-key="${esc(s.source)}" class="source-row"><strong>${esc(s.source)}</strong><span>${s.error?'Unavailable: '+esc(s.error):'OK · '+s.count+' feed entries'}</span><small>Last success: ${esc(stamp(s.last_success))} · latest publication: ${esc(stamp(s.latest_publication))}${s.next_retry?' · Next retry: '+esc(stamp(s.next_retry)):''}</small></div>`).join(''));
    if(paused)return;
    if(Date.now()-lastBrokerRefresh>60000)refreshInstruments().then(()=>assess());else assess();
  }};
  if(typeof addEventListener==='function')addEventListener('pagehide',clearPoll);
})();
