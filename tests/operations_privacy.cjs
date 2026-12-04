const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../src/tracker/dashboard/operations.js'), 'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));

function fixture() {
  const controls = new Map(), requests = [];
  const q = id => {
    if (!controls.has(id)) controls.set(id, {value: '', checked: false, disabled: true, textContent: ''});
    return controls.get(id);
  };
  const panel = {querySelector: q};
  vm.runInNewContext(source, {
    AutoGuardUI: {html() {}},
    document: {querySelector: () => ({append() {}}), createElement: () => panel},
    fetch(url, options) {return new Promise(resolve => requests.push({url, options, resolve}));},
  });
  const load = async (selection, ok = true) => {
    requests[0].resolve({ok, json: async () => ({sheets_export_fields: selection,
      sheets_redact_fields: ['comment'], sheets_pseudonymize_account: true})});
    await flush();
  };
  const save = async () => {
    const pending = q('#privacy-save').onclick();
    await flush();
    const request = requests.at(-1);
    assert.ok(request.options, 'Save must post settings');
    request.resolve({ok: true, json: async () => ({ok: true})});
    await pending;
    return JSON.parse(request.options.body);
  };
  return {q, requests, load, save};
}

(async () => {
  let f = fixture();
  await f.q('#privacy-save').onclick();
  assert.equal(f.requests.length, 2, 'Saving before load cannot overwrite existing preferences');
  await f.load({trades: [], acct: ['balance'], stats: ['net']});
  assert.equal(f.q('#privacy-trades').value, 'none');
  assert.ok(f.q('#privacy-fields').disabled);
  f.q('#privacy-redact').value = 'comment,name';
  let payload = await f.save();
  assert.deepEqual(payload.sheets_export_fields, {trades: [], acct: ['balance'], stats: ['net']});
  assert.deepEqual(payload.sheets_redact_fields, ['comment', 'name']);
  f.q('#privacy-trades').value = 'all';
  payload = await f.save();
  assert.deepEqual(payload.sheets_export_fields, {acct: ['balance'], stats: ['net']});

  f = fixture();await f.load({trades: ['symbol', 'net']});
  assert.equal(f.q('#privacy-trades').value, 'selected');
  assert.equal(f.q('#privacy-fields').value, 'symbol,net');
  f.q('#privacy-fields').value = '';
  await f.q('#privacy-save').onclick();
  assert.equal(f.requests.length, 2, 'Blank selection cannot silently broaden export');
  assert.match(f.q('#privacy-status').textContent, /Enter selected trade fields/);
  f.q('#privacy-fields').value = 'net';
  payload = await f.save();assert.deepEqual(payload.sheets_export_fields.trades, ['net']);

  f = fixture();await f.load({}, false);
  assert.ok(f.q('#privacy-save').disabled);
  await f.q('#privacy-save').onclick();assert.equal(f.requests.length, 2);
  f = fixture();await f.load({trades: 'invalid'});
  assert.ok(f.q('#privacy-save').disabled);
  console.log('PASS privacy round-trip: no fields, selected fields, all fields, unrelated sections, delayed/failed loads');
})().catch(error => {console.error(error);process.exitCode = 1;});
