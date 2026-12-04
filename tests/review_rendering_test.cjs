const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(path.join(process.env.USERPROFILE,
  '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const root = path.resolve(__dirname, '..');
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  try {
    const page = await browser.newPage(), errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.addInitScript(() => {window.setInterval = () => 0; window.BroadcastChannel = undefined;});
    await page.route('**/*', async route => {
      const url = new URL(route.request().url());
      if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/ag/')) {
        const data = url.pathname === '/api/state' ? {accounts: [], running: false, connected: false}
          : url.pathname === '/api/research/datasets' ? [] : url.pathname === '/ag/status' ? null
          : {rows: [], sources: [], calendar: [], ai: {limits: {}}, instruments: []};
        return route.fulfill({json: data, headers: {'Access-Control-Allow-Origin': '*'}});
      }
      const local = path.join(root, 'src/tracker/dashboard', url.pathname === '/' ? 'index.html' : url.pathname.slice(1));
      if (fs.existsSync(local) && fs.statSync(local).isFile()) return route.fulfill({path: local});
      return route.abort();
    });
    await page.goto('http://127.0.0.1:8765/');
    await page.waitForFunction(() => !!window.AutoGuardLab && !!window.AutoGuardVisuals);
    const result = await page.evaluate(async () => {
      const payload = '<img src=x onerror="window.injected=true">';
      const account = {id: "account'quoted", login: 1234, server: 'Fixture', company: payload, currency: payload};
      const stats = {net: 0, trades: 0, win_rate: 0, max_dd_pct: 0};
      const originalFetch = window.fetch, originalLoad = load;
      let loads = 0;
      st = {accounts: [account]};
      window.fetch = async () => ({ok: true, json: async () => ({stats})});
      load = () => {loads++;};
      await compare();
      const row = document.querySelector('#cmp tr[data-account]');
      const comparisonSafe = !document.querySelector('#cmp img') && row.textContent.includes(payload) && !row.hasAttribute('onclick');
      row.querySelector('td').click();
      const selectionWorks = cur === account.id && loads === 1;
      st.accounts = []; row.click();
      const removedBlocked = loads === 1;
      window.fetch = originalFetch; load = originalLoad;
      const report = {
        dataset: {symbol: payload, timeframe: 'M1', source: payload, first: 1700000000, last: 1700001000},
        broker: {currency: payload}, account: {balance: 10000}, selected: {indicator: 'ema', fast: 5, slow: 20},
        execution_timeframe: 'M1', full: {journal: [], trades: 0}, walk_forward: [],
        validation_summary: {}, diagnostics: {by_side: {[payload]: {trades: 1, net: 0, expectancy_r: 0}}},
        experiment: {}, warnings: [payload]
      };
      window.dispatchEvent(new CustomEvent('lab:result', {detail: report}));
      const badges = document.createElement('div');
      AutoGuardUI.html(badges, side(payload) + why(payload));
      const badgesSafe = !badges.querySelector('img') && badges.textContent === payload + payload;
      const labSafe = !document.querySelector('#lab-evidence img') && document.querySelector('#lab-evidence').textContent.includes(payload);
      const notebookSafe = !document.querySelector('#lab-notebook img') && document.querySelector('#lab-notebook').textContent.includes(payload);
      return {badgesSafe, comparisonSafe, selectionWorks, removedBlocked, labSafe, notebookSafe, noExecution: !window.injected};
    });
    for (const [name, passed] of Object.entries(result)) {assert(passed, name); console.log('PASS ' + name);}
    assert.deepEqual(errors, []);
  } finally {await browser.close();}
})().catch(error => {console.error(error); process.exitCode = 1;});

