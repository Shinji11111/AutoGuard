"""Dedicated Major Support & Resistance detector across deep completed history.

Scans thousands of completed H1/H4/D1 candles (excluding the forming bar),
anchors zones tightly to candlestick wick-to-body turning points, tracks
historical intactness and role reversals, and flags instruments whose live
broker Bid is currently hovering at or inside a verified Major level.

Informational research/scanning only — never authorizes, vetoes, delays, or
submits any trade.
"""
import math

TIMEFRAMES = ('D1', 'H4', 'H1')

TIMEFRAME_SPECS = {
    'D1': {
        'label': 'Daily',
        'lookback': 2500,
        'major_pivot': 5,
        'minor_pivot': 3,
        'impulse_window': 10,
        'min_impulse': 1.35,
        'solo_impulse': 2.35,
        'solo_min_age': 25,
        'cluster_atr': 0.35,
        'max_zone_atr': 0.65,
        'hover_atr': 0.35,
        'tf_weight': 10,
        'priority': 3,
    },
    'H4': {
        'label': '4 Hour',
        'lookback': 3000,
        'major_pivot': 6,
        'minor_pivot': 4,
        'impulse_window': 12,
        'min_impulse': 1.35,
        'solo_impulse': 2.45,
        'solo_min_age': 35,
        'cluster_atr': 0.35,
        'max_zone_atr': 0.65,
        'hover_atr': 0.35,
        'tf_weight': 6,
        'priority': 2,
    },
    'H1': {
        'label': '1 Hour',
        'lookback': 3000,
        'major_pivot': 8,
        'minor_pivot': 5,
        'impulse_window': 14,
        'min_impulse': 1.40,
        'solo_impulse': 2.55,
        'solo_min_age': 45,
        'cluster_atr': 0.35,
        'max_zone_atr': 0.65,
        'hover_atr': 0.35,
        'tf_weight': 2,
        'priority': 1,
    },
}

DEFAULT_ATR_PERIOD = 14
CONFIRMATION_CONTEXT = 60


def spec_for(timeframe):
    if timeframe not in TIMEFRAME_SPECS:
        raise ValueError('Unsupported Major S/R timeframe: %s' % (timeframe,))
    return TIMEFRAME_SPECS[timeframe]


def _wilder_atr(highs, lows, closes, period=DEFAULT_ATR_PERIOD):
    n = len(closes)
    atr = [0.0] * n
    total = 0.0
    prev = 0.0
    for i in range(n):
        tr = highs[i] - lows[i]
        if i:
            pc = closes[i - 1]
            tr = max(tr, abs(highs[i] - pc), abs(lows[i] - pc))
        if i < period:
            total += tr
            prev = total / (i + 1)
        else:
            prev = ((period - 1) * prev + tr) / period
        atr[i] = prev
    return atr


def _extract_arrays(bars):
    opens, highs, lows, closes, times = [], [], [], [], []
    last_t = None
    for b in bars:
        o = float(b['open'])
        h = float(b['high'])
        lo = float(b['low'])
        c = float(b['close'])
        t = int(b.get('time', 0))
        if (not all(math.isfinite(x) for x in (o, h, lo, c))
                or lo <= 0.0 or lo > min(o, c) or h < max(o, c)):
            continue
        if last_t is not None and t and t <= last_t:
            continue
        opens.append(o)
        highs.append(h)
        lows.append(lo)
        closes.append(c)
        times.append(t)
        if t:
            last_t = t
    return opens, highs, lows, closes, times


