import math
from itertools import accumulate
from statistics import fmean
from .core import divide, smooth
from research import signals


def readings(s):
    def vwap():
        overlays = signals(s.bars, {'indicator':'vwap'})[1]
        vals = [o['values'][-1] for o in overlays]
        if vals[0] is None:
            raise ValueError('No tick volume on the latest candle.')
        return dict(vwap=vals[0],upper_2sd=vals[1],lower_2sd=vals[2]),s.relative(vals[0])[1]
    def anchored():
        total = sum(s.v)
        price = sum(p*v for p,v in zip(s.typical,s.v))/total
        sd = math.sqrt(sum(v*(p-price)**2 for p,v in zip(s.typical,s.v))/total)
        return dict(anchor=s.bars[0]['time'],vwap=price,upper_2sd=price+2*sd,lower_2sd=price-2*sd),s.relative(price)[1]
    def profile():
        low,high = min(s.l),max(s.h)
        width = (high-low)/24
        bins = [0.]*24
        for p,v in zip(s.typical,s.v):
            bins[min(23,int(divide(p-low,width)))] += v
        peak = bins.index(max(bins))
        left = right = peak
        weight = bins[peak]
        while weight < .7*sum(bins) and (left or right<23):
            if right<23 and (left==0 or bins[right+1]>=bins[left-1]):
                right += 1
                weight += bins[right]
            else:
                left -= 1
                weight += bins[left]
        center = lambda i:low+(i+.5)*width
        occupied = [i for i,v in enumerate(bins) if v]
        return dict(poc=center(peak),vah=low+(right+1)*width,val=low+left*width,
                    hvn=center(peak),lvn=center(min(occupied,key=bins.__getitem__))),0
    def mfi():
        t = s.typical
        plus = minus = 0.
        for a,b,v in zip(t[-15:-1],t[-14:],s.v[-14:]):
            if b>a: plus += b*v
            if b<a: minus += b*v
        value = 100*divide(plus,plus+minus,.5)
        return value,(value-50)/50
    def indices():
        nvi = pvi = 1000.
        for i in range(1,len(s.c)):
            ratio = s.c[i]/s.c[i-1]
            if s.v[i]<s.v[i-1]: nvi *= ratio
            if s.v[i]>s.v[i-1]: pvi *= ratio
        return dict(nvi=nvi,pvi=pvi),0
    def chaikin():
        ad = list(accumulate(s.money_volume))
        v = smooth(ad,3)[-1]-smooth(ad,10)[-1]
        return v,divide(v,fmean(s.v[-10:]))
    def eom():
        mid = [(h+l)/2 for h,l in zip(s.h[-15:],s.l[-15:])]
        if min(s.v[-14:])<=0:
            raise ValueError('Requires positive tick volume in the 14-bar window.')
        value = fmean((b-a)*(h-l)/v for a,b,h,l,v in zip(mid,mid[1:],s.h[-14:],s.l[-14:],s.v[-14:]))
        return value,divide(value*fmean(s.v[-14:]),s.atr**2)
    def force():
        value = smooth([d*v for d,v in zip(s.delta,s.v[1:])],13)[-1]
        return value,divide(value,s.atr*fmean(s.v[-13:]))
    def volume_osc():
        return 100*divide(fmean(s.v[-5:])-fmean(s.v[-20:]),fmean(s.v[-20:])),0
    def relative():
        baseline = fmean(s.v[-21:-1])
        if baseline<=0: raise ValueError('Prior 20 bars have no tick volume.')
        return s.v[-1]/baseline,0
    def checked(calc):
        def run():
            if not any(s.v):
                raise ValueError('Tick volume unavailable.')
            return calc()
        return run
    for name,n,calc in [
        ('OBV',2,lambda:(s.obv[-1],divide(s.obv[-1]-s.obv[-min(6,len(s.c))],sum(s.v[-5:])))),
        ('UTC session VWAP',1,vwap),('History-anchored VWAP',1,anchored),
        ('Volume profile (24 typical-price bins)',2,profile),
        ('Accumulation / distribution',1,lambda:(sum(s.money_volume),divide(sum(s.money_volume[-5:]),sum(s.v[-5:])))),
        ('Chaikin money flow (20)',20,lambda:(divide(sum(s.money_volume[-20:]),sum(s.v[-20:])),divide(sum(s.money_volume[-20:]),sum(s.v[-20:])))),
        ('Chaikin oscillator (3,10)',10,chaikin),('Money flow index (14)',15,mfi),
        ('Force index (13)',14,force),('Ease of movement (14)',15,eom),
        ('Volume oscillator (5,20)',20,volume_osc),('Negative / positive volume index',2,indices),
        ('Volume price trend',2,lambda:(sum(v*(b/a-1) for a,b,v in zip(s.c,s.c[1:],s.v[1:])),0)),
        ('Relative volume (20 prior)',21,relative)]:
        yield name,n,checked(calc)
