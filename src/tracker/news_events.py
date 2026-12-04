"""Article text -> structured market events (the "news to data" step).

Instead of asking "does this headline contain an entity next to a price verb?" for each
instrument, every article is converted ONCE into events:

    {etype, kind, effects, note}

* etype   what happened: policy, data, energy, risk, geo, haven, yield, move
* kind    'driver' (a cause: central bank, release vs consensus, supply, risk event)
          or 'echo' (a price move being reported, which adds little independent information)
* effects signed effect on abstract asset keys, e.g. {'ccy:USD': +.8, 'gold': -.55}
          including the standard cross-asset spillovers, so any instrument can read its own keys

Everything is regex and lexicon based and therefore auditable. Hedged, negated, hypothetical
and forward-looking statements abstain. This does not understand prose in general.
"""
import re

CCYS = ('USD', 'EUR', 'GBP', 'JPY', 'CHF', 'CAD', 'AUD', 'NZD', 'CNY')
_C = '|'.join(c.lower() for c in CCYS)

CENTRAL_BANKS = {
    'USD': r'\bfed\b|federal reserve|\bfomc\b|\bpowell\b|\bwaller\b|fed chair',
    'EUR': r'\becb\b|european central bank|\blagarde\b|\bschnabel\b|de guindos',
    'GBP': r'\bboe\b|bank of england|\bbailey\b',
    'JPY': r'\bboj\b|bank of japan|\bueda\b',
    'CHF': r'\bsnb\b|swiss national bank',
    'CAD': r'\bboc\b|bank of canada|\bmacklem\b',
    'AUD': r'\brba\b|reserve bank of australia|\bbullock\b',
    'NZD': r'\brbnz\b|reserve bank of new zealand',
    'CNY': r'\bpboc\b|people.s bank of china',
}
COUNTRIES = {
    'USD': r'\bus\b|u\.s\.|united states|american|\bnonfarm\b|\bjobless claims\b|\bisms?\b',
    'EUR': r'eurozone|euro area|euro zone|\bgerman\w*|\bfrance\b|\bfrench\b|\bitaly\b|\bitalian\b',
    'GBP': r'\buk\b|united kingdom|britain|british',
    'JPY': r'japan\w*|tokyo',
    'CHF': r'switzerland|swiss',
    'CAD': r'canada|canadian',
    'AUD': r'australia\w*',
    'NZD': r'new zealand',
    'CNY': r'china|chinese',
}
# Ordered: the earliest match in the text wins, ties go to the earlier entry.
MENTIONS = [
    ('pair', r'\b(?:%s)[/\s-]?(?:%s)\b' % (_C, _C)),
    ('ccy:USD', r'us dollar|u\.s\. dollar|dollar index|\bdxy\b|greenback|\busd\b|\bdollar\b'),
    ('ccy:EUR', r'\beuro\b|\beur\b'),
    ('ccy:GBP', r'\bsterling\b|british pound|\bgbp\b'),
    ('ccy:JPY', r'\byen\b|\bjpy\b'),
    ('ccy:CHF', r'swiss franc|\bchf\b'),
    ('ccy:CAD', r'canadian dollar|\bloonie\b|\bcad\b'),
    ('ccy:AUD', r'australian dollar|\baussie\b|\baud\b'),
    ('ccy:NZD', r'new zealand dollar|\bkiwi\b|\bnzd\b'),
    ('ccy:CNY', r'\byuan\b|\brenminbi\b'),
    ('gold', r'\bgold\b|\bxau\w*|bullion'),
    ('silver', r'\bsilver\b|\bxag\w*'),
    ('gas', r'natural gas|\bnatgas\b'),
    ('oil', r'\bopec\+?|\bbrent\b|\bwti\b|\bcrude\b|\boil\b|petroleum|\bgasoline\b'),
    ('copper', r'\bcopper\b'),
    ('wheat', r'\bwheat\b'), ('corn', r'\bcorn\b'), ('soybean', r'\bsoybeans?\b'),
    ('eq:sp500', r's&p ?500|\bspx\b|\bus500\b'),
    ('eq:nasdaq', r'nasdaq|\bustec\b|\bus100\b'),
    ('eq:dow', r'dow jones|\bdow\b|\bus30\b'),
    ('eq:de', r'\bdax\b|\bde40\b'),
    ('eq:us', r'wall street|u\.?s\.? stocks'),
    ('eq:global', r'(?<!crude )(?<!oil )(?<!gasoline )(?<!fuel )\bstocks\b|\bequities\b|stock markets?'),
    ('yield', r'(?:treasury|10-year|10-yr|u\.?s\.?) (?:\w+ )?yields?|\btreasuries\b'),
]
_MASTER = re.compile('|'.join('(?P<m%d>%s)' % (i, p) for i, (_, p) in enumerate(MENTIONS)))