def _find_pivots(opens, highs, lows, closes, atr, spec):
    n = len(closes)
    minor = spec['minor_pivot']
    major = spec['major_pivot']
    imp_win = spec['impulse_window']
    min_imp = spec['min_impulse']
    start = max(DEFAULT_ATR_PERIOD, minor)
    end = n - minor
    if end <= start:
        return []

    pivots = []
    for i in range(start, end):
        a = atr[i]
        if a <= 0.0:
            continue

        # Swing low candidate
        lo_i = lows[i]
        is_low = True
        for k in range(i - minor, i):
            if lows[k] <= lo_i:
                is_low = False
                break
        if is_low:
            for k in range(i + 1, i + minor + 1):
                if lows[k] < lo_i:
                    is_low = False
                    break
        if is_low:
            is_major_low = False
            if i >= major and i + major < n:
                is_major_low = True
                for k in range(i - major, i):
                    if lows[k] <= lo_i:
                        is_major_low = False
                        break
                if is_major_low:
                    for k in range(i + 1, i + major + 1):
                        if lows[k] < lo_i:
                            is_major_low = False
                            break
            # Measure clean departure impulse away from the low
            max_move = 0.0
            limit = min(n, i + imp_win + 1)
            for k in range(i + 1, limit):
                if lows[k] < lo_i:
                    break
                move = highs[k] - lo_i
                if move > max_move:
                    max_move = move
            imp = max_move / a
            if imp >= min_imp:
                body = min(opens[i], closes[i])
                for nb in (i - 1, i + 1):
                    if abs(lows[nb] - lo_i) <= 0.15 * a:
                        body = max(body, min(opens[nb], closes[nb]))
                z_lo = lo_i
                z_hi = min(max(body, lo_i + 0.12 * a), lo_i + 0.42 * a)
                pivots.append({
                    'index': i,
                    'kind': 'support',
                    'anchor': lo_i,
                    'low': z_lo,
                    'high': z_hi,
                    'major': is_major_low,
                    'impulse': imp,
                })

        # Swing high candidate
        hi_i = highs[i]
        is_high = True
        for k in range(i - minor, i):
            if highs[k] >= hi_i:
                is_high = False
                break
        if is_high:
            for k in range(i + 1, i + minor + 1):
                if highs[k] > hi_i:
                    is_high = False
                    break
        if is_high:
            is_major_high = False
            if i >= major and i + major < n:
                is_major_high = True
                for k in range(i - major, i):
                    if highs[k] >= hi_i:
                        is_major_high = False
                        break
                if is_major_high:
                    for k in range(i + 1, i + major + 1):
                        if highs[k] > hi_i:
                            is_major_high = False
                            break
            max_move = 0.0
            limit = min(n, i + imp_win + 1)
            for k in range(i + 1, limit):
                if highs[k] > hi_i:
                    break
                move = hi_i - lows[k]
                if move > max_move:
                    max_move = move
            imp = max_move / a
            if imp >= min_imp:
                body = max(opens[i], closes[i])
                for nb in (i - 1, i + 1):
                    if abs(highs[nb] - hi_i) <= 0.15 * a:
                        body = min(body, max(opens[nb], closes[nb]))
                z_hi = hi_i
                z_lo = max(min(body, hi_i - 0.12 * a), hi_i - 0.42 * a)
                pivots.append({
                    'index': i,
                    'kind': 'resistance',
                    'anchor': hi_i,
                    'low': z_lo,
                    'high': z_hi,
                    'major': is_major_high,
                    'impulse': imp,
                })

    return pivots


def _cluster_pivots(pivots, current_atr, spec):
    if not pivots:
        return []
    merge_dist = spec['cluster_atr'] * current_atr
    max_width = spec['max_zone_atr'] * current_atr
    ordered = sorted(pivots, key=lambda p: p['anchor'])
    clusters = []
    for p in ordered:
        best = None
        best_dist = merge_dist
        for c in clusters:
            dist = abs(p['anchor'] - c['center'])
            if dist <= best_dist:
                # Ensure adding this pivot doesn't bloat cluster beyond max_width
                cand_lo = min(c['low'], p['low'])
                cand_hi = max(c['high'], p['high'])
                if cand_hi - cand_lo <= max_width * 1.15:
                    best = c
                    best_dist = dist
        if best is None:
            clusters.append({
                'center': p['anchor'],
                'weight': (2.0 if p['major'] else 1.0) * p['impulse'],
                'low': p['low'],
                'high': p['high'],
                'pivots': [p],
            })
        else:
            w = (2.0 if p['major'] else 1.0) * p['impulse']
            total_w = best['weight'] + w
            best['center'] = (best['center'] * best['weight'] + p['anchor'] * w) / total_w
            best['weight'] = total_w
            best['low'] = min(best['low'], p['low'])
            best['high'] = max(best['high'], p['high'])
            best['pivots'].append(p)

    # Tighten any slightly oversized cluster evenly around its weighted center
    for c in clusters:
        span = c['high'] - c['low']
        if span > max_width:
            half = max_width * 0.5
            lo = max(c['low'], c['center'] - half)
            hi = min(c['high'], c['center'] + half)
            if hi - lo < max_width * 0.4:
                lo, hi = c['center'] - half, c['center'] + half
            c['low'], c['high'] = lo, hi
        c['pivots'].sort(key=lambda x: x['index'])
    return clusters


