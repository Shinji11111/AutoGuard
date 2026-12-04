const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const nodes = new Map();
const node = selector => {
  if (!nodes.has(selector)) nodes.set(selector, {value:'',innerHTML:'',textContent:'',insertAdjacentHTML(position,html){if(position==='beforeend')this.innerHTML+=html;},after(){},closest(){return this;}});
  return nodes.get(selector);
};
const context = {document:{querySelector:node,querySelectorAll:()=>[]},window:{},URL,Date,
  AutoGuardUI:{html(element,html){element.innerHTML=html;}},
  setInterval(){},fetch:()=>new Promise(()=>{})};
vm.runInNewContext(fs.readFileSync('src/tracker/dashboard/news.js','utf8'),context);
const update = ai => context.window.AutoGuardNews.update({ai,sources:[],calendar:[]});
const base={requests_today:50,daily_budget:50,role_requests:{critic:2},limits:{reached:true,
  reason:'AutoGuard daily safety budget exhausted',remaining:0,reset_at:Date.now()/1000+3600,
  routes:{critic:['Nemotron','Dots']},account:{status:'verified',checked_at:Date.now()/1000,
  free_requests:{used:50,limit:50,remaining:0}}}};
update(base);
assert.match(node('#ai-capacity').innerHTML,/AI limit reached/);
assert.match(node('#ai-capacity').innerHTML,/role="alert"/);
assert.match(node('#ai-capacity').innerHTML,/Nemotron → Dots/);
assert.match(node('#ai-capacity').innerHTML,/2 attempts today/);
update({...base,limits:{...base.limits,reached:false,reason:'',account:{status:'unavailable'}}});
assert.doesNotMatch(node('#ai-capacity').innerHTML,/AI limit reached/);
assert.match(node('#ai-capacity').innerHTML,/remaining capacity unavailable/);
update({...base,status:'OpenRouter HTTP 429',next_attempt:Date.now()/1000+60,
  limits:{...base.limits,reached:false,reason:'<script>secret</script>'}});
assert.match(node('#ai-capacity').innerHTML,/AI temporarily unavailable/);
assert.doesNotMatch(node('#ai-capacity').innerHTML,/<script>/);
assert.match(node('#ai-capacity').innerHTML,/&lt;script&gt;/);
update({...base,limits:{...base.limits,reached:false,accounts:[
  {label:'Account 1',available:false,remaining:0,capacity:{status:'verified',free_requests:{used:50,limit:50}}},
  {label:'Account 2',available:true,remaining:43,capacity:{status:'verified',free_requests:{used:7,limit:50}}}
]}});
assert.match(node('#ai-capacity').innerHTML,/Configured OpenRouter accounts \(2\)/);
assert.match(node('#ai-capacity').innerHTML,/Account 2/);
assert.match(node('#ai-capacity').innerHTML,/43 estimated remaining/);
assert.match(node('#ai-capacity').innerHTML,/local 50-attempt safety budget is shared/);
assert.match(node('#ai-capacity').innerHTML,/allowances are not added together/);
update({...base,limits:{...base.limits,reached:false,accounts:[
  {label:'Key 1',available:false,quota_fresh:false,error:'OpenRouter HTTP 401',
   capacity:{status:'unavailable',credit_remaining:0,credit_reset:'daily'}}
]}});
assert.match(node('#ai-capacity').innerHTML,/quota unverified or stale/);
assert.match(node('#ai-capacity').innerHTML,/OpenRouter HTTP 401/);
assert.match(node('#ai-capacity').innerHTML,/key credit cap remaining \$0/);
console.log('AI capacity dashboard: exhaustion, recovery, throttling, routes and escaping passed');
