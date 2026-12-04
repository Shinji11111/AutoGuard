"""Incremental Lab indicators. Only append completed candles; no future array."""
import math
from collections import deque


class Average:
    def __init__(self,n,exponential=False):
        self.n=n;self.exponential=exponential;self.window=deque();self.total=0.;self.value=None

    def append(self,x):
        if self.exponential and self.value is not None:
            alpha=2/(self.n+1)
            self.value=alpha*x+(1-alpha)*self.value
        else:
            self.window.append(x);self.total+=x
            if len(self.window)>self.n:self.total-=self.window.popleft()
            if len(self.window)==self.n:self.value=self.total/self.n
        return self.value


class Indicator:
    def __init__(self,p):
        from research import signals
        # Run the existing parameter validator; synthetic values are discarded.
        signals([dict(time=1704067200+i*60,open=1.,high=1.,low=1.,close=1.,tick_volume=1,real_volume=1) for i in range(300)],p)
        self.parts=[Indicator(x) for x in p['indicators']] if p.get('indicators') else []
        self.p=p;self.kind=p.get('indicator','ema');self.i=-1;self.position=0
        if self.parts:return
        # Batch validation accepts integral numeric strings (including 14.0).
        # Ignore parameters belonging to other families, just as batch does.
        averages=self.kind in ('sma','ema','macd')
        self.n=20 if averages else int(float(p.get('period',14 if self.kind=='rsi' else 20)))
        self.window=deque(maxlen=self.n+1);self.previous=None;self.g=self.l=0.
        self.fast=Average(int(float(p.get('fast',12))) if averages else 12,self.kind!='sma')
        self.slow=Average(int(float(p.get('slow',26))) if averages else 26,self.kind!='sma')
        self.macd=Average(int(float(p.get('signal',9))) if self.kind=='macd' else 9,True);self.mean=Average(self.n)
        self.day=None;self.total=self.vmean=self.m2=0.

    def append(self,b):
        if self.parts:
            votes=[x.append(b) for x in self.parts]
            threshold=len(votes) if self.p.get('combine','all')=='all' else len(votes)//2+1
            return 1 if votes.count(1)>=threshold else -1 if votes.count(-1)>=threshold else 0
        self.i+=1;i=self.i;c=b['close'];kind=self.kind;p=self.p;n=self.n
        old=list(self.window);self.window.append(b);window=list(self.window)[-n:]
        if kind in ('sma','ema','macd'):
            a=self.fast.append(c);z=self.slow.append(c)
            if a is None or z is None:return 0
            if kind=='macd':
                a=a-z;z=self.macd.append(a)
                if z is None:return 0
            return 1 if a>z else -1 if a<z else 0
        if kind=='rsi':
            if self.previous is None:self.previous=c;return 0
            gain=max(c-self.previous,0);loss=max(self.previous-c,0);self.previous=c
            if i<=n:
                self.g+=gain;self.l+=loss
                if i==n:self.g/=n;self.l/=n
            else:self.g=(self.g*(n-1)+gain)/n;self.l=(self.l*(n-1)+loss)/n
            if i<n:return 0
            value=50 if self.g==self.l==0 else 100 if self.l==0 else 100-100/(1+self.g/self.l)
            return self.reversal(value,float(p.get('lower',30)),float(p.get('upper',70)),50)
        if kind=='donchian':
            if i<n:return 0
            if c>max(x['high'] for x in old[-n:]):self.position=1
            elif c<min(x['low'] for x in old[-n:]):self.position=-1
            return self.position
        if kind=='momentum':
            if i<n:return 0
            value=100*(c/self.window[0]['close']-1);threshold=float(p.get('threshold',.1))
            return 1 if value>threshold else -1 if value<-threshold else 0
        if kind=='stochastic':
            if i<n-1:return 0
            hi=max(x['high'] for x in window);lo=min(x['low'] for x in window)
            value=100*(c-lo)/(hi-lo) if hi>lo else 50
            return self.reversal(value,float(p.get('lower',20)),float(p.get('upper',80)),50)
        if kind in ('bollinger','zscore'):
            mean=self.mean.append(c)
            if mean is None:return 0
            std=math.sqrt(sum((x['close']-mean)**2 for x in window)/n);dev=float(p.get('deviation',2))
            if kind=='bollinger':return self.reversal(c,mean-dev*std,mean+dev*std,mean)
            return self.reversal((c-mean)/std if std else 0,-dev,dev,0)
        day=b['time']//86400
        if day!=self.day:self.day=day;self.total=self.vmean=self.m2=0.
        weight=b.get(p.get('volume_source','tick_volume'),0)
        if weight<=0:return 0
        typical=(b['high']+b['low']+c)/3;total=self.total+weight;delta=typical-self.vmean
        self.vmean+=weight*delta/total;self.m2+=weight*delta*(typical-self.vmean);self.total=total
        std=math.sqrt(max(0,self.m2/total));dev=float(p.get('deviation',2))
        return 1 if c<self.vmean-dev*std else -1 if c>self.vmean+dev*std else 0

    def reversal(self,value,low,high,middle):
        if value<low:self.position=1
        elif value>high:self.position=-1
        elif (self.position==1 and value>=middle) or (self.position==-1 and value<=middle):self.position=0
        return self.position


class Proposals:
    """Same close-to-next-open mapping as execution.run, calculated on demand."""
    def __init__(self,execution_bars,signal_bars,seconds,settings):
        self.execution_bars=execution_bars;self.signal_bars=signal_bars;self.seconds=seconds
        self.indicator=Indicator(settings);self.cursor=0;self.last=-1;self.direction=settings.get('direction','both')
        if self.direction not in ('both','long','short'):raise ValueError('Invalid direction')

    def __getitem__(self,index):
        if index<=self.last:raise ValueError('Replay proposals must advance chronologically')
        self.last=index;now=self.execution_bars[index+1]['time'];value=0
        while self.cursor<len(self.signal_bars) and self.signal_bars[self.cursor]['time']+self.seconds<=now:
            b=self.signal_bars[self.cursor]
            signal=self.indicator.append(b)
            value=signal if b['time']+self.seconds>self.execution_bars[index]['time'] else 0
            self.cursor+=1
        return max(0,value) if self.direction=='long' else min(0,value) if self.direction=='short' else value