def _evaluate_cluster(cluster, opens, highs, lows, closes, times, atr, spec, current_atr, n):
    pivots = cluster['pivots']
    first = pivots[0]
    origin_idx = first['index']
    z_lo = cluster['low']
    z_hi = cluster['high']
    role = first['kind']

    # Chronological replay from origin_idx + 1 through latest closed bar
    touches = 1
    last_touch_idx = origin_idx
    pending_flip = None
    flip_count = 0
    chop_breaks = 0
    consec_break = 0
    last_role_change_idx = origin_idx
    flipped = False

    for j in range(origin_idx + 1, n):
        a = atr[j] if atr[j] > 0.0 else current_atr
        tol = 0.15 * a
        pad = 0.08 * a
        c_j = closes[j]
        h_j = highs[j]
        l_j = lows[j]

        if pending_flip is not None:
            # Waiting for a completed retest/rejection on the flipped side
            if pending_flip == 'resistance':
                if c_j > z_hi + tol:
                    # Broke right back up before confirming flip -> chopped
                    chop_breaks += 1
                    pending_flip = None
                    role = 'support'
                    consec_break = 0
                    if chop_breaks >= 2:
                        return None
                    continue
                if h_j >= z_lo - pad and c_j <= z_hi and (c_j < opens[j] or c_j <= z_lo):
                    role = 'resistance'
                    pending_flip = None
                    flipped = True
                    flip_count += 1
                    touches += 1
                    last_touch_idx = j
                    last_role_change_idx = j
                    consec_break = 0
            else:
                if c_j < z_lo - tol:
                    chop_breaks += 1
                    pending_flip = None
                    role = 'resistance'
                    consec_break = 0
                    if chop_breaks >= 2:
                        return None
                    continue
                if l_j <= z_hi + pad and c_j >= z_lo and (c_j > opens[j] or c_j >= z_hi):
                    role = 'support'
                    pending_flip = None
                    flipped = True
                    flip_count += 1
                    touches += 1
                    last_touch_idx = j
                    last_role_change_idx = j
                    consec_break = 0
            continue

        # Active role check
        if role == 'support':
            hard_break = c_j < z_lo - tol
            soft_break = c_j < z_lo
            if soft_break:
                consec_break += 1
            else:
                consec_break = 0
            if hard_break or consec_break >= 2:
                if j - last_role_change_idx < 8:
                    chop_breaks += 1
                if flip_count >= 2 or chop_breaks >= 2:
                    return None
                pending_flip = 'resistance'
                consec_break = 0
                continue
            if j - last_touch_idx >= 4 and l_j <= z_hi + pad and c_j >= z_lo:
                # Independent respected reaction at support
                touches += 1
                last_touch_idx = j
        else:
            hard_break = c_j > z_hi + tol
            soft_break = c_j > z_hi
            if soft_break:
                consec_break += 1
            else:
                consec_break = 0
            if hard_break or consec_break >= 2:
                if j - last_role_change_idx < 8:
                    chop_breaks += 1
                if flip_count >= 2 or chop_breaks >= 2:
                    return None
                pending_flip = 'support'
                consec_break = 0
                continue
            if j - last_touch_idx >= 4 and h_j >= z_lo - pad and c_j <= z_hi:
                touches += 1
                last_touch_idx = j

    # An unconfirmed broken level is retired (not active S/R)
    if pending_flip is not None:
        return None

    # Latest closed bar must still respect the active side
    last_close = closes[-1]
    if role == 'support' and last_close < z_lo - 0.15 * current_atr:
        return None
    if role == 'resistance' and last_close > z_hi + 0.15 * current_atr:
        return None

    has_major = any(p['major'] for p in pivots)
    max_impulse = max(p['impulse'] for p in pivots)
    bars_ago = (n - 1) - origin_idx
    last_touch_ago = (n - 1) - last_touch_idx

    # Strict Major Qualification Gate
    multi_touch_ok = touches >= 2 and max_impulse >= 1.50
    solo_macro_ok = (
        has_major
        and not flipped
        and flip_count == 0
        and max_impulse >= spec['solo_impulse']
        and bars_ago >= spec['solo_min_age']
    )
    if not (multi_touch_ok or solo_macro_ok):
        return None

    # Transparent Major strength score (0-100)
    score = min(42, touches * 14)
    if has_major:
        score += 14
    score += min(20, int(round(max_impulse * 6.0)))
    if flipped:
        score += 12
    score += min(12, int(round(math.log10(max(10, bars_ago)) * 4.0)))
    score += spec['tf_weight']
    strength = min(100, score)

    if strength < 55:
        return None

    tier = 'Key Historical' if strength >= 85 else 'Strong Major' if strength >= 72 else 'Major'
    parts = ['%d touch%s' % (touches, '' if touches == 1 else 'es')]
    if flipped:
        parts.append('Role reversal')
    if has_major:
        parts.append('Major swing')
    parts.append('%s bars deep' % ('{:,}'.format(bars_ago)))
    parts.append('%.1fx ATR reaction' % max_impulse)

    return {
        'kind': role,
        'low': z_lo,
        'high': z_hi,
        'mid': (z_lo + z_hi) * 0.5,
        'touches': touches,
        'pivot_count': len(pivots),
        'flipped': flipped,
        'has_major_swing': has_major,
        'impulse_atr': round(max_impulse, 2),
        'bars_ago': bars_ago,
        'last_touch_ago': last_touch_ago,
        'origin_time': times[origin_idx],
        'last_touch_time': times[last_touch_idx],
        'strength': strength,
        'tier': tier,
        'reason': ' · '.join(parts),
    }


