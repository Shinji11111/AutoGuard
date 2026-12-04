"""Read-only lot estimates using MT5 quotes, ATR and broker account-currency calculations."""
import math
import time
from decimal import Decimal, ROUND_FLOOR
_quotes = {}

def fresh_quote(login, symbol, tick, now, server=''):
    """Freshness from observed tick updates; broker timestamps may use server time."""
    key = (server or '', login, symbol)
    stamp = getattr(tick, 'time_msc', None) or tick.time * 1000
    if (not all(math.isfinite(x) for x in (stamp, tick.bid, tick.ask, now))
            or stamp <= 0 or tick.bid <= 0 or tick.ask < tick.bid):
        _quotes.pop(key, None)
        return False
    fingerprint = (stamp, tick.bid, tick.ask)
    previous = _quotes.get(key)
    if previous is None or stamp < previous[0][0]:
        _quotes[key] = (fingerprint, None)
        return False
    if fingerprint != previous[0]:
        _quotes[key] = (fingerprint, now)
        return True
    return previous[1] is not None and 0 <= now - previous[1] <= 30

def floor_lots(value, step):
    if not math.isfinite(value) or value <= 0 or not math.isfinite(step) or step <= 0:
        return 0.0
    return float((Decimal(str(value)) / Decimal(str(step))).to_integral_value(rounding=ROUND_FLOOR) * Decimal(str(step)))

def closed_atr(bars, period=14):
    if period <= 0:
        raise ValueError('Invalid ATR period')
    if bars is None or len(bars) < period + 1:
        raise ValueError(f'Waiting for {period + 1} closed candles')
    ranges = [max(float(bars[i]['high']), float(bars[i-1]['close'])) -
              min(float(bars[i]['low']), float(bars[i-1]['close'])) for i in range(1, len(bars))]
    atr = sum(ranges[:period]) / period
    for tr in ranges[period:]:
        atr = (atr * (period - 1) + tr) / period
    if not math.isfinite(atr) or atr <= 0:
        raise ValueError('ATR is unavailable')
    return atr

