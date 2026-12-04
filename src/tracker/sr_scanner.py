"""Fast, incrementally-cached multi-timeframe Major S/R Market Watch scanner.

Monitors visible MT5 Market Watch instruments across D1, H4, and H1 using deep
completed-candle history (2,500-3,000+ bars per timeframe) and surfaces
instruments currently hovering at or inside verified Major S/R levels.

Informational scanning only: never executes trades, modifies stops, or vetoes
manual entries.
"""
import logging
import math
import threading
import time

from major_sr import (
    CONFIRMATION_CONTEXT,
    TIMEFRAMES,
    TIMEFRAME_SPECS,
    detect_major_zones,
    evaluate_hover,
)

MAX_SCAN_SYMBOLS = 80
TICK_REFRESH_SECONDS = 8.0
IDLE_SLEEP_SECONDS = 2.0
BAR_RECHECK_SECONDS = 45.0


def _categorize(symbol, path, desc):
    text = ('%s %s %s' % (symbol, path, desc)).lower()
    if any(k in text for k in ('crypto', 'bitcoin', 'ethereum', 'btc', 'eth', 'sol', 'xrp', 'doge')):
        return 'Crypto'
    if any(k in text for k in ('metal', 'gold', 'silver', 'xau', 'xag', 'xpt', 'xpd')):
        return 'Metals'
    if any(k in text for k in ('index', 'indices', 'us30', 'us500', 'us100', 'nas', 'spx', 'dax', 'ger', 'uk100', 'jp225')):
        return 'Indices'
    if any(k in text for k in ('oil', 'brent', 'wti', 'gas', 'energy', 'xti', 'xbr')):
        return 'Energy'
    if any(k in text for k in ('forex', 'fx', 'major', 'minor', 'exotic')) or (
        len(symbol) >= 6 and symbol[:6].isalpha()
    ):
        return 'Forex'
    return 'Markets'


def _extract_closed_bars(raw):
    if raw is None or len(raw) == 0:
        return []
    out = []
    for row in raw:
        out.append({
            'time': int(row['time']),
            'open': float(row['open']),
            'high': float(row['high']),
            'low': float(row['low']),
            'close': float(row['close']),
        })
    return out


