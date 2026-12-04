"""Causal OHLC research simulation, isolated from all broker execution paths."""
import bisect
import operator
from statistics import fmean
from research import FRAME_SECONDS
from .rules import validate

COMPARE = {'>': operator.gt, '>=': operator.ge, '<': operator.lt,
           '<=': operator.le, '==': operator.eq}


def number(value, name, low, high):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f'{name} must be between {low} and {high}.')
    return float(value)


def closed(bars, frame, as_of):
    result = []
    for row in bars:
        t = row['time']
        if type(t) not in (int, float) or not 0 <= t <= 1e12:
            raise ValueError('Invalid candle timestamp.')
        if t+FRAME_SECONDS[frame] > as_of:
            continue
        prices = [row[k] for k in ('open', 'high', 'low', 'close')]
        if (any(type(v) not in (int, float) or not 0 < v <= 1e12 for v in prices)
                or row['low'] > min(row['open'], row['close'])
                or row['high'] < max(row['open'], row['close'])
                or (result and t <= result[-1]['time'])):
            raise ValueError('Invalid or unordered historical candles.')
        number(row.get('tick_volume', 0), 'Tick volume', 0, 1e18)
        result.append(row)
    return result


def readings(bars):
    """Each element depends only on its own prefix, including indicator seeding."""
    output = []
    closes, ranges, gains, losses = [], [], [], []
    ema20 = ema50 = atr = avg_gain = avg_loss = None
    for i, bar in enumerate(bars):
        price = bar['close']
        previous = closes[-1] if closes else price
        closes.append(price)
        ranges.append(max(bar['high']-bar['low'], abs(bar['high']-previous), abs(bar['low']-previous)))
        if i:
            gains.append(max(0, price-previous))
            losses.append(max(0, previous-price))
        if i == 13: atr = fmean(ranges)
        elif i > 13: atr += (ranges[-1]-atr)/14
        if i == 19: ema20 = fmean(closes)
        elif i > 19: ema20 += (price-ema20)*2/21
        if i == 49: ema50 = fmean(closes)
        elif i > 49: ema50 += (price-ema50)*2/51
        if i == 14:
            avg_gain, avg_loss = fmean(gains), fmean(losses)
        elif i > 14:
            avg_gain += (gains[-1]-avg_gain)/14
            avg_loss += (losses[-1]-avg_loss)/14
        rsi = None
        if avg_gain is not None:
            rsi = 100-100/(1+avg_gain/avg_loss) if avg_loss else (100 if avg_gain else 50)
        sma = fmean(closes[-20:]) if i >= 19 else None
        output.append(dict(open=bar['open'], high=bar['high'], low=bar['low'], close=price,
                           volume=bar.get('tick_volume', 0), sma_20=sma, ema_20=ema20,
                           ema_50=ema50, atr_14=atr, rsi_14=rsi,
                           close_sma_20_pct=100*(price/sma-1) if sma else None,
                           close_ema_50_pct=100*(price/ema50-1) if ema50 else None))
    return output


class Evidence:
    def __init__(self, series):
        self.values = {frame: readings(bars) for frame, bars in series.items()}
        self.closes = {frame: [b['time']+FRAME_SECONDS[frame] for b in bars]
                       for frame, bars in series.items()}

    def value(self, indicator, frame, at, offset=0):
        index = bisect.bisect_right(self.closes[frame], at)-1-offset
        return self.values[frame][index][indicator] if index >= 0 else None

    def condition(self, condition, at, prev_at=None):
        name, frame = condition['indicator'], condition['timeframe']
        closes = self.closes[frame]
        index = bisect.bisect_right(closes, at)-1
        values = self.values[frame]
        current = values[index][name] if index >= 0 else None
        if current is None: return None
        op, threshold = condition['operator'], condition['value']
        if op in COMPARE: return COMPARE[op](current, threshold)
        previous = values[index-1][name] if index > 0 else None
        if previous is None: return None
        if prev_at is not None and closes[index] <= prev_at: return False
        if op == 'crosses_above': return previous <= threshold < current
        return previous >= threshold > current

    def matches(self, group, at, prev_at=None):
        values = [self.condition(c, at, prev_at) for c in group['conditions']]
        # Unknown evidence cannot pass OR either: wait for every required frame.
        if not values or any(v is None for v in values): return False
        return all(values) if group['combine'] == 'AND' else any(values)