UP = r'\b(?:rises?|rising|rose|rall(?:y|ies|ied)|surges?|surged|gains?|gained|strengthens?|strengthened|stronger|rebounds?|rebounded|climbs?|climbed|jumps?|jumped|soars?|soared|advances?|advanced|firms?|firmer|spikes?|spiked|recovers?|recovered|bounces?|edges? (?:up|higher)|hits? (?:an? )?(?:\w+ )?high|closes? higher|ticks? up|extends? gains)\b'
DOWN = r'\b(?:falls?|falling|fell|drops?|dropped|slips?|slipped|declines?|declined|weakens?|weakened|weaker|plunges?|plunged|sinks?|sank|tumbles?|tumbled|slumps?|slumped|slides?|slid|plummets?|plummeted|retreats?|retreated|softens?|softer|dips?|dipped|sags?|tanks?|hits? (?:an? )?(?:\w+ )?low|closes? lower|ticks? down|extends? losses)\b'
STRONG_MOVE = r'tumbles?|tumbled|plunges?|plunged|slumps?|slumped|plummets?|sell-?off|rout|crash\w*|surges?|surged|soars?|soared|rall(?:y|ies|ied)'

# Hedged, negated, hypothetical or forward-looking statements abstain.
HEDGE = re.compile(r"\b(?:not|no longer|could|may|might|if|unlikely|denies|deny|expected to|expects? to|expected in|forecast to|"
                   r"forecasts?|predicts?|predicted|await\w*|eyes|would|should|will|set to|poised|whether|bets? that|seeks?|possibl\w+|potential(?:ly)?|likely to|tipped to|looks? to)\b|\?")
SPLIT = re.compile(r';|[\u2013\u2014]|\s-\s|\s+(?:while|whereas|but|as|amid|after|despite|following|before|ahead of)\s+')

# --- policy tone -----------------------------------------------------------------------
_RATES = r'(?:(?:its|the|key|benchmark|interest|policy|cash|main|overnight|bank|lending|official)\s+)*rates?'
HAWK = [
    r'(?:no|not in a|in no)\s+hurry to\s+(?:cut|ease|lower|reduce)',
    r'rul(?:e|es|ed|ing)\s+out\s+(?:a\s+|any\s+|further\s+|more\s+)?(?:rate\s+)?cuts?',
    r'(?:fewer|less|no more|no further|no near-term)\s+(?:rate\s+)?cuts?',
    r'cuts?\s+(?:are|is)\s+(?:over|off the table)',
    r'(?:rate[\s-])?cutting cycle\s+(?:is\s+|has\s+)?(?:over|ended|done|finished)',
    r'(?:pauses?|paused|halts?|halted|ends?|ended)\s+(?:the\s+)?(?:rate\s+)?cuts?',
    r'higher for longer',
    r'(?:more|further|additional|another)\s+(?:rate\s+)?hikes?',
    r'(?:raises?|hikes?|lifts?|increases?)\s+' + _RATES,
    r'rate hikes?', r'tightening', r'hawkish',
    r'flags?\s+(?:\w+\s+)?inflation\s+(?:risks?|concerns?|pressures?)',
    r'rate[\s-]cut\s+(?:bets|hopes|expectations|odds)\s+(?:fade|fall|ebb|wane|recede|dwindle|drop)',
    r'(?:dents?|dampens?|dashes?|erodes?|curbs?|tempers?|undermines?|cools?|shatters?)\s+(?:\w+\s+){0,2}(?:hopes|bets|expectations|odds)\s+(?:for|of|on)\s+(?:\w+\s+){0,2}(?:rate\s+)?(?:cuts?|easing)',
    r'(?:rate\s+)?hike\s+(?:bets|expectations|odds)',
]
DOVE = [
    r'(?:no|not|rul(?:e|es|ed|ing)\s+out)\s+(?:more\s+|further\s+)?(?:rate\s+)?hikes?',
    r'(?:pauses?|paused|ends?|ended|halts?|halted)\s+(?:the\s+)?(?:rate\s+)?hikes?',
    r'door open to\s+(?:further\s+|more\s+)?(?:easing|cuts?|rate cuts?)',
    r'(?:open|ready|prepared|willing)\s+to\s+(?:cut|ease|lower)',
    r'(?:backs?|supports?|favou?rs?|signals?|flags?|sees room for|calls? for|pushes? for)\s+(?:an?\s+|further\s+|more\s+|another\s+)?(?:interest\s+)?(?:rate\s+)?(?:cuts?|easing|reductions?)',
    r'(?:cuts?|lowers?|slash(?:es)?|trims?|reduces?|eases?)\s+' + _RATES,
    r'rate[\s-]cuts?', r'easing', r'dovish',
    r'rate[\s-]cut\s+(?:bets|hopes|expectations|odds)\s+(?:build|grow|rise|rises|surge|climb|mount|increase)',
    r'(?:boosts?|raises?|fuels?|stokes?|lifts?|revives?)\s+(?:\w+\s+){0,2}(?:hopes|bets|expectations|odds)\s+(?:for|of|on)\s+(?:\w+\s+){0,2}(?:rate\s+)?(?:cuts?|easing)',
    r'(?:rate\s+)?hike\s+(?:bets|hopes|expectations|odds)\s+(?:fade|fall|ebb|wane|recede|dwindle|drop)',
]
_HAWK, _DOVE = re.compile('|'.join(HAWK)), re.compile('|'.join(DOVE))

