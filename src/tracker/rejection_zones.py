"""Body-to-wick reversal bands inferred from the user's drawn rectangles.

Chronological COMPLETED candles only. This is a reproducible interpretation,
not a reconstruction of unavailable screenshot OHLC. No orders or stop edits.
"""
import math

REJECTION = 64


def build(bars, period=14, lookback=2000):
    if period < 1 or lookback < 1:
        raise ValueError('Invalid rejection-zone settings')
    bars = list(bars)[-(lookback+max(50, period+2)):]
    atr, total, previous = [], 0., 0.
    for i, b in enumerate(bars):
        if (not all(math.isfinite(b[k]) and b[k] > 0 for k in ('open', 'high', 'low', 'close'))
                or b['low'] > min(b['open'], b['close'])
                or b['high'] < max(b['open'], b['close'])):
            raise ValueError('Invalid completed candle')
        tr = b['high']-b['low']
        if i:
            tr = max(tr, abs(b['high']-bars[i-1]['close']), abs(b['low']-bars[i-1]['close']))
        if i < period:
            total += tr
            previous = total/(i+1)
        else:
            previous = ((period-1)*previous+tr)/period
        atr.append(previous)
    out = []
    for i in range(max(period, 2, len(bars)-lookback), len(bars)-2):
        a, b = atr[i], bars[i]
        if a <= 0:
            continue
        for support, field in ((True, 'low'), (False, 'high')):
            price = b[field]
            # Two closed bars on either side. Earliest equal extreme wins.
            if not all(price < x[field] if support else price > x[field] for x in bars[i-2:i]):
                continue
            if not all(price <= x[field] if support else price >= x[field] for x in bars[i+1:i+3]):
                continue
            inner = min(b['open'], b['close']) if support else max(b['open'], b['close'])
            # Include neighbouring candles of the same compact reversal base.
            for j in (i-1, i+1):
                c = bars[j]
                if abs(c[field]-price) <= .25*a:
                    edge = min(c['open'], c['close']) if support else max(c['open'], c['close'])
                    inner = max(inner, edge) if support else min(inner, edge)
            lo, hi = (price, inner) if support else (inner, price)
            # Reject noise / broad bodies; never fabricate or stretch the band.
            if not .05*a <= hi-lo <= a:
                continue
            formed = None
            for j in range(i+1, min(i+4, len(bars))):
                departure = bars[j]['close']-hi if support else lo-bars[j]['close']
                if departure >= .5*a:
                    formed = max(i+2, j)
                    break
            if formed is None:
                continue
            # Every newer close participates, even before confirmation. Wick
            # sweeps/retests survive; one close beyond the distal edge retires.
            if any(c['close'] < lo if support else c['close'] > hi for c in bars[i+1:]):
                continue
            out.append(dict(low=lo, high=hi, support=support, source=REJECTION,
                            origin=i, confirmed=formed))
    return out
