"""Publisher feed archive and explainable, conservative news bias (no orders).

v2: articles become structured events (news_events), events are transmitted to the chosen
instrument, near-duplicate reports are clustered into one corroborated event, and clusters are
fused with evidence-mass shrinkage. The old single-story vote and its +/-100 saturation are gone."""
import atexit
import hashlib
import html
import json
import math
import os
import re
import threading
import time
import news_events
import news_dedup
import news_context
import tradingview_calendar
import news_transport
import social_news
import news_ai
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

POLL_SECONDS = 30
CHECKPOINT_SECONDS = 15 * 60
RETENTION_DAYS = 35
FEEDS = (
    (news_context.FF_SOURCE, 'Macro', news_context.FF_URL),
    (tradingview_calendar.SOURCE, 'Macro', ''),
    ('FXStreet', 'Forex', 'https://www.fxstreet.com/rss/news'),
    ('CNBC Markets', 'Stocks', 'https://www.cnbc.com/id/100003114/device/rss/rss.html'),
    ('CNBC Economy', 'Macro', 'https://www.cnbc.com/id/20910258/device/rss/rss.html'),
    ('CNBC Investing', 'Stocks', 'https://www.cnbc.com/id/15839069/device/rss/rss.html'),
    ('BBC Business', 'Macro', 'https://feeds.bbci.co.uk/news/business/rss.xml'),
    ('Federal Reserve', 'Macro', 'https://www.federalreserve.gov/feeds/press_monetary.xml'),
    ('ECB', 'Macro', 'https://www.ecb.europa.eu/rss/press.html'),
    ('EIA Energy', 'Futures', 'https://www.eia.gov/rss/todayinenergy.xml'),
    ('OilPrice', 'Futures', 'https://oilprice.com/rss/main'),
) + social_news.FEEDS
CURRENCIES = {
    'USD': r'us dollar|u\.s\. dollar|\busd\b|\bdollar\b|\bfed\b|federal reserve',
    'EUR': r'\beuro\b|\beur\b|\becb\b|european central bank',
    'GBP': r'\bsterling\b|british pound|\bgbp\b|\bboe\b|bank of england',
    'JPY': r'\byen\b|\bjpy\b|\bboj\b|bank of japan',
    'CHF': r'swiss franc|\bchf\b|\bsnb\b',
    'CAD': r'canadian dollar|\bcad\b|bank of canada|\bboc\b',
    'AUD': r'australian dollar|\baud\b|\brba\b',
    'NZD': r'new zealand dollar|\bnzd\b|\brbnz\b',
    'CNY': r'\byuan\b|\brenminbi\b|\bpboc\b',
}


def cutoff(now):
    """Rolling retention covers the longest assessment baseline."""
    return now - RETENTION_DAYS * 86400


def clean(value):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', value or ''))).strip()


def valid_url(value):
    try:
        u = urlsplit(value)
        return u.scheme in ('http', 'https') and bool(u.hostname) and not u.username
    except ValueError:
        return False


def parse_feed(raw, source, category, now):
    if len(raw) > 2_000_000:
        raise ValueError('Feed exceeds 2 MB')
    root = ET.fromstring(raw)
    out = []
    for item in root.iter():
        if item.tag.split('}')[-1] not in ('item', 'entry'):
            continue
        fields = {x.tag.split('}')[-1]: x for x in item}
        def value(key):
            x = fields.get(key)
            return ''.join(x.itertext()) if x is not None else ''
        title = clean(value('title'))[:1000]
        link = value('link').strip()
        if not link:
            links = [x for x in item if x.tag.split('}')[-1] == 'link' and x.get('rel', 'alternate') == 'alternate']
            link = links[0].get('href', '') if links else ''
        if not title or not valid_url(link):
            continue
        date = next((value(k).strip() for k in ('pubDate', 'published', 'updated', 'date') if value(k).strip()), '')
        try:
            try:
                d = parsedate_to_datetime(date)
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
                published = d.timestamp()
            except (ValueError, TypeError):
                d = datetime.fromisoformat(date.replace('Z', '+00:00'))
                published = d.replace(tzinfo=timezone.utc).timestamp() if d.tzinfo is None else d.timestamp()
            if not math.isfinite(published) or published > now + 300 or published <= 0:
                published = None
        except (ValueError, TypeError, OverflowError):
            published = None
        summary = clean(value('description') or value('summary'))[:2500]
        key = hashlib.sha256((source + '\n' + link).encode()).hexdigest()
        out.append(dict(id=key, title=title, summary=summary, url=link, source=source,
                        category=category, published=published, first_seen=now, last_seen=now))
    return out