def detect_major_zones(bars, timeframe='H1', lookback=None, near_price=None, near_atr_limit=None):
    """Detect active Major Support & Resistance zones from completed candles.

    Parameters:
        bars: chronological list/iterable of completed OHLC dicts (forming bar excluded).
        timeframe: 'D1', 'H4', or 'H1'.
        lookback: optional override for number of completed candles to scan.
        near_price: optional live Bid price for fast prefiltering in scanner mode.
        near_atr_limit: if set with near_price, only replay clusters within this ATR radius.

    Returns:
        dict with 'zones', 'atr', 'scanned_bars', 'timeframe', 'last_bar_time'.
    """
    spec = spec_for(timeframe)
    depth = (lookback or spec['lookback']) + CONFIRMATION_CONTEXT
    sliced = list(bars)[-depth:] if len(bars) > depth else list(bars)
    opens, highs, lows, closes, times = _extract_arrays(sliced)
    n = len(closes)
    min_required = DEFAULT_ATR_PERIOD + 2 * spec['minor_pivot'] + 4
    if n < min_required:
        return {
            'zones': [],
            'atr': 0.0,
            'scanned_bars': n,
            'timeframe': timeframe,
            'last_bar_time': times[-1] if times else 0,
        }

    atr = _wilder_atr(highs, lows, closes, DEFAULT_ATR_PERIOD)
    current_atr = atr[-1]
    if not math.isfinite(current_atr) or current_atr <= 0.0:
        return {
            'zones': [],
            'atr': 0.0,
            'scanned_bars': n,
            'timeframe': timeframe,
            'last_bar_time': times[-1],
        }

    pivots = _find_pivots(opens, highs, lows, closes, atr, spec)
    clusters = _cluster_pivots(pivots, current_atr, spec)

    zones = []
    radius = (near_atr_limit * current_atr) if (near_price is not None and near_atr_limit is not None) else None
    for c in clusters:
        if radius is not None:
            if near_price < c['low'] - radius or near_price > c['high'] + radius:
                continue
        evaluated = _evaluate_cluster(c, opens, highs, lows, closes, times, atr, spec, current_atr, n)
        if evaluated is not None:
            zones.append(evaluated)

    # Deduplicate overlapping surviving zones of the same role (preferring strongest/flipped history)
    zones.sort(key=lambda z: (-z['strength'], -int(z['flipped']), -z['touches'], z['low']))
    deduped = []
    pad_merge = 0.25 * current_atr
    for z in zones:
        merged_into = None
        for existing in deduped:
            if existing['kind'] == z['kind'] and z['low'] <= existing['high'] + pad_merge and z['high'] >= existing['low'] - pad_merge:
                merged_into = existing
                break
        if merged_into is None:
            deduped.append(z)
        else:
            if z['flipped'] and not merged_into['flipped']:
                merged_into['flipped'] = True
                if 'Role reversal' not in merged_into['reason']:
                    merged_into['reason'] = merged_into['reason'].replace(' · ', ' · Role reversal · ', 1)
            merged_into['touches'] = max(merged_into['touches'], z['touches'])
            merged_into['bars_ago'] = max(merged_into['bars_ago'], z['bars_ago'])
            merged_into['origin_time'] = min(merged_into['origin_time'], z['origin_time'])
            merged_into['impulse_atr'] = max(merged_into['impulse_atr'], z['impulse_atr'])
            merged_into['strength'] = max(merged_into['strength'], z['strength'])
            cand_lo = min(merged_into['low'], z['low'])
            cand_hi = max(merged_into['high'], z['high'])
            if cand_hi - cand_lo <= spec['max_zone_atr'] * current_atr:
                merged_into['low'], merged_into['high'] = cand_lo, cand_hi
                merged_into['mid'] = (cand_lo + cand_hi) * 0.5

    deduped.sort(key=lambda z: (-z['strength'], z['low']))
    return {
        'zones': deduped,
        'atr': current_atr,
        'scanned_bars': min(n, lookback or spec['lookback']),
        'timeframe': timeframe,
        'last_bar_time': times[-1],
    }


