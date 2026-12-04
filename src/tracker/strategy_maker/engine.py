"""Evaluate one chronological closed-bar snapshot without I/O."""
from datetime import datetime, timezone
from statistics import fmean
from .indicators import trend, momentum, volatility, volume
from .indicators.core import Series, divide, clamp
from .stats import distribution, cycle
from .patterns.detection import candles, divergences
from .patterns.chart import formations
from .structure.levels import active, swings, fib_levels, geometry

MODULES = dict(trend=trend,momentum=momentum,volatility=volatility,volume=volume,
               statistics=distribution,cycle=cycle)
CATEGORIES = (*MODULES,'structure','patterns')


def market(s):
    atr = s.atr
    history = s.atrs[-100:]
    pct = 100*sum(x<=atr for x in history)/len(history) if len(history)>=20 else None
    adx = s.directional['adx'] if len(s.c)>=28 else None
    try:
        hurst = distribution.hurst(s.c) if len(s.c)>=128 else None
    except ValueError:
        hurst = None
    regime = 'unknown'
    if adx is not None and pct is not None:
        if adx>=25 and (hurst is None or hurst>=.45): regime = 'trending'
        elif pct>=85: regime = 'volatile'
        elif pct<=20: regime = 'quiet'
        else: regime = 'ranging'
    hour = datetime.fromtimestamp(s.bars[-1]['time'],timezone.utc).hour
    return dict(price=s.p,change_pct=100*(s.p/s.c[-2]-1) if len(s.c)>1 else None,
                atr=atr,volatility_percentile=pct,adx=adx,hurst=hurst,session=cycle.session(hour),regime=regime)


def implied(s):
    if len(s.c)<22: return None
    vbase = fmean(s.v[-21:-1])
    prior = s.atrs[-2]
    change = s.p-s.c[-2]
    rv = s.v[-1]/vbase if vbase else None
    gap = divide(s.bars[-1]['open']-s.c[-2],prior)
    recent = divide(s.p-s.c[-6],3*prior)
    expansion = divide(s.h[-1]-s.l[-1],prior)
    atr_expansion = divide(s.atr,prior,1)
    activity = (min(2,rv if rv is not None else 1)+min(2,expansion)+min(2,atr_expansion))/3
    impulse = clamp(divide(change,prior))*activity/2
    return dict(relative_tick_volume=rv,gap_atr=gap,range_atr=expansion,atr_expansion=atr_expansion,
                volatility_spike=expansion>=2,momentum=clamp(recent),
                price_volume_proxy=clamp((clamp(recent)+impulse+clamp(gap))/3))


def evaluate(bars,frame,categories):
    s = Series(bars)
    rows = [s.reading(name,category,frame,n,calc) for category,module in MODULES.items()
            if category in categories for name,n,calc in module.readings(s)]
    points = swings(s) if {'structure','patterns'}.intersection(categories) else []
    levels,patterns = [],[]
    if 'structure' in categories:
        events = []
        levels = active(s,events)+fib_levels(points)+geometry(points,s.p,len(s.c)-1)
        latest = events[-1:] if events else []
        direction = (1 if latest[0]['bullish'] else -1) if latest and latest[0]['time']==bars[-1]['time'] else 0
        rows.append(s.reading('Latest confirmed structure event','structure',frame,15,lambda:(latest,direction)))
        def structure():
            latest = {k:[v for _,side,v in points if side==k][-2:] for k in ('high','low')}
            if any(len(v)<2 for v in latest.values()):
                raise ValueError('Two confirmed highs and two confirmed lows required.')
            score = sum(int(b>a)-int(b<a) for a,b in latest.values())/2
            return latest,score
        rows.append(s.reading('Confirmed fractal structure','structure',frame,5,structure))
    if 'patterns' in categories:
        patterns = candles(s)+formations(s,points)
        if len(s.c)>=15:
            patterns += divergences(s,points,active_only=True)
        rows.append(s.reading('Candle and divergence matches','patterns',frame,1,lambda:(
            patterns,fmean(p['signal'] for p in patterns) if patterns else 0)))
    if 'volume' in categories:
        profile = next(r['value'] for r in rows if r['name'].startswith('Volume profile'))
        if profile:
            levels.extend(dict(type='volume '+k.upper(),price=profile[k],strength=.55) for k in ('poc','vah','val'))
    return dict(rows=rows,levels=levels,patterns=patterns,snapshot=market(s),implied=implied(s))
