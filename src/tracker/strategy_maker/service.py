"""Bounded background jobs. The browser can request AI only for a server-held report."""
import hashlib
import json
import logging
import math
from collections import OrderedDict
from pathlib import Path
import threading
import time
import uuid
from research import TIMEFRAMES
from . import market_data
from .ai.interpret import interpret
from .engine import CATEGORIES, evaluate
from .news.feed import collect
from .report.render import assemble, markdown
from .backtest import run as backtest


class StrategyMaker:
    def __init__(self,lab):
        self.lab = lab
        self.lock = threading.RLock()
        self.busy = threading.Lock()
        self.jobs = OrderedDict()
        self.cache = OrderedDict()
        self.histories = {}
        self.interpreting = set()

    @property
    def weights(self):
        path = Path(__file__).parent/'confluence'/'weights.json'
        try:
            weights = json.loads(path.read_text(encoding='utf-8'))
            values = [weights['category'][k] for k in CATEGORIES]
            values.extend(v for regime in weights['regime'].values() for v in regime.values())
            values.append(weights['primary_frame_weight'])
            if (any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in values)
                    or weights['primary_frame_weight']<=0 or not 0<=weights['sentiment_weight']<=1
                    or not 0<=weights['missing_news_confidence']<=1):
                raise ValueError
            return weights
        except (KeyError,TypeError,ValueError,AttributeError,OSError) as exc:
            raise ValueError('Check the Strategy Maker confluence weights file.') from exc

    def start(self,request):
        symbol = request.get('symbol')
        primary = request.get('timeframe','H1')
        cats = request.get('categories',list(CATEGORIES))
        if not isinstance(symbol,str) or not symbol.strip() or len(symbol)>80:
            raise ValueError('Enter the exact broker symbol.')
        if primary not in TIMEFRAMES: raise ValueError('Unsupported primary timeframe.')
        if not isinstance(cats,list) or not cats or any(c not in CATEGORIES for c in cats):
            raise ValueError('Choose at least one valid indicator category.')
        news = request.get('news',True)
        if type(news) is not bool: raise ValueError('Invalid news preference.')
        if not self.busy.acquire(blocking=False): raise ValueError('A Strategy Maker report is already calculating.')
        try:
            key = uuid.uuid4().hex
            with self.lock:
                if len(self.jobs)>=8:
                    expired, _ = self.jobs.popitem(last=False)
                    self.histories.pop(expired, None)
                self.jobs[key] = dict(stage='Fetching broker candles')
            threading.Thread(target=self.generate,args=(key,symbol.strip(),primary,tuple(dict.fromkeys(cats)),news),daemon=True).start()
        except BaseException:
            self.busy.release()
            raise
        return dict(id=key)

    def update(self,key,**fields):
        with self.lock: self.jobs[key].update(fields)

    def frame(self,symbol,frame,bars,categories):
        # Include content in the key so history backfills, provider changes and
        # same-timestamp price revisions cannot revive an older analysis.
        digest = hashlib.sha256(json.dumps(bars,separators=(',',':'),allow_nan=False).encode()).digest()
        key = (symbol,frame,bars[-1]['time'],categories,digest)
        if key not in self.cache:
            self.cache[key] = evaluate(bars,frame,categories)
            if len(self.cache)>32: self.cache.popitem(last=False)
        self.cache.move_to_end(key)
        return self.cache[key]

    def generate(self,key,symbol,primary,categories,news_enabled):
        try:
            now = int(time.time())
            instrument,series,quality,benchmarks = market_data.fetch(self.lab,symbol,primary,now)
            frames = {}
            for frame,bars in series.items():
                if bars:
                    self.update(key,stage='Calculating '+frame)
                    frames[frame] = self.frame(symbol,frame,bars,categories)
                    if 'statistics' in categories:
                        value = benchmarks.get(frame)
                        row = dict(name='Benchmark correlation / beta',category='statistics',timeframe=frame,
                                   value=value,signal=0,state='neutral',strength=0,
                                   notes='' if value else 'Requires 60 matched, nonconstant return intervals on a visible benchmark.')
                        frames[frame] = dict(frames[frame],rows=frames[frame]['rows']+[row])
            self.update(key,stage='Checking public news and calendar')
            news = collect(lambda:self.lab.news_store.snapshot(limit=None),instrument,now,news_enabled)
            report = assemble(symbol,primary,instrument,frames,quality,series['D1'],news,now,self.weights,categories,benchmarks)
            texts = {mode:markdown(report,mode) for mode in ('compact','full')}
            chart = [dict(time=b['time'],close=b['close']) for b in series[primary][-60:]]
            with self.lock:
                self.histories[key] = series
                self.update(key,stage='Ready',report=report,texts=texts,chart=chart,snapshot_at=now)
        except (ValueError,TypeError) as exc:
            self.update(key,stage='Failed',error=str(exc))
        except Exception:
            logging.exception('Strategy Maker calculation failed')
            self.update(key,stage='Failed',error='Calculation failed. Check the tracker log.')
        finally:
            self.busy.release()

    def call(self,action,p):
        if action=='generate': return self.start(p)
        with self.lock:
            job = self.jobs.get(p.get('id',''))
            if job is None: raise ValueError('Report expired. Generate a fresh report.')
            if action=='status': return dict(job)
            if action=='backtest':
                if p['id'] in self.interpreting: raise ValueError('Wait for AI interpretation to finish.')
                ai = job.get('ai', {})
                if not ai.get('rules'): raise ValueError('Backtest unavailable: generate valid AI rules first.')
                rules = ai['rules']
                history = self.histories[p['id']]
                primary = job['report']['meta']['primary_timeframe']
                snapshot_at = job['snapshot_at']
            else:
                if action!='interpret' or job['stage']!='Ready': raise ValueError('Report unavailable.')
                mode = p.get('mode','compact')
                if mode not in ('compact','full'): raise ValueError('Choose compact or full.')
                texts = job['texts']
                if p['id'] in self.interpreting: raise ValueError('AI interpretation is already running.')
                self.interpreting.add(p['id'])
                job.pop('ai', None)
        if action=='backtest':
            return backtest(rules, history, primary, snapshot_at, fee_bps=p.get('fee_bps',2),
                            slippage_bps=p.get('slippage_bps',1), train_fraction=p.get('train_fraction',.7))
        try:
            result = interpret(self.lab.news_store.ai,texts,mode)
            with self.lock:
                if self.jobs.get(p['id']) is not job: raise ValueError('Report expired during AI interpretation.')
                job['ai'] = result
            return result
        finally:
            with self.lock: self.interpreting.discard(p['id'])
