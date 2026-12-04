"""Read-only live-rule accounting; normalized UTC broker evidence, never order authority."""
import json
import math
from pathlib import Path
from collections import defaultdict

SPEC = json.loads(Path(__file__).with_name('live_rules.json').read_text(encoding='utf-8'))
RULES_VERSION = SPEC['rules_version']


def evaluate(now, deals, open_ids=(), pending_orders=0, currency_digits=2):
    start = int(now//86400)*86400
    result = dict(rules_version=RULES_VERSION, day_start=start, reset_at=start+86400,
                  trades=0, first_win=0., cooldown_until=0, allowed=False, reason='History unavailable')
    if deals is None:
        return result
    lives=defaultdict(list)
    try:
        for deal in deals:
            if deal['time'] > now:
                raise ValueError('Future broker evidence')
            if deal.get('position_id', 0) > 0:
                lives[deal['position_id']].append(deal)
        completed=[];openings=[]
        for pid, rows in lives.items():
            rows=sorted(rows,key=lambda d:(d['time'],d['ticket']))
            if not any(d['time'] >= start and d['type'] in (0,1) for d in rows):
                continue
            fills=[d for d in rows if d['type'] in (0,1)]
            if any(d['entry']==2 and d['time']>=start for d in fills):
                raise ValueError('Netting reversal today: cost allocation ambiguous')
            ins=[d for d in fills if d['entry']==0]
            prior_inouts=[d for d in fills if d['entry']==2 and d['time']<start]
            outs=[d for d in fills if d['entry'] in (1,3)]
            if not ins and not prior_inouts:
                raise ValueError('Opening history unavailable')
            for d in fills:
                if not math.isfinite(d['volume']) or d['volume']<=0:
                    raise ValueError('Invalid broker volume')
            opening_fills=sorted(ins+prior_inouts,key=lambda d:(d['time'],d['ticket']))
            opened=opening_fills[0]['time']
            if opened>=start:
                result['trades']+=1
                openings.append(opening_fills[0])
            if pid in open_ids: continue
            balance=math.fsum(d['volume']*(1 if d['type']==0 else -1) for d in fills)
            if not outs or (not prior_inouts and round(balance,8)!=0):
                raise ValueError('Incomplete completed-position history')
            net=math.fsum(d.get(k,0) for d in rows for k in ('profit','commission','swap','fee'))
            if not math.isfinite(net): raise ValueError('Invalid lifecycle costs')
            if opened<start:
                continue
            volume=math.fsum(d['volume'] for d in ins)
            entry=math.fsum(d['price']*d['volume'] for d in ins)/volume
            exit_target = outs[-1].get('tp') or 0
            target = exit_target if isinstance(exit_target, (int, float)) and exit_target > 0 else ins[0].get('tp') or 0
            if not isinstance(target, (int, float)):
                target = 0
            sign=1 if ins[0]['type']==0 else -1
            distance=sign*(target-entry)
            exit_volume=math.fsum(d['volume'] for d in outs)
            exit_price=math.fsum(d['price']*d['volume'] for d in outs)/exit_volume
            protected_exit=exit_volume>0 and all(d.get('reason')==4 for d in outs)
            progress=sign*(exit_price-entry)
            qualifying=(round(net,currency_digits)>0 and math.isfinite(target) and target>0 and distance>0 and
                        progress>distance*.05+distance*1e-8 and not protected_exit)
            completed.append(dict(open=opened,ticket=opening_fills[0]['ticket'],close=outs[-1]['time'],net=net,qualifying=qualifying))
        # The first OPENED lifecycle determines the first-loss 1-hour cooldown.
        # The immediately preceding completed lifecycle opened today sets any 50% win cap.
        first=min(openings,key=lambda d:(d['time'],d['ticket'])) if openings else None
        finished=next((x for x in completed if first and x['ticket']==first['ticket']),None)
        if finished and round(finished['net'],currency_digits)<0:
            result['cooldown_until']=finished['close']+3600
        latest=max(openings,key=lambda d:(d['time'],d['ticket'])) if openings else None
        latest_finished=next((x for x in completed if latest and x['ticket']==latest['ticket']),None)
        if latest_finished and latest_finished['qualifying']:
            result['first_win']=latest_finished['net']
        if open_ids or pending_orders: result['reason']='Account occupied: position/pending order reserves account'
        elif now<result['cooldown_until']: result['reason']='First-loss cooldown until '+str(result['cooldown_until'])
        else: result.update(allowed=True,reason='Live entry accounting passed; acknowledgement and broker checks still required')
    except (ValueError,KeyError,TypeError,OverflowError) as exc:
        result['reason']=str(exc)
    return result


def protection_transition(buy, entry, original_sl, tp, current_sl, bid, ask, tick, origin, state=None):
    """Replay the durable intent/acceptance contract, including TP revisions.

    A matching broker stop confirms an outstanding intent. Merely proposing a
    candidate never advances accepted state. Generation 3 is the current 5% lock.
    """
    from tradeplan import round_price
    state=dict(state or {})
    if not isinstance(origin,str) or origin.lower() not in ('ea','expert','desktop','client','web'):
        return current_sl,state
    values=(entry,original_sl,tp,bid,ask,tick)
    if not all(isinstance(x,(int,float)) and math.isfinite(x) and x>0 for x in values):
        raise ValueError('Invalid protection evidence')
    if not (isinstance(current_sl, (int, float)) and math.isfinite(current_sl) and current_sl >= 0):
        raise ValueError('Invalid protection evidence')
    sign=1 if buy else -1
    distance=sign*(tp-entry);risk=sign*(entry-original_sl)
    if distance<=0 or risk<=0 or ask<bid: raise ValueError('Invalid protection geometry')
    if distance + 8 * math.ulp(1.0) * max(entry, original_sl, tp) < risk:
        raise ValueError('Target must be at least 1:1 against the original risk')
    if not state:
        if current_sl!=original_sl:
            return current_sl,dict(unknown_authority=True)
        state=dict(accepted_sl=original_sl,accepted_stage='original',generation=0,target=tp)
    if state.get('unknown_authority'): return current_sl,state
    pending=state.get('pending')
    if pending and current_sl==pending['sl']:
        state.update(accepted_sl=current_sl,accepted_stage=pending['stage'],generation=pending['generation'])
        state.pop('pending',None)
    # Recovery precedes target revision, just as the live integrity pass does.
    if state.get('target')!=tp:
        state.pop('pending',None)
        state['target']=tp
        state['target_revision']=state.get('target_revision',0)+1
    accepted=state['accepted_sl']
    if current_sl!=accepted: return accepted,state
    if state.get('accepted_stage')=='profit' and state.get('generation')==3: return accepted,state
    if state.get('pending'): return state['pending']['sl'],state
    progress=sign*((bid if buy else ask)-entry)
    old_profit=state.get('accepted_stage')=='profit'
    if old_profit or progress>=distance*.5:
        proposed=round_price(entry+sign*distance*.05,tick,buy);stage='profit';generation=3
    elif progress>=distance*.25 and state.get('accepted_stage')=='original':
        proposed=round_price(entry-sign*risk*.25,tick,buy);stage='quarter';generation=0
    else: return accepted,state
    if sign*(proposed-accepted)<=0: return accepted,state
    state['pending']=dict(sl=proposed,stage=stage,generation=generation,target_revision=state.get('target_revision',0))
    return proposed,state


def protection_stop(buy, entry, original_sl, tp, current_sl, bid, ask, tick, origin, state=None):
    return protection_transition(buy,entry,original_sl,tp,current_sl,bid,ask,tick,origin,state)[0]
