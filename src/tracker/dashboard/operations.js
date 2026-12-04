/* global AutoGuardUI -- provided by the dashboard/console host before this script loads. */
/* Local operational tools. These requests never call an AI provider or submit orders. */
(() => {
  const parent=document.querySelector('#p3');if(!parent)return;
  const panel=document.createElement('section');panel.className='panel';panel.id='operational-tools';
  AutoGuardUI.html(panel,`<div class="hd"><h2>Rule verification & export privacy</h2></div>
    <p class="s" id="rule-version">Loading current rule contract…</p>
    <details><summary>Current live rulebook</summary><pre id="rule-contract" style="white-space:pre-wrap"></pre></details>
    <p>Replay a recorded event file locally to check lifecycle accounting, cost-aware sizing and protection candidates. No orders are sent. OHLC ordering is marked uncertain.</p>
    <label>Live-rule event file <input type="file" id="live-replay-file" accept=".json,application/json"></label>
    <button class="btn" id="live-replay-run">Replay events</button>
    <p>Measure confirmed structure against completed price candles separately from account performance.</p>
    <label>Completed candles and zones <input type="file" id="structure-file" accept=".json,application/json"></label>
    <button class="btn" id="structure-run">Measure structure</button>
    <details><summary>Local verification result</summary><pre id="local-result" style="white-space:pre-wrap" aria-live="polite"></pre></details>
    <hr><h3>Google Sheets privacy</h3><p>These choices apply before the next configured export. Existing data already sent to Sheets is not removed.</p>
    <label>Trade export <select class="in" id="privacy-trades" disabled aria-label="Trade export"><option value="all">All trade fields</option><option value="selected">Selected trade fields</option><option value="none">No trade fields</option></select></label>
    <label>Selected trade fields (comma-separated) <input class="in" id="privacy-fields" disabled aria-label="Trade fields to include"></label>
    <label>Fields to redact everywhere <input class="in" id="privacy-redact" value="comment" aria-label="Fields to redact"></label>
    <label><input type="checkbox" id="privacy-alias"> Replace account login with a stable alias</label>
    <button class="btn" id="privacy-save" disabled>Save export privacy</button>
    <p id="privacy-status" class="s" aria-live="polite"></p>`);
  parent.append(panel);
  const q=selector=>panel.querySelector(selector);
  async function post(path,value){const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-AutoGuard':'1'},body:JSON.stringify(value)});const data=await response.json();if(!response.ok||data.error)throw Error(data.error||'Request failed');return data;}
  async function fileRun(fileId,path){try{const file=q(fileId).files[0];if(!file)throw Error('Choose a JSON file first.');if(file.size>10_000_000)throw Error('Use a file smaller than 10 MB.');const result=await post(path,JSON.parse(await file.text()));q('#local-result').textContent=JSON.stringify(result,null,2);q('#local-result').parentElement.open=true;}catch(error){q('#local-result').textContent=error.message;q('#local-result').parentElement.open=true;}}
  q('#live-replay-run').onclick=()=>fileRun('#live-replay-file','/api/live-replay');
  q('#structure-run').onclick=()=>fileRun('#structure-file','/api/structure-outcomes');
  let selection={},privacyLoaded=false,privacySaving=false;
  q('#privacy-trades').onchange=()=>{q('#privacy-fields').disabled=q('#privacy-trades').value!=='selected';};
  fetch('/api/sheets-privacy').then(async r=>{if(!r.ok)throw Error('Privacy unavailable');return r.json();}).then(p=>{
    if(!p||!p.sheets_export_fields||typeof p.sheets_export_fields!=='object'||Array.isArray(p.sheets_export_fields)||!Object.values(p.sheets_export_fields).every(fields=>Array.isArray(fields)&&fields.every(field=>typeof field==='string'))||!Array.isArray(p.sheets_redact_fields)||typeof p.sheets_pseudonymize_account!=='boolean')throw Error('Invalid privacy response');
    selection=p.sheets_export_fields;
    const fields=selection.trades;
    q('#privacy-trades').value=fields===undefined?'all':fields.length?'selected':'none';
    q('#privacy-fields').value=(fields||[]).join(',');
    q('#privacy-trades').disabled=false;q('#privacy-trades').onchange();
    q('#privacy-redact').value=p.sheets_redact_fields.join(',');q('#privacy-alias').checked=p.sheets_pseudonymize_account;
    privacyLoaded=true;q('#privacy-save').disabled=false;
  }).catch(()=>{q('#privacy-status').textContent='Privacy preferences unavailable. Reload after the tracker is ready; saving stays disabled to preserve your settings.';});
  q('#privacy-save').onclick=async()=>{
    if(!privacyLoaded||privacySaving)return;
    privacySaving=true;q('#privacy-save').disabled=true;
    try{
      const split=value=>value.split(',').map(x=>x.trim()).filter(Boolean);
      const fields=split(q('#privacy-fields').value),mode=q('#privacy-trades').value,next={...selection};
      if(mode==='selected'){if(!fields.length)throw Error('Enter selected trade fields or choose No trade fields.');next.trades=fields;}
      else if(mode==='none')next.trades=[];
      else if(mode==='all')delete next.trades;
      else throw Error('Choose a trade export setting.');
      await post('/api/sheets-privacy',{sheets_export_fields:next,sheets_redact_fields:split(q('#privacy-redact').value),sheets_pseudonymize_account:q('#privacy-alias').checked});
      selection=next;q('#privacy-status').textContent='Saved. Configured Sheets sync will apply these choices on its next export.';
    }catch(error){q('#privacy-status').textContent=error.message;}
    finally{privacySaving=false;q('#privacy-save').disabled=false;}
  };
  fetch('/api/live-rules').then(r=>{if(!r.ok)throw Error('Rule contract request failed');return r.json();}).then(spec=>{if(!spec.build_id||!spec.rules_version||!spec.protocol_version)throw Error('Incomplete rule contract');q('#rule-version').textContent=`Build ${spec.build_id} · rules ${spec.rules_version} · protocol ${spec.protocol_version}. Local monitoring cannot alert while this computer is offline.`;q('#rule-contract').textContent=JSON.stringify(spec,null,2);}).catch(()=>{q('#rule-version').textContent='Current rule contract unavailable; restart the tracker after installing the update.';});
})();
