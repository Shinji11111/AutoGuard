"""Calendar risk, expected news volatility and explicit multi-factor verdicts.

All levels are ordinal estimates, never a predicted return or price target.
"""
import hashlib
import json
import math
import re
import news_advisor
from pathlib import Path
from datetime import datetime

FF_SOURCE = 'Forex Factory Calendar'
FF_URL = 'https://nfs.faireconomy.media/ff_calendar_thisweek.json'
FF_INTERVAL = 900


def volatility(article):
    if article.get('record_type') == 'calendar':
        level = article.get('calendar_impact', 'Unknown')
        return dict(level=level, basis=article.get('source', 'Forex Factory Calendar').removesuffix(' Calendar'), reason='Publisher expected impact; not price direction')
    text = (article.get('title', '') + ' ' + article.get('summary', '')).lower()
    if re.search(r'\bfomc\b|rate decision|interest rate|\bcpi\b|\bpce\b|non.?farm|payroll|intervention|war\b|invasion|emergency|supply disruption', text):
        level, reason = 'High', 'Policy, inflation, employment or abrupt supply/geopolitical risk'
    elif re.search(r'\bgdp\b|\bpmi\b|\bism\b|retail sales|inventor|earnings|guidance|hawkish|dovish|tariff|inflation|unemployment|central bank|\bfed\b|\becb\b', text):
        level, reason = 'Medium', 'Macro, policy commentary, inventory or company catalyst'
    elif re.search(r'rises?|falls?|climbs?|drops?|gains?|slips?|surges?|rall(?:y|ies)|slides?', text):
        level, reason = 'Low', 'Reported market move without a recognized major catalyst'
    else:
        level, reason = 'Unknown', 'Insufficient context to estimate volatility'
    return dict(level=level, basis='AutoGuard estimate', reason=reason)


