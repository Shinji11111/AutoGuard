"""Public-price structure outcomes, separate from trades, accounts and AI research."""
import math


def measure(payload):
    bars=payload['candles'];zones=payload['zones']
    if len(bars)>100000 or len(zones)>10000:raise ValueError('Structure sample too large')
    # Input must explicitly distinguish the forming candle. Metrics never confirm it.
    # Preserve supplied older context: a break before the default 2,000-candle
    # window must not resurrect a zone confirmed before that window.
    closed=[b for b in bars if b.get('completed') is True]
    if not closed:raise ValueError('Provide completed candles')
    if any(b['time']<=a['time'] for a,b in zip(closed,closed[1:])):raise ValueError('Candles must be chronological')
    for bar in closed:
        if not all(math.isfinite(bar[k]) and bar[k]>0 for k in ('low','high','close')) or not bar['low']<=bar['close']<=bar['high']:
            raise ValueError('Invalid completed candle')
    rows=[]
    for zone in zones:
        low,high=zone['low'],zone['high'];support=zone['support'];confirmed=zone['confirmed_time']
        if not isinstance(support,bool) or not all(math.isfinite(v) and v>0 for v in (low,high,confirmed)) or high<low:raise ValueError('Invalid confirmed zone')
        later=[b for b in closed if b['time']>confirmed];touched=False;broken=None;ambiguous=False
        for bar in later:
            touch=bar['low']<=high and bar['high']>=low
            broken_close=bar['close']<low if support else bar['close']>high
            if broken_close:
                broken=bar['time'];ambiguous=touch;break
            touched|=touch
        outcome='retired' if broken else 'intact after touch' if touched else 'untested'
        rows.append(dict(source=zone.get('source','unclassified'),low=low,high=high,confirmed_time=confirmed,
                         outcome=outcome,retired_at=broken,intrabar_order_ambiguous=ambiguous,
                         newer_completed_candles=len(later)))
    groups={}
    for row in rows:
        bucket=groups.setdefault(row['source'],dict(samples=0,retired=0,intact_after_touch=0,untested=0,ambiguous=0))
        bucket['samples']+=1;bucket[row['outcome'].replace(' ','_')]+=1;bucket['ambiguous']+=int(row['intrabar_order_ambiguous'])
    return dict(model='Completed-price structure outcomes; no trade correlation',loaded_candles=len(closed),
                requested_candles=2000,default_window_candles=min(len(closed),2000),groups=groups,zones=rows,
                limitation='Confirmation timestamps must come from a closed-candle detector; outcomes are not trade profitability or entry authority.')
