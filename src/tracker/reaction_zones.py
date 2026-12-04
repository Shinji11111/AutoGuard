"""SRLP MarketMap 1.11 reaction zones adapted to AutoGuard closed candles.

No ranking/display cutoff, no independent history fetch, no automatic entries.
Input is chronological completed OHLC; ATR uses Wilder smoothing.
"""
import math

REACTION = 32


def build(bars, pivot=3, period=14, reaction=8, lookback=2000):
    if min(pivot, period, reaction, lookback) < 1:
        raise ValueError('Invalid reaction-zone settings')
    bars = list(bars)[-(lookback+max(50,period+2,pivot+2,reaction)):]
    atr, previous, total = [], 0., 0.
    for i, b in enumerate(bars):
        if (not all(math.isfinite(b[k]) and b[k] > 0 for k in ('open','high','low','close'))
                or b['low'] > min(b['open'],b['close']) or b['high'] < max(b['open'],b['close'])):
            raise ValueError('Invalid completed candle')
        tr = b['high']-b['low']
        if i:
            tr = max(tr,abs(b['high']-bars[i-1]['close']),abs(b['low']-bars[i-1]['close']))
        if i < period:
            total += tr
            previous = total/(i+1)
        else:
            previous = ((period-1)*previous+tr)/period
        atr.append(previous)
    out = []
    for i in range(max(period,pivot)+1,len(bars)-max(pivot,reaction)):
        a, b = atr[i], bars[i]
        if a <= 0:
            continue
        for support, field in ((True,'low'),(False,'high')):
            price = b[field]
            older, newer = bars[i-pivot:i], bars[i+1:i+pivot+1]
            # Match SRLP's deterministic tie policy: older ties disqualify.
            if not all(price < x[field] if support else price > x[field] for x in older):
                continue
            if not all(price <= x[field] if support else price >= x[field] for x in newer):
                continue
            window = bars[i+1:i+reaction+1]
            if any(x[field] < price if support else x[field] > price for x in window):
                continue
            move = max(x['high']-price if support else price-x['low'] for x in window)
            if move < 1.25*a:
                continue
            if support:
                lo, hi = price, max(min(max(b['open'],b['close']),price+.9*a),price+.12*a)
            else:
                lo, hi = min(max(min(b['open'],b['close']),price-.9*a),price-.12*a), price
            formed = i+max(pivot,reaction)
            breaks, visits, touching, valid = 0, 0, False, True
            for j in range(i+1,len(bars)):
                c = bars[j]
                displacement = lo-c['close'] if support else c['close']-hi
                breaks = breaks+1 if displacement > .07*atr[j] else 0
                if displacement >= .8*atr[j] or breaks >= 2:
                    valid = False
                    break
                if j > formed:
                    touch = c['high'] >= lo and c['low'] <= hi
                    visits += int(touch and not touching)
                    touching = touch
            if valid and visits <= 5:
                out.append(dict(low=lo,high=hi,support=support,source=REACTION,
                                confirmed=formed,retests=visits,impulse=move/a))
    return out
