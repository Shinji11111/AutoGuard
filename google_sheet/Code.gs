// AutoGuard Tracker -> Google Sheets receiver. Paste into Extensions > Apps Script, set TOKEN, Deploy as Web app.
const TOKEN = 'CHANGE_ME_TO_A_LONG_RANDOM_TEXT';   // must match "sheets_token" in tracker/config.json

const DEFAULT_TOKEN = 'CHANGE_ME_TO_A_LONG_RANDOM_TEXT';
const out = o => ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
const fmt = t => typeof t === 'number' && Number.isFinite(t) ? Utilities.formatDate(new Date(t * 1000), 'UTC', 'yyyy-MM-dd HH:mm') : '';
const now = () => Utilities.formatDate(new Date(), 'UTC', 'yyyy-MM-dd HH:mm');
const txt = v => { v = String(v === null || v === undefined ? '' : v); return /^[=+\-@]/.test(v) ? "'" + v : v; };
const num = v => (v === null || v === undefined || (typeof v === 'number' && !Number.isFinite(v))) ? '' : v;
const neg = v => typeof v === 'number' && Number.isFinite(v) ? -v : '';
const accountType = a => typeof a.real === 'boolean' ? (a.real ? 'REAL' : 'DEMO') : '';
const HEAD = ['Login', 'Type', 'Broker', 'Ccy', 'Balance', 'Equity', 'Net profit', 'Trades', 'Win %', 'Profit factor', 'R:R', 'Max DD %', 'Algo trading', 'Last sync (UTC)', 'Open'];

function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    if (TOKEN === DEFAULT_TOKEN || String(TOKEN).length < 16)   // refuse to run with an unchanged or weak token
      return out({ ok: false, error: 'TOKEN not set: edit TOKEN at the top of Code.gs (16+ random characters), save and redeploy' });
    const p = JSON.parse(e.postData.contents);
    if (p.token !== TOKEN) return out({ ok: false, error: 'bad token' });
    const ss = SpreadsheetApp.getActive();
    if (p.action === 'live') live(ss, p.acct); else full(ss, p);
    return out({ ok: true });
  } catch (err) {
    return out({ ok: false, error: String(err) });
  } finally { lock.releaseLock(); }
}

function accSheet(ss) {
  let s = ss.getSheetByName('Accounts');
  if (!s) { s = ss.insertSheet('Accounts', 0); s.appendRow(HEAD); s.setFrozenRows(1); s.getRange(1, 1, 1, HEAD.length).setFontWeight('bold'); }
  return s;
}
function accountKey(a) {
  if (!/^(?:[a-f0-9]{24}|AG-[a-f0-9]{20})$/.test(a.account_key || '')) throw Error('Exact account key required; update the tracker');
  return a.account_key;
}
function rowOf(s, key) {
  s.getRange(1,16).setValue('Account identity');
  const v = s.getRange(1, 16, Math.max(s.getLastRow(), 1), 1).getValues();
  for (let i = 1; i < v.length; i++) if (String(v[i][0]) === key) return i + 1;
  return s.getLastRow() + 1;
}
function live(ss, a) {                       // light update: balance / equity / algo state only
  const s = accSheet(ss), r = rowOf(s, accountKey(a));
  if (r > s.getLastRow()) return;            // account not synced yet
  s.getRange(r, 5, 1, 2).setValues([[num(a.balance), num(a.equity)]]);
  s.getRange(r, 13, 1, 2).setValues([[typeof a.algo === 'boolean' ? (a.algo ? 'ON' : 'OFF') : '', now()]]);
}
function put(sh, r, c, title, head, rows) {  // small table; first column stored as text so "08:00" stays "08:00"
  sh.getRange(r, c).setValue(title).setFontWeight('bold');
  if (!rows.length) return;
  sh.getRange(r + 1, c, 1, head.length).setValues([head]).setFontWeight('bold');
  sh.getRange(r + 2, c, rows.length, 1).setNumberFormat('@');
  sh.getRange(r + 2, c, rows.length, head.length).setValues(rows.map(row => row.map(num)));
}
function chart(sh, type, title, r, c, rows, row, col, color) {
  if (!rows) return;
  sh.insertChart(sh.newChart().setChartType(type).addRange(sh.getRange(r + 2, c, rows, 2)).setNumHeaders(0)
    .setPosition(row, col, 0, 0).setOption('title', title).setOption('legend', { position: 'none' })
    .setOption('width', 500).setOption('height', 300).setOption('colors', [color]).build());
}

