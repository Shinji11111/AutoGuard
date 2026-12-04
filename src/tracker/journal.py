"""Additive journal schema; unknown legacy values stay unknown."""
import csv
import math
from pathlib import Path

FIELDS=('schema','id','symbol','open','setup','confidence','followed_plan','plan_source',
        'original_entry','original_stop','original_target','initial_risk','risk_distance',
        'initial_volume','entry_spread','commission_per_lot','exit_mode')
NUMERIC=set(FIELDS)-{'symbol','setup','plan_source'}
EXCURSIONS=('mae_price','mfe_price','mae_money','mfe_money','mae_r','mfe_r','excursion_source','partial_state')


def migrate(record):
    r=dict(record)
    for k in FIELDS+EXCURSIONS:
        r.setdefault(k,None)
    r['schema']=4
    r.setdefault('exit_reason',r.get('reason'))
    return r


def read_ea(folder, login, pid, server):
    if not isinstance(server, str) or not server:
        return {}
    try:
        login, pid = int(login), int(pid)
    except (TypeError, ValueError, OverflowError):
        return {}
    if login <= 0 or pid <= 0:
        return {}
    root=Path(folder)
    out={}
    # Match MQL's uint FNV-1a over UTF-16 code units, including non-ASCII servers.
    hashed=2166136261
    encoded=server.encode('utf-16-le')
    for i in range(0,len(encoded),2):
        hashed=((hashed ^ int.from_bytes(encoded[i:i+2],'little'))*16777619)&0xffffffff
    stem=f'AG4.{int(login)}.{hashed}.{int(pid)}'
    try:
        with (root/f'{stem}.plan.csv').open(encoding='utf-8',newline='') as f:
            row=next(csv.reader(f))
        if len(row)!=len(FIELDS)+2 or row[-2]!=str(login) or row[-1]!=server: return {}
        out={k:float(v) if k in NUMERIC else v for k,v in zip(FIELDS,row)}
        if any(not math.isfinite(v) for v in out.values() if isinstance(v,float)): return {}
        if out['id']!=pid or out['initial_risk']<=0 or out['risk_distance']<=0:return {}
        out['followed_plan']=bool(out['followed_plan'])
        import re
        stamp=re.search(r'(?:^|; )rules=([^; ]+)',out['plan_source'])
        out['rules_version']=stamp.group(1) if stamp else None
        out['exit_mode']={0: 'breakeven', 1: 'trail', 2: 'protected_25_50'}.get(out['exit_mode'], 'unknown')
        with (root/f'{stem}.excursion.csv').open(encoding='utf-8',newline='') as f:
            row=next(csv.reader(f))
        if len(row)==len(EXCURSIONS):
            excursions={k:v if k=='excursion_source' else float(v) for k,v in zip(EXCURSIONS,row)}
            if all(math.isfinite(v) and v >= 0 for v in excursions.values() if isinstance(v,float)):
                out.update(excursions)
    except (OSError,ValueError,TypeError,StopIteration): pass
    return out


def annotate(values):
    setup=str(values.get('setup','Unclassified')).strip()
    confidence=int(values.get('confidence',0))
    followed=values.get('followed_plan')
    if not 1<=len(setup)<=80 or confidence not in range(6) or followed not in (True,False,None):
        raise ValueError('Setup: 1–80 characters; confidence: 0–5; adherence: true/false/null')
    return dict(setup=setup,confidence=confidence,followed_plan=followed)


