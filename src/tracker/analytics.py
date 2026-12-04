"""Stats engine. Pure Python, no MT5 needed (so it can be tested anywhere)."""
import time
import journal
from collections import defaultdict

ORIGIN = {0: 'desktop', 1: 'phone', 2: 'web', 3: 'EA'}
REASON = {0: 'manual', 1: 'mobile', 2: 'web', 3: 'EA', 4: 'SL', 5: 'TP', 6: 'stop-out'}


def _net(d):
    return d['profit'] + d['commission'] + d['swap'] + d.get('fee', 0)


def build(deals, open_ids):
    """Raw MT5 deals -> (closed trades, cash flows, other adjustments, realized-on-open-positions)."""
    pos, cash, adj, open_real = defaultdict(list), [], [], 0.0
    lifecycle_ids = {d['position_id'] for d in deals if d['type'] in (0, 1) and d.get('position_id', 0)>0} | set(open_ids)
    for d in sorted(deals, key=lambda d: (d['time'], d['ticket'])):
        if d['type'] in (0, 1) or (d.get('position_id', 0) in lifecycle_ids and d['type'] not in (2, 3, 6)):
            if d['position_id'] in open_ids:
                open_real += _net(d)
            else:
                pos[d['position_id']].append(d)
        elif d['type'] == 2:                          # deposit / withdrawal (the only thing that moves balance in or out)
            cash.append([d['time'], d['profit']])
        elif d['type'] in (3, 6):                     # credit / bonus: separate from balance, so ignored here
            continue
        elif _net(d):                                 # charges, corrections, interest...
            adj.append([d['time'], _net(d)])
    trades = []
    for pid, ds in pos.items():
        fills = [d for d in ds if d['type'] in (0, 1)]
        ins = [d for d in fills if d['entry'] == 0]
        outs = [d for d in fills if d['entry'] != 0]
        if not outs:
            continue
        side = ('buy' if ins[0]['type'] == 0 else 'sell') if ins else ('sell' if outs[0]['type'] == 0 else 'buy')
        vw = lambda L: sum(x['price'] * x['volume'] for x in L) / max(sum(x['volume'] for x in L), 1e-12)
        base = ins or outs
        trades.append(dict(id=pid, symbol=fills[0]['symbol'], side=side,
                           vol=sum(x['volume'] for x in base),
                           open=base[0]['time'], close=outs[-1]['time'],
                           entry=vw(ins) if ins else None, exit=vw(outs),
                           net=sum(_net(x) for x in ds),
                           costs=dict(commission=sum(x.get('commission',0) for x in ds),swap=sum(x.get('swap',0) for x in ds),fee=sum(x.get('fee',0) for x in ds)),
                           fills=[dict(time=x['time'],price=x['price'],volume=x['volume'],entry=x['entry']) for x in fills],
                           lifecycle_warning='Netting reversal: aggregated position cash P&L; R unavailable' if any(x['entry']==2 for x in fills) else None,
                           reason=REASON.get(outs[-1].get('reason'), 'other'),
                           origin=ORIGIN.get(ins[0].get('reason'), 'other') if ins else 'unknown',
                           comment=(ins[0].get('comment') or '') if ins else ''))
    trades.sort(key=lambda t: t['close'])
    return trades, cash, adj, open_real


