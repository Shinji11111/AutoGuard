"""Read-only indicator research. Standard library only; never submits orders."""
import csv
import news_calibration
import news_intelligence
import news_context
import hashlib
import io
import json
import logging
import math
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone, timedelta

TIMEFRAMES = ('M1', 'M5', 'M15', 'M30', 'H1', 'H4', 'D1', 'W1')
MAX_BARS = 600000
YEAR_SECONDS = 365 * 86400
FRAME_SECONDS = dict(zip(TIMEFRAMES, (60, 300, 900, 1800, 3600, 14400, 86400, 604800)))
FIELDS = ('time', 'open', 'high', 'low', 'close', 'tick_volume', 'spread', 'real_volume')


def number(value, low, high, label, integer=False):
    try:
        n = float(value)
    except (ValueError, TypeError):
        raise ValueError('%s must be a number' % label)
    if not math.isfinite(n) or not low <= n <= high or (integer and n != int(n)):
        raise ValueError('%s must be between %s and %s%s' % (label, low, high, ' (integer)' if integer else ''))
    return int(n) if integer else n


def normalize(rows):
    if not 100 <= len(rows) <= MAX_BARS:
        raise ValueError('Load between 100 and 600,000 candles.')
    out = []
    for row in rows:
        t = row.get('time', '')
        try:
            t = float(t)
        except (ValueError, TypeError):
            d = datetime.fromisoformat(str(t).replace('Z', '+00:00'))
            t = d.replace(tzinfo=timezone.utc).timestamp() if d.tzinfo is None else d.timestamp()
        b = {'time': number(t, 1, 32503680000, 'Timestamp', True)}
        for k in FIELDS[1:]:
            b[k] = None if k=='spread' and row.get(k) in (None,'') else number(row.get(k) or 0, 0, 1e15, k)
        if min(b[k] for k in ('open', 'high', 'low', 'close')) <= 0:
            raise ValueError('OHLC prices must be positive.')
        if b['high'] < max(b['open'], b['close'], b['low']) or b['low'] > min(b['open'], b['close']):
            raise ValueError('Invalid OHLC candle range.')
        out.append(b)
    out.sort(key=lambda b: b['time'])
    if len({b['time'] for b in out}) != len(out):
        raise ValueError('Duplicate candle timestamps. Export a single symbol and timeframe.')
    return out


def parse_csv(content):
    if len(content) > 80_000_000:
        raise ValueError('CSV exceeds 80 MB.')
    content = content.lstrip('\ufeff')
    try:
        dialect = csv.Sniffer().sniff(content[:4096], delimiters=',;\t')
    except csv.Error:
        dialect = csv.excel
    rows = []
    for raw in csv.DictReader(io.StringIO(content), dialect=dialect):
        row = {k.strip().strip('<>').lower(): v for k, v in raw.items() if k}
        if 'date' in row:
            row['time'] = row['date'].replace('.', '-') + 'T' + (row.get('time') or '00:00:00')
        if 'tickvol' in row:
            row['tick_volume'] = row['tickvol']
        if 'vol' in row:
            row['real_volume'] = row['vol']
        rows.append(row)
        if len(rows) > MAX_BARS:
            raise ValueError('CSV exceeds 600,000 candles.')
    return normalize(rows)


def sma(v, n):
    out, total = [None] * len(v), 0
    for i, x in enumerate(v):
        total += x
        if i >= n:
            total -= v[i-n]
        if i >= n-1:
            out[i] = total/n
    return out


def ema(v, n):
    out = [None] * len(v)
    if len(v) < n:
        return out
    out[n-1] = sum(v[:n])/n
    alpha = 2/(n+1)
    for i in range(n, len(v)):
        out[i] = alpha*v[i] + (1-alpha)*out[i-1]
    return out