def levels(rules, evidence, entry, open_price, side, at):
    prices = []
    for name, sign in (('stop_loss', -side), ('take_profit', side)):
        level = rules['exit'][name]
        if level['type'] == 'price': price = level['value']
        else:
            atr = evidence.value('atr_14', level['timeframe'], at)
            if atr is None or atr <= 0: return None
            price = entry+sign*atr*level['value']
        prices.append(price)
    sl, tp = prices
    if min(prices) <= 0 or side*(entry-sl) <= 0 or side*(tp-entry) <= 0:
        return None
    if side*(open_price-sl) <= 0 or side*(tp-open_price) <= 0:
        return None
    return sl, tp


def exit_price(position, bar, invalidated, *, entered_this_bar=False):
    side, sl, tp = position['side'], position['sl'], position['tp']
    if not entered_this_bar:
        if side*(bar['open']-sl) <= 0: return bar['open'], 'stop_gap'
        if side*(bar['open']-tp) >= 0: return tp, 'target_gap'
        if invalidated: return bar['open'], 'invalidation'
    if (bar['low'] <= sl if side == 1 else bar['high'] >= sl): return sl, 'stop_loss'
    if (bar['high'] >= tp if side == 1 else bar['low'] <= tp): return tp, 'take_profit'
    return None


def summarize(trades, curve, initial):
    wins = sum(t['net_pnl'] > 0 for t in trades)
    profit = sum(max(0, t['net_pnl']) for t in trades)
    loss = -sum(min(0, t['net_pnl']) for t in trades)
    peak, drawdown = initial, 0.
    for point in curve:
        peak = max(peak, point['equity'])
        drawdown = max(drawdown, (peak-max(0, point['equity']))/peak)
    return dict(trade_count=len(trades), win_rate=100*wins/len(trades) if trades else None,
                profit_factor=profit/loss if loss else None,
                profit_factor_status='finite' if loss else ('no_losses' if profit else 'no_trades_or_gains'),
                max_drawdown=100*drawdown, net_profit=sum(t['net_pnl'] for t in trades),
                final_equity=curve[-1]['equity'] if curve else initial)


def simulate(bars, primary, evidence, rules, start, end, fee, slip, initial):
    trades, curve = [], []
    equity, position, skipped = initial, None, 0
    for i in range(start, end):
        bar = bars[i]
        at = bar['time']
        prev_at = bars[i-1]['time'] if i > start else at
        # Only a signal from a candle in this window can create a new entry.
        if (position is None and i > start and equity > 0 and evidence.matches(rules['entry'], at, prev_at)
                and not evidence.matches(rules['exit']['invalidation'], at, prev_at)):
            direction = rules['direction']
            side = 1 if direction == 'long' else -1
            if direction == 'both':
                move = bars[i-1]['close']-bars[i-1]['open']
                side = (move > 0)-(move < 0)
            entry = bar['open']*(1+side*slip)
            bracket = levels(rules, evidence, entry, bar['open'], side, at) if side else None
            if bracket:
                position = dict(side=side, entry=entry, quantity=equity/entry, entry_time=at,
                                signal_time=prev_at+FRAME_SECONDS[primary],
                                sl=bracket[0], tp=bracket[1])
            else: skipped += 1
        mark = equity
        if position:
            entered_this_bar = position['entry_time'] == at
            invalidated = not entered_this_bar and evidence.matches(rules['exit']['invalidation'], at, prev_at)
            fill = exit_price(position, bar, invalidated, entered_this_bar=entered_this_bar)
            if not fill and i == end-1: fill = bar['close'], 'window_end'
            price = (fill[0] if fill else bar['close'])*(1-position['side']*slip)
            cost = fee*(position['entry']+price)*position['quantity']
            pnl = position['side']*(price-position['entry'])*position['quantity']-cost
            mark = max(0, equity+pnl)
            if fill or mark == 0:
                exit_at = at+FRAME_SECONDS[primary]
                if fill and fill[1] in ('stop_gap', 'target_gap', 'invalidation'):
                    exit_at = at
                reason = 'capital_depleted' if mark == 0 else fill[1]
                trades.append(dict(position, exit=price, exit_time=exit_at, reason=reason,
                                   fees=cost, net_pnl=max(-equity, pnl)))
                equity, position = mark, None
        curve.append(dict(time=at+FRAME_SECONDS[primary], equity=mark))
    return dict(metrics=summarize(trades, curve, initial), trades=trades, equity_curve=curve,
                skipped_entries=skipped)