def instrument(info):
    def get(k):
        return getattr(info, k, '') or ''
    name, description, path = get('name'), get('description'), get('path')
    base, quote = get('currency_base'), get('currency_profit')
    text = (name + ' ' + description + ' ' + path).lower()
    # Contract metadata takes precedence over names (including broker suffixes).
    if base in CURRENCIES and quote in CURRENCIES and base != quote:
        kind, topic = 'Forex', ''
    elif re.search(r'(?:^|[\\/])(?:stocks?|shares?|equities)(?:[\\/]|$)', path, re.I):
        kind, topic = 'Stocks', ''
    else:
        topic = next((t for t, pattern in (
            ('gold', r'\bxau|\bgold'), ('silver', r'\bxag|\bsilver'),
            ('oil', r'\bwti|\bbrent|\busoil|\bukoil|crude|\boil\b'),
            ('gas', r'natural gas|\bnatgas'), ('copper', r'copper'),
            ('wheat', r'wheat'), ('corn', r'\bcorn\b'), ('soybean', r'soybean'))
            if re.search(pattern, text)), '')
        if not topic:
            aliases, _, _ = news_context.index_details(name, description, path)
            if aliases or re.search(r'indices|indexes|\bindex', text):
                topic = 'index'
        if 'future' in text or get('expiration_time'):
            kind = 'Futures'
        elif topic == 'index':
            kind = 'Indices'
        elif topic:
            kind = 'Commodities'
        elif 'stock' in text or 'share' in text or 'equit' in text:
            kind = 'Stocks'
        else:
            kind = 'Other'
    return dict(symbol=name, description=description, path=path, base=base, quote=quote,
                category=kind, topic=topic, trade_mode=get('trade_mode'))


def publisher(source):
    if source in social_news.ACCOUNTS:
        return social_news.ACCOUNTS[source][2]
    if source == 'BBC Business':
        return 'BBC'
    return 'CNBC' if source.startswith('CNBC') else source


# Primary publishers are authoritative for the event types they actually announce.
RELIABILITY = {('Federal Reserve', 'policy'): 1.3, ('ECB', 'policy'): 1.3, ('EIA Energy', 'energy'): 1.3}
COMMODITY_TOPICS = ('gold', 'silver', 'oil', 'gas', 'copper', 'wheat', 'corn', 'soybean')
ECHO_VOTE = .5     # how much a price-move echo counts toward the independent-evidence gate (1.0 restores the old behaviour)
M0 = 1.2           # evidence mass at which a unanimous score reaches about 63 of 100
STOP = set('the and for with from that this its into over amid after about says said say will new year week more than'.split())


def reliability(row):
    source = publisher(row['article']['source'])
    expected = {'Federal Reserve': 'USD policy tone', 'ECB': 'EUR policy tone'}
    if source in expected and expected[source] not in row['reason']:
        return 1.0
    if source == 'EIA Energy' and not re.search(r'Energy inventory|Oil supply|Gas supply', row['reason']):
        return 1.0
    return RELIABILITY.get((source, row['etype']), 1.0)


def label_key(key):
    if key.startswith('pair:'): return key[5:8] + '/' + key[8:] + ' pair'
    return key.replace('ccy:', '').replace('eq:', 'equities ')


def effect_on(effects, ins):
    """Signed effect of one event on this instrument and the asset keys that carried it."""
    cat, topic, get = ins['category'], ins['topic'], effects.get
    if cat == 'Forex':
        base, quote = ins['base'], ins['quote']
        keys = [k for k in ('ccy:' + base, 'ccy:' + quote, 'pair:' + base + quote) if k in effects]
        return get('ccy:' + base, 0) - get('ccy:' + quote, 0) + get('pair:' + base + quote, 0), keys
    if topic in COMMODITY_TOPICS:
        return get(topic, 0), [topic] if topic in effects else []
    if topic == 'index':
        _, index_keys, _ = news_context.index_details(ins['symbol'], ins.get('description', ''), ins.get('path', ''))
        used = [k for k in ('eq:global', *index_keys) if k in effects]
        # Specific named-index moves count fully; broad equity/risk effects are shared.
        return sum(get(k, 0) for k in used), used
    return 0, []