def reconstruct_ticks(trade,ticks,profit):
    """Observed liquidation-side ticks; report coverage without claiming gap-free history."""
    entry=trade.get('original_entry') or trade.get('entry');volume=trade.get('initial_volume') or trade.get('vol')
    if not entry or not volume or not ticks:return {}
    side='bid' if trade['side']=='buy' else 'ask';sign=1 if side=='bid' else -1
    samples=sorted((t.get('time_msc',t['time']*1000),t[side]) for t in ticks
                   if trade['open']*1000<=t.get('time_msc',t['time']*1000)<=trade['close']*1000
                   and math.isfinite(t[side]) and t[side]>0)
    if not samples:return {}
    extremes=[entry,trade['exit']]+[price for _,price in samples]
    changes=[sign*(price-entry) for price in extremes]
    mae,mfe=max(0,-min(changes)),max(0,max(changes))
    adverse=profit(volume,entry,entry-sign*mae);favourable=profit(volume,entry,entry+sign*mfe)
    risk=trade.get('initial_risk') or trade.get('risk')
    duration=max(1,(trade['close']-trade['open'])*1000)
    return dict(mae_price=mae,mfe_price=mfe,mae_money=abs(adverse) if adverse is not None else None,
                mfe_money=favourable,mae_r=abs(adverse)/risk if risk and adverse is not None else None,
                mfe_r=favourable/risk if risk and favourable is not None else None,
                excursion_tick_count=len(samples),excursion_coverage=(samples[-1][0]-samples[0][0])/duration,
                excursion_max_gap_ms=max([b[0]-a[0] for a,b in zip(samples,samples[1:])] or [0]),
                excursion_source='Broker '+side+' ticks returned; coverage is observed span, not proof of gap-free history; boundary seconds uncertain; original volume, before fees')


def reconstruct(trade,bars,point,profit):
    """M1 estimate uses full interior bars only, plus known entry/exit fills.

    Partial boundary candles are excluded: their highs/lows may occur outside the
    lifecycle. Original volume is hypothetical exposure for money/R excursions,
    never a claim about intrabar path or the actual position after partial exits.
    """
    entry=trade.get('original_entry') or trade.get('entry')
    volume=trade.get('initial_volume') or trade.get('vol')
    risk=trade.get('initial_risk') or trade.get('risk')
    if not entry or not volume: return {'excursion_source':'unavailable: original entry/volume missing'}
    buy=trade['side']=='buy'
    interior=[b for b in bars if b['time']>trade['open'] and b['time']+60<=trade['close']]
    if not interior:return {'excursion_source':'unavailable: no complete interior M1 bars'}
    if not buy and any(b.get('spread') is None for b in interior):
        return {'excursion_source':'unavailable: historical Ask spread missing'}
    extremes=[entry,trade['exit']]+[f['price'] for f in trade.get('fills',[])]
    for b in interior:
        spread=0 if buy else b['spread']*point
        extremes.extend((b['low']+spread,b['high']+spread))
    d=[(1 if buy else -1)*(x-entry) for x in extremes]
    mae,mfe=max(0,-min(d)),max(0,max(d))
    adverse=profit(volume,entry,entry+(-1 if buy else 1)*mae)
    favourable=profit(volume,entry,entry+(1 if buy else -1)*mfe)
    missing=sum(max(0,int((b['time']-a['time'])/60)-1) for a,b in zip(interior,interior[1:]))
    return dict(mae_price=mae,mfe_price=mfe,mae_money=abs(adverse) if adverse is not None else None,
                mfe_money=favourable,mae_r=abs(adverse)/risk if risk and adverse is not None else None,
                mfe_r=favourable/risk if risk and favourable is not None else None,
                excursion_source=f'M1 estimate; boundary candle extremes excluded; {missing} missing interior minutes; original volume; price P&L before fees',
                missing_excursion_minutes=missing)


def setups(trades):
    buckets={}
    for t in trades:buckets.setdefault(t.get('setup') or 'Unclassified',[]).append(t)
    out=[]
    for setup,ts in sorted(buckets.items()):
        r=[t['net']/(t.get('initial_risk') or t.get('risk')) for t in ts if (t.get('initial_risk') or t.get('risk') or 0)>0]
        adherence=[t['followed_plan'] for t in ts if t.get('followed_plan') is not None]
        out.append(dict(setup=setup,n=len(ts),r_samples=len(r),expectancy_r=sum(r)/len(r) if r else None,
                        win_rate=100*sum(t['net']>0 for t in ts)/len(ts),
                        adherence_samples=len(adherence),adherence_percent=100*sum(adherence)/len(adherence) if adherence else None))
    return out


