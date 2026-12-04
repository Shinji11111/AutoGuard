"""Active AutoGuard zones and reference levels from completed periods."""
from datetime import datetime, timezone
from collections import defaultdict
import math
from structure import build, HISTORY_CANDLES
from tradeplan import merged
from smart_money import build as smart_money, OB, EQ, FVG


def active(s,events=None):
    if not s.atr or len(s.c)<15:
        return []
    width = .1*s.atr
    supports,resistances = build(s.bars,s.atr,width,lookback=HISTORY_CANDLES,smart_money=False)
    smc,breaks = smart_money(s.bars,s.atr,width)
    supports = merged(supports+[(z['low'],z['high']) for z in smc if z['support']])
    resistances = merged(resistances+[(z['low'],z['high']) for z in smc if not z['support']])
    if events is not None:
        for e in breaks:
            name = 'Liquidity sweep' if e['tier']==2 else 'Change of character' if e['change'] else 'Break of structure'
            events.append(dict(name=name,time=s.bars[-1-e['bar']]['time'],price=e['level'],bullish=e['bullish']))
    out = []
    for role,zones in [('support',supports),('resistance',resistances)]:
        for lo,hi in zones:
            hits = 0
            inside = False
            for bar in s.bars:
                touch = bar['low']<=hi and bar['high']>=lo
                hits += int(touch and not inside)
                inside = touch
            labels = {OB:'order block',EQ:'equal highs/lows',FVG:'fair value gap'}
            sources = sorted({labels[z['source']] for z in smc if z['low']>=lo and z['high']<=hi and
                              z['support']==(role=='support')})
            out.append(dict(price=(hi+lo)/2,low=lo,high=hi,type='merged structure',sources=sources,
                            role=role,touches=hits,strength=min(1.,.45+.05*hits)))
    return out


def pivots(h,l,c,o):
    p = (h+l+c)/3
    w = (h+l+2*c)/4
    span = h-l
    x = h+2*l+c if c<o else 2*h+l+c if c>o else h+l+2*c
    groups = {'classic':[p,2*p-l,2*p-h,p+span,p-span],
              'Fibonacci':[p]+[p+v*span for v in (-1,-.618,-.382,.382,.618,1)],
              'Camarilla':[c+v*1.1*span/n for v in (-1,1) for n in (12,6,4,2)],
              'Woodie (prior close)':[w,2*w-l,2*w-h,w+span,w-span],
              'DeMark':[x/4,x/2-l,x/2-h]}
    return [dict(type=name+' pivot',price=price,strength=.5) for name,prices in groups.items() for price in prices]


def prior_levels(daily, current_day):
    groups = defaultdict(lambda:defaultdict(list))
    for b in daily:
        d = datetime.fromtimestamp(b['time'],timezone.utc).date()
        if d>=current_day: continue
        for scale,key in [('day',d),('week',d.isocalendar()[:2]),('month',(d.year,d.month))]:
            groups[scale][key].append(b)
    current = {'day':current_day,'week':current_day.isocalendar()[:2],'month':(current_day.year,current_day.month)}
    out = []
    for scale, periods in groups.items():
        keys = sorted(k for k in periods if k<current[scale])
        if not keys: continue
        bars = periods[keys[-1]]
        # A truncated oldest week/month cannot establish a complete period.
        if scale!='day' and keys[-1]==min(periods): continue
        h,l,c = max(b['high'] for b in bars),min(b['low'] for b in bars),bars[-1]['close']
        out.extend(dict(type=f'prior {scale} {label}',price=price,strength=.65)
                   for label,price in [('high',h),('low',l),('close',c)])
        if scale=='day': out.extend(pivots(h,l,c,bars[0]['open']))
    return out


def swings(s, n=2):
    result = []
    for i in range(n,len(s.c)-n):
        neighbors = s.bars[i-n:i]+s.bars[i+1:i+n+1]
        for side,test in [('high',max),('low',min)]:
            v = s.bars[i][side]
            other = test(b[side] for b in neighbors)
            if (v>other if side=='high' else v<other):
                result.append((i,side,v))
    return result


def fib_levels(points):
    if not points: return []
    _,side,last = points[-1]
    prior = next((p for _,k,p in reversed(points[:-1]) if k!=side),None)
    if prior is None: return []
    return [dict(type=f'swing Fibonacci {ratio:g}',price=last+(prior-last)*ratio,strength=.45)
            for ratio in (.236,.382,.5,.618,.786,-.272,-.618)]


def geometry(points,price,end):
    step = 10**(math.floor(math.log10(price))-2)
    anchor = math.floor(price/step)
    out = [dict(type='round number',price=k*step,strength=.35) for k in (anchor,anchor+1)]
    if not points: return out
    c = points[-1]
    b = next((p for p in reversed(points) if p[0]<c[0] and p[1]!=c[1]),None)
    if b is None: return out
    out.extend(dict(type=f'Gann swing eighth {k}/8',price=b[2]+(c[2]-b[2])*k/8,strength=.35)
               for k in (1,2,3,4,5,6,7))
    a = next((p for p in reversed(points) if p[0]<b[0] and p[1]!=b[1]),None)
    if a is None: return out
    slope = ((b[2]+c[2])/2-a[2])/((b[0]+c[0])/2-a[0])
    for label,p in [('median',a),('parallel B',b),('parallel C',c)]:
        level = p[2]+slope*(end-p[0])
        if level>0: out.append(dict(type='Andrews pitchfork '+label,price=level,strength=.4))
    return out


def ranked(rows, price, atr):
    levels = []
    for r in rows:
        if r['price']<=0: continue
        delta = r['price']-price
        levels.append(dict(r,role=r.get('role') or ('support' if delta<=0 else 'resistance'),
                           distance_pct=100*delta/price,distance_atr=delta/atr if atr else None))
    return sorted(levels,key=lambda x:(abs(x['distance_pct']),-x['strength']))
