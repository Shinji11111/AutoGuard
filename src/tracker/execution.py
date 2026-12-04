"""Causal OHLC research engine with separately configurable historical rules.

Indicator and random proposals are research proxies; this module never sends orders.
OHLC ambiguity: gap fills first, then existing stop, target, partial. Management
uses the bar close and becomes effective next bar. No intrabar path is invented.
"""
import math
import random
from bisect import bisect_left
from collections import Counter
from tradeplan import Rules, levels, size, partial_volume
from discipline import DisciplineRules, evaluate

FRAMES = {'M1':60,'M5':300,'M15':900,'M30':1800,'H1':3600,'H4':14400,'D1':86400,'W1':604800}


def bounded(value, low, high, label, integer=False):
    try: value=float(value)
    except (ValueError,TypeError): raise ValueError(f'{label} must be numeric')
    if not math.isfinite(value) or not low<=value<=high or (integer and value!=int(value)):
        raise ValueError(f'Invalid {label}')
    return int(value) if integer else value


def config(options):
    p=dict(options.get('execution',{}))
    spec=dict(options.get('broker',{}))
    required=('point','tick_size','tick_value','volume_min','volume_max','volume_step','margin_per_lot','currency')
    missing=[k for k in required if k not in spec]
    if missing:raise ValueError('Missing broker inputs: '+', '.join(missing))
    for k in required[:-1]:spec[k]=bounded(spec[k],1e-12,1e15,k)
    if spec['volume_min']>spec['volume_max']:raise ValueError('Invalid broker volume bounds')
    if options.get('spread_units')!='points':raise ValueError('Verify historical spread units and set spread_units=points')
    limits=dict(commission=(0,1e6),reward_r=(.1,100),max_spread_points=(.01,1e9),max_spread_percent=(.01,100),
                slippage_points=(0,1e6),partial_fraction=(.01,.99),trail_atr=(.01,100),
                be_trigger_percent=(0,100),daily_percent=(.01,100))
    defaults=dict(reward_r=2,max_spread_points=50,
                  max_spread_percent=20,
                  slippage_points=0,partial_fraction=.5,trail_atr=2,be_trigger_percent=50,daily_percent=2)
    if 'commission' not in p:raise ValueError('Supply round-trip commission in account currency per lot, including explicit zero')
    for k,(low,high) in limits.items():p[k]=bounded(p.get(k,defaults.get(k)),low,high,k)
    integer_limits=dict(atr_period=(1,500),baseline_bars=(2,1000),pivot=(1,20),zone_lookback=(20,2000),
                        trend_period=(2,1000),trend_seconds=(60,604800),zone_seconds=(60,604800),
                        session_start=(0,23),session_end=(0,24),boundary_hour=(0,23),cooldown_minutes=(0,10080),
                        maximum_streak=(1,1000),news_before=(0,1440),news_after=(0,1440),server_offset_minutes=(-840,840))
    frame_seconds=FRAMES
    selected=options.get('signal_timeframe',options.get('timeframe','M1'))
    base_frame=options.get('timeframe','M1')
    if base_frame not in FRAMES:raise ValueError('Unsupported execution timeframe')
    p['bar_seconds']=FRAMES[base_frame]
    if selected not in frame_seconds and 'zone_seconds' not in p:
        raise ValueError('Supply an explicit M1-D1 structure timeframe for this signal timeframe')
    defaults.update(atr_period=14,baseline_bars=50,pivot=3,zone_lookback=2000,trend_period=200,trend_seconds=max(3600,p['bar_seconds']),
                    zone_seconds=frame_seconds.get(selected,60),session_start=0,session_end=24,boundary_hour=0,cooldown_minutes=30,
                    maximum_streak=3,news_before=30,news_after=15,server_offset_minutes=0)
    for k,(low,high) in integer_limits.items():p[k]=bounded(p.get(k,defaults[k]),low,high,k,True)
    for k in ('require_trend','require_news','news_fail_closed','count_floating','trail_structure',
              'smart_money','liquidity','head_shoulders','role_reversal'):
        value=p.get(k,k in ('require_trend','require_news','news_fail_closed','count_floating',
                           'smart_money','liquidity','head_shoulders','role_reversal'))
        if not isinstance(value,bool):raise ValueError(f'{k} must be boolean')
        p[k]=value
    p['zone_width_atr']=bounded(p.get('zone_width_atr',.25),.001,10,'zone_width_atr')
    p['risk_regime']=p.get('risk_regime','NORMAL')
    if p['risk_regime'] not in ('REDUCED','NORMAL'):raise ValueError('Invalid risk regime')
    for obsolete in ('minimum_r','atr_multiple','buffer_points','risk_percent','low_risk_percent','low_atr_ratio','use_equity'):
        p.pop(obsolete, None)
    if p['trend_seconds']%60 or p['zone_seconds']%60:raise ValueError('Higher timeframes must be multiples of M1')
    for key in ('zone_seconds','trend_seconds'):
        if p[key] < p['bar_seconds'] or p[key] % p['bar_seconds']:
            raise ValueError('Structure/trend timeframe must be a multiple of the saved execution timeframe; use saved M1 data for finer settings')
    if p['zone_lookback']<2*p['pivot']+1:raise ValueError('Insufficient pivot lookback')
    p['exit_mode']=p.get('exit_mode','breakeven')
    if p['exit_mode'] not in ('fixed','breakeven','partial_trail'):raise ValueError('Invalid exit mode')
    spec['gap']=max(bounded(spec.get('stops_points',0),0,1e9,'stops_points'),bounded(spec.get('freeze_points',0),0,1e9,'freeze_points'))*spec['point']
    p['news_currencies']=p.get('news_currencies',spec.get('news_currencies',[]))
    return p,spec


