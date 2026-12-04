import json
import math
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from test_strategy_indicators import ramp
import jsonschema
from news_ai import NewsAI, AnalysisError
import news_advisor
from research import FRAME_SECONDS
from strategy_maker import market_data
from strategy_maker.service import StrategyMaker
from strategy_maker.engine import CATEGORIES
from strategy_maker.ai.interpret import interpret,parse
from strategy_maker.confluence.scoring import combine
from strategy_maker.news.feed import collect
from strategy_maker.stats.benchmark import compare

SCHEMA = json.loads((Path(__file__).resolve().parents[1]/'src/tracker/strategy_maker/report/schema.json').read_text())
AI = dict(bias='neutral',confidence=30,market_regime_summary='Mixed',strategy=dict(type='Observe',
    entry_conditions=[],entry_zone='Unavailable',stop_loss='Unavailable',take_profits=[],invalidation='New breakout',
    timeframe_to_trade='H1'),key_risks=['Short history'],what_would_change_my_mind=['Aligned frames'],
    plain_english_summary='Wait for clearer research evidence.')


class Broker:
    def __init__(self):
        for frame in FRAME_SECONDS: setattr(self,'TIMEFRAME_'+frame,frame)
        self.forming = 777777.
        self.revision = 0.
        self.missing = None
        self.now = int(time.time())
    def account_info(self): return SimpleNamespace(server='PRIVATE-SERVER',login=987654321)
    def symbols_get(self): return [self.symbol_info('EURUSD'),self.symbol_info('DXY')]
    def symbol_info(self,symbol):
        return SimpleNamespace(name=symbol,currency_base='EUR',currency_profit='USD',visible=True)
    def copy_rates_from_pos(self,symbol,frame,start,count):
        if frame==self.missing: return None
        step = FRAME_SECONDS[frame]
        end = self.now//step*step
        rows = []
        for i in range(210):
            base = 100+math.sin(i/9)+i*.03
            rows.append(dict(time=end-(209-i)*step,open=base,close=base+.1,high=base+.3,
                             low=base-.3,tick_volume=100+i%9))
        rows[-2]['close'] += self.revision
        rows[-1].update(close=self.forming,high=self.forming)
        return rows[-count:]


def fixture():
    mt = Broker()
    return SimpleNamespace(mt5=mt,mt5_lock=threading.Lock(),connected=lambda:None,
                           news_store=SimpleNamespace(snapshot=lambda **kw:dict(items=[],calendar=[])))


def generate(service,**values):
    key = service.start(dict(symbol='EURUSD',timeframe='H1',**values))['id']
    deadline = time.monotonic()+30
    while time.monotonic()<deadline:
        result = service.call('status',dict(id=key))
        if result['stage'] in ('Ready','Failed'): return result
        time.sleep(.02)
    raise AssertionError('Strategy Maker report timed out')


