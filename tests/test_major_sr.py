import math
import os
import sys
import threading
import time
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'tracker'))

import major_sr
from sr_scanner import MajorSRScanner


def make_candle(ts, o, h, lo, c):
    return {'time': ts, 'open': o, 'high': h, 'low': lo, 'close': c}


def build_deep_support_series(total=2600, step_sec=3600, base_level=100.0):
    """Build a 2,600-bar series with a deep historical Major Support at base_level
    formed >2,200 bars ago, retested ~1,200 bars ago, and price returning near it at the end."""
    bars = []
    t0 = 1_700_000_000
    for i in range(total):
        ts = t0 + i * step_sec
        if 200 <= i <= 216:
            # First major V-bottom at bar 208 (more than 2,300 bars deep!)
            dist = abs(i - 208)
            mid = base_level + 0.5 + dist * 0.9
            lo = base_level if i == 208 else mid - 0.35
            hi = mid + 0.45
            o = mid + 0.1 if i < 208 else mid - 0.1
            c = mid - 0.1 if i < 208 else mid + 0.25
        elif 1300 <= i <= 1316:
            # Second major test of base_level ~1,300 bars deep
            dist = abs(i - 1308)
            mid = base_level + 0.55 + dist * 0.85
            lo = base_level + 0.05 if i == 1308 else mid - 0.35
            hi = mid + 0.45
            o = mid + 0.1 if i < 1308 else mid - 0.1
            c = mid - 0.1 if i < 1308 else mid + 0.25
        elif i >= total - 30:
            # Gentle approach back down toward base_level without breaking it
            prog = (i - (total - 30)) / 29.0
            mid = 112.0 - prog * 11.4  # ends near 100.6
            o = mid + 0.15
            c = mid - 0.15
            lo = min(o, c) - 0.15
            hi = max(o, c) + 0.25
        else:
            # Elevated price action well above support
            wave = 112.0 + 4.0 * math.sin(i * 0.07)
            o = wave - 0.2
            c = wave + 0.2
            lo = min(o, c) - 0.35
            hi = max(o, c) + 0.35
        bars.append(make_candle(ts, o, hi, lo, c))
    return bars


def build_role_reversal_series(total=600, step_sec=14400, level=200.0):
    """Support at `level` bounces twice, then breaks down decisively, then retests from underneath as Resistance."""
    bars = []
    t0 = 1_700_000_000
    for i in range(total):
        ts = t0 + i * step_sec
        if 80 <= i <= 94:
            dist = abs(i - 87)
            mid = level + 0.6 + dist * 1.1
            lo = level if i == 87 else mid - 0.4
            hi = mid + 0.5
            o, c = (mid + 0.15, mid - 0.15) if i < 87 else (mid - 0.1, mid + 0.3)
        elif 200 <= i <= 214:
            dist = abs(i - 207)
            mid = level + 0.65 + dist * 1.05
            lo = level + 0.05 if i == 207 else mid - 0.4
            hi = mid + 0.5
            o, c = (mid + 0.15, mid - 0.15) if i < 207 else (mid - 0.1, mid + 0.3)
        elif i < 320:
            wave = level + 10.0 + 3.0 * math.sin(i * 0.11)
            o, c = wave - 0.2, wave + 0.2
            lo, hi = min(o, c) - 0.4, max(o, c) + 0.4
        elif 320 <= i <= 335:
            # Decisive breakdown well below level
            mid = level + 6.0 - (i - 320) * 1.2
            o, c = mid + 0.3, mid - 0.4
            lo, hi = c - 0.3, o + 0.2
        elif 440 <= i <= 454:
            # Clean retest & bearish rejection from underneath `level`
            dist = abs(i - 447)
            mid = level - 0.7 - dist * 1.0
            hi = level + 0.05 if i == 447 else mid + 0.35
            lo = mid - 0.45
            o = mid - 0.1 if i < 447 else mid + 0.25
            c = mid + 0.1 if i < 447 else mid - 0.35
        elif i >= total - 20:
            # Price climbs back up to hover right below the flipped Major Resistance
            prog = (i - (total - 20)) / 19.0
            mid = (level - 9.0) + prog * 8.4  # ends near 199.4
            o, c = mid - 0.1, mid + 0.15
            lo, hi = o - 0.2, c + 0.2
        else:
            wave = level - 10.0 + 2.5 * math.sin(i * 0.1)
            o, c = wave - 0.2, wave + 0.2
            lo, hi = min(o, c) - 0.4, max(o, c) + 0.4
        bars.append(make_candle(ts, o, hi, lo, c))
    return bars


