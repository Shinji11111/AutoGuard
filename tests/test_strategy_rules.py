"""Executable rules validation and deterministic, causal research execution."""
import copy
import json
import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
import jsonschema
from strategy_maker.ai.interpret import parse, REQUEST_SCHEMA, INSTRUCTION, RULES_INSTRUCTION
from strategy_maker.rules import SCHEMA, validate
from strategy_maker.backtest import Evidence, readings, run, simulate, summarize
from strategy_maker.service import StrategyMaker
from test_strategy_maker import AI, fixture, generate

BASE = 1704067200


def condition(indicator='close', value=0, frame='H1', op='>'):
    return dict(indicator=indicator, timeframe=frame, operator=op, value=value)


def rules(direction='long'):
    level = dict(type='atr', value=1, timeframe='H1')
    return dict(direction=direction, entry=dict(combine='AND', conditions=[condition()]),
                exit=dict(stop_loss=level, take_profit=dict(level, value=2),
                          invalidation=dict(combine='OR', conditions=[])))


def candles(n=120, step=3600):
    out = []
    for i in range(n):
        price = 100+3*math.sin(i/4)
        out.append(dict(time=BASE+i*step, open=price, close=price+.2,
                        high=price+1, low=price-1, tick_volume=100))
    return out


def backtest(value=None, bars=None, **options):
    bars = bars or candles()
    return run(value or rules(), {'H1':bars}, 'H1', bars[-1]['time']+3600, **options)


class RuleValidation(unittest.TestCase):
    def test_schema_and_request_contract(self):
        jsonschema.Draft202012Validator.check_schema(SCHEMA)
        jsonschema.Draft202012Validator(REQUEST_SCHEMA).validate(dict(AI, rules=rules()))
        jsonschema.Draft202012Validator(REQUEST_SCHEMA).validate(dict(AI, rules=None))
        self.assertEqual(validate(rules()), rules())

    def test_rejects_invalid_nested_values(self):
        changes = [lambda r:r.update(direction='buy'),
                   lambda r:r['entry'].update(conditions=[]),
                   lambda r:r['entry'].update(combine='XOR'),
                   lambda r:r['entry']['conditions'][0].update(indicator='eval'),
                   lambda r:r['entry']['conditions'][0].update(timeframe='H2'),
                   lambda r:r['entry']['conditions'][0].update(value=True),
                   lambda r:r['entry']['conditions'][0].update(value=float('nan')),
                   lambda r:r['entry']['conditions'][0].update(value=10**500),
                   lambda r:r['entry']['conditions'][0].update(operator='!='),
                   lambda r:r['exit']['stop_loss'].update(value=0),
                   lambda r:r['exit']['take_profit'].update(value=float('inf')),
                   lambda r:r.update(code='print(1)')]
        for change in changes:
            value = rules(); change(value)
            with self.subTest(value=value), self.assertRaises(ValueError): validate(value)

    def test_invalid_rules_preserve_all_free_text(self):
        for value in (None, {}, dict(rules(), direction='buy')):
            parsed = parse(json.dumps(dict(AI, rules=value)))
            self.assertEqual(parsed['strategy'], AI)
            self.assertIsNone(parsed['rules'])
            self.assertTrue(parsed['rules_warning'])
            self.assertEqual(parsed['warning'], '')
        self.assertEqual(parse(json.dumps(dict(AI, rules=rules())))['rules'], rules())
        self.assertTrue(parse(json.dumps(AI))['rules_warning'])

    def test_rules_are_separate_appended_instruction(self):
        self.assertNotIn('top-level "rules"', INSTRUCTION)
        self.assertIn('top-level "rules"', RULES_INSTRUCTION)


