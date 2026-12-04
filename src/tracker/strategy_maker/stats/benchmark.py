"""Match return intervals exactly, including each interval's starting timestamp."""
import math
from statistics import fmean


def compare(bars,benchmark):
    def returns(rows):
        return {(a['time'],b['time']):math.log(b['close']/a['close']) for a,b in zip(rows,rows[1:])}
    a,b = returns(bars),returns(benchmark)
    common = sorted(a.keys() & b.keys())
    if len(common)<60 or not bars or common[-1][1]!=bars[-1]['time']:
        return None
    def sample(keys):
        xs,ys = [a[k] for k in keys],[b[k] for k in keys]
        mx,my = fmean(xs),fmean(ys)
        xx,yy = sum((x-mx)**2 for x in xs),sum((y-my)**2 for y in ys)
        xy = sum((x-mx)*(y-my) for x,y in zip(xs,ys))
        return (max(-1.,min(1.,xy/math.sqrt(xx*yy))) if xx and yy else None,
                xy/yy if yy else None)
    recent,beta = sample(common[-20:])
    prior,_ = sample(common[-60:-20])
    if recent is None or prior is None: return None
    return dict(correlation_20=recent,beta_20=beta,prior_correlation_40=prior,
                correlation_break=abs(recent-prior)>=.5,matched_intervals=60)