class Context:
    def __init__(self,bars,p,spec):
        self.bars,self.p,self.spec=bars,p,spec
        self.atr=self.rolling_atr(bars,p['atr_period'])
        self.baseline=[];q=p['baseline_bars'];total=0
        for i,x in enumerate(self.atr):
            total+=x or 0
            if i>=q:total-=self.atr[i-q] or 0
            self.baseline.append(total/q if i>=p['atr_period']+q-1 else None)
        self.zone_bars,self.zone_end=self.aggregate(p['zone_seconds'])
        self.zone_atr=self.rolling_atr(self.zone_bars,p['atr_period'])
        self.trend_bars,self.trend_end=self.aggregate(p['trend_seconds'])
        n=p['trend_period'];self.trend=[];last=None
        for i,b in enumerate(self.trend_bars):
            if i==n-1:last=sum(x['close'] for x in self.trend_bars[:n])/n
            elif i>=n:last=b['close']*2/(n+1)+last*(1-2/(n+1))
            self.trend.append(last)
        self.zone_cache={}

    @staticmethod
    def rolling_atr(bars,n):
        out=[];ranges=[];total=0
        for i,b in enumerate(bars):
            r=max(b['high'],bars[i-1]['close'])-min(b['low'],bars[i-1]['close']) if i else 0
            ranges.append(r);total+=r
            if i>=n:total-=ranges[i-n]
            out.append(total/n if i>=n else None)
        return out

    def aggregate(self,seconds):
        base=self.p.get('bar_seconds',60)
        if seconds==base:return self.bars,[b['time']+base for b in self.bars]
        offset=self.p['server_offset_minutes']*60
        out,ends,group,bucket=[],[],[],None
        def emit():
            if len(group)!=seconds//base or group[0]['time']!=bucket or group[-1]['time']+base!=bucket+seconds:return
            out.append(dict(time=bucket,open=group[0]['open'],high=max(b['high'] for b in group),low=min(b['low'] for b in group),close=group[-1]['close'],tick_volume=sum(b.get('tick_volume',0) for b in group)))
            ends.append(bucket+seconds)
        for b in self.bars:
            key=(b['time']+offset)//seconds*seconds-offset
            if key!=bucket:
                if group:emit()
                group=[];bucket=key
            group.append(b)
        if group:emit()
        return out,ends

    def get(self,i):
        import bisect
        time=self.bars[i]['time']
        z=bisect.bisect_right(self.zone_end,time)-1
        t=bisect.bisect_right(self.trend_end,time)-1
        if i<1 or self.atr[i-1] is None or self.baseline[i-1] is None or z<0 or self.zone_atr[z] is None:
            raise ValueError('ATR/zone closed history unavailable')
        if z not in self.zone_cache:
            from structure import build, CONFIRMATION_BARS
            width=max(self.zone_atr[z]*self.p['zone_width_atr'],self.spec['tick_size'])
            candles=self.zone_bars[max(0,z-self.p['zone_lookback']-max(CONFIRMATION_BARS,self.p['pivot']+2,self.p['atr_period']+2,8)+1):z+1]
            self.zone_cache[z]=build(candles,self.zone_atr[z],width,self.p['pivot'],self.p['zone_lookback'],
                                     self.p['smart_money'],self.p['liquidity'],self.p['head_shoulders'],self.p['role_reversal'],
                                     atr_period=self.p['atr_period'])
            # Retain full detection history, but bound memoized snapshots on long replays.
            while len(self.zone_cache)>8:
                del self.zone_cache[next(iter(self.zone_cache))]
        return self.zone_atr[z],self.baseline[i-1],self.zone_cache[z],self.trend[t] if t>=0 else None


