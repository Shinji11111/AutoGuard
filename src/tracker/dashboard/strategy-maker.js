/* global Chart */
(() => {
  'use strict';
  const lab = window.AutoGuardLab;
  const panel = document.querySelector('#maker-template').content.firstElementChild.cloneNode(true);
  const q = selector => panel.querySelector(selector);
  document.querySelector('#p4 .lab-output').append(panel);
  const form = q('form');
  const field = name => form.elements.namedItem(name);
  const api = (action,body) => lab.api('/api/research/strategy/'+action,body);
  const status = message => { q('[data-status]').textContent=message; };
  const format = (v,digits=2) => v==null?'Unavailable':Number(v).toLocaleString(undefined,{maximumFractionDigits:digits});
  const when = seconds => new Date(seconds*1000).toISOString().slice(0,16).replace('T',' ')+' UTC';
  let id, data, chart, loading=false, entered=false;
  function append(parent,tag,text) {
    const el = document.createElement(tag);
    el.textContent = text;
    parent.append(el);
    return el;
  }
  function list(parent,items) {
    const ul=append(parent,'ul','');
    items.forEach(item=>append(ul,'li',item));
  }
  function pairs(parent,values) {
    for (const [key,value] of Object.entries(values)) {
      append(parent,'dt',key.replaceAll('_',' '));
      append(parent,'dd',Array.isArray(value)?value.join(' · ')||'None supplied':String(value));
    }
  }
  function lock(on) {
    loading=on;
    q('fieldset').disabled=on;
    q('[data-retry]').disabled=on;
    q('[data-backtest]').disabled=on||!data?.ai?.rules;
    panel.querySelectorAll('[data-fee],[data-slippage],[data-train]').forEach(el=>{el.disabled=on;});
  }
  function draw(result) {
    data=result;
    const r=data.report, feed=q('[data-feed]'),scores=q('[data-scores]'),levels=q('[data-levels]');
    const bias=r.confluence.overall_bias;
    q('[data-results]').hidden=false;
    q('[data-title]').textContent=r.meta.symbol+' · '+r.meta.primary_timeframe;
    const quality=r.meta.data_quality[r.meta.primary_timeframe];
    q('[data-asof]').textContent='Latest close '+when(quality.last_closed_at)+' · '+quality.count+' primary candles · '+r.meta.timeframes_used.join(' / ');
    q('[data-bias]').textContent=format(bias)+' / 100';
    const gauge=q('.maker-gauge');
    gauge.hidden=bias==null;
    gauge.setAttribute('aria-valuenow',bias??0);
    gauge.style.setProperty('--bias-position',((100+(bias??0))/2)+'%');
    q('[data-confidence]').textContent='Agreement confidence '+format(100*r.confluence.confidence)+'% · '+r.market_snapshot.regime;
    scores.replaceChildren();
    pairs(scores,Object.fromEntries(Object.entries(r.confluence.category_scores).map(([k,v])=>[k,format(v)])));
    levels.replaceChildren();
    const distinct=[];
    for(const level of r.key_levels){
      if(!distinct.some(other=>other.price===level.price))distinct.push(level);
      if(distinct.length===4)break;
    }
    if (distinct.length) list(levels,distinct.map(x=>x.type+' · '+x.role+' '+format(x.price,8)+' ('+format(x.distance_pct)+'%)'));
    else append(levels,'p','No active levels in the selected categories.');
    chart?.destroy();
    const bars=result.chart;
    const ds=[{label:'Close',data:bars.map(b=>b.close),borderColor:'#79aee3',borderWidth:2,pointRadius:0}];
    distinct.slice(0,3).forEach(l=>ds.push({label:l.type,data:bars.map(()=>l.price),borderDash:[4,4],borderColor:'#89949f',borderWidth:1,pointRadius:0}));
    chart=new Chart(q('canvas'),{type:'line',data:{labels:bars.map(b=>when(b.time)),datasets:ds},
      options:{animation:false,responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{display:false}}}});
    feed.replaceChildren();
    if (r.news.status==='unavailable') {
      append(feed,'p','News unavailable. '+r.news.reason);
      append(feed,'p','Price and tick-volume proxy '+format(r.news.market_implied?.price_volume_proxy)+' on a −1 to +1 scale. Confidence reduced.');
    } else {
      append(feed,'p','24-hour instrument sentiment '+format(r.news.sentiment));
      list(feed,r.news.items.slice(0,4).map(n=>n.headline+' · '+n.source+' · '+when(n.timestamp)));
    }
    if(r.news.upcoming_events.length) list(feed,r.news.upcoming_events.slice(0,4).map(n=>'High impact · '+n.title+' · '+when(n.scheduled)));
    else append(feed,'p',r.news.calendar_status==='available'?'No matching high-impact events in the next seven days.':'Calendar coverage unverified.');
    q('[data-raw]').textContent=data.texts[field('mode').value];
    q('button[type="submit"]').textContent='Regenerate report';
  }
  async function interpret() {
    const host=q('[data-ai]');
    data.ai=null; data.backtest=null;
    q('[data-backtest]').disabled=true;
    q('[data-backtest-results]').replaceChildren();
    q('[data-backtest-status]').textContent='Valid AI rules are required before backtesting.';
    host.replaceChildren();
    append(host,'p','Waiting for OpenRouter…');
    status('Report ready. Requesting AI interpretation…');
    try {
      const ai=await api('interpret',{id,mode:field('mode').value});
      data.ai=ai;
      host.replaceChildren();
      if (ai.warning) { append(host,'p',ai.warning); append(host,'pre',ai.raw); }
      else {
        const v=ai.strategy;
        append(host,'strong',v.bias+' · '+v.confidence+'% subjective confidence');
        append(host,'p',v.plain_english_summary);
        append(host,'p',v.market_regime_summary);
        pairs(append(host,'dl',''),v.strategy);
        append(host,'h4','Key risks'); list(host,v.key_risks);
        append(host,'h4','What would change this view'); list(host,v.what_would_change_my_mind);
      }
      if(ai.rules_warning) append(host,'p',ai.rules_warning).setAttribute('role','alert');
      if(ai.rules) {
        const details=append(host,'details','');
        append(details,'summary','Machine-readable rules');
        append(details,'pre',JSON.stringify(ai.rules,null,2));
        q('[data-backtest-status]').textContent='Rules validated. Choose costs and run the research backtest.';
      }
      append(host,'small',ai.model+' · '+ai.mode+' report');
      status(ai.warning?'Report ready. Review the raw AI reply.':'Report and AI interpretation ready.');
    } catch(e) {
      host.replaceChildren(); append(host,'p',e.message); status('Report ready. AI interpretation unavailable.');
    }
  }
  form.onsubmit=async event=>{
    event.preventDefault();
    if(loading)return;
    const selected=[...form.querySelectorAll('[name="category"]:checked')].map(n=>n.value);
    if(!selected.length){status('Select at least one indicator category.');return;}
    lock(true);q('[data-results]').hidden=true;data=null;
    status('Fetching broker candles…');
    try {
      const job=await api('generate',{symbol:field('symbol').value,timeframe:field('timeframe').value,categories:selected,news:field('news').checked});
      id=job.id;
      for (;;) {
        const result=await api('status',{id});
        if(result.error || result.stage==='Failed') throw Error(result.error || 'Strategy report generation failed.');
        if(result.stage==='Ready'){draw(result);break;}
        status(result.stage+'…');
        await new Promise(resolve=>setTimeout(resolve,350));
      }
      await interpret();
    } catch(e) {status(e.message);} finally {lock(false);}
  };
  q('[data-retry]').onclick=async()=>{if(loading||!data)return;lock(true);try{await interpret();}finally{lock(false);}};
  function metricText(metrics) {
    return {
      'Trade count':metrics.trade_count,
      'Win rate':metrics.win_rate==null?'Unavailable (no trades)':format(metrics.win_rate)+'%',
      'Profit factor':metrics.profit_factor==null?(metrics.profit_factor_status==='no_losses'?'No losses (unbounded)':'Unavailable (no gains/losses)'):format(metrics.profit_factor),
      'Max drawdown (closed-bar equity)':format(metrics.max_drawdown)+'%',
      'Net P&L (hypothetical units)':format(metrics.net_profit)
    };
  }
  q('[data-backtest]').onclick=async()=>{
    if(loading||!data?.ai?.rules)return;
    const inputs=['[data-fee]','[data-slippage]','[data-train]'].map(q);
    if(inputs.some(el=>!el.reportValidity()))return;
    lock(true);data.backtest=null;
    const host=q('[data-backtest-results]');host.replaceChildren();
    q('[data-backtest-status]').textContent='Running closed-candle simulation…';
    try {
      const result=await api('backtest',{id,fee_bps:Number(inputs[0].value),slippage_bps:Number(inputs[1].value),train_fraction:Number(inputs[2].value)/100});
      data.backtest=result;
      append(host,'h4','Full history');pairs(append(host,'dl',''),metricText(result.metrics));
      const split=result.walk_forward;
      append(host,'p',split.train_candles+' training / '+split.test_candles+' holdout candles · split '+when(split.split_at));
      const columns=append(host,'div','');columns.className='maker-columns';
      for(const [label,metrics] of [['Training',split.train],['Holdout',split.test]]){
        const block=append(columns,'div','');append(block,'h4',label);pairs(append(block,'dl',''),metricText(metrics));
      }
      append(host,'p',split.method);
      const notes=append(host,'div','');notes.setAttribute('role','note');list(notes,result.warnings);
      append(host,'p',result.skipped_entries+' entries skipped because the side, ATR or price bracket was unavailable/invalid.');
      q('[data-backtest-status]').textContent='Backtest complete · '+result.settings.closed_candles+' closed candles · fees '+result.settings.fee_bps+' bps and slippage '+result.settings.slippage_bps+' bps per side.';
    }catch(e){q('[data-backtest-status]').textContent=e.message;}
    finally{lock(false);}
  };
  panel.querySelectorAll('[data-fee],[data-slippage],[data-train]').forEach(el=>el.addEventListener('input',()=>{
    if(data){data.backtest=null;q('[data-backtest-results]').replaceChildren();
      q('[data-backtest-status]').textContent='Costs or split changed. Run the backtest again.';}
  }));
  form.addEventListener('change',event=>{
    if(event.target===field('mode')&&data){q('[data-raw]').textContent=data.texts[event.target.value];return;}
    if(data){data=null;q('[data-results]').hidden=true;status('Inputs changed. Generate a new report.');}
  });
  q('[data-copy]').onclick=async()=>{try{await navigator.clipboard.writeText(q('[data-raw]').textContent);status('Markdown report copied.');}catch{status('Clipboard unavailable. Use Export MD.');}};
  panel.querySelectorAll('[data-export]').forEach(button=>button.onclick=()=>{
    const json=button.dataset.export==='json';
    const content=json?JSON.stringify({...data.report,ai_strategy:data.ai,backtest:data.backtest||null},null,2):data.texts[field('mode').value];
    const url=URL.createObjectURL(new Blob([content],{type:json?'application/json':'text/markdown'}));
    const a=document.createElement('a');a.href=url;a.download='AutoGuard_'+data.report.meta.symbol+'_'+data.report.meta.primary_timeframe+'.'+button.dataset.export;
    a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  window.addEventListener('lab:view',({detail})=>{
    if(detail!=='maker')return;
    if(!entered){field('symbol').value=document.querySelector('#lab-symbol').value;entered=true;}
    const names=[...document.querySelector('#lab-symbol').options].map(o=>o.value).filter(Boolean);
    q('datalist').replaceChildren(...names.map(n=>new Option(n,n)));
    chart?.resize();
  });
})();
