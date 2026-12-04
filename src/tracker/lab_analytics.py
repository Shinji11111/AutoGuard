"""Descriptive research diagnostics. No broker calls or trading authority."""
import math
from datetime import datetime, timezone
from collections import defaultdict


def diagnostics(result, capital):
    curve, trades = result['curve'], result['journal']
    peak = capital
    underwater = []
    months = {}
    previous = capital
    for timestamp, equity in curve:
        peak = max(peak, equity)
        underwater.append([timestamp, 100 * (equity / peak - 1) if peak else 0])
        month = datetime.fromtimestamp(timestamp, timezone.utc).strftime('%Y-%m')
        if month not in months:
            months[month] = {'month': month, 'start': previous, 'end': equity}
        months[month]['end'] = equity
        previous = equity
    monthly = [dict(month=m['month'], return_pct=100*(m['end']/m['start']-1) if m['start']>0 else None)
               for m in months.values()]
    by_side = {}
    for side in ('Long', 'Short'):
        group = [t for t in trades if t['side'] == side]
        by_side[side] = dict(trades=len(group), net=sum(t['net'] for t in group),
                             expectancy_r=sum(t['r'] for t in group)/len(group) if group else None)
    reasons = defaultdict(lambda: dict(trades=0, net=0))
    for trade in trades:
        row = reasons[trade['reason']]
        row['trades'] += 1
        row['net'] += trade['net']
    wins = sum(t['net'] > 0 for t in trades)
    n = len(trades)
    # Wilson interval describes observed win frequency, not a profitability forecast.
    interval = None
    if n:
        p, z = wins/n, 1.959963984540054
        middle = (p+z*z/(2*n))/(1+z*z/n)
        half = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
        interval = [100*(middle-half), 100*(middle+half)]
    stride = max(1, math.ceil(len(underwater)/800))
    points = underwater[::stride]
    if underwater and (not points or points[-1] != underwater[-1]):
        points.append(underwater[-1])
    return dict(drawdown=points, monthly=monthly, by_side=by_side, exits=dict(reasons),
                average_trade=result['net']/n if n else None,
                average_hold_minutes=sum((t['exit_time']-t['entry_time'])/60 for t in trades)/n if n else None,
                win_rate_interval_95=interval,
                sample_note='Fewer than 30 closed trades; estimates are especially unstable.' if n<30 else
                'Descriptive sample statistics; trades may be dependent and regimes can change.')


def validation_summary(walks):
    rows = [w['out_of_sample'] for w in walks]
    n = sum(r['trades'] for r in rows)
    return dict(windows=len(rows), positive_windows=sum(r['net']>0 for r in rows), trades=n,
                mean_return_pct=sum(r['return_pct'] for r in rows)/len(rows) if rows else None,
                worst_drawdown_pct=max((r['max_dd_pct'] for r in rows), default=0),
                expectancy_r=sum((r['expectancy_r'] or 0)*r['trades'] for r in rows)/n if n else None,
                basis='Independent windows reset to the same starting balance; mean returns are not a compounded portfolio.')
