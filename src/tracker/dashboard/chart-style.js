/* Price display transforms; the saved OHLC history stays unchanged. */
(function(root){
  function heikinAshi(bars){
    let previous;
    return bars.map(b=>{
      const close=(b.open+b.high+b.low+b.close)/4;
      const open=previous?(previous.open+previous.close)/2:(b.open+b.close)/2;
      const candle={time:b.time,open,high:Math.max(b.high,open,close),low:Math.min(b.low,open,close),close};
      previous=candle;return candle;
    });
  }
  const api={heikinAshi};
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.AutoGuardChartStyle=api;
})(typeof window==='undefined'?globalThis:window);