# --- macro releases --------------------------------------------------------------------
METRICS = (
    ('slack', r'unemployment|jobless claims|initial claims|continuing claims|layoffs|job cuts'),
    ('inflation', r'inflation|\bcpi\b|\bpce\b|\bppi\b|consumer price(?:s| index)|producer price(?:s| index)|wage growth|average earnings'),
    ('growth', r'\bgdp\b|payrolls?|nonfarm|jobs (?:added|report|data|growth)|job (?:gains|growth|creation)|employment change|retail sales|\bpmi\b|\bism\b|'
               r'consumer (?:confidence|sentiment)|business confidence|industrial production|manufacturing output|durable goods|labor market|jobs data|\bdata\b|factory (?:activity|output|orders)|economic (?:growth|activity)'),
)
_METRIC = [(k, re.compile(p)) for k, p in METRICS]
_UPW = r'(?:above|beat|beats|beating|tops?|topped|exceed\w*|surpass\w*|outpace\w*|hotter|stronger|better|firmer|higher)'
_DNW = r'(?:below|miss|misses|missed|short of|cooler|weaker|worse|softer|lower|under)'
_TARGET = r'(?:expectations?|forecasts?|estimates?|consensus|projections?|predictions?)'
_SURPRISE_A = re.compile(r'\b(?P<w>%s|%s)\s+(?:the\s+)?(?:market\s+|analyst\s+|economist\s+)?%s' % (_UPW, _DNW, _TARGET))
_SURPRISE_B = re.compile(r'\b(?P<w>%s|%s|more|less|larger|smaller|bigger)\s+than\s+(?:the\s+)?(?:expected|forecast|anticipated|predicted|projected|estimated)' % (_UPW, _DNW))
_SURPRISE_C = re.compile(r'\b(?P<w>above|below|beat|beats|top|tops|exceed\w*|miss\w*|under)\s+(?:the\s+)?[-\d,.]+\s*(?:%|k|m|bn)?\s*(?:expected|forecast|consensus|estimate\w*)')
_SURPRISE_D = re.compile(r'(-?\d+(?:\.\d+)?)\s*(%|k|m)?\s*(?:vs\.?|versus)\s*(-?\d+(?:\.\d+)?)\s*(%|k|m)?\s*(?:expected|forecast|consensus)')
_GOOD = re.compile(r'\b(?:strong|robust|solid|hot|resilient|stronger|hotter|accelerat\w+|firm)\b')
_BAD = re.compile(r'\b(?:soft|weak|disappoint\w*|slow(?:s|ing|er)?|cool(?:s|ing|er)?|sluggish|poor|contract\w*)\b')
EXTREME = re.compile(r'highest since|lowest since|record|sharply|unexpectedly|biggest|largest|smallest|steepest')