def signals(bars, p):
    if p.get('indicators'):
        parts = p['indicators']
        if not isinstance(parts, list) or not 2 <= len(parts) <= 5 or any(not isinstance(x, dict) or x.get('indicators') for x in parts):
            raise ValueError('Combine between two and five individual indicators.')
        mode = p.get('combine', 'all')
        if mode not in ('all', 'majority'): raise ValueError('Invalid combination rule.')
        calculated = [signals(bars, x) for x in parts]
        merged = []
        for votes in zip(*(x[0] for x in calculated)):
            threshold = len(parts) if mode == 'all' else len(parts)//2+1
            merged.append(1 if votes.count(1) >= threshold else -1 if votes.count(-1) >= threshold else 0)
        return merged, [dict(x, label=parts[i].get('indicator','ema').upper()+' · '+x['label']) for i, (_, overlay) in enumerate(calculated) for x in overlay]
    kind = p.get('indicator', 'ema')
    v = [b['close'] for b in bars]
    out, overlays = [0]*len(v), []
    if kind in ('donchian', 'momentum', 'stochastic', 'zscore', 'vwap'):
        from research_indicators import calculate
        return calculate(bars, p, number, sma)
    if kind in ('sma', 'ema', 'macd'):
        fast = number(p.get('fast', 12), 2, 100, 'Fast period', True)
        slow = number(p.get('slow', 26), 3, 250, 'Slow period', True)
        if fast >= slow:
            raise ValueError('Fast period must be smaller than slow period.')
        a, b = (sma if kind == 'sma' else ema)(v, fast), (sma if kind == 'sma' else ema)(v, slow)
        if kind == 'macd':
            n = number(p.get('signal', 9), 2, 50, 'Signal period', True)
            diff = [a[i]-b[i] for i in range(slow-1, len(v))]
            sig = ema(diff, n)
            for j, x in enumerate(sig):
                if x is not None:
                    out[j+slow-1] = 1 if diff[j] > x else -1 if diff[j] < x else 0
        else:
            for i in range(slow-1, len(v)):
                out[i] = 1 if a[i] > b[i] else -1 if a[i] < b[i] else 0
        overlays = [{'label': 'Fast %s' % fast, 'values': a}, {'label': 'Slow %s' % slow, 'values': b}]
    elif kind == 'rsi':
        n = number(p.get('period', 14), 2, 100, 'RSI period', True)
        low = number(p.get('lower', 30), 5, 45, 'Oversold level')
        high = number(p.get('upper', 70), 55, 95, 'Overbought level')
        gains = [max(v[i]-v[i-1], 0) for i in range(1, len(v))]
        losses = [max(v[i-1]-v[i], 0) for i in range(1, len(v))]
        g, l, pos = sum(gains[:n])/n, sum(losses[:n])/n, 0
        values = [None]*len(v)
        for i in range(n, len(v)):
            if i > n:
                g, l = (g*(n-1)+gains[i-1])/n, (l*(n-1)+losses[i-1])/n
            rsi = 50 if g == l == 0 else 100 if l == 0 else 100-100/(1+g/l)
            values[i] = rsi
            if rsi < low: pos = 1
            elif rsi > high: pos = -1
            elif (pos == 1 and rsi >= 50) or (pos == -1 and rsi <= 50): pos = 0
            out[i] = pos
        overlays = [{'label': 'RSI', 'values': values, 'axis': 'oscillator'}]
    elif kind == 'bollinger':
        n = number(p.get('period', 20), 5, 100, 'Band period', True)
        dev = number(p.get('deviation', 2), .5, 4, 'Band deviation')
        middle, upper, lower, pos = sma(v, n), [None]*len(v), [None]*len(v), 0
        for i in range(n-1, len(v)):
            std = math.sqrt(sum((x-middle[i])**2 for x in v[i-n+1:i+1])/n)
            upper[i], lower[i] = middle[i]+dev*std, middle[i]-dev*std
            if v[i] < lower[i]: pos = 1
            elif v[i] > upper[i]: pos = -1
            elif (pos == 1 and v[i] >= middle[i]) or (pos == -1 and v[i] <= middle[i]): pos = 0
            out[i] = pos
        overlays = [{'label': k, 'values': x} for k, x in [('Middle', middle), ('Upper', upper), ('Lower', lower)]]
    else:
        raise ValueError('Unknown indicator.')
    return out, overlays