function full(ss, p) {
  const a = p.acct, s = p.stats, sh = ss.getSheetByName('A_' + accountKey(a)) || ss.insertSheet('A_' + accountKey(a));
  const tj = ss.getSheetByName('T_' + accountKey(a)) || ss.insertSheet('T_' + accountKey(a));
  sh.clear(); tj.clear(); sh.getCharts().forEach(c => sh.removeChart(c));

  const k = [['Account', a.login + ' · ' + accountType(a) + ' · ' + (a.company || '')], ['Currency', a.currency],
    ['Net profit', s.net], ['Return %', num(s.return_pct)], ['Trades', s.trades], ['Wins', s.wins], ['Losses', s.losses], ['Win rate %', s.win_rate],
    ['Profit factor', num(s.pf)], ['Realized R:R (avg win / avg loss)', num(s.payoff)], ['Planned R:R (SL/TP)', num(s.planned_rr)],
    ['Break-even win rate %', num(s.breakeven_wr)], ['Gross profit', s.gross_profit], ['Gross loss (deficit)', neg(s.gross_loss)],
    ['Expectancy per trade', s.expectancy], ['Max drawdown', neg(s.max_dd)], ['Max drawdown % (closed trades)', neg(s.max_dd_pct)], ['Worst floating loss (tracked)', num(s.max_float)], ['Worst floating loss % (tracked)', num(s.max_float_pct)], ['Current drawdown %', s.cur_dd_pct],
    ['Worst losing streak', s.loss_streak], ['Losing streak cost', s.loss_streak_cost], ['Best / worst trade', num(s.best) + ' / ' + num(s.worst)], ['Avg hold (min)', s.avg_hold_min]];
  sh.getRange(1, 1).setValue('AutoGuard Tracker · ' + a.login).setFontSize(14).setFontWeight('bold');
  sh.getRange(3, 1, k.length, 2).setValues(k.map(row => row.map(num))); sh.getRange(3, 1, k.length, 1).setFontWeight('bold');
  sh.setColumnWidth(1, 230); sh.setColumnWidth(2, 190);
  const ir = 3 + k.length + 1;
  sh.getRange(ir, 1).setValue('What the trades say: which instrument / when / why').setFontWeight('bold');
  p.insights.forEach((t, i) => { sh.getRange(ir + 1 + i, 1, 1, 5).merge().setValue(t).setWrap(true); sh.setRowHeight(ir + 1 + i, 40); });

  const T = 40;                                            // tables live from row 40 down, charts float above them
  const tab = g => g.map(x => [x.k, x.net, x.n, x.win]), H = ['Key', 'Net', 'Trades', 'Win %'];
  put(sh, T, 1, 'By instrument', H, tab(p.symbols)); put(sh, T, 6, 'By entry hour (broker time)', H, tab(p.hours));
  put(sh, T, 11, 'By entry weekday', H, tab(p.dows)); put(sh, T, 16, 'By source (EA / phone / desktop)', H, tab(p.origins));
  put(sh, T, 21, 'By how it closed', H, tab(p.closers));
  put(sh, T, 26, 'Daily P/L', ['Day', 'P/L', 'Trades'], p.daily);
  put(sh, T, 31, 'Growth curve', ['When', 'Net P/L', 'Drawdown %'], p.curve.map(c => [fmt(c[0]), c[1], c[4]]));
  const n = { sym: p.symbols.length, hr: p.hours.length, day: p.daily.length, cur: p.curve.length };
  chart(sh, Charts.ChartType.LINE, 'Growth (net P/L)', T, 31, n.cur, 3, 7, '#1a73e8');
  if(n.cur) sh.insertChart(sh.newChart().setChartType(Charts.ChartType.AREA)                       // drawdown uses columns 31 + 33
    .addRange(sh.getRange(T + 2, 31, n.cur, 1)).addRange(sh.getRange(T + 2, 33, n.cur, 1)).setNumHeaders(0).setPosition(3, 12, 0, 0)
    .setOption('title', 'Drawdown from peak (%)').setOption('legend', { position: 'none' }).setOption('width', 500).setOption('height', 300)
    .setOption('colors', ['#d93025']).build());
  chart(sh, Charts.ChartType.COLUMN, 'Daily P/L', T, 26, n.day, 3, 17, '#188038');
  chart(sh, Charts.ChartType.COLUMN, 'Net by entry hour', T, 6, n.hr, 19, 7, '#f9ab00');
  chart(sh, Charts.ChartType.BAR, 'Net by instrument', T, 1, n.sym, 19, 12, '#673ab7');

  const jh = ['Closed', 'Opened', 'Symbol', 'Side', 'Lots', 'Entry', 'Exit', 'Net', 'R', 'Planned R:R', 'Held (min)', 'Source', 'Closed by', 'Comment'];
  tj.getRange(1, 1, 1, jh.length).setValues([jh]).setFontWeight('bold'); tj.setFrozenRows(1);
  if (p.trades.length) tj.getRange(2, 1, p.trades.length, jh.length).setValues(p.trades.map(t => [fmt(t.close), fmt(t.open), txt(t.symbol), t.side, t.vol,
    num(t.entry), t.exit, t.net, t.risk ? num(Math.round(t.net / t.risk * 100) / 100) : '', num(t.planned_rr), num(Math.round((t.close - t.open) / 6) / 10),
    t.origin || '', t.reason, txt(t.comment)].map(num)));

  const as = accSheet(ss), r = rowOf(as, accountKey(a));
  as.getRange(r,16).setValue(accountKey(a));
  as.getRange(r, 1, 1, 15).setValues([[a.login, accountType(a), a.company || '', a.currency, num(a.balance), num(a.equity), s.net, s.trades, s.win_rate,
    num(s.pf), num(s.payoff), neg(s.max_dd_pct), p.algo === null || p.algo === undefined ? '' : (p.algo ? 'ON' : 'OFF'), now(),
    '=HYPERLINK("#gid=' + sh.getSheetId() + '","open dashboard")'].map(num)]);
}