class Causality(unittest.TestCase):
    def test_no_lookahead_future_changes_leave_past_unchanged(self):
        original = candles(160)
        changed = copy.deepcopy(original)
        for bar in changed[100:]:
            bar.update(open=400, high=900, low=1, close=600)
        first, second = backtest(bars=original), backtest(bars=changed)
        cutoff = original[100]['time']
        for key, time_key in [('trades', 'exit_time'), ('equity_curve', 'time')]:
            self.assertEqual([t for t in first[key] if t[time_key] < cutoff],
                             [t for t in second[key] if t[time_key] < cutoff])
        self.assertTrue(first['trades'])
        self.assertTrue(all(t['entry_time'] >= t['signal_time'] for t in first['trades']))

    def test_indicator_prefix_invariance_and_warmup(self):
        bars = candles()
        self.assertEqual(readings(bars[:70]), readings(bars)[:70])
        values = readings(bars)
        self.assertIsNone(values[12]['atr_14'])
        self.assertIsNone(values[48]['ema_50'])
        self.assertIsNotNone(values[49]['ema_50'])
        self.assertTrue(all(0 <= r['rsi_14'] <= 100 for r in values[14:]))

    def test_flat_indicator_references(self):
        bars = [dict(open=100,close=100,high=101,low=99,tick_volume=1) for _ in range(70)]
        value = readings(bars)[-1]
        for name in ('sma_20','ema_20','ema_50'): self.assertEqual(value[name],100)
        self.assertEqual(value['atr_14'],2)
        self.assertEqual(value['rsi_14'],50)
        self.assertEqual(value['close_sma_20_pct'],0)
        self.assertEqual(value['close_ema_50_pct'],0)

    def test_higher_timeframe_waits_until_close(self):
        higher = candles(40, 14400)
        evidence = Evidence({'H4':higher})
        self.assertIsNone(evidence.value('close','H4', BASE+14399))
        self.assertEqual(evidence.value('close','H4',BASE+14400), higher[0]['close'])
        self.assertEqual(evidence.value('close','H4',BASE+28799), higher[0]['close'])
        value = rules()
        value['entry']['conditions'] = [condition(frame='H4')]
        primary = candles(120)
        result = run(value, {'H1':primary, 'H4':higher}, 'H1', BASE+120*3600)
        altered = copy.deepcopy(higher)
        altered[20].update(open=700, close=700, low=600, high=800)
        other = run(value, {'H1':primary,'H4':altered}, 'H1', BASE+120*3600)
        cutoff = higher[20]['time']+14400
        self.assertEqual([t for t in result['trades'] if t['entry_time'] < cutoff],
                         [t for t in other['trades'] if t['entry_time'] < cutoff])

    def test_forming_candle_excluded(self):
        bars = candles()
        as_of = bars[-1]['time']
        first = run(rules(), {'H1':bars}, 'H1', as_of)
        bars[-1].update(open=1, high=1e8, low=.1, close=1e7)
        second = run(rules(), {'H1':bars}, 'H1', as_of)
        self.assertEqual(first, second)
        self.assertEqual(first['settings']['closed_candles'],119)