COMPANY_UP = re.compile(r'raises? (?:\w+ ){0,2}(?:guidance|outlook|forecast)|boosts? (?:\w+ ){0,2}(?:guidance|outlook|forecast)|record (?:earnings|profits?|revenue|sales)|'
                        r'(?:beats?|tops?|exceeds?) (?:\w+ ){0,2}(?:estimates|expectations|forecasts?)|earnings beat|upgrade[sd]?|strong (?:demand|results)')
COMPANY_DOWN = re.compile(r'(?:cuts?|lowers?) (?:\w+ ){0,2}(?:guidance|outlook|forecast)|profit warning|earnings miss|'
                          r'(?:misses|missed|miss|falls? short of) (?:\w+ ){0,2}(?:estimates|expectations|forecasts?)|downgrade[sd]?|weak (?:demand|results)|'
                          r'cuts? (?:\w+ ){0,3}(?:production|output|sales) (?:targets?|forecasts?)')


def company_contribs(text, ins, scale=1.0):
    ticker = re.split(r'[.#_-]', ins['symbol'])[0].lower()
    company = re.sub(r'\b(inc|corp|corporation|ltd|plc|limited|common|stock|shares|cfd)\b\.?', '', ins['description'].lower()).strip()
    aliases = [a for a in (ticker, company) if len(a) >= 3]
    if not aliases:
        return []
    alias = re.compile('|'.join(r'(?<!\w)' + re.escape(a) + r'(?!\w)' for a in aliases))
    out = []
    for hard in news_events.SPLIT.split(text.lower()):
        for clause in re.split(r',\s+', hard):
            mention = alias.search(clause)
            if not mention or news_events.HEDGE.search(clause):
                continue
            up, down = COMPANY_UP.search(clause), COMPANY_DOWN.search(clause)
            if bool(up) != bool(down):
                sign = 1 if up else -1
                out.append((sign * .85 * scale, dict(etype='company', kind='driver', src='headline',
                    note='Company earnings/guidance ' + ('improvement' if sign > 0 else 'deterioration'), keys=['company'])))
                continue
            verbs = sorted([(m.start(), 1) for m in re.finditer(news_events.UP, clause)] + [(m.start(), -1) for m in re.finditer(news_events.DOWN, clause)])
            signs = {sg for pos, sg in verbs if pos >= mention.end() - 1 and pos - mention.end() <= 70}
            if len(signs) == 1:
                sign = signs.pop()
                out.append((sign * news_events.ECHO * scale, dict(etype='move', kind='echo', src='headline',
                    note='Reported ' + ins['symbol'] + ' direction', keys=['company'])))
    return out


def impact(article, ins):
    """Evidence this article gives for a LONG position in `ins`; None when it has no interpretable bearing."""
    if ins['category'] == 'Stocks' or (ins['category'] == 'Futures' and not ins['topic']):
        contribs = company_contribs(article['title'], ins)
        if not contribs and article.get('summary'):
            lead = ' '.join(re.split(r'(?<=[.!?])\s+', article['summary'])[:2])
            contribs = company_contribs(lead, ins, .75)
            for _, ev in contribs: ev['src'] = 'summary'
    else:
        contribs = []
        for ev in news_events.extract(article):
            value, keys = effect_on(ev['effects'], ins)
            if value:
                contribs.append((value, dict(ev, keys=keys)))
    if not contribs:
        return None
    pos = max((v for v, _ in contribs if v > 0), default=0)
    neg = max((-v for v, _ in contribs if v < 0), default=0)
    # Opposing explanations inside one article remain ambiguous.
    if pos and neg and min(pos, neg) >= .5 * max(pos, neg):
        return dict(sign=0, weight=.5, reason='Conflicting drivers within this headline', kind='conflict', etype='conflict', keys=[])
    sign = 1 if pos > neg else -1
    agree = sorted((c for c in contribs if c[0] * sign > 0), key=lambda c: -abs(c[0]))
    weight = min(1.0, abs(agree[0][0]) + .25 * sum(abs(v) for v, _ in agree[1:]))
    notes = list(dict.fromkeys(
        ('Publisher summary: ' if ev.get('src') == 'summary' else '') + ev['note'] +
        (' (via ' + ', '.join(label_key(k) for k in ev['keys']) + ')' if ev['keys'] and ev['keys'] != ['company'] else '')
        for _, ev in agree))
    drivers = [ev for _, ev in agree if ev['kind'] == 'driver']
    lead = (drivers or [agree[0][1]])[0]
    return dict(sign=sign, weight=round(weight, 3), reason='; '.join(notes), kind='driver' if drivers else 'echo',
                etype=lead['etype'], keys=sorted({k for _, ev in agree for k in ev['keys']}))


