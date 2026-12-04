/* global Chart -- provided by the dashboard/console host before this script loads. */
/* Presentation only. No trade actions, account mutation, or remote resources. */
(() => {
  'use strict';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const finePointer = matchMedia('(hover: hover) and (pointer: fine)');
  const header = document.querySelector('.bar');
  const contours = header.querySelector('.studio-network');
  const context = contours.getContext('2d');
  let contourFrame = 0, lastContour = 0, contourWidth = 0, contourHeight = 0, contourInk;
  const toggle = document.createElement('button');
  toggle.className = 'effects-toggle';
  toggle.type = 'button';
  header.querySelector('.bar-actions').append(toggle);
  let enabled = true;
  try { enabled = localStorage.getItem('autoguard-visual-effects') !== 'off'; } catch {
    // Use the default when storage is unavailable.
  }
  let litCard = null, hoverFrame = 0, pointer;

  function resizeContours() {
    const {width, height} = header.getBoundingClientRect();
    const scale = Math.min(devicePixelRatio || 1, 1.5);
    contourWidth = width;
    contourHeight = height;
    contours.width = Math.round(width * scale);
    contours.height = Math.round(height * scale);
    context.setTransform(scale, 0, 0, scale, 0, 0);
    contourInk = context.createLinearGradient(width * .25, 0, width, 0);
    contourInk.addColorStop(0, 'rgba(215,180,105,0)');
    contourInk.addColorStop(.65, 'rgba(215,180,105,.27)');
    contourInk.addColorStop(1, 'rgba(229,203,144,.10)');
  }

  function renderContours(time) {
    contourFrame = requestAnimationFrame(renderContours);
    if (time - lastContour < 1000 / 24) return;
    lastContour = time;
    const w = contourWidth, h = contourHeight;
    const drift = Math.sin(time / 3600), swell = Math.cos(time / 5300);
    const count = w < 600 ? 13 : 24;
    context.clearRect(0, 0, w, h);
    context.strokeStyle = contourInk;
    context.lineWidth = .8;
    for (let i = 0; i < count; i++) {
      const offset = i / (count - 1) - .5;
      context.beginPath();
      context.moveTo(w * .24, h * (.84 + offset * .64));
      context.bezierCurveTo(w * .46, h * (1.15 + offset * .55 + drift * .07),
        w * .54, h * (.06 + offset * .17 + swell * .09), w * .66, h * (.32 + offset * .28));
      context.bezierCurveTo(w * (.79 + offset * .05), h * (.92 + offset * .86 + drift * .11),
        w * .88, h * (.57 + offset * .62 + swell * .06), w * 1.04, h * (-.18 + offset * .8));
      context.stroke();
    }
  }

  function syncContours() {
    cancelAnimationFrame(contourFrame);
    if (!context) return;
    if (enabled && !reduced.matches && !document.hidden) {
      resizeContours();
      contourFrame = requestAnimationFrame(renderContours);
    }
  }

  function clearHover() {
    cancelAnimationFrame(hoverFrame);
    hoverFrame = 0;
    litCard?.classList.remove('is-lit');
    litCard = null;
  }

  function lightCard() {
    hoverFrame = 0;
    const {target, clientX, clientY} = pointer;
    const card = target.closest('.session-card, .panel');
    if (card !== litCard) {
      clearHover();
      litCard = card;
    }
    if (card) {
      const rect = card.getBoundingClientRect();
      card.style.setProperty('--glow-x', `${clientX - rect.left}px`);
      card.style.setProperty('--glow-y', `${clientY - rect.top}px`);
      card.classList.add('is-lit');
    }
  }

  function applyEffects() {
    const on = enabled && !reduced.matches;
    document.body.classList.toggle('effects-off', !on);
    toggle.textContent = reduced.matches ? 'Reduced motion' : on ? 'Effects on' : 'Effects off';
    toggle.setAttribute('aria-pressed', String(on));
    toggle.disabled = reduced.matches;
    toggle.title = reduced.matches ? 'Motion follows your system preference' : 'Toggle contour animation, hover lighting, and chart transitions';
    if (!on) clearHover();
    syncContours();
  }
  toggle.onclick = () => {
    enabled = !enabled;
    try { localStorage.setItem('autoguard-visual-effects', enabled ? 'on' : 'off'); } catch {
      // The setting can still change for this page.
    }
    applyEffects();
  };
  reduced.addEventListener('change', applyEffects);
  if (context) new ResizeObserver(() => {
    if (enabled && !reduced.matches && !document.hidden) resizeContours();
  }).observe(header);
  document.addEventListener('pointermove', event => {
    if (!enabled || reduced.matches || !finePointer.matches || event.pointerType === 'touch') return;
    pointer = event;
    if (!hoverFrame) hoverFrame = requestAnimationFrame(lightCard);
  }, {passive:true});
  document.documentElement.addEventListener('pointerleave', clearHover);
  window.addEventListener('blur', clearHover);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearHover();
    syncContours();
  });
  applyEffects();
})();

