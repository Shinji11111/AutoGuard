const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const controls = new Map();
function control(id) {
  if (!controls.has(id)) controls.set(id, {value: '', innerHTML: '', textContent: '', childNodes: [],
    setAttribute() {}, removeAttribute() {}, addEventListener(name, callback) { this[name] = callback; }});
  return controls.get(id);
}
const host = {querySelector: control};
const requests = [];
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/tracker/dashboard/sizing.js'), 'utf8'), {
  AutoGuardUI: {html(element, markup) {element.innerHTML=markup;}},
  document: {createElement: () => host, querySelector: () => ({insertAdjacentElement() {}})},
  localStorage: {getItem: () => '', setItem() {}},
  setInterval() {},
  fetch(url) { return new Promise(resolve => requests.push({url, resolve})); },
});
const turn = () => new Promise(resolve => setImmediate(resolve));
const response = login => ({json: async () => ({login, balance: 10000, budget: 100, currency: 'USD', ts: 1, rows: []})});
(async () => {
  assert.equal(requests.length, 1);
  control('#sizing-timeframe').value = 'M15';
  control('#sizing-timeframe').change();
  control('#sizing-timeframe').value = 'H4';
  control('#sizing-timeframe').change();
  requests[0].resolve(response('old'));
  await turn();
  assert.equal(requests.length, 2);
  assert.match(requests[1].url, /timeframe=H4/);
  assert.doesNotMatch(control('#sizing-account').textContent, /old/);
  requests[1].resolve(response('current'));
  await turn();
  assert.match(control('#sizing-account').textContent, /Account current/);
  console.log('PASS planner ignores stale responses and fetches the latest selection');
})().catch(error => { console.error(error); process.exitCode = 1; });