def news_check(now,p,archive):
    if not p['require_news']:return True,'News explicitly disabled; no historical news parity'
    currencies=p['news_currencies']
    available=isinstance(archive,dict) and archive.get('time_basis')=='UTC' and archive.get('start',math.inf)<=now-p['news_after']*60 and archive.get('end',-math.inf)>=now+p['news_before']*60 and bool(currencies) and set(currencies)<=set(archive.get('currencies',[]))
    if not available:return not p['news_fail_closed'],'Historical calendar unavailable'
    for event in archive.get('events',[]):
        if event.get('currency') in currencies and event.get('importance')=='high' and now-p['news_after']*60<=event['time']<=now+p['news_before']*60:
            return False,'High-impact event blackout'
    return True,'Historical archive available; no relevant blackout'


def simulate(bars,proposals,start,end,capital,p,spec,context,archive=None):
    """Batch and interactive replay drain exactly the same execution state machine."""
    stream=simulate_steps(bars,proposals,start,end,capital,p,spec,context,archive,emit=False)
    while True:
        try:next(stream)
        except StopIteration as done:return done.value


class _ResearchExecution:
    """Broker assumptions shared by entry, fills, and close-based management."""

    def __init__(self, bars, p, spec, context, archive):
        self.bars, self.p, self.spec = bars, p, spec
        self.context, self.archive = context, archive
        self.slip = p['slippage_points'] * spec['point']
        self.rules = Rules(**{k: p[k] for k in ('reward_r', 'max_spread_points', 'max_spread_percent', 'commission')})
        self.discipline = DisciplineRules(p['daily_percent'], p['boundary_hour'], p['cooldown_minutes'], p['maximum_streak'], p['count_floating'])

    def _entry_plan(self, i, target, spread, cash, deals, trades):
        now = self.bars[i]['time']
        bid = self.bars[i]['open']
        ask = bid + spread
        atr, baseline, (support, resistance), trend = self.context.get(i)
        hour = (now + self.p['server_offset_minutes'] * 60) // 3600 % 24
        a, z = (self.p['session_start'], self.p['session_end'])
        session = a == z or (a <= hour < z if a < z else hour >= a or hour < z)
        if not session:
            raise ValueError('Outside trading session')
        if self.p['require_trend'] and (trend is None or not (bid > trend if target == 1 else ask < trend)):
            raise ValueError('Closed HTF EMA unavailable or misaligned')
        ok, reason = news_check(now, self.p, self.archive)
        if not ok:
            raise ValueError(reason)
        state = evaluate(now + self.p['server_offset_minutes'] * 60, cash, cash, [dict(d, time=d['time'] + self.p['server_offset_minutes'] * 60) for d in deals], [dict(t, close=t['close'] + self.p['server_offset_minutes'] * 60) for t in trades], self.discipline)
        if not state['daily_ok']:
            raise ValueError('Daily loss cap')
        if not state['cooldown_ok']:
            raise ValueError('Cooldown after losing lifecycle')
        if not state['streak_ok']:
            raise ValueError('Consecutive-loss lockout')
        buy = target == 1
        plan = levels(buy, bid, ask, atr, self.spec['point'], self.spec['tick_size'], self.spec['gap'], support, resistance, self.rules)
        plan['entry'] += target * self.slip
        plan['distance'] = target * (plan['entry'] - plan['sl'])
        if target * (plan['tp'] - plan['entry']) <= 0:
            raise ValueError('Slippage crossed submitted target')
        plan.update(sl_distance=plan['distance'], rr=target * (plan['tp'] - plan['entry']) / plan['distance'], spread_percent=spread / plan['distance'] * 100)
        if plan['selected_structural_target'] is not None:
            available = target * (plan['selected_structural_target'] - plan['entry']) / plan['distance']
            plan.update(available_rr=available, opposing_r=available)
        risk_pct = 0.8 if self.p['risk_regime'] == 'REDUCED' else 1.0
        plan = size(plan, cash * risk_pct / 100, self.spec['volume_min'], self.spec['volume_max'], self.spec['volume_step'], cash, self.spec['tick_size'], self.spec['tick_value'], lambda v, e: v * self.spec['margin_per_lot'], self.p['commission'])
        return plan

    def _promote_research_stop(self, pos, quote, i, now):
        """Apply close-based research management for the next bar only."""
        sign = pos['sign']
        candidate = pos['sl']
        progress = sign * (quote - pos['entry'])
        if self.p['exit_mode'] == 'breakeven' and self.p['be_trigger_percent'] > 0 and (progress + abs(pos['tp'] - pos['entry']) * 1e-10 >= abs(pos['tp'] - pos['entry']) * self.p['be_trigger_percent'] / 100):
            candidate = pos['entry'] + sign * abs(pos['tp'] - pos['entry']) * 0.02
        elif self.p['exit_mode'] == 'partial_trail' and pos['partial_done']:
            candidate = quote - sign * self.context.atr[i] * self.p['trail_atr']
            if self.p['trail_structure']:
                _, _, (support, resistance), _ = self.context.get(i + 1) if i + 1 < len(self.bars) else self.context.get(i)
                eligible = [z for z in (support if sign == 1 else resistance) if (z[1] < quote if sign == 1 else z[0] > quote)]
                if eligible:
                    candidate = eligible[-1][0] - self.context.atr[i] if sign == 1 else eligible[0][1] + self.context.atr[i]
        be_candidate = self.p['exit_mode'] == 'breakeven' and candidate != pos['sl']
        rounding = (math.ceil if sign == 1 else math.floor) if be_candidate else math.floor if sign == 1 else math.ceil
        candidate = rounding(candidate / self.spec['tick_size']) * self.spec['tick_size']
        if sign * (candidate - pos['sl']) > 0 and sign * (quote - candidate) > self.spec['gap'] and (sign * (pos['tp'] - quote) > self.spec['gap']):
            pos['sl'] = candidate
            pos['stop_history'].append(dict(time=now + self.p['bar_seconds'], sl=candidate))

    def _process_research_bar(self, pos, spread, i, close, excursion):
        """Resolve stops before targets; management takes effect next bar."""
        b = self.bars[i]
        now = b['time']
        sign = pos['sign']
        low = b['low'] + (spread if sign == -1 else 0)
        high = b['high'] + (spread if sign == -1 else 0)
        excursion(b['open'] + (spread if sign == -1 else 0))
        stopped = low <= pos['sl'] if sign == 1 else high >= pos['sl']
        taken = high >= pos['tp'] if sign == 1 else low <= pos['tp']
        if stopped:
            pos = close(pos['remaining'], pos['sl'], now, 'Stop loss', True)
        elif taken:
            one_r = pos['entry'] + sign * pos['distance']
            if self.p['exit_mode'] == 'partial_trail' and (not pos['partial_done']) and (sign * (pos['tp'] - one_r) > 0):
                partial = partial_volume(pos['lots'], pos['remaining'], self.spec['volume_min'], self.spec['volume_step'], self.p['partial_fraction'])
                pos['partial_done'] = True
                if partial:
                    pos = close(partial, one_r, now, 'Partial at 1R')
                else:
                    pos['partial_skip'] = 'Below minimum close/remainder; trail entire position'
            if pos:
                pos = close(pos['remaining'], pos['tp'], now, 'Take profit', True)
        else:
            excursion(low)
            excursion(high)
            quote = b['close'] + (spread if sign == -1 else 0)
            one_r = pos['entry'] + sign * pos['distance']
            hit = high >= one_r if sign == 1 else low <= one_r
            if self.p['exit_mode'] == 'partial_trail' and hit and (not pos['partial_done']):
                partial = partial_volume(pos['lots'], pos['remaining'], self.spec['volume_min'], self.spec['volume_step'], self.p['partial_fraction'])
                pos['partial_done'] = True
                if partial:
                    pos = close(partial, one_r, now, 'Partial at 1R')
                else:
                    pos['partial_skip'] = 'Below minimum close/remainder; trail entire position'
            if pos:
                self._promote_research_stop(pos, quote, i, now)


