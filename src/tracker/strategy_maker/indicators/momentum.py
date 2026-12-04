import math
from statistics import fmean
from .core import divide, smooth, wilder


def connors(c):
    delta = [b-a for a,b in zip(c,c[1:])]
    streak = [0]
    for move in delta:
        previous = streak[-1]
        streak.append(max(0,previous)+1 if move>0 else min(0,previous)-1 if move<0 else 0)
    def rsi(moves,period):
        gain = wilder([max(x,0) for x in moves],period)[-1]
        loss = wilder([max(-x,0) for x in moves],period)[-1]
        return 100*divide(gain,gain+loss,.5)
    returns = [b/a-1 for a,b in zip(c[-102:],c[-101:])]
    rank = sum(x<returns[-1] for x in returns[:-1])
    return (rsi(delta,3)+rsi([b-a for a,b in zip(streak,streak[1:])],2)+rank)/3


def schaff(c):
    fast,slow = smooth(c,23),smooth(c,50)
    line = [a-b for a,b in zip(fast[27:],slow)]
    def cycle(xs):
        out = []
        previous = 50.
        for i in range(10,len(xs)+1):
            w = xs[i-10:i]
            lo,hi = min(w),max(w)
            if not math.isclose(hi,lo,rel_tol=1e-10,abs_tol=1e-12):
                previous = 100*(w[-1]-lo)/(hi-lo)
            out.append((previous+out[-1])/2 if out else previous)
        return out
    return cycle(cycle(line))[-1]


def readings(s):
    c = s.c
    def centered(x, center, span):
        return x,(x-center)/span
    def stochastic():
        k,d = s.k[-1],fmean(s.k[-3:])
        return dict(k=k,d=d),(k-50)/50
    def stoch_rsi():
        r = s.rsi[-14:]
        return centered(100*divide(r[-1]-min(r),max(r)-min(r),.5),50,50)
    def cci():
        t = s.typical[-20:]
        m = fmean(t)
        return centered(divide(t[-1]-m,.015*fmean(abs(x-m) for x in t)),0,200)
    def ultimate():
        prev = c[-29:-1]
        bp = [p-min(l,a) for p,l,a in zip(c[-28:],s.l[-28:],prev)]
        tr = s.tr[-28:]
        result = sum(w*divide(sum(bp[-n:]),sum(tr[-n:]),.5) for n,w in ((7,4),(14,2),(28,1)))*100/7
        return centered(result,50,50)
    def awesome(acceleration):
        mid = [(h+l)/2 for h,l in zip(s.h[-38:],s.l[-38:])]
        ao = [fmean(mid[i-5:i])-fmean(mid[i-34:i]) for i in range(34,len(mid)+1)]
        value = ao[-1]-fmean(ao) if acceleration else ao[-1]
        return value,divide(value,s.atr)
    def tsi():
        numerator = smooth(smooth(s.delta,25),13)[-1]
        denominator = smooth(smooth([abs(x) for x in s.delta],25),13)[-1]
        return centered(100*divide(numerator,denominator),0,100)
    def roc(n,end):
        return 100*(c[end-1]/c[end-1-n]-1)
    def kst():
        end = len(c)
        k = sum(w*fmean(roc(n,i) for i in range(end-period+1,end+1))
                for w,n,period in ((1,10,10),(2,15,10),(3,20,10),(4,30,15)))
        return k,divide(k,1000*s.atr/s.p)
    def elder():
        line = smooth(c,13)[-1]
        bull,bear = s.h[-1]-line,s.l[-1]-line
        return dict(bull=bull,bear=bear),divide(bull+bear,2*s.atr)
    def fisher():
        mid = [(h+l)/2 for h,l in zip(s.h,s.l)]
        v = f = 0.
        for i in range(10,len(mid)+1):
            x = mid[i-10:i]
            v = max(-.999,min(.999,.66*(divide(x[-1]-min(x),max(x)-min(x),.5)-.5)+.67*v))
            f = .5*math.log((1+v)/(1-v))+.5*f
        return centered(f,0,3)
    def rvi():
        def total(key1,key2):
            xs = [b[key1]-b[key2] for b in s.bars[-13:]]
            return sum((xs[i]+2*xs[i+1]+2*xs[i+2]+xs[i+3])/6 for i in range(10))
        return centered(divide(total('close','open'),total('high','low')),0,1)
    def ppo():
        fast,slow = smooth(c,12)[-1],smooth(c,26)[-1]
        value = 100*(fast/slow-1)
        return value,divide(value,100*s.atr/s.p)
    def coppock():
        from .core import weighted
        value = weighted([roc(14,i)+roc(11,i) for i in range(len(c)-9,len(c)+1)])
        return value,divide(value,200*s.atr/s.p)
    yield 'RSI (14)',15,lambda:centered(s.rsi[-1],50,50)
    yield 'Stochastic (14,3)',16,stochastic
    yield 'Stochastic RSI (14)',28,stoch_rsi
    yield 'Williams %R (14)',14,lambda:centered(s.k[-1]-100,-50,50)
    yield 'CCI (20)',20,cci
    yield 'ROC (10)',15,lambda:(roc(10,len(c)),divide(c[-1]-c[-11],s.atr))
    yield 'Momentum (10)',11,lambda:(c[-1]-c[-11],divide(c[-1]-c[-11],s.atr or s.tr[-1]))
    yield 'Ultimate oscillator',29,ultimate
    yield 'Awesome oscillator',34,lambda:awesome(False)
    yield 'Accelerator oscillator',38,lambda:awesome(True)
    yield 'TSI (25,13)',38,tsi
    yield 'KST',45,kst
    yield 'Connors RSI (3,2,100)',102,lambda:centered(connors(c),50,50)
    yield 'Schaff trend cycle (23,50,10)',68,lambda:centered(schaff(c),50,50)
    yield 'PPO (12,26)',26,ppo
    yield 'DPO (20, displaced)',20,lambda:(c[-12]-fmean(c[-20:]),0)
    yield 'Fisher transform (10)',10,fisher
    yield 'Coppock (14,11,10)',24,coppock
    yield 'Elder Ray (13)',14,elder
    yield 'Chande momentum (14)',15,lambda:centered(100*divide(sum(s.delta[-14:]),sum(abs(x) for x in s.delta[-14:])),0,100)
    yield 'Relative vigor (10)',13,rvi