# --- energy / commodity supply ---------------------------------------------------------
_INV_TAIL = (r'(?:\s+(?:\w+\s+){0,3}?)?(?P<v>fell|fall|falls|drew|draw|draws|dropped|drop|drops|declined|decline|shrank|rose|rise|rises|built|build|builds|increased|increase|climbed|jumped|swelled)\b'
             r'(?:[^,;]{0,40}?(?P<c>(?:more|larger|bigger|greater|less|smaller)\s+than\s+expected))?')
INVENTORY = re.compile(r'\b(?:crude|oil|gasoline|petroleum|distillate|fuel|natural gas|gas)\s+(?:\w+\s+)?(?:inventories|inventory|stockpiles?|stocks|supplies)\b' + _INV_TAIL)
INVENTORY_BARE = re.compile(r'\b(?:inventories|inventory|stockpiles?)\b' + _INV_TAIL)
_INV_DOWN = {'fell', 'fall', 'falls', 'drew', 'draw', 'draws', 'dropped', 'drop', 'drops', 'declined', 'decline', 'shrank'}
SUPPLY_DOWN = re.compile(r'supply (?:cuts?|disruptions?|shortages?|fears|concerns)|production cuts?|output cuts?|(?:agrees?|agreed|extends?|deepens?) (?:\w+ )?(?:output|production|supply) cuts?|'
                         r'(?:production|output|supply) (?:falls?|drops?|declines?|halts?|outage)|pipeline (?:outage|shutdown|disruption)|refinery (?:outage|fire)|sanctions? (?:tighten\w*|imposed|on)')
SUPPLY_UP = re.compile(r'supply glut|oversupply|(?:raises?|boosts?|increases?|ramps? up|hikes?) (?:\w+ )?(?:output|production|supply)|(?:production|output|supply) (?:rises?|grows?|surges?|increases?|jumps?)|sanctions? (?:eased|lifted|relief)')
DEMAND_DOWN = re.compile(r'demand (?:worries|concerns|fears|slump|slowdown|destruction|weakness|falls?|drops?|declines?)|weak(?:er|ening)? demand|(?:china|global|economic) slowdown|recession (?:fears?|worries|risk)')
DEMAND_UP = re.compile(r'demand (?:surges?|rebounds?|recovers?|grows?|strengthens?)|strong(?:er)? demand')
GEO_REGION = r'middle east|iran\w*|israel\w*|gaza|hormuz|red sea|houthis?|saudi|iraq\w*|libya\w*|russia\w*|ukrain\w*|venezuela\w*|nigeria\w*'
GEO_TENSION = re.compile(r'tensions?|conflict|escalat\w+|attacks?|strikes?|missiles?|drones?|blockade|unrest|war\b|hostilities')
GEO_ACTIVE = re.compile(r'flare[sd]?|escalat\w+|rise[sn]?|mount\w*|grow\w*|erupt\w*|intensif\w+|fears|attack\w*|strike[sd]?|threatens?|disrupt\w*')
GEO_EASE = re.compile(r'\bdeal\b|ceasefire|truce|peace|agreement|de-?escalat\w+|talks? (?:progress|resume)|sanctions? (?:eased|lifted|relief)')

# --- risk sentiment --------------------------------------------------------------------
RISK_OFF = re.compile(r'tariffs?\b|trade war|recession (?:fears?|worries|risk)|(?:banking|credit|financial) (?:stress|turmoil|crisis|contagion)|bank run|'
                      r'government shutdown|geopolitical (?:tensions?|risks?)|tensions? (?:flare|rise|escalate|mount|grow)|escalat\w+')
