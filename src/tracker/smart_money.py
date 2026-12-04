"""AutoGuard S/R adaptation of Smart Money Concepts [LuxAlgo], © LuxAlgo.
CC BY-NC-SA 4.0: https://creativecommons.org/licenses/by-nc-sa/4.0/
Changes match SmartMoney.mqh: symmetric confirmed pivots, closed-bar replay,
raw non-volatile block candles and full-fill gap retirement.
Input candles must be chronological and completed; never include the live bar.
"""
import math

OB, EQ, FVG = 1, 2, 4


def build(bars, atr, width, internal=5, swing=50, equal_atr=0.1, gap_atr=0.1, order_blocks=True, equal_levels=True, gaps=True, close_mitigation=False):
    return _StructureReplay(bars, atr, width, internal, swing, equal_atr, gap_atr, order_blocks, equal_levels, gaps, close_mitigation).run()


class _StructureReplay:
    """Replay completed candles in order, retaining the full supplied history."""

    def __init__(self, bars, atr, width, internal=5, swing=50, equal_atr=0.1, gap_atr=0.1, order_blocks=True, equal_levels=True, gaps=True, close_mitigation=False):
        self.atr = atr
        self.width = width
        self.internal = internal
        self.swing = swing
        self.equal_atr = equal_atr
        self.gap_atr = gap_atr
        self.order_blocks = order_blocks
        self.equal_levels = equal_levels
        self.gaps = gaps
        self.close_mitigation = close_mitigation
        if not all((math.isfinite(x) for x in (self.atr, self.width, self.equal_atr, self.gap_atr))) or self.atr <= 0 or self.width <= 0 or (not 0 <= self.equal_atr <= 0.5) or (not 0 <= self.gap_atr <= 2) or (not 1 <= self.internal <= 100) or (not 1 <= self.swing <= 500):
            raise ValueError('Invalid smart-money settings')
        self.rates = list(reversed(bars))
        for r in self.rates:
            if not all((math.isfinite(r[k]) and r[k] > 0 for k in ('open', 'high', 'low', 'close'))) or r['low'] > min(r['open'], r['close']) or r['high'] < max(r['open'], r['close']):
                raise ValueError('Invalid closed candle')
        self.zones, self.breaks = ([], [])
        self.count = len(self.rates)
        self.hp, self.lp, self.bias, self.hc, self.lc = ([-1] * 2, [-1] * 2, [0] * 2, [False] * 2, [False] * 2)

    def _add(self, lo, hi, support, source):
        if 0 < lo < hi:
            self.zones.append(dict(low=lo, high=hi, support=support, source=source))

    def _retire(self, b, r):
        retained = []
        for z in reversed(self.zones):
            close = self.close_mitigation and z['source'] == OB
            lo, hi = (r['close'], r['close']) if close else (r['low'], r['high'])
            filled = z['source'] == FVG
            broken = (lo <= z['low'] if filled else lo < z['low']) if z['support'] else hi >= z['high'] if filled else hi > z['high']
            if not broken:
                retained.append(z)
            elif z['source'] == EQ and b + 1 < self.count and (r['close'] >= z['high'] if z['support'] else r['close'] <= z['low']):
                self.breaks.append(dict(pivot=b + 1, bar=b, level=z['low'] if z['support'] else z['high'], bullish=z['support'], change=True, tier=2))
        self.zones = list(reversed(retained))

    def _confirm_pivots(self, b, t, length):
        p = b + length
        if p + length < self.count:
            neighbours = [self.rates[p - j] for j in range(1, length + 1)] + [self.rates[p + j] for j in range(1, length + 1)]
            if all((self.rates[p]['high'] > x['high'] for x in neighbours)):
                if t == 0 and self.equal_levels and (self.hp[t] >= 0) and (abs(self.rates[p]['high'] - self.rates[self.hp[t]]['high']) <= self.equal_atr * self.atr):
                    top = max(self.rates[p]['high'], self.rates[self.hp[t]]['high']) + self.width
                    if all((self.rates[j]['high'] <= top for j in range(self.hp[t] - 1, b - 1, -1))):
                        self._add(min(self.rates[p]['high'], self.rates[self.hp[t]]['high']) - self.width, top, False, EQ)
                self.hp[t], self.hc[t] = (p, False)
            if all((self.rates[p]['low'] < x['low'] for x in neighbours)):
                if t == 0 and self.equal_levels and (self.lp[t] >= 0) and (abs(self.rates[p]['low'] - self.rates[self.lp[t]]['low']) <= self.equal_atr * self.atr):
                    bottom = min(self.rates[p]['low'], self.rates[self.lp[t]]['low']) - self.width
                    if all((self.rates[j]['low'] >= bottom for j in range(self.lp[t] - 1, b - 1, -1))):
                        self._add(bottom, max(self.rates[p]['low'], self.rates[self.lp[t]]['low']) + self.width, True, EQ)
                self.lp[t], self.lc[t] = (p, False)

    def _break_pivots(self, b, r, t):
        for bull in (True, False):
            pivot = self.hp[t] if bull else self.lp[t]
            if pivot < 0 or b + 1 >= self.count or (self.hc[t] if bull else self.lc[t]):
                continue
            level = self.rates[pivot]['high' if bull else 'low']
            crossed = r['close'] > level >= self.rates[b + 1]['close'] if bull else r['close'] < level <= self.rates[b + 1]['close']
            if not crossed:
                continue
            self.breaks.append(dict(pivot=pivot, bar=b, level=level, bullish=bull, change=self.bias[t] == (-1 if bull else 1), tier=t))
            self.bias[t] = 1 if bull else -1
            if bull:
                self.hc[t] = True
            else:
                self.lc[t] = True
            if not self.order_blocks:
                continue
            candidates = [j for j in range(pivot, b, -1) if self.rates[j]['high'] - self.rates[j]['low'] < 2 * self.atr]
            if not candidates:
                continue
            best = min(candidates, key=lambda j: self.rates[j]['low']) if bull else max(candidates, key=lambda j: self.rates[j]['high'])
            intact = all((self.rates[j]['close' if self.close_mitigation else 'low'] >= self.rates[best]['low'] if bull else self.rates[j]['close' if self.close_mitigation else 'high'] <= self.rates[best]['high'] for j in range(best - 1, b - 1, -1)))
            if intact:
                self._add(self.rates[best]['low'], self.rates[best]['high'], bull, OB)

    def _gaps(self, b, r):
        if self.gaps and b + 2 < self.count:
            mid, old = (self.rates[b + 1], self.rates[b + 2])
            if r['low'] - old['high'] > self.gap_atr * self.atr and mid['close'] > old['high'] and (mid['close'] > mid['open']):
                self._add(old['high'], r['low'], True, FVG)
            if old['low'] - r['high'] > self.gap_atr * self.atr and mid['close'] < old['low'] and (mid['close'] < mid['open']):
                self._add(r['high'], old['low'], False, FVG)

    def run(self):
        for b in range(self.count - 1, -1, -1):
            r = self.rates[b]
            self._retire(b, r)
            for t, length in enumerate((self.internal, self.swing)):
                self._confirm_pivots(b, t, length)
                self._break_pivots(b, r, t)
            self._gaps(b, r)
        return self.zones, self.breaks
