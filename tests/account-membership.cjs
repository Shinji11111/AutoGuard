const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('src/tracker/dashboard/index.html','utf8');
const source=html.match(/function visibleAccounts\(accounts,roster\)\{[\s\S]*?\n\}/)[0];
const ctx={};vm.createContext(ctx);vm.runInContext(source,ctx);
const history=[{login:1111,server:'Broker-A'},{login:2222,server:'Broker-A'},{login:1111,server:'Broker-B'}];
const current=[{login:'1111',server:'Broker-A'}];
assert.equal(JSON.stringify(ctx.visibleAccounts(history,current)),JSON.stringify([history[0]]));
assert.equal(ctx.visibleAccounts(history,[]).length,0);
assert.equal(ctx.visibleAccounts(history,null).length,0);
assert.equal(history.length,3);
assert.equal(ctx.visibleAccounts(history,[...current,{login:2222,server:'Broker-A'}]).length,2);
assert.equal(ctx.visibleAccounts(history,current).length,1);
assert.match(html,/if\(!ac\.some\(a=>a\.id===cur\)\)/);
assert.match(html,/seen='';A=null;calM=null/);
// Parse the entire inline dashboard script, including the edited async poll.
for(const match of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g))new vm.Script(match[1]);
console.log('PASS 9 dashboard membership checks: exact identity, removal, empty/offline roster, history preservation, re-add, selection reset and script syntax');