SELLOFF = re.compile(r'sell-?off')
SELLOFF_DISMISSED = re.compile(r'\b(?:defy\w*|shrug\w*\s+off|recover\w*\s+from|rebound\w*\s+from|bounc\w*\s+(?:back\s+)?from|despite|recent|earlier|previous|yesterday)\b')
MARKET_WORDS = re.compile(r'stocks|equit|markets?|wall street|global|bond|shares')
RISK_ON = re.compile(r'trade deal|trade truce|ceasefire|\btruce\b|peace deal|soft landing|risk[- ]on|tariffs? (?:cut|lifted|removed|suspended|paused|eased|delayed)|tariff relief')
TARIFF_OFF_EASE = re.compile(r'tariffs? (?:cut|lifted|removed|suspended|paused|eased|delayed)|tariff relief')
TARIFF_TARGET = re.compile(r'tariffs?\s+(?:on|against)\s+(?:\w+\s+){0,2}?(?P<t>european|\beu\b|europe|chinese|china|canad\w+|japan\w*|british|\buk\b|swiss|australia\w*)')
_TARGET_CCY = {'european': 'EUR', 'eu': 'EUR', 'europe': 'EUR', 'chinese': 'CNY', 'china': 'CNY', 'japan': 'JPY', 'japanese': 'JPY',
               'british': 'GBP', 'uk': 'GBP', 'swiss': 'CHF'}
HAVEN = re.compile(r'safe[\s-]haven\s+(?:demand|buying|bid|flows?|appeal|assets?)|haven demand')

# Risk-on spillover coefficients (risk-off is the negative).
RISK_SPILL = {'eq:global': .5, 'eq:us': .5, 'ccy:AUD': .5, 'ccy:NZD': .5, 'ccy:CAD': .25,
              'ccy:JPY': -.45, 'ccy:CHF': -.35, 'gold': -.35, 'silver': -.2}

COMMODITIES = ('oil', 'gas', 'copper', 'wheat', 'corn', 'soybean')
ECHO = .55  # a reported price move carries less independent information than a driver


def _ev(etype, kind, effects, note):
    return dict(etype=etype, kind=kind, effects={k: round(v, 3) for k, v in effects.items() if v}, note=note)


def mentions(text):
    out = []
    for m in _MASTER.finditer(text):
        i = int(m.lastgroup[1:])
        key = MENTIONS[i][0]
        if key == 'ccy:USD' and re.search(r'(?:canadian|australian|new zealand|hong kong|singapore) $', text[:m.start()]):
            continue
        # Do not treat one leg of an untracked exotic slash pair (e.g. USD/SGD, USD/RUB) as a broad currency move.
        if key.startswith('ccy:') and (re.match(r'/[a-z]{3}\b', text[m.end():]) or re.search(r'\b[a-z]{3}/$', text[:m.start()])):
            continue
        out.append((m.start(), m.end(), key, m.group()))
    # A named index absorbs generic "stocks" in the same clause.
    if any(k in ('eq:sp500', 'eq:nasdaq', 'eq:dow', 'eq:de') for _, _, k, _ in out):
        out = [x for x in out if x[2] not in ('eq:global', 'eq:us')]
    return out


def _mask(text, span):
    return text[:span[0]] + ' ' * (span[1] - span[0]) + text[span[1]:]


def _usd_spill(p, equities):
    out = {'ccy:USD': .8 * p, 'gold': -.55 * p, 'silver': -.55 * p}
    if equities:
        out.update({'eq:us': -.4 * p, 'eq:global': -.35 * p})
    return out


def _country(clause, title_country):
    found = [c for c, p in COUNTRIES.items() if re.search(p, clause)]
    if len(found) == 1:
        return found[0]
    if not found and title_country:
        return title_country
    return None


def _surprise(clause):
    """Return (sign, magnitude, span) for an explicit release-versus-consensus comparison."""
    m = _SURPRISE_D.search(clause)
    if m and m[2] == m[4]:
        a, e = float(m[1]), float(m[3])
        if a != e:
            return (1 if a > e else -1), .85, m.span()
    verb = re.search(UP + '|' + DOWN, clause)
    verb_sign = (1 if re.fullmatch(UP, verb[0]) else -1) if verb else 0
    for rx, mag in ((_SURPRISE_C, .8), (_SURPRISE_B, .8), (_SURPRISE_A, .7)):
        m = rx.search(clause)
        if not m:
            continue
        w = m['w']
        if w in ('more', 'larger', 'bigger'):
            if not verb_sign:
                continue
            return verb_sign, mag, m.span()
        if w in ('less', 'smaller'):
            if not verb_sign:
                continue
            return -verb_sign, mag, m.span()
        if re.fullmatch(_UPW, w) or w in ('above', 'beat', 'beats', 'top', 'tops') or w.startswith(('exceed', 'surpass', 'outpace')):
            return 1, mag, m.span()
        return -1, mag, m.span()
    return 0, 0, None