def run(rules, series, primary, as_of, *, fee_bps=2, slippage_bps=1, train_fraction=.7):
    validate(rules)
    fee = number(fee_bps, 'Fee per side (bps)', 0, 100)/10000
    slip = number(slippage_bps, 'Slippage per side (bps)', 0, 100)/10000
    fraction = number(train_fraction, 'Training fraction', .5, .9)
    number(as_of, 'Snapshot time', 0, 1e12)
    if primary not in FRAME_SECONDS: raise ValueError('Unsupported execution timeframe.')
    frames = {primary}
    for group in (rules['entry'], rules['exit']['invalidation']):
        frames.update(c['timeframe'] for c in group['conditions'])
    frames.update(level['timeframe'] for name, level in rules['exit'].items()
                  if name != 'invalidation' and level['type'] == 'atr')
    if frames-set(series): raise ValueError('Rules require unavailable timeframes: '+', '.join(sorted(frames-set(series))))
    history = {f: closed(series[f], f, as_of) for f in frames}
    if any(not bars for bars in history.values()): raise ValueError('A required timeframe has no closed candles.')
    bars = history[primary]
    if len(bars) < 30: raise ValueError('Backtesting needs at least 30 closed execution candles.')
    evidence = Evidence(history)
    split = int(len(bars)*fraction)
    def window(start, end): return simulate(bars, primary, evidence, rules, start, end, fee, slip, 10000.)
    full, train, test = window(0, len(bars)), window(0, split), window(split, len(bars))
    warnings = [
        'Overfitting risk: AI saw this report history. The chronological holdout is not an unseen validation set. Freeze rules and test future or separately held-out data.',
        'OHLC approximation: next-open entries; stop first when both levels touch; adverse stop gaps fill at open. Drawdown uses closed-bar marked equity.',
        'One hypothetical position, 1× equity notional, no leverage; fees and slippage apply per side. No swap, contract conversion or liquidity model. Not broker-account P&L.',
    ]
    if test['metrics']['trade_count'] < 30: warnings.append('Fewer than 30 holdout trades: estimates are unstable.')
    if train['metrics']['net_profit'] > 0 and test['metrics']['net_profit'] <= 0:
        warnings.append('Positive training performance did not persist in the holdout; possible overfitting or regime change.')
    if rules['direction'] == 'both':
        warnings.append('Both directions use the same conditions: bullish signal candle selects long, bearish selects short; dojis are skipped.')
    return dict(full, walk_forward=dict(train=train['metrics'], test=test['metrics'],
                split_at=bars[split]['time'], train_candles=split, test_candles=len(bars)-split,
                train_fraction=fraction, method='Single chronological split; fixed rules, flat at boundary, prior candles used only for indicator warmup.'),
                warnings=warnings, settings=dict(fee_bps=fee_bps, slippage_bps=slippage_bps,
                train_fraction=fraction, primary=primary, closed_candles=len(bars), initial_equity=10000,
                as_of=as_of, rules=rules))