def analyze(trades, cash, adj, open_real=0.0, balance_now=None, since=None, ccy='', limit=300, *, broker_now=None):
    ev = [(t['close'], 0, t) for t in trades] + [(c[0], 1, c) for c in cash] + [(a[0], 2, a) for a in adj]
    if open_real:                                     # partial closes of still-open positions: realized, so they belong on the curve
        if broker_now is None:
            broker_now = time.time()
        ev.append((max([e[0] for e in ev] + [broker_now]), 3, [0, open_real]))
    ev.sort(key=lambda e: (e[0], e[1]))
    amt = lambda k, x: x['net'] if k == 0 else x[1]
    total = sum(amt(k, x) for _, k, x in ev)
    bal = (balance_now - total) if balance_now is not None else 0.0   # balance before first event

    started, peak, start_bal, cum, mdd, mddp, dep = False, 0, 0, 0.0, 0.0, 0.0, 0.0
    curve, rt = [], []
    for ts, k, x in ev:
        if since and ts < since:
            bal += amt(k, x)
            continue
        if not started:
            started, peak, start_bal = True, bal, bal
            curve.append([ts, 0, round(bal, 2), 0, 0])
        if k == 1:                                    # deposit/withdrawal: neutral for drawdown
            bal += x[1]; peak += x[1]; dep += max(x[1], 0)
            continue
        bal += amt(k, x); cum += amt(k, x); peak = max(peak, bal)
        dd = peak - bal
        ddp = dd / peak * 100 if peak > 0 else 0
        mdd, mddp = max(mdd, dd), max(mddp, ddp)
        curve.append([ts, round(cum, 2), round(bal, 2), round(-dd, 2), round(-ddp, 2)])
        if k == 0:
            rt.append(x)

    W = [t for t in rt if t['net'] > 0]
    L = [t for t in rt if t['net'] < 0]
    gp, gl = sum(t['net'] for t in W), -sum(t['net'] for t in L)
    aw, al = gp / len(W) if W else 0, gl / len(L) if L else 0
    payoff = aw / al if al else None
    # streaks (+ how much the worst losing streak cost = the "deficit")
    mw = ml = cw = cl = 0
    mla = cla = 0.0
    for t in rt:
        if t['net'] > 0: cw, cl, cla = cw + 1, 0, 0.0
        elif t['net'] < 0: cl, cw, cla = cl + 1, 0, cla + t['net']
        else: cw = cl = 0; cla = 0.0
        mw, ml, mla = max(mw, cw), max(ml, cl), min(mla, cla)
    R = [t['net'] / t['risk'] for t in rt if t.get('risk')]
    P = [t['planned_rr'] for t in rt if t.get('planned_rr')]
    net = sum(t['net'] for t in rt)
    n = len(rt)

    Z = lambda: [0, 0, 0.0]
    daily, sym, side, hr, dw, org, cls = defaultdict(lambda: [0.0, 0]), *(defaultdict(Z) for _ in range(6))
    for t in rt:
        d = daily[time.strftime('%Y-%m-%d', time.gmtime(t['close']))]
        d[0] += t['net']; d[1] += 1
        o = time.gmtime(t['open'])                         # "when" = when the trade was ENTERED (broker time)
        for g, key in ((sym, t['symbol']), (side, t['side']), (hr, o.tm_hour), (dw, o.tm_wday), (org, t.get('origin', '?')), (cls, t['reason'])):
            g[key][0] += 1; g[key][1] += t['net'] > 0; g[key][2] += t['net']
    days = [[k, round(v[0], 2), v[1]] for k, v in sorted(daily.items())]
    def grp(g, by_key=False, name=str):
        return [dict(k=name(k), n=v[0], win=round(v[1] / v[0] * 100, 1), net=round(v[2], 2))
                for k, v in sorted(g.items(), key=(lambda i: i[0]) if by_key else (lambda i: -i[1][2]))]
    DOW = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

    stats = dict(
        net=round(net, 2), other=round(sum(x[1] for ts, k, x in ev if k == 2 and (not since or ts >= since)), 2),
        trades=n, wins=len(W), losses=len(L), be=n - len(W) - len(L),
        win_rate=round(len(W) / n * 100, 1) if n else 0,
        gross_profit=round(gp, 2), gross_loss=round(gl, 2),
        pf=round(gp / gl, 2) if gl else None,
        avg_win=round(aw, 2), avg_loss=round(al, 2),
        payoff=round(payoff, 2) if payoff else None,
        breakeven_wr=round(100 / (1 + payoff), 1) if payoff else None,
        expectancy=round(net / n, 2) if n else 0,
        best=round(max((t['net'] for t in rt), default=0), 2), worst=round(min((t['net'] for t in rt), default=0), 2),
        max_dd=round(mdd, 2), max_dd_pct=round(mddp, 2),
        cur_dd=curve[-1][3] if curve else 0, cur_dd_pct=curve[-1][4] if curve else 0,
        recovery=round(net / mdd, 2) if mdd else None,
        win_streak=mw, loss_streak=ml, loss_streak_cost=round(mla, 2),
        avg_hold_min=round(sum(t['close'] - t['open'] for t in rt) / n / 60, 1) if n else 0,
        avg_r=round(sum(R) / len(R), 2) if R else None, total_r=round(sum(R), 2) if R else None,
        r_coverage=len(R), planned_rr=round(sum(P) / len(P), 2) if P else None,
        return_pct=round(net / (start_bal + dep) * 100, 2) if start_bal + dep > 0 else None,
        green_days=sum(1 for d in days if d[1] > 0), days=len(days),
    )
    G = dict(symbols=grp(sym), sides=grp(side), hours=grp(hr, True, lambda h: '%02d:00' % h), dows=grp(dw, True, lambda d: DOW[d]),
             origins=grp(org), closers=grp(cls))
    return dict(setups=journal.setups(rt), stats=stats, curve=curve, daily=days, insights=insights(rt, stats, G, ccy), trades=[dict(t,review=journal.review(t)) for t in rt[::-1][:limit]], **G)


def insights(rt, S, G, ccy):
    """Plain-language 'which instrument / when / why' findings. Needs >=5 trades per bucket to say anything."""
    m = lambda v: ('%+.2f %s' % (v, ccy)).strip()
    out = []

    def bw(g, label):
        c = sorted([x for x in g if x['n'] >= 5], key=lambda x: -x['net'])
        if len(c) >= 2:
            b, w = c[0], c[-1]
            out.append('%s: best %s (%s, %s%% wins, %d trades); worst %s (%s, %s%% wins, %d trades).' % (
                label, b['k'], m(b['net']), b['win'], b['n'], w['k'], m(w['net']), w['win'], w['n']))
    bw(G['symbols'], 'Instrument'); bw(G['hours'], 'Entry hour (broker time)'); bw(G['dows'], 'Entry weekday')
    bw(G['origins'], 'Who placed the trade (EA / phone / desktop)')
    if S['trades']:
        out.append('How trades ended: ' + ', '.join('%s %d (%d%%, %s)' % (x['k'], x['n'], round(x['n'] / S['trades'] * 100), m(x['net']))
                                                  for x in sorted(G['closers'], key=lambda x: -x['n'])) + '.')
    W, L = [t for t in rt if t['net'] > 0], [t for t in rt if t['net'] < 0]
    if len(W) >= 5 and len(L) >= 5:
        hw = sum(t['close'] - t['open'] for t in W) / len(W) / 60
        hl = sum(t['close'] - t['open'] for t in L) / len(L) / 60
        if hl > 1.5 * hw: out.append('Losers are held %.0f min on average vs %.0f min for winners: losing trades are being left open too long.' % (hl, hw))
        elif hw > 1.5 * hl: out.append('Winners run longer than losers (%.0f vs %.0f min): the healthy pattern.' % (hw, hl))
    if S['breakeven_wr'] and S['win_rate'] < S['breakeven_wr']:
        out.append('At your average win/loss size you need %s%% wins to break even, but you are at %s%%.' % (S['breakeven_wr'], S['win_rate']))
    return out or ['Not enough trades yet (needs 5+ per instrument / hour / source to say anything).']