def review(t):
    """Explain recorded execution; never invent a signal or a market cause."""
    def number(key):
        v=t.get(key)
        return v if isinstance(v,(int,float)) and math.isfinite(v) else None
    def fmt(v):
        return f'{v:,.2f}' if v is not None else 'not recorded'
    def pricefmt(v):
        return f'{v:,.5f}'.rstrip('0').rstrip('.') if v is not None else 'not recorded'
    net=number('net') or 0
    risk=number('initial_risk')
    risk_source='original'
    if not risk or risk<=0:
        risk=number('risk'); risk_source='observed'
    if t.get('lifecycle_warning'): risk=None
    result_r=net/risk if risk and risk>0 else None
    reason=t.get('exit_reason') or t.get('reason') or 'unknown'
    setup=t.get('setup') or 'Unclassified'
    side='Long' if t.get('side')=='buy' else 'Short' if t.get('side')=='sell' else 'Direction unrecorded'
    entry=number('original_entry') or number('entry')
    exit_price=number('exit')
    hold=(number('close') or 0)-(number('open') or 0)
    overview=f"{side} {t.get('symbol','')} at {pricefmt(entry)}, closed at {pricefmt(exit_price)}"
    if hold>=0 and t.get('open') is not None and t.get('close') is not None:
        overview+=f' after {hold/60:.1f} minutes'
    overview+=f". Net {'profit' if net>0 else 'loss' if net<0 else 'result'} {fmt(net)} in account currency"
    if result_r is not None: overview+=f' ({result_r:+.2f}R against {risk_source} risk)'
    overview+=f'. Exit: {reason}. '
    overview+=f'Recorded setup: {setup}.' if setup!='Unclassified' else 'The entry thesis was not recorded.'
    evidence=[]; next_steps=[]; limits=[]
    stop, target = number('original_stop'), number('original_target')
    original_entry = number('original_entry')
    if original_entry and stop and target and t.get('side') in ('buy','sell'):
        sign = 1 if t['side']=='buy' else -1
        distance, reward = sign*(original_entry-stop), sign*(target-original_entry)
        if distance > 0 and reward > 0:
            original_rr = reward/distance
            evidence.append(f'The recorded original SL/TP geometry offered {original_rr:.2f}R before commission and swap.')
            if original_rr+1e-10 < 2:
                next_steps.append('The recorded plan is below the current 2R manual-entry minimum. A profitable exit does not validate that geometry; review entry timing and the nearest opposing zone rather than shortening the invalidation stop or pushing TP through an obstacle.')
        else:
            limits.append('Recorded original SL/TP are not on the expected risk and reward sides; planned R cannot be verified.')
    costs=t.get('costs') or {}
    costs_known=all(isinstance(costs.get(k),(int,float)) and math.isfinite(costs[k]) for k in ('commission','swap','fee'))
    total_costs=sum(costs[k] for k in ('commission','swap','fee')) if costs_known else 0
    before_costs=net-total_costs
    if t.get('lifecycle_warning'):
        evidence.append(t['lifecycle_warning']+'. Individual entry/exit attribution needs the deal sequence.')
    elif net<0:
        if costs_known and before_costs>=0:
            evidence.append(f'The position made {fmt(before_costs)} before fees, but {fmt(-total_costs)} of net charges turned it into a loss.')
            next_steps.append('Before the next entry, compare the planned reward with spread, commission and holding costs; require room for a positive net reward.')
        elif reason=='SL':
            evidence.append('The broker recorded a stop-loss exit. The stop ended the trade at a net loss; that alone does not prove the entry was poor or the stop too tight.')
            next_steps.append('Replay the entry and stop against the recorded setup and nearby structure. Check whether the original invalidation was reached before changing stop placement.')
        elif reason=='stop-out':
            evidence.append('The broker recorded a margin stop-out, so available margin could not sustain the position.')
            next_steps.append('Review position exposure and free-margin headroom before taking another trade; reduce exposure if the margin buffer was insufficient.')
        else:
            evidence.append(f'The trade closed through {reason} with a negative net result. The execution record does not identify the market event or decision that caused the loss.')
            next_steps.append('Compare the exit with the original invalidation rule and record why you closed. Review entry timing before changing the strategy.')
    elif net>0:
        if reason=='TP':
            evidence.append('The broker recorded a take-profit exit and the trade retained a profit after costs. This supports successful target execution.')
        elif reason=='SL':
            evidence.append('The stop-loss exit retained a net profit. This is consistent with a stop moved into profit; the stop-change history is needed to confirm how it was managed.')
        else:
            evidence.append(f'The {reason} exit retained a profit after costs. Price movement and the realized exit produced a positive net result.')
        if t.get('followed_plan') is True:
            evidence.append('Your review says the plan was followed: disciplined execution plus a positive result is the recorded strength of this trade.')
        elif t.get('followed_plan') is False:
            evidence.append('Your review says the plan was not followed. A winning outcome does not validate that deviation.')
        else:
            evidence.append('Plan adherence is unreviewed, so profitability alone cannot establish that this was a good setup.')
        next_steps.append('Keep the recorded entry, target and management rules as a comparison case; evaluate the same setup across multiple trades before increasing risk.')
    else:
        evidence.append('The trade finished flat after costs; there is no net win or loss to attribute.')
        next_steps.append('Review whether the flat exit followed the invalidation or protection rule, and record the reason for exiting.')
    if entry and exit_price is not None and t.get('side') in ('buy','sell') and not t.get('lifecycle_warning'):
        move=(exit_price-entry)*(1 if t['side']=='buy' else -1)
        evidence.append(f"The volume-weighted exit was {pricefmt(abs(move))} price units {'in favor of' if move>=0 else 'against'} the {side.lower()} entry ({abs(move)/entry*100:.2f}% of entry price). Partial fills and costs can make net P&L differ from this price comparison.")
    if costs_known:
        evidence.append(f"Net result includes commission {fmt(costs['commission'])}, swap {fmt(costs['swap'])} and fees {fmt(costs['fee'])} in account currency.")
    mfe=number('mfe_r'); mae=number('mae_r')
    source=t.get('excursion_source') or ''
    reliable=bool(source) and not t.get('lifecycle_warning') and not t.get('missing_excursion_minutes') and 'unavailable' not in source
    if mfe is not None or mae is not None:
        evidence.append(f"Recorded excursion: up to {fmt(mfe)}R favorable and {fmt(mae)}R adverse. These are {'candle estimates' if 'estimate' in source else 'sampled observations'}, not a complete price path.")
    if net<0 and mfe is not None and mfe>=1 and reliable:
        next_steps.append('Price showed at least 1R of favorable excursion before the loss. Replay the sequence to test whether your planned protection trigger was reached; do not assume a tighter stop would have worked.')
    elif net>0 and result_r is not None and mfe is not None and mfe>max(1,result_r*2) and reliable:
        next_steps.append('The recorded favorable excursion exceeded the realized R substantially. Compare the exit with your target/trailing rules across similar trades to assess how much profit was retained.')
    if t.get('followed_plan') is False:
        next_steps.append('Write down the exact plan deviation and one rule to prevent repeating it on the next trade.')
    if setup=='Unclassified': next_steps.append('Name the setup and entry confirmation in the review so future trades can be compared fairly.')
    if any(t.get(k) is None for k in ('original_entry','original_stop','original_target')):
        limits.append('Original entry/SL/TP context is incomplete; the entry rationale, stop quality and planned target cannot be verified.')
    if risk_source=='observed' and result_r is not None:
        limits.append('R uses observed risk, which may differ from the original entry risk.')
    if not reliable: limits.append('Excursion data is incomplete or the lifecycle is aggregated; replay is required before drawing management conclusions.')
    limits.append('Broker fills explain the realized result, but do not establish the market cause or predict the next trade.')
    return dict(outcome='win' if net>0 else 'loss' if net<0 else 'flat',overview=overview,
                explanation=evidence,next_steps=next_steps,limitations=limits)