def _data_event(clause, title_country):
    sign, mag, span = _surprise(clause)
    work = _mask(clause, span) if span else clause
    metric = next((k for k, rx in _METRIC if rx.search(clause)), None)
    if not metric or HEDGE.search(work):
        return None, clause
    ccy = _country(clause, title_country)
    if not ccy:
        return None, clause
    if not sign:
        # No consensus comparison: only labour-slack moves and clearly extreme or qualified moves count.
        up, down = re.search(UP, work), re.search(DOWN, work)
        good, bad = _GOOD.search(work), _BAD.search(work)
        if good and not bad:
            sign, mag = 1, .4
        elif bad and not good:
            sign, mag = -1, .4
        elif bool(up) != bool(down) and (metric == 'slack' or EXTREME.search(work)):
            sign, mag = (1 if up else -1), .5
        if not sign:
            return None, clause
        if metric == 'inflation':
            return None, clause  # a hotter or cooler print without consensus may already be expected
    strength = -sign if metric == 'slack' else sign       # labour slack and claims are inverse to growth
    e = strength * mag
    effects = {'ccy:' + ccy: e}
    kind = 'inflation' if metric == 'inflation' else 'labour' if metric == 'slack' else 'growth'
    if ccy == 'USD':
        effects.update({'gold': -.55 * e, 'silver': -.55 * e})
        if metric == 'inflation':
            effects.update({'eq:us': -.4 * e, 'eq:global': -.3 * e})
    elif ccy == 'CNY':
        effects.update({'ccy:AUD': .5 * e, 'copper': .5 * e, 'oil': .3 * e, 'eq:global': .2 * e})
    metric_name = next(rx.search(clause)[0] for k, rx in _METRIC if k == metric)
    note = '%s %s (%s) %s%s' % (ccy, kind, metric_name, 'stronger' if strength > 0 else 'weaker', ' than consensus' if span else '')
    return _ev('data', 'driver', effects, note), (_mask(clause, span) if span else clause)


def _policy_event(clause, actor):
    spans = []
    for kind, rx in ((1, _HAWK), (-1, _DOVE)):
        spans += [(m.start(), m.end(), kind) for m in rx.finditer(clause)]
    spans.sort(key=lambda s: -(s[1] - s[0]))      # longer, more specific phrases win overlaps
    kept = []
    for s in spans:
        if all(s[1] <= k[0] or s[0] >= k[1] for k in kept):
            kept.append(s)
    kinds = {k[2] for k in kept}
    if len(kinds) != 1 or not actor:
        return None, clause
    p = kinds.pop()
    for k in kept:
        clause = _mask(clause, k[:2])
    effects = {'ccy:' + actor: .8 * p}
    if actor == 'USD':
        effects = _usd_spill(p, True)
    return _ev('policy', 'driver', effects, '%s policy tone %s' % (actor, 'hawkish' if p > 0 else 'dovish')), clause


def _bind_moves(clause, ment):
    """Attach each price verb to the nearest preceding market the clause is about."""
    verbs = sorted([(m.start(), 1) for m in re.finditer(UP, clause)] + [(m.start(), -1) for m in re.finditer(DOWN, clause)])
    bound = {}
    for pos, sign in verbs:
        prior = [m for m in ment if m[1] <= pos and pos - m[1] <= 70]
        if prior:
            target = max(prior, key=lambda m: m[1])
        else:
            after = [m for m in ment if m[0] >= pos and m[0] - pos <= 25
                     and not re.search(r'\b(?:against|versus|vs\.?|per)\b', clause[pos:m[0]])]
            if not after:
                continue
            target = min(after, key=lambda m: m[0])
        bound.setdefault((target[0], target[2], target[3]), set()).add(sign)
    return [(k, next(iter(v))) for k, v in bound.items() if len(v) == 1]


def _cross(clause, key):
    """'USD slides against the yen' / 'yen weakens per dollar' describe ONE pair, not a broad currency move."""
    m = re.search(r'\b(?:against|versus|vs\.?|per)\s+(?:the\s+)?', clause)
    if not m:
        return None
    return next((k for _, _, k, _ in mentions(clause[m.end():]) if k.startswith('ccy:') and k != key), None)


