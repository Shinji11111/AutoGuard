/* global AutoGuardUI -- provided by the dashboard/console host before this script loads. */
(() => {
  const host = document.createElement('section');
  host.className = 'panel';
  AutoGuardUI.html(host, `<div class="hd"><h2>Structure & risk planner</h2></div>
    <p class="s">Manual trading uses support/resistance assistance. AI, news and market positioning do not gate this plan. Every order requires a fresh risk acknowledgement in AutoGuard.</p>
    <p class="s">Structure includes pivot role reversals: a completed close beyond a zone, followed by a separate retest candle that touches it and closes away with a directional body. Failed retests are discarded. The EA marks these zones RETEST; its chart and planner use the same confirmed zones. Other zone sources keep their own mitigation rules.</p>
    <p class="s">This read-only table estimates an optional baseline: BUY = nearest support lower edge - 0.5 completed-candle ATR; SELL = nearest resistance upper edge + spread + 0.5 completed-candle ATR. Live manual entry uses YOUR SL and selected balance risk, greater than zero and at most 1%. An unavailable baseline never blocks a valid user-stop plan. TP = entry +/- twice your SL distance, rounded outward. Opposing zones are informational. Every entry requires fresh acknowledgement.</p>
    <label>Structure timeframe <select id="sizing-timeframe"><option>M1</option><option>M5</option><option>M15</option><option>M30</option><option selected>H1</option><option>H4</option><option>D1</option></select></label>
    <p class="s">Drawn-style body-to-wick reversal bands now join the shared zones and optional SL recommendation (REJECTION on MT5). Two completed neighbours confirm the pivot, with a close at least 0.5 pivot ATR away within three candles. Wick retests survive; a close beyond the outer edge retires this source. Overlapping sources merge into the same chart and recommendation zone. MarketMap REACTION zones retain their separate retirement rules. All sources scan 2,000 completed candles plus confirmation context.</p>
    <p class="s">Match this baseline timeframe to your MT5 chart. Changing timeframe recalculates the recommendation and its lot estimate; it never changes your actual SL, risk or existing position. Live sizing and TP use the user SL only if you explicitly adopt a recommendation.</p>
    <div class="btns"><input class="in" id="sizing-symbols" aria-label="Broker symbols" placeholder="EURUSD,XAUUSD"><button class="btn" id="sizing-refresh">Calculate baseline</button></div>
    <p class="s" id="sizing-account">Connect MT5 for broker calculations.</p><div id="sizing-table"></div>
    <p class="s">Lots use broker account-currency loss calculations and round down to VolumeStep. Only the optional baseline rounds its SL; an off-tick actual user SL is rejected without moving it. Sizing reserves estimated round-turn fees and execution allowance. Total estimated risk is capped; gaps can exceed it. This table places no orders. At confirmation the EA keeps your reviewed SL, recalculates 2R TP from the fresh quote and only reduces reviewed volume if needed. At 25% of filled entry-to-current-TP distance, SL leaves 25% of the original stop distance; at 50% of that TP distance, SL moves once to entry +5% of that distance toward profit, then locks. No trailing. Failed integrity restoration forces closure. Enforcement requires the EA connected and trading permission enabled.</p>`);
  document.querySelector('#agS').insertAdjacentElement('afterend', host);
  const input = host.querySelector('#sizing-symbols');
  try { input.value = localStorage.getItem('autoguard-sizing-symbols') || 'EURUSD,XAUUSD'; }
  catch { input.value = 'EURUSD,XAUUSD'; }
  let busy = false, generation = 0;
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function refresh() {
    const requested = ++generation;
    if (busy) {
      return;
    }
    busy = true;
    const out = host.querySelector('#sizing-table'), label = host.querySelector('#sizing-account');
    if (!out.childNodes.length) label.textContent = 'Updating plan…';
    out.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch('/api/sizing?symbols=' + encodeURIComponent(input.value)+'&regime=NORMAL&reward_r=2'+'&timeframe='+encodeURIComponent(host.querySelector('#sizing-timeframe').value), {cache:'no-store'});
      const data = await response.json();
      if (requested !== generation) return;
      if (data.error) throw new Error(data.error);
      const cash = v => v == null ? '—' : Number(v).toFixed(2) + ' ' + escape(data.currency);
      label.textContent = `Account ${data.login} · Balance ${Number(data.balance).toFixed(2)} ${data.currency} · Maximum 1% budget ${Number(data.budget).toFixed(2)} ${data.currency} · Updated ${new Date(data.ts*1000).toLocaleTimeString()}`;
      const price = (r,v) => v == null ? '—' : Number(v).toFixed(r.digits ?? 5);
      AutoGuardUI.html(out, '<div style="overflow-x:auto"><table><thead><tr>' + ['Symbol','Timeframe / history','Direction','Regime','Risk %','Risk cash','Entry','Structure used','ATR','SL','SL distance','Lots','Price loss','Estimated costs','Total estimated risk','Estimate quality','Default 2R','Final TP','Final RR','Final status'].map(x=>'<th>'+x+'</th>').join('') + '</tr></thead><tbody>' + data.rows.map(r => '<tr data-key="'+escape(r.symbol)+'|'+escape(r.direction)+'">' + [escape(r.symbol),escape(r.timeframe ?? '—')+' / '+(r.structure_candles ?? '—')+' loaded',escape(r.direction),escape(r.risk_regime),r.risk_percent ?? '—',cash(r.risk_cash),price(r,r.entry),price(r,r.structure_used),price(r,r.atr),price(r,r.sl),price(r,r.sl_distance),r.lots ?? '—',cash(r.projected_loss),cash(r.estimated_costs),cash(r.total_estimated_risk),escape(r.estimate_quality || 'unavailable'),price(r,r.default_2r_target),price(r,r.tp),r.rr == null ? '—' : Number(r.rr).toFixed(2),escape(r.final_status)+' · '+escape(r.status)].map(x=>'<td>'+x+'</td>').join('') + '</tr>').join('') + '</tbody></table></div>');
      try { localStorage.setItem('autoguard-sizing-symbols', input.value); } catch {}
    } catch (e) {
      if (requested !== generation) return;
      label.textContent = e.message;
      AutoGuardUI.html(out, '');
    } finally {
      out.setAttribute('aria-busy', 'false');
      busy = false;
      if (requested !== generation) refresh();
    }
  }
  host.querySelector('#sizing-refresh').addEventListener('click', refresh);
  host.querySelector('#sizing-timeframe').addEventListener('change', refresh);
  input.addEventListener('keydown', e => { if(e.key === 'Enter') refresh(); });
  setInterval(() => { if (!document.querySelector('#p3').classList.contains('hide')) refresh(); }, 15000);
  refresh();
})();