class Execution(unittest.TestCase):
    def test_stop_first_and_gap_fills(self):
        from strategy_maker.backtest import exit_price
        position = dict(side=1, sl=95, tp=105)
        self.assertEqual(exit_price(position,dict(open=100,low=90,high=110),False),(95,'stop_loss'))
        self.assertEqual(exit_price(position,dict(open=90,low=89,high=110),False),(90,'stop_gap'))
        self.assertEqual(exit_price(position,dict(open=110,low=90,high=111),False),(105,'target_gap'))
        short = dict(side=-1,sl=105,tp=95)
        self.assertEqual(exit_price(short,dict(open=100,low=90,high=110),False),(105,'stop_loss'))
        self.assertEqual(exit_price(short,dict(open=110,low=90,high=111),False),(110,'stop_gap'))

    def test_fees_and_slippage_charge_both_sides(self):
        bars = [dict(time=BASE+i*3600,open=100,close=100,low=99.9,high=100.1,tick_volume=1) for i in range(40)]
        value = rules()
        value['exit']['stop_loss'].update(type='price',value=90)
        value['exit']['take_profit'].update(type='price',value=110)
        result = backtest(value,bars,fee_bps=10,slippage_bps=10)
        trade = result['trades'][0]
        self.assertAlmostEqual(trade['entry'],100.1)
        self.assertAlmostEqual(trade['exit'],99.9)
        self.assertAlmostEqual(trade['fees'],.001*200*trade['quantity'])
        self.assertAlmostEqual(trade['net_pnl'],(-.2-.2)*trade['quantity'])
        self.assertEqual(backtest(value,bars,fee_bps=0,slippage_bps=0)['metrics']['net_profit'],0)

    def test_conditions_and_crosses(self):
        bars = candles(4)
        bars[1].update(open=99,close=99,low=98,high=100)
        bars[2].update(open=101,close=101,low=100,high=102)
        evidence = Evidence({'H1':bars})
        at = BASE+3*3600
        self.assertTrue(evidence.condition(condition(value=100,op='crosses_above'),at))
        self.assertFalse(evidence.condition(condition(value=100,op='crosses_below'),at))
        conditions = [condition(value=0),condition(value=1000)]
        self.assertTrue(evidence.matches(dict(combine='OR',conditions=conditions),at))
        self.assertFalse(evidence.matches(dict(combine='AND',conditions=conditions),at))
        self.assertFalse(evidence.matches(dict(combine='AND',conditions=[]),at))
        self.assertFalse(evidence.matches(dict(combine='OR',conditions=[condition('ema_50'),condition()]),at))

    def test_invalidation_uses_prior_close_and_exits_next_open(self):
        bars = [dict(time=BASE+i*3600, open=100,close=100,high=101,low=99,tick_volume=1) for i in range(40)]
        value = rules()
        value['exit']['stop_loss'].update(type='price',value=80)
        value['exit']['take_profit'].update(type='price',value=120)
        value['exit']['invalidation']['conditions'] = [condition(value=105)]
        bars[20].update(close=106,high=107)
        result = backtest(value,bars,fee_bps=0,slippage_bps=0)
        trade = result['trades'][0]
        self.assertEqual(trade['reason'],'invalidation')
        self.assertEqual(trade['exit_time'],bars[21]['time'])
        self.assertEqual(trade['exit'],100)

    def test_direction_and_invalid_price_brackets(self):
        for direction, side in [('long',1),('short',-1),('both',1)]:
            result = backtest(rules(direction))
            self.assertTrue(result['trades'])
            self.assertTrue(all(t['side']==side for t in result['trades']))
        value = rules('both')
        bars = candles()
        for b in bars: b['close']=b['open']-.2
        short = backtest(value,bars)['trades']
        self.assertTrue(short)
        self.assertTrue(all(t['side']==-1 for t in short))
        value['exit']['stop_loss'].update(type='price',value=1)
        self.assertEqual(backtest(value,bars)['metrics']['trade_count'],0)

    def test_metrics_and_no_trades_are_json_safe(self):
        trades = [dict(net_pnl=n) for n in (100,-50,0)]
        metrics = summarize(trades,[dict(equity=10100),dict(equity=10050)],10000)
        self.assertEqual(metrics['profit_factor'],2)
        self.assertAlmostEqual(metrics['win_rate'],100/3)
        self.assertAlmostEqual(metrics['max_drawdown'],100*50/10100)
        value = rules(); value['entry']['conditions'][0]['value']=1e6
        result = backtest(value)
        self.assertIsNone(result['metrics']['win_rate'])
        self.assertIsNone(result['metrics']['profit_factor'])
        json.dumps(result,allow_nan=False)

    def test_unrealized_drawdown_and_short_profit(self):
        bars = [dict(time=BASE+i*3600,open=100,close=100,low=99,high=101,tick_volume=1) for i in range(40)]
        bars[20].update(close=90,low=89)
        value = rules()
        value['exit']['stop_loss'].update(type='price',value=50)
        value['exit']['take_profit'].update(type='price',value=150)
        result = backtest(value,bars,fee_bps=0,slippage_bps=0)
        self.assertEqual(result['metrics']['max_drawdown'],10)
        self.assertEqual(result['metrics']['net_profit'],0)
        value['direction']='short'
        value['exit']['stop_loss']['value']=150
        value['exit']['take_profit']['value']=50
        bars[-1].update(close=90,low=89)
        self.assertEqual(backtest(value,bars,fee_bps=0,slippage_bps=0)['metrics']['net_profit'],1000)

    def test_invalidation_suppresses_new_entries(self):
        value = rules()
        value['exit']['invalidation']['conditions']=[condition()]
        self.assertEqual(backtest(value)['metrics']['trade_count'],0)

    def test_walk_forward_flat_boundary_and_warning(self):
        result = backtest()
        split = result['walk_forward']
        self.assertEqual(split['train_candles'],84)
        self.assertEqual(split['test_candles'],36)
        self.assertIn('Overfitting',result['warnings'][0])
        self.assertIn('not an unseen',result['warnings'][0])
        bars = candles()
        evidence = Evidence({'H1':bars})
        test = simulate(bars,'H1',evidence,rules(),84,120,0,0,10000)
        self.assertTrue(all(t['entry_time'] >= bars[85]['time'] for t in test['trades']))
        self.assertTrue(all(t['exit_time'] <= BASE+120*3600 for t in result['trades']))

    def test_rejects_bad_settings_missing_frames_and_bad_history(self):
        for options in [dict(fee_bps=-1),dict(slippage_bps=float('nan')),dict(train_fraction=.99),dict(fee_bps=True)]:
            with self.subTest(options=options),self.assertRaises(ValueError):backtest(**options)
        value = rules(); value['entry']['conditions'][0]['timeframe']='H4'
        with self.assertRaisesRegex(ValueError,'unavailable timeframes'):backtest(value)
        bars = candles(); bars[10]['time']=bars[9]['time']
        with self.assertRaisesRegex(ValueError,'unordered'):backtest(bars=bars)
        with self.assertRaisesRegex(ValueError,'at least 30'):backtest(bars=candles(20))


class Integration(unittest.TestCase):
    def test_service_backtests_only_server_held_validated_ai(self):
        service = StrategyMaker(fixture())
        generate(service)
        key = next(iter(service.jobs))
        with self.assertRaisesRegex(ValueError,'valid AI rules'):service.call('backtest',dict(id=key))
        parsed = parse(json.dumps(dict(AI,rules=rules())))
        with patch('strategy_maker.service.interpret',return_value=parsed):
            service.lab.news_store.ai=None
            service.call('interpret',dict(id=key))
        result = service.call('backtest',dict(id=key,rules={'code':'ignored'}))
        self.assertTrue(result['metrics']['trade_count'])
        self.assertEqual(result['settings']['rules'],rules())
        self.assertNotIn('histories',service.call('status',dict(id=key)))
        invalid = parse(json.dumps(dict(AI,rules={})))
        with patch('strategy_maker.service.interpret',return_value=invalid):
            service.call('interpret',dict(id=key))
        with self.assertRaisesRegex(ValueError,'valid AI rules'):service.call('backtest',dict(id=key))


if __name__ == '__main__': unittest.main()