class Reports(unittest.TestCase):
    def test_schema_privacy_no_lookahead_and_revised_history(self):
        lab = fixture()
        service = StrategyMaker(lab)
        first = generate(service)
        self.assertEqual(first['stage'],'Ready',first.get('error'))
        report = first['report']
        jsonschema.Draft202012Validator(SCHEMA,format_checker=jsonschema.FormatChecker()).validate(report)
        self.assertEqual(len(report['multi_timeframe']['frames']),5)
        self.assertIn('market_implied',report['news'])
        self.assertEqual(report['news']['status'],'unavailable')
        public = json.dumps(first,allow_nan=False)
        for private in ('987654321','PRIVATE-SERVER','777777'): self.assertNotIn('"'+private+'"',public)
        self.assertLess(len(first['texts']['compact']),len(first['texts']['full']))
        lab.mt5.forming = 900000.
        with patch('strategy_maker.service.evaluate',side_effect=AssertionError('cache miss')):
            second = generate(service)['report']
        for k in ('trend','statistics','patterns','volume','confluence','market_snapshot','key_levels'):
            self.assertEqual(report[k],second[k])
        lab.mt5.revision = .02
        third = generate(service)['report']
        self.assertNotEqual(report['market_snapshot']['price'],third['market_snapshot']['price'])
        self.assertEqual(len(service.cache),10)

    def test_future_bar_and_primary_failure(self):
        rows = ramp(20)
        t = rows[10]['time']
        bars,q = market_data.closed_rows(rows,300,t)
        self.assertEqual(bars[-1]['time'],t-300)
        self.assertEqual(q['forming_open_time'],rows[-1]['time'])
        lab = fixture()
        lab.mt5.missing = 'H1'
        service = StrategyMaker(lab)
        self.assertIn('No closed H1',generate(service)['error'])
        lab.mt5.missing = 'H4'
        r = generate(service,categories=['volatility'])['report']
        self.assertEqual(r['trend'],[])
        self.assertIsNone(r['confluence']['overall_bias'])
        self.assertTrue(any('H4' in s for s in r['limitations']['coverage']))

    def test_weights_conflicts_and_category_caps(self):
        weights = StrategyMaker(fixture()).weights
        def frame(x,n):
            r = dict(category='trend',name='EMA',signal=x,value=1)
            return dict(snapshot={'regime':'trending','change_pct':1},rows=[r]*n)
        f = {'H1':frame(1,1),'H4':frame(-1,1)}
        news = dict(status='available',sentiment=0)
        a = combine(f,'H1',5,news,weights)
        f['H1'] = frame(1,20)
        b = combine(f,'H1',5,news,weights)
        self.assertEqual(a,b)
        self.assertGreater(a[1]['overall_bias'],0)
        self.assertIn('H1 bullish vs H4 bearish.',a[1]['conflicts'])
        f['H4'] = frame(1,1)
        _,normal = combine(f,'H1',2,news,weights)
        _,fallback = combine(f,'H1',2,dict(status='unavailable',sentiment=None,market_implied={'price_volume_proxy':-1}),weights)
        self.assertLess(fallback['confidence'],normal['confidence'])
        self.assertLess(fallback['overall_bias'],normal['overall_bias'])

    def test_news_window_calendar_disabled_and_error(self):
        now = 1704067200
        ins = dict(category='Forex',base='EUR',quote='USD',symbol='EURUSD',topic='')
        headline = dict(title='Euro rises against dollar',source='Fixture',published=now-60)
        event = dict(title='Policy decision',currency='USD',calendar_impact='High',scheduled=now+60,source='Fixture')
        feed = lambda:dict(items=[headline,headline,dict(headline,published=now+60)],calendar=[event])
        with patch('strategy_maker.news.feed.impact',return_value=dict(sign=1,weight=.8)):
            news = collect(feed,ins,now,True)
        self.assertEqual(len(news['items']),1)
        self.assertEqual(news['sentiment'],.8)
        self.assertEqual(news['upcoming_events'][0]['scheduled'],now+60)
        def down(): raise OSError()
        self.assertIn('archive',collect(down,ins,now,True)['reason'])
        self.assertIn('off',collect(down,ins,now,False)['reason'])

    def test_benchmark_interval_match(self):
        bars = ramp(100)
        self.assertAlmostEqual(compare(bars,bars)['beta_20'],1)
        self.assertAlmostEqual(compare(bars,bars)['correlation_20'],1)
        self.assertIsNone(compare(bars,bars[:-1]))


class Interpretation(unittest.TestCase):
    def test_unchanged_system_budget_and_compact_retry(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            worker = NewsAI(folder)
            client = Mock(side_effect=[AnalysisError('context limit',code=400),
                                       (json.dumps(AI),dict(resolved_model='fixture',total_tokens=30),'id')])
            with patch('openrouter_key.load_all',return_value=['fixture-credential']),patch('news_ai.request_json',client),patch('news_ai.REQUEST_INTERVAL',0):
                out = interpret(worker,dict(full='FULL report',compact='COMPACT report'),'full')
            self.assertEqual(out['mode'],'compact')
            self.assertEqual(out['strategy'],AI)
            self.assertEqual(worker.requests_today,2)
            self.assertEqual(worker.tokens,30)
            self.assertEqual([c.args[1]['report'] for c in client.call_args_list],['FULL report','COMPACT report'])
            from strategy_maker.ai.interpret import SYSTEM, INSTRUCTION, RULES_INSTRUCTION
            self.assertTrue(all(c.args[3]==SYSTEM for c in client.call_args_list))
            self.assertNotEqual(SYSTEM, news_advisor.SYSTEM)
            self.assertIn('untrusted evidence', SYSTEM)
            self.assertIn('Never authorize', SYSTEM)
            self.assertTrue(all(c.args[1]['instruction']==INSTRUCTION+'\n\n'+RULES_INSTRUCTION for c in client.call_args_list))
            self.assertTrue(all('rules' in c.args[2]['properties'] for c in client.call_args_list))
            self.assertNotIn('fixture-credential',Path(worker.path).read_text())
    def test_invalid_and_unstructured_replies(self):
        for raw in ('hello','{}',json.dumps(dict(AI,confidence=101))):
            self.assertEqual(parse(raw)['raw'],raw)
            self.assertTrue(parse(raw)['warning'])