def tokens(title):
    return {w for w in re.findall(r"[a-z0-9&%$.]+", title.lower()) if (len(w) >= 3 and w not in STOP) or w.isdigit()}


def cluster(items):
    """One real-world event reported several times is one vote with corroboration, not several votes.

    Reports must agree in direction, kind, type, asset keys and numeric prints,
    within six hours. Drivers also need matching explanations and text overlap;
    a shared asset alone never establishes event identity."""
    def same(a, b):
        if (a['sign'], a['kind'], a['etype'], a['keys']) != (b['sign'], b['kind'], b['etype'], b['keys']):
            return False
        if abs(a['ts'] - b['ts']) > 6 * 3600:
            return False
        # Changed prints/levels and opposing reports are never confirmations.
        numbers = lambda x: set(re.findall(r'\d+(?:[.,]\d+)*', x['article']['title']))
        if numbers(a) != numbers(b):
            return False
        if news_dedup.same_story(a['article'], b['article']):
            return True
        sim = len(a['tok'] & b['tok']) / max(1, len(a['tok'] | b['tok']))
        # Broad event type + shared asset is insufficient: two releases or
        # central banks can affect the same instrument for different reasons.
        notes_match = a['reason'] == b['reason']
        return sim >= .6 or (a['kind'] == 'driver' and notes_match and sim >= .25)

    groups = []
    for item in sorted(items, key=lambda x: x['ts']):
        merged = False
        for group in reversed(groups):
            if item['ts'] - group[0]['ts'] > 6 * 3600:
                break
            # Every member must match; avoid chains bridging distinct events.
            if all(same(item, other) for other in group):
                group.append(item)
                merged = True
                break
        if not merged:
            groups.append([item])
    return groups