def simulate_steps(bars,proposals,start,end,capital,p,spec,context,archive=None,emit=True):
    cash=capital;peak=capital;max_dd=0;pos=None;trades=[];deals=[];curve=[];blocked=Counter();attempts=0
    factor=spec['tick_value']/spec['tick_size'];slip=p['slippage_points']*spec['point']
    engine=_ResearchExecution(bars,p,spec,context,archive)

    def snapshot(i,phase,equity):
        from copy import deepcopy
        b=dict(bars[i])
        if phase=='open':
            b.update(high=b['open'],low=b['open'],close=b['open'],tick_volume=0,real_volume=0)
        return dict(index=i,phase=phase,bar=b,cash=cash,equity=equity,
                    open_position=deepcopy(pos),journal=deepcopy(trades[-200:]),trades=len(trades),blocked=dict(blocked))

    def excursion(price):
        d=pos['sign']*(price-pos['entry']);pos['mae_price']=max(pos['mae_price'],-d);pos['mfe_price']=max(pos['mfe_price'],d)

    def close(volume,price,ts,reason,final=False):
        nonlocal cash,pos
        price-=pos['sign']*slip
        excursion(price)
        net=pos['sign']*(price-pos['entry'])*factor*volume-p['commission']*volume/2
        cash+=net;pos['net']+=net;pos['remaining']=round(pos['remaining']-volume,10)
        deals.append(dict(time=ts,net=net))
        pos['exits'].append(dict(time=ts,price=price,volume=volume,net=net,reason=reason))
        if final or pos['remaining']<spec['volume_min']-1e-8:
            pos.update(close=ts,exit_time=ts,exit=price,exit_reason=reason,reason=reason,
                       mae_money=pos['mae_price']*factor*pos['lots'],mfe_money=pos['mfe_price']*factor*pos['lots'])
            pos['mae_r']=pos['mae_money']/pos['risk'];pos['mfe_r']=pos['mfe_money']/pos['risk'];pos['r']=pos['net']/pos['risk']
            trades.append(pos);pos=None
        return pos

    for i in range(start,end):
        b=bars[i];now=b['time'];spread=b.get('spread')
        if spread is None:
            blocked['Historical spread missing']+=1
            if pos:raise ValueError('Historical spread missing during an open lifecycle; simulation aborted')
            if emit:yield snapshot(i,'open',cash)
            curve.append([now,cash])
            if emit:yield snapshot(i,'close',cash)
            continue
        spread=spread*spec['point'];bid=b['open'];ask=bid+spread
        gap_exit=False
        if pos:
            quote=bid if pos['sign']==1 else ask
            stop_gap=quote<=pos['sl'] if pos['sign']==1 else quote>=pos['sl']
            take_gap=quote>=pos['tp'] if pos['sign']==1 else quote<=pos['tp']
            if stop_gap or take_gap:
                close(pos['remaining'],quote,now,'Stop loss (gap)' if stop_gap else 'Take profit (gap)',True);gap_exit=True
        target=proposals[i-1]
        if not pos and target and not gap_exit and cash>0:
            attempts+=1
            try:
                plan=engine._entry_plan(i,target,spread,cash,deals,trades)
                buy=target==1
                fee=p['commission']*plan['lots']/2;cash-=fee;deals.append(dict(time=now,net=-fee))
                pos=dict(plan,entry_time=now,open=now,side='Long' if buy else 'Short',sign=target,
                         remaining=plan['lots'],original_sl=plan['sl'],original_tp=plan['tp'],initial_risk=plan['risk'],
                         stop_history=[dict(time=now,sl=plan['sl'])],
                         risk_distance=plan['distance'],balance_at_entry=cash+fee,net=-fee,exits=[],partial_done=False,
                         exit_mode=p['exit_mode'],mae_price=0.,mfe_price=0.,excursion_source=f'{p.get("bar_seconds",60)}-second OHLC estimate; exit candle path truncated at assumed first fill')
            except ValueError as e:blocked[str(e)]+=1
        # Suspend BEFORE inspecting this candle's high/low/close. Only its open
        # and prior completed history may affect an entry shown in this frame.
        marked=cash+(pos['sign']*((bid if pos['sign']==1 else ask)-pos['entry'])*factor*pos['remaining'] if pos else 0)
        if emit:yield snapshot(i,'open',marked)
        if pos:
            engine._process_research_bar(pos,spread,i,close,excursion)
        equity=cash+(pos['sign']*((b['close']+(spread if pos['sign']==-1 else 0))-pos['entry'])*factor*pos['remaining'] if pos else 0)
        peak=max(peak,equity);max_dd=max(max_dd,(peak-equity)/peak*100 if peak>0 else 0)
        curve.append([now,equity])
        if emit:yield snapshot(i,'close',equity)
    if pos:
        b=bars[end-1];close(pos['remaining'],b['close']+(b['spread']*spec['point'] if pos['sign']==-1 else 0),b['time'],'Window end',True)
        curve[-1][1]=cash
        max_dd=max(max_dd,(peak-cash)/peak*100 if peak>0 else 0)
    profit=sum(max(0,t['net']) for t in trades);loss=-sum(min(0,t['net']) for t in trades)
    streak=maximum=0
    for t in trades:streak=streak+1 if t['net']<0 else 0;maximum=max(maximum,streak)
    rs=[t['r'] for t in trades]
    return dict(net=cash-capital,return_pct=(cash/capital-1)*100,max_dd_pct=max_dd,trades=len(trades),
                win_rate=100*sum(t['net']>0 for t in trades)/len(trades) if trades else 0,
                profit_factor=profit/loss if loss else None,expectancy_r=sum(rs)/len(rs) if rs else None,
                loss_streak=maximum,mae_r=sum(t['mae_r'] for t in trades)/len(trades) if trades else None,
                mfe_r=sum(t['mfe_r'] for t in trades)/len(trades) if trades else None,
                curve=curve,journal=trades,blocked=dict(blocked),entry_attempts=attempts,bankrupt=cash<=0,
                benchmark_pct=(bars[end-1]['close']/bars[start]['open']-1)*100,
                benchmark_curve=[[b['time'],capital*b['close']/bars[start]['open']] for b in bars[start:end]])


