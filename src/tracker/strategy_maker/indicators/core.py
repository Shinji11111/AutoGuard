"""Causal series and the common, JSON-safe indicator reading."""
import math
from functools import cached_property
from statistics import fmean, pstdev
from research import ema, signals


def divide(a, b, flat=0.0):
    return a / b if b else flat


def clamp(x):
    return max(-1., min(1., x))


def weighted(xs):
    n = len(xs)
    return sum(i*x for i, x in enumerate(xs, 1)) / (n*(n+1)/2)


def wilder(xs, n):
    if len(xs) < n:
        return []
    out = [fmean(xs[:n])]
    for x in xs[n:]:
        out.append(out[-1] + (x-out[-1])/n)
    return out


def smooth(xs, n):
    return ema(xs, n)[n-1:]


def fit(xs):
    n = len(xs)
    center = (n-1)/2
    avg = fmean(xs)
    slope = sum((i-center)*(v-avg) for i, v in enumerate(xs)) / (n*(n*n-1)/12)
    r2 = divide(slope*slope*(n*n-1)/12, pstdev(xs)**2)
    return avg+center*slope, slope, min(1., r2)


class Series:
    def __init__(self, bars):
        self.bars = bars
        self.c = [b['close'] for b in bars]
        self.h = [b['high'] for b in bars]
        self.l = [b['low'] for b in bars]
        self.v = [b.get('tick_volume', 0) for b in bars]
        self.p = self.c[-1]

    @cached_property
    def tr(self):
        return [max(h-l, abs(h-prev), abs(l-prev)) for h,l,prev in
                zip(self.h, self.l, [self.c[0]] + self.c[:-1])]

    @cached_property
    def atrs(self):
        return wilder(self.tr, 14)

    @property
    def atr(self):
        return self.atrs[-1] if self.atrs else None

    @cached_property
    def typical(self):
        return [(h+l+c)/3 for h,l,c in zip(self.h, self.l, self.c)]

    @cached_property
    def delta(self):
        return [b-a for a,b in zip(self.c, self.c[1:])]

    @cached_property
    def returns(self):
        return [math.log(b/a) for a,b in zip(self.c, self.c[1:])]

    @cached_property
    def rsi(self):
        return signals(self.bars, {'indicator':'rsi'})[1][0]['values']

    @cached_property
    def macd(self):
        fast, slow = ema(self.c, 12), ema(self.c, 26)
        return [fast[i]-slow[i] for i in range(25, len(slow))]

    @cached_property
    def k(self):
        return signals(self.bars, {'indicator':'stochastic', 'period':14})[1][0]['values'][13:]

    @cached_property
    def obv(self):
        total = 0.
        out = [total]
        for move, volume in zip(self.delta, self.v[1:]):
            total += (int(move > 0)-int(move < 0))*volume
            out.append(total)
        return out

    @cached_property
    def money_volume(self):
        return [divide(2*c-h-l, h-l)*v for c,h,l,v in zip(self.c,self.h,self.l,self.v)]

    @cached_property
    def directional(self):
        up = [b-a for a,b in zip(self.h, self.h[1:])]
        down = [a-b for a,b in zip(self.l, self.l[1:])]
        plus = wilder([max(u,0) if u>d else 0 for u,d in zip(up,down)],14)
        minus = wilder([max(d,0) if d>u else 0 for u,d in zip(up,down)],14)
        tr = wilder(self.tr[1:],14)
        dx = [100*divide(abs(p-m),p+m) for p,m in zip(plus,minus)]
        return dict(adx=wilder(dx,14)[-1], plus_di=100*divide(plus[-1],tr[-1]),
                    minus_di=100*divide(minus[-1],tr[-1]))

    def relative(self, level):
        return level, divide(self.p-level, self.atr or self.h[-1]-self.l[-1])

    def reading(self, name, category, frame, minimum, calc):
        note = ''
        value, score = None, 0.
        if len(self.c) < minimum:
            note = f'Requires {minimum} closed candles; {len(self.c)} loaded.'
        else:
            try:
                value, score = calc()
                if isinstance(value,dict):
                    undefined = [k for k,v in value.items() if v is None]
                    if undefined: note = 'Undefined for this sample: '+', '.join(undefined)+'.'
            except ValueError as exc:
                note = str(exc)
        score = round(clamp(score), 5)
        return dict(name=name, category=category, timeframe=frame, value=value, signal=score,
                    state='bullish' if score>0 else 'bearish' if score<0 else 'neutral',
                    strength=abs(score), notes=note)