def estimate(mt5, ai, symbol, side, now, commission=None, timeframe='M1', regime='NORMAL', reward_r=2., policy=None):
    row = {'symbol': symbol, 'side': side, 'direction': side.upper(), 'lots': None, 'final_status': 'NO_TRADE', 'status': ''}
    row.update({key: None for key in ('risk_regime','risk_percent','risk_cash','entry','structure_used','atr','sl','sl_distance','projected_loss','default_2r_target','default_target','selected_structural_target','available_rr','tp','rr')})
    from tradeplan import PlanError, risk_budget
    try:
        if side not in ('buy','sell'):
            raise PlanError('AI_NO_TRADE' if side.upper()=='NO_TRADE' else 'INVALID_DIRECTION')
        row.update(risk_budget(ai.balance, 'NORMAL'))
    except PlanError as exc:
        row.update(exc.plan, status=str(exc))
        return row
    try:
        if policy and policy['Symbol']!=symbol:
            raise ValueError('Open a matching AutoGuard chart to verify this symbol\'s cost and spread settings')
        if not mt5.symbol_select(symbol, True):
            raise ValueError('Symbol unavailable; use the broker symbol name')
        info, tick = mt5.symbol_info(symbol), mt5.symbol_info_tick(symbol)
        if info is None or tick is None or tick.bid <= 0 or tick.ask < tick.bid:
            raise ValueError('No usable broker quote')
        if not fresh_quote(ai.login, symbol, tick, now, getattr(ai, 'server', '')):
            raise ValueError('Waiting for a fresh broker tick; no lot estimate')
        from tradeplan import Rules, levels, size
        if timeframe not in ('M1','M5','M15','M30','H1','H4','D1'):
            raise ValueError('Unsupported structure timeframe')
        bars = mt5.copy_rates_from_pos(symbol, getattr(mt5, 'TIMEFRAME_'+timeframe), 1, 2050)  # 2,000 candles plus default SMC confirmation context.
        if bars is None or len(bars)<21:raise ValueError('Zone history unavailable')
        atr = zone_atr = closed_atr(bars)
        row.update(risk_budget(ai.balance, 'NORMAL'), atr=atr, digits=info.digits, timeframe=timeframe,
                   structure_candles=len(bars))
        candles = [{k:float(b[k]) for k in ('open','low','high','close')} for b in bars]
        for candle, raw in zip(candles, bars):
            try: candle['tick_volume'] = float(raw['tick_volume'])
            except (KeyError, ValueError, IndexError): candle['tick_volume'] = 0.
        width = max(zone_atr*.25, info.trade_tick_size)
        from structure import build
        support, resistance = build(candles, zone_atr, width)
        import costs
        override=float(getattr(ai, 'autoguard_commission', -1) if commission is None else commission)
        if policy:
            override=policy['CommissionPerLot']
            if override<0:raise ValueError(policy['CommissionBasis'] or 'Current EA cost estimate unavailable')
        cost = costs.estimate(mt5, ai, symbol, now, override)
        if policy and policy['Symbol']==symbol and policy['CommissionPerLot']==override:cost['quality']=policy['CommissionBasis']
        row.update(cost_estimate=cost, estimate_quality=cost['quality'])
        from live_policy import spread
        points,percent,basis=spread(policy,getattr(ai,'server',''),symbol) if policy else (50.,20.,'default')
        row['spread_profile']=basis
        rules = Rules(reward_r=2., advisory=True, commission=cost['per_lot'],max_spread_points=points,max_spread_percent=percent)
        buy = side == 'buy'
        order = mt5.ORDER_TYPE_BUY if buy else mt5.ORDER_TYPE_SELL
        plan = levels(buy, tick.bid, tick.ask, atr, info.point, info.trade_tick_size,
                      max(info.trade_stops_level, info.trade_freeze_level)*info.point,
                      support, resistance, rules)
        row.update(plan)
        result = size(plan, row['risk_cash'], info.volume_min, info.volume_max,
                      info.volume_step, ai.margin_free, info.trade_tick_size,
                      getattr(info, 'trade_tick_value_loss', 0) or getattr(info, 'trade_tick_value', None),
                      lambda volume, entry: mt5.order_calc_margin(order, symbol, volume, entry), rules.commission,
                      profit=lambda volume, entry, stop: mt5.order_calc_profit(order, symbol, volume, entry, stop),
                      cost_aware=True,execution_allowance=policy['ExecutionAllowancePerLot'] if policy else 0,
                      first_win=policy['FirstWinNet'] if policy else 0)
        row.update(result, status='BASELINE ESTIMATE - live checks and acknowledgement required in MT5')
    except PlanError as exc:
        row.update(exc.plan, status=str(exc))
    except ValueError as exc:
        row['status'] = str(exc)
    except Exception:
        row['status'] = 'Broker data unavailable; no lot estimate'
    return row

def table(mt5, symbols, commission=-1, timeframe='M1', regime='NORMAL', reward_r=2.):
    now = time.time()
    if mt5 is None:
        return {'error': 'MT5 connector is unavailable', 'rows': []}
    ai, terminal = mt5.account_info(), mt5.terminal_info()
    if ai is None or terminal is None or not terminal.connected:
        return {'error': 'Connect MT5 to calculate lots from current broker data', 'rows': []}
    try:
        from live_policy import read
        policy=read(mt5,ai,now)
    except ValueError as exc:return {'error':str(exc),'rows':[]}
    return {'login': ai.login, 'currency': ai.currency, 'balance': ai.balance,
            'budget': ai.balance * .01, 'risk_percent': 1, 'ts': now,
            'rows': [estimate(mt5, ai, symbol, side, now, commission, timeframe, regime, reward_r,policy) for symbol in symbols for side in ('buy', 'sell')]}
