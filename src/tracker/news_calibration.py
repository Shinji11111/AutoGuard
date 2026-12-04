"""Outcome calibration for news assessments (measures accuracy; places no orders).

Every assessment that is viewed is logged. Once its horizon has passed, the log row is resolved against
the instrument's actual MT5 price move, expressed in typical daily-range units so that EURUSD, gold and
an index are comparable. The report then shows, per horizon and tier (BUY/SELL, LEAN, WAIT), how often the
call matched the move, with a 95% Wilson interval, and how many samples that rests on.

This is a descriptive audit, not a trained forecasting model. Event weights remain neutral.
"""
import json
import hashlib
import math
import os
import threading
import time

HORIZON_SECONDS = {'day': 86400, 'week': 7 * 86400}
FLAT = .25           # moves smaller than this many daily-range units count as flat, not as a hit or a miss
MIN_SAMPLES = 30
MAX_ROWS = 20000
SETTLE = 300         # wait past the horizon before reading the price
AUDIT_INTERVAL = 300  # unchanged gates: at most one feature snapshot per five minutes


def decision_snapshot(result):
    """Detached, public assessment inputs only; never copy worker/account settings.

    This preserves what was available when viewed, not a claim that the original
    feed archive or a tick-accurate executable trade can be reconstructed.
    """
    def pick(row, keys):
        return {k: row[k] for k in keys.split() if k in row}
    horizons = {}
    for name, h in result.get('horizons', {}).items():
        horizons[name] = pick(h, 'bias lean score baseline_score baseline_count change count publishers '
            'drivers stories conflict agreement opposing reasons decision directional_view decision_state '
            'decision_reasons blocker_codes checklist market_reaction ai_readiness analysis')
        horizons[name]['evidence'] = [pick(e, 'id title url source published sign weight reason kind etype '
            'corroboration review_ids also ai_views') for e in
            result.get('audit_evidence', {}).get(name, h.get('review_evidence', h.get('evidence', [])))]
    review = result.get('senior_review', {})
    senior = pick(review, 'available status verdict assessed_at valid_until schema_version input_hash '
        'model provider expected_horizon confidence why against uncertainties invalidated_if')
    senior['stages'] = {role: pick(stage, 'status model provider schema_version input_hash output coverage')
                        for role, stage in review.get('stages', {}).items() if isinstance(stage, dict)}
    snapshot = dict(schema_version=1, assessed_at=result.get('assessed_at'),
        valid_until=result.get('valid_until'), method=result.get('method'),
        scoring_parameters=result.get('scoring_parameters', {}), horizons=horizons,
        news_pressure=result.get('news_pressure', {}),
        price=pick(result.get('price_analysis', {}), 'available error frames spread_atr bid ask market_state'),
        source_health=result.get('hierarchy_source_health', []),
        records={key: pick(row, 'id title excerpt url source published publisher_id record_type bulk')
                 for key, row in result.get('hierarchy_records', {}).items()},
        senior=senior, final_advice=result.get('final_advice', {}))
    return json.loads(json.dumps(snapshot, ensure_ascii=False, allow_nan=False))


def wilson(hits, n, z=1.96):
    if not n:
        return None
    p = hits / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, centre - half), 3), round(min(1, centre + half), 3)]


def tier(row):
    if row['bias'] in ('BUY', 'SELL'):
        return row['bias']
    return 'LEAN' if row.get('lean') else 'WAIT'


def call_sign(row):
    name = row['bias'] if row['bias'] in ('BUY', 'SELL') else row.get('lean')
    return 1 if name == 'BUY' else -1 if name == 'SELL' else 0


