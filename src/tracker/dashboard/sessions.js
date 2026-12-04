/* global AutoGuardUI -- provided by the dashboard/console host before this script loads. */
/* Typical FX liquidity windows. IANA zones handle historical DST. */
(() => {
  const markets=[
    {name:'Asia / Tokyo',short:'ASIA',zone:'Asia/Tokyo',open:9,close:18,color:'#98abf2'},
    {name:'London',short:'LDN',zone:'Europe/London',open:8,close:17,color:'#53cdb6'},
    {name:'New York',short:'NY',zone:'America/New_York',open:8,close:17,color:'#f0b566'}
  ];
  const formats=markets.map(m=>new Intl.DateTimeFormat('en-GB',{timeZone:m.zone,weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}));
  function state(index,seconds){
    const p=Object.fromEntries(formats[index].formatToParts(new Date(seconds*1000)).map(x=>[x.type,x.value]));
    const m=markets[index],hour=Number(p.hour);
    return {active:!['Sat','Sun'].includes(p.weekday)&&hour>=m.open&&hour<m.close,time:p.hour+':'+p.minute};
  }
  function next(index,seconds){
    const active=state(index,seconds).active;
    for(let n=1;n<=72*60;n++)if(state(index,seconds+n*60).active!==active)return (active?'Closes':'Opens')+' in '+Math.floor(n/60)+'h '+(n%60)+'m';
    return 'Weekend';
  }
  const host=document.createElement('section');host.className='market-sessions panel';
  host.setAttribute('aria-label','Global FX market sessions');
  AutoGuardUI.html(host, '<div class="hd"><h2>Global market sessions<small>Typical FX liquidity windows · local weekdays · London / New York adjust for DST</small></h2><span class="s session-utc"></span></div><div class="session-cards"></div><p class="help">Overlaps show when multiple regions are active. Holidays and your broker’s symbol trading hours can differ. Session display does not change the EA entry schedule.</p>');
  document.querySelector('main').prepend(host);
  function render(){
    const now=Date.now()/1000;
    host.querySelector('.session-utc').textContent=new Date(now*1000).toISOString().slice(11,16)+' UTC';
    AutoGuardUI.html(host.querySelector('.session-cards'), markets.map((m,i)=>{const s=state(i,now);return `<article class="session-card ${s.active?'active':''}" style="--session:${m.color}"><div><b>${m.name}</b><span>${s.active?'OPEN':'CLOSED'}</span></div><strong>${s.time}<small>local time</small></strong><p>${String(m.open).padStart(2,'0')}:00–${m.close}:00 local · ${next(i,now)}</p><div class="session-track">${Array.from({length:24},(_,h)=>`<i title="${h}:00 UTC" class="${state(i,Math.floor(now/86400)*86400+h*3600).active?'on':''} ${new Date().getUTCHours()===h?'now':''}"></i>`).join('')}</div></article>`;}).join(''));
  }
  const chartPlugin={id:'marketSessions',afterDraw(c){
    const {ctx,chartArea:a,scales:{x}}=c;if(!a||!x)return;
    const first=x.min,last=x.max,step=Math.max(60,Math.ceil((last-first)/240/60)*60);
    ctx.save();ctx.font='9px Arial';
    for(let i=0;i<3;i++){
      const y=a.bottom+29+i*12;ctx.fillStyle=markets[i].color;ctx.fillText(markets[i].short,4,y+8);
      let start=null;
      for(let t=first;t<=last+step;t+=step){
        const active=t<=last&&state(i,t).active;
        if(active&&start===null)start=t;
        if(!active&&start!==null){const l=x.getPixelForValue(start),r=x.getPixelForValue(Math.min(t,last));ctx.globalAlpha=.55;ctx.fillRect(l,y,Math.max(1,r-l),8);ctx.globalAlpha=1;start=null;}
      }
    }
    ctx.restore();
  }};
  window.AutoGuardMarketSessions={markets,state,chartPlugin};
  render();setInterval(render,60000);
})();
