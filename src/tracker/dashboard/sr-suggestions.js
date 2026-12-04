/* global AutoGuardUI, AG -- provided by the dashboard host before this script loads. */
/* Informational Major S/R Suggestion Scanner (H1 / H4 / D1 across thousands of closed candles).
   Clicking a suggestion directs MT5 to that symbol & timeframe with the AutoGuard sidebar attached.
   Never creates, vetoes, delays, or submits any trade. */
(() => {
  const q = s => document.querySelector(s);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmtPrice = (v, d) => Number.isFinite(Number(v)) ? Number(v).toFixed(Math.max(0, Math.min(8, Number(d ?? 5)))) : '–';
  const fmtTime = ts => ts ? new Date(ts * 1000).toISOString().slice(11, 19) + ' UTC' : '–';

  const nav = q('nav');
  const main = q('main');
  if (!nav || !main) return;

  // 1. Add S/R Scanner navigation button with live count badge
  nav.insertAdjacentHTML('beforeend',
    `<button id="tab6"><svg viewBox="0 0 24 24"><path d="M3 7h18M3 17h18M6 12h4l2-3 2 6 2-3h2"/></svg>S/R Scanner<span class="sr-badge-count" id="sr-nav-count"></span></button>`);

  // 2. Add compact quick-jump suggestions panel on Dashboard Overview (#p1)
  const liveStrip = q('#live');
  if (liveStrip) {
    liveStrip.insertAdjacentHTML('afterend',
      `<section class="panel sr-quick-panel" id="sr-quick-panel" aria-labelledby="sr-quick-title">
        <div class="hd">
          <h2 id="sr-quick-title">Hovering at Major S/R<small id="sr-quick-sub">Scanning D1 · H4 · H1 (up to 3,000 candles)</small></h2>
          <div class="btns">
            <button class="btn" id="sr-quick-refresh" type="button">Scan now</button>
            <button class="btn" id="sr-quick-all" type="button">Full S/R Scanner →</button>
          </div>
        </div>
        <div id="sr-quick-feedback" class="sr-status-bar hide" role="status" aria-live="polite"></div>
        <div id="sr-quick-body"></div>
      </section>`);
  }

  // 3. Add full S/R Scanner view (#p6)
  main.insertAdjacentHTML('beforeend', `
    <div id="p6" class="hide">
      <section class="panel sr-hero">
        <div>
          <h2>Major Support &amp; Resistance Suggestion List</h2>
          <p>Scans your MT5 Market Watch across <strong>Daily (D1)</strong>, <strong>4 Hour (H4)</strong>, and <strong>1 Hour (H1)</strong> using up to <strong>3,000 completed candles</strong> per timeframe so deep historical levels are never missed. Click any instrument to jump directly to that chart and timeframe in MT5 with the AutoGuard sidebar.</p>
          <p style="margin-top:6px;font-size:11.5px;color:var(--dim)">Informational scanner only — never opens orders, changes stops, or overrides manual review and fresh risk acknowledgement.</p>
        </div>
        <div class="sr-telemetry">
          <span id="sr-meta">Waiting for scanner…</span>
          <button class="btn pri" id="sr-refresh" type="button">Rescan all</button>
        </div>
      </section>

      <div class="sr-controls">
        <div class="seg" id="sr-tf-filter" role="group" aria-label="Filter by timeframe">
          <button type="button" data-tf="ALL" class="on">All TFs</button>
          <button type="button" data-tf="D1">D1 · Daily</button>
          <button type="button" data-tf="H4">H4 · 4 Hour</button>
          <button type="button" data-tf="H1">H1 · 1 Hour</button>
        </div>
        <div class="seg" id="sr-side-filter" role="group" aria-label="Filter by level side">
          <button type="button" data-side="ALL" class="on">All levels</button>
          <button type="button" data-side="support">Support</button>
          <button type="button" data-side="resistance">Resistance</button>
        </div>
        <button class="chip" id="sr-at-only" type="button" aria-pressed="false">Inside zone only</button>
        <input class="in" id="sr-search" type="search" placeholder="Filter symbol or market…" aria-label="Filter suggestions">
      </div>

      <div id="sr-feedback" class="sr-status-bar hide" role="status" aria-live="polite"></div>
      <div id="sr-list" class="sr-list"></div>
    </div>`);

  // 4. Extend window.tab cleanly without disturbing tabs 1-5
  const prevTab = window.tab;
  let currentTab = 1;
  window.tab = n => {
    currentTab = n;
    if (n <= 5) {
      prevTab(n);
      q('#p6').classList.add('hide');
      q('#tab6').classList.remove('on');
      q('#tab6').setAttribute('aria-current', 'false');
    } else {
      prevTab(1);
      [1, 2, 3, 4, 5].forEach(i => {
        q('#p' + i)?.classList.add('hide');
        q('#tab' + i)?.classList.remove('on');
        q('#tab' + i)?.setAttribute('aria-current', 'false');
      });
      q('#p6').classList.remove('hide');
      q('#tab6').classList.add('on');
      q('#tab6').setAttribute('aria-current', 'page');
      const title = q('#workspace-title') || q('#ttl');
      if (title) title.textContent = 'Major S/R Scanner';
      const sub = q('#workspace-subtitle');
      if (sub) sub.textContent = 'Instruments hovering at verified D1, H4, and H1 Major Support & Resistance levels.';
      q('.tools')?.classList.add('hide');
      window.scrollTo({top: 0, behavior: 'instant'});
      poll(true);
    }
  };
  q('#tab6').onclick = () => window.tab(6);
  const quickAll = q('#sr-quick-all');
  if (quickAll) quickAll.onclick = () => window.tab(6);

  // State & filters
  let data = null;
  let tfFilter = 'ALL';
  let sideFilter = 'ALL';
  let atOnly = false;
  let searchText = '';
  let pollBusy = false;
  let navBusy = false;
  let feedbackTimer = null;

  function showFeedback(text, tone = '') {
    if (feedbackTimer) clearTimeout(feedbackTimer);
    for (const id of ['#sr-feedback', '#sr-quick-feedback']) {
      const el = q(id);
      if (!el) continue;
      el.className = 'sr-status-bar' + (tone ? ' ' + tone : '');
      el.textContent = text;
    }
    if (tone === 'ok') {
      feedbackTimer = setTimeout(() => {
        for (const id of ['#sr-feedback', '#sr-quick-feedback']) {
          const el = q(id);
          if (el) el.classList.add('hide');
        }
      }, 6000);
    }
  }

  async function openInMt5(symbol, timeframe) {
    if (navBusy || !symbol || !timeframe) return;
    navBusy = true;
    showFeedback(`Directing MT5 to ${symbol} (${timeframe}) with AutoGuard sidebar…`);
    try {
      const base = typeof AG === 'string' ? AG : 'http://127.0.0.1:8766/ag/';
      const url = `${base}do?a=focus-chart&symbol=${encodeURIComponent(symbol)}&timeframe=${encodeURIComponent(timeframe)}`;
      const res = await fetch(url, {method: 'POST', headers: {'X-AutoGuard': '1'}});
      let payload = null;
      try { payload = await res.json(); } catch {}
      if (!res.ok || !payload || !payload.ok) {
        throw Error((payload && payload.error) || 'AutoGuard launcher could not switch the MT5 chart.');
      }
      showFeedback(payload.message || `Directed MT5 to ${symbol} ${timeframe} with AutoGuard sidebar.`, 'ok');
    } catch (err) {
      const msg = err && err.message ? err.message : 'AutoGuard launcher is not reachable on 127.0.0.1:8766.';
      showFeedback(msg.includes('Failed to fetch')
        ? 'AutoGuard launcher is not reachable. Make sure AutoGuard.exe is running in the tray.'
        : msg, 'err');
    } finally {
      navBusy = false;
    }
  }

  function filteredSuggestions() {
    const list = (data && Array.isArray(data.suggestions)) ? data.suggestions : [];
    const term = searchText.trim().toLowerCase();
    return list.filter(item => {
      if (tfFilter !== 'ALL' && item.timeframe !== tfFilter) return false;
      if (sideFilter !== 'ALL' && item.kind !== sideFilter) return false;
      if (atOnly && item.status !== 'AT_LEVEL') return false;
      if (term) {
        const hay = `${item.symbol} ${item.description || ''} ${item.category || ''} ${item.timeframe} ${item.timeframe_label || ''}`.toLowerCase();
        if (!hay.includes(term)) return false;
      }
      return true;
    });
  }

  function tfBadge(item) {
    const cls = String(item.timeframe || '').toLowerCase();
    return `<span class="sr-tf ${esc(cls)}">${esc(item.timeframe)} · ${esc(item.timeframe_label || item.timeframe)}</span>`;
  }

  function render() {
    const list = (data && Array.isArray(data.suggestions)) ? data.suggestions : [];
    const navCount = q('#sr-nav-count');
    if (navCount) navCount.textContent = list.length ? String(list.length) : '';

    // Update meta telemetry
    const meta = q('#sr-meta');
    if (meta && data) {
      if (!data.connected) {
        meta.textContent = 'MT5 disconnected';
      } else if (data.scanning && !data.updated_at) {
        meta.textContent = 'Initial deep scan running (D1 / H4 / H1)…';
      } else {
        const parts = [
          `${data.symbols_scanned} Market Watch symbol${data.symbols_scanned === 1 ? '' : 's'}`,
          `${list.length} hovering match${list.length === 1 ? '' : 'es'}`,
          `${data.scan_ms || 0} ms`,
          `Updated ${fmtTime(data.updated_at)}`,
        ];
        if (data.scanning) parts.unshift('Refreshing…');
        meta.textContent = parts.join(' · ');
      }
    }

    // Overview quick panel
    const quickBody = q('#sr-quick-body');
    const quickSub = q('#sr-quick-sub');
    if (quickBody && data) {
      if (quickSub) {
        quickSub.textContent = !data.connected
          ? 'Connect MT5 to scan Market Watch'
          : `${list.length} hovering · ${data.symbols_scanned} symbols · D1 / H4 / H1 · ${fmtTime(data.updated_at)}`;
      }
      if (!data.connected) {
        AutoGuardUI.html(quickBody, `<p class="empty">${esc(data.error || 'Connect MT5 to see instruments hovering at Major Support & Resistance levels.')}</p>`);
      } else if (data.scanning && !data.updated_at) {
        AutoGuardUI.html(quickBody, `<p class="empty">Scanning Market Watch across Daily, 4-Hour, and 1-Hour history (up to 3,000 candles per timeframe)…</p>`);
      } else if (!list.length) {
        AutoGuardUI.html(quickBody, `<p class="empty">No Market Watch instruments are currently hovering within 0.35 ATR of a verified Major D1/H4/H1 level.</p>`);
      } else {
        const top = list.slice(0, 6);
        AutoGuardUI.html(quickBody, `<div class="sr-quick-grid">${top.map(item => {
          const isAt = item.status === 'AT_LEVEL';
          const range = `${fmtPrice(item.low, item.digits)} – ${fmtPrice(item.high, item.digits)}`;
          const dist = isAt ? 'Inside zone' : `${item.distance_atr.toFixed(2)} ATR (${item.distance_points} pts)`;
          return `<button type="button" class="sr-quick-card ${isAt ? 'is-at-level' : ''}" data-key="${esc(item.symbol)}|${esc(item.timeframe)}" data-open-sym="${esc(item.symbol)}" data-open-tf="${esc(item.timeframe)}">
            <div class="sr-quick-top">
              <span class="sr-quick-sym">${esc(item.symbol)}</span>
              ${tfBadge(item)}
            </div>
            <div class="sr-quick-meta">
              <span class="sr-kind ${esc(item.kind)}">${item.kind === 'support' ? 'Support' : 'Resistance'}</span>
              <span class="sr-state ${isAt ? 'at' : ''}">${isAt ? 'AT LEVEL' : 'HOVERING'}</span>
              ${item.confluence_count > 1 ? `<span class="sr-conf">${esc(item.confluence_timeframes.join(' + '))}</span>` : ''}
            </div>
            <div class="sr-quick-zone">${esc(range)}</div>
            <div class="sr-quick-foot">
              <span>${esc(dist)} · ${esc(item.tier)} (${item.strength})</span>
              <span>Open in MT5 ↗</span>
            </div>
          </button>`;
        }).join('')}</div>`);
      }
    }

    // Full S/R Scanner tab
    const host = q('#sr-list');
    if (!host || !data) return;
    if (!data.connected) {
      AutoGuardUI.html(host, `<section class="panel"><p class="empty">${esc(data.error || 'Connect MetaTrader 5 to scan Market Watch instruments.')}</p></section>`);
      return;
    }
    if (data.scanning && !data.updated_at) {
      AutoGuardUI.html(host, `<section class="panel"><p class="empty">Running deep Major S/R scan across D1, H4, and H1 (up to 3,000 completed candles per timeframe)…</p></section>`);
      return;
    }
    const items = filteredSuggestions();
    if (!items.length) {
      const msg = list.length
        ? 'No suggestions match your active filters.'
        : (data.error || 'No Market Watch instruments are currently hovering at a verified Major D1, H4, or H1 Support/Resistance level. Levels require strong multi-touch or macro impulse confirmation.');
      AutoGuardUI.html(host, `<section class="panel"><p class="empty">${esc(msg)}</p></section>`);
      return;
    }

    AutoGuardUI.html(host, items.map(item => {
      const isAt = item.status === 'AT_LEVEL';
      const range = `${fmtPrice(item.low, item.digits)} – ${fmtPrice(item.high, item.digits)}`;
      const bid = fmtPrice(item.bid, item.digits);
      const dist = isAt ? 'Inside / testing zone' : `${item.distance_atr.toFixed(2)} ATR · ${item.distance_points} pts away`;
      const conf = item.confluence_count > 1
        ? `<span class="sr-conf">${esc(item.confluence_timeframes.join(' + '))} confluence</span>` : '';
      return `<article class="sr-row ${isAt ? 'is-at-level' : ''}" data-key="${esc(item.symbol)}|${esc(item.timeframe)}" tabindex="0" role="button" aria-label="Open ${esc(item.symbol)} ${esc(item.timeframe)} ${esc(item.kind)} in MT5" data-open-sym="${esc(item.symbol)}" data-open-tf="${esc(item.timeframe)}">
        <div class="sr-col">
          <div class="sr-sym-line">
            <span class="sr-sym">${esc(item.symbol)}</span>
            ${tfBadge(item)}
            ${conf}
          </div>
          <span class="sr-desc">${esc(item.description || item.category || 'Market Watch')} · ${Number(item.scanned_bars || 0).toLocaleString()} closed bars scanned</span>
        </div>
        <div class="sr-col">
          <div><span class="sr-kind ${esc(item.kind)}">Major ${item.kind === 'support' ? 'Support' : 'Resistance'}</span></div>
          <span class="sr-state ${isAt ? 'at' : ''}">${isAt ? 'AT LEVEL NOW' : 'HOVERING NEAR'}</span>
          <span class="sr-sub">${esc(dist)}</span>
        </div>
        <div class="sr-col">
          <span class="sr-price">${esc(range)}</span>
          <span class="sr-sub">Live Bid ${esc(bid)} · Spread ${esc(item.spread_points)} pts</span>
        </div>
        <div class="sr-col">
          <span class="sr-price">${esc(item.tier)} · ${item.strength}/100</span>
          <span class="sr-bar" aria-hidden="true"><i style="width:${Math.min(100, Math.max(10, item.strength))}%"></i></span>
          <span class="sr-sub">${esc(item.reason || '')}</span>
        </div>
        <div class="sr-action">
          <button type="button" class="btn pri sr-open-btn" data-open-sym="${esc(item.symbol)}" data-open-tf="${esc(item.timeframe)}">Open ${esc(item.timeframe)} in MT5 ↗</button>
        </div>
      </article>`;
    }).join(''));
  }

  // Click / keyboard handlers for jumping straight into MT5 with sidebar
  function handleOpenEvent(e) {
    const target = e.target.closest('[data-open-sym][data-open-tf]');
    if (!target) return;
    e.preventDefault();
    openInMt5(target.dataset.openSym, target.dataset.openTf);
  }
  q('#sr-list').addEventListener('click', handleOpenEvent);
  q('#sr-list').addEventListener('keydown', e => {
    if (e.key === 'Enter' || e.key === ' ') handleOpenEvent(e);
  });
  const quickBody = q('#sr-quick-body');
  if (quickBody) quickBody.addEventListener('click', handleOpenEvent);

  // Filter controls
  q('#sr-tf-filter').addEventListener('click', e => {
    const btn = e.target.closest('button[data-tf]');
    if (!btn) return;
    tfFilter = btn.dataset.tf;
    q('#sr-tf-filter').querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    render();
  });
  q('#sr-side-filter').addEventListener('click', e => {
    const btn = e.target.closest('button[data-side]');
    if (!btn) return;
    sideFilter = btn.dataset.side;
    q('#sr-side-filter').querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    render();
  });
  q('#sr-at-only').addEventListener('click', () => {
    atOnly = !atOnly;
    q('#sr-at-only').classList.toggle('on', atOnly);
    q('#sr-at-only').setAttribute('aria-pressed', String(atOnly));
    render();
  });
  q('#sr-search').addEventListener('input', e => {
    searchText = e.target.value || '';
    render();
  });

  let fetchSeq = 0;
  let rescanPending = false;

  async function triggerRescan() {
    const seq = ++fetchSeq;
    rescanPending = true;
    const btns = [q('#sr-refresh'), q('#sr-quick-refresh')].filter(Boolean);
    btns.forEach(b => { b.disabled = true; });
    try {
      const r = await fetch('/api/sr-suggestions/refresh', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-AutoGuard': '1'},
        body: JSON.stringify({force: true}),
      });
      if (r.ok) {
        const result = await r.json();
        if (seq === fetchSeq) {
          data = result;
          render();
        }
      }
      setTimeout(() => poll(true), 900);
      setTimeout(() => poll(true), 2500);
    } catch {}
    finally {
      rescanPending = false;
      setTimeout(() => btns.forEach(b => { b.disabled = false; }), 800);
    }
  }
  q('#sr-refresh').onclick = triggerRescan;
  const qr = q('#sr-quick-refresh');
  if (qr) qr.onclick = triggerRescan;

  async function poll(force = false) {
    if (pollBusy || rescanPending) return;
    if (!force && document.hidden && currentTab !== 6) return;
    pollBusy = true;
    const seq = ++fetchSeq;
    try {
      const r = await fetch('/api/sr-suggestions', {cache: 'no-store'});
      if (r.ok) {
        const result = await r.json();
        if (seq === fetchSeq) {
          data = result;
          render();
        }
      }
    } catch {}
    finally { pollBusy = false; }
  }

  poll(true);
  const timer = setInterval(() => poll(false), 4000);
  addEventListener('pagehide', () => clearInterval(timer));
})();