def evaluate_hover(zones, current_atr, bid, ask, timeframe='H1', point=0.0, hover_atr=None):
    """Return the best Major S/R zone that live Bid is currently hovering at, or None."""
    if not zones or not math.isfinite(current_atr) or current_atr <= 0.0:
        return None
    if not (math.isfinite(bid) and math.isfinite(ask) and bid > 0.0 and ask >= bid):
        return None

    spec = spec_for(timeframe)
    max_hover = spec['hover_atr'] if hover_atr is None else hover_atr
    candidates = []

    for z in zones:
        lo, hi = z['low'], z['high']
        kind = z['kind']
        if kind == 'support':
            if bid < lo - 0.25 * current_atr:
                continue  # Live candle already broke well below support
            if bid <= hi + 0.05 * current_atr:
                status = 'AT_LEVEL'
                dist_price = 0.0
            else:
                dist_price = bid - hi
                if dist_price > max_hover * current_atr:
                    continue
                status = 'HOVERING'
        else:
            if bid > hi + 0.25 * current_atr:
                continue  # Live candle already broke well above resistance
            if bid >= lo - 0.05 * current_atr:
                status = 'AT_LEVEL'
                dist_price = 0.0
            else:
                dist_price = lo - bid
                if dist_price > max_hover * current_atr:
                    continue
                status = 'HOVERING'

        dist_atr = dist_price / current_atr
        dist_pts = (dist_price / point) if point > 0.0 else 0.0
        dist_pct = (dist_price / bid) * 100.0 if bid > 0.0 else 0.0
        candidates.append(dict(
            z,
            timeframe=timeframe,
            timeframe_label=spec['label'],
            timeframe_priority=spec['priority'],
            status=status,
            distance_price=dist_price,
            distance_atr=round(dist_atr, 3),
            distance_points=round(dist_pts, 1),
            distance_pct=round(dist_pct, 4),
            atr=current_atr,
            bid=bid,
            ask=ask,
            mid=(bid + ask) * 0.5,
        ))

    if not candidates:
        return None

    # Prefer AT_LEVEL first, then strongest & closest zone
    candidates.sort(key=lambda c: (0 if c['status'] == 'AT_LEVEL' else 1, c['distance_atr'], -c['strength']))
    return candidates[0]