def assess(items, ins, sources, now, weights=None):
    weights = weights or {}
    seen, evidence, mixed = set(), [], []
    for article in items:
        if article.get('record_type') == 'calendar':
            continue  # Schedules and forecasts are never directional evidence.
        ts = article.get('published')
        if not ts or ts > now or ts < now - 35 * 86400:
            continue
        # The same publisher re-serving one headline votes once; other publishers are corroboration.
        key = (publisher(article['source']), re.sub(r'[^a-z0-9]', '', article['title'].lower()))
        if key in seen:
            continue
        seen.add(key)
        hit = impact(article, ins)
        if not hit:
            continue
        row = dict(article=article, ts=ts, tok=tokens(article['title']), pub=publisher(article['source']), **hit)
        (mixed if hit['sign'] == 0 else evidence).append(row)
    healthy = {s['source'] for s in sources if s.get('last_success') and now - s['last_success'] <= max(180, s.get('interval_seconds', 30)*2) and not s.get('error')}
    clusters = []
    for group in cluster(evidence):
        lead = max(group, key=lambda x: x['weight'] * reliability(x))
        rel = reliability(lead) * weights.get(lead['etype'], 1.0)
        pubs = {x['pub'] for x in group}
        clusters.append(dict(items=group, lead=lead, sign=1 if sum(x['sign'] * x['weight'] for x in group) > 0 else -1,
            kind='driver' if any(x['kind'] == 'driver' for x in group) else 'echo', etype=lead['etype'], pubs=pubs, ts=max(x['ts'] for x in group),
            base=lead['weight'] * rel * min(1.7, 1 + .35 * (len(pubs) - 1)),
            primary=any(reliability(x) > 1 and x['weight'] >= .8 for x in group)))
    mixed_rows = mixed

    def window(days, end=0, short=False):
        start_ts, end_ts = now - days * 86400, now - end * 86400

        def in_window(row):
            ts = row['ts']
            return start_ts <= ts and (ts <= now if end == 0 else ts < end_ts)

        sel = [c for c in clusters if in_window(c)]
        tau = ((days - end) if short else max(1, days - end)) * 86400 / 2
        strengths = [c['base'] * math.exp(-(end_ts - c['ts']) / tau) for c in sel]
        mass, net = sum(strengths), sum(c['sign'] * v for c, v in zip(sel, strengths))
        pos = sum(v for c, v in zip(sel, strengths) if c['sign'] > 0)
        neg = mass - pos
        unsure = sum(.5 * math.exp(-(end_ts - m['ts']) / tau) for m in mixed_rows if in_window(m))
        denom = mass + .5 * unsure
        agreement = abs(net) / denom if denom else 0
        score = (1 if net > 0 else -1) * 100 * agreement * (1 - math.exp(-mass / M0)) if mass else 0
        return sel, score, agreement, (min(pos, neg) / mass if mass else 0)

    horizons = {}
    for label, days, previous in (('day', 1, 8), ('week', 7, 35)):
        sel, score, agreement, opposing = window(days)
        old, baseline, _, _ = window(previous, days)
        stale_limit = (12 if days == 1 else 48) * 3600
        direction = 1 if score > 0 else -1
        confirming = [c for c in sel if c['sign'] == direction]
        fresh = any(now - x['ts'] <= stale_limit and x['article']['source'] in healthy for c in confirming for x in c['items'])
        drivers = [c for c in sel if c['kind'] == 'driver']
        confirming_drivers = [c for c in confirming if c['kind'] == 'driver']
        effective = len(confirming_drivers) + ECHO_VOTE * (len(confirming) - len(confirming_drivers))
        pubs = len({p for c in sel for p in c['pubs']})
        confirming_pubs = {p for c in confirming for p in c['pubs']}
        corroborated = any(len(c['pubs']) >= 2 for c in confirming_drivers)
        primary = any(c['primary'] for c in confirming_drivers)
        conflict = opposing >= .25
        strict = bool(confirming_drivers) and ((effective >= 2 and len(confirming_pubs) >= 2) or corroborated or primary)
        reasons = []
        if not sel: reasons.append('No dated, interpretable instrument evidence in this window')
        elif not strict:
            what = ', '.join(sorted({c['lead']['reason'].split(' (via')[0] for c in sel}))
            reasons.append('Need two independent confirming events, or one event reported by a second publisher (have %d event%s from %d publisher%s: %s)'
                           % (len(sel), '' if len(sel) == 1 else 's', pubs, '' if pubs == 1 else 's', what))
        if sel and not fresh: reasons.append('No fresh evidence from a currently healthy source')
        if sel and abs(score) < 35: reasons.append('Weak or balanced news pressure')
        if conflict and abs(score) < 60: reasons.append('Material disagreement between drivers')
        bias = 'WAIT' if reasons else 'BUY' if score > 0 else 'SELL'
        lean = None
        if bias == 'WAIT' and sel and fresh and abs(score) >= 18 and agreement >= .55 and (drivers or effective >= 1.5) and not (conflict and abs(score) < 35):
            lean = 'BUY' if score > 0 else 'SELL'
        if bias == 'WAIT':
            strength = 'Tentative' if lean else 'Insufficient'
        else:
            strength = 'Strong' if len(drivers) >= 3 and pubs >= 3 and not conflict and abs(score) >= 55 else 'Moderate'
        rows = []
        for c in sorted(sel, key=lambda c: -c['ts']):
            lead = c['lead']
            rows.append(dict(id=lead['article']['id'], title=lead['article']['title'], url=lead['article']['url'], source=lead['article']['source'],
                published=lead['ts'], sign=c['sign'], weight=lead['weight'], reason=lead['reason'], kind=c['kind'], etype=c['etype'],
                effect='Favorable' if c['sign'] > 0 else 'Unfavorable', corroboration=len(c['pubs']), volatility=news_context.volatility(lead['article']),
                review_ids=[x['article']['id'] for x in c['items']],
                also=[dict(source=x['article']['source'], title=x['article']['title'], url=x['article']['url'])
                      for x in c['items'] if x is not lead][:4]))
        for m in mixed_rows:
            if now - days * 86400 <= m['ts']:
                rows.append(dict(id=m['article']['id'], title=m['article']['title'], url=m['article']['url'], source=m['article']['source'],
                    published=m['ts'], sign=0, weight=m['weight'], reason=m['reason'], kind='conflict', etype='conflict', effect='Mixed', corroboration=1, also=[], volatility=news_context.volatility(m['article'])))
        horizons[label] = dict(bias=bias, lean=lean, score=round(score, 1), strength=strength,
            evidence_rating_pct=round(min(100, abs(score)), 1),
            rating_note='Evidence coverage and agreement, not probability of profit or accuracy',
            confidence_note='Evidence strength, not a probability of profit', count=len(sel), publishers=pubs,
            drivers=len(drivers), stories=sum(len(c['items']) for c in sel), conflict=conflict,
            agreement=round(agreement, 3), opposing=round(opposing, 3), reasons=reasons,
            baseline_count=len(old), baseline_score=round(baseline, 1) if old else None,
            change=round(score - baseline, 1) if old else None,
            review_evidence=rows,
            evidence=sorted(rows, key=lambda r: -r['published'])[:100])
    pressure = {}
    for label, seconds in (('15m', 900), ('1h', 3600), ('4h', 14400), ('24h', 86400), ('7d', 604800)):
        selected, score, agreement, opposing = window(seconds / 86400, short=seconds < 86400)
        pressure[label] = dict(available=bool(selected), score=round(score, 1), count=len(selected),
            evidence_ids=sorted(c['lead']['article']['id'] for c in selected),
            agreement=round(agreement, 3), opposing=round(opposing, 3),
            dated_records=sum(len(c['items']) for c in selected),
            undated_records=sum(not x.get('published') for x in items if x.get('record_type') != 'calendar'),
            decay_tau_seconds=seconds / 2,
            note='Supporting evidence only. Trailing [start,end) window; exponential decay exp(-age/(window/2)); unavailable when empty. Short windows are uncalibrated.')
    return dict(instrument=ins, assessed_at=now, horizons=horizons, news_pressure=pressure, method='Event extraction, transmission and cluster fusion v2',
        scoring_parameters=dict(version=1, mass_scale=M0, echo_vote=ECHO_VOTE, pressure_threshold=35,
            disagreement_threshold=60, conflict_fraction=.25, day_window_seconds=86400,
            week_window_seconds=604800, day_baseline_days=7, week_baseline_days=28,
            decay='exp(-age/(window_duration/2)); baseline age measured from its window end',
            baseline_role='Descriptive change only; gates use absolute current pressure'),
        limitations='News bias only. Headline rules can miss context, expectations and priced-in moves. '
        'BUY/SELL is a directional perception, not an entry or price forecast. WAIT means insufficient or conflicting evidence; '
        'a WAIT with a lean shows the direction the thin evidence points, and is not a signal. '
        'Daily uses trailing 24 hours; weekly uses trailing 7 days. Compare price, spread, calendar and risk before any manual trade.')


