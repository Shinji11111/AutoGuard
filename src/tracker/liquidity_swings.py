"""Adaptation of user-supplied Liquidity Swings [LuxAlgo].

Completed candles only. Keep older intact pools; chart tick volume, no intrabars.
"""
import math


def build(bars, length=14, full_range=False, volume_filter=False, threshold=0,
          show_high=True, show_low=True, lookback=2000):
    if not isinstance(length, int) or not 1 <= length <= 500 or not math.isfinite(threshold) or threshold < 0 or lookback < 1:
        raise ValueError('Invalid liquidity swing settings')
    bars = list(bars)[-(lookback + max(50, 2*length)):]
    for r in bars:
        if (not all(math.isfinite(r[k]) and r[k] > 0 for k in ('open', 'high', 'low', 'close'))
                or r['low'] > min(r['open'], r['close']) or r['high'] < max(r['open'], r['close'])
                or not math.isfinite(r.get('tick_volume', 0)) or r.get('tick_volume', 0) < 0):
            raise ValueError('Invalid closed liquidity candle')
    zones = []
    for b, r in enumerate(bars):
        zones = [z for z in zones if not (r['close'] < z['low'] if z['support'] else r['close'] > z['high'])]
        sample = b-length
        for z in zones:
            if sample >= 0 and bars[sample]['low'] < z['high'] and bars[sample]['high'] > z['low']:
                z['touches'] += 1
                z['volume'] += bars[sample].get('tick_volume', 0)
        p = b-length
        if p < length:
            continue
        pivot = bars[p]
        older, newer = bars[p-length:p], bars[p+1:b+1]
        high = show_high and all(pivot['high'] >= x['high'] for x in older) and all(pivot['high'] > x['high'] for x in newer)
        low = show_low and all(pivot['low'] <= x['low'] for x in older) and all(pivot['low'] < x['low'] for x in newer)
        for support, enabled in ((False, high), (True, low)):
            if not enabled:
                continue
            lo = pivot['low'] if support or full_range else max(pivot['open'], pivot['close'])
            hi = pivot['high'] if not support or full_range else min(pivot['open'], pivot['close'])
            if hi > lo:
                zones.append(dict(low=lo, high=hi, support=support, formedBar=len(bars)-1-b, touches=0, volume=0.))
    return [z for z in zones if (z['volume'] if volume_filter else z['touches']) > threshold]
