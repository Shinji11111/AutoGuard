"""Current broker identity scoped round-turn cost estimates. No network exports."""
import math
from collections import defaultdict
from datetime import datetime, timezone


def _broker_clock(mt5, symbol, now):
    for getter in ('symbol_info_tick', 'symbol_info'):
        fn = getattr(mt5, getter, None)
        if callable(fn):
            snap = fn(symbol)
            stamp = getattr(snap, 'time', None) if snap is not None else None
            if isinstance(stamp, (int, float)) and not isinstance(stamp, bool) and math.isfinite(stamp) and stamp > 0:
                return float(stamp)
    return now


def estimate(mt5, account, symbol, now, override=-1):
    identity = dict(login=str(account.login), server=getattr(account, 'server', ''),
                    symbol=symbol, currency=account.currency, observed_at=now)
    if not math.isfinite(override) or override < -1:
        raise ValueError('Invalid commission override')
    if override >= 0:
        return dict(identity, per_lot=override, quality='Explicit manual round-turn fees override')
    deals = mt5.history_deals_get(
        datetime(1970, 1, 1, tzinfo=timezone.utc),
        datetime.fromtimestamp(now + 3 * 86400, timezone.utc),
    )
    if deals is None:
        raise ValueError('Cost history unavailable; supply an explicit commission/fees override')
    clock = _broker_clock(mt5, symbol, now)
    lives = defaultdict(lambda: dict(opened=0., closed=0., costs=0., exit=0, reversed=False))
    adjustments = []
    for deal in deals:
        if deal.type not in (0, 1):
            adjustments.append(deal)
            continue
        if deal.symbol != symbol:
            continue
        if not all(math.isfinite(x) for x in (deal.volume, deal.commission, deal.fee, deal.time)) or deal.volume <= 0:
            raise ValueError('Invalid cost history')
        life = lives[deal.position_id]
        if deal.entry == 0:
            life['opened'] += deal.volume
        elif deal.entry == 2:
            life['reversed'] = True
        elif deal.entry in (1, 3):
            life['closed'] += deal.volume
            life['exit'] = max(life['exit'], deal.time)
        else:
            raise ValueError('Unknown cost lifecycle entry')
        life['costs'] += max(0, -deal.commission) + max(0, -deal.fee)
    for deal in adjustments:
        pid = getattr(deal, 'position_id', 0)
        if pid not in lives or pid <= 0:
            continue
        deal_symbol = getattr(deal, 'symbol', '')
        if deal_symbol not in ('', None, symbol):
            continue
        commission = getattr(deal, 'commission', 0.0)
        fee = getattr(deal, 'fee', 0.0)
        profit = getattr(deal, 'profit', 0.0)
        if not all(math.isfinite(x) for x in (commission, fee, profit)):
            raise ValueError('Invalid cost history')
        lives[pid]['costs'] += max(0, -commission) + max(0, -fee) + max(0, -profit)
    samples = [life['costs']/life['opened'] for life in lives.values()
               if not life['reversed'] and life['opened'] > 0 and abs(life['opened']-life['closed']) < 1e-7
               and 0 <= clock - life['exit'] <= 30*86400]
    current = mt5.account_info()
    if current is None or (str(current.login), getattr(current, 'server', '')) != (identity['login'], identity['server']):
        raise ValueError('Account changed during cost estimate; refresh')
    if not samples:
        raise ValueError('Cost data unavailable/stale: need completed symbol history within 30 days or an explicit fees override (zero allowed)')
    return dict(identity, per_lot=max(samples), quality='Recent completed symbol history (30 days), maximum round-turn fees')
