import math
from statistics import fmean, pstdev, stdev
from .core import divide, smooth


def readings(s):
    def bands():
        m,sd = fmean(s.c[-20:]),pstdev(s.c[-20:])
        lo,hi = m-2*sd,m+2*sd
        k = smooth(s.c,20)[-1]
        return dict(middle=m,lower=lo,upper=hi,percent_b=divide(s.p-lo,hi-lo,.5),
                    bandwidth_pct=100*(hi-lo)/m,squeeze=lo>k-2*s.atr and hi<k+2*s.atr),0
    def keltner():
        mid = smooth(s.c,20)[-1]
        return dict(middle=mid,upper=mid+2*s.atr,lower=mid-2*s.atr),0
    def range_vol(kind):
        items = []
        for b in s.bars[-20:]:
            h,l,o,c = (b[k] for k in ('high','low','open','close'))
            hl,co = math.log(h/l),math.log(c/o)
            if kind=='Parkinson':
                items.append(hl**2/(4*math.log(2)))
            elif kind=='Garman-Klass':
                items.append(.5*hl**2-(2*math.log(2)-1)*co**2)
            else:
                items.append(math.log(h/c)*math.log(h/o)+math.log(l/c)*math.log(l/o))
        return 100*math.sqrt(max(0.,fmean(items))),0
    def chaikin():
        a = smooth([h-l for h,l in zip(s.h,s.l)],10)
        return 100*divide(a[-1]-a[-11],a[-11]),0
    def ulcer():
        closes = s.c[-27:]
        dd = [100*(closes[i]/max(closes[i-13:i+1])-1) for i in range(13,27)]
        return math.sqrt(fmean(x*x for x in dd)),0
    def mass():
        first = smooth([h-l for h,l in zip(s.h,s.l)],9)
        second = smooth(first,9)
        return sum(divide(a,b,1) for a,b in zip(first[-25:],second[-25:])),0
    yield 'ATR (14)',14,lambda:(s.atr,0)
    yield 'Normalized ATR %',14,lambda:(100*s.atr/s.p,0)
    yield 'Bollinger bands (20,2)',20,bands
    yield 'Keltner channel (20,2 ATR14)',20,keltner
    yield 'Standard deviation (20)',20,lambda:(pstdev(s.c[-20:]),0)
    yield 'Historical volatility % per bar (20)',21,lambda:(100*stdev(s.returns[-20:]),0)
    yield 'Chaikin volatility (10,10)',20,chaikin
    yield 'Ulcer index (14)',27,ulcer
    yield 'Mass index (9,25)',41,mass
    for kind in ('Parkinson','Garman-Klass','Rogers-Satchell'):
        yield kind+' volatility % per bar (20)',20,lambda kind=kind:range_vol(kind)