def summary(result):return {k:v for k,v in result.items() if k not in ('curve','journal','benchmark_curve')}


def validate_candles(bars,frame,role='execution'):
    if frame not in FRAMES:raise ValueError(f'Unsupported {role} timeframe')
    seconds=FRAMES[frame]
    if len(bars)<100:raise ValueError(f'At least 100 saved {role} candles required')
    if any(b['time']%60 for b in bars) or any(b['time']-a['time']<seconds or (b['time']-a['time'])%seconds for a,b in zip(bars,bars[1:])):
        raise ValueError(f'Candles must be ordered and aligned to their saved timeframe ({role} timeframe)')
    if not any(b['time']-a['time']==seconds for a,b in zip(bars,bars[1:])):
        raise ValueError(f'Saved timeframe does not match candle spacing ({role} timeframe)')


def run(bars,options,signal_fn,candidates):
    frame=options.get('timeframe','M1')
    validate_candles(bars,frame)
    seconds=FRAMES[frame]
    p,spec=config(options);capital=bounded(options.get('capital',10000),.01,1e12,'capital')
    trials=bounded(options.get('random_trials',20),2,100,'random_trials',True)
    windows=bounded(options.get('walk_windows',3),2,10,'walk_windows',True)
    seed=bounded(options.get('seed',42),0,2**32-1,'seed',True)
    context=Context(bars,p,spec);configs=candidates() if options.get('automatic') else [{k:v for k,v in options.items() if k!='_signal_bars'}]
    if options.get('automatic') and options.get('indicators'):
        configs=[dict(c,indicators=[c]+[x for x in options['indicators'][1:] if x['indicator']!=c['indicator']],combine=options.get('combine','all')) for c in configs]
        for c in configs:
            if len(c['indicators'])<2:c.pop('indicators')
    archive=options.get('calendar_archive');direction=options.get('direction','both')
    if direction not in ('both','long','short'):raise ValueError('Invalid direction')
    signal_bars=options.get('_signal_bars',bars)
    signal_frame=options.get('signal_timeframe',frame)
    frames=FRAMES
    validate_candles(signal_bars,signal_frame,'signal')
    skipped=[]
    if options.get('automatic'):
        available={key:any(b.get(key,0)>0 for b in signal_bars) for key in ('tick_volume','real_volume')}
        def missing_volume(c):
            return any(part.get('indicator')=='vwap' and
                       part.get('volume_source','tick_volume') in available and
                       not available[part.get('volume_source','tick_volume')]
                       for part in (c.get('indicators') or [c]))
        skipped=[c for c in configs if missing_volume(c)]
        configs=[c for c in configs if not missing_volume(c)]
    if not configs:raise ValueError('No testable candidates remain; selected VWAP volume source is unavailable.' if skipped else 'No strategy candidates supplied.')
    times=[b['time'] for b in bars]
    # Closed selected candles produce one proposal at the next available open.
    slots=[bisect_left(times,b['time']+frames[signal_frame])-1 for b in signal_bars]
    valid_slots=sorted(set(j for j in slots if 0<=j<len(bars)-1))
    signals=[];overlays=[];display_signals=[]
    for c in configs:
        sig,ov=signal_fn(signal_bars,c)
        sig=[max(0,x) for x in sig] if direction=='long' else [min(0,x) for x in sig] if direction=='short' else sig
        mapped=[0]*len(bars)
        for j,value in zip(slots,sig):
            if 0<=j<len(bars)-1:mapped[j]=value
        signals.append(mapped);overlays.append(ov);display_signals.append(sig)
    train_end=max(p['atr_period']+p['baseline_bars']+1,len(bars)//2)
    width=(len(bars)-train_end)//windows
    if width<10:raise ValueError('Not enough bars for chronological walk-forward windows')
    walks=[];first_rankings=None
    from lab_analytics import diagnostics, validation_summary
    stress=options.get('cost_stress',True)
    if not isinstance(stress,bool):raise ValueError('cost_stress must be boolean')
    for w in range(windows):
        split=train_end+w*width;end=len(bars) if w==windows-1 else split+width
        results=[simulate(bars,sig,1,split,capital,p,spec,context,archive) for sig in signals]
        order=sorted(range(len(configs)),key=lambda j:(results[j]['trades']>=3,results[j]['return_pct']-results[j]['max_dd_pct']),reverse=True)
        chosen=order[0]
        validation=simulate(bars,signals[chosen],split,end,capital,p,spec,context,archive)
        if first_rankings is None:
            first_rankings=[dict(parameters=configs[j],training=summary(results[j]),validation=summary(simulate(bars,signals[j],split,end,capital,p,spec,context,archive))) for j in order]
            selected=chosen;first_validation=validation
        baselines=[]
        proposals=signals[chosen][split-1:end-1]
        eligible=[j for j in valid_slots if split-1<=j<end-1]
        for trial in range(trials):
            shuffled=[signals[chosen][j] for j in eligible];random.Random(seed+w*1000+trial).shuffle(shuffled)
            sig=[0]*len(bars)
            for j,value in zip(eligible,shuffled):sig[j]=value
            baselines.append(summary(simulate(bars,sig,split,end,capital,p,spec,context,archive)))
        modes={mode:summary(simulate(bars,signals[chosen],split,end,capital,dict(p,exit_mode=mode),spec,context,archive)) for mode in ('breakeven','partial_trail')}
        stress_result=summary(simulate(bars,signals[chosen],split,end,capital,
            dict(p,commission=p['commission']*2,slippage_points=p['slippage_points']*2+1),spec,context,archive)) if stress else None
        ordered=sorted(x['net'] for x in baselines)
        walks.append(dict(train_start=bars[1]['time'],train_end=bars[split-1]['time'],test_start=bars[split]['time'],test_end=bars[end-1]['time'],
                          selected=configs[chosen],out_of_sample=summary(validation),random_trials=baselines,
                          random_distribution=dict(min=ordered[0],median=ordered[len(ordered)//2],max=ordered[-1]),exit_comparison=modes,
                          cost_stress=stress_result,
                          random_percentile=100*sum(x['net']<validation['net'] for x in baselines)/len(baselines),
                          proposal_count=sum(s!=0 for s in proposals),buy_proposals=proposals.count(1),sell_proposals=proposals.count(-1)))
    full=simulate(bars,signals[selected],1,len(bars),capital,p,spec,context,archive)
    warnings=['Research entry proposals are proxies for manual decisions; live entries remain manual.',
              'Research uses an ATR/structure stop, opposition-capped targets and historical discipline/exit rules. It does not reproduce current live manual SL, daily-slot or 25%/50% protection rules.',
              'Static account-currency tick value and margin snapshot: historical conversion/leverage changes are not reproduced.',
              f'Historical spread is points × symbol point and held constant within each {frame} candle; variable ticks unavailable.',
              'Gaps fill at next liquidation-side open; OHLC stop precedes target and partial; trailing/BE effective next bar.',
              'Swap is not simulated. Slippage is a constant adverse points assumption; live fills and liquidity can differ.',
              'Fixed server UTC offset; historical broker DST transitions require separately aligned data.',
              'Random proposals preserve proposal count and direction counts; actual fills differ under identical protections.',
              'Full-history and first-window rankings are exploratory; only untouched chronological window results are out-of-sample.',
              'Missing candles are gaps, never interpolated. First post-gap indicators use only observed closed bars.']
    if frame!='M1':warnings.insert(0,f'Saved {frame} OHLC execution: no matching saved M1 coverage. Intrabar prices are unknown; stop-first fills and close-only management are coarse estimates, not M1 results.')
    if skipped:warnings.append('Session VWAP candidates skipped because their selected volume source is unavailable (including confirmation indicators).')
    warnings.append('Cost stress reruns each training-selected setup at 2× commission and (2× slippage + 1 point). Spread, swap and liquidity shocks are not modelled.')
    warnings.append(f'Indicators use closed {signal_frame} candles; one proposal per candle after close. Structure and stop ATR use {p["zone_seconds"]}-second completed candles; fills and management use {frame}.')
    warnings.append(f'Structure scans up to {p["zone_lookback"]} closed candles plus confirmation context (50 by default); partial history is used during warmup. Default pivot, confirmed role reversal, MarketMap reaction zones, SMC, liquidity and H&S settings mirror the EA; custom EA settings require separate parity checks.')
    warnings.append('Historical news uses supplied UTC archive with explicit coverage; archive completeness is user asserted.' if archive else 'Historical calendar data missing: no news parity; required filter fails closed unless explicitly disabled/overridden.')
    stride=max(1,len(signal_bars)//600);indexes=list(range(0,len(signal_bars),stride))
    if indexes[-1]!=len(signal_bars)-1:indexes.append(len(signal_bars)-1)
    return dict(rankings=first_rankings,selected=configs[selected],full=full,validation=first_validation,walk_forward=walks,
                diagnostics=diagnostics(full,capital),validation_summary=validation_summary(walks),
                tested=len(configs),split_time=bars[train_end]['time'],completed_at=__import__('time').time(),
                price=[[signal_bars[i]['time'],signal_bars[i]['close']] for i in indexes],overlays=[dict(o,values=[o['values'][i] for i in indexes]) for o in overlays[selected]],
                replay=dict(bars=signal_bars,signals=display_signals[selected],overlays=overlays[selected],journal=full['journal']),
                risk=dict(basis='final ATR/structure stop plus commission',initial_balance=capital),execution=p,broker=spec,
                warnings=warnings,signal_timeframe=signal_frame,execution_timeframe=frame,execution_model='autoguard',missing_minutes=sum(max(0,(b['time']-a['time']-seconds)//60) for a,b in zip(bars,bars[1:])))