def _currency_move(clause, key, sign):
    magnitude = ECHO * sign
    other = _cross(clause, key)
    if other:
        base, quote = key[4:], other[4:]
        effects = {'pair:' + base + quote: magnitude, 'pair:' + quote + base: -magnitude}
        note = '%s %s against %s' % (base, 'stronger' if sign > 0 else 'weaker', quote)
    else:
        effects = {key: magnitude}
        if key == 'ccy:USD':
            effects.update({'gold': -.6 * magnitude, 'silver': -.6 * magnitude})
        note = '%s reported %s' % (key[4:], 'stronger' if sign > 0 else 'weaker')
    return _ev('move', 'echo', effects, note)


def _asset_move(clause, key, sign):
    magnitude = ECHO * sign
    effects = {key: magnitude}
    if key == 'oil':
        effects['ccy:CAD'] = .3 * magnitude
    if key.startswith('eq:') and re.search(STRONG_MOVE, clause):
        risk = .35 * sign
        for market, coefficient in RISK_SPILL.items():
            if not market.startswith('eq:'):
                effects[market] = effects.get(market, 0) + coefficient * risk
    note = '%s reported %s' % (key.split(':')[-1], 'higher' if sign > 0 else 'lower')
    return _ev('move', 'echo', effects, note)


def _move_event(clause, key, text, sign):
    if key == 'pair':
        letters = re.sub(r'[^a-z]', '', text.lower()).upper()
        magnitude = ECHO * sign
        effects = {'pair:' + letters: magnitude, 'pair:' + letters[3:] + letters[:3]: -magnitude}
        note = '%s/%s reported %s' % (letters[:3], letters[3:], 'higher' if sign > 0 else 'lower')
        return _ev('move', 'echo', effects, note)
    if key.startswith('ccy:'):
        return _currency_move(clause, key, sign)
    if key == 'yield':
        magnitude = .6 * sign
        effects = {'ccy:USD': .5 * magnitude, 'gold': -.5 * magnitude,
                   'silver': -.4 * magnitude, 'eq:us': -.35 * magnitude,
                   'eq:global': -.3 * magnitude}
        return _ev('yield', 'driver', effects, 'US yields %s' % ('up' if sign > 0 else 'down'))
    return _asset_move(clause, key, sign)


def _move_events(clause, ment):
    return [_move_event(clause, key, text, sign)
            for (_, key, text), sign in _bind_moves(clause, ment)]


def _commodity_events(clause, ment, ctx):
    out, work = [], clause
    inv = INVENTORY.search(clause) or (INVENTORY_BARE.search(clause) if ctx else None)
    if inv:
        down = inv['v'] in _INV_DOWN
        sign = 1 if down else -1                    # draws are bullish for price, builds bearish
        mag, note = .8, 'inventory %s' % ('draw' if down else 'build')
        if inv['c']:
            if inv['c'].startswith(('less', 'smaller')):
                sign, mag = -sign, .5
                note += ' (smaller than expected)'
            else:
                mag = .9
                note += ' (larger than expected)'
        key = 'gas' if re.search(r'natural gas|\bgas\b', inv.group()) or (not INVENTORY.search(clause) and ctx == {'gas'}) else 'oil'
        out.append(_ev('energy', 'driver', {key: mag * sign, **({'ccy:CAD': .3 * mag * sign} if key == 'oil' else {})}, 'Energy ' + note))
        work = _mask(work, inv.span())
    keys = {m[2] for m in ment if m[2] in COMMODITIES} or set(ctx)
    for rx, sign, label in ((SUPPLY_DOWN, 1, 'supply pressure'), (SUPPLY_UP, -1, 'supply increase')):
        m = rx.search(work)
        if m and keys:
            for k in keys:
                eff = {k: .8 * sign}
                if k == 'oil':
                    eff['ccy:CAD'] = .3 * .8 * sign
                out.append(_ev('energy', 'driver', eff, '%s %s' % (k.capitalize(), label)))
            work = _mask(work, m.span())
    for rx, sign in ((DEMAND_DOWN, -1), (DEMAND_UP, 1)):
        m = rx.search(work)
        if m and ({'oil', 'copper', 'gas'} & keys):
            for k in keys & {'oil', 'copper', 'gas'}:
                out.append(_ev('energy', 'driver', {k: .6 * sign}, '%s demand %s' % (k.capitalize(), 'weaker' if sign < 0 else 'stronger')))
            work = _mask(work, m.span())
    return out, work


