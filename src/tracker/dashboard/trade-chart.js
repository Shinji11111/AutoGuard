/* global AutoGuardUI, Chart -- provided by the dashboard/console host before this script loads. */
/* Saved history review and historical indicator simulation replay. */
(() => {
  const dialog=document.createElement('dialog');dialog.className='trade-dialog';
  dialog.innerHTML=`<div class="hd"><div><div class="eyebrow" id="viewer-kind">Past review</div><h2 id="viewer-title"></h2></div><button class="btn" id="viewer-close" aria-label="Close trade viewer">Close ×</button></div>
    <div class="lab-actions"><button class="btn pri" id="viewer-play">Play replay</button><button class="btn" id="viewer-reset">Restart</button><label>Speed <select id="viewer-speed"><option value="1">1 candle</option><option value="5">5 candles</option><option value="20">20 candles</option></select> / step</label><label>Chart style <select id="viewer-style"><option value="candlestick">Candlestick</option><option value="heikin-ashi">Heikin Ashi</option><option value="ohlc">OHLC bars</option><option value="line">Line</option><option value="area">Area</option></select></label></div>
    <label class="viewer-scrub">Replay progress <input id="viewer-progress" type="range" min="0" value="1"></label>
    <div class="notice" id="viewer-status" role="status"></div><div class="viewer-chart"><canvas id="viewer-canvas" aria-label="Candlesticks, indicators, trade entries and exits, stop loss and take profit" role="img"></canvas></div>
    <p class="help" id="viewer-help"></p>
    <section id="viewer-trades"><h2>Historical simulated trade events</h2><div class="sc tall"><table><thead><tr><th>UTC candle time</th><th>Event</th><th>Price</th><th>SL / TP</th></tr></thead><tbody id="viewer-events"></tbody></table></div></section>`;
  document.body.append(dialog);
  const q=id=>dialog.querySelector('#viewer-'+id), fmt=x=>x==null?'Off':Number(x).toFixed(5), ts=t=>new Date(t*1000).toISOString().replace('T',' ').slice(0,19)+' UTC';
  let chart, data, cursor=1, replayTimer, reviewOnly=false, heikinBars=[], baseHelp='';
  const candles={id:'candles',afterDatasetsDraw(c){
    if(['line','area'].includes(c.$style))return;
    const {ctx,scales:{x,y}}=c, bars=c.$bars||[];if(!bars.length)return;
    const width=Math.max(2,Math.min(10,(c.chartArea.width/bars.length)*.65));
    ctx.save();
    for(const b of bars){
      const px=x.getPixelForValue(b.time),o=y.getPixelForValue(b.open),close=y.getPixelForValue(b.close);
      ctx.strokeStyle=ctx.fillStyle=b.close>=b.open?'#5ed5b0':'#fb8192';
      ctx.beginPath();ctx.moveTo(px,y.getPixelForValue(b.high));ctx.lineTo(px,y.getPixelForValue(b.low));
      if(c.$style==='ohlc'){ctx.moveTo(px-width/2,o);ctx.lineTo(px,o);ctx.moveTo(px,close);ctx.lineTo(px+width/2,close);ctx.stroke();}
      else{ctx.stroke();ctx.fillRect(px-width/2,Math.min(o,close),width,Math.max(1,Math.abs(o-close)));}
    }
    ctx.restore();
  }};
  function stop(){clearInterval(replayTimer);replayTimer=null;q('play').textContent='Play replay';}
  function status(text,error=false){q('status').textContent=text;q('status').classList.toggle('error',error);}
  function draw(){
    const bars=data.bars;
    if (!bars?.length) return;
    const end=Math.min(cursor,bars.length-1), start=Math.max(0,end-179), shown=bars.slice(start,end+1), now=bars[end].time, first=shown[0].time;
    q('progress').max=bars.length-1;q('progress').value=end;
    const style=q('style').value,displayBars=style==='heikin-ashi'?heikinBars:bars,visibleBars=displayBars.slice(start,end+1);
    const series=['line','area'].includes(style)?[{label:'Close',data:shown.map(b=>({x:b.time,y:b.close})),showLine:true,pointRadius:0,borderColor:'#8aaeff',borderWidth:2,fill:style==='area'?'origin':false,backgroundColor:'#8aaeff25'}]:[{label:'Candle highs',data:visibleBars.map(b=>({x:b.time,y:b.high})),borderColor:'transparent',pointRadius:0},{label:'Candle lows',data:visibleBars.map(b=>({x:b.time,y:b.low})),borderColor:'transparent',pointRadius:0}];
    (data.overlays||[]).forEach((o,i)=>series.push({label:o.label,data:shown.map((b,j)=>({x:b.time,y:o.values[start+j]})),showLine:true,pointRadius:0,borderColor:['#8aaeff','#e6ba7b','#b7a5fa','#71cdda'][i%4],borderWidth:1.3,yAxisID:o.axis==='oscillator'?'oscillator':'y'}));
    const journal=data.journal||[], entries={Long:[],Short:[]}, exits=[],events=[];
    let smallestDelta = Infinity;
    for (let i = 1; i < shown.length; i++) {
      const delta = shown[i].time - shown[i - 1].time;
      if (delta > 0) smallestDelta = Math.min(smallestDelta, delta);
    }
    const dt = Number.isFinite(smallestDelta) ? smallestDelta : 60;
    function levels(t,exit){if(t.entry_time>now||exit<first)return;for(const [key,color] of [['sl','#fb8192'],['tp','#5ed5b0']])if(t[key]!=null)series.push({label:key.toUpperCase(),data:[{x:Math.max(t.entry_time,first),y:t[key]},{x:Math.min(exit||now,now)+((exit===t.entry_time)?dt*.25:0),y:t[key]}],showLine:true,pointRadius:0,borderColor:color,borderDash:[5,4],borderWidth:1});}
    function entry(t){if(t.entry_time<=now){entries[t.side].push({x:t.entry_time,y:t.entry});events.push({time:t.entry_time,event:t.side+' entry',price:t.entry,sl:t.sl,tp:t.tp});}}
    for(const t of journal){entry(t);levels(t,t.exit_time);if(t.exit_time<=now){exits.push({x:t.exit_time,y:t.exit});events.push({time:t.exit_time,event:t.reason,price:t.exit,sl:t.sl,tp:t.tp});}}
    if(data.open_position){entry(data.open_position);levels(data.open_position,now);}
    if(!reviewOnly)series.push({label:'Long entry',data:entries.Long.filter(p=>p.x>=first),pointStyle:'triangle',pointRadius:6,backgroundColor:'#5ed5b0'}, {label:'Short entry',data:entries.Short.filter(p=>p.x>=first),pointStyle:'triangle',pointRotation:180,pointRadius:6,backgroundColor:'#fb8192'}, {label:'Exit',data:exits.filter(p=>p.x>=first),pointStyle:'crossRot',pointRadius:7,borderWidth:2,borderColor:'#e6ba7b'});
    const config={type:'scatter',plugins:[candles,window.AutoGuardMarketSessions.chartPlugin],data:{datasets:series},options:{maintainAspectRatio:false,layout:{padding:{bottom:48}},animation:false,interaction:{mode:'nearest',intersect:true},plugins:{legend:{display:!reviewOnly,labels:{color:'#a5b2c8',filter:(item)=>!['Candle highs','Candle lows','SL','TP'].includes(item.text)}},tooltip:{callbacks:{title:items=>ts(items[0].parsed.x)}}},scales:{x:{type:'linear',min:first-dt*.5,max:now+dt*.5,ticks:{maxTicksLimit:6,color:'#a5b2c8',callback:v=>new Date(v*1000).toISOString().slice(5,16).replace('T',' ')},grid:{color:'#263349'}},y:{ticks:{color:'#a5b2c8'},grid:{color:'#263349'}},oscillator:{position:'right',display:series.some(x=>x.yAxisID==='oscillator'),min:0,max:100,grid:{drawOnChartArea:false},ticks:{color:'#b7a5fa'}}}}};if(chart){chart.data=config.data;chart.options=config.options;chart.$bars=visibleBars;chart.$style=style;chart.update('none');}else{chart=new Chart(q('canvas'),config);chart.$bars=visibleBars;chart.$style=style;chart.draw();}
    const eventRows=document.createElement('tbody');events.sort((a,b)=>b.time-a.time).slice(0,60).forEach(e=>{const tr=document.createElement('tr');[ts(e.time),e.event,fmt(e.price),fmt(e.sl)+' / '+fmt(e.tp)].forEach(value=>{const td=document.createElement('td');td.textContent=value;tr.append(td);});eventRows.append(tr);});AutoGuardUI.html(q('events'),eventRows.innerHTML);
    q('canvas').setAttribute('aria-label',q('style').selectedOptions[0].textContent+' chart of saved history'+(reviewOnly?'':', with historical indicator test results'));
    q('help').textContent=baseHelp+(style==='heikin-ashi'?' Heikin Ashi uses averaged OHLC values for display. Indicators, trade markers, and SL/TP use the original prices.':'');
    const active=journal.find(t=>t.entry_time<=now&&t.exit_time>now);
    status((reviewOnly?'Past review · ':'Historical simulation replay · ')+ts(now)+' · '+(end+1)+' / '+bars.length+' candles'+(reviewOnly?'': '\n'+(active?active.side+' · Entry '+fmt(active.entry)+' · SL '+fmt(active.sl)+' · TP '+fmt(active.tp):'Strategy flat')));

  }
  q('style').onchange=()=>{if(data)draw();};
  q('close').onclick=()=>dialog.close();dialog.addEventListener('close',()=>{if(dialog.open)return;stop();if(chart){chart.destroy();chart=null;}});
  q('progress').oninput=()=>{clearInterval(replayTimer);replayTimer=null;q('play').textContent='Play replay';cursor=Number(q('progress').value);draw();};
  q('reset').onclick=()=>{stop();cursor=Math.min(80,data.bars.length-1);draw();};
  q('play').onclick=()=>{if(replayTimer){clearInterval(replayTimer);replayTimer=null;q('play').textContent='Play replay';return;}if(cursor>=data.bars.length-1)cursor=Math.min(80,data.bars.length-1);q('play').textContent='Pause replay';replayTimer=setInterval(()=>{cursor=Math.min(cursor+Number(q('speed').value),data.bars.length-1);draw();if(cursor===data.bars.length-1){clearInterval(replayTimer);replayTimer=null;q('play').textContent='Play replay';}},500);};
  addEventListener('pagehide',stop);
  window.AutoGuardChart={pause:stop,open(result,options,api,host){
    stop();if(dialog.open)dialog.close();if(chart){chart.destroy();chart=null;}
    if(host)host.replaceChildren(dialog);else document.body.append(dialog);dialog.classList.toggle('inline-viewer',!!host);
    data=result.replay;heikinBars=window.AutoGuardChartStyle.heikinAshi(data.bars);reviewOnly=!!result.review_only;
    cursor=reviewOnly?data.bars.length-1:Math.min(80,data.bars.length-1);
    q('title').textContent=result.dataset.symbol+' · '+result.dataset.timeframe;
    q('kind').textContent=reviewOnly?'Past review · '+({mt5:'MT5 broker history · '+(result.dataset.account_type||'Unknown')+' account',csv:'Imported history',sample:'Synthetic sample data'}[result.dataset.source]||'Saved history'):'Indicator trade viewer · historical simulation';
    baseHelp=reviewOnly?'Choose a chart style and review saved history with play, speed, restart, and the progress slider. This chart uses the downloaded or imported history directly.':'Green ▲ = long entry · Red ▼ = short entry · Yellow × = exit. SL is red; TP is green. These are historical indicator test results. Signals use the prior close and fills use the next open. If both levels are touched in a candle, SL is assumed first.';
    q('trades').classList.toggle('hide',reviewOnly);
    q('canvas').setAttribute('aria-label',reviewOnly?'Saved historical candlesticks':'Historical candlesticks, indicators, simulated trade entries and exits, stop loss and take profit');
    if(host)dialog.setAttribute('open','');else dialog.showModal();draw();
  }};
})();