class NewsStore:
    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.lock = threading.RLock()
        self.fetch_lock = threading.Lock()
        self.records, self.status = {}, {}
        self.attempt, self.updated = 0, None
        self.archive_error = ''
        self.retry = {}
        self.failures = {}
        self.saved_groups = {}
        self.last_checkpoint = 0
        self.last_prune = 0
        self.restore()
        self.ai = news_ai.NewsAI(folder)
        self.ai.expire(set(self.records))
        atexit.register(self.checkpoint)

    def restore(self):
        for name in os.listdir(self.folder):
            if re.fullmatch(r'news-\d{4}-\d{2}-\d{2}\.json', name):
                try:
                    with open(os.path.join(self.folder,name),encoding='utf-8') as f:
                        rows = json.load(f)
                    if not isinstance(rows, list):
                        continue
                    usable = []
                    for row in rows:
                        if not isinstance(row, dict):
                            continue
                        key, url = row.get('id'), row.get('url')
                        if not isinstance(key, str) or not key or not isinstance(url, str) or not valid_url(url):
                            continue
                        stamp = row.get('published') or row.get('first_seen', 0)
                        if not isinstance(stamp, (int, float)):
                            continue
                        try:
                            datetime.fromtimestamp(stamp, timezone.utc)
                        except (OSError, ValueError, OverflowError):
                            continue
                        usable.append(row)
                    self.saved_groups[name[5:15]] = self.encode(usable)
                    self.records.update((row['id'], row) for row in usable)
                except (OSError, ValueError, TypeError, KeyError):
                    continue
        self.prune(time.time())
        self.save()  # Persist partial-day expiry during migration/startup.

    def prune(self, now):
        self.last_prune = now
        boundary = cutoff(now)
        self.records = {k:x for k,x in self.records.items() if (x.get('published') or x.get('first_seen',0)) >= boundary}
        # Only our own daily news archives are eligible for deletion.
        for name in os.listdir(self.folder):
            if re.fullmatch(r'news-\d{4}-\d{2}-\d{2}\.json',name):
                try:
                    day = datetime.strptime(name[5:15],'%Y-%m-%d').replace(tzinfo=timezone.utc).timestamp()
                    if day + 86400 <= boundary:
                        os.remove(os.path.join(self.folder,name))
                        self.saved_groups.pop(name[5:15], None)
                except (OSError, ValueError) as e:
                    self.archive_error = str(e)
        if hasattr(self, 'ai'):
            self.ai.expire(set(self.records))

    @staticmethod
    def encode(items):
        return json.dumps(sorted(items, key=lambda x: x['id']), ensure_ascii=False,
                          sort_keys=True, separators=(',', ':'))

    def checkpoint(self):
        with self.lock:
            try:
                self.save()
                self.last_checkpoint = time.monotonic()
            except OSError as e:
                self.archive_error = str(e)

    def save(self):
        groups = {}
        for x in self.records.values():
            day = datetime.fromtimestamp(x.get('published') or x.get('first_seen', 0),timezone.utc).strftime('%Y-%m-%d')
            groups.setdefault(day,[]).append(x)
        for day in set(self.saved_groups) - set(groups):
            path = os.path.join(self.folder, 'news-'+day+'.json')
            if os.path.exists(path):
                os.remove(path)
            self.saved_groups.pop(day, None)
        for day, items in groups.items():
            payload = self.encode(items)
            if self.saved_groups.get(day) == payload:
                continue
            path = os.path.join(self.folder,'news-'+day+'.json')
            with open(path+'.tmp','w',encoding='utf-8') as f:
                f.write(payload)
            os.replace(path+'.tmp',path)
            self.saved_groups[day] = payload

    def fetch(self, feed):
        label, category, url = feed
        now = time.time()
        try:
            if label == tradingview_calendar.SOURCE:
                _, items, _ = tradingview_calendar.fetch(now)
            elif label in social_news.ACCOUNTS:
                items = social_news.fetch(label, now)
            else:
                raw = news_transport.read(url)
                items = news_context.parse_calendar(raw, now) if label == news_context.FF_SOURCE else parse_feed(raw,label,category,now)
                if not items: raise ValueError('No usable feed entries')
            self.failures[label] = 0
            self.retry[label] = 0
            return label, items, ''
        except Exception as e:
            self.failures[label] = self.failures.get(label, 0) + 1
            self.retry[label] = now + news_transport.retry_delay(e, now, self.failures[label])
            return label, [], str(e)

    def refresh(self):
        if not self.fetch_lock.acquire(blocking=False): return
        try:
            if time.time()-self.attempt < POLL_SECONDS: return
            self.attempt = time.time()
            # The weekly export is deliberately polled less often, including on failures.
            intervals = {news_context.FF_SOURCE: news_context.FF_INTERVAL, tradingview_calendar.SOURCE: tradingview_calendar.INTERVAL}
            intervals.update({label: social_news.INTERVAL for label in social_news.ACCOUNTS})
            intervals['FXStreet'] = 120
            due = [f for f in FEEDS if self.attempt >= self.retry.get(f[0], 0) and
                   (f[0] not in intervals or self.attempt-self.status.get(f[0],{}).get('last_attempt',0) >= intervals[f[0]])]
            with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
                results = list(pool.map(self.fetch,due))
            now = time.time()
            with self.lock:
                for label, items, error in results:
                    previous = self.status.get(label,{})
                    self.status[label] = dict(source=label, error=error, last_attempt=now,
                        last_success=now if not error and (items or label in social_news.ACCOUNTS) else previous.get('last_success'), count=len(items),
                        next_retry=self.retry.get(label) or None, interval_seconds=intervals.get(label, POLL_SECONDS),
                        latest_publication=max((x['published'] or 0 for x in items),default=0) or previous.get('latest_publication'))
                    if label in (news_context.FF_SOURCE, tradingview_calendar.SOURCE) and items:
                        current_ids = {x['id'] for x in items}
                        self.records = {k:x for k,x in self.records.items() if x.get('source') != label or x.get('record_type') != 'calendar'
                                        or x.get('scheduled',0) < now or k in current_ids}
                    for x in items:
                        old = self.records.get(x['id'])
                        if old: x['first_seen'] = old['first_seen']
                        if (x.get('published') or x.get('first_seen', 0)) < cutoff(now):
                            continue  # Feeds can re-serve history that already expired.
                        self.records[x['id']] = x
                if any(items for _,items,_ in results): self.updated=now
                self.archive_error=''
                if now - self.last_prune >= 3600:
                    self.prune(now)
                if self.last_checkpoint == 0 or time.monotonic() - self.last_checkpoint >= CHECKPOINT_SECONDS:
                    self.checkpoint()
        finally:
            self.fetch_lock.release()

    def snapshot(self, limit=500):
        with self.lock:
            now=time.time()
            sources=[self.status.get(label,dict(source=label,error='Waiting for first collection',last_success=None,count=0)) for label,_,_ in FEEDS]
            items=sorted((dict(x, volatility=news_context.volatility(x)) for x in self.records.values()),key=lambda x:x.get('published') or x.get('first_seen', 0),reverse=True)
            merged_calendar=news_dedup.merge_calendar([x for x in items if x.get('record_type') == 'calendar'])
            merged_calendar=[dict(x, volatility=news_context.volatility(x)) for x in merged_calendar]
            calendar_items=[x for x in merged_calendar if now-12*3600 <= x.get('scheduled',0) <= now+7*86400]
            headlines=[x for x in items if x.get('record_type') != 'calendar']
            if limit is not None:
                items=news_dedup.merge_stories(headlines)
            else:
                # Analysis retains raw reports for publisher corroboration, but one calendar event.
                items=headlines+merged_calendar
            errors=[s['source']+': '+s['error'] for s in sources if s['error']]
            if self.archive_error: errors.append('News archive: '+self.archive_error)
            ai = self.ai.snapshot(list(self.records.values()), include_results=True)
            results = ai.pop('results')
            for item in items:
                if item['id'] in results:
                    item['ai_analysis'] = results[item['id']]
            return dict(items=items if limit is None else items[:limit],calendar=calendar_items,updated=self.updated,errors=errors,sources=sources,
                ai=ai,
                stale=not any(s.get('last_success') and now-s['last_success']<=180 and not s['error'] for s in sources),
                collecting=self.fetch_lock.locked(),poll_seconds=POLL_SECONDS,
                retention='Rolling 35 days; changed daily files checkpointed every 15 minutes',
                archive_count=len(self.records),coverage='Shared data gatherer: publisher RSS/Atom and allowlisted Financial Times/Bloomberg Bluesky posts; Reuters/Fed/FXStreet/CNBC X posts require AUTOGUARD_X_BEARER_TOKEN. Social posts and feeds from one publisher count as one source. Rate-limited sources back off and keep cached stories. Publisher summaries plus Forex Factory and TradingView public calendars (15-minute refresh). TradingView uses an undocumented public endpoint; outages and coverage limits appear in source health. Impact labels are expected volatility, not direction. Unknown means insufficient context.')

    def ai_records(self):
        with self.lock:
            return [dict(x) for x in self.records.values()]

    def loop(self):
        while True:
            try:
                self.ai.check_capacity()
                self.refresh()
                threading.Thread(target=self.ai.refresh, args=(self.ai_records,), kwargs={'single_batch': True, 'coalesce_seconds': 300}, daemon=True).start()
            except Exception as e:
                with self.lock: self.archive_error=str(e)
            # AI retries and selected-instrument work must not wait for the next feed poll.
            time.sleep(5)
