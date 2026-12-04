"""Trend estimates in price units. Distance signals are scaled by ATR."""
import math
from statistics import fmean
from .core import divide, fit, smooth, weighted


def kama(c, n=10):
    value = c[n-1]
    for i in range(n,len(c)):
        noise = sum(abs(c[j]-c[j-1]) for j in range(i-n+1,i+1))
        alpha = (divide(abs(c[i]-c[i-n]),noise)*(2/3-2/31)+2/31)**2
        value += alpha*(c[i]-value)
    return value


def supertrend(s):
    upper = lower = line = None
    for i,atr in enumerate(s.atrs,13):
        mid = (s.h[i]+s.l[i])/2
        hi,lo = mid+3*atr,mid-3*atr
        if upper is None:
            upper,lower,line = hi,lo,hi
            continue
        hi = hi if hi<upper or s.c[i-1]>upper else upper
        lo = lo if lo>lower or s.c[i-1]<lower else lower
        line = (hi if s.c[i]<=hi else lo) if line==upper else (lo if s.c[i]>=lo else hi)
        upper,lower = hi,lo
    return s.relative(line)


def sar(s):
    rising = s.c[1]>=s.c[0]
    line = min(s.l[:2]) if rising else max(s.h[:2])
    extreme = max(s.h[:2]) if rising else min(s.l[:2])
    step = .02
    for i in range(2,len(s.c)):
        line += step*(extreme-line)
        line = min(line,*s.l[i-2:i]) if rising else max(line,*s.h[i-2:i])
        if (rising and s.l[i]<line) or (not rising and s.h[i]>line):
            rising, line, extreme, step = not rising, extreme, s.l[i] if rising else s.h[i], .02
        elif (rising and s.h[i]>extreme) or (not rising and s.l[i]<extreme):
            extreme = s.h[i] if rising else s.l[i]
            step = min(.2,step+.02)
    return s.relative(line)


def readings(s):
    c = s.c
    def cascade(order):
        first = smooth(c,20)
        second = smooth(first,20)
        if order==2:
            return s.relative(2*first[-1]-second[-1])
        return s.relative(3*first[-1]-3*second[-1]+smooth(second,20)[-1])
    def macd():
        line = s.macd[-1]
        sig = smooth(s.macd,9)[-1]
        return dict(line=line,signal=sig,histogram=line-sig), divide(line-sig,s.atr)
    def adx():
        d = s.directional
        return d,(d['plus_di']-d['minus_di'])/100
    def aroon():
        h,l = s.h[-26:],s.l[-26:]
        up,down = 100-4*h[::-1].index(max(h)),100-4*l[::-1].index(min(l))
        return dict(up=up,down=down),(up-down)/100
    def regression():
        line,slope,r2 = fit(c[-20:])
        return dict(line=line,slope=slope,r_squared=r2), divide(slope*5,s.atr)*r2
    def cloud():
        def midpoint(n,end):
            return (max(s.h[end-n:end])+min(s.l[end-n:end]))/2
        end = len(c)
        t,k = midpoint(9,end),midpoint(26,end)
        a,b = (midpoint(9,end-26)+midpoint(26,end-26))/2,midpoint(52,end-26)
        return dict(tenkan=t,kijun=k,span_a_now=a,span_b_now=b,span_a_forward=(t+k)/2,
                    span_b_forward=midpoint(52,end),chikou_plotted_26_back=c[-1]), (
                    1 if s.p>max(a,b) else -1 if s.p<min(a,b) else 0)
    def channel():
        hi,lo = max(s.h[-21:-1]),min(s.l[-21:-1])
        return dict(upper=hi,lower=lo,width=hi-lo),divide(2*s.p-hi-lo,hi-lo)
    def vortex():
        tr = sum(s.tr[-14:])
        vp = divide(sum(abs(a-b) for a,b in zip(s.h[-14:],s.l[-15:-1])),tr)
        vm = divide(sum(abs(a-b) for a,b in zip(s.l[-14:],s.h[-15:-1])),tr)
        return dict(plus=vp,minus=vm),vp-vm
    def cross():
        fast,slow = fmean(c[-50:]),fmean(c[-200:])
        before = fmean(c[-51:-1])-fmean(c[-201:-1])
        event = 'golden' if fast>slow and before<=0 else 'death' if fast<slow and before>=0 else 'none'
        return dict(sma50=fast,sma200=slow,cross=event),divide(fast-slow,s.atr)
    def trix():
        line = smooth(smooth(smooth(c,15),15),15)
        v = 100*(line[-1]/line[-2]-1)
        return v,divide(v,100*s.atr/s.p)
    def vwma():
        if not sum(s.v[-20:]):
            raise ValueError('Tick volume unavailable.')
        return s.relative(sum(p*v for p,v in zip(c[-20:],s.v[-20:]))/sum(s.v[-20:]))
    weights = [math.exp(-.5*((i-16.15)/(20/6))**2) for i in range(20)]
    yield 'SMA (20)',20,lambda:s.relative(fmean(c[-20:]))
    yield 'EMA (20)',20,lambda:s.relative(smooth(c,20)[-1])
    yield 'WMA (20)',20,lambda:s.relative(weighted(c[-20:]))
    yield 'HMA (16)',19,lambda:s.relative(weighted([2*weighted(c[i-8:i])-weighted(c[i-16:i]) for i in range(len(c)-3,len(c)+1)]))
    yield 'DEMA (20)',39,lambda:cascade(2)
    yield 'TEMA (20)',58,lambda:cascade(3)
    yield 'KAMA (10,2,30)',11,lambda:s.relative(kama(c))
    yield 'VWMA (20)',20,vwma
    yield 'ALMA (20)',20,lambda:s.relative(sum(a*b for a,b in zip(weights,c[-20:]))/sum(weights))
    yield 'ZLEMA (21)',31,lambda:s.relative(smooth([2*c[i]-c[i-10] for i in range(10,len(c))],21)[-1])
    yield 'MACD (12,26,9)',34,macd
    yield 'ADX / DI (14)',28,adx
    yield 'Aroon (25)',26,aroon
    yield 'Parabolic SAR',3,lambda:sar(s)
    yield 'Supertrend (14,3)',14,lambda:supertrend(s)
    yield 'Ichimoku (9,26,52)',78,cloud
    yield 'Linear regression (20)',20,regression
    yield 'Vortex (14)',15,vortex
    yield 'TRIX (15)',44,trix
    yield 'Donchian (20 prior)',21,channel
    yield 'Golden / death cross',201,cross
