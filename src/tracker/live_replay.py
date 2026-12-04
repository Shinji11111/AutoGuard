"""Deterministic UTC event replay of recorded live rules. No orders, AI or network calls.

Events: deal (raw normalized broker evidence), snapshot (open_ids/pending_orders),
review (exact plan, broker sizing snapshot and cost estimate), protection (filled
entry, original SL, current accepted SL/TP, Bid/Ask and opening origin).
OHLC input has no authoritative intrabar order and is marked ambiguous.
"""
import json
import math
from live_rules import evaluate, protection_transition, RULES_VERSION
from tradeplan import size, PlanError


def replay(payload):
    events=payload.get('events',[])
    if not isinstance(events,list) or len(events)>100000: raise ValueError('Maximum 100,000 ordered events')
    deals=[];open_ids=set();pending=0;output=[];previous=-1;protection_states={}
    for event in events:
        now=event['time']
        if not isinstance(now,(int,float)) or not math.isfinite(now) or now<previous: raise ValueError('Events must be in UTC time order')
        previous=now;kind=event['kind']
        row=dict(time=now,kind=kind,rules_version=RULES_VERSION)
        if kind=='deal': deals.append(dict(event['deal'],time=now))
        elif kind=='snapshot':
            open_ids=set(event['open_ids']);pending=int(event.get('pending_orders',0))
        state=evaluate(now,deals,open_ids,pending,payload.get('currency_digits',2))
        row['accounting']=state
        if kind=='review':
            try:
                if not state['allowed']: raise PlanError(state['reason'])
                spec=event['broker'];plan=dict(event['plan'])
                from tradeplan import round_price
                direction = plan['direction']
                if direction not in ('BUY', 'SELL'):
                    raise PlanError('Direction must be BUY or SELL')
                entry, sl, tick_size = plan['entry'], plan['sl'], spec['tick_size']
                if not all(isinstance(x, (int, float)) and math.isfinite(x) and x > 0 for x in (entry, sl, tick_size)):
                    raise PlanError('Entry, SL and tick size must be finite and positive')
                buy = direction == 'BUY'
                sign = 1 if buy else -1
                if sl!=round_price(sl,tick_size,True):raise PlanError('Typed SL is off tick; unchanged')
                plan['distance'] = sign * (entry - sl)
                if plan['distance']<=0:raise PlanError('Invalid exact user stop')
                plan['tp'] = round_price(entry + sign * 2 * plan['distance'], tick_size, buy)
                if not math.isfinite(plan['tp']) or plan['tp'] <= 0:
                    raise PlanError('Rounded TP must be finite and positive')
                plan['rr'] = sign * (plan['tp'] - entry) / plan['distance']
                if not math.isfinite(plan['rr']):
                    raise PlanError('Invalid rounded reward-to-risk ratio')
                risk=event['risk_percent']
                if not 0<risk<=1:raise PlanError('Risk must be >0 and <=1% balance')
                result=size(plan,event['balance']*risk/100,spec['volume_min'],spec['volume_max'],spec['volume_step'],
                    spec['free_margin'],spec['tick_size'],spec['tick_value'],lambda v,e:v*spec['margin_per_lot'],
                    event['commission_per_lot'],cost_aware=True,execution_allowance=event.get('execution_allowance_per_lot',0),
                    first_win=state['first_win'])
                cap=event.get('acknowledged_lots')
                if cap is not None and result['lots']>cap:
                    result=size(plan,event['balance']*risk/100,spec['volume_min'],cap,spec['volume_step'],spec['free_margin'],
                        spec['tick_size'],spec['tick_value'],lambda v,e:v*spec['margin_per_lot'],event['commission_per_lot'],
                        cost_aware=True,execution_allowance=event.get('execution_allowance_per_lot',0),first_win=state['first_win'])
                row['plan']=result
            except (ValueError, KeyError, TypeError, ZeroDivisionError, OverflowError) as exc:
                row['blocked'] = str(exc)
        elif kind=='protection':
            key=str(event.get('position_id','single-position'))
            initial=event.get('protection_state',protection_states.get(key))
            row['candidate_sl'],protection_states[key]=protection_transition(**event['position'],state=initial)
            row['protection_state']=dict(protection_states[key])
            row['accepted_sl']=event['position']['current_sl']
            row['note']='Candidate requires broker acceptance; current accepted lock remains authoritative'
        elif kind=='ohlc': row['ambiguous']='Intrabar ordering unavailable; no assumed stop/target/protection sequence'
        elif kind not in ('deal','snapshot'): raise ValueError('Unknown replay event kind')
        output.append(row)
    return dict(rules_version=RULES_VERSION,model='Recorded live-rule event replay',events=output,
                limitations=['Historical currency conversion, fills and permissions require supplied broker evidence.',
                            'Review results are estimates, never authorization or proof an order would fill.',
                            'Research signals/news are not inputs. Partial exits require authoritative snapshots.'])


if __name__=='__main__':
    import sys
    with open(sys.argv[1],encoding='utf-8') as stream: result=replay(json.load(stream))
    print(json.dumps(result,indent=2,allow_nan=False))
