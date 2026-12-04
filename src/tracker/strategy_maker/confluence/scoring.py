from statistics import fmean
from itertools import combinations


def combine(frames,primary,expected,news,weights):
    summaries,all_scores,conflicts,factors = {},{},[],[]
    for frame,data in frames.items():
        groups = {}
        directional = []
        for row in data['rows']:
            if row['value'] is None: continue
            groups.setdefault(row['category'],[]).append(row['signal'])
        regime = data['snapshot']['regime']
        modifiers = weights['regime'].get(regime,{})
        scores = {k:fmean(v) for k,v in groups.items()}
        for k,v in scores.items():
            weight = weights['category'][k]*modifiers.get(k,1)
            if weight:
                directional.append((v,weight))
                factors.append(dict(timeframe=frame,category=k,score=round(100*v,2)))
            all_scores.setdefault(k,[]).append((v,weights['primary_frame_weight'] if frame==primary else 1))
        bias = weighted(directional)
        summaries[frame] = dict(bias=round(100*bias,2) if bias is not None else None,regime=regime,
                                categories={k:round(100*v,2) for k,v in scores.items()})
        obv = next((r for r in data['rows'] if r['name']=='OBV'),None)
        if obv and (data['snapshot']['change_pct'] or 0)*obv['signal']<0:
            conflicts.append(f'{frame} price change opposes five-bar OBV flow.')
    votes = [(k,v['bias']/100) for k,v in summaries.items() if v['bias'] is not None]
    for (a,x),(b,y) in combinations(votes,2):
        if x*y<0:
            conflicts.append(f'{a} {"bullish" if x>0 else "bearish"} vs {b} {"bullish" if y>0 else "bearish"}.')
    alignment = abs(sum(int(v>0)-int(v<0) for _,v in votes))/len(votes) if votes else None
    bias = weighted([(v,weights['primary_frame_weight'] if k==primary else 1) for k,v in votes])
    sentiment = news['sentiment']
    if news['status']=='unavailable':
        sentiment = (news.get('market_implied') or {}).get('price_volume_proxy')
    if bias is not None and sentiment is not None:
        w = weights['sentiment_weight']
        bias = bias*(1-w)+sentiment*w
    available = [r for f in frames.values() for r in f['rows']]
    coverage = sum(r['value'] is not None for r in available)/max(1,len(available))
    confidence = (alignment or 0)*len(votes)/expected*coverage
    if news['status']=='unavailable': confidence *= weights['missing_news_confidence']
    factors.sort(key=lambda r:r['score'])
    return (dict(frames=summaries,alignment=alignment),
            dict(overall_bias=round(100*bias,2) if bias is not None else None,confidence=round(confidence,3),
                 category_scores={k:round(100*weighted(v),2) for k,v in all_scores.items()},
                 conflicts=conflicts,bullish_factors=[f for f in reversed(factors) if f['score']>0][:5],
                 bearish_factors=[f for f in factors if f['score']<0][:5]))


def weighted(pairs):
    total = sum(w for _,w in pairs)
    return sum(v*w for v,w in pairs)/total if total else None
