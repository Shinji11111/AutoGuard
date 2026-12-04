"""AutoGuard manual trade-plan contract. Money is in account currency; volume is lots.

Quotes/candles are Bid. BUY opens Ask and exits Bid; SELL opens Bid and exits Ask.
Thus spread is already in entry-to-exit P&L. Commission is round trip per lot.
"""
import math
from decimal import Decimal
from dataclasses import dataclass
from sizing import floor_lots


def round_price(price, tick, up):
    """Snap arithmetic noise only, then round outward on the broker tick grid."""
    units = price / tick
    nearest = math.floor(units + .5)
    if abs(units-nearest) <= 4 * math.ulp(1.) * max(1., abs(units)):
        units = nearest
    return float(Decimal(math.ceil(units) if up else math.floor(units)) * Decimal(str(tick)))


@dataclass
class Rules:
    reward_r: float = 2.0
    max_spread_points: float = 50.0
    max_spread_percent: float = 20.0
    commission: float = 0.0
    advisory: bool = False  # Manual planner fixes 2R; replay may configure reward_r.


def merged(zones):
    if zones is None:
        raise PlanError('MISSING_STRUCTURE')
    out = []
    for lo, hi in sorted(zones):
        if not all(isinstance(x, (int,float)) and math.isfinite(x) for x in (lo, hi)) or lo <= 0 or lo > hi:
            raise ValueError('Invalid structure')
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(hi, out[-1][1]))
        else:
            out.append((lo, hi))
    return out


class PlanError(ValueError):
    def __init__(self, reason, plan=None):
        super().__init__(reason)
        self.plan = dict(plan or {}, final_status='NO_TRADE', reason=reason)


def risk_budget(balance, regime):
    if regime not in ('REDUCED', 'NORMAL') or not isinstance(balance, (int, float)) or not math.isfinite(balance) or balance <= 0:
        raise PlanError('INVALID_RISK_INPUT')
    percent = .8 if regime == 'REDUCED' else 1.
    return dict(risk_regime=regime, risk_percent=percent, risk_cash=balance*percent/100)


def levels(buy, bid, ask, atr, point, tick, gap, supports, resistances, rules):
    values = (bid, ask, atr, point, tick, gap, rules.reward_r, rules.max_spread_points, rules.max_spread_percent)
    if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in values) or min(bid, atr, point, tick, rules.reward_r, rules.max_spread_points, rules.max_spread_percent) <= 0 or ask < bid or gap < 0:
        raise PlanError('INVALID_MARKET_DATA')
    sign, entry = (1, ask) if buy else (-1, bid)
    # Structure is Bid history; SELL protection executes on Ask. Translate both
    # boundaries using the reviewed spread, then keep submitted levels fixed.
    quote_offset = 0. if buy else ask-bid
    supporting = merged(supports if buy else resistances)
    supporting = [(lo+quote_offset,hi+quote_offset) for lo,hi in supporting]
    supporting = [z for z in supporting if (z[0] if rules.advisory else z[1]) < entry] if buy else [z for z in supporting if (z[1] if rules.advisory else z[0]) > entry]
    buffer = .5*atr if rules.advisory else atr
    plan = dict(direction='BUY' if buy else 'SELL', entry=entry, atr=atr, atr_buffer=buffer, tp_atr_buffer=0.,
                structure_quote_offset=quote_offset)
    warnings = ['High risk: SL fixed; TP follows 2R at confirmation; losses may exceed planned risk.'] if rules.advisory else []
    minimum_rr = 2. if rules.advisory else rules.reward_r
    if not supporting:
        raise PlanError('MISSING_SUPPORT' if buy else 'MISSING_RESISTANCE', plan)
    structure = supporting[-1] if buy else supporting[0]
    edge = structure[0] if buy else structure[1]
    rounding = lambda price, up: round_price(price, tick, up)
    sl = rounding(edge-sign*plan['atr_buffer'], not buy)
    distance = sign*(entry-sl)
    if not math.isfinite(sl) or sl <= 0 or not math.isfinite(distance) or distance <= 0:
        raise PlanError('INVALID_SL', plan)
    default_tp = entry+sign*distance*minimum_rr
    plan.update(sl=sl, distance=distance, sl_distance=distance, structure=structure, structure_used=edge,
                stop_basis=('Nearest support - ' if buy else 'Nearest resistance + spread + ')+('0.5' if rules.advisory else '1')+' ATR',
                default_target=default_tp, default_2r_target=entry+sign*distance*2, selected_structural_target=None,
                opposing_structure_edge=None, target_basis='2R from entry' if rules.advisory else 'Configured RR from entry',
                available_rr=None, opposing_r=None, spread=ask-bid, spread_percent=(ask-bid)/distance*100)
    # Opposing structure stays on the chart; it never caps TP or vetoes entry.
    tp = rounding(default_tp, buy)
    rr = sign*(tp-entry)/distance
    plan.update(tp=tp, rr=rr, warnings=warnings, acknowledgement_required=True)
    if min(sl, tp) <= 0 or rr <= 0 or rr+1e-10 < minimum_rr:
        raise PlanError('INVALID_TARGET', plan)
    if sign*((bid if buy else ask)-sl) <= gap or sign*(tp-(bid if buy else ask)) <= gap:
        raise PlanError('INVALID_BROKER_LEVELS', plan)
    if (ask-bid)/point > rules.max_spread_points+1e-7 or plan['spread_percent'] > rules.max_spread_percent+1e-7:
        raise PlanError('Spread exceeds points or stop-percent limit', plan)
    return plan


