"""Shared completed-candle structure for dashboard and research.

Defaults mirror EA inputs. Custom EA inputs must be supplied explicitly in research.
"""
import math
from tradeplan import merged

HISTORY_CANDLES = 2000
CONFIRMATION_BARS = 50


def role_reversal_bar(bars, pivot_bar, pivot, low, high, was_support):
    """Closed bars, oldest first. Return first surviving retest confirmation."""
    broken = confirmed = None
    for b in range(pivot_bar+pivot+1, len(bars)):
        candle = bars[b]
        close = candle['close']
        if broken is None:
            if close < low if was_support else close > high:
                broken = b
            continue
        if close > high if was_support else close < low:
            return None
        if confirmed is None:
            touches = candle['low'] <= high and candle['high'] >= low
            rejects = (close < low and close < candle['open']) if was_support else (close > high and close > candle['open'])
            if touches and rejects:
                confirmed = b
    return confirmed


def role_reversals(bars, width, pivot=3):
    """Retested classical pivots; OB/FVG/liquidity keep their own mitigation rules."""
    out = []
    for i in range(pivot, len(bars)-pivot):
        neighbours = bars[i-pivot:i]+bars[i+1:i+pivot+1]
        for support, field in ((True, 'low'), (False, 'high')):
            price = bars[i][field]
            is_pivot = all(price < b[field] if support else price > b[field] for b in neighbours)
            if not is_pivot:
                continue
            confirmed = role_reversal_bar(bars,i,pivot,price-width,price+width,support)
            if confirmed is not None:
                out.append(dict(low=price-width,high=price+width,support=not support,confirmed=confirmed))
    return out


def shoulders(bars, atr, width, pivot=3):
    """Port of Patterns.mqh: retain every intact five-swing candidate's levels."""
    if not math.isfinite(atr) or atr <= 0:
        return []
    swings = []
    for i in range(pivot, len(bars)-pivot):
        b = bars[i]
        neighbours = bars[i-pivot:i]+bars[i+1:i+pivot+1]
        high = all(b['high'] > x['high'] for x in neighbours)
        low = all(b['low'] < x['low'] for x in neighbours)
        if high == low:
            continue
        price = b['high' if high else 'low']
        if swings and swings[-1][2] == high:
            weaker = price <= swings[-1][1] if high else price >= swings[-1][1]
            if weaker:
                continue
            swings[-1] = (i, price, high)
        else:
            swings.append((i, price, high))
    out = []
    for s in range(len(swings)-5, -1, -1):
        ls, n1, head, n2, rs = swings[s:s+5]
        inverse = not ls[2]
        sign = -1 if inverse else 1
        left, neck1, top, neck2, right = [sign*x[1] for x in (ls,n1,head,n2,rs)]
        a, b = head[0]-ls[0], rs[0]-head[0]
        if (top-max(left,right) < .5*atr or abs(left-right) > .75*atr
                or min(left,right)-max(neck1,neck2) < .5*atr
                or abs(neck1-neck2) > atr or max(a,b) > 3*min(a,b)):
            continue
        approach = max(0, ls[0]-max(2*pivot,a))
        if sign*(ls[1]-bars[approach]['close']) < atr:
            continue
        newer = bars[rs[0]+1:]
        if any(sign*(x['close']-head[1]) > width for x in newer):
            continue
        for shoulder in (ls, rs):
            if not any(sign*(x['close']-shoulder[1]) > width for x in newer):
                out.append(dict(low=shoulder[1]-width, high=shoulder[1]+width, support=inverse))
    return out


def build(bars, atr, width, pivot=3, lookback=HISTORY_CANDLES,
          smart_money=True, liquidity=True, head_shoulders=True, role_reversal=True,
          reaction_zones=True, atr_period=14, rejection_zones=True):
    from tradeplan import zones
    from smart_money import build as smc_build
    from liquidity_swings import build as liquidity_build
    from reaction_zones import build as reaction_build
    from rejection_zones import build as rejection_build
    # Same default confirmation context as UpdateZones, never truncate newer checks.
    candles = list(bars)[-(lookback+max(CONFIRMATION_BARS,pivot+2,atr_period+2,8)):]
    support, resistance = zones(candles,width,pivot,len(candles))
    extra = shoulders(candles,atr,width,pivot) if head_shoulders else []
    if role_reversal:
        extra += role_reversals(candles,width,pivot)
    if smart_money:
        smc, _ = smc_build(candles,atr,width)
        extra += smc
    if liquidity:
        extra += liquidity_build(candles,lookback=lookback)
    if reaction_zones:
        extra += reaction_build(candles,pivot=pivot,period=atr_period,lookback=lookback)
    if rejection_zones:
        extra += rejection_build(candles,period=atr_period,lookback=lookback)
    return (merged(support+[(z['low'],z['high']) for z in extra if z['support']]),
            merged(resistance+[(z['low'],z['high']) for z in extra if not z['support']]))
