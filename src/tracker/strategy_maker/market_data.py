"""Snapshot broker rates once per frame under the tracker's existing MT5 lock."""
import math
from research import FRAME_SECONDS
from structure import HISTORY_CANDLES, CONFIRMATION_BARS
from news_context import verified_broker_offset
from news_intelligence import instrument
from .stats.benchmark import compare

FRAMES = ('M5','M15','H1','H4','D1')
DEPTH = HISTORY_CANDLES+CONFIRMATION_BARS


def closed_rows(raw,seconds,now,offset=0):
    bars = []
    skipped = gaps = 0
    forming = None
    if raw is not None and len(raw):
        # MT5 position zero is the last row. Never treat it as closed, even
        # on a weekend or when the terminal's clock appears to be delayed.
        forming = int(raw[-1]['time'])-offset
        for row in raw[:-1]:
            t = int(row['time'])-offset
            if t+seconds>now or t>=forming: continue
            b = {k:float(row[k]) for k in ('open','high','low','close','tick_volume')}
            if (not all(math.isfinite(v) for v in b.values()) or b['tick_volume']<0 or b['low']<=0 or
                b['low']>min(b['open'],b['close']) or b['high']<max(b['open'],b['close']) or (bars and t<=bars[-1]['time'])):
                skipped += 1
                continue
            if bars and t-bars[-1]['time']>seconds: gaps += 1
            bars.append(dict(b,time=t))
    latest = bars[-1]['time']+seconds if bars else None
    warnings = []
    if len(bars)<DEPTH: warnings.append(f'{len(bars)} of {DEPTH} requested closed candles loaded')
    if gaps: warnings.append(f'{gaps} time gaps (includes market closures)')
    if skipped: warnings.append(f'{skipped} invalid or unordered rows excluded')
    if latest and now-latest>seconds*2: warnings.append('Latest closed bar is stale')
    return bars,dict(count=len(bars),requested=DEPTH,last_closed_at=latest,forming_open_time=forming,
                     gap_count=gaps,rejected_rows=skipped,warning='. '.join(warnings))


def fetch(lab,symbol,primary,now):
    frames = tuple(dict.fromkeys((*FRAMES,primary)))
    series,quality = {},{}
    with lab.mt5_lock:
        lab.connected()
        mt = lab.mt5
        before = mt.account_info()
        info = mt.symbol_info(symbol)
        if not before or not info: raise ValueError('Choose an available broker symbol and connect MT5.')
        if not info.visible and not mt.symbol_select(symbol,True):
            raise ValueError('MT5 could not select this symbol for history.')
        clock_warning = ''
        try:
            offset = verified_broker_offset(mt,now)
        except (AttributeError, KeyError, OSError, ValueError):
            offset = 0
            clock_warning = 'Broker UTC offset unverified. Candle timestamps assumed to be UTC'
        for frame in frames:
            raw = mt.copy_rates_from_pos(symbol,getattr(mt,'TIMEFRAME_'+frame),0,DEPTH+1)
            series[frame],quality[frame] = closed_rows(raw,FRAME_SECONDS[frame],now,offset)
            if clock_warning:
                quality[frame]['warning'] = '. '.join(filter(None,(quality[frame]['warning'],clock_warning)))
        benchmark = {}
        # Only use an already visible broker series. Never substitute the
        # instrument itself or infer a benchmark by a partial symbol match.
        visible = {x.name for x in (mt.symbols_get() or ()) if x.visible}
        name = next((n for n in ('DXY','USDX','SPX500','US500','BTCUSD') if n in visible and n!=symbol),None)
        if name:
            for frame in frames:
                raw = mt.copy_rates_from_pos(name,getattr(mt,'TIMEFRAME_'+frame),0,130)
                other,_ = closed_rows(raw,FRAME_SECONDS[frame],now,offset)
                measured = compare(series[frame],other)
                if measured: benchmark[frame] = dict(measured,symbol=name)
        after = mt.account_info()
        if not after or (before.server,before.login)!=(after.server,after.login):
            raise ValueError('Broker session changed during history download. Generate a fresh report.')
    if not series[primary]:
        raise ValueError(f'No closed {primary} candles for {symbol}. Load its chart in MT5 and regenerate.')
    return instrument(info),series,quality,benchmark