def _geo_risk_events(clause, ment):
    out, work = [], clause
    if HAVEN.search(clause) and not re.search(DOWN, clause):
        out.append(_ev('haven', 'driver', {'gold': .6}, 'Safe-haven demand'))
        work = HAVEN.sub(lambda m: ' ' * len(m.group()), work)
    region = re.search(GEO_REGION, clause)
    if region and GEO_TENSION.search(clause) and GEO_ACTIVE.search(clause) and not GEO_EASE.search(clause):
        out.append(_ev('geo', 'driver', {'oil': .6, 'gold': .4, 'ccy:CAD': .2}, 'Geopolitical tension in an energy-relevant region'))
        return out, work
    if region and re.search(r'ceasefire|truce|peace|de-?escalat\w+|sanctions? (?:eased|lifted|relief)', clause):
        out.append(_ev('geo', 'driver', {'oil': -.6, 'ccy:CAD': -.2}, 'De-escalation / deal in an energy-relevant region'))
        return out, work
    tariff_ease = TARIFF_OFF_EASE.search(clause)
    selloff = SELLOFF.search(clause) if MARKET_WORDS.search(clause) else None
    if selloff and SELLOFF_DISMISSED.search(clause[:selloff.start()]):
        selloff = None
    off = (RISK_OFF.search(clause) or selloff) if not tariff_ease else None
    on = RISK_ON.search(clause)
    if off and not on:
        p, mag = -1, .6
    elif on and not off:
        p, mag = 1, .5
    else:
        return out, work
    effects = {k: c * p * mag for k, c in RISK_SPILL.items()}
    note = 'Risk-%s event' % ('on' if p > 0 else 'off')
    t = TARIFF_TARGET.search(clause)
    if t and p < 0:
        ccy = _TARGET_CCY.get(re.sub(r'\W', '', t['t'])) or ('CAD' if t['t'].startswith('canad') else 'AUD' if t['t'].startswith('austral') else None)
        if ccy:
            effects['ccy:' + ccy] = effects.get('ccy:' + ccy, 0) - .6
            note = 'Tariff threat targeting %s' % ccy
    out.append(_ev('risk', 'driver', effects, note))
    return out, work


def _pieces(title):
    """Hard clauses (cause/effect splits); each holds comma segments that continue the subject."""
    return [[x.strip() for x in re.split(r',\s+', hard) if x.strip()] for hard in SPLIT.split(title) if hard.strip()]


def extract_text(text):
    text = text.lower()
    events, actor = [], None
    found = [c for c, p in COUNTRIES.items() if re.search(p, text)]
    title_country = found[0] if len(found) == 1 else None
    ctx = {m[2] for m in mentions(text) if m[2] in COMMODITIES}
    for piece in _pieces(text):
        # Release-versus-consensus comparisons are read over the whole piece, because they legitimately contain "expected".
        data, joined = _data_event(', '.join(piece), title_country)
        if data:
            events.append(data)
        segments = re.split(r',\s+', joined)
        for i, clause in enumerate(segments):
            banks = [c for c, p in CENTRAL_BANKS.items() if re.search(p, clause)]
            if len(banks) == 1:
                actor = banks[0]
            elif banks:
                actor = None
            elif i == 0:
                actor = None
            ment = mentions(clause)
            pol, work = _policy_event(clause, actor)   # policy phrases are masked first so "not in a hurry to cut" is not hedged away
            if HEDGE.search(work):
                continue
            if pol:
                events.append(pol)
            com, work = _commodity_events(work, mentions(work), ctx)
            events += com
            geo, work = _geo_risk_events(work, ment)
            events += geo
            if not pol and not com:
                events += _move_events(work, mentions(work))
    return events


_CACHE = {}


def extract(article):
    """Events for an article. Headline first; the publisher summary lead is a lower-weight fallback."""
    key = (article.get('title', ''), (article.get('summary') or '')[:400])
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    events = [dict(e, src='headline') for e in extract_text(article.get('title', ''))]
    if not events and article.get('summary'):
        lead = ' '.join(re.split(r'(?<=[.!?])\s+', article['summary'])[:2])
        events = [dict(e, src='summary', effects={k: round(v * .75, 3) for k, v in e['effects'].items()}) for e in extract_text(lead)]
    if len(_CACHE) > 6000:
        _CACHE.clear()
    _CACHE[key] = events
    return events
