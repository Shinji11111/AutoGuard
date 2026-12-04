from statistics import fmean
from news_context import calendar_relevant
from news_intelligence import impact


def collect(provider, instrument, now, enabled):
    result = dict(status='unavailable',reason='',items=[],sentiment=None,upcoming_events=[],
                  window_start=now-86400,window_end=now,calendar_status='unavailable')
    if not enabled:
        return dict(result,reason='News switched off for this report.')
    try:
        snapshot = provider()
    except (ValueError,RuntimeError,OSError,KeyError):
        return dict(result,reason='Public news archive could not be read.')
    seen = set()
    for a in snapshot.get('calendar',[]):
        if now<=a['scheduled']<=now+7*86400 and calendar_relevant(a,instrument):
            result['calendar_status'] = 'available'
            if a.get('calendar_impact')=='High':
                result['upcoming_events'].append({k:a.get(k) for k in ('title','source','scheduled','currency','calendar_impact')})
    for a in snapshot.get('items',[]):
        ts = a.get('published')
        key = (a.get('source'),a.get('title'))
        if not ts or not (now-86400<=ts<=now) or key in seen: continue
        hit = impact(a,instrument)
        if hit is None: continue
        seen.add(key)
        result['items'].append(dict(headline=a['title'],source=a['source'],timestamp=ts,
                                    sentiment=hit['sign']*hit['weight']))
    result['items'].sort(key=lambda r:r['timestamp'],reverse=True)
    if result['items']:
        result.update(status='available',sentiment=fmean(r['sentiment'] for r in result['items']))
    else:
        result['reason'] = ('Public feed unavailable or stale; ' if snapshot.get('stale') else '')+'no matching headlines in the past 24 hours.'
    return result
