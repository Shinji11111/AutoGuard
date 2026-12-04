"""Confirmed chart shapes using alternating five-bar fractals and closed breaks."""


def formations(s,points):
    if not s.atr: return []
    alternating = []
    for p in points:
        if alternating and alternating[-1][0]==p[0]:
            continue
        if alternating and alternating[-1][1]==p[1]:
            better = p[2]>alternating[-1][2] if p[1]=='high' else p[2]<alternating[-1][2]
            if better: alternating[-1]=p
        else: alternating.append(p)
    if len(alternating)<3: return []
    out = []
    a,neck,b = alternating[-3:]
    def add(name,direction,strength,start,end):
        out.append(dict(name=name,signal=direction*strength,confidence=strength,
                        start=s.bars[start]['time'],time=s.bars[end]['time'],price=s.c[end]))
    def breakout(peak,neckline,sign):
        # Only a close on this latest bar confirms the shape. A previously
        # invalidated shape cannot later become a breakout.
        return (sign*(s.c[-2]-neckline)<=0<sign*(s.p-neckline) and
                not any(sign*(x-peak)<-s.atr*.25 for x in s.c[b[0]+1:-1]))
    sign = -1 if b[1]=='high' else 1
    depth = abs(b[2]-neck[2])
    if depth>=s.atr and abs(a[2]-b[2])<=.5*s.atr and breakout(b[2],neck[2],sign):
        add('Double top breakout' if sign<0 else 'Double bottom breakout',sign,.75,a[0],len(s.c)-1)
    if len(alternating)>=5:
        left,n1,head,n2,right = alternating[-5:]
        if (sign*(left[2]-head[2])>.5*s.atr and sign*(right[2]-head[2])>.5*s.atr
                and abs(left[2]-right[2])<.75*s.atr and abs(n1[2]-n2[2])<s.atr
                and breakout(head[2],(n1[2]+n2[2])/2,sign)):
            add('Head and shoulders breakout' if sign<0 else 'Inverse head and shoulders breakout',
                sign,.8,left[0],len(s.c)-1)
    highs = [p for p in alternating if p[1]=='high'][-3:]
    lows = [p for p in alternating if p[1]=='low'][-3:]
    if len(highs)<3 or len(lows)<3: return out
    def line(points):
        first,middle,last = points
        slope = (last[2]-first[2])/(last[0]-first[0])
        residual = abs(middle[2]-first[2]-slope*(middle[0]-first[0]))
        return slope,last[2]+slope*(len(s.c)-1-last[0]),residual
    hi,top,err_h = line(highs)
    lo,bottom,err_l = line(lows)
    start = max(highs[0][0],lows[0][0])
    duration = len(s.c)-start
    if max(err_l,err_h)>.5*s.atr or not bottom<=s.p<=top: return out
    flat = .5*s.atr/duration
    if abs(hi)<=flat and abs(lo)<=flat: name='Horizontal range'
    elif hi < lo-flat and (abs(hi)<=flat or abs(lo)<=flat or hi<0<lo): name='Converging triangle'
    elif hi < lo-flat and hi*lo>0: name='Rising wedge' if hi>0 else 'Falling wedge'
    elif abs(hi-lo)<=flat: name='Parallel channel'
    else: return out
    add(name,0,.6,start,len(s.c)-1)
    out[-1].update(upper=top,lower=bottom)
    if name=='Parallel channel' and start>=duration:
        pole = s.c[start]-s.c[start-duration]
        retracement = max(s.h[start:])-min(s.l[start:])
        if abs(pole)>=3*s.atr and retracement<=.5*abs(pole) and pole*(hi+lo)<0:
            add('Bull flag setup' if pole>0 else 'Bear flag setup',1 if pole>0 else -1,.6,start-duration,len(s.c)-1)
    return out
