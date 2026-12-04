import math
from statistics import fmean, pstdev
from ..indicators.core import divide


def hurst(c):
    logs = [math.log(x) for x in c[-128:]]
    lags = (2,4,8,16,32)
    widths = [pstdev(b-a for a,b in zip(logs,logs[k:])) for k in lags]
    if min(widths)<=0:
        raise ValueError('Constant lag differences; Hurst undefined.')
    x,y = [math.log(k) for k in lags],[math.log(v) for v in widths]
    return sum((a-fmean(x))*(b-fmean(y)) for a,b in zip(x,y))/sum((a-fmean(x))**2 for a in x)


def readings(s):
    def distribution():
        xs = s.returns[-60:]
        mean,sd = fmean(xs),pstdev(xs)
        return dict(mean=mean,std=sd,skew=divide(fmean((x-mean)**3 for x in xs),sd**3),
                    excess_kurtosis=divide(fmean((x-mean)**4 for x in xs),sd**4)-3 if sd else None),0
    def reversion():
        x = [math.log(v) for v in s.c[-61:-1]]
        y = s.returns[-60:]
        mx,my = fmean(x),fmean(y)
        ss = sum((v-mx)**2 for v in x)
        if not ss: raise ValueError('Constant prices; regression undefined.')
        beta = sum((a-mx)*(b-my) for a,b in zip(x,y))/ss
        se = math.sqrt(sum((b-my-beta*(a-mx))**2 for a,b in zip(x,y))/(len(x)-2)/ss)
        return dict(beta=beta,df_t_stat=beta/se if se else None,
                    half_life_bars=-math.log(2)/math.log1p(beta) if -1<beta<0 else None),0
    def ratios():
        r = s.returns[-60:]
        downside = math.sqrt(fmean(min(x,0)**2 for x in r))
        sd = pstdev(r)
        return dict(sharpe=fmean(r)/sd if sd else None,sortino=fmean(r)/downside if downside else None),0
    def drawdown():
        peak,dd = s.c[0],0.
        for x in s.c:
            peak = max(peak,x)
            dd = max(dd,1-x/peak)
        return 100*dd,0
    def autocorr():
        a,b = s.returns[-61:-1],s.returns[-60:]
        sd = pstdev(a)*pstdev(b)
        if not sd: raise ValueError('Constant returns; correlation undefined.')
        return fmean((x-fmean(a))*(y-fmean(b)) for x,y in zip(a,b))/sd,0
    def kalman():
        # Local level model in log-price, Q/R = 0.01.
        x,p = math.log(s.c[0]),1.
        for v in s.c[1:]:
            p += .01
            k = p/(1+p)
            x += k*(math.log(v)-x)
            p *= 1-k
        return s.relative(math.exp(x))
    def zscore():
        mean,sd = fmean(s.c[-20:]),pstdev(s.c[-20:])
        z = divide(s.p-mean,sd)
        return z,-z/3
    def tails():
        xs = sorted(s.returns[-100:])[:5]
        return dict(var_loss_pct=-100*xs[-1],cvar_loss_pct=-100*fmean(xs)),0
    yield 'Log return distribution (60)',61,distribution
    yield 'Z-score (20)',20,zscore
    yield 'Close percentile rank (100)',100,lambda:(100*sum(x<=s.p for x in s.c[-100:])/100,0)
    yield 'Hurst log-variance slope (128)',128,lambda:(hurst(s.c),0)
    yield 'Return autocorrelation (lag 1)',62,autocorr
    yield 'Dickey-Fuller regression (0 lags)',61,reversion
    yield 'Sharpe / Sortino per bar (60)',61,ratios
    yield 'Maximum close drawdown %',2,drawdown
    yield 'Historical VaR / CVaR 95% (100)',101,tails
    yield 'Kalman local level',2,kalman