def simulate(bars, sig, start, end, capital, cost_bps, direction, stop_pct=0, take_pct=0, liquidate=True, balance_history=None):
    """Fixed units per trade, 1x initial notional; signals at prior close, fills at open."""
    cash, peak, max_dd, pos, units, entry, entry_time, entry_fee = capital, capital, 0, 0, 0, 0, 0, 0
    curve, trades = [[bars[start]['time'], capital]], []
    cost = cost_bps/10000
    stop, take = None, None
    balance_at_entry, stop_amount, take_amount = capital, 0, 0
    def close(price, ts, reason='Signal'):
        nonlocal cash, pos, units
        fee = abs(units)*price*cost
        gross = units*(price-entry)
        cash += gross-fee
        trades.append({'entry_time': entry_time, 'exit_time': ts, 'side': 'Long' if pos == 1 else 'Short',
                       'entry': entry, 'exit': price, 'sl': stop, 'tp': take, 'reason': reason,
                       'balance_at_entry': balance_at_entry, 'stop_amount': stop_amount, 'take_amount': take_amount, 'units': abs(units),
                       'net': round(gross-fee-entry_fee, 6)})
        pos, units = 0, 0
    risk_balance = capital
    for i in range(start, end):
        if balance_history is not None: risk_balance = balance_history.get(bars[i]['time'], risk_balance)
        b, target = bars[i], sig[i-1] if i else 0
        if direction == 'long' and target < 0: target = 0
        # Existing protection executes before a new signal at the open; gaps fill at open.
        gap_exit = False
        if pos:
            if stop is not None and (b['open'] <= stop if pos == 1 else b['open'] >= stop):
                close(b['open'], b['time'], 'Stop loss (gap)'); gap_exit = True
            elif take is not None and (b['open'] >= take if pos == 1 else b['open'] <= take):
                close(b['open'], b['time'], 'Take profit (gap)'); gap_exit = True
        if target != pos and not gap_exit:
            if pos: close(b['open'], b['time'])
            if target and cash > 0:
                balance_at_entry = risk_balance if balance_history is not None else cash
                stop_amount, take_amount = balance_at_entry*stop_pct/100, balance_at_entry*take_pct/100
                entry_price = b['open']
                position_units = capital/entry_price
                stop = entry_price-target*stop_amount/position_units if stop_pct else None
                take = entry_price+target*take_amount/position_units if take_pct else None
                if (stop is not None and stop <= 0) or (take is not None and take <= 0):
                    raise ValueError('The configured stop loss or take profit implies a non-positive price at the simulated balance.')
                pos, entry, entry_time = target, entry_price, b['time']
                units = pos*position_units
                entry_fee = capital*cost
                cash -= entry_fee
        if pos:
            low, high = b.get('low', b['close']), b.get('high', b['close'])
            # OHLC cannot establish intrabar ordering: stop wins if both levels are touched.
            if stop is not None and (low <= stop if pos == 1 else high >= stop):
                close(stop, b['time'], 'Stop loss')
            elif take is not None and (high >= take if pos == 1 else low <= take):
                close(take, b['time'], 'Take profit')
        equity = cash + units*(b['close']-entry)
        if equity <= 0:
            if pos: close(b['close'], b['time'], 'Capital depleted')
            equity = cash
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak-equity)/peak*100)
        curve.append([b['time'], round(equity, 6)])
        if equity <= 0: break
    if pos and liquidate:
        close(bars[end-1]['close'], bars[end-1]['time'], 'End of data')
        curve[-1][1] = round(cash, 6)
        max_dd = max(max_dd, (peak-cash)/peak*100)
    profit = sum(t['net'] for t in trades if t['net'] > 0)
    loss = -sum(t['net'] for t in trades if t['net'] < 0)
    benchmark = (bars[end-1]['close']/bars[start]['open']-1)*100
    marked = cash + units*(bars[end-1]['close']-entry)
    return {'return_pct': round((marked/capital-1)*100, 3), 'net': round(marked-capital, 2),
            'open_position': {'entry_time': entry_time, 'side': 'Long' if pos == 1 else 'Short', 'entry': entry, 'sl': stop, 'tp': take,
                              'balance_at_entry': balance_at_entry, 'stop_amount': stop_amount, 'take_amount': take_amount, 'units': abs(units),
                              'unrealized': units*(bars[end-1]['close']-entry)} if pos else None,
            'max_dd_pct': round(max_dd, 3), 'trades': len(trades), 'win_rate': round(sum(t['net'] > 0 for t in trades)/len(trades)*100, 2) if trades else 0,
            'profit_factor': round(profit/loss, 3) if loss else None, 'benchmark_pct': round(benchmark, 3),
            'curve': curve, 'journal': trades, 'bankrupt': cash <= 0,
            'benchmark_curve': [[x[0], round(capital * bars[min(start+i-1, end-1)]['close']/bars[start]['open'], 6)] if i else [x[0], capital] for i,x in enumerate(curve)]}


def candidates():
    out = [{'indicator': k, 'fast': f, 'slow': s} for k in ('sma', 'ema') for f, s in ((5,20),(10,30),(12,26),(20,50),(50,100))]
    out += [{'indicator': 'rsi', 'period': n, 'lower': l, 'upper': 100-l} for n in (7,14,21) for l in (25,30,35)]
    out += [{'indicator': 'macd', 'fast': f, 'slow': s, 'signal': n} for f,s in ((8,21),(12,26),(19,39)) for n in (5,9)]
    out += [{'indicator': 'bollinger', 'period': n, 'deviation': d} for n in (10,20,30) for d in (1.5,2,2.5)]
    out += [{'indicator': k, 'period': n} for k in ('donchian','momentum','stochastic','zscore') for n in (14,30)]
    out += [{'indicator': 'vwap', 'deviation': d} for d in (1,2)]
    return out