class MajorSRScanner:
    def __init__(self, mt5_module, state, mt5_lock):
        self.mt5 = mt5_module
        self.state = state
        self.mt5_lock = mt5_lock
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._force_rescan = False
        self._account_key = None
        # (symbol, timeframe) -> {last_bar_time, checked_at, zones, atr, scanned_bars}
        self._zone_cache = {}
        self._snapshot = {
            'connected': False,
            'scanning': False,
            'account': None,
            'updated_at': None,
            'scan_ms': 0,
            'symbols_scanned': 0,
            'total_visible': 0,
            'timeframes': list(TIMEFRAMES),
            'lookback_map': {tf: TIMEFRAME_SPECS[tf]['lookback'] for tf in TIMEFRAMES},
            'suggestions': [],
            'error': '',
        }

    def snapshot(self):
        with self._lock:
            return dict(self._snapshot, suggestions=list(self._snapshot['suggestions']))

    def request_refresh(self, force=False):
        with self._lock:
            if force:
                self._force_rescan = True
            self._snapshot['scanning'] = True
        self._wake.set()
        return self.snapshot()

    def _collect_visible_symbols(self):
        with self.mt5_lock:
            if not self.mt5 or not self.state.get('connected'):
                return None, []
            ai = self.mt5.account_info()
            if ai is None or not ai.login:
                return None, []
            account_key = '%s|%s' % (ai.server, ai.login)
            raw_syms = self.mt5.symbols_get() or ()
            items = []
            for s in raw_syms:
                if not getattr(s, 'visible', False):
                    continue
                name = getattr(s, 'name', '')
                if not name or name.startswith('AGLAB_'):
                    continue
                if getattr(s, 'trade_mode', 1) == 0:
                    continue
                items.append({
                    'symbol': name,
                    'description': getattr(s, 'description', '') or '',
                    'path': getattr(s, 'path', '') or '',
                    'digits': int(getattr(s, 'digits', 5) or 5),
                    'point': float(getattr(s, 'point', 0.0) or 0.0),
                    'category': _categorize(name, getattr(s, 'path', '') or '', getattr(s, 'description', '') or ''),
                })
            return account_key, items

    def _scan_symbol(self, account_key, sym_info, force_bars):
        symbol = sym_info['symbol']
        now = time.time()

        # 1) Read fresh live quote briefly under lock
        with self.mt5_lock:
            if not self.mt5 or not self.state.get('connected'):
                return None
            ai = self.mt5.account_info()
            if ai is None or ('%s|%s' % (ai.server, ai.login)) != account_key:
                return None
            tick = self.mt5.symbol_info_tick(symbol)
            if tick is None or not math.isfinite(tick.bid) or not math.isfinite(tick.ask) or tick.bid <= 0.0 or tick.ask < tick.bid:
                return []
            bid, ask = float(tick.bid), float(tick.ask)

        matches = []
        for tf in TIMEFRAMES:
            spec = TIMEFRAME_SPECS[tf]
            cache_key = (symbol, tf)
            cached = None if force_bars else self._zone_cache.get(cache_key)
            need_full = cached is None

            if cached is not None and (now - cached['checked_at']) >= BAR_RECHECK_SECONDS:
                with self.mt5_lock:
                    if not self.mt5 or not self.state.get('connected'):
                        return None
                    ai = self.mt5.account_info()
                    if ai is None or ('%s|%s' % (ai.server, ai.login)) != account_key:
                        return None
                    tf_const = getattr(self.mt5, 'TIMEFRAME_' + tf, None)
                    latest = self.mt5.copy_rates_from_pos(symbol, tf_const, 1, 1) if tf_const is not None else None
                if latest is not None and len(latest) == 1:
                    latest_time = int(latest[0]['time'])
                    if latest_time != cached['last_bar_time']:
                        need_full = True
                    else:
                        cached['checked_at'] = now
                else:
                    cached['checked_at'] = now

            if need_full:
                requested = spec['lookback'] + CONFIRMATION_CONTEXT
                with self.mt5_lock:
                    if not self.mt5 or not self.state.get('connected'):
                        return None
                    ai = self.mt5.account_info()
                    if ai is None or ('%s|%s' % (ai.server, ai.login)) != account_key:
                        return None
                    tf_const = getattr(self.mt5, 'TIMEFRAME_' + tf, None)
                    # Start from position 1 -> completed candles only (forming candle excluded)
                    raw_bars = self.mt5.copy_rates_from_pos(symbol, tf_const, 1, requested) if tf_const is not None else None
                bars = _extract_closed_bars(raw_bars)
                detected = detect_major_zones(bars, timeframe=tf, lookback=spec['lookback'])
                cached = {
                    'last_bar_time': detected['last_bar_time'],
                    'checked_at': now,
                    'zones': detected['zones'],
                    'atr': detected['atr'],
                    'scanned_bars': detected['scanned_bars'],
                }
                self._zone_cache[cache_key] = cached

            hit = evaluate_hover(
                cached['zones'],
                cached['atr'],
                bid,
                ask,
                timeframe=tf,
                point=sym_info['point'],
            )
            if hit is not None:
                spread_pts = round((ask - bid) / sym_info['point'], 1) if sym_info['point'] > 0.0 else 0.0
                hit.update({
                    'symbol': symbol,
                    'description': sym_info['description'],
                    'category': sym_info['category'],
                    'digits': sym_info['digits'],
                    'point': sym_info['point'],
                    'spread_points': spread_pts,
                    'scanned_bars': cached['scanned_bars'],
                })
                matches.append(hit)

        if len(matches) > 1:
            tfs = [m['timeframe'] for m in matches]
            for m in matches:
                m['confluence_timeframes'] = tfs
                m['confluence_count'] = len(tfs)
        else:
            for m in matches:
                m['confluence_timeframes'] = [m['timeframe']]
                m['confluence_count'] = 1

        return matches

    def scan_once(self, force_bars=False):
        started = time.perf_counter()
        account_key, visible = self._collect_visible_symbols()
        if account_key is None:
            self._zone_cache.clear()
            self._account_key = None
            with self._lock:
                self._snapshot.update({
                    'connected': False,
                    'scanning': False,
                    'account': None,
                    'symbols_scanned': 0,
                    'total_visible': 0,
                    'suggestions': [],
                    'error': 'Connect MT5 to scan Market Watch instruments for Major S/R levels.',
                })
            return self.snapshot()

        if account_key != self._account_key:
            self._zone_cache.clear()
            self._account_key = account_key
            force_bars = True

        with self._lock:
            self._snapshot['scanning'] = True
            self._snapshot['connected'] = True

        aborted = False
        try:
            total_visible = len(visible)
            targets = visible[:MAX_SCAN_SYMBOLS]
            all_suggestions = []
            scanned = 0

            for sym_info in targets:
                try:
                    hits = self._scan_symbol(account_key, sym_info, force_bars)
                except Exception:
                    logging.debug('SR scan skipped %s', sym_info['symbol'], exc_info=True)
                    continue
                if hits is None:
                    # Account changed or MT5 disconnected mid-scan; discard partial scan
                    aborted = True
                    break
                scanned += 1
                all_suggestions.extend(hits)

            if not aborted:
                # Rank: AT_LEVEL first -> multi-timeframe confluence -> higher TF -> strength -> tighter distance
                all_suggestions.sort(key=lambda x: (
                    0 if x['status'] == 'AT_LEVEL' else 1,
                    -x['confluence_count'],
                    -x['timeframe_priority'],
                    -x['strength'],
                    x['distance_atr'],
                    x['symbol'],
                ))

                elapsed_ms = int(round((time.perf_counter() - started) * 1000))
                with self._lock:
                    self._snapshot.update({
                        'connected': True,
                        'scanning': False,
                        'account': account_key,
                        'updated_at': time.time(),
                        'scan_ms': elapsed_ms,
                        'symbols_scanned': scanned,
                        'total_visible': total_visible,
                        'suggestions': all_suggestions,
                        'error': '' if scanned > 0 else 'Add instruments to Market Watch in MT5 to scan Major S/R levels.',
                    })
        finally:
            with self._lock:
                self._snapshot['scanning'] = False
        return self.snapshot()

    def loop(self):
        while True:
            try:
                with self._lock:
                    force = self._force_rescan
                    self._force_rescan = False
                if self.mt5 and self.state.get('connected'):
                    self.scan_once(force_bars=force)
                    wait = TICK_REFRESH_SECONDS
                else:
                    if self._account_key is not None or self._snapshot.get('connected'):
                        self.scan_once(force_bars=False)
                    wait = IDLE_SLEEP_SECONDS
            except Exception:
                logging.exception('Major S/R scanner loop failed')
                with self._lock:
                    self._snapshot['scanning'] = False
                wait = TICK_REFRESH_SECONDS
            self._wake.wait(wait)
            self._wake.clear()
