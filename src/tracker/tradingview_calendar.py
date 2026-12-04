"""Collect factual events exposed by TradingView's public economic calendar.

No account, cookies, subscription, proxies or challenge bypass. This is an
undocumented web endpoint: access failures remain explicit source-health errors.
"""
import hashlib
import json
import math
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlencode

SOURCE = 'TradingView Calendar'
INTERVAL = 900
PAGE = 'https://www.tradingview.com/economic-calendar/'
ENDPOINT = 'https://economic-calendar.tradingview.com/events'
MAX_BYTES = 2_000_000
COUNTRY_CURRENCIES = {
    'US':'USD', 'EU':'EUR', 'DE':'EUR', 'FR':'EUR', 'IT':'EUR', 'ES':'EUR',
    'AT':'EUR', 'BE':'EUR', 'CY':'EUR', 'EE':'EUR', 'FI':'EUR', 'GR':'EUR',
    'HR':'EUR', 'IE':'EUR', 'LT':'EUR', 'LU':'EUR', 'LV':'EUR', 'MT':'EUR',
    'NL':'EUR', 'PT':'EUR', 'SI':'EUR', 'SK':'EUR', 'GB':'GBP', 'JP':'JPY', 'CH':'CHF', 'CA':'CAD', 'AU':'AUD', 'NZ':'NZD',
    'CN':'CNY', 'IN':'INR', 'KR':'KRW', 'MX':'MXN', 'BR':'BRL', 'ZA':'ZAR',
    'TR':'TRY', 'ID':'IDR', 'RU':'RUB', 'SA':'SAR', 'SG':'SGD', 'HK':'HKD',
}


def parse(raw, now):
    if len(raw) > MAX_BYTES:
        raise ValueError('TradingView calendar exceeds 2 MB')
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get('status') != 'ok' or not isinstance(data.get('result'), list):
        raise ValueError('Invalid TradingView calendar response')
    out = []
    for row in data['result']:
        if not isinstance(row, dict):
            continue
        try:
            stamp = datetime.fromisoformat(str(row.get('date', '')).replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                continue  # Never guess UTC or local time for an ambiguous date.
            scheduled = stamp.timestamp()
            if not math.isfinite(scheduled) or abs(scheduled-now) > 14*86400:
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        title = str(row.get('title') or '').strip()[:1000]
        country = str(row.get('country') or '').upper()[:10]
        identity = str(row.get('id') or '')
        if not title or not identity or not country:
            continue
        currency = COUNTRY_CURRENCIES.get(country, '')
        supplied_currency = row.get('currency')
        if isinstance(supplied_currency, str) and len(supplied_currency)==3 and supplied_currency.isalpha():
            currency = supplied_currency.upper()
        def value(name):
            v = row.get(name)
            if v is None or isinstance(v, (dict,list,bool)):
                return ''
            if isinstance(v, (int,float)) and not math.isfinite(v):
                return ''
            return str(v)[:100]
        actual, forecast, previous = value('actual'), value('forecast'), value('previous')
        key = hashlib.sha256((SOURCE+'\n'+identity).encode()).hexdigest()
        importance = row.get('importance')
        level = {-1:'Low',0:'Medium',1:'High'}.get(importance, 'Unknown') if type(importance) in (int, float) else 'Unknown'
        out.append(dict(id=key, provider_id=identity, title=title, source=SOURCE, category='Macro',
            url=PAGE, published=None, scheduled=scheduled, record_type='calendar',
            country=country, currency=currency, calendar_impact=level,
            actual=actual, forecast=forecast, previous=previous, unit=value('unit'),
            period=value('period'), release_source=str(row.get('source') or '')[:200],
            summary='Actual: %s · Forecast: %s · Previous: %s' % (actual or '—',forecast or '—',previous or '—'),
            first_seen=now, last_seen=now))
    return out


def fetch(now):
    import news_transport

    def date(stamp):
        return datetime.fromtimestamp(stamp, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
    params = urlencode({'from':date(now-86400), 'to':date(now+7*86400), 'minImportance':-1})
    headers = {
        'Origin':'https://www.tradingview.com', 'Referer':PAGE, 'Accept':'application/json',
        'User-Agent':'AutoGuard public calendar reader'}
    items = parse(news_transport.read(ENDPOINT+'?'+params, headers), now)
    if not items:
        raise ValueError('No usable public calendar events returned')
    return SOURCE, items, ''
