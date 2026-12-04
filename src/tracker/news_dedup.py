"""Conservative event identity for calendar rows and publisher reports.

Raw records remain archived. Merged rows retain provider values and links.
"""
import re
from collections import deque
import news_events

COUNTRIES = {'USD': 'US', 'EUR': 'EU', 'GBP': 'GB', 'JPY': 'JP',
             'CHF': 'CH', 'CAD': 'CA', 'AUD': 'AU', 'NZD': 'NZ', 'CNY': 'CN'}
REGIONS = {'german': 'DE', 'french': 'FR', 'italian': 'IT', 'spanish': 'ES',
           'eurozone': 'EU', 'euro area': 'EU'}
ALIASES = (
    (r'consumer price (?:index|inflation)|inflation rate', 'cpi'),
    (r'producer price index', 'ppi'),
    (r'non[ -]?farm (?:employment change|payrolls?)', 'payrolls'),
    (r'initial jobless claims|unemployment claims', 'initial claims'),
    (r'balance of trade', 'trade balance'),
    (r'foreign currency reserves', 'foreign exchange reserves'),
    (r'house price index', 'hpi'),
    (r'\buom\b', 'michigan'),
    (r'\bfomc member\b|federal reserve', 'fed'),
    (r'\bmpc member\b', 'boe'),
    (r'\bspeaks\b', 'speech'),
    (r'\bmeeting minutes\b', 'minutes'),
    (r'\bjob advertisements\b', 'job ads'),
    (r'\badp weekly employment change\b', 'adp employment change weekly'),
    (r'\bcrude oil inventories\b|eia crude oil stocks change', 'eia crude inventories'),
    (r'\bnatural gas storage\b|eia natural gas stocks change', 'eia gas storage'),
)


def normalize(title, calendar=False):
    text = title.lower().replace('u.s.', 'us')
    for pattern, replacement in ALIASES:
        text = re.sub(pattern, replacement, text)
    if calendar:
        for pattern, replacement in ((r'm/m|\bmom\b', 'monthly'),
                                     (r'y/y|\byoy\b', 'yearly'),
                                     (r'q/q|\bqoq\b', 'quarterly'),
                                     (r'\bprelim(?:inary)?\b|\bprel\b', 'preliminary')):
            text = re.sub(pattern, replacement, text)
        text = re.sub(r's&p global|\b(?:gov|governor)\b', ' ', text)
    return ' '.join(re.findall(r'[a-z0-9]+', text))


def calendar_key(row):
    title = row.get('title', '').lower()
    country = row.get('country') or COUNTRIES.get(row.get('currency'), row.get('currency', ''))
    for name, code in REGIONS.items():
        if re.search(r'\b' + name + r'\b', title):
            country = code
            title = re.sub(r'\b' + name + r'\b', ' ', title)
    # Word order differs across providers ("Final Services PMI", "Services PMI Final").
    return (country, row.get('currency'), row.get('scheduled'),
            tuple(sorted(normalize(title, True).split())))


def merge_calendar(rows):
    groups = {}
    for row in rows:
        groups.setdefault(calendar_key(row), []).append(row)
    out = []
    for group in groups.values():
        # Prefer a recent TradingView row: it supplies actual release results.
        lead = max(group, key=lambda x: (x.get('source') == 'TradingView Calendar', x.get('last_seen', 0)))
        merged = dict(lead)
        merged['sources'] = sorted({x['source'] for x in group})
        merged['reports'] = [dict((k, x.get(k, '')) for k in
            ('id', 'source', 'title', 'url', 'actual', 'forecast', 'previous', 'unit', 'period', 'last_seen')) for x in group]
        # Never mix numeric values from providers with different units.
        levels = {'Unknown': 0, 'Non-economic': 1, 'Low': 2, 'Medium': 3, 'High': 4}
        merged['calendar_impact'] = max((x.get('calendar_impact', 'Unknown') for x in group), key=lambda x: levels.get(x, 0))
        out.append(merged)
    return sorted(out, key=lambda x: x.get('scheduled', 0))


def same_story(a, b):
    ta, tb = a.get('published'), b.get('published')
    if not ta or not tb or abs(ta - tb) > 6 * 3600:
        return False
    left, right = normalize(a.get('title', '')), normalize(b.get('title', ''))
    def numbers(title):
        matches = re.findall(r'\d+(?:[.,]\d+)*(?:\s*(?:%|k\b|m\b|bn\b))?', title.lower())
        return [''.join(match.split()) for match in matches]

    if numbers(a.get('title', '')) != numbers(b.get('title', '')):
        return False
    if left == right:
        return True
    # Require the same extracted drivers, including actors and explanations.
    def signature(row):
        return sorted((e['etype'], e['kind'], normalize(e['note']), tuple(sorted(e['effects'].items())))
                      for e in news_events.extract(row))
    sig = signature(a)
    for direct, inverted in ((left, right), (right, left)):
        move, separator, subject = inverted.partition(' in ')
        if separator and direct == f'{subject} {move}' and sig and sig == signature(b):
            return True
    if not sig or any(e[1] != 'driver' for e in sig) or sig != signature(b):
        return False
    # A broad inflation/growth effect cannot identify a specific release.
    qualifiers = r'\b(?:core|headline|cpi|pce|ppi|gdp|payrolls|retail|manufacturing|services|composite|monthly|yearly|quarterly|preliminary|final|iran|israel|russia|ukraine)\b'
    if set(re.findall(qualifiers, left)) != set(re.findall(qualifiers, right)):
        return False
    speakers = r'\b(?:powell|waller|bowman|musalem|collins|lagarde|schnabel|lane|nagel|bailey|mann|ueda|macklem|bullock)\b'
    if set(re.findall(speakers, left)) != set(re.findall(speakers, right)):
        return False
    l, r = set(left.split()), set(right.split())
    return len(l & r) / max(1, len(l | r)) >= .25


def merge_stories(rows):
    groups = []
    active = deque()
    for row in sorted(rows, key=lambda x: x.get('published') or x.get('first_seen', 0), reverse=True):
        if not row.get('published'):
            groups.append([row])
            continue
        while active and active[0][0]['published'] - row['published'] > 6 * 3600:
            active.popleft()
        for group in active:
            if all(same_story(row, member) for member in group):
                group.append(row)
                break
        else:
            group = [row]
            groups.append(group)
            active.append(group)
    out = []
    for group in groups:
        merged = dict(group[0])
        if len(group) == 1:
            out.append(merged)
            continue
        merged['sources'] = sorted({x['source'] for x in group})
        merged['reports'] = [dict(source=x['source'], title=x['title'], url=x['url']) for x in group]
        merged['report_count'] = len(group)
        out.append(merged)
    return out
