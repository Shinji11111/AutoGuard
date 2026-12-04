"""Single-position, integer-point EURUSD bid/ask OHLC execution and equity accounting."""
import math
from dataclasses import asdict, dataclass
from statistics import fmean, stdev

from indicators import features
from strategy import direction

INITIAL = 5000.0


@dataclass(frozen=True)
class Costs:
    floor: int = 6
    slip: int = 2
    commission: float = 7.0
    margin: float = 1091.61
    tick_value: float = 1.0
    max_lots: float = 20.0


@dataclass
class Position:
    time: int
    side: int
    entry: int
    stop: int
    target: int
    lots: float
    planned: float
    initial_equity: float


def enter(bar, spread, atr, side, rule, equity, cost):
    distance = math.ceil(rule.stop_atr * atr)
    if distance <= spread + cost.slip or equity <= 0 or not 0 < rule.risk <= 0.005:
        return None
    entry = bar.open + (spread if side > 0 else 0) + side * cost.slip
    per_lot = (distance + cost.slip)*cost.tick_value + cost.commission
    cap = min(rule.risk * equity / per_lot, equity / (cost.margin + per_lot), cost.max_lots)
    lots = math.floor(100 * cap) / 100
    if lots < 0.01:
        return None
    return Position(bar.time, side, entry, entry-side*distance,
                    entry+side*math.ceil(distance*rule.reward), lots, lots*per_lot, equity)


def cash(p, quote, cost):
    return p.lots * (p.side*(quote-p.entry)*cost.tick_value - cost.slip*cost.tick_value - cost.commission)


def resolve(p, b, spread, scheduled):
    """Return exit and bounds on executable quotes while exposed, in signed coordinates."""
    side = p.side
    offset = spread if side < 0 else 0
    op = side*(b.open+offset)
    high = side*((b.high if side > 0 else b.low)+offset)
    low = side*((b.low if side > 0 else b.high)+offset)
    sl, tp = side*p.stop, side*p.target
    if op <= sl:
        return op, op, op, "gap_stop"
    if op >= tp:
        return tp, tp, tp, "gap_target"
    if scheduled:
        return op, op, op, "time"
    # Limit the favorable mark to one point inside the target on stop-first bars.
    if low <= sl:
        return sl, min(high, tp-1), sl, "stop"
    if high >= tp:
        return tp, tp, low, "target"
    return None, high, low, ""


@dataclass
class Run:
    initial: float
    final: float
    trades: list
    days: dict
    marks: list


def simulate(bars, rule, initial=INITIAL, cost=Costs(), signals=None, feat=None):
    if feat is None:
        feat = features(bars, rule.atr_bars, rule.impulse_bars)
    balance = initial
    trades, days, marks = [], {}, []
    p = None
    for i, b in enumerate(bars):
        day = b.time//86400
        spread = max(cost.floor, bars[max(0, i-1)].spread)
        if p is None and i < len(bars)-1 and feat[i] is not None:
            side = signals.get(i, 0) if signals is not None else direction(rule, feat[i])
            if side:
                p = enter(b, spread, feat[i].atr, side, rule, balance, cost)
        if p is not None:
            due = b.time >= p.time + rule.hold*3600 or i == len(bars)-1
            exit_q, best, worst, reason = resolve(p, b, spread, due)
            # Favorable then adverse is a conservative intrabar drawdown envelope.
            # For TP bars, a possible adverse excursion precedes the target touch.
            bounds = [best, worst] if reason != "target" else [best-1, worst, best]
            for q in bounds:
                marks.append((day, balance + cash(p, p.side*q, cost)))
            if exit_q is not None:
                pnl = cash(p, p.side*exit_q, cost)
                trades.append(dict(**asdict(p), exit_time=b.time, reason=reason,
                                   exit_fill=p.side*(exit_q-cost.slip), pnl=pnl,
                                   r=pnl/p.planned, fraction=pnl/balance))
                balance += pnl
                p = None
        close_equity = balance if p is None else balance + cash(p, b.close+(spread if p.side < 0 else 0), cost)
        marks.append((day, close_equity))
        days[day] = close_equity
    return Run(initial, balance, trades, days, marks)


def metrics(run):
    trades = run.trades
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [-t["pnl"] for t in trades if t["pnl"] < 0]
    peak = opening = last = run.initial
    dd = daily = 0.0
    previous_day = None
    for day, equity in run.marks:
        if day != previous_day:
            opening, previous_day = last, day
        peak = max(peak, equity)
        dd = max(dd, 1-equity/peak)
        daily = max(daily, 1-equity/opening)
        last = equity
    last = run.initial
    returns = []
    for equity in run.days.values():
        returns.append(equity/last-1)
        last = equity
    sd = stdev(returns) if len(returns) >= 2 else 0
    return dict(net_pct=100*(run.final/run.initial-1), pf=sum(wins)/sum(losses) if losses else None,
                win_pct=100*len(wins)/len(trades) if trades else 0,
                rr=fmean(wins)/fmean(losses) if wins and losses else None, dd_pct=100*dd,
                daily_loss_pct=100*daily, expectancy=fmean(t["r"] for t in trades) if trades else 0,
                sharpe=math.sqrt(252)*fmean(returns)/sd if sd else None, trades=len(trades))


def stitch(runs):
    days = {}
    for r in runs:
        days.update(r.days)
    return Run(runs[0].initial, runs[-1].final, [t for r in runs for t in r.trades], days,
               [mark for r in runs for mark in r.marks])