def legacy_run(bars, options):
    capital = number(options.get('capital', 10000), .01, 1000000000000, 'Starting balance')
    cost = number(options.get('cost_bps', 2), 0, 100, 'Cost per side (bps)')
    direction = options.get('direction', 'both')
    stop = number(options.get('stop_pct', 0), 0, 50, 'Stop loss (%)')
    take = number(options.get('take_pct', 0), 0, 100, 'Take profit (%)')
    if direction not in ('both', 'long'): raise ValueError('Invalid direction.')
    split = int(len(bars)*.7)
    configs = candidates() if options.get('automatic') is True else [options]
    if options.get('automatic') is True and options.get('indicators'):
        configs = [dict(p, indicators=[p]+[x for x in options['indicators'][1:] if x['indicator'] != p['indicator']], combine=options.get('combine', 'all')) for p in configs]
        for p in configs:
            if len(p['indicators']) < 2: p.pop('indicators')
    results = []
    for p in configs:
        sig, overlays = signals(bars, p)
        train = simulate(bars, sig, 1, split, capital, cost, direction, stop, take)
        validation = simulate(bars, sig, split, len(bars), capital, cost, direction, stop, take)
        results.append({'parameters': p, 'training': {k:v for k,v in train.items() if k not in ('curve','journal','benchmark_curve')},
                        'validation': {k:v for k,v in validation.items() if k not in ('curve','journal','benchmark_curve')}})
    # Selection uses training data only. Validation never influences ranking.
    results.sort(key=lambda r: (r['training']['trades'] >= 3, r['training']['return_pct']-r['training']['max_dd_pct']), reverse=True)
    best = results[0]['parameters']
    sig, overlays = signals(bars, best)
    full = simulate(bars, sig, 1, len(bars), capital, cost, direction, stop, take)
    validation = simulate(bars, sig, split, len(bars), capital, cost, direction, stop, take)
    stride = max(1, len(bars)//600)
    indexes = list(range(0, len(bars), stride))
    if indexes[-1] != len(bars)-1: indexes.append(len(bars)-1)
    return {'rankings': results, 'selected': best, 'full': full, 'validation': validation,
            'split_time': bars[split]['time'], 'tested': len(results), 'completed_at': time.time(),
            'price': [[bars[i]['time'], bars[i]['close']] for i in indexes],
            'overlays': [dict(x, values=[x['values'][i] for i in indexes]) for x in overlays],
            'replay': {'bars': bars, 'signals': sig, 'overlays': overlays, 'journal': full['journal']},
            'risk': {'stop_pct': stop, 'take_pct': take, 'basis': 'balance_at_entry', 'initial_balance': capital}}


def run(bars, options):
    if options.get('execution_model')=='legacy':
        result=legacy_run(bars,options)
        result['warnings']=['Legacy fixed-notional simulation; does not represent AutoGuard EA risk or execution.']
        result['execution_model']='legacy'
        return result
    import execution
    return execution.run(bars,options,signals,candidates)


class Research:
    def __init__(self, folder, mt5, state, mt5_lock):
        self.folder, self.mt5, self.state, self.mt5_lock = folder, mt5, state, mt5_lock
        self.lock, self.news_lock = threading.RLock(), threading.Lock()
        self.senior_jobs = set()
        self.senior_status = {}
        os.makedirs(folder, exist_ok=True)
        self.cleanup_duplicates()
        self.news_store = news_intelligence.NewsStore(os.path.join(folder, "news"))
        self.calibration = news_calibration.Calibration(os.path.join(folder, "news"))

    @staticmethod
    def history_key(meta):
        return (meta.get('source'), meta.get('symbol'), meta.get('timeframe'),
                meta.get('server'), meta.get('login'), meta.get('start_date'),
                meta.get('end_date'), None if meta.get('start_date') else (meta.get('years') or 1),
                json.dumps(meta.get('broker'),sort_keys=True) if meta.get('source')=='csv' else None)

    def history_files(self):
        for name in sorted(os.listdir(self.folder)):
            if not re.fullmatch(r'[a-f0-9]{32}\.json', name):continue
            try:
                with open(os.path.join(self.folder,name),encoding='utf-8') as f:d=json.load(f)
                if d['meta']['id']!=name[:-5] or not d['bars']:continue
                yield name,d
            except (OSError,ValueError,KeyError,TypeError):continue

    def write_history(self,key,data):
        path=os.path.join(self.folder,key+'.json')
        temp=path+'.tmp'
        try:
            with open(temp,'w',encoding='utf-8') as f:json.dump(data,f)
            os.replace(temp,path)
        finally:
            if os.path.exists(temp):os.remove(temp)

    @staticmethod
    def account_kind(ai):
        return {0:'Demo',1:'Contest',2:'Real'}.get(getattr(ai,'trade_mode',None),'Unknown')

    def incremental_history(self,symbol,frame,start,end,existing,seconds,refresh=False):
        ranges=[(start,end)]
        if existing:
            meta=existing['meta']
            covered_start=meta.get('requested_start',meta['first'])
            # Last stored candle is the safe resume point. A requested end alone
            # does not prove the terminal actually returned its trailing history.
            covered_end=meta['last']+seconds-1
            ranges=[]
            if start<covered_start:ranges.append((start,min(end,covered_start-1)))
            if end>covered_end:ranges.append((max(start,covered_end+1),end))
            if refresh:
                # Explicit refresh rechecks just the last saved candle for revisions.
                overlap=(max(start,meta['last']),min(end,meta['last']+seconds-1))
                if overlap[0]<=overlap[1]:ranges.append(overlap)
        ranges.sort();merged=[]
        for a,b in ranges:
            if a>b:continue
            if merged and a<=merged[-1][1]+1:merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
            else:merged.append((a,b))
        combined={b['time']:b for b in existing['bars']} if existing else {}
        for a,b in merged:
            raw=self.mt5.copy_rates_range(symbol,frame,datetime.fromtimestamp(a,timezone.utc),datetime.fromtimestamp(b,timezone.utc))
            if raw is None:raise ValueError('MT5 could not fetch missing history; saved data is unchanged. Try again after loading the chart.')
            # Normalize only after merging: an incremental range can be one candle.
            for row in raw:
                t=int(row['time'])
                if a<=t<=b:
                    combined[t]={k:row[k].item() for k in FIELDS}
        # Preserve unchanged archives (including older context) when a missing
        # interval returns no new candles. Never reuse candles past the current
        # closed-candle cutoff, even when the terminal's clock/history retreats.
        if existing and existing['bars'][-1]['time']<=end and combined=={b['time']:b for b in existing['bars']}:
            return existing['bars'],[list(x) for x in merged]
        rows=[combined[t] for t in sorted(combined) if start<=t<=end]
        if len(rows)<100:raise ValueError('Not enough MT5 history for a one-year test. Open the symbol chart, increase Max. bars in chart, and download again.')
        return normalize(rows),[list(x) for x in merged]

    def cleanup_duplicates(self):
        # Only exact candle copies with matching identity/period are obsolete.
        # News, trade records, malformed files and distinct histories are untouched.
        with self.lock:
            alias_path=os.path.join(self.folder,'dataset-aliases.json')
            try:
                with open(alias_path,encoding='utf-8') as f:aliases=json.load(f)
            except (OSError,ValueError):aliases={}
            groups={};removed=[];saved_bytes=0
            for name,d in self.history_files():
                digest=hashlib.sha256(json.dumps(d['bars'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
                key=(self.history_key(d['meta']),digest)
                groups.setdefault(key,[]).append((name,d['meta']))
            for group in groups.values():
                if len(group)<2:continue
                group.sort(key=lambda x:(x[1].get('saved_at',0),x[0]),reverse=True)
                keep=group[0][1]['id']
                obsolete=group[1:]
                for name,meta in obsolete:aliases[meta['id']]=keep
                # Persist redirections before removing copies so old saved IDs work.
                self.write_history('dataset-aliases',aliases)
                for name,meta in obsolete:
                    path=os.path.join(self.folder,name)
                    saved_bytes+=os.path.getsize(path)
                    os.remove(path);removed.append(name)
            return dict(removed=removed,bytes_reclaimed=saved_bytes)

    def symbols(self):
        with self.mt5_lock:
            self.connected()
            items = self.mt5.symbols_get()
            if items is None: raise ValueError('MT5 could not list symbols: %s' % (self.mt5.last_error(),))
            return {'symbols': [x.name for x in items], 'timeframes': TIMEFRAMES,
                    'instruments': [news_intelligence.instrument(x) for x in items],
                    'broker': getattr(self.mt5.account_info(), 'server', '')}

    def connected(self):
        if self.mt5 is None: raise ValueError('MetaTrader5 Python package is missing. Use AutoGuard → Install / repair Python package, or import CSV.')
        if not self.state['connected']: raise ValueError('Open MT5 and log in before downloading broker data, or import CSV.')

    def account_balance(self):
        with self.mt5_lock:
            self.connected()
            ai = self.mt5.account_info()
            if ai is None: raise ValueError('MT5 account balance unavailable. Reconnect before testing.')
            return {'balance': number(ai.balance, .01, 1000000000000, 'MT5 account balance'),
                    'currency': ai.currency, 'login': ai.login, 'server': ai.server}

    def prepare_dataset(self, p):
        d = self.dataset(p.get('dataset'))
        settings = dict(p)
        signal_data = d
        settings.pop("_signal_bars", None)
        settings.pop("signal_timeframe", None)
        currency = (settings.get('broker') or d['meta'].get('broker') or {}).get('currency')
        account = None
        if p.get('balance_source') != 'simulation' and self.mt5 is not None and self.state.get('connected'):
            try:
                live = self.account_balance()
                if not currency or live['currency'] == currency:
                    account = live
            except (ValueError, RuntimeError):
                # A stale connected flag or unavailable account cannot block saved research.
                pass
        if account:
            settings['capital'] = account['balance']
            basis = 'MT5 balance at test start; simulated balance at each entry'
        else:
            account = {'balance': number(p.get('capital', 10000), .01, 1000000000000, 'Offline test balance'), 'currency': currency or 'simulation units'}
            settings['capital'] = account['balance']
            basis = 'Offline starting balance; simulated balance at each entry'
        if settings.get('execution_model') != 'legacy' and d['meta']['timeframe'] != 'M1':
            from bisect import bisect_left

            # Reuse only a saved, matching M1 series covering every signal candle.
            # Never download, reconnect, or mix another account's history during a test.
            original = signal_data['meta']
            signal_bars = signal_data['bars']
            frame_seconds = FRAME_SECONDS[original['timeframe']]
            start, end = signal_bars[0]['time'], signal_bars[-1]['time'] + frame_seconds
            matches = []
            if original['source'] == 'mt5':
                for _, saved in self.history_files():
                    meta, saved_bars = saved['meta'], saved['bars']
                    if (meta.get('timeframe') != 'M1' or
                        any(meta.get(k) != original.get(k) for k in ('source','symbol','server','login')) or
                        not saved_bars or saved_bars[0]['time'] > start or saved_bars[-1]['time'] + 60 < end):
                        continue
                    selected = [bar for bar in saved_bars if start <= bar['time'] < end]
                    if len(selected) < 100:
                        continue
                    minutes = [bar['time'] for bar in selected]
                    for bar in signal_bars:
                        index = bisect_left(minutes, bar['time'])
                        if index == len(minutes) or minutes[index] >= bar['time'] + frame_seconds:
                            break
                    else:
                        matches.append((meta, selected))
            if matches:
                meta, selected = max(matches, key=lambda match: match[0].get('saved_at', 0))
                d = dict(meta=dict(meta, first=selected[0]['time'], last=selected[-1]['time'], count=len(selected)), bars=selected)
        # Without saved M1 coverage, use real saved OHLC at its native resolution.
        settings['timeframe'] = d['meta']['timeframe']
        settings['_signal_bars'] = signal_data['bars']
        settings['signal_timeframe'] = signal_data['meta']['timeframe']
        if d['meta'].get('broker') and not settings.get('broker'):settings['broker']=d['meta']['broker']
        if d['meta'].get('spread_units')=='points':settings['spread_units']='points'
        return d, signal_data, settings, account, basis

    def run_dataset(self, p):
        d, signal_data, settings, account, basis = self.prepare_dataset(p)
        result = run(d['bars'], settings)
        if signal_data['meta'].get('coverage_days', 365) < 365:
            result.setdefault('warnings', []).append('Saved history covers less than one year; results use only the available candles.')
        result['dataset'], result['account'], result['balance_basis'] = signal_data['meta'], account, basis
        result['execution_dataset'] = d['meta']
        # Capture effective inputs, including broker assumptions, for reproducibility.
        result['experiment'] = dict(version=2, options={k:v for k,v in settings.items() if k!='_signal_bars'},
            signal_sha256=hashlib.sha256(json.dumps(signal_data['bars'],sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            execution_sha256=hashlib.sha256(json.dumps(d['bars'],sort_keys=True,separators=(',',':')).encode()).hexdigest())
        return result

    def review(self, key):
        """Read saved candles for past review without MT5 or strategy simulation."""
        d = self.dataset(key)
        return {'dataset': d['meta'], 'replay': {'bars': d['bars'], 'overlays': [], 'journal': []},
                'review_only': True}

    def load(self, p):
        with self.lock:
            return self._load(p)

    def _load(self, p):
        source = p.get('source', 'mt5')
        symbol = str(p.get('symbol', 'EURUSD')).strip()
        if not symbol or len(symbol) > 80: raise ValueError('Enter a broker symbol.')
        timeframe = p.get('timeframe', 'H1')
        if timeframe not in TIMEFRAMES: raise ValueError('Unsupported timeframe.')
        requested = None
        if source == 'sample':
            symbol, timeframe, server, login = 'DEMO', 'M1', 'Synthetic sample · not broker data', None
            rows = []
            for i in range(1000):
                o = 100 + i*.006 + 3*math.sin(i/12) + math.sin(i/31)
                c = o + .2*math.sin(i/3)
                rows.append(dict(time=1704067200+i*60, open=o, high=max(o,c)+.8, low=min(o,c)-.8, close=c,spread=2,tick_volume=100+i%70))
            bars = normalize(rows)
        elif source == 'csv':
            bars = parse_csv(str(p.get('csv', '')))
            server, login = 'CSV import', None
        elif source == 'mt5':
            years = number(p.get('years', 1), 1, 20, 'History years', True) if not p.get('start_date') else None
            with self.mt5_lock:
                self.connected()
                if not self.mt5.symbol_select(symbol, True): raise ValueError('Symbol not found. Use its exact name, including the broker suffix.')
                ai=self.mt5.account_info()
                if not ai:raise ValueError('MT5 account unavailable')
                identity=dict(source='mt5',symbol=symbol,timeframe=timeframe,server=ai.server,login=ai.login,
                              years=years,start_date=p.get('start_date'),end_date=p.get('end_date'))
                existing=None
                for name,saved in self.history_files():
                    meta=saved['meta']
                    if self.history_key(meta)!=self.history_key(identity):continue
                    if meta.get('coverage_days',0)<365:continue
                    if existing is None or meta.get('saved_at',0)>existing['meta'].get('saved_at',0):existing=saved
                if existing and '_coverage_end' in p and not p.get('refresh'):
                    meta=existing['meta']
                    if (meta['first']<=p.get('_coverage_start',meta['first'])+7*86400
                            and meta['last']>=p['_coverage_end']):
                        return dict(meta,reused=True,account_type=self.account_kind(ai))
                frame = getattr(self.mt5, 'TIMEFRAME_'+timeframe)
                current = self.mt5.copy_rates_from_pos(symbol, frame, 0, 1)
                if current is None or len(current) == 0: raise ValueError('MT5 current candle unavailable. Open the instrument chart and try again.')
                end = int(current[-1]['time']) - 1
                if p.get('start_date') or p.get('end_date'):
                    if not p.get('start_date') or not p.get('end_date'): raise ValueError('Choose both start and end dates.')
                    try:
                        start = int(datetime.strptime(p['start_date'], '%Y-%m-%d').replace(tzinfo=timezone.utc).timestamp())
                        selected_end = int((datetime.strptime(p['end_date'], '%Y-%m-%d').replace(tzinfo=timezone.utc) + timedelta(days=1)).timestamp()) - 1
                    except (ValueError, TypeError): raise ValueError('Use valid download dates (YYYY-MM-DD).')
                    if selected_end > int(time.time()) + 86400: raise ValueError('Download end date cannot be in the future.')
                    end = min(end, selected_end)
                    if end - start + 1 < YEAR_SECONDS: raise ValueError('Choose a download range of at least one year (365 days).')
                else:
                    # Extra coverage handles weekends and weekly indicator warm-up.
                    span = max(YEAR_SECONDS * years + 7 * 86400, FRAME_SECONDS[timeframe] * 101)
                    start = end - span
                bars,fetched_ranges=self.incremental_history(symbol,frame,start,end,existing,FRAME_SECONDS[timeframe],bool(p.get('refresh')))
                coverage = bars[-1]['time'] - bars[0]['time'] + FRAME_SECONDS[timeframe]
                tolerance = max(7 * 86400, FRAME_SECONDS[timeframe] * 2)
                if coverage < YEAR_SECONDS or bars[0]['time'] > start + tolerance or end - bars[-1]['time'] > tolerance:
                    raise ValueError('MT5 returned only %.1f days or stale history; at least 365 days and coverage of your selected range are required. Increase Max. bars in chart (600,000 for M1), load older chart history, and download again. The broker must provide this history.' % (coverage / 86400))
                ai = self.mt5.account_info()
                if ai is None or (ai.login,ai.server)!=(identity['login'],identity['server']):
                    raise ValueError('MT5 account changed during history download; saved history is unchanged.')
                server, login = ai.server, ai.login
        else: raise ValueError('Unknown data source.')
        key = existing['meta']['id'] if source=='mt5' and existing else uuid.uuid4().hex
        meta = {'id': key, 'symbol': symbol, 'timeframe': timeframe, 'source': source, 'server': server, 'login': login,
                'count': len(bars), 'requested': requested, 'coverage_days': round((bars[-1]['time'] - bars[0]['time'] + FRAME_SECONDS[timeframe]) / 86400, 2), 'first': bars[0]['time'], 'last': bars[-1]['time'], 'saved_at': time.time(),
                'warning': 'Broker returned fewer candles than requested.' if requested and len(bars) < requested else ''}
        if source == 'sample':
            meta.update(spread_units='points', warning='Artificial M1 prices, volume and contract. Software demonstration only.',
                broker=dict(point=.01,tick_size=.01,tick_value=1,volume_min=.01,volume_max=100,volume_step=.01,
                            margin_per_lot=100,currency='DEMO',assumption='Artificial demonstration contract'))
        if source == 'csv' and p.get('broker'):
            from execution import config
            _,spec=config(dict(broker=p['broker'],spread_units='points',execution=dict(commission=0)))
            meta.update(broker=spec,spread_units='points',warning='CSV contract values and point-based spreads are user supplied; verify with your data provider.')
        if source == 'mt5':
            meta.update(account_type=self.account_kind(ai),data_origin='MT5 broker history',fetched_ranges=fetched_ranges,requested_start=start, requested_end=end, years=years, start_date=p.get('start_date'), end_date=p.get('end_date'),spread_units='points')
            with self.mt5_lock:
                info=self.mt5.symbol_info(symbol) if hasattr(self.mt5,'symbol_info') else None
                if info:
                    margin=self.mt5.order_calc_margin(self.mt5.ORDER_TYPE_BUY,symbol,1.,bars[-1]['close'])
                    meta['broker']=dict(point=info.point,tick_size=info.trade_tick_size,tick_value=info.trade_tick_value_loss,
                        volume_min=info.volume_min,volume_max=info.volume_max,volume_step=info.volume_step,
                        margin_per_lot=margin,currency=ai.currency,stops_points=info.trade_stops_level,
                        freeze_points=info.trade_freeze_level,news_currencies=[info.currency_base,info.currency_profit],
                        snapshot_time=time.time(),assumption='Current broker tick value/margin held constant historically; verify contract and currency conversion')
        with self.lock:
            if source=='mt5' and existing and bars==existing['bars']:
                return dict(existing['meta'],reused=True,account_type=self.account_kind(ai),fetched_ranges=fetched_ranges)
            # Identical CSV/sample imports also reuse their existing copy.
            if source!='mt5':
                for name,saved in self.history_files():
                    if self.history_key(meta)==self.history_key(saved['meta']) and bars==saved['bars']:
                        return dict(saved['meta'],reused=True)
            self.write_history(key,{'meta':meta,'bars':bars})
        return meta

    def dataset(self, key):
        if not re.fullmatch(r'[a-f0-9]{32}', str(key)): raise ValueError('Invalid dataset ID.')
        try:
            alias_path=os.path.join(self.folder,'dataset-aliases.json')
            if os.path.exists(alias_path):
                with open(alias_path,encoding='utf-8') as f:aliases=json.load(f)
                seen=set()
                while key in aliases and key not in seen:
                    seen.add(key);key=aliases[key]
            if not re.fullmatch(r'[a-f0-9]{32}',str(key)):raise ValueError('Invalid dataset alias')
            with open(os.path.join(self.folder, key+'.json'), encoding='utf-8') as f: return json.load(f)
        except FileNotFoundError: raise ValueError('Dataset not found. Load candles first.')

    def datasets(self):
        out = []
        with self.lock:
            for name in os.listdir(self.folder):
                if re.fullmatch(r'[a-f0-9]{32}\.json', name):
                    try:
                        with open(os.path.join(self.folder, name), encoding='utf-8') as f: out.append(json.load(f)['meta'])
                    except (ValueError, KeyError): pass
        return sorted(out, key=lambda d: d['saved_at'], reverse=True)[:50]

    def export(self, key):
        d = self.dataset(key)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(d['bars'])
        return buf.getvalue().encode('utf-8')

    def news(self):
        # Network collection runs independently of dashboard requests.
        if time.time() - self.news_store.attempt >= news_intelligence.POLL_SECONDS:
            threading.Thread(target=self.news_store.refresh, daemon=True).start()
        return self.news_store.snapshot()

    def _news_state(self, symbol):
        if not symbol or len(symbol) > 80:
            raise ValueError('Choose a broker instrument.')
        with self.mt5_lock:
            self.connected()
            info = self.mt5.symbol_info(symbol)
            if info is None:
                raise ValueError('Instrument is unavailable on the connected broker.')
            ins = news_intelligence.instrument(info)
            price = news_context.price_context(self.mt5, symbol, time.time())
        snapshot = self.news_store.snapshot(limit=None)
        result = news_intelligence.assess(snapshot['items'], ins, snapshot['sources'], time.time(), weights=self.calibration.weights())
        news_context.conclusions(result, snapshot['items'], snapshot['sources'], time.time(), price, ai=snapshot['ai'])
        result['ai'] = snapshot['ai']
        self.news_store.ai.prioritize({i for h in result['horizons'].values()
            for e in h['evidence'] for i in e.get('review_ids', [e.get('id')]) if i})
        try:
            report = self.calibration.report()
            result['calibration_public'] = {k: report[k] for k in ('resolved', 'pending', 'logged', 'horizons', 'min_samples', 'note') if k in report}
            result['calibration_public']['similar_case_accuracy'] = 'Unavailable; descriptive day/week audit only, no trained forecasting statistics'
        except Exception:
            result['calibration_public'] = dict(available=False)
        return result

    def news_assessment(self, symbol, analyze=False):
        result = self._news_state(symbol)
        worker = self.news_store.ai
        review = worker.advisory(result, analyze=False)
        if analyze and not review.get('available') and not result['ai'].get('limits', {}).get('reached') and result['ai']['requests_today'] < result['ai']['daily_budget']:
            with self.news_lock:
                if symbol not in self.senior_jobs:
                    self.senior_jobs.add(symbol)
                    self.senior_status.pop(symbol, None)
                    self.news_store.ai.review_requested = True
                    threading.Thread(target=self._queued_senior, args=(symbol,), daemon=True).start()
        with self.news_lock:
            if not review.get('available') and symbol in self.senior_jobs:
                review = dict(review, status='Hierarchy queued or running; this page updates automatically.')
            elif not review.get('available') and symbol in self.senior_status:
                review = dict(review, status=self.senior_status[symbol])
            elif not review.get('available') and (result['ai'].get('limits', {}).get('reached') or result['ai']['requests_today'] >= result['ai']['daily_budget']):
                review = dict(review, status='AI limit reached: '+result['ai'].get('limits', {}).get('reason', 'daily request budget reached'))
        result['senior_review'] = review
        from news_hierarchy import final_gate
        result['final_advice'] = review.get('decision') or final_gate(result, None, {}, current=False)
        try: self.calibration.log(result)
        except Exception:
            logging.exception('News calibration log unavailable')
            result['calibration_warning'] = 'Accuracy log could not be saved; this assessment was not recorded.'
        result.pop('audit_evidence', None)  # audit-only full windows; preserve existing dashboard payload
        return result

    def _queued_senior(self, symbol):
        """Rebuild fresh market/evidence context after the current batch finishes."""
        status = 'Hierarchy queue wait expired; try Analyze now again'
        try:
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline:
                time.sleep(2)
                worker = self.news_store.ai
                if worker.busy.locked() or time.time() < worker.next_attempt:
                    continue
                outcome = worker.advisory(self._news_state(symbol), analyze=True, refresh=lambda: self._news_state(symbol))
                status = None if outcome.get('available') else outcome.get('status', 'Hierarchy unavailable')
                # A slow critic can finish after a quote assessment expires. Its
                # exact public evidence batch is cached, never stale trade advice.
                # Resume against freshly rebuilt market state, with the same cap.
                if outcome.get('retryable_prepared') is True and time.monotonic() < deadline:
                    continue
                break
        except Exception:
            logging.exception('Queued senior review failed')
            status = 'Hierarchy queue failed; try Analyze now again'
        finally:
            with self.news_lock:
                if status: self.senior_status[symbol] = status
                else: self.senior_status.pop(symbol, None)
                self.senior_jobs.discard(symbol)
                self.news_store.ai.review_requested = bool(self.senior_jobs)

    def news_calibration(self):
        """Resolve past assessments against real MT5 price moves, then report hit rates."""
        if self.mt5 is not None and self.state.get('connected'):
            with self.mt5_lock:
                self.calibration.resolve(self.mt5)
        return self.calibration.report()

    def news_ai_audit(self):
        with self.news_store.lock:
            records = [dict(x) for x in self.news_store.records.values()]
        report = self.news_store.ai.snapshot(records, include_results=True)
        report['records'] = [dict(id=x['id'], source=x.get('source'), title=x.get('title'),
            url=x.get('url'), status='validated' if x['id'] in report['results'] else 'pending') for x in records]
        return report