def size(plan, budget, minimum, maximum, step, free_margin, tick_size, tick_value, margin, commission=0, profit=None,
         cost_aware=False, execution_allowance=0, first_win=0):
    values = (budget, minimum, maximum, step, free_margin, tick_size, tick_value)
    if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in values) or min(budget, minimum, step, tick_size, tick_value) <= 0 or maximum < minimum or free_margin < 0:
        raise PlanError('INVALID_BROKER_DATA', plan)
    loss_per_lot = plan['distance']/tick_size*tick_value
    if profit is not None:
        calculated = profit(minimum, plan['entry'], plan['sl'])
        if calculated is None or not math.isfinite(calculated) or calculated >= 0:
            raise PlanError('PROFIT_UNAVAILABLE', plan)
        loss_per_lot = -calculated/minimum
    if not math.isfinite(loss_per_lot) or loss_per_lot <= 0:
        raise PlanError('INVALID_BROKER_DATA', plan)
    if cost_aware and (not math.isfinite(commission) or commission < 0 or not math.isfinite(execution_allowance) or execution_allowance < 0):
        raise PlanError('COST_DATA_UNAVAILABLE: provide recent symbol history or explicit fees override', plan)
    reserve = commission+execution_allowance if cost_aware else 0
    unit_total = loss_per_lot+reserve
    if not isinstance(first_win, (int, float)) or isinstance(first_win, bool) or not math.isfinite(first_win) or first_win < 0:
        raise PlanError('INVALID_BROKER_DATA', plan)
    minimum_risk = (-calculated if profit is not None else minimum*loss_per_lot)+minimum*reserve
    if first_win > 0:
        target, ceiling = min(budget, first_win*.5), min(budget, first_win)
        budget = minimum_risk if target < minimum_risk <= ceiling else target
    plan = dict(plan, risk_cash=budget, risk_per_lot=loss_per_lot)
    # Recover a step lost solely by binary division, subject to the strict cap.
    lots = floor_lots(min(maximum, budget/unit_total), step)
    next_lots = float(Decimal(str(lots)) + Decimal(str(step)))
    if next_lots <= maximum and next_lots*unit_total <= budget:
        lots = next_lots
    if lots < minimum and minimum <= maximum and minimum_risk <= budget:
        lots = minimum
    if lots < minimum:
        raise PlanError('POSITION_TOO_SMALL', plan)
    needed = margin(lots, plan['entry'])
    if needed is None or not math.isfinite(needed) or needed < 0:
        raise PlanError('MARGIN_UNAVAILABLE', plan)
    if needed > free_margin:
        reviewed_lots = lots
        lots = floor_lots(lots*free_margin/needed, step)
        next_lots = float(Decimal(str(lots)) + Decimal(str(step)))
        if next_lots <= reviewed_lots:
            next_margin = margin(next_lots, plan['entry'])
            if next_margin is not None and math.isfinite(next_margin) and 0 <= next_margin <= free_margin:
                lots = next_lots
    if lots < minimum:
        raise PlanError('INSUFFICIENT_MARGIN', plan)
    calculated = None if profit is None else profit(lots, plan['entry'], plan['sl'])
    risk = lots*loss_per_lot if profit is None else -calculated if calculated is not None else float('nan')
    if not math.isfinite(risk) or risk <= 0:
        raise PlanError('PROFIT_UNAVAILABLE', plan)
    if risk+lots*reserve > budget:
        lots = floor_lots(float(Decimal(str(lots))-Decimal(str(step))), step)
        calculated = None if profit is None else profit(lots, plan['entry'], plan['sl'])
        risk = lots*loss_per_lot if profit is None else -calculated if calculated is not None else float('nan')
    needed = margin(lots, plan['entry'])
    if lots < minimum or not math.isfinite(risk) or risk <= 0 or risk+lots*reserve > budget or needed is None or not math.isfinite(needed) or needed < 0 or needed > free_margin:
        raise PlanError('POSITION_TOO_SMALL', plan)
    reward = risk*plan['rr']
    cost = lots*commission if math.isfinite(commission) and commission >= 0 else 0
    return dict(plan, lots=lots, risk=risk, projected_loss=risk, reward=reward,
                estimated_costs=lots*reserve if cost_aware else cost, total_estimated_risk=risk+(lots*reserve if cost_aware else cost),
                net_rr=(reward-cost)/(risk+cost), margin=needed, commission_per_lot=commission,
                final_status='READY', reason='READY')


def zones(bars, width, pivot=3, lookback=2000):
    """Only completed bars. Pivots require pivot completed bars on both sides."""
    # Retain older neighbours to confirm pivots at the lookback boundary.
    bars = bars[-(lookback+pivot):]
    support, resistance = [], []
    for i in range(pivot, len(bars)-pivot):
        b = bars[i]
        neighbours = bars[i-pivot:i]+bars[i+1:i+pivot+1]
        if all(b['low'] < x['low'] for x in neighbours) and not any(x['close'] < b['low']-width for x in bars[i+1:]):
            support.append((b['low']-width, b['low']+width))
        if all(b['high'] > x['high'] for x in neighbours) and not any(x['close'] > b['high']+width for x in bars[i+1:]):
            resistance.append((b['high']-width, b['high']+width))
    return merged(support), merged(resistance)


def partial_volume(original, remaining, minimum, step, fraction=.5):
    if (not all(isinstance(x, (int, float)) and math.isfinite(x) for x in (original, remaining, minimum, step, fraction))
            or min(original, remaining, minimum, step) <= 0 or not 0 < fraction < 1):
        return 0.0
    close=floor_lots(original*fraction,step)
    if close>remaining or close<minimum or floor_lots(remaining-close+step*1e-8,step)<minimum:
        return 0.0  # Mark skipped once, then trail entire position.
    return close
