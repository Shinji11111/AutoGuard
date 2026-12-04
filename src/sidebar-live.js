/* global AutoGuardUI -- provided by the dashboard/console host before this script loads. */
(function () {
  'use strict';
  const $ = s => document.querySelector(s), $$ = s => Array.from(document.querySelectorAll(s));
  let snapshot = null, reviewKey = '', reviewDraft = '', lastFocus = null, submitting = false;
  const modal = $('#reviewModal'), ack = $('#riskAck'), confirm = $('#confirmTrade');
  const send = (action, value = '') => window.chrome.webview.postMessage({action, value: String(value), key: action === 'parameters' ? snapshot?.state.draft || reviewKey : reviewKey});
  const text = (element, value) => { const next=value == null || value === '' ? '--' : String(value); if (element && element.textContent !== next) element.textContent = next; };
  const guide = document.createElement('p'); guide.className = 'quote-guide';
  guide.textContent = 'The draft follows live prices with fixed 2R TP while your chosen SL stays fixed. Acknowledgement survives quote refreshes; submission cannot exceed the lots you acknowledged. SL/risk edits require acknowledgement again. After submission SL is locked; double-click the green TP line to select it, then drag. Minimum 1:1 of original risk; only the 25% / 50% rules move SL. Protection requires the EA connected, enabled and permitted to trade.';
  const tradeGuide = document.createElement('details');
  tradeGuide.className = 'trade-guide';
  const guideLabel = document.createElement('summary');
  guideLabel.textContent = 'Draft and stop protection rules';
  tradeGuide.append(guideLabel, guide);
  $('#view-trade .ledger').after(tradeGuide);
  ['buy','sell'].forEach(side => {
    const info=document.createElement('small');info.id=side+'StopBaseline';info.className='quote-baseline';
    $('[data-review="'+side+'"]').before(info);
  });
  const reviewEdit = document.createElement('div'); reviewEdit.className = 'block';
  reviewEdit.innerHTML = '<label>Stop loss price<input id="reviewStopInput" type="number" min="0" step="any"></label><p>Drag the pink SL line to select the nearest broker tick. Lots and 2R TP update when you release the line.</p><label>Balance risk % (max 1%)<input id="reviewRiskInput" type="number" min="0" max="1" step="any"></label><button class="secondary" id="applyReviewStop" type="button">Recalculate</button><p id="reviewEditStatus" role="status">Edit SL or risk %, then click Recalculate (or press Enter). Editing clears acknowledgement.</p>';
  $('.review-grid').after(reviewEdit);
  const reviewBaseline=document.createElement('p');reviewBaseline.id='reviewBaseline';reviewEdit.prepend(reviewBaseline);
  ['buy','sell'].forEach(side => {
    const reason=document.createElement('p');reason.id=side+'EntryReason';reason.className='entry-reason';reason.setAttribute('role','status');
    $('[data-review="'+side+'"]').after(reason);
  });
  const parameterStyle = document.createElement('style');
  parameterStyle.textContent = '.quote-guide{font:11px var(--font);color:var(--muted);line-height:1.6;margin:10px 2px}.quote-baseline{padding:8px 10px;color:var(--muted);font:10px var(--mono)}.entry-reason{font:10px var(--font);color:var(--muted);line-height:1.5;margin:8px 0 0}.entry-reason[hidden]{display:none}.manual-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}.manual-fields label,.review-body .block>label{display:grid;gap:6px;font:11px var(--font);color:var(--muted)}.manual-fields input,#reviewStopInput{width:100%;min-width:0;padding:9px;background:var(--bg);color:var(--text);border:1px solid var(--grid-2);font:13px var(--mono)}#applyParameters,#applyReviewStop{margin-top:12px;padding:10px}';
  document.head.append(parameterStyle);
  const quoteLayoutStyle=document.createElement('style');
  quoteLayoutStyle.textContent='.quote-side{grid-template-rows:38px 48px 48px 30px 50px;align-content:start}.quote-baseline{grid-row:4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.quote-action{grid-row:5}.quote-side .entry-reason{display:none}.quote-entry-status{margin:0;padding:8px 10px;border-top:1px solid var(--grid);font:10px var(--font);color:var(--muted);line-height:1.5}.quote-entry-status:empty{display:none}#reviewRiskInput{width:100%;min-width:0;padding:9px;background:var(--bg);color:var(--text);border:1px solid var(--grid-2);font:13px var(--mono)}';
  document.head.append(quoteLayoutStyle);
  const quoteEntryStatus=document.createElement('p');quoteEntryStatus.className='quote-entry-status';quoteEntryStatus.setAttribute('role','status');
  $('.quote-board').append(quoteEntryStatus);
  let editing = false, draftRequested = false;
  let editRevision = 0, pendingEdit = null, reviewContext = '';
  function formatRisk(raw) {
    const s = String(raw ?? '').trim();
    const n = Number(s);
    if (!s || !Number.isFinite(n) || n <= 0) return '1';
    return s.includes('.') ? (s.replace(/0+$/, '').replace(/\.$/, '') || '1') : s;
  }
  let commandNonce = 0, reviewServerStop = 0;
  function markDirty() {
    editRevision++;
    editing = true; ack.checked = false; ack.disabled = confirm.disabled = true; send('ack','0');
    text($('#reviewEditStatus'),'Edited — click Recalculate (or press Enter) to apply your SL and risk.');
  }
  $('#reviewStopInput').oninput = $('#reviewRiskInput').oninput = markDirty;
  const applyOnEnter = e => { if (e.key === 'Enter') { e.preventDefault(); $('#applyReviewStop').click(); } };
  $('#reviewStopInput').onkeydown = $('#reviewRiskInput').onkeydown = applyOnEnter;
  function applyValues(values, status) {
    const nums = values.map(v => Number(v || 0));
    if (!snapshot || !snapshot.fresh || nums.some(v => !Number.isFinite(v)) || nums[0]<0 || nums[1]<0 || nums[2]<=0 || nums[2]>1) {
      text(status,'Enter valid stop prices and risk greater than 0%, up to 1%.'); return false;
    }
    editing = true; ack.checked = false; ack.disabled = confirm.disabled = true;
    const nonce = String(++commandNonce);
    pendingEdit = {nonce, revision: editRevision, sl: nums[String(snapshot.state.confirm_title||'').startsWith('BUY') ? 0 : 1], risk: nums[2]};
    text(status,'Applying your SL and risk; TP calculates automatically at 2R. Waiting for EA recalculation…'); send('parameters',[nonce, ...values.map(v => String(v || '0').trim())].join('|')); return true;
  }
  $('#applyReviewStop').onclick = () => {
    if (!snapshot) return;
    const s = snapshot.state, buy = String(s.confirm_title || '').startsWith('BUY');
    const stopText = $('#reviewStopInput').value.trim();
    const riskText = $('#reviewRiskInput').value.trim();
    if (stopText !== '' && (!Number.isFinite(Number(stopText)) || Number(stopText) <= 0)) {
      text($('#reviewEditStatus'), 'Enter a valid stop price greater than 0.'); return;
    }
    const slVal = stopText || '0';
    applyValues([buy ? slVal : (s.buy_sl_input || '0'), buy ? (s.sell_sl_input || '0') : slVal, riskText], $('#reviewEditStatus'));
  };
  function activate(name) {
    $$('.tab').forEach(t => { const on = t.dataset.tab === name; t.setAttribute('aria-selected', String(on)); t.tabIndex = on ? 0 : -1; });
    $$('.view').forEach(v => { const on = v.id === 'view-' + name; v.classList.toggle('active', on); v.hidden = !on; });
  }
  // The chart stays MT5's native chart beside this child window. The entire supplied
  // stylesheet, including its compact breakpoints, remains the visual authority.
  $('.chart-space').remove();
  const accountsButton = $('.mast-actions .square');
  accountsButton.id = 'accountsLogin';
  accountsButton.classList.remove('square'); accountsButton.textContent = 'Accounts';
  accountsButton.setAttribute('aria-label', 'Manage accounts and open MT5 login');
  accountsButton.onclick = () => { if (!modal.classList.contains('open')) send('accounts'); };
  const accountStyle = document.createElement('style');
  accountStyle.textContent = '.identity{height:auto;min-height:48px;flex-wrap:wrap;gap:6px;padding-block:6px}.mast-actions{flex-wrap:wrap}.mast-actions .utility{min-height:36px}.instrument{margin-left:8px;padding-left:8px}';
  document.head.append(accountStyle);
  const consoleEl = $('#console');
  Object.assign(consoleEl.style, {width: '100%', maxWidth: 'none', minWidth: '0', resize: 'none'});
  const iconStyle = document.createElement('style');
  iconStyle.textContent = '.asset-icon{width:20px;height:20px;object-fit:contain;flex:none}.instrument .asset-icon{width:22px;height:22px}.watch-row .symbol-cell{display:flex;align-items:center;gap:6px;min-width:0}.watch-row .asset-icon{width:16px;height:16px}.watch-row .symbol-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.micro{position:relative}.micro .sample-state{position:absolute;right:12px;bottom:3px;color:var(--dim);font:7px var(--font);background:#091116;padding:0 3px}';
  document.head.append(iconStyle);
  const instrumentIcon = document.createElement('img'); instrumentIcon.className = 'asset-icon'; instrumentIcon.alt = ''; instrumentIcon.hidden = true;
  $('.instrument').prepend(instrumentIcon);
  $('.instrument span').textContent = '-- / BROKER';
  $$('.quote-board-head span')[0].textContent = '--';
  $('#view-trade .section-title p').textContent = 'Broker feed · live display';
  $('.footnote').textContent = 'Manual entry · fresh broker checks run before submission';
  $('.spread-axis').setAttribute('aria-label', 'Spread in broker points');
  $('.map').setAttribute('aria-label', 'Broker support and resistance position map');
  $('#refreshWatch').setAttribute('aria-label', 'Refresh broker quotes');
  $$('.micro').forEach(m => m.setAttribute('aria-label', 'Recent broker quote samples'));
  $$('.micro .trace').forEach(p => p.setAttribute('d', ''));
  $$('.micro').forEach(m => { const state = document.createElement('span'); state.className = 'sample-state'; m.append(state); });
  const tabs = $$('.tab');
  tabs.forEach((tab, i) => {
    tab.onclick = () => { if (!modal.classList.contains('open')) activate(tab.dataset.tab); };
    tab.onkeydown = e => {
      if (modal.classList.contains('open')) return;
      let next = i;
      if (e.key === 'ArrowRight') next = (i + 1) % tabs.length;
      else if (e.key === 'ArrowLeft') next = (i + tabs.length - 1) % tabs.length;
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = tabs.length - 1;
      else return;
      e.preventDefault(); tabs[next].focus(); activate(tabs[next].dataset.tab);
    };
  });
  $('#planToggle').onclick = () => {
    const open = $('#planToggle').getAttribute('aria-expanded') !== 'true';
    $('#planToggle').setAttribute('aria-expanded', String(open)); $('#planDetails').classList.toggle('open', open);
  };
  $$('[data-review]').forEach(button => {
    button.onclick = () => {
      lastFocus = button;
      const side=button.dataset.review;
      if (!snapshot?.fresh || snapshot.state.confirm==='1' || draftRequested) return;
      draftRequested = true;
      button.disabled = true;
      send('draft_' + side);
    };
    button.onmouseenter = button.onfocus = () => send('select', button.dataset.review);
  });
  function cancel() { if (snapshot && snapshot.cancelEnabled) send('cancel'); }
  $('#closeReview').onclick = $('#cancelReview').onclick = cancel;
  modal.onclick = e => { if (e.target === modal) cancel(); };
  modal.onkeydown = e => {
    if (e.key === 'Escape') { e.preventDefault(); cancel(); }
    if (e.key === 'Tab') {
      const focusable = $$(' .modal button:not(:disabled), .modal input:not(:disabled)');
      const first = focusable[0], last = focusable[focusable.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  };
  ack.onchange = () => { confirm.disabled = true; send('ack', ack.checked ? '1' : '0'); };
  confirm.onclick = () => {
    if (!snapshot || !snapshot.confirmEnabled || !ack.checked || submitting || editing) return;
    submitting = String(++commandNonce);
    confirm.disabled = true; confirm.textContent = 'Checking fresh quote…'; send('confirm', submitting);
  };
  $('#marketSearch').oninput = filterWatch;
  $('#refreshWatch').onclick = () => send('refresh');
  $$('.watch-btn')[1].onclick = () => send('symbols');
  function filterWatch() {
    const query = $('#marketSearch').value.trim().toUpperCase();
    $$('.watch-row').forEach(r => { r.hidden = !!query && !r.dataset.symbol.toUpperCase().includes(query); });
  }
  const widthToggle = $('#widthToggle'), widthMenu = $('#widthMenu');
  widthToggle.onclick = () => { const open = !widthMenu.classList.contains('open'); widthMenu.classList.toggle('open', open); widthToggle.setAttribute('aria-expanded', String(open)); };
  widthMenu.querySelectorAll('[data-width]').forEach(b => b.onclick = () => { send('width', b.dataset.width); widthMenu.classList.remove('open'); widthToggle.setAttribute('aria-expanded', 'false'); });
  document.addEventListener('click', e => { if (e.target !== widthToggle && !widthMenu.contains(e.target)) { widthMenu.classList.remove('open'); widthToggle.setAttribute('aria-expanded', 'false'); } });
  const splitter = $('#splitter'); let drag = false;
  function watchHeight(height) { consoleEl.style.setProperty('--watch', Math.max(150, Math.min(consoleEl.clientHeight * .55, height)) + 'px'); }
  splitter.onpointerdown = e => { drag = true; splitter.setPointerCapture(e.pointerId); e.preventDefault(); };
  splitter.onpointermove = e => { if (drag) watchHeight(consoleEl.getBoundingClientRect().bottom - e.clientY); };
  splitter.onpointerup = splitter.onpointercancel = () => { drag = false; };
  splitter.onkeydown = e => {
    if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
    e.preventDefault(); const raw = getComputedStyle(consoleEl).getPropertyValue('--watch').trim();
    let height = raw.endsWith('px') ? parseFloat(raw) : consoleEl.clientHeight * .3;
    watchHeight(height + (e.key === 'ArrowUp' ? 12 : -12));
  };
  function checks(container, lines) {
    const signature = JSON.stringify(lines.filter(Boolean));
    if (container._checks === signature) return;
    container._checks = signature;
    const content = document.createElement('ul');
    lines.filter(Boolean).forEach(line => {
      const row = document.createElement('li'); row.className = 'check';
      const pass = /^OK:|^PASS:/i.test(line), info = /^INFO:/i.test(line);
      const mark = document.createElement('span'); mark.className = 'check-mark' + (info ? ' info' : ''); text(mark, pass ? '✓' : info ? 'i' : '!');
      const copy = document.createElement('span'), title = document.createElement('b'); text(title, line.replace(/^(OK|PASS|INFO|BLOCK):\s*/i, '')); copy.append(title);
      const state = document.createElement('span'); state.className = 'check-state'; text(state, pass ? 'Pass' : info ? 'Info' : 'Check');
      if (!pass && !info) { mark.style.color = state.style.color = 'var(--warn)'; mark.style.borderColor = '#63532a'; }
      row.append(mark, copy, state); content.append(row);
    });
    AutoGuardUI.html(container, content.innerHTML);
  }
  function zoneRow(kind, range, age) {
    const row = document.createElement('div'); row.className = 'zone-row ' + (kind.toLowerCase().startsWith('support') ? 'support' : 'resistance');
    ['kind', 'range', 'age'].forEach((cls, i) => { const span = document.createElement('span'); span.className = cls; text(span, [kind, range, age][i]); row.append(span); });
    return row;
  }
  function zonesUpdate(container, rows, before) {
    const signature = JSON.stringify(rows);
    if (container._zones === signature) return;
    container._zones = signature;
    const existing = Array.from(container.querySelectorAll('.zone-row'));
    rows.forEach((values, i) => {
      const row = existing[i] || zoneRow(...values);
      row.className = 'zone-row ' + (values[0].toLowerCase().startsWith('support') ? 'support' : 'resistance');
      Array.from(row.children).forEach((cell, n) => text(cell, values[n]));
      if (!row.parentNode) container.insertBefore(row, before);
    });
    existing.slice(rows.length).forEach(row => row.remove());
  }
  function parsePlan(raw) {
    const parts = String(raw || '').split('|').map(x => x.trim());
    const value = label => { const p = parts.find(x => x.startsWith(label + ' ')); return p ? p.substring(label.length + 1) : '--'; };
    return {entry: value('Entry'), sl: value('SL'), tp: value('TP'), lot: parts.find(x => x.includes(' lots')) || '--', risk: parts.find(x => x.includes('% risk')) || '--'};
  }
  function drawSpark(side, samples, live) {
    const path = $('.quote-side.' + side + ' .trace');
    const micro = $('.quote-side.' + side + ' .micro'), state = micro.querySelector('.sample-state');
    samples = (samples || []).filter(v => Number.isFinite(v) && v > 0);
    text(state, samples.length === 0 ? 'Collecting quotes' : samples.length === 1 ? 'Latest quote · waiting for ticks' : live ? '' : 'Last available quote samples');
    state.hidden = samples.length > 1 && live;
    micro.title = samples.length + ' broker quote sample' + (samples.length === 1 ? '' : 's') + (live ? '' : ' · latest quote is unavailable or stale');
    // A single observed quote is a price-level line, explicitly labelled while
    // waiting for another tick. No synthetic trend or opposite BUY slope is used.
    const setPath = value => { if (path.getAttribute('d') !== value) path.setAttribute('d', value); };
    if (samples.length === 0) { setPath(''); return; }
    if (samples.length === 1) { setPath('M0 21 L220 21'); return; }
    const min = Math.min(...samples), max = Math.max(...samples), span = Math.max(max - min, 1e-12);
    setPath(samples.map((v, i) => (i ? 'L' : 'M') + (i * 220 / (samples.length - 1)).toFixed(2) + ' ' + (max === min ? 21 : 37 - (v - min) * 32 / span).toFixed(2)).join(' '));
  }
  function updateWatch(s, icons) {
    const body = $('.watch-body'), rows = [];
    for (let i = 0; i < Number(s.watch_count || 0); i++) {
      const cells = String(s['watch_' + i] || '').split('\t'); if (!cells[0]) continue;
      let row = Array.from(body.children).find(r => r.dataset.symbol === cells[0]);
      if (!row) {
        row = document.createElement('div'); row.className = 'watch-row'; row.dataset.symbol = cells[0]; row.tabIndex = 0;
        for (let c = 0; c < 5; c++) row.append(document.createElement('span'));
        const image = document.createElement('img'); image.className = 'asset-icon'; image.alt = '';
        const name = document.createElement('span'); name.className = 'symbol-name'; row.children[0].append(image, name);
        row.onclick = () => { row.classList.remove('row-flash'); void row.offsetWidth; row.classList.add('row-flash'); };
        row.ondblclick = () => send('switch_symbol', row.dataset.symbol);
        row.onkeydown = e => { if (e.key === 'Enter') send('switch_symbol', row.dataset.symbol); };
      }
      row.classList.toggle('active', cells[0] === s.symbol);
      Array.from(row.children).forEach((span, c) => {
        if (c === 0) { text(span.querySelector('.symbol-name'), cells[c]); const image = span.querySelector('img'); const source = icons[cells[0]]; image.hidden = !source; if (source && image.getAttribute('src') !== source) image.src = source; }
        else text(span, cells[c]);
        span.className = c === 0 ? 'symbol-cell' : c === 2 ? 'ask' : c === 4 ? (String(cells[c]).startsWith('-') ? 'down' : 'up') : '';
      });
      rows.push(row);
    }
    Array.from(body.children).forEach(r => { if (!rows.includes(r)) r.remove(); });
    rows.forEach((r, i) => { if (body.children[i] !== r) body.insertBefore(r, body.children[i] || null); }); filterWatch();
  }
  function update(p) {
    draftRequested = false;
    snapshot = p; const s = p.state, live = p.fresh && s.quote_valid !== '0', pending = s.confirm === '1';
    ['buy','sell'].forEach(side=>{
      const value=s[side+'_sl_recommendation'];text($('#'+side+'StopBaseline'),value?'Recommended SL · '+value:'SL unavailable · adjust in review');
      $('#'+side+'StopBaseline').title=s[side+'_sl_recommendation_reason']||'';
    });
    text($('#reviewBaseline'),s.confirm_sl_recommendation?'Recommended SL (structure + 0.5 completed-candle ATR): '+s.confirm_sl_recommendation+(s.confirm_sl_recommendation_reason?' · '+s.confirm_sl_recommendation_reason:''):(s.confirm_sl_recommendation_reason||'Recommendation unavailable.')+' Enter your own SL, or reopen BUY/SELL once the quote and structure are ready.');
    text($('.instrument strong'), s.symbol); text($('.instrument span'), (s.timeframe || '--') + ' / BROKER');
    const icons = p.assetIcons || {}, icon = icons[s.symbol]; instrumentIcon.hidden = !icon;
    if (icon && instrumentIcon.getAttribute('src') !== icon) instrumentIcon.src = icon;
    text(widthToggle, 'Dock ' + p.widthPercent + '%');
    const status = !live ? 'WAITING' : pending ? 'REVIEW' : s.sell_ready === '1' || s.buy_ready === '1' ? 'READY' : 'BLOCKED';
    const values = [p.fresh && s.connected === '1' ? 'MT5 connected' : 'Waiting for MT5', live ? 'Live · ' + (s.quote_age || '--') + ' sec' : 'Waiting for quote', 'Manual · ' + status.toLowerCase(), (s.account || '--') + ' · ' + (s.currency || '--')];
    $$('.command').forEach((c, i) => { text(c.querySelector('b'), values[i]); c.querySelector('.lamp').className = 'lamp ' + (i === 3 ? 'warn' : (i === 0 ? p.fresh && s.connected === '1' : live) ? 'live' : ''); });
    text($('.quote-board-head span'), (s.symbol || '--') + ' · ' + (s.timeframe || '--')); text($('.session'), s.sessions);
    text($('.sell .price'), s.bid); text($('.buy .price'), s.ask);
    const spread = $('.spread-axis b'); spread.lastChild.textContent = s.spread_points || '--'; spread.title = 'Broker points';
    text($('.execution-state'), status); text($('.quote-age'), 'AGE ' + (live ? s.quote_age || '--' : '--') + 's');
    text($('.execution-copy'), live ? (s.message || 'Fresh acknowledgement required for each submission.') : !p.fresh ? 'Waiting for an updated EA snapshot.' : s.connected!=='1' ? 'MT5 disconnected. Reconnect for a fresh broker quote.' : 'Broker quote unavailable or invalid (age '+(s.quote_age||'--')+'s). '+(s.sell_reason||s.buy_reason||'')+' Recommendations are optional; TP is automatic at 2R.');
    ['sell', 'buy'].forEach(side => { const b = $('[data-review="' + side + '"]'); b.disabled = !live || pending || draftRequested; text(b, pending ? 'Review open' : !live ? 'Waiting for quote' : 'Review ' + side); b.title = 'Plot recommended SL and 2R TP on the MT5 chart; no order submitted'; });
    ['buy','sell'].forEach(side => {
      const reason=$('#'+side+'EntryReason');reason.hidden=!live||pending||s[side+'_ready']==='1';
      const raw=String(s[side+'_reason']||'').split(' | ')[0];
      text(reason,'Submission check: '+(raw.includes('POSITION_TOO_SMALL')?'Blocked: broker minimum lot exceeds your chosen risk budget at this SL.':raw.replace(/^NO_TRADE \/ /,'Blocked: ')));
    });
    quoteEntryStatus.textContent=['sell','buy'].map(side=>{const r=$('#'+side+'EntryReason');return r.hidden?'':side.toUpperCase()+': '+r.textContent;}).filter(Boolean).join(' · ');
    const ledger = $('#view-trade .ledger'); text(ledger.querySelector('.ledger-head span'), p.side.toUpperCase());
    const data = Array.from(ledger.querySelectorAll('.datum'));
    [p.lot === '--' ? '--' : p.lot + ' lots', p.risk, p.sl, p.tp].forEach((v, i) => text(data[i].querySelector('strong'), v));
    const actualLoss = p.risk !== '--' && s[p.side + '_actual_loss'] ? s[p.side + '_actual_loss'] + ' ' + (s.currency || '') + ' price loss · ' : '';
    ['Rounded down', actualLoss + (s.risk_percent || '--') + '% cap · ' + p.budget, p.slDistance, p.tpDistance].forEach((v, i) => text(data[i].querySelector('small'), v));
    const selectedChecks = String(s[p.side + '_checks'] || '').split(' | ');
    checks($('#planDetails .check-list'), selectedChecks);
    checks($('#view-checks .check-list'), ['SELL · ' + (s.sell_reason || (s.sell_ready === '1' ? 'Ready for manual review' : 'Waiting')), ...String(s.sell_checks || '').split(' | '), 'BUY · ' + (s.buy_reason || (s.buy_ready === '1' ? 'Ready for manual review' : 'Waiting')), ...String(s.buy_checks || '').split(' | ')]);
    text($('#view-trade .structure .section-title p'), s.history || 'Waiting for completed candles');
    const near = $('#view-trade .structure');
    zonesUpdate(near, [['Resistance', s.resistance, ''], ['Support', s.support, '']], near.querySelector('.tags'));
    const zones = $('#view-zones'); text(zones.querySelector('.section-title p'), (s.timeframe || '--') + ' · ' + (s.history || '--'));
    const entries = [], zoneValues = [];
    for (let i = 0; i < Number(s.zone_count || 0); i++) {
      const raw = String(s['zone_' + i] || ''), parts = raw.split(' | '), match = /^(Support|Resistance)\s+(.+)$/.exec(parts[0]);
      if (match) { zoneValues.push([match[1], match[2], parts.slice(1).join(' · ')]); entries.push({kind: match[1], range: match[2]}); }
    }
    zonesUpdate(zones, zoneValues, zones.querySelector('.block'));
    text($('.current-label'), live ? ((Number(s.bid) + Number(s.ask)) / 2).toFixed((s.bid || '').split('.')[1]?.length || 0) : '--');
    // Position both nearest bands from actual price ranges, never from prototype samples.
    const support = String(s.support || '').match(/([\d.]+)\s*[-–]\s*([\d.]+)/), resistance = String(s.resistance || '').match(/([\d.]+)\s*[-–]\s*([\d.]+)/);
    const mid = (Number(s.bid) + Number(s.ask)) / 2, numbers = [support, resistance].filter(Boolean).flatMap(m => [Number(m[1]), Number(m[2])]);
    if (Number.isFinite(mid) && mid > 0) numbers.push(mid);
    const lo = Math.min(...numbers), hi = Math.max(...numbers), span = hi - lo || 1;
    [['sup', support], ['res', resistance]].forEach(([cls, m]) => { const band = $('.band.' + cls); band.hidden = !m; if (m) { band.style.top = (8 + (hi - Number(m[2])) / span * 76) + 'px'; band.style.bottom = 'auto'; band.style.height = Math.max(3, (Number(m[2]) - Number(m[1])) / span * 76) + 'px'; } });
    const priceY = 8 + (hi - mid) / span * 76; $('.current').hidden = !live; $('.current-label').hidden = !live;
    if (live && Number.isFinite(priceY)) { $('.current').style.top = priceY + 'px'; $('.current-label').style.top = (priceY - 12) + 'px'; }
    const accountData = $$('#view-info .datum');
    [s.balance, s.equity, (s.risk_percent||'--')+'%', s.account].forEach((v, i) => text(accountData[i].querySelector('strong'), v));
    [s.currency, s.currency, 'Per trade', 'No silent change'].forEach((v, i) => text(accountData[i].querySelector('small'), v));
    text($('#view-info .section-title p'), values[3]);
    const research = $$('.research-item');
    ['AI review', 'News sentiment', 'Calendar', 'Provider'].forEach((v, i) => { text(research[i].querySelector('b'), 'Optional research'); text(research[i].querySelector('small'), 'View research in dashboard · no manual authority'); });
    updateWatch(s, icons); drawSpark('sell', p.bidHistory, live); drawSpark('buy', p.askHistory, live);
    const newReview = pending && (reviewKey !== p.key || !modal.classList.contains('open'));
    const newDraft = pending && (reviewDraft !== (s.draft || p.key) || !modal.classList.contains('open'));
    reviewDraft = pending ? s.draft || p.key : '';
    const context = s.session + '|' + s.confirm_title;
    reviewKey = p.key;
    const plan = pending ? parsePlan(s.confirm_plan) : null;
    const planSlNum = Number(plan?.sl) || 0;
    const serverRiskNum = Number(s.risk_input || s.risk_percent);
    const answered = pendingEdit && Math.abs(planSlNum - pendingEdit.sl) <= 1e-9 && Math.abs(serverRiskNum - pendingEdit.risk) <= 1e-9;
    const serverStopChanged = pending && !newDraft && planSlNum !== reviewServerStop;
    const chartStopChanged = serverStopChanged && !answered;
    reviewServerStop = planSlNum;
    if (newReview || serverStopChanged) {
      const keepTyping = !newDraft && !chartStopChanged && editing && context === reviewContext && (!answered || editRevision > pendingEdit.revision);
      if (answered || newDraft || chartStopChanged) pendingEdit = null;
      submitting = false; editing = keepTyping;
      ack.checked = pending && p.ack && !editing;
      if(newDraft) { modal.scrollTop = 0; activate('trade'); }
      if (!keepTyping) {
        $('#reviewStopInput').value = planSlNum > 0 ? plan.sl : '';
        $('#reviewRiskInput').value = formatRisk(s.risk_input || s.risk_percent || '1');
      }
      text($('#reviewEditStatus'),keepTyping ? 'Keeping your newer edits — click Recalculate (or press Enter) to apply.' : s.confirm_valid==='0'?'Adjust draft: '+(s.confirm_reason||'Enter a valid SL.'):'Ready — edit SL or risk % and click Recalculate if needed, then acknowledge to submit.');
    }
    reviewContext = pending ? context : '';
    modal.classList.toggle('open', pending); $('.mast').inert = $('.tabs').inert = $('.content').inert = $('.watch').inert = pending;
    ack.checked = pending && p.ack && !editing; ack.disabled = !live || submitting || editing || s.confirm_valid==='0';
    confirm.disabled = !p.confirmEnabled || !p.ack || submitting || editing || s.confirm_valid==='0'; text(confirm, submitting ? 'Checking fresh quote…' : 'Accept risk & submit');
    $('#applyReviewStop').disabled=!p.fresh || submitting;
    $('#cancelReview').disabled = $('#closeReview').disabled = !p.cancelEnabled;
    if (pending) {
      const buy = String(s.confirm_title || '').startsWith('BUY');
      text($('.ack > span > span'), (p.ack ? 'Acknowledged volume ceiling: '+p.ackLots+' lots. Uncheck and recheck to accept updated volume. ' : '')+'Your chosen SL stays fixed. TP resets to 2R from the fresh quote. Submission cannot exceed acknowledged or current reviewed lots. Slippage, gaps and costs can exceed planned loss.');
      text($('#reviewTitle'), String(s.confirm_title || '').replace(' - review before entry', ''));
      $('#reviewAccent').className = 'review-accent ' + (buy ? 'buy' : 'sell');
      [plan.entry, plan.sl, plan.tp].forEach((v, i) => text($('#' + ['reviewEntry', 'reviewSl', 'reviewTp'][i]), v));
      const metrics = $$('.review-data b'); text(metrics[3], plan.lot); text(metrics[4], s.confirm_actual_risk && s.confirm_valid !== '0' && live ? s.confirm_actual_risk + '% · ' + s.confirm_actual_loss + ' ' + (s.currency || '') : '--'); text(metrics[5], '2R');
      text($('#formulaTitle'), (buy ? 'BUY' : 'SELL') + ' user stop');
      text($('#formulaText'), (s.confirm_costs ? s.confirm_costs + '. ' : '') + (s.daily_rule ? s.daily_rule + '. ' : '') + 'Selected risk ceiling: ' + (s.risk_percent || '--') + '% of balance; risk target / review budget (' + (s.risk_budget || '--') + ' ' + (s.currency || '') + '). The total estimated risk includes price loss, round-turn fees and execution allowance; broker lot steps or available margin can leave it below the cap. After any qualifying winning trade today, the next trade aims for half of that previous trade\'s net profit. Only the broker minimum lot may exceed half, within that full previous net win, selected risk and 1% balance ceilings. We never move your SL to use the unused budget. Your initial SL stays exactly at your chosen price. TP = entry ± 2 × SL distance. At 25% of TP, SL leaves 25% of the original stop distance; at 50% of TP distance, SL moves once to entry +5% of that distance toward profit, then locks. No trailing.');
      text($('.footnote'), s.confirm_warning || 'Slippage, gaps, and costs can exceed planned loss.');
      if (newDraft && !['reviewStopInput','reviewRiskInput'].includes(document.activeElement?.id)) $('#closeReview').focus();
    } else { pendingEdit = null; submitting = false; editing = false; if (lastFocus && document.activeElement?.closest('.modal')) lastFocus.focus(); }
  }
  document.addEventListener('click', e => { const b = e.target.closest('button'); if (!b || b.disabled) return; b.classList.remove('light-press'); void b.offsetWidth; b.classList.add('light-press'); });
  activate('trade');
  update({state: {}, fresh: false, side: 'sell', ack: false, key: '', confirmEnabled: false, cancelEnabled: false, lot: '--', risk: '--', sl: '--', tp: '--', budget: '--', slDistance: '--', tpDistance: '--', widthPercent: 35});
  window.chrome.webview.addEventListener('message', e => {
    const result = e.data;
    if (!result.commandResult) { update(result); return; }
    if (result.accepted) return;
    if (result.commandResult === 'confirm' && result.nonce === submitting) {
      submitting = false;
      update(snapshot);
      text($('#reviewEditStatus'), 'Submission request could not be sent. Review the draft and try again.');
    } else if (result.commandResult === 'parameters' && result.nonce === pendingEdit?.nonce) {
      const hasNewerEdits = editRevision > pendingEdit.revision;
      pendingEdit = null;
      if (!hasNewerEdits) {
        editing = false;
        const s = snapshot.state, plan = parsePlan(s.confirm_plan);
        $('#reviewStopInput').value = Number(plan.sl) > 0 ? plan.sl : '';
        $('#reviewRiskInput').value = formatRisk(s.risk_input || s.risk_percent || '1');
      }
      update(snapshot);
      text($('#reviewEditStatus'), hasNewerEdits
        ? 'Recalculation could not be sent. Click Recalculate to apply your newer edits.'
        : 'Recalculation could not be sent. The reviewed SL and risk have been restored.');
    }
  });
})();