class Calibration:
    def __init__(self, folder):
        self.path = os.path.join(folder, 'calibration.jsonl')
        self.lock = threading.RLock()
        os.makedirs(folder, exist_ok=True)
        self.rows = self._load()
        self.audit_path = os.path.join(folder, 'news_decisions.jsonl')
        self.last_audit = {}

    def _audit(self, symbol, snapshot, now):
        # Price/decay noise is sampled; gate, evidence and review transitions log
        # immediately. This journal is append-only, independent of MAX_ROWS and
        # the feed's rolling retention. Never use it to train live weights.
        def gates(row):
            return [dict(code=b.get('code'), kind=b.get('kind'), cluster_ids=b.get('cluster_ids'))
                    for b in row if isinstance(b, dict)]
        state = dict(final={k: snapshot['final_advice'].get(k) for k in
                           ('final_verdict', 'senior_verdict', 'deterministic_verdict', 'disagreement')},
            final_blockers=gates(snapshot['final_advice'].get('blockers', [])),
            horizons={name: dict({k: h.get(k) for k in ('bias', 'lean', 'decision', 'checklist')},
                                blockers=gates(h.get('blocker_codes', [])))
                      for name, h in snapshot['horizons'].items()},
            evidence={name: sorted((str(e.get('id')), e.get('sign', 0)) for e in h['evidence'])
                      for name, h in snapshot['horizons'].items()},
            review={k: snapshot['senior'].get(k) for k in ('available', 'verdict', 'input_hash', 'assessed_at')},
            stages={role: stage.get('status') for role, stage in snapshot['senior']['stages'].items()})
        signature = hashlib.sha256(json.dumps(state, sort_keys=True).encode('utf-8')).hexdigest()
        previous = self.last_audit.get(symbol)
        if previous and previous[0] == signature and 0 <= now - previous[1] < AUDIT_INTERVAL:
            return
        with open(self.audit_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(t=now, symbol=symbol, signature=signature, snapshot=snapshot),
                               ensure_ascii=False, allow_nan=False) + '\n')
        self.last_audit[symbol] = (signature, now)

    # -- storage -------------------------------------------------------------------------
    def _load(self):
        rows = []
        try:
            with open(self.path, encoding='utf-8') as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        if self._valid(row):
                            rows.append(row)
                    except ValueError:
                        continue
        except OSError:
            pass
        return rows[-MAX_ROWS:]

    @staticmethod
    def _valid(row):
        if not isinstance(row, dict): return False
        if not isinstance(row.get('symbol'), str) or not row['symbol'] or not isinstance(row.get('horizon'), str) or row['horizon'] not in HORIZON_SECONDS: return False
        if row.get('bias') not in ('BUY', 'SELL', 'WAIT') or row.get('lean') not in (None, 'BUY', 'SELL'): return False
        if not isinstance(row.get('t'), (int, float)) or not math.isfinite(row['t']) or row['t'] <= 0: return False
        if 'outcome' not in row: return False
        o = row['outcome']
        return o is None or (isinstance(o, dict) and o.get('sign') in (-1, 0, 1) and isinstance(o.get('move'), (int, float)) and math.isfinite(o['move']))

    def _save(self):
        self.rows = self.rows[-MAX_ROWS:]
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            for row in self.rows:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
        os.replace(tmp, self.path)

    # -- logging -------------------------------------------------------------------------
    def log(self, result, now=None):
        """Record non-overlapping horizons per symbol, including WAITs as a baseline."""
        now = time.time() if now is None else now
        symbol = result['instrument']['symbol']
        with self.lock:
            snapshot = decision_snapshot(result)
            self._audit(symbol, snapshot, now)
            saved_rows = list(self.rows)
            latest = {}
            for r in self.rows:
                key = (r['symbol'], r['horizon'])
                latest[key] = max(latest.get(key, 0), r['t'])
            added = False
            for horizon, h in result['horizons'].items():
                if horizon not in HORIZON_SECONDS or now - latest.get((symbol, horizon), -math.inf) < HORIZON_SECONDS[horizon]:
                    continue
                drivers = {(e['etype'], e['sign']) for e in h.get('evidence', []) if e.get('kind') == 'driver' and e.get('sign')}
                self.rows.append(dict(t=now, symbol=symbol, horizon=horizon, bias=h['bias'], lean=h.get('lean'), score=h['score'],
                                      drivers=[dict(etype=a, sign=b) for a, b in sorted(drivers)], clusters=h.get('count', 0),
                                      snapshot=snapshot, outcome=None))
                added = True
            if added:
                try:
                    self._save()
                except OSError:
                    self.rows = saved_rows
                    raise

    # -- resolving -----------------------------------------------------------------------
    @staticmethod
    def _bars(raw):
        out = []
        for r in raw if raw is not None else []:
            bar = (int(r['time']), float(r['open']), float(r['high']), float(r['low']), float(r['close']))
            if all(math.isfinite(x) for x in bar) and min(bar[1:]) > 0 and bar[2] >= max(bar[1], bar[3], bar[4]) and bar[3] <= min(bar[1], bar[4]):
                out.append(bar)
        return sorted(out)

    @staticmethod
    def daily_range(bars, before):
        days = {}
        for t, _, hi, lo, _ in bars:
            if t // 86400 < before // 86400 and t >= (before // 86400 - 15) * 86400:
                d = days.setdefault(t // 86400, [hi, lo])
                d[0], d[1] = max(d[0], hi), min(d[1], lo)
        spans = [hi - lo for hi, lo in days.values() if hi > lo]
        return sum(spans) / len(spans) if len(spans) >= 3 else None

    @staticmethod
    def price_at(bars, t):
        # H1 resolution is approximate. Never substitute a distant bar after a
        # weekend or a missing history segment for the intended horizon.
        return next((b[1] for b in bars if t <= b[0] < t + 3600), None)

    def resolve(self, mt5, now=None):
        """Fill in outcomes for rows whose horizon has passed. Returns the number resolved."""
        from datetime import datetime, timezone
        from news_context import verified_broker_offset

        now = time.time() if now is None else now
        done = 0
        with self.lock:
            pending = [r for r in self.rows if r['outcome'] is None
                       and r['t'] + HORIZON_SECONDS[r['horizon']] + SETTLE <= now]
            if not pending:
                return 0
            try:
                offset = verified_broker_offset(mt5, now)
            except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError):
                return 0
            for symbol in {r['symbol'] for r in pending}:
                mine = [r for r in pending if r['symbol'] == symbol]
                start = min(r['t'] for r in mine) - 16 * 86400
                try:
                    end = min(now, max(r['t'] + HORIZON_SECONDS[r['horizon']] for r in mine) + 3600)
                    # Convert UTC bounds to the broker clock, then normalize returned bars to UTC.
                    raw = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_H1,
                                               datetime.fromtimestamp(start + offset, timezone.utc),
                                               datetime.fromtimestamp(end + offset, timezone.utc))
                    bars = [(broker_time - offset, *prices) for broker_time, *prices in self._bars(raw)
                            if broker_time - offset <= now]
                except Exception:
                    continue
                for r in mine:
                    span = HORIZON_SECONDS[r['horizon']]
                    p0, p1 = self.price_at(bars, r['t']), self.price_at(bars, r['t'] + span)
                    scale = self.daily_range(bars, r['t'])
                    if p0 is None or p1 is None or not scale or not bars or bars[-1][0] < r['t'] + span:
                        continue   # not enough price history yet; stays pending
                    move = (p1 - p0) / (scale * math.sqrt(span / 86400))
                    r['outcome'] = dict(move=round(move, 3), sign=1 if move >= FLAT else -1 if move <= -FLAT else 0)
                    done += 1
            if done:
                self._save()
        return done

    # -- reporting -----------------------------------------------------------------------
    def report(self):
        with self.lock:
            rows = [r for r in self.rows if r['outcome']]
            total, pending = len(self.rows), len(self.rows) - len(rows)
        out = {}
        for horizon in HORIZON_SECONDS:
            block = {}
            mine = [r for r in rows if r['horizon'] == horizon]
            ups = sum(1 for r in mine if r['outcome']['sign'] > 0)
            downs = sum(1 for r in mine if r['outcome']['sign'] < 0)
            for name in ('BUY', 'SELL', 'LEAN', 'WAIT'):
                group = [r for r in mine if tier(r) == name]
                entry = dict(n=len(group))
                if name == 'WAIT':
                    entry['mean_abs_move'] = round(sum(abs(r['outcome']['move']) for r in group) / len(group), 3) if group else None
                else:
                    signed = [(call_sign(r), r['outcome']) for r in group]
                    hits = sum(1 for c, o in signed if o['sign'] == c)
                    misses = sum(1 for c, o in signed if o['sign'] == -c)
                    entry.update(hits=hits, misses=misses, flat=len(group) - hits - misses,
                                 hit_rate=round(hits / (hits + misses), 3) if hits + misses else None,
                                 interval=wilson(hits, hits + misses),
                                 mean_edge=round(sum(c * o['move'] for c, o in signed) / len(signed), 3) if signed else None)
                block[name] = entry
            block['market_up_rate'] = round(ups / (ups + downs), 3) if ups + downs else None
            out[horizon] = block
        return dict(horizons=out, resolved=len(rows), pending=pending, logged=total, weights=self.weights(), min_samples=MIN_SAMPLES,
                    adaptive_weights=False,
                    decision_audit=dict(file='news_decisions.jsonl', append_only=True,
                        unchanged_gate_sample_seconds=AUDIT_INTERVAL, scope='Viewed assessments only',
                        outcome_metric='Directional H1 endpoint move; not executable trade profit'),
                    note='Descriptive audit only, for instruments you opened, with non-overlapping horizons per symbol. '
                         'H1 bar opens approximate endpoints by less than one hour; history gaps remain pending. '
                         'Fewer than %d decisive calls in a tier is especially uncertain; flat calls are excluded from hit rates. '
                         'Intervals assume independent samples, but shared events and instruments can still be correlated. '
                         'A hit rate near the market_up_rate for BUY (or its complement for SELL) means no edge over drift. '
                         'Move units use prior completed UTC days, scaled to the horizon; spread and trading costs are excluded. '
                         'Automatic event-weight learning is disabled.' % MIN_SAMPLES)

    def weights(self):
        """Neutral weights: viewed, selected outcomes are not independent training data."""
        return {}