class MajorSRTests(unittest.TestCase):
    def test_detects_deep_historical_major_support_over_2000_bars_fast(self):
        bars = build_deep_support_series(total=2600, step_sec=3600, base_level=100.0)
        t0 = time.perf_counter()
        result = major_sr.detect_major_zones(bars, timeframe='H1')
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertLess(elapsed_ms, 250.0, 'Scanning 2,600 candles must be fast')
        self.assertGreaterEqual(result['scanned_bars'], 2500)
        deep_supports = [z for z in result['zones'] if z['kind'] == 'support' and z['low'] <= 100.3 <= z['high'] + 0.5]
        self.assertTrue(deep_supports, 'Must detect Major Support buried >2,300 candles deep')
        best = deep_supports[0]
        self.assertGreaterEqual(best['bars_ago'], 2200)
        self.assertGreaterEqual(best['touches'], 2)
        self.assertGreaterEqual(best['strength'], 65)

        # Hover check right inside / above the deep Major Support
        hit_at = major_sr.evaluate_hover(result['zones'], result['atr'], bid=100.15, ask=100.18, timeframe='H1', point=0.01)
        self.assertIsNotNone(hit_at)
        self.assertEqual(hit_at['kind'], 'support')
        self.assertEqual(hit_at['status'], 'AT_LEVEL')
        self.assertEqual(hit_at['timeframe'], 'H1')

        # Far away from level should NOT trigger hovering
        hit_far = major_sr.evaluate_hover(result['zones'], result['atr'], bid=105.0, ask=105.03, timeframe='H1', point=0.01)
        self.assertIsNone(hit_far)

        # Price blown far below support should NOT suggest hovering at support
        hit_broken = major_sr.evaluate_hover(result['zones'], result['atr'], bid=96.0, ask=96.03, timeframe='H1', point=0.01)
        self.assertIsNone(hit_broken)

    def test_retires_broken_support_without_retest(self):
        bars = build_deep_support_series(total=800, step_sec=14400, base_level=100.0)
        # Append decisive closes way below 100.0
        last_t = bars[-1]['time']
        for k in range(1, 6):
            bars.append(make_candle(last_t + k * 14400, 95.0, 95.5, 93.5, 94.0))
        result = major_sr.detect_major_zones(bars, timeframe='H4')
        surviving_support = [z for z in result['zones'] if z['kind'] == 'support' and 99.5 <= z['low'] <= 100.5]
        self.assertEqual(surviving_support, [], 'Broken support without confirmed flip must be retired')

    def test_role_reversal_support_turned_major_resistance(self):
        bars = build_role_reversal_series(total=600, step_sec=14400, level=200.0)
        result = major_sr.detect_major_zones(bars, timeframe='H4')
        flipped_res = [z for z in result['zones'] if z['kind'] == 'resistance' and z['flipped'] and 199.0 <= z['high'] <= 201.0]
        self.assertTrue(flipped_res, 'Broken Major Support that retested/rejected must flip to Major Resistance')

        hit = major_sr.evaluate_hover(result['zones'], result['atr'], bid=199.85, ask=199.88, timeframe='H4', point=0.01)
        self.assertIsNotNone(hit)
        self.assertEqual(hit['kind'], 'resistance')
        self.assertTrue(hit['flipped'])
        self.assertEqual(hit['timeframe'], 'H4')

    def test_scanner_incremental_cache_and_mtf_confluence(self):
        h1_bars = build_deep_support_series(total=1200, step_sec=3600, base_level=100.0)
        h4_bars = build_deep_support_series(total=900, step_sec=14400, base_level=100.0)
        d1_bars = build_deep_support_series(total=600, step_sec=86400, base_level=100.0)

        copy_calls = {'count': 0}

        class FakeMT5:
            TIMEFRAME_H1 = 16385
            TIMEFRAME_H4 = 16388
            TIMEFRAME_D1 = 16408

            def account_info(self):
                return SimpleNamespace(login=12345, server='Demo-Server')

            def symbols_get(self):
                return [
                    SimpleNamespace(name='XAUUSD', visible=True, trade_mode=4, description='Gold vs USD', path='Metals\\XAUUSD', digits=2, point=0.01),
                    SimpleNamespace(name='AGLAB_SIM', visible=True, trade_mode=4, description='Lab', path='Custom', digits=2, point=0.01),
                ]

            def symbol_info_tick(self, sym):
                return SimpleNamespace(bid=100.18, ask=100.22)

            def copy_rates_from_pos(self, sym, tf, start, count):
                copy_calls['count'] += 1
                src = h1_bars if tf == self.TIMEFRAME_H1 else h4_bars if tf == self.TIMEFRAME_H4 else d1_bars
                return src[-count:]

        state = {'connected': True}
        scanner = MajorSRScanner(FakeMT5(), state, threading.RLock())
        snap1 = scanner.scan_once()
        self.assertTrue(snap1['connected'])
        self.assertEqual(snap1['symbols_scanned'], 1)  # AGLAB_SIM excluded
        self.assertGreaterEqual(len(snap1['suggestions']), 2)
        tfs_found = {s['timeframe'] for s in snap1['suggestions']}
        self.assertIn('D1', tfs_found)
        self.assertIn('H4', tfs_found)
        # Multi-timeframe confluence tagged on every aligned suggestion
        for s in snap1['suggestions']:
            self.assertGreaterEqual(s['confluence_count'], 2)

        calls_after_first = copy_calls['count']
        # Second scan within BAR_RECHECK_SECONDS should reuse cached zones without re-fetching 3,000 bars
        snap2 = scanner.scan_once()
        self.assertEqual(copy_calls['count'], calls_after_first, 'Cached bar zones must not refetch candles on tick refresh')
        self.assertEqual(len(snap2['suggestions']), len(snap1['suggestions']))

        # Disconnect clears suggestions cleanly
        state['connected'] = False
        snap3 = scanner.scan_once()
        self.assertFalse(snap3['connected'])
        self.assertEqual(snap3['suggestions'], [])

    def test_http_endpoints_serve_snapshot_and_enforce_header_guard(self):
        import json
        import urllib.error
        import urllib.request
        from http.server import ThreadingHTTPServer
        import tracker

        srv = ThreadingHTTPServer(('127.0.0.1', 0), tracker.H)
        port = srv.server_address[1]
        old_port = tracker.CFG['port']
        tracker.CFG['port'] = port
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/sr-suggestions', timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode('utf-8'))
            self.assertIn('suggestions', body)
            self.assertEqual(body['timeframes'], ['D1', 'H4', 'H1'])

            req = urllib.request.Request(
                f'http://127.0.0.1:{port}/api/sr-suggestions/refresh',
                data=b'{"force":true}',
                headers={'Content-Type': 'application/json', 'X-AutoGuard': '1'},
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body2 = json.loads(resp.read().decode('utf-8'))
            self.assertIn('scanning', body2)

            bad = urllib.request.Request(
                f'http://127.0.0.1:{port}/api/sr-suggestions/refresh',
                data=b'{}',
                headers={'Content-Type': 'application/json'},
                method='POST',
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(bad, timeout=5)
            self.assertEqual(ctx.exception.code, 403)
        finally:
            srv.shutdown()
            srv.server_close()
            tracker.CFG['port'] = old_port


if __name__ == '__main__':
    unittest.main()