def parse_calendar(raw, now):
    if len(raw) > 2_000_000:
        raise ValueError('Calendar exceeds 2 MB')
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError('Invalid Forex Factory calendar format')
    out = []
    for row in data:
        if not isinstance(row, dict):
            continue
        try:
            stamp = datetime.fromisoformat(str(row.get('date', '')).replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                continue  # Never guess the export timezone.
            scheduled = stamp.timestamp()
            if not math.isfinite(scheduled) or abs(scheduled - now) > 14 * 86400:
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        title, currency = str(row.get('title') or '').strip()[:1000], str(row.get('country') or '').strip()
        if not title or currency not in ('USD','EUR','GBP','JPY','CHF','CAD','AUD','NZD','CNY','All'):
            continue
        impact = row.get('impact')
        levels = {'High':'High','Medium':'Medium','Low':'Low','Holiday':'Non-economic'}
        level = levels.get(impact, 'Unknown') if isinstance(impact, str) else 'Unknown'
        key = hashlib.sha256((FF_SOURCE + currency + title + str(scheduled)).encode()).hexdigest()
        forecast, previous = str(row.get('forecast') or '')[:100], str(row.get('previous') or '')[:100]
        out.append(dict(id=key, title=title, source=FF_SOURCE, category='Macro',
            url='https://www.forexfactory.com/calendar', published=None, scheduled=scheduled,
            record_type='calendar', currency=currency, calendar_impact=level,
            forecast=forecast, previous=previous,
            summary='Forecast: %s · Previous: %s. Export is a schedule, not confirmed release results.' % (forecast or '—', previous or '—'),
            first_seen=now, last_seen=now))
    return out


def calendar_currencies(ins):
    if ins.get('topic') in ('gold','silver','copper'):
        return {'USD'}
    if ins['category'] == 'Forex':
        return {ins.get('base'), ins.get('quote')} - {None, ''}
    if ins.get('topic') == 'index' or ins['category'] == 'Stocks':
        text = (ins['symbol'] + ' ' + ins.get('description','') + ' ' + ins.get('path','')).lower()
        local = 'EUR' if re.search(r'dax|de40|cac|euro', text) else 'GBP' if re.search(r'ftse|uk100', text) else 'JPY' if re.search(r'nikkei|jp225', text) else ins.get('quote')
        _, _, index_currency = index_details(ins.get('symbol', ''), ins.get('description', ''), ins.get('path', ''))
        return {'USD', index_currency or local} - {None, ''}
    return set()


_INDEX_DETAILS = (
    (('S&P 500', 'S&P500', 'S&P', 'SP500', 'SPX', 'US500'), ('eq:sp500', 'eq:us'), 'USD'),
    (('NASDAQ', 'NASDAQ 100', 'NAS100', 'NDX', 'US100', 'USTEC'), ('eq:nasdaq', 'eq:us'), 'USD'),
    (('DOW', 'DOW JONES', 'DJIA', 'US30'), ('eq:dow', 'eq:us'), 'USD'),
    (('DAX', 'DE40', 'GER40'), ('eq:de',), 'EUR'),
    (('FTSE', 'FTSE 100', 'FTSE100', 'UK100'), (), 'GBP'),
    (('NIKKEI', 'NIKKEI 225', 'NIKKEI225', 'JP225'), (), 'JPY'),
    (('CAC', 'CAC 40', 'CAC40'), (), 'EUR'),
)


def index_details(symbol, description='', path=''):
    symbol = symbol.upper()
    metadata = f'{description} {path}'.upper()
    for details in _INDEX_DETAILS:
        if symbol.startswith(details[0]):
            return details
    for details in _INDEX_DETAILS:
        if any(re.search(r'\b' + re.escape(alias) + r'\b', metadata) for alias in details[0]):
            return details
    return (), (), ''


def calendar_relevant(row, ins):
    c = row.get('currency')
    title = row.get('title', '').lower()
    energy = bool(re.search(r'opec|crude|oil inventor|natural gas|gas storage', title))
    if energy:
        return ins.get('topic') in ('oil','gas') or 'CAD' in (ins.get('base'), ins.get('quote'))
    return c == 'All' or c in calendar_currencies(ins)


def verified_broker_offset(mt5, now):
    """Use this account's live EA clock; never infer a timezone from a stale tick."""
    terminal, account = mt5.terminal_info(), mt5.account_info()
    if terminal is None or account is None:
        raise ValueError('Broker clock verification unavailable')
    path = Path(terminal.data_path) / 'MQL5' / 'Files' / 'AutoGuard-status.ini'
    if not -2 <= now - path.stat().st_mtime <= 15:
        raise ValueError('AutoGuard EA clock heartbeat unavailable or stale')
    fields = dict(line.split('=', 1) for line in path.read_text(encoding='utf-8').splitlines() if '=' in line)
    if fields.get('State') == 'stopped' or fields.get('Login') != str(account.login) or fields.get('Server') != account.server:
        raise ValueError('AutoGuard EA clock does not match the active broker account')
    utc, broker = float(fields['UTC']), float(fields['BrokerTime'])
    if not math.isfinite(utc + broker):
        raise ValueError('AutoGuard EA broker clock is invalid')
    offset = round((broker - utc) / 60) * 60
    if abs(now - utc) > 15 or abs(offset) > 14 * 3600 or abs(broker - utc - offset) > 2:
        raise ValueError('AutoGuard EA broker clock is invalid')
    return offset


def price_context(mt5, symbol, now):
    """Completed bars only. Missing/stale data is a stated blocker, never a vote."""
    result = dict(available=False, frames={}, error='')
    try:
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            raise ValueError('Live quote unavailable')
        offset = verified_broker_offset(mt5, now)
        quote_time = float(tick.time) - offset
        if not math.isfinite(quote_time) or now - quote_time > 300 or quote_time > now + 60:
            raise ValueError('Live quote unavailable or older than five minutes')
        bid, ask = float(tick.bid), float(tick.ask)
        if not (0 < bid <= ask and math.isfinite(bid + ask)):
            raise ValueError('Invalid live bid/ask')
        for name, seconds in (('H1',3600),('H4',14400)):
            rows = mt5.copy_rates_from_pos(symbol, getattr(mt5, 'TIMEFRAME_' + name), 1, 80)
            if rows is None or len(rows) < 50:
                raise ValueError('Need 50 completed %s candles' % name)
            bars = sorted((dict(time=float(b['time']) - offset, high=float(b['high']), low=float(b['low']), close=float(b['close'])) for b in rows), key=lambda b:b['time'])
            if any(not all(math.isfinite(b[k]) for k in b) or not 0 < b['low'] <= b['close'] <= b['high'] for b in bars):
                raise ValueError('Invalid %s price history' % name)
            if any(b['time'] - a['time'] < seconds for a, b in zip(bars, bars[1:])):
                raise ValueError('Duplicate or overlapping %s candles' % name)
            if bars[-1]['time'] + seconds > now + 60 or now - (bars[-1]['time'] + seconds) > seconds * 2:
                raise ValueError('%s completed candles are stale or unfinished' % name)
            closes = [b['close'] for b in bars]
            fast, slow = sum(closes[-20:])/20, sum(closes[-50:])/50
            atr = sum(max(b['high']-b['low'], abs(b['high']-p['close']), abs(b['low']-p['close'])) for p,b in zip(bars[-15:-1], bars[-14:]))/14
            if atr <= 0:
                raise ValueError('No usable %s volatility' % name)
            trend = 'BUY' if closes[-1] > fast > slow else 'SELL' if closes[-1] < fast < slow else 'MIXED'
            result['frames'][name] = dict(trend=trend, atr=round(atr,8), momentum_atr=round((closes[-1]-closes[-6])/atr,2),
                bars=bars,
                support=min(b['low'] for b in bars[-20:]), resistance=max(b['high'] for b in bars[-20:]), close=closes[-1],
                range_atr=round((bars[-1]['high']-bars[-1]['low'])/atr,2))
        result.update(available=True, bid=bid, ask=ask, broker_utc_offset_seconds=offset,
            quote_age_seconds=round(now-quote_time, 1), spread_atr=round((ask-bid)/result['frames']['H1']['atr'],3))
        result['market_state'] = ('SIDEWAYS' if all(abs(f['momentum_atr']) < .25 or f['trend'] == 'MIXED'
                                                   for f in result['frames'].values()) else 'DIRECTIONAL')
    except Exception as e:
        result['error'] = str(e)
    return result


def conclusions(result, items, sources, now, price=None, ai=None):
    """Always conclude BUY, SELL or NO TRADE; preserve bias for calibration."""
    ins = result['instrument']
    relevant = [dict(x, volatility=volatility(x)) for x in items if x.get('record_type') == 'calendar'
                and now-1800 <= x.get('scheduled',0) <= now+7*86400 and calendar_relevant(x, ins)]
    relevant.sort(key=lambda x:x['scheduled'])
    health = next((s for s in sources if s['source'] == FF_SOURCE), {})
    calendar_ok = bool(health.get('last_success') and 0 <= now-health['last_success'] <= FF_INTERVAL*2 and not health.get('error'))
    calendar_providers = [FF_SOURCE] if calendar_ok else []
    tv_source = 'TradingView Calendar'
    tv_health = next((s for s in sources if s['source'] == tv_source), {})
    tv_fresh = bool(tv_health.get('last_success') and not tv_health.get('error') and
                    0 <= now-tv_health['last_success'] <= FF_INTERVAL*2)
    required_currencies = calendar_currencies(ins)
    covered_currencies = {x.get('currency') for x in relevant if
        tv_source in x.get('sources', [x.get('source')]) and
        0 <= now-x.get('last_seen', 0) <= FF_INTERVAL*2}
    if tv_fresh and required_currencies and required_currencies <= covered_currencies:
        calendar_ok = True
        calendar_providers.append(tv_source)
    imminent = [x for x in relevant if x['calendar_impact'] == 'High' and now-1800 <= x['scheduled'] <= now+3600]
    result['price_analysis'] = price or dict(available=False, error='Live price analysis unavailable', frames={})
    result['valid_until'] = now + 60
    for name, h in result['horizons'].items():
        view = h['bias'] if h['bias'] != 'WAIT' else h.get('lean') or 'NEUTRAL'
        blocks = list(h['reasons'])
        checklist = dict(news='fail' if blocks or view not in ('BUY', 'SELL') else 'pass',
                         coverage='fail', calendar='pass' if calendar_ok and not imminent else 'fail',
                         h1='fail', h4='fail', market='fail')
        if ai is not None:
            all_evidence = h.pop('review_evidence', h['evidence'])
            result.setdefault('audit_evidence', {})[name] = all_evidence
            if name == 'day':
                from news_intelligence import publisher
                result['hierarchy_evidence'] = all_evidence
                ids = {i for e in all_evidence for i in e.get('review_ids', [e['id']])}
                result['hierarchy_records'] = {x['id']: dict(id=x['id'], title=x.get('title', '')[:240],
                    excerpt=x.get('summary', '')[:240], published=x.get('published'),
                    publisher_id=publisher(x.get('source', '')), source=x.get('source'),
                    bulk={k: (x.get('ai_analysis') or {}).get(k) for k in ('summary', 'evidence', 'uncertainty', 'effects', 'impact', 'confidence', 'event_type', 'expected_horizon', 'model', 'schema_version')})
                    for x in items if x['id'] in ids}
                result['hierarchy_source_health'] = [dict(source=s.get('source'), error=s.get('error'),
                    fresh=bool(s.get('last_success')) and now-s['last_success'] <= max(180, s.get('interval_seconds', 30)*2)) for s in sources]
            coverage = news_advisor.review_coverage(ins, all_evidence, items)
            archive_pending = ai.get('pending', 0)
            if not ai.get('enabled') or not ai.get('storage_ok', True):
                blocks.append('AI analysis unavailable; evidence validation is required before BUY/SELL')
            if not coverage['evidence_records']:
                blocks.append('No identified news evidence available for AI validation')
            if coverage['pending']:
                blocks.append('AI analysis incomplete: %d of %d decision evidence records still pending' % (coverage['pending'], coverage['evidence_records']))
            if coverage['contested_ids']:
                blocks.append('AI and headline rules disagree or AI direction is unresolved for %d decision events' % len(coverage['contested_ids']))
            ready = bool(coverage['evidence_records']) and not coverage['pending'] and not coverage['contested_ids'] and bool(ai.get('enabled')) and ai.get('storage_ok', True)
            h['ai_readiness'] = dict(coverage, required=True, archive_pending=archive_pending, ready=ready)
            checklist['coverage'] = 'pass' if ready else 'fail'
            reviewed = {x['id']: x['ai_analysis'] for x in items if x.get('ai_analysis')}
            for e in h['evidence']:
                e['contested'] = e.get('id') in coverage['contested_ids']
                e['ai_views'] = [dict(summary=r.get('summary', '')[:240], uncertainty=r.get('uncertainty', '')[:160],
                                      direction=news_advisor.direction(r, ins), confidence=r.get('confidence'))
                                 for i in e.get('review_ids', [e.get('id')]) if (r := reviewed.get(i))][:3]
        if not calendar_ok:
            blocks.append('Economic calendar unavailable, stale or missing instrument currency coverage; release risk cannot be verified')
        if imminent:
            blocks.append('High-impact release within one hour / released within 30 minutes: ' + ', '.join(x['currency']+' '+x['title'] for x in imminent))
        p = result['price_analysis']
        price_blocks_start = len(blocks)
        reaction = dict(confirmed=False, reason='Market reaction unavailable')
        if not p['available']:
            blocks.append(p['error'] or 'Live price analysis unavailable')
        elif view in ('BUY','SELL'):
            sign = 1 if view == 'BUY' else -1
            for frame in ('H1', 'H4'):
                f = p['frames'][frame]
                checklist[frame.lower()] = 'pass' if f['trend'] == view and sign * f.get('momentum_atr', 0) >= .25 else 'fail'
            if p.get('market_state') == 'SIDEWAYS':
                blocks.append('Underlier is sideways with no confirmed directional market bias')
            if any(p['frames'][f]['trend'] != view for f in ('H1','H4')):
                blocks.append('Completed H1 and H4 trends do not both confirm the news direction')
            if any(sign * p['frames'][f].get('momentum_atr', 0) < .25 for f in ('H1','H4')):
                blocks.append('H1/H4 market moves do not both confirm direction by at least 0.25 ATR')
            # Require an observed completed H1 response after the latest supporting
            # cause-type event; trends that predate a headline are not its reaction.
            catalysts = [e for e in h['evidence'] if e.get('kind') == 'driver' and
                         e['sign'] == sign and isinstance(e.get('published'), (int, float))]
            bars = p['frames']['H1'].get('bars', [])
            if catalysts and bars:
                stamp = max(e['published'] for e in catalysts)
                before = [b for b in bars if b['time'] + 3600 <= stamp]
                after = [b for b in bars if b['time'] >= stamp]
                if before and after:
                    move = (after[-1]['close'] - before[-1]['close']) / p['frames']['H1']['atr']
                    live_move = ((p['bid'] + p['ask']) / 2 - after[-1]['close']) / p['frames']['H1']['atr']
                    reaction = dict(confirmed=sign*move >= .1 and sign*live_move >= -.25,
                        catalyst_at=stamp, move_atr=round(move, 3), live_followthrough_atr=round(live_move, 3),
                        reason='Completed post-news H1 move must agree by 0.1 ATR; live price must not reverse by 0.25 ATR')
                else:
                    reaction['reason'] = 'Need completed H1 candles before and after the latest supporting news'
            else:
                reaction['reason'] = 'Dated cause-type news and H1 history required to verify market reaction'
            if not reaction['confirmed']:
                blocks.append('Market reaction unconfirmed: ' + reaction['reason'])
            if p['spread_atr'] > .15:
                blocks.append('Spread exceeds 15% of H1 ATR')
            if p['frames']['H1']['range_atr'] > 2.5:
                blocks.append('Last completed H1 range exceeds 2.5 ATR; elevated price shock risk')
        decision = view if view in ('BUY','SELL') and not blocks else 'NO TRADE'
        checklist['market'] = 'pass' if p['available'] and len(blocks) == price_blocks_start and reaction['confirmed'] else 'fail'
        favorable = [x for x in h['evidence'] if x['sign'] > 0][:3]
        unfavorable = [x for x in h['evidence'] if x['sign'] < 0][:3]
        codes = []
        for reason in blocks:
            text = reason.lower()
            code, kind = ('NEWS_CONFIRMATION', 'confirmation')
            if not p['available'] and reason == (p.get('error') or 'Live price analysis unavailable'): code, kind = 'MARKET_DATA_UNAVAILABLE', 'data'
            elif 'source' in text: code, kind = 'SOURCE_HEALTH', 'data'
            elif 'calendar unavailable' in text: code, kind = 'CALENDAR_UNAVAILABLE', 'data'
            elif 'high-impact release' in text: code, kind = 'CALENDAR_EXCLUSION', 'safety'
            elif 'ai analysis' in text or 'ai validation' in text: code, kind = 'HEADLINE_COVERAGE', 'data'
            elif 'ai and headline' in text: code, kind = 'HEADLINE_CONTESTED', 'confirmation'
            elif 'spread' in text: code, kind = 'SPREAD', 'safety'
            elif 'shock' in text: code, kind = 'PRICE_SHOCK', 'safety'
            elif 'market reaction' in text: code, kind = 'REACTION_UNCONFIRMED', 'confirmation'
            elif 'trend' in text: code, kind = 'TREND_UNCONFIRMED', 'confirmation'
            elif 'momentum' in text or '0.25 atr' in text: code, kind = 'MOMENTUM_UNCONFIRMED', 'confirmation'
            elif 'sideways' in text: code, kind = 'SIDEWAYS', 'confirmation'
            elif reason == 'Weak or balanced news pressure': code, kind = 'NEWS_PRESSURE', 'confirmation'
            elif reason == 'Material disagreement between drivers': code, kind = 'NEWS_DISAGREEMENT', 'confirmation'
            elif reason.startswith('Need two independent confirming events'): code, kind = 'NEWS_CORROBORATION', 'confirmation'
            elif reason == 'No dated, interpretable instrument evidence in this window': code, kind = 'NEWS_EVIDENCE_MISSING', 'data'
            elif not p['available'] and reason == (p.get('error') or 'Live price analysis unavailable'): code, kind = 'MARKET_DATA_UNAVAILABLE', 'data'
            codes.append(dict(code=code, kind=kind, reason=reason))
        h.update(decision=decision, directional_view=view, decision_reasons=blocks, blocker_codes=codes,
            checklist=checklist,
            action_allowed=decision in ('BUY', 'SELL'),
            market_reaction=reaction,
            decision_state=('CONFIRMED' if decision != 'NO TRADE' else
                            'SIDEWAYS' if p.get('market_state') == 'SIDEWAYS' else 'UNCONFIRMED'),
            verdict=('%s: %s news pressure (%+.1f/100), %d events across %d publishers. %s' %
                (decision, view.lower(), h['score'], h['count'], h['publishers'],
                 ' '.join(blocks) if blocks else 'Independent fresh drivers, market moves and observed post-news reaction agree; no nearby high-impact event in the available calendar.')),
            analysis=dict(bull_case=[x['reason'] for x in favorable], bear_case=[x['reason'] for x in unfavorable],
                invalidation='Reassess if opposite policy/data drivers emerge, either H1/H4 trend reverses, quotes become stale or a high-impact event enters the risk window.',
                calendar_verified=calendar_ok, calendar_providers=calendar_providers, calendar_events=relevant[:20], imminent_events=imminent))
    result['method'] = 'Shared publisher/social data gatherer, independent news drivers, H1/H4 market moves, post-news reaction and calendar risk'
    result['limitations'] = (
        'NO TRADE and senior veto apply only to optional news/AI research confirmation. '
        'Live manual trading remains available subject to its own safeguards. '
        'This assessment cannot place orders. Evidence ratings measure only coverage and agreement. '
        'Unclear news remains unresolved. Missing confirmation is distinguished from a sideways market.'
    )
    return result
