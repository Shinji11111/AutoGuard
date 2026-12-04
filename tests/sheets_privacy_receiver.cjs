const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const cells=[];
function range(){return new Proxy({}, {get:(_,key)=> key==='getValues'?()=>[['Account identity'],['AG-0123456789abcdef0123']]: (...args)=>{
  if(key==='setValues') for(const row of args[0]) for(const value of row){assert.notEqual(value,undefined);assert.ok(typeof value!=='number'||Number.isFinite(value));cells.push(value);}
  return range();
}});}
const sheet={getRange(r,c,rows){assert.ok(rows===undefined||rows>0);return range();},getLastRow:()=>2,
  getCharts:()=>[],clear(){},setColumnWidth(){},setFrozenRows(){},getSheetId:()=>1,
  insertChart(){throw Error('Empty withheld series must not generate chart');}};
const context={Utilities:{formatDate:()=> 'date'},Charts:{ChartType:{}},console};
vm.createContext(context);vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../google_sheet/Code.gs'),'utf8'),context);
const payload={acct:{login:'AG-example',account_key:'AG-0123456789abcdef0123'},stats:{},trades:[{symbol:'EURUSD'}]};
for(const name of ['insights','symbols','hours','dows','origins','closers','daily','curve'])payload[name]=[];
context.full({getSheetByName:()=>sheet},payload);
context.live({getSheetByName:()=>sheet},payload.acct);
assert.ok(!cells.includes('DEMO')&&!cells.includes('OFF'),'Withheld type/permission must remain unknown');
assert.ok(!cells.some(v=>String(v).includes('undefined')));
console.log('PASS redacted receiver fields, missing dates, empty curves and unknown account/permission states');