(() => {
  'use strict';
  const q = s => document.querySelector(s);
  // Session context follows the account's own trading metrics.
  q('#tiles').after(q('.market-sessions'));
  q('.performance-panel .hd').insertAdjacentHTML('afterend','<div class="chart-toolbar"><div class="chart-view" aria-label="Performance chart view"><button type="button" data-view="curve" aria-pressed="true">Cumulative curve</button><button type="button" data-view="trades" aria-pressed="false">Trade P/L</button></div></div>');
  let mode = 'curve';
  q('.chart-view').onclick = event => {
    const button = event.target.closest('button[data-view]');if(!button)return;
    mode = button.dataset.view;
    q('.chart-view').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===mode)));
    window.draw();
  };
  // Shared inspection guide; chart values and trade-history calculations stay intact.
  Chart.register({id:'studioCrosshair',afterDatasetsDraw(chart) {
    if (!['c1','c2','c5','c6'].includes(chart.canvas.id)) return;
    const point = chart.getActiveElements()[0], area = chart.chartArea;
    if(!area)return;
    const {ctx}=chart;
    if(chart.canvas.id==='c1'&&chart.config.type==='line'){
      const points=chart.getDatasetMeta(0).data,last=points[points.length-1];
      if(last){ctx.save();ctx.fillStyle=chart.data.datasets[0].borderColor;ctx.beginPath();ctx.arc(last.x,last.y,4,0,Math.PI*2);ctx.fill();ctx.strokeStyle='#f3fffc';ctx.lineWidth=1.5;ctx.stroke();ctx.restore();}
    }
    if (!point) return;
    const x = point.element.x,y=point.element.y;
    ctx.save();ctx.beginPath();ctx.setLineDash([4,5]);ctx.strokeStyle='#d5d7dca0';ctx.lineWidth=1;
    ctx.moveTo(x,area.top);ctx.lineTo(x,area.bottom);ctx.moveTo(area.left,y);ctx.lineTo(area.right,y);ctx.stroke();ctx.restore();
  }});
  const readout = document.createElement('span');
  readout.className = 'studio-reader';
  readout.setAttribute('role','status');
  readout.setAttribute('aria-live','polite');
  q('.performance-panel').append(readout);
  const titles = {c1:'Cumulative net profit and loss',c2:'Drawdown from peak',c5:'Profit by weekday',c6:'Profit by hour'};
  Object.entries(titles).forEach(([id,title]) => {
    const canvas = document.getElementById(id);
    canvas.tabIndex = 0;
    canvas.setAttribute('role','img');
    canvas.setAttribute('aria-label',title+'. Use left and right arrow keys to inspect values; Home and End to jump; Escape to clear.');
    let index = -1;
    canvas.addEventListener('keydown',event => {
      if (!['ArrowLeft','ArrowRight','Home','End','Escape'].includes(event.key)) return;
      const chart = Chart.getChart(canvas), count = chart?.data.labels?.length || 0;
      if (!chart || !count) return;
      event.preventDefault();
      if (event.key === 'Escape') { chart.setActiveElements([]);chart.tooltip.setActiveElements([],{x:0,y:0});readout.textContent='';chart.update('none');return; }
      index = event.key === 'Home' ? 0 : event.key === 'End' ? count-1 : Math.min(count-1,Math.max(0,index+(event.key === 'ArrowRight' ? 1 : -1)));
      const items = [{datasetIndex:0,index}], point = chart.getDatasetMeta(0).data[index];
      if (!point) return;
      chart.setActiveElements(items);chart.tooltip.setActiveElements(items,{x:point.x,y:point.y});chart.update('none');
      const tooltip = chart.tooltip;
      readout.textContent = title+': '+(tooltip.title || []).join(' ')+', '+(tooltip.body || []).flatMap(x=>x.lines).join(' ');
    });
    canvas.addEventListener('blur',() => {
      const chart = Chart.getChart(canvas);
      if (chart) { chart.setActiveElements([]);chart.tooltip.setActiveElements([],{x:0,y:0});chart.update('none'); }
    });
  });
  window.AutoGuardVisuals = {
    get mode(){return mode;},
    clear() {
      q('#performance-total').textContent = '—';
      q('#performance-total').className = '';
      q('#performance-detail').textContent = '';
      q('#performance-currency').textContent = 'Net P/L';
      for (const id of ['outcome-rate', 'outcome-wins', 'outcome-losses', 'outcome-be']) {
        q('#'+id).textContent = '—';
      }
      const ring = q('.outcome-ring');
      ring.classList.remove('has-trades');
      ring.style.removeProperty('--won');
      ring.style.removeProperty('--decided');
    },
    refresh(account, cents) {
      const s = account.stats, unit = cents ? 'USD' : account.meta.currency || '';
      const money = v => (cents ? v/100 : v).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
      q('#performance-total').textContent = (s.net > 0 ? '+' : '')+money(s.net);
      q('#performance-total').className = s.net > 0 ? 'g' : s.net < 0 ? 'r' : '';
      q('#performance-detail').textContent = unit+' · '+s.trades+' closed trades';
      q('#performance-period').textContent = q('#rg button.on')?.textContent || 'All time';
      q('#performance-currency').textContent = 'Net P/L · '+unit;
      q('.chart-caption span:last-child').textContent = mode==='trades' ? 'Latest '+account.trades.length+' trades · hover or use arrow keys' : 'Hover or use arrow keys';
      q('#outcome-rate').textContent = s.trades ? `${s.win_rate}%` : '—';
      q('#outcome-wins').textContent = s.wins;
      q('#outcome-losses').textContent = s.losses;
      q('#outcome-be').textContent = s.be;
      const ring = q('.outcome-ring');
      ring.classList.toggle('has-trades', s.trades > 0);
      ring.style.setProperty('--won', `${s.trades ? s.wins / s.trades * 100 : 0}%`);
      ring.style.setProperty('--decided', `${s.trades ? (s.wins + s.losses) / s.trades * 100 : 0}%`);
    }
  };
})();
