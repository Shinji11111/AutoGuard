const {test}=require('node:test');
const assert=require('node:assert/strict');
const {heikinAshi}=require('../src/tracker/dashboard/chart-style.js');
test('Heikin Ashi uses averaged values without changing broker candles',()=>{
  const bars=[{time:1,open:10,high:16,low:8,close:14},{time:2,open:18,high:22,low:17,close:20}];
  const original=JSON.stringify(bars);
  assert.deepEqual(heikinAshi(bars),[
    {time:1,open:12,high:16,low:8,close:12},
    {time:2,open:12,high:22,low:12,close:19.25}
  ]);
  assert.equal(JSON.stringify(bars),original);
  assert.deepEqual(heikinAshi(bars.slice(0,1)),heikinAshi(bars).slice(0,1));
  assert.deepEqual(heikinAshi([]),[]);
});
