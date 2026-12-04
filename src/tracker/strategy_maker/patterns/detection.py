"""Heuristic pattern strengths indicate rule matches, never win probabilities."""


def candles(s):
    b = s.bars[-1]
    o,h,l,c = (b[k] for k in ('open','high','low','close'))
    body,span = abs(o-c),h-l
    lower,upper = min(c,o)-l,h-max(c,o)
    out = []
    direction = 1 if c>o else -1 if c<o else 0
    def add(name,side,score=.65):
        out.append(dict(name=name,signal=side*score,confidence=score,time=b['time'],price=c))
    if not span: return out
    if body<=.1*span: add('Doji',0)
    if body>=.9*span: add('Marubozu',direction)
    if body and lower>=2*body and upper<=.15*span: add('Hammer shape',1)
    if body and upper>=2*body and lower<=.15*span: add('Shooting star shape',-1)
    if len(s.c)<2: return out
    a = s.bars[-2]
    ao,ac = a['open'],a['close']
    opposite = (ac-ao)*(c-o)<0
    if opposite and body>abs(ac-ao) and min(o,c)<=min(ao,ac) and max(o,c)>=max(ao,ac):
        add('Engulfing',direction,.8)
    if opposite and min(o,c)>min(ao,ac) and max(o,c)<max(ao,ac):
        add('Harami',direction)
    if opposite and (o<=ac and (ao+ac)/2<c<ao if direction>0 else o>=ac and ao<c<(ao+ac)/2):
        add('Piercing line' if direction>0 else 'Dark cloud cover',direction)
    if opposite and s.atr and abs((a['low']-l) if direction>0 else (a['high']-h))<.05*s.atr:
        add('Tweezer bottom' if direction>0 else 'Tweezer top',direction)
    if len(s.c)<3: return out
    first = s.bars[-3]
    fd = first['close']-first['open']
    if direction*fd<0 and abs(ac-ao)<.35*abs(fd) and direction*(c-(first['open']+first['close'])/2)>0 and direction*(ac-first['close'])<=0:
        add('Morning star' if direction>0 else 'Evening star',direction,.75)
    bars = s.bars[-3:]
    if direction and all(direction*(v['close']-v['open'])>.5*(v['high']-v['low']) for v in bars) and all(
            min(a['open'],a['close'])<=v['open']<=max(a['open'],a['close']) and direction*(v['close']-a['close'])>0
            for a,v in zip(bars,bars[1:])):
        add('Three soldiers' if direction>0 else 'Three crows',direction,.8)
    return out


def divergences(s,points,*,active_only=False):
    result = []
    for side in ('low','high'):
        pair = [p for p in points if p[1]==side][-2:]
        if len(pair)<2: continue
        (a,_,p),(b,_,q) = pair
        confirmed = b+2
        if confirmed>=len(s.c): continue
        sign = 1 if side=='low' else -1
        if active_only:
            # Allow the latest confirmation and one completed bar of follow-through.
            if confirmed<len(s.c)-2 or any((close-q)*sign<0 for close in s.c[confirmed+1:]):
                continue
        for name,values,offset in [('RSI',s.rsi,0),('MACD',s.macd,25),('Stochastic',s.k,13),('OBV',s.obv,0)]:
            if a<offset or values[a-offset] is None or (name=='OBV' and not any(s.v)): continue
            change = values[b-offset]-values[a-offset]
            if (q-p)*change>=0: continue
            kind = 'regular' if sign*(q-p)<0 else 'hidden'
            result.append(dict(name=f'{name} {kind} divergence',signal=.6*sign,
                               confidence=.6,time=s.bars[b]['time'],confirmed_at=s.bars[confirmed]['time'],price=q))
    return result
