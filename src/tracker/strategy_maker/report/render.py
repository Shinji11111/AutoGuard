"""One public-market snapshot drives all exports and provider messages."""
import json
from datetime import datetime, timezone
from ..confluence.scoring import combine
from ..structure.levels import prior_levels, ranked

LEGEND = ('All timestamps are UTC. Candle times identify bar opens; last_closed_at is the scheduled close. '
          'Price values are quoted per instrument; volume is MT5 tick count. Signal ranges from -1 (bearish) '
          'to +1 (bullish); strength is its magnitude. A neutral reading can be nondirectional. '
          'Null means unavailable. Bias ranges from -100 to +100. Confidence and pattern strengths '
          'are descriptive agreement scores, not probabilities. All price levels are research references.')


def iso(ts):
    return datetime.fromtimestamp(ts,timezone.utc).isoformat().replace('+00:00','Z')


def risk(levels, price, atr, percentile):
    below = next((x['price'] for x in levels if x['role']=='support' and x['price']<price),None)
    above = next((x['price'] for x in levels if x['role']=='resistance' and x['price']>price),None)
    ratio = (above-price)/(price-below) if above is not None and below is not None else None
    return dict(atr_stop_distances=[atr,2*atr] if atr else None,long_invalidation=below,
                short_invalidation=above,long_reward_to_risk=ratio,short_reward_to_risk=1/ratio if ratio else None,
                volatility_size_multiplier=0.5 if percentile is not None and percentile>=85 else 1 if percentile is not None else None,
                size_hint='Illustrative fixed-risk units relative to a 1 ATR stop. At or above the 85th volatility percentile the example uses 2 ATR.' if atr else None)


def assemble(symbol,primary,instrument,frames,quality,daily,news,now,weights,categories,benchmarks):
    selected = frames[primary]
    snapshot = selected['snapshot']
    implied = dict(selected['implied'] or {})
    momentum = {k:d['implied']['momentum'] for k,d in frames.items() if d['implied']}
    implied.update(momentum_by_frame=momentum,momentum_disagreement=bool(momentum and min(momentum.values())<0<max(momentum.values())),
                   benchmark=benchmarks.get(primary),correlation_break=benchmarks.get(primary,{}).get('correlation_break'),
                   benchmark_status='Matched return intervals' if primary in benchmarks else 'No aligned benchmark available.')
    if implied.get('price_volume_proxy') is not None:
        proxy = .75*implied['price_volume_proxy']+.25*sum(momentum.values())/len(momentum)
        if implied['momentum_disagreement']: proxy *= .75
        if implied['correlation_break']: proxy *= .75
        implied['price_volume_proxy'] = proxy
    if news['status']=='unavailable':
        news = dict(news,market_implied=implied,interpretation='News unavailable. Confidence reduced. The proxy uses price and tick volume only.')
    mtf,score = combine(frames,primary,len(quality),news,weights)
    day = datetime.fromtimestamp(quality[primary]['last_closed_at'],timezone.utc).date()
    levels = list(selected['levels'])
    if 'structure' in categories:
        levels.extend(prior_levels(daily,day))
    levels = ranked(levels,snapshot['price'],snapshot['atr'])
    limitations = [f'{frame}: {q["warning"]}' for frame,q in quality.items() if q['warning']]
    if news['status']=='unavailable': limitations.append(news['reason'])
    if news['calendar_status']=='unavailable': limitations.append('Relevant economic calendar coverage is unverified.')
    readings = [row for data in frames.values() for row in data['rows']]
    missing = [dict(name=r['name'],timeframe=r['timeframe'],reason=r['notes']) for r in readings if r['value'] is None]
    report = dict(schema_version='1.0',legend=LEGEND,
                  meta=dict(symbol=symbol,asset_class=instrument['category'],generated_at=iso(now),primary_timeframe=primary,
                            timeframes_used=list(frames),enabled_categories=list(categories),data_source='MT5 broker OHLC and tick volume',
                            last_closed_at=iso(quality[primary]['last_closed_at']),data_quality=quality),
                  market_snapshot=snapshot,key_levels=levels,patterns=selected['patterns'],multi_timeframe=mtf,news=news,
                  confluence=score,risk_context=risk(levels,snapshot['price'],snapshot['atr'],snapshot['volatility_percentile']),
                  limitations=dict(coverage=limitations,unavailable_indicators=missing))
    for category in ('trend','momentum','volatility','volume','statistics','cycle','structure','pattern_readings'):
        wanted = 'patterns' if category=='pattern_readings' else category
        report[category] = [r for r in readings if r['category']==wanted]
    return report


def markdown(report,mode):
    compact = mode=='compact'
    primary = report['meta']['primary_timeframe']
    lines = ['# '+report['meta']['symbol']+' · '+primary,report['legend'],'Schema '+report['schema_version']]
    for key,value in report.items():
        if key in ('schema_version','legend'): continue
        if compact and key in ('trend','momentum','volatility','volume','statistics','cycle','structure','pattern_readings'):
            value = {r['name']:[r['value'],r['signal']] for r in value if r['timeframe']==primary and r['value'] is not None}
        if compact and key in ('key_levels','patterns'): value = value[:12]
        if compact and key=='news':
            value = dict(value,items=value['items'][:8],upcoming_events=value['upcoming_events'][:8])
        if compact and key=='limitations':
            value = dict(coverage=value['coverage'],unavailable_count=len(value['unavailable_indicators']))
        if compact and key=='meta':
            value = dict(value,data_quality={k:{a:x.get(a) for a in ('count','last_closed_at','warning')} for k,x in value['data_quality'].items()})
        lines.extend(['','## '+key,json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))])
    if compact:
        lines.insert(3,'Primary readings are [value, signal]. Other frames are summarized. Up to 12 nearest levels/patterns and 8 headlines/events shown.')
    return '\n'.join(lines)
