"""Additional causal signal families for research; never used by live execution.

All output points use only candles through that index. Indicator periods are
explicit research parameters, not structure-history truncation limits.
"""
import math
from collections import deque


def calculate(bars, p, number, sma):
    kind = p['indicator']
    v = [b['close'] for b in bars]
    count = len(v)
    sig, values = [0]*count, [None]*count
    n = number(p.get('period', 20), 2, 250, 'Period', True)
    if kind == 'donchian':
        upper, lower = [None]*count, [None]*count
        highs, lows = deque(), deque()
        position = 0
        for i, b in enumerate(bars):
            while highs and highs[0] < i-n: highs.popleft()
            while lows and lows[0] < i-n: lows.popleft()
            if i >= n:
                upper[i], lower[i] = bars[highs[0]]['high'], bars[lows[0]]['low']
                if b['close'] > upper[i]: position = 1
                elif b['close'] < lower[i]: position = -1
                sig[i] = position
            while highs and bars[highs[-1]]['high'] <= b['high']: highs.pop()
            while lows and bars[lows[-1]]['low'] >= b['low']: lows.pop()
            highs.append(i); lows.append(i)
        return sig, [dict(label='Prior channel high',values=upper),dict(label='Prior channel low',values=lower)]
    if kind == 'momentum':
        threshold = number(p.get('threshold', .1), 0, 100, 'ROC threshold (%)')
        for i in range(n,count):
            values[i] = 100*(v[i]/v[i-n]-1)
            sig[i] = 1 if values[i]>threshold else -1 if values[i]<-threshold else 0
        return sig, [dict(label='Rate of change (%)',values=values,axis='unbounded')]
    if kind == 'stochastic':
        low = number(p.get('lower',20),1,49,'Oversold')
        high = number(p.get('upper',80),51,99,'Overbought')
        position = 0
        for i in range(n-1,count):
            window = bars[i-n+1:i+1]
            hi,lo = max(b['high'] for b in window),min(b['low'] for b in window)
            values[i] = 100*(v[i]-lo)/(hi-lo) if hi>lo else 50
            if values[i]<low: position=1
            elif values[i]>high: position=-1
            elif (position==1 and values[i]>=50) or (position==-1 and values[i]<=50): position=0
            sig[i]=position
        return sig,[dict(label='Stochastic %K',values=values,axis='oscillator')]
    deviation = number(p.get('deviation',2),.5,4,'Deviation')
    if kind == 'zscore':
        means=sma(v,n)
        position=0
        for i in range(n-1,count):
            std=math.sqrt(sum((x-means[i])**2 for x in v[i-n+1:i+1])/n)
            values[i]=(v[i]-means[i])/std if std else 0
            if values[i]<-deviation: position=1
            elif values[i]>deviation: position=-1
            elif (position==1 and values[i]>=0) or (position==-1 and values[i]<=0): position=0
            sig[i]=position
        return sig,[dict(label='Rolling Z-score',values=values,axis='unbounded')]
    # Choosing real volume based on future observations would violate causality.
    # Use an explicit source, defaulting to tick volume for OTC broker histories.
    volume_key=p.get('volume_source','tick_volume')
    if volume_key not in ('tick_volume','real_volume'):raise ValueError('Invalid VWAP volume source')
    if not any(b.get(volume_key,0)>0 for b in bars):raise ValueError('VWAP selected volume source is unavailable')
    total=mean=m2=0
    day=None
    upper,lower=[None]*count,[None]*count
    for i,b in enumerate(bars):
        bucket=b['time']//86400
        if day!=bucket:total=mean=m2=0;day=bucket
        weight=b.get(volume_key,0)
        if weight<=0:continue
        typical=(b['high']+b['low']+b['close'])/3
        new_total=total+weight;delta=typical-mean
        mean+=weight*delta/new_total;m2+=weight*delta*(typical-mean);total=new_total
        std=math.sqrt(max(0,m2/total))
        values[i]=mean;upper[i]=mean+deviation*std;lower[i]=mean-deviation*std
        sig[i]=1 if v[i]<lower[i] else -1 if v[i]>upper[i] else 0
    return sig,[dict(label='UTC session VWAP ('+volume_key+')',values=values),
                dict(label='VWAP upper',values=upper),dict(label='VWAP lower',values=lower)]
